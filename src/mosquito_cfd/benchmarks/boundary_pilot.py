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
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.benchmarks.wing_kinematics import euler_angles, rotation_matrix
from mosquito_cfd.force_surrogate.constants import DT
from mosquito_cfd.force_surrogate.dataset import deduplicate_init_iter_rows
from mosquito_cfd.force_surrogate.geometry_guard import read_deck_value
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
    """``a40`` for R3 (over the A5000's arena cap), ``a5000`` (gh-04) for every other box."""
    return "a40" if box_name == "R3" else "a5000"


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
    return replace(box, name=f"{box.name}_FB", lo_bc=tuple(lo_bc), hi_bc=tuple(hi_bc))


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
        "box": box.name.removesuffix("_FB"),
        "kinematics": kin.name,
        "kind": kind,
        "path": path,
        "sha256": _sha256_bytes(data),
        "host_class": host_class(box.name.removesuffix("_FB")),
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
