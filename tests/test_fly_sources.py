"""Tests for ``mosquito_cfd.fly.sources`` (add-fly-data-inventory, group 2).

Spec requirements: "The sources manifest records identity, licence and checksums" and
"Downloaded files are verified before use", plus the ``load_sources()`` half of "An absent data
directory fails only on use". Every digest here is computed from synthetic bytes.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mosquito_cfd.fly import paths, sources

CONTENT = b"synthetic bytes, not data\n"
SHA = hashlib.sha256(CONTENT).hexdigest()
MD5 = hashlib.md5(CONTENT).hexdigest()
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def _file(name: str = "a.bin") -> dict:
    return {
        "name": name,
        "bytes": len(CONTENT),
        "sha256": SHA,
        "publisher_checksum": "md5:" + MD5,
        "checksum_note": "",
        "url": "https://example.invalid/a.bin",
    }


def _source(source_id: str = "demo", kind: str = "dataset") -> dict:
    return {
        "id": source_id,
        "kind": kind,
        "citation": "A. Author, a synthetic deposit",
        "doi": "" if kind == "git" else "10.0000/synthetic",
        "licence": "CC-BY-4.0",
        "landing_url": "https://example.invalid/landing",
        "retrieved": "2026-12-08",
        "files": [] if kind == "git" else [_file()],
        "commit": COMMIT if kind == "git" else "",
        "note": "",
    }


def _valid() -> dict:
    return {
        "schema": 1,
        "sources": [_source()],
        "not_obtained": [{"id": "gone", "reason": "behind a login"}],
    }


def _write(tmp_path: Path, document) -> Path:
    path = tmp_path / "sources.json"
    text = document if isinstance(document, str) else json.dumps(document)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _load(tmp_path: Path, document):
    return sources.load_sources(_write(tmp_path, document))


def test_valid_manifest_loads(tmp_path):
    document = _valid()
    document["sources"].append(_source("code", "git"))
    manifest = _load(tmp_path, document)
    assert sorted(manifest) == ["code", "demo"]
    demo = manifest["demo"]
    assert demo.id == "demo"
    assert demo.kind == "dataset"
    assert isinstance(demo.files, tuple)
    assert [f.name for f in demo.files] == ["a.bin"]
    assert demo.files[0].bytes == len(CONTENT)
    assert demo.files[0].sha256 == SHA
    assert manifest["code"].files == ()
    assert manifest["code"].commit == COMMIT
    assert manifest.not_obtained == {"gone": "behind a login"}


def test_committed_manifest_loads():
    manifest = sources.load_sources()
    assert sources.MANIFEST_PATH == paths.REPO_DATA_DIR / "sources.json"
    assert paths.REPO_DATA_DIR.is_dir()
    for source_id, source in manifest.items():
        assert source.id == source_id


def _set(path: tuple, value):
    def change(document: dict) -> None:
        target = document
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return change


S0 = ("sources", 0)
F0 = ("sources", 0, "files", 0)

SINGLE_FIELD_CASES = [
    ("source id Bad-Id", _set(S0 + ("id",), "Bad-Id"), "id"),
    ("kind website", _set(S0 + ("kind",), "website"), "kind"),
    ("date in words", _set(S0 + ("retrieved",), "last week"), "retrieved"),
    ("date without dashes", _set(S0 + ("retrieved",), "20261208"), "retrieved"),
    ("date month 13", _set(S0 + ("retrieved",), "2026-13-01"), "retrieved"),
    ("empty licence", _set(S0 + ("licence",), ""), "licence"),
    ("empty citation", _set(S0 + ("citation",), ""), "citation"),
    ("empty landing url", _set(S0 + ("landing_url",), ""), "landing_url"),
    ("note not text", _set(S0 + ("note",), None), "note"),
    ("sha uppercase", _set(F0 + ("sha256",), SHA.upper()), "sha256"),
    ("sha non-hex", _set(F0 + ("sha256",), "g" + SHA[1:]), "sha256"),
    ("sha short", _set(F0 + ("sha256",), SHA[:-1]), "sha256"),
    ("size negative", _set(F0 + ("bytes",), -1), "bytes"),
    ("size bool", _set(F0 + ("bytes",), True), "bytes"),
    ("size float", _set(F0 + ("bytes",), 1.0), "bytes"),
    ("size text", _set(F0 + ("bytes",), "1"), "bytes"),
    ("name with slash", _set(F0 + ("name",), "a/b.mat"), "name"),
    ("name with backslash", _set(F0 + ("name",), "..\\x"), "name"),
    ("name empty", _set(F0 + ("name",), ""), "name"),
    ("name dot-dot", _set(F0 + ("name",), ".."), "name"),
    ("url ftp", _set(F0 + ("url",), "ftp://x"), "url"),
    (
        "md5 short",
        _set(F0 + ("publisher_checksum",), "md5:" + MD5[:-1]),
        "publisher_checksum",
    ),
    (
        "checksum crc",
        _set(F0 + ("publisher_checksum",), "crc:1234"),
        "publisher_checksum",
    ),
    ("not-obtained Bad-Id", _set(("not_obtained", 0, "id"), "Bad-Id"), "id"),
    ("not-obtained empty reason", _set(("not_obtained", 0, "reason"), ""), "reason"),
]


@pytest.mark.parametrize(
    ("change", "field"),
    [(c, f) for _, c, f in SINGLE_FIELD_CASES],
    ids=[name for name, _, _ in SINGLE_FIELD_CASES],
)
def test_malformed_field_is_refused(tmp_path, change, field):
    document = _valid()
    change(document)
    with pytest.raises(ValueError, match=rf"'{field}'"):
        _load(tmp_path, document)


@pytest.mark.parametrize("commit", ["", COMMIT[:-1], COMMIT.upper(), "g" + COMMIT[1:]])
def test_git_commit_is_forty_hex(tmp_path, commit):
    document = _valid()
    document["sources"] = [_source("code", "git")]
    document["sources"][0]["commit"] = commit
    with pytest.raises(ValueError, match="'commit'"):
        _load(tmp_path, document)


@pytest.mark.parametrize(
    "checksum",
    ["", "md5:" + MD5, "sha1:" + "a" * 40, "sha256:" + SHA],
)
def test_each_publisher_checksum_form_loads(tmp_path, checksum):
    document = _valid()
    document["sources"][0]["files"][0]["publisher_checksum"] = checksum
    document["sources"][0]["files"][0]["checksum_note"] = (
        "none published" if not checksum else ""
    )
    assert _load(tmp_path, document)["demo"].files[0].publisher_checksum == checksum


def _dataset_empty_doi(d):
    d["sources"][0]["doi"] = ""


def _no_checksum_no_note(d):
    d["sources"][0]["files"][0]["publisher_checksum"] = ""


def _git_with_file(d):
    d["sources"] = [_source("code", "git")]
    d["sources"][0]["files"] = [_file()]


def _dataset_without_files(d):
    d["sources"][0]["files"] = []


def _dataset_with_commit(d):
    d["sources"][0]["commit"] = COMMIT


def _git_with_doi_is_fine_but_two_ids(d):
    d["sources"].append(_source("demo", "paper"))


def _two_files_one_name(d):
    d["sources"][0]["files"].append(_file())


def _not_obtained_is_a_source(d):
    d["not_obtained"][0]["id"] = "demo"


def _two_not_obtained_one_id(d):
    d["not_obtained"].append({"id": "gone", "reason": "again"})


TOGETHER_CASES = [
    (_dataset_empty_doi, ["'doi'", "'kind'"]),
    (_no_checksum_no_note, ["'publisher_checksum'", "'checksum_note'"]),
    (_git_with_file, ["'files'", "'kind'"]),
    (_dataset_without_files, ["'files'", "'kind'"]),
    (_dataset_with_commit, ["'commit'", "'kind'"]),
    (_git_with_doi_is_fine_but_two_ids, ["duplicate", "'id'", "demo"]),
    (_two_files_one_name, ["duplicate", "'name'", "a.bin"]),
    (_not_obtained_is_a_source, ["'not_obtained'", "'id'", "demo"]),
    (_two_not_obtained_one_id, ["duplicate", "'not_obtained'", "gone"]),
]


@pytest.mark.parametrize(
    ("change", "named"),
    TOGETHER_CASES,
    ids=[c.__name__.lstrip("_") for c, _ in TOGETHER_CASES],
)
def test_fields_that_go_together_are_checked_together(tmp_path, change, named):
    document = _valid()
    change(document)
    with pytest.raises(ValueError) as caught:
        _load(tmp_path, document)
    for word in named:
        assert word in str(caught.value)


def test_git_source_may_have_an_empty_doi(tmp_path):
    document = _valid()
    document["sources"] = [_source("code", "git")]
    assert _load(tmp_path, document)["code"].doi == ""


def _text(document: dict) -> str:
    return json.dumps(document)


def _nan_text() -> str:
    return _text(_valid()).replace('"schema": 1', '"schema": 1, "extra": NaN')


def _repeated_key_text() -> str:
    return _text(_valid()).replace(
        '"kind": "dataset"', '"kind": "dataset", "kind": "dataset"'
    )


def _misspelled(document: dict) -> dict:
    document["sources"][0]["license"] = document["sources"][0].pop("licence")
    return document


def _missing(document: dict) -> dict:
    del document["sources"][0]["files"][0]["url"]
    return document


def _schema(value) -> dict:
    document = _valid()
    if value is None:
        del document["schema"]
    else:
        document["schema"] = value
    return document


DOCUMENT_CASES = [
    ("NaN", _nan_text(), "non-finite"),
    (
        "Infinity",
        _text(_valid()).replace('"schema": 1', '"schema": 1, "x": Infinity'),
        "non-finite",
    ),
    ("not JSON", "{not json", "not JSON"),
    ("empty text", "", "not JSON"),
    ("top-level list", "[]", "object"),
    ("no schema", _schema(None), "'schema'"),
    ("schema 2", _schema(2), "'schema'"),
    ("schema true", _schema(True), "'schema'"),
    ("schema text", _schema("1"), "'schema'"),
    ("repeated key", _repeated_key_text(), "duplicate key 'kind'"),
    ("misspelled key", _misspelled(_valid()), "'license'"),
    ("missing key", _missing(_valid()), "'url'"),
    ("unknown top-level key", {**_valid(), "extra": 1}, "'extra'"),
    ("missing not_obtained", {"schema": 1, "sources": []}, "'not_obtained'"),
    ("sources not a list", {**_valid(), "sources": {}}, "'sources'"),
    ("source not an object", {**_valid(), "sources": ["x"]}, "'sources'"),
    (
        "unknown not-obtained key",
        {**_valid(), "not_obtained": [{"id": "a", "reason": "b", "c": 1}]},
        "'c'",
    ),
]


@pytest.mark.parametrize(
    ("document", "named"),
    [(d, n) for _, d, n in DOCUMENT_CASES],
    ids=[name for name, _, _ in DOCUMENT_CASES],
)
def test_malformed_documents_are_refused(tmp_path, document, named):
    with pytest.raises(ValueError) as caught:
        _load(tmp_path, document)
    assert named in str(caught.value)


@pytest.mark.parametrize(
    "name",
    [
        "C:x.bin",
        "a.bin:stream",
        "con",
        "CON.txt",
        "lpt1.tar.gz",
        "a.bin ",
        "a.bin.",
        "a\nb.bin",
        "a\x00b.bin",
        "a<b.bin",
        "a*.bin",
        "sub/a.bin",
        "sub\\a.bin",
        "..",
        ".",
    ],
)
def test_a_file_name_that_is_not_a_plain_name_is_refused(tmp_path, name):
    document = _valid()
    document["sources"][0]["files"] = [_file(name)]
    with pytest.raises(ValueError, match="field 'name' must be a plain file name"):
        _load(tmp_path, document)


@pytest.mark.parametrize("pair", [("a.bin", "A.BIN"), ("a.bin", "a.bin")])
def test_file_names_that_collide_on_some_disk_are_refused(tmp_path, pair):
    document = _valid()
    document["sources"][0]["files"] = [_file(pair[0]), _file(pair[1])]
    with pytest.raises(ValueError, match="duplicate"):
        _load(tmp_path, document)


@pytest.mark.parametrize("source_id", ["con", "nul", "com1", "lpt9"])
def test_a_device_name_is_not_a_source_id(tmp_path, source_id):
    document = _valid()
    document["sources"] = [_source(source_id)]
    with pytest.raises(ValueError, match="device name"):
        _load(tmp_path, document)
    document = _valid()
    document["not_obtained"] = [{"id": source_id, "reason": "behind a login"}]
    with pytest.raises(ValueError, match="device name"):
        _load(tmp_path, document)


def test_missing_manifest_names_its_path(tmp_path):
    path = tmp_path / "nowhere" / "sources.json"
    with pytest.raises(FileNotFoundError) as caught:
        sources.load_sources(path)
    assert str(path) in str(caught.value)
    assert "examples/fly_data" in str(caught.value)


_IMPORT_WITHOUT_RECORDS = """
import sys
sys.path.insert(0, sys.argv[1])
from mosquito_cfd.fly import describe, identify, inventory, numbers, paths, registry, sources
assert not paths.REPO_DATA_DIR.exists(), paths.REPO_DATA_DIR
assert str(paths.REPO_DATA_DIR).startswith(sys.argv[2]), paths.REPO_DATA_DIR
for read in (
    sources.load_sources,
    inventory.load_inventories,
    inventory.inventory_texts,
    registry.load_second_reads,
    lambda: inventory.load_inventory("demo"),
):
    try:
        read()
    except FileNotFoundError as error:
        assert "examples/fly_data" in str(error), error
    else:
        raise AssertionError(f"{read} did not raise")
print("imported and refused")
"""


def test_absent_data_directory_fails_only_on_use(tmp_path):
    # A copy of the package with no examples/ beside it, as in a wheel or a Docker image.
    package = Path(sources.__file__).parents[1]
    shutil.copytree(
        package,
        tmp_path / "site" / "src" / "mosquito_cfd",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    run = subprocess.run(
        [
            sys.executable,
            "-c",
            _IMPORT_WITHOUT_RECORDS,
            str(tmp_path / "site" / "src"),
            str(tmp_path / "site"),
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == "imported and refused"


# ----------------------------------------------------------------------------------------------
# verify_file
# ----------------------------------------------------------------------------------------------


@pytest.fixture
def demo(tmp_path):
    manifest = _load(tmp_path, _valid())
    directory = tmp_path / "demo"
    directory.mkdir()
    return manifest["demo"], directory


def test_matching_file_is_returned(demo):
    source, directory = demo
    (directory / "a.bin").write_bytes(CONTENT)
    assert sources.verify_file(source, "a.bin", directory) == directory / "a.bin"


def test_unlisted_name_is_refused(demo):
    source, directory = demo
    (directory / "other.bin").write_bytes(CONTENT)
    with pytest.raises(KeyError):
        sources.verify_file(source, "other.bin", directory)


def test_missing_file_names_its_path(demo):
    source, directory = demo
    with pytest.raises(FileNotFoundError) as caught:
        sources.verify_file(source, "a.bin", directory)
    assert str(directory / "a.bin") in str(caught.value)


def test_size_is_checked_before_the_hash(demo, monkeypatch):
    source, directory = demo
    (directory / "a.bin").write_bytes(CONTENT + b"x")
    with pytest.raises(ValueError, match="bytes") as caught:
        sources.verify_file(source, "a.bin", directory)
    assert "sha256" not in str(caught.value)

    # With a wrong size the file is not read at all.
    def refuse(*args, **kwargs):
        raise AssertionError("the file was hashed before its size was checked")

    monkeypatch.setattr(sources, "file_digest", refuse)
    with pytest.raises(ValueError, match="bytes"):
        sources.verify_file(source, "a.bin", directory)


def test_same_size_different_bytes_fails_on_the_hash(demo):
    source, directory = demo
    (directory / "a.bin").write_bytes(b"X" + CONTENT[1:])
    with pytest.raises(ValueError, match="sha256"):
        sources.verify_file(source, "a.bin", directory)


def test_file_is_hashed_in_bounded_chunks(tmp_path, monkeypatch):
    assert sources.CHUNK_BYTES == 1024 * 1024
    monkeypatch.setattr(sources, "CHUNK_BYTES", 4)
    path = tmp_path / "f.bin"
    path.write_bytes(CONTENT)
    sizes = []
    real_open = open

    class Spy:
        def __init__(self, handle):
            self._handle = handle

        def read(self, size=-1):
            sizes.append(size)
            return self._handle.read(size)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._handle.close()

    def spy_open(file, mode="r", *args, **kwargs):
        return Spy(real_open(file, mode, *args, **kwargs))

    monkeypatch.setattr("builtins.open", spy_open)
    digest = sources.file_digest(path, "sha256")
    monkeypatch.undo()
    assert digest == SHA
    assert sizes and set(sizes) == {4}


def test_file_digest_supports_each_publisher_algorithm(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(CONTENT)
    assert sources.file_digest(path, "md5") == MD5
    assert sources.file_digest(path, "sha1") == hashlib.sha1(CONTENT).hexdigest()
    with pytest.raises(ValueError):
        sources.file_digest(path, "crc")


# ----------------------------------------------------------------------------------------------
# Publisher checksums
# ----------------------------------------------------------------------------------------------


def test_publisher_checksums_are_recomputed_on_synthetic_data(tmp_path):
    document = _valid()
    second = _file("b.bin")
    second["publisher_checksum"] = "sha1:" + "0" * 40
    third = _file("c.bin")
    third["publisher_checksum"] = ""
    third["checksum_note"] = "none published"
    fourth = _file("d.bin")
    document["sources"][0]["files"] += [second, third, fourth]
    manifest = _load(tmp_path, document)
    root = tmp_path / "root"
    (root / "demo").mkdir(parents=True)
    for name in ("a.bin", "b.bin", "c.bin"):
        (root / "demo" / name).write_bytes(CONTENT)
    problems = sources.publisher_checksum_problems(manifest, root)
    assert len(problems) == 2
    assert any("b.bin" in p and "sha1" in p for p in problems)
    assert any("d.bin" in p and "missing" in p for p in problems)


def test_committed_publisher_checksums_match_the_downloads(fly_data_root):
    manifest = sources.load_sources()
    assert sources.publisher_checksum_problems(manifest, fly_data_root) == []
