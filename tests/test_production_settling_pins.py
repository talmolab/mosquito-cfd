"""Tests for the production-box settling study's pin closure and pins (PR 1c).

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirement "Study records and pins", scenario "Pin closure and
frozen files". Repository files are never edited: changed files are temporary copies, and
source text reaches the hashes through an injected provider.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks import production_settling_report as rep

REPO = Path(__file__).resolve().parents[1]

# ------------------------------------------------------------------ closure (task 5.3)


def test_the_pins_close_over_the_gated_module():
    """Scenario: Pin closure and frozen files -- the closure check reports no problem."""
    assert rep.closure_problems() == []


def test_the_pin_tuples_are_sorted_unique_and_resolve():
    for pins in (ps.PINNED_FUNCTIONS, ps.PINNED_CLASSES, ps.PINNED_CONSTANTS):
        assert list(pins) == sorted(set(pins))
        assert all(not key.startswith(f"{rep.GATED_MODULE}:") for key in pins)
    hashes = rep.dependency_hashes()
    assert set(hashes) == {
        *ps.PINNED_FUNCTIONS,
        *ps.PINNED_CLASSES,
        *ps.PINNED_CONSTANTS,
    }


def test_the_gated_files_are_the_preregistration_and_the_module():
    assert ps.GATED_FILES == (
        "examples/production_settling/PREREGISTRATION.md",
        "src/mosquito_cfd/benchmarks/production_settling.py",
    )


def test_the_coefficient_builder_is_pinned():
    """The loader's coefficient builder decides every number the outcome sees."""
    assert "mosquito_cfd.benchmarks.boundary_pilot:coefficient_frame" in (
        ps.PINNED_FUNCTIONS
    )


REMOVALS = [
    # used directly by the gated module
    ("function", "mosquito_cfd.force_surrogate.settling:evaluate_run"),
    # used only through another pinned definition (coefficient_frame's normalisation)
    ("function", "mosquito_cfd.force_surrogate.normalization:force_on_wing"),
    ("class", "mosquito_cfd.force_surrogate.settling:RunVerdict"),
    ("constant", "mosquito_cfd.benchmarks.boundary_pilot:K_MIN"),
]


@pytest.mark.parametrize(("kind", "key"), REMOVALS)
def test_removing_a_pin_fails_the_closure_check(kind, key):
    """Scenario: Pin closure and frozen files -- each removal is found, naming the pin."""
    pins = {
        "function": list(ps.PINNED_FUNCTIONS),
        "class": list(ps.PINNED_CLASSES),
        "constant": list(ps.PINNED_CONSTANTS),
    }
    pins[kind].remove(key)
    problems = rep.closure_problems(
        functions=pins["function"], classes=pins["class"], constants=pins["constant"]
    )
    assert problems
    assert all(p.startswith(f"{kind} {key} is used by ") for p in problems)


def test_a_definition_used_only_through_a_pinned_one_is_not_used_directly():
    """The second removal tests the walk through pinned definitions, not the module."""
    import ast

    direct = rep.references(
        rep.GATED_MODULE, ast.parse(rep.module_source(rep.GATED_MODULE))
    )
    assert (
        "function",
        "mosquito_cfd.force_surrogate.normalization:force_on_wing",
    ) not in (direct)


def test_a_changed_field_of_a_pinned_dataclass_constant_changes_its_hash(monkeypatch):
    """``BOXES`` and ``DEFAULT_THRESHOLDS`` hold dataclasses; each field is hashed."""
    import dataclasses

    from mosquito_cfd.benchmarks import boundary_pilot as bp

    key = "mosquito_cfd.benchmarks.boundary_pilot:BOXES"
    before = rep.constant_hash(key)
    name, box = next(iter(bp.BOXES.items()))
    changed = dataclasses.replace(box, n_cell=tuple(n + 1 for n in box.n_cell))
    monkeypatch.setattr(bp, "BOXES", {**bp.BOXES, name: changed})
    assert rep.constant_hash(key) != before
    thresholds = "mosquito_cfd.benchmarks.boundary_pilot:DEFAULT_THRESHOLDS"
    before = rep.constant_hash(thresholds)
    first = dataclasses.fields(bp.DEFAULT_THRESHOLDS)[0].name
    monkeypatch.setattr(
        bp,
        "DEFAULT_THRESHOLDS",
        dataclasses.replace(
            bp.DEFAULT_THRESHOLDS, **{first: getattr(bp.DEFAULT_THRESHOLDS, first) * 2}
        ),
    )
    assert rep.constant_hash(thresholds) != before


# ------------------------------------------------------------------ pins (task 5.4)

ACTIVE = ps.change_active(REPO)
SKIP_ARCHIVED = pytest.mark.skipif(
    not ACTIVE,
    reason=(
        f"openspec/changes/{ps.CHANGE_NAME}/ is gone (archived): pins.json is compared "
        "with the tree only while the change is active"
    ),
)
PREREG = f"{ps.STUDY_DIR}/PREREGISTRATION.md"
DIST = "mosquito_cfd.force_surrogate.settling:_dist"
SETTLING = "src/mosquito_cfd/force_surrogate/settling.py"
MINOR = f"{sys.version_info.major}.{sys.version_info.minor}"


@SKIP_ARCHIVED
def test_pins_json_matches_the_tree():
    """Scenario: Pin closure and frozen files -- the pins test reports no problem."""
    assert rep.pins_problems(REPO) == []


@SKIP_ARCHIVED
def test_pins_json_and_deviations_json_are_committed_in_their_layout():
    pins = json.loads((REPO / ps.STUDY_DIR / rep.PINS).read_text(encoding="utf-8"))
    assert set(pins) == {"gated_sha256", "dependency_sha256", "python_minor"}
    assert set(pins["gated_sha256"]) == set(ps.GATED_FILES)
    text = (REPO / ps.STUDY_DIR / rep.DEVIATIONS).read_text(encoding="utf-8")
    ps.parse_deviations(text, rep.DEVIATIONS)
    for name in (rep.PINS, rep.DEVIATIONS):
        assert b"\r" not in (REPO / ps.STUDY_DIR / name).read_bytes()


def _code_pins():
    return {**rep.current_pins(REPO), "python_minor": MINOR}


def _entry(path, old, new, reason="a fix", pr=280):
    return {
        "path": path,
        "old_sha256": old,
        "new_sha256": new,
        "reason": reason,
        "pr": pr,
    }


def _deviations(*entries):
    return ps.format_deviations(sorted(entries, key=lambda e: e["path"]))


def _problems(pins, current, deviations_text="[]\n", python_minor=MINOR):
    return rep.pins_problems(
        REPO,
        pins=pins,
        current=current,
        deviations_text=deviations_text,
        python_minor=python_minor,
    )


@pytest.fixture(scope="module")
def code_pins():
    return _code_pins()


def _moved(pins, field, item, value):
    out = {k: dict(v) if isinstance(v, dict) else v for k, v in pins.items()}
    out[field][item] = value
    return out


def test_pins_equal_to_the_tree_pass(code_pins):
    assert _problems(code_pins, code_pins) == []


def test_another_python_minor_fails_naming_the_minor(code_pins):
    """``dependency_hashes`` hashes ``ast.dump``, which can change between minors."""
    pins = dict(code_pins, python_minor="3.99")
    problems = _problems(pins, code_pins)
    assert len(problems) == 1
    assert "3.99" in problems[0] and MINOR in problems[0]


def test_a_changed_pin_fails_naming_both_remedies(code_pins):
    current = _moved(code_pins, "dependency_sha256", DIST, "f" * 64)
    (problem,) = _problems(code_pins, current)
    assert DIST in problem
    assert "pins --write" in problem and "deviations.json" in problem


def test_the_deviation_chain_is_anchored_linked_and_ends_at_the_tree(code_pins):
    """Scenario: Record refusals -- the chain's anchor, links and end, here for the pins."""
    anchor = code_pins["dependency_sha256"][DIST]
    current = _moved(code_pins, "dependency_sha256", DIST, "c" * 64)
    good = _deviations(_entry(DIST, anchor, "b" * 64), _entry(DIST, "b" * 64, "c" * 64))
    assert _problems(code_pins, current, good) == []
    # a first entry whose old sha256 is not the anchor (the next entry starts at it)
    unanchored = _deviations(
        _entry(DIST, "a" * 64, anchor), _entry(DIST, anchor, "c" * 64)
    )
    assert _problems(code_pins, current, unanchored)
    # a second entry whose old sha256 is not the first entry's new one
    unlinked = _deviations(
        _entry(DIST, anchor, "b" * 64), _entry(DIST, "d" * 64, "c" * 64)
    )
    assert _problems(code_pins, current, unlinked)
    # a chain that does not end exactly at the tree's value
    short = _deviations(_entry(DIST, anchor, "b" * 64))
    assert _problems(code_pins, current, short)
    wrong_new = _deviations(_entry(DIST, anchor, "e" * 64))
    assert _problems(code_pins, current, wrong_new)


@pytest.mark.parametrize(
    ("fields", "named"),
    [
        ({"reason": ""}, "reason"),
        ({"pr": None}, "pr None"),
        ({"old_sha256": "x"}, "old_sha256 'x'"),
        ({"old_sha256": ...}, "old_sha256 missing"),
    ],
    ids=["no-reason", "no-pr", "bad-old", "no-old-field"],
)
def test_an_incomplete_entry_is_refused(code_pins, fields, named):
    anchor = code_pins["dependency_sha256"][DIST]
    current = _moved(code_pins, "dependency_sha256", DIST, "c" * 64)
    entry = {**_entry(DIST, anchor, "c" * 64), **fields}
    entry = {k: v for k, v in entry.items() if v is not ...}
    problems = _problems(code_pins, current, "[\n" + json.dumps(entry) + "\n]\n")
    assert problems == [problems[0]]
    assert problems[0].startswith("deviations.json: entry 0: ") and named in problems[0]


def test_a_deviation_file_in_another_layout_is_refused(code_pins):
    anchor = code_pins["gated_sha256"][PREREG]
    current = _moved(code_pins, "gated_sha256", PREREG, "c" * 64)
    entry = _entry(PREREG, anchor, "c" * 64)
    assert _problems(code_pins, current, _deviations(entry)) == []
    one_line = "[" + json.dumps(entry) + "]\n"
    assert any(
        "one entry per line" in p for p in _problems(code_pins, current, one_line)
    )
    other = _entry(DIST, "0" * 64, "1" * 64)
    # "mosquito_cfd..." after "examples/...": out of path order
    unsorted = "[\n" + json.dumps(other) + ",\n" + json.dumps(entry) + "\n]\n"
    assert any("sorted" in p for p in _problems(code_pins, current, unsorted))


def test_an_entry_for_an_unpinned_path_is_refused(code_pins):
    text = _deviations(_entry("README.md", "0" * 64, "1" * 64))
    problems = _problems(code_pins, code_pins, text)
    assert any("README.md" in p and "not pinned" in p for p in problems)


WORKFLOW_FILE = rep.workflow_path(next(r for r in ps.RUN_TABLE if r.run == "R3_s55"))


def test_a_workflow_file_chain_must_end_at_the_committed_file(code_pins):
    """The cluster run's workflow file is not pinned, but ``deviations.json`` may hold a chain
    for it (the "workflow" refusal reads it); the chain must be linked and end exactly at the
    committed file."""
    committed = hashlib.sha256((REPO / WORKFLOW_FILE).read_bytes()).hexdigest()
    a, b = "a" * 64, "b" * 64
    good = _deviations(_entry(WORKFLOW_FILE, a, b), _entry(WORKFLOW_FILE, b, committed))
    assert _problems(code_pins, code_pins, good) == []
    for bad in (
        _deviations(_entry(WORKFLOW_FILE, a, b)),
        _deviations(
            _entry(WORKFLOW_FILE, a, b), _entry(WORKFLOW_FILE, "c" * 64, committed)
        ),
        _deviations(_entry(WORKFLOW_FILE, None, committed)),
        _deviations(
            _entry(WORKFLOW_FILE, a, None), _entry(WORKFLOW_FILE, None, committed)
        ),
    ):
        problems = _problems(code_pins, code_pins, bad)
        assert any(WORKFLOW_FILE in p for p in problems), (bad, problems)
    other = "examples/production_settling/cluster/R_s35.yaml"
    problems = _problems(code_pins, code_pins, _deviations(_entry(other, a, committed)))
    assert any(other in p and "not pinned" in p for p in problems)


# ------------------------------------------------------------------ frozen files, on a copy

COPIED = (
    "examples/production_settling",
    "src",
)


@pytest.fixture
def tree(tmp_path):
    """A copy of what the pins and protected-files checks read, with fresh pins."""
    for rel in COPIED:
        shutil.copytree(
            REPO / rel, tmp_path / rel, ignore=shutil.ignore_patterns("__pycache__")
        )
    for rel in ps.protected_paths(ps.RUN_TABLE):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copyfile(REPO / rel, target)
    rep.write_pins(tmp_path, source=rep.tree_source(tmp_path))
    (tmp_path / ps.STUDY_DIR / rep.DEVIATIONS).write_text("[]\n", encoding="utf-8")
    return tmp_path


def _frozen(tree):
    return rep.frozen_problems(tree, source=rep.tree_source(tree))


def _sha_of(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_a_fresh_copy_has_no_frozen_problem(tree):
    assert _frozen(tree) == []


def test_a_one_byte_change_to_the_preregistration_fails(tree):
    """Scenario: Pin closure and frozen files -- the message names both remedies."""
    path = tree / PREREG
    path.write_bytes(path.read_bytes() + b" ")
    problems = _frozen(tree)
    assert any(
        PREREG in p and "pins --write" in p and "deviations.json" in p for p in problems
    )


def _set_deviations(tree, name, *entries):
    (tree / ps.STUDY_DIR / name).write_text(_deviations(*entries), encoding="utf-8")


def _change_dist(tree):
    """A change to a pinned definition in a protected file."""
    path = tree / SETTLING
    old_file = _sha_of(path)
    old_pin = rep.dependency_hashes(source=rep.tree_source(tree))[DIST]
    text = path.read_text(encoding="utf-8")
    assert text.count("def _dist(") == 1
    path.write_bytes(text.replace("def _dist(", "@(lambda f: f)\ndef _dist(").encode())
    new_pin = rep.dependency_hashes(source=rep.tree_source(tree))[DIST]
    assert new_pin != old_pin
    return (old_file, _sha_of(path)), (old_pin, new_pin)


def test_a_changed_pinned_definition_needs_both_deviation_files(tree):
    """Scenario: Record refusals -- the both-files rule."""
    (old_file, new_file), (old_pin, new_pin) = _change_dist(tree)
    protected_entry = _entry(SETTLING, old_file, new_file)
    pinned_entry = _entry(DIST, old_pin, new_pin)
    # only protected_deviations.json: fails naming deviations.json
    _set_deviations(tree, ps.PROTECTED_DEVIATIONS, protected_entry)
    problems = _frozen(tree)
    assert problems and all(DIST in p for p in problems)
    assert all(
        rep.DEVIATIONS in p and ps.PROTECTED_DEVIATIONS not in p for p in problems
    )
    # only deviations.json: fails naming protected_deviations.json
    _set_deviations(tree, ps.PROTECTED_DEVIATIONS)
    _set_deviations(tree, rep.DEVIATIONS, pinned_entry)
    problems = _frozen(tree)
    assert problems and all(ps.PROTECTED_DEVIATIONS in p for p in problems)
    # both: accepted
    _set_deviations(tree, ps.PROTECTED_DEVIATIONS, protected_entry)
    assert _frozen(tree) == []


def test_a_comment_only_change_needs_only_the_protected_entry(tree):
    path = tree / SETTLING
    old_file = _sha_of(path)
    path.write_bytes(path.read_bytes() + b"# a comment\n")
    assert _frozen(tree)
    _set_deviations(
        tree, ps.PROTECTED_DEVIATIONS, _entry(SETTLING, old_file, _sha_of(path))
    )
    assert _frozen(tree) == []


def test_the_pins_cli_refuses_another_checkouts_import(tree, capsys):
    """S35: the CLI on a copy imports this checkout's modules, so it refuses."""
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location(
        "production_settling_cli", REPO / "scripts" / "production_settling.py"
    )
    cli = module_from_spec(spec)
    spec.loader.exec_module(cli)
    assert cli.main(["pins", "--repo-root", str(tree)]) == 1
    assert "mosquito_cfd" in capsys.readouterr().err
    assert cli.main(["pins", "--repo-root", str(tree), "--write"]) == 1


def test_the_pins_cli_checks_and_writes(tree, capsys, monkeypatch):
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location(
        "production_settling_cli", REPO / "scripts" / "production_settling.py"
    )
    cli = module_from_spec(spec)
    spec.loader.exec_module(cli)
    # The copy's src/ is not imported: only its gated files differ from the import.
    monkeypatch.setattr(rep, "imported_checkout_problem", lambda root: None)
    args = ["pins", "--repo-root", str(tree)]
    path = tree / PREREG
    path.write_bytes(path.read_bytes() + b" ")
    assert cli.main(args) == 1
    assert "pins --write" in capsys.readouterr().err
    assert cli.main([*args, "--write"]) == 0
    assert cli.main(args) == 0
    pins = json.loads((tree / ps.STUDY_DIR / rep.PINS).read_text(encoding="utf-8"))
    assert pins["gated_sha256"][PREREG] == _sha_of(path)
    assert pins["python_minor"] == MINOR
    assert b"\r" not in (tree / ps.STUDY_DIR / rep.PINS).read_bytes()


# ------------------------------------------------------------------ PR 1c review (S31, S32)

NEW_PIN = "mosquito_cfd.force_surrogate.settling:new_helper"


def test_the_dt_reader_is_pinned():
    """S32: the dt series decides ``dt_problem``, and so admissibility."""
    assert (
        "mosquito_cfd.force_surrogate.metadata_capture:read_dt_series_from_run_log"
        in (ps.PINNED_FUNCTIONS)
    )


def test_a_newly_pinned_definition_is_anchored_at_null(code_pins):
    """S31: a definition absent from ``pins.json`` needs an entry whose old sha256 is null."""
    current = _moved(code_pins, "dependency_sha256", NEW_PIN, "f" * 64)
    assert any(NEW_PIN in p for p in _problems(code_pins, current))
    text = _deviations(_entry(NEW_PIN, None, "f" * 64))
    assert _problems(code_pins, current, text) == []
    removed = {k: dict(v) if isinstance(v, dict) else v for k, v in code_pins.items()}
    old = removed["dependency_sha256"].pop(DIST)
    assert any(DIST in p for p in _problems(code_pins, removed))
    assert _problems(code_pins, removed, _deviations(_entry(DIST, old, None))) == []


def test_null_sha256s_only_in_deviations_json():
    text = _deviations(_entry(NEW_PIN, None, "f" * 64))
    assert ps.parse_deviations(text, "deviations.json", nullable=True)
    with pytest.raises(ps.ProtectedFilesError, match="old_sha256 None"):
        ps.parse_deviations(text, ps.PROTECTED_DEVIATIONS)
    both = _deviations(_entry(NEW_PIN, None, None))
    with pytest.raises(ps.ProtectedFilesError, match="both null"):
        ps.parse_deviations(both, "deviations.json", nullable=True)
