"""Stage 1 settling results (add-settled-beat-corpus task 13.1).

The committed report, decision and data must agree with each other and with an external run:
- ``DECISION.md``'s decision block equals ``decide_beat_count`` recomputed from the committed
  datasets (through ``build_settling_report``);
- every force-derived number in ``settling_report.json`` recomputes to ``rel = 1e-12``; field
  values are copied from the run records with the plotfile hashes they came from, and are checked
  against those records, not recomputed;
- the precedence check passes;
- the coarse ``s45_f100_p30`` long run reproduces the exploration study's E0b 6-beat run of the same
  configuration and image over beats 1-6, within the C1 comparison tolerance.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.force_surrogate.constants import DT
from mosquito_cfd.force_surrogate.settling import (
    COMPARE_PRINT_UNITS,
    COMPARE_RELATIVE_TO_COLUMN,
    TARGETS,
    build_settling_report,
    check_precedence,
    print_unit,
)

REPO = Path(__file__).resolve().parents[1]
SETTLING = REPO / "examples" / "settling_check"
_CHANGES = REPO / "openspec" / "changes"
# The change's design.md, active or (after archiving) under archive/<date>-add-settled-beat-corpus.
DESIGN = next(
    (
        p
        for p in (
            _CHANGES / "add-settled-beat-corpus" / "design.md",
            *sorted(_CHANGES.glob("archive/*-add-settled-beat-corpus/design.md")),
        )
        if p.exists()
    ),
    _CHANGES / "add-settled-beat-corpus" / "design.md",
)
E0B = REPO / "tests" / "fixtures" / "settling" / "e0b_s45_f100_p30_6beat.parquet"
_BLOCK = re.compile(
    r"<!-- settling-decision:start -->(.*?)<!-- settling-decision:end -->", re.S
)


def _committed_report() -> dict:
    return json.loads((SETTLING / "settling_report.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def recomputed() -> dict:
    return build_settling_report(
        SETTLING, repo_root=REPO, git_commit=_committed_report()["git_commit"]
    )


def parse_decision_block(text: str) -> dict[str, str]:
    """The ``key = value`` lines between the settling-decision anchors of ``DECISION.md``."""
    blocks = _BLOCK.findall(text)
    if len(blocks) != 1:
        raise ValueError(f"expected one settling-decision block, found {len(blocks)}")
    out: dict[str, str] = {}
    for line in blocks[0].splitlines():
        line = line.strip()
        if not line or line.startswith("```"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            raise ValueError(f"not a key = value line: {line!r}")
        if key.strip() in out:
            raise ValueError(f"duplicate key {key.strip()!r} in the decision block")
        out[key.strip()] = value.strip()
    return out


def _as_block(decision: dict) -> dict[str, str]:
    return {
        "action": decision["action"],
        "n_star": "none" if decision["n_star"] is None else str(decision["n_star"]),
        "run": decision["run"],
        "beat": "none" if decision["beat"] is None else str(decision["beat"]),
        "target": "none" if decision["target"] is None else decision["target"],
    }


def test_report_is_complete():
    report = _committed_report()
    assert report["status"] == "complete"
    assert report["settling_py_matches_records"] is True


def test_decision_block_equals_the_recomputed_decision(recomputed):
    block = parse_decision_block((SETTLING / "DECISION.md").read_text(encoding="utf-8"))
    assert block == _as_block(recomputed["decision"])
    assert block == _as_block(_committed_report()["decision"])


def _block(body: str) -> str:
    return f"<!-- settling-decision:start -->\n{body}\n<!-- settling-decision:end -->"


def test_decision_block_parser_rejects_malformed_blocks():
    one = _block("action = stop")
    assert parse_decision_block(one) == {"action": "stop"}
    with pytest.raises(ValueError, match="found 2"):
        parse_decision_block(one + "\n" + one)
    with pytest.raises(ValueError, match="not a key = value"):
        parse_decision_block(_block("action stop"))
    with pytest.raises(ValueError, match="duplicate key 'action'"):
        parse_decision_block(_block("action = regenerate\naction = stop"))


def _assert_same(got, want, path="report"):
    if isinstance(want, dict):
        assert isinstance(got, dict), path
        assert set(got) == set(want), f"{path}: keys differ {set(got) ^ set(want)}"
        for key in want:
            _assert_same(got[key], want[key], f"{path}.{key}")
    elif isinstance(want, list):
        assert isinstance(got, list) and len(got) == len(want), path
        for i, (g, w) in enumerate(zip(got, want, strict=True)):
            _assert_same(g, w, f"{path}[{i}]")
    elif isinstance(want, float) and not isinstance(want, bool):
        assert isinstance(got, float), path
        assert math.isclose(got, want, rel_tol=1e-12, abs_tol=0.0), (
            f"{path}: {got!r} != {want!r}"
        )
    else:
        assert got == want, f"{path}: {got!r} != {want!r}"


def test_report_recomputes_from_the_committed_data(recomputed):
    # Round-trip through JSON so the recomputed report has the committed file's types.
    again = json.loads(json.dumps(recomputed))
    _assert_same(again, _committed_report())


def test_field_values_are_the_records_with_their_plotfile_hashes():
    report = _committed_report()
    for name, run in report["runs"].items():
        record = json.loads(
            (SETTLING / "records" / f"{name}.json").read_text(encoding="utf-8")
        )
        assert run["field_change"] == record.get("field_change"), name
        if run["grid"] == "fine":
            hashes = run["field_change"]["plotfile_header_sha256"]
            assert hashes and all(
                re.fullmatch(r"[0-9a-f]{64}", h) for h in _flat_strings(hashes)
            ), name


def _flat_strings(value) -> list[str]:
    if isinstance(value, dict):
        return [s for v in value.values() for s in _flat_strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _flat_strings(v)]
    return [value]


def test_precedence_passes():
    assert check_precedence(SETTLING, repo_root=REPO) == []


def test_coarse_s45_reproduces_the_e0b_run():
    """Beats 1-6 of coarse ``s45_f100_p30`` against E0b's 6-beat run (same deck and image).

    The fixture keeps only the ``CF_*`` columns. Each is the same fixed linear map of a raw force
    or moment (``-F / F_ref`` with one ``F_ref`` per configuration), so the C1 rule applied to
    ``CF_*`` checks the raw values up to that one scale factor.
    """
    e0b = pd.read_parquet(E0B)
    data = pd.read_parquet(SETTLING / "coarse" / "dataset.parquet")
    run = data[data["config_name"] == "s45_f100_p30"]
    e0b = e0b.assign(step=np.round(e0b["time"] / DT).astype(np.int64))
    run = run.assign(step=np.round(run["time"] / DT).astype(np.int64))
    assert not e0b["step"].duplicated().any() and not run["step"].duplicated().any()
    reference = e0b[e0b["wingbeat"] < 6]
    assert list(reference["step"]) == list(range(12000))
    matched = reference.merge(run, on="step", suffixes=("_e0b", "_run"), how="left")
    assert matched[[f"{t}_run" for t in TARGETS]].notna().all().all()
    for target in TARGETS:
        ref = matched[f"{target}_e0b"].to_numpy(dtype=float)
        got = matched[f"{target}_run"].to_numpy(dtype=float)
        tolerance = np.maximum(
            COMPARE_RELATIVE_TO_COLUMN * np.max(np.abs(ref)),
            COMPARE_PRINT_UNITS * print_unit(ref),
        )
        bad = np.flatnonzero(~(np.abs(got - ref) <= tolerance))
        assert bad.size == 0, (
            f"{target}: {bad.size} rows differ, first at step "
            f"{int(matched['step'].iloc[bad[0]])}"
        )


def test_decision_lists_every_downstream_rerun():
    """``DECISION.md`` carries design D10's rerun list (the list lives in design.md)."""
    design = DESIGN.read_text(encoding="utf-8")
    section = design.split("## D10.", 1)[1].split("\n## ", 1)[0]
    reruns = [
        row.split("|")[1].strip()
        for row in section.splitlines()
        if row.startswith("| ") and not row.startswith("| rerun") and "---" not in row
    ]
    assert len(reruns) == 10
    decision = (SETTLING / "DECISION.md").read_text(encoding="utf-8")
    for rerun in reruns:
        assert rerun in decision, rerun


def _decision_text() -> str:
    return (SETTLING / "DECISION.md").read_text(encoding="utf-8")


def test_decision_states_the_caveats():
    decision = " ".join(_decision_text().split())
    for needle in (
        "#204",
        "#217",
        "Noise floors",
        "Near-wing velocity field",
        "Mean lift drift",
        "PREREGISTRATION.md",
        "first** run in manifest order",
    ):
        assert needle in decision, needle


def _section_rows(heading: str) -> dict[str, list[str]]:
    """Table rows of one ``DECISION.md`` section, keyed by the first cell without backticks."""
    section = _decision_text().split(f"## {heading}", 1)[1].split("\n## ", 1)[0]
    rows = {}
    for line in section.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows[cells[0].strip("`")] = cells[1:]
    return rows


def _number(cell: str) -> str:
    return cell.replace("−", "-").replace("%", "").split(" ")[0]


def test_decision_noise_table_is_the_report():
    report = _committed_report()
    rows = _section_rows("Noise floors")
    assert set(rows) == set(report["runs"])
    for name, run in report["runs"].items():
        value, target = rows[name][0].split(" ")
        assert value == f"{run['max_noise']:.1e}", name
        assert target == f"({run['noise_target']})", name
    worst = min(
        report["constants"]["MAX_NOISE"] / run["max_noise"]
        for run in report["runs"].values()
    )
    stated = f"at least {math.floor(worst * 10) / 10:.1f} times below"
    assert stated in " ".join(_decision_text().split())


def test_decision_drift_table_is_the_report():
    report = _committed_report()
    rows = _section_rows("Mean lift drift")
    assert set(rows) == set(report["runs"])
    for name, cells in rows.items():
        drift = report["runs"][name]["mean_cf_z_drift"]
        assert [_number(c) for c in cells] == [
            f"{drift[b]:.1e}" for b in ("6", "7", "8")
        ], name


def test_decision_field_table_is_the_records():
    report = _committed_report()
    rows = _section_rows("Near-wing velocity field")
    fine = {r["config"]: r for r in report["runs"].values() if r["grid"] == "fine"}
    assert set(rows) == set(fine)
    for config, cells in rows.items():
        beats = fine[config]["field_change"]["beats"]
        want = [f"{100 * np.median(beats[str(b)]['median']):.2f}" for b in range(1, 8)]
        assert [_number(c) for c in cells] == want, config


@pytest.fixture(scope="module")
def prepared_real():
    from mosquito_cfd.force_surrogate import settling_figure

    return settling_figure.prepare_figures(SETTLING)


@pytest.mark.parametrize(
    "stem, key",
    [
        ("settling_figure", "step"),
        ("settling_rule_figure", "rule"),
        ("settling_traces_coarse", "trace"),
        ("settling_traces_fine", "trace"),
    ],
)
def test_committed_figures_match_the_committed_data_and_code(prepared_real, stem, key):
    """The committed sidecars are what the current code gives on the committed inputs.

    A later edit to the renderers, ``settling.py`` or the report fails here until the figures
    are re-rendered with ``scripts/make_settling_figure.py``.
    """
    from mosquito_cfd.force_surrogate import settling_figure

    metrics = getattr(prepared_real, key)
    if key == "trace":
        metrics = settling_figure.trace_for_grid(metrics, stem.rsplit("_", 1)[1])
    want = json.dumps(metrics, indent=2, sort_keys=True, allow_nan=False) + "\n"
    assert (SETTLING / f"{stem}_metrics.json").read_bytes().decode("utf-8") == want
    meta = json.loads(
        (SETTLING / f"{stem}_run_metadata.json").read_text(encoding="utf-8")
    )
    assert meta["inputs_sha256"] == prepared_real.inputs.inputs_sha256
    for rel, sha in prepared_real.inputs.inputs_sha256.items():
        assert sha == hashlib.sha256((SETTLING / rel).read_bytes()).hexdigest(), rel
    for rel, sha in meta["renderer_sha256"].items():
        assert sha == hashlib.sha256((REPO / rel).read_bytes()).hexdigest(), rel
    png = (SETTLING / f"{stem}.png").read_bytes()
    assert meta["png_sha256"] == hashlib.sha256(png).hexdigest()
