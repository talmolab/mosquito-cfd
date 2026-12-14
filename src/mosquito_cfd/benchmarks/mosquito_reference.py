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

import hashlib
import json
import math
import re
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.benchmarks.boundary_pilot import ARENA_BYTES, _deck_items
from mosquito_cfd.benchmarks.flapping_wing import reconstruct_wing_body_forces
from mosquito_cfd.benchmarks.wing_convergence import wing_grid_convergence_3grid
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
from mosquito_cfd.force_surrogate.dataset import deduplicate_init_iter_rows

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
DIAGNOSTIC_WINDOW: tuple[float, float] = (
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


def _as_tuple(value: float | tuple[float, ...]) -> tuple[float, ...]:
    if isinstance(value, tuple):
        return tuple(float(v) for v in value)
    return (float(value),)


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
    """One run: its kinematics, grid spacing, length and host class.

    ``extra_overrides`` is empty for every committed run; a deck key outside the declared set
    given there is refused (:class:`UndeclaredKeyError`).
    """

    name: str
    kinematics: str
    dx: float
    stop_time: float
    host: str
    extra_overrides: tuple[tuple[str, str], ...] = ()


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
        n = extent / dx if _positive_finite(dx) else math.nan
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


# --------------------------------------------------------------------------- run-table checks

RUN_NAME = re.compile(r"[A-Za-z0-9_]+")
#: A corpus configuration name; no run name and no path under the pilot directory may hold one.
CORPUS_NAME = re.compile(r"s\d+_f\d+_p\d+")
#: The kinematics graded against each other; any other kinematics of a table is reported only.
REFERENCE_KINEMATICS = "mref"
CONTROL_KINEMATICS = "val"


class RunTableError(ValueError):
    """A run, probe or kinematics table breaks the requirement "Pilot run matrix"."""


def corpus_name_problems(items: Sequence[str]) -> list[str]:
    """Each path or run name in ``items`` that holds a corpus configuration name."""
    return [
        f"{item}: holds a corpus configuration name ({CORPUS_NAME.pattern})"
        for item in items
        if CORPUS_NAME.search(item)
    ]


def _positive_finite(value: object) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def run_table_problems(
    runs: Sequence[RunRow],
    probes: Sequence[ProbeRow],
    kinematics: Sequence[KinematicsPoint],
) -> list[str]:
    """Every way the tables break the requirement "Pilot run matrix" (empty when valid)."""
    out: list[str] = []
    kin = _kinematics_by_name(kinematics)
    if len(kin) != len(kinematics):
        out.append("a kinematics name appears twice")
    for k in kinematics:
        for field in ("phi_amp_deg", "f_star", "pitch_amp_deg", "nu_star"):
            if not _positive_finite(getattr(k, field)):
                out.append(f"kinematics {k.name}: {field} is not finite and positive")
    names: dict[str, list[str]] = {}
    for item in (*runs, *probes):
        if not isinstance(item.name, str) or not RUN_NAME.fullmatch(item.name):
            out.append(f"name {item.name!r}: not letters, digits and _")
            continue
        names.setdefault(item.name.casefold(), []).append(item.name)
        if item.host not in HOST_LABELS:
            out.append(f"{item.name}: unknown host {item.host}")
        if not _positive_finite(item.stop_time):
            out.append(f"{item.name}: stop_time is not finite and positive")
    for spellings in names.values():
        if len(spellings) > 1:
            out.append(f"name {spellings[0]} appears {len(spellings)} times")
    by_run = {r.name: r for r in runs}
    for r in runs:
        if r.kinematics not in kin:
            out.append(f"{r.name}: unknown kinematics {r.kinematics}")
        try:
            n_cell(r.dx)
        except (TypeError, ValueError) as exc:
            out.append(f"{r.name}: {exc}")
    for p in probes:
        if p.run not in by_run:
            out.append(f"probe {p.name}: no run {p.run}")
    out += corpus_name_problems([*by_run, *(p.name for p in probes)])
    return out


def validate_tables(
    runs: Sequence[RunRow],
    probes: Sequence[ProbeRow],
    kinematics: Sequence[KinematicsPoint],
) -> None:
    """Refuse the tables when they break the requirement "Pilot run matrix".

    Raises:
        RunTableError: Naming every problem.
    """
    problems = run_table_problems(runs, probes, kinematics)
    if problems:
        raise RunTableError("run table refused: " + "; ".join(problems))


# --------------------------------------------------------------------------- decks
# Spec requirement "Pilot decks are generated, checked, and use the decided box".

BASE_DECK = "examples/flapping_wing/inputs.3d.validation"
WING_VERTEX = "examples/flapping_wing/wing.vertex"
#: The boundary pilot's image, by digest (its run records' ``image_digest``).
IMAGE = (
    "ghcr.io/talmolab/mosquito-cfd@sha256:"
    "bdfbc990f31b446b691126ca6453e816974d00ae5749f2f377d6d55a40f90271"
)
PILOT_DIR = "examples/mosquito_reference"
MANIFEST_NAME = "mref_manifest.json"
MANIFEST_SCHEMA_VERSION = 1
DECK_DIR = "decks"
DECK_PREFIX = "inputs.3d."
#: The eleven keys of the coordinate-convention ``boundary-decided`` block, at its values.
DECIDED_BOX: dict[str, str] = {
    "geometry.prob_lo": "0. -4. 0.",
    "geometry.prob_hi": "8. 8. 8.",
    "geometry.is_periodic": "0 0 0",
    "ns.lo_bc": "2 2 2",
    "ns.hi_bc": "2 2 2",
    "particle_inputs.x": "4.0",
    "particle_inputs.y": "2.0",
    "particle_inputs.z": "4.0",
    "particle_inputs.hinge_x": "4.0",
    "particle_inputs.hinge_y": "0.5",
    "particle_inputs.hinge_z": "4.0",
}
STROKE_KEY = "particle_inputs.kinematics_stroke_amp"
FREQUENCY_KEY = "particle_inputs.kinematics_frequency"
PITCH_KEY = "particle_inputs.kinematics_pitch_amp"
ARENA_KEY = "amrex.the_arena_init_size"
DECLARED_KEYS = frozenset(
    {
        *DECIDED_BOX,
        "amr.n_cell",
        "ns.vel_visc_coef",
        STROKE_KEY,
        FREQUENCY_KEY,
        PITCH_KEY,
        "ns.fixed_dt",
        "ns.cfl",
        "max_step",
        "stop_time",
        "amr.plot_int",
        "amr.check_int",
        ARENA_KEY,
    }
)


class UndeclaredKeyError(ValueError):
    """A pilot deck would set a key outside :data:`DECLARED_KEYS`."""


def _number(value: float) -> str:
    return repr(float(value))


def run_overrides(row: RunRow, kin: KinematicsPoint) -> dict[str, str]:
    """Every key the deck of ``row`` sets (its ``extra_overrides`` last)."""
    out = dict(DECIDED_BOX)
    out.update(
        {
            "amr.n_cell": _cells(row.dx),
            "ns.vel_visc_coef": _number(kin.nu_star),
            STROKE_KEY: _number(kin.phi_amp_deg),
            FREQUENCY_KEY: _number(kin.f_star),
            PITCH_KEY: _number(kin.pitch_amp_deg),
            "ns.fixed_dt": _number(FIXED_DT),
            "ns.cfl": _number(CFL),
            "max_step": str(max_step_for(row.stop_time)),
            "stop_time": _number(row.stop_time),
            "amr.plot_int": "-1",
            "amr.check_int": "-1",
            ARENA_KEY: str(ARENA_BYTES[row.host]),
        }
    )
    out.update(dict(row.extra_overrides))
    return out


def probe_overrides(
    probe: ProbeRow, row: RunRow, kin: KinematicsPoint
) -> dict[str, str]:
    """The keys of ``probe``'s deck: its run's, with only ``stop_time`` and ``max_step`` changed."""
    out = run_overrides(row, kin)
    out["stop_time"] = _number(probe.stop_time)
    out["max_step"] = str(max_step_for(probe.stop_time))
    return out


def render_deck(base_text: str, overrides: Mapping[str, str], *, header: str) -> str:
    """A pilot deck: the base deck's keys in order, with ``overrides`` applied.

    The base deck's comments are not copied; ``header`` is written as a comment block at the top.
    Keys the base lacks are appended in sorted order.

    Raises:
        UndeclaredKeyError: If an override is outside :data:`DECLARED_KEYS`, naming the key.
    """
    for key in overrides:
        if key not in DECLARED_KEYS:
            raise UndeclaredKeyError(f"{key} is not a declared pilot-deck key")
    base = _deck_items(base_text)
    base_keys = {k for k, _ in base}
    lines = [f"# {line}".rstrip() for line in header.split("\n")]
    lines.append("")
    lines += [f"{k} = {overrides.get(k, v)}" for k, v in base]
    lines += [f"{k} = {overrides[k]}" for k in sorted(set(overrides) - base_keys)]
    return "\n".join(lines) + "\n"


def _header(
    name: str, kin: KinematicsPoint, row: RunRow, base_sha: str, of: str
) -> str:
    return (
        f"Mosquito reference pilot deck {name} (OpenSpec change add-mosquito-reference-point).\n"
        "Generated by `scripts/mosquito_reference.py decks`; do not edit.\n"
        f"Base deck: {BASE_DECK} (sha256 {base_sha}).\n"
        f"Kinematics {kin.name}, dx {row.dx!r}, {of}.\n"
        "It differs from the base only in the keys the spec declares; the base deck's\n"
        "comments are not copied."
    )


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def manifest_bytes(manifest: Mapping) -> bytes:
    """``manifest`` as the committed JSON bytes (indent 2, LF, trailing newline)."""
    return (json.dumps(manifest, indent=2) + "\n").encode("utf-8")


def build_pilot_files(
    repo_root: Path | str,
    *,
    runs: Sequence[RunRow] = RUN_TABLE,
    probes: Sequence[ProbeRow] = PROBE_TABLE,
    kinematics: Sequence[KinematicsPoint] = KINEMATICS,
    image: str = IMAGE,
) -> dict[str, bytes]:
    """Every generated pilot file, relative to :data:`PILOT_DIR`, as bytes.

    The run and probe decks under ``decks/`` and ``mref_manifest.json``. Nothing is written.
    A probe's ``host_class`` is the host it runs on; its deck keeps its run's arena size.

    Raises:
        RunTableError: If the tables are refused.
        UndeclaredKeyError: If a run's ``extra_overrides`` name an undeclared key.
    """
    validate_tables(runs, probes, kinematics)
    root = Path(repo_root)
    kin = _kinematics_by_name(kinematics)
    by_run = {r.name: r for r in runs}
    base_bytes = (root / BASE_DECK).read_bytes()
    base_text, base_sha = base_bytes.decode("utf-8"), _sha256(base_bytes)
    files: dict[str, bytes] = {}
    decks: list[dict] = []

    def add(
        name: str,
        kind: str,
        row: RunRow,
        stop_time: float,
        host: str,
        overrides,
        of: str,
    ):
        k = kin[row.kinematics]
        text = render_deck(
            base_text, overrides, header=_header(name, k, row, base_sha, of)
        )
        path = f"{DECK_DIR}/{DECK_PREFIX}{name}"
        data = text.encode("utf-8")
        files[path] = data
        decks.append(
            {
                "name": name,
                "kind": kind,
                "run": row.name,
                "path": path,
                "sha256": _sha256(data),
                "kinematics": k.name,
                "dx": row.dx,
                "n_cell": list(n_cell(row.dx)),
                "nu_star": k.nu_star,
                "host_class": host,
                "stop_time": stop_time,
                "max_step": max_step_for(stop_time),
            }
        )

    for row in runs:
        add(
            row.name,
            "run",
            row,
            row.stop_time,
            row.host,
            run_overrides(row, kin[row.kinematics]),
            f"host {HOST_LABELS[row.host]}",
        )
    for probe in probes:
        row = by_run[probe.run]
        add(
            probe.name,
            "probe",
            row,
            probe.stop_time,
            probe.host,
            probe_overrides(probe, row, kin[row.kinematics]),
            f"probe of {row.name}, runs on {HOST_LABELS[probe.host]}",
        )
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "generator": "scripts/mosquito_reference.py decks",
        "spec": "openspec capability mosquito-reference-pilot "
        "(change add-mosquito-reference-point)",
        "image": image,
        "fixed_dt": FIXED_DT,
        "base_deck": {"path": BASE_DECK, "sha256": base_sha},
        "wing_vertex": {
            "path": WING_VERTEX,
            "sha256": _sha256((root / WING_VERTEX).read_bytes()),
        },
        "kinematics": {
            k.name: {
                "phi_amp_deg": k.phi_amp_deg,
                "f_star": k.f_star,
                "pitch_amp_deg": k.pitch_amp_deg,
                "nu_star": k.nu_star,
            }
            for k in kinematics
        },
        "decks": decks,
    }
    files[MANIFEST_NAME] = manifest_bytes(manifest)
    return dict(sorted(files.items()))


def _deck_files(pilot_dir: Path) -> list[Path]:
    folder = pilot_dir / DECK_DIR
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.rglob("*") if p.is_file())


def check_pilot_files(files: Mapping[str, bytes], pilot_dir: Path | str) -> list[str]:
    """Differences between generated ``files`` and ``pilot_dir`` (empty when identical).

    Each missing or differing file, and each file under ``decks/`` that is not generated, is
    named. Nothing is written.
    """
    pilot_dir = Path(pilot_dir)
    out: list[str] = []
    for rel, data in files.items():
        path = pilot_dir / rel
        if not path.is_file():
            out.append(f"{rel}: missing")
        elif path.read_bytes() != data:
            out.append(f"{rel}: differs from the regenerated bytes")
    for path in _deck_files(pilot_dir):
        rel = path.relative_to(pilot_dir).as_posix()
        if rel not in files:
            out.append(f"{rel}: not a generated deck")
    return out


def write_pilot_files(files: Mapping[str, bytes], pilot_dir: Path | str) -> list[str]:
    """Write ``files`` (bytes, so LF stays LF) and remove decks that are no longer generated.

    Returns:
        The removed decks, relative to ``pilot_dir``.

    Raises:
        ValueError: Before writing anything, if a file under ``decks/`` that is not generated
            is not a deck (its name does not start with ``inputs.3d.``), naming it.
    """
    pilot_dir = Path(pilot_dir)
    stale: list[Path] = []
    for path in _deck_files(pilot_dir):
        rel = path.relative_to(pilot_dir).as_posix()
        if rel in files:
            continue
        if not path.name.startswith(DECK_PREFIX):
            raise ValueError(
                f"{rel}: not a deck; decks writes nothing while a file other than a deck is "
                f"under {DECK_DIR}/"
            )
        stale.append(path)
    for path in stale:
        path.unlink()
    for rel, data in files.items():
        path = pilot_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return [p.relative_to(pilot_dir).as_posix() for p in stale]


# --------------------------------------------------------------------------- half-stroke peaks
# Spec requirement "The resolution outcome is decided by a pre-registered rule".

COMPONENTS: tuple[str, ...] = ("normal", "chord")
#: AMReX's out-of-memory abort text (AMReX 2e4b667, Src/Base/AMReX_Arena.cpp lines 174, 216,
#: 700 and 717, the AMREX_COMMIT of docker/build-args.env).
ARENA_FAILURE_PATTERNS: tuple[str, ...] = (
    "Arena out of memory!!!",
    "Out of memory, see message above",
    "Out of CPU memory: got nullptr from std::malloc",
    "Out of CPU pinned memory: got nullptr from host malloc",
)


class WindowError(ValueError):
    """A half-stroke window does not hold every step index of its range."""


def steps_per_beat(f_star: float) -> int:
    """N = round(1 / (f* · FIXED_DT))."""
    return round(1.0 / (f_star * FIXED_DT))


def half_stroke_window(centre: float, f_star: float) -> tuple[int, int]:
    """``[lo, hi)``: the steps of the half-stroke centred at τ = ``centre``."""
    n = steps_per_beat(f_star)
    return round((centre - 0.25) * n), round((centre + 0.25) * n)


def edge_steps(f_star: float) -> int:
    """M = ceil(EDGE_MARGIN · N), the steps a peak keeps from each window edge."""
    return math.ceil(round(EDGE_MARGIN * steps_per_beat(f_star), 9))


def check_step_index(rows: pd.DataFrame) -> None:
    """Refuse rows whose finite time does not give their ``iStep`` (n = round(t / FIXED_DT)).

    The writer prints time to six significant digits, so n comes from time only while it
    agrees with the exact ``iStep`` column; rows with a non-finite time are left to the
    finite-value check.

    Raises:
        ValueError: Naming the first row whose n differs from its ``iStep``.
    """
    time = rows["time"].to_numpy(dtype=float)
    istep = rows["iStep"].to_numpy(dtype=float)
    finite = np.isfinite(time)
    n = np.rint(time[finite] / FIXED_DT)
    bad = np.flatnonzero(n != istep[finite])
    if bad.size:
        i = bad[0]
        raise ValueError(
            f"the row at time {float(time[finite][i])!r} gives step {int(n[i])}, but its "
            f"iStep is {istep[finite][i]:g}"
        )


def body_frame(
    csv_path: Path | str, kin: KinematicsPoint, *, name: str
) -> pd.DataFrame:
    """A run's body-frame coefficients, one row per step: ``n``, ``time``, ``normal``, ``chord``.

    The duplicate t = 0 rows of ``ns.init_iter`` are dropped by ``deduplicate_init_iter_rows``,
    and the remaining rows are written to a temporary CSV for ``reconstruct_wing_body_forces``,
    which reads a path. ``n`` is round(t / FIXED_DT), and must equal the CSV's ``iStep``.

    Raises:
        ValueError: From ``deduplicate_init_iter_rows`` (a repeated step other than 0), when a
            row's ``n`` differs from its ``iStep``, or from the reconstruction.
    """
    raw = pd.read_csv(csv_path)
    rows = deduplicate_init_iter_rows(raw, name=name, csv_path=csv_path)
    check_step_index(rows)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "rows.csv"
        rows.to_csv(path, index=False)
        decomp = reconstruct_wing_body_forces(
            path,
            f_star=kin.f_star,
            phi_amp_deg=kin.phi_amp_deg,
            pitch_amp_deg=kin.pitch_amp_deg,
        )
    time = np.asarray(decomp.time, dtype=float)
    steps = np.rint(time / FIXED_DT)
    return pd.DataFrame(
        {
            "n": steps,
            "time": time,
            "normal": np.asarray(decomp.cf_normal, dtype=float),
            "chord": np.asarray(decomp.cf_chord, dtype=float),
        }
    )


def half_stroke_peak(
    frame: pd.DataFrame, centre: float, component: str, f_star: float
) -> dict:
    """The maximum of ``|component|`` in the half-stroke centred at τ = ``centre``.

    Returns:
        ``value`` (the maximum, sign removed), ``step`` and ``phase`` (step / N, in beats), and
        ``interior`` (at least :func:`edge_steps` from both window edges).

    Raises:
        WindowError: If the window does not hold every step index of its range exactly once.
    """
    lo, hi = half_stroke_window(centre, f_star)
    steps = frame["n"].to_numpy(dtype=float)
    inside = (steps >= lo) & (steps < hi)
    held = steps[inside]
    expected = np.arange(lo, hi, dtype=float)
    if len(held) != hi - lo or not np.array_equal(np.sort(held), expected):
        missing = np.setdiff1d(expected, held)
        repeated = len(held) - len(np.unique(held))
        detail = (
            f"step {int(missing[0])} missing"
            if missing.size
            else f"{repeated} repeated"
        )
        raise WindowError(
            f"the half-stroke centred at τ = {centre!r} (steps {lo} to {hi - 1}) does not "
            f"hold every step: {detail}"
        )
    values = np.abs(frame[component].to_numpy(dtype=float)[inside])
    i = int(np.argmax(values))
    n = int(held[i])
    m = edge_steps(f_star)
    return {
        "value": float(values[i]),
        "step": n,
        "phase": n / steps_per_beat(f_star),
        "interior": bool(n - lo >= m and (hi - 1) - n >= m),
    }


def peak_key(centre: float, component: str) -> str:
    """The key of a (half-stroke, component) pair, as ``"1.5/normal"``."""
    return f"{centre!r}/{component}"


def dt_matches(dt_min_interior: float | None) -> bool:
    """Whether ``dt_min_interior`` equals ``FIXED_DT`` to rel ``DT_REL_TOL``."""
    return (
        dt_min_interior is not None
        and math.isfinite(dt_min_interior)
        and abs(dt_min_interior - FIXED_DT) <= DT_REL_TOL * FIXED_DT
    )


def _reached(frame: pd.DataFrame, stop_time: float) -> bool:
    steps = frame["n"].to_numpy(dtype=float)
    return bool(steps.size) and np.nanmax(steps) + 1 >= round(stop_time / FIXED_DT)


def _finite(frame: pd.DataFrame) -> bool:
    return bool(np.all(np.isfinite(frame[["time", *COMPONENTS]].to_numpy(dtype=float))))


def run_entry(
    frame: pd.DataFrame,
    *,
    kin: KinematicsPoint,
    stop_time: float,
    dt_min_interior: float | None,
    centres: Sequence[float],
) -> dict:
    """A run's entry of the outcome mapping: admissibility, its reasons, and its peaks.

    A run is admissible when it reached ``stop_time``, its coefficients are finite, its
    ``dt_min_interior`` equals ``FIXED_DT``, and every window of ``centres`` holds every step.
    """
    reasons: list[str] = []
    if not dt_matches(dt_min_interior):
        reasons.append(
            f"dt_min_interior {dt_min_interior!r} is not ns.fixed_dt {FIXED_DT!r}"
        )
    finite = _finite(frame)
    if not finite:
        reasons.append("a force value is not finite")
    elif not _reached(frame, stop_time):
        reasons.append(f"it stopped before its stop_time {stop_time!r}")
    peaks: dict[str, dict] = {}
    if finite:
        for centre in centres:
            try:
                for component in COMPONENTS:
                    peaks[peak_key(centre, component)] = half_stroke_peak(
                        frame, centre, component, kin.f_star
                    )
            except WindowError as exc:  # the window, not the component, lacks the step
                reasons.append(str(exc))
    return {"admissible": not reasons, "reasons": reasons, "peaks": peaks}


def probe_problems(
    frame: pd.DataFrame | None,
    *,
    stop_time: float,
    dt_min_interior: float | None,
    log_text: str,
) -> list[str]:
    """Why a probe is not admissible (empty when it is).

    It must reach its own ``stop_time``, have ``dt_min_interior`` equal to ``FIXED_DT``, a
    finite force CSV, and no log line matching :data:`ARENA_FAILURE_PATTERNS`.
    """
    out: list[str] = []
    for line in log_text.splitlines():
        if any(p in line for p in ARENA_FAILURE_PATTERNS):
            out.append(f"the log shows an arena allocation failure: {line.strip()!r}")
            break
    if not dt_matches(dt_min_interior):
        out.append(
            f"dt_min_interior {dt_min_interior!r} is not ns.fixed_dt {FIXED_DT!r}"
        )
    if frame is None:
        out.append("no force CSV")
    elif not _finite(frame):
        out.append("a force value is not finite")
    elif not _reached(frame, stop_time):
        out.append(f"it stopped before its stop_time {stop_time!r}")
    return out


# --------------------------------------------------------------------------- the outcome rule

AS_RESOLVED_AS_VAL = "AS_RESOLVED_AS_VAL"
LESS_RESOLVED_THAN_VAL = "LESS_RESOLVED_THAN_VAL"
INCONCLUSIVE = "INCONCLUSIVE"
NOT_GRADED = "NOT_GRADED"
OUTCOMES: tuple[str, ...] = (
    AS_RESOLVED_AS_VAL,
    LESS_RESOLVED_THAN_VAL,
    INCONCLUSIVE,
    NOT_GRADED,
)


def launch_gate_probes(
    runs: Sequence[RunRow] = RUN_TABLE, probes: Sequence[ProbeRow] = PROBE_TABLE
) -> tuple[str, ...]:
    """The probes that gate the full runs: each probe of a kinematics' finest run.

    The full runs start only if every one of these is admissible (``VAL_F_PROBE`` and
    ``MREF_F_PROBE`` in the committed tables).
    """
    finest = {grid_triple(runs, r.kinematics)[-1].name for r in runs}
    return tuple(p.name for p in probes if p.run in finest)


def grid_triple(runs: Sequence[RunRow], kinematics: str) -> list[RunRow]:
    """The three finest runs of ``kinematics``, coarse to fine.

    Raises:
        RunTableError: If it has fewer than three runs.
    """
    rows = sorted((r for r in runs if r.kinematics == kinematics), key=lambda r: -r.dx)
    if len(rows) < 3:
        raise RunTableError(
            f"kinematics {kinematics}: {len(rows)} grids; a triple needs 3"
        )
    return rows[-3:]


def p_obs_in_band(p_obs: float) -> bool:
    """Whether the observed order is finite and in [P_OBS_MIN, P_OBS_MAX], both ends included."""
    return math.isfinite(p_obs) and P_OBS_MIN <= p_obs <= P_OBS_MAX


def comparability_problems(entry: Mapping) -> list[str]:
    """Why one kinematics' triple of a pair is not comparable (empty when it is).

    ``entry`` holds ``peaks`` (coarse, medium, fine), ``steps``, ``interior``, ``grader`` (the
    ``wing_grid_convergence_3grid`` dict, or None) and ``error`` (its ``ValueError``, or None).
    """
    out: list[str] = []
    if not all(entry["interior"]):
        out.append("a peak is not interior")
    if entry["error"] is not None:
        out.append(f"the grader refused the triple: {entry['error']}")
    else:
        c, m, f = entry["peaks"]
        if not (m - c) * (f - m) > 0:
            out.append("the triple is not strictly monotone")
        p_obs = entry["grader"]["observed_order"]
        if not p_obs_in_band(p_obs):
            out.append(f"p_obs {p_obs!r} is outside [{P_OBS_MIN}, {P_OBS_MAX}]")
        elif not math.isfinite(entry["grader"]["gci_fine"]):
            out.append("gci_fine is not finite")
    shift = abs(entry["steps"][2] - entry["steps"][1])
    if not shift <= round(MAX_PHASE_SHIFT * entry["steps_per_beat"], 9):
        out.append(
            f"the peak moves {shift / entry['steps_per_beat']!r} of a beat from medium to fine"
        )
    return out


def kinematics_pair(
    runs_map: Mapping[str, Mapping],
    triple: Sequence[RunRow],
    key: str,
    f_star: float,
) -> dict:
    """One kinematics' triple of a pair, graded by ``wing_grid_convergence_3grid``."""
    peaks = [runs_map[r.name]["peaks"][key] for r in triple]
    entry: dict = {
        "runs": [r.name for r in triple],
        "peaks": [p["value"] for p in peaks],
        "steps": [p["step"] for p in peaks],
        "phases": [p["phase"] for p in peaks],
        "interior": [p["interior"] for p in peaks],
        "steps_per_beat": steps_per_beat(f_star),
        "grader": None,
        "error": None,
    }
    try:
        entry["grader"] = wing_grid_convergence_3grid(
            *entry["peaks"], r=REFINEMENT_RATIO
        )
    except ValueError as exc:
        entry["error"] = str(exc)
    entry["problems"] = comparability_problems(entry)
    return entry


def pair_results(
    mapping: Mapping,
    centres: Sequence[float],
    *,
    runs: Sequence[RunRow] = RUN_TABLE,
    kinematics: Sequence[KinematicsPoint] = KINEMATICS,
) -> dict[str, dict[str, dict]]:
    """Every pair of ``centres`` × components, graded per kinematics (key → kinematics → entry)."""
    runs_map = mapping["runs"]
    out: dict[str, dict[str, dict]] = {}
    for centre in centres:
        for component in COMPONENTS:
            key = peak_key(centre, component)
            out[key] = {
                k.name: kinematics_pair(
                    runs_map, grid_triple(runs, k.name), key, k.f_star
                )
                for k in kinematics
            }
    return out


def not_graded_reasons(mapping: Mapping, runs: Sequence[RunRow]) -> list[str]:
    """Each run that is missing or inadmissible, with the reason."""
    out: list[str] = []
    for row in runs:
        entry = mapping["runs"].get(row.name)
        if entry is None:
            out.append(f"{row.name}: missing")
        elif not entry["admissible"]:
            out.append(f"{row.name}: {'; '.join(entry['reasons'])}")
    return out


def gci_threshold(gci_control: float) -> float:
    """The pass threshold of a pair: max(gci_fine of the control, GCI_FLOOR)."""
    return max(gci_control, GCI_FLOOR)


def decide(pairs: Mapping[str, Mapping[str, Mapping]]) -> dict:
    """The outcome of graded pairs: failing pairs first, then non-comparable ones."""
    failing: list[str] = []
    not_comparable: list[str] = []
    summary: dict[str, dict] = {}
    for key, per in pairs.items():
        ref, ctrl = per[REFERENCE_KINEMATICS], per[CONTROL_KINEMATICS]
        problems = [
            f"{name}: {p}"
            for name, entry in ((REFERENCE_KINEMATICS, ref), (CONTROL_KINEMATICS, ctrl))
            for p in entry["problems"]
        ]
        if problems:
            not_comparable.append(f"{key}: {'; '.join(problems)}")
            summary[key] = {"comparable": False, "passes": None}
            continue
        g_ref, g_ctrl = ref["grader"]["gci_fine"], ctrl["grader"]["gci_fine"]
        threshold = gci_threshold(g_ctrl)
        passes = g_ref <= threshold
        summary[key] = {"comparable": True, "passes": passes}
        if not passes:
            failing.append(
                f"{key}: gci_fine({REFERENCE_KINEMATICS}) {g_ref!r} > "
                f"max(gci_fine({CONTROL_KINEMATICS}) {g_ctrl!r}, GCI_FLOOR {GCI_FLOOR!r})"
            )
    if failing:
        return {"outcome": LESS_RESOLVED_THAN_VAL, "reasons": failing, "pairs": summary}
    if not_comparable:
        return {"outcome": INCONCLUSIVE, "reasons": not_comparable, "pairs": summary}
    return {"outcome": AS_RESOLVED_AS_VAL, "reasons": [], "pairs": summary}


def outcome(
    mapping: Mapping,
    *,
    runs: Sequence[RunRow] = RUN_TABLE,
    kinematics: Sequence[KinematicsPoint] = KINEMATICS,
    pairs: Mapping[str, Mapping[str, Mapping]] | None = None,
) -> dict:
    """The pilot's outcome from one mapping (``runs``: per run, admissibility and peaks).

    The mapping's ``diagnostics`` are never read. ``pairs`` passes graded pairs already computed
    by :func:`pair_results` (the report grades each pair once).
    """
    missing = not_graded_reasons(mapping, runs)
    if missing:
        return {"outcome": NOT_GRADED, "reasons": missing, "pairs": {}}
    if pairs is None:
        pairs = pair_results(mapping, GRADED_CENTRES, runs=runs, kinematics=kinematics)
    return decide(pairs)


# --------------------------------------------------------------------------- pins
# Spec requirement "Pilot runs carry provenance and pins". The closure of these pins is checked
# by ``mosquito_reference_report.closure_problems_for`` (empty for this module).

GATED_FILES: tuple[str, ...] = (
    "examples/mosquito_reference/PREREGISTRATION.md",
    "src/mosquito_cfd/benchmarks/mosquito_reference.py",
)
PINNED_FUNCTIONS: tuple[str, ...] = (
    "mosquito_cfd.benchmarks.boundary_pilot:_deck_items",
    "mosquito_cfd.benchmarks.boundary_pilot_report:_deviation_ok",
    "mosquito_cfd.benchmarks.boundary_pilot_report:_git_is_ancestor",
    "mosquito_cfd.benchmarks.boundary_pilot_report:build_args_iamrex",
    "mosquito_cfd.benchmarks.flapping_wing:_validate_rotation",
    "mosquito_cfd.benchmarks.flapping_wing:body_frame_coefficients",
    "mosquito_cfd.benchmarks.flapping_wing:reconstruct_wing_body_forces",
    "mosquito_cfd.benchmarks.wing_convergence:wing_grid_convergence_3grid",
    "mosquito_cfd.benchmarks.wing_kinematics:_rx",
    "mosquito_cfd.benchmarks.wing_kinematics:_ry",
    "mosquito_cfd.benchmarks.wing_kinematics:_rz",
    "mosquito_cfd.benchmarks.wing_kinematics:euler_angles",
    "mosquito_cfd.benchmarks.wing_kinematics:rotation_matrix",
    "mosquito_cfd.benchmarks.wing_kinematics:rotation_matrix_legacy",
    "mosquito_cfd.force_surrogate.dataset:deduplicate_init_iter_rows",
    "mosquito_cfd.force_surrogate.normalization:compute_force_reference",
    "mosquito_cfd.force_surrogate.normalization:force_on_wing",
    # The report's record checks and row selection: which records, rows and runs reach the
    # rule above (user decision 2026-12-14: pinned, so an edit needs a deviations.json entry).
    "mosquito_cfd.benchmarks.mosquito_reference_report:_body",
    "mosquito_cfd.benchmarks.mosquito_reference_report:_has_type",
    "mosquito_cfd.benchmarks.mosquito_reference_report:_kin",
    "mosquito_cfd.benchmarks.mosquito_reference_report:_run_entries",
    "mosquito_cfd.benchmarks.mosquito_reference_report:_sha256_file",
    "mosquito_cfd.benchmarks.mosquito_reference_report:force_column_problem",
    "mosquito_cfd.benchmarks.mosquito_reference_report:force_table",
    "mosquito_cfd.benchmarks.mosquito_reference_report:gpu_matches",
    "mosquito_cfd.benchmarks.mosquito_reference_report:manifest_entry",
    "mosquito_cfd.benchmarks.mosquito_reference_report:merge_refusals",
    "mosquito_cfd.benchmarks.mosquito_reference_report:observed_problems",
    "mosquito_cfd.benchmarks.mosquito_reference_report:probe_admissibility",
    "mosquito_cfd.benchmarks.mosquito_reference_report:raw_force_csvs",
    "mosquito_cfd.benchmarks.mosquito_reference_report:read_table",
    "mosquito_cfd.benchmarks.mosquito_reference_report:record_field_problems",
    "mosquito_cfd.benchmarks.mosquito_reference_report:record_refusals",
    "mosquito_cfd.benchmarks.mosquito_reference_report:run_frames",
    "mosquito_cfd.benchmarks.mosquito_reference_report:select_runs",
)
PINNED_CLASSES: tuple[str, ...] = (
    "mosquito_cfd.benchmarks.flapping_wing:WingBodyFrameDecomposition",
    "mosquito_cfd.force_surrogate.normalization:ForceReference",
)
PINNED_CONSTANTS: tuple[str, ...] = (
    "mosquito_cfd.benchmarks.boundary_pilot:ARENA_BYTES",
    "mosquito_cfd.benchmarks.flapping_wing:_CHORD_AXIS",
    "mosquito_cfd.benchmarks.flapping_wing:_DEGENERATE_CF_FLOOR",
    "mosquito_cfd.benchmarks.flapping_wing:_NORMAL_AXIS",
    "mosquito_cfd.benchmarks.flapping_wing:_REQUIRED_BODY_CSV_COLUMNS",
    "mosquito_cfd.benchmarks.flapping_wing:_SPAN_AXIS",
    "mosquito_cfd.benchmarks.wing_convergence:_DEGENERATE_DENOM_FLOOR",
    "mosquito_cfd.force_surrogate.constants:CHORD",
    "mosquito_cfd.force_surrogate.constants:MOSQUITO_REF_F_STAR",
    "mosquito_cfd.force_surrogate.constants:MOSQUITO_REF_NU_STAR",
    "mosquito_cfd.force_surrogate.constants:MOSQUITO_REF_PHI_AMP_DEG",
    "mosquito_cfd.force_surrogate.constants:MOSQUITO_REF_PITCH_AMP_DEG",
    "mosquito_cfd.force_surrogate.constants:RHO",
    "mosquito_cfd.force_surrogate.constants:R_GYRATION",
    "mosquito_cfd.force_surrogate.constants:SPAN",
    "mosquito_cfd.force_surrogate.constants:VALIDATED_F_STAR",
    "mosquito_cfd.force_surrogate.constants:VALIDATED_NU_STAR",
    "mosquito_cfd.force_surrogate.constants:VALIDATED_PHI_AMP_DEG",
    "mosquito_cfd.force_surrogate.constants:VALIDATED_PITCH_AMP_DEG",
    "mosquito_cfd.benchmarks.mosquito_reference_report:CLUSTER_HOST_CLASS",
    "mosquito_cfd.benchmarks.mosquito_reference_report:DEVIATIONS_NAME",
    "mosquito_cfd.benchmarks.mosquito_reference_report:GPU_LABELS",
    "mosquito_cfd.benchmarks.mosquito_reference_report:KINDS",
    "mosquito_cfd.benchmarks.mosquito_reference_report:RECORD_FIELDS",
    "mosquito_cfd.benchmarks.mosquito_reference_report:RECORD_SCHEMA_VERSION",
    "mosquito_cfd.benchmarks.mosquito_reference_report:TABLE_COLUMNS",
    "mosquito_cfd.benchmarks.mosquito_reference_report:UPSTREAM",
)
