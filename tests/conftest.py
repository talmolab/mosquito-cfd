"""Shared pytest configuration for the test suite.

Defines two marker auto-skips so the suite is inert on a CPU-only, cluster-free runner:

- ``gpu``: needs a CUDA device + the optional ``train`` group (PhysicsNeMo/torch). Auto-skipped
  here when unavailable; CI *also* deselects it with ``-m "not gpu"`` (belt-and-suspenders).
- ``requires_plotfile``: needs an AMReX plotfile under ``$MOSQUITO_CFD_PLOTFILE_ROOT``
  (cluster/Z: data). Auto-skipped here when that path is absent — CI lacks it, so CI skips these
  *without* needing an ``-m`` filter (it currently runs only ``-m "not gpu"``).

The import/path probes are guarded so a missing dependency or path yields a skip, never a
collection error.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

# Shared README guard helpers live in a non-test module; rewrite their asserts so a failing guard
# reports the compared values, as a test-module assert would.
pytest.register_assert_rewrite("_readme_guards")


def _cuda_available() -> bool:
    """True only if torch is importable *and* reports a CUDA device.

    Guarded so a host without the ``train`` group (no ``torch``) returns ``False`` rather
    than raising — the GPU tests then skip instead of erroring at collection.
    """
    if importlib.util.find_spec("torch") is None:
        return False
    try:
        import torch
    except Exception:
        return False
    try:
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def _physicsnemo_available() -> bool:
    """True only if ``physicsnemo`` is importable (the optional ``train`` group is present)."""
    return importlib.util.find_spec("physicsnemo") is not None


def _plotfile_root_available() -> bool:
    """True only if ``MOSQUITO_CFD_PLOTFILE_ROOT`` is set and the directory exists.

    The benchmark plotfiles live on the cluster-mounted Z: drive (Windows) and are absent on
    the CI runner, so ``requires_plotfile`` tests skip unless the env var points at a real dir.
    No Windows path is ever hard-coded into collection.
    """
    root = os.environ.get("MOSQUITO_CFD_PLOTFILE_ROOT")
    # `root` truthiness (not just `is not None`) treats an empty-string VAR= as absent — otherwise
    # Path("").is_dir() is True (cwd) and the requires_plotfile tests would ERROR instead of skip.
    return bool(root) and Path(root).is_dir()


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Auto-skip ``gpu`` (no CUDA/PhysicsNeMo) and ``requires_plotfile`` (no plotfile root)."""
    skip_gpu = (
        None
        if _cuda_available() and _physicsnemo_available()
        else pytest.mark.skip(
            reason="requires a CUDA device and the optional 'train' group (PhysicsNeMo/torch)"
        )
    )
    skip_plotfile = (
        None
        if _plotfile_root_available()
        else pytest.mark.skip(
            reason="requires a plotfile under $MOSQUITO_CFD_PLOTFILE_ROOT (cluster/Z: data)"
        )
    )
    for item in items:
        if skip_gpu is not None and "gpu" in item.keywords:
            item.add_marker(skip_gpu)
        if skip_plotfile is not None and "requires_plotfile" in item.keywords:
            item.add_marker(skip_plotfile)


@pytest.fixture(autouse=True)
def _weekly_report_hide_calibri(request: pytest.FixtureRequest, monkeypatch):
    """In the weekly-report tests, Calibri never resolves unless a test opts out.

    Calibri is installed on the maintainer's machine and absent in CI, so hiding it makes each
    test behave the same in both (OpenSpec ``add-weekly-report-command``, Figure Lint "Test
    fonts"). Opt out with the ``keep_calibri`` marker.
    """
    if not request.module.__name__.startswith("test_weekly_report"):
        yield
        return
    if request.node.get_closest_marker("keep_calibri"):
        yield
        return
    from _weekly_report_fonts import _clear_findfont_cache, hide_calibri

    hide_calibri(monkeypatch)
    yield
    monkeypatch.undo()
    _clear_findfont_cache()


@pytest.fixture
def stand_in(monkeypatch):
    """Use the bundled DejaVu Serif as the weekly report's text font (Figure Lint stand-in)."""
    from _weekly_report_fonts import apply_stand_in

    apply_stand_in(monkeypatch)


@pytest.fixture
def no_repo_above(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Remove every ``GIT_*`` variable and require no ``.git`` at or above ``tmp_path``.

    The baked-commit tests of ``get_git_info`` depend on both (fix-provenance-missing-dirty, #234):
    with a ``.git`` visible, the tests expecting the baked dict would fail, and the ones expecting
    the error dict would pass for the wrong reason. A hit is an environment problem, so it is a
    ``pytest.fail`` naming the path, reported as an ERROR at setup -- a skip would silently drop
    the only coverage of the pod path. Cases that need a ``.git`` plant it inside ``tmp_path``
    after this fixture has run.
    """
    from _repo_guard import repo_entry_above

    for key in list(os.environ):
        if key.upper().startswith("GIT_"):
            monkeypatch.delenv(key, raising=False)
    hit = repo_entry_above(tmp_path)
    if hit is not None:
        pytest.fail(
            f"environment precondition: {hit} exists above tmp_path; "
            "run with --basetemp outside any repository"
        )
    return tmp_path


def fly_data_root_value() -> Path:
    """The fly data root named by ``FLY_DATA_ROOT`` (add-fly-data-inventory).

    Skips when the variable is unset or empty. A root that ``data_root()`` refuses is a
    ``ValueError``, so a misconfigured machine fails instead of silently skipping the data tests.
    """
    from mosquito_cfd.fly.paths import data_root

    root = data_root()
    if root is None:
        pytest.skip(
            "FLY_DATA_ROOT is not set: tests that read downloaded fly data are skipped"
        )
    return root


@pytest.fixture
def fly_data_root() -> Path:
    """The fly data root, for tests that read downloaded fly data."""
    return fly_data_root_value()


@pytest.fixture(scope="session")
def fly_loaded():
    """One extraction cache and one loaded result per loader, for the data tests.

    Skips as ``fly_data_root`` does. A thin wrapper over ``checks.loaded_session``, which closes
    the cache at teardown (add-fly-data-loaders).
    """
    root = fly_data_root_value()
    from mosquito_cfd.fly.checks import loaded_session

    with loaded_session(root) as session:
        yield session
