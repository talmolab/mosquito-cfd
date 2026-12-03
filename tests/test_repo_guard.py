"""Unit tests for the ``no_repo_above`` precondition check (fix-provenance-missing-dirty, #234)."""

from __future__ import annotations

import os

import pytest
from _repo_guard import repo_entry_above


def test_a_plain_temporary_directory_has_no_repo_above(no_repo_above):
    assert repo_entry_above(no_repo_above) is None


@pytest.mark.parametrize("kind", ["directory", "file"])
def test_a_git_entry_above_is_reported(no_repo_above, kind):
    git = no_repo_above / "outer" / ".git"
    git.parent.mkdir()
    if kind == "directory":
        git.mkdir()
    else:
        git.write_text("gitdir: /nonexistent\n", encoding="utf-8")
    inner = no_repo_above / "outer" / "a" / "b"
    inner.mkdir(parents=True)

    assert repo_entry_above(inner) == git


def test_a_sibling_git_entry_is_not_reported(no_repo_above):
    (no_repo_above / "cfd" / "IAMReX" / ".git").mkdir(parents=True)
    target = no_repo_above / "cfd" / "mosquito-cfd"
    target.mkdir()

    assert repo_entry_above(target) is None


def test_an_unreadable_candidate_counts_as_an_entry(no_repo_above, monkeypatch):
    real = os.lstat

    def lstat(path, *args, **kwargs):
        if os.path.basename(os.fspath(path)) == ".git":
            raise PermissionError(13, "denied", os.fspath(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", lstat)

    assert repo_entry_above(no_repo_above) is not None
