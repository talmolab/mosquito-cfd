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
        REPO_ROOT, _manifest(), DEVIATIONS.read_text(encoding="utf-8"), ps.RUN_TABLE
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
    problems = ps.protected_problems(root, _manifest(), "[]\n", ps.RUN_TABLE)
    assert len(problems) == 1 and REL in problems[0]


def test_a_changed_copy_passes_with_a_correct_entry(tmp_path):
    root, old, new = _changed(tmp_path)
    text = ps.format_deviations([_entry(REL, old, new)])
    assert ps.protected_problems(root, _manifest(), text, ps.RUN_TABLE) == []


@pytest.mark.parametrize("wrong", ["old", "new"])
def test_a_changed_copy_fails_with_a_wrong_sha256(tmp_path, wrong):
    root, old, new = _changed(tmp_path)
    entry = _entry(
        REL, "0" * 64 if wrong == "old" else old, "0" * 64 if wrong == "new" else new
    )
    problems = ps.protected_problems(
        root, _manifest(), ps.format_deviations([entry]), ps.RUN_TABLE
    )
    assert len(problems) == 1 and REL in problems[0]


def test_a_two_entry_chain_is_accepted_and_a_broken_one_refused(tmp_path):
    root, old, new = _changed(tmp_path)
    mid = "1" * 64
    chain = [_entry(REL, old, mid), _entry(REL, mid, new)]
    assert (
        ps.protected_problems(
            root, _manifest(), ps.format_deviations(chain), ps.RUN_TABLE
        )
        == []
    )
    broken = [_entry(REL, old, mid), _entry(REL, "2" * 64, new)]
    assert (
        ps.protected_problems(
            root, _manifest(), ps.format_deviations(broken), ps.RUN_TABLE
        )
        != []
    )
    overshoot = [_entry(REL, old, new), _entry(REL, new, mid)]
    assert (
        ps.protected_problems(
            root, _manifest(), ps.format_deviations(overshoot), ps.RUN_TABLE
        )
        != []
    )


def test_a_carriage_return_fails_even_when_a_chain_accepts_its_hash(tmp_path):
    root = _tree(tmp_path)
    rel = "docker/build-args.env"
    old = _manifest()["protected_files"][rel]
    path = root / rel
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    text = ps.format_deviations([_entry(rel, old, ps.sha256_bytes(path.read_bytes()))])
    problems = ps.protected_problems(root, _manifest(), text, ps.RUN_TABLE)
    assert len(problems) == 1
    assert rel in problems[0] and "git checkout --" in problems[0]


def test_a_dropped_or_extra_recorded_path_fails(tmp_path):
    root = _tree(tmp_path)
    manifest = _manifest()
    dropped = {k: v for k, v in manifest["protected_files"].items() if k != REL}
    problems = ps.protected_problems(
        root, {**manifest, "protected_files": dropped}, "[]\n", ps.RUN_TABLE
    )
    assert any(REL in p and "not recorded" in p for p in problems)
    (root / "extra.txt").write_bytes(b"x\n")
    extra = {**manifest["protected_files"], "extra.txt": ps.sha256_bytes(b"x\n")}
    problems = ps.protected_problems(
        root, {**manifest, "protected_files": extra}, "[]\n", ps.RUN_TABLE
    )
    assert any("extra.txt" in p for p in problems)


def test_a_manifest_without_the_section_fails(tmp_path):
    manifest = {k: v for k, v in _manifest().items() if k != "protected_files"}
    problems = ps.protected_problems(_tree(tmp_path), manifest, "[]\n", ps.RUN_TABLE)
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
    problems = ps.protected_problems(_tree(tmp_path), _manifest(), "{}\n", ps.RUN_TABLE)
    assert problems and "protected_deviations.json" in problems[0]


# --------------------------------------------------------------------------- PR 1a review

#: The anchors written by ``protected --init`` (task 2.8), written out here. They never change:
#: a protected file that changes needs a protected_deviations.json chain, not a new anchor. So a
#: manifest whose section was deleted and written again from changed files fails here.
PROTECTED_ANCHORS = {
    "docker/build-args.env": "a6edc38c5b0a91985ecfbbe24d50c65f61c1674dba98636f7f3c302c7370f475",
    "examples/boundary_pilot/decks/inputs.3d.CONFIRM_s55": "9d2ed8a8d1a73df8ba93a132c2e3d2319022504694663026546f8a3798081141",
    "examples/boundary_pilot/decks/inputs.3d.R2_s55": "6fc97f1d74ea948e6a2106427de00873101c0c5003b4ee41e5c3cf02da9428d8",
    "examples/boundary_pilot/decks/inputs.3d.R3_s55": "74f355ca6f050c9f65c5c6300537eb8957e9a2d0b9476eb6babb5c14b4d184cc",
    "examples/boundary_pilot/decks/inputs.3d.R_s55": "52ab43e57ff7fbb6c6cd9c7bfcf528ab955de0367a3b8161fac2dbd1c2855f7e",
    "examples/boundary_pilot/records/CONFIRM_s55.json": "d8540fa6404e12088ae4aa2c5944c37d114233a7beac19074aff030ecd4f4008",
    "examples/boundary_pilot/records/R2_s55.json": "6b714de9a48eab3c52ad95d5d4ee702fe8707451042f68b20f4f3d1c3ae8c5a1",
    "examples/boundary_pilot/records/R3_s55.json": "44d42c0323ddc73e8bcbaaba942cedf861d39276ecb9e50e75e173282f9faec2",
    "examples/boundary_pilot/records/R_s55.json": "3004ef6f6e41c375c1c9f19a60b9164d620ad0241248365ee0e0348bd664b856",
    "examples/prelim_sweep/inputs/inputs.3d.s35_f085_p30": "2adcf16409b77142a46710da016333dcbc1a8b4045a06639f97768da50fff630",
    "examples/prelim_sweep/inputs/inputs.3d.s45_f100_p30": "1273980ad0d0f1d6d8076d26ab7c9e9c7df7dd50ef42657d3fb5a494d2773668",
    "examples/prelim_sweep/inputs/inputs.3d.s55_f115_p30": "fc6d150d232ee6482a2b8c22e505fd855f2b272fd0858af9a559cf18fbbaf2f0",
    "examples/settling_check/settling_report.json": "ea2f7ce41fe1d72fe17e9f65439b4ce5d814cf3f9497758c1a19d4cae08850ba",
    "src/mosquito_cfd/benchmarks/boundary_pilot.py": "faae6caab839915e140f1a2af5f265438821d55ffafd37e85b55ebf54dc26185",
    "src/mosquito_cfd/benchmarks/boundary_pilot_report.py": "b1a82218468110be12f116b5f1b8e9193bc752ab2e76e31c52fdfa3da57036b6",
    "src/mosquito_cfd/force_surrogate/settling.py": "1bcd0181547e3780be25ca1566173c217fe9a2c881152ac908d95fa2059ecf1c",
}  # fmt: skip


def test_the_recorded_anchors_are_the_written_out_ones():
    assert _manifest()["protected_files"] == PROTECTED_ANCHORS


def test_a_deleted_protected_file_fails(tmp_path):
    root = _tree(tmp_path)
    (root / REL).unlink()
    assert ps.protected_problems(root, _manifest(), "[]\n", ps.RUN_TABLE) == [
        f"{REL}: missing"
    ]


def test_an_entry_for_a_path_that_is_not_protected_fails(tmp_path):
    entry = _entry("zzz/not_protected", "a" * 64, "b" * 64)
    problems = ps.protected_problems(
        _tree(tmp_path), _manifest(), ps.format_deviations([entry]), ps.RUN_TABLE
    )
    assert problems == [
        "protected_deviations.json: zzz/not_protected is not a protected path"
    ]


def test_text_that_is_not_json_is_refused():
    with pytest.raises(ps.ProtectedFilesError, match="not JSON"):
        ps.parse_deviations("[\n{\n", "x")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("reason", ""),
        ("reason", "  "),
        ("reason", 5),
        ("pr", 0),
        ("pr", -5),
        ("pr", "12"),
        ("pr", False),
        ("pr", True),
        ("pr", 1.5),
        ("pr", []),
        ("old_sha256", "abc"),
        ("old_sha256", "a" * 65),
        ("new_sha256", int("1" * 64)),
        ("old_sha256", "A" * 64),
        ("new_sha256", "g" * 64),
        ("new_sha256", 7),
        ("path", 5),
        ("path", ["a"]),
        ("path", " "),
    ],
)
def test_a_malformed_field_is_refused(field, value):
    entry = {**_entry(REL, "a" * 64, "b" * 64), field: value}
    with pytest.raises(ps.ProtectedFilesError, match=f"entry 0: {field}"):
        ps.parse_deviations(ps.format_deviations([entry]), "x")


def test_an_extra_field_is_refused():
    entry = {**_entry(REL, "a" * 64, "b" * 64), "note": "x"}
    with pytest.raises(ps.ProtectedFilesError, match="entry 0: unexpected field note"):
        ps.parse_deviations(ps.format_deviations([entry]), "x")


def test_a_well_formed_entry_is_accepted():
    entry = _entry(REL, "a" * 64, "b" * 64, pr=270)
    assert ps.parse_deviations(ps.format_deviations([entry]), "x") == [entry]


# --------------------------------------------------------------------------- fix re-review


def test_a_null_field_is_malformed_not_missing():
    entry = {**_entry(REL, "a" * 64, "b" * 64), "pr": None}
    with pytest.raises(ps.ProtectedFilesError, match="entry 0: pr None is not"):
        ps.parse_deviations(ps.format_deviations([entry]), "x")


@pytest.mark.parametrize(
    "recorded",
    [[], "x", {"docker/build-args.env": 5}, {"docker/build-args.env": "abc"}],
)
def test_a_malformed_protected_files_section_is_named_not_a_crash(tmp_path, recorded):
    manifest = {**_manifest(), "protected_files": recorded}
    problems = ps.protected_problems(_tree(tmp_path), manifest, "[]\n", ps.RUN_TABLE)
    assert problems and "protected_files" in problems[0] and "malformed" in problems[0]
