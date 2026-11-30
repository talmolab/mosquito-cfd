"""Committed surrogates and evidence figures are tied to their inputs and to a real commit.

fix-moment-reference-hinge PR3 retrains ``examples/prelim_sweep/surrogate/`` and regenerates the
evidence figure; add-fine-corpus-surrogate (#110) adds the same artifacts for
``examples/prelim_sweep_fine/``. These tests reconcile each corpus's committed artifacts against
the files they were produced from, unconditionally -- no state passes with a mismatch:

- every ``<target>_true`` in the holdout predictions equals ``dataset.parquet``, for all six
  targets;
- the surrogate's ``run_metadata.json`` names the dataset by sha256 and the corpus's image;
- the figure's ``run_metadata.json`` names the holdout predictions and ``metrics.json`` by sha256;
- every regenerated record carries a real git commit from a clean tree, not the
  ``git.error`` the pre-#78 surrogate record holds;
- the committed seed-variation record agrees with the committed coarse surrogate, and the coarse
  README's 5-seed table is that record's min/max (coarse only: the record exists only there);
- the fine README's tables and disclosures agree with the committed JSON and cited sources.

One pinned state is accepted (fix-wing-force-sign-convention design D6, #109): between that
change's corpus re-extraction and its retrain, the committed surrogates were trained on the
pre-change, on-fluid coefficients. While a corpus README carries the staleness banner, its
holdout targets must be exactly the negated dataset, its ``inputs.hash`` the pinned pre-change
sha, and its phase-baseline skill must recompute against the negated dataset. Without the banner
the unconditional reconciliation applies, so the banner can be neither forgotten nor left behind.

The README checks live in ``_readme_guards`` and are also exercised on synthetic inputs below,
so their logic is tested independently of the committed READMEs.

The recorded commits do not survive the squash-merge as ancestors of ``main``; they stay
resolvable via ``refs/pull/<n>/head``. Branch names are deliberately not pinned, so a later
regeneration (#114, #125) does not have to edit this file.
"""

import copy
import hashlib
import json
import re
import shutil
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from _mlp_architecture import (
    check_recorded_architecture,
    expected_surrogate_architecture,
)
from _readme_guards import (
    COMPARISON_HEADER,
    COMPARISON_HEADING,
    CYCLE_MEAN_HEADER,
    R2_NEAR_TARGET,
    SKILL_HEADER,
    STALE_BANNER,
    check_comparison_table,
    check_cycle_mean_table,
    check_fine_denominator,
    check_fine_disclosures,
    check_fine_qs_disclosure,
    check_quoted_in_source,
    check_skill_table,
    has_staleness_banner,
    overlap_cell,
    parse_table,
)

from mosquito_cfd.force_surrogate.cfd_cost import median_cfd_seconds_per_step
from mosquito_cfd.force_surrogate.evidence_figure import format_metric
from mosquito_cfd.force_surrogate.train import (
    TARGET_COLUMNS,
    build_phase_only_baseline,
    compute_baseline_skill,
    filter_converged_beat,
    make_config_splits,
)

REPO = Path(__file__).resolve().parents[1]
COARSE = REPO / "examples" / "prelim_sweep"
FINE = REPO / "examples" / "prelim_sweep_fine"
SURROGATE = COARSE / "surrogate"
FIGURES = COARSE / "figures"
RESULTS_MD = REPO / "examples" / "flapping_wing" / "RESULTS.md"
_HEX40 = re.compile(r"[0-9a-f]{40}")


def _corpora():
    """Parametrize over both corpora."""
    return pytest.mark.parametrize(
        "corpus",
        [pytest.param(COARSE, id="coarse"), pytest.param(FINE, id="fine")],
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _meta(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _readme(corpus: Path) -> str:
    return (corpus / "README.md").read_text(encoding="utf-8")


# The sha256 of each corpus's pre-change (a2e8f64) dataset.parquet,
# which is the committed surrogate's inputs.hash and the coarse seed record's dataset sha.
_PRE_SIGN_CHANGE_SHA = {
    COARSE: "01c88ae908b85616f0335583a9ca8e27eb9b660574244981f44333883eb40afa",
    FINE: "2092f0fd05a60e706667b22848c46f7ce6608309b2021b02940c606856bd26a9",
}


def _stale(corpus: Path) -> bool:
    """Whether the corpus README carries the D6 staleness banner (the pinned state)."""
    return has_staleness_banner(_readme(corpus))


def check_holdout_targets(corpus: Path, *, stale: bool) -> None:
    """Every holdout ``<target>_true`` is the dataset's value, or exactly its negation (stale).

    In the stale state a column must also not be ``allclose`` to the dataset, so a surrogate that
    is in fact current cannot pass under a forgotten banner. An all-zero column is excepted from
    that clause and reported; none is expected.
    """
    holdout = pd.read_parquet(corpus / "surrogate" / "holdout_predictions.parquet")
    dataset = pd.read_parquet(
        corpus / "dataset.parquet", columns=["config_name", "time", *TARGET_COLUMNS]
    )
    joined = holdout.merge(
        dataset, on=["config_name", "time"], how="left", validate="one_to_one"
    )
    assert len(joined) == len(holdout)
    for c in TARGET_COLUMNS:
        assert joined[c].notna().all(), f"{c}: holdout rows absent from dataset.parquet"
        want = -joined[c] if stale else joined[c]
        mismatched = int((joined[f"{c}_true"] != want).sum())
        assert mismatched == 0, f"{c}: {mismatched} holdout rows differ from " + (
            "the negated dataset.parquet" if stale else "dataset.parquet"
        )
        if stale:
            if (joined[c] == 0).all():
                warnings.warn(f"{c}: all-zero column; the allclose clause is skipped")
                continue
            assert not np.allclose(joined[f"{c}_true"], joined[c]), (
                f"{c}: the holdout targets equal dataset.parquet, but the README says stale"
            )


def check_surrogate_inputs_hash(corpus: Path, *, stale: bool, pinned: str) -> None:
    """``inputs.hash`` is the dataset's sha256, or the pinned pre-change sha (stale)."""
    inputs = _meta(corpus / "surrogate" / "run_metadata.json").get("inputs")
    assert inputs, "surrogate run_metadata.json records no training dataset"
    assert Path(inputs["file"].replace("\\", "/")).name == "dataset.parquet", inputs
    current = _sha256(corpus / "dataset.parquet")
    if stale:
        assert inputs["hash"] == pinned, inputs
        assert inputs["hash"] != current, (
            "stale banner, but the surrogate hashes this dataset"
        )
    else:
        assert inputs["hash"] == current


@pytest.mark.parametrize(
    "record",
    [
        pytest.param(SURROGATE / "run_metadata.json", id="surrogate"),
        pytest.param(FIGURES / "run_metadata.json", id="figure"),
        pytest.param(COARSE / "run_metadata.json", id="coarse-corpus"),
        pytest.param(FINE / "run_metadata.json", id="fine-corpus"),
        pytest.param(FINE / "surrogate" / "run_metadata.json", id="fine-surrogate"),
        pytest.param(FINE / "figures" / "run_metadata.json", id="fine-figure"),
        pytest.param(FINE / "bench" / "run_metadata.json", id="fine-bench"),
        pytest.param(
            FINE / "surrogate_h3" / "run_metadata.json", id="fine-surrogate-h3"
        ),
        pytest.param(FINE / "figures_h3" / "run_metadata.json", id="fine-figure-h3"),
    ],
)
def test_regenerated_records_carry_a_clean_git_commit(record):
    """Each record names a full commit, a feature branch, and a clean tree.

    A ``git.error`` record, or the docker-build-arg fallback shape ``{commit, source}`` (which
    has a 40-hex commit but no branch or dirty flag), fails here. The branch must be a real
    branch name -- not missing, empty, ``main`` (artifacts are produced on a PR branch) or a
    detached ``HEAD`` -- but which one is not pinned.
    """
    git = _meta(record)["git"]
    assert "error" not in git, git
    assert _HEX40.fullmatch(git.get("commit", "")), git
    assert isinstance(git.get("branch"), str), git
    assert git["branch"].strip() not in ("", "main", "HEAD"), git
    assert git.get("dirty") is False, git


@_corpora()
def test_surrogate_holdout_targets_equal_the_committed_dataset(corpus):
    """Every holdout ``<target>_true``, for all six targets, is the committed dataset's value.

    A surrogate trained on any other corpus -- including the pre-#108 parquet, which differs only
    in CF_mx/CF_mz -- fails, naming the target. Under the D6 staleness banner the targets must be
    exactly the negated dataset instead (a surrogate trained before the #109 sign change).
    """
    check_holdout_targets(corpus, stale=_stale(corpus))


@_corpora()
def test_surrogate_metadata_names_the_committed_dataset(corpus):
    """The surrogate's provenance hashes the exact committed dataset it was trained on, or,
    under the D6 staleness banner, the pinned pre-change dataset (and not the current one)."""
    check_surrogate_inputs_hash(
        corpus, stale=_stale(corpus), pinned=_PRE_SIGN_CHANGE_SHA[corpus]
    )


@_corpora()
def test_surrogate_trained_with_the_coarse_settings(corpus):
    """Both surrogates use the coarse run's settings and their own corpus's image (#110).

    Seeds 1234 then 1235-1238, 2000 epochs, 3 validation configs per run, the data-producing
    image of the corpus, and no GPU-bitwise claim (``bitwise`` stays ``cpu_only``).
    """
    metrics = _meta(corpus / "surrogate" / "metrics.json")
    sweep = metrics["seed_sweep"]
    assert sweep["seeds"] == [1234, 1235, 1236, 1237, 1238]
    reproducibility = metrics["reproducibility"]
    assert reproducibility["epochs"] == 2000
    assert reproducibility["bitwise"] == "cpu_only"
    for run in sweep["runs"]:
        assert len(run["val_configs"]) == 3, run["seed"]
    surrogate_meta = _meta(corpus / "surrogate" / "run_metadata.json")
    assert (
        surrogate_meta["docker_image"]
        == _meta(corpus / "run_metadata.json")["docker_image"]
    )
    # The pinned architecture, or absent from a known clean pre-pin 2.1.1 record (#199).
    check_recorded_architecture(
        surrogate_meta,
        "model_architecture",
        expected_surrogate_architecture(surrogate_meta),
    )


@_corpora()
def test_figure_metadata_names_the_committed_surrogate_outputs(corpus):
    """The figure's provenance hashes the committed predictions and metrics it was drawn from,
    and names the grid and CFD cost the sidecar used (absent on the pre-#110 coarse record,
    which reads as coarse / 144 s)."""
    meta = _meta(corpus / "figures" / "run_metadata.json")
    surrogate = corpus / "surrogate"
    assert meta["inputs"]["hash"] == _sha256(surrogate / "holdout_predictions.parquet")
    assert meta["metrics_json_sha256"] == _sha256(surrogate / "metrics.json")
    sidecar = _meta(corpus / "figures" / "evidence_figure_metrics.json")
    expected_grid = "fine" if corpus == FINE else "coarse"
    assert meta.get("grid", "coarse") == expected_grid
    assert (
        meta.get("cfd_seconds_per_wingbeat", 144.0)
        == sidecar["speedup"]["cfd_seconds_per_wingbeat"]
    )


def _seed_record() -> dict:
    return _meta(SURROGATE / "seed_variation.json")


# The seed record's datasets, newest first: the #109 on-wing retrain, the #108 retrain on the
# pre-#109 (on-fluid) parquet, and the pre-#108 control. The README seed table has one range
# column per dataset, in this order.
_SEED_DATASETS = ("on_wing", "hinge_referenced", "pre_108")


def _current_seed_dataset(datasets: dict) -> str:
    """The record's dataset the committed surrogate was trained on (D6: before the retrain,
    the #108 one, and no ``on_wing`` entry exists yet)."""
    if _stale(COARSE):
        assert "on_wing" not in datasets, "stale banner, but the record has on_wing"
        return "hinge_referenced"
    return "on_wing"


def test_seed_variation_record_matches_the_committed_surrogate():
    """The committed seed-variation record's current dataset *is* the committed 5-seed sweep.

    Every seed's six config_mean_r2 equal that seed's ``metrics.json`` ``seed_sweep`` entry
    exactly, the seed-1234 run equals ``config_resolved``, and the dataset hash is the committed
    dataset's. ``hinge_referenced`` (the #108 retrain) is pinned to the pre-#109 parquet sha for
    good. Every dataset covers seeds 1234-1238, from clean trees, at one epoch count. (The older
    entries cannot be reconciled in CI: their metrics.json is only in history, which CI's depth-1
    checkout does not fetch.)
    """
    record = _seed_record()
    targets = list(TARGET_COLUMNS)
    assert record["targets"] == targets
    datasets = record["datasets"]
    current_key = _current_seed_dataset(datasets)
    expected = _SEED_DATASETS[_SEED_DATASETS.index(current_key) :]
    assert set(datasets) == set(expected), sorted(datasets)
    shas = [datasets[k]["dataset_sha256"] for k in expected]
    assert len(set(shas)) == len(shas), "two seed-record datasets share a sha"
    assert (
        datasets["hinge_referenced"]["dataset_sha256"] == _PRE_SIGN_CHANGE_SHA[COARSE]
    )
    for ds in datasets.values():
        assert sorted(r["seed"] for r in ds["runs"]) == [1234, 1235, 1236, 1237, 1238]
        for r in ds["runs"]:
            assert r["dataset_sha256"] == ds["dataset_sha256"], r["seed"]
            assert r["git_dirty"] is False and _HEX40.fullmatch(r["git_commit"]), r[
                "seed"
            ]
            assert r["epochs"] == 2000 and set(r["config_mean_r2"]) == set(targets)

    current = datasets[current_key]
    if current_key == "on_wing":
        assert current["dataset_sha256"] == _sha256(COARSE / "dataset.parquet")
        surrogate_commit = _meta(SURROGATE / "run_metadata.json")["git"]["commit"]
        assert {r["git_commit"] for r in current["runs"]} == {surrogate_commit}
    metrics = _meta(SURROGATE / "metrics.json")
    sweep = {r["seed"]: r for r in metrics["seed_sweep"]["runs"]}
    for r in current["runs"]:
        assert r["config_mean_r2"] == {
            c: sweep[r["seed"]]["per_target"][c]["config_mean_r2"] for c in targets
        }, r["seed"]
    (committed,) = [r for r in current["runs"] if r["seed"] == 1234]
    assert committed["config_mean_r2"] == {
        c: metrics["config_resolved"][c]["config_mean_r2"] for c in targets
    }


# A README seed-table row: target, then one "lo to hi" range per _SEED_DATASETS entry.
_TABLE_ROW = re.compile(
    r"^\s*\|\s*`(CF_\w+)`\s*\|\s*(\S+) to (\S+)\s*\|\s*(\S+) to (\S+)\s*\|"
    r"\s*(\S+) to (\S+)\s*\|\s*$",
    re.M,
)


def test_readme_seed_table_is_the_seed_record():
    """The README's 5-seed table is the committed record's per-target min/max (2 dp), one column
    per dataset (on-wing, before #109, before #108), and the "`CF_x` negative for <n> of the five
    seeds" sentence is counted on the current dataset, not asserted."""
    readme = (COARSE / "README.md").read_text(encoding="utf-8").replace("−", "-")
    rows = {m[0]: m[1:] for m in _TABLE_ROW.findall(readme)}
    assert set(rows) == set(TARGET_COLUMNS), sorted(rows)
    record = _seed_record()["datasets"]
    for c, cells in rows.items():
        for i, ds in enumerate(_SEED_DATASETS):
            lo, hi = cells[2 * i], cells[2 * i + 1]
            values = [r["config_mean_r2"][c] for r in record[ds]["runs"]]
            assert (float(lo), float(hi)) == (
                round(min(values), 2),
                round(max(values), 2),
            ), (c, ds)
    current = record[_current_seed_dataset(record)]
    check_negative_cf_x_count(readme, current["runs"])


_COUNT_WORDS = {
    **{"none": 0, "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "all": 5},
    **{str(n): n for n in range(6)},
}
# "negative ... for <word> of the five seeds[, the committed seed 1234 among them]", any wrapping.
_NEGATIVE_COUNT = re.compile(
    r"\*\*negative\*\*[^.]*?\bfor\s+(\w+)\s+of\s+the\s+five\s+seeds"
    r"(,\s+the\s+committed\s+seed\s+1234\s+among\s+them)?"
)


def check_negative_cf_x_count(readme: str, runs: list[dict]) -> None:
    """The README's count of seeds with negative `CF_x` config-resolved R² is the record's.

    The sentence must be present exactly once (so a reworded or deleted sentence fails here rather
    than going unchecked), its count word must equal the record's count, and "the committed seed
    1234 among them" is allowed only if seed 1234's value is negative. Any other mention of a seed
    in that sentence fails, so a reworded claim about one cannot go unchecked.
    """
    text = " ".join(readme.split())
    matches = list(_NEGATIVE_COUNT.finditer(text))
    found = [m.groups() for m in matches]
    assert len(found) == 1, f"expected one CF_x negative-count sentence, found {found}"
    word, among = found[0]
    rest = text[matches[0].end() :].split(". ", 1)[0]
    assert "seed" not in rest.lower(), (
        f"a seed is named other than as 'the committed seed 1234 among them': {rest!r}"
    )
    word = word.lower()
    assert word in _COUNT_WORDS, f"unrecognised count word {word!r}"
    values = {r["seed"]: r["config_mean_r2"]["CF_x"] for r in runs}
    assert _COUNT_WORDS[word] == sum(v < 0 for v in values.values()), (word, values)
    if among:
        assert values[1234] < 0, f"seed 1234 CF_x is {values[1234]}, not negative"


def _negative_runs(*cf_x: float) -> list[dict]:
    return [
        {"seed": 1234 + i, "config_mean_r2": {"CF_x": v}} for i, v in enumerate(cf_x)
    ]


_NEG_SENTENCE = "R² is **negative** (worse) for {} of the five seeds{}, even though"


@pytest.mark.parametrize(
    ("word", "among", "values"),
    [
        ("three", "", (-1.0, -1.0, 0.5, 0.5, 0.5)),  # count disagrees with the record
        ("two", ", the committed seed 1234 among them", (0.5, -1.0, -1.0, 0.5, 0.5)),
        ("twice", "", (-1.0, -1.0, 0.5, 0.5, 0.5)),  # unparseable count
        # a reworded claim about seed 1234, false here (1234 is positive), must not pass
        ("two", ", including the committed seed 1234", (0.5, -1.0, -1.0, 0.5, 0.5)),
        ("two", ", including the committed seed 1234", (-1.0, -1.0, 0.5, 0.5, 0.5)),
        ("two", ", including seed 1235", (-1.0, 0.5, -1.0, 0.5, 0.5)),
    ],
)
def test_negative_count_check_rejects_each_defect(word, among, values):
    readme = _NEG_SENTENCE.format(word, among)
    with pytest.raises(AssertionError):
        check_negative_cf_x_count(readme, _negative_runs(*values))


def test_negative_count_check_requires_the_sentence():
    with pytest.raises(AssertionError):
        check_negative_cf_x_count("no such sentence", _negative_runs(-1, 1, 1, 1, 1))


@pytest.mark.parametrize(
    ("word", "among"),
    [
        ("two", ", the committed\n  seed 1234 among them"),
        ("Two", ""),
        ("2", ""),
    ],
)
def test_negative_count_check_accepts_a_correct_sentence(word, among):
    readme = (
        _NEG_SENTENCE.format(word, among) + " the scatter looks perfect. Seed 1234 is"
    )
    check_negative_cf_x_count(readme, _negative_runs(-1.0, -1.0, 0.5, 0.5, 0.5))


# --- Seed sweep and phase-only baseline skill (replace-config-r2-with-baseline-skill) -----


def _dataset(corpus: Path) -> pd.DataFrame:
    return filter_converged_beat(pd.read_parquet(corpus / "dataset.parquet"))


@_corpora()
def test_committed_seed_sweep_is_internally_consistent(corpus):
    """The committed sweep agrees with itself, the run record and the dataset.

    ``seed_sweep.seeds`` is the primary seed then run_metadata's sweep seeds; the primary run
    entry's statistics equal the top-level blocks; each run's ``val_configs`` is the split
    recomputed from the dataset for that seed. Not a GPU-bitwise pin (design D5): nothing here
    asserts a sweep seed's metrics against a hand record.
    """
    metrics = _meta(corpus / "surrogate" / "metrics.json")
    seeds = _meta(corpus / "surrogate" / "run_metadata.json")["seeds"]
    sweep = metrics["seed_sweep"]
    assert sweep["primary_seed"] == seeds["global"] == 1234
    assert sweep["seeds"] == [seeds["global"], *seeds["sweep"]]
    assert [r["seed"] for r in sweep["runs"]] == sweep["seeds"]
    assert metrics["reproducibility"]["seeds"]["global"] == sweep["primary_seed"]

    primary = sweep["runs"][0]
    for c in TARGET_COLUMNS:
        assert primary["per_target"][c] == {
            "skill": metrics["phase_baseline_skill"]["per_target"][c]["skill"],
            "r2": metrics["per_target"][c]["r2"],
            "rmse": metrics["per_target"][c]["rmse"],
            "config_mean_r2": metrics["config_resolved"][c]["config_mean_r2"],
        }, c
    assert primary["val_configs"] == metrics["reproducibility"]["val_configs"]

    dataset = _dataset(corpus)
    for run in sweep["runs"]:
        split = make_config_splits(dataset, seed=run["seed"])
        assert run["val_configs"] == split.val_configs, run["seed"]


@_corpora()
def test_committed_phase_baseline_skill_recomputes(corpus):
    """phase_baseline_skill recomputed from the committed dataset and predictions matches.

    Catches a row misalignment inside run_training: the baseline is rebuilt at the committed
    predictions' phases and scored against their true and predicted columns. Under the D6
    staleness banner it is recomputed against the negated dataset.
    """
    check_phase_baseline_skill(corpus, stale=_stale(corpus))


def check_phase_baseline_skill(corpus: Path, *, stale: bool) -> None:
    """The committed phase-baseline skill recomputes (against ``-dataset`` when stale)."""
    metrics = _meta(corpus / "surrogate" / "metrics.json")["phase_baseline_skill"]
    holdout = pd.read_parquet(corpus / "surrogate" / "holdout_predictions.parquet")
    dataset = _dataset(corpus)
    if stale:
        dataset[TARGET_COLUMNS] = -dataset[TARGET_COLUMNS]
    y_baseline, definition = build_phase_only_baseline(
        dataset, holdout["phase"].to_numpy(dtype=float), list(TARGET_COLUMNS)
    )
    assert metrics["phase_baseline"] == definition
    assert definition["reference_configs"] == sorted(
        dataset.loc[dataset["split"] == "train", "config_name"].unique()
    )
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


# A README skill-table row: target, plotted-seed skill, seed range, phase-only baseline R².
_SKILL_ROW = re.compile(
    r"^\s*\|\s*`(CF_\w+)`\s*\|\s*(\S+)\s*\|\s*(\S+) to (\S+)\s*\|\s*(\S+)\s*\|\s*$",
    re.M,
)
_SKILL_HEADER = SKILL_HEADER


def _tmp_corpus(tmp_path: Path, corpus: Path, *, stale: bool) -> Path:
    """A copy of ``corpus``'s surrogate outputs beside a dataset that agrees with them, or that is
    their exact negation with the staleness banner in its README (``stale``).

    Built from whichever state is committed, so both D6 branches keep CI coverage before the #109
    re-extraction, in the stale interval and after the retrain. The copied surrogate record's
    ``inputs.hash`` is set to the copy's dataset when they agree; when stale it keeps the value the
    surrogate was trained on, which plays the pinned pre-change sha.
    """
    out = tmp_path / f"{corpus.name}_{'stale' if stale else 'current'}"
    (out / "surrogate").mkdir(parents=True)
    for name in ("holdout_predictions.parquet", "metrics.json", "run_metadata.json"):
        shutil.copy(corpus / "surrogate" / name, out / "surrogate" / name)
    dataset = pd.read_parquet(corpus / "dataset.parquet")
    if _stale(corpus) != stale:
        dataset[TARGET_COLUMNS] = -dataset[TARGET_COLUMNS]
    dataset.to_parquet(out / "dataset.parquet", index=False)
    # Reflowed inside a quote, so a plain-substring banner check would misread it.
    reflowed = STALE_BANNER.replace(" against ", "\n> against ")
    banner = f"> The surrogate artifacts {reflowed}.\n\n" if stale else ""
    (out / "README.md").write_text(f"# Corpus\n\n{banner}Body.\n", encoding="utf-8")
    if not stale:
        record = _meta(out / "surrogate" / "run_metadata.json")
        record["inputs"]["hash"] = _sha256(out / "dataset.parquet")
        (out / "surrogate" / "run_metadata.json").write_text(
            json.dumps(record), encoding="utf-8"
        )
    return out


@_corpora()
def test_both_d6_branches_on_tmp_copies(tmp_path, corpus):
    """The stale-by-sign branch and the unconditional branch each accept their own state and
    reject the other's, on a negated-parquet-plus-banner copy and an agreeing copy.

    Spec: A surrogate trained before the sign change is stale by exactly a sign flip.
    """
    pinned = _meta(corpus / "surrogate" / "run_metadata.json")["inputs"]["hash"]
    current = _tmp_corpus(tmp_path, corpus, stale=False)
    stale = _tmp_corpus(tmp_path, corpus, stale=True)
    assert (_stale(current), _stale(stale)) == (False, True)

    for path, is_stale in ((current, False), (stale, True)):
        check_holdout_targets(path, stale=is_stale)
        check_phase_baseline_skill(path, stale=is_stale)
        check_surrogate_inputs_hash(path, stale=is_stale, pinned=pinned)

    for check in (check_holdout_targets, check_phase_baseline_skill):
        with pytest.raises(AssertionError):
            check(stale, stale=False)  # banner forgotten while stale
        with pytest.raises(AssertionError):
            check(current, stale=True)  # banner left behind after the retrain
    with pytest.raises(AssertionError):
        check_surrogate_inputs_hash(stale, stale=False, pinned=pinned)
    with pytest.raises(AssertionError):
        check_surrogate_inputs_hash(current, stale=True, pinned=pinned)
    with pytest.raises(AssertionError):
        check_surrogate_inputs_hash(stale, stale=True, pinned="0" * 64)


def test_skill_and_config_r2_table_patterns_cannot_cross_match():
    """Each README table guard reads only its own table, and neither reads the header.

    The two coarse regexes cannot match each other's rows; the header-scoped tables
    (``_readme_guards.parse_table``) have four distinct headers, and in a README holding all four
    tables each header yields only its own rows.
    """
    skill_row = "| `CF_x` | 0.988 | 0.988 to 0.992 | 0.955 |"
    config_row = "| `CF_x` | -4.17 to 0.09 | -4.72 to 0.48 | -0.01 to 0.09 |"
    assert _SKILL_ROW.search(skill_row) and not _TABLE_ROW.search(skill_row)
    assert _TABLE_ROW.search(config_row) and not _SKILL_ROW.search(config_row)
    for pattern in (_SKILL_ROW, _TABLE_ROW):
        assert not pattern.search(_SKILL_HEADER)
    seed_header = (
        "| target | on-wing, 5 seeds | before #109, 5 seeds | pre-#108, 5 seeds |"
    )
    headers = (SKILL_HEADER, CYCLE_MEAN_HEADER, COMPARISON_HEADER, seed_header)
    assert len(set(headers)) == 4
    widths = {
        SKILL_HEADER: 3,
        CYCLE_MEAN_HEADER: 1,
        COMPARISON_HEADER: 3,
        seed_header: 3,
    }
    marker = {h: f"table{i}" for i, h in enumerate(headers)}
    text = "\n\n".join(
        "\n".join(
            [h, "|---|"]
            + [
                f"| `{c}` | " + " | ".join([marker[h]] * widths[h]) + " |"
                for c in TARGET_COLUMNS
            ]
        )
        for h in headers
    )
    for h in headers:
        rows = parse_table(text, h)
        assert {tuple(cells) for cells in rows.values()} == {(marker[h],) * widths[h]}


@_corpora()
def test_readme_skill_table_is_metrics_json(corpus):
    """The README's skill table is metrics.json, for all six targets, as the figure prints it."""
    readme = _readme(corpus)
    assert _SKILL_HEADER in readme
    check_skill_table(readme, _meta(corpus / "surrogate" / "metrics.json"))
    if corpus == COARSE:
        # the coarse table also still matches the original row regex (format unchanged)
        assert len(_SKILL_ROW.findall(readme)) == len(TARGET_COLUMNS)


# --- Fine-only guards (add-fine-corpus-surrogate, design D5/D6) ----------------------------


@_corpora()
def test_committed_binaries_exist_and_are_well_formed(corpus):
    """The committed checkpoint and PNG exist and are not truncated or placeholder files."""
    png = (corpus / "figures" / "evidence_figure.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 100_000
    checkpoint = (corpus / "surrogate" / "surrogate.pt").read_bytes()
    assert checkpoint[:2] == b"PK" and len(checkpoint) > 10_000  # torch zip format


def test_fine_cfd_cost_is_the_recomputed_median():
    """Scenario: The committed fine denominator is the recomputed median."""
    sidecar = _meta(FINE / "figures" / "evidence_figure_metrics.json")
    result = median_cfd_seconds_per_step(sorted(FINE.glob("run_metadata_*.json")))
    assert result["n_configs"] == 27
    # the fine caption names "fine-grid A40 CFD": the cost must come from A40 runs
    assert result["gpu_model"] == "NVIDIA A40"
    assert (
        sidecar["speedup"]["cfd_seconds_per_wingbeat"]
        == result["seconds_per_step"] * sidecar["speedup"]["rows_per_wingbeat"]
    )
    figure_meta = _meta(FINE / "figures" / "run_metadata.json")
    assert figure_meta["cfd_seconds_per_step"] == result["seconds_per_step"]


def test_fine_readme_cycle_mean_table_and_no_config_r2_prose():
    """Scenario: The cycle-mean and skill tables are the fine metrics file; and no `CF_c ≈v`
    prose (checked after the positive table check, so it cannot pass vacuously early)."""
    readme = _readme(FINE)
    check_cycle_mean_table(readme, _meta(FINE / "surrogate" / "metrics.json"))
    normalized = re.sub(r"([≈=])\s+", r"\1", readme.replace("−", "-"))
    assert R2_NEAR_TARGET.findall(normalized) == []


def test_fine_readme_comparison_table_follows_the_overlap_rule():
    """Scenarios: The comparison table is the two metrics files; Only disjoint ranges are
    described as a difference."""
    check_comparison_table(
        _readme(FINE),
        _meta(SURROGATE / "metrics.json"),
        _meta(FINE / "surrogate" / "metrics.json"),
    )


def test_fine_readme_discloses_validation_status_qs_reference_and_cost():
    """Scenarios: The fine README states what "not validated" means; The fine README discloses
    the quasi-steady reference. Fixed numbers are checked verbatim in their cited source."""
    readme = _readme(FINE)
    sidecar = _meta(FINE / "figures" / "evidence_figure_metrics.json")
    check_fine_disclosures(readme)
    check_quoted_in_source(
        readme, RESULTS_MD.read_text(encoding="utf-8"), ("3.7 %", "27.6 %")
    )
    check_fine_qs_disclosure(readme, sidecar)
    cost = median_cfd_seconds_per_step(sorted(FINE.glob("run_metadata_*.json")))
    check_fine_denominator(readme, sidecar, per_step_range=(cost["min"], cost["max"]))


# --- Synthetic tests of the guard helpers (run now, before any fine artifact) --------------


def _synthetic_metrics() -> tuple[dict, dict]:
    """Coarse committed metrics and a 'fine' copy with CF_x shifted so its range is disjoint."""
    coarse = _meta(SURROGATE / "metrics.json")
    fine = copy.deepcopy(coarse)
    rng = fine["seed_sweep"]["range"]["CF_x"]["skill"]
    rng["min"], rng["max"] = 0.5, 0.6
    return coarse, fine


def _synthetic_readme(coarse: dict, fine: dict, **overrides: str) -> str:
    """A README that every fine guard accepts; ``overrides`` replace one named part."""

    def skill_rows() -> str:
        out = [SKILL_HEADER, "|---|---|---|---|"]
        for c in TARGET_COLUMNS:
            s = fine["phase_baseline_skill"]["per_target"][c]
            r = fine["seed_sweep"]["range"][c]["skill"]
            out.append(
                f"| `{c}` | {format_metric(s['skill'])} | {format_metric(r['min'])} to "
                f"{format_metric(r['max'])} | {format_metric(s['phase_baseline_r2'])} |"
            )
        return "\n".join(out)

    def cycle_rows() -> str:
        out = [CYCLE_MEAN_HEADER, "|---|---|"]
        for c in TARGET_COLUMNS:
            r = fine["seed_sweep"]["range"][c]["config_mean_r2"]
            lo, hi = (f"{v:.2f}".replace("-", "−") for v in (r["min"], r["max"]))
            out.append(f"| `{c}` | {lo} to {hi} |")
        return "\n".join(out)

    def comparison_rows() -> str:
        out = [COMPARISON_HEADER, "|---|---|---|---|"]
        for c in TARGET_COLUMNS:
            rc = coarse["seed_sweep"]["range"][c]["skill"]
            rf = fine["seed_sweep"]["range"][c]["skill"]
            out.append(
                f"| `{c}` | {format_metric(rc['min'])} to {format_metric(rc['max'])} | "
                f"{format_metric(rf['min'])} to {format_metric(rf['max'])} | "
                f"{overlap_cell(rc, rf)} |"
            )
        return "\n".join(out)

    parts = {
        "skill": skill_rows(),
        "cycle": cycle_rows(),
        "comparison": comparison_rows(),
        "prose": (
            "`CF_x` skill is lower on fine across 5 seeds. For every other target: no shift "
            "detected. Each grid is scored against its own corpus's phase-only baseline."
        ),
        "disclosures": (
            "Skill = 1 − MSE/MSE₀ over the phase-only baseline; it credits amplitude and "
            "shape changes. The figure shows agreement "
            "with CFD, not with experiment; grid convergence was checked only at one wing "
            "motion outside this sweep (GCI_fine 3.7 % and 27.6 %, "
            "examples/flapping_wing/RESULTS.md). Moments are **lab-frame** components about "
            "the hinge; the wing-frame conversion is not currently tracked. Field capture "
            "writes plotfiles."
        ),
        "speedup": (
            "Batched throughput (N=12,535 rows) is compared with the sequential CFD. "
            "The CFD cost is the median of 2.14 s per step and includes plotfile output and "
            "solver start-up (2.10–3.30 s per step across the runs); the force-only rate is "
            "in docs/force_surrogate/fine-grid-pilot-report.md."
        ),
        "qs": (
            "The uncalibrated, translational-only quasi-steady model (symmetric-rotation AoA, "
            "stroke-plane-normal lift vs lab-z CFD; it omits rotational, added-mass and LEV "
            "lift) is ~0.7× the CFD lift and is not overlaid."
        ),
    }
    parts.update(overrides)
    return (
        f"# Fine\n\n{parts['disclosures']}\n\n{parts['skill']}\n\n"
        f"{parts['cycle']}\n\n## {COMPARISON_HEADING}\n\n{parts['comparison']}\n\n"
        f"{parts['prose']}\n\n## Quasi-steady reference\n\n{parts['qs']}\n\n"
        f"## Speedup\n\n{parts['speedup']}\n\n## Regenerating\n\ncommands\n"
    )


_SYNTHETIC_SIDECAR = {
    "quasi_steady_reference": {"overshoot_factor": 0.71},
    "speedup": {
        "cfd_seconds_per_wingbeat": 4288.0,
        "rows_per_wingbeat": 2000,
        "batch_size": 12535,
    },
}
_SYNTHETIC_RANGE = (2.097, 3.302)
_SYNTHETIC_SOURCE = "| GCI_fine | 3.7 % |\n| GCI_fine | 27.6 % |"


def _all_guards(readme: str, coarse: dict, fine: dict) -> None:
    check_skill_table(readme, fine)
    check_cycle_mean_table(readme, fine)
    check_comparison_table(readme, coarse, fine)
    check_fine_disclosures(readme)
    check_quoted_in_source(readme, _SYNTHETIC_SOURCE, ("3.7 %", "27.6 %"))
    check_fine_qs_disclosure(readme, _SYNTHETIC_SIDECAR)
    check_fine_denominator(readme, _SYNTHETIC_SIDECAR, per_step_range=_SYNTHETIC_RANGE)


def test_guards_accept_a_correct_synthetic_readme():
    coarse, fine = _synthetic_metrics()
    _all_guards(_synthetic_readme(coarse, fine), coarse, fine)


def _replace_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new)


def _defects(coarse: dict, fine: dict) -> dict[str, str]:
    good = _synthetic_readme(coarse, fine)
    cmp_y = next(
        line
        for line in good.splitlines()
        if line.startswith("| `CF_y` |") and line.endswith("| yes |")
    )
    skill_y = next(
        line
        for line in good.splitlines()
        if line.startswith("| `CF_y` |") and line.count("|") == 5 and "yes" not in line
    )
    cycle_z = next(
        line
        for line in good.splitlines()
        if line.startswith("| `CF_z` |") and line.count("|") == 3
    )
    lo_y = fine["seed_sweep"]["range"]["CF_y"]["skill"]["min"]
    off_by_0001 = cmp_y.replace(
        f"| {format_metric(lo_y)} to", f"| {format_metric(lo_y + 0.001)} to", 1
    )
    assert off_by_0001 != cmp_y
    return {
        "flipped overlap cell": _replace_once(
            good, cmp_y, cmp_y[: -len("yes |")] + "no |"
        ),
        "comparison range off by 0.001": _replace_once(good, cmp_y, off_by_0001),
        "missing comparison row": _replace_once(good, cmp_y + "\n", ""),
        "missing skill row": _replace_once(good, skill_y + "\n", ""),
        "perturbed skill cell": _replace_once(
            good, skill_y, skill_y.replace("0.9", "0.8", 1)
        ),
        "cycle-mean range off by 0.01": _replace_once(
            good, cycle_z, cycle_z.replace(" to ", " to 9", 1)
        ),
        "missing cycle-mean row": _replace_once(good, cycle_z + "\n", ""),
        "disjoint target not named": _replace_once(
            good, "`CF_x` skill is lower on fine across 5 seeds. ", ""
        ),
        "overlapping target called higher": _replace_once(
            good,
            "For every other",
            "`CF_y` is higher on fine across 5 seeds. For every other",
        ),
        "free-form comparative": _replace_once(
            good, "lower on fine across 5 seeds", "lower on fine"
        ),
        "banned word improves": _replace_once(
            good, "For every other", "Skill improves. Every other"
        ),
        "banned word drop": _replace_once(
            good, "For every other", "A drop. Every other"
        ),
        "shift used loosely": _replace_once(
            good, "For every other", "A small shift. Every other"
        ),
        "missing 3.7 %": _replace_once(good, "3.7 % and ", ""),
        "missing pilot report": _replace_once(
            good, "docs/force_surrogate/fine-grid-pilot-report.md", "the pilot report"
        ),
        "2.4x claim": _replace_once(good, "# Fine", "# Fine ~2.4× low"),
        "pitch moment": _replace_once(
            good, "Moments are", "The pitch moment and moments are"
        ),
        "QS ratio differs": _replace_once(good, "~0.7×", "~0.8×"),
        "QS nature missing": _replace_once(good, "symmetric-rotation AoA, ", ""),
        "denominator differs": _replace_once(
            good, "2.14 s per step", "2.15 s per step"
        ),
        "denominator ratio stated": _replace_once(
            good, "per step and", "per step (30× the coarse) and"
        ),
        "disjoint target given the wrong direction": _replace_once(
            good,
            "`CF_x` skill is lower on fine across 5 seeds",
            "`CF_x` skill is higher on fine across 5 seeds",
        ),
        "comparative outside its section": _replace_once(
            good, "# Fine\n", "# Fine\n\n`CF_x` is lower on fine across 5 seeds.\n"
        ),
        "banned word greater": _replace_once(
            good, "For every other", "`CF_y` skill is greater. For every other"
        ),
        "denominator superstring": _replace_once(
            good, "2.14 s per step", "12.14 s per step"
        ),
        "prose after a code-fence comment": _replace_once(
            good,
            "\n\n## Quasi-steady reference",
            "\n\n```bash\n# regenerate the table\n```\n\nSkill improves.\n\n"
            "## Quasi-steady reference",
        ),
        "row with an empty target cell": _replace_once(
            good, cmp_y + "\n", cmp_y + "\n|  | 0.9 | 0.9 | yes |\n"
        ),
        "plotfile disclosure only outside Speedup": _replace_once(
            _replace_once(
                good,
                "includes plotfile output and solver start-up",
                "includes solver start-up",
            ),
            "Field capture writes plotfiles.",
            "Field capture writes plotfiles; the CFD cost includes plotfile output.",
        ),
        "start-up disclosure missing": _replace_once(
            good,
            "includes plotfile output and solver start-up",
            "includes plotfile output",
        ),
        "per-step range missing": _replace_once(
            good, " (2.10–3.30 s per step across the runs)", ""
        ),
        "comparative: higher than on coarse": _replace_once(
            good,
            "For every other",
            "`CF_y` skill is higher than on coarse. For every other",
        ),
        "comparative: lower for the fine grid": _replace_once(
            good,
            "For every other",
            "`CF_y` is lower for the fine grid. For every other",
        ),
        "allowed form split across a line for an overlapping target": _replace_once(
            good,
            "For every other",
            "`CF_y` is lower\non fine across 5 seeds. For every other",
        ),
        "comparative about fine outside the section": _replace_once(
            good,
            "commands\n",
            "commands\n\nThe fine grid improves every target's skill.\n",
        ),
        "duplicate skill table with wrong values": good
        + "\n\n"
        + good[
            good.index(SKILL_HEADER) : good.index("\n\n", good.index(SKILL_HEADER))
        ].replace("0.9", "0.1")
        + "\n",
        "duplicate Speedup heading": good
        + "\n## Speedup (revised)\n\nActually 5.00 s per step.\n",
        "GCI superstring": _replace_once(good, "3.7 % and", "13.7 % and"),
        "extra per-step value in Speedup": _replace_once(
            good,
            "2.14 s per step and",
            "2.14 s per step (precisely 9.99 s per step) and",
        ),
        "extra QS ratio": _replace_once(
            good, "~0.7× the CFD lift", "~0.7× (or ~3.0× by peak) the CFD lift"
        ),
        "ratio: times slower than coarse": _replace_once(
            good, "per step and", "per step (30 times slower than coarse) and"
        ),
        "ratio: factor of": _replace_once(
            good, "per step and", "per step (a factor of 30 above the coarse cost) and"
        ),
        "own-baseline sentence missing": _replace_once(
            good,
            " Each grid is scored against its own corpus's phase-only baseline.",
            "",
        ),
        "resolution attribution": _replace_once(
            good, "For every other", "Grid resolution explains `CF_x`. For every other"
        ),
        "QS omitted terms missing": _replace_once(
            good, "; it omits rotational, added-mass and LEV lift", ""
        ),
        "QS rotational term missing": _replace_once(
            good, "omits rotational, added-mass", "omits added-mass"
        ),
        "amplitude and shape missing": _replace_once(
            good, "; it credits amplitude and shape changes", ""
        ),
        "sequential missing": _replace_once(
            good, "with the sequential CFD", "with the CFD"
        ),
        "batch size missing": _replace_once(good, " (N=12,535 rows)", ""),
        "QS paragraph outside its section": _replace_once(
            good,
            "## Quasi-steady reference\n\n",
            "## Quasi-steady reference\n\nSee below.\n\n## Model\n\n",
        ),
    }


@pytest.mark.parametrize(
    "defect",
    [
        "flipped overlap cell",
        "comparison range off by 0.001",
        "missing comparison row",
        "missing skill row",
        "perturbed skill cell",
        "cycle-mean range off by 0.01",
        "missing cycle-mean row",
        "disjoint target not named",
        "overlapping target called higher",
        "free-form comparative",
        "banned word improves",
        "banned word drop",
        "shift used loosely",
        "missing 3.7 %",
        "missing pilot report",
        "2.4x claim",
        "pitch moment",
        "QS ratio differs",
        "QS nature missing",
        "denominator differs",
        "denominator ratio stated",
        "disjoint target given the wrong direction",
        "comparative outside its section",
        "banned word greater",
        "denominator superstring",
        "prose after a code-fence comment",
        "row with an empty target cell",
        "plotfile disclosure only outside Speedup",
        "start-up disclosure missing",
        "per-step range missing",
        "QS paragraph outside its section",
        "comparative: higher than on coarse",
        "comparative: lower for the fine grid",
        "allowed form split across a line for an overlapping target",
        "comparative about fine outside the section",
        "duplicate skill table with wrong values",
        "duplicate Speedup heading",
        "GCI superstring",
        "extra per-step value in Speedup",
        "extra QS ratio",
        "ratio: times slower than coarse",
        "ratio: factor of",
        "own-baseline sentence missing",
        "resolution attribution",
        "QS omitted terms missing",
        "QS rotational term missing",
        "amplitude and shape missing",
        "sequential missing",
        "batch size missing",
    ],
)
def test_guards_reject_each_defect_with_assertion_error(defect):
    coarse, fine = _synthetic_metrics()
    readme = _defects(coarse, fine)[defect]
    with pytest.raises(AssertionError):
        _all_guards(readme, coarse, fine)


def test_guards_reject_a_null_range_not_shown_as_na():
    coarse, fine = _synthetic_metrics()
    good = _synthetic_readme(coarse, fine)
    fine_null = copy.deepcopy(fine)
    fine_null["seed_sweep"]["range"]["CF_y"]["skill"] = None
    with pytest.raises(AssertionError):
        check_comparison_table(good, coarse, fine_null)
    assert overlap_cell(coarse["seed_sweep"]["range"]["CF_y"]["skill"], None) == "n/a"


def test_guards_raise_assertion_error_on_a_metrics_file_missing_a_key():
    """A metrics.json lacking a key the guards read fails as a content mismatch
    (AssertionError), not as a KeyError that reads like a coding error."""
    coarse, fine = _synthetic_metrics()
    readme = _synthetic_readme(coarse, fine)
    broken = copy.deepcopy(fine)
    del broken["phase_baseline_skill"]["per_target"]["CF_mz"]["phase_baseline_r2"]
    with pytest.raises(AssertionError, match="phase_baseline_r2"):
        check_skill_table(readme, broken)
    broken = copy.deepcopy(fine)
    broken["seed_sweep"]["range"]["CF_y"]["skill"] = [0.9, 0.95]
    with pytest.raises(AssertionError, match="not an object"):
        check_comparison_table(readme, coarse, broken)


def test_touching_ranges_count_as_overlapping():
    assert overlap_cell({"min": 0.1, "max": 0.5}, {"min": 0.5, "max": 0.9}) == "yes"
    assert overlap_cell({"min": 0.1, "max": 0.5}, {"min": 0.50001, "max": 0.9}) == "no"


@pytest.mark.parametrize(
    "guard",
    [
        lambda r: check_skill_table(r, _meta(SURROGATE / "metrics.json")),
        lambda r: check_cycle_mean_table(r, _meta(SURROGATE / "metrics.json")),
        lambda r: check_comparison_table(
            r, _meta(SURROGATE / "metrics.json"), _meta(SURROGATE / "metrics.json")
        ),
        check_fine_disclosures,
        lambda r: check_fine_qs_disclosure(r, _SYNTHETIC_SIDECAR),
        lambda r: check_fine_denominator(r, _SYNTHETIC_SIDECAR),
    ],
    ids=["skill", "cycle-mean", "comparison", "disclosures", "qs", "denominator"],
)
def test_guards_raise_assertion_error_on_a_readme_without_tables(guard):
    """On a README with no tables (like today's fine one) every guard raises AssertionError,
    never AttributeError/KeyError/IndexError, so a missing table reads as a content failure."""
    with pytest.raises(AssertionError):
        guard("# Fine\n\nNot yet built.\n")
