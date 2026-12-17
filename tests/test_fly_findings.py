"""Tests for ``examples/fly_data/findings.json`` (add-fly-data-inventory, group 11).

Spec requirement: "Findings cite inventory fields, registry entries or statements that exist".

The check lives in ``mosquito_cfd.fly.findings``: it reads only committed records (the findings,
the inventories, the registry and the statements). The scenario tests run it on synthetic
findings, a synthetic inventory and stand-in entries; the last test runs it on the committed files.
"""

from __future__ import annotations

import ast
import itertools
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mosquito_cfd.fly import findings as fnd
from mosquito_cfd.fly import inventory as inv
from mosquito_cfd.fly import registry as reg
from mosquito_cfd.fly.findings import (
    CLIP_FINDING,
    CONFIRMED_GATE_IDS,
    FAILED_PHRASE,
    GATE_CHECK,
    GATE_IDS,
    MATCHED_PHRASE,
    NOT_RUN_PHRASE,
    REQUIRED_IDS,
    finding_problems,
    findings_problems,
    gate_problems,
    id_problems,
)

# What task 4.1 moved to ``mosquito_cfd.fly.findings``; this module defines none of them.
MOVED = (
    "REQUIRED_IDS",
    "STATUSES",
    "EVIDENCE_KINDS",
    "GATE_STATUSES",
    "INVENTORY_KEYS",
    "FINDING_KEYS",
    "HELD_OPEN",
    "GATE_IDS",
    "CONFIRMED_GATE_IDS",
    "CLIP_FINDING",
    "GATE_CHECK",
    "MATCHED_PHRASE",
    "FAILED_PHRASE",
    "NOT_RUN_PHRASE",
    "PHRASES",
    "_token",
    "_inventory_problems",
    "finding_problems",
    "findings_problems",
    "gate_problems",
    "id_problems",
)

# ----------------------------------------------------------------------------------------------
# Synthetic input
# ----------------------------------------------------------------------------------------------

INVENTORIES = {
    "demo_source": {
        "files": [
            {
                "name": "demo.h5",
                "kind": "hdf5",
                "nodes": [
                    {"node": "group", "path": "/"},
                    {"node": "dataset", "path": "/t"},
                    {"node": "dataset", "path": "/time"},
                ],
            },
            {
                "name": "demo.zip",
                "kind": "zip",
                "members": [
                    {
                        "path": "inner.mat",
                        "kind": "mat5",
                        "nodes": [
                            {"node": "struct", "path": "/"},
                            {"node": "dataset", "path": "/x"},
                        ],
                    }
                ],
            },
        ]
    }
}
SOURCED = {
    "demo_rate": SimpleNamespace(value=1234.0),
    "demo_unprinted": SimpleNamespace(value=None),
}
STATEMENTS = {
    "demo_species": SimpleNamespace(reading="D. demo"),
    "demo_unread": SimpleNamespace(reading=reg.NOT_STATED),
}


RESULTS = {
    "demo_pass": {"id": "demo_pass", "result": "pass"},
    "demo_fail": {"id": "demo_fail", "result": "fail"},
    "demo_report": {"id": "demo_report", "result": "report"},
}


def _inventory_item(path="/t", file="demo.h5", **extra):
    return {
        "inventory": {"source_id": "demo_source", "file": file, "path": path, **extra}
    }


def _finding(**changes):
    finding = {
        "id": "demo_finding",
        "question": "Does the demo file hold a time base?",
        "answer": "Yes: `/t` holds it.",
        "status": "confirmed",
        "note": "",
        "evidence": [_inventory_item()],
    }
    finding.update(changes)
    return finding


def _problems(finding, results=RESULTS):
    return finding_problems(finding, INVENTORIES, SOURCED, STATEMENTS, results=results)


# ----------------------------------------------------------------------------------------------
# Scenarios
# ----------------------------------------------------------------------------------------------


def test_the_demo_finding_is_clean():
    assert _problems(_finding()) == []
    archive = _finding(
        answer="Yes: `/x`.",
        evidence=[_inventory_item("/x", "demo.zip", member="inner.mat")],
    )
    assert _problems(archive) == []


def test_the_findings_cover_exactly_the_required_questions():
    findings = [{"id": "first"}, {"id": "first"}, {"id": "stray"}]
    problems = id_problems(findings, ("first", "second"))
    assert sorted(problems) == sorted(
        [
            "finding second: missing",
            "finding first: repeated",
            "finding stray: not in the required list",
        ]
    )
    assert id_problems([{"id": "first"}, {"id": "second"}], ("first", "second")) == []


NEW_IDS = (
    "flybody_2025_file_units",
    "muijres_s1_file_units",
    "melis_robot_gravity_subtraction",
    "whitehead_2022_file_units",
    "van_veen_2019_wing_motion",
    "van_veen_2019_file_units",
)


def test_the_required_ids_are_the_spec_list():
    assert len(REQUIRED_IDS) == len(set(REQUIRED_IDS)) == 39
    assert set(NEW_IDS) <= set(REQUIRED_IDS)
    assert set(GATE_IDS) <= set(REQUIRED_IDS)
    assert set(GATE_IDS) == {*CONFIRMED_GATE_IDS, CLIP_FINDING}
    assert set(GATE_IDS) == {
        "muijres_s1_force_sets_exist",
        "muijres_s1_force_scaling",
        "paired_wing_body_free_flight",
        "flybody_clips_map_to_muijres_sequences",
        "melis_robot_scaling_disagreement",
    }
    assert CLIP_FINDING == "flybody_clips_map_to_muijres_sequences"
    assert GATE_CHECK == "flybody_evasion_match"
    assert (MATCHED_PHRASE, FAILED_PHRASE, NOT_RUN_PHRASE) == (
        "the saccade clips have no wing data in hand",
        "the design's fallback is taken",
        "held open, not failed",
    )


PHRASE_OF = {
    "matched": MATCHED_PHRASE,
    "failed": FAILED_PHRASE,
    "not yet run": NOT_RUN_PHRASE,
}
RECORD_OF = {
    "matched": {GATE_CHECK: {"id": GATE_CHECK, "result": "pass"}},
    "failed": {GATE_CHECK: {"id": GATE_CHECK, "result": "fail"}},
    "not yet run": {},
}
VALID = {
    ("matched", "confirmed", "matched", True),
    ("failed", "unresolved", "failed", True),
    ("not yet run", "unresolved", "not yet run", False),
}


def _gate_findings(status="unresolved", phrase=NOT_RUN_PHRASE, cites=False):
    findings = [
        {"id": name, "status": "confirmed", "note": "", "evidence": []}
        for name in CONFIRMED_GATE_IDS
    ]
    evidence = [{"check": GATE_CHECK}] if cites else []
    findings.append(
        {
            "id": CLIP_FINDING,
            "status": status,
            "note": f"This gate finding: {phrase} (user, 2026-12-14).",
            "evidence": evidence,
        }
    )
    return findings


def _design(phrase=NOT_RUN_PHRASE, extra=""):
    return (
        "- **Stage 0 is a gate, with fallbacks.**\n"
        "  - First: "
        + " ".join(f"`{n}`" for n in CONFIRMED_GATE_IDS)
        + " are confirmed.\n"
        + f"  - Second: `{CLIP_FINDING}` is {phrase}{extra}.\n"
        + "- **Next rule.**"
    )


@pytest.mark.parametrize(
    ("state", "status", "phrase", "cites"),
    list(
        itertools.product(
            PHRASE_OF, ("confirmed", "unresolved"), PHRASE_OF, (True, False)
        )
    ),
)
def test_the_clip_mapping_gate_follows_the_gate_check(state, status, phrase, cites):
    findings = _gate_findings(status, PHRASE_OF[phrase], cites)
    problems = gate_problems(findings, _design(PHRASE_OF[phrase]), RECORD_OF[state])
    if (state, status, phrase, cites) in VALID:
        assert problems == []
    else:
        assert problems, (state, status, phrase, cites)
        assert all(p.startswith(f"gate {CLIP_FINDING}: ") for p in problems), problems


@pytest.mark.parametrize("state", list(PHRASE_OF))
@pytest.mark.parametrize("design_phrase", list(PHRASE_OF))
def test_the_design_item_holds_the_states_phrase(state, design_phrase):
    status = "confirmed" if state == "matched" else "unresolved"
    findings = _gate_findings(status, PHRASE_OF[state], state != "not yet run")
    problems = gate_problems(
        findings, _design(PHRASE_OF[design_phrase]), RECORD_OF[state]
    )
    if design_phrase == state:
        assert problems == []
    else:
        assert problems == [
            f"gate {CLIP_FINDING}: the design's list item naming it does not hold "
            f"{PHRASE_OF[state]!r}",
            f"gate {CLIP_FINDING}: the design's list item naming it also holds "
            f"{PHRASE_OF[design_phrase]!r}",
        ]


@pytest.mark.parametrize(
    ("state", "second"),
    [(a, b) for a in PHRASE_OF for b in PHRASE_OF if a != b],
)
def test_a_second_phrase_in_the_note_or_the_design_item_is_caught(state, second):
    status = "confirmed" if state == "matched" else "unresolved"
    cites = state != "not yet run"
    findings = _gate_findings(
        status, PHRASE_OF[state] + "; " + PHRASE_OF[second], cites
    )
    problems = gate_problems(findings, _design(PHRASE_OF[state]), RECORD_OF[state])
    assert problems == [
        f"gate {CLIP_FINDING}: the note also holds {PHRASE_OF[second]!r}"
    ]
    findings = _gate_findings(status, PHRASE_OF[state], cites)
    design = _design(PHRASE_OF[state], extra="; " + PHRASE_OF[second])
    problems = gate_problems(findings, design, RECORD_OF[state])
    assert problems == [
        f"gate {CLIP_FINDING}: the design's list item naming it also holds "
        f"{PHRASE_OF[second]!r}"
    ]


@pytest.mark.parametrize("state", list(PHRASE_OF))
def test_a_note_holding_no_phrase_is_caught(state):
    status = "confirmed" if state == "matched" else "unresolved"
    findings = _gate_findings(status, "the match is pending", state != "not yet run")
    problems = gate_problems(findings, _design(PHRASE_OF[state]), RECORD_OF[state])
    assert problems == [
        f"gate {CLIP_FINDING}: the note does not hold {PHRASE_OF[state]!r}"
    ]


def test_phrases_are_matched_across_line_breaks():
    findings = _gate_findings(phrase="held open,\n   not failed")
    design = _design("held\n    open, not failed")
    assert gate_problems(findings, design, {}) == []


@pytest.mark.parametrize(
    "record",
    [
        pytest.param({"id": GATE_CHECK, "result": "report"}, id="report"),
        pytest.param({"id": GATE_CHECK}, id="no-result"),
        pytest.param({"id": GATE_CHECK, "result": "PASS"}, id="other-case"),
    ],
)
def test_a_gate_record_neither_pass_nor_fail_is_refused(record):
    with pytest.raises(ValueError, match="not pass or fail"):
        fnd.gate_state({GATE_CHECK: record})
    findings = _gate_findings("unresolved", FAILED_PHRASE, True)
    problems = gate_problems(findings, _design(FAILED_PHRASE), {GATE_CHECK: record})
    assert len(problems) == 1 and "not pass or fail" in problems[0], problems


@pytest.mark.parametrize(
    ("document", "reason"),
    [
        pytest.param(
            {"schema": 1, "checks": [{"id": "a"}, {"id": "a"}]}, "twice", id="duplicate"
        ),
        pytest.param(
            {"schema": 1, "checks": [{"id": ["a"]}]}, "text ids", id="id-list"
        ),
        pytest.param({"schema": 1, "checks": ["a"]}, "text ids", id="not-a-record"),
        pytest.param({"schema": 1, "checks": {}}, "text ids", id="checks-mapping"),
        pytest.param([], "text ids", id="not-a-document"),
    ],
)
def test_malformed_check_results_are_refused_when_loaded(tmp_path, document, reason):
    path = tmp_path / "checks.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        fnd.load_check_results(path)


def test_check_results_load_by_id(tmp_path):
    path = tmp_path / "checks.json"
    records = [{"id": "a", "result": "pass"}, {"id": "b", "result": "fail"}]
    path.write_text(json.dumps({"schema": 1, "checks": records}), encoding="utf-8")
    assert fnd.load_check_results(path) == {"a": records[0], "b": records[1]}


def test_the_other_gate_findings_must_be_confirmed():
    findings = _gate_findings()
    findings[0]["status"] = "refuted"
    assert gate_problems(findings, _design(), {}) == [
        f"gate {CONFIRMED_GATE_IDS[0]}: status 'refuted', not 'confirmed'"
    ]
    missing = _gate_findings()[1:]
    assert gate_problems(missing, _design(), {}) == [
        f"gate {CONFIRMED_GATE_IDS[0]}: status None, not 'confirmed'"
    ]


def test_a_failing_gate_check_the_finding_does_not_cite_is_caught():
    findings = _gate_findings("unresolved", FAILED_PHRASE, cites=False)
    assert gate_problems(findings, _design(FAILED_PHRASE), RECORD_OF["failed"]) == [
        f"gate {CLIP_FINDING}: the gate check {GATE_CHECK!r} has a record, which the "
        "finding does not cite"
    ]


def test_a_passing_gate_check_with_the_finding_unresolved_is_caught():
    findings = _gate_findings("unresolved", MATCHED_PHRASE, cites=True)
    assert gate_problems(findings, _design(MATCHED_PHRASE), RECORD_OF["matched"]) == [
        f"gate {CLIP_FINDING}: status 'unresolved', but the gate check is matched, so it "
        "must be 'confirmed'"
    ]


def test_the_design_must_name_every_gate_finding_in_its_gate_section():
    findings = _gate_findings()
    unnamed = _design().replace(f"`{CONFIRMED_GATE_IDS[2]}`", "the pairing finding")
    assert gate_problems(findings, unnamed, {}) == [
        f"gate {CONFIRMED_GATE_IDS[2]}: the design's gate section does not name it"
    ]
    # A name outside the gate section does not count, and the section ends at a heading too.
    outside = unnamed + f" `{CONFIRMED_GATE_IDS[2]}`"
    assert len(gate_problems(findings, outside, {})) == 1
    heading = unnamed.replace("\n- **Next rule.**", "\n### Next\n") + (
        f" `{CONFIRMED_GATE_IDS[2]}`"
    )
    assert len(gate_problems(findings, heading, {})) == 1


def test_a_design_without_an_item_naming_the_clip_finding_is_caught():
    findings = _gate_findings()
    design = _design().replace(f"`{CLIP_FINDING}`", "the clip finding")
    problems = gate_problems(findings, design, {})
    assert (
        f"gate {CLIP_FINDING}: the design's gate section does not name it" in problems
    )
    assert (
        f"gate {CLIP_FINDING}: the design's list item naming it does not hold "
        f"{NOT_RUN_PHRASE!r}"
    ) in problems


def test_the_gate_findings_have_the_accepted_statuses():
    data = json.loads((reg.REPO_DATA_DIR / "findings.json").read_text(encoding="utf-8"))
    design = DESIGN.read_text(encoding="utf-8")
    assert gate_problems(data["findings"], design, fnd.load_check_results()) == []


# Check evidence


def test_check_evidence_must_name_a_record():
    for status in ("confirmed", "refuted", "unresolved"):
        finding = _finding(
            status=status,
            note="a check settles it",
            answer="`demo_missing`",
            evidence=[{"check": "demo_missing"}],
        )
        problems = _problems(finding)
        assert problems == [
            "finding demo_finding evidence 0: no committed check record 'demo_missing'"
        ], status


def test_a_failed_check_cannot_decide_a_finding():
    for status in ("confirmed", "refuted"):
        finding = _finding(
            status=status, answer="`demo_fail`", evidence=[{"check": "demo_fail"}]
        )
        assert _problems(finding) == [
            "finding demo_finding evidence 0: demo_fail failed, so it cannot decide a "
            "finding"
        ], status


def test_an_unresolved_finding_may_cite_a_failed_check():
    failed = _finding(
        status="unresolved",
        note="the authors could settle it",
        answer="`demo_fail` failed.",
        evidence=[{"check": "demo_fail"}],
    )
    assert _problems(failed) == []


@pytest.mark.parametrize("status", ["confirmed", "refuted"])
@pytest.mark.parametrize("check", ["demo_pass", "demo_report"])
def test_passing_and_report_checks_may_decide_a_finding(status, check):
    finding = _finding(status=status, answer=f"`{check}`", evidence=[{"check": check}])
    assert _problems(finding) == []


def test_a_check_id_not_in_backticks_is_caught():
    bare = _finding(answer="As demo_pass shows.", evidence=[{"check": "demo_pass"}])
    assert _problems(bare) == [
        "finding demo_finding evidence 0: the answer does not name `demo_pass` in backticks"
    ]


def test_the_findings_check_imports_without_the_data_libraries():
    code = (
        "import sys, mosquito_cfd.fly.findings\n"
        "print(sorted(m for m in ('h5py', 'scipy') if m in sys.modules))\n"
    )
    run = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == "[]"


def test_status_and_text_are_required():
    cases = {
        "status": _finding(status="maybe"),
        "empty question": _finding(question=" "),
        "empty answer": _finding(
            answer="", status="unresolved", note="a loader", evidence=[]
        ),
        "needs evidence": _finding(evidence=[]),
        "needs a note": _finding(status="unresolved", evidence=[]),
        "unknown keys ['evidense']": _finding(evidense=[]),
        "the note is not text": {k: v for k, v in _finding().items() if k != "note"},
    }
    for expected, finding in cases.items():
        problems = _problems(finding)
        assert len(problems) == 1, (expected, problems)
        assert (
            problems[0].startswith("finding demo_finding: ") and expected in problems[0]
        ), (
            expected,
            problems,
        )
    # A refuted finding needs evidence too, and an unresolved one with a note needs none.
    assert "needs evidence" in " ".join(
        _problems(_finding(status="refuted", evidence=[]))
    )
    assert _problems(_finding(status="unresolved", evidence=[], note="a loader")) == []


def test_evidence_points_at_something_that_exists():
    cases = {
        "has no field": [_inventory_item("/missing")],
        "root": [_inventory_item("/")],
        "needs a member": [_inventory_item("/x", "demo.zip")],
        "takes no member": [_inventory_item("/t", member="inner.mat")],
        "no committed inventory": [
            {"inventory": {"source_id": "other", "file": "demo.h5", "path": "/t"}}
        ],
        "has no file": [_inventory_item("/t", "other.h5")],
        "no registry entry": [{"registry": "demo_unknown"}],
        "has no value": [{"registry": "demo_unprinted"}],
        "no statement entry": [{"statement": "demo_unknown"}],
        "exactly one": [{"registry": "demo_rate", "statement": "demo_species"}],
        "needs exactly one": [{"check": "demo_pass", "registry": "demo_rate"}],
        "exactly one of": [{}],
        "unknown key": [{"table": "demo_rate"}],
        "inventory evidence has unknown keys": [_inventory_item("/t", column="a")],
        "inventory evidence lacks ['path']": [
            {"inventory": {"source_id": "demo_source", "file": "demo.h5"}}
        ],
        "inventory evidence is not an object": [{"inventory": "demo.h5"}],
    }
    for expected, evidence in cases.items():
        names = " ".join(f"`{n}`" for n in ("/missing", "/", "/x", "demo_unprinted"))
        problems = _problems(
            _finding(answer=f"See {names} and `/t`.", evidence=evidence)
        )
        assert len(problems) == 1, (expected, problems)
        assert problems[0].startswith("finding demo_finding evidence 0: ") and (
            expected in problems[0]
        ), (expected, problems)
    # Neither a statement read as not stated nor an entry without a value can decide a
    # finding, whichever way it was decided.
    for status in ("confirmed", "refuted"):
        unread = _finding(
            status=status,
            answer="`demo_unread`",
            evidence=[{"statement": "demo_unread"}],
        )
        problems = _problems(unread)
        assert len(problems) == 1, (status, problems)
        assert problems[0].startswith("finding demo_finding evidence 0: ")
        assert "reads not stated" in problems[0], status
        unprinted = _finding(
            status=status,
            answer="`demo_unprinted`",
            evidence=[{"registry": "demo_unprinted"}],
        )
        problems = _problems(unprinted)
        assert len(problems) == 1, (status, problems)
        assert problems[0].startswith("finding demo_finding evidence 0: ")
        assert "has no value" in problems[0], status
    # Both are allowed as evidence on an unresolved finding.
    unresolved = _finding(
        status="unresolved",
        note="a loader settles it",
        answer="`demo_unread` and `demo_unprinted`",
        evidence=[{"statement": "demo_unread"}, {"registry": "demo_unprinted"}],
    )
    assert _problems(unresolved) == []


def test_answers_name_their_evidence_in_backticks():
    short = _finding(answer="Only `/time` is named.", evidence=[_inventory_item("/t")])
    bare = _finding(
        answer="The rate demo_rate says so.", evidence=[{"registry": "demo_rate"}]
    )
    named = _finding(
        answer="As `demo_species` reads.", evidence=[{"statement": "demo_species"}]
    )
    assert "`/t`" in " ".join(_problems(short))
    assert "`demo_rate`" in " ".join(_problems(bare))
    assert _problems(named) == []


def test_the_file_shape_is_checked():
    for data in (
        [],
        {"findings": []},
        {"schema": 2, "findings": []},
        {"schema": True, "findings": []},
        {"schema": 1, "findings": {}},
    ):
        problems = findings_problems(
            data, INVENTORIES, SOURCED, STATEMENTS, results=RESULTS, required=()
        )
        assert len(problems) == 1 and problems[0].startswith("findings:"), data


def test_the_committed_findings_pass():
    data = json.loads((reg.REPO_DATA_DIR / "findings.json").read_text(encoding="utf-8"))
    problems = findings_problems(
        data,
        inv.load_inventories(),
        reg.SOURCED,
        reg.STATEMENTS,
        results=fnd.load_check_results(),
    )
    assert problems == []


def test_the_committed_check_results_are_read_by_id(tmp_path):
    path = tmp_path / "checks.json"
    path.write_text(
        json.dumps({"checks": [RESULTS["demo_pass"]], "schema": 1}), encoding="utf-8"
    )
    assert fnd.load_check_results(path) == {"demo_pass": RESULTS["demo_pass"]}
    committed = json.loads(
        (reg.REPO_DATA_DIR / "checks.json").read_text(encoding="utf-8")
    )
    assert fnd.load_check_results() == {r["id"]: r for r in committed["checks"]}


# ----------------------------------------------------------------------------------------------
# The design is corrected from stage 0
# ----------------------------------------------------------------------------------------------

DESIGN = (
    reg.REPO_DATA_DIR.parents[1]
    / "docs"
    / "superpowers"
    / "specs"
    / "2026-12-08-fly-surrogate-in-the-loop-design.md"
)


def test_the_design_is_corrected():
    text = DESIGN.read_text(encoding="utf-8")
    assert "not yet verified" not in text.lower()
    headings = [
        line.lstrip("#").strip() for line in text.splitlines() if line.startswith("#")
    ]
    assert "Corrections from stage 0" in headings


# The check ids of the fly-data-loaders spec, which the design may name beside finding ids.
SPEC_CHECK_IDS = frozenset(
    {
        "s1_settings_vs_print",
        "s1_robot_steady_force_weight",
        "s1_robot_kinematics_table_s1",
        "s1_robot_frequency",
        "s1_fly_wing_angles",
        "s1_body_pitch",
        "s1_robot_constant_offset",
        "s1_robot_torque_slopes",
        "s1_robot_reynolds_reproduction",
        "s1_robot_operating_point",
        "flybody_clip_counts",
        "flybody_reflection_pairs",
        "flybody_timestep",
        "flybody_wing_pattern_from_fmech",
        "flybody_evasion_match",
        "melis_ft_out_is_trace_minus_gravity",
        "melis_wingkin_derivatives",
        "melis_baseline_repeats",
        "melis_time_base",
        "melis_camber_column",
        "van_veen_planform_moments",
        "van_veen_span",
        "van_veen_force_coefficient",
        "s1_wing_outline_comparison",
        "whitehead_frame_rate",
        "whitehead_angle_columns",
        "whitehead_grand_means",
        "whitehead_body_mass_formula",
    }
)


def _named_findings(text: str) -> set[str]:
    return {
        token
        for token in text.split("`")[1::2]
        if token.startswith(
            (
                "flybody_clip",
                "flybody_wingbeat_pattern",
                "muijres_s1_",
                "muijres_robot_",
                "melis_robot_",
                "paired_",
                "van_veen_2019_a",
                "van_veen_2019_f",
                "van_veen_2019_w",
                "flybody_2025_file",
                "whitehead_2022_file",
                "drosophila_body_inertia_source",
            )
        )
        and token not in reg.SOURCED
        and token not in reg.STATEMENTS
        and token not in SPEC_CHECK_IDS
    }


def test_the_design_name_scan_reads_new_ids_and_skips_check_ids():
    text = (
        "`flybody_2025_file_units` `whitehead_2022_file_units` `van_veen_2019_wing_motion` "
        "`flybody_clip_counts` `flybody_evasion_match` `flybody_clip_scale`"
    )
    assert _named_findings(text) == {
        "flybody_2025_file_units",
        "whitehead_2022_file_units",
        "van_veen_2019_wing_motion",
        "flybody_clip_scale",
    }


def test_the_design_names_only_findings_that_exist():
    # A finding id the design names in backticks must be one of the required ids.
    named = _named_findings(DESIGN.read_text(encoding="utf-8"))
    assert named <= set(REQUIRED_IDS), sorted(named - set(REQUIRED_IDS))


def test_this_module_defines_none_of_the_moved_check():
    tree = ast.parse(Path(__file__).read_bytes())
    defined = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            defined.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            defined |= {target.id for target in targets if isinstance(target, ast.Name)}
    assert defined.isdisjoint(MOVED), sorted(defined & set(MOVED))
