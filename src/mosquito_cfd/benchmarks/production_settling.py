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

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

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

ROLES: tuple[str, ...] = (
    "production",
    "reference",
    "reference_2",
    "reference_3",
    "noise",
    "probe",
)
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

FAR_FIELD_ORDER: tuple[str, ...] = ("reference_3", "reference_2", "reference")


class RunTableError(ValueError):
    """A run table breaks the requirement "Study run set"."""


def _rows(
    table: Sequence[RunRow], role: str, kinematics: str | None = None
) -> list[RunRow]:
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
        rows = _rows(table, role, kinematics)
        if rows:
            return rows[0]
    return None


def _whole(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def run_table_problems(table: Sequence[RunRow]) -> list[str]:
    """Every way ``table`` breaks the requirement "Study run set" (empty when it is valid)."""
    out: list[str] = []
    for r in table:
        if r.role not in ROLES:
            out.append(f"run {r.run}: unknown role {r.role}")
        if r.host not in HOSTS:
            out.append(f"run {r.run}: unknown host {r.host}")
        if r.box not in STUDY_BOXES:
            out.append(f"run {r.run}: unknown box {r.box}")
    noise = _rows(table, "noise")
    if len(noise) != 1:
        out.append(f"{len(noise)} noise rows, expected exactly one")
    for r in noise:
        if not _rows(table, "production", r.kinematics):
            out.append(f"noise kinematics {r.kinematics} has no production row")
    if len(_rows(table, "reference_3")) > 1:
        out.append("more than one reference_3 row")
    for r in _rows(table, "production"):
        if not _rows(table, "reference", r.kinematics):
            out.append(f"production kinematics {r.kinematics} has no reference row")
    for r in _rows(table, "reference_3"):
        if not _rows(table, "reference_2", r.kinematics):
            out.append(f"reference_3 kinematics {r.kinematics} has no reference_2 row")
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
