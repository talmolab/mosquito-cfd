"""``get_git_info`` dirty semantics on real git repositories (fix-git-dirty-untracked, #187).

Every test builds its own repository under ``tmp_path`` with the developer's git configuration
and ``GIT_*`` environment removed (design D7), so neither a global excludes file, a signing
setup, nor a ``GIT_OPTIONAL_LOCKS``/``GIT_CONFIG_PARAMETERS`` variable can change the result.
The module is imported as ``mc``; helpers that do not exist yet are looked up inside the test, so
a missing name fails that test, not the collection of this file.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from mosquito_cfd.benchmarks import metadata as mc

REPO_ROOT = Path(__file__).resolve().parents[1]


def _isolate_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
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


def _git(repo: Path, *args: str, check: bool = True) -> bytes:
    """Run git in ``repo`` and return its stdout bytes."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=False
    )
    if check and proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr!r}"
        )
    return proc.stdout


def _write(repo: Path, rel: str, data: bytes) -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _make_repo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    files: dict[str, bytes] | None = None,
    name: str = "repo",
) -> Path:
    """A committed repository on ``main`` holding ``files``, with isolated git config."""
    _isolate_env(monkeypatch, tmp_path)
    repo = tmp_path / name
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (
        ("user.name", "Test"),
        ("user.email", "test@example.invalid"),
        ("commit.gpgsign", "false"),
        ("core.hooksPath", ""),
        ("core.autocrlf", "false"),
    ):
        _git(repo, "config", key, value)
    for rel, data in (files or {"a.txt": b"a\n", "sub/b.txt": b"b\n"}).items():
        _write(repo, rel, data)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture")
    return repo


# ---------------------------------------------------------------------------
# Fixture guard
# ---------------------------------------------------------------------------


def test_fixture_repo_is_clean(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)

    for where in (repo, repo / "sub"):
        info = mc.get_git_info(where)
        assert "error" not in info, info
        assert info["dirty"] is False, (where, info)


# ---------------------------------------------------------------------------
# .gitignore covers tool output (task 1)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    ["wandb/run-1/files/x", "build/lib/x.py", "dist/x.whl", ".claude/worktrees/w/x"],
)
def test_repo_gitignore_covers_tool_output(path, tmp_path, monkeypatch):
    """The rule must live in the committed .gitignore, not in a local exclude file."""
    _isolate_env(monkeypatch, tmp_path)
    proc = subprocess.run(
        ["git", "check-ignore", "--no-index", "-v", path],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"{path} is not ignored: {proc.stderr}"
    assert proc.stdout.startswith(".gitignore:"), proc.stdout
