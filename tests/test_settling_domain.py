"""Domain-study pinning tests (OpenSpec change add-settling-domain-check, #204).

The domain study reuses ``settling.py`` and #192's settling-check files as they are. Their bytes
are pinned by every committed #192 run record, so they must not change.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
RECORDS = REPO / "examples" / "settling_check" / "records"
PINNED_192 = (
    "src/mosquito_cfd/force_surrogate/settling.py",
    "examples/settling_check/PREREGISTRATION.md",
    "examples/settling_check/generate_decks.py",
)


def pinned_mismatches(read: Callable[[str], bytes]) -> list[str]:
    """Pinned #192 files whose bytes (from ``read``) differ from a committed record's hash."""
    records = sorted(RECORDS.glob("*.json"))
    assert records, "no committed #192 records found"
    out = []
    for path in records:
        hashes = json.loads(path.read_text(encoding="utf-8"))["file_sha256"]
        for rel in PINNED_192:
            got = hashlib.sha256(read(rel)).hexdigest()
            if hashes.get(rel) != got:
                out.append(
                    f"{path.name}: {rel} hashes {got[:12]}, recorded {str(hashes.get(rel))[:12]}"
                )
    return out


def test_pinned_192_files_match_every_record():
    assert pinned_mismatches(lambda rel: (REPO / rel).read_bytes()) == []


@pytest.mark.parametrize("changed", PINNED_192)
def test_a_changed_pinned_file_is_named(changed):
    def read(rel: str) -> bytes:
        data = (REPO / rel).read_bytes()
        return data + b"\n# edited\n" if rel == changed else data

    problems = pinned_mismatches(read)
    assert problems
    assert all(changed in p for p in problems)
    assert len(problems) == len(list(RECORDS.glob("*.json")))
