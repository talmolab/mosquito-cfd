"""Constants, run table and literal scan of the production-box settling study.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``:
- "Pre-registered study constants" / "Constants agree" (task 1.3);
- "Study run set" / "The run table and boxes", "Malformed run tables are refused" (task 1.4);
- "Study run set" / "No configuration literals" (task 1.5).
"""

from __future__ import annotations

import ast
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

#: The ten pre-registered names and values, written out here (the spec's table).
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


def test_the_module_holds_the_ten_constants():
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
