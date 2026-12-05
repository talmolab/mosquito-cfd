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

import hashlib
import json
import math
import re
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.benchmarks.flapping_wing import (
    body_frame_overall_match,
    reconstruct_wing_body_forces,
)
from mosquito_cfd.benchmarks.wing_kinematics import euler_angles, rotation_matrix
from mosquito_cfd.force_surrogate.constants import DT
from mosquito_cfd.force_surrogate.dataset import (
    _extract_config,
    deduplicate_init_iter_rows,
)
from mosquito_cfd.force_surrogate.geometry_guard import read_deck_value
from mosquito_cfd.force_surrogate.settling import (
    ForceComparison,
    SettlingDataError,
    _dist,
    _split_beats,
    compare_force_csv,
    drop_clamped_rows,
)
from mosquito_cfd.force_surrogate.settling import (
    print_unit as print_unit,  # re-exported: the C1/C4 tolerance unit
)
from mosquito_cfd.geometry.vertex_io import read_vertex_file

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


# --------------------------------------------------------------------------- boxes
# Spec requirement "Boundary pilot box set". Codes: 0 periodic, 2 outflow, 3 symmetry, 4 slip.

GRID_SPACING = 0.125
HINGE: tuple[float, float, float] = (4.0, 0.5, 4.0)
# The wing centre (particle_inputs.x/y/z); wing.vertex markers are relative to it.
CENTRE: tuple[float, float, float] = (4.0, 2.0, 4.0)
FACES: tuple[str, ...] = ("x_lo", "x_hi", "y_lo", "y_hi", "z_lo", "z_hi")
_AXES = "xyz"
# The faces of the current decks (CUR_WALL, CUR_OUT): x [0, 8], y [0, 4]. A fallback box turns
# every non-periodic x or y face whose coordinate differs from these into a slip wall.
CURRENT_X = (0, 8)
CURRENT_Y = (0, 4)
SLIP_WALL = 4
FALLBACK_SUFFIX = "_FB"


@dataclass(frozen=True)
class Box:
    """One pilot box: the domain keys of an IAMReX deck, per axis (x, y, z)."""

    name: str
    prob_lo: tuple[float, float, float]
    prob_hi: tuple[float, float, float]
    is_periodic: tuple[int, int, int]
    lo_bc: tuple[int, int, int]
    hi_bc: tuple[int, int, int]
    n_cell: tuple[int, int, int]

    @property
    def cells(self) -> int:
        """The number of cells."""
        return math.prod(self.n_cell)

    def spacing(self, axis: int) -> float:
        """The cell size along ``axis`` (0, 1, 2 for x, y, z)."""
        return (self.prob_hi[axis] - self.prob_lo[axis]) / self.n_cell[axis]

    def axis(self, axis: int) -> tuple:
        """Everything about one axis: extent, periodicity and both codes."""
        return (
            self.prob_lo[axis],
            self.prob_hi[axis],
            self.is_periodic[axis],
            self.lo_bc[axis],
            self.hi_bc[axis],
            self.n_cell[axis],
        )

    def geometry(self) -> tuple:
        """The box without its name, for matching a production box to a box already run."""
        return tuple(self.axis(i) for i in range(3))


def _box(name, lo, hi, periodic, lo_bc, hi_bc, n_cell) -> Box:
    return Box(name, lo, hi, periodic, lo_bc, hi_bc, n_cell)


BOXES: dict[str, Box] = {
    b.name: b
    for b in (
        _box("R", (-4, -4, -6), (12, 8, 10), (0, 0, 0), (2, 2, 2), (2, 2, 2), (128, 96, 128)),
        _box("R2", (-8, -7, -11), (16, 13, 13), (0, 0, 0), (2, 2, 2), (2, 2, 2), (192, 160, 192)),
        _box("R3", (-14, -12, -20), (22, 20, 20), (0, 0, 0), (2, 2, 2), (2, 2, 2), (288, 256, 320)),
        _box("CUR_WALL", (0, 0, 0), (8, 4, 8), (0, 1, 0), (2, 0, 4), (2, 0, 4), (64, 32, 64)),
        _box("CUR_OUT", (0, 0, 0), (8, 4, 8), (0, 1, 0), (2, 0, 2), (2, 0, 2), (64, 32, 64)),
        _box("Y_PER", (-4, 0, -6), (12, 4, 10), (0, 1, 0), (2, 0, 2), (2, 0, 2), (128, 32, 128)),
        _box("Y_HALF", (-4, 0, -6), (12, 8, 10), (0, 0, 0), (2, 3, 2), (2, 2, 2), (128, 64, 128)),
        _box("Z_WALL", (-4, -4, 0), (12, 8, 8), (0, 0, 0), (2, 2, 4), (2, 2, 4), (128, 96, 64)),
        _box("Z_OUT", (-4, -4, 0), (12, 8, 8), (0, 0, 0), (2, 2, 2), (2, 2, 2), (128, 96, 64)),
        _box("X_TIGHT", (0, -4, -6), (8, 8, 10), (0, 0, 0), (2, 2, 2), (2, 2, 2), (64, 96, 128)),
    )
}  # fmt: skip


def box_problems(box: Box) -> list[str]:
    """What is wrong with ``box`` against the box-set rules (empty when it is valid)."""
    out: list[str] = []
    for i, a in enumerate(_AXES):
        if box.spacing(i) != GRID_SPACING:
            out.append(
                f"{box.name}: {a} spacing {box.spacing(i)} is not {GRID_SPACING}"
            )
        for label, value in (("lo", box.prob_lo[i]), ("hi", box.prob_hi[i])):
            if not float(value).is_integer():
                out.append(f"{box.name}: {a}_{label} face {value} is not an integer")
        if not box.prob_lo[i] < HINGE[i] < box.prob_hi[i]:
            out.append(f"{box.name}: the hinge is not strictly inside on {a}")
        codes = (box.lo_bc[i], box.hi_bc[i])
        if box.is_periodic[i]:
            if codes != (0, 0):
                out.append(f"{box.name}: periodic {a} needs code 0 on both faces")
        elif not all(c in (2, 3, 4) for c in codes):
            out.append(
                f"{box.name}: a non-periodic {a} face has code {codes}, not 2, 3 or 4"
            )
            if 0 in codes:
                out.append(f"{box.name}: a non-periodic {a} face has code 0")
    return out


def hinge_face_distances(box: Box) -> dict[str, float]:
    """The hinge's distance to each face of ``box``."""
    out = {}
    for i, a in enumerate(_AXES):
        out[f"{a}_lo"] = HINGE[i] - box.prob_lo[i]
        out[f"{a}_hi"] = box.prob_hi[i] - HINGE[i]
    return out


def host_class(box_name: str) -> str:
    """``a40`` for R3 (over the A5000's arena cap), ``a5000`` (gh-04) for every other box.

    A fallback box (``<box>_FB``) runs where its box runs.
    """
    return "a40" if box_name.removesuffix(FALLBACK_SUFFIX) == "R3" else "a5000"


def fallback_box(box: Box) -> Box:
    """R′ of ``box``: non-periodic far x and y faces become slip walls (spec "Fallback box").

    A face is far when its coordinate differs from the current box's (x [0, 8], y [0, 4]).
    Every other face, and every z face, is unchanged. A box with no far face is returned as is.
    """
    lo_bc, hi_bc = list(box.lo_bc), list(box.hi_bc)
    for i, (cur_lo, cur_hi) in ((0, CURRENT_X), (1, CURRENT_Y)):
        if box.is_periodic[i]:
            continue
        if box.prob_lo[i] != cur_lo:
            lo_bc[i] = SLIP_WALL
        if box.prob_hi[i] != cur_hi:
            hi_bc[i] = SLIP_WALL
    if (tuple(lo_bc), tuple(hi_bc)) == (box.lo_bc, box.hi_bc):
        return box
    return replace(
        box, name=f"{box.name}{FALLBACK_SUFFIX}", lo_bc=tuple(lo_bc), hi_bc=tuple(hi_bc)
    )


def _coordinate(value: float) -> str:
    # The base decks write integer faces as "0." / "8."; keep that spelling.
    return f"{int(value)}." if float(value).is_integer() else repr(float(value))


def _ints(values) -> str:
    return " ".join(str(int(v)) for v in values)


def box_deck_values(box: Box) -> dict[str, str]:
    """The six domain keys of ``box`` as deck strings."""
    return {
        "geometry.prob_lo": " ".join(_coordinate(v) for v in box.prob_lo),
        "geometry.prob_hi": " ".join(_coordinate(v) for v in box.prob_hi),
        "geometry.is_periodic": _ints(box.is_periodic),
        "amr.n_cell": _ints(box.n_cell),
        "ns.lo_bc": _ints(box.lo_bc),
        "ns.hi_bc": _ints(box.hi_bc),
    }


# --------------------------------------------------------------------------- kinematics, gate

KINEMATICS: dict[str, str] = {
    "s55": "examples/prelim_sweep/inputs/inputs.3d.s55_f115_p30",
    "val": "examples/flapping_wing/inputs.3d.validation",
}
WING_VERTEX = "examples/flapping_wing/wing.vertex"
GATE_PHASES_PER_BEAT = 4000
# Stroke reversals (phi = +-phi0) and pitch reversals (alpha = +-alpha0, the wing flat at
# stroke mid-point) of phi = phi0 sin(2 pi p), alpha = alpha0 cos(2 pi p).
REVERSAL_PHASES = (0.0, 0.25, 0.5, 0.75)


@dataclass(frozen=True)
class Kinematics:
    """One kinematics, read from its base deck."""

    name: str
    base_deck: str
    f_star: float
    stroke_deg: float
    pitch_deg: float
    deviation_deg: float
    hinge: tuple[float, float, float]


def read_kinematics(name: str, *, repo_root: Path | str) -> Kinematics:
    """Read kinematics ``name``'s amplitudes, f* and hinge from its base deck.

    Raises:
        ValueError: If the deck's hinge or wing centre is not the pilot's.
    """
    rel = KINEMATICS[name]
    text = (Path(repo_root) / rel).read_text(encoding="utf-8")

    def value(key: str) -> float:
        return read_deck_value(text, f"particle_inputs.{key}")

    hinge = tuple(value(f"hinge_{a}") for a in _AXES)
    centre = tuple(value(a) for a in _AXES)
    if hinge != HINGE or centre != CENTRE:
        raise ValueError(
            f"{rel}: hinge {hinge} / centre {centre} differ from the pilot's {HINGE} / {CENTRE}"
        )
    return Kinematics(
        name=name,
        base_deck=rel,
        f_star=value("kinematics_frequency"),
        stroke_deg=value("kinematics_stroke_amp"),
        pitch_deg=value("kinematics_pitch_amp"),
        deviation_deg=value("kinematics_deviation_amp"),
        hinge=hinge,
    )


def rest_markers(*, repo_root: Path | str) -> np.ndarray:
    """The wing's markers in the lab frame at rest (``wing.vertex`` plus the wing centre)."""
    markers = np.asarray(read_vertex_file(Path(repo_root) / WING_VERTEX), dtype=float)
    return markers + np.asarray(CENTRE)


def pose(points: np.ndarray, kin: Kinematics, phase: float) -> np.ndarray:
    """``points`` rotated about the hinge to ``phase`` with the kinematics mirror's ``R(t)``."""
    angles = euler_angles(
        phase / kin.f_star,
        frequency=kin.f_star,
        stroke_amp_rad=math.radians(kin.stroke_deg),
        pitch_amp_rad=math.radians(kin.pitch_deg),
        deviation_amp_rad=math.radians(kin.deviation_deg),
    )
    hinge = np.asarray(kin.hinge)
    return (
        hinge + (np.asarray(points, dtype=float) - hinge) @ rotation_matrix(*angles).T
    )


def gate_phases(n: int = GATE_PHASES_PER_BEAT) -> np.ndarray:
    """``k / n`` for one beat, plus the reversal phases."""
    return np.unique(np.concatenate([np.arange(n) / n, REVERSAL_PHASES]))


def posed_extent(markers: np.ndarray, kin: Kinematics) -> np.ndarray:
    """The lowest and highest posed coordinate over :func:`gate_phases`, shape ``(2, 3)``."""
    lo = np.full(3, np.inf)
    hi = np.full(3, -np.inf)
    for phase in gate_phases():
        posed = pose(markers, kin, float(phase))
        lo = np.minimum(lo, posed.min(axis=0))
        hi = np.maximum(hi, posed.max(axis=0))
    return np.vstack([lo, hi])


class GateRefused(ValueError):
    """A posed marker is closer than ``GATE_CELLS`` cells to a non-periodic face."""

    def __init__(self, box: str, face: str, margin_cells: float):
        """Name the box, the face and the margin in cells."""
        self.box, self.face, self.margin_cells = box, face, margin_cells
        super().__init__(
            f"{box}: a posed marker is {margin_cells:.6g} cells from face {face}; the gate "
            f"needs at least {GATE_CELLS}"
        )


def gate(box: Box, points: np.ndarray) -> dict[str, float]:
    """Signed margins (in cells, rounded to 1e-6) of ``points`` to each non-periodic face.

    A point outside the box has a negative distance. Periodic axes are not checked.

    Raises:
        GateRefused: If any distance is below ``GATE_CELLS`` times the cell size (exactly that
            distance passes).
    """
    pts = np.asarray(points, dtype=float)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    margins: dict[str, float] = {}
    for i, a in enumerate(_AXES):
        if box.is_periodic[i]:
            continue
        dx = box.spacing(i)
        for face, distance in (
            (f"{a}_lo", lo[i] - box.prob_lo[i]),
            (f"{a}_hi", box.prob_hi[i] - hi[i]),
        ):
            if distance < GATE_CELLS * dx:
                raise GateRefused(box.name, face, float(distance / dx))
            margins[face] = round(float(distance / dx), 6)
    return margins


# --------------------------------------------------------------------------- decks
# Spec requirement "Pilot decks differ from their base only in declared keys".

DECLARED_KEYS = frozenset(
    {
        "geometry.prob_lo",
        "geometry.prob_hi",
        "geometry.is_periodic",
        "amr.n_cell",
        "ns.lo_bc",
        "ns.hi_bc",
        "max_step",
        "stop_time",
        "amr.plot_int",
        "amr.plot_per",
        "amr.check_int",
        "amrex.the_arena_init_size",
    }
)
C3_KEY = "amr.max_grid_size"
C3_MAX_GRID_SIZE = 16
ARENA_BYTES = {"a5000": 12884901888, "a40": 34359738368}  # 12 GiB, 32 GiB
# Keys a pilot deck adds after the base deck's own, in this order.
_ADDED_ORDER = ("amr.plot_per", "amrex.the_arena_init_size")


class UndeclaredKeyError(ValueError):
    """A pilot deck would change a key outside the declared set."""


def max_step_for(f_star: float) -> int:
    """``ceil(round(STEP_HEADROOM · stop_time / dt, 9))`` with ``stop_time = N_BEATS / f*``.

    The product is rounded first: ``1.1 · 8000`` is ``8800.000000000002`` in floating point.
    """
    return math.ceil(round(STEP_HEADROOM * (N_BEATS / f_star) / DT, 9))


def run_settings(f_star: float, host: str) -> dict[str, str]:
    """The run keys of a pilot deck (stop time, step cap, output and arena)."""
    return {
        "max_step": str(max_step_for(f_star)),
        "stop_time": repr(N_BEATS / f_star),
        "amr.plot_int": "-1",
        "amr.plot_per": repr(0.5 / f_star),
        "amr.check_int": "-1",
        "amrex.the_arena_init_size": str(ARENA_BYTES[host]),
    }


def _deck_items(text: str) -> list[tuple[str, str]]:
    """``(key, value)`` pairs of a deck in order, comments stripped, values normalised."""
    items: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.split("#", 1)[0]
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if not key:
            continue
        if key in seen:
            raise ValueError(f"base deck assigns {key} twice")
        seen.add(key)
        items.append((key, " ".join(value.split())))
    return items


def render_deck(
    base_text: str, overrides: Mapping[str, str], *, header: str, c3: bool = False
) -> str:
    """A pilot deck: the base deck's keys in order, with ``overrides`` applied.

    The base deck's comments are not copied (they describe the base box); ``header`` is
    written as a comment block at the top. Keys the base lacks are appended.

    Raises:
        UndeclaredKeyError: If an override is outside :data:`DECLARED_KEYS` (plus
            ``amr.max_grid_size`` when ``c3``), naming the key.
    """
    allowed = DECLARED_KEYS | ({C3_KEY} if c3 else set())
    for key in overrides:
        if key not in allowed:
            raise UndeclaredKeyError(
                f"{key} is not a declared pilot-deck key"
                + ("" if c3 else " outside C3")
            )
    base = _deck_items(base_text)
    base_keys = {k for k, _ in base}
    lines = [f"# {line}".rstrip() for line in header.split("\n")]
    lines.append("")
    lines += [f"{k} = {overrides.get(k, v)}" for k, v in base]
    added = [k for k in overrides if k not in base_keys]
    order = {k: i for i, k in enumerate(_ADDED_ORDER)}
    lines += [
        f"{k} = {overrides[k]}"
        for k in sorted(added, key=lambda k: (order.get(k, 99), k))
    ]
    return "\n".join(lines) + "\n"


def deck_overrides(box: Box, kin: Kinematics, *, c3: bool = False) -> dict[str, str]:
    """Every key a pilot deck sets for ``box`` with kinematics ``kin``."""
    out = {**box_deck_values(box), **run_settings(kin.f_star, host_class(box.name))}
    if c3:
        out[C3_KEY] = str(C3_MAX_GRID_SIZE)
    return out


# --------------------------------------------------------------------------- manifest

PILOT_DIR = "examples/boundary_pilot"
MANIFEST_NAME = "pilot_manifest.json"
MANIFEST_SCHEMA_VERSION = 1
T2A_METADATA = "examples/flapping_wing/run_metadata_t2a.json"
PROTECTED_PATTERNS: tuple[str, ...] = (
    "examples/flapping_wing/inputs.3d.*",
    "examples/prelim_sweep/inputs/*",
    "examples/prelim_sweep_fine/inputs/*",
)
Runner = Callable[..., "subprocess.CompletedProcess"]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def matches_pattern(path: str, pattern: str) -> bool:
    """Whether a repository path matches ``pattern``, where ``*`` does not cross ``/``."""
    regex = "".join(
        "[^/]*" if part == "*" else re.escape(part)
        for part in re.split(r"(\*)", pattern)
    )
    return re.fullmatch(regex, path) is not None


def protected_files(
    repo_root: Path | str, *, runner: Runner = subprocess.run
) -> dict[str, str]:
    """sha256 of every tracked file matching :data:`PROTECTED_PATTERNS`, from the working tree.

    Raises:
        ValueError: If ``git ls-files`` fails, or a pattern matches no tracked file.
    """
    root = Path(repo_root)
    listed = runner(["git", "ls-files", "-z"], cwd=root, capture_output=True)
    if listed.returncode != 0:
        raise ValueError(f"git ls-files failed in {root}: {listed.stderr!r}")
    tracked = [p for p in listed.stdout.decode("utf-8").split("\0") if p]
    out: dict[str, str] = {}
    for pattern in PROTECTED_PATTERNS:
        matching = [p for p in tracked if matches_pattern(p, pattern)]
        if not matching:
            raise ValueError(f"protected pattern {pattern} matches no tracked file")
        for rel in matching:
            out[rel] = _sha256_bytes((root / rel).read_bytes())
    return dict(sorted(out.items()))


def c2_reference_path(repo_root: Path | str) -> str:
    """The T2a force CSV named by ``run_metadata_t2a.json`` ``outputs.committed_forces``."""
    meta = json.loads((Path(repo_root) / T2A_METADATA).read_text(encoding="utf-8"))
    return str(meta["outputs"]["committed_forces"])


def load_manifest(repo_root: Path | str) -> dict:
    """The committed ``pilot_manifest.json``."""
    path = Path(repo_root) / PILOT_DIR / MANIFEST_NAME
    return json.loads(path.read_text(encoding="utf-8"))


def c2_reference(
    repo_root: Path | str, *, manifest: Mapping | None = None
) -> tuple[str, pd.DataFrame]:
    """The C2 reference rows: the T2a CSV, checked against the manifest pin, de-duplicated.

    Raises:
        ValueError: If the CSV's sha256 is not the manifest's pin, or its path is not the
            pinned one.
    """
    root = Path(repo_root)
    manifest = load_manifest(root) if manifest is None else manifest
    rel = c2_reference_path(root)
    pin = manifest["c2_reference"]
    data = (root / rel).read_bytes()
    if pin["path"] != rel or _sha256_bytes(data) != pin["sha256"]:
        raise ValueError(
            f"C2 reference {rel}: sha256 {_sha256_bytes(data)[:12]} or path does not match "
            f"the manifest pin ({pin['path']}, {pin['sha256'][:12]})"
        )
    frame = pd.read_csv(root / rel)
    return rel, deduplicate_init_iter_rows(
        frame, name="C2 reference", csv_path=root / rel
    )


def _deck_entry(
    run, box, kin, kind, text, margins, *, fallback=False
) -> tuple[str, dict]:
    path = f"decks/inputs.3d.{run}"
    data = text.encode("utf-8")
    entry = {
        "run": run,
        "box": box.name.removesuffix(FALLBACK_SUFFIX),
        "kinematics": kin.name,
        "kind": kind,
        "path": path,
        "sha256": _sha256_bytes(data),
        "host_class": host_class(box.name.removesuffix(FALLBACK_SUFFIX)),
        "n_cell": list(box.n_cell),
        "cells": box.cells,
        "stop_time": N_BEATS / kin.f_star,
        "max_step": max_step_for(kin.f_star),
        "margins_cells": margins,
    }
    if fallback:
        entry["fallback"] = True
    return path, entry


def _header(run: str, kin: Kinematics, base_sha: str) -> str:
    return (
        f"Boundary pilot deck {run} (OpenSpec change decide-boundary-model).\n"
        "Generated by `scripts/boundary_pilot.py decks`; do not edit.\n"
        f"Base deck: {kin.base_deck} (sha256 {base_sha}).\n"
        "It differs from the base only in the keys the spec declares; the base deck's\n"
        "comments describe the base box and are not copied."
    )


def build_pilot_files(
    repo_root: Path | str, *, fallback: bool = False, runner: Runner = subprocess.run
) -> dict[str, bytes]:
    """Every generated pilot file, relative to ``examples/boundary_pilot``, as bytes.

    The 20 box decks, the 2 C3 decks, the fallback decks when ``fallback``, and
    ``pilot_manifest.json``. Each deck passes the gate before it is rendered.

    Raises:
        GateRefused: If a box fails the gate.
    """
    root = Path(repo_root)
    markers = rest_markers(repo_root=root)
    vertex_sha = _sha256_bytes((root / WING_VERTEX).read_bytes())
    files: dict[str, bytes] = {}
    decks: list[dict] = []
    fallback_decks: list[dict] = []
    kinematics: dict[str, dict] = {}
    for k in KINEMATICS:
        kin = read_kinematics(k, repo_root=root)
        base_bytes = (root / kin.base_deck).read_bytes()
        base_text, base_sha = base_bytes.decode("utf-8"), _sha256_bytes(base_bytes)
        extent = posed_extent(markers, kin)
        kinematics[k] = {
            "base_deck": kin.base_deck,
            "base_sha256": base_sha,
            "f_star": kin.f_star,
            "stroke_deg": kin.stroke_deg,
            "pitch_deg": kin.pitch_deg,
            "posed_lo": [round(float(v), 6) for v in extent[0]],
            "posed_hi": [round(float(v), 6) for v in extent[1]],
        }
        plan = [(f"{b.name}_{k}", b, "full", False) for b in BOXES.values()]
        plan.append((f"C3_{k}", BOXES["CUR_WALL"], "control", True))
        for run, box, kind, c3 in plan:
            margins = gate(box, extent)
            text = render_deck(
                base_text,
                deck_overrides(box, kin, c3=c3),
                header=_header(run, kin, base_sha),
                c3=c3,
            )
            path, entry = _deck_entry(run, box, kin, kind, text, margins)
            files[path] = text.encode("utf-8")
            decks.append(entry)
        if fallback:
            for box in BOXES.values():
                fb = fallback_box(box)
                if fb == box:
                    continue
                run = f"{fb.name}_{k}"
                text = render_deck(
                    base_text,
                    deck_overrides(fb, kin),
                    header=_header(run, kin, base_sha),
                )
                path, entry = _deck_entry(
                    run, fb, kin, "full", text, gate(fb, extent), fallback=True
                )
                files[path] = text.encode("utf-8")
                fallback_decks.append(entry)
    c2_rel = c2_reference_path(root)
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "generator": "scripts/boundary_pilot.py decks",
        "spec": "openspec capability flapping-wing-boundary-model (change decide-boundary-model)",
        "grid_spacing": GRID_SPACING,
        "hinge": list(HINGE),
        "gate_cells": GATE_CELLS,
        "gate_phases_per_beat": GATE_PHASES_PER_BEAT,
        "wing_vertex": {"path": WING_VERTEX, "sha256": vertex_sha},
        "kinematics": kinematics,
        "decks": decks,
        "fallback": fallback,
        "fallback_decks": fallback_decks,
        "c2_reference": {
            "path": c2_rel,
            "sha256": _sha256_bytes((root / c2_rel).read_bytes()),
        },
        "protected_files": protected_files(root, runner=runner),
    }
    files[MANIFEST_NAME] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    return dict(sorted(files.items()))


def check_pilot_files(files: Mapping[str, bytes], pilot_dir: Path | str) -> list[str]:
    """Differences between generated ``files`` and ``pilot_dir`` (empty when identical).

    A missing or differing file, and a file under ``decks/`` that is not generated, are each
    named.
    """
    pilot_dir = Path(pilot_dir)
    out: list[str] = []
    for rel, data in files.items():
        path = pilot_dir / rel
        if not path.is_file():
            out.append(f"{rel}: missing")
        elif path.read_bytes() != data:
            out.append(f"{rel}: differs from the regenerated bytes")
    decks_dir = pilot_dir / "decks"
    if decks_dir.is_dir():
        for path in sorted(decks_dir.iterdir()):
            rel = f"decks/{path.name}"
            if rel not in files:
                out.append(f"{rel}: not a generated deck")
    return out


def write_pilot_files(files: Mapping[str, bytes], pilot_dir: Path | str) -> None:
    """Write ``files`` (bytes, so LF stays LF) and remove decks that are no longer generated."""
    pilot_dir = Path(pilot_dir)
    (pilot_dir / "decks").mkdir(parents=True, exist_ok=True)
    for path in sorted((pilot_dir / "decks").iterdir()):
        if f"decks/{path.name}" not in files:
            path.unlink()
    for rel, data in files.items():
        (pilot_dir / rel).write_bytes(data)


# --------------------------------------------------------------------------- coefficients
# Spec requirement "Pilot coefficients, distance and van Veen shift".

COEFFICIENTS: tuple[str, ...] = ("CF_x", "CF_y", "CF_z", "CF_mx", "CF_my", "CF_mz")
FORCE_COEFFICIENTS = COEFFICIENTS[:3]
MOMENT_COEFFICIENTS = COEFFICIENTS[3:]
BEATS: tuple[int, ...] = tuple(range(1, N_BEATS + 1))
POOLED_BEATS: tuple[int, ...] = BEATS[1:]  # beat 1 carries the start-up
VV_TERMS: tuple[str, ...] = ("normal", "chord")
_FORCE_COLUMNS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")


def config_for_deck(deck_path: Path | str, name: str) -> dict:
    """A one-row manifest config for ``dataset._extract_config``, built from a pilot deck.

    The deck path is resolved relative to its own directory (pass ``deck_path.parent`` as the
    manifest directory). ``reynolds`` is not read by the pilot and is NaN.
    """
    deck = Path(deck_path)
    text = deck.read_text(encoding="utf-8")
    return {
        "name": name,
        "index": 0,
        "input_file": deck.name,
        "frequency_fstar": read_deck_value(
            text, "particle_inputs.kinematics_frequency"
        ),
        "stroke_amp_deg": read_deck_value(
            text, "particle_inputs.kinematics_stroke_amp"
        ),
        "pitch_amp_deg": read_deck_value(text, "particle_inputs.kinematics_pitch_amp"),
        "reynolds": math.nan,
        "split": "pilot",
    }


def coefficient_frame(
    csv_path: Path | str, deck_path: Path | str, *, name: str
) -> pd.DataFrame:
    """Every row of a run's coefficients, exactly as the corpus extractor computes them."""
    deck = Path(deck_path)
    frame, _ = _extract_config(
        config_for_deck(deck, name), Path(csv_path), deck.parent, None
    )
    return frame


@dataclass(frozen=True)
class RunCoefficients:
    """A run's first ``N_BEATS`` complete beats, or why it is inadmissible."""

    run: str
    admissible: bool
    reason: str | None
    beats: list[pd.DataFrame] = field(default_factory=list)


def run_coefficients(
    csv_path: Path | str, deck_path: Path | str, *, name: str
) -> RunCoefficients:
    """A run's beats after ``drop_clamped_rows`` and ``_split_beats``.

    A run is inadmissible, without raising, if a force value is not finite, ``_split_beats``
    raises, or it has fewer than ``N_BEATS`` complete beats.
    """
    raw = pd.read_csv(csv_path)
    present = [c for c in _FORCE_COLUMNS if c in raw.columns]
    if present and not np.all(np.isfinite(raw[present].to_numpy(dtype=float))):
        return RunCoefficients(name, False, "a force value is not finite")
    frame = coefficient_frame(csv_path, deck_path, name=name)
    text = Path(deck_path).read_text(encoding="utf-8")
    return beats_from_frame(
        frame,
        name=name,
        f_star=read_deck_value(text, "particle_inputs.kinematics_frequency"),
        stop_time=read_deck_value(text, "stop_time"),
    )


def beats_from_frame(
    frame: pd.DataFrame, *, name: str, f_star: float, stop_time: float
) -> RunCoefficients:
    """A coefficient frame's beats (``time``, ``phase``, ``wingbeat``, ``CF_*``).

    Used on a run's extracted rows, and by the report on the committed coefficient table. A
    non-finite coefficient (from a non-finite force) is inadmissible, as in
    :func:`run_coefficients`.
    """
    if not np.all(np.isfinite(frame[list(COEFFICIENTS)].to_numpy(dtype=float))):
        return RunCoefficients(name, False, "a force value is not finite")
    kept = drop_clamped_rows(frame, stop_time=stop_time, dt=DT)
    try:
        beats, _ = _split_beats(kept, name, f_star, DT)
    except SettlingDataError as exc:
        return RunCoefficients(name, False, f"_split_beats: {exc}")
    if len(beats) < N_BEATS:
        return RunCoefficients(
            name, False, f"{len(beats)} complete beats; the pilot needs {N_BEATS}"
        )
    return RunCoefficients(name, True, None, list(beats[:N_BEATS]))


def beat_rows(beat: pd.DataFrame, b: int) -> pd.DataFrame:
    """Beat ``b``'s rows; beat 1 loses its start-up rows (phase < ``PHASE_START``)."""
    if b != 1:
        return beat
    return beat[beat["phase"].to_numpy(dtype=float) >= PHASE_START]


def distance(
    box_beats: list[pd.DataFrame],
    ref_beats: list[pd.DataFrame],
    beat: int,
    coefficient: str,
    *,
    peak_beats: list[pd.DataFrame] | None = None,
) -> float:
    """``D``: RMS of the box minus the reference (at the box's phases) over the peak.

    The peak is the reference's peak |coefficient| in the same beat, or ``peak_beats``'s (R's
    peak for R3 against R2). In beat 1, start-up rows are dropped from every run before the
    peak and the RMS. A zero or non-finite peak, or a non-finite result, gives ``+inf``.
    """
    box = beat_rows(box_beats[beat - 1], beat)
    ref = beat_rows(ref_beats[beat - 1], beat)
    peak_rows = beat_rows(
        (ref_beats if peak_beats is None else peak_beats)[beat - 1], beat
    )
    if box.empty or ref.empty or peak_rows.empty:
        return math.inf
    with np.errstate(all="ignore"):
        peak = float(np.max(np.abs(peak_rows[coefficient].to_numpy(dtype=float))))
        if not math.isfinite(peak) or peak == 0.0:
            return math.inf
        value = _dist(box, ref, coefficient, peak)[0]
    return value if math.isfinite(value) else math.inf


def distances(
    box_beats: list[pd.DataFrame],
    ref_beats: list[pd.DataFrame],
    *,
    peak_beats: list[pd.DataFrame] | None = None,
) -> dict[tuple[int, str], float]:
    """:func:`distance` for every beat and coefficient, keyed ``(beat, coefficient)``."""
    return {
        (b, c): distance(box_beats, ref_beats, b, c, peak_beats=peak_beats)
        for b in BEATS
        for c in COEFFICIENTS
    }


def vv_peaks(csv_path: Path | str, kin: Kinematics) -> dict[str, float]:
    """Beat-1 van Veen peaks |CF_normal| and |CF_chord| of a run.

    The CSV is cut to ``t < 1 / f*`` in a temporary file, then passed through the unchanged
    ``reconstruct_wing_body_forces`` and ``body_frame_overall_match`` (whose window has no
    upper bound, so a whole run would take its peaks over every beat).
    """
    raw = pd.read_csv(csv_path)
    cut = raw[raw["time"].to_numpy(dtype=float) < 1.0 / kin.f_star]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "beat1.csv"
        cut.to_csv(path, index=False)
        decomp = reconstruct_wing_body_forces(
            path,
            f_star=kin.f_star,
            phi_amp_deg=kin.stroke_deg,
            pitch_amp_deg=kin.pitch_deg,
            deviation_amp_deg=kin.deviation_deg,
        )
    match = body_frame_overall_match(decomp)
    return {"normal": match["peak_cf_normal"], "chord": match["peak_cf_chord"]}


def shift(value: float, reference: float, *, norm: float | None = None) -> float:
    """``|value − reference| / |norm|``, the norm defaulting to the reference.

    ``+inf`` if any input is not finite or the norm is zero.
    """
    denominator = abs(reference if norm is None else norm)
    out = (
        abs(value - reference) / denominator
        if denominator != 0 and math.isfinite(denominator)
        else math.inf
    )
    return out if math.isfinite(out) else math.inf


# --------------------------------------------------------------------------- error budget
# Spec requirement "Error of the reference and verdicts".

# C4 passes when every coefficient's D is at most this fraction of its threshold.
C4_TAU_FRACTION = 0.01
# The report flags D_noise above this fraction of the threshold.
NOISE_FLAG_FRACTION = 0.1


@dataclass(frozen=True)
class Thresholds:
    """The verdict thresholds (injectable for tests; the defaults are pre-registered)."""

    force: float = TAU_FORCE
    moment: float = TAU_MOMENT
    vv_normal: float = TAU_VV_NORMAL
    vv_chord: float = TAU_VV_CHORD

    def tau(self, coefficient: str) -> float:
        """τ_c: the force threshold for CF_x..CF_z, the moment one for CF_mx..CF_mz."""
        if coefficient in MOMENT_COEFFICIENTS:
            return self.moment
        if coefficient in FORCE_COEFFICIENTS:
            return self.force
        raise KeyError(coefficient)

    def tau_vv(self, term: str) -> float:
        """τ_q for the van Veen ``normal`` or ``chord`` peak."""
        return {"normal": self.vv_normal, "chord": self.vv_chord}[term]


DEFAULT_THRESHOLDS = Thresholds()


def pooled_value(per_beat: Mapping[int, float]) -> float:
    """``sqrt(mean over b ∈ {2, 3, 4} of d(b)²)``."""
    return math.sqrt(sum(per_beat[b] ** 2 for b in POOLED_BEATS) / len(POOLED_BEATS))


def inflation_factor(
    d1: float,
    d2: float,
    noise: float,
    tau: float,
    *,
    c4_passed: bool = True,
    r3_admissible: bool = True,
) -> tuple[float, str]:
    """``K`` and its reason, from the first rule that applies (pooled ``d1``, ``d2``, noise).

    Order: ``c4_failed``, ``r3_inadmissible``, ``non_finite``, ``below_noise``,
    ``not_monotone``, ``slow_decay``, then ``measured`` or ``floored``.
    """
    if not c4_passed:
        return EPS_INFLATION, "c4_failed"
    if not r3_admissible:
        return EPS_INFLATION, "r3_inadmissible"
    if not (math.isfinite(d1) and math.isfinite(d2)) or d2 == 0:
        return EPS_INFLATION, "non_finite"
    gate = math.inf if math.isnan(noise) else max(2 * noise, NOISE_GATE_FRACTION * tau)
    if d2 < gate:
        return EPS_INFLATION, "below_noise"
    rho = d1 / d2
    if rho <= 1:
        return K_MAX, "not_monotone"
    k = rho / (rho - 1)
    if k > K_MAX:
        return K_MAX, "slow_decay"
    if k < K_MIN:
        return K_MIN, "floored"
    return k, "measured"


def error_budget(d1: float, d2: float, noise: float, k: float, reason: str) -> float:
    """``ε* = K · d1 + noise``, or ``max(K_MAX · d1, d1 + d2) + noise`` when not shrinking."""
    if reason == "not_monotone":
        return max(K_MAX * d1, d1 + d2) + noise
    return k * d1 + noise


# --------------------------------------------------------------------------- verdicts

MATTERS = "matters"
DOESNT_MATTER = "doesnt_matter"
INCONCLUSIVE = "inconclusive"


def verdict(
    d: Mapping[tuple[int, str], float],
    eps: Mapping[tuple[int, str], float],
    *,
    shifts: Mapping[str, float] | None = None,
    eps_vv: Mapping[str, float] | None = None,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> str:
    """One box's verdict for one kinematics, over every (beat, coefficient) and q.

    doesn't matter: ``D + ε* ≤ τ`` everywhere (and ``S + ε*_vv ≤ τ_q``); matters:
    ``D − ε* > τ`` somewhere (or ``S − ε*_vv > τ_q``); inconclusive otherwise. A non-finite
    value fails both comparisons, so it never gives "doesn't matter".
    """
    pairs = [(d[key], eps[key], thresholds.tau(key[1])) for key in d]
    if shifts is not None:
        assert eps_vv is not None
        pairs += [(shifts[q], eps_vv[q], thresholds.tau_vv(q)) for q in VV_TERMS]
    if any(value - e > tau for value, e, tau in pairs):
        return MATTERS
    if all(value + e <= tau for value, e, tau in pairs):
        return DOESNT_MATTER
    return INCONCLUSIVE


def pooled_verdict(verdicts: Iterable[str]) -> str:
    """Pool the kinematics: matters if either is; doesn't matter only if both are."""
    values = list(verdicts)
    if MATTERS in values:
        return MATTERS
    if values and all(v == DOESNT_MATTER for v in values):
        return DOESNT_MATTER
    return INCONCLUSIVE


def adequacy_failures(
    eps: Mapping[str, Mapping[tuple[int, str], float]],
    eps_vv: Mapping[str, float],
    *,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> list[tuple]:
    """The adequacy failures, which are reported and never stop the pilot.

    Every ``(k, b, c)`` with ``ε* > REFERENCE_FRACTION · τ_c`` and ``("val", q)`` with
    ``ε*_vv > REFERENCE_FRACTION · τ_q``; a non-finite value fails.
    """
    out: list[tuple] = []
    for k, values in eps.items():
        for (b, c), e in values.items():
            if not e <= REFERENCE_FRACTION * thresholds.tau(c):
                out.append((k, b, c))
    for q, e in eps_vv.items():
        if not e <= REFERENCE_FRACTION * thresholds.tau_vv(q):
            out.append(("val", q))
    return out


def noise_flags(
    noise: Mapping[str, Mapping[tuple[int, str], float]],
    *,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> list[tuple]:
    """Every ``(k, b, c)`` whose ``D_noise > NOISE_FLAG_FRACTION · τ_c`` (non-finite flags)."""
    return [
        (k, b, c)
        for k, values in noise.items()
        for (b, c), value in values.items()
        if not value <= NOISE_FLAG_FRACTION * thresholds.tau(c)
    ]


# --------------------------------------------------------------------------- assessment

FACTOR_BOXES: tuple[str, ...] = ("Y_PER", "Y_HALF", "Z_WALL", "Z_OUT", "X_TIGHT")
CURRENT_BOXES: tuple[str, ...] = ("CUR_WALL", "CUR_OUT")
CONFIRM = "CONFIRM"


@dataclass
class Measurements:
    """What the runs measured: the inputs of :func:`assess` and :func:`decide`.

    Run ids are ``<box>_<kinematics>`` (``C3_<k>`` for C3, ``CONFIRM_<k>`` for a confirmation
    run). ``distances[run]`` is the D the spec assigns to the run: against R for R2, the factor,
    current and confirmation boxes; against CUR_WALL for C3 (D_noise); and against R2 over R's
    peak for R3 (d2). ``shifts`` holds the same for the van Veen terms (``val`` runs only).
    ``confirmation`` is the (y, z, x) choices the CONFIRM runs confirm, or None when none ran
    (a declined confirmation).
    """

    c1_passed: bool
    c4_passed: bool
    admissible: dict[str, bool]
    distances: dict[str, dict[tuple[int, str], float]]
    shifts: dict[str, dict[str, float]]
    confirmation: tuple[str, str, str] | None = None


def _reference_of(run: str) -> tuple[str, str | None]:
    """The run a pilot run is measured against, and the run whose peak normalises it."""
    box, k = run.rsplit("_", 1)
    if box == "R3":
        return f"R2_{k}", f"R_{k}"
    if box == "C3":
        return f"CUR_WALL_{k}", None
    return f"R_{k}", None


def build_measurements(
    runs: Mapping[str, RunCoefficients],
    peaks: Mapping[str, Mapping[str, float]],
    *,
    c1_passed: bool,
    c4_passed: bool,
    confirmation: tuple[str, str, str] | None = None,
) -> Measurements:
    """Pair every admissible run with its reference (see :class:`Measurements`).

    ``runs`` maps run id to coefficients; ``peaks`` maps each ``val`` run id to its beat-1
    van Veen peaks (:func:`vv_peaks`). A run whose reference (or peak run) is missing or
    inadmissible gets ``+inf`` everywhere. R is the reference and gets no entry.
    """

    def usable(run: str | None) -> bool:
        return run is None or (run in runs and runs[run].admissible)

    per_run: dict[str, dict[tuple[int, str], float]] = {}
    shifts: dict[str, dict[str, float]] = {}
    for run, rc in runs.items():
        if not rc.admissible or run.startswith("R_"):
            continue
        ref, peak = _reference_of(run)
        if not (usable(ref) and usable(peak)):
            per_run[run] = _all(math.inf)
        else:
            per_run[run] = distances(
                rc.beats,
                runs[ref].beats,
                peak_beats=None if peak is None else runs[peak].beats,
            )
        if run.endswith("_val"):
            mine, theirs = peaks.get(run), peaks.get(ref)
            norm = peaks.get(peak) if peak is not None else theirs
            shifts[run] = {
                q: (
                    shift(mine[q], theirs[q], norm=norm[q])
                    if mine and theirs and norm
                    else math.inf
                )
                for q in VV_TERMS
            }
    return Measurements(
        c1_passed=c1_passed,
        c4_passed=c4_passed,
        admissible={run: rc.admissible for run, rc in runs.items()},
        distances=per_run,
        shifts=shifts,
        confirmation=confirmation,
    )


# Record kinds whose runs enter the coefficient table and the decision (probes do not).
TABLE_KINDS: tuple[str, ...] = ("full", "control", "confirm")


def canonical_run(run: str) -> str:
    """The run id a fallback run stands for: ``<box>_FB_<k>`` → ``<box>_<k>``."""
    box, _, k = run.rpartition("_")
    return f"{box.removesuffix(FALLBACK_SUFFIX)}_{k}"


@dataclass(frozen=True)
class PilotInputs:
    """Everything the decision reads from the run records and the coefficient table.

    ``coefficients`` are keyed by canonical run id (a fallback run under its box's id).
    ``controls`` holds the recorded C1, C2 and C4 results (None when missing).
    ``withheld`` says which statement about existing data has no supported measurement.
    ``ignored`` lists the plain runs a fallback pilot keeps as evidence but does not use.
    """

    measurements: Measurements
    coefficients: dict[str, RunCoefficients]
    fallback_mode: bool
    controls: dict[str, dict | None]
    withheld: dict[str, bool]
    ignored: list[str]


def _deck_by_sha(manifest: Mapping) -> dict[str, Mapping]:
    entries = [*manifest.get("decks", []), *manifest.get("fallback_decks", [])]
    return {e["sha256"]: e for e in entries}


def _passed(result: Mapping | None) -> bool:
    return bool(result is not None and result.get("passed") is True)


def pilot_inputs(
    records: Mapping[str, Mapping], table: pd.DataFrame, manifest: Mapping
) -> PilotInputs:
    """Assemble the decision's inputs from accepted run records and the coefficient table.

    - Fallback mode holds when any table run used a fallback deck. Then each fallback run
      stands for its box, and a plain run of a box that has a fallback deck (such as the failed
      R or R2 run that triggered the fallback) is kept as evidence but ignored; a box with no
      fallback run counts as missing.
    - C1 is the full CUR_WALL × s55 record's; C2 the full CUR_OUT × val record's; C4 the one
      ``c4_probe`` record's. A missing control counts as not passed.
    - The confirmation is the ``confirms`` choices of the confirm records.
    - A statement about existing data is withheld when its control did not pass or its box is
      inadmissible (the corpus: C1 and CUR_WALL × s55; T2a/T4/T3c: C2 and CUR_OUT × val).

    Raises:
        ValueError: On two records for one run, more than one ``c4_probe`` record, or confirm
            records that disagree.
    """
    decks = _deck_by_sha(manifest)
    table_records = [r for r in records.values() if r["kind"] in TABLE_KINDS]
    fallback_mode = any(decks[r["deck_sha256"]].get("fallback") for r in table_records)
    coefficients: dict[str, RunCoefficients] = {}
    peaks: dict[str, Mapping[str, float]] = {}
    ignored: list[str] = []
    used: list[Mapping] = []
    for rec in table_records:
        entry = decks[rec["deck_sha256"]]
        run = canonical_run(rec["run"])
        box = BOXES.get(entry["box"])
        if (
            fallback_mode
            and box is not None
            and fallback_box(box) != box
            and not entry.get("fallback")
        ):
            ignored.append(rec["run"])
            continue
        used.append(rec)
        if run in coefficients:
            raise ValueError(f"two records stand for run {run}")
        rows = table[table["run"] == rec["run"]]
        if rows.empty:
            coefficients[run] = RunCoefficients(run, False, "no rows in the table")
        else:
            coefficients[run] = beats_from_frame(
                rows.drop(columns="run").reset_index(drop=True),
                name=run,
                f_star=float(manifest["kinematics"][entry["kinematics"]]["f_star"]),
                stop_time=float(entry["stop_time"]),
            )
        if rec.get("vv_peaks"):
            peaks[run] = rec["vv_peaks"]

    def control(run: str, name: str) -> dict | None:
        for rec in used:
            if rec["kind"] == "full" and canonical_run(rec["run"]) == run:
                return dict((rec.get("controls") or {}).get(name) or {}) or None
        return None

    c4_records = [r for r in records.values() if r["kind"] == "c4_probe"]
    if len(c4_records) > 1:
        raise ValueError(f"{len(c4_records)} c4_probe records; C4 has exactly one")
    c4 = (
        (dict(c4_records[0]["controls"].get("C4") or {}) or None)
        if c4_records
        else None
    )
    confirms = {tuple(r["confirms"] or ()) for r in used if r["kind"] == "confirm"}
    if len(confirms) > 1:
        raise ValueError(f"the confirm records disagree: {sorted(confirms)}")
    controls = {
        "C1": control("CUR_WALL_s55", "C1"),
        "C2": control("CUR_OUT_val", "C2"),
        "C4": c4,
    }
    measurements = build_measurements(
        coefficients,
        peaks,
        c1_passed=_passed(controls["C1"]),
        c4_passed=_passed(controls["C4"]),
        confirmation=next(iter(confirms)) if confirms else None,
    )

    def admissible(run: str) -> bool:
        return run in coefficients and coefficients[run].admissible

    return PilotInputs(
        measurements=measurements,
        coefficients=coefficients,
        fallback_mode=fallback_mode,
        controls=controls,
        withheld={
            "corpus": not (_passed(controls["C1"]) and admissible("CUR_WALL_s55")),
            "validation": not (_passed(controls["C2"]) and admissible("CUR_OUT_val")),
        },
        ignored=sorted(ignored),
    )


@dataclass
class Assessment:
    """Every K, ε*, verdict and adequacy value of a pilot (see :func:`assess`)."""

    K: dict[str, dict[str, tuple[float, str]]]
    eps: dict[str, dict[tuple[int, str], float]]
    noise: dict[str, dict[tuple[int, str], float]]
    K_vv: dict[str, tuple[float, str]]
    eps_vv: dict[str, float]
    noise_vv: dict[str, float]
    verdicts: dict[str, dict[str, str]]
    pooled: dict[str, str]
    noise_only_pooled: dict[str, str]
    default_groups: dict[str, list[str]]
    adequacy_failures: list[tuple]
    noise_flags: list[tuple]


def _all(value: float) -> dict[tuple[int, str], float]:
    return {(b, c): value for b in BEATS for c in COEFFICIENTS}


def _group(coefficient: str) -> str:
    return "moment" if coefficient in MOMENT_COEFFICIENTS else "force"


def _default_groups(d, eps, noise, shifts, eps_vv, noise_vv, thresholds) -> set[str]:
    """Groups whose values fail with ε* but pass with the noise alone."""
    out = set()
    for key, value in d.items():
        tau = thresholds.tau(key[1])
        if not value + eps[key] <= tau and value + noise[key] <= tau:
            out.add(_group(key[1]))
    if shifts is not None:
        for q in VV_TERMS:
            tau = thresholds.tau_vv(q)
            if not shifts[q] + eps_vv[q] <= tau and shifts[q] + noise_vv[q] <= tau:
                out.add("van_veen")
    return out


def assess(
    m: Measurements, *, thresholds: Thresholds = DEFAULT_THRESHOLDS
) -> Assessment:
    """K, ε*, verdicts, adequacy and flags from the measurements.

    An inadmissible C3 gives ``D_noise = S_noise = +inf``; an inadmissible R3 gives the reason
    ``r3_inadmissible``; an inadmissible box is "matters".
    """

    def ok(run: str) -> bool:
        return bool(m.admissible.get(run, False))

    nan = _all(math.nan)
    K: dict = {}
    eps: dict = {}
    noise: dict = {}
    for k in KINEMATICS:
        noise[k] = dict(m.distances[f"C3_{k}"]) if ok(f"C3_{k}") else _all(math.inf)
        d1 = m.distances.get(f"R2_{k}", nan) if ok(f"R2_{k}") else nan
        r3_ok = ok(f"R3_{k}")
        d2 = m.distances.get(f"R3_{k}", nan) if r3_ok else nan
        K[k], eps[k] = {}, {}
        for c in COEFFICIENTS:
            K[k][c] = inflation_factor(
                pooled_value({b: d1[(b, c)] for b in BEATS}),
                pooled_value({b: d2[(b, c)] for b in BEATS}),
                pooled_value({b: noise[k][(b, c)] for b in BEATS}),
                thresholds.tau(c),
                c4_passed=m.c4_passed,
                r3_admissible=r3_ok,
            )
            for b in BEATS:
                eps[k][(b, c)] = error_budget(
                    d1[(b, c)], d2[(b, c)], noise[k][(b, c)], *K[k][c]
                )
    nan_vv = {q: math.nan for q in VV_TERMS}
    noise_vv = (
        dict(m.shifts["C3_val"]) if ok("C3_val") else {q: math.inf for q in VV_TERMS}
    )
    s1 = m.shifts.get("R2_val", nan_vv) if ok("R2_val") else nan_vv
    r3_val = ok("R3_val")
    s2 = m.shifts.get("R3_val", nan_vv) if r3_val else nan_vv
    K_vv, eps_vv = {}, {}
    for q in VV_TERMS:
        K_vv[q] = inflation_factor(
            s1[q],
            s2[q],
            noise_vv[q],
            thresholds.tau_vv(q),
            c4_passed=m.c4_passed,
            r3_admissible=r3_val,
        )
        eps_vv[q] = error_budget(s1[q], s2[q], noise_vv[q], *K_vv[q])
    boxes = [*FACTOR_BOXES, *CURRENT_BOXES]
    if m.confirmation is not None:
        boxes.append(CONFIRM)
    verdicts: dict[str, dict[str, str]] = {}
    noise_only: dict[str, dict[str, str]] = {}
    groups: dict[str, list[str]] = {}
    for box in boxes:
        verdicts[box], noise_only[box] = {}, {}
        found: set[str] = set()
        for k in KINEMATICS:
            run = f"{box}_{k}"
            if not ok(run):
                verdicts[box][k] = noise_only[box][k] = MATTERS
                continue
            d = m.distances[run]
            shifts = m.shifts[run] if k == "val" else None
            vv = eps_vv if k == "val" else None
            verdicts[box][k] = verdict(
                d, eps[k], shifts=shifts, eps_vv=vv, thresholds=thresholds
            )
            noise_only[box][k] = verdict(
                d,
                noise[k],
                shifts=shifts,
                eps_vv=noise_vv if k == "val" else None,
                thresholds=thresholds,
            )
            found |= _default_groups(
                d, eps[k], noise[k], shifts, eps_vv, noise_vv, thresholds
            )
        groups[box] = sorted(found)
    return Assessment(
        K=K,
        eps=eps,
        noise=noise,
        K_vv=K_vv,
        eps_vv=eps_vv,
        noise_vv=noise_vv,
        verdicts=verdicts,
        pooled={b: pooled_verdict(v.values()) for b, v in verdicts.items()},
        noise_only_pooled={
            b: pooled_verdict(v.values()) for b, v in noise_only.items()
        },
        default_groups=groups,
        adequacy_failures=adequacy_failures(eps, eps_vv, thresholds=thresholds),
        noise_flags=noise_flags(noise, thresholds=thresholds),
    )


# --------------------------------------------------------------------------- decision
# Spec requirement "Pre-registered decision rule".

AXES: tuple[str, ...] = ("y", "z", "x")
# Options per axis, in row order (cheapest first); every option but the last has its box.
AXIS_OPTIONS: dict[str, tuple[str, ...]] = {
    "y": ("periodic", "half_model", "isolated"),
    "z": ("outflow_current", "wall_current", "outflow_far"),
    "x": ("current", "far"),
}
AXIS_BOXES: dict[str, tuple[str, ...]] = {
    "y": ("Y_PER", "Y_HALF"),
    "z": ("Z_OUT", "Z_WALL"),
    "x": ("X_TIGHT",),
}
# (lo, hi, periodic, lo_bc, hi_bc) of each option.
_OPTION_GEOMETRY: dict[str, tuple[int, int, int, int, int]] = {
    "periodic": (0, 4, 1, 0, 0),
    "half_model": (0, 8, 0, 3, 2),
    "isolated": (-4, 8, 0, 2, 2),
    "outflow_current": (0, 8, 0, 2, 2),
    "wall_current": (0, 8, 0, 4, 4),
    "outflow_far": (-6, 10, 0, 2, 2),
    "current": (0, 8, 0, 2, 2),
    "far": (-4, 12, 0, 2, 2),
}
# Already-run boxes a production box can equal, in box-table order (R2 and R3 cannot).
MATCHABLE: tuple[str, ...] = tuple(n for n in BOXES if n not in ("R2", "R3"))


def production_box(choices: Mapping[str, str], *, fallback_mode: bool = False) -> Box:
    """The production box of per-axis ``choices``; with R′ codes in fallback mode."""
    per_axis = [_OPTION_GEOMETRY[choices[a]] for a in ("x", "y", "z")]
    box = Box(
        "PRODUCTION",
        tuple(g[0] for g in per_axis),
        tuple(g[1] for g in per_axis),
        tuple(g[2] for g in per_axis),
        tuple(g[3] for g in per_axis),
        tuple(g[4] for g in per_axis),
        tuple(int((g[1] - g[0]) / GRID_SPACING) for g in per_axis),
    )
    return fallback_box(box) if fallback_mode else box


def match_box(box: Box, *, fallback_mode: bool = False) -> str | None:
    """The already-run box ``box`` equals (the fallback boxes in fallback mode), or None."""
    for name in MATCHABLE:
        candidate = fallback_box(BOXES[name]) if fallback_mode else BOXES[name]
        if candidate.geometry() == box.geometry():
            return name
    return None


def _all_choices() -> list[dict[str, str]]:
    return [
        {"y": y, "z": z, "x": x}
        for y in AXIS_OPTIONS["y"]
        for z in AXIS_OPTIONS["z"]
        for x in AXIS_OPTIONS["x"]
    ]


MATCHED_CHOICES: dict[str, dict[str, str]] = {
    name: c for c in _all_choices() if (name := match_box(production_box(c)))
}


def confirmed_fallback(choices: Mapping[str, str], pooled: Mapping[str, str]) -> str:
    """The matched box a failed or declined confirmation falls back to.

    Among the matched boxes whose pooled verdict is "doesn't matter" (R always qualifies) and
    whose choice on every axis is the decided one or later in that axis's row order: the one
    with the fewest cells, ties going to the earlier row of the box table.
    """
    order = list(BOXES)

    def later_or_equal(name: str) -> bool:
        own = MATCHED_CHOICES[name]
        return all(
            AXIS_OPTIONS[a].index(own[a]) >= AXIS_OPTIONS[a].index(choices[a])
            for a in AXES
        )

    candidates = [
        n
        for n in MATCHABLE
        if (n == "R" or pooled.get(n) == DOESNT_MATTER) and later_or_equal(n)
    ]
    return min(candidates, key=lambda n: (BOXES[n].cells, order.index(n)))


@dataclass(frozen=True)
class Decision:
    """Outcome of :func:`decide`.

    ``choices`` are the decided per-axis choices; ``box`` is the box to use (the production
    box, or the fallback box under ``fallback_to_confirmed``) and ``box_name`` the already-run
    box it is (None for a confirmed, unmatched production box). ``tag`` is ``matched``,
    ``confirmed`` or ``fallback_to_confirmed``. ``confirmation_needed`` says the production box
    matches no box already run, so only a confirmation run could confirm it.
    """

    outcome: str
    choices: dict[str, str] | None = None
    production_box: Box | None = None
    box: Box | None = None
    box_name: str | None = None
    tag: str | None = None
    confirmation_needed: bool = False
    defaulted: dict[str, dict] | None = None
    assessment: Assessment | None = None


def decide(
    m: Measurements,
    *,
    fallback_mode: bool = False,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> Decision:
    """The pre-registered decision: stops, per-axis choices, confirmation and fallback.

    ``CONTROL_FAILED`` when C1 failed, then ``REFERENCE_INADMISSIBLE`` when R or R2 is
    inadmissible; otherwise ``DECIDED``. Inconclusive counts as matters. Adequacy never stops.

    Raises:
        ValueError: If confirmation runs confirm choices other than the decided ones.
    """
    if not m.c1_passed:
        return Decision("CONTROL_FAILED")
    for k in KINEMATICS:
        for ref in ("R", "R2"):
            if not m.admissible.get(f"{ref}_{k}", False):
                return Decision("REFERENCE_INADMISSIBLE")
    a = assess(m, thresholds=thresholds)
    choices: dict[str, str] = {}
    defaulted: dict[str, dict] = {}
    for axis in AXES:
        boxes = AXIS_BOXES[axis]
        index = next(
            (i for i, b in enumerate(boxes) if a.pooled[b] == DOESNT_MATTER), len(boxes)
        )
        choices[axis] = AXIS_OPTIONS[axis][index]
        cheaper = [
            b
            for b in boxes[:index]
            if a.pooled[b] == INCONCLUSIVE and a.noise_only_pooled[b] == DOESNT_MATTER
        ]
        defaulted[axis] = {
            "defaulted": bool(cheaper),
            "by": sorted({g for b in cheaper for g in a.default_groups[b]}),
        }
    production = production_box(choices, fallback_mode=fallback_mode)
    matched = match_box(production, fallback_mode=fallback_mode)
    common = {
        "choices": choices,
        "production_box": production,
        "defaulted": defaulted,
        "assessment": a,
    }
    if matched is not None:
        if matched == "R" or a.pooled[matched] == DOESNT_MATTER:
            return Decision(
                "DECIDED", box=production, box_name=matched, tag="matched", **common
            )
    else:
        if m.confirmation is not None:
            if tuple(m.confirmation) != tuple(choices[x] for x in AXES):
                raise ValueError(
                    f"the confirmation runs confirm {m.confirmation}, not the decided "
                    f"{tuple(choices[x] for x in AXES)}"
                )
            if a.pooled[CONFIRM] == DOESNT_MATTER:
                return Decision(
                    "DECIDED",
                    box=production,
                    tag="confirmed",
                    confirmation_needed=True,
                    **common,
                )
    name = confirmed_fallback(choices, a.pooled)
    box = fallback_box(BOXES[name]) if fallback_mode else BOXES[name]
    return Decision(
        "DECIDED",
        box=box,
        box_name=name,
        tag="fallback_to_confirmed",
        confirmation_needed=matched is None,
        **common,
    )


# --------------------------------------------------------------------------- controls
# Spec requirement "Pilot controls and fallback".

CORPUS_DATASET = "examples/prelim_sweep/dataset.parquet"
C1_CONFIG = "s55_f115_p30"
C1_DECLARED_STEPS = 3478
PROBE_STEPS = 400
S55_F_STAR = 1.15
C2_DECLARED_STEPS = 2000


def c1_reference(repo_root: Path | str) -> pd.DataFrame:
    """The committed corpus rows of s55_f115_p30 (C1's reference)."""
    return pd.read_parquet(
        Path(repo_root) / CORPUS_DATASET, filters=[("config_name", "==", C1_CONFIG)]
    )


def c1(
    run_csv: Path | str, reference: pd.DataFrame, *, probe: bool = False
) -> ForceComparison:
    """C1: CUR_WALL × s55 reproduces the corpus rows over the first 3,478 (probe: 400) steps."""
    return compare_force_csv(
        run_csv,
        reference,
        config_name="CUR_WALL_s55",
        dt=DT,
        run_stop_time=N_BEATS / S55_F_STAR,
        reference_stop_time=2 / S55_F_STAR,
        declared_steps=PROBE_STEPS if probe else C1_DECLARED_STEPS,
    )


def c2(run_csv: Path | str, repo_root: Path | str) -> ForceComparison:
    """C2: CUR_OUT × val against the pinned, de-duplicated T2a CSV over 2,000 steps."""
    _, reference = c2_reference(repo_root)
    return compare_force_csv(
        run_csv,
        reference,
        config_name="CUR_OUT_val",
        dt=DT,
        run_stop_time=N_BEATS / 1.0,
        reference_stop_time=1.0,
        declared_steps=C2_DECLARED_STEPS,
    )


@dataclass(frozen=True)
class C4Result:
    """C4's per-coefficient distance and limit, and whether every one is within its limit."""

    passed: bool
    distances: dict[str, float]
    limits: dict[str, float]


def c4(
    a40: pd.DataFrame,
    gh04: pd.DataFrame,
    *,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> C4Result:
    """C4: the A40 probe against the gh-04 probe, over rows with phase ≥ ``PHASE_START``.

    D is normalised by the gh-04 peak within the probe; it passes when every coefficient's D
    is at most ``C4_TAU_FRACTION · τ_c``.
    """
    run = a40[a40["phase"].to_numpy(dtype=float) >= PHASE_START]
    ref = gh04[gh04["phase"].to_numpy(dtype=float) >= PHASE_START]
    out: dict[str, float] = {}
    limits: dict[str, float] = {}
    for c in COEFFICIENTS:
        limits[c] = C4_TAU_FRACTION * thresholds.tau(c)
        with np.errstate(all="ignore"):
            peak = (
                float(np.max(np.abs(ref[c].to_numpy(dtype=float)))) if len(ref) else 0.0
            )
            value = (
                _dist(run, ref, c, peak)[0]
                if len(run) and math.isfinite(peak) and peak != 0
                else math.inf
            )
        out[c] = value if math.isfinite(value) else math.inf
    return C4Result(all(out[c] <= limits[c] for c in COEFFICIENTS), out, limits)


def c4_bit_level(a40_csv: Path | str, gh04_csv: Path | str) -> ForceComparison:
    """C4's reported bit-level check: ``compare_force_csv`` over the 400 probe steps."""
    reference = deduplicate_init_iter_rows(
        pd.read_csv(gh04_csv), name="C4 gh-04 probe", csv_path=gh04_csv
    )
    stop = N_BEATS / S55_F_STAR
    return compare_force_csv(
        a40_csv,
        reference,
        config_name="C4",
        dt=DT,
        run_stop_time=stop,
        reference_stop_time=stop,
        declared_steps=PROBE_STEPS,
    )


# --------------------------------------------------------------------------- pins
# Spec requirement "Pilot launch, records, pins and provenance". Every run record stores the
# SHA-256 of these two files, and a hash per pinned definition (boundary_pilot_report). The
# tuples are closed: tests/test_boundary_pilot_report.py checks that every mosquito_cfd
# function, class or module constant used by this module or by a pinned definition is pinned.

GATED_FILES: tuple[str, ...] = (
    "examples/boundary_pilot/PREREGISTRATION.md",
    "src/mosquito_cfd/benchmarks/boundary_pilot.py",
)
PINNED_FUNCTIONS: tuple[str, ...] = (
    "mosquito_cfd._json_loader:load_json_clear_error",
    "mosquito_cfd.benchmarks.flapping_wing:_validate_rotation",
    "mosquito_cfd.benchmarks.flapping_wing:body_frame_coefficients",
    "mosquito_cfd.benchmarks.flapping_wing:body_frame_overall_match",
    "mosquito_cfd.benchmarks.flapping_wing:reconstruct_wing_body_forces",
    "mosquito_cfd.benchmarks.wing_kinematics:_rx",
    "mosquito_cfd.benchmarks.wing_kinematics:_ry",
    "mosquito_cfd.benchmarks.wing_kinematics:_rz",
    "mosquito_cfd.benchmarks.wing_kinematics:euler_angles",
    "mosquito_cfd.benchmarks.wing_kinematics:rotation_matrix",
    "mosquito_cfd.benchmarks.wing_kinematics:rotation_matrix_legacy",
    "mosquito_cfd.force_surrogate.dataset:_check_numeric_columns",
    "mosquito_cfd.force_surrogate.dataset:_extract_config",
    "mosquito_cfd.force_surrogate.dataset:_moment_origin",
    "mosquito_cfd.force_surrogate.dataset:_read_hinge",
    "mosquito_cfd.force_surrogate.dataset:_resolve_deck",
    "mosquito_cfd.force_surrogate.dataset:_verify_deck_sha256",
    "mosquito_cfd.force_surrogate.dataset:deduplicate_init_iter_rows",
    "mosquito_cfd.force_surrogate.geometry_guard:read_deck_value",
    "mosquito_cfd.force_surrogate.normalization:compute_force_coefficients",
    "mosquito_cfd.force_surrogate.normalization:compute_force_reference",
    "mosquito_cfd.force_surrogate.normalization:compute_moment_coefficient",
    "mosquito_cfd.force_surrogate.normalization:compute_moment_reference",
    "mosquito_cfd.force_surrogate.normalization:force_on_wing",
    "mosquito_cfd.force_surrogate.normalization:shift_moment_reference",
    "mosquito_cfd.force_surrogate.settling:_dist",
    "mosquito_cfd.force_surrogate.settling:_split_beats",
    "mosquito_cfd.force_surrogate.settling:compare_force_csv",
    "mosquito_cfd.force_surrogate.settling:drop_clamped_rows",
    "mosquito_cfd.force_surrogate.settling:print_unit",
    "mosquito_cfd.geometry.vertex_io:read_vertex_file",
)
PINNED_CLASSES: tuple[str, ...] = (
    "mosquito_cfd.benchmarks.flapping_wing:WingBodyFrameDecomposition",
    "mosquito_cfd.force_surrogate.dataset:ConfigExtractionError",
    "mosquito_cfd.force_surrogate.normalization:ForceCoefficients",
    "mosquito_cfd.force_surrogate.normalization:ForceReference",
    "mosquito_cfd.force_surrogate.normalization:MomentCoefficients",
    "mosquito_cfd.force_surrogate.normalization:MomentReference",
    "mosquito_cfd.force_surrogate.settling:ForceComparison",
    "mosquito_cfd.force_surrogate.settling:SettlingDataError",
)
PINNED_CONSTANTS: tuple[str, ...] = (
    "mosquito_cfd.benchmarks.flapping_wing:STEADY_WINDOW_T0",
    "mosquito_cfd.benchmarks.flapping_wing:VAN_VEEN_BAND",
    "mosquito_cfd.benchmarks.flapping_wing:VAN_VEEN_MATCH_TOL",
    "mosquito_cfd.benchmarks.flapping_wing:_CHORD_AXIS",
    "mosquito_cfd.benchmarks.flapping_wing:_NORMAL_AXIS",
    "mosquito_cfd.benchmarks.flapping_wing:_REQUIRED_BODY_CSV_COLUMNS",
    "mosquito_cfd.benchmarks.flapping_wing:_SPAN_AXIS",
    "mosquito_cfd.force_surrogate.constants:CHORD",
    "mosquito_cfd.force_surrogate.constants:DT",
    "mosquito_cfd.force_surrogate.constants:RHO",
    "mosquito_cfd.force_surrogate.constants:R_GYRATION",
    "mosquito_cfd.force_surrogate.constants:SPAN",
    "mosquito_cfd.force_surrogate.dataset:_REQUIRED_CSV_COLUMNS",
    "mosquito_cfd.force_surrogate.settling:CLAMP_SLACK",
    "mosquito_cfd.force_surrogate.settling:COMPARE_PRINT_UNITS",
    "mosquito_cfd.force_surrogate.settling:COMPARE_RELATIVE_TO_COLUMN",
    "mosquito_cfd.force_surrogate.settling:COMPLETE_FRACTION",
    "mosquito_cfd.force_surrogate.settling:FORCE_COLUMNS",
)
