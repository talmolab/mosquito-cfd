"""The committed phase-harmonics (``h3``) fine surrogate and its figure are tied to their inputs.

add-surrogate-comparison-bench PR 2 commits ``examples/prelim_sweep_fine/surrogate_h3/`` and
``figures_h3/`` beside the shipped ``phase_harmonics = 1`` model (spec: "Committed
phase-harmonics surrogate beside the shipped one"). These tests reconcile them unconditionally:
the h3 model has no stale-by-sign state.

- the recorded features are the three-harmonic list (from JSON on CPU, from the checkpoint on
  the GPU tier);
- every ``<target>_true`` equals the committed ``dataset.parquet`` and ``inputs.hash`` is its
  sha256;
- seeds 1234-1238, 2000 epochs and each seed's 3 validation configurations recomputed from the
  dataset, with the fine corpus's image;
- ``phase_baseline_skill`` recomputes and ``seed_sweep`` agrees with the top-level blocks;
- every predicted configuration is a labelled holdout;
- the figure hashes the h3 predictions and metrics and records ``grid == "fine"``.

The clean-commit check lives in ``test_committed_surrogate_provenance.py``'s parametrisation.
"""

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest
from _mlp_architecture import (
    check_recorded_architecture,
    expected_surrogate_architecture,
)

from mosquito_cfd.force_surrogate.train import (
    TARGET_COLUMNS,
    build_phase_only_baseline,
    compute_baseline_skill,
    filter_converged_beat,
    make_config_splits,
    phase_harmonics_from_features,
)
from mosquito_cfd.surrogate_bench import BENCH_SEEDS

REPO = Path(__file__).resolve().parents[1]
FINE = REPO / "examples" / "prelim_sweep_fine"
SURROGATE_H3 = FINE / "surrogate_h3"
FIGURES_H3 = FINE / "figures_h3"
BENCH = FINE / "bench"
SEEDS = list(BENCH_SEEDS)  # the shipped surrogate's seeds: 1234, then 1235-1238
EPOCHS = 2000
N_HARMONICS = 3
N_FEATURES = 3 + 2 * N_HARMONICS  # three kinematics knobs, sin/cos per harmonic
N_HOLDOUTS = 6
N_VAL_CONFIGS = 3
MIN_PNG_BYTES = 100_000
MIN_CHECKPOINT_BYTES = 10_000


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _meta(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _dataset() -> pd.DataFrame:
    return filter_converged_beat(pd.read_parquet(FINE / "dataset.parquet"))


def test_h3_features_are_three_harmonics_from_json():
    """The recorded feature list (run record and metrics) decodes to H = 3 with 9 entries."""
    features = _meta(SURROGATE_H3 / "run_metadata.json")["features"]
    assert len(features) == N_FEATURES
    assert phase_harmonics_from_features(features) == N_HARMONICS
    metrics = _meta(SURROGATE_H3 / "metrics.json")
    assert metrics["reproducibility"]["features"] == features


@pytest.mark.gpu
def test_h3_checkpoint_feature_names_are_the_recorded_list():
    """GPU tier: the checkpoint's ``feature_names`` equal the recorded list."""
    import torch

    checkpoint = torch.load(
        SURROGATE_H3 / "surrogate.pt", map_location="cpu", weights_only=False
    )
    assert (
        checkpoint["feature_names"]
        == _meta(SURROGATE_H3 / "run_metadata.json")["features"]
    )
    assert checkpoint["target_names"] == list(TARGET_COLUMNS)
    assert checkpoint["seed"] == SEEDS[0]


def test_h3_inputs_hash_is_the_committed_dataset():
    """``inputs.hash`` is the committed fine dataset's sha256 and the image is the corpus's."""
    meta = _meta(SURROGATE_H3 / "run_metadata.json")
    inputs = meta["inputs"]
    assert Path(inputs["file"].replace("\\", "/")).name == "dataset.parquet", inputs
    assert inputs["hash"] == _sha256(FINE / "dataset.parquet")
    assert meta["docker_image"] == _meta(FINE / "run_metadata.json")["docker_image"]
    assert "@sha256:" in meta["docker_image"]


def test_h3_holdout_targets_equal_the_committed_dataset():
    """Every holdout ``<target>_true``, for all six targets, is the dataset's value."""
    holdout = pd.read_parquet(SURROGATE_H3 / "holdout_predictions.parquet")
    dataset = pd.read_parquet(
        FINE / "dataset.parquet", columns=["config_name", "time", *TARGET_COLUMNS]
    )
    joined = holdout.merge(
        dataset, on=["config_name", "time"], how="left", validate="one_to_one"
    )
    assert len(joined) == len(holdout)
    for c in TARGET_COLUMNS:
        assert joined[c].notna().all(), f"{c}: holdout rows absent from dataset.parquet"
        assert (joined[f"{c}_true"] == joined[c]).all(), c


def test_h3_predictions_are_holdouts_only():
    """Every ``config_name`` in the predictions is a labelled holdout, and all six are there."""
    holdout = pd.read_parquet(SURROGATE_H3 / "holdout_predictions.parquet")
    dataset = _dataset()
    held = set(dataset.loc[dataset["split"] == "holdout", "config_name"].astype(str))
    predicted = set(holdout["config_name"].astype(str))
    assert predicted == held
    assert len(held) == N_HOLDOUTS


def test_h3_trained_with_the_shipped_settings():
    """Seeds, epochs, the validation carve, ``cpu_only`` and the image match the shipped model.

    Only the harmonic count and the output paths may differ (spec).
    """
    metrics = _meta(SURROGATE_H3 / "metrics.json")
    shipped = _meta(FINE / "surrogate" / "metrics.json")
    h3_meta = _meta(SURROGATE_H3 / "run_metadata.json")
    seeds = h3_meta["seeds"]
    # The pinned architecture, or absent from a known clean pre-pin 2.1.1 record (#199).
    check_recorded_architecture(
        h3_meta, "model_architecture", expected_surrogate_architecture(h3_meta)
    )
    sweep = metrics["seed_sweep"]
    assert seeds == {"global": SEEDS[0], "sweep": SEEDS[1:]}
    assert sweep["seeds"] == SEEDS
    assert [r["seed"] for r in sweep["runs"]] == SEEDS
    reproducibility = metrics["reproducibility"]
    assert reproducibility["epochs"] == EPOCHS
    assert reproducibility["bitwise"] == "cpu_only"
    for key in (
        "bitwise",
        "deterministic_algorithms",
        "device",
        "epochs",
        "model_selection",
    ):
        assert reproducibility[key] == shipped["reproducibility"][key], key
    dataset = _dataset()
    for run in sweep["runs"]:
        assert len(run["val_configs"]) == N_VAL_CONFIGS, run["seed"]
        split = make_config_splits(dataset, seed=run["seed"])
        assert run["val_configs"] == split.val_configs, run["seed"]
    # Same carve as the shipped model, seed by seed (the carve does not depend on features).
    assert [r["val_configs"] for r in sweep["runs"]] == [
        r["val_configs"] for r in shipped["seed_sweep"]["runs"]
    ]


def test_h3_seed_sweep_is_internally_consistent():
    """The primary run entry's statistics equal the top-level blocks."""
    metrics = _meta(SURROGATE_H3 / "metrics.json")
    sweep = metrics["seed_sweep"]
    assert sweep["primary_seed"] == SEEDS[0]
    primary = sweep["runs"][0]
    for c in TARGET_COLUMNS:
        assert primary["per_target"][c] == {
            "skill": metrics["phase_baseline_skill"]["per_target"][c]["skill"],
            "r2": metrics["per_target"][c]["r2"],
            "rmse": metrics["per_target"][c]["rmse"],
            "config_mean_r2": metrics["config_resolved"][c]["config_mean_r2"],
        }, c
    assert primary["val_configs"] == metrics["reproducibility"]["val_configs"]


def test_h3_phase_baseline_skill_recomputes():
    """``phase_baseline_skill`` recomputed from the dataset and the predictions matches."""
    metrics = _meta(SURROGATE_H3 / "metrics.json")["phase_baseline_skill"]
    holdout = pd.read_parquet(SURROGATE_H3 / "holdout_predictions.parquet")
    dataset = _dataset()
    y_baseline, definition = build_phase_only_baseline(
        dataset, holdout["phase"].to_numpy(dtype=float), list(TARGET_COLUMNS)
    )
    assert metrics["phase_baseline"] == definition
    y_true = holdout[[f"{c}_true" for c in TARGET_COLUMNS]].to_numpy(dtype=float)
    y_pred = holdout[[f"{c}_pred" for c in TARGET_COLUMNS]].to_numpy(dtype=float)
    recomputed = compute_baseline_skill(
        y_true, y_pred, y_baseline, list(TARGET_COLUMNS)
    )
    for c in TARGET_COLUMNS:
        for key, value in recomputed[c].items():
            assert metrics["per_target"][c][key] == pytest.approx(value, abs=1e-12), (
                c,
                key,
            )


def test_h3_figure_is_tied_to_the_h3_surrogate():
    """The figure hashes the h3 predictions and metrics and records the fine grid."""
    meta = _meta(FIGURES_H3 / "run_metadata.json")
    assert meta["inputs"]["hash"] == _sha256(
        SURROGATE_H3 / "holdout_predictions.parquet"
    )
    assert meta["metrics_json_sha256"] == _sha256(SURROGATE_H3 / "metrics.json")
    assert meta["grid"] == "fine"
    sidecar = _meta(FIGURES_H3 / "evidence_figure_metrics.json")
    assert (
        meta["cfd_seconds_per_wingbeat"]
        == sidecar["speedup"]["cfd_seconds_per_wingbeat"]
    )
    # The same CFD denominator as the shipped figure: both are the fine corpus's median.
    shipped = _meta(FINE / "figures" / "evidence_figure_metrics.json")
    assert (
        sidecar["speedup"]["cfd_seconds_per_wingbeat"]
        == shipped["speedup"]["cfd_seconds_per_wingbeat"]
    )


def test_h3_binaries_exist_and_are_well_formed():
    """The committed checkpoint and PNG exist and are not truncated or placeholder files."""
    png = (FIGURES_H3 / "evidence_figure.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > MIN_PNG_BYTES
    checkpoint = (SURROGATE_H3 / "surrogate.pt").read_bytes()
    assert checkpoint[:2] == b"PK" and len(checkpoint) > MIN_CHECKPOINT_BYTES


def test_h3_and_bench_were_produced_from_the_same_commit():
    """The bench and both h3 artifacts record one commit M (design D0)."""
    commits = {
        _meta(path)["git"]["commit"]
        for path in (
            SURROGATE_H3 / "run_metadata.json",
            FIGURES_H3 / "run_metadata.json",
            BENCH / "run_metadata.json",
        )
    }
    assert len(commits) == 1, commits


def test_bench_mlp_h3_interpolation_reproduces_the_committed_h3_model():
    """The bench's ``mlp_h3`` / ``interpolation`` per-seed skills equal ``surrogate_h3/``'s exactly.

    Both come from the same trainer, seeds, carve and ``compute_baseline_skill`` call on the same
    host, so they tie the committed h3 model to the bench entry of the same recipe.
    """
    skills = _meta(BENCH / "summary.json")["per_seed_skill"]["mlp_h3"]["interpolation"]
    runs = {
        r["seed"]: r for r in _meta(SURROGATE_H3 / "metrics.json")["seed_sweep"]["runs"]
    }
    assert sorted(runs) == SEEDS
    for seed in SEEDS:
        for c in TARGET_COLUMNS:
            assert skills[str(seed)][c] == runs[seed]["per_target"][c]["skill"], (
                seed,
                c,
            )
