"""Tests for ``mosquito_cfd.fly.inventory`` (add-fly-data-inventory, group 5).

Spec requirements: "Inventories are built only from verified files", "Inventory text is canonical
and deterministic", "Committed inventories are consistent with the manifest" and "Inventories can
be queried and regenerated". Every source here is synthetic and built in ``tmp_path``, except the
golden source, whose fixed bytes are committed under ``tests/fixtures/fly/``.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import h5py
import numpy as np
import pytest
import scipy.io

from mosquito_cfd.fly import inventory as inv
from mosquito_cfd.fly import sources

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLDEN_SOURCE = REPO_ROOT / "tests" / "fixtures" / "fly" / "golden_source"
GOLDEN_INVENTORY = REPO_ROOT / "tests" / "fixtures" / "fly" / "golden_inventory.json"

# Every source id this change expects, obtained or not. Empty in the tooling pull request; the
# data pull request sets it to the ids it downloads or records as not obtained.
EXPECTED_SOURCE_IDS: tuple[str, ...] = (
    "muijres_2014_s1",
    "muijres_2014_paper",
    "melis_2024_caltechdata",
    "melis_2024_paper",
    "flybody_2025_figshare",
    "vaxenburg_2025_paper",
    "flybody_code",
    "vnl_playground_model",
    "melis_2024_code",
    "mujoco_code",
    "van_veen_2019",
    "whitehead_2022",
    "maya_2023",
    "melis_2024_preprint",
    "van_veen_2019_paper",
    "melis_2024_robofly_code",
    # Added by the review of PR #275 (2026-12-14).
    "muijres_2015_paper",
    "fmech_code",
    "dickson_2008_paper",
    "fry_2003_paper",
    "fry_2005_paper",
    "berman_wang_2007_paper",
    "elzinga_2012_paper",
    "dickson_2010_paper",
    "melis_2024_nature_main_text",
)

COMMIT = "0123456789abcdef0123456789abcdef01234567"


def _entry(path: Path) -> dict:
    data = path.read_bytes()
    return {
        "name": path.name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "publisher_checksum": "",
        "checksum_note": "synthetic",
        "url": "https://example.invalid/" + path.name,
    }


def _record(source_id: str, kind: str, files: list[dict]) -> dict:
    return {
        "id": source_id,
        "kind": kind,
        "citation": "synthetic",
        "doi": "" if kind == "git" else "10.0000/synthetic",
        "licence": "none stated",
        "landing_url": "https://example.invalid/landing",
        "retrieved": "2026-12-08",
        "files": files,
        "commit": COMMIT if kind == "git" else "",
        "note": "",
    }


def _manifest(
    records: list[dict], not_obtained: dict[str, str] | None = None
) -> sources.Manifest:
    document = {
        "schema": 1,
        "sources": records,
        "not_obtained": [
            {"id": k, "reason": v} for k, v in (not_obtained or {}).items()
        ],
    }
    return sources.parse_sources(json.dumps(document))


def _source(source_dir: Path, kind: str = "dataset") -> sources.Source:
    """A manifest source listing exactly the files now in ``source_dir``."""
    files = [_entry(path) for path in sorted(source_dir.iterdir()) if path.is_file()]
    return _manifest([_record(source_dir.name, kind, files)])[source_dir.name]


def _listing(directory: Path) -> list[str]:
    return sorted(p.relative_to(directory).as_posix() for p in directory.rglob("*"))


def _h5(path: Path, **datasets) -> Path:
    with h5py.File(path, "w") as handle:
        for name, value in datasets.items():
            dataset = handle.create_dataset(name, data=value)
            if name == "x":
                dataset.attrs["units"] = "furlong"
    return path


def _zip(path: Path, members: list[tuple[str, bytes]]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members:
            archive.writestr(
                zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0)), data
            )
    return path


def _mat_bytes(tmp: Path, **variables) -> bytes:
    scipy.io.savemat(tmp / "_tmp.mat", variables)
    data = (tmp / "_tmp.mat").read_bytes()
    (tmp / "_tmp.mat").unlink()
    return data


@pytest.fixture
def demo(tmp_path):
    """A dataset directory with one HDF5 file and a zip of two MATLAB v5 files."""
    work = tmp_path / "work"
    work.mkdir()
    source_dir = tmp_path / "root_dir_name" / "demo"
    source_dir.mkdir(parents=True)
    _h5(source_dir / "main.h5", x=np.arange(6.0).reshape(2, 3))
    b = _mat_bytes(work, b=np.arange(3.0))
    a = _mat_bytes(work, a=np.arange(4.0))
    _zip(source_dir / "data.zip", [("runs/b.mat", b), ("runs/a.mat", a)])
    scratch = tmp_path / "scratch_dir_name"
    scratch.mkdir()
    return _source(source_dir), source_dir, scratch


# ----------------------------------------------------------------------------------------------
# Inventories are built only from verified files
# ----------------------------------------------------------------------------------------------


def test_files_and_members_are_listed(demo):
    source, source_dir, scratch = demo
    built = inv.build_inventory(source, source_dir, scratch)
    assert set(built) == {"schema", "tool", "source_id", "files"}
    assert (built["schema"], built["tool"], built["source_id"]) == (
        inv.SCHEMA,
        inv.TOOL,
        "demo",
    )
    assert [f["name"] for f in built["files"]] == ["data.zip", "main.h5"]
    archive, main = built["files"]
    assert set(archive) == {"name", "bytes", "sha256", "kind", "members"}
    assert archive["kind"] == "zip"
    assert [m["path"] for m in archive["members"]] == ["runs/a.mat", "runs/b.mat"]
    for member in archive["members"]:
        assert set(member) == {"path", "kind", "nodes", "structure"}
        assert member["kind"] == "mat5"
        assert member["structure"] == inv.structure_signature(member["nodes"])
    assert archive["members"][0]["nodes"][0]["path"] == "/a"
    assert set(main) == {"name", "bytes", "sha256", "kind", "nodes", "structure"}
    assert main["kind"] == "hdf5"
    assert main["structure"] == inv.structure_signature(main["nodes"])
    assert len(main["structure"]) == 64
    for record in built["files"]:
        listed = source.file(record["name"])
        assert (record["bytes"], record["sha256"]) == (listed.bytes, listed.sha256)


def test_every_file_is_verified_before_any_is_described(demo, monkeypatch):
    source, source_dir, scratch = demo
    # Same size, different bytes, in the file that sorts last.
    data = bytearray((source_dir / "main.h5").read_bytes())
    data[-1] ^= 0xFF
    (source_dir / "main.h5").write_bytes(bytes(data))
    calls = []
    monkeypatch.setattr(inv, "describe_file", lambda path: calls.append(path))
    monkeypatch.setattr(inv, "safe_extract", lambda *args: calls.append(args))
    with pytest.raises(ValueError, match="sha256"):
        inv.build_inventory(source, source_dir, scratch)
    assert calls == []


def _link_directory(link: Path, target: Path) -> None:
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))


@pytest.mark.parametrize("kind", ["dataset", "paper"])
@pytest.mark.parametrize("extra", ["file", "subdirectory", "link"])
def test_anything_the_manifest_does_not_list_is_refused(tmp_path, kind, extra):
    source_dir = tmp_path / "demo"
    source_dir.mkdir()
    (source_dir / "paper.pdf").write_bytes(b"%PDF-1.7\n%synthetic\n")
    source = _source(source_dir, kind)
    if extra == "file":
        (source_dir / "stray.txt").write_bytes(b"x")
    elif extra == "subdirectory":
        (source_dir / "stray").mkdir()
    else:
        (tmp_path / "elsewhere").mkdir()
        _link_directory(source_dir / "stray", tmp_path / "elsewhere")
    with pytest.raises(ValueError, match="stray"):
        inv.build_inventory(source, source_dir, tmp_path / "scratch")


def test_a_listed_name_that_is_a_symlink_is_refused(tmp_path):
    source_dir = tmp_path / "demo"
    source_dir.mkdir()
    (source_dir / "a.txt").write_bytes(b"content\n")
    source = _source(source_dir)
    (source_dir / "a.txt").rename(tmp_path / "real.txt")
    try:
        os.symlink(tmp_path / "real.txt", source_dir / "a.txt")
    except OSError as error:
        pytest.skip(f"cannot create symlinks in this environment: {error}")
    with pytest.raises(ValueError, match="a.txt"):
        inv.build_inventory(source, source_dir, tmp_path / "scratch")


def test_a_missing_file_names_its_path(demo):
    source, source_dir, scratch = demo
    (source_dir / "main.h5").unlink()
    with pytest.raises(FileNotFoundError) as caught:
        inv.build_inventory(source, source_dir, scratch)
    assert str(source_dir / "main.h5") in str(caught.value)


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


@pytest.fixture
def clone(tmp_path):
    repo = tmp_path / "code"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "model.xml").write_text("<x/>\n", encoding="utf-8", newline="\n")
    _git(repo, "add", "model.xml")
    _git(repo, "commit", "-q", "-m", "one")
    (repo / "untracked.txt").write_text("x\n", encoding="utf-8")
    return repo, _git(repo, "rev-parse", "HEAD")


def _git_source(commit: str) -> sources.Source:
    record = _record("code", "git", [])
    record["commit"] = commit
    return _manifest([record])["code"]


def test_git_clone_is_checked_by_its_commit(clone, tmp_path):
    repo, head = clone
    built = inv.build_inventory(_git_source(head), repo, tmp_path / "scratch")
    assert built == {
        "schema": inv.SCHEMA,
        "tool": inv.TOOL,
        "source_id": "code",
        "files": [],
    }
    assert inv.check_git_head(_git_source(head), repo) == []
    problems = inv.check_git_head(_git_source(COMMIT), repo)
    assert len(problems) == 1
    assert "code" in problems[0] and head in problems[0] and COMMIT in problems[0]


def test_git_head_is_read_detached_and_from_packed_refs(clone):
    repo, head = clone
    _git(repo, "pack-refs", "--all")
    assert inv.read_git_head(repo) == head
    _git(repo, "checkout", "-q", "--detach", head)
    assert inv.read_git_head(repo) == head


def test_a_missing_clone_is_reported(tmp_path):
    (tmp_path / "code").mkdir()
    for directory in (tmp_path / "code", tmp_path / "absent"):
        problems = inv.check_git_head(_git_source(COMMIT), directory)
        assert (
            len(problems) == 1 and "'code'" in problems[0] and "no clone" in problems[0]
        )


def test_extraction_happens_in_scratch(demo):
    source, source_dir, scratch = demo
    before = _listing(source_dir.parent)
    inv.build_inventory(source, source_dir, scratch)
    assert _listing(source_dir.parent) == before
    assert _listing(scratch) == []


def test_extraction_is_given_a_directory_under_scratch(demo, monkeypatch):
    source, source_dir, scratch = demo
    destinations = []
    real = inv.safe_extract

    def spy(archive, dest):
        destinations.append(Path(dest))
        return real(archive, dest)

    monkeypatch.setattr(inv, "safe_extract", spy)
    inv.build_inventory(source, source_dir, scratch)
    assert len(destinations) == 1
    assert destinations[0].parent == scratch


def test_papers_and_git_sources_are_listed_only(tmp_path):
    source_dir = tmp_path / "paper"
    source_dir.mkdir()
    (source_dir / "main.pdf").write_bytes(b"%PDF-1.7\n%synthetic\n")
    _zip(source_dir / "supplement.zip", [("a.txt", b"x")])
    built = inv.build_inventory(
        _source(source_dir, "paper"), source_dir, tmp_path / "scratch"
    )
    assert [set(f) for f in built["files"]] == [{"name", "bytes", "sha256", "kind"}] * 2
    assert [(f["name"], f["kind"]) for f in built["files"]] == [
        ("main.pdf", "pdf"),
        ("supplement.zip", "zip"),
    ]
    assert not (tmp_path / "scratch").exists()
    git = inv.build_inventory(
        _git_source(COMMIT), tmp_path / "absent", tmp_path / "scratch"
    )
    assert git["files"] == []


def _node(path="/x", node="dataset", dtype="float64", shape=(3,), **attrs) -> dict:
    result = {"path": path, "node": node, "dtype": dtype, "shape": list(shape)}
    if attrs:
        result["attrs"] = attrs
    return result


def test_the_signature_ignores_length_but_not_type_or_units():
    base = [_node(shape=(10, 3), units="furlong"), _node("/t", shape=(10,))]
    longer = [_node("/t", shape=(99,)), _node(shape=(99, 3), units="furlong")]
    assert inv.structure_signature(base) == inv.structure_signature(longer)
    other_dtype = [
        _node(shape=(10, 3), dtype="float32", units="furlong"),
        _node("/t", shape=(10,)),
    ]
    other_units = [_node(shape=(10, 3), units="widget"), _node("/t", shape=(10,))]
    other_rank = [_node(shape=(10,), units="furlong"), _node("/t", shape=(10,))]
    other_node = [
        _node(node="opaque", shape=(10, 3), units="furlong"),
        _node("/t", shape=(10,)),
    ]
    other_attr = [_node(shape=(10, 3), Units="furlong"), _node("/t", shape=(10,))]
    no_units = [_node(shape=(10, 3), scale="2"), _node("/t", shape=(10,))]
    signatures = {
        inv.structure_signature(nodes)
        for nodes in (
            base,
            other_dtype,
            other_units,
            other_rank,
            other_node,
            other_attr,
            no_units,
        )
    }
    assert len(signatures) == 7
    # An attribute that is not unit-like is not part of the structure.
    assert inv.structure_signature(no_units) == inv.structure_signature(
        [_node(shape=(10, 3), scale="3"), _node("/t", shape=(10,))]
    )
    expected = hashlib.sha256(
        b"/t|dataset|float64|1|\n/x|dataset|float64|2|units=furlong"
    )
    assert inv.structure_signature(base) == expected.hexdigest()


def test_signatures_of_real_files_ignore_length(tmp_path):
    def signature(name, values, units="furlong"):
        with h5py.File(tmp_path / name, "w") as handle:
            handle.create_dataset("x", data=values).attrs["units"] = units
        return inv._described(tmp_path / name)["structure"]

    short = signature("a.h5", np.arange(3.0))
    assert signature("b.h5", np.arange(30.0)) == short
    assert signature("c.h5", np.arange(3.0, dtype="f4")) != short
    assert signature("d.h5", np.arange(3.0), units="widget") != short


# ----------------------------------------------------------------------------------------------
# Inventory text is canonical and deterministic
# ----------------------------------------------------------------------------------------------


def test_keys_are_sorted_whatever_the_insertion_order():
    inventory = {"tool": inv.TOOL, "source_id": "demo", "schema": 1}
    inventory["files"] = [
        {"sha256": "0" * 64, "name": "φ.txt", "kind": "text", "bytes": 1}
    ]
    text = inv.dumps(inventory)
    assert (
        text
        == json.dumps(inventory, sort_keys=True, indent=1, ensure_ascii=False) + "\n"
    )
    assert "\r" not in text
    assert text.endswith("}\n") and not text.endswith("\n\n")
    assert "φ" in text
    assert json.loads(text) == inventory
    assert text.index('"files"') < text.index('"schema"') < text.index('"source_id"')


def test_members_are_sorted_whatever_the_archive_order(demo, monkeypatch):
    source, source_dir, scratch = demo
    extract = inv.safe_extract
    # The order the extracted files come back in is not relied on either.
    monkeypatch.setattr(
        inv, "safe_extract", lambda archive, dest: extract(archive, dest)[::-1]
    )
    with zipfile.ZipFile(source_dir / "data.zip") as archive:
        assert archive.namelist() == ["runs/b.mat", "runs/a.mat"]
    built = inv.build_inventory(source, source_dir, scratch)
    assert [m["path"] for m in built["files"][0]["members"]] == [
        "runs/a.mat",
        "runs/b.mat",
    ]


def test_files_are_written_as_utf8_with_lf(tmp_path):
    inventory = {
        "schema": 1,
        "tool": inv.TOOL,
        "source_id": "demo",
        "files": [{"name": "a.h5", "nodes": [{"path": "/φ", "node": "group"}]}],
    }
    path = inv.write_inventory(inventory, tmp_path / "inventory")
    assert path == tmp_path / "inventory" / "demo.json"
    assert path.read_bytes() == inv.dumps(inventory).encode("utf-8")
    assert b"\r" not in path.read_bytes()
    assert "φ".encode() in path.read_bytes()
    assert inv.load_inventory("demo", tmp_path / "inventory") == inventory


def test_load_inventory_names_a_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="examples/fly_data") as caught:
        inv.load_inventory("demo", tmp_path)
    assert "demo.json" in str(caught.value)
    assert inv.load_inventories(tmp_path / "absent") == {}
    assert inv.inventory_texts(tmp_path / "absent") == {}


@pytest.mark.parametrize("read", ["load_inventories", "inventory_texts"])
def test_reading_inventories_without_the_records_directory_fails(tmp_path, read):
    with pytest.raises(FileNotFoundError, match="examples/fly_data") as caught:
        getattr(inv, read)(tmp_path / "no_records" / "inventory")
    assert "no_records" in str(caught.value)


def test_a_rerun_gives_the_same_bytes(demo, tmp_path):
    source, source_dir, scratch = demo
    first = inv.dumps(inv.build_inventory(source, source_dir, scratch))
    second = inv.dumps(
        inv.build_inventory(source, source_dir, tmp_path / "other_scratch")
    )
    assert first == second


def test_the_golden_inventory_is_the_same_on_every_platform(tmp_path):
    source_dir = tmp_path / "golden"
    shutil.copytree(GOLDEN_SOURCE, source_dir)
    assert sorted(p.name for p in source_dir.iterdir()) == [
        "bundle.zip",
        "notes.txt",
        "table.npy",
    ]
    built = inv.build_inventory(_source(source_dir), source_dir, tmp_path / "scratch")
    assert inv.dumps(built).encode("utf-8") == GOLDEN_INVENTORY.read_bytes()
    kinds = {f["name"]: f["kind"] for f in built["files"]}
    assert kinds == {"bundle.zip": "zip", "notes.txt": "text", "table.npy": "npy"}


def test_no_local_path_leaks_into_an_inventory(demo):
    source, source_dir, scratch = demo
    text = inv.dumps(inv.build_inventory(source, source_dir, scratch))
    root = source_dir.parent
    for path in (root, source_dir, scratch):
        for form in (str(path), json.dumps(str(path))[1:-1], path.as_posix()):
            assert form not in text
    for name in (root.name, scratch.name, root.parent.name):
        assert name not in text


# ----------------------------------------------------------------------------------------------
# Committed inventories are consistent with the manifest
# ----------------------------------------------------------------------------------------------


@pytest.fixture
def committed(demo):
    """A synthetic manifest and the canonical text of its one inventory."""
    source, source_dir, scratch = demo
    manifest = _manifest(
        [_record("demo", "dataset", [_entry(p) for p in sorted(source_dir.iterdir())])],
        {"gone": "behind a login"},
    )
    texts = {"demo": inv.dumps(inv.build_inventory(source, source_dir, scratch))}
    return manifest, texts, source_dir


def test_a_consistent_inventory_reports_nothing(committed):
    manifest, texts, _ = committed
    assert inv.consistency_problems(texts, manifest, ["demo", "gone"]) == []


def test_inventory_files_match_the_manifests_ids(committed):
    manifest, texts, _ = committed
    extra = {**texts, "stray": texts["demo"].replace('"demo"', '"stray"')}
    problems = inv.consistency_problems(extra, manifest, ["demo", "gone"])
    assert any("stray" in p and "extra" in p for p in problems)
    problems = inv.consistency_problems({}, manifest, ["demo", "gone"])
    assert len(problems) == 1 and "demo" in problems[0] and "missing" in problems[0]


def test_unobtained_sources_are_accounted_for(committed):
    manifest, texts, _ = committed
    problems = inv.consistency_problems(texts, manifest, ["gone", "wanted"])
    assert len(problems) == 2
    assert any("wanted" in p and "not_obtained" in p for p in problems)
    assert any("demo" in p and "not expected" in p for p in problems)
    # A not-obtained id that nobody expects is reported too.
    problems = inv.consistency_problems(texts, manifest, ["demo"])
    assert len(problems) == 1 and "gone" in problems[0]


@pytest.mark.parametrize("field", ["bytes", "sha256", "name"])
def test_file_identities_agree_with_the_manifest(committed, field):
    manifest, texts, _ = committed
    inventory = json.loads(texts["demo"])
    entry = inventory["files"][1]
    entry[field] = {
        "bytes": entry["bytes"] + 1,
        "sha256": "0" * 64,
        "name": "other.h5",
    }[field]
    problems = inv.consistency_problems(
        {"demo": inv.dumps(inventory)}, manifest, ["demo", "gone"]
    )
    assert len(problems) == 1
    assert "manifest" in problems[0] and (
        "main.h5" in problems[0] or "other.h5" in problems[0]
    )


def test_a_file_missing_from_the_inventory_is_reported(committed):
    manifest, texts, _ = committed
    inventory = json.loads(texts["demo"])
    del inventory["files"][0]
    problems = inv.consistency_problems(
        {"demo": inv.dumps(inventory)}, manifest, ["demo", "gone"]
    )
    assert len(problems) == 1 and "data.zip" in problems[0]


def _reordered(text: str) -> str:
    inventory = json.loads(text)
    reordered = {key: inventory[key] for key in reversed(list(inventory))}
    return json.dumps(reordered, indent=1, ensure_ascii=False) + "\n"


def _stale_node(text: str) -> str:
    inventory = json.loads(text)
    inventory["files"][1]["nodes"][-1]["dtype"] = "float32"
    return inv.dumps(inventory)


def _stale_member(text: str) -> str:
    inventory = json.loads(text)
    inventory["files"][0]["members"][0]["nodes"][0]["dtype"] = "float32"
    return inv.dumps(inventory)


@pytest.mark.parametrize(
    ("edit", "named"),
    [
        (_reordered, "not canonical"),
        (lambda text: text.replace("\n", "\r\n"), "not canonical"),
        (lambda text: text + "\n", "not canonical"),
        (lambda text: text.replace(" ", "  ", 1), "not canonical"),
        (_stale_node, "stale"),
        (_stale_member, "stale"),
        (lambda text: text.replace(inv.TOOL, "some.other.tool/0"), "tool"),
        (lambda text: text.replace('"schema": 1', '"schema": 2'), "schema"),
        (
            lambda text: text.replace('"source_id": "demo"', '"source_id": "dome"'),
            "source_id",
        ),
    ],
    ids=[
        "reordered",
        "crlf",
        "extra-newline",
        "indent",
        "stale-node",
        "stale-member",
        "tool",
        "schema",
        "source-id",
    ],
)
def test_a_hand_edit_is_caught_without_the_data(committed, edit, named):
    manifest, texts, _ = committed
    problems = inv.consistency_problems(
        {"demo": edit(texts["demo"])}, manifest, ["demo", "gone"]
    )
    assert len(problems) == 1
    assert named in problems[0] and "demo" in problems[0]


def _with_node_change(text: str, change) -> str:
    inventory = json.loads(text)
    entry = inventory["files"][1]
    change(entry["nodes"])
    try:
        entry["structure"] = inv.structure_signature(entry["nodes"])
    except (KeyError, TypeError, AttributeError):
        pass  # a node too malformed to sign is reported before the signature
    return inv.dumps(inventory)


def _set_node(key, value):
    def change(nodes):
        target = next(node for node in nodes if "stats" in node)
        if key in ("min", "max", "nan", "inf"):
            target["stats"][key] = value
        else:
            target[key] = value

    return change


def _drop_stat(nodes):
    next(node for node in nodes if "stats" in node)["stats"].pop("inf")


def _add_stat(nodes):
    next(node for node in nodes if "stats" in node)["stats"]["mean"] = "1"


GOOD_REPEAT = {"count": 3, "first": "a1", "last": "a3", "slots": [["1", "2", "3"]]}


def _grouped(**fields):
    """Make the stats-bearing node a well-formed grouped node, then apply ``fields``.

    A field set to ``None`` is removed.
    """

    def change(nodes):
        target = next(node for node in nodes if "stats" in node)
        target["repeat"] = json.loads(json.dumps(GOOD_REPEAT))
        target["shape_min"] = [1, 3]
        target["shape_max"] = list(target.pop("shape"))
        for key, value in fields.items():
            if value is None:
                target.pop(key, None)
            else:
                target[key] = value

    return change


def _repeat_without(key):
    def change(nodes):
        _grouped()(nodes)
        next(node for node in nodes if "repeat" in node)["repeat"].pop(key)

    return change


MALFORMED_NODES = [
    (
        "repeat count below GROUP_MIN",
        _grouped(repeat={**GOOD_REPEAT, "count": 2}),
        "repeat",
    ),
    ("repeat without slots", _repeat_without("slots"), "repeat"),
    (
        "repeat slot not digits",
        _grouped(repeat={**GOOD_REPEAT, "slots": [["1", "x"]]}),
        "repeat",
    ),
    ("repeat with no slot", _grouped(repeat={**GOOD_REPEAT, "slots": []}), "repeat"),
    (
        "repeat slot listing too many values",
        _grouped(repeat={**GOOD_REPEAT, "slots": [[str(k) for k in range(1, 34)]]}),
        "repeat",
    ),
    (
        "repeat first after last",
        _grouped(repeat={**GOOD_REPEAT, "first": "a3", "last": "a1"}),
        "repeat",
    ),
    ("shape_min without shape_max", _grouped(shape_max=None), "shape_min"),
    ("shape_min beside shape", _grouped(shape=[2, 3]), "shape_min"),
    ("shape_min above shape_max", _grouped(shape_min=[3, 3]), "shape_min"),
    ("unknown type", _set_node("node", "blob"), "unknown node type"),
    ("negative shape", _set_node("shape", [2, -3]), "shape"),
    ("bool shape", _set_node("shape", [True, 3]), "shape"),
    ("bad min", _set_node("min", "1.0000001x"), "min"),
    ("unformatted min", _set_node("min", "1.0"), "min"),
    ("float nan count", _set_node("nan", 1.0), "nan"),
    ("negative nan count", _set_node("nan", -1), "nan"),
    ("bad step", _set_node("step_min", "abc"), "step_min"),
    ("out of order", lambda nodes: nodes.reverse(), "not sorted"),
    ("bad max", _set_node("max", "1.0"), "max"),
    ("nan min", _set_node("min", "nan"), "min"),
    ("infinite max", _set_node("max", "inf"), "max"),
    ("leading zeros", _set_node("min", "007"), "min"),
    ("negative zero", _set_node("min", "-0"), "min"),
    ("float inf count", _set_node("inf", 1.0), "inf"),
    ("bool inf count", _set_node("inf", True), "inf"),
    ("bad step_max", _set_node("step_max", "abc"), "step_max"),
    ("infinite step", _set_node("step_min", "-inf"), "step_min"),
    ("negative elements", _set_node("elements", -1), "elements"),
    ("bool bytes", _set_node("bytes", True), "bytes"),
    ("wrong stats keys", _drop_stat, "wrong keys"),
    ("extra stats key", _add_stat, "wrong keys"),
    ("stats not an object", _set_node("stats", "none"), "wrong keys"),
    ("node without path", lambda nodes: nodes[0].pop("path"), "no path"),
    ("node not an object", lambda nodes: nodes.append("x"), "no path"),
    ("duplicate path", lambda nodes: nodes.append(dict(nodes[-1])), "twice"),
]


@pytest.mark.parametrize(
    ("change", "named"),
    [(c, n) for _, c, n in MALFORMED_NODES],
    ids=[name for name, _, _ in MALFORMED_NODES],
)
def test_malformed_nodes_are_caught(committed, change, named):
    manifest, texts, _ = committed
    text = _with_node_change(texts["demo"], change)
    problems = inv.consistency_problems({"demo": text}, manifest, ["demo", "gone"])
    assert len(problems) == 1
    assert named in problems[0]


def test_a_well_formed_grouped_node_is_accepted(committed):
    manifest, texts, _ = committed
    text = _with_node_change(texts["demo"], _grouped())
    assert inv.consistency_problems({"demo": text}, manifest, ["demo", "gone"]) == []
    summarised = {"distinct": 40, "min": "1", "max": "40"}
    text = _with_node_change(
        texts["demo"], _grouped(repeat={**GOOD_REPEAT, "slots": [summarised]})
    )
    assert inv.consistency_problems({"demo": text}, manifest, ["demo", "gone"]) == []


@pytest.mark.parametrize(
    "value",
    ["none", "-12", "0.10000000000000001", format(1e300, ".17g"), "-2.5", "4.25e-17"],
)
def test_formatted_statistics_are_accepted(committed, value):
    manifest, texts, _ = committed
    text = _with_node_change(texts["demo"], _set_node("min", value))
    assert inv.consistency_problems({"demo": text}, manifest, ["demo", "gone"]) == []


def _zip_entry(inventory: dict) -> dict:
    return next(entry for entry in inventory["files"] if "members" in entry)


def _plain_entry(inventory: dict) -> dict:
    return next(entry for entry in inventory["files"] if "nodes" in entry)


MALFORMED_INVENTORIES = [
    ("extra top-level key", lambda i: i.update(extra=1), "top-level keys"),
    ("missing top-level key", lambda i: i.pop("tool"), "top-level keys"),
    ("bool schema", lambda i: i.update(schema=True), "schema"),
    ("float schema", lambda i: i.update(schema=1.0), "schema"),
    ("files not a list", lambda i: i.update(files={}), "files is not a list"),
    ("file not an object", lambda i: i["files"].append("x"), "not an object"),
    (
        "float bytes",
        lambda i: _plain_entry(i).update(bytes=float(_plain_entry(i)["bytes"])),
        "bytes",
    ),
    ("unknown file kind", lambda i: _plain_entry(i).update(kind="blob"), "kind"),
    ("missing file kind", lambda i: _plain_entry(i).pop("kind"), "keys"),
    ("extra file key", lambda i: _plain_entry(i).update(extra=1), "keys"),
    (
        "members not a list",
        lambda i: _zip_entry(i).update(members="x"),
        "members is not a list",
    ),
    ("member not an object", lambda i: _zip_entry(i)["members"].append("x"), "member"),
    (
        "member without path",
        lambda i: _zip_entry(i)["members"][0].pop("path"),
        "member",
    ),
    (
        "member with a non-text path",
        lambda i: _zip_entry(i)["members"][0].update(path=3),
        "member",
    ),
    (
        "members out of order",
        lambda i: _zip_entry(i)["members"].reverse(),
        "not sorted",
    ),
    (
        "unknown member kind",
        lambda i: _zip_entry(i)["members"][0].update(kind="blob"),
        "kind",
    ),
    ("extra member key", lambda i: _zip_entry(i)["members"][0].update(extra=1), "keys"),
]


@pytest.mark.parametrize(
    ("change", "named"),
    [(c, n) for _, c, n in MALFORMED_INVENTORIES],
    ids=[name for name, _, _ in MALFORMED_INVENTORIES],
)
def test_a_malformed_inventory_is_reported_not_raised(committed, change, named):
    manifest, texts, _ = committed
    inventory = json.loads(texts["demo"])
    assert len(_zip_entry(inventory)["members"]) >= 2
    change(inventory)
    problems = inv.consistency_problems(
        {"demo": inv.dumps(inventory)}, manifest, ["demo", "gone"]
    )
    assert problems and any(named in problem for problem in problems), problems


def test_files_are_listed_by_name_whatever_the_manifest_order(demo):
    source, source_dir, scratch = demo
    entries = [_entry(path) for path in sorted(source_dir.iterdir())]
    assert len(entries) >= 2
    backwards = _manifest([_record("demo", "dataset", entries[::-1])])["demo"]
    assert [item.name for item in backwards.files] == [
        entry["name"] for entry in entries[::-1]
    ]
    built = inv.build_inventory(backwards, source_dir, scratch)
    assert [entry["name"] for entry in built["files"]] == [
        entry["name"] for entry in entries
    ]
    assert inv.dumps(built) == inv.dumps(
        inv.build_inventory(source, source_dir, scratch)
    )


@pytest.mark.parametrize("source_id", ["con", "../up", "Bad-Id", "a/b", ""])
def test_inventories_are_read_and_written_only_under_a_plain_id(tmp_path, source_id):
    inventory = {"schema": 1, "tool": inv.TOOL, "source_id": source_id, "files": []}
    with pytest.raises(ValueError, match="source id"):
        inv.write_inventory(inventory, tmp_path / "out")
    with pytest.raises(ValueError, match="source id"):
        inv.load_inventory(source_id, tmp_path / "out")
    assert _listing(tmp_path) in ([], ["out"])


def test_an_inventory_is_written_as_bytes(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("text mode would translate line endings on Windows")

    monkeypatch.setattr(Path, "write_text", refuse)
    inventory = {"schema": 1, "tool": inv.TOOL, "source_id": "demo", "files": []}
    path = inv.write_inventory(inventory, tmp_path)
    assert path.read_bytes() == inv.dumps(inventory).encode("utf-8")


def test_the_rebuild_reports_what_it_cannot_build(committed, tmp_path, monkeypatch):
    manifest, texts, source_dir = committed
    root = source_dir.parent
    stray = {**texts, "stray": texts["demo"]}
    problems, rebuilt = inv.rebuild_problems(stray, manifest, root, tmp_path / "s")
    assert rebuilt == 1
    assert len(problems) == 1 and "stray" in problems[0]
    assert "no manifest source" in problems[0]

    def unreadable(source, directory, scratch):
        raise PermissionError("made-up refusal")

    monkeypatch.setattr(inv, "build_inventory", unreadable)
    problems, rebuilt = inv.rebuild_problems(texts, manifest, root, tmp_path / "s")
    assert rebuilt == 0 and problems == ["source demo: made-up refusal"]


HEX = "0123456789abcdef0123456789abcdef01234567"


def _fake_clone(tmp_path: Path, head: str, **refs: str) -> Path:
    git_dir = tmp_path / "clone" / ".git"
    git_dir.mkdir(parents=True)
    (git_dir / "HEAD").write_text(head + "\n", encoding="utf-8")
    for name, content in refs.items():
        path = git_dir / name.replace("__", "/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return git_dir.parent


def test_git_head_is_followed_only_to_a_commit_inside_the_clone(tmp_path):
    (tmp_path / "outside").write_text(HEX + "\n", encoding="utf-8")
    good = _fake_clone(
        tmp_path / "a", "ref: refs/heads/main", refs__heads__main=HEX + "\n"
    )
    assert inv.read_git_head(good) == HEX
    assert inv.read_git_head(_fake_clone(tmp_path / "b", HEX)) == HEX
    # A ref that climbs out of .git to a file that does hold a commit id.
    climbing = _fake_clone(
        tmp_path / "c", "ref: refs/heads/../../../outside", refs__heads__main=HEX
    )
    (climbing / "outside").write_text(HEX + "\n", encoding="utf-8")
    assert (
        climbing / ".git" / "refs" / "heads" / ".." / ".." / ".." / "outside"
    ).is_file()
    backslashed = _fake_clone(
        tmp_path / "i", "ref: refs/heads\\..\\..\\..\\outside", refs__heads__main=HEX
    )
    (backslashed / "outside").write_text(HEX + "\n", encoding="utf-8")
    bad = [
        climbing,
        backslashed,
        _fake_clone(tmp_path / "d", "ref: " + (tmp_path / "outside").as_posix()),
        _fake_clone(tmp_path / "e", "ref: config", config=HEX + "\n"),
        _fake_clone(
            tmp_path / "f", "ref: refs/heads/main", refs__heads__main="secret text\n"
        ),
        _fake_clone(tmp_path / "g", "not a commit"),
        _fake_clone(tmp_path / "h", HEX.upper()),
    ]
    for clone_dir in bad:
        with pytest.raises(ValueError) as caught:
            inv.read_git_head(clone_dir)
        assert "secret" not in str(caught.value), clone_dir


def test_git_head_is_found_among_several_packed_refs(tmp_path):
    other = "f" * 40
    packed = (
        "# pack-refs with: peeled fully-peeled sorted\n"
        f"{other} refs/heads/other\n{HEX} refs/heads/main\n{other} refs/tags/v1\n"
    )
    clone_dir = _fake_clone(tmp_path, "ref: refs/heads/main", **{"packed-refs": packed})
    assert inv.read_git_head(clone_dir) == HEX
    missing = _fake_clone(
        tmp_path / "x", "ref: refs/heads/gone", **{"packed-refs": packed}
    )
    with pytest.raises(ValueError, match="refs/heads/gone"):
        inv.read_git_head(missing)


def test_a_paper_inventory_holds_identities_only(tmp_path):
    source_dir = tmp_path / "paper"
    source_dir.mkdir()
    (source_dir / "main.pdf").write_bytes(b"%PDF-1.7\n%synthetic\n")
    manifest = _manifest([_record("paper", "paper", [_entry(source_dir / "main.pdf")])])
    built = inv.build_inventory(manifest["paper"], source_dir, tmp_path / "scratch")
    assert (
        inv.consistency_problems({"paper": inv.dumps(built)}, manifest, ["paper"]) == []
    )
    built["files"][0]["nodes"] = []
    problems = inv.consistency_problems(
        {"paper": inv.dumps(built)}, manifest, ["paper"]
    )
    assert len(problems) == 1 and "paper file" in problems[0]


def test_the_committed_inventories_are_consistent():
    manifest = sources.load_sources()
    problems = inv.consistency_problems(
        inv.inventory_texts(), manifest, EXPECTED_SOURCE_IDS
    )
    assert problems == []


def test_the_rebuild_reports_a_missing_source_directory(committed, tmp_path):
    manifest, texts, source_dir = committed
    root = source_dir.parent
    problems, rebuilt = inv.rebuild_problems(texts, manifest, root, tmp_path / "s1")
    assert (problems, rebuilt) == ([], 1)
    changed = {"demo": texts["demo"].replace("float64", "float32")}
    problems, rebuilt = inv.rebuild_problems(changed, manifest, root, tmp_path / "s2")
    assert rebuilt == 1 and len(problems) == 1 and "differs" in problems[0]
    shutil.rmtree(source_dir)
    problems, rebuilt = inv.rebuild_problems(texts, manifest, root, tmp_path / "s3")
    assert rebuilt == 0
    assert len(problems) == 1 and "demo" in problems[0] and "missing" in problems[0]


def test_the_committed_inventories_rebuild_from_the_data(fly_data_root, tmp_path):
    manifest = sources.load_sources()
    texts = inv.inventory_texts()
    problems, rebuilt = inv.rebuild_problems(
        texts, manifest, fly_data_root, tmp_path / "scratch"
    )
    report = f"{rebuilt} of {len(texts)} committed inventories rebuilt"
    print(report)
    assert problems == [], f"{report}: {problems}"
    assert rebuilt == len(texts), report


def test_every_git_source_is_at_its_commit(fly_data_root):
    manifest = sources.load_sources()
    problems = []
    for source in manifest.values():
        if source.kind == "git":
            problems += inv.check_git_head(source, fly_data_root / source.id)
    assert problems == []


# ----------------------------------------------------------------------------------------------
# Inventories can be queried and regenerated
# ----------------------------------------------------------------------------------------------


def test_fields_are_found_where_they_are():
    def described(*node_paths):
        return {"nodes": [{"path": path, "node": "dataset"} for path in node_paths]}

    inventory = {
        "files": [
            {
                "name": "data.zip",
                "kind": "zip",
                "members": [
                    {"path": "runs/a.mat", **described("/a")},
                    {"path": "runs/b.mat", **described("/b")},
                ],
            },
            {"name": "main.h5", "kind": "hdf5", **described("/", "/g", "/g/x")},
        ]
    }
    assert inv.has_field(inventory, "main.h5", "/g/x")
    assert not inv.has_field(inventory, "main.h5", "/g/missing")
    assert inv.has_field(inventory, "data.zip", "/a", member="runs/a.mat")
    assert not inv.has_field(inventory, "data.zip", "/a")
    assert not inv.has_field(inventory, "data.zip", "/a", member="runs/b.mat")
    assert not inv.has_field(inventory, "data.zip", "/a", member="runs/c.mat")
    assert not inv.has_field(inventory, "main.h5", "/g/x", member="runs/a.mat")
    assert not inv.has_field(inventory, "other.h5", "/g/x")


def _corrupt_zip_source(tmp_path: Path) -> tuple[sources.Manifest, Path]:
    source_dir = tmp_path / "data" / "broken"
    source_dir.mkdir(parents=True)
    _zip(source_dir / "bundle.zip", [("a.txt", b"SECOND MEMBER")])
    data = (source_dir / "bundle.zip").read_bytes()
    (source_dir / "bundle.zip").write_bytes(data.replace(b"SECOND", b"SECONX"))
    assert inv.identify(source_dir / "bundle.zip") == "zip"
    files = [_entry(source_dir / "bundle.zip")]
    return _manifest([_record("broken", "dataset", files)]), source_dir


def test_a_corrupt_archive_is_named_not_raised_as_a_zip_error(tmp_path):
    manifest, source_dir = _corrupt_zip_source(tmp_path)
    with pytest.raises(ValueError, match="file 'bundle.zip': .*corrupt"):
        inv.build_inventory(manifest["broken"], source_dir, tmp_path / "scratch")
    assert _listing(tmp_path / "scratch") == []
    problems, rebuilt = inv.rebuild_problems(
        {"broken": "{}"}, manifest, source_dir.parent, tmp_path / "scratch"
    )
    assert rebuilt == 0
    assert len(problems) == 1 and "broken" in problems[0] and "corrupt" in problems[0]


@pytest.fixture
def cli(tmp_path, monkeypatch, no_repo_above):
    """A synthetic manifest and data root, with the committed paths patched to ``tmp_path``."""
    root = tmp_path / "root"
    for source_id in ("alpha", "beta"):
        (root / source_id).mkdir(parents=True)
        (root / source_id / "notes.txt").write_bytes(f"notes of {source_id}\n".encode())
    records = [
        _record(source_id, "dataset", [_entry(root / source_id / "notes.txt")])
        for source_id in ("alpha", "beta")
    ]
    manifest_path = tmp_path / "sources.json"
    document = {"schema": 1, "sources": records, "not_obtained": []}
    manifest_path.write_text(json.dumps(document), encoding="utf-8", newline="\n")
    monkeypatch.setattr(sources, "MANIFEST_PATH", manifest_path)
    monkeypatch.setattr(inv, "INVENTORY_DIR", tmp_path / "inventory")
    monkeypatch.setenv("FLY_DATA_ROOT", str(root))
    return root, tmp_path / "inventory"


def test_the_command_line_names_what_is_missing(cli, monkeypatch, capsys):
    root, out = cli
    monkeypatch.delenv("FLY_DATA_ROOT")
    assert inv.main(["--all"]) != 0
    assert "FLY_DATA_ROOT" in capsys.readouterr().err
    monkeypatch.setenv("FLY_DATA_ROOT", str(root))
    assert inv.main(["alpha", "nosuch"]) != 0
    assert "nosuch" in capsys.readouterr().err
    shutil.rmtree(root / "beta")
    assert inv.main(["--all"]) != 0
    assert str(root / "beta") in capsys.readouterr().err
    assert not out.exists()


def test_the_command_line_writes_inventories(cli, capsys):
    root, out = cli
    assert inv.main(["--all"]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["alpha.json", "beta.json"]
    for source_id in ("alpha", "beta"):
        loaded = inv.load_inventory(source_id)
        assert loaded["source_id"] == source_id
        assert loaded["files"][0]["kind"] == "text"
        assert (out / f"{source_id}.json").read_bytes() == inv.dumps(loaded).encode(
            "utf-8"
        )
    manifest = sources.load_sources()
    assert (
        inv.consistency_problems(inv.inventory_texts(), manifest, ["alpha", "beta"])
        == []
    )
    shutil.rmtree(out)
    assert inv.main(["beta"]) == 0
    assert [p.name for p in out.iterdir()] == ["beta.json"]


def test_the_command_line_reports_a_corrupt_archive(cli, capsys):
    root, out = cli
    _zip(root / "beta" / "notes.txt", [("a.txt", b"SECOND MEMBER")])
    data = (root / "beta" / "notes.txt").read_bytes().replace(b"SECOND", b"SECONX")
    (root / "beta" / "notes.txt").write_bytes(data)
    records = [
        _record(source_id, "dataset", [_entry(root / source_id / "notes.txt")])
        for source_id in ("alpha", "beta")
    ]
    document = {"schema": 1, "sources": records, "not_obtained": []}
    sources.MANIFEST_PATH.write_text(json.dumps(document), encoding="utf-8")
    assert inv.main(["--all"]) == 1
    error = capsys.readouterr().err
    assert error.startswith("error: ") and "notes.txt" in error and "corrupt" in error
    assert not out.exists()


def test_the_command_line_writes_nothing_when_one_inventory_cannot_be_written(
    cli, monkeypatch, capsys
):
    root, out = cli
    real = inv.build_inventory

    def build(source, source_dir, scratch):
        inventory = real(source, source_dir, scratch)
        if source.id == "beta":
            inventory["files"][0]["nodes"][0]["attrs"]["first_line"] = "\udcb5m"
        return inventory

    monkeypatch.setattr(inv, "build_inventory", build)
    assert inv.main(["--all"]) == 1
    error = capsys.readouterr().err
    assert error.startswith("error: ") and "beta" in error
    assert not out.exists()


def test_the_command_line_needs_ids_or_all(cli):
    with pytest.raises(SystemExit) as caught:
        inv.main([])
    assert caught.value.code != 0
    with pytest.raises(SystemExit):
        inv.main(["--all", "alpha"])


def test_the_module_runs_isolated(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "FLY_DATA_ROOT"}
    done = subprocess.run(
        [sys.executable, "-I", "-m", "mosquito_cfd.fly.inventory", "--all"],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
        env=env,
    )
    assert done.returncode == 1
    assert "FLY_DATA_ROOT" in done.stderr


_FUZZ_VALUES = (None, [], {}, "x", 5, True, [None], {"a": None}, 1.5)


def _fuzzed(document, replace):
    """Yield copies of ``document`` with one place replaced or deleted."""

    def walk(node, path):
        if isinstance(node, dict):
            for key in node:
                yield (*path, key)
                yield from walk(node[key], (*path, key))
        elif isinstance(node, list):
            for index, item in enumerate(node):
                yield (*path, index)
                yield from walk(item, (*path, index))

    for place in list(walk(document, ())):
        for value in (*replace, "<delete>"):
            copy = json.loads(json.dumps(document))
            parent = copy
            for step in place[:-1]:
                parent = parent[step]
            if value == "<delete>":
                del parent[place[-1]]
            else:
                parent[place[-1]] = value
            yield place, value, copy


def test_no_malformed_inventory_raises(committed):
    manifest, texts, _ = committed
    document = json.loads(texts["demo"])
    count = 0
    for place, value, changed in _fuzzed(document, _FUZZ_VALUES):
        try:
            problems = inv.inventory_problems("demo", inv.dumps(changed), manifest)
        except Exception as error:
            pytest.fail(f"{place} = {value!r} raised {type(error).__name__}: {error}")
        assert isinstance(problems, list), (place, value)
        count += 1
    assert count > 500


def test_no_malformed_paper_inventory_raises(tmp_path):
    (tmp_path / "paper.pdf").write_bytes(b"%PDF-1.4 demo")
    source_dir = tmp_path
    manifest = _manifest([_record("demo", "paper", [_entry(tmp_path / "paper.pdf")])])
    built = inv.build_inventory(manifest["demo"], source_dir, tmp_path / "scratch")
    assert inv.inventory_problems("demo", inv.dumps(built), manifest) == []
    for place, value, changed in _fuzzed(built, _FUZZ_VALUES):
        try:
            inv.inventory_problems("demo", inv.dumps(changed), manifest)
        except Exception as error:
            pytest.fail(f"{place} = {value!r} raised {type(error).__name__}: {error}")
    for kind in (None, "nonsense", 5):
        changed = json.loads(json.dumps(built))
        changed["files"][0]["kind"] = kind
        problems = inv.inventory_problems("demo", inv.dumps(changed), manifest)
        assert len(problems) == 1 and "kind" in problems[0], kind


@pytest.mark.parametrize(
    ("change", "word"),
    [
        ({"link": None}, "link"),
        ({"link": 5}, "link"),
        ({"attrs": 5}, "attrs"),
        ({"attrs": {"units": None}}, "attrs"),
        ({"attrs": {"units": ["m"]}}, "attrs"),
        ({"dtype": None}, "dtype"),
        ({"dtype": 5}, "dtype"),
        ({"path": 1}, "path"),
        ({"path": ["a"]}, "path"),
    ],
)
def test_a_node_field_of_the_wrong_type_is_reported(change, word):
    nodes = [{**_node("/a"), "attrs": {"units": "m"}}, {**_node("/b"), **change}]
    problems = inv.node_problems(nodes, "demo")
    assert problems and all(word in p for p in problems), problems
    assert inv.node_problems(nodes[:1], "demo") == []
    link = {"path": "/c", "node": "link", "link": "hard:/a"}
    assert inv.node_problems([nodes[0], link], "demo") == []


def test_an_inventory_that_is_not_an_object_is_reported(committed):
    manifest, _, _ = committed
    for text in ("[]\n", '"demo"\n', "5\n"):
        problems = inv.inventory_problems("demo", text, manifest)
        assert problems == ["inventory demo: not an object"]


def test_members_are_carried_only_by_a_zip(committed):
    manifest, texts, _ = committed
    document = json.loads(texts["demo"])
    entry = next(e for e in document["files"] if "members" in e)
    entry["kind"] = "hdf5"
    problems = inv.inventory_problems("demo", inv.dumps(document), manifest)
    assert len(problems) == 1 and "archive" in problems[0]


def test_git_head_must_be_exactly_a_commit_id(tmp_path):
    packed = "secret refs/heads/main\n"
    bad = [
        _fake_clone(tmp_path / "a", HEX + "0"),
        _fake_clone(tmp_path / "b", HEX + " trailing"),
        _fake_clone(tmp_path / "c", "ref: refs/heads/main", **{"packed-refs": packed}),
        _fake_clone(
            tmp_path / "d",
            "ref: refs/heads/main",
            **{"packed-refs": f"{HEX}0 refs/heads/main\n"},
        ),
    ]
    for clone_dir in bad:
        with pytest.raises(ValueError, match="40-character commit") as caught:
            inv.read_git_head(clone_dir)
        assert "secret" not in str(caught.value)


def test_a_work_tree_whose_git_is_a_file_is_named_as_such(tmp_path):
    (tmp_path / "wt").mkdir()
    (tmp_path / "wt" / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"\.git .*is a file"):
        inv.read_git_head(tmp_path / "wt")
    with pytest.raises(ValueError, match="no clone at"):
        inv.read_git_head(tmp_path / "absent")


def test_a_failed_write_leaves_no_inventory_behind(cli, monkeypatch, capsys):
    _, out = cli
    real = Path.write_bytes
    seen = []

    def failing(self, data):
        seen.append(self.name)
        if len(seen) == 2:
            raise PermissionError("disk refused")
        return real(self, data)

    monkeypatch.setattr(Path, "write_bytes", failing)
    assert inv.main(["--all"]) == 1
    assert "disk refused" in capsys.readouterr().err
    assert len(seen) == 2
    assert not out.exists() or _listing(out) == []
    monkeypatch.setattr(Path, "write_bytes", real)
    assert inv.main(["--all"]) == 0
    assert _listing(out) == ["alpha.json", "beta.json"]


def test_a_source_named_twice_is_written_once(cli, capsys):
    _, out = cli
    assert inv.main(["alpha", "alpha", "beta"]) == 0
    assert capsys.readouterr().err == ""
    assert _listing(out) == ["alpha.json", "beta.json"]


def test_two_inventories_of_one_source_are_refused_before_any_write(tmp_path):
    one = {"schema": inv.SCHEMA, "tool": inv.TOOL, "source_id": "demo", "files": []}
    other = {**one, "source_id": "other"}
    with pytest.raises(ValueError, match="'demo' .*twice"):
        inv.write_inventories([other, one, one], tmp_path / "out")
    assert not (tmp_path / "out").exists()


# ----------------------------------------------------------------------------------------------
# Repeated siblings are grouped into one node
# ----------------------------------------------------------------------------------------------


def _ds(path, shape, lo, hi, *, nan=0, inf=0, dtype="float64", attrs=None, **extra):
    node = {
        "path": path,
        "node": "dataset",
        "dtype": dtype,
        "shape": list(shape),
        "stats": {"min": lo, "max": hi, "nan": nan, "inf": inf},
        **extra,
    }
    if attrs is not None:
        node["attrs"] = dict(attrs)
    return node


def _grp(path):
    return {"path": path, "node": "group"}


def _paths(nodes):
    return [node["path"] for node in nodes]


def _by_path(nodes):
    return {node["path"]: node for node in nodes}


def test_numbered_siblings_with_one_layout_become_one_node():
    nodes = [
        _grp("/"),
        _ds("/note", [1], "4", "4"),
        _grp("/run_1"),
        _ds("/run_1/t", [5], "0.5", "2", nan=1, step_min="0.25", step_max="0.5"),
        _grp("/run_10"),
        _ds("/run_10/t", [5], "-1", "1.5", inf=2, step_min="0.125", step_max="0.25"),
        _grp("/run_2"),
        _ds("/run_2/t", [7], "0", "3", nan=4, step_min="0.5", step_max="0.75"),
    ]
    grouped = inv.group_repeats(nodes)
    assert _paths(grouped) == ["/", "/note", "/run_<n>", "/run_<n>/t"]
    run = _by_path(grouped)["/run_<n>"]
    assert run["repeat"] == {
        "count": 3,
        "first": "run_1",
        "last": "run_2",
        "slots": [["1", "2", "10"]],
    }
    t = _by_path(grouped)["/run_<n>/t"]
    assert "shape" not in t
    assert t["shape_min"] == [5]
    assert t["shape_max"] == [7]
    assert t["stats"] == {"min": "-1", "max": "3", "nan": 5, "inf": 2}
    assert t["step_min"] == "0.125"
    assert t["step_max"] == "0.75"
    # Only a grouped node (a pattern name) carries repeat; t keeps its own name.
    assert "repeat" not in t
    assert inv.node_problems(grouped, "grouped") == []


def test_equal_shapes_stay_a_shape_and_unshared_steps_are_dropped():
    nodes = [_grp("/")] + [
        _ds(
            f"/v{k}",
            [4],
            "0",
            str(k),
            **({"step_min": "1", "step_max": "1"} if k else {}),
        )
        for k in range(3)
    ]
    grouped = inv.group_repeats(nodes)
    v = _by_path(grouped)["/v<n>"]
    assert v["shape"] == [4]
    assert "shape_min" not in v and "shape_max" not in v
    assert "step_min" not in v and "step_max" not in v


def test_none_statistics_merge_with_finite_ones():
    nodes = [_grp("/")] + [
        _ds("/a1", [2], "none", "none", nan=2),
        _ds("/a2", [2], "1", "2"),
        _ds("/a3", [2], "none", "none", nan=2),
    ]
    stats = _by_path(inv.group_repeats(nodes))["/a<n>"]["stats"]
    assert stats == {"min": "1", "max": "2", "nan": 4, "inf": 0}
    all_none = [_grp("/")] + [_ds(f"/b{k}", [2], "none", "none") for k in range(3)]
    stats = _by_path(inv.group_repeats(all_none))["/b<n>"]["stats"]
    assert stats["min"] == "none" and stats["max"] == "none"


def _three(make):
    return [_grp("/")] + [node for k in (1, 2, 3) for node in make(k)]


TOO_FEW_OR_DIFFERENT = {
    "two siblings": [_grp("/")]
    + [
        node
        for k in (1, 2)
        for node in (_grp(f"/g{k}"), _ds(f"/g{k}/x", [3], "0", "1"))
    ],
    "dtype differs": _three(
        lambda k: (
            _grp(f"/g{k}"),
            _ds(f"/g{k}/x", [3], "0", "1", dtype="float64" if k < 3 else "int32"),
        )
    ),
    "number of axes differs": _three(
        lambda k: (_grp(f"/g{k}"), _ds(f"/g{k}/x", [3] if k < 3 else [3, 1], "0", "1"))
    ),
    "unit attribute name differs": _three(
        lambda k: (
            _grp(f"/g{k}"),
            _ds(f"/g{k}/x", [3], "0", "1", attrs={"units" if k < 3 else "unit": "m"}),
        )
    ),
    "unit attribute value differs": _three(
        lambda k: (
            _grp(f"/g{k}"),
            _ds(f"/g{k}/x", [3], "0", "1", attrs={"units": "s" if k < 3 else "ms"}),
        )
    ),
    "cell elements differ": _three(
        lambda k: (
            {"path": f"/c{k}", "node": "cell", "shape": [1, 1]},
            _ds(f"/c{k}{{0}}", [3], "0", "1", dtype="float64" if k < 3 else "int32"),
        )
    ),
    "unreadable errors differ": [_grp("/")]
    + [
        {"path": f"/u{k}", "node": "unreadable", "error": error}
        for k, error in ((1, "OSError"), (2, "KeyError"), (3, "ValueError"))
    ],
    "member bytes differ": [_grp("/")]
    + [{"path": f"/arr_{k}", "node": "member", "bytes": 10 * k} for k in (1, 2, 3)],
    "no digit in the names": [_grp("/")]
    + [_ds(f"/{name}", [3], "0", "1") for name in ("alpha", "beta", "gamma")],
}


@pytest.mark.parametrize(
    "nodes", list(TOO_FEW_OR_DIFFERENT.values()), ids=list(TOO_FEW_OR_DIFFERENT)
)
def test_too_few_or_different_siblings_are_left_alone(nodes):
    assert inv.group_repeats(json.loads(json.dumps(nodes))) == nodes


def test_nested_repeats_are_grouped_from_the_bottom_up():
    nodes = [_grp("/")]
    for s, movies in ((1, 3), (2, 4), (3, 5)):
        nodes.append(_grp(f"/s_{s}"))
        for m in range(1, movies + 1):
            nodes += [_grp(f"/s_{s}/m_{m}"), _ds(f"/s_{s}/m_{m}/x", [m], "0", str(m))]
    nodes.sort(key=lambda node: node["path"])
    grouped = inv.group_repeats(nodes)
    assert _paths(grouped) == ["/", "/s_<n>", "/s_<n>/m_<n>", "/s_<n>/m_<n>/x"]
    by_path = _by_path(grouped)
    assert by_path["/s_<n>"]["repeat"]["count"] == 3
    assert by_path["/s_<n>/m_<n>"]["repeat"]["count"] == 12
    assert by_path["/s_<n>/m_<n>"]["repeat"]["slots"] == [["1", "2", "3", "4", "5"]]
    assert by_path["/s_<n>/m_<n>/x"]["shape_min"] == [1]
    assert by_path["/s_<n>/m_<n>/x"]["shape_max"] == [5]


def _variant_paths(grouped, pattern_path):
    """Map each dtype to the suffixed path of the grouped node holding it."""
    return {
        node["dtype"]: node["path"]
        for node in grouped
        if node["path"].startswith(pattern_path + "~")
    }


def test_buckets_that_share_a_pattern_are_numbered_by_key():
    nodes = (
        [_grp("/")]
        + [_ds(f"/a{k}", [2], "0", "1") for k in (1, 2, 3)]
        + [_ds(f"/a{k}", [2], "0", "1", dtype="int32") for k in (4, 5, 6)]
        + [_ds(f"/a{k}", [2], "0", "1", dtype="uint8") for k in (7, 8)]
    )
    grouped = inv.group_repeats(json.loads(json.dumps(nodes)))
    by_path = _by_path(grouped)
    # The two buckets of three are grouped and told apart by ~1 and ~2; the bucket of two
    # (a7, a8) keeps its literal names; nothing takes the bare pattern path.
    assert _paths(grouped) == ["/", "/a7", "/a8", "/a<n>~1", "/a<n>~2"]
    first, second = by_path["/a<n>~1"], by_path["/a<n>~2"]
    assert {first["dtype"], second["dtype"]} == {"float64", "int32"}
    float_node = first if first["dtype"] == "float64" else second
    int_node = second if float_node is first else first
    assert float_node["repeat"] == {
        "count": 3,
        "first": "a1",
        "last": "a3",
        "slots": [["1", "2", "3"]],
    }
    assert int_node["repeat"]["slots"] == [["4", "5", "6"]]
    # The numbering follows the keys, not the names: renumbering the members keeps it.
    swapped = (
        [_grp("/")]
        + [_ds(f"/a{k}", [2], "0", "1", dtype="int32") for k in (1, 2, 3)]
        + [_ds(f"/a{k}", [2], "0", "1") for k in (4, 5, 6)]
    )
    assert _variant_paths(inv.group_repeats(swapped), "/a<n>") == _variant_paths(
        grouped, "/a<n>"
    )
    assert inv.node_problems(grouped, "grouped") == []


def test_numbered_buckets_merge_across_parents():
    # Each session holds float64 frames f1..f3 and int32 frames f4..f6; the sessions group
    # because the numbering of their buckets is the same in every session.
    nodes = [_grp("/")]
    for s in (1, 2, 3):
        nodes.append(_grp(f"/s{s}"))
        nodes += [_ds(f"/s{s}/f{k}", [2], "0", "1") for k in (1, 2, 3)]
        nodes += [_ds(f"/s{s}/f{k}", [2], "0", "1", dtype="int32") for k in (4, 5, 6)]
    nodes.sort(key=lambda node: node["path"])
    grouped = inv.group_repeats(nodes)
    assert _paths(grouped) == ["/", "/s<n>", "/s<n>/f<n>~1", "/s<n>/f<n>~2"]
    assert _by_path(grouped)["/s<n>/f<n>~1"]["repeat"]["count"] == 9


def test_a_numbered_path_that_is_already_a_siblings_name_is_not_used():
    nodes = (
        [_grp("/")]
        + [_ds(f"/a{k}", [2], "0", "1") for k in (1, 2, 3)]
        + [_ds(f"/a{k}", [2], "0", "1", dtype="int32") for k in (4, 5, 6)]
        + [_ds("/a<n>~2", [2], "0", "1")]
    )
    nodes.sort(key=lambda node: node["path"])
    assert inv.group_repeats(json.loads(json.dumps(nodes))) == nodes


def test_a_cell_is_grouped_with_its_elements():
    nodes = [_grp("/")]
    for k in (1, 2, 3):
        nodes += [
            {"path": f"/c{k}", "node": "cell", "shape": [1, 1]},
            _ds(f"/c{k}{{0}}", [k], "0", str(k)),
            _ds(f"/c{k}{{0}}{{0}}/v", [2], "0", "1"),
        ]
    nodes.sort(key=lambda node: node["path"])
    grouped = inv.group_repeats(json.loads(json.dumps(nodes)))
    assert _paths(grouped) == ["/", "/c<n>", "/c<n>{0}", "/c<n>{0}{0}/v"]
    assert _by_path(grouped)["/c<n>"]["repeat"]["count"] == 3
    assert _by_path(grouped)["/c<n>{0}"]["shape_max"] == [3]
    assert inv.node_problems(grouped, "grouped") == []


@pytest.mark.parametrize(
    "paths",
    [["/", "/a", "/a"], ["/", "a"], ["/", "/a/", "/b"]],
    ids=["duplicate", "relative", "trailing slash"],
)
def test_grouping_refuses_paths_it_cannot_place(paths):
    with pytest.raises(ValueError, match="path"):
        inv.group_repeats([_ds(path, [1], "0", "1") for path in paths])


def test_many_slot_values_are_summarised():
    nodes = [_grp("/")] + [_ds(f"/r{k:03d}", [2], "0", "1") for k in range(5, 45)]
    slots = _by_path(inv.group_repeats(nodes))["/r<n>"]["repeat"]["slots"]
    assert inv.MAX_SLOT_VALUES == 32
    assert slots == [{"distinct": 40, "min": "005", "max": "044"}]


def test_slot_values_keep_leading_zeros_and_sort_by_value():
    nodes = [_grp("/")] + [_ds(f"/p{k}_q", [2], "0", "1") for k in ("010", "9", "01")]
    repeat = _by_path(inv.group_repeats(nodes))["/p<n>_q"]["repeat"]
    assert repeat["slots"] == [["01", "9", "010"]]
    assert (repeat["first"], repeat["last"]) == ("p010_q", "p9_q")


def test_a_pattern_that_is_already_a_siblings_name_is_not_used():
    nodes = [_grp("/")] + [_ds(f"/a{k}", [2], "0", "1") for k in (1, 2, 3)]
    nodes.append(_ds("/a<n>", [2], "0", "1"))
    nodes.sort(key=lambda node: node["path"])
    assert inv.group_repeats(json.loads(json.dumps(nodes))) == nodes


def test_attributes_that_differ_are_dropped_and_those_that_agree_are_kept():
    nodes = [_grp("/")] + [
        _ds(f"/c{k}", [2], "0", "1", attrs={"units": "furlong", "label": f"case {k}"})
        for k in (1, 2, 3)
    ]
    assert _by_path(inv.group_repeats(nodes))["/c<n>"]["attrs"] == {"units": "furlong"}
    differing = [_grp("/")] + [
        _ds(f"/d{k}", [2], "0", "1", attrs={"label": f"case {k}"}) for k in (1, 2, 3)
    ]
    assert "attrs" not in _by_path(inv.group_repeats(differing))["/d<n>"]


def test_grouping_does_not_depend_on_input_order():
    nodes = [_grp("/")]
    for s in (1, 2, 3, 11):
        nodes += [_grp(f"/s{s}"), _ds(f"/s{s}/x", [s], str(-s), str(s), nan=s)]
    nodes.sort(key=lambda node: node["path"])
    forward = inv.group_repeats(json.loads(json.dumps(nodes)))
    backward = inv.group_repeats(json.loads(json.dumps(nodes[::-1])))
    assert forward == backward
    assert inv.GROUP_MIN == 3


def test_grouping_does_not_change_its_input():
    nodes = [_grp("/")] + [_ds(f"/a{k}", [k], "0", "1") for k in (1, 2, 3)]
    before = json.loads(json.dumps(nodes))
    inv.group_repeats(nodes)
    assert nodes == before


def test_build_inventory_groups_before_signing(tmp_path):
    source_dir = tmp_path / "root" / "grouped"
    source_dir.mkdir(parents=True)
    with h5py.File(source_dir / "runs.h5", "w") as handle:
        for k, length in ((1, 4), (2, 6), (3, 5)):
            handle.create_dataset(f"run_{k}/t", data=np.arange(float(length)))
    scratch = tmp_path / "scratch"
    inventory = inv.build_inventory(_source(source_dir), source_dir, scratch)
    entry = inventory["files"][0]
    assert _paths(entry["nodes"]) == ["/", "/run_<n>", "/run_<n>/t"]
    assert entry["structure"] == inv.structure_signature(entry["nodes"])
    t = _by_path(entry["nodes"])["/run_<n>/t"]
    assert (t["shape_min"], t["shape_max"]) == ([4], [6])
    assert inv.has_field(inventory, "runs.h5", "/run_<n>/t")
    assert not inv.has_field(inventory, "runs.h5", "/run_1/t")


def test_a_grouped_signature_counts_axes_from_shape_min():
    plain = [_grp("/"), _ds("/x", [3, 2], "0", "1")]
    grouped = [
        _grp("/"),
        {**_ds("/x", [3, 2], "0", "1"), "shape_min": [1, 2], "shape_max": [3, 2]},
    ]
    del grouped[1]["shape"]
    assert inv.structure_signature(plain) == inv.structure_signature(grouped)


def test_the_command_line_writes_full_inventories_beside_the_data(cli, monkeypatch):
    root, out = cli
    with h5py.File(root / "alpha" / "runs.h5", "w") as handle:
        for k in (1, 2, 3):
            handle.create_dataset(f"run_{k}/t", data=np.arange(float(k + 2)))
    (root / "alpha" / "notes.txt").unlink()
    records = [
        _record("alpha", "dataset", [_entry(root / "alpha" / "runs.h5")]),
        _record("beta", "dataset", [_entry(root / "beta" / "notes.txt")]),
    ]
    document = {"schema": 1, "sources": records, "not_obtained": []}
    sources.MANIFEST_PATH.write_text(
        json.dumps(document), encoding="utf-8", newline="\n"
    )
    assert inv.main(["--all", "--ungrouped"]) == 0
    assert not out.exists()
    full = root / "_inventory_full"
    assert sorted(p.name for p in full.iterdir()) == ["alpha.json", "beta.json"]
    nodes = json.loads((full / "alpha.json").read_text(encoding="utf-8"))["files"][0][
        "nodes"
    ]
    assert _paths(nodes) == [
        "/",
        "/run_1",
        "/run_1/t",
        "/run_2",
        "/run_2/t",
        "/run_3",
        "/run_3/t",
    ]
    assert all("repeat" not in node for node in nodes)
    assert inv.main(["alpha"]) == 0
    grouped = inv.load_inventory("alpha")["files"][0]["nodes"]
    assert _paths(grouped) == ["/", "/run_<n>", "/run_<n>/t"]
