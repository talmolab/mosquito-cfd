"""Tests for ``mosquito_cfd.fly.paths`` and the ``fly_data_root`` fixture (add-fly-data-inventory).

Spec requirements: "Downloaded data lives outside the repository", "Committed fly records are
read from the source checkout" and the import scenario of "Missing optional libraries fail
loudly". The ``load_sources()`` half of "An absent data directory fails only on use" is in
``tests/test_fly_sources.py``.
"""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from mosquito_cfd.fly import paths

REPO_ROOT = Path(__file__).resolve().parents[1]
SKIP_REASON = (
    "FLY_DATA_ROOT is not set: tests that read downloaded fly data are skipped"
)


def _link_directory(link: Path, target: Path) -> None:
    """Make ``link`` a directory link to ``target`` (a junction where symlinks are refused)."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))


def test_env_name():
    assert paths.DATA_ROOT_ENV == "FLY_DATA_ROOT"


@pytest.mark.parametrize("setting", [None, ""])
def test_unset_or_empty_variable_means_no_data(monkeypatch, setting):
    if setting is None:
        monkeypatch.delenv("FLY_DATA_ROOT", raising=False)
    else:
        monkeypatch.setenv("FLY_DATA_ROOT", setting)
    assert paths.data_root() is None
    with pytest.raises(RuntimeError, match="FLY_DATA_ROOT"):
        paths.source_dir("demo")


def test_valid_root_is_joined_with_the_id(no_repo_above, monkeypatch):
    root = no_repo_above / "data"
    root.mkdir()
    monkeypatch.setenv("FLY_DATA_ROOT", str(root))
    resolved = Path(os.path.realpath(root))
    assert paths.data_root() == resolved
    assert paths.source_dir("demo") == resolved / "demo"
    assert paths.source_dir("demo_2") == resolved / "demo_2"


@pytest.mark.parametrize("entry", ["directory", "file"])
def test_root_inside_a_clone_or_a_worktree_is_refused(
    no_repo_above, monkeypatch, entry
):
    tree = no_repo_above / "tree"
    sub = tree / "a" / "b"
    sub.mkdir(parents=True)
    if entry == "directory":
        (tree / ".git").mkdir()
    else:
        (tree / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    monkeypatch.setenv("FLY_DATA_ROOT", str(sub))
    with pytest.raises(ValueError, match="inside a git"):
        paths.data_root()
    # The root itself holding the entry is refused too ("at or below").
    monkeypatch.setenv("FLY_DATA_ROOT", str(tree))
    with pytest.raises(ValueError, match="inside a git"):
        paths.data_root()


def test_root_is_checked_as_resolved(no_repo_above, monkeypatch):
    tree = no_repo_above / "tree"
    (tree / "sub").mkdir(parents=True)
    (tree / ".git").mkdir()
    link = no_repo_above / "link"
    _link_directory(link, tree / "sub")
    monkeypatch.setenv("FLY_DATA_ROOT", str(link))
    with pytest.raises(ValueError, match="inside a git"):
        paths.data_root()


def test_root_is_checked_as_given(no_repo_above, monkeypatch):
    tree = no_repo_above / "tree"
    tree.mkdir()
    (tree / ".git").mkdir()
    outside = no_repo_above / "outside"
    outside.mkdir()
    link = tree / "link"
    _link_directory(link, outside)
    monkeypatch.setenv("FLY_DATA_ROOT", str(link))
    with pytest.raises(ValueError, match="inside a git"):
        paths.data_root()


def test_unreadable_ancestor_is_refused(no_repo_above, monkeypatch):
    root = no_repo_above / "data"
    root.mkdir()
    monkeypatch.setenv("FLY_DATA_ROOT", str(root))
    real_lstat = os.lstat

    def lstat(path, *args, **kwargs):
        if os.path.basename(os.fspath(path)) == ".git":
            raise PermissionError("denied")
        return real_lstat(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", lstat)
    with pytest.raises(ValueError, match="inside a git"):
        paths.data_root()


@pytest.mark.parametrize("case", ["whitespace", "relative", "missing", "file"])
def test_malformed_root_is_refused(no_repo_above, monkeypatch, case):
    (no_repo_above / "a_file").write_text("x", encoding="utf-8")
    monkeypatch.chdir(no_repo_above)
    (no_repo_above / "relative").mkdir()
    value = {
        "whitespace": "   ",
        "relative": "relative",
        "missing": str(no_repo_above / "missing"),
        "file": str(no_repo_above / "a_file"),
    }[case]
    monkeypatch.setenv("FLY_DATA_ROOT", value)
    with pytest.raises(ValueError, match="FLY_DATA_ROOT"):
        paths.data_root()


@pytest.mark.parametrize(
    "source_id",
    [
        "",
        "..",
        "a/b",
        "a\\b",
        "C:x",
        "ABC",
        "abc\n",
        "con",
        "prn",
        "aux",
        "nul",
        "com1",
        "lpt9",
    ],
)
def test_source_id_is_a_plain_name(no_repo_above, monkeypatch, source_id):
    monkeypatch.setenv("FLY_DATA_ROOT", str(no_repo_above))
    with pytest.raises(ValueError, match="source id"):
        paths.source_dir(source_id)


@pytest.mark.parametrize("source_id", ["com0", "lpt10", "console", "com"])
def test_names_near_device_names_are_allowed(no_repo_above, monkeypatch, source_id):
    monkeypatch.setenv("FLY_DATA_ROOT", str(no_repo_above))
    assert paths.source_dir(source_id).name == source_id


@pytest.mark.parametrize("setting", [None, ""])
def test_fixture_function_skips_when_the_variable_is_unset(monkeypatch, setting):
    from conftest import fly_data_root_value

    if setting is None:
        monkeypatch.delenv("FLY_DATA_ROOT", raising=False)
    else:
        monkeypatch.setenv("FLY_DATA_ROOT", setting)
    with pytest.raises(pytest.skip.Exception) as caught:
        fly_data_root_value()
    assert str(caught.value) == SKIP_REASON


def test_fixture_function_fails_on_a_refused_root(no_repo_above, monkeypatch):
    from conftest import fly_data_root_value

    (no_repo_above / ".git").mkdir()
    monkeypatch.setenv("FLY_DATA_ROOT", str(no_repo_above))
    with pytest.raises(ValueError, match="inside a git"):
        fly_data_root_value()


def test_fixture_returns_the_root(no_repo_above, monkeypatch, request):
    monkeypatch.setenv("FLY_DATA_ROOT", str(no_repo_above))
    assert request.getfixturevalue("fly_data_root") == Path(
        os.path.realpath(no_repo_above)
    )


def test_repo_data_dir_is_the_repositorys():
    assert paths.REPO_DATA_DIR.resolve() == REPO_ROOT / "examples" / "fly_data"
    assert paths.REPO_DATA_DIR.is_dir()


def test_repo_data_dir_is_computed_without_touching_the_file_system(monkeypatch):
    before = paths.REPO_DATA_DIR

    def refuse(*args, **kwargs):
        raise AssertionError("the file system was touched at import")

    for name in ("stat", "lstat", "listdir", "scandir"):
        monkeypatch.setattr(os, name, refuse)
    monkeypatch.setattr(os.path, "realpath", refuse)
    monkeypatch.setattr(Path, "resolve", refuse)
    monkeypatch.setattr(Path, "exists", refuse)
    try:
        reloaded = importlib.reload(paths)
        assert reloaded.REPO_DATA_DIR == before
    finally:
        monkeypatch.undo()


def test_importing_the_package_loads_neither_optional_library():
    code = (
        "import importlib, pkgutil, sys\n"
        "import mosquito_cfd.fly as fly\n"
        "names = [m.name for m in pkgutil.iter_modules(fly.__path__)]\n"
        "assert 'paths' in names, names\n"
        "for name in names:\n"
        "    importlib.import_module('mosquito_cfd.fly.' + name)\n"
        "loaded = [m for m in ('h5py', 'scipy') if m in sys.modules]\n"
        "assert not loaded, loaded\n"
        "print('modules:' + ','.join(sorted(names)))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
        cwd=REPO_ROOT,
    )
    assert done.returncode == 0, done.stderr
    assert "modules:" in done.stdout
