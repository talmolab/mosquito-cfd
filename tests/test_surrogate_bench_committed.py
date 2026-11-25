"""The committed comparison-bench results are consistent with their inputs (F3a, PR 2).

``examples/prelim_sweep_fine/bench/`` (or ``$SURROGATE_BENCH_DIR``, so the same checks can run
against a scratch run before it is copied in) is checked on the CPU tier, without torch
(spec: "Committed bench results are consistent with their inputs", "The interpolation MLP
rows reproduce the shipped surrogate", "The committed recompute stays fast"; design D7):

- every summary number derived from ``results.parquet`` (pooled metrics, seed ranges,
  ``per_seed_skill``, the face metrics without holdouts, the like-for-like view, the holdout
  overlap) recomputes to ``1e-12``;
- the splits and each seed's validation carve recompute from the dataset;
- the ridge rows and selection records recompute on CPU from the dataset (``rtol = 1e-8``,
  ``atol = 1e-9`` only where a value may be near zero; discrete outputs exactly; a fragile
  selection is refitted at its committed point with ``SelectionNotRecheckedWarning``);
- ``mlp_h1`` / ``interpolation`` reproduces the shipped ``metrics.json`` exactly, after its
  host, GPU, driver, ``torch`` and ``physicsnemo`` preconditions;
- the metadata names the committed dataset, the corpus's digest, the six entries in run order
  and ``runner.MLP_ENTRIES``.

The MLP rows and the gate's per-entry errors need the trained networks' grid predictions, which
are not committed; they are not recomputed here (design D7: "MLP rows are not otherwise
recomputed in CI").

Each check is a ``check_*`` function raising ``AssertionError``; the negative tests feed it a
perturbed copy of the committed artifacts against the one cached recompute.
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

from mosquito_cfd.force_surrogate.train import _json_safe
from mosquito_cfd.surrogate_bench import BENCH_SCOPE, BENCH_SEEDS, metrics
from mosquito_cfd.surrogate_bench.ridge import (
    FRAGILE_MARGIN,
    SelectionNotRecheckedWarning,
    fit_ridge_fixed,
    recheck_split,
    select_ridge,
)
from mosquito_cfd.surrogate_bench.runner import (
    ENTRIES,
    HOLDOUT_STATUS,
    MLP_ENTRIES,
    TARGETS,
)
from mosquito_cfd.surrogate_bench.splits import BenchSplit, build_splits, carve_split

REPO = Path(__file__).resolve().parents[1]
FINE = REPO / "examples" / "prelim_sweep_fine"
BENCH_DIR = Path(os.environ.get("SURROGATE_BENCH_DIR", FINE / "bench"))
RIDGE_ENTRIES = ("ridge", "ridge_fixed")

SUMMARY_RTOL = 1e-12
RIDGE_RTOL = 1e-8
RIDGE_ATOL = 1e-9
RANK_TOL_RTOL = 1e-12
DROPPED_SIGMA_CEILING = 1e-13
RECOMPUTE_LIMIT_S = 120.0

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


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _meta(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _as_json(obj: Any) -> Any:
    """The value as ``write_json`` stores it (NaN as ``null``, int keys as strings)."""
    return json.loads(json.dumps(_json_safe(obj)))


@dataclass
class Bench:
    """The committed bench artifacts, loaded."""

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
    """Equal structure and non-float leaves; float leaves within ``atol + rtol·|recomputed|``."""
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
    elif isinstance(recomputed, float) and not isinstance(committed, bool):
        assert isinstance(committed, int | float), (
            f"{path}: {committed!r} is not a number"
        )
        assert _close(float(committed), recomputed, rtol=rtol, atol=atol), (
            f"{path}: committed {committed!r} != recomputed {recomputed!r}"
        )
    else:
        assert committed == recomputed, (
            f"{path}: committed {committed!r} != {recomputed!r}"
        )


# --- Inputs ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def bench() -> Bench:
    return load_bench(BENCH_DIR)


@pytest.fixture(scope="module")
def target_frame() -> pd.DataFrame:
    return metrics.target_beat_frame(pd.read_parquet(FINE / "dataset.parquet"))


def _bench_splits(splits_json: dict) -> dict[str, BenchSplit]:
    return {
        name: BenchSplit(name, tuple(s["train"]), tuple(s["test"]))
        for name, s in splits_json.items()
    }


# --- Checks: metadata, scope, splits -----------------------------------------------------------


def check_metadata(bench: Bench) -> None:
    meta = bench.metadata
    assert meta["entries"] == list(ENTRIES), meta["entries"]
    assert meta["mlp_hyperparameters"] == {
        e: dict(v) for e, v in MLP_ENTRIES.items()
    }, meta["mlp_hyperparameters"]
    assert meta["inputs"]["dataset_sha256"] == _sha256(FINE / "dataset.parquet")
    assert meta["docker_image"] == _meta(FINE / "run_metadata.json")["docker_image"]
    assert "@sha256:" in meta["docker_image"]
    assert meta["seeds"] == list(BENCH_SEEDS)
    assert meta["device"] == "cuda"
    assert meta["epochs"] == 2000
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
    for (entry, split), group in rows.groupby(["entry", "split"], sort=False):
        seeds = sorted(group["seed"].unique())
        want_seeds = list(BENCH_SEEDS) if entry in MLP_ENTRIES else [0]
        assert seeds == want_seeds, (entry, split, seeds)
        test = sorted(bench.splits[split]["test"])
        assert len(group) == len(want_seeds) * len(TARGETS) * len(test), (entry, split)
        assert sorted(group["config_name"].unique()) == test, (entry, split)
    assert set(rows["split"]) == set(bench.splits)


# --- Checks: summary from results.parquet ------------------------------------------------------


def recompute_summary(bench: Bench) -> dict[str, Any]:
    """Every summary block that ``results.parquet`` and the splits determine."""
    table = bench.results
    splits = _bench_splits(bench.splits)
    holdouts = list(splits["interpolation"].test)
    pooled = metrics.pooled(table)
    per_seed = {
        entry: {
            split: {
                str(seed): {
                    t: float(g.loc[g["target"] == t, "skill"].iloc[0]) for t in TARGETS
                }
                for seed, g in sg.groupby("seed", sort=True)
            }
            for split, sg in eg.groupby("split", sort=False)
        }
        for entry, eg in pooled[pooled["entry"].isin(list(MLP_ENTRIES))].groupby(
            "entry", sort=False
        )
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
        committed = bench.summary[key]
        if key == "per_seed_skill":
            # Ridge entries have no per-seed skill; the MLP entries' keys must match exactly.
            committed = {e: v for e, v in committed.items() if v}
        assert_tree_close(committed, value, rtol=SUMMARY_RTOL, atol=0.0, path=key)


# --- Checks: the ridge rows from the dataset --------------------------------------------------


def recompute_ridge(
    bench: Bench,
    target_frame: pd.DataFrame,
    *,
    entries: tuple[str, ...] = RIDGE_ENTRIES,
    only: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Refit the ridge entries on every split (or ``only`` those) from the dataset."""
    splits = _bench_splits(bench.splits)
    truth = metrics.grid_truth(target_frame, TARGETS)
    peaks = metrics.component_peaks(target_frame, TARGETS)
    out: dict[str, Any] = {}
    for entry in entries:
        for name, split in splits.items():
            if only is not None and name not in only:
                continue
            train = target_frame[target_frame["config_name"].isin(split.train)]
            test = target_frame[target_frame["config_name"].isin(split.test)]
            selection = None
            if entry == "ridge":
                selected = select_ridge(target_frame, TARGETS, split.train)
                selection = selected.selection
                committed = bench.summary["ridge"]["ridge"][name]["selection"]
                if committed["selection_fragile"]:
                    with pytest.warns(SelectionNotRecheckedWarning):
                        model = recheck_split(
                            target_frame, TARGETS, split.train, committed, name=name
                        )
                else:
                    model = selected
            else:
                model = fit_ridge_fixed(train, TARGETS)
            grid = metrics.grid_frame(target_frame, sorted(split.test))
            grid_pred = model.predict(grid)
            rows = metrics.score_split_seed(
                entry=entry,
                split=name,
                seed=0,
                target_frame=target_frame,
                test_configs=split.test,
                y_pred=model.predict(test),
                predict_grid=lambda _g, p=grid_pred: p,
                grid=grid,
                baseline=metrics.split_baseline(target_frame, split.train, TARGETS),
                truth=truth,
                peaks=peaks,
                targets=TARGETS,
                extra={"n_params": model.n_params},
            )
            out[f"{entry}|{name}"] = {
                "rows": rows,
                "point": [model.n_harmonics, model.degree, model.alpha],
                "rank": model.rank,
                "n_params": model.n_params,
                "selection": selection,
            }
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
        f"{where}.sigma_retained {committed['sigma_retained']} != {recomputed['sigma_retained']}"
    )
    # A dropped singular value is round-off: never compared by value (design D7).
    got, want = committed["sigma_dropped"], recomputed["sigma_dropped"]
    if want is None or got is None:
        assert got is None and want is None, f"{where}.sigma_dropped {got} vs {want}"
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
    ranks = _as_json(recomputed["ranks"])
    assert set(committed["ranks"]) == set(ranks), f"{where}.ranks keys"
    for d, record in ranks.items():
        old = committed["ranks"][d]
        for key in ("min_fold_rank", "n_deficient_folds"):
            assert old[key] == record[key], f"{where}.ranks[{d}].{key}"
        _check_rank_record(old, record, f"{where}.ranks[{d}]")


def check_ridge(bench: Bench, recomputed: dict[str, Any]) -> None:
    committed_rows = bench.results[bench.results["entry"].isin(RIDGE_ENTRIES)]
    assert set(committed_rows["entry"]) == set(RIDGE_ENTRIES)
    for key, fresh in recomputed.items():
        entry, name = key.split("|", 1)
        where = f"{entry}/{name}"
        record = bench.summary["ridge"][entry][name]
        assert record["n_params"] == fresh["n_params"], f"{where}.n_params"
        if entry == "ridge":
            _check_selection(record["selection"], fresh["selection"], where)
            if record["selection"]["selection_fragile"]:
                # Refitted at the committed point by construction.
                assert list(record["point"]) == list(record["selection"]["chosen"])
        else:
            assert record["selection"] is None, f"{where}: ridge_fixed has a selection"
        assert list(record["point"]) == list(fresh["point"]), f"{where}.point"
        _check_rank_record(record["rank"], fresh["rank"], f"{where}.rank")

        mine = committed_rows[
            (committed_rows["entry"] == entry) & (committed_rows["split"] == name)
        ].sort_values(["target", "config_name"], kind="stable")
        want = fresh["rows"].sort_values(["target", "config_name"], kind="stable")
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


# --- Checks: the mlp_h1 regression --------------------------------------------------------


def check_mlp_h1_regression(
    bench: Bench, shipped_metrics: dict, shipped_meta: dict
) -> None:
    """Preconditions first, then exact equality with the shipped seed sweep."""
    mine, theirs = bench.metadata, shipped_meta
    assert mine["hardware"]["hostname"] == theirs["hardware"]["hostname"]
    for key in ("model", "driver_version"):
        assert [g[key] for g in mine["hardware"]["gpus"]] == [
            g[key] for g in theirs["hardware"]["gpus"]
        ], key
    for lib in ("torch", "physicsnemo"):
        assert mine["library_versions"][lib] == theirs["library_versions"][lib], lib
    skills = bench.summary["per_seed_skill"]["mlp_h1"]["interpolation"]
    runs = {r["seed"]: r for r in shipped_metrics["seed_sweep"]["runs"]}
    assert sorted(runs) == list(BENCH_SEEDS)
    for seed in BENCH_SEEDS:
        for t in TARGETS:
            got = skills[str(seed)][t]
            want = runs[seed]["per_target"][t]["skill"]
            assert got == want, f"seed {seed} {t}: {got!r} != shipped {want!r}"


# --- The committed artifacts -------------------------------------------------------------------


@pytest.fixture(scope="module")
def recomputed(bench, target_frame) -> dict[str, Any]:
    t0 = time.perf_counter()
    summary = recompute_summary(bench)
    ridge = recompute_ridge(bench, target_frame)
    return {"summary": summary, "ridge": ridge, "seconds": time.perf_counter() - t0}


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


def test_ridge_rows_recompute_from_the_dataset(bench, recomputed):
    check_ridge(bench, recomputed["ridge"])


def test_mlp_h1_interpolation_reproduces_the_shipped_surrogate(bench):
    check_mlp_h1_regression(
        bench,
        _meta(FINE / "surrogate" / "metrics.json"),
        _meta(FINE / "surrogate" / "run_metadata.json"),
    )


def test_the_committed_recompute_stays_fast(recomputed, record_property):
    """Spec: duration recorded with ``record_property``; fails only above 120 s."""
    record_property("bench_recompute_seconds", recomputed["seconds"])
    assert recomputed["seconds"] <= RECOMPUTE_LIMIT_S, recomputed["seconds"]


def test_bench_binaries_exist_and_are_well_formed():
    png = (BENCH_DIR / "bench_summary.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 10_000


# --- Each guard rejects its defect ------------------------------------------------------------


def _first_ridge_split(bench: Bench, *, fragile: bool) -> str | None:
    for name, record in bench.summary["ridge"]["ridge"].items():
        if record["selection"]["selection_fragile"] == fragile:
            return name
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


def _score(b: Bench) -> None:
    name = _first_ridge_split(b, fragile=False)
    selection = b.summary["ridge"]["ridge"][name]["selection"]
    selection["star_score"] = selection["star_score"] * (1 + 1e-6)


def _summary_value(b: Bench) -> None:
    record = next(r for r in b.summary["pooled"] if r["skill"] is not None)
    record["rmse_frac_component_peak"] *= 1 + 1e-10


def _dropped_sigma(b: Bench) -> None:
    record = b.summary["ridge"]["ridge_fixed"]["interpolation"]["rank"]
    record["sigma_dropped"] = 10 * record["tolerance"]


def _split_list(b: Bench) -> None:
    face = next(n for n in b.splits if n.startswith("face:"))
    b.splits[face]["test"] = b.splits[face]["test"][1:]


_DEFECTS = {
    "one-ulp skill": (_ulp_skill, "regression"),
    "driver version": (_driver, "regression"),
    "changed H": (_changed_h, "ridge"),
    "fragile on a clear margin": (_false_fragile, "ridge"),
    "sse 1e-6 relative": (_sse, "ridge"),
    "score 1e-6 relative": (_score, "ridge"),
    "summary value 1e-10 relative": (_summary_value, "summary"),
    "dropped sigma above the rank tolerance": (_dropped_sigma, "ridge"),
    "edited split list": (_split_list, "splits"),
}


@pytest.mark.parametrize("defect", list(_DEFECTS))
def test_guards_reject_each_defect(defect, bench, recomputed, target_frame):
    mutate, guard = _DEFECTS[defect]
    broken = _copy(bench)
    mutate(broken)
    checks = {
        "regression": lambda b: check_mlp_h1_regression(
            b,
            _meta(FINE / "surrogate" / "metrics.json"),
            _meta(FINE / "surrogate" / "run_metadata.json"),
        ),
        "ridge": lambda b: check_ridge(b, recomputed["ridge"]),
        "summary": lambda b: check_summary(b, recomputed["summary"]),
        "splits": lambda b: check_splits(b, target_frame),
    }
    checks[guard](bench)  # the committed artifacts pass the same guard
    with pytest.raises(AssertionError):
        checks[guard](broken)


def test_a_fragile_record_is_refitted_at_its_committed_point(bench, target_frame):
    """The fragile branch: ``recheck_split`` warns and refits at the committed point.

    No committed split need be fragile, so the branch is forced on a copy; the refit's rows
    must equal the committed ones, and the guard still rejects the false fragility flag.
    """
    name = "interpolation"
    marked = _copy(bench)
    marked.summary["ridge"]["ridge"][name]["selection"]["selection_fragile"] = True
    fresh = recompute_ridge(marked, target_frame, entries=("ridge",), only=(name,))
    point = bench.summary["ridge"]["ridge"][name]["point"]
    assert list(fresh[f"ridge|{name}"]["point"]) == list(point)
    check_ridge(
        bench, recompute_ridge(bench, target_frame, entries=("ridge",), only=(name,))
    )
    if not bench.summary["ridge"]["ridge"][name]["selection"]["selection_fragile"]:
        with pytest.raises(AssertionError, match="selection_fragile"):
            check_ridge(marked, fresh)


def test_the_defects_hit_a_ridge_split_that_exists(bench):
    """The ridge defects need a non-fragile split; a bench without one cannot test them."""
    assert _first_ridge_split(bench, fragile=False) is not None
    assert "interpolation" in bench.summary["ridge"]["ridge_fixed"]
