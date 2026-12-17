"""Tests for ``mosquito_cfd.fly.extraction`` (add-fly-data-loaders, task 1.5).

Spec requirement: "Loaders read only verified files, through the guarded openers, executing
nothing", scenario "The extraction cache extracts once and cleans up". Every archive is built in
``tmp_path`` from synthetic bytes.
"""

from __future__ import annotations

import tempfile
import zipfile
from pathlib import Path

import pytest

from mosquito_cfd.fly import identify
from mosquito_cfd.fly.extraction import ExtractionCache


def _zip(path: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


@pytest.fixture
def extract_calls(monkeypatch) -> list:
    calls = []
    real = identify.extract_members

    def spy(zip_path, members, dest):
        calls.append((Path(zip_path).name, list(members)))
        return real(zip_path, members, dest)

    monkeypatch.setattr(identify, "extract_members", spy)
    return calls


def test_the_cache_extracts_once_and_cleans_up(tmp_path, extract_calls):
    archive = _zip(tmp_path / "a.zip", {"sub/x.bin": b"x", "y.bin": b"y"})
    cache = ExtractionCache(tmp_path / "work")
    first = cache.member(archive, "sub/x.bin")
    second = cache.member(archive, "sub/x.bin")
    assert first == second
    assert first.read_bytes() == b"x"
    assert extract_calls == [("a.zip", ["sub/x.bin"])]
    directory = cache.directory
    assert directory.parent == tmp_path / "work"
    assert first.is_relative_to(directory)
    cache.close()
    assert not directory.exists()


def test_a_batch_extracts_only_the_members_not_yet_held(tmp_path, extract_calls):
    archive = _zip(tmp_path / "a.zip", {"a": b"1", "b": b"2", "c": b"3"})
    with ExtractionCache(tmp_path) as cache:
        assert [p.read_bytes() for p in cache.members(archive, ["a", "b"])] == [
            b"1",
            b"2",
        ]
        assert [p.read_bytes() for p in cache.members(archive, ["b", "c", "a"])] == [
            b"2",
            b"3",
            b"1",
        ]
    assert extract_calls == [("a.zip", ["a", "b"]), ("a.zip", ["c"])]


def test_two_archives_with_the_same_member_name_stay_apart(tmp_path):
    one = _zip(tmp_path / "one.zip", {"data.bin": b"one"})
    two = _zip(tmp_path / "two.zip", {"data.bin": b"two"})
    with ExtractionCache(tmp_path) as cache:
        assert cache.member(one, "data.bin").read_bytes() == b"one"
        assert cache.member(two, "data.bin").read_bytes() == b"two"
        # The same archive named by another path is the same archive.
        assert (
            cache.member(tmp_path / "." / "one.zip", "data.bin").read_bytes() == b"one"
        )


def test_without_a_root_the_directory_is_made_in_the_system_temporary_directory(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    cache = ExtractionCache()
    try:
        assert cache.directory.parent == tmp_path
    finally:
        cache.close()
    assert list(tmp_path.iterdir()) == []


def test_the_with_block_closes_the_cache_on_an_exception(tmp_path):
    archive = _zip(tmp_path / "a.zip", {"a": b"1"})
    with pytest.raises(RuntimeError, match="stop"):
        with ExtractionCache(tmp_path / "work") as cache:
            cache.member(archive, "a")
            directory = cache.directory
            raise RuntimeError("stop")
    assert not directory.exists()
    assert list((tmp_path / "work").iterdir()) == []


def test_close_is_idempotent_and_a_closed_cache_refuses_requests(tmp_path):
    archive = _zip(tmp_path / "a.zip", {"a": b"1"})
    cache = ExtractionCache(tmp_path)
    cache.close()
    cache.close()
    with pytest.raises(ValueError, match="closed"):
        cache.member(archive, "a")


def test_a_failed_extraction_records_nothing(tmp_path, extract_calls):
    archive = _zip(tmp_path / "a.zip", {"a": b"1"})
    with ExtractionCache(tmp_path) as cache:
        with pytest.raises(KeyError, match="absent"):
            cache.members(archive, ["a", "absent"])
        assert cache.member(archive, "a").read_bytes() == b"1"
    assert extract_calls == [("a.zip", ["a", "absent"]), ("a.zip", ["a"])]
