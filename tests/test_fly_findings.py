"""Tests for ``examples/fly_data/findings.json`` (add-fly-data-inventory, group 11).

Spec requirement: "Findings cite inventory fields, registry entries or statements that exist".

The check lives in ``mosquito_cfd.fly.findings``: it reads only committed records (the findings,
the inventories, the registry and the statements). The scenario tests run it on synthetic
findings, a synthetic inventory and stand-in entries; the last test runs it on the committed files.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace

from mosquito_cfd.fly import inventory as inv
from mosquito_cfd.fly import registry as reg
from mosquito_cfd.fly.findings import (
    GATE_IDS,
    GATE_STATUSES,
    HELD_OPEN,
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


def _problems(finding):
    return finding_problems(finding, INVENTORIES, SOURCED, STATEMENTS)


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


def test_the_required_ids_are_the_spec_list():
    assert len(REQUIRED_IDS) == len(set(REQUIRED_IDS)) == 33
    assert set(GATE_IDS) <= set(REQUIRED_IDS)


def _gate_findings() -> list[dict]:
    return [
        {
            "id": name,
            "status": status,
            "note": HELD_OPEN if status != "confirmed" else "",
        }
        for name, status in GATE_STATUSES.items()
    ]


GATE_DESIGN = (
    "- **Stage 0 is a gate, with fallbacks.** "
    + " ".join(f"`{name}`" for name in GATE_STATUSES)
    + " held open, not failed.\n- **Next rule.**"
)


def test_a_gate_finding_off_its_accepted_status_is_caught():
    assert gate_problems(_gate_findings(), GATE_DESIGN) == []
    flipped = _gate_findings()
    flipped[0]["status"] = "refuted"
    assert gate_problems(flipped, GATE_DESIGN) == [
        "gate muijres_s1_force_sets_exist: status 'refuted', not 'confirmed'"
    ]
    silent = _gate_findings()
    silent[3]["note"] = "a loader settles it"
    assert gate_problems(silent, GATE_DESIGN) == [
        f"gate flybody_clips_map_to_muijres_sequences: the note does not say {HELD_OPEN!r}"
    ]
    unnamed = GATE_DESIGN.replace(
        "`paired_wing_body_free_flight`", "the pairing finding"
    )
    assert gate_problems(_gate_findings(), unnamed) == [
        "gate paired_wing_body_free_flight: the design's gate section does not name it"
    ]
    # A name outside the gate section does not count.
    outside = unnamed + " `paired_wing_body_free_flight`"
    assert len(gate_problems(_gate_findings(), outside)) == 1
    plain = GATE_DESIGN.replace("held open, not failed", "open")
    assert gate_problems(_gate_findings(), plain) == [
        "gate: the design's gate section does not say it is held open"
    ]
    # The section ends at a heading as well as at the next rule.
    after_heading = (
        unnamed.replace("\n- **Next rule.**", "\n### Next heading\n")
        + " `paired_wing_body_free_flight`"
    )
    assert len(gate_problems(_gate_findings(), after_heading)) == 1
    # The wording must be in the item that names the open finding, and may wrap.
    open_id = "flybody_clips_map_to_muijres_sequences"
    items = (
        "- **Stage 0 is a gate, with fallbacks.**\n"
        "  - First fallback: "
        + " ".join(f"`{n}`" for n in GATE_STATUSES if n != open_id)
        + " held open, not failed.\n"
        + f"  - Second fallback: `{open_id}` is open.\n"
        + "- **Next rule.**"
    )
    assert gate_problems(_gate_findings(), items) == [
        "gate: the design's gate section does not say it is held open"
    ]
    wrapped = items.replace(" held open, not failed.", ".").replace(
        "is open.", "is held open,\n    not failed."
    )
    assert gate_problems(_gate_findings(), wrapped) == []
    # Wording in a list item after the gate section does not count.
    outside = (
        "- **Stage 0 is a gate, with fallbacks.** "
        + " ".join(f"`{n}`" for n in GATE_STATUSES)
        + " is open.\n"
        + f"- **Next rule.** `{open_id}` held open, not failed.\n"
    )
    assert gate_problems(_gate_findings(), outside) == [
        "gate: the design's gate section does not say it is held open"
    ]


def test_the_gate_findings_have_the_accepted_statuses():
    data = json.loads((reg.REPO_DATA_DIR / "findings.json").read_text(encoding="utf-8"))
    assert gate_problems(data["findings"], DESIGN.read_text(encoding="utf-8")) == []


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
            data, INVENTORIES, SOURCED, STATEMENTS, required=()
        )
        assert len(problems) == 1 and problems[0].startswith("findings:"), data


def test_the_committed_findings_pass():
    data = json.loads((reg.REPO_DATA_DIR / "findings.json").read_text(encoding="utf-8"))
    problems = findings_problems(
        data, inv.load_inventories(), reg.SOURCED, reg.STATEMENTS
    )
    assert problems == []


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


def test_the_design_names_only_findings_that_exist():
    # A finding id the design names in backticks must be one of the required ids.
    text = DESIGN.read_text(encoding="utf-8")
    named = {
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
                "drosophila_body_inertia_source",
            )
        )
        and token not in reg.SOURCED
        and token not in reg.STATEMENTS
    }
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
