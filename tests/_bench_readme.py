"""Render the fine README's bench blocks from ``bench/summary.json`` (add-surrogate-comparison-bench).

Every number in the README's bench section sits inside a generated block delimited by
:func:`begin` / :func:`end` markers, and ``tests/test_surrogate_bench_readme.py`` requires each
block to equal its rendering here. The prose between the blocks carries no numbers, so the README
cannot drift from ``summary.json``.

Conventions (design D8, tasks 11.2):

- skill is compared across entries within one split, never across splits;
- a drop from ``interpolation`` to a face is read on ``rmse_frac_component_peak``;
- the 2 × 2 is read from the face metrics without the labelled holdouts, and every cell pair
  cites its 5 paired per-seed differences, here as a sign count and a range; the interaction is
  shown as a range only (descriptive, not tested).
"""

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

MLP_2X2 = ("mlp_h1", "mlp_h3", "mlp_w256d5", "mlp_w256d5_h3")
INTERPOLATION = "interpolation"
FACE_PREFIX = "face:"

# (label, minuend, subtrahend): each column is minuend minus subtrahend, paired by seed.
CONTRASTS = (
    ("three harmonics, shipped size", "mlp_h3", "mlp_h1"),
    ("three harmonics, larger size", "mlp_w256d5_h3", "mlp_w256d5"),
    ("larger size, one harmonic", "mlp_w256d5", "mlp_h1"),
    ("larger size, three harmonics", "mlp_w256d5_h3", "mlp_h3"),
    ("larger size minus three harmonics", "mlp_w256d5", "mlp_h3"),
)
INTERACTION_LABEL = "interaction (descriptive)"

BLOCKS = ("skill", "rmse", "contrasts", "gate")


def begin(name: str) -> str:
    return f"<!-- bench:{name} begin (generated from bench/summary.json) -->"


def end(name: str) -> str:
    return f"<!-- bench:{name} end -->"


def extract_block(text: str, name: str) -> str:
    """The text strictly between the block's markers; raise ``AssertionError`` if absent."""
    head, tail = begin(name), end(name)
    assert text.count(head) == 1, (
        f"block {name!r}: begin marker found {text.count(head)} times"
    )
    assert text.count(tail) == 1, (
        f"block {name!r}: end marker found {text.count(tail)} times"
    )
    start = text.index(head) + len(head)
    stop = text.index(tail)
    assert start <= stop, f"block {name!r}: end marker precedes begin marker"
    return text[start:stop].strip("\n")


def splice(text: str, name: str, body: str) -> str:
    """Replace a block's body (used once to write the README; tests only read)."""
    head, tail = begin(name), end(name)
    start = text.index(head) + len(head)
    stop = text.index(tail)
    return text[:start] + "\n" + body + "\n" + text[stop:]


# --- Formatting ------------------------------------------------------------------------------


def _skill(value: float) -> str:
    return "n/a" if not np.isfinite(value) else f"{value:.4f}"


def _percent(value: float) -> str:
    return "n/a" if not np.isfinite(value) else f"{100 * value:.2f} %"


def _signed(value: float) -> str:
    return "n/a" if not np.isfinite(value) else f"{value:+.4f}"


def _range(values: Sequence[float], fmt) -> str:
    arr = np.asarray(values, dtype=float)
    if arr.size == 1:
        return fmt(float(arr[0]))
    if not np.all(np.isfinite(arr)):
        return "n/a"
    return f"{fmt(float(arr.min()))} to {fmt(float(arr.max()))}"


def _row(cells: Sequence[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = [_row(header), _row(["---"] * len(header))]
    lines += [_row(r) for r in rows]
    return "\n".join(lines)


# --- Data access ---------------------------------------------------------------------------------


def split_order(summary: Mapping[str, Any]) -> list[str]:
    """The splits in run order (``holdout_overlap`` is built from the splits in order)."""
    return list(summary["holdout_overlap"])


def per_seed_target_mean(
    records: Sequence[Mapping[str, Any]], metric: str
) -> dict[tuple[str, str], dict[int, float]]:
    """``{(entry, split): {seed: mean over targets of metric}}`` from pooled records.

    A ``null`` value (a NaN) makes that seed's mean NaN.
    """
    acc: dict[tuple[str, str], dict[int, list[float]]] = {}
    for r in records:
        value = r[metric]
        acc.setdefault((r["entry"], r["split"]), {}).setdefault(
            int(r["seed"]), []
        ).append(float("nan") if value is None else float(value))
    return {
        key: {seed: float(np.mean(v)) for seed, v in sorted(seeds.items())}
        for key, seeds in acc.items()
    }


def _per_seed_skill_mean(
    summary: Mapping[str, Any], entry: str, split: str
) -> dict[int, float]:
    per_seed = summary["per_seed_skill"][entry][split]
    return {
        int(seed): float(
            np.mean([float("nan") if v is None else float(v) for v in skills.values()])
        )
        for seed, skills in sorted(per_seed.items(), key=lambda kv: int(kv[0]))
    }


# --- Blocks --------------------------------------------------------------------------------------


def render_skill(summary: Mapping[str, Any]) -> str:
    """Skill over each split's phase-only baseline: per seed, the mean over the six targets;
    a learned entry shows the range over its seeds, a ridge entry its single fit."""
    means = per_seed_target_mean(summary["pooled"], "skill")
    entries = list(summary["entries"])
    rows = []
    for split in split_order(summary):
        rows.append(
            [f"`{split}`"]
            + [_range(list(means[(e, split)].values()), _skill) for e in entries]
        )
    return _table(["split"] + [f"`{e}`" for e in entries], rows)


def render_rmse(summary: Mapping[str, Any]) -> str:
    """RMS error as a percentage of each target's peak, mean over targets, per seed: the
    interpolation split, then each face with the labelled holdouts left out."""
    interp = per_seed_target_mean(summary["pooled"], "rmse_frac_component_peak")
    faces = per_seed_target_mean(
        summary["faces_without_holdouts"], "rmse_frac_component_peak"
    )
    entries = list(summary["entries"])
    rows = [
        [f"`{INTERPOLATION}` (the 6 holdouts)"]
        + [_range(list(interp[(e, INTERPOLATION)].values()), _percent) for e in entries]
    ]
    for split in split_order(summary):
        if not split.startswith(FACE_PREFIX):
            continue
        n_held = summary["holdout_overlap"][split]
        label = f"`{split}` without its {n_held} holdout(s)" if n_held else f"`{split}`"
        rows.append(
            [label]
            + [_range(list(faces[(e, split)].values()), _percent) for e in entries]
        )
    return _table(["test set"] + [f"`{e}`" for e in entries], rows)


def _contrast_sources(summary: Mapping[str, Any]) -> list[tuple[str, Any]]:
    """Per row: label and ``{entry: {seed: mean skill}}`` for the four 2 × 2 entries."""
    faces = per_seed_target_mean(summary["faces_without_holdouts"], "skill")
    rows = [
        (
            f"`{INTERPOLATION}` (holdout-selected; not new evidence)",
            {e: _per_seed_skill_mean(summary, e, INTERPOLATION) for e in MLP_2X2},
        )
    ]
    for split in split_order(summary):
        if not split.startswith(FACE_PREFIX):
            continue
        n_held = summary["holdout_overlap"][split]
        label = f"`{split}` without its {n_held} holdout(s)" if n_held else f"`{split}`"
        rows.append((label, {e: faces[(e, split)] for e in MLP_2X2}))
    return rows


def _paired(a: Mapping[int, float], b: Mapping[int, float]) -> list[float]:
    assert list(a) == list(b), f"seeds differ: {list(a)} vs {list(b)}"
    return [a[s] - b[s] for s in a]


def _sign_cell(diffs: Sequence[float]) -> str:
    arr = np.asarray(diffs, dtype=float)
    if not np.all(np.isfinite(arr)):
        return "n/a"
    return f"{int((arr > 0).sum())}/{arr.size} > 0; {_range(arr, _signed)}"


def render_contrasts(summary: Mapping[str, Any]) -> str:
    """Paired per-seed differences in mean skill between 2 × 2 cells, within each test set."""
    rows = []
    for label, cells in _contrast_sources(summary):
        row = [label]
        for _, a, b in CONTRASTS:
            row.append(_sign_cell(_paired(cells[a], cells[b])))
        interaction = np.subtract(
            _paired(cells["mlp_w256d5_h3"], cells["mlp_w256d5"]),
            _paired(cells["mlp_h3"], cells["mlp_h1"]),
        )
        row.append(_range(interaction, _signed))
        rows.append(row)
    header = ["test set"] + [f"{lab} (`{a}` − `{b}`)" for lab, a, b in CONTRASTS]
    return _table(header + [INTERACTION_LABEL], rows)


def _verdict_cell(record: Mapping[str, Any]) -> str:
    verdict = record["verdict"]
    if verdict == "not_applicable":
        return "—"
    margin = record.get("margin")
    if margin is None:
        return f"{verdict} (no margin)"
    if margin == "inf":
        return f"{verdict} (∞)"
    return f"{verdict} ({float(margin):.2f})"


def render_gate(summary: Mapping[str, Any]) -> str:
    """The provisional gate on ``interpolation``: per component and yardstick, each entry's
    verdict and margin (yardstick over worst-seed error; above 1 is inside)."""
    entries = summary["gate"]["entries"]
    names = list(summary["entries"])
    first = entries[names[0]]["components"]
    # A yardstick unavailable for every entry and component is one footnote, not a row each;
    # one available anywhere keeps all its rows.
    by_yardstick: dict[str, list[dict]] = {}
    for e in names:
        for component, yardsticks in entries[e]["components"].items():
            for yardstick, record in yardsticks.items():
                by_yardstick.setdefault(yardstick, []).append(record)
    footnoted = {
        y: sorted({str(r.get("reason")) for r in records})
        for y, records in by_yardstick.items()
        if all(r["verdict"] == "unavailable" for r in records)
    }
    rows = []
    for component, yardsticks in first.items():
        for yardstick in yardsticks:
            if yardstick in footnoted:
                continue
            cells = [
                _verdict_cell(entries[e]["components"][component][yardstick])
                for e in names
            ]
            if all(c == "—" for c in cells):
                continue
            rows.append([f"`{component}`", f"`{yardstick}`"] + cells)
    table = _table(["component", "yardstick"] + [f"`{e}`" for e in names], rows)
    notes = [
        f"`{y}`: unavailable for every entry and component ({'; '.join(reasons)})."
        for y, reasons in footnoted.items()
    ]
    return table + ("\n\n" + "\n".join(notes) if notes else "")


RENDERERS = {
    "skill": render_skill,
    "rmse": render_rmse,
    "contrasts": render_contrasts,
    "gate": render_gate,
}


def render_all(summary: Mapping[str, Any]) -> dict[str, str]:
    return {name: RENDERERS[name](summary) for name in BLOCKS}
