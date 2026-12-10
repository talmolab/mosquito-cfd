"""Tests for the tracked-files check of ``mosquito_cfd.fly.inventory`` (add-fly-data-inventory).

Spec requirement: "Nothing downloaded is committed". The check is a function over an explicit
list of tracked files and their bytes, so these tests feed it bad lists; one test applies it to
the files ``git ls-files`` lists.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from mosquito_cfd.fly import inventory as inv
from mosquito_cfd.fly import sources

REPO_ROOT = Path(__file__).resolve().parents[1]
DOWNLOADED = b"synthetic bytes standing in for a downloaded file\n"


def _manifest() -> sources.Manifest:
    document = {
        "schema": 1,
        "sources": [
            {
                "id": "demo",
                "kind": "dataset",
                "citation": "synthetic",
                "doi": "10.0000/synthetic",
                "licence": "none stated",
                "landing_url": "https://example.invalid/landing",
                "retrieved": "2026-12-08",
                "files": [
                    {
                        "name": "data.bin",
                        "bytes": len(DOWNLOADED),
                        "sha256": hashlib.sha256(DOWNLOADED).hexdigest(),
                        "publisher_checksum": "",
                        "checksum_note": "synthetic",
                        "url": "https://example.invalid/data.bin",
                    }
                ],
                "commit": "",
                "note": "",
            }
        ],
        "not_obtained": [],
    }
    return sources.parse_sources(json.dumps(document))


def _problems(files: dict[str, bytes], data_root_value: str = "") -> list[str]:
    return inv.tracked_problems(
        inv.tracked_from_bytes(files), _manifest(), data_root_value
    )


def _json(value) -> bytes:
    return json.dumps(value).encode("utf-8")


def test_clean_tree_reports_nothing():
    files = {
        "examples/fly_data/sources.json": _json(
            {"url": "https://example.invalid/a.bin"}
        ),
        "examples/fly_data/inventory/demo.json": _json(
            {"link": "soft:/g/x", "t": "ratio 1:/2"}
        ),
        "docs/fly/data-inventory.md": b"# page\n",
        "src/other.py": b"x = 1\n",
        "examples/prelim_sweep/data.mat": b"not under the fly paths",
    }
    assert _problems(files) == []


def test_only_json_and_markdown_under_the_fly_paths():
    problems = _problems(
        {
            "examples/fly_data/x.mat": b"x",
            "docs/fly/paper.pdf": b"%PDF-",
            "examples/fly_data/inventory/notes.txt": b"x",
            "docs/fly/ok.md": b"x",
        }
    )
    assert len(problems) == 3
    for name in ("examples/fly_data/x.mat", "docs/fly/paper.pdf", "notes.txt"):
        assert any(name in p for p in problems)


def test_a_tracked_file_over_the_cap_is_reported(monkeypatch):
    assert inv.MAX_TRACKED_BYTES == 2_000_000
    monkeypatch.setattr(inv, "MAX_TRACKED_BYTES", 10)
    problems = _problems(
        {
            "examples/fly_data/big.json": b'{"a": 123}x'[:11],
            "examples/fly_data/fits.json": b'{"a": 123}',
            "docs/fly/big.md": b"x" * 11,
            "src/big.py": b"x" * 11,
        }
    )
    assert len(problems) == 3  # the 11-byte JSON is also not JSON
    assert any("big.json" in p and "cap" in p for p in problems)
    assert any("big.md" in p and "cap" in p for p in problems)
    assert not any("fits.json" in p or "src/big.py" in p for p in problems)


def test_a_downloaded_file_committed_anywhere_is_caught():
    same_size = b"X" + DOWNLOADED[1:]
    problems = _problems(
        {
            "tests/fixtures/elsewhere/copy.bin": DOWNLOADED,
            "tests/fixtures/elsewhere/same_size.bin": same_size,
            "README.md": b"x",
        }
    )
    assert len(problems) == 1
    assert "tests/fixtures/elsewhere/copy.bin" in problems[0]
    assert "demo/data.bin" in problems[0]


def test_only_files_of_a_listed_size_are_read():
    read = []

    def reader(name, data):
        def read_it():
            read.append(name)
            return data

        return read_it

    tracked = [
        inv.TrackedFile("a.bin", len(DOWNLOADED), reader("a.bin", DOWNLOADED)),
        inv.TrackedFile("b.bin", 3, reader("b.bin", b"abc")),
    ]
    assert len(inv.tracked_problems(tracked, _manifest())) == 1
    assert read == ["a.bin"]


@pytest.mark.parametrize(
    "text",
    [
        "C:\\Users\\x\\data",
        "c:/data/fly",
        "see Z:\\share",
        "/home/someone/data",
        "/Users/someone/data",
        "/mnt/z/users",
        "/hpi/hpi_dev/users",
    ],
)
def test_a_local_path_in_committed_json_is_caught(text):
    as_json_text = json.dumps({"files": [{"note": text}]})
    if "\\" in text:
        assert (
            "\\\\" in as_json_text
        )  # the backslash is escaped in the file, single once parsed
    for path in (
        "examples/fly_data/findings.json",
        "examples/fly_data/inventory/demo.json",
    ):
        problems = _problems({path: as_json_text.encode("utf-8")})
        assert len(problems) == 1 and "local path" in problems[0]
    assert _problems({"examples/fly_data/x.json": _json({text: 1})}) != []
    assert _problems({"docs/other.json": as_json_text.encode("utf-8")}) == []


def test_the_data_root_value_in_committed_json_is_caught():
    root = "//server/share/fly-proving-ground"
    files = {
        "examples/fly_data/sources.json": _json({"note": f"copied from {root}/demo"})
    }
    assert _problems(files) == []
    problems = _problems(files, data_root_value=root)
    assert len(problems) == 1 and "FLY_DATA_ROOT" in problems[0]


def test_tracked_files_are_listed_from_git():
    tracked = inv.tracked_from_git(REPO_ROOT)
    by_path = {item.path: item for item in tracked}
    assert "pyproject.toml" in by_path
    assert "examples/fly_data/sources.json" in by_path
    item = by_path["pyproject.toml"]
    assert (
        item.size == len(item.read()) == (REPO_ROOT / "pyproject.toml").stat().st_size
    )
    assert all("\\" not in path for path in by_path)


def test_nothing_downloaded_is_committed():
    problems = inv.tracked_problems(
        inv.tracked_from_git(REPO_ROOT),
        sources.load_sources(),
        os.environ.get("FLY_DATA_ROOT", ""),
    )
    assert problems == []
