"""The files the production-box settling study reads are unchanged.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirement "Files the study reads are unchanged", scenario
"Protected files" (task 2.8). The tests that compare the working tree run only while the change
folder exists (scenario "The active-change predicate", task 2.7); the deviation-file and chain
tests on temporary trees always run.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from test_production_settling_decks import PROTECTED_16

from mosquito_cfd.benchmarks import production_settling as ps

REPO_ROOT = Path(__file__).resolve().parents[1]
STUDY = REPO_ROOT / ps.STUDY_DIR
DEVIATIONS = STUDY / ps.PROTECTED_DEVIATIONS
RECHECKOUT = (
    "check it out again (task 1.1 of add-production-box-settling): delete it, then "
    "`git checkout -- {path}`"
)

SKIP = not ps.change_active(REPO_ROOT)
active_only = pytest.mark.skipif(
    SKIP,
    reason="openspec/changes/add-production-box-settling/ is archived: the protected files "
    "are no longer checked",
)


def _manifest() -> dict:
    return json.loads((STUDY / ps.MANIFEST_NAME).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- the working tree


@active_only
def test_every_protected_file_is_unchanged():
    problems = ps.protected_problems(
        REPO_ROOT, _manifest(), DEVIATIONS.read_text(encoding="utf-8")
    )
    assert problems == [], "\n".join(problems)


@active_only
def test_no_protected_file_contains_a_carriage_return():
    crlf = [p for p in PROTECTED_16 if b"\r" in (REPO_ROOT / p).read_bytes()]
    assert crlf == [], "\n".join(f"{p}: {RECHECKOUT.format(path=p)}" for p in crlf)


@active_only
def test_every_protected_path_is_lf_pinned_or_binary():
    out = subprocess.run(
        ["git", "check-attr", "text", "eol", "--", *PROTECTED_16],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    attrs: dict[str, dict[str, str]] = {}
    for line in out.splitlines():
        path, attr, value = (part.strip() for part in line.rsplit(":", 2))
        attrs.setdefault(path, {})[attr] = value
    assert set(attrs) == set(PROTECTED_16)
    bad = [
        p
        for p, a in attrs.items()
        if not (a["text"] == "unset" or (a["text"] == "set" and a["eol"] == "lf"))
    ]
    assert bad == [], f"not LF-pinned or binary in .gitattributes: {bad}"


@active_only
def test_the_protected_set_is_the_sixteen_paths():
    assert ps.protected_paths(ps.RUN_TABLE) == PROTECTED_16
    assert tuple(sorted(_manifest()["protected_files"])) == PROTECTED_16


def test_the_committed_protected_deviations_file_is_empty():
    assert DEVIATIONS.read_bytes() == b"[]\n"
    assert ps.parse_deviations(DEVIATIONS.read_text(encoding="utf-8"), "x") == []


# --------------------------------------------------------------------------- temporary trees


def _tree(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for rel in PROTECTED_16:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / rel, root / rel)
    return root


def _entry(path, old, new, reason="a fix", pr=999) -> dict:
    return {
        "path": path,
        "old_sha256": old,
        "new_sha256": new,
        "reason": reason,
        "pr": pr,
    }


REL = "src/mosquito_cfd/force_surrogate/settling.py"


def _changed(tmp_path: Path) -> tuple[Path, str, str]:
    root = _tree(tmp_path)
    old = _manifest()["protected_files"][REL]
    path = root / REL
    path.write_bytes(path.read_bytes() + b"# changed\n")
    return root, old, ps.sha256_bytes(path.read_bytes())


def test_a_changed_copy_fails_without_a_deviation_entry(tmp_path):
    root, _, _ = _changed(tmp_path)
    problems = ps.protected_problems(root, _manifest(), "[]\n")
    assert len(problems) == 1 and REL in problems[0]


def test_a_changed_copy_passes_with_a_correct_entry(tmp_path):
    root, old, new = _changed(tmp_path)
    text = ps.format_deviations([_entry(REL, old, new)])
    assert ps.protected_problems(root, _manifest(), text) == []


@pytest.mark.parametrize("wrong", ["old", "new"])
def test_a_changed_copy_fails_with_a_wrong_sha256(tmp_path, wrong):
    root, old, new = _changed(tmp_path)
    entry = _entry(
        REL, "0" * 64 if wrong == "old" else old, "0" * 64 if wrong == "new" else new
    )
    problems = ps.protected_problems(root, _manifest(), ps.format_deviations([entry]))
    assert len(problems) == 1 and REL in problems[0]


def test_a_two_entry_chain_is_accepted_and_a_broken_one_refused(tmp_path):
    root, old, new = _changed(tmp_path)
    mid = "1" * 64
    chain = [_entry(REL, old, mid), _entry(REL, mid, new)]
    assert ps.protected_problems(root, _manifest(), ps.format_deviations(chain)) == []
    broken = [_entry(REL, old, mid), _entry(REL, "2" * 64, new)]
    assert ps.protected_problems(root, _manifest(), ps.format_deviations(broken)) != []
    overshoot = [_entry(REL, old, new), _entry(REL, new, mid)]
    assert (
        ps.protected_problems(root, _manifest(), ps.format_deviations(overshoot)) != []
    )


def test_a_carriage_return_fails_even_when_a_chain_accepts_its_hash(tmp_path):
    root = _tree(tmp_path)
    rel = "docker/build-args.env"
    old = _manifest()["protected_files"][rel]
    path = root / rel
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    text = ps.format_deviations([_entry(rel, old, ps.sha256_bytes(path.read_bytes()))])
    problems = ps.protected_problems(root, _manifest(), text)
    assert len(problems) == 1
    assert rel in problems[0] and "git checkout --" in problems[0]


def test_a_dropped_or_extra_recorded_path_fails(tmp_path):
    root = _tree(tmp_path)
    manifest = _manifest()
    dropped = {k: v for k, v in manifest["protected_files"].items() if k != REL}
    problems = ps.protected_problems(
        root, {**manifest, "protected_files": dropped}, "[]\n"
    )
    assert any(REL in p and "not recorded" in p for p in problems)
    (root / "extra.txt").write_bytes(b"x\n")
    extra = {**manifest["protected_files"], "extra.txt": ps.sha256_bytes(b"x\n")}
    problems = ps.protected_problems(
        root, {**manifest, "protected_files": extra}, "[]\n"
    )
    assert any("extra.txt" in p for p in problems)


def test_a_manifest_without_the_section_fails(tmp_path):
    manifest = {k: v for k, v in _manifest().items() if k != "protected_files"}
    problems = ps.protected_problems(_tree(tmp_path), manifest, "[]\n")
    assert problems and "protected --init" in problems[0]


# --------------------------------------------------------------------------- deviation file layout


@pytest.mark.parametrize(
    "missing", ["reason", "pr", "old_sha256", "new_sha256", "path"]
)
def test_an_entry_missing_a_field_is_refused(missing):
    entry = {k: v for k, v in _entry(REL, "a" * 64, "b" * 64).items() if k != missing}
    with pytest.raises(ps.ProtectedFilesError, match=missing):
        ps.parse_deviations(ps.format_deviations([entry]), "protected_deviations.json")


def test_two_entries_on_one_line_are_refused():
    entries = [_entry("a", "1" * 64, "2" * 64), _entry("b", "3" * 64, "4" * 64)]
    with pytest.raises(ps.ProtectedFilesError, match="one entry per line"):
        ps.parse_deviations(json.dumps(entries) + "\n", "x")


def test_entries_out_of_path_order_are_refused():
    entries = [_entry("b", "1" * 64, "2" * 64), _entry("a", "3" * 64, "4" * 64)]
    with pytest.raises(ps.ProtectedFilesError, match="sorted by path"):
        ps.parse_deviations(ps.format_deviations(entries), "x")


def test_entries_for_one_path_keep_their_order():
    entries = [_entry("a", "1" * 64, "2" * 64), _entry("a", "2" * 64, "3" * 64)]
    assert ps.parse_deviations(ps.format_deviations(entries), "x") == entries
    assert ps.chain_accepts(entries, "a", "1" * 64, "3" * 64)
    assert not ps.chain_accepts(entries[::-1], "a", "1" * 64, "3" * 64)


def test_a_malformed_deviation_file_fails_the_check(tmp_path):
    problems = ps.protected_problems(_tree(tmp_path), _manifest(), "{}\n")
    assert problems and "protected_deviations.json" in problems[0]
