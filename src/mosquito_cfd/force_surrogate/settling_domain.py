"""The coarse-grid domain study of settling (OpenSpec change ``add-settling-domain-check``, #204).

#192's settling check (:mod:`.settling`) found that coarse ``s55_f115_p30`` does not settle in
8 beats, in an 8x4x8 box whose lower wall is 4 units below the hinge. This study runs the three
configurations for 12 beats in that box (``current``), in a 16x8x24 box (``large``) and, for
``s55`` only, in an 8x4x24 box (``zonly``), and decides with a pre-registered rule whether to
regenerate the corpora and in which box.

This module is **gated**: every study run record pins its bytes, with the study's
``PREREGISTRATION.md`` and ``generate_decks.py``. It holds the study constants, the outcome rule
and its beat-12 domain difference, control C5, record building and validation, and study
precedence. Reported diagnostics live in the ungated :mod:`.settling_domain_report`.

:mod:`.settling` is reused unchanged: it is pinned by #192's records.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from mosquito_cfd.force_surrogate.settling import SETTLED_TOLERANCE

# --------------------------------------------------------------------------- constants
# Pinned to the constants block of examples/settling_check_domain/PREREGISTRATION.md by a test.

N_WINGBEATS = 12  # beats per long run
FRAMES_PER_BEAT = 20  # time-triggered plotfiles per beat
C5_BEATS = 8  # beats compared with #192's runs (C5)
DOMAIN_DIFFERENCE_BEAT = 12  # the beat of the row-4 domain difference
# Wake-front depths below the hinge; each lands on a cell centre for a hinge at a whole number
# of cells. Only the depths inside a domain are used.
WAKE_DEPTHS = (0.9375, 1.9375, 2.9375, 3.4375, 5.9375, 9.9375, 13.9375, 17.4375)
# The depth whose last-beat mean flux is the reference.
WAKE_REF_DEPTH = 0.9375
# Arrival is the first frame whose flux reaches this fraction of the reference.
WAKE_ARRIVAL_FRACTION = 0.5
# A large run whose front reaches this depth before beat 12 is flagged.
WAKE_FLAG_DEPTH = 13.9375

STUDY_CONSTANT_NAMES = (
    "N_WINGBEATS",
    "FRAMES_PER_BEAT",
    "C5_BEATS",
    "DOMAIN_DIFFERENCE_BEAT",
    "WAKE_DEPTHS",
    "WAKE_REF_DEPTH",
    "WAKE_ARRIVAL_FRACTION",
    "WAKE_FLAG_DEPTH",
)

# The beat-12 domain-difference tolerance of rule row 4 is #192's, not a copy.
DOMAIN_TOLERANCE = SETTLED_TOLERANCE

DX = 0.125  # cell size on every axis, in every domain
CONFIGS = ("s35_f085_p30", "s45_f100_p30", "s55_f115_p30")
HEADLINE_CONFIG = "s55_f115_p30"

STUDY_DIR = "examples/settling_check_domain"
STUDY_PREREGISTRATION = f"{STUDY_DIR}/PREREGISTRATION.md"
SETTLING_DOMAIN_PY = "src/mosquito_cfd/force_surrogate/settling_domain.py"
# Files whose bytes every study record pins (repository-relative), in addition to #192's.
STUDY_GATED_FILES = (
    STUDY_PREREGISTRATION,
    f"{STUDY_DIR}/generate_decks.py",
    SETTLING_DOMAIN_PY,
)


def is_cell_centre(z: float, *, dx: float = DX) -> bool:
    """Whether ``z`` is a cell centre (``(k + 1/2) dx``) of a grid starting at 0."""
    k = z / dx - 0.5
    return abs(k - round(k)) < 1e-9


# --------------------------------------------------------------------------- rule rows


@dataclass(frozen=True)
class RuleRow:
    """One row of the pre-registered outcome table (the first matching row wins)."""

    number: int
    condition: str
    action: str


STOP = "stop"
KEEP = "keep_two_beat_corpora"
REGENERATE_CURRENT = "regenerate_current_domain_needs_cost_approval"
REGENERATE_LARGE = "regenerate_large_domain_needs_cost_approval"

RULE_ROWS = (
    RuleRow(1, "report_incomplete_or_precedence_failed", STOP),
    RuleRow(2, "deciding_run_noisy", STOP),
    RuleRow(3, "confinement_assisted", KEEP),
    RuleRow(4, "every_current_settles_within_domain_tolerance", REGENERATE_CURRENT),
    RuleRow(5, "every_large_settles", REGENERATE_LARGE),
    RuleRow(6, "otherwise", KEEP),
)

# --------------------------------------------------------------------------- blocks

_CONSTANTS_START = "<!-- domain-constants:start -->"
_CONSTANTS_END = "<!-- domain-constants:end -->"
_RULE_START = "<!-- domain-rule:start -->"
_RULE_END = "<!-- domain-rule:end -->"
_NUMBER = r"[0-9.eE+-]+"
_CONSTANT_LINE = re.compile(rf"^([A-Z0-9_]+)\s*=\s*({_NUMBER}(?:\s*,\s*{_NUMBER})*)$")


def _block(path: Path | str, start: str, end: str) -> list[str]:
    """The non-blank, non-fence lines between ``start`` and ``end`` (each exactly once)."""
    text = Path(path).read_text(encoding="utf-8")
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"{path}: expected exactly one {start} and one {end}")
    body = text.split(start, 1)[1].split(end, 1)[0]
    return [
        line.strip()
        for line in body.splitlines()
        if line.strip() and not line.strip().startswith("```")
    ]


def read_study_constants(path: Path | str) -> dict[str, float | tuple[float, ...]]:
    """Parse the study's constants block: ``NAME = value`` or ``NAME = v1, v2, ...`` per line.

    Raises:
        ValueError: If an anchor is missing or repeated, a line is not an assignment, or a name
            repeats.
    """
    values: dict[str, float | tuple[float, ...]] = {}
    for line in _block(path, _CONSTANTS_START, _CONSTANTS_END):
        match = _CONSTANT_LINE.match(line)
        if match is None:
            raise ValueError(
                f"{path}: not a NAME = value line in the constants block: {line!r}"
            )
        name, raw = match.group(1), match.group(2)
        if name in values:
            raise ValueError(f"{path}: {name} appears twice in the constants block")
        parts = [float(p) for p in raw.split(",")]
        values[name] = tuple(parts) if "," in raw else parts[0]
    return values


def _module_constants() -> dict[str, float | tuple[float, ...]]:
    out: dict[str, float | tuple[float, ...]] = {}
    for name in STUDY_CONSTANT_NAMES:
        value = globals()[name]
        out[name] = (
            tuple(float(v) for v in value) if isinstance(value, tuple) else float(value)
        )
    return out


def study_constants_mismatches(declared: Mapping[str, object]) -> list[str]:
    """Differences between the pre-registered study constants and this module's."""
    current = _module_constants()
    out = []
    for name, value in current.items():
        if name not in declared:
            out.append(f"{name}: missing from the preregistration")
        elif declared[name] != value:
            out.append(
                f"{name}: preregistered {declared[name]!r}, settling_domain.py {value!r}"
            )
    for name in sorted(set(declared) - set(current)):
        out.append(f"{name}: preregistered but not a study constant")
    return out


def read_rule_table(path: Path | str) -> list[RuleRow]:
    """Parse the outcome-table block: one ``number | condition | action`` row per line.

    Raises:
        ValueError: If an anchor is missing or repeated, or a row is malformed.
    """
    rows = []
    for line in _block(path, _RULE_START, _RULE_END):
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 3 or not parts[0].isdigit() or not all(parts):
            raise ValueError(
                f"{path}: not a 'number | condition | action' row: {line!r}"
            )
        rows.append(RuleRow(int(parts[0]), parts[1], parts[2]))
    return rows


def rule_table_mismatches(declared: list[RuleRow]) -> list[str]:
    """Rows where the pre-registered table and :data:`RULE_ROWS` differ, in order."""
    out = []
    for i in range(max(len(declared), len(RULE_ROWS))):
        want = declared[i] if i < len(declared) else None
        have = RULE_ROWS[i] if i < len(RULE_ROWS) else None
        if want != have:
            out.append(f"row {i + 1}: preregistered {want}, settling_domain.py {have}")
    return out
