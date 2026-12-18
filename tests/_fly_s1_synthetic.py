"""Synthetic Database S1 results and registries for the Database S1 checks' tests.

Every number is made up. A synthetic result is a ``SimpleNamespace`` holding only the fields the
checks read, in the loader's layout: robot traces padded with trailing NaN rows, the steady
column of the ``ForceModulations`` series not the first, and the fly sequences on a common time
grid. A synthetic registry is a copy of ``registry.SOURCED`` with the entries the checks read
replaced, and the Table S1 entries replaced by a synthetic series; the case runner and the tests
put it in place of ``registry.SOURCED`` while a check runs.

The scoring helpers here restate the ``s1_fly_wing_angles`` rule independently of the check, for
building cases at a chosen score and for the scenario that compares the recorded scores.
"""

from __future__ import annotations

import dataclasses
import itertools
import math
from collections.abc import Mapping
from types import SimpleNamespace

import numpy as np

from mosquito_cfd.fly import registry

TABLE_PREFIX = "muijres_2014_table_s1_steady_"

FPS = 1250.0
FREQUENCY = 12.5  # so the printed wingbeat is 100 samples long
SPREAD = 0.25
PERIOD = round(FPS / FREQUENCY)
RADIANS = 180 / math.pi
PITCH_OFFSET = 90.0

ROBOT_SAMPLES = 40
STEADY_COLUMN = 1
FORCE_LEVELS = (0.5, 1.0, 1.5)
WEIGHT = 0.97

# Each series: (a_0 ... a_N, b_1 ... b_N), in degrees. The stroke's second and fourth harmonics
# move its minimum off half a beat from its maximum; deviation and rotation hold odd and even
# harmonics and a mean.
SERIES = {
    "stroke": ((5.0, 60.0, 9.0, 0.0, 4.0), (12.0, -7.0, 0.0, 3.0)),
    "deviation": ((4.0, 3.0, 5.0, 1.5), (-2.0, 4.0, -1.0)),
    "rotation": ((8.0, -40.0, 6.0, 2.0), (15.0, -3.0, 1.0)),
}

# How each wing stores its angles: k (1 for degrees, RADIANS for radians), the sign of each angle
# and the pitch offset, read as s × (k × v − o).
CORRECT = {
    "k": 1.0,
    "signs": {"stroke": 1, "dev": 1, "pitch": 1},
    "offset": PITCH_OFFSET,
}
FLY_ANGLES = (("stroke", "stroke"), ("dev", "deviation"), ("pitch", "rotation"))


# ----------------------------------------------------------------------------------------------
# Series
# ----------------------------------------------------------------------------------------------


def evaluate(series: tuple, phases: np.ndarray) -> np.ndarray:
    """Evaluate one series at the phases ``τ``, harmonic ``n`` at phase ``2πnτ``."""
    a, b = series
    value = np.full(np.shape(phases), a[0], dtype=float)
    for order in range(1, len(a)):
        value = value + a[order] * np.cos(2 * math.pi * order * phases)
        value = value + b[order - 1] * np.sin(2 * math.pi * order * phases)
    return value


def extremes(series: Mapping[str, tuple]) -> dict[str, float]:
    """Return the phases of the stroke's maximum and minimum on a grid of 10000 phases."""
    grid = np.arange(10000) / 10000
    stroke = evaluate(series["stroke"], grid)
    return {
        "max": float(grid[np.argmax(stroke)]),
        "min": float(grid[np.argmin(stroke)]),
    }


def odd_only(series: tuple) -> tuple:
    """Return the series with its mean and even harmonics removed."""
    a, b = series
    keep = [order % 2 == 1 for order in range(len(a))]
    return (
        tuple(value if keep[i] else 0.0 for i, value in enumerate(a)),
        tuple(value if keep[i + 1] else 0.0 for i, value in enumerate(b)),
    )


def scaled_even(series: tuple, scale: float) -> tuple:
    """Return the series with its mean and even harmonics scaled by ``scale``."""
    a, b = series
    return (
        tuple(value if i % 2 else scale * value for i, value in enumerate(a)),
        tuple(value if (i + 1) % 2 else scale * value for i, value in enumerate(b)),
    )


# ----------------------------------------------------------------------------------------------
# Registries
# ----------------------------------------------------------------------------------------------


def _replaced(base: str, /, **changes) -> registry.FlyValue:
    return dataclasses.replace(registry.SOURCED[base], **changes)


def table_entries(series: Mapping[str, tuple]) -> dict[str, registry.FlyValue]:
    """Return synthetic Table S1 entries holding ``series``."""
    entries = {}
    for angle, (a, b) in series.items():
        for column, values, first in (("a", a, 0), ("b", b, 1)):
            for offset, value in enumerate(values):
                name = f"{TABLE_PREFIX}{angle}_{column}{offset + first}"
                base = f"{TABLE_PREFIX}stroke_{column}{first}"
                entries[name] = _replaced(
                    base,
                    name=name,
                    value=float(value),
                    quote=f"{float(value)!r}",
                    element=None,
                    list_start=None,
                    of_length=None,
                )
    return entries


def sourced(
    series: Mapping[str, tuple] | None = None,
    drop: tuple[str, ...] = (),
    **changes: Mapping[str, object],
) -> dict[str, registry.FlyValue]:
    """Return a synthetic registry.

    Args:
        series: The Table S1 series; ``SERIES`` when omitted.
        drop: Names to leave out.
        changes: For each name, the fields to replace (a name the registry lacks is made from
            the entry its ``base`` field names).
    """
    entries = {
        name: entry
        for name, entry in registry.SOURCED.items()
        if not name.startswith(TABLE_PREFIX)
    }
    entries.update(table_entries(SERIES if series is None else series))
    defaults = {
        "muijres_2014_frame_rate": {
            "value": 1250,
            "quote": "at 1250 frames-per-second",
            "element": None,
        },
        "muijres_2014_animal_wingbeat_frequency": {
            "value": FREQUENCY,
            "spread": SPREAD,
            "quote": f"at {FREQUENCY} ± {SPREAD} Hz",
        },
        "muijres_2014_robot_steady_force_weight": {"value": 97, "quote": "97%"},
        "muijres_2014_animal_body_pitch": {"value": 40.0, "quote": "40.0°"},
        "muijres_2014_animal_roll_inertia_normalised": {"value": 1.65, "quote": "1.65"},
        "muijres_2014_animal_pitch_inertia_normalised": {"value": 2.3, "quote": "2.3"},
        "elzinga_2012_robot_wing_length": {"value": 300, "quote": "300 mm"},
        "elzinga_2012_robot_mean_chord": {"value": 80, "quote": "80 mm"},
        "elzinga_2012_robot_oil_kinematic_viscosity": {"value": 90, "quote": "90 cSt"},
        "elzinga_2012_robot_flapping_frequency": {"value": 0.25, "quote": "0.25 Hz"},
        "elzinga_2012_robot_stroke_amplitude": {"value": 150, "quote": "150°"},
        "elzinga_2012_robot_reynolds_number": {"value": 120, "quote": "120"},
    }
    for name, fields in {**defaults, **changes}.items():
        fields = dict(fields)
        base = fields.pop("base", name)
        entries[name] = _replaced(base, name=name, **fields)
    for name in drop:
        entries.pop(name, None)
    return entries


# Both operating-point branches printed: made-up fly geometry, air and a 2014 robot frequency.
BOTH_BRANCHES = {
    "muijres_2014_animal_wing_length": {"value": 2.5, "quote": "2.5 mm", "note": ""},
    "muijres_2014_animal_mean_chord": {
        "base": "muijres_2014_animal_wing_length",
        "quantity": "wing_mean_chord",
        "value": 0.8,
        "quote": "0.8 mm",
        "note": "",
    },
    "muijres_2014_animal_stroke_amplitude": {"value": 136, "quote": "136°", "note": ""},
    "muijres_2014_animal_air_kinematic_viscosity": {
        "value": 1.5e-5,
        "quote": "0.000015 m^2/s",
        "note": "",
    },
    "muijres_2014_robot_flapping_frequency": {
        "value": 0.2,
        "quote": "0.2 Hz",
        "note": "",
    },
}


# ----------------------------------------------------------------------------------------------
# Robot traces
# ----------------------------------------------------------------------------------------------


def padded(columns: list[np.ndarray], rows: int | None = None) -> np.ndarray:
    """Stack 1-d columns of unequal lengths, padding each with trailing NaN rows."""
    rows = max(c.size for c in columns) + 4 if rows is None else rows
    out = np.full((rows, len(columns)), np.nan)
    for j, column in enumerate(columns):
        out[: column.size, j] = column
    return out


def robot_force(
    frequency: float = FREQUENCY,
    force_norm: tuple[float, ...] = FORCE_LEVELS,
    weight: float = WEIGHT,
    angles: Mapping[str, np.ndarray] | None = None,
    series: Mapping[str, tuple] | None = None,
) -> SimpleNamespace:
    """Return a ``ForceModulations`` record whose steady column is column 1.

    The steady trace is one wingbeat of ``ROBOT_SAMPLES`` samples at ``frequency``; its
    ``Fz_norm_all`` has stroke mean ``-weight``, and its angles are the Table S1 series with the
    deviation stored with its sign reversed. The other columns hold other lengths and values.
    """
    n = ROBOT_SAMPLES
    phases = np.arange(n) / n
    series = SERIES if series is None else series
    if angles is None:
        angles = {
            "stroke": evaluate(series["stroke"], phases),
            "deviation": -evaluate(series["deviation"], phases),
            "rotation": evaluate(series["rotation"], phases),
        }
    wave = np.sin(2 * math.pi * phases)
    fz = [
        -0.4 + 0.2 * np.cos(2 * math.pi * np.arange(n + 4) / (n + 4)),
        -weight + 0.3 * wave,
        -1.6 + 0.1 * np.sin(2 * math.pi * np.arange(n - 4) / (n - 4)),
    ]
    other = np.linspace(-30.0, 30.0, n)
    return SimpleNamespace(
        force_norm=np.asarray(force_norm, dtype=float),
        t_NOfreq=np.arange(n) / (n * frequency),
        Fz_norm_all=padded(fz),
        **{
            name: np.stack([other + 7.0, values, other - 11.0], axis=1)
            for name, values in angles.items()
        },
    )


def frequency_series(
    means: Mapping[str, list[float]],
    lengths: tuple[int, ...] = (12, 6, 4),
    steady: int = 12,
    spacing: float = 0.25,
    noise: Mapping[str, list[np.ndarray]] | None = None,
) -> SimpleNamespace:
    """Return a ``ForceModulations`` record holding a frequency series.

    Level ``j`` is one wingbeat of ``lengths[j]`` samples, padded with trailing NaN; each
    component's trace in it is its stroke mean, plus the zero-mean ``noise`` when given.
    """
    traces = {}
    for component, values in means.items():
        columns = []
        for j, (length, mean) in enumerate(zip(lengths, values, strict=True)):
            column = np.full(length, float(mean))
            if noise is not None:
                column = column + noise[component][j]
            columns.append(column)
        traces[f"{component}_norm_freq"] = padded(columns, max(lengths) + 3)
    return SimpleNamespace(
        t_NOfreq=np.arange(steady) * spacing,
        t_INCfreq=padded([np.arange(n) * spacing for n in lengths], max(lengths) + 3),
        **traces,
    )


def torque_series(
    torque: str, level: str, slope: float, accelerations: tuple[float, ...]
) -> SimpleNamespace:
    """Return a roll or pitch record whose stroke-mean torque is ``slope`` × the acceleration."""
    n = ROBOT_SAMPLES
    wave = np.sin(2 * math.pi * np.arange(n) / n)
    columns = [slope * a + 0.2 * wave for a in accelerations]
    return SimpleNamespace(
        t=np.arange(n) / 1000.0,
        **{torque: np.stack(columns, axis=1)},
        **{level: np.asarray(accelerations, dtype=float)},
    )


# ----------------------------------------------------------------------------------------------
# Fly sequences
# ----------------------------------------------------------------------------------------------


def stored(
    series: Mapping[str, tuple], phases: np.ndarray, store: Mapping
) -> dict[str, np.ndarray]:
    """Return one wing's three stored angles at the phases, by the storage ``store``."""
    out = {}
    for name, table in FLY_ANGLES:
        reference = evaluate(series[table], phases)
        offset = store["offset"] if name == "pitch" else 0.0
        scale = store.get("scale", {}).get(name, 1.0)
        out[name] = (store["signs"][name] * scale * reference + offset) / store["k"]
    return out


def wing_phases(
    durations: tuple[int, ...], origin: float, lead: int = 60, tail: int = 60
) -> np.ndarray:
    """Return the phase at each sample: a lead-in, whole wingbeats of ``durations``, a tail."""
    phases = [origin + (PERIOD - lead + i) / PERIOD for i in range(lead)]
    for duration in durations:
        phases += [origin + i / duration for i in range(duration)]
    phases += [origin + i / PERIOD for i in range(tail)]
    return np.asarray(phases)


def sequence(
    durations: tuple[int, ...],
    *,
    series: Mapping[str, tuple] | None = None,
    stores: Mapping[str, Mapping] | None = None,
    wing_start: int = 3,
    lead: int = 60,
    tail: int = 60,
    body_start: int = 2,
    samples: int = 700,
    pitch: float = 40.0,
) -> SimpleNamespace:
    """Return one fly sequence: wingbeats starting at the stroke maximum, and a pitched body."""
    series = SERIES if series is None else series
    stores = {"L": CORRECT, "R": CORRECT} if stores is None else stores
    phases = wing_phases(durations, extremes(series)["max"], lead, tail)
    angles = {}
    for side, store in stores.items():
        for name, values in stored(series, phases, store).items():
            angles[f"{name}_{side}"] = values
    count = samples - body_start - 5
    return SimpleNamespace(
        wing_start=np.array(wing_start),
        body_start=np.array(body_start),
        pos=np.zeros((count, 3)),
        qbody=pitched(np.full(count, pitch)),
        **angles,
    )


def pitched(elevation: np.ndarray, scalar_first: bool = False) -> np.ndarray:
    """Return scalar-last quaternions turning the body x axis up by ``elevation`` degrees."""
    half = np.radians(elevation) / 2
    zeros = np.zeros_like(half)
    # A rotation about y by −elevation lifts the x axis by elevation.
    x, y, z, w = zeros, -np.sin(half), zeros, np.cos(half)
    columns = (w, x, y, z) if scalar_first else (x, y, z, w)
    return np.stack(columns, axis=1)


def teta(samples: int, stimulus: int | None) -> np.ndarray:
    """Return a stimulus angle that rises from ``stimulus`` on, or never when ``None``."""
    values = np.full(samples, 5.0)
    if stimulus is not None:
        values[stimulus:] = 5.0 + np.arange(1, samples - stimulus + 1)
    return values


def result(
    sequences: list[SimpleNamespace] | None = None,
    stimuli: list[int | None] | None = None,
    *,
    fps: float = FPS,
    samples: int = 700,
    force: SimpleNamespace | None = None,
    roll: SimpleNamespace | None = None,
    pitch: SimpleNamespace | None = None,
) -> SimpleNamespace:
    """Return a synthetic Database S1 result."""
    if sequences is None:
        sequences = [
            sequence((96, 104, 100, 98, 102)),
            sequence((102, 97, 100, 103, 99), wing_start=7),
        ]
        stimuli = [600, 620]
    return SimpleNamespace(
        settings=SimpleNamespace(
            fps=np.array(fps), Lwing=np.array(0.0021), Mfly=np.array(1.3e-6)
        ),
        t=np.arange(samples) / fps,
        sequences=dict(enumerate(sequences)),
        teta=np.stack([teta(samples, s) for s in stimuli], axis=1),
        force=robot_force() if force is None else force,
        roll=torque_series("Mx_norm_all", "roll_accel_norm", 0.02, (-20.0, 0.0, 20.0))
        if roll is None
        else roll,
        pitch=torque_series(
            "My_norm_all", "pitch_accel_norm", -0.03, (-15.0, -5.0, 10.0, 25.0)
        )
        if pitch is None
        else pitch,
    )


# ----------------------------------------------------------------------------------------------
# The wing-angle rule, restated for building cases and for the scenario that compares scores
# ----------------------------------------------------------------------------------------------


def candidate_scores(
    mean: Mapping[str, np.ndarray], series: Mapping[str, tuple]
) -> list[tuple[float, dict]]:
    """Return every candidate's score and per-angle scores, best first.

    ``mean`` holds the mean wingbeat of each angle at 100 phases from its start.
    """
    phases = np.arange(100) / 100
    origins = extremes(series)
    out = []
    for start in ("max", "min"):
        reference = {
            name: evaluate(series[table], origins[start] + phases)
            for name, table in FLY_ANGLES
        }
        for k in (1.0, RADIANS):
            for signs in itertools.product((1, -1), repeat=3):
                for offset in (0.0, PITCH_OFFSET):
                    scores = {}
                    for (name, _), sign in zip(FLY_ANGLES, signs, strict=True):
                        o = offset if name == "pitch" else 0.0
                        error = sign * (k * mean[name] - o) - reference[name]
                        scores[name] = math.sqrt(np.mean(error**2)) / math.sqrt(
                            np.mean(reference[name] ** 2)
                        )
                    out.append(
                        (
                            max(scores.values()),
                            {
                                "start": start,
                                "k": k,
                                "signs": signs,
                                "offset": offset,
                                "scores": scores,
                            },
                        )
                    )
    return sorted(out, key=lambda item: item[0])


def ideal_mean(series: Mapping[str, tuple], store: Mapping) -> dict[str, np.ndarray]:
    """Return the mean wingbeat of wingbeats of exactly 100 samples, stored by ``store``."""
    phases = extremes(series)["max"] + np.arange(100) / 100
    return stored(series, phases, store)


def even_scale_for_runner_up(
    target: float, store: Mapping, low: float = 0.0, high: float = 1.0
) -> float:
    """Return the scale of the series' mean and even harmonics that puts the runner-up at
    ``target``, by bisection on the restated rule."""

    def runner_up(scale: float) -> float:
        series = {angle: scaled_even(s, scale) for angle, s in SERIES.items()}
        return candidate_scores(ideal_mean(series, store), series)[1][0]

    if not runner_up(low) < target < runner_up(high):
        raise ValueError("the target runner-up score is outside the bracket")
    for _ in range(80):
        middle = (low + high) / 2
        if runner_up(middle) < target:
            low = middle
        else:
            high = middle
    return (low + high) / 2
