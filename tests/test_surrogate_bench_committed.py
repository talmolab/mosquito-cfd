"""The committed comparison-bench results are consistent with their inputs (F3a, PR 2).

``examples/prelim_sweep_fine/bench/`` (or ``$SURROGATE_BENCH_DIR``, so these checks can run
against a scratch run before it is copied in; the README and h3 tests always read the committed
``bench/``) is checked on the CPU tier, without torch (spec: "Committed bench results are
consistent with their inputs", "The interpolation MLP rows reproduce the shipped surrogate",
"The committed recompute stays fast"; design D7):

- ``summary.json`` has exactly the runner's keys;
- every summary block derived from ``results.parquet`` (pooled metrics, seed ranges,
  ``per_seed_skill``, the face metrics without holdouts, the like-for-like view, the holdout
  overlap) recomputes to ``1e-12``;
- the splits and each seed's validation carve recompute from the dataset;
- a ridge-only run of the bench on CPU (``run_bench``) recomputes, from the dataset, the ridge
  rows and selection records (``rtol = 1e-8``, ``atol = 1e-9`` only where a value may be near
  zero; discrete outputs exactly), the ridge entries' gate verdicts, the data-only wrap jumps,
  normal-peak wrap distances and gate reasons. A split committed as fragile is refitted at its
  committed point with ``SelectionNotRecheckedWarning`` (``ridge.recheck_split``);
- every gate verdict agrees with its margin, and every entry's yardsticks equal the ridge's;
- ``mlp_h1`` / ``interpolation`` reproduces the shipped ``metrics.json`` exactly, after its
  host, GPU, driver, ``torch`` and ``physicsnemo`` preconditions;
- the metadata names the committed fine and coarse datasets, the corpus's digest, the six entries
  in run order and ``runner.MLP_ENTRIES``.

The MLP rows and the MLP entries' gate errors need the trained networks' grid predictions, which
are not committed; they are not recomputed here (design D7: "MLP rows are not otherwise
recomputed in CI").

Each check is a ``check_*`` function raising ``AssertionError``; the negative tests feed it a
perturbed copy of the committed artifacts against the one cached recompute and name the reason
the guard must give.
"""

import copy
import hashlib
import json
import math
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from _mlp_architecture import check_recorded_architecture, expected_bench_architecture

from mosquito_cfd.force_surrogate.train import _json_safe
from mosquito_cfd.surrogate_bench import BENCH_SCOPE, BENCH_SEEDS, metrics
from mosquito_cfd.surrogate_bench.gate import ALL_ZERO_REASON
from mosquito_cfd.surrogate_bench.gate import verdict as gate_verdict
from mosquito_cfd.surrogate_bench.ridge import (
    FRAGILE_MARGIN,
    SelectionNotRecheckedWarning,
    recheck_split,
)
from mosquito_cfd.surrogate_bench.runner import (
    ENTRIES,
    HOLDOUT_STATUS,
    MLP_ENTRIES,
    TARGETS,
    run_bench,
)
from mosquito_cfd.surrogate_bench.splits import BenchSplit, build_splits, carve_split

REPO = Path(__file__).resolve().parents[1]
FINE = REPO / "examples" / "prelim_sweep_fine"
COARSE = REPO / "examples" / "prelim_sweep"
# An empty value means "unset", never the current directory.
BENCH_DIR = Path(os.environ.get("SURROGATE_BENCH_DIR") or FINE / "bench")
RIDGE_ENTRIES = ("ridge", "ridge_fixed")
DEFAULT_EPOCHS = 2000

SUMMARY_RTOL = 1e-12
RIDGE_RTOL = 1e-8
RIDGE_ATOL = 1e-9
RANK_TOL_RTOL = 1e-12
DROPPED_SIGMA_CEILING = 1e-13
SPEC_FRAGILE_MARGIN = 1e-6
RECOMPUTE_LIMIT_S = 120.0
# Reason prefixes of gate.verdict's no-margin outcomes (pinned by a test below).
NAN_ERROR_REASON = "a seed's error is NaN"
NAN_YARDSTICK_REASON = "the yardstick is NaN"
EXPECTED_TARGET_BEAT = (
    1  # the second beat of 2-beat runs (the corpus this bench is from)
)
MIN_PNG_BYTES = 10_000

# Result columns compared exactly / to the ridge tolerance; the timing columns are not compared.
_DISCRETE_RESULT_COLUMNS = (
    "entry",
    "split",
    "seed",
    "target",
    "config_name",
    "n_rows",
    "n_grid",
    "n_params",
)
_FLOAT_RESULT_COLUMNS = (
    "sse",
    "sse_baseline",
    "grid_sse",
    "baseline_grid_sse",
    "peak_t",
    "rmse_frac_config_peak",
    "rmse_frac_component_peak",
    "baseline_rmse_frac_component_peak",
)
_NEAR_ZERO_RESULT_COLUMNS = ("skill",)
# Selection-record floats; the margin and the runner-up gap may be near zero.
_SELECTION_FLOATS = (
    "chosen_score",
    "star_score",
    "star_se",
    "fold_share_star",
    "fold_share_chosen",
    "threshold",
)
_SELECTION_NEAR_ZERO = ("selection_margin", "runner_up_gap")
_SELECTION_DISCRETE = ("at_grid_edge", "star_at_grid_edge")
_RIDGE_RECORD_KEYS = {"point", "rank", "n_params", "selection"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _meta(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _as_json(obj: Any) -> Any:
    """The value as ``write_json`` stores it (NaN as ``null``, int keys as strings)."""
    return json.loads(json.dumps(_json_safe(obj)))


@dataclass
class Bench:
    """A bench run's artifacts, loaded."""

    results: pd.DataFrame
    summary: dict
    splits: dict
    metadata: dict


def load_bench(directory: Path) -> Bench:
    return Bench(
        results=pd.read_parquet(directory / "results.parquet"),
        summary=_meta(directory / "summary.json"),
        splits=_meta(directory / "splits.json"),
        metadata=_meta(directory / "run_metadata.json"),
    )


def _copy(bench: Bench) -> Bench:
    return Bench(
        results=bench.results.copy(deep=True),
        summary=copy.deepcopy(bench.summary),
        splits=copy.deepcopy(bench.splits),
        metadata=copy.deepcopy(bench.metadata),
    )


# --- Tolerant tree comparison -----------------------------------------------------------------


def _close(got: float, want: float, *, rtol: float, atol: float) -> bool:
    if math.isnan(got) or math.isnan(want):
        return math.isnan(got) and math.isnan(want)
    return abs(got - want) <= atol + rtol * abs(want)


def assert_tree_close(
    committed: Any, recomputed: Any, *, rtol: float, atol: float = 0.0, path: str = ""
) -> None:
    """Equal structure and non-float leaves (type included); float leaves within
    ``atol + rtol·|recomputed|``."""
    if isinstance(recomputed, dict):
        assert isinstance(committed, dict), f"{path}: {committed!r} is not an object"
        assert set(committed) == set(recomputed), (
            f"{path}: keys {sorted(set(committed) ^ set(recomputed))} differ"
        )
        for key in recomputed:
            assert_tree_close(
                committed[key],
                recomputed[key],
                rtol=rtol,
                atol=atol,
                path=f"{path}.{key}",
            )
    elif isinstance(recomputed, list):
        assert isinstance(committed, list), f"{path}: {committed!r} is not a list"
        assert len(committed) == len(recomputed), f"{path}: length differs"
        for k, (c, r) in enumerate(zip(committed, recomputed, strict=True)):
            assert_tree_close(c, r, rtol=rtol, atol=atol, path=f"{path}[{k}]")
    elif isinstance(recomputed, float):
        assert isinstance(committed, int | float) and not isinstance(committed, bool), (
            f"{path}: {committed!r} is not a number"
        )
        assert _close(float(committed), recomputed, rtol=rtol, atol=atol), (
            f"{path}: committed {committed!r} != recomputed {recomputed!r}"
        )
    else:
        assert type(committed) is type(recomputed) and committed == recomputed, (
            f"{path}: committed {committed!r} != {recomputed!r}"
        )


# --- Inputs ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def bench() -> Bench:
    return load_bench(BENCH_DIR)


@pytest.fixture(scope="module")
def dataset() -> pd.DataFrame:
    return pd.read_parquet(FINE / "dataset.parquet")


@pytest.fixture(scope="module")
def target_frame(dataset) -> pd.DataFrame:
    return metrics.target_beat_frame(dataset)


@pytest.fixture(scope="module")
def shipped() -> tuple[dict, dict]:
    return (
        _meta(FINE / "surrogate" / "metrics.json"),
        _meta(FINE / "surrogate" / "run_metadata.json"),
    )


def _bench_splits(splits_json: dict) -> dict[str, BenchSplit]:
    return {
        name: BenchSplit(name, tuple(s["train"]), tuple(s["test"]))
        for name, s in splits_json.items()
    }


# --- Checks: metadata, scope, splits, coverage ---------------------------------------------------


def check_metadata(bench: Bench) -> None:
    meta = bench.metadata
    assert meta["entries"] == list(ENTRIES), meta["entries"]
    assert meta["mlp_hyperparameters"] == {
        e: dict(v) for e, v in MLP_ENTRIES.items()
    }, meta["mlp_hyperparameters"]
    # The pinned architecture, or absent from a known clean pre-pin 2.1.1 record (#199).
    check_recorded_architecture(meta, "mlp_architecture", expected_bench_architecture())
    inputs = meta["inputs"]
    assert inputs["dataset_sha256"] == _sha256(FINE / "dataset.parquet")
    assert inputs["coarse_dataset_sha256"] == _sha256(COARSE / "dataset.parquet")
    assert meta["docker_image"] == _meta(FINE / "run_metadata.json")["docker_image"]
    assert "@sha256:" in meta["docker_image"]
    assert meta["seeds"] == list(BENCH_SEEDS)
    assert meta["device"] == "cuda"
    assert meta["epochs"] == DEFAULT_EPOCHS
    assert meta["git"]["dirty"] is False, meta["git"]
    assert isinstance(meta["timestamp"], str) and meta["timestamp"]


def check_scope(bench: Bench) -> None:
    summary = bench.summary
    assert summary["scope"] == BENCH_SCOPE
    assert summary["entries"] == list(ENTRIES)
    assert summary["seeds"] == list(BENCH_SEEDS)
    assert summary["holdout_status"] == _as_json(HOLDOUT_STATUS)


def check_splits(bench: Bench, target_frame: pd.DataFrame) -> None:
    splits = build_splits(target_frame)
    recomputed = {
        name: {
            "train": list(s.train),
            "test": list(s.test),
            "validation": {
                str(seed): carve_split(s, seed=seed).val_configs for seed in BENCH_SEEDS
            },
        }
        for name, s in splits.items()
    }
    assert list(bench.splits) == list(recomputed), "split names or order differ"
    for name, split in recomputed.items():
        assert bench.splits[name] == split, f"split {name} differs from the dataset's"


def check_results_coverage(bench: Bench) -> None:
    """One row per entry, split, seed, target and test configuration; nothing else."""
    rows = bench.results
    assert list(rows["entry"].unique()) == list(ENTRIES)
    assert not rows.duplicated(
        ["entry", "split", "seed", "target", "config_name"]
    ).any(), "duplicated result rows"
    for entry, group in rows.groupby("entry", sort=False):
        assert set(group["split"]) == set(bench.splits), f"{entry}: splits differ"
    for (entry, split), group in rows.groupby(["entry", "split"], sort=False):
        want_seeds = list(BENCH_SEEDS) if entry in MLP_ENTRIES else [0]
        assert sorted(group["seed"].unique()) == want_seeds, (entry, split)
        test = sorted(bench.splits[split]["test"])
        assert sorted(group["config_name"].unique()) == test, (entry, split)
        for key, cell in group.groupby(["seed", "config_name"], sort=False):
            assert sorted(cell["target"]) == sorted(TARGETS), (entry, split, key)


# --- Checks: summary from results.parquet ------------------------------------------------------


def recompute_summary(bench: Bench) -> dict[str, Any]:
    """Every summary block that ``results.parquet`` and the splits determine."""
    table = bench.results
    splits = _bench_splits(bench.splits)
    holdouts = list(splits["interpolation"].test)
    pooled = metrics.pooled(table)
    per_seed: dict[str, Any] = {e: {} for e in ENTRIES}
    for (entry, split), group in pooled.groupby(["entry", "split"], sort=False):
        if entry not in MLP_ENTRIES:
            continue
        per_seed[entry][split] = {
            str(seed): {
                t: float(g.loc[g["target"] == t, "skill"].iloc[0]) for t in TARGETS
            }
            for seed, g in group.groupby("seed", sort=True)
        }
    return _as_json(
        {
            "pooled": pooled.to_dict(orient="records"),
            "seed_ranges": metrics.seed_ranges(pooled).to_dict(orient="records"),
            "per_seed_skill": per_seed,
            "holdout_overlap": metrics.holdout_overlap(splits, holdouts),
            "faces_without_holdouts": metrics.faces_without_holdouts(
                table, splits, holdouts
            ).to_dict(orient="records"),
            "like_for_like": metrics.like_for_like(table, splits, holdouts),
        }
    )


def check_summary(bench: Bench, recomputed: dict[str, Any]) -> None:
    for key, value in recomputed.items():
        assert_tree_close(
            bench.summary[key], value, rtol=SUMMARY_RTOL, atol=0.0, path=key
        )
    assert list(bench.summary["holdout_overlap"]) == list(bench.splits), (
        "holdout_overlap is not in split order"
    )


def check_summary_keys(bench: Bench, fresh: Bench) -> None:
    """Exactly the runner's top-level keys, the target beat and the beat count."""
    assert set(bench.summary) == set(fresh.summary), (
        f"summary keys differ: {sorted(set(bench.summary) ^ set(fresh.summary))}"
    )
    assert bench.summary["target_beat"] == fresh.summary["target_beat"]
    assert bench.summary["target_beat"] == EXPECTED_TARGET_BEAT
    assert bench.summary["n_beats"] == fresh.summary["n_beats"]


# --- Checks: the ridge rows, records and gate from a ridge-only run ---------------------------


def run_ridge_only(dataset: pd.DataFrame, out_dir: Path) -> Bench:
    """The bench's own ridge entries, rerun on CPU from the committed datasets."""
    run_bench(
        frame=dataset,
        coarse_frame=pd.read_parquet(COARSE / "dataset.parquet"),
        out_dir=out_dir,
        docker_image_digest=_meta(FINE / "run_metadata.json")["docker_image"],
        timestamp="recompute",
        dataset_sha256=_sha256(FINE / "dataset.parquet"),
        git_state={"commit": "recompute", "branch": "recompute", "dirty": False},
        hardware={},
        device="cpu",
        entries=list(RIDGE_ENTRIES),
    )
    return load_bench(out_dir)


def _score(
    model: Any, entry: str, name: str, split: BenchSplit, target_frame: pd.DataFrame
) -> pd.DataFrame:
    test = target_frame[target_frame["config_name"].isin(split.test)]
    grid = metrics.grid_frame(target_frame, sorted(split.test))
    grid_pred = model.predict(grid)
    return metrics.score_split_seed(
        entry=entry,
        split=name,
        seed=0,
        target_frame=target_frame,
        test_configs=split.test,
        y_pred=model.predict(test),
        predict_grid=lambda _g: grid_pred,
        grid=grid,
        baseline=metrics.split_baseline(target_frame, split.train, TARGETS),
        truth=metrics.grid_truth(target_frame, TARGETS),
        peaks=metrics.component_peaks(target_frame, TARGETS),
        targets=TARGETS,
        extra={"n_params": model.n_params},
    )


def fragile_refit(
    bench: Bench, target_frame: pd.DataFrame, name: str
) -> dict[str, Any]:
    """``ridge`` on a split committed as fragile: refit at the committed point, with a warning."""
    split = _bench_splits(bench.splits)[name]
    committed = bench.summary["ridge"]["ridge"][name]["selection"]
    with pytest.warns(SelectionNotRecheckedWarning):
        model = recheck_split(target_frame, TARGETS, split.train, committed, name=name)
    return {
        "rows": _score(model, "ridge", name, split, target_frame),
        "point": [model.n_harmonics, model.degree, model.alpha],
        "rank": _as_json(model.rank),
        "n_params": model.n_params,
    }


def recompute_ridge(
    bench: Bench, target_frame: pd.DataFrame, fresh: Bench
) -> dict[str, Any]:
    """Per ``"entry|split"``: the fresh run's rows and record, refitted where committed fragile."""
    out: dict[str, Any] = {}
    for entry in RIDGE_ENTRIES:
        for name in bench.splits:
            record = fresh.summary["ridge"][entry][name]
            rows = fresh.results[
                (fresh.results["entry"] == entry) & (fresh.results["split"] == name)
            ]
            item = {
                "rows": rows,
                "point": record["point"],
                "rank": record["rank"],
                "n_params": record["n_params"],
                "selection": record["selection"],
            }
            committed = bench.summary["ridge"].get(entry, {}).get(name)
            if (
                entry == "ridge"
                and committed
                and committed["selection"]["selection_fragile"]
            ):
                item.update(fragile_refit(bench, target_frame, name))
            out[f"{entry}|{name}"] = item
    return out


def _check_rank_record(committed: dict, recomputed: dict, where: str) -> None:
    for key in ("P", "rank"):
        assert committed[key] == recomputed[key], f"{where}.{key}"
    assert _close(
        committed["tolerance"], recomputed["tolerance"], rtol=RANK_TOL_RTOL, atol=0.0
    ), f"{where}.tolerance"
    assert _close(
        committed["sigma_retained"],
        recomputed["sigma_retained"],
        rtol=RIDGE_RTOL,
        atol=0.0,
    ), (
        f"{where}.sigma_retained {committed['sigma_retained']} != "
        f"{recomputed['sigma_retained']}"
    )
    # A dropped singular value is round-off: never compared by value (design D7).
    got, want = committed["sigma_dropped"], recomputed["sigma_dropped"]
    if want is None or got is None:
        assert got is None and want is None, (
            f"{where}.sigma_dropped is null on one side only: {got} vs {want}"
        )
    else:
        for side, value, tol in (
            ("committed", got, committed["tolerance"]),
            ("recomputed", want, recomputed["tolerance"]),
        ):
            assert value < tol and value < DROPPED_SIGMA_CEILING, (
                f"{where}.sigma_dropped ({side}) {value} is not below the rank tolerance "
                f"{tol} and {DROPPED_SIGMA_CEILING}"
            )


def _check_selection(committed: dict, recomputed: dict, where: str) -> None:
    margin = recomputed["selection_margin"]
    assert committed["selection_fragile"] == bool(margin <= FRAGILE_MARGIN), (
        f"{where}: committed selection_fragile {committed['selection_fragile']} but the "
        f"recomputed margin is {margin}"
    )
    if not committed["selection_fragile"]:
        for key in ("chosen", "theta_star"):
            assert list(committed[key]) == list(recomputed[key]), f"{where}.{key}"
        for key in _SELECTION_DISCRETE:
            assert committed[key] == recomputed[key], f"{where}.{key}"
    for key in _SELECTION_FLOATS:
        assert _close(committed[key], recomputed[key], rtol=RIDGE_RTOL, atol=0.0), (
            f"{where}.{key} {committed[key]} != {recomputed[key]}"
        )
    for key in _SELECTION_NEAR_ZERO:
        assert _close(
            committed[key], recomputed[key], rtol=RIDGE_RTOL, atol=RIDGE_ATOL
        ), f"{where}.{key} {committed[key]} != {recomputed[key]}"
    assert set(committed) == set(recomputed), f"{where}: selection keys differ"
    ranks = _as_json(recomputed["ranks"])
    assert set(committed["ranks"]) == set(ranks), f"{where}.ranks keys"
    for d, record in ranks.items():
        old = committed["ranks"][d]
        for key in ("min_fold_rank", "n_deficient_folds"):
            assert old[key] == record[key], f"{where}.ranks[{d}].{key}"
        _check_rank_record(old, record, f"{where}.ranks[{d}]")


def _check_rows(
    committed_rows: pd.DataFrame, fresh_rows: pd.DataFrame, where: str
) -> None:
    mine = committed_rows.sort_values(["target", "config_name"], kind="stable")
    want = fresh_rows.sort_values(["target", "config_name"], kind="stable")
    assert len(mine) == len(want), f"{where}: row count"
    for col in _DISCRETE_RESULT_COLUMNS:
        assert mine[col].tolist() == want[col].tolist(), f"{where}.{col}"
    for cols, atol in (
        (_FLOAT_RESULT_COLUMNS, 0.0),
        (_NEAR_ZERO_RESULT_COLUMNS, RIDGE_ATOL),
    ):
        for col in cols:
            for got, ref in zip(
                mine[col].to_numpy(float), want[col].to_numpy(float), strict=True
            ):
                assert _close(got, ref, rtol=RIDGE_RTOL, atol=atol), (
                    f"{where}.{col}: committed {got!r} != recomputed {ref!r}"
                )


def check_ridge(bench: Bench, recomputed: dict[str, Any]) -> None:
    rows = bench.results
    for entry in RIDGE_ENTRIES:
        assert set(bench.summary["ridge"][entry]) == set(bench.splits), (
            f"{entry}: ridge records do not cover exactly the splits"
        )
    for key, fresh in recomputed.items():
        entry, name = key.split("|", 1)
        where = f"{entry}/{name}"
        record = bench.summary["ridge"][entry][name]
        assert set(record) == _RIDGE_RECORD_KEYS, (
            f"{where}: record keys {sorted(record)}"
        )
        assert record["n_params"] == fresh["n_params"], f"{where}.n_params"
        if entry == "ridge":
            _check_selection(record["selection"], fresh["selection"], where)
        else:
            assert record["selection"] is None, f"{where}: ridge_fixed has a selection"
        assert list(record["point"]) == list(fresh["point"]), f"{where}.point"
        _check_rank_record(record["rank"], fresh["rank"], f"{where}.rank")
        mine = rows[(rows["entry"] == entry) & (rows["split"] == name)]
        _check_rows(mine, fresh["rows"], where)


def _verdict_records(gate: dict):
    for entry, block in gate["entries"].items():
        for component, yardsticks in block["components"].items():
            for yardstick, record in yardsticks.items():
                yield entry, component, yardstick, record


_NO_MARGIN_VERDICTS = ("not_applicable", "unavailable")
# Lab-component yardsticks whose error is the full-grid RMS over the target peak, i.e. the
# committed ``rmse_frac_component_peak`` (gate.config_errors "full"), so every entry's margin
# against them recomputes from ``results.parquet`` without grid predictions.
_RMS_YARDSTICKS = ("coarse_vs_fine", "coarse_vs_fine_scaled")


def _rms_margin(
    results: pd.DataFrame, entry: str, target: str, yardstick: dict[str, float]
) -> dict[str, Any]:
    """The verdict record ``gate.verdict`` gives for an entry's lab component on
    ``interpolation``, from the committed per-seed ``rmse_frac_component_peak``.

    The configurations are passed in the record's own yardstick order (``component_verdicts``'
    order), so NaN precedence and the 0/0 rule are ``verdict``'s own; a JSON ``null`` yardstick
    is the NaN ``_json_safe`` wrote.
    """
    rows = results[
        (results["entry"] == entry)
        & (results["split"] == "interpolation")
        & (results["target"] == target)
    ].sort_values("seed", kind="stable")
    assert set(rows["config_name"]) == set(yardstick), (
        f"{entry}.{target}: configurations differ"
    )
    errors = {
        c: rows.loc[rows["config_name"] == c, "rmse_frac_component_peak"].tolist()
        for c in yardstick
    }
    values = {c: math.nan if y is None else float(y) for c, y in yardstick.items()}
    return gate_verdict(errors, values)


def check_gate(bench: Bench, fresh: Bench) -> None:
    """The ridge entries' gate and every data-only gate input recompute; every entry has the
    ridge's components and yardsticks, with the same records where no margin applies; every
    verdict agrees with its margin; the lab-component margins against the coarse-vs-fine
    yardsticks recompute from ``results.parquet`` for every entry."""
    gate, new = bench.summary["gate"], fresh.summary["gate"]
    assert gate["provisional"] is True
    for key in ("reasons", "holdout_statement", "reason_notes"):
        assert gate[key] == new[key], f"gate.{key} differs from the recompute"
    assert set(gate) == set(new), f"gate keys {sorted(set(gate) ^ set(new))}"
    assert list(gate["entries"]) == list(ENTRIES), "gate entries differ"
    for entry in RIDGE_ENTRIES:
        assert_tree_close(
            gate["entries"][entry],
            new["entries"][entry],
            rtol=RIDGE_RTOL,
            atol=RIDGE_ATOL,
            path=f"gate.entries.{entry}",
        )
    # Data-only, but through trig whose last bits depend on the CPU's SIMD path (measured
    # Windows vs WSL2: 3.6e-13 relative), so the ridge tolerance, not the summary one.
    for key in ("wrap_jumps", "peak_wrap_distance"):
        assert_tree_close(
            bench.summary[key], fresh.summary[key], rtol=RIDGE_RTOL, path=key
        )
    reference = gate["entries"]["ridge"]["components"]
    for entry, block in gate["entries"].items():
        for key in ("holdout_informed", "holdout_reason"):
            assert block[key] == HOLDOUT_STATUS[entry][key], f"gate.{entry}.{key}"
        assert set(block) == {"holdout_informed", "holdout_reason", "components"}, entry
        assert set(block["components"]) == set(reference), (
            f"gate.{entry}: components differ from the ridge's"
        )
        for component, yardsticks in block["components"].items():
            assert set(yardsticks) == set(reference[component]), (
                f"gate.{entry}.{component}: yardsticks differ from the ridge's"
            )
    for entry, component, yardstick, record in _verdict_records(gate):
        where = f"gate.{entry}.{component}.{yardstick}"
        ref = reference[component][yardstick]
        if (
            ref["verdict"] in _NO_MARGIN_VERDICTS
            or record["verdict"] in _NO_MARGIN_VERDICTS
        ):
            assert record == ref, f"{where}: record differs from the ridge's {ref}"
            continue
        assert record.get("yardstick") == ref.get("yardstick"), (
            f"{where}: yardstick differs from the ridge's"
        )
        assert record["verdict"] in ("inside", "outside"), where
        margin = record.get("margin")
        if margin is None:  # only a NaN error or an all-zero comparison has no margin
            reason = str(record.get("reason", ""))
            # verdict(): all 0/0 is inside (every worst error <= its yardstick); NaN is outside.
            assert (record["verdict"] == "inside" and reason == ALL_ZERO_REASON) or (
                record["verdict"] == "outside"
                and reason.startswith((NAN_ERROR_REASON, NAN_YARDSTICK_REASON))
            ), (
                f"{where}: verdict {record['verdict']} with no margin and reason {reason!r}"
            )
        elif margin == "inf":
            assert record["verdict"] == "inside", f"{where}: verdict with margin inf"
        else:
            assert isinstance(margin, int | float) and not isinstance(margin, bool), (
                where
            )
            assert (record["verdict"] == "inside") == (margin >= 1.0), (
                f"{where}: verdict {record['verdict']} with margin {margin}"
            )
        if component in TARGETS and yardstick in _RMS_YARDSTICKS:
            # The recompute follows the record's own configuration order (verdict's NaN
            # precedence), so pin that order to the runner's: sorted test configurations.
            order = list(record["yardstick"])
            assert order == sorted(order), (
                f"{where}: yardstick configurations not in the runner's sorted order"
            )
            want = _rms_margin(bench.results, entry, component, record["yardstick"])
            assert record["verdict"] == want["verdict"], (
                f"{where}: verdict {record['verdict']} but the recomputed errors say "
                f"{want['verdict']}"
            )
            if want["margin"] is None:
                assert margin is None and record.get("reason") == want["reason"], (
                    f"{where}: margin {margin} but recomputed none ({want['reason']})"
                )
            else:
                got = math.inf if margin == "inf" else float(margin)
                ref = math.inf if want["margin"] == "inf" else float(want["margin"])
                assert _close(got, ref, rtol=SUMMARY_RTOL, atol=0.0), (
                    f"{where}: margin {margin} != recomputed {want['margin']}"
                )


# --- Checks: the mlp_h1 regression --------------------------------------------------------


def check_mlp_h1_regression(
    bench: Bench, shipped_metrics: dict, shipped_meta: dict
) -> None:
    """Preconditions first, then exact equality with the shipped seed sweep."""
    mine, theirs = bench.metadata, shipped_meta
    assert mine["hardware"]["hostname"] == theirs["hardware"]["hostname"]
    assert mine["hardware"]["gpus"] and theirs["hardware"]["gpus"], "no GPU recorded"
    for key in ("model", "driver_version"):
        assert [g[key] for g in mine["hardware"]["gpus"]] == [
            g[key] for g in theirs["hardware"]["gpus"]
        ], key
    for lib in ("torch", "physicsnemo"):
        assert mine["library_versions"][lib] == theirs["library_versions"][lib], lib
    skills = bench.summary["per_seed_skill"]["mlp_h1"]["interpolation"]
    runs = {r["seed"]: r for r in shipped_metrics["seed_sweep"]["runs"]}
    assert sorted(runs) == list(BENCH_SEEDS)
    assert sorted(skills, key=int) == [str(s) for s in BENCH_SEEDS]
    for seed in BENCH_SEEDS:
        assert set(skills[str(seed)]) == set(TARGETS), seed
        for t in TARGETS:
            got = skills[str(seed)][t]
            want = runs[seed]["per_target"][t]["skill"]
            assert got == want, f"seed {seed} {t}: {got!r} != shipped {want!r}"


# --- The committed artifacts -------------------------------------------------------------------


@pytest.fixture(scope="module")
def recomputed(bench, dataset, target_frame, tmp_path_factory) -> dict[str, Any]:
    t0 = time.perf_counter()
    summary = recompute_summary(bench)
    fresh = run_ridge_only(dataset, tmp_path_factory.mktemp("ridge_only") / "bench")
    ridge = recompute_ridge(bench, target_frame, fresh)
    return {
        "summary": summary,
        "fresh": fresh,
        "ridge": ridge,
        "seconds": time.perf_counter() - t0,
    }


def test_metadata_names_the_corpus_entries_and_architectures(bench):
    check_metadata(bench)


def test_summary_carries_the_scope_and_holdout_status(bench):
    check_scope(bench)


def test_splits_recompute_from_the_dataset(bench, target_frame):
    check_splits(bench, target_frame)


def test_results_cover_every_entry_split_seed_and_configuration(bench):
    check_results_coverage(bench)


def test_summary_recomputes_from_results(bench, recomputed):
    check_summary(bench, recomputed["summary"])


def test_summary_has_exactly_the_runner_keys(bench, recomputed):
    check_summary_keys(bench, recomputed["fresh"])


def test_ridge_rows_recompute_from_the_dataset(bench, recomputed):
    check_ridge(bench, recomputed["ridge"])


def test_gate_recomputes_and_is_consistent(bench, recomputed):
    check_gate(bench, recomputed["fresh"])


def test_mlp_h1_interpolation_reproduces_the_shipped_surrogate(bench, shipped):
    check_mlp_h1_regression(bench, *shipped)


def test_the_committed_recompute_stays_fast(recomputed, record_property):
    """Spec: duration recorded with ``record_property``; fails only above 120 s."""
    record_property("bench_recompute_seconds", recomputed["seconds"])
    assert recomputed["seconds"] <= RECOMPUTE_LIMIT_S, recomputed["seconds"]


def test_the_fragility_threshold_is_the_spec_value():
    assert FRAGILE_MARGIN == SPEC_FRAGILE_MARGIN


def test_bench_binaries_exist_and_are_well_formed():
    png = (BENCH_DIR / "bench_summary.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > MIN_PNG_BYTES


# --- Each guard rejects its defect ------------------------------------------------------------


def _first_ridge_split(bench: Bench, *, fragile: bool) -> str | None:
    for name, record in bench.summary["ridge"]["ridge"].items():
        if record["selection"]["selection_fragile"] == fragile:
            return name
    return None


def _first_dropped_sigma(bench: Bench) -> dict | None:
    """The first ridge rank record with a dropped singular value (a rank-deficient fit)."""
    for entry in RIDGE_ENTRIES:
        for record in bench.summary["ridge"][entry].values():
            if record["rank"]["sigma_dropped"] is not None:
                return record["rank"]
    return None


def _ulp_skill(b: Bench) -> None:
    skills = b.summary["per_seed_skill"]["mlp_h1"]["interpolation"][str(BENCH_SEEDS[0])]
    skills[TARGETS[0]] = float(np.nextafter(skills[TARGETS[0]], np.inf))


def _driver(b: Bench) -> None:
    b.metadata["hardware"]["gpus"][0]["driver_version"] = "000.00"


def _changed_h(b: Bench) -> None:
    name = _first_ridge_split(b, fragile=False)
    record = b.summary["ridge"]["ridge"][name]
    h = record["selection"]["chosen"][0]
    record["selection"]["chosen"][0] = h + 1
    record["point"][0] = h + 1


def _false_fragile(b: Bench) -> None:
    name = _first_ridge_split(b, fragile=False)
    b.summary["ridge"]["ridge"][name]["selection"]["selection_fragile"] = True


def _sse(b: Bench) -> None:
    rows = b.results
    k = rows.index[rows["entry"] == "ridge_fixed"][0]
    rows.loc[k, "sse"] = rows.loc[k, "sse"] * (1 + 1e-6)


def _score_value(b: Bench) -> None:
    name = _first_ridge_split(b, fragile=False)
    selection = b.summary["ridge"]["ridge"][name]["selection"]
    selection["star_score"] = selection["star_score"] * (1 + 1e-6)


def _summary_value(b: Bench) -> None:
    record = next(r for r in b.summary["pooled"] if r["skill"] is not None)
    record["rmse_frac_component_peak"] *= 1 + 1e-10


def _dropped_sigma(b: Bench) -> None:
    record = _first_dropped_sigma(b)
    record["sigma_dropped"] = 10 * record["tolerance"]


def _split_list(b: Bench) -> None:
    face = next(n for n in b.splits if n.startswith("face:"))
    b.splits[face]["test"] = b.splits[face]["test"][1:]


def _gate_margin(b: Bench) -> None:
    record = b.summary["gate"]["entries"]["ridge"]["components"]["CF_z"][
        "coarse_vs_fine"
    ]
    record["margin"] = record["margin"] * (1 + 1e-6)


def _gate_verdict(b: Bench) -> None:
    # A peak component: only the verdict-margin rule covers it (its errors need grid predictions).
    record = b.summary["gate"]["entries"]["mlp_h1"]["components"]["normal_peak"][
        "grid_gci"
    ]
    record["verdict"] = "outside" if record["verdict"] == "inside" else "inside"


def _wrap_jump(b: Bench) -> None:
    config = next(iter(b.summary["wrap_jumps"]))
    b.summary["wrap_jumps"][config] = _scale_floats(b.summary["wrap_jumps"][config], 10)


def _scale_floats(tree: Any, factor: float) -> Any:
    if isinstance(tree, dict):
        return {k: _scale_floats(v, factor) for k, v in tree.items()}
    if isinstance(tree, float):
        return tree * factor
    return tree


def _extra_key(b: Bench) -> None:
    b.summary["unexpected"] = 1


def _mlp_yardstick(b: Bench) -> None:
    record = b.summary["gate"]["entries"]["mlp_h3"]["components"]["CF_x"][
        "coarse_vs_fine"
    ]
    config = next(iter(record["yardstick"]))
    record["yardstick"][config] *= 2


def _drop_entry_split(b: Bench) -> None:
    rows = b.results
    b.results = rows[
        ~((rows["entry"] == "mlp_h1") & (rows["split"] == "face:pitch_amp_deg=30"))
    ]


def _relabel_target(b: Bench) -> None:
    rows = b.results
    k = rows.index[rows["entry"] == "mlp_h3"][0]
    other = next(t for t in TARGETS if t != rows.loc[k, "target"])
    rows.loc[k, "target"] = other


def _mlp_gate(b: Bench) -> dict:
    return b.summary["gate"]["entries"]["mlp_h3"]["components"]


def _drop_component(b: Bench) -> None:
    del _mlp_gate(b)["chord_peak"]


def _invent_verdict(b: Bench) -> None:
    _mlp_gate(b)["CF_x"]["late_beat"] = {"verdict": "inside", "margin": 5.0}


def _inside_without_margin(b: Bench) -> None:
    record = _mlp_gate(b)["CF_z"]["coarse_vs_fine_scaled"]
    record["verdict"] = "inside"
    del record["margin"]


def _outside_without_margin(b: Bench) -> None:
    record = _mlp_gate(b)["CF_z"]["coarse_vs_fine_scaled"]
    assert record["verdict"] == "outside"
    del record["margin"]


def _outside_all_zero(b: Bench) -> None:
    # A peak component, so only the no-margin rule covers it: verdict() makes all 0/0 inside.
    record = _mlp_gate(b)["normal_peak"]["grid_gci"]
    record.update(verdict="outside", margin=None, reason=ALL_ZERO_REASON)


def _permuted_yardstick(b: Bench) -> None:
    # Equal as a dict, so only the order check sees it.
    record = _mlp_gate(b)["CF_z"]["coarse_vs_fine"]
    record["yardstick"] = dict(reversed(list(record["yardstick"].items())))


def _mlp_margin(b: Bench) -> None:
    record = _mlp_gate(b)["CF_y"]["coarse_vs_fine"]
    record["margin"] = record["margin"] * (1 + 1e-9)


def _physicsnemo_bumped(b: Bench) -> None:
    # Without mlp_architecture the version is the evidence (#199). Drop the field first, so the
    # defect stays a defect on a bench run made after the pin (SURROGATE_BENCH_DIR, post-#192).
    b.metadata.pop("mlp_architecture", None)
    b.metadata["library_versions"]["physicsnemo"] = "2.2.0"


def _activation_recorded_as_gelu(b: Bench) -> None:
    b.metadata["mlp_architecture"] = {
        **expected_bench_architecture(),
        "activation_fn": "gelu",
    }


# name: (mutate, guard, the reason the guard must give)
_DEFECTS = {
    "physicsnemo bumped on a record without mlp_architecture": (
        _physicsnemo_bumped,
        "metadata",
        "mlp_architecture absent",
    ),
    "mlp_architecture with another activation": (
        _activation_recorded_as_gelu,
        "metadata",
        "mlp_architecture: recorded",
    ),
    "one-ulp skill": (_ulp_skill, "regression", "!= shipped"),
    "driver version": (_driver, "regression", "driver_version"),
    "changed H": (_changed_h, "ridge", "chosen"),
    "fragile on a clear margin": (_false_fragile, "ridge", "selection_fragile"),
    "sse 1e-6 relative": (_sse, "ridge", r"\.sse:"),
    "score 1e-6 relative": (_score_value, "ridge", "star_score"),
    "summary value 1e-10 relative": (
        _summary_value,
        "summary",
        "rmse_frac_component_peak",
    ),
    "dropped sigma above the rank tolerance": (
        _dropped_sigma,
        "ridge",
        "not below the rank tolerance",
    ),
    "edited split list": (_split_list, "splits", "differs from the dataset"),
    "gate margin 1e-6 relative": (_gate_margin, "gate", "margin"),
    "gate verdict flipped": (_gate_verdict, "gate", "verdict"),
    "wrap jump scaled": (_wrap_jump, "gate", "wrap_jumps"),
    "extra summary key": (_extra_key, "keys", "summary keys differ"),
    "an MLP's yardstick edited": (_mlp_yardstick, "gate", "yardstick differs"),
    "an MLP gate component deleted": (_drop_component, "gate", "components differ"),
    "an unavailable verdict made inside": (
        _invent_verdict,
        "gate",
        "differs from the ridge",
    ),
    "inside with no margin": (_inside_without_margin, "gate", "no margin"),
    "outside with no margin": (_outside_without_margin, "gate", "no margin"),
    "outside with the all-0/0 reason": (_outside_all_zero, "gate", "no margin"),
    "an MLP margin 1e-9 relative": (_mlp_margin, "gate", "recomputed"),
    "an MLP yardstick reordered": (_permuted_yardstick, "gate", "sorted order"),
    "an entry missing a split": (_drop_entry_split, "coverage", "splits differ"),
    "a target relabelled": (_relabel_target, "coverage", "duplicated result rows"),
}


@pytest.mark.parametrize("defect", list(_DEFECTS))
def test_guards_reject_each_defect(defect, bench, recomputed, target_frame, shipped):
    mutate, guard, reason = _DEFECTS[defect]
    broken = _copy(bench)
    mutate(broken)
    checks = {
        "regression": lambda b: check_mlp_h1_regression(b, *shipped),
        "ridge": lambda b: check_ridge(b, recomputed["ridge"]),
        "summary": lambda b: check_summary(b, recomputed["summary"]),
        "splits": lambda b: check_splits(b, target_frame),
        "gate": lambda b: check_gate(b, recomputed["fresh"]),
        "keys": lambda b: check_summary_keys(b, recomputed["fresh"]),
        "coverage": check_results_coverage,
        "metadata": check_metadata,
    }
    checks[guard](bench)  # the committed artifacts pass the same guard
    with pytest.raises(AssertionError, match=reason):
        checks[guard](broken)


def test_the_defects_have_a_record_to_hit(bench):
    """Each ridge defect needs a record of its kind; a bench without one cannot test it."""
    assert _first_ridge_split(bench, fragile=False) is not None
    assert _first_dropped_sigma(bench) is not None


def test_a_fragile_record_is_refitted_at_its_committed_point(
    bench, recomputed, target_frame
):
    """The fragile branch: ``recheck_split`` warns, refits at the committed point, and its rows
    equal the committed ones; the guard still rejects the false fragility flag.

    No committed split need be fragile, so the branch is forced on a copy.
    """
    name = "interpolation"
    committed = bench.summary["ridge"]["ridge"][name]
    if committed["selection"]["selection_fragile"]:
        pytest.skip(
            "interpolation is committed as fragile; the main recompute covers it"
        )
    marked = _copy(bench)
    marked.summary["ridge"]["ridge"][name]["selection"]["selection_fragile"] = True
    refit = fragile_refit(marked, target_frame, name)
    assert list(refit["point"]) == list(committed["point"])
    rows = bench.results
    _check_rows(
        rows[(rows["entry"] == "ridge") & (rows["split"] == name)],
        refit["rows"],
        f"ridge/{name} (fragile refit)",
    )
    _check_rank_record(committed["rank"], refit["rank"], f"ridge/{name}.rank")
    with pytest.raises(AssertionError, match="selection_fragile"):
        check_ridge(marked, recomputed["ridge"])


def test_the_no_margin_reasons_are_gate_verdicts():
    """The reason prefixes the guard accepts are the ones ``gate.verdict`` writes."""
    from mosquito_cfd.surrogate_bench.gate import verdict

    assert verdict({"c": [float("nan")]}, {"c": 1.0})["reason"].startswith(
        NAN_ERROR_REASON
    )
    assert verdict({"c": [0.1]}, {"c": float("nan")})["reason"].startswith(
        NAN_YARDSTICK_REASON
    )
    assert verdict({"c": [0.0]}, {"c": 0.0})["reason"] == ALL_ZERO_REASON


def test_gate_guard_accepts_a_diverged_seed(bench, recomputed):
    """A NaN seed (the spec's diverged-seed path) is outside with no margin, and accepted."""
    broken = _copy(bench)
    rows = broken.results
    k = rows.index[
        (rows["entry"] == "mlp_h3")
        & (rows["split"] == "interpolation")
        & (rows["target"] == "CF_z")
    ][0]
    config = rows.loc[k, "config_name"]
    rows.loc[k, "rmse_frac_component_peak"] = float("nan")
    component = broken.summary["gate"]["entries"]["mlp_h3"]["components"]["CF_z"]
    for yardstick in (
        "coarse_vs_fine",
        "coarse_vs_fine_scaled",
    ):  # both read these rows
        component[yardstick].update(
            verdict="outside", margin=None, reason=f"{NAN_ERROR_REASON} for {config}"
        )
    record = component["coarse_vs_fine"]
    check_gate(broken, recomputed["fresh"])
    record["verdict"] = "inside"
    with pytest.raises(AssertionError, match="no margin"):
        check_gate(broken, recomputed["fresh"])


def test_gate_guard_rejects_a_diverged_seed_with_the_wrong_reason(bench, recomputed):
    """A NaN-seed record must carry verdict()'s exact reason: the right kind of NaN, for the
    configuration that diverged."""
    rows = bench.results
    k = rows.index[
        (rows["entry"] == "mlp_h3")
        & (rows["split"] == "interpolation")
        & (rows["target"] == "CF_z")
    ][0]
    config = rows.loc[k, "config_name"]
    other = next(
        c
        for c in bench.summary["gate"]["entries"]["mlp_h3"]["components"]["CF_z"][
            "coarse_vs_fine"
        ]["yardstick"]
        if c != config
    )
    for wrong in (
        f"{NAN_ERROR_REASON} for {other}",
        f"{NAN_YARDSTICK_REASON} for {config}",
        NAN_ERROR_REASON,
    ):
        broken = _copy(bench)
        broken.results.loc[k, "rmse_frac_component_peak"] = float("nan")
        component = broken.summary["gate"]["entries"]["mlp_h3"]["components"]["CF_z"]
        for yardstick in ("coarse_vs_fine", "coarse_vs_fine_scaled"):
            component[yardstick].update(verdict="outside", margin=None, reason=wrong)
        with pytest.raises(AssertionError, match="recomputed none"):
            check_gate(broken, recomputed["fresh"])


def _synthetic_rms_rows(errors: dict[str, list[float]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "entry": "mlp_h3",
                "split": "interpolation",
                "target": "CF_z",
                "config_name": c,
                "seed": seed,
                "rmse_frac_component_peak": e,
            }
            for c, values in errors.items()
            for seed, e in zip(BENCH_SEEDS, values, strict=False)
        ]
    )


@pytest.mark.parametrize(
    "errors, yardstick, reason",
    [
        # A NaN yardstick in an earlier configuration wins over a NaN seed in a later one.
        (
            {"a": [0.1, 0.2], "b": [0.1, math.nan]},
            {"a": None, "b": 1.0},
            "the yardstick",
        ),
        ({"a": [0.1, math.nan], "b": [0.1, 0.2]}, {"a": 1.0, "b": None}, "a seed's"),
        # The record's own order decides, not the sorted configuration names.
        (
            {"a": [0.1, math.nan], "b": [0.1, 0.2]},
            {"b": None, "a": 1.0},
            "the yardstick",
        ),
        ({"a": [0.0, 0.0], "b": [0.0, 0.0]}, {"a": 0.0, "b": 0.0}, ALL_ZERO_REASON),
    ],
)
def test_the_margin_recompute_follows_gate_verdict(errors, yardstick, reason):
    want = _rms_margin(_synthetic_rms_rows(errors), "mlp_h3", "CF_z", yardstick)
    assert want["margin"] is None
    assert want["reason"].startswith(reason), want
