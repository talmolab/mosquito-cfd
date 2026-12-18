"""Shared git test helpers: ``subprocess.run`` fakes, and real temporary repositories.

``get_git_info`` (``mosquito_cfd.benchmarks.metadata``) reads ``rev-parse --show-toplevel``,
``status`` and ``ls-files`` as bytes and the other commands as text, and prefixes ``status`` and
``ls-files`` with ``--no-optional-locks`` (fix-git-dirty-untracked, design D7). Fakes in several
test files answer the same calls; these helpers keep them from drifting apart.

The repository builders (:func:`make_repo` and friends) moved here from ``test_git_dirty.py``
(add-weekly-report-command) so the git-provenance and weekly-report tests share one isolated
setup: no global/system git config, SHA-1 objects, branch ``main``, no signing, no hooks, no
line-ending conversion.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

TEXT_MODE_KWARGS = ("text", "universal_newlines", "encoding", "errors")


def isolate_git_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Remove every GIT_* variable and point git's global/system config at nothing."""
    for key in list(os.environ):
        if key.upper().startswith("GIT_"):
            monkeypatch.delenv(key, raising=False)
    home = tmp_path / "_home"
    (home / ".config").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def git(repo: Path, *args: str, check: bool = True) -> bytes:
    """Run git in ``repo`` and return its stdout bytes."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=False
    )
    if check and proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr!r}"
        )
    return proc.stdout


def write_file(repo: Path, rel: str, data: bytes) -> Path:
    """Write ``data`` to ``repo/rel``, creating parent directories."""
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def make_repo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    files: dict[str, bytes] | None = None,
    name: str = "repo",
    *,
    commit: bool = True,
) -> Path:
    """A repository on ``main`` holding ``files``, with isolated git config.

    With ``commit=False`` the files are staged but HEAD stays unborn.
    """
    isolate_git_env(monkeypatch, tmp_path)
    repo = tmp_path / name
    repo.mkdir(parents=True)
    # SHA-1 object ids are pinned: the golden diff_hash hashes index object ids, and git 3
    # is expected to default new repositories to SHA-256.
    git(repo, "init", "-q", "-b", "main", "--object-format=sha1")
    for key, value in (
        ("user.name", "Test"),
        ("user.email", "test@example.invalid"),
        ("commit.gpgsign", "false"),
        ("core.hooksPath", ""),
        ("core.autocrlf", "false"),
    ):
        git(repo, "config", key, value)
    for rel, data in (files or {"a.txt": b"a\n", "sub/b.txt": b"b\n"}).items():
        write_file(repo, rel, data)
    git(repo, "add", "-A")
    if commit:
        git(repo, "commit", "-q", "-m", "fixture")
    return repo


def commit_all(repo: Path, message: str = "update") -> str:
    """Stage everything in ``repo``, commit, and return the new HEAD SHA."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").decode().strip()


def recording_run(
    real_run: Callable[..., Any],
) -> tuple[Callable[..., Any], list[dict[str, Any]]]:
    """A ``subprocess.run`` fake that records each call's argv and env, then delegates."""
    calls: list[dict[str, Any]] = []

    def fake(argv, *args, **kwargs):
        calls.append({"argv": list(argv), "env": kwargs.get("env")})
        return real_run(argv, *args, **kwargs)

    return fake, calls


def text_mode(kwargs: dict) -> bool:
    """Whether ``subprocess.run`` would return ``str`` for these kwargs (any one switches it)."""
    return any(kwargs.get(key) for key in TEXT_MODE_KWARGS)


def all_fail_run(argv, **kwargs):
    """A ``subprocess.run`` fake for a host where every git command exits non-zero."""
    raise subprocess.CalledProcessError(128, argv)


def git_subcommand(argv: list[str]) -> list[str]:
    """``argv[1:]`` of a git call, without a leading ``--no-optional-locks``."""
    args = list(argv[1:])
    if args[:1] == ["--no-optional-locks"]:
        args = args[1:]
    return args
