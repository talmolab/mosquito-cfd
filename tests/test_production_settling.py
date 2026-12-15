"""Constants, run table and literal scan of the production-box settling study.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``:
- "Pre-registered study constants" / "Constants agree" (task 1.3);
- "Study run set" / "The run table and boxes", "Malformed run tables are refused" (task 1.4);
- "Study run set" / "No configuration literals" (task 1.5).
"""

from __future__ import annotations

import ast
import re
from dataclasses import replace
from pathlib import Path

import pytest

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.force_surrogate import settling

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "src/mosquito_cfd/benchmarks/production_settling.py"
PREREGISTRATION = REPO_ROOT / "examples/production_settling/PREREGISTRATION.md"
CHANGE = "add-production-box-settling"
CAPABILITY = "production-box-settling"

#: The eleven pre-registered names and values, written out here (the spec's table).
EXPECTED_CONSTANTS: dict[str, tuple[float, ...]] = {
    "STUDY_BEATS": (16.0,),
    "PRODUCTION_FRAMES": (20.0,),
    "REFERENCE_FRAMES": (2.0,),
    "C5_BEATS": (4.0,),
    "PROBE_STEPS": (400.0,),
    "C3_MAX_GRID_SIZE": (16.0,),
    "SETTLING_CUT_BEATS": (8.0,),
    "SENSITIVITY_K": (1.6, 3.0, 6.0),
    "K_FLOOR_BORROWED": (3.0,),
    "R3_WINDOW_HOURS": (60.0,),
    "R3_RETRY_HOURS": (18.0,),
}

#: Names the module imports and must not assign: source module -> names.
IMPORTED: dict[object, tuple[str, ...]] = {
    bp: (
        "TAU_FORCE",
        "TAU_MOMENT",
        "K_MIN",
        "K_MAX",
        "REFERENCE_FRACTION",
        "PHASE_START",
        "STEP_HEADROOM",
    ),
    settling: ("MIN_BEATS",),
}


def _spec_text() -> str:
    return ps.effective_spec_path(REPO_ROOT).read_text(encoding="utf-8")


def _prereg_text() -> str:
    return PREREGISTRATION.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- 1.3 constants


def test_the_module_holds_the_eleven_constants():
    assert ps.study_constants() == EXPECTED_CONSTANTS
    assert tuple(ps.study_constants()) == ps.STUDY_CONSTANT_NAMES


def test_constants_agree_across_module_preregistration_and_spec():
    spec = ps.parse_spec_constants(_spec_text())
    prereg = ps.read_constants_block(_prereg_text())
    assert spec == EXPECTED_CONSTANTS
    assert prereg == EXPECTED_CONSTANTS
    assert ps.constants_mismatches(spec, prereg) == []


def test_run_tables_agree_across_module_preregistration_and_spec():
    module = ps.run_table_tuples(ps.RUN_TABLE)
    assert len(module) == 12
    assert ps.parse_run_table(_spec_text()) == module
    assert ps.parse_run_table(_prereg_text()) == module


def test_a_value_edited_in_one_place_only_is_a_mismatch():
    text = _prereg_text().replace("C5_BEATS = 4\n", "C5_BEATS = 5\n")
    assert text != _prereg_text()
    spec = ps.parse_spec_constants(_spec_text())
    problems = ps.constants_mismatches(spec, ps.read_constants_block(text))
    assert len(problems) == 1 and "C5_BEATS" in problems[0]
    assert "PREREGISTRATION.md" in problems[0]

    spec_text = _spec_text().replace(
        "| `R3_WINDOW_HOURS` | 60 |", "| `R3_WINDOW_HOURS` | 48 |"
    )
    assert spec_text != _spec_text()
    problems = ps.constants_mismatches(
        ps.parse_spec_constants(spec_text), ps.read_constants_block(_prereg_text())
    )
    assert (
        len(problems) == 1
        and "R3_WINDOW_HOURS" in problems[0]
        and "spec" in problems[0]
    )

    module = {**ps.study_constants(), "STUDY_BEATS": (12.0,)}
    problems = ps.constants_mismatches(
        ps.parse_spec_constants(_spec_text()),
        ps.read_constants_block(_prereg_text()),
        module=module,
    )
    # The module disagrees with both documents.
    assert len(problems) == 2 and all("STUDY_BEATS" in p for p in problems)


@pytest.mark.parametrize("edited", ["1.6, 3", "3, 1.6, 6", "1.6, 6, 3"])
def test_sensitivity_k_dropped_or_reordered_in_one_place_is_a_mismatch(edited):
    spec = ps.parse_spec_constants(_spec_text())
    prereg_text = _prereg_text().replace(
        "SENSITIVITY_K = 1.6, 3, 6", f"SENSITIVITY_K = {edited}"
    )
    assert prereg_text != _prereg_text()
    problems = ps.constants_mismatches(spec, ps.read_constants_block(prereg_text))
    assert len(problems) == 1 and "SENSITIVITY_K" in problems[0]

    spec_text = _spec_text().replace(
        "| `SENSITIVITY_K` | 1.6, 3, 6 |", f"| `SENSITIVITY_K` | {edited} |"
    )
    assert spec_text != _spec_text()
    problems = ps.constants_mismatches(
        ps.parse_spec_constants(spec_text), ps.read_constants_block(_prereg_text())
    )
    assert len(problems) == 1 and "SENSITIVITY_K" in problems[0]


def test_a_name_missing_from_any_place_is_a_mismatch():
    spec = ps.parse_spec_constants(_spec_text())
    prereg = ps.read_constants_block(_prereg_text())
    for name in ps.STUDY_CONSTANT_NAMES:
        without = {k: v for k, v in prereg.items() if k != name}
        problems = ps.constants_mismatches(spec, without)
        assert problems == [f"{name}: missing from PREREGISTRATION.md"]
        without = {k: v for k, v in spec.items() if k != name}
        assert ps.constants_mismatches(without, prereg) == [
            f"{name}: missing from spec"
        ]
        module = {k: v for k, v in ps.study_constants().items() if k != name}
        problems = ps.constants_mismatches(spec, prereg, module=module)
        assert problems == [f"{name}: missing from production_settling.py"]


def test_an_extra_name_is_a_mismatch():
    spec = ps.parse_spec_constants(_spec_text())
    prereg = {**ps.read_constants_block(_prereg_text()), "EXTRA_BEATS": (3.0,)}
    problems = ps.constants_mismatches(spec, prereg)
    assert problems == [
        "EXTRA_BEATS: in PREREGISTRATION.md but not a pre-registered constant"
    ]


def test_a_parse_that_finds_nothing_raises():
    with pytest.raises(ValueError, match="no constant row"):
        ps.parse_spec_constants(
            "### Requirement: Pre-registered study constants\n\nnothing\n"
        )
    with pytest.raises(ValueError, match="Pre-registered study constants"):
        ps.parse_spec_constants("no requirement here\n| `STUDY_BEATS` | 16 |\n")
    with pytest.raises(ValueError, match="study-constants block"):
        ps.read_constants_block("no block\n")
    empty_block = (
        "<!-- study-constants:start -->\n```\n```\n<!-- study-constants:end -->\n"
    )
    with pytest.raises(ValueError, match="no constant"):
        ps.read_constants_block(empty_block)
    header = "| run | box | kinematics | role | frames | settle beats | host | C5 reference |\n"
    with pytest.raises(ValueError, match="no run row"):
        ps.parse_run_table(header + "|---|---|---|---|---|---|---|---|\n\nafter\n")
    with pytest.raises(ValueError, match="no run table"):
        ps.parse_run_table("no table\n")
    with pytest.raises(ValueError, match="2 run tables"):
        ps.parse_run_table((header + "|---|---|---|---|---|---|---|---|\n\n") * 2)


def test_constant_parsers_refuse_a_repeated_name_or_a_bad_line():
    block = "<!-- study-constants:start -->\nSTUDY_BEATS = 16\nSTUDY_BEATS = 16\n<!-- study-constants:end -->\n"
    with pytest.raises(ValueError, match="STUDY_BEATS appears twice"):
        ps.read_constants_block(block)
    block = "<!-- study-constants:start -->\nSTUDY_BEATS: 16\n<!-- study-constants:end -->\n"
    with pytest.raises(ValueError, match="not a NAME = value line"):
        ps.read_constants_block(block)
    spec = (
        "### Requirement: Pre-registered study constants\n\n"
        "| `STUDY_BEATS` | 16 |\n| `STUDY_BEATS` | 16 |\n"
    )
    with pytest.raises(ValueError, match="STUDY_BEATS appears twice"):
        ps.parse_spec_constants(spec)


def test_spec_constants_are_read_from_their_requirement_only():
    # A constant-like row in another requirement is not read.
    spec = (
        "### Requirement: Other\n\n| `STUDY_BEATS` | 99 |\n\n"
        "### Requirement: Pre-registered study constants\n\n| `STUDY_BEATS` | 16 |\n\n"
        "### Requirement: After\n\n| `C5_BEATS` | 7 |\n"
    )
    assert ps.parse_spec_constants(spec) == {"STUDY_BEATS": (16.0,)}


def test_a_run_table_cell_edited_in_one_place_only_differs():
    module = ps.run_table_tuples(ps.RUN_TABLE)
    edited = _prereg_text().replace(
        "| `R2_s45` | `R2` | `s45_f100_p30` | `reference_2` | 2 | 13 |",
        "| `R2_s45` | `R2` | `s45_f100_p30` | `reference_2` | 2 | 16 |",
    )
    assert edited != _prereg_text()
    assert ps.parse_run_table(edited) != module
    dropped = _prereg_text().replace(
        "| `C3_s55` | `production` | `s55_f115_p30` | `noise` | 20 | 16 | `a5000` | none |\n",
        "",
    )
    assert dropped != _prereg_text()
    assert ps.parse_run_table(dropped) != module


def test_the_module_assigns_none_of_the_imported_names():
    tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
    assigned = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }
    for source, names in IMPORTED.items():
        for name in names:
            assert name not in assigned, f"production_settling.py assigns {name}"
            assert getattr(ps, name) is getattr(source, name), name


def test_the_assignment_scan_sees_an_assignment():
    # Positive control for the scan above.
    tree = ast.parse("K_MIN = 2\n")
    assert any(
        isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id == "K_MIN"
        for n in ast.walk(tree)
    )


# --------------------------------------------------------------------------- the effective spec


def _write(path: Path, text: str = "spec\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_effective_spec_is_the_change_delta_while_the_change_is_active(tmp_path):
    delta = _write(tmp_path / f"openspec/changes/{CHANGE}/specs/{CAPABILITY}/spec.md")
    assert ps.effective_spec_path(tmp_path) == delta


def test_effective_spec_is_the_archived_spec_after_the_archive(tmp_path):
    _write(
        tmp_path
        / f"openspec/changes/archive/2027-01-01-{CHANGE}/specs/{CAPABILITY}/spec.md"
    )
    live = _write(tmp_path / f"openspec/specs/{CAPABILITY}/spec.md")
    assert ps.effective_spec_path(tmp_path) == live


def test_effective_spec_refuses_neither_and_both(tmp_path):
    with pytest.raises(FileNotFoundError, match=CAPABILITY):
        ps.effective_spec_path(tmp_path)
    _write(tmp_path / f"openspec/changes/{CHANGE}/specs/{CAPABILITY}/spec.md")
    _write(tmp_path / f"openspec/specs/{CAPABILITY}/spec.md")
    with pytest.raises(ValueError, match="both"):
        ps.effective_spec_path(tmp_path)


# --------------------------------------------------------------------------- 1.4 run table, boxes

COORDINATE_SPEC = REPO_ROOT / "openspec/specs/coordinate-convention/spec.md"


def _row(run: str) -> ps.RunRow:
    return next(r for r in ps.RUN_TABLE if r.run == run)


def _without(*runs: str) -> list[ps.RunRow]:
    return [r for r in ps.RUN_TABLE if r.run not in runs]


def _with_settle(run: str, beats) -> list[ps.RunRow]:
    return [replace(r, settle_beats=beats) if r.run == run else r for r in ps.RUN_TABLE]


EXPECTED_RUN_TABLE = [
    ("P_s35", "production", "s35_f085_p30", "production", 20, 16, "a5000", None),
    ("P_s45", "production", "s45_f100_p30", "production", 20, 16, "a5000", None),
    (
        "P_s55",
        "production",
        "s55_f115_p30",
        "production",
        20,
        16,
        "a5000",
        "CONFIRM_s55",
    ),
    ("R_s35", "R", "s35_f085_p30", "reference", 2, 16, "a5000", None),
    ("R_s45", "R", "s45_f100_p30", "reference", 2, 16, "a5000", None),
    ("R_s55", "R", "s55_f115_p30", "reference", 2, 16, "a5000", "R_s55"),
    ("R2_s35", "R2", "s35_f085_p30", "reference_2", 2, 16, "a5000", None),
    ("R2_s45", "R2", "s45_f100_p30", "reference_2", 2, 13, "a5000", None),
    ("R2_s55", "R2", "s55_f115_p30", "reference_2", 2, 16, "a5000", "R2_s55"),
    ("R3_s55", "R3", "s55_f115_p30", "reference_3", 2, 16, "a40", "R3_s55"),
    ("C3_s55", "production", "s55_f115_p30", "noise", 20, 16, "a5000", None),
    (
        "probe_P_s55",
        "production",
        "s55_f115_p30",
        "probe",
        20,
        16,
        "a5000",
        "CONFIRM_s55",
    ),
]


def test_the_run_table_has_exactly_the_twelve_rows():
    assert ps.run_table_tuples(ps.RUN_TABLE) == EXPECTED_RUN_TABLE
    assert ps.run_table_problems(ps.RUN_TABLE) == []
    ps.validate_run_table(ps.RUN_TABLE)


def test_base_decks_and_overrides():
    for row in ps.RUN_TABLE:
        assert (
            row.base_deck == f"examples/prelim_sweep/inputs/inputs.3d.{row.kinematics}"
        )
        assert (REPO_ROOT / row.base_deck).is_file()
        expected = (("max_step", "400"),) if row.role == "probe" else ()
        assert row.overrides == expected, row.run


def test_the_production_box_is_the_decided_block():
    import test_boundary_docs as docs

    block = docs.decided_block(COORDINATE_SPEC.read_text(encoding="utf-8"))
    values, problems = docs.read_keys(docs.deck_keys(block), docs.BLOCK_ARITY)
    assert problems == []
    box = ps.PRODUCTION_BOX
    assert box.name == "production"
    assert tuple(map(float, box.prob_lo)) == values["geometry.prob_lo"]
    assert tuple(map(float, box.prob_hi)) == values["geometry.prob_hi"]
    assert tuple(map(float, box.is_periodic)) == values["geometry.is_periodic"]
    assert tuple(map(float, box.lo_bc)) == values["ns.lo_bc"]
    assert tuple(map(float, box.hi_bc)) == values["ns.hi_bc"]
    assert box.n_cell == (64, 96, 64)
    assert bp.box_problems(box) == []


def test_reference_rows_use_the_pilot_box_objects():
    assert ps.STUDY_BOXES["production"] is ps.PRODUCTION_BOX
    for name in ("R", "R2", "R3"):
        assert ps.STUDY_BOXES[name] is bp.BOXES[name]
    assert set(ps.STUDY_BOXES) == {"production", "R", "R2", "R3"}
    for row in ps.RUN_TABLE:
        assert ps.box_of(row) is ps.STUDY_BOXES[row.box]


def test_far_field_rows():
    table = ps.RUN_TABLE
    assert ps.far_field_row(table, "s55_f115_p30").run == "R3_s55"
    assert ps.far_field_row(table, "s45_f100_p30").run == "R2_s45"
    assert ps.far_field_row(table, "s35_f085_p30").run == "R2_s35"
    only_r = _without("R2_s35")
    assert ps.far_field_row(only_r, "s35_f085_p30").run == "R_s35"
    assert ps.far_field_row(_without("R_s35", "R2_s35"), "s35_f085_p30") is None


def _refused(table, match: str) -> None:
    problems = ps.run_table_problems(table)
    assert any(match in p for p in problems), problems
    with pytest.raises(ps.RunTableError, match=re.escape(match)):
        ps.validate_run_table(table)


def test_two_reference_3_rows_are_refused():
    extra = replace(_row("R3_s55"), run="R3_s45", kinematics="s45_f100_p30")
    _refused([*ps.RUN_TABLE, extra], "more than one reference_3 row")


def test_zero_or_two_noise_rows_are_refused():
    _refused(_without("C3_s55"), "0 noise rows, expected exactly one")
    extra = replace(_row("C3_s55"), run="C3_s45", kinematics="s45_f100_p30")
    _refused([*ps.RUN_TABLE, extra], "2 noise rows, expected exactly one")


def test_a_noise_kinematics_without_a_production_row_is_refused():
    table = [
        replace(r, kinematics="s65_f130_p30") if r.role == "noise" else r
        for r in ps.RUN_TABLE
    ]
    _refused(table, "noise kinematics s65_f130_p30 has no production row")


def test_a_production_kinematics_without_a_reference_is_refused():
    _refused(
        _without("R_s45"), "production kinematics s45_f100_p30 has no reference row"
    )


def test_a_reference_3_kinematics_without_a_reference_2_is_refused():
    _refused(
        _without("R2_s55"), "reference_3 kinematics s55_f115_p30 has no reference_2 row"
    )


def test_a_reference_2_kinematics_without_a_reference_is_refused():
    """d1 needs the kinematics' reference run (review of PR 1b-i)."""
    extra = replace(_row("R2_s35"), run="R2_s65", kinematics="s65_f130_p30")
    _refused(
        [*ps.RUN_TABLE, extra],
        "reference_2 kinematics s65_f130_p30 has no reference row",
    )
    _refused(
        _without("R_s45"), "reference_2 kinematics s45_f100_p30 has no reference row"
    )


def test_two_rows_of_the_same_role_and_kinematics_are_refused():
    extra = replace(_row("R_s45"), run="R_s45_again")
    _refused(
        [*ps.RUN_TABLE, extra], "2 rows with role reference and kinematics s45_f100_p30"
    )


@pytest.mark.parametrize("beats", [4, 17, 13.0, True, "13"])
def test_settle_beats_outside_the_range_are_refused(beats):
    _refused(_with_settle("R2_s45", beats), "settle beats")
    _refused(_with_settle("R2_s45", beats), "R2_s45")


@pytest.mark.parametrize("run", ["P_s35", "C3_s55", "probe_P_s55", "R_s45", "R2_s55"])
def test_settle_beats_below_the_study_length_off_a_far_field_run_are_refused(run):
    # R2_s55 is not a far-field run: its kinematics has a reference_3 row.
    _refused(_with_settle(run, 13), f"settle beats 13 of run {run}")
    _refused(_with_settle(run, 13), "not its kinematics' far-field run")


@pytest.mark.parametrize("run", ["R2_s45", "R2_s35", "R3_s55"])
@pytest.mark.parametrize("beats", [5, 16])
def test_settle_beats_of_5_and_16_on_a_far_field_row_are_accepted(run, beats):
    assert ps.run_table_problems(_with_settle(run, beats)) == []


def test_unknown_role_host_or_box_is_refused():
    _refused(
        [replace(r, role="extra") if r.run == "R_s45" else r for r in ps.RUN_TABLE],
        "unknown role extra",
    )
    _refused(
        [replace(r, host="a100") if r.run == "R_s45" else r for r in ps.RUN_TABLE],
        "unknown host a100",
    )
    _refused(
        [replace(r, box="R4") if r.run == "R_s45" else r for r in ps.RUN_TABLE],
        "unknown box R4",
    )


# --------------------------------------------------------------------------- PR 1a review


def _renamed(run: str, new: str) -> list[ps.RunRow]:
    return [replace(r, run=new) if r.run == run else r for r in ps.RUN_TABLE]


def test_a_repeated_run_name_is_refused():
    # The noise run renamed P_s55 would overwrite P_s55's deck.
    _refused(_renamed("C3_s55", "P_s55"), "run name P_s55 appears 2 times")


@pytest.mark.parametrize(
    "name", ["../R_s45", "a/b", "", "R s45", "R_s45\\x", "R-s45", "a.b"]
)
def test_a_run_name_that_is_not_a_plain_word_is_refused(name):
    _refused(_renamed("R_s45", name), f"run name {name!r}: not letters, digits and _")


def test_a_probe_without_a_production_row_is_refused():
    table = [
        replace(r, kinematics="s65_f130_p30") if r.role == "probe" else r
        for r in ps.RUN_TABLE
    ]
    _refused(table, "probe kinematics s65_f130_p30 has no production row")


@pytest.mark.parametrize(
    "overrides",
    [(), (("max_step", "500"),), (("max_step", "400"), ("stop_time", "1"))],
)
def test_probe_overrides_other_than_its_steps_are_refused(overrides):
    table = [
        replace(r, overrides=overrides) if r.role == "probe" else r
        for r in ps.RUN_TABLE
    ]
    _refused(table, "run probe_P_s55: overrides")


def test_overrides_off_the_probe_are_refused():
    table = [
        replace(r, overrides=(("max_step", "400"),)) if r.run == "R_s45" else r
        for r in ps.RUN_TABLE
    ]
    _refused(table, "run R_s45: overrides on a row that is not the probe")


@pytest.mark.parametrize(
    ("run", "box"),
    [("R_s45", "R2"), ("R2_s45", "production"), ("P_s35", "R"), ("C3_s55", "R3")],
)
def test_a_box_that_does_not_match_the_role_is_refused(run, box):
    role = _row(run).role
    _refused(
        [replace(r, box=box) if r.run == run else r for r in ps.RUN_TABLE],
        f"run {run}: role {role} runs in box {ps.ROLE_BOXES[role]}, not {box}",
    )


@pytest.mark.parametrize("frames", [0, -1, 2.5, True, "20"])
def test_frames_that_are_not_a_positive_whole_number_are_refused(frames):
    table = [replace(r, frames=frames) if r.run == "P_s35" else r for r in ps.RUN_TABLE]
    _refused(table, f"frames {frames!r} of run P_s35: not a whole number of at least 1")


def test_the_role_selector_refuses_an_unknown_role():
    assert [r.run for r in ps.rows_of(ps.RUN_TABLE, "noise")] == ["C3_s55"]
    with pytest.raises(ValueError, match="unknown role refrence"):
        ps.rows_of(ps.RUN_TABLE, "refrence")


def test_the_role_names_are_named_constants():
    assert ps.ROLES == (
        ps.ROLE_PRODUCTION,
        ps.ROLE_REFERENCE,
        ps.ROLE_REFERENCE_2,
        ps.ROLE_REFERENCE_3,
        ps.ROLE_NOISE,
        ps.ROLE_PROBE,
    )
    assert set(ps.ROLE_BOXES) == set(ps.ROLES)


def test_hosts_are_the_pilot_arena_hosts():
    assert set(ps.HOSTS) == set(bp.ARENA_BYTES)


@pytest.mark.parametrize(
    "name",
    [
        "build_study_files",
        "check_study_files",
        "protected_paths",
        "init_protected",
        "protected_problems",
    ],
)
def test_the_run_table_is_a_required_argument(name):
    import inspect

    parameter = inspect.signature(getattr(ps, name)).parameters["table"]
    assert parameter.default is inspect.Parameter.empty


def test_a_run_table_without_its_separator_row_is_refused():
    text = _prereg_text()
    header = "| " + " | ".join(ps.RUN_TABLE_COLUMNS) + " |\n"
    assert header in text
    start = text.index(header) + len(header)
    end = text.index("\n", start) + 1
    with pytest.raises(ValueError, match="separator"):
        ps.parse_run_table(text[:start] + text[end:])


# --------------------------------------------------------------------------- 1.5 literal scan

#: Files the scan covers: the gated module (task 1.5) and the report module (task 6.1).
REPORT_MODULE_PATH = MODULE_PATH.with_name("production_settling_report.py")
SCANNED = (MODULE_PATH, REPORT_MODULE_PATH)
BANNED_FLOATS = (0.85, 1.15)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                ids.add(id(body[0].value))
    return ids


def _run_table_nodes(tree: ast.Module) -> set[int]:
    ids: set[int] = set()
    for stmt in tree.body:
        targets = (
            stmt.targets
            if isinstance(stmt, ast.Assign)
            else [stmt.target]
            if isinstance(stmt, ast.AnnAssign)
            else []
        )
        if any(isinstance(t, ast.Name) and t.id == "RUN_TABLE" for t in targets):
            ids.update(id(n) for n in ast.walk(stmt))
    return ids


def configuration_literals(source: str, table) -> list[str]:
    """Every string literal naming a run or a corpus kinematics, and every banned float.

    Outside the ``RUN_TABLE`` assignment and docstrings; f-string parts are included.
    """
    tree = ast.parse(source)
    skip = _docstring_nodes(tree) | _run_table_nodes(tree)
    names = {r.run for r in table} | {r.c5_reference for r in table if r.c5_reference}
    names |= {"s35", "s45", "s55"}
    hits: list[str] = []
    for node in ast.walk(tree):
        if id(node) in skip or not isinstance(node, ast.Constant):
            continue
        value = node.value
        if isinstance(value, bytes):
            value = value.decode("latin-1")
        if isinstance(value, str):
            hits += [
                f"line {node.lineno}: {value!r} names {n}" for n in names if n in value
            ]
        elif isinstance(value, float) and value in BANNED_FLOATS:
            hits.append(f"line {node.lineno}: float {value}")
    return hits


@pytest.mark.parametrize("path", SCANNED, ids=lambda p: p.name)
def test_no_configuration_literals(path):
    hits = configuration_literals(path.read_text(encoding="utf-8"), ps.RUN_TABLE)
    assert hits == [], "\n".join(hits)


@pytest.mark.parametrize(
    "alias",
    [
        '_K = "s55_f115_p30"\n',
        '_RUN = "R2_s45"\n',
        "_F = 1.15\n",
        "_F = 0.85\n",
        'def f(x):\n    return f"inputs.3d.{x}_s35"\n',
        '_REF = "CONFIRM_s55"\n',
        '_B = b"s55"\n',
    ],
)
@pytest.mark.parametrize("path", SCANNED, ids=lambda p: p.name)
def test_the_scan_finds_a_module_level_alias(alias, path):
    # Positive control: a copy of each scanned module with one alias added fails the scan.
    source = path.read_text(encoding="utf-8") + "\n" + alias
    assert configuration_literals(source, ps.RUN_TABLE) != []


def test_the_scan_skips_the_run_table_and_docstrings():
    source = '"""Docstring naming s55."""\nRUN_TABLE = ("P_s55",)\n'
    assert configuration_literals(source, ps.RUN_TABLE) == []


# --------------------------------------------------------------------------- 2.7 predicate


def test_the_predicate_is_true_while_the_change_folder_exists(tmp_path):
    (tmp_path / f"openspec/changes/{CHANGE}").mkdir(parents=True)
    assert ps.change_active(tmp_path) is True


def test_the_predicate_is_false_after_the_archive(tmp_path):
    (tmp_path / f"openspec/changes/archive/2027-01-01-{CHANGE}").mkdir(parents=True)
    assert ps.change_active(tmp_path) is False
    assert ps.change_known(tmp_path) is True


def test_the_predicate_is_false_with_neither(tmp_path):
    (tmp_path / "openspec/changes/archive/2027-01-01-other-change").mkdir(parents=True)
    (tmp_path / "openspec/changes/other-change").mkdir(parents=True)
    assert ps.change_active(tmp_path) is False
    assert ps.change_known(tmp_path) is False


def test_this_repository_has_the_change_or_its_archive():
    # A wrong root (or a renamed change) must not make the protected-files and pins tests skip
    # silently.
    assert ps.change_known(REPO_ROOT), (
        f"neither openspec/changes/{CHANGE}/ nor its archive exists under {REPO_ROOT}"
    )


def test_the_protected_files_test_skips_exactly_when_the_change_is_not_active():
    import test_production_settling_protected as protected

    assert protected.SKIP is (not ps.change_active(REPO_ROOT))
    if (REPO_ROOT / f"openspec/changes/{CHANGE}").is_dir():
        assert protected.SKIP is False


# --------------------------------------------------------------------------- fix re-review


def test_run_names_equal_without_case_are_refused():
    # On a case-insensitive file system inputs.3d.p_s55 and inputs.3d.P_s55 are one file.
    _refused(
        _renamed("C3_s55", "p_s55"), "run name P_s55 appears 2 times (ignoring case)"
    )


def test_a_run_name_that_is_not_a_string_is_refused_not_a_crash():
    _refused(
        _renamed("R_s45", ["R_s45"]), "run name ['R_s45']: not letters, digits and _"
    )


@pytest.mark.parametrize(
    "separator",
    ["| | | | | | | | |", "|---|---|", "|---|---|---|---|---|---|---|---|---|"],
)
def test_a_separator_row_with_empty_cells_or_another_column_count_is_refused(separator):
    text = _prereg_text()
    header = "| " + " | ".join(ps.RUN_TABLE_COLUMNS) + " |\n"
    start = text.index(header) + len(header)
    end = text.index("\n", start)
    with pytest.raises(ValueError, match="separator"):
        ps.parse_run_table(text[:start] + separator + text[end:])
