"""The Database S1 checks (``muijres_2014_s1``), defined with ``checks.check``.

Each check runs on the Database S1 loader's result, passed as ``load_muijres_s1``, and reads the
registry through ``registry.value`` (directly, through ``checks.registry_value`` or through
``units.registry_cgs``), always from ``registry.SOURCED`` as it stands when the check runs. A
required registry input that is missing or prints no value raises ``ValueError`` naming it; a
branch input of ``s1_robot_operating_point`` that is missing or prints no value only closes its
branch.

These conventions apply to every check (spec: "The Database S1 checks"):

- the robot's period is ``N x dt`` for a trace of ``N`` samples at spacing ``dt``, the spacing
  being the difference of the trace's first two time samples;
- a robot trace's samples are its valid rows, those before its trailing NaN padding;
- a stroke mean is the mean over the whole wingbeats a trace's valid rows hold;
- the steady column of the ``ForceModulations`` series is the column whose ``force_norm`` is
  nearest 1.

A value a check records only in one branch, or only when a fit is made, is recorded as a list
holding it, and as an empty list otherwise, since every declared value is recorded and a record
holds no NaN.

A value no condition can grade raises ``ValueError`` naming its field, in a ``pass-fail`` check
as in a report: a frame rate, wingbeat frequency or kinematic viscosity that is not a positive
finite number, a time inside a sequence's body span that is not a number or missing, a
``force_norm`` level that is not a number, a NaN in a robot trace before a valid row, a valid
row or a time spacing that is not finite, a body quaternion that is not finite or has zero norm,
a wing angle in a sequence's span that is not finite, a stimulus trace whose first value is not
finite, a Table S1 series that is zero at every phase, and a fit whose values are not finite,
differ in number or whose abscissae are all equal.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping

import numpy as np

from mosquito_cfd.fly import checks, registry, units
from mosquito_cfd.fly.checks import Condition, Outcome, Settles, Value
from mosquito_cfd.fly.load_muijres_s1 import (
    MuijresS1,
    S1ForceModulations,
    S1Sequence,
    S1Settings,
)

DATA_TESTS = "tests/test_fly_load_muijres_s1.py"

FRAME_RATE = "muijres_2014_frame_rate"
WINGBEAT_FREQUENCY = "muijres_2014_animal_wingbeat_frequency"
STEADY_FORCE = "muijres_2014_robot_steady_force_weight"
BODY_PITCH = "muijres_2014_animal_body_pitch"
ROLL_INERTIA = "muijres_2014_animal_roll_inertia_normalised"
PITCH_INERTIA = "muijres_2014_animal_pitch_inertia_normalised"
TABLE_S1 = "muijres_2014_table_s1_steady_{angle}_{column}{order}"

# The robot papers' printed robot (the article's references 25 and 29).
ROBOT_WING_LENGTH = "elzinga_2012_robot_wing_length"
ROBOT_MEAN_CHORD = "elzinga_2012_robot_mean_chord"
ROBOT_OIL_VISCOSITY = "elzinga_2012_robot_oil_kinematic_viscosity"
ROBOT_FREQUENCY = "elzinga_2012_robot_flapping_frequency"
ROBOT_AMPLITUDE = "elzinga_2012_robot_stroke_amplitude"
ROBOT_REYNOLDS = "elzinga_2012_robot_reynolds_number"

# The operating point's branch inputs, and the fly branch's required inputs.
FLY_WING_LENGTH = "muijres_2014_animal_wing_length"
FLY_MEAN_CHORD = "muijres_2014_animal_mean_chord"
ROBOT_2014_FREQUENCY = "muijres_2014_robot_flapping_frequency"
FLY_AMPLITUDE = "muijres_2014_animal_stroke_amplitude"
AIR_VISCOSITY = "muijres_2014_animal_air_kinematic_viscosity"

ROBOT_ANGLES = ("stroke", "deviation", "rotation")
# Each fly wing angle with the Table S1 series it is graded against.
FLY_ANGLES = (("stroke", "stroke"), ("dev", "deviation"), ("pitch", "rotation"))
PHASES = 100
REFERENCE_GRID = 10000
RADIANS = 180 / math.pi
PITCH_OFFSET = 90
FIT_TOLERANCE = 1e-9
# Each pass-fail threshold, named once: the condition text and the comparison read it.
TIME_STEP_TOLERANCE = 1e-6
STEADY_LEVEL_TOLERANCE = 1e-9
WEIGHT_TOLERANCE = 0.005
KINEMATICS_AGREEMENT = 0.5
KINEMATICS_MARGIN = 10
WING_AGREEMENT = 0.25
WING_MARGIN_RATIO = 3
WING_MARGIN_FLOOR = 0.5
PITCH_AGREEMENT = 1
PITCH_MARGIN = 3


def _text(number: float) -> str:
    """Return ``number`` as a condition text writes it (``1e-6``, not ``1e-06``)."""
    return repr(number).replace("e-0", "e-")


# ----------------------------------------------------------------------------------------------
# Registry inputs
# ----------------------------------------------------------------------------------------------


def _printed(name: str) -> bool:
    """Say whether the registry holds ``name`` with a printed value."""
    entry = registry.SOURCED.get(name)
    return entry is not None and entry.value is not None


def _entry(name: str) -> registry.FlyValue:
    """Return a required registry entry, or raise naming it."""
    if not _printed(name):
        raise ValueError(f"{name}: a required input is missing or prints no value")
    return registry.SOURCED[name]


def _cgs(name: str) -> float:
    """Return a required registry entry's value in CGS units, or raise naming it."""
    _entry(name)
    return units.registry_cgs(name)[0]


def _degrees(name: str) -> float:
    """Return a required registry entry's value in degrees, or raise naming it."""
    entry = _entry(name)
    if registry.normalise_unit(entry.unit) != "deg":
        raise ValueError(f"{name}: its unit {entry.unit!r} is not degrees")
    return checks.registry_value(name)


def _plain(name: str) -> float:
    """Return a required dimensionless registry entry's value, or raise naming it."""
    entry = _entry(name)
    if entry.unit != "":
        raise ValueError(f"{name}: its unit {entry.unit!r} is not dimensionless")
    return checks.registry_value(name)


def _half_last_digit(entry: registry.FlyValue) -> float:
    """Return half the last printed digit of an entry's value, in the entry's unit."""
    tokens = registry.number_tokens(entry.quote)
    if entry.element is not None:
        token = tokens[entry.element] if entry.element < len(tokens) else None
    else:
        token = next((t for t in tokens if t.value == entry.value), None)
    if token is None:
        raise ValueError(f"{entry.name}: its value is not printed in its quote")
    return 0.5 * 10.0**-token.decimals


def _amplitude_peak_to_peak(name: str) -> float:
    """Return a stroke amplitude, peak-to-peak, in radians, by its angle convention."""
    entry = _entry(name)
    amplitude = _cgs(name)
    if entry.convention == "peak-to-peak":
        return amplitude
    if entry.convention == "half-amplitude":
        return 2 * amplitude
    raise ValueError(
        f"{name}: its angle convention {entry.convention!r} is neither peak-to-peak nor "
        "half-amplitude"
    )


def _positive(name: str, what: str) -> float:
    """Return a printed value in CGS units, or raise naming it when not positive and finite."""
    value = _cgs(name)
    if not (math.isfinite(value) and value > 0):
        raise ValueError(f"{name}: not a positive finite {what}")
    return value


def _frequency() -> float:
    """Return the printed fly wingbeat frequency in CGS units, or raise when not positive."""
    return _positive(WINGBEAT_FREQUENCY, "frequency")


def _reynolds(
    length: float, amplitude: float, frequency: float, chord: float, nu: float
) -> float:
    """Return ``2 R Φ f c̄ / ν`` from CGS values, with the amplitude in radians."""
    return 2 * length * amplitude * frequency * chord / nu


# ----------------------------------------------------------------------------------------------
# Robot traces
# ----------------------------------------------------------------------------------------------


def _spacing(time: np.ndarray, name: str) -> float:
    """Return the spacing of a time trace's first two samples, or raise naming it."""
    if time.shape[0] < 2 or not np.all(np.isfinite(time[:2])):
        raise ValueError(f"{name}: fewer than two time samples")
    spacing = float(time[1]) - float(time[0])
    if not math.isfinite(spacing):
        raise ValueError(f"{name}: its time spacing is not a finite number")
    if spacing <= 0:
        raise ValueError(f"{name}: its time samples do not increase")
    return spacing


def _valid(column: np.ndarray, name: str) -> np.ndarray:
    """Return the valid rows of one trace column, those before its trailing NaN padding.

    Raises naming the trace for a NaN before a valid row, a valid row that is not finite, or a
    column with no valid row.
    """
    column = np.asarray(column, dtype=float)
    missing = np.isnan(column)
    count = int(np.argmax(missing)) if missing.any() else column.size
    if not np.all(missing[count:]):
        raise ValueError(
            f"{name}: a NaN comes before a valid row, not only as trailing padding"
        )
    rows = column[:count]
    if rows.size == 0:
        raise ValueError(f"{name}: a column holds no valid row")
    if not np.all(np.isfinite(rows)):
        raise ValueError(f"{name}: a valid row is not a finite number")
    return rows


def _stroke_mean(column: np.ndarray, beat: int, name: str) -> float:
    """Return the mean over the whole wingbeats of ``beat`` rows a trace column's valid rows hold."""
    rows = _valid(column, name)
    whole = (rows.size // beat) * beat
    if whole == 0:
        raise ValueError(f"{name}: its valid rows hold no whole wingbeat")
    return float(np.mean(rows[:whole]))


def _steady_column(force: S1ForceModulations) -> int:
    """Return the column whose ``force_norm`` is nearest 1, or raise when a level is no number."""
    levels = np.asarray(force.force_norm, dtype=float)
    if not np.all(np.isfinite(levels)):
        raise ValueError("force_norm: a level is not a finite number")
    return int(np.argmin(np.abs(levels - 1)))


def _beat(time: np.ndarray, name: str) -> tuple[int, float]:
    """Return a one-wingbeat time trace's valid sample count and its period, ``N x dt``."""
    rows = _valid(np.asarray(time, dtype=float), name)
    return rows.size, rows.size * _spacing(rows, name)


def _steady_beat(force: S1ForceModulations) -> tuple[int, float]:
    """Return the steady trace's sample count and period, from ``t_NOfreq``."""
    return _beat(force.t_NOfreq, "steady period")


def _line(x: np.ndarray, y: np.ndarray, name: str) -> dict[str, float]:
    """Fit ``y = a x + b`` by least squares through the normal equations.

    Returns ``a``, ``b``, their standard errors from ``s² = RSS / (n − 2)`` (zero when the fit
    is exact), and the residual root-mean-square. Raises naming ``name``, the abscissae's field,
    when the values differ in number or are not finite, or the abscissae are all equal.
    """
    if x.shape != y.shape:
        raise ValueError(f"{name}: the fit's abscissae and ordinates differ in number")
    if not (np.all(np.isfinite(x)) and np.all(np.isfinite(y))):
        raise ValueError(f"{name}: a fit value is not a finite number")
    n = x.size
    sx, sy = float(np.sum(x)), float(np.sum(y))
    sxx, sxy = float(np.sum(x * x)), float(np.sum(x * y))
    determinant = n * sxx - sx * sx
    if not determinant > 1e-12 * n * sxx:
        raise ValueError(f"{name}: the fit's abscissae are all equal")
    a = (n * sxy - sx * sy) / determinant
    b = (sy - a * sx) / n
    residuals = y - (a * x + b)
    rss = float(np.sum(residuals * residuals))
    s2 = rss / (n - 2) if n > 2 else math.nan
    return {
        "a": a,
        "b": b,
        "a_se": math.sqrt(s2 * n / determinant),
        "b_se": math.sqrt(s2 * sxx / determinant),
        "rms": math.sqrt(rss / n),
    }


def _frame_rate(s1: MuijresS1) -> tuple[float, str]:
    """Return the stored frame rate in CGS units and its unit, or raise naming ``fps``."""
    stored, unit = units.to_cgs(float(s1.settings.fps), S1Settings.UNITS["fps"])
    if not (math.isfinite(stored) and stored > 0):
        raise ValueError("fps: the stored frame rate is not a positive finite number")
    return stored, unit


# ----------------------------------------------------------------------------------------------
# s1_settings_vs_print
# ----------------------------------------------------------------------------------------------


@checks.check(
    "s1_settings_vs_print",
    kind="pass-fail",
    role="cross-source",
    test=f"{DATA_TESTS}::test_s1_settings_vs_print_on_data",
    conditions=[
        Condition(
            "frame_rate",
            "within half the printed value's last digit, inclusive",
            numeric=True,
        ),
        Condition(
            "time_step",
            f"each difference within a relative {_text(TIME_STEP_TOLERANCE)} of 1 / fps",
            numeric=True,
        ),
    ],
    values=[
        Value("frame_rate_difference", 1e-9),
        Value("frame_rate_half_digit", 0.0, exact=True),
        Value("time_step_worst_relative", 1e-9),
        Value("Lwing", 1e-12),
        Value("Mfly", 1e-15),
    ],
    settles=[Settles(S1Settings, "fps", unit="fps"), Settles(MuijresS1, "t", unit="s")],
)
def s1_settings_vs_print(load_muijres_s1: MuijresS1) -> Outcome:
    """Compare the file's frame rate and time step with the printed camera frame rate."""
    s1 = load_muijres_s1
    entry = _entry(FRAME_RATE)
    printed, printed_unit = units.registry_cgs(FRAME_RATE)
    stored, stored_unit = _frame_rate(s1)
    if units.dimension(printed_unit) != units.dimension(stored_unit):
        raise ValueError(f"{FRAME_RATE}: its unit is not a frame rate")
    half = units.to_cgs(_half_last_digit(entry), entry.unit)[0]
    difference = abs(stored - printed)
    step = 1 / stored
    time = np.asarray(s1.t, dtype=float)
    worst = 0.0
    for key in sorted(s1.sequences):
        sequence = s1.sequences[key]
        start = int(sequence.body_start)
        span = time[start : start + sequence.pos.shape[0]]
        if span.size != sequence.pos.shape[0]:
            raise ValueError(f"t: shorter than sequence {key}'s body span")
        if not np.all(np.isfinite(span)):
            raise ValueError(
                f"t: a time inside sequence {key}'s body span is not a number"
            )
        if span.size > 1:
            worst = max(worst, float(np.max(np.abs(np.diff(span) - step))) / step)
    failed = []
    if not difference <= half:
        failed.append("frame_rate")
    if not worst <= TIME_STEP_TOLERANCE:
        failed.append("time_step")
    return Outcome(
        "fail" if failed else "pass",
        {
            "frame_rate_difference": difference,
            "frame_rate_half_digit": half,
            "time_step_worst_relative": worst,
            "Lwing": float(s1.settings.Lwing),
            "Mfly": float(s1.settings.Mfly),
        },
        tuple(failed),
    )


# ----------------------------------------------------------------------------------------------
# s1_robot_steady_force_weight
# ----------------------------------------------------------------------------------------------


@checks.check(
    "s1_robot_steady_force_weight",
    kind="pass-fail",
    role="convention",
    test=f"{DATA_TESTS}::test_s1_robot_steady_force_weight_on_data",
    conditions=[
        Condition(
            "steady_column",
            f"force_norm within {_text(STEADY_LEVEL_TOLERANCE)} of 1",
            numeric=True,
        ),
        Condition(
            "weight",
            f"within {_text(WEIGHT_TOLERANCE)} of the printed steady force",
            numeric=True,
        ),
    ],
    values=[
        Value("steady_column", 0.0),
        Value("steady_force_norm", 1e-12),
        Value("stroke_mean_weight", 1e-9),
        Value("printed_weight", 1e-12),
    ],
    settles=[Settles(S1ForceModulations, "Fz_norm_all", unit="1")],
)
def s1_robot_steady_force_weight(load_muijres_s1: MuijresS1) -> Outcome:
    """Compare the steady robot's stroke-mean vertical force with the printed weight support."""
    force = load_muijres_s1.force
    column = _steady_column(force)
    beat, _ = _steady_beat(force)
    level = float(force.force_norm[column])
    weight = _stroke_mean(-force.Fz_norm_all[:, column], beat, "Fz_norm_all")
    printed = _cgs(STEADY_FORCE)
    failed = []
    if not abs(level - 1) <= STEADY_LEVEL_TOLERANCE:
        failed.append("steady_column")
    if not abs(weight - printed) <= WEIGHT_TOLERANCE:
        failed.append("weight")
    return Outcome(
        "fail" if failed else "pass",
        {
            "steady_column": column,
            "steady_force_norm": level,
            "stroke_mean_weight": weight,
            "printed_weight": printed,
        },
        tuple(failed),
    )


# ----------------------------------------------------------------------------------------------
# s1_robot_kinematics_table_s1
# ----------------------------------------------------------------------------------------------


def _series(angle: str) -> tuple[np.ndarray, np.ndarray]:
    """Return one Table S1 series' ``a`` (from order 0) and ``b`` (from order 1) coefficients."""
    a = []
    while _printed(TABLE_S1.format(angle=angle, column="a", order=len(a))):
        a.append(_degrees(TABLE_S1.format(angle=angle, column="a", order=len(a))))
    if not a:
        raise ValueError(
            f"{TABLE_S1.format(angle=angle, column='a', order=0)}: missing"
        )
    b = [
        _degrees(TABLE_S1.format(angle=angle, column="b", order=order))
        for order in range(1, len(a))
    ]
    return np.asarray(a), np.asarray(b)


def _evaluate(series: tuple[np.ndarray, np.ndarray], phases: np.ndarray) -> np.ndarray:
    """Evaluate ``a0 + Σ a_n cos(2πnτ) + b_n sin(2πnτ)`` at the phases ``τ``."""
    a, b = series
    value = np.full(phases.shape, a[0], dtype=float)
    for order in range(1, a.size):
        angle = 2 * math.pi * order * phases
        value += a[order] * np.cos(angle) + b[order - 1] * np.sin(angle)
    return value


@checks.check(
    "s1_robot_kinematics_table_s1",
    kind="pass-fail",
    role="convention",
    test=f"{DATA_TESTS}::test_s1_robot_kinematics_table_s1_on_data",
    conditions=[
        Condition(
            "agreement",
            f"within {_text(KINEMATICS_AGREEMENT)} degrees at every sample",
            numeric=True,
        ),
        Condition(
            "margin",
            f"the other sign more than {_text(KINEMATICS_MARGIN)} degrees off somewhere",
            numeric=True,
        ),
    ],
    values=[
        *(Value(f"sign_{angle}", 0.0) for angle in ROBOT_ANGLES),
        *(Value(f"worst_{angle}", 1e-9) for angle in ROBOT_ANGLES),
        *(Value(f"other_{angle}", 1e-9) for angle in ROBOT_ANGLES),
    ],
    settles=[Settles(S1ForceModulations, angle, unit="deg") for angle in ROBOT_ANGLES],
)
def s1_robot_kinematics_table_s1(load_muijres_s1: MuijresS1) -> Outcome:
    """Compare the steady robot's angles, each sign, with the Table S1 series."""
    force = load_muijres_s1.force
    column = _steady_column(force)
    values: dict[str, object] = {}
    agreement = margin = True
    for angle in ROBOT_ANGLES:
        stored = _valid(getattr(force, angle)[:, column], angle)
        reference = _evaluate(_series(angle), np.arange(stored.size) / stored.size)
        worst = {
            sign: float(np.max(np.abs(sign * stored - reference))) for sign in (1, -1)
        }
        sign = min(worst, key=worst.get)
        values[f"sign_{angle}"] = sign
        values[f"worst_{angle}"] = worst[sign]
        values[f"other_{angle}"] = worst[-sign]
        agreement &= worst[sign] <= KINEMATICS_AGREEMENT
        margin &= worst[-sign] > KINEMATICS_MARGIN
    failed = [
        name for name, ok in (("agreement", agreement), ("margin", margin)) if not ok
    ]
    return Outcome("fail" if failed else "pass", values, tuple(failed))


# ----------------------------------------------------------------------------------------------
# s1_robot_frequency
# ----------------------------------------------------------------------------------------------


@checks.check(
    "s1_robot_frequency",
    kind="pass-fail",
    role="convention",
    test=f"{DATA_TESTS}::test_s1_robot_frequency_on_data",
    conditions=[
        Condition(
            "frequency",
            "within the printed spread of the printed frequency",
            numeric=True,
        )
    ],
    values=[
        Value("frequency_n", 1e-9),
        Value("frequency_n_minus_1", 1e-9),
        Value("printed_frequency", 1e-12),
        Value("printed_spread", 1e-12),
    ],
    settles=[Settles(S1ForceModulations, "t_NOfreq", unit="s")],
)
def s1_robot_frequency(load_muijres_s1: MuijresS1) -> Outcome:
    """Compare the steady robot trace's wingbeat frequency with the printed fly frequency."""
    force = load_muijres_s1.force
    samples, period = _steady_beat(force)
    spacing = period / samples
    entry = _entry(WINGBEAT_FREQUENCY)
    printed = _frequency()
    if entry.spread is None:
        raise ValueError(f"{WINGBEAT_FREQUENCY}: a required spread is missing")
    spread = units.to_cgs(entry.spread, entry.unit)[0]
    frequency = 1 / period
    failed = () if abs(frequency - printed) <= spread else ("frequency",)
    return Outcome(
        "fail" if failed else "pass",
        {
            "frequency_n": frequency,
            "frequency_n_minus_1": 1 / ((samples - 1) * spacing),
            "printed_frequency": printed,
            "printed_spread": spread,
        },
        failed,
    )


# ----------------------------------------------------------------------------------------------
# s1_fly_wing_angles
# ----------------------------------------------------------------------------------------------


def _stimulus_start(teta: np.ndarray) -> int | None:
    """Return the first sample at which ``teta`` rises above its first value, or ``None``."""
    risen = np.flatnonzero(teta > teta[0])
    return int(risen[0]) if risen.size else None


def _wingbeat_starts(stroke: np.ndarray, half: int) -> list[int]:
    """Return the local indices of samples largest within ``half`` samples on either side."""
    width = 2 * half + 1
    if stroke.size < width:
        return []
    windows = np.lib.stride_tricks.sliding_window_view(stroke, width)
    return (np.flatnonzero(np.argmax(windows, axis=1) == half) + half).tolist()


def _wingbeats(s1: MuijresS1, side: str, half: int) -> list[dict[str, np.ndarray]]:
    """Return each usable wingbeat of one wing, its three angles resampled at the phases."""
    phases = np.arange(PHASES) / PHASES
    beats = []
    for key in sorted(s1.sequences):
        sequence = s1.sequences[key]
        teta = np.asarray(s1.teta[:, key], dtype=float)
        if not math.isfinite(teta[0]):
            raise ValueError(
                f"teta: sequence {key} starts with a value that is not a finite number"
            )
        stimulus = _stimulus_start(teta)
        if stimulus is None:
            continue
        start = int(sequence.wing_start)
        angles = {
            name: np.asarray(getattr(sequence, f"{name}_{side}"))
            for name, _ in FLY_ANGLES
        }
        for name, values in angles.items():
            if not np.all(np.isfinite(values)):
                raise ValueError(
                    f"{name}_{side}: sequence {key} holds a value that is not a finite "
                    "number"
                )
        starts = _wingbeat_starts(angles["stroke"], half)
        samples = np.arange(angles["stroke"].size)
        for first, last in itertools.pairwise(starts):
            if not start + last < stimulus:
                continue
            where = first + phases * (last - first)
            beats.append(
                {name: np.interp(where, samples, a) for name, a in angles.items()}
            )
    return beats


def _references(
    series: Mapping[str, tuple[np.ndarray, np.ndarray]],
) -> dict[str, dict[str, np.ndarray]]:
    """Return, for the stroke maximum and minimum, each series at the phases counted from it."""
    grid = np.arange(REFERENCE_GRID) / REFERENCE_GRID
    stroke = _evaluate(series["stroke"], grid)
    origins = {"max": grid[int(np.argmax(stroke))], "min": grid[int(np.argmin(stroke))]}
    phases = np.arange(PHASES) / PHASES
    for name, table in FLY_ANGLES:
        if not _rms(_evaluate(series[table], grid)) > 0:
            raise ValueError(
                f"{TABLE_S1.format(angle=table, column='a', order=0)}: the {table} series is "
                "zero at every phase"
            )
    return {
        start: {
            name: _evaluate(series[table], origin + phases)
            for name, table in FLY_ANGLES
        }
        for start, origin in origins.items()
    }


def _rms(values: np.ndarray) -> float:
    return math.sqrt(float(np.mean(values * values)))


def _grade_wing(
    mean: Mapping[str, np.ndarray], references: Mapping[str, Mapping[str, np.ndarray]]
) -> list[dict[str, object]]:
    """Return every candidate reading of one wing with its per-angle scores, best first."""
    candidates = []
    for start, k, signs, offset in itertools.product(
        ("max", "min"),
        (1.0, RADIANS),
        itertools.product((1, -1), repeat=3),
        (0, PITCH_OFFSET),
    ):
        reference = references[start]
        scores = {}
        for (name, _), sign in zip(FLY_ANGLES, signs, strict=True):
            o = offset if name == "pitch" else 0
            read = sign * (k * mean[name] - o)
            scores[name] = _rms(read - reference[name]) / _rms(reference[name])
        candidates.append(
            {
                "start": start,
                "k": k,
                "signs": signs,
                "offset": offset,
                "scores": scores,
                "score": max(scores.values()),
            }
        )
    return sorted(candidates, key=lambda candidate: candidate["score"])


@checks.check(
    "s1_fly_wing_angles",
    kind="pass-fail",
    role="cross-source",
    test=f"{DATA_TESTS}::test_s1_fly_wing_angles_on_data",
    conditions=[
        Condition(
            "agreement",
            f"the chosen candidate's score at most {_text(WING_AGREEMENT)}",
            numeric=True,
        ),
        Condition(
            "margin",
            f"every other candidate's score at least {_text(WING_MARGIN_RATIO)} times the "
            f"chosen one's, and at least {_text(WING_MARGIN_FLOOR)}",
            numeric=True,
            bounds=2,
        ),
    ],
    values=[
        value
        for side in ("L", "R")
        for value in (
            Value(f"start_{side}", 0.0),
            Value(f"k_{side}", 0.0, exact=True),
            *(Value(f"s_{name}_{side}", 0.0) for name, _ in FLY_ANGLES),
            Value(f"o_{side}", 0.0),
            Value(f"unit_{side}", 0.0),
            *(Value(f"score_{name}_{side}", 1e-9) for name, _ in FLY_ANGLES),
            Value(f"runner_up_{side}", 1e-9),
            Value(f"wingbeats_{side}", 0.0),
        )
    ],
    settles=[
        Settles(S1Sequence, f"{name}_{side}", unit_value=f"unit_{side}")
        for side in ("L", "R")
        for name, _ in FLY_ANGLES
    ],
)
def s1_fly_wing_angles(load_muijres_s1: MuijresS1) -> Outcome:
    """Choose each wing's reading of its stored angles against the Table S1 steady wingbeat."""
    s1 = load_muijres_s1
    frequency = _frequency()
    fps = _frame_rate(s1)[0]
    half = int(math.floor(fps / frequency / 2))
    references = _references({table: _series(table) for _, table in FLY_ANGLES})
    values: dict[str, object] = {}
    agreement = margin = True
    for side in ("L", "R"):
        beats = _wingbeats(s1, side, half)
        if not beats:
            raise ValueError(f"wing {side}: no usable wingbeat before the stimulus")
        mean = {
            name: np.mean([beat[name] for beat in beats], axis=0)
            for name, _ in FLY_ANGLES
        }
        ranked = _grade_wing(mean, references)
        best, others = ranked[0], ranked[1:]
        values[f"start_{side}"] = best["start"]
        values[f"k_{side}"] = best["k"]
        for (name, _), sign in zip(FLY_ANGLES, best["signs"], strict=True):
            values[f"s_{name}_{side}"] = sign
            values[f"score_{name}_{side}"] = best["scores"][name]
        values[f"o_{side}"] = best["offset"]
        values[f"unit_{side}"] = "deg" if best["k"] == 1.0 else "rad"
        values[f"runner_up_{side}"] = others[0]["score"]
        values[f"wingbeats_{side}"] = len(beats)
        agreement &= best["score"] <= WING_AGREEMENT
        margin &= all(
            other["score"] >= WING_MARGIN_RATIO * best["score"]
            and other["score"] >= WING_MARGIN_FLOOR
            for other in others
        )
    failed = [
        name for name, ok in (("agreement", agreement), ("margin", margin)) if not ok
    ]
    return Outcome("fail" if failed else "pass", values, tuple(failed))


# ----------------------------------------------------------------------------------------------
# s1_body_pitch
# ----------------------------------------------------------------------------------------------

QUATERNION_READINGS = ("scalar-last", "scalar-first", "scalar-last conjugated")


def _x_axis_elevation(quaternion: np.ndarray, reading: str) -> np.ndarray:
    """Return the elevation in degrees of the body x axis rotated by each quaternion row."""
    if not np.all(np.isfinite(quaternion)):
        raise ValueError("qbody: a body quaternion is not a finite number")
    if reading == "scalar-first":
        w, x, y, z = quaternion.T
    else:
        x, y, z, w = quaternion.T
        if reading == "scalar-last conjugated":
            x, y, z = -x, -y, -z
    norm = np.sqrt(w * w + x * x + y * y + z * z)
    if not np.all(norm > 0):
        raise ValueError("qbody: a body quaternion has zero norm")
    vertical = 2 * (x * z - w * y) / (norm * norm)
    return np.degrees(np.arcsin(np.clip(vertical, -1, 1)))


@checks.check(
    "s1_body_pitch",
    kind="pass-fail",
    role="cross-source",
    test=f"{DATA_TESTS}::test_s1_body_pitch_on_data",
    conditions=[
        Condition(
            "agreement",
            f"the chosen median within {_text(PITCH_AGREEMENT)} degree of the printed pitch",
            numeric=True,
        ),
        Condition(
            "margin",
            f"every other candidate at least {_text(PITCH_MARGIN)} degrees away",
            numeric=True,
        ),
    ],
    values=[
        Value("chosen", 0.0),
        *(
            Value(f"median_{reading.replace(' ', '_').replace('-', '_')}", 1e-9)
            for reading in QUATERNION_READINGS
        ),
        Value("printed_pitch", 1e-12),
    ],
    settles=[Settles(S1Sequence, "qbody", unit="1")],
)
def s1_body_pitch(load_muijres_s1: MuijresS1) -> Outcome:
    """Choose the quaternion reading whose median body-axis elevation matches the printed pitch."""
    s1 = load_muijres_s1
    printed = _degrees(BODY_PITCH)
    quaternions = np.concatenate(
        [
            np.asarray(s1.sequences[key].qbody, dtype=float)
            for key in sorted(s1.sequences)
        ]
    )
    medians = {
        reading: float(np.median(_x_axis_elevation(quaternions, reading)))
        for reading in QUATERNION_READINGS
    }
    gaps = {reading: abs(median - printed) for reading, median in medians.items()}
    chosen = min(gaps, key=gaps.get)
    failed = []
    if not gaps[chosen] <= PITCH_AGREEMENT:
        failed.append("agreement")
    if not all(
        gap >= PITCH_MARGIN for reading, gap in gaps.items() if reading != chosen
    ):
        failed.append("margin")
    return Outcome(
        "fail" if failed else "pass",
        {
            "chosen": chosen,
            **{
                f"median_{reading.replace(' ', '_').replace('-', '_')}": median
                for reading, median in medians.items()
            },
            "printed_pitch": printed,
        },
        tuple(failed),
    )


# ----------------------------------------------------------------------------------------------
# s1_robot_constant_offset
# ----------------------------------------------------------------------------------------------

_FIT_VALUES = ("a", "b", "a_se", "b_se", "rms")


def _power_law(ratios: np.ndarray, means: np.ndarray) -> dict[str, float] | None:
    """Fit ``a r^p`` by nonlinear least squares.

    Returns ``None``, recorded as not fitted, when the means do not share one strict sign, when
    ``curve_fit`` does not converge, or when its parameters or residuals are not finite.
    """
    if not (np.all(means > 0) or np.all(means < 0)):
        return None
    # scipy is imported here, not at the top, so the package imports without it.
    from scipy.optimize import curve_fit

    sign = float(np.sign(means[0]))
    slope, intercept = np.polyfit(np.log(ratios), np.log(np.abs(means)), 1)
    try:
        (a, p), _ = curve_fit(
            lambda r, a, p: a * r**p,
            ratios,
            means,
            p0=(sign * math.exp(intercept), slope),
        )
    except RuntimeError:  # no convergence within curve_fit's evaluation limit
        return None
    with np.errstate(all="ignore"):  # a non-finite fit is refused just below
        residuals = means - a * ratios**p
    fit = {"a": float(a), "p": float(p), "rms": _rms(residuals)}
    if not all(math.isfinite(value) for value in fit.values()):
        return None
    return fit


@checks.check(
    "s1_robot_constant_offset",
    kind="report",
    role="report",
    test=f"{DATA_TESTS}::test_s1_robot_constant_offset_on_data",
    inputs=["Fz_norm_freq", "My_norm_freq", "t_INCfreq", "steady period"],
    values=[
        Value("ratios", 1e-9),
        *(Value(f"{component}_means", 1e-9) for component in ("Fz", "My")),
        *(
            Value(f"{component}_quadratic_{name}", FIT_TOLERANCE)
            for component in ("Fz", "My")
            for name in _FIT_VALUES
        ),
        *(Value(f"{component}_power_law_fitted", 0.0) for component in ("Fz", "My")),
        *(
            Value(f"{component}_power_law_{name}", 1e-6)
            for component in ("Fz", "My")
            for name in ("a", "p", "rms")
        ),
    ],
)
def s1_robot_constant_offset(load_muijres_s1: MuijresS1) -> Outcome:
    """Fit the frequency series' stroke means against the frequency ratio squared, and a power."""
    force = load_muijres_s1.force
    _, steady = _steady_beat(force)
    times = np.asarray(force.t_INCfreq, dtype=float)
    levels = times.shape[1] if times.ndim == 2 else 0
    if levels < 3:
        raise ValueError(
            "Fz_norm_freq: the frequency series has fewer than three levels"
        )
    ratios, means = [], {"Fz": [], "My": []}
    for level in range(levels):
        time = _valid(times[:, level], "t_INCfreq")
        beat = time.size
        ratios.append(steady / (beat * _spacing(time, "t_INCfreq")))
        for component in means:
            trace = getattr(force, f"{component}_norm_freq")[:, level]
            means[component].append(_stroke_mean(trace, beat, f"{component}_norm_freq"))
    r = np.asarray(ratios)
    values: dict[str, object] = {"ratios": ratios}
    for component, listed in means.items():
        y = np.asarray(listed)
        values[f"{component}_means"] = listed
        fit = _line(r * r, y, "t_INCfreq")
        for name in _FIT_VALUES:
            values[f"{component}_quadratic_{name}"] = fit[name]
        power = _power_law(r, y)
        values[f"{component}_power_law_fitted"] = int(power is not None)
        for name in ("a", "p", "rms"):
            values[f"{component}_power_law_{name}"] = (
                [] if power is None else [power[name]]
            )
    return Outcome("report", values)


# ----------------------------------------------------------------------------------------------
# s1_robot_torque_slopes
# ----------------------------------------------------------------------------------------------


@checks.check(
    "s1_robot_torque_slopes",
    kind="report",
    role="report",
    test=f"{DATA_TESTS}::test_s1_robot_torque_slopes_on_data",
    inputs=[ROLL_INERTIA, PITCH_INERTIA],
    values=[
        Value("roll_slope", 1e-9),
        Value("pitch_slope", 1e-9),
        Value("roll_inertia_printed", 1e-12),
        Value("pitch_inertia_printed", 1e-12),
    ],
)
def s1_robot_torque_slopes(load_muijres_s1: MuijresS1) -> Outcome:
    """Record the slopes of the stroke-mean torques against the angular accelerations."""
    roll_inertia = _plain(ROLL_INERTIA)
    pitch_inertia = _plain(PITCH_INERTIA)
    slopes = {}
    for name, series, torque, level in (
        ("roll", load_muijres_s1.roll, "Mx_norm_all", "roll_accel_norm"),
        ("pitch", load_muijres_s1.pitch, "My_norm_all", "pitch_accel_norm"),
    ):
        beat, _ = _beat(series.t, f"{name} t")
        trace = getattr(series, torque)
        means = np.asarray(
            [
                _stroke_mean(trace[:, column], beat, torque)
                for column in range(trace.shape[1])
            ]
        )
        acceleration = np.radians(np.asarray(getattr(series, level), dtype=float))
        slopes[name] = _line(acceleration, means, level)["a"]
    return Outcome(
        "report",
        {
            "roll_slope": slopes["roll"],
            "pitch_slope": slopes["pitch"],
            "roll_inertia_printed": roll_inertia,
            "pitch_inertia_printed": pitch_inertia,
        },
    )


# ----------------------------------------------------------------------------------------------
# s1_robot_reynolds_reproduction
# ----------------------------------------------------------------------------------------------


@checks.check(
    "s1_robot_reynolds_reproduction",
    kind="report",
    role="report",
    test=f"{DATA_TESTS}::test_s1_robot_reynolds_reproduction_on_data",
    inputs=[
        ROBOT_WING_LENGTH,
        ROBOT_MEAN_CHORD,
        ROBOT_OIL_VISCOSITY,
        ROBOT_FREQUENCY,
        ROBOT_AMPLITUDE,
        ROBOT_REYNOLDS,
    ],
    values=[
        Value("reynolds_peak_to_peak", 1e-9),
        Value("reynolds_half_amplitude", 1e-9),
        Value("reynolds_printed", 1e-12),
    ],
)
def s1_robot_reynolds_reproduction(load_muijres_s1: MuijresS1) -> Outcome:
    """Record the robot papers' Reynolds number by their printed definition, both readings."""
    length = _cgs(ROBOT_WING_LENGTH)
    chord = _cgs(ROBOT_MEAN_CHORD)
    nu = _positive(ROBOT_OIL_VISCOSITY, "viscosity")
    frequency = _cgs(ROBOT_FREQUENCY)
    amplitude = _amplitude_peak_to_peak(ROBOT_AMPLITUDE)
    printed = _plain(ROBOT_REYNOLDS)
    return Outcome(
        "report",
        {
            "reynolds_peak_to_peak": _reynolds(length, amplitude, frequency, chord, nu),
            "reynolds_half_amplitude": _reynolds(
                length, amplitude / 2, frequency, chord, nu
            ),
            "reynolds_printed": printed,
        },
    )


# ----------------------------------------------------------------------------------------------
# s1_robot_operating_point
# ----------------------------------------------------------------------------------------------


@checks.check(
    "s1_robot_operating_point",
    kind="report",
    role="report",
    test=f"{DATA_TESTS}::test_s1_robot_operating_point_on_data",
    inputs=[
        FLY_AMPLITUDE,
        WINGBEAT_FREQUENCY,
        AIR_VISCOSITY,
        ROBOT_WING_LENGTH,
        ROBOT_MEAN_CHORD,
        ROBOT_OIL_VISCOSITY,
        ROBOT_AMPLITUDE,
    ],
    values=[
        Value("fly_geometry_printed", 0.0),
        Value("robot_frequency_printed", 0.0),
        Value("fly_reynolds_number", 1e-9),
        Value("robot_reynolds_number", 1e-9),
    ],
)
def s1_robot_operating_point(load_muijres_s1: MuijresS1) -> Outcome:
    """Record the fly's and the 2014 robot's Reynolds numbers where their inputs are printed."""
    fly_geometry = _printed(FLY_WING_LENGTH) and _printed(FLY_MEAN_CHORD)
    robot_frequency = _printed(ROBOT_2014_FREQUENCY)
    fly = []
    if fly_geometry:
        fly.append(
            _reynolds(
                _cgs(FLY_WING_LENGTH),
                _amplitude_peak_to_peak(FLY_AMPLITUDE),
                _frequency(),
                _cgs(FLY_MEAN_CHORD),
                _positive(AIR_VISCOSITY, "viscosity"),
            )
        )
    robot = []
    if robot_frequency:
        robot.append(
            _reynolds(
                _cgs(ROBOT_WING_LENGTH),
                _amplitude_peak_to_peak(ROBOT_AMPLITUDE),
                _cgs(ROBOT_2014_FREQUENCY),
                _cgs(ROBOT_MEAN_CHORD),
                _positive(ROBOT_OIL_VISCOSITY, "viscosity"),
            )
        )
    return Outcome(
        "report",
        {
            "fly_geometry_printed": int(fly_geometry),
            "robot_frequency_printed": int(robot_frequency),
            "fly_reynolds_number": fly,
            "robot_reynolds_number": robot,
        },
    )
