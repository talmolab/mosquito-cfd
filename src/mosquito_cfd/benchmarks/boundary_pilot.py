"""The pre-registered boundary pilot: boxes, gate, decks, metric, verdicts and decision.

OpenSpec change ``decide-boundary-model`` (advances #247, #248). Every flapping-wing deck is
periodic in the span (y) with period 4, and the corpus decks use z slip walls where the validated
demo uses z outflow. This module holds the decision logic of a coarse pilot that measures both
effects against a far-field reference box ``R``, one factor at a time.

This file is **gated**: its SHA-256 is pinned in every pilot run record, together with
``examples/boundary_pilot/PREREGISTRATION.md``, and an edit after the first launch needs a
``deviations.json`` entry. Records, the report and the figure live in the ungated
:mod:`mosquito_cfd.benchmarks.boundary_pilot_report`.

The normative rules are the spec capability ``flapping-wing-boundary-model``; the frozen copy for
the runs is ``PREREGISTRATION.md``. The reasons are in the change's ``design.md``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

# --------------------------------------------------------------------------- constants
# Pre-registered (spec requirement "Pre-registered constants"); pinned to the spec table and
# to PREREGISTRATION.md's boundary-constants block by tests/test_boundary_pilot.py.

TAU_FORCE = 0.02
TAU_MOMENT = 0.02
TAU_VV_NORMAL = 0.05
TAU_VV_CHORD = 0.10
EPS_INFLATION = 3.0
REFERENCE_FRACTION = 0.5
PHASE_START = 0.05
GATE_CELLS = 2
N_BEATS = 4
STEP_HEADROOM = 1.1
R_MARGIN_RATIO = 1.5
K_MIN = 1.42
K_MAX = 6.0
NOISE_GATE_FRACTION = 0.05

PREREGISTERED_NAMES: tuple[str, ...] = (
    "TAU_FORCE",
    "TAU_MOMENT",
    "TAU_VV_NORMAL",
    "TAU_VV_CHORD",
    "EPS_INFLATION",
    "REFERENCE_FRACTION",
    "PHASE_START",
    "GATE_CELLS",
    "N_BEATS",
    "STEP_HEADROOM",
    "R_MARGIN_RATIO",
    "K_MIN",
    "K_MAX",
    "NOISE_GATE_FRACTION",
)

CONSTANTS_BLOCK_START = "<!-- boundary-constants:start -->"
CONSTANTS_BLOCK_END = "<!-- boundary-constants:end -->"
_BLOCK_LINE = re.compile(r"^([A-Z_]+)\s*=\s*([0-9.eE+-]+)$")
_TABLE_ROW = re.compile(r"^\|\s*`([A-Z_]+)`\s*\|\s*([0-9.eE+-]+)\s*\|\s*$")


def preregistered_values() -> dict[str, float]:
    """This module's pre-registered constants, by name."""
    return {name: globals()[name] for name in PREREGISTERED_NAMES}


def _store(found: dict[str, float], name: str, value: str, where: str) -> None:
    if name in found:
        raise ValueError(f"{where}: {name} appears twice")
    found[name] = float(value)


def parse_constants_table(text: str) -> dict[str, float]:
    """The constants of the spec's table: one ``| `NAME` | value |`` row each.

    Raises:
        ValueError: If no row is found, or a name repeats.
    """
    found: dict[str, float] = {}
    for line in text.replace("\r\n", "\n").split("\n"):
        match = _TABLE_ROW.match(line.strip())
        if match:
            _store(found, match.group(1), match.group(2), "constants table")
    if not found:
        raise ValueError("constants table: no constant row found")
    return found


def read_constants_block(text: str) -> dict[str, float]:
    """The constants of ``PREREGISTRATION.md``'s ``boundary-constants`` block.

    The block sits between :data:`CONSTANTS_BLOCK_START` and :data:`CONSTANTS_BLOCK_END` and
    holds one ``NAME = value`` per line; code fences inside it are ignored.

    Raises:
        ValueError: If either anchor is missing or repeated, a line is not ``NAME = value``, a
            name repeats, or the block holds no constant.
    """
    if text.count(CONSTANTS_BLOCK_START) != 1 or text.count(CONSTANTS_BLOCK_END) != 1:
        raise ValueError(
            "expected exactly one boundary-constants block "
            f"({CONSTANTS_BLOCK_START} ... {CONSTANTS_BLOCK_END})"
        )
    body = text.split(CONSTANTS_BLOCK_START, 1)[1].split(CONSTANTS_BLOCK_END, 1)[0]
    found: dict[str, float] = {}
    for line in body.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("```"):
            continue
        match = _BLOCK_LINE.match(stripped)
        if match is None:
            raise ValueError(f"constants block: not a NAME = value line: {line!r}")
        _store(found, match.group(1), match.group(2), "constants block")
    if not found:
        raise ValueError("constants block: no constant found")
    return found


def constants_mismatches(
    spec: Mapping[str, float], preregistration: Mapping[str, float]
) -> list[str]:
    """Every disagreement between the spec, ``PREREGISTRATION.md`` and this module.

    Returns:
        One message per missing, extra or differing constant; empty when all three agree.
    """
    module = preregistered_values()
    sources = {"spec": spec, "PREREGISTRATION.md": preregistration}
    out: list[str] = []
    for label, values in sources.items():
        for name in PREREGISTERED_NAMES:
            if name not in values:
                out.append(f"{name}: missing from {label}")
            elif float(values[name]) != float(module[name]):
                out.append(
                    f"{name}: {label} has {values[name]!r}, boundary_pilot.py has "
                    f"{module[name]!r}"
                )
        for name in sorted(set(values) - set(PREREGISTERED_NAMES)):
            out.append(f"{name}: in {label} but not a pre-registered constant")
    return out
