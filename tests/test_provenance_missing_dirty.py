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
        "tracked records with no verdict in the table"
    )
    assert sorted(listed - tracked) == [], (
        "table rows for records that are no longer tracked"
    )


def test_every_tracked_run_record_keeps_its_verdict():
    actual = {path: _verdict(path) for path in _tracked_run_records()}
    expected = {path: EXPECTED_VERDICTS.get(path, "<no row>") for path in actual}

    assert actual == expected


def test_the_baked_commit_source_is_defined_once_in_provenance():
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
