"""The pre-registered production-box settling study: constants, run table, decks and rules.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``. The study runs the corpus kinematics for 16 beats in the decided
production box and in far-field reference boxes, and decides with #192's settling rule how many
beats a regenerated corpus needs, and whether the box stays within 2% of the far field over them.

This file is **gated**: its SHA-256 is pinned in every run record, together with
``examples/production_settling/PREREGISTRATION.md``. Both freeze when the PR that adds
``pins.json`` merges; a later change needs a ``deviations.json`` entry. Records, the report and
the figures live in the ungated ``production_settling_report`` module.

The study's run set is data (:data:`RUN_TABLE`): every analysis function takes a run table as an
argument and selects runs by role and kinematics, never by run name.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks.boundary_pilot import BOXES, Box
from mosquito_cfd.benchmarks.boundary_pilot import K_MAX as K_MAX
from mosquito_cfd.benchmarks.boundary_pilot import K_MIN as K_MIN
from mosquito_cfd.benchmarks.boundary_pilot import PHASE_START as PHASE_START
from mosquito_cfd.benchmarks.boundary_pilot import (
    REFERENCE_FRACTION as REFERENCE_FRACTION,
)
from mosquito_cfd.benchmarks.boundary_pilot import STEP_HEADROOM as STEP_HEADROOM
from mosquito_cfd.benchmarks.boundary_pilot import TAU_FORCE as TAU_FORCE
from mosquito_cfd.benchmarks.boundary_pilot import TAU_MOMENT as TAU_MOMENT
from mosquito_cfd.force_surrogate.constants import DT
from mosquito_cfd.force_surrogate.dataset import deduplicate_init_iter_rows
from mosquito_cfd.force_surrogate.geometry_guard import read_deck_value
from mosquito_cfd.force_surrogate.metadata_capture import compute_dt_observations
from mosquito_cfd.force_surrogate.settling import (
    COMPARE_PRINT_UNITS,
    COMPARE_RELATIVE_TO_COLUMN,
    FORCE_COLUMNS,
    Decision,
    RunVerdict,
    _split_beats,
    compare_force_csv,
    decide_beat_count,
    drop_clamped_rows,
    evaluate_run,
    print_unit,
)
from mosquito_cfd.force_surrogate.settling import MIN_BEATS as MIN_BEATS

# --------------------------------------------------------------------------- constants
# Spec requirement "Pre-registered study constants"; pinned to the spec's table and to
# PREREGISTRATION.md's study-constants block by tests/test_production_settling.py. The pilot's
# thresholds and error constants, and #192's settling constants, are imported above.

STUDY_BEATS = 16
PRODUCTION_FRAMES = 20
REFERENCE_FRAMES = 2
C5_BEATS = 4
PROBE_STEPS = 400
C3_MAX_GRID_SIZE = 16
SETTLING_CUT_BEATS = 8
SENSITIVITY_K: tuple[float, ...] = (1.6, 3.0, 6.0)
K_FLOOR_BORROWED = 3
R3_WINDOW_HOURS = 60
R3_RETRY_HOURS = 60

STUDY_CONSTANT_NAMES: tuple[str, ...] = (
    "STUDY_BEATS",
    "PRODUCTION_FRAMES",
    "REFERENCE_FRAMES",
    "C5_BEATS",
    "PROBE_STEPS",
    "C3_MAX_GRID_SIZE",
    "SETTLING_CUT_BEATS",
    "SENSITIVITY_K",
    "K_FLOOR_BORROWED",
    "R3_WINDOW_HOURS",
    "R3_RETRY_HOURS",
)

CHANGE_NAME = "add-production-box-settling"
CAPABILITY = "production-box-settling"
CONSTANTS_REQUIREMENT = "Pre-registered study constants"
CONSTANTS_BLOCK_START = "<!-- study-constants:start -->"
CONSTANTS_BLOCK_END = "<!-- study-constants:end -->"
_VALUES = r"[0-9.eE+-]+(?:\s*,\s*[0-9.eE+-]+)*"
_BLOCK_LINE = re.compile(rf"^([A-Z][A-Z0-9_]*)\s*=\s*({_VALUES})$")
_TABLE_ROW = re.compile(rf"^\|\s*`([A-Z][A-Z0-9_]*)`\s*\|\s*({_VALUES})\s*\|$")


def study_constants() -> dict[str, tuple[float, ...]]:
    """This module's pre-registered constants, by name, each as a tuple of floats."""
    out: dict[str, tuple[float, ...]] = {}
    for name in STUDY_CONSTANT_NAMES:
        value = globals()[name]
        values = value if isinstance(value, tuple) else (value,)
        out[name] = tuple(float(v) for v in values)
    return out


def _lines(text: str) -> list[str]:
    return text.replace("\r\n", "\n").split("\n")


def _store(
    found: dict[str, tuple[float, ...]], name: str, values: str, where: str
) -> None:
    if name in found:
        raise ValueError(f"{where}: {name} appears twice")
    found[name] = tuple(float(v) for v in values.split(","))


def requirement_text(spec_text: str, requirement: str) -> str:
    """The body of the spec requirement named ``requirement``, up to the next heading.

    Raises:
        ValueError: If the requirement's heading is not found exactly once.
    """
    lines = _lines(spec_text)
    heading = f"### Requirement: {requirement}"
    starts = [i for i, line in enumerate(lines) if line.strip() == heading]
    if len(starts) != 1:
        raise ValueError(
            f"expected one requirement {requirement!r}, found {len(starts)}"
        )
    body: list[str] = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("### ") or line.startswith("## "):
            break
        body.append(line)
    return "\n".join(body)


def parse_spec_constants(spec_text: str) -> dict[str, tuple[float, ...]]:
    """The constants of the spec requirement "Pre-registered study constants".

    One ``| `NAME` | value[, value ...] |`` row each; rows elsewhere in the spec are not read.

    Raises:
        ValueError: If the requirement is missing, has no constant row, or a name repeats.
    """
    found: dict[str, tuple[float, ...]] = {}
    for line in _lines(requirement_text(spec_text, CONSTANTS_REQUIREMENT)):
        match = _TABLE_ROW.match(line.strip())
        if match:
            _store(found, match.group(1), match.group(2), "constants table")
    if not found:
        raise ValueError("constants table: no constant row found")
    return found


def read_constants_block(text: str) -> dict[str, tuple[float, ...]]:
    """The constants of ``PREREGISTRATION.md``'s ``study-constants`` block.

    The block sits between :data:`CONSTANTS_BLOCK_START` and :data:`CONSTANTS_BLOCK_END` and
    holds one ``NAME = value[, value ...]`` per line; code fences inside it are ignored.

    Raises:
        ValueError: If either anchor is missing or repeated, a line is not ``NAME = value``, a
            name repeats, or the block holds no constant.
    """
    if text.count(CONSTANTS_BLOCK_START) != 1 or text.count(CONSTANTS_BLOCK_END) != 1:
        raise ValueError(
            "expected exactly one study-constants block "
            f"({CONSTANTS_BLOCK_START} ... {CONSTANTS_BLOCK_END})"
        )
    body = text.split(CONSTANTS_BLOCK_START, 1)[1].split(CONSTANTS_BLOCK_END, 1)[0]
    found: dict[str, tuple[float, ...]] = {}
    for line in _lines(body):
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
    spec: Mapping[str, Sequence[float]],
    preregistration: Mapping[str, Sequence[float]],
    *,
    module: Mapping[str, Sequence[float]] | None = None,
) -> list[str]:
    """Every disagreement between the spec, ``PREREGISTRATION.md`` and this module.

    Args:
        spec: The spec's constants (:func:`parse_spec_constants`).
        preregistration: The block's constants (:func:`read_constants_block`).
        module: This module's constants; :func:`study_constants` when omitted.

    Returns:
        One message per missing, extra or differing constant; empty when all three agree.
    """
    module = study_constants() if module is None else module
    out = [
        f"{name}: missing from production_settling.py"
        for name in STUDY_CONSTANT_NAMES
        if name not in module
    ]
    for label, values in (("spec", spec), ("PREREGISTRATION.md", preregistration)):
        for name in STUDY_CONSTANT_NAMES:
            if name not in values:
                out.append(f"{name}: missing from {label}")
            elif name in module and tuple(values[name]) != tuple(module[name]):
                out.append(
                    f"{name}: {label} has {tuple(values[name])}, production_settling.py "
                    f"has {tuple(module[name])}"
                )
        for name in sorted(set(values) - set(STUDY_CONSTANT_NAMES)):
            out.append(f"{name}: in {label} but not a pre-registered constant")
    return out


def effective_spec_path(repo_root: Path | str) -> Path:
    """The effective ``production-box-settling`` spec of the tree at ``repo_root``.

    The change's delta while the change is active, the live spec after the archive.

    Raises:
        FileNotFoundError: If neither exists.
        ValueError: If both exist.
    """
    root = Path(repo_root)
    delta = root / "openspec/changes" / CHANGE_NAME / "specs" / CAPABILITY / "spec.md"
    live = root / "openspec/specs" / CAPABILITY / "spec.md"
    if delta.is_file() and live.is_file():
        raise ValueError(
            f"both {delta} and {live} exist; expected one {CAPABILITY} spec"
        )
    if delta.is_file():
        return delta
    if live.is_file():
        return live
    raise FileNotFoundError(
        f"no {CAPABILITY} spec under {root} (neither {delta} nor {live})"
    )


# --------------------------------------------------------------------------- run table
# Spec requirement "Study run set".

ROLE_PRODUCTION = "production"
ROLE_REFERENCE = "reference"
ROLE_REFERENCE_2 = "reference_2"
ROLE_REFERENCE_3 = "reference_3"
ROLE_NOISE = "noise"
ROLE_PROBE = "probe"
ROLES: tuple[str, ...] = (
    ROLE_PRODUCTION,
    ROLE_REFERENCE,
    ROLE_REFERENCE_2,
    ROLE_REFERENCE_3,
    ROLE_NOISE,
    ROLE_PROBE,
)
#: The box each role runs in.
ROLE_BOXES: dict[str, str] = {
    ROLE_PRODUCTION: "production",
    ROLE_REFERENCE: "R",
    ROLE_REFERENCE_2: "R2",
    ROLE_REFERENCE_3: "R3",
    ROLE_NOISE: "production",
    ROLE_PROBE: "production",
}
#: A run name: it becomes a file name (``inputs.3d.<run>``, ``records/<run>.json``).
RUN_NAME = re.compile(r"[A-Za-z0-9_]+")
HOSTS: tuple[str, ...] = ("a5000", "a40")
BASE_DECK_DIR = "examples/prelim_sweep/inputs"


@dataclass(frozen=True)
class RunRow:
    """One run of the study.

    Attributes:
        run: The run's name (only a label: analysis selects by role and kinematics).
        box: ``production``, ``R``, ``R2`` or ``R3``.
        kinematics: The corpus configuration, the suffix of its base deck.
        role: One of :data:`ROLES`.
        frames: Plotfiles per beat.
        settle_beats: The leading beats over which the run's own settling is judged.
        host: ``a5000`` (gh-04) or ``a40`` (cluster).
        c5_reference: The pilot run its C5 control compares with, or ``None``.
        overrides: Command-line solver overrides, ``(key, value)`` pairs.
    """

    run: str
    box: str
    kinematics: str
    role: str
    frames: int
    settle_beats: int
    host: str
    c5_reference: str | None
    overrides: tuple[tuple[str, str], ...] = ()

    @property
    def base_deck(self) -> str:
        """The run's base deck, ``examples/prelim_sweep/inputs/inputs.3d.<kinematics>``."""
        return f"{BASE_DECK_DIR}/inputs.3d.{self.kinematics}"


RUN_TABLE: tuple[RunRow, ...] = (
    RunRow("P_s35", "production", "s35_f085_p30", "production", PRODUCTION_FRAMES, STUDY_BEATS, "a5000", None),
    RunRow("P_s45", "production", "s45_f100_p30", "production", PRODUCTION_FRAMES, STUDY_BEATS, "a5000", None),
    RunRow("P_s55", "production", "s55_f115_p30", "production", PRODUCTION_FRAMES, STUDY_BEATS, "a5000", "CONFIRM_s55"),
    RunRow("R_s35", "R", "s35_f085_p30", "reference", REFERENCE_FRAMES, STUDY_BEATS, "a5000", None),
    RunRow("R_s45", "R", "s45_f100_p30", "reference", REFERENCE_FRAMES, STUDY_BEATS, "a5000", None),
    RunRow("R_s55", "R", "s55_f115_p30", "reference", REFERENCE_FRAMES, STUDY_BEATS, "a5000", "R_s55"),
    RunRow("R2_s35", "R2", "s35_f085_p30", "reference_2", REFERENCE_FRAMES, STUDY_BEATS, "a5000", None),
    RunRow("R2_s45", "R2", "s45_f100_p30", "reference_2", REFERENCE_FRAMES, 13, "a5000", None),
    RunRow("R2_s55", "R2", "s55_f115_p30", "reference_2", REFERENCE_FRAMES, STUDY_BEATS, "a5000", "R2_s55"),
    RunRow("R3_s55", "R3", "s55_f115_p30", "reference_3", REFERENCE_FRAMES, STUDY_BEATS, "a40", "R3_s55"),
    RunRow("C3_s55", "production", "s55_f115_p30", "noise", PRODUCTION_FRAMES, STUDY_BEATS, "a5000", None),
    RunRow("probe_P_s55", "production", "s55_f115_p30", "probe", PRODUCTION_FRAMES, STUDY_BEATS, "a5000", "CONFIRM_s55", (("max_step", str(PROBE_STEPS)),)),
)  # fmt: skip

RUN_TABLE_COLUMNS: tuple[str, ...] = (
    "run",
    "box",
    "kinematics",
    "role",
    "frames",
    "settle beats",
    "host",
    "C5 reference",
)
RunTuple = tuple[str, str, str, str, int, int, str, "str | None"]


def run_table_tuples(table: Sequence[RunRow]) -> list[RunTuple]:
    """``table`` as the tuples of the documents' run table (columns :data:`RUN_TABLE_COLUMNS`)."""
    return [
        (
            r.run,
            r.box,
            r.kinematics,
            r.role,
            r.frames,
            r.settle_beats,
            r.host,
            r.c5_reference,
        )
        for r in table
    ]


_SEPARATOR = re.compile(r"^\|(\s*:?-+:?\s*\|)+$")


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_run_table(text: str) -> list[RunTuple]:
    """The one markdown run table of ``text`` (spec or ``PREREGISTRATION.md``) as tuples.

    The table is the one whose header is :data:`RUN_TABLE_COLUMNS`. Backticks are dropped,
    ``none`` is ``None``, and frames and settle beats are integers.

    Raises:
        ValueError: If there is not exactly one such table, it has no row, or a row is not
            well formed.
    """
    lines = _lines(text)
    headers = [
        i
        for i, line in enumerate(lines)
        if line.strip().startswith("|") and tuple(_cells(line)) == RUN_TABLE_COLUMNS
    ]
    if not headers:
        raise ValueError("no run table found")
    if len(headers) > 1:
        raise ValueError(f"{len(headers)} run tables found, expected one")
    separator = lines[headers[0] + 1] if headers[0] + 1 < len(lines) else ""
    if not _SEPARATOR.match(separator.strip()) or len(_cells(separator)) != len(
        RUN_TABLE_COLUMNS
    ):
        raise ValueError(
            f"run table: no separator row after the header, found {separator!r}"
        )
    rows: list[RunTuple] = []
    for line in lines[headers[0] + 2 :]:
        if not line.strip().startswith("|"):
            break
        cells = [c.strip("`") for c in _cells(line)]
        if len(cells) != len(RUN_TABLE_COLUMNS):
            raise ValueError(f"run table: {len(cells)} cells in {line!r}")
        run, box, kinematics, role, frames, settle, host, c5 = cells
        try:
            frames_n, settle_n = int(frames), int(settle)
        except ValueError as exc:
            raise ValueError(f"run table: not an integer in {line!r}") from exc
        rows.append(
            (
                run,
                box,
                kinematics,
                role,
                frames_n,
                settle_n,
                host,
                None if c5 == "none" else c5,
            )
        )
    if not rows:
        raise ValueError("run table: no run row found")
    return rows


# --------------------------------------------------------------------------- boxes
# The production box is the coordinate-convention requirement "Decided boundary model" (its
# boundary-decided block) with amr.n_cell 64 96 64; R, R2 and R3 are the pilot's objects.

PRODUCTION_BOX = Box(
    "production", (0, -4, 0), (8, 8, 8), (0, 0, 0), (2, 2, 2), (2, 2, 2), (64, 96, 64)
)
STUDY_BOXES: dict[str, Box] = {
    "production": PRODUCTION_BOX,
    "R": BOXES["R"],
    "R2": BOXES["R2"],
    "R3": BOXES["R3"],
}


def box_of(row: RunRow) -> Box:
    """The :class:`Box` of ``row``."""
    return STUDY_BOXES[row.box]


# --------------------------------------------------------------------------- run-table checks

FAR_FIELD_ORDER: tuple[str, ...] = (ROLE_REFERENCE_3, ROLE_REFERENCE_2, ROLE_REFERENCE)
#: The probe's only overrides: it stops after PROBE_STEPS steps.
PROBE_OVERRIDES: tuple[tuple[str, str], ...] = (("max_step", str(PROBE_STEPS)),)


class RunTableError(ValueError):
    """A run table breaks the requirement "Study run set"."""


def rows_of(
    table: Sequence[RunRow], role: str, kinematics: str | None = None
) -> list[RunRow]:
    """The rows of ``table`` with ``role`` (and ``kinematics``, when given), in order.

    Raises:
        ValueError: If ``role`` is not one of :data:`ROLES`.
    """
    if role not in ROLES:
        raise ValueError(f"unknown role {role}; the roles are {', '.join(ROLES)}")
    return [
        r
        for r in table
        if r.role == role and (kinematics is None or r.kinematics == kinematics)
    ]


def far_field_row(table: Sequence[RunRow], kinematics: str) -> RunRow | None:
    """The far-field run of ``kinematics``.

    Its ``reference_3`` run, else its ``reference_2`` run, else its ``reference`` run; ``None``
    when it has none of them. The first row of the role is taken.
    """
    for role in FAR_FIELD_ORDER:
        rows = rows_of(table, role, kinematics)
        if rows:
            return rows[0]
    return None


def _whole(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def run_table_problems(table: Sequence[RunRow]) -> list[str]:
    """Every way ``table`` breaks the requirement "Study run set" (empty when it is valid)."""
    out: list[str] = []
    # Each run name becomes a file name, and a Windows checkout ignores case.
    names: dict[str, list[str]] = {}
    for r in table:
        if not isinstance(r.run, str) or not RUN_NAME.fullmatch(r.run):
            out.append(f"run name {r.run!r}: not letters, digits and _")
        if isinstance(r.run, str):
            names.setdefault(r.run.casefold(), []).append(r.run)
        if r.role not in ROLES:
            out.append(f"run {r.run}: unknown role {r.role}")
        elif r.box != ROLE_BOXES[r.role]:
            out.append(
                f"run {r.run}: role {r.role} runs in box {ROLE_BOXES[r.role]}, not {r.box}"
            )
        if r.host not in HOSTS:
            out.append(f"run {r.run}: unknown host {r.host}")
        if r.box not in STUDY_BOXES:
            out.append(f"run {r.run}: unknown box {r.box}")
        if not _whole(r.frames) or r.frames < 1:
            out.append(
                f"frames {r.frames!r} of run {r.run}: not a whole number of at least 1"
            )
        if r.role != ROLE_PROBE and r.overrides:
            out.append(f"run {r.run}: overrides on a row that is not the probe")
    for spellings in names.values():
        if len(spellings) > 1:
            out.append(
                f"run name {spellings[0]} appears {len(spellings)} times"
                + (" (ignoring case)" if len(set(spellings)) > 1 else "")
            )
    noise = rows_of(table, ROLE_NOISE)
    if len(noise) != 1:
        out.append(f"{len(noise)} noise rows, expected exactly one")
    for r in noise:
        if not rows_of(table, ROLE_PRODUCTION, r.kinematics):
            out.append(f"noise kinematics {r.kinematics} has no production row")
    for r in rows_of(table, ROLE_PROBE):
        if not rows_of(table, ROLE_PRODUCTION, r.kinematics):
            out.append(f"probe kinematics {r.kinematics} has no production row")
        if r.overrides != PROBE_OVERRIDES:
            out.append(
                f"run {r.run}: overrides {r.overrides!r}, expected {PROBE_OVERRIDES!r}"
            )
    if len(rows_of(table, ROLE_REFERENCE_3)) > 1:
        out.append("more than one reference_3 row")
    for r in rows_of(table, ROLE_PRODUCTION):
        if not rows_of(table, ROLE_REFERENCE, r.kinematics):
            out.append(f"production kinematics {r.kinematics} has no reference row")
    for r in rows_of(table, ROLE_REFERENCE_3):
        if not rows_of(table, ROLE_REFERENCE_2, r.kinematics):
            out.append(f"reference_3 kinematics {r.kinematics} has no reference_2 row")
    for r in rows_of(table, ROLE_REFERENCE_2):
        if not rows_of(table, ROLE_REFERENCE, r.kinematics):
            out.append(f"reference_2 kinematics {r.kinematics} has no reference row")
    seen: dict[tuple[str, str], int] = {}
    for r in table:
        seen[(r.role, r.kinematics)] = seen.get((r.role, r.kinematics), 0) + 1
    for (role, kinematics), n in seen.items():
        if n > 1:
            out.append(f"{n} rows with role {role} and kinematics {kinematics}")
    for r in table:
        beats = r.settle_beats
        if not _whole(beats) or not MIN_BEATS <= beats <= STUDY_BEATS:
            out.append(
                f"settle beats {beats!r} of run {r.run}: not a whole number from "
                f"{MIN_BEATS} to {STUDY_BEATS}"
            )
        elif beats < STUDY_BEATS and far_field_row(table, r.kinematics) is not r:
            out.append(
                f"settle beats {beats} of run {r.run}: below {STUDY_BEATS} on a row that "
                "is not its kinematics' far-field run"
            )
    return out


def validate_run_table(table: Sequence[RunRow]) -> None:
    """Refuse ``table`` when it breaks the requirement "Study run set".

    Raises:
        RunTableError: Naming every problem (:func:`run_table_problems`).
    """
    problems = run_table_problems(table)
    if problems:
        raise RunTableError("run table refused: " + "; ".join(problems))


# --------------------------------------------------------------------------- decks
# Spec requirement "Study decks differ from their base only in declared keys".

STUDY_IMAGE = (
    "ghcr.io/talmolab/mosquito-cfd@sha256:"
    "bdfbc990f31b446b691126ca6453e816974d00ae5749f2f377d6d55a40f90271"
)
STUDY_DIR = "examples/production_settling"
MANIFEST_NAME = "study_manifest.json"
MANIFEST_SCHEMA_VERSION = 1
PRODUCTION_DECK_DIR = "decks"
REFERENCE_DECK_DIR = "reference"
DECK_DIRS: tuple[str, ...] = (PRODUCTION_DECK_DIR, REFERENCE_DECK_DIR)
DECK_PREFIX = "inputs.3d."
DECLARED_DECK_KEYS = frozenset(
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
        "amr.derive_plot_vars",
        "amr.check_int",
        "amrex.the_arena_init_size",
    }
)
NOISE_KEY = "amr.max_grid_size"
DERIVE_PLOT_VARS = "avg_pressure"
FREQUENCY_KEY = "particle_inputs.kinematics_frequency"
# Keys a study deck adds after the base deck's own, in this order.
_ADDED_ORDER = ("amr.plot_per", "amr.derive_plot_vars", "amrex.the_arena_init_size")


class UndeclaredKeyError(bp.UndeclaredKeyError):
    """A study deck would change a key outside the declared set."""


def sha256_bytes(data: bytes) -> str:
    """The hex SHA-256 of ``data``."""
    return hashlib.sha256(data).hexdigest()


def read_f_star(base_text: str) -> float:
    """f* of a base deck (``particle_inputs.kinematics_frequency``)."""
    return read_deck_value(base_text, FREQUENCY_KEY)


def max_step_for(f_star: float) -> int:
    """``ceil(round(STEP_HEADROOM · stop_time / dt, 9))`` with ``stop_time = STUDY_BEATS / f*``.

    The product is rounded first, as the pilot's ``max_step_for`` does.
    """
    return math.ceil(round(STEP_HEADROOM * (STUDY_BEATS / f_star) / DT, 9))


def study_kinematics(row: RunRow, *, repo_root: Path | str) -> bp.Kinematics:
    """The kinematics of ``row``, read from its base deck (amplitudes, f* and hinge).

    Raises:
        ValueError: If the base deck's hinge or wing centre is not the pilot's.
    """
    text = (Path(repo_root) / row.base_deck).read_text(encoding="utf-8")

    def value(key: str) -> float:
        return read_deck_value(text, f"particle_inputs.{key}")

    hinge = tuple(value(f"hinge_{a}") for a in "xyz")
    centre = tuple(value(a) for a in "xyz")
    if hinge != bp.HINGE or centre != bp.CENTRE:
        raise ValueError(
            f"{row.base_deck}: hinge {hinge} / centre {centre} differ from the pilot's "
            f"{bp.HINGE} / {bp.CENTRE}"
        )
    return bp.Kinematics(
        name=row.kinematics,
        base_deck=row.base_deck,
        f_star=read_f_star(text),
        stroke_deg=value("kinematics_stroke_amp"),
        pitch_deg=value("kinematics_pitch_amp"),
        deviation_deg=value("kinematics_deviation_amp"),
        hinge=hinge,
    )


def render_study_deck(
    base_text: str, overrides: Mapping[str, str], *, header: str, noise: bool = False
) -> str:
    """A study deck: the base deck's keys in order, with ``overrides`` applied.

    The base deck's comments are not copied (they describe the base box); ``header`` is
    written as a comment block at the top. Keys the base lacks are appended in a fixed order.

    Raises:
        UndeclaredKeyError: If an override is outside :data:`DECLARED_DECK_KEYS` (plus
            ``amr.max_grid_size`` for the ``noise`` run), naming the key.
    """
    allowed = DECLARED_DECK_KEYS | ({NOISE_KEY} if noise else set())
    for key in overrides:
        if key not in allowed:
            raise UndeclaredKeyError(
                f"{key} is not a declared study-deck key"
                + (
                    " (only the noise run sets it)"
                    if key == NOISE_KEY and not noise
                    else ""
                )
            )
    # The pilot's deck reader (private there), so both studies read decks the same way.
    base = bp._deck_items(base_text)
    base_keys = {k for k, _ in base}
    lines = [f"# {line}".rstrip() for line in header.split("\n")]
    lines.append("")
    lines += [f"{k} = {overrides.get(k, v)}" for k, v in base]
    added = [k for k in overrides if k not in base_keys]
    order = {k: i for i, k in enumerate(_ADDED_ORDER)}
    lines += [
        f"{k} = {overrides[k]}"
        for k in sorted(added, key=lambda k: (order.get(k, len(order)), k))
    ]
    return "\n".join(lines) + "\n"


def run_deck_overrides(row: RunRow, f_star: float) -> dict[str, str]:
    """Every key the deck of ``row`` sets, for a base deck with frequency ``f_star``."""
    out = {
        **bp.box_deck_values(box_of(row)),
        "max_step": str(max_step_for(f_star)),
        "stop_time": repr(STUDY_BEATS / f_star),
        "amr.plot_int": "-1",
        "amr.plot_per": repr(1 / (row.frames * f_star)),
        "amr.derive_plot_vars": DERIVE_PLOT_VARS,
        "amr.check_int": "-1",
        "amrex.the_arena_init_size": str(bp.ARENA_BYTES[row.host]),
    }
    if row.role == ROLE_NOISE:
        out[NOISE_KEY] = str(C3_MAX_GRID_SIZE)
    return out


def _header(row: RunRow, base_sha256: str) -> str:
    return (
        f"Production settling study deck {row.run} (OpenSpec change {CHANGE_NAME}).\n"
        "Generated by `scripts/production_settling.py decks`; do not edit.\n"
        f"Base deck: {row.base_deck} (sha256 {base_sha256}).\n"
        f"Role {row.role}, box {row.box}, {row.frames} plotfiles per beat, host {row.host}.\n"
        "It differs from the base only in the keys the spec declares; the base deck's\n"
        "comments describe the base box and are not copied."
    )


def render_run_deck(row: RunRow, base_text: str, *, base_sha256: str) -> str:
    """The deck of ``row`` from its base deck's text (f* read from that text)."""
    return render_study_deck(
        base_text,
        run_deck_overrides(row, read_f_star(base_text)),
        header=_header(row, base_sha256),
        noise=row.role == ROLE_NOISE,
    )


def _deck_row(row: RunRow, table: Sequence[RunRow]) -> RunRow:
    if row.role != ROLE_PROBE:
        return row
    production = rows_of(table, ROLE_PRODUCTION, row.kinematics)
    if not production:
        raise ValueError(
            f"probe {row.run}: kinematics {row.kinematics} has no production row"
        )
    return production[0]


def deck_path(row: RunRow, table: Sequence[RunRow]) -> str:
    """The deck of ``row`` relative to :data:`STUDY_DIR`.

    ``production`` and ``noise`` decks are in ``decks/``, ``reference*`` decks in
    ``reference/``. The probe runs the ``production`` deck of its kinematics.
    """
    target = _deck_row(row, table)
    directory = (
        REFERENCE_DECK_DIR
        if target.role in (ROLE_REFERENCE, ROLE_REFERENCE_2, ROLE_REFERENCE_3)
        else PRODUCTION_DECK_DIR
    )
    return f"{directory}/{DECK_PREFIX}{target.run}"


def _deck_rows(table: Sequence[RunRow]) -> list[RunRow]:
    return [r for r in table if r.role != ROLE_PROBE]


def manifest_bytes(manifest: Mapping) -> bytes:
    """``manifest`` as the committed JSON bytes (indent 2, LF, trailing newline)."""
    return (json.dumps(manifest, indent=2) + "\n").encode("utf-8")


def load_study_manifest(repo_root: Path | str) -> dict:
    """The committed ``study_manifest.json`` of ``repo_root``, or ``{}`` when there is none.

    Raises:
        ValueError: If the file is not JSON or not a JSON object.
    """
    path = Path(repo_root) / STUDY_DIR / MANIFEST_NAME
    if not path.is_file():
        return {}
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as exc:
        raise ValueError(f"{MANIFEST_NAME}: not UTF-8 ({exc})") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{MANIFEST_NAME}: not JSON ({exc})") from exc
    if not isinstance(manifest, dict):
        raise ValueError(f"{MANIFEST_NAME}: not a JSON object")
    return manifest


def build_study_files(
    repo_root: Path | str,
    table: Sequence[RunRow],
    *,
    committed: Mapping | None = None,
) -> dict[str, bytes]:
    """Every generated study file, relative to :data:`STUDY_DIR`, as bytes.

    The decks of every row but the probe, and ``study_manifest.json``. Each deck passes
    ``boundary_pilot.gate`` before it is rendered. The manifest's ``protected_files`` section is
    copied from ``committed`` (by default the committed manifest), never recomputed.

    Raises:
        RunTableError: If ``table`` is refused.
        GateRefused: If a box fails the gate.
    """
    root = Path(repo_root)
    validate_run_table(table)
    committed = load_study_manifest(root) if committed is None else committed
    markers = bp.rest_markers(repo_root=root)
    files: dict[str, bytes] = {}
    decks: list[dict] = []
    kinematics: dict[str, dict] = {}
    extents: dict[str, object] = {}
    for row in _deck_rows(table):
        base_bytes = (root / row.base_deck).read_bytes()
        base_text, base_sha = base_bytes.decode("utf-8"), sha256_bytes(base_bytes)
        kin = study_kinematics(row, repo_root=root)
        if row.kinematics not in extents:
            extent = bp.posed_extent(markers, kin)
            extents[row.kinematics] = extent
            kinematics[row.kinematics] = {
                "base_deck": row.base_deck,
                "base_sha256": base_sha,
                "f_star": kin.f_star,
                "stroke_deg": kin.stroke_deg,
                "pitch_deg": kin.pitch_deg,
                "posed_lo": [round(float(v), 6) for v in extent[0]],
                "posed_hi": [round(float(v), 6) for v in extent[1]],
            }
        box = box_of(row)
        margins = bp.gate(box, extents[row.kinematics])
        text = render_run_deck(row, base_text, base_sha256=base_sha)
        path = deck_path(row, table)
        data = text.encode("utf-8")
        files[path] = data
        decks.append(
            {
                "run": row.run,
                "role": row.role,
                "box": row.box,
                "kinematics": row.kinematics,
                "host": row.host,
                "path": path,
                "sha256": sha256_bytes(data),
                "base_deck": row.base_deck,
                "base_sha256": base_sha,
                "n_cell": list(box.n_cell),
                "cells": box.cells,
                "frames": row.frames,
                "stop_time": STUDY_BEATS / kin.f_star,
                "max_step": max_step_for(kin.f_star),
                "margins_cells": margins,
            }
        )
    manifest: dict = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "generator": "scripts/production_settling.py decks",
        "spec": f"openspec capability {CAPABILITY} (change {CHANGE_NAME})",
        "image": STUDY_IMAGE,
        "grid_spacing": bp.GRID_SPACING,
        "hinge": list(bp.HINGE),
        "gate_cells": bp.GATE_CELLS,
        "gate_phases_per_beat": bp.GATE_PHASES_PER_BEAT,
        "wing_vertex": {
            "path": bp.WING_VERTEX,
            "sha256": sha256_bytes((root / bp.WING_VERTEX).read_bytes()),
        },
        "kinematics": kinematics,
        "decks": decks,
    }
    if "protected_files" in committed:
        manifest["protected_files"] = committed["protected_files"]
    files[MANIFEST_NAME] = manifest_bytes(manifest)
    return dict(sorted(files.items()))


def placement_problems(study_dir: Path | str, table: Sequence[RunRow]) -> list[str]:
    """Every deck file out of place under ``decks/`` and ``reference/``, at any depth.

    ``reference/`` must hold exactly the decks of the ``reference*`` rows, and ``decks/``
    exactly those of the ``production`` and ``noise`` rows, each directly in its directory.
    ``reference/`` is exempt from the decided-box deck rule, so this check is what keeps a
    production deck out of it.
    """
    study_dir = Path(study_dir)
    rows = _deck_rows(table)
    expected = {deck_path(r, table): r for r in rows}
    by_name = {f"{DECK_PREFIX}{r.run}": r for r in rows}
    out: list[str] = []
    for directory in DECK_DIRS:
        folder = study_dir / directory
        if not folder.is_dir():
            continue
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            rel = path.relative_to(study_dir).as_posix()
            if rel in expected:
                continue
            parent = path.parent.relative_to(study_dir).as_posix()
            row = by_name.get(path.name)
            if row is not None:
                out.append(
                    f"{rel}: the deck of run {row.run} (role {row.role}) is in {parent}/; "
                    f"it belongs at {deck_path(row, table)}"
                )
            else:
                out.append(
                    f"{rel}: not the deck of a run-table row; {parent}/ holds only those"
                )
    for rel in expected:
        if not (study_dir / rel).is_file():
            out.append(f"{rel}: missing")
    return out


def check_study_files(
    files: Mapping[str, bytes],
    study_dir: Path | str,
    table: Sequence[RunRow],
) -> list[str]:
    """Differences between generated ``files`` and ``study_dir`` (empty when identical).

    A missing or differing file, a file under ``decks/`` or ``reference/`` that is not a
    generated deck in its directory, and a committed file containing a carriage return are each named.
    """
    study_dir = Path(study_dir)
    out: list[str] = []
    for rel, data in files.items():
        path = study_dir / rel
        if not path.is_file():
            out.append(f"{rel}: missing")
            continue
        on_disk = path.read_bytes()
        if on_disk != data:
            out.append(f"{rel}: differs from the regenerated bytes")
        if b"\r" in on_disk:
            out.append(f"{rel}: contains a carriage return")
    out += placement_problems(study_dir, table)
    return list(dict.fromkeys(out))


def write_study_files(files: Mapping[str, bytes], study_dir: Path | str) -> list[str]:
    """Write ``files`` (bytes, so LF stays LF) and remove deck files no longer generated.

    Returns:
        The removed decks, relative to ``study_dir``.

    Raises:
        ValueError: Before writing anything, if a file under ``decks/`` or ``reference/`` is
            not a deck (its name does not start with ``inputs.3d.``), naming it: such a file
            is not the generator's to remove.
    """
    study_dir = Path(study_dir)
    stale: list[Path] = []
    for directory in DECK_DIRS:
        folder = study_dir / directory
        if folder.is_dir():
            for path in sorted(p for p in folder.rglob("*") if p.is_file()):
                rel = path.relative_to(study_dir).as_posix()
                if rel in files:
                    continue
                if not path.name.startswith(DECK_PREFIX):
                    raise ValueError(
                        f"{rel}: not a deck; decks writes nothing while a file other than a "
                        f"deck is under {directory}/ (move it elsewhere)"
                    )
                stale.append(path)
    for path in stale:
        path.unlink()
    for rel, data in files.items():
        path = study_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return [p.relative_to(study_dir).as_posix() for p in stale]


# --------------------------------------------------------------------------- protected files
# Spec requirement "Files the study reads are unchanged".

SETTLING_REPORT = "examples/settling_check/settling_report.json"
BUILD_ARGS = "docker/build-args.env"
REUSED_MODULES: tuple[str, ...] = (
    "src/mosquito_cfd/force_surrogate/settling.py",
    "src/mosquito_cfd/benchmarks/boundary_pilot.py",
    "src/mosquito_cfd/benchmarks/boundary_pilot_report.py",
)
PROTECTED_DEVIATIONS = "protected_deviations.json"
DEVIATION_FIELDS: tuple[str, ...] = ("path", "old_sha256", "new_sha256", "reason", "pr")


class ProtectedFilesError(ValueError):
    """``protected --init`` refused, or a deviation file is malformed."""


def protected_paths(table: Sequence[RunRow]) -> tuple[str, ...]:
    """Every file the study reads, sorted.

    The base decks of the table's kinematics; the pilot deck and record of every C5 reference;
    #192's settling report; ``docker/build-args.env``; and the reused modules.
    """
    paths = {r.base_deck for r in table}
    for ref in {r.c5_reference for r in table if r.c5_reference}:
        paths.add(f"{bp.PILOT_DIR}/decks/{DECK_PREFIX}{ref}")
        paths.add(f"{bp.PILOT_DIR}/records/{ref}.json")
    paths |= {SETTLING_REPORT, BUILD_ARGS, *REUSED_MODULES}
    return tuple(sorted(paths))


def init_protected(
    repo_root: Path | str, manifest: Mapping, table: Sequence[RunRow]
) -> dict:
    """``manifest`` with its ``protected_files`` section written from the working tree.

    Raises:
        ProtectedFilesError: If the manifest already holds the section, or a protected file is
            missing or contains a carriage return (a CRLF checkout would record a hash that differs on
            Linux), naming the file.
    """
    if "protected_files" in manifest:
        raise ProtectedFilesError(
            "the committed manifest already holds protected_files; it is written once"
        )
    root = Path(repo_root)
    hashes: dict[str, str] = {}
    for rel in protected_paths(table):
        path = root / rel
        if not path.is_file():
            raise ProtectedFilesError(f"{rel}: missing")
        data = path.read_bytes()
        if b"\r" in data:
            raise ProtectedFilesError(
                f"{rel}: contains \\r; check it out again (delete it, then "
                f"git checkout -- {rel}) before protected --init"
            )
        hashes[rel] = sha256_bytes(data)
    return {**manifest, "protected_files": hashes}


def format_deviations(entries: Sequence[Mapping]) -> str:
    """The layout of a deviation file: a JSON array, one entry per line."""
    if not entries:
        return "[]\n"
    return "[\n" + ",\n".join(json.dumps(dict(e)) for e in entries) + "\n]\n"


_SHA256 = re.compile(r"[0-9a-f]{64}")


def _deviation_problem(entry: Mapping, *, nullable: bool = False) -> str | None:
    """What is wrong with one deviation entry, or ``None``.

    With ``nullable`` (``deviations.json``), an old sha256 may be null (a definition pinned
    after the freeze) and a new one null (a definition no longer pinned), but not both.
    """
    for key in entry:
        if key not in DEVIATION_FIELDS:
            return f"unexpected field {key}"
    for key in DEVIATION_FIELDS:
        if key not in entry:
            return f"{key} missing"
        value = entry[key]
        if key in ("path", "reason"):
            if not isinstance(value, str) or not value.strip():
                return f"{key} {value!r} is not a non-blank string"
        elif key == "pr":
            if type(value) is not int or value < 1:
                return (
                    f"pr {value!r} is not a pull request number (an int of at least 1)"
                )
        elif value is None and nullable:
            continue
        elif not isinstance(value, str) or not _SHA256.fullmatch(value):
            return f"{key} {value!r} is not 64 lowercase hex digits"
    if entry["old_sha256"] is None and entry["new_sha256"] is None:
        return "old_sha256 and new_sha256 are both null"
    return None


def parse_deviations(text: str, name: str, *, nullable: bool = False) -> list[dict]:
    """The entries of a deviation file, checked for fields and layout.

    ``nullable`` is for ``deviations.json``: an entry's old or new sha256 may be null, not
    both (a definition pinned after the freeze, or no longer pinned).

    Raises:
        ProtectedFilesError: If ``text`` is not a JSON array of objects; an entry lacks a
            field of :data:`DEVIATION_FIELDS`, has another field, or has a malformed one (path
            and reason non-blank strings, the sha256s 64 lowercase hex digits or, with
            ``nullable``, one of them null, pr an int of at least 1); the file is not written
            one entry per line; or the entries are not sorted by path.
    """
    try:
        entries = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProtectedFilesError(f"{name}: not JSON ({exc})") from exc
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ProtectedFilesError(f"{name}: not a JSON array of objects")
    for i, entry in enumerate(entries):
        problem = _deviation_problem(entry, nullable=nullable)
        if problem:
            raise ProtectedFilesError(f"{name}: entry {i}: {problem}")
    if text != format_deviations(entries):
        raise ProtectedFilesError(f"{name}: not one entry per line in a JSON array")
    paths = [e["path"] for e in entries]
    if paths != sorted(paths):
        raise ProtectedFilesError(f"{name}: entries are not sorted by path")
    return entries


def chain_accepts(
    entries: Sequence[Mapping], path: str, anchor: str | None, current: str | None
) -> bool:
    """Whether ``entries`` for ``path`` lead from ``anchor`` to exactly ``current``.

    With no entry for ``path``, only ``anchor == current`` is accepted. Otherwise the first
    entry's old sha256 is the anchor, each later entry's old sha256 is the previous entry's new
    one, and the last entry's new sha256 is ``current``. A null anchor or current value is a
    path not pinned at that end (``deviations.json`` only).
    """
    chain = [e for e in entries if e["path"] == path]
    if not chain:
        return anchor == current
    value = anchor
    for entry in chain:
        if entry["old_sha256"] != value:
            return False
        value = entry["new_sha256"]
    return value == current


def protected_problems(
    repo_root: Path | str,
    manifest: Mapping,
    deviations_text: str,
    table: Sequence[RunRow],
) -> list[str]:
    """Every protected file that changed without a deviation chain (empty when none).

    Also names a recorded set that is not :func:`protected_paths`, a file containing a carriage return,
    and a deviation entry for a path that is not protected.
    """
    recorded = manifest.get("protected_files")
    if recorded is None:
        return [f"{MANIFEST_NAME} has no protected_files; run protected --init once"]
    if not isinstance(recorded, dict) or not all(
        isinstance(k, str) and isinstance(v, str) and _SHA256.fullmatch(v)
        for k, v in recorded.items()
    ):
        return [
            f"{MANIFEST_NAME}: protected_files is malformed; it must map each path to "
            "a sha256 of 64 lowercase hex digits"
        ]
    try:
        entries = parse_deviations(deviations_text, PROTECTED_DEVIATIONS)
    except ProtectedFilesError as exc:
        return [str(exc)]
    root = Path(repo_root)
    out: list[str] = []
    expected = set(protected_paths(table))
    for rel in sorted(expected - set(recorded)):
        out.append(f"{rel}: protected but not recorded in {MANIFEST_NAME}")
    for rel in sorted(set(recorded) - expected):
        out.append(f"{rel}: recorded in {MANIFEST_NAME} but not a protected path")
    for rel, sha in sorted(recorded.items()):
        path = root / rel
        if not path.is_file():
            out.append(f"{rel}: missing")
            continue
        data = path.read_bytes()
        if b"\r" in data:
            out.append(
                f"{rel}: contains \\r; check it out again (delete it, then "
                f"git checkout -- {rel})"
            )
        current = sha256_bytes(data)
        if not chain_accepts(entries, rel, sha, current):
            out.append(
                f"{rel}: sha256 {current} differs from the recorded {sha} and no "
                f"{PROTECTED_DEVIATIONS} chain leads from one to the other"
            )
    for entry in entries:
        if entry["path"] not in recorded:
            out.append(
                f"{PROTECTED_DEVIATIONS}: {entry['path']} is not a protected path"
            )
    return out


# --------------------------------------------------------------------------- active change
# Spec requirement "Files the study reads are unchanged": the protected-files check and the pins
# test run while the change folder exists, through this one predicate.

CHANGES_DIR = "openspec/changes"
ARCHIVE_DIR = "openspec/changes/archive"


def change_active(repo_root: Path | str) -> bool:
    """Whether ``openspec/changes/add-production-box-settling/`` exists under ``repo_root``."""
    return (Path(repo_root) / CHANGES_DIR / CHANGE_NAME).is_dir()


def change_known(repo_root: Path | str) -> bool:
    """Whether the change folder or its archive (``archive/<date>-<change>/``) exists."""
    root = Path(repo_root)
    archived = any(p.is_dir() for p in (root / ARCHIVE_DIR).glob(f"*-{CHANGE_NAME}"))
    return change_active(root) or archived


# --------------------------------------------------------------------------- beats and admissibility
# Spec requirement "Study beats and admissibility".

#: ``decide_beat_count``'s action for a run that has not settled (the others are ``regenerate``
#: and ``regenerate_needs_cost_approval``).
STOP = "stop"


@dataclass(frozen=True)
class StudyRun:
    """One run's first ``STUDY_BEATS`` complete beats and its settle-beats verdict.

    Attributes:
        run: The run's name (a label for messages only).
        admissible: Whether every step of :func:`build_run` succeeded.
        reason: Why it is inadmissible (``"<step>: <exception type>: <message>"``), else
            ``None``.
        beats: The first ``STUDY_BEATS`` complete beats; empty when inadmissible.
        verdict: ``settling.evaluate_run`` over the run's settle beats, else ``None``.
        f_star: f* read from the run's base deck, once it was read and accepted.
        record: The run's record, once it was loaded, whatever failed afterwards (the
            outcome reads its C5 status even for an inadmissible run).

    Raises:
        ValueError: On an inconsistent state: an admissible run with a reason or without
            ``STUDY_BEATS`` beats, or an inadmissible run without a reason or with beats.
    """

    run: str
    admissible: bool
    reason: str | None
    beats: tuple[pd.DataFrame, ...] = ()
    verdict: RunVerdict | None = None
    f_star: float | None = None
    record: object | None = None

    def __post_init__(self) -> None:
        """Refuse an inconsistent state (see Raises)."""
        if self.admissible:
            ok = self.reason is None and len(self.beats) == STUDY_BEATS
        else:
            ok = isinstance(self.reason, str) and bool(self.reason) and not self.beats
        if not ok:
            raise ValueError(
                f"StudyRun {self.run}: admissible={self.admissible} with reason "
                f"{self.reason!r} and {len(self.beats)} beats"
            )


def study_beats(frame: pd.DataFrame, *, f_star: float, name: str) -> list[pd.DataFrame]:
    """The first ``STUDY_BEATS`` complete beats of a coefficient frame.

    ``drop_clamped_rows`` with ``stop_time = STUDY_BEATS / f*``, then ``_split_beats`` (no beat
    cap), then the first ``STUDY_BEATS`` beats. As ``boundary_pilot.beats_from_frame`` does with
    the pilot's 4 beats.

    Every coefficient of the whole frame must be finite, the clamped final row included, before
    any row is dropped ("every force value is finite"). The coefficients are computed after the
    extractor's ``iStep`` de-duplication, so a non-finite value only in a discarded ``iStep = 0``
    placeholder row does not count (the pilot checks the raw CSV before it).

    Raises:
        ValueError: If a coefficient is not finite, ``_split_beats`` refuses the frame, or it
            has fewer than ``STUDY_BEATS`` complete beats.
    """
    if not np.all(np.isfinite(frame[list(bp.COEFFICIENTS)].to_numpy(dtype=float))):
        raise ValueError("a force value is not finite")
    kept = drop_clamped_rows(frame, stop_time=STUDY_BEATS / f_star, dt=DT)
    beats, _ = _split_beats(kept, name, f_star, DT)
    if len(beats) < STUDY_BEATS:
        raise ValueError(f"{len(beats)} complete beats; the study needs {STUDY_BEATS}")
    return list(beats[:STUDY_BEATS])


#: ``settling.evaluate_run``'s signature: ``(run, frame, *, frequency_fstar, dt, stop_time)``.
Evaluator = Callable[..., RunVerdict]


def settle_verdict(
    run: str,
    frame: pd.DataFrame,
    *,
    f_star: float,
    beats: int,
    evaluate: Evaluator = evaluate_run,
) -> RunVerdict:
    """``evaluate_run`` on the rows with ``wingbeat < beats`` and ``stop_time = beats / f*``.

    The whole frame when ``beats`` is ``STUDY_BEATS``, as the spec words it (``evaluate_run``
    drops rows past ``stop_time`` itself). Used with a run's settle beats, and with
    ``SETTLING_CUT_BEATS`` for the report's 8-beat cut.

    Raises:
        ValueError: If ``beats`` is not a whole number from 1 to ``STUDY_BEATS``.
    """
    if not _whole(beats) or not 1 <= beats <= STUDY_BEATS:
        raise ValueError(f"beats {beats!r}: not a whole number from 1 to {STUDY_BEATS}")
    rows = frame if beats == STUDY_BEATS else frame[frame["wingbeat"] < beats]
    return evaluate(run, rows, frequency_fstar=f_star, dt=DT, stop_time=beats / f_star)


def settle_decision(verdict: RunVerdict) -> Decision:
    """``decide_beat_count([verdict])``: the run's own action and reason."""
    return decide_beat_count([verdict])


def is_settled(verdict: RunVerdict) -> bool:
    """Whether ``decide_beat_count([verdict])`` does not return ``stop``."""
    return settle_decision(verdict).action != STOP


def _accepted_f_star(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(f"f* {value!r} is not a finite positive number")
    return float(value)


def build_run(
    row: RunRow,
    *,
    load_record: Callable[[RunRow], object],
    check_timing: Callable[[RunRow, object], None],
    f_star: Callable[[RunRow], float],
    coefficients: Callable[[RunRow, object], pd.DataFrame],
    evaluate: Evaluator = evaluate_run,
) -> StudyRun:
    """A run's beats and verdict, or why it is inadmissible. Never raises on a bad run.

    Steps, in order: load the record, check its timing, read f*, build the coefficients, keep
    the study beats (:func:`study_beats`), and evaluate its settle beats
    (:func:`settle_verdict`). The first step that fails makes the run inadmissible, with the
    reason ``"<step>: <exception type>: <message>"``.

    Args:
        row: The run's row of the table.
        load_record: Returns the run's record; raises when it is missing or refused.
        check_timing: Raises when the record's dt series fails; must return ``None`` (any other
            return value is taken as a failure, so a check that returns its problems cannot
            pass the run).
        f_star: Returns f* read from the run's base deck; it must be a finite positive number.
        coefficients: Returns the run's ``boundary_pilot.coefficient_frame``.
        evaluate: ``settling.evaluate_run`` (injectable for tests).

    Raises:
        MemoryError: Not a property of the run, so it is not turned into "inadmissible".
    """
    step = "record"
    fs: float | None = None
    record: object | None = None
    try:
        record = load_record(row)
        step = "timing"
        returned = check_timing(row, record)
        if returned is not None:
            raise ValueError(f"the check returned {returned!r}")
        step = "f*"
        fs = _accepted_f_star(f_star(row))
        step = "coefficients"
        frame = coefficients(row, record)
        step = "beats"
        beats = study_beats(frame, f_star=fs, name=row.run)
        step = "evaluate_run"
        verdict = settle_verdict(
            row.run, frame, f_star=fs, beats=row.settle_beats, evaluate=evaluate
        )
    except MemoryError:
        raise
    except Exception as exc:  # a bad run is a result (spec), not a crash
        reason = f"{step}: {type(exc).__name__}: {exc}"
        return StudyRun(row.run, False, reason, f_star=fs, record=record)
    return StudyRun(row.run, True, None, tuple(beats), verdict, fs, record)


# --------------------------------------------------------------------------- distances
# Spec requirement "Per-beat error budget": the distances.

#: A cell of the per-beat budget: (beat, coefficient), beats counted from 1.
Key = tuple[int, str]
STUDY_KEYS: tuple[Key, ...] = tuple(
    (b, c) for b in range(1, STUDY_BEATS + 1) for c in bp.COEFFICIENTS
)


@dataclass(frozen=True)
class Distances:
    """The study's distances, each ``boundary_pilot.distance(run, reference, b, c)``.

    A distance whose run (or reference, or peak run) is missing or inadmissible is ``+inf`` in
    every cell, so its cells can only be ``inconclusive``.

    Attributes:
        d_p: Per kinematics with a ``production`` row: its ``production`` run against its
            ``reference`` run.
        d1: Per kinematics with a ``reference_2`` row: that run against its ``reference`` run.
        d2: The ``reference_3`` run against the ``reference_2`` run of its kinematics, with the
            peak of that kinematics' ``reference`` run; ``+inf`` in every cell when the table has
            no ``reference_3`` row.
        d_noise: The ``noise`` run against the ``production`` run of its kinematics (applied to
            every kinematics).
        reference_3_kinematics: The kinematics of the ``reference_3`` row, or ``None``.
        unusable: Each run a distance needed that was missing or inadmissible, with its reason.
    """

    d_p: dict[str, dict[Key, float]]
    d1: dict[str, dict[Key, float]]
    d2: dict[Key, float]
    d_noise: dict[Key, float]
    reference_3_kinematics: str | None
    unusable: dict[str, str] = field(default_factory=dict)


def kinematics_of(table: Sequence[RunRow], role: str) -> list[str]:
    """The kinematics with a ``role`` row, in table order, each once."""
    return list(dict.fromkeys(r.kinematics for r in rows_of(table, role)))


#: A run's beats, or ``None`` when the run is missing or inadmissible.
Beats = Sequence[pd.DataFrame] | None
#: The reason recorded for a run that is not in the ``runs`` mapping.
MISSING = "missing"


def _infinite() -> dict[Key, float]:
    return {key: math.inf for key in STUDY_KEYS}


def _distance_cells(
    run: Beats, reference: Beats, *, peak: Beats = None
) -> dict[Key, float]:
    """``bp.distance`` in every cell; ``+inf`` everywhere when a needed run is unusable."""
    if run is None or reference is None:
        return _infinite()
    run_beats, reference_beats = list(run), list(reference)
    peak_beats = None if peak is None else list(peak)
    return {
        (b, c): bp.distance(run_beats, reference_beats, b, c, peak_beats=peak_beats)
        for b, c in STUDY_KEYS
    }


def study_distances(table: Sequence[RunRow], runs: Mapping[str, StudyRun]) -> Distances:
    """Every distance of the per-beat error budget, selected by role and kinematics.

    Args:
        table: The run table (validated here).
        runs: Each run's :class:`StudyRun`, keyed by the table's run names. A run that is
            absent or inadmissible makes each distance that needs it ``+inf`` in every cell, and
            is listed in :attr:`Distances.unusable`.

    Raises:
        RunTableError: If the table is refused.
    """
    validate_run_table(table)
    unusable: dict[str, str] = {}

    def beats(role: str, kinematics: str) -> Beats:
        (row,) = rows_of(table, role, kinematics)
        run = runs.get(row.run)
        if run is None or not run.admissible:
            unusable[row.run] = MISSING if run is None else str(run.reason)
            return None
        return run.beats

    d_p = {
        k: _distance_cells(beats(ROLE_PRODUCTION, k), beats(ROLE_REFERENCE, k))
        for k in kinematics_of(table, ROLE_PRODUCTION)
    }
    d1 = {
        k: _distance_cells(beats(ROLE_REFERENCE_2, k), beats(ROLE_REFERENCE, k))
        for k in kinematics_of(table, ROLE_REFERENCE_2)
    }
    (k3,) = kinematics_of(table, ROLE_REFERENCE_3) or (None,)
    if k3 is None:
        d2 = _infinite()
    else:
        # All three looked up first, so each unusable one is listed.
        run_3 = beats(ROLE_REFERENCE_3, k3)
        run_2 = beats(ROLE_REFERENCE_2, k3)
        peak = beats(ROLE_REFERENCE, k3)
        d2 = _infinite() if peak is None else _distance_cells(run_3, run_2, peak=peak)
    (noise,) = rows_of(table, ROLE_NOISE)
    d_noise = _distance_cells(
        beats(ROLE_NOISE, noise.kinematics), beats(ROLE_PRODUCTION, noise.kinematics)
    )
    return Distances(d_p, d1, d2, d_noise, k3, unusable)


# --------------------------------------------------------------------------- K and eps*
# Spec requirement "Per-beat error budget": K, ε* and fallback cells.

REASON_UNMEASURABLE = "unmeasurable"
REASON_NOT_MONOTONE = "not_monotone"
REASON_FLOORED = "floored"
REASON_MEASURED = "measured"
#: The reason of a kinematics without a reference_2 run: the largest of the others' ε*.
REASON_LARGEST_OF_OTHERS = "largest_of_others"
#: The reason of every cell of a table without a reference_3 row (nothing measures K).
REASON_NO_REFERENCE_3 = "no_reference_3"


@dataclass(frozen=True)
class Cell:
    """K and ε* at one (beat, coefficient) of one kinematics.

    ``fallback``, not ``k is None``, marks a fallback cell: a kinematics without a reference_2
    run has no K of its own, and its cell is a fallback cell only when a source cell is one.

    Attributes:
        k: K (a float), or ``None`` when no K applies.
        reason: The reason K was chosen (the reference_3 kinematics' reason for a borrowed K).
        epsilon: ε*, possibly ``+inf``.
        fallback: ``None``, or the fallback kind (``not_monotone`` or ``unmeasurable``).
        borrowed: Whether a K was borrowed from the reference_3 kinematics (and raised to at
            least ``K_FLOOR_BORROWED``); ``False`` when there was no K to borrow.
    """

    k: float | None
    reason: str
    epsilon: float
    fallback: str | None
    borrowed: bool = False


#: The source cell of every (b, c) when the table has no reference_3 row.
NO_REFERENCE_3_CELL = Cell(None, REASON_NO_REFERENCE_3, math.inf, REASON_UNMEASURABLE)


def _finite(*values: float) -> bool:
    return all(math.isfinite(v) for v in values)


def _inflation(d1: float, d2: float, noise: float) -> tuple[float | None, str]:
    """K and its reason, the first rule that applies (d1 of the reference_3 kinematics)."""
    if not _finite(d1, d2, noise) or d2 == 0 or d2 <= 2 * noise:
        return None, REASON_UNMEASURABLE
    rho = d1 / d2
    if rho <= 1:
        return None, REASON_NOT_MONOTONE
    k = rho / (rho - 1)
    if k < K_MIN:
        return K_MIN, REASON_FLOORED
    return k, REASON_MEASURED


def _epsilon(k: float | None, d1: float, d2: float, noise: float) -> float:
    """ε* from K (possibly borrowed) and this kinematics' own d1."""
    if k is None:
        if not _finite(d1, d2, noise):
            return math.inf
        return bp.error_budget(d1, d2, noise, K_MAX, REASON_NOT_MONOTONE)
    if not _finite(d1, noise):
        return math.inf
    return k * d1 + noise


def reference_3_cell(d1: float, d2: float, noise: float) -> Cell:
    """The cell of the kinematics with the reference_3 run."""
    k, reason = _inflation(d1, d2, noise)
    return Cell(
        k, reason, _epsilon(k, d1, d2, noise), None if k is not None else reason
    )


def borrowed_cell(d1: float, d2: float, noise: float, source: Cell) -> Cell:
    """The cell of a kinematics with a reference_2 run but no reference_3 run.

    K comes from ``source`` (the reference_3 kinematics' cell), raised to at least
    ``K_FLOOR_BORROWED``; a null K stays null. ``d1`` is this kinematics' own.
    """
    k = None if source.k is None else float(max(source.k, K_FLOOR_BORROWED))
    epsilon = _epsilon(k, d1, d2, noise)
    return Cell(k, source.reason, epsilon, source.fallback, borrowed=k is not None)


def combined_cell(sources: Sequence[Cell]) -> Cell:
    """The cell of a kinematics without a reference_2 run: the largest of ``sources``' ε*.

    ``+inf`` if any source is not finite, whatever the order. A fallback cell if any source
    is, of kind ``not_monotone`` if any source is of that kind.
    """
    if not sources:
        return Cell(None, REASON_LARGEST_OF_OTHERS, math.inf, REASON_UNMEASURABLE)
    values = [s.epsilon for s in sources]
    epsilon = max(values) if _finite(*values) else math.inf
    kinds = {s.fallback for s in sources} - {None}
    if REASON_NOT_MONOTONE in kinds:
        fallback = REASON_NOT_MONOTONE
    elif kinds:
        fallback = REASON_UNMEASURABLE
    else:
        fallback = None
    return Cell(None, REASON_LARGEST_OF_OTHERS, epsilon, fallback)


def _check_distances(table: Sequence[RunRow], distances: Distances) -> None:
    """Refuse distances computed for another table (a bare ``KeyError`` otherwise)."""
    (k3,) = kinematics_of(table, ROLE_REFERENCE_3) or (None,)
    expected = (
        set(kinematics_of(table, ROLE_PRODUCTION)),
        set(kinematics_of(table, ROLE_REFERENCE_2)),
        k3,
    )
    got = (set(distances.d_p), set(distances.d1), distances.reference_3_kinematics)
    if got != expected:
        raise ValueError(
            f"distances do not match the table: d_p, d1 and reference_3 kinematics are "
            f"{got}, the table's are {expected}"
        )


def error_cells(
    table: Sequence[RunRow], distances: Distances
) -> dict[str, dict[Key, Cell]]:
    """K and ε* per kinematics (with a production or reference_2 row) and cell.

    Without a ``reference_3`` row nothing bounds the reference's error: every source cell has
    reason ``no_reference_3``, no K, an ``unmeasurable``-kind fallback and ε* ``+inf``.

    Raises:
        RunTableError: If the table is refused.
    """
    validate_run_table(table)
    _check_distances(table, distances)
    k3 = distances.reference_3_kinematics
    with_reference_2 = kinematics_of(table, ROLE_REFERENCE_2)
    out: dict[str, dict[Key, Cell]] = {}
    for key in STUDY_KEYS:
        d2, noise = distances.d2[key], distances.d_noise[key]
        if k3 is None:
            source = NO_REFERENCE_3_CELL
        else:
            source = reference_3_cell(distances.d1[k3][key], d2, noise)
        for k in with_reference_2:
            d1 = distances.d1[k][key]
            cell = source if k == k3 else borrowed_cell(d1, d2, noise, source)
            out.setdefault(k, {})[key] = cell
    for k in kinematics_of(table, ROLE_PRODUCTION):
        if k in with_reference_2:
            continue
        out[k] = {
            key: NO_REFERENCE_3_CELL
            if k3 is None
            else combined_cell([out[o][key] for o in with_reference_2])
            for key in STUDY_KEYS
        }
    return out


# --------------------------------------------------------------------------- box verdict
# Spec requirement "Study box verdict".

HOLDS = "holds"
DEPARTS = "departs"
INCONCLUSIVE = "inconclusive"
#: The pilot's verdict labels and the study's.
PILOT_LABELS: dict[str, str] = {
    bp.DOESNT_MATTER: HOLDS,
    bp.MATTERS: DEPARTS,
    bp.INCONCLUSIVE: INCONCLUSIVE,
}


def box_verdict(
    d_p: Mapping[Key, float],
    cells: Mapping[Key, Cell],
    *,
    through: int,
    thresholds: bp.Thresholds = bp.DEFAULT_THRESHOLDS,
) -> str:
    """One kinematics' box verdict over every (b, c) with b from 1 to ``through``.

    ``departs`` when ``D_P - ε* > τ_c`` at a cell that is not a ``not_monotone`` fallback cell;
    else ``holds`` when no cell is a fallback cell and ``D_P + ε* <= τ_c`` everywhere; else
    ``inconclusive``. Only finite values can give ``holds`` or ``departs``.

    Raises:
        ValueError: If ``through`` is not a whole number from 1 to ``STUDY_BEATS``.
    """
    if not _whole(through) or not 1 <= through <= STUDY_BEATS:
        raise ValueError(
            f"through {through!r}: not a whole number from 1 to {STUDY_BEATS}"
        )
    keys = [(b, c) for b, c in STUDY_KEYS if b <= through]
    departs, holds = False, True
    for key in keys:
        d, cell = d_p[key], cells[key]
        tau = thresholds.tau(key[1])
        finite = _finite(d, cell.epsilon)
        if finite and cell.fallback != REASON_NOT_MONOTONE and d - cell.epsilon > tau:
            departs = True
        if not (finite and cell.fallback is None and d + cell.epsilon <= tau):
            holds = False
    if departs:
        return DEPARTS
    return HOLDS if holds else INCONCLUSIVE


def box_verdicts(
    table: Sequence[RunRow],
    distances: Distances,
    cells: Mapping[str, Mapping[Key, Cell]],
    *,
    through: int | None,
    thresholds: bp.Thresholds = bp.DEFAULT_THRESHOLDS,
) -> dict[str, str | None]:
    """The box verdict of every kinematics with a production row; ``None`` when N* is null.

    Raises:
        RunTableError: If the table is refused.
        ValueError: If ``distances`` or ``cells`` were computed for another table.
    """
    validate_run_table(table)
    _check_distances(table, distances)
    production = kinematics_of(table, ROLE_PRODUCTION)
    if not set(production) <= set(cells):
        raise ValueError(
            f"cells do not match the table: {sorted(cells)} lacks some of {production}"
        )
    return {
        k: None
        if through is None
        else box_verdict(
            distances.d_p[k], cells[k], through=through, thresholds=thresholds
        )
        for k in production
    }


# --------------------------------------------------------------------------- outcome
# Spec requirement "Pre-registered study outcome".

CONTROL_FAILED = "control_failed"
INADMISSIBLE = "inadmissible"
STOP_NOT_SETTLED = "stop_not_settled"
BOX_DEPARTS = "box_departs"
BOX_ASSISTED = "box_assisted"
BOX_INCONCLUSIVE = "box_inconclusive"
SETTLED = "settled"
#: C5's statuses (requirement "C5 control"); only ``passed`` lets the outcome go past row 1.
C5_PASSED = "passed"
C5_FAILED = "failed"
C5_REFERENCE_MISSING = "reference_missing"
C5_REFERENCE_REFUSED = "reference_refused"
#: The roles whose ``N*_run`` the outcome carries.
VERDICT_ROLES: tuple[str, ...] = (
    ROLE_PRODUCTION,
    ROLE_REFERENCE,
    ROLE_REFERENCE_2,
    ROLE_REFERENCE_3,
)


@dataclass(frozen=True)
class RunState:
    """One run's state as the outcome reads it; the report's record loader builds it.

    A run absent from the outcome's mapping is missing. A refused record leaves
    ``study.record`` ``None`` (``build_run`` stops at its first step); its stored C5 status is
    then not read, so a refused record cannot pass C5.

    Attributes:
        study: The run's :class:`StudyRun`: admissible or not (with the reason), its beats and
            its settle-beats ``RunVerdict`` (from ``build_run``'s evaluator).
        c5_status: The C5 status stored in its record, for a run with a C5 reference.
    """

    study: StudyRun
    c5_status: str | None = None


@dataclass(frozen=True)
class StudyOutcome:
    """The study's outcome and what it carries.

    Attributes:
        outcome: One of the seven outcomes, the first that applies.
        decision: ``decide_beat_count`` over the production runs, or ``None`` when a production
            run has no verdict (missing or inadmissible).
        n: N when the outcome is ``settled``, else ``None``.
        verdicts: The box verdict per kinematics through N*; each ``None`` when N* is null.
        n_star_run: ``N*_run`` of every production, reference, reference_2 and reference_3 run
            (``RunVerdict.n_star``, as the spec defines it; ``None`` when the run has no
            verdict). Whether a far-field run settled is ``far_field``'s action, not this.
        far_field: Per kinematics, ``decide_beat_count([verdict])`` of its far-field run, or
            ``None`` when that run has no verdict.
    """

    outcome: str
    decision: Decision | None
    n: int | None
    verdicts: dict[str, str | None]
    n_star_run: dict[str, int | None]
    far_field: dict[str, Decision | None]


def _c5_passed(state: RunState | None) -> bool:
    """Whether a run's record was loaded and stores ``passed``."""
    return (
        state is not None
        and state.study.record is not None
        and state.c5_status == C5_PASSED
    )


def _admissible(state: RunState | None) -> bool:
    return state is not None and state.study.admissible


def _verdict_of(state: RunState | None) -> RunVerdict | None:
    return state.study.verdict if _admissible(state) else None


def _n_star_run(verdict: RunVerdict | None) -> int | None:
    if verdict is None or verdict.n_star is None:
        return None
    return int(verdict.n_star)


def outcome(
    table: Sequence[RunRow],
    states: Mapping[str, RunState],
    *,
    thresholds: bp.Thresholds = bp.DEFAULT_THRESHOLDS,
) -> StudyOutcome:
    """The pre-registered outcome, from the runs' states alone (no raw CSV is read).

    Rows, the first that applies: 1 ``control_failed`` (a run with a C5 reference whose loaded
    record does not store ``passed``), 2 ``inadmissible`` (a run other than the probe missing,
    refused or inadmissible), 3 ``stop_not_settled``, 4 ``box_departs``, 5 ``box_assisted`` (a
    kinematics' far-field run not settled, or with ``N*_run`` above N*), 6
    ``box_inconclusive``, 7 ``settled``. The box verdicts are computed here, through N*.

    Args:
        table: The run table (validated here).
        states: Each run's :class:`RunState`, keyed by the table's run names.
        thresholds: τ per coefficient.

    Raises:
        RunTableError: If the table is refused.
        ValueError: If a state is filed under another run's name.
    """
    validate_run_table(table)
    for name, s in states.items():
        if s.study.run != name:
            raise ValueError(f"the state under {name} is run {s.study.run}'s")

    def state(row: RunRow) -> RunState | None:
        return states.get(row.run)

    production = rows_of(table, ROLE_PRODUCTION)
    production_verdicts = [_verdict_of(state(r)) for r in production]
    decision = (
        decide_beat_count(production_verdicts)
        if all(v is not None for v in production_verdicts)
        else None
    )
    n_star = (
        int(decision.n_star)
        if decision is not None and decision.action != STOP
        else None
    )
    study = {name: s.study for name, s in states.items()}
    distances = study_distances(table, study)
    cells = error_cells(table, distances)
    verdicts = box_verdicts(
        table, distances, cells, through=n_star, thresholds=thresholds
    )
    n_star_run = {
        r.run: _n_star_run(_verdict_of(state(r)))
        for r in table
        if r.role in VERDICT_ROLES
    }
    far_rows = {
        k: far_field_row(table, k) for k in kinematics_of(table, ROLE_PRODUCTION)
    }
    far_verdicts = {k: _verdict_of(state(r)) for k, r in far_rows.items()}
    far_field = {
        k: None if v is None else settle_decision(v) for k, v in far_verdicts.items()
    }

    def assisted(k: str, n_star: int) -> bool:
        d, n_run = far_field[k], _n_star_run(far_verdicts[k])
        return d is None or d.action == STOP or n_run is None or n_run > n_star

    if not all(_c5_passed(state(r)) for r in table if r.c5_reference is not None):
        label = CONTROL_FAILED
    elif not all(_admissible(state(r)) for r in table if r.role != ROLE_PROBE):
        label = INADMISSIBLE
    elif n_star is None:
        label = STOP_NOT_SETTLED
    elif DEPARTS in verdicts.values():
        label = BOX_DEPARTS
    elif any(assisted(k, n_star) for k in far_rows):
        label = BOX_ASSISTED
    elif INCONCLUSIVE in verdicts.values():
        label = BOX_INCONCLUSIVE
    else:
        label = SETTLED
    return StudyOutcome(
        label,
        decision,
        n_star if label == SETTLED else None,
        verdicts,
        n_star_run,
        far_field,
    )


# --------------------------------------------------------------------------- C5
# Spec requirement "C5 control".


@dataclass(frozen=True)
class C5Result:
    """C5 for one run, as its record stores it.

    Attributes:
        status: ``passed``, ``failed``, ``reference_missing`` or ``reference_refused``.
        n_compared: The steps compared (0 when the reference is missing or refused, or the
            comparison stopped before the values: a missing or duplicate step).
        max_print_units: The largest ``|run - reference|`` over the compared steps and
            ``Fx..Mz``, in print units of the reference value; ``None`` when nothing was
            compared or it is not finite (an exact-zero reference value has no print unit).
        max_tolerance_fraction: The largest ``|run - reference| / tolerance``, the pass
            rule's own measure: at most 1 exactly when C5 passes; ``None`` as above.
        exact: For the probe, whether every printed ``Fx..Mz`` is equal over its
            ``PROBE_STEPS`` steps; ``None`` for any other run.
        detail: What happened, naming the run and file names, never a directory.
    """

    status: str
    n_compared: int
    max_print_units: float | None
    max_tolerance_fraction: float | None
    exact: bool | None
    detail: str


def _stepped(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    steps = np.rint(frame["time"].to_numpy(dtype=float) / DT).astype(np.int64)
    out = frame.assign(_step=steps)
    return out[out["_step"] < n].set_index("_step").sort_index()


def _ratio(diff: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """``diff / scale``; where ``scale`` is 0, 0 for an equal value and +inf otherwise."""
    with np.errstate(
        divide="ignore", invalid="ignore"
    ):  # the zero scales are set below
        return np.where(scale > 0, diff / scale, np.where(diff == 0, 0.0, math.inf))


def _differences(
    run: pd.DataFrame, reference: pd.DataFrame, n: int
) -> tuple[float | None, float | None]:
    """The largest difference in print units and as a fraction of the pass rule's tolerance.

    Over the rows whose step is below ``n``, ``compare_force_csv``'s declared count, so
    over the rows it judged, a row before step 0 included. Each side is sorted by step and
    the rows are paired by position, as ``compare_force_csv`` pairs them. The alignment and
    the tolerance repeat ``settling.compare_force_csv``'s, which returns neither number
    (``settling.py`` is gated by #192). ``None`` for a value that is not finite.
    """
    run_rows, ref_rows = _stepped(run, n), _stepped(reference, n)
    units, fractions = [], []
    for column in FORCE_COLUMNS:
        ref_values = ref_rows[column].to_numpy(dtype=float)
        diff = np.abs(run_rows[column].to_numpy(dtype=float) - ref_values)
        finite = ref_values[np.isfinite(ref_values)]
        column_max = float(np.max(np.abs(finite))) if finite.size else 0.0
        unit = print_unit(ref_values)
        tolerance = np.maximum(
            COMPARE_RELATIVE_TO_COLUMN * column_max, COMPARE_PRINT_UNITS * unit
        )
        units.append(_ratio(diff, unit))
        fractions.append(_ratio(diff, tolerance))

    def largest(values: list[np.ndarray]) -> float | None:
        top = float(np.max(np.concatenate(values)))
        return top if math.isfinite(top) else None

    return largest(units), largest(fractions)


def c5_control(
    row: RunRow,
    run_csv: Path | str,
    reference_csv: Path | str,
    *,
    reference_sha256: str,
    f_star: float,
) -> C5Result:
    """C5: the run's raw forces against its pilot reference, by ``compare_force_csv``'s rule.

    The reference is refused unless its sha256 equals the pilot record's ``force_csv_sha256``;
    the bytes hashed are the bytes parsed. It is de-duplicated
    (``dataset.deduplicate_init_iter_rows``) before the comparison, with ``dt = DT``,
    ``run_stop_time = STUDY_BEATS / f*``, ``reference_stop_time = C5_BEATS / f*`` and
    ``declared_steps`` ``PROBE_STEPS`` for the probe, else ``None``.

    Args:
        row: The run's row; it must have a C5 reference.
        run_csv: The study run's ``IB_Particle_1.csv``.
        reference_csv: The pilot run's ``IB_Particle_1.csv``.
        reference_sha256: The pilot record's ``force_csv_sha256`` (lower-case hex).
        f_star: The run's f*.

    Raises:
        ValueError: If the row has no C5 reference, f* is not a finite positive number, a
            reference with the pilot's sha256 has a non-monotonic or repeated ``iStep``, or
            ``compare_force_csv`` cannot align the two sides (the sides differ in length,
            for example in the number of rows before step 0).
        IndexError: From ``compare_force_csv``, when the kept reference has one row and
            the run differs from it.
        KeyError: If a reference with the pilot's sha256 has no ``iStep`` column.
        OSError: If the run CSV cannot be read (``FileNotFoundError`` when it is missing).
        pandas.errors.ParserError: Or another ``pandas`` read error, for an empty or garbled
            run CSV. Without a readable run CSV there is no record, so ``record`` (PR 1c)
            refuses the run before C5.
    """
    if row.c5_reference is None:
        raise ValueError(f"run {row.run} has no C5 reference")
    f = _accepted_f_star(f_star)
    ref_path = Path(reference_csv)
    if not ref_path.is_file():
        return C5Result(
            C5_REFERENCE_MISSING,
            0,
            None,
            None,
            None,
            f"{row.run}: C5 reference {row.c5_reference} ({ref_path.name}) is missing",
        )
    data = ref_path.read_bytes()
    if sha256_bytes(data) != reference_sha256:
        return C5Result(
            C5_REFERENCE_REFUSED,
            0,
            None,
            None,
            None,
            f"{row.run}: C5 reference {row.c5_reference} ({ref_path.name}) has another "
            "sha256 than the pilot record's",
        )
    reference = deduplicate_init_iter_rows(
        pd.read_csv(io.BytesIO(data)), name=row.c5_reference, csv_path=ref_path.name
    )
    probe = row.role == ROLE_PROBE
    run_stop, reference_stop = STUDY_BEATS / f, C5_BEATS / f
    comparison = compare_force_csv(
        run_csv,
        reference,
        config_name=row.run,
        dt=DT,
        run_stop_time=run_stop,
        reference_stop_time=reference_stop,
        declared_steps=PROBE_STEPS if probe else None,
    )
    max_units = max_fraction = None
    kept_ref = drop_clamped_rows(
        reference.sort_values("time", kind="stable"), stop_time=reference_stop, dt=DT
    )
    if comparison.n_compared > 0:
        # The comparison reached the values, so the run CSV de-duplicates without error.
        run = deduplicate_init_iter_rows(
            pd.read_csv(run_csv), name=row.run, csv_path=Path(run_csv).name
        )
        max_units, max_fraction = _differences(
            drop_clamped_rows(run, stop_time=run_stop, dt=DT),
            kept_ref,
            # compare_force_csv's declared count: it judges the steps below it.
            PROBE_STEPS if probe else len(kept_ref),
        )
    exact = None
    if probe:
        # A passed comparison compared every one of the PROBE_STEPS steps.
        exact = bool(comparison.passed and max_units == 0.0)
    status = C5_PASSED if comparison.passed else C5_FAILED
    failures = "; ".join(comparison.failures)
    # compare_force_csv's de-duplication message names the run CSV by the path it was given.
    for spelling in {str(run_csv), str(Path(run_csv)), Path(run_csv).as_posix()}:
        failures = failures.replace(spelling, Path(run_csv).name)
    detail = f"{row.run}: C5 against {row.c5_reference} {status}" + (
        f" ({failures})" if failures else ""
    )
    return C5Result(
        status, comparison.n_compared, max_units, max_fraction, exact, detail
    )


# --------------------------------------------------------------------------- flags
# Spec requirement "Study noise and timestep flags". Flags are reported; none changes the
# outcome.

#: A cell's D_noise is flagged above this fraction of τ_c (the spec's ``0.1 · τ_c``).
NOISE_FLAG_FRACTION = 0.1


def check_dt_series(dt_series: Sequence[float]) -> None:
    """Refuse a ``run.log`` dt series the study cannot observe.

    The whole series, the final (possibly clamped) step included, must be finite, and it must
    have at least two steps (``compute_dt_observations`` excludes the last one). ``record``
    calls it on the series of the run's ``run.log`` and stores the reason it raises as the
    record's ``dt_problem`` (S23); the loader's timing check raises with that reason.

    Raises:
        ValueError: If the series is too short, or a dt is not finite.
    """
    if len(dt_series) < 2:
        raise ValueError(f"{len(dt_series)} dt value(s); at least 2 are needed")
    values = np.asarray(dt_series, dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError(
            f"a dt is not finite (step {int(np.argmin(np.isfinite(values))) + 1})"
        )


def timing_fields(dt_series: Sequence[float]) -> dict[str, Any] | None:
    """The record's timing fields (``compute_dt_observations`` at ``DT``), or ``None``.

    ``None`` when :func:`check_dt_series` refuses the series.
    """
    try:
        check_dt_series(dt_series)
    except ValueError:
        return None
    return compute_dt_observations(list(dt_series), fixed_dt=DT)


def dt_flag(fields: Mapping[str, Any] | None) -> bool:
    """C4: whether an interior step fell below ``DT`` (the clamped final step is excluded)."""
    return bool(fields is not None and fields["interior_dt_below_nominal"])


def noise_flags(
    d_noise: Mapping[Key, float], *, thresholds: bp.Thresholds = bp.DEFAULT_THRESHOLDS
) -> list[Key]:
    """The cells whose D_noise is above ``NOISE_FLAG_FRACTION · τ_c`` (or not finite)."""
    return [
        key
        for key in STUDY_KEYS
        if not d_noise[key] <= NOISE_FLAG_FRACTION * thresholds.tau(key[1])
    ]


# --------------------------------------------------------------------------- pins
# Spec requirement "Study records and pins". Every record carries ``gated_sha256`` (the SHA-256
# of these two files) and ``dependency_sha256`` (``boundary_pilot_report.dependency_hashes`` of
# the pin tuples below). The tuples close over every ``mosquito_cfd`` function, class and module
# constant this module uses, directly or through a pinned definition; the closure check
# (``production_settling_report.closure_problems``) enforces it. ``boundary_pilot.
# coefficient_frame`` is pinned as well, though this module only receives its output: the record
# loader builds every run's coefficients with it.

GATED_FILES: tuple[str, ...] = (
    f"{STUDY_DIR}/PREREGISTRATION.md",
    "src/mosquito_cfd/benchmarks/production_settling.py",
)
PINNED_FUNCTIONS: tuple[str, ...] = (
    "mosquito_cfd._json_loader:load_json_clear_error",
    "mosquito_cfd.benchmarks.boundary_pilot:_coordinate",
    "mosquito_cfd.benchmarks.boundary_pilot:_deck_items",
    "mosquito_cfd.benchmarks.boundary_pilot:_ints",
    "mosquito_cfd.benchmarks.boundary_pilot:beat_rows",
    "mosquito_cfd.benchmarks.boundary_pilot:box_deck_values",
    "mosquito_cfd.benchmarks.boundary_pilot:coefficient_frame",
    "mosquito_cfd.benchmarks.boundary_pilot:config_for_deck",
    "mosquito_cfd.benchmarks.boundary_pilot:distance",
    "mosquito_cfd.benchmarks.boundary_pilot:error_budget",
    "mosquito_cfd.benchmarks.boundary_pilot:gate",
    "mosquito_cfd.benchmarks.boundary_pilot:gate_phases",
    "mosquito_cfd.benchmarks.boundary_pilot:pose",
    "mosquito_cfd.benchmarks.boundary_pilot:posed_extent",
    "mosquito_cfd.benchmarks.boundary_pilot:rest_markers",
    "mosquito_cfd.benchmarks.wing_kinematics:_rx",
    "mosquito_cfd.benchmarks.wing_kinematics:_ry",
    "mosquito_cfd.benchmarks.wing_kinematics:_rz",
    "mosquito_cfd.benchmarks.wing_kinematics:euler_angles",
    "mosquito_cfd.benchmarks.wing_kinematics:rotation_matrix",
    "mosquito_cfd.force_surrogate.dataset:_check_numeric_columns",
    "mosquito_cfd.force_surrogate.dataset:_extract_config",
    "mosquito_cfd.force_surrogate.dataset:_moment_origin",
    "mosquito_cfd.force_surrogate.dataset:_read_hinge",
    "mosquito_cfd.force_surrogate.dataset:_resolve_deck",
    "mosquito_cfd.force_surrogate.dataset:_verify_deck_sha256",
    "mosquito_cfd.force_surrogate.dataset:deduplicate_init_iter_rows",
    "mosquito_cfd.force_surrogate.geometry_guard:read_deck_value",
    "mosquito_cfd.force_surrogate.metadata_capture:compute_dt_observations",
    "mosquito_cfd.force_surrogate.metadata_capture:read_dt_series_from_run_log",
    "mosquito_cfd.force_surrogate.normalization:compute_force_coefficients",
    "mosquito_cfd.force_surrogate.normalization:compute_force_reference",
    "mosquito_cfd.force_surrogate.normalization:compute_moment_coefficient",
    "mosquito_cfd.force_surrogate.normalization:compute_moment_reference",
    "mosquito_cfd.force_surrogate.normalization:force_on_wing",
    "mosquito_cfd.force_surrogate.normalization:shift_moment_reference",
    "mosquito_cfd.force_surrogate.settling:_check_columns",
    "mosquito_cfd.force_surrogate.settling:_dist",
    "mosquito_cfd.force_surrogate.settling:_split_beats",
    "mosquito_cfd.force_surrogate.settling:compare_force_csv",
    "mosquito_cfd.force_surrogate.settling:decide_beat_count",
    "mosquito_cfd.force_surrogate.settling:drop_clamped_rows",
    "mosquito_cfd.force_surrogate.settling:evaluate_run",
    "mosquito_cfd.force_surrogate.settling:jitter",
    "mosquito_cfd.force_surrogate.settling:n_star_from_passes",
    "mosquito_cfd.force_surrogate.settling:noisiest_target",
    "mosquito_cfd.force_surrogate.settling:print_unit",
    "mosquito_cfd.force_surrogate.settling:settling_metrics",
    "mosquito_cfd.force_surrogate.settling:tail_bound",
    "mosquito_cfd.geometry.vertex_io:read_vertex_file",
)
PINNED_CLASSES: tuple[str, ...] = (
    "mosquito_cfd.benchmarks.boundary_pilot:Box",
    "mosquito_cfd.benchmarks.boundary_pilot:GateRefused",
    "mosquito_cfd.benchmarks.boundary_pilot:Kinematics",
    "mosquito_cfd.benchmarks.boundary_pilot:Thresholds",
    "mosquito_cfd.benchmarks.boundary_pilot:UndeclaredKeyError",
    "mosquito_cfd.force_surrogate.dataset:ConfigExtractionError",
    "mosquito_cfd.force_surrogate.normalization:ForceCoefficients",
    "mosquito_cfd.force_surrogate.normalization:ForceReference",
    "mosquito_cfd.force_surrogate.normalization:MomentCoefficients",
    "mosquito_cfd.force_surrogate.normalization:MomentReference",
    "mosquito_cfd.force_surrogate.settling:Decision",
    "mosquito_cfd.force_surrogate.settling:ForceComparison",
    "mosquito_cfd.force_surrogate.settling:RunSettling",
    "mosquito_cfd.force_surrogate.settling:RunVerdict",
    "mosquito_cfd.force_surrogate.settling:SettlingDataError",
    "mosquito_cfd.force_surrogate.settling:TailBound",
    "mosquito_cfd.force_surrogate.settling:TargetSettling",
)
PINNED_CONSTANTS: tuple[str, ...] = (
    "mosquito_cfd.benchmarks.boundary_pilot:ARENA_BYTES",
    "mosquito_cfd.benchmarks.boundary_pilot:BOXES",
    "mosquito_cfd.benchmarks.boundary_pilot:CENTRE",
    "mosquito_cfd.benchmarks.boundary_pilot:COEFFICIENTS",
    "mosquito_cfd.benchmarks.boundary_pilot:DEFAULT_THRESHOLDS",
    "mosquito_cfd.benchmarks.boundary_pilot:DOESNT_MATTER",
    "mosquito_cfd.benchmarks.boundary_pilot:FORCE_COEFFICIENTS",
    "mosquito_cfd.benchmarks.boundary_pilot:GATE_CELLS",
    "mosquito_cfd.benchmarks.boundary_pilot:GATE_PHASES_PER_BEAT",
    "mosquito_cfd.benchmarks.boundary_pilot:GRID_SPACING",
    "mosquito_cfd.benchmarks.boundary_pilot:HINGE",
    "mosquito_cfd.benchmarks.boundary_pilot:INCONCLUSIVE",
    "mosquito_cfd.benchmarks.boundary_pilot:K_MAX",
    "mosquito_cfd.benchmarks.boundary_pilot:K_MIN",
    "mosquito_cfd.benchmarks.boundary_pilot:MATTERS",
    "mosquito_cfd.benchmarks.boundary_pilot:MOMENT_COEFFICIENTS",
    "mosquito_cfd.benchmarks.boundary_pilot:PHASE_START",
    "mosquito_cfd.benchmarks.boundary_pilot:PILOT_DIR",
    "mosquito_cfd.benchmarks.boundary_pilot:REVERSAL_PHASES",
    "mosquito_cfd.benchmarks.boundary_pilot:STEP_HEADROOM",
    "mosquito_cfd.benchmarks.boundary_pilot:TAU_FORCE",
    "mosquito_cfd.benchmarks.boundary_pilot:TAU_MOMENT",
    "mosquito_cfd.benchmarks.boundary_pilot:TAU_VV_CHORD",
    "mosquito_cfd.benchmarks.boundary_pilot:TAU_VV_NORMAL",
    "mosquito_cfd.benchmarks.boundary_pilot:WING_VERTEX",
    "mosquito_cfd.benchmarks.boundary_pilot:_AXES",
    "mosquito_cfd.force_surrogate.constants:CHORD",
    "mosquito_cfd.force_surrogate.constants:DT",
    "mosquito_cfd.force_surrogate.constants:RHO",
    "mosquito_cfd.force_surrogate.constants:R_GYRATION",
    "mosquito_cfd.force_surrogate.constants:SPAN",
    "mosquito_cfd.force_surrogate.dataset:_REQUIRED_CSV_COLUMNS",
    "mosquito_cfd.force_surrogate.metadata_capture:_STEP_DT_RE",
    "mosquito_cfd.force_surrogate.settling:AT_FLOOR_FACTOR",
    "mosquito_cfd.force_surrogate.settling:CLAMP_SLACK",
    "mosquito_cfd.force_surrogate.settling:COMPARE_PRINT_UNITS",
    "mosquito_cfd.force_surrogate.settling:COMPARE_RELATIVE_TO_COLUMN",
    "mosquito_cfd.force_surrogate.settling:COMPLETE_FRACTION",
    "mosquito_cfd.force_surrogate.settling:COST_APPROVAL_ABOVE",
    "mosquito_cfd.force_surrogate.settling:FIRST_RATIO_BEAT",
    "mosquito_cfd.force_surrogate.settling:FORCE_COLUMNS",
    "mosquito_cfd.force_surrogate.settling:MAX_NOISE",
    "mosquito_cfd.force_surrogate.settling:MIN_BEATS",
    "mosquito_cfd.force_surrogate.settling:NOISE_FACTOR",
    "mosquito_cfd.force_surrogate.settling:SETTLED_TOLERANCE",
    "mosquito_cfd.force_surrogate.settling:TARGETS",
    "mosquito_cfd.force_surrogate.settling:_REQUIRED",
)
