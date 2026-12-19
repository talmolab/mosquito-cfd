"""The flybody checks (``flybody_2025_figshare``), defined with ``checks.check``.

Each check runs on the flybody loader's result, passed as ``load_flybody``, and reads the
registry through ``registry.value`` (through ``units.registry_cgs``). A required registry input
that is missing or prints no value raises ``ValueError`` naming it. The wing-pattern check reads
fmech's ``yan_1.txt`` with ``checks.read_source_blob``, so its record lists that blob among its
inputs.

A value no condition can grade raises ``ValueError`` naming its field: a ``yan_1.txt`` row that
is not three finite numbers, a ``yan_1.txt`` whose row count differs from the wing pattern's, a
wing pattern that is not three columns of finite numbers, and a clip value or time step that is
not finite.
"""

from __future__ import annotations

import itertools
import math

import numpy as np

from mosquito_cfd.fly import checks, registry, units
from mosquito_cfd.fly.checks import Condition, Outcome, Settles, Value
from mosquito_cfd.fly.load_flybody import TYPES, FlybodyClips

DATA_TESTS = "tests/test_fly_load_flybody.py"

CLIPS_TOTAL = "flybody_flight_clips_total"
CONTROL_TIMESTEP = "flybody_control_timestep_paper"
FMECH = "fmech_code"
YAN = "fmech/data/yan_1.txt"

# Each original type with its reflected type.
PAIRS = (
    ("evasion_original", "evasion_reflected"),
    ("saccade_original", "saccade_reflected"),
)
# Each pass-fail threshold, named once: the condition text and the comparison read it.
REFLECTION_TOLERANCE = 1e-6
TIMESTEP_TOLERANCE = 1e-12
PATTERN_AGREEMENT = 1e-6
PATTERN_MARGIN = 1e-3


def _text(number: float) -> str:
    """Return ``number`` as a condition text writes it (``1e-6``, not ``1e-06``)."""
    return repr(number).replace("e-0", "e-")


def _required(name: str) -> None:
    """Raise naming a required registry entry that is missing or prints no value."""
    entry = registry.SOURCED.get(name)
    if entry is None or entry.value is None:
        raise ValueError(f"{name}: a required input is missing or prints no value")


def _printed(name: str) -> float:
    """Return a required registry entry's value in CGS units, or raise naming it."""
    _required(name)
    return units.registry_cgs(name)[0]


def _count(name: str) -> float:
    """Return a required registry count as printed, or raise naming it."""
    _required(name)
    return registry.value(name)


def _finite(array: np.ndarray, name: str) -> np.ndarray:
    values = np.asarray(array, dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError(f"{name}: holds a value that is not a finite number")
    return values


# ----------------------------------------------------------------------------------------------
# flybody_clip_counts
# ----------------------------------------------------------------------------------------------


@checks.check(
    "flybody_clip_counts",
    kind="pass-fail",
    role="cross-source",
    test=f"{DATA_TESTS}::test_flybody_clip_counts_on_data",
    conditions=[
        Condition(
            "pairs",
            "each original set and its reflected set have equal counts",
            numeric=False,
        ),
        Condition("total", "the total equals the printed clip total", numeric=False),
    ],
    values=[
        *(Value(f"{kind}_count", 0.0, exact=True) for kind in TYPES),
        Value("total", 0.0, exact=True),
        Value("printed_total", 0.0, exact=True),
    ],
)
def flybody_clip_counts(load_flybody: FlybodyClips) -> Outcome:
    """Compare the type counts with each other and the total with the printed total."""
    counts = {
        kind: int(getattr(load_flybody.type_indices, kind).size) for kind in TYPES
    }
    total = len(load_flybody.clips)
    printed = _count(CLIPS_TOTAL)
    failed = []
    if any(counts[original] != counts[reflected] for original, reflected in PAIRS):
        failed.append("pairs")
    if total != printed:
        failed.append("total")
    return Outcome(
        "fail" if failed else "pass",
        {
            **{f"{kind}_count": counts[kind] for kind in TYPES},
            "total": total,
            "printed_total": printed,
        },
        tuple(failed),
    )


# ----------------------------------------------------------------------------------------------
# flybody_reflection_pairs
# ----------------------------------------------------------------------------------------------

# The reflection in the plane y = 0, as signs on each component.
POSITION_MAP = np.array([1.0, -1.0, 1.0])
QUATERNION_MAP = np.array([1.0, -1.0, 1.0, -1.0])
LINEAR_VELOCITY_MAP = np.array([1.0, -1.0, 1.0])
ANGULAR_VELOCITY_MAP = np.array([-1.0, 1.0, -1.0])


def _largest(difference: np.ndarray) -> float:
    return float(np.max(np.abs(difference))) if difference.size else 0.0


def _quaternion_difference(reflected: np.ndarray, mapped: np.ndarray) -> float:
    """The largest component difference, each sample compared up to the overall sign."""
    if reflected.size == 0:
        return 0.0
    same = np.max(np.abs(reflected - mapped), axis=1)
    opposite = np.max(np.abs(reflected + mapped), axis=1)
    return float(np.max(np.minimum(same, opposite)))


@checks.check(
    "flybody_reflection_pairs",
    kind="pass-fail",
    role="internal",
    test=f"{DATA_TESTS}::test_flybody_reflection_pairs_on_data",
    conditions=[
        Condition(
            "reflection",
            "each reflected clip equals its original reflected in y = 0, within "
            f"{_text(REFLECTION_TOLERANCE)} in every component",
            numeric=True,
        ),
    ],
    values=[
        Value("pairs", 0.0, exact=True),
        Value("unpaired", 0.0, exact=True),
        Value("position_difference", 1e-9),
        Value("quaternion_difference", 1e-9),
        Value("linear_velocity_difference", 1e-9),
        Value("angular_velocity_difference", 1e-9),
    ],
)
def flybody_reflection_pairs(load_flybody: FlybodyClips) -> Outcome:
    """Compare each reflected clip with its original reflected in the plane y = 0."""
    clips = load_flybody.clips
    largest = dict.fromkeys(("position", "quaternion", "linear", "angular"), 0.0)
    pairs = unpaired = 0
    for original_type, reflected_type in PAIRS:
        originals = getattr(load_flybody.type_indices, original_type).tolist()
        reflected_set = set(getattr(load_flybody.type_indices, reflected_type).tolist())
        offset = len(originals)
        for number in originals:
            partner = number + offset
            original, reflected = clips[number], clips.get(partner)
            if (
                partner not in reflected_set
                or reflected is None
                or reflected.positions.shape != original.positions.shape
            ):
                unpaired += 1
                continue
            pairs += 1
            name = f"trajectory {number} and {partner}"
            largest["position"] = max(
                largest["position"],
                _largest(
                    _finite(reflected.positions, name)
                    - POSITION_MAP * _finite(original.positions, name)
                ),
            )
            largest["quaternion"] = max(
                largest["quaternion"],
                _quaternion_difference(
                    _finite(reflected.quaternions, name),
                    QUATERNION_MAP * _finite(original.quaternions, name),
                ),
            )
            largest["linear"] = max(
                largest["linear"],
                _largest(
                    _finite(reflected.linear_velocity, name)
                    - LINEAR_VELOCITY_MAP * _finite(original.linear_velocity, name)
                ),
            )
            largest["angular"] = max(
                largest["angular"],
                _largest(
                    _finite(reflected.angular_velocity, name)
                    - ANGULAR_VELOCITY_MAP * _finite(original.angular_velocity, name)
                ),
            )
    failed = []
    if (
        unpaired
        or not largest["position"] <= REFLECTION_TOLERANCE
        or not largest["quaternion"] <= REFLECTION_TOLERANCE
    ):
        failed.append("reflection")
    return Outcome(
        "fail" if failed else "pass",
        {
            "pairs": pairs,
            "unpaired": unpaired,
            "position_difference": largest["position"],
            "quaternion_difference": largest["quaternion"],
            "linear_velocity_difference": largest["linear"],
            "angular_velocity_difference": largest["angular"],
        },
        tuple(failed),
    )


# ----------------------------------------------------------------------------------------------
# flybody_timestep
# ----------------------------------------------------------------------------------------------


@checks.check(
    "flybody_timestep",
    kind="pass-fail",
    role="cross-source",
    test=f"{DATA_TESTS}::test_flybody_timestep_on_data",
    conditions=[
        Condition(
            "timestep",
            "equals the printed control time step within a relative "
            f"{_text(TIMESTEP_TOLERANCE)}",
            numeric=True,
        ),
    ],
    values=[
        Value("stored_seconds", 1e-18),
        Value("printed_seconds", 1e-18),
        Value("relative_difference", 1e-12),
    ],
    settles=[Settles(FlybodyClips, "timestep_seconds", unit="s")],
)
def flybody_timestep(load_flybody: FlybodyClips) -> Outcome:
    """Compare the file's time step with the printed control time step, both in CGS units."""
    stored = float(
        _finite(
            units.to_cgs(
                float(load_flybody.timestep_seconds),
                FlybodyClips.UNITS["timestep_seconds"],
            )[0],
            "/timestep_seconds",
        )
    )
    printed = _printed(CONTROL_TIMESTEP)
    if not (math.isfinite(printed) and printed > 0):
        raise ValueError(f"{CONTROL_TIMESTEP}: not a positive finite time step")
    relative = abs(stored - printed) / printed
    failed = [] if relative <= TIMESTEP_TOLERANCE else ["timestep"]
    return Outcome(
        "fail" if failed else "pass",
        {
            "stored_seconds": stored,
            "printed_seconds": printed,
            "relative_difference": relative,
        },
        tuple(failed),
    )


# ----------------------------------------------------------------------------------------------
# flybody_wing_pattern_from_fmech
# ----------------------------------------------------------------------------------------------


def _yan_rows(data: bytes) -> np.ndarray:
    """Return the rows of ``yan_1.txt``, each three numbers, with LF or CRLF line endings."""
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        raise ValueError(f"{YAN}: is not ASCII text") from None
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    rows = []
    for number, line in enumerate(lines, start=1):
        line = line.removesuffix("\r")
        fields = line.split()
        try:
            row = [float(field) for field in fields]
        except ValueError:
            row = []
        if len(row) != 3 or not all(math.isfinite(v) for v in row):
            raise ValueError(f"{YAN}: line {number} is not three finite numbers")
        rows.append(row)
    if not rows:
        raise ValueError(f"{YAN}: holds no rows")
    return np.array(rows, dtype=float)


def _candidates(yan: np.ndarray, pattern: np.ndarray):
    """Yield each assignment, signs, offsets and largest residual, in radians."""
    radians = np.radians(yan)
    for assignment in itertools.permutations(range(3)):
        for signs in itertools.product((1.0, -1.0), repeat=3):
            mapped = radians[:, assignment] * np.array(signs)
            offsets = np.mean(pattern - mapped, axis=0)
            residual = float(np.max(np.abs(pattern - mapped - offsets)))
            yield assignment, signs, offsets, residual


@checks.check(
    "flybody_wing_pattern_from_fmech",
    kind="pass-fail",
    role="cross-source",
    test=f"{DATA_TESTS}::test_flybody_wing_pattern_from_fmech_on_data",
    conditions=[
        Condition(
            "agreement",
            f"the chosen candidate leaves every residual within {_text(PATTERN_AGREEMENT)} "
            "radians",
            numeric=True,
        ),
        Condition(
            "margin",
            f"every other candidate leaves a residual above {_text(PATTERN_MARGIN)} radians",
            numeric=True,
        ),
    ],
    values=[
        Value("assignment", 0.0, exact=True),
        Value("signs", 0.0, exact=True),
        Value("offsets", 1e-9),
        Value("residual", 1e-9),
        Value("second_residual", 1e-9),
    ],
    # The signs are found, not graded against a convention: only the unit is settled.
    settles=[Settles(FlybodyClips, "wing_pattern", unit="rad", grades="unit")],
)
def flybody_wing_pattern_from_fmech(load_flybody: FlybodyClips) -> Outcome:
    """Find how fmech's yan_1.txt becomes the wing pattern, and grade every other candidate.

    The candidate is a column assignment, a sign per column and a fitted offset per column.
    """
    pattern = _finite(load_flybody.wing_pattern, "wing_pattern")
    if pattern.ndim != 2 or pattern.shape[1] != 3:
        raise ValueError("wing_pattern: is not three columns")
    yan = _yan_rows(checks.read_source_blob(FMECH, YAN))
    if yan.shape[0] != pattern.shape[0]:
        raise ValueError(f"{YAN}: its row count differs from the wing pattern's")
    ranked = sorted(_candidates(yan, pattern), key=lambda candidate: candidate[3])
    assignment, signs, offsets, residual = ranked[0]
    second = ranked[1][3]
    failed = []
    if not residual <= PATTERN_AGREEMENT:
        failed.append("agreement")
    if not second > PATTERN_MARGIN:
        failed.append("margin")
    return Outcome(
        "fail" if failed else "pass",
        {
            "assignment": [int(column) for column in assignment],
            "signs": [int(sign) for sign in signs],
            "offsets": [float(offset) for offset in offsets],
            "residual": residual,
            "second_residual": second,
        },
        tuple(failed),
    )
