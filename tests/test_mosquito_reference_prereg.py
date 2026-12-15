"""The mosquito reference pilot's pre-registration agrees with its gated module.

OpenSpec change ``add-mosquito-reference-point`` (advances #201, #237, #79), capability
``mosquito-reference-pilot``, requirement "The pilot is pre-registered" (task 3.1) and the
scenario "The committed max_step values" of "Pilot run matrix" (task 3.2).
"""

from __future__ import annotations

from pathlib import Path

import _flight_scale_blocks as fb
import pytest

from mosquito_cfd.benchmarks import mosquito_reference as mr

REPO_ROOT = Path(__file__).resolve().parents[1]
PREREG = REPO_ROOT / "examples" / "mosquito_reference" / "PREREGISTRATION.md"
CHANGE_SPEC = (
    REPO_ROOT
    / "openspec/changes/add-mosquito-reference-point/specs/mosquito-reference-pilot/spec.md"
)
LIVE_SPEC = REPO_ROOT / "openspec/specs/mosquito-reference-pilot/spec.md"


def _prereg() -> str:
    return PREREG.read_text(encoding="utf-8")


def _block_lines(text: str) -> list[str]:
    body = text.split(mr.CONSTANTS_START, 1)[1].split(mr.CONSTANTS_END, 1)[0]
    return body.split("\n")


def _replace_block_line(text: str, name: str, new: str | None) -> str:
    """``text`` with the block line of ``name`` replaced by ``new`` (``None`` removes it)."""
    lines = text.split("\n")
    hits = [i for i, ln in enumerate(lines) if ln.strip().startswith(f"{name} =")]
    assert len(hits) == 1, f"{name}: {len(hits)} block lines"
    if new is None:
        del lines[hits[0]]
    else:
        lines[hits[0]] = new
    return "\n".join(lines)


# --------------------------------------------------------------------------- constants block


def test_the_block_and_the_module_agree():
    """Scenario: The block and the module agree."""
    block = mr.read_constants_block(_prereg())
    assert mr.constants_mismatches(block) == []
    assert set(block) == set(mr.PREREGISTERED_NAMES)


def test_the_registered_values_are_the_designs():
    """The values written out here, not read from the module (design D5)."""
    assert mr.preregistered_values() == {
        "FIXED_DT": (0.00025,),
        "CFL": (0.6,),
        "STEP_HEADROOM": (1.1,),
        "REFINEMENT_RATIO": (2.0,),
        "GRADED_CENTRES": (1.5, 2.0),
        "BEAT1_CENTRES": (0.5, 1.0),
        "EDGE_MARGIN": (0.02,),
        "GCI_FLOOR": (0.05,),
        "P_OBS_MIN": (0.5,),
        "P_OBS_MAX": (3.0,),
        "MAX_PHASE_SHIFT": (0.05,),
        "DT_REL_TOL": (1e-9,),
        "DIAGNOSTIC_WINDOW": (1.25, 2.25),
        "HARDWARE_WINDOW_END": (0.1,),
    }


def test_a_constant_added_to_the_block_is_named():
    text = _prereg().replace(mr.CONSTANTS_END, "EXTRA_ONE = 4\n" + mr.CONSTANTS_END)
    assert mr.constants_mismatches(mr.read_constants_block(text)) == [
        "EXTRA_ONE: in PREREGISTRATION.md but not in mosquito_reference.py"
    ]


def test_a_constant_removed_from_the_block_is_named():
    text = _replace_block_line(_prereg(), "GCI_FLOOR", None)
    assert mr.constants_mismatches(mr.read_constants_block(text)) == [
        "GCI_FLOOR: in mosquito_reference.py but not in PREREGISTRATION.md"
    ]


def test_a_value_changed_in_the_block_is_named():
    text = _replace_block_line(_prereg(), "MAX_PHASE_SHIFT", "MAX_PHASE_SHIFT = 0.06")
    assert mr.constants_mismatches(mr.read_constants_block(text)) == [
        "MAX_PHASE_SHIFT: PREREGISTRATION.md has (0.06,), mosquito_reference.py has (0.05,)"
    ]


def test_a_tuple_changed_in_the_block_is_named():
    text = _replace_block_line(_prereg(), "GRADED_CENTRES", "GRADED_CENTRES = 1.5")
    assert mr.constants_mismatches(mr.read_constants_block(text)) == [
        "GRADED_CENTRES: PREREGISTRATION.md has (1.5,), mosquito_reference.py has (1.5, 2.0)"
    ]


def test_a_constant_added_to_the_module_is_named(monkeypatch):
    monkeypatch.setattr(mr, "EXTRA_TWO", 7.0, raising=False)
    monkeypatch.setattr(
        mr, "PREREGISTERED_NAMES", (*mr.PREREGISTERED_NAMES, "EXTRA_TWO")
    )
    assert mr.constants_mismatches(mr.read_constants_block(_prereg())) == [
        "EXTRA_TWO: in mosquito_reference.py but not in PREREGISTRATION.md"
    ]


def test_a_constant_removed_from_the_module_is_named(monkeypatch):
    names = tuple(n for n in mr.PREREGISTERED_NAMES if n != "EDGE_MARGIN")
    monkeypatch.setattr(mr, "PREREGISTERED_NAMES", names)
    assert mr.constants_mismatches(mr.read_constants_block(_prereg())) == [
        "EDGE_MARGIN: in PREREGISTRATION.md but not in mosquito_reference.py"
    ]


def test_a_value_changed_in_the_module_is_named(monkeypatch):
    monkeypatch.setattr(mr, "GCI_FLOOR", 0.06)
    assert mr.constants_mismatches(mr.read_constants_block(_prereg())) == [
        "GCI_FLOOR: PREREGISTRATION.md has (0.05,), mosquito_reference.py has (0.06,)"
    ]


@pytest.mark.parametrize(
    ("text", "match"),
    [
        pytest.param("no block", "exactly one mref-constants block", id="none"),
        pytest.param(
            f"{mr.CONSTANTS_START}\nA = 1\n{mr.CONSTANTS_END}\n{mr.CONSTANTS_START}\n",
            "exactly one mref-constants block",
            id="two-starts",
        ),
        pytest.param(
            f"{mr.CONSTANTS_END}\nA = 1\n{mr.CONSTANTS_START}\n",
            "end marker comes before",
            id="reversed",
        ),
        pytest.param(
            f"{mr.CONSTANTS_START}\nA = 1\nA = 2\n{mr.CONSTANTS_END}\n",
            "A appears twice",
            id="repeat",
        ),
        pytest.param(
            f"{mr.CONSTANTS_START}\nA: 1\n{mr.CONSTANTS_END}\n",
            "not a NAME = value line",
            id="bad-line",
        ),
        pytest.param(
            f"{mr.CONSTANTS_START}\n\n{mr.CONSTANTS_END}\n", "no constant", id="empty"
        ),
    ],
)
def test_a_malformed_block_is_refused(text, match):
    with pytest.raises(ValueError, match=match):
        mr.read_constants_block(text)


def test_the_block_parser_reads_tuples_and_skips_fences():
    text = f"{mr.CONSTANTS_START}\n```\nA = 1.5, 2\nB = 1e-9\n```\n{mr.CONSTANTS_END}\n"
    assert mr.read_constants_block(text) == {"A": (1.5, 2.0), "B": (1e-9,)}


# --------------------------------------------------------------------------- run and probe tables


def test_the_run_tables_in_the_preregistration_are_the_modules():
    """The tables between the mref-runs markers equal the module's rendering."""
    assert mr.run_tables_problems(_prereg()) == []


def test_a_one_digit_edit_of_the_run_tables_fails():
    text = _prereg()
    region = mr.runs_region(text)
    assert "| 35200 |" in region
    edited = text.replace(region, region.replace("| 35200 |", "| 35201 |", 1))
    assert mr.run_tables_problems(edited) == [
        "PREREGISTRATION.md: the run and probe tables differ from the module's rendering"
    ]


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("nothing", id="none"),
        pytest.param(f"{mr.RUNS_END}\n{mr.RUNS_START}\n", id="reversed"),
        pytest.param(
            f"{mr.RUNS_START}\n{mr.RUNS_START}\n{mr.RUNS_END}\n", id="two-starts"
        ),
    ],
)
def test_malformed_run_markers_are_named(text):
    problems = mr.run_tables_problems(text)
    assert len(problems) == 1 and "mref-runs" in problems[0]


def _spec_text() -> str:
    path = CHANGE_SPEC if CHANGE_SPEC.is_file() else LIVE_SPEC
    return path.read_text(encoding="utf-8")


def test_the_spec_tables_are_the_modules():
    """Every row the module renders is a row of the spec's "Pilot run matrix" tables."""
    spec_lines = {ln.strip() for ln in _spec_text().split("\n")}
    rendered = [ln for ln in mr.render_run_tables().split("\n") if ln.startswith("|")]
    assert len(rendered) == 13  # 2 headers, 2 separators, 6 runs, 3 probes
    missing = [ln for ln in rendered if ln not in spec_lines]
    assert missing == []


# --------------------------------------------------------------------------- max_step


@pytest.mark.parametrize(
    ("stop_time", "steps"),
    [(8.0, 35200), (2.25, 9900), (1.0, 4400), (0.1, 440), (7.0, 30800), (2.5, 11000)],
)
def test_max_step_known_answers(stop_time, steps):
    """Scenario: The committed max_step values (and the synthetic table's two)."""
    assert mr.max_step_for(stop_time) == steps


def test_the_committed_tables_carry_the_committed_max_steps():
    runs = {r.name: mr.max_step_for(r.stop_time) for r in mr.RUN_TABLE}
    assert runs == {
        "MREF_C": 35200,
        "MREF_M": 35200,
        "MREF_F": 9900,
        "VAL_C": 35200,
        "VAL_M": 35200,
        "VAL_F": 9900,
    }
    probes = {p.name: mr.max_step_for(p.stop_time) for p in mr.PROBE_TABLE}
    assert probes == {"VAL_F_PROBE": 4400, "MREF_F_PROBE": 440, "VAL_C_PROBE": 440}


def test_the_kinematics_are_the_reference_and_validated_points():
    k = {p.name: p for p in mr.KINEMATICS}
    assert (k["mref"].phi_amp_deg, k["mref"].f_star) == (21.33, 1.0)
    assert (k["mref"].pitch_amp_deg, k["mref"].nu_star) == (30.0, 0.02774)
    assert (k["val"].phi_amp_deg, k["val"].f_star) == (70.0, 1.0)
    assert (k["val"].pitch_amp_deg, k["val"].nu_star) == (45.0, 0.115)


# --------------------------------------------------------------------------- the stage


def test_the_pilot_is_registered():
    """PREREGISTRATION.md is committed, so the flight-scale page's stage is "registered"."""
    assert PREREG.is_file()
    assert fb.PILOT_STAGE == "registered"
    assert fb.stage_problems() == []


def test_the_preregistration_links_the_page_and_states_the_assumptions():
    text = " ".join(_prereg().split())
    assert "(../../docs/mosquito-flight-scale.md" in text
    for phrase in (
        "measured on the coarse grid, over 4 beats, at ν\\* 0.115 only",
        "without a settling claim",
        "not mosquito kinematics",
        "`ns.fixed_dt` is not derived from f\\*",
        "f\\* is 1 for both kinematics",
    ):
        assert phrase in text, phrase
