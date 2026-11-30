"""Committed records and the pinned MLP architecture (change pin-force-mlp-architecture, #199).

Scenarios "Committed surrogate records without the field are read as the 2.1.1 defaults"
(force-surrogate) and "The committed bench record without the field is read as the 2.1.1
defaults" and "Committed MLP parameter counts match the recorded shapes"
(surrogate-comparison-bench). CPU tier. The committed files are read, never modified.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
from _mlp_architecture import (
    DEFAULTS_VERSION,
    DOCTORINGS,
    PRE_PIN_TRAINING_COMMITS,
    check_recorded_architecture,
    doctored,
    expected_bench_architecture,
    expected_surrogate_architecture,
    fully_connected_param_count,
)

from mosquito_cfd.force_surrogate.train import model_architecture
from mosquito_cfd.surrogate_bench.runner import MLP_ENTRIES

REPO = Path(__file__).resolve().parents[1]
FINE = REPO / "examples" / "prelim_sweep_fine"

# (id, run_metadata.json, key, expected-value builder)
RECORDS = (
    (
        "coarse-surrogate",
        REPO / "examples" / "prelim_sweep" / "surrogate" / "run_metadata.json",
        "model_architecture",
        expected_surrogate_architecture,
    ),
    (
        "fine-surrogate",
        FINE / "surrogate" / "run_metadata.json",
        "model_architecture",
        expected_surrogate_architecture,
    ),
    (
        "fine-surrogate-h3",
        FINE / "surrogate_h3" / "run_metadata.json",
        "model_architecture",
        expected_surrogate_architecture,
    ),
    (
        "fine-bench",
        FINE / "bench" / "run_metadata.json",
        "mlp_architecture",
        lambda meta: expected_bench_architecture(),
    ),
)
RECORD_IDS = [r[0] for r in RECORDS]


def _meta(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# --- The helper, on synthetic records ------------------------------------------------------------

ARCH = model_architecture(5, 6, hidden=64, num_layers=3)


PRE_PIN_COMMIT = sorted(PRE_PIN_TRAINING_COMMITS)[0]
PRE_PIN_GIT = {"commit": PRE_PIN_COMMIT, "dirty": False}


def _synthetic(**fields) -> dict:
    return {
        "library_versions": {"physicsnemo": DEFAULTS_VERSION},
        "git": dict(PRE_PIN_GIT),
        **fields,
    }


def test_present_and_equal_passes():
    check_recorded_architecture(
        _synthetic(model_architecture=dict(ARCH)), "model_architecture", ARCH
    )


def test_absent_from_a_pre_pin_2_1_1_record_passes():
    check_recorded_architecture(_synthetic(), "model_architecture", ARCH)


@pytest.mark.parametrize(
    "record",
    [
        _synthetic(model_architecture={**ARCH, "layer_size": 32}),
        _synthetic(model_architecture={**ARCH, "weight_fact": 0}),
        _synthetic(model_architecture=None),
        _synthetic(model_architecture={k: v for k, v in ARCH.items() if k != "class"}),
        _synthetic(library_versions={"physicsnemo": "2.2.0"}),
        _synthetic(library_versions={}),
        _synthetic(library_versions=None),
        _synthetic(library_versions=["physicsnemo", DEFAULTS_VERSION]),
        _synthetic(library_versions="2.1.1"),
        {"git": dict(PRE_PIN_GIT)},
        _synthetic(git={"commit": "f" * 40, "dirty": False}),
        _synthetic(git={"commit": PRE_PIN_COMMIT, "dirty": True}),
        _synthetic(git={"commit": PRE_PIN_COMMIT}),
        _synthetic(git=None),
        _synthetic(git={"commit": [PRE_PIN_COMMIT], "dirty": False}),
        {"library_versions": {"physicsnemo": DEFAULTS_VERSION}},
    ],
    ids=[
        "different",
        "int-for-bool",
        "null",
        "partial",
        "other-version",
        "no-version",
        "null-versions",
        "list-versions",
        "string-versions",
        "no-versions",
        "post-pin-commit",
        "dirty",
        "dirty-unknown",
        "null-git",
        "list-commit",
        "no-git",
    ],
)
def test_each_bad_record_fails_naming_the_key(record):
    with pytest.raises(AssertionError, match="model_architecture"):
        check_recorded_architecture(record, "model_architecture", ARCH)


# --- The committed records -----------------------------------------------------------------------


@pytest.mark.parametrize(("name", "path", "key", "expected"), RECORDS, ids=RECORD_IDS)
def test_committed_record_passes(name, path, key, expected):
    meta = _meta(path)
    check_recorded_architecture(meta, key, expected(meta))


@pytest.mark.parametrize("doctoring", list(DOCTORINGS))
@pytest.mark.parametrize(("name", "path", "key", "expected"), RECORDS, ids=RECORD_IDS)
def test_committed_record_doctored_fails(name, path, key, expected, doctoring):
    meta = _meta(path)
    want = expected(meta)
    check_recorded_architecture(meta, key, want)  # the undoctored copy passes first
    bad = doctored(meta, key, doctoring, want)
    with pytest.raises(AssertionError, match=key):
        check_recorded_architecture(bad, key, want)
    assert _meta(path) == meta  # the committed file was not touched


def test_committed_bench_n_params_match_the_closed_form():
    results = pd.read_parquet(
        FINE / "bench" / "results.parquet", columns=["entry", "n_params"]
    )
    for entry, e in MLP_ENTRIES.items():
        recorded = set(results.loc[results["entry"] == entry, "n_params"].astype(int))
        assert recorded, entry
        want = fully_connected_param_count(
            3 + 2 * e["phase_harmonics"], e["hidden"], e["num_layers"]
        )
        assert recorded == {want}, (entry, recorded, want)


def test_closed_form_known_answers():
    """The shapes' counts, as recorded by the committed bench (math review, 2026-11-30)."""
    assert fully_connected_param_count(5, 64, 3) == 9094
    assert fully_connected_param_count(9, 64, 3) == 9350
    assert fully_connected_param_count(5, 256, 5) == 266246
    assert fully_connected_param_count(9, 256, 5) == 267270
