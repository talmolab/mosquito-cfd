"""A missing ``git.dirty`` is clean only for a commit baked into the image (#234).

Covers the parts of ``fix-provenance-missing-dirty`` that are not a single module's unit tests:

- every tracked ``*run_metadata*.json`` keeps a pinned verdict under ``run_provenance``'s git rule
  (design D5). This is a regression pin: no tracked record changes verdict with this change, so it
  catches over-refusal; the new branch itself is covered by ``test_field_surrogate_corpus.py``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from mosquito_cfd._provenance import run_provenance

REPO_ROOT = Path(__file__).resolve().parents[1]

_VALID_IMAGE = "ghcr.io/talmolab/mosquito-cfd@sha256:" + "a" * 64

ACCEPT = "accept"
NO_GIT = "no git object"

#: The fine corpus's 27 configurations, whose committed records are the baked-commit shape.
_FINE_CONFIGS = tuple(
    f"s{s}_f{f}_p{p}"
    for s in ("35", "45", "55")
    for f in ("085", "100", "115")
    for p in ("30", "45", "60")
)

#: Every tracked ``*run_metadata*.json`` (paths as ``git ls-files`` prints them) and its verdict:
#: ``accept``, ``refuse <field tag>``, or ``no git object``. A new tracked record needs a row.
EXPECTED_VERDICTS: dict[str, str] = {
    **{
        f"examples/prelim_sweep_fine/run_metadata_{config}.json": ACCEPT
        for config in _FINE_CONFIGS
    },
    "examples/flapping_wing/run_metadata_t2a.json": "refuse git.dirty",
    "examples/flapping_wing/run_metadata_t3b.json": ACCEPT,
    # A 7-character commit ("81d6306"): refused on the commit before the dirty rule is reached.
    "examples/flapping_wing/run_metadata_t3c.json": "refuse git.commit",
    "examples/heaving_ellipsoid/run_metadata_t2b.json": ACCEPT,
    # A figure sidecar (git_commit only), like the settling figures'.
    "examples/boundary_pilot/context/yz_slice_247_run_metadata.json": NO_GIT,
    "examples/boundary_pilot/boundary_pilot_figure_run_metadata.json": NO_GIT,
    "examples/boundary_pilot/boundary_pilot_slices_run_metadata.json": NO_GIT,
    "examples/production_settling/production_settling_figure_run_metadata.json": NO_GIT,
    "examples/prelim_sweep/figures/run_metadata.json": ACCEPT,
    "examples/prelim_sweep/figures/s35_f085_p30_run_metadata.json": ACCEPT,
    "examples/prelim_sweep/figures/s55_f115_p60_run_metadata.json": ACCEPT,
    "examples/prelim_sweep/figures/validated_run_metadata.json": ACCEPT,
    "examples/prelim_sweep/run_metadata.json": ACCEPT,
    "examples/prelim_sweep/surrogate/run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine/bench/run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine/figures/coarse_vs_fine/cycle_mean_r2_diagnostic_run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine/figures/coarse_vs_fine/error_histograms_run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine/figures/coarse_vs_fine/skill_ranges_run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine/figures/run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine/figures_h3/run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine/run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine/surrogate/run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine/surrogate_h3/run_metadata.json": ACCEPT,
    "examples/prelim_sweep_fine_pilot/run_metadata_s35_f085_p45.json": ACCEPT,
    "examples/prelim_sweep_fine_pilot/run_metadata_s45_f100_p45.json": ACCEPT,
    "examples/prelim_sweep_fine_pilot/run_metadata_s55_f115_p45.json": ACCEPT,
    "examples/settling_check/coarse/run_metadata.json": ACCEPT,
    "examples/settling_check/fine/run_metadata.json": ACCEPT,
    "examples/settling_check/settling_figure_run_metadata.json": NO_GIT,
    "examples/settling_check/settling_rule_figure_run_metadata.json": NO_GIT,
    "examples/settling_check/settling_traces_coarse_run_metadata.json": NO_GIT,
    "examples/settling_check/settling_traces_fine_run_metadata.json": NO_GIT,
    "tests/fixtures/run_metadata/argo_status_multi_config.json": NO_GIT,
    "tests/fixtures/run_metadata/argo_status_simple.json": NO_GIT,
    "tests/fixtures/run_metadata/argo_status_with_retry.json": NO_GIT,
    "tests/fixtures/run_metadata/pod_run_metadata.json": ACCEPT,
    "tests/fixtures/run_metadata/sweep_manifest.json": NO_GIT,
}

_FIELD_RE = re.compile(r"\): ([\w.]+): ")


def _tracked_run_records() -> list[str]:
    """Every tracked ``*run_metadata*.json``, as ``git ls-files`` prints it (always ``/``).

    Fails, never skips, when git cannot run: the pin must not silently disappear.
    """
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    try:
        out = subprocess.run(
            [
                "git",
                "-C",
                str(REPO_ROOT),
                "ls-files",
                "-z",
                "--",
                "*run_metadata*.json",
            ],
            capture_output=True,
            check=True,
            env=env,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        pytest.fail(f"cannot list tracked run records with git: {exc!r}")
    return [p for p in out.decode("utf-8").split("\0") if p]


def _verdict(relpath: str) -> str:
    """``run_provenance``'s verdict on the file's own ``git`` block, all other fields valid."""
    meta = json.loads((REPO_ROOT / relpath).read_text(encoding="utf-8"))
    git = meta.get("git") if isinstance(meta, dict) else None
    if not isinstance(git, dict):
        return NO_GIT
    record = {
        "config": "c",
        "status": "completed",
        "run_id": "r",
        "git": git,
        "docker_image": _VALID_IMAGE,
    }
    try:
        run_provenance(record, config_id="c", path=REPO_ROOT / relpath)
    except ValueError as exc:
        field = _FIELD_RE.search(str(exc))
        assert field is not None, str(exc)
        return f"refuse {field.group(1)}"
    return ACCEPT


def test_every_tracked_run_record_is_in_the_table():
    tracked = set(_tracked_run_records())
    listed = set(EXPECTED_VERDICTS)

    assert sorted(tracked - listed) == [], (
        "tracked records with no verdict: add a row to EXPECTED_VERDICTS in "
        "tests/test_provenance_missing_dirty.py with the verdict _verdict(path) gives"
    )
    assert sorted(listed - tracked) == [], (
        "table rows for records that are no longer tracked"
    )


def test_every_tracked_run_record_keeps_its_verdict():
    actual = {path: _verdict(path) for path in _tracked_run_records()}
    expected = {path: EXPECTED_VERDICTS.get(path, "<no row>") for path in actual}

    assert actual == expected


def test_the_baked_commit_source_has_its_on_disk_value():
    # The value records carry. "Defined once" is the AST test in test_benchmarks_metadata.py.
    # Looked up at call time, so a missing name fails this test alone, not the module's collection.
    from mosquito_cfd import _provenance

    assert getattr(_provenance, "BAKED_COMMIT_SOURCE", None) == "docker-image-build-arg"


def test_one_baked_shape_block_gets_two_verdicts():
    # fix-provenance-missing-dirty D4, a deliberate pin on a private function: the field corpus
    # accepts the baked-commit shape, while the bench, judging its own checkout, counts it dirty.
    from mosquito_cfd._provenance import BAKED_COMMIT_SOURCE
    from mosquito_cfd.surrogate_bench.runner import _is_dirty

    git = {"commit": "c" * 40, "source": BAKED_COMMIT_SOURCE}
    record = {
        "config": "c",
        "status": "completed",
        "run_id": "r",
        "git": git,
        "docker_image": _VALID_IMAGE,
    }

    assert _is_dirty(git) is True
    assert (
        run_provenance(record, config_id="c", path=Path("run_metadata.json"))[0]
        == "c" * 40
    )


# --- The real fine pod records (design D5) ---------------------------------------------------

FINE_RUNS_ENV = "MOSQUITO_CFD_FINE_RUNS_ROOT"
_FINE_MANIFEST = REPO_ROOT / "examples" / "prelim_sweep_fine" / "sweep_manifest.json"
_BAKED_KEYS = {"commit", "source"}


def _fine_runs_root() -> Path | None:
    """The pod run directory named by ``MOSQUITO_CFD_FINE_RUNS_ROOT``, or ``None`` to skip.

    Unset or empty: ``None``. Set to anything that is not a directory (a nonexistent path, a
    file, ``" "``): a failure, so a mistyped root can never pass by skipping.
    """
    value = os.environ.get(FINE_RUNS_ENV)
    if not value:
        return None
    root = Path(value)
    if not root.is_dir():
        pytest.fail(f"{FINE_RUNS_ENV}={value!r} is set but is not a directory")
    return root


def _check_fine_runs(root: Path) -> None:
    """Every fine config's pod record passes ``run_provenance`` in the exact baked-commit shape.

    The directory names under ``root`` must be exactly the committed fine manifest's config
    names, so a missing, extra or renamed run fails.
    """
    from mosquito_cfd._manifest import load_manifest_configs
    from mosquito_cfd._provenance import BAKED_COMMIT_SOURCE, read_run_metadata

    expected = {config["name"] for config in load_manifest_configs(_FINE_MANIFEST)}
    found = {path.name for path in root.iterdir()}
    assert found == expected, (sorted(found - expected), sorted(expected - found))
    for config_id in sorted(found):
        path = root / config_id / "run_metadata.json"
        meta = read_run_metadata(path, config_id=config_id)
        run_provenance(meta, config_id=config_id, path=path)
        git = meta["git"]
        assert set(git) == _BAKED_KEYS, (config_id, sorted(git))
        assert git["source"] == BAKED_COMMIT_SOURCE, (config_id, git["source"])


def _write_fine_runs(root: Path, configs, git=None) -> Path:
    """A synthetic pod run directory: one valid record per config."""
    from mosquito_cfd._provenance import BAKED_COMMIT_SOURCE

    for config_id in configs:
        run = root / config_id
        run.mkdir(parents=True)
        record = {
            "config": config_id,
            "status": "completed",
            "run_id": f"{config_id}-run",
            "git": git or {"commit": "c" * 40, "source": BAKED_COMMIT_SOURCE},
            "docker_image": _VALID_IMAGE,
        }
        (run / "run_metadata.json").write_text(json.dumps(record), encoding="utf-8")
    return root


def test_the_synthetic_full_fine_run_set_passes(tmp_path):
    _check_fine_runs(_write_fine_runs(tmp_path, _FINE_CONFIGS))


@pytest.mark.parametrize(
    "change", ["missing_config", "extra_directory", "clean_not_baked", "refused_record"]
)
def test_a_bad_fine_run_set_fails(tmp_path, change):
    configs = list(_FINE_CONFIGS)
    if change == "missing_config":
        configs.pop()
    root = _write_fine_runs(tmp_path, configs)
    if change == "extra_directory":
        (root / "s99_f999_p99").mkdir()
    elif change == "clean_not_baked":
        record = root / configs[0] / "run_metadata.json"
        meta = json.loads(record.read_text(encoding="utf-8"))
        meta["git"] = {"commit": "c" * 40, "dirty": False}
        record.write_text(json.dumps(meta), encoding="utf-8")
    elif change == "refused_record":
        record = root / configs[0] / "run_metadata.json"
        meta = json.loads(record.read_text(encoding="utf-8"))
        meta["status"] = "failed"
        record.write_text(json.dumps(meta), encoding="utf-8")

    with pytest.raises((AssertionError, ValueError)):
        _check_fine_runs(root)


@pytest.mark.parametrize("value", [None, ""], ids=["unset", "empty"])
def test_an_unset_fine_runs_root_skips(monkeypatch, value):
    if value is None:
        monkeypatch.delenv(FINE_RUNS_ENV, raising=False)
    else:
        monkeypatch.setenv(FINE_RUNS_ENV, value)

    assert _fine_runs_root() is None


@pytest.mark.parametrize("kind", ["nonexistent", "file", "space"])
def test_a_fine_runs_root_that_is_not_a_directory_fails(tmp_path, monkeypatch, kind):
    target = {"nonexistent": tmp_path / "nope", "file": tmp_path / "f", "space": " "}[
        kind
    ]
    if kind == "file":
        target.write_text("x", encoding="utf-8")
    monkeypatch.setenv(FINE_RUNS_ENV, str(target))

    with pytest.raises(pytest.fail.Exception):
        _fine_runs_root()


def test_a_fine_runs_root_directory_is_returned(tmp_path, monkeypatch):
    monkeypatch.setenv(FINE_RUNS_ENV, str(tmp_path))

    assert _fine_runs_root() == tmp_path


def test_the_real_fine_pod_records_still_pass():
    """Z: data. Run with MOSQUITO_CFD_FINE_RUNS_ROOT=<fine corpus>/runs (design D5)."""
    root = _fine_runs_root()
    if root is None:
        pytest.skip(
            f"{FINE_RUNS_ENV} is not set (needs the fine corpus's pod run directory)"
        )
    _check_fine_runs(root)
