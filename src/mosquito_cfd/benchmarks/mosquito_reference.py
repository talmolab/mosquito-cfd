"""The pre-registered mosquito reference pilot: run table, decks, peaks and the outcome rule.

OpenSpec change ``add-mosquito-reference-point`` (advances #201, #237, #79), capability
``mosquito-reference-pilot``. The pilot runs the mosquito reference point (``mref``) and the
validated point (``val``) on the decided box at three grid spacings, and asks whether ``mref`` is
resolved at least as well as ``val``, from the fine-grid GCI of the |CF_normal| and |CF_chord|
peaks in two half-strokes.

This file is **gated**: its SHA-256 is pinned in every run record, together with
``examples/mosquito_reference/PREREGISTRATION.md``. Both freeze when the PR that adds them
merges; a later change needs a ``deviations.json`` entry. Records, the report and the decision
block live in the ungated :mod:`mosquito_cfd.benchmarks.mosquito_reference_report`.

The run, probe and kinematics tables are data: every function takes them as arguments and no
function names a run.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from mosquito_cfd.benchmarks.boundary_pilot import ARENA_BYTES
from mosquito_cfd.force_surrogate.constants import (
    MOSQUITO_REF_F_STAR,
    MOSQUITO_REF_NU_STAR,
    MOSQUITO_REF_PHI_AMP_DEG,
    MOSQUITO_REF_PITCH_AMP_DEG,
    VALIDATED_F_STAR,
    VALIDATED_NU_STAR,
    VALIDATED_PHI_AMP_DEG,
    VALIDATED_PITCH_AMP_DEG,
)

# --------------------------------------------------------------------------- constants
# Pre-registered (spec requirement "The pilot is pre-registered"); pinned to PREREGISTRATION.md's
# mref-constants block by tests/test_mosquito_reference_prereg.py, in both directions.

FIXED_DT = 0.00025  # ns.fixed_dt of every run
CFL = 0.6  # ns.cfl of every run (a ceiling; dt binds below |u|max = 75)
STEP_HEADROOM = 1.1  # max_step = ceil(round(STEP_HEADROOM * stop_time / FIXED_DT, 9))
REFINEMENT_RATIO = 2.0  # r of wing_grid_convergence_3grid
GRADED_CENTRES: tuple[float, ...] = (1.5, 2.0)  # τ of the graded half-strokes
BEAT1_CENTRES: tuple[float, ...] = (
    0.5,
    1.0,
)  # τ of the beat-1 half-strokes (report only)
EDGE_MARGIN = 0.02  # beats a peak must keep from each window edge
GCI_FLOOR = 0.05
P_OBS_MIN = 0.5
P_OBS_MAX = 3.0
MAX_PHASE_SHIFT = 0.05  # beats, medium to fine
DT_REL_TOL = 1e-9  # dt_min_interior against FIXED_DT
DIAGNOSTIC_WINDOW: tuple[float, ...] = (
    1.25,
    2.25,
)  # mean, RMS and D window (report only)
HARDWARE_WINDOW_END = 0.1  # the VAL_C_PROBE hardware check uses t < this (report only)

PREREGISTERED_NAMES: tuple[str, ...] = (
    "FIXED_DT",
    "CFL",
    "STEP_HEADROOM",
    "REFINEMENT_RATIO",
    "GRADED_CENTRES",
    "BEAT1_CENTRES",
    "EDGE_MARGIN",
    "GCI_FLOOR",
    "P_OBS_MIN",
    "P_OBS_MAX",
    "MAX_PHASE_SHIFT",
    "DT_REL_TOL",
    "DIAGNOSTIC_WINDOW",
    "HARDWARE_WINDOW_END",
)

CONSTANTS_START = "<!-- mref-constants:start -->"
CONSTANTS_END = "<!-- mref-constants:end -->"
RUNS_START = "<!-- mref-runs:start -->"
RUNS_END = "<!-- mref-runs:end -->"
_VALUES = r"[0-9.eE+-]+(?:\s*,\s*[0-9.eE+-]+)*"
_BLOCK_LINE = re.compile(rf"^([A-Z][A-Z0-9_]*)\s*=\s*({_VALUES})$")
_MODULE = "mosquito_reference.py"
_PREREG = "PREREGISTRATION.md"


def _as_tuple(value: object) -> tuple[float, ...]:
    if isinstance(value, tuple):
        return tuple(float(v) for v in value)
    return (float(value),)  # type: ignore[arg-type]


def preregistered_values() -> dict[str, tuple[float, ...]]:
    """This module's pre-registered constants, by name, each as a tuple of floats."""
    return {name: _as_tuple(globals()[name]) for name in PREREGISTERED_NAMES}


def _marker_region(text: str, start: str, end: str, what: str) -> str:
    """The text strictly between the one ``start`` and the one ``end`` marker.

    Raises:
        ValueError: Unless each marker appears exactly once, start before end.
    """
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"expected exactly one {what} block ({start} ... {end})")
    i, j = text.index(start), text.index(end)
    if j < i:
        raise ValueError(f"the {what} end marker comes before its start marker")
    return text[i + len(start) : j]


def read_constants_block(text: str) -> dict[str, tuple[float, ...]]:
    """The constants of ``PREREGISTRATION.md``'s mref-constants block.

    One ``NAME = value`` or ``NAME = value, value`` per line; blank lines and code fences are
    skipped.

    Raises:
        ValueError: If the markers are missing, repeated or reversed, a line is not
            ``NAME = value``, a name repeats, or the block holds no constant.
    """
    body = _marker_region(text, CONSTANTS_START, CONSTANTS_END, "mref-constants")
    found: dict[str, tuple[float, ...]] = {}
    for line in body.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("```"):
            continue
        match = _BLOCK_LINE.match(stripped)
        if match is None:
            raise ValueError(f"constants block: not a NAME = value line: {line!r}")
        name = match.group(1)
        if name in found:
            raise ValueError(f"constants block: {name} appears twice")
        found[name] = tuple(float(v) for v in match.group(2).split(","))
    if not found:
        raise ValueError("constants block: no constant found")
    return found


def constants_mismatches(block: Mapping[str, tuple[float, ...]]) -> list[str]:
    """Every disagreement between the block and this module, each naming its constant."""
    module = preregistered_values()
    out: list[str] = []
    for name in sorted(set(block) | set(module)):
        if name not in module:
            out.append(f"{name}: in {_PREREG} but not in {_MODULE}")
        elif name not in block:
            out.append(f"{name}: in {_MODULE} but not in {_PREREG}")
        elif tuple(block[name]) != module[name]:
            out.append(
                f"{name}: {_PREREG} has {tuple(block[name])!r}, {_MODULE} has "
                f"{module[name]!r}"
            )
    return out


# --------------------------------------------------------------------------- tables
# Spec requirement "Pilot run matrix". The tables are data; the generator and the grader take
# them as arguments.


@dataclass(frozen=True)
class KinematicsPoint:
    """One kinematics of the pilot: deck amplitudes, f* and ν*."""

    name: str
    phi_amp_deg: float
    f_star: float
    pitch_amp_deg: float
    nu_star: float


@dataclass(frozen=True)
class RunRow:
    """One run: its kinematics, grid spacing, length and host class."""

    name: str
    kinematics: str
    dx: float
    stop_time: float
    host: str


@dataclass(frozen=True)
class ProbeRow:
    """One probe: the run whose deck it shortens, its length, host class and purpose."""

    name: str
    run: str
    stop_time: float
    host: str
    checks: str


KINEMATICS: tuple[KinematicsPoint, ...] = (
    KinematicsPoint(
        "mref",
        MOSQUITO_REF_PHI_AMP_DEG,
        MOSQUITO_REF_F_STAR,
        MOSQUITO_REF_PITCH_AMP_DEG,
        MOSQUITO_REF_NU_STAR,
    ),
    KinematicsPoint(
        "val",
        VALIDATED_PHI_AMP_DEG,
        VALIDATED_F_STAR,
        VALIDATED_PITCH_AMP_DEG,
        VALIDATED_NU_STAR,
    ),
)
RUN_TABLE: tuple[RunRow, ...] = (
    RunRow("MREF_C", "mref", 0.125, 8.0, "a5000"),
    RunRow("MREF_M", "mref", 0.0625, 8.0, "a5000"),
    RunRow("MREF_F", "mref", 0.03125, 2.25, "a40"),
    RunRow("VAL_C", "val", 0.125, 8.0, "a5000"),
    RunRow("VAL_M", "val", 0.0625, 8.0, "a5000"),
    RunRow("VAL_F", "val", 0.03125, 2.25, "a40"),
)
PROBE_TABLE: tuple[ProbeRow, ...] = (
    ProbeRow(
        "VAL_F_PROBE", "VAL_F", 1.0, "a40", "stability at the CFL worst case, memory"
    ),
    ProbeRow(
        "MREF_F_PROBE", "MREF_F", 0.1, "a40", "stability at the lowest ν\\*, memory"
    ),
    ProbeRow("VAL_C_PROBE", "VAL_C", 0.1, "a40", "hardware: A40 against gh-04"),
)
HOST_LABELS: dict[str, str] = {"a5000": "gh-04 RTX A5000", "a40": "cluster A40"}
GPU_MODELS: dict[str, str] = {"a5000": "A5000", "a40": "A40"}
#: The decided box's extents (coordinate-convention "Decided boundary model"); n_cell = extent/dx.
BOX_EXTENT: tuple[float, float, float] = (8.0, 12.0, 8.0)


def max_step_for(stop_time: float) -> int:
    """``ceil(round(STEP_HEADROOM · stop_time / FIXED_DT, 9))``.

    The product is rounded first: ``1.1 · 32000`` is not exactly 35200 in floating point.
    """
    return math.ceil(round(STEP_HEADROOM * stop_time / FIXED_DT, 9))


def n_cell(dx: float) -> tuple[int, int, int]:
    """``amr.n_cell`` of the decided box at spacing ``dx`` (cubic cells).

    Raises:
        ValueError: If ``dx`` does not divide an extent into a whole number of cells.
    """
    cells = []
    for extent in BOX_EXTENT:
        n = extent / dx
        if not (math.isfinite(n) and n >= 1 and n == round(n)):
            raise ValueError(
                f"dx {dx!r} does not divide the extent {extent} into cells"
            )
        cells.append(int(round(n)))
    return (cells[0], cells[1], cells[2])


def _kinematics_by_name(
    kinematics: Sequence[KinematicsPoint],
) -> dict[str, KinematicsPoint]:
    return {k.name: k for k in kinematics}


def _cells(dx: float) -> str:
    return " ".join(str(n) for n in n_cell(dx))


def render_run_tables(
    runs: Sequence[RunRow] = RUN_TABLE,
    probes: Sequence[ProbeRow] = PROBE_TABLE,
    kinematics: Sequence[KinematicsPoint] = KINEMATICS,
) -> str:
    """The run and probe tables as markdown, as the spec and ``PREREGISTRATION.md`` show them."""
    kin = _kinematics_by_name(kinematics)
    lines = [
        "| run | kinematics | `ns.vel_visc_coef` | `amr.n_cell` | `stop_time` | `max_step` "
        "| host | `amrex.the_arena_init_size` |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in runs:
        lines.append(
            f"| `{r.name}` | `{r.kinematics}` | {kin[r.kinematics].nu_star!r} | "
            f"{_cells(r.dx)} | {r.stop_time!r} | {max_step_for(r.stop_time)} | "
            f"{HOST_LABELS[r.host]} | {ARENA_BYTES[r.host]} |"
        )
    lines += [
        "",
        "| probe | deck of | `stop_time` | `max_step` | checks |",
        "|---|---|---|---|---|",
    ]
    for p in probes:
        lines.append(
            f"| `{p.name}` | `{p.run}` | {p.stop_time!r} | {max_step_for(p.stop_time)} | "
            f"{p.checks} |"
        )
    return "\n".join(lines)


def runs_region(text: str) -> str:
    """The text between the mref-runs markers.

    Raises:
        ValueError: Unless each marker appears exactly once, start before end.
    """
    return _marker_region(text, RUNS_START, RUNS_END, "mref-runs")


def run_tables_problems(text: str) -> list[str]:
    """Why the run and probe tables of ``PREREGISTRATION.md`` are not the module's rendering."""
    try:
        region = runs_region(text)
    except ValueError as exc:
        return [f"{_PREREG}: {exc}"]
    if region.strip("\n") != render_run_tables():
        return [
            f"{_PREREG}: the run and probe tables differ from the module's rendering"
        ]
    return []
