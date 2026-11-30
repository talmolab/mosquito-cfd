"""Render the fine README's bench blocks from ``bench/summary.json`` (add-surrogate-comparison-bench).

The README's bench tables and the 2 × 2 reading sit inside generated blocks delimited by
:func:`begin` / :func:`end` markers, and ``tests/test_surrogate_bench_readme.py`` requires each
block to equal its rendering here. The 2 × 2 subsection's hand-written prose may carry no digit
and no number word, so every count in it is generated.

To rewrite the blocks after a new bench run (from the repository root)::

    uv run python tests/_bench_readme.py

Conventions (design D8, tasks 11.2):

- skill is compared across entries within one split, never across splits;
- a drop from ``interpolation`` to a face is read on ``rmse_frac_component_peak``;
- the 2 × 2 is read from the face metrics without the labelled holdouts, and every cell pair
  cites its paired per-seed differences, here as a sign count and a range; a sign count of all
  seeds reads "at least as well", never a margin; the interaction is a range only (descriptive,
  not tested).
"""

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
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

BLOCKS = ("skill", "rmse", "contrasts", "reading", "gate")

_REPO = Path(__file__).resolve().parents[1]
README = _REPO / "examples" / "prelim_sweep_fine" / "README.md"
SUMMARY = _REPO / "examples" / "prelim_sweep_fine" / "bench" / "summary.json"


def begin(name: str) -> str:
    return f"<!-- bench:{name} begin (generated from bench/summary.json) -->"


def end(name: str) -> str:
    return f"<!-- bench:{name} end -->"


def _bounds(text: str, name: str) -> tuple[int, int]:
    """Start and stop of the block's body; raise ``AssertionError`` on bad markers."""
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
    return start, stop


def extract_block(text: str, name: str) -> str:
    """The text strictly between the block's markers."""
    start, stop = _bounds(text, name)
    return text[start:stop].strip("\n")


def strip_blocks(text: str) -> str:
    """``text`` with every block's body removed (markers kept), cut by marker position."""
    for name in BLOCKS:
        if begin(name) in text or end(name) in text:
            start, stop = _bounds(text, name)
            text = text[:start] + "\n" + text[stop:]
    return text


def splice(text: str, name: str, body: str) -> str:
    """Replace a block's body."""
    start, stop = _bounds(text, name)
    return text[:start] + "\n" + body + "\n" + text[stop:]


# --- Formatting ------------------------------------------------------------------------------


def _skill(value: float) -> str:
    return "n/a" if not np.isfinite(value) else f"{value:.4f}"


def _percent(value: float) -> str:
    return "n/a" if not np.isfinite(value) else f"{100 * value:.2f} %"


def _signed(value: float) -> str:
    return "n/a" if not np.isfinite(value) else f"{value:+.4f}"


def _range(values: Sequence[float], fmt: Callable[[float], str]) -> str:
    arr = np.asarray(values, dtype=float)
    assert arr.size > 0, "no values to show"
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
    """The splits in run order.

    ``holdout_overlap`` is built from the splits in order;
    ``test_surrogate_bench_committed.check_summary`` asserts that order equals ``splits.json``'s.
    """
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


def _face_label(summary: Mapping[str, Any], split: str) -> str:
    n_held = summary["holdout_overlap"][split]
    return f"`{split}` without its {n_held} holdout(s)" if n_held else f"`{split}`"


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
    """RMS error as a percentage of each target's peak, mean over targets, per seed, for every
    split in run order: interpolation and the controls on the labelled holdouts, each face with
    its labelled holdouts left out."""
    interp = per_seed_target_mean(summary["pooled"], "rmse_frac_component_peak")
    faces = per_seed_target_mean(
        summary["faces_without_holdouts"], "rmse_frac_component_peak"
    )
    entries = list(summary["entries"])
    n_holdouts = summary["holdout_overlap"][INTERPOLATION]
    rows = []
    for split in split_order(summary):
        if split == INTERPOLATION:
            label, source = f"`{INTERPOLATION}` (the {n_holdouts} holdouts)", interp
        elif split.startswith(FACE_PREFIX):
            label, source = _face_label(summary, split), faces
        else:  # a control: the same holdouts as interpolation
            label, source = f"`{split}` (the {n_holdouts} holdouts)", interp
        rows.append(
            [label]
            + [_range(list(source[(e, split)].values()), _percent) for e in entries]
        )
    return _table(["test set"] + [f"`{e}`" for e in entries], rows)


def _contrast_sources(
    summary: Mapping[str, Any],
) -> list[tuple[str, str, dict[str, dict[int, float]]]]:
    """Per row: split, label and ``{entry: {seed: mean skill}}`` for the four 2 × 2 entries."""
    faces = per_seed_target_mean(summary["faces_without_holdouts"], "skill")
    rows = [
        (
            INTERPOLATION,
            f"`{INTERPOLATION}` (holdout-selected; not new evidence)",
            {e: _per_seed_skill_mean(summary, e, INTERPOLATION) for e in MLP_2X2},
        )
    ]
    for split in split_order(summary):
        if not split.startswith(FACE_PREFIX):
            continue
        rows.append(
            (
                split,
                _face_label(summary, split),
                {e: faces[(e, split)] for e in MLP_2X2},
            )
        )
    return rows


def _paired(a: Mapping[int, float], b: Mapping[int, float]) -> list[float]:
    assert list(a) == list(b), f"seeds differ: {list(a)} vs {list(b)}"
    return [a[s] - b[s] for s in a]


def _interaction(cells: Mapping[str, Mapping[int, float]]) -> np.ndarray:
    return np.subtract(
        _paired(cells["mlp_w256d5_h3"], cells["mlp_w256d5"]),
        _paired(cells["mlp_h3"], cells["mlp_h1"]),
    )


def _sign_cell(diffs: Sequence[float]) -> str:
    arr = np.asarray(diffs, dtype=float)
    if not np.all(np.isfinite(arr)):
        return "n/a"
    return f"{int((arr > 0).sum())}/{arr.size} > 0; {_range(arr, _signed)}"


def render_contrasts(summary: Mapping[str, Any]) -> str:
    """Paired per-seed differences in mean skill between 2 × 2 cells, within each test set."""
    rows = []
    for _, label, cells in _contrast_sources(summary):
        row = [label]
        for _, a, b in CONTRASTS:
            row.append(_sign_cell(_paired(cells[a], cells[b])))
        row.append(_range(_interaction(cells), _signed))
        rows.append(row)
    header = ["test set"] + [f"{lab} (`{a}` − `{b}`)" for lab, a, b in CONTRASTS]
    return _table(header + [INTERACTION_LABEL], rows)


def _sign_phrase(diffs: Sequence[float]) -> str:
    """How a contrast's paired differences read (design D8)."""
    arr = np.asarray(diffs, dtype=float)
    if not np.all(np.isfinite(arr)):
        return "not available (a seed is NaN)"
    k, n = int((arr > 0).sum()), arr.size
    if k == n:
        return "at least as well on every seed"
    if int((arr < 0).sum()) == n:
        return "lower on every seed"
    return f"higher on {k} of {n} seeds"


def _scores(entry: str, phrase: str) -> str:
    """``entry scores <phrase>``, or the phrase alone when a seed is NaN."""
    if phrase.startswith("not available"):
        return phrase
    return f"`{entry}` scores {phrase}"


def render_reading(summary: Mapping[str, Any]) -> str:
    """The 2 × 2 read on the faces without their labelled holdouts: for each contrast, the faces
    grouped by how its paired per-seed differences fall, and where the interaction's range
    includes zero."""
    faces = [row for row in _contrast_sources(summary) if row[0] != INTERPOLATION]
    lines = []
    for label, a, b in CONTRASTS:
        groups: dict[str, list[str]] = {}
        for split, _, cells in faces:
            phrase = _sign_phrase(_paired(cells[a], cells[b]))
            groups.setdefault(phrase, []).append(f"`{split}`")
        parts = "; ".join(f"{p} on {', '.join(s)}" for p, s in groups.items())
        lines.append(f"- **{label}** (`{a}` − `{b}`): {parts}.")
    straddle, missing = [], []
    for split, _, cells in faces:
        r = _interaction(cells)
        if not np.all(np.isfinite(r)):
            missing.append(f"`{split}`")
        elif r.min() <= 0 <= r.max():
            straddle.append(f"`{split}`")
    line = (
        f"- **{INTERACTION_LABEL}**: its range includes zero on {len(straddle)} of "
        f"{len(faces)} faces ({', '.join(straddle) or 'none'})"
    )
    if missing:
        line += f"; not available (a seed is NaN) on {', '.join(missing)}"
    lines.append(line + ".")
    # Which change scores higher, by face: the last contrast column, read the same way.
    _, a, b = CONTRASTS[-1]
    lines.append(
        f"- **which change scores higher** (`{a}` − `{b}`, by face): "
        + "; ".join(
            f"`{split}`: {_scores(a, _sign_phrase(_paired(cells[a], cells[b])))}"
            for split, _, cells in faces
        )
        + "."
    )
    return "\n".join(lines)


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
        for yardsticks in entries[e]["components"].values():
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
    outside = []
    for component, yardsticks in first.items():
        for yardstick in yardsticks:
            verdicts = {
                e: entries[e]["components"][component][yardstick]["verdict"]
                for e in names
            }
            out = [f"`{e}`" for e, v in verdicts.items() if v == "outside"]
            if not out:
                continue
            others = [f"`{e}`" for e, v in verdicts.items() if v != "outside"]
            outside.append(
                f"- `{component}` against `{yardstick}`: outside for {', '.join(out)}"
                + (f"; not outside for {', '.join(others)}" if others else "")
                + "."
            )
    text = table
    if notes:
        text += "\n\n" + "\n".join(notes)
    text += "\n\nOutside verdicts:\n\n" + ("\n".join(outside) or "- none.")
    return text


RENDERERS = {
    "skill": render_skill,
    "rmse": render_rmse,
    "contrasts": render_contrasts,
    "reading": render_reading,
    "gate": render_gate,
}


def render_all(summary: Mapping[str, Any]) -> dict[str, str]:
    return {name: RENDERERS[name](summary) for name in BLOCKS}


def main() -> None:
    """Rewrite every block of the fine README from the committed ``bench/summary.json``."""
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    text = README.read_text(encoding="utf-8")
    for name, body in render_all(summary).items():
        text = splice(text, name, body)
    README.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
