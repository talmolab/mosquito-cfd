"""Task 8.1: the committed results of the production settling study (#204, #192).

The committed report regenerates from the committed coefficient table and records, every
committed record is accepted (its pins equal the code or lie on a ``deviations.json`` chain), and
``decision --check`` passes on the committed ``DECISION.md``. As task 8.1 asks, the "history"
refusal takes its ancestry check from a stub built from the records' own ``start_commit``s, so
the tests need no git history. The stub orders commits as the refusal's own base is chosen (by
launch time), so it does not test the history refusal; a separate test checks the records'
start commits against the real history where it is available.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks import production_settling_report as rep

REPO = Path(__file__).resolve().parents[1]
STUDY = REPO / ps.STUDY_DIR
RECORDS = STUDY / rep.RECORDS_DIR

# The report checks every record against the current code (pins, deviation chains), so after the
# archive, when that code may change, the regeneration is no longer checked.
active_only = pytest.mark.skipif(
    not ps.change_active(REPO),
    reason="openspec/changes/add-production-box-settling/ is archived: the records are no "
    "longer checked against the current code",
)


def _records() -> dict[str, dict]:
    """The committed records by file stem (``launch*.json`` is not a record)."""
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(RECORDS.glob("*.json"))
        if not p.name.startswith("launch")
    }


def _ancestry_from(records: dict[str, dict]) -> Callable[[str, str], bool]:
    """``is_ancestor(a, b)`` over the records' start commits, ordered by launch time.

    Not symmetric for two different commits; a commit no record names is refused, so a call
    with swapped or foreign arguments fails instead of passing.
    """
    order: list[str] = []
    for rec in sorted(records.values(), key=lambda r: r["launched_at"]):
        if rec["start_commit"] not in order:
            order.append(rec["start_commit"])

    def is_ancestor(a: str, b: str) -> bool:
        assert a in order and b in order, (a, b)
        return order.index(a) <= order.index(b)

    return is_ancestor


def test_every_run_has_one_committed_record():
    records = _records()
    assert set(records) == {row.run for row in ps.RUN_TABLE}
    assert all(rec["run"] == name for name, rec in records.items())


@active_only
def test_the_committed_records_are_accepted():
    """Pins equal the code or lie on a chain, the workflow chain holds, history holds."""
    records = _records()
    assert set(records) == {row.run for row in ps.RUN_TABLE}  # never vacuous
    problems = rep.record_problems(
        records, table=ps.RUN_TABLE, repo_root=REPO, is_ancestor=_ancestry_from(records)
    )
    assert problems == {}


@active_only
def test_the_committed_report_regenerates():
    records = _records()
    table = pd.read_parquet(STUDY / rep.COEFFICIENTS_FILE)
    assert rep.table_problems(table, ps.RUN_TABLE, records) == []
    built = rep.build_report(
        table, records, repo_root=REPO, is_ancestor=_ancestry_from(records)
    )
    committed = json.loads((STUDY / rep.REPORT_FILE).read_text(encoding="utf-8"))
    assert rep.report_differences(built, committed) == []
    assert committed["refused_records"] == {}


def test_the_committed_decision_matches_the_report():
    report = json.loads((STUDY / rep.REPORT_FILE).read_text(encoding="utf-8"))
    text = (STUDY / rep.DECISION_FILE).read_text(encoding="utf-8")
    assert rep.decision_problems(text, report) == []


def _shallow() -> bool:
    out = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    return out.returncode != 0 or out.stdout.strip() != "false"


@pytest.mark.skipif(_shallow(), reason="needs the full git history (a shallow clone)")
def test_every_start_commit_is_in_the_real_history():
    """The records' start commits are in the real history (ancestors of HEAD); the ancestry
    order between records is checked with the stub in the acceptance test."""
    is_ancestor = rep.git_is_ancestor(REPO)
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    starts = {rec["start_commit"] for rec in _records().values()}
    assert starts
    assert all(is_ancestor(c, head) for c in starts)


def test_the_figure_and_its_sidecars_match_the_committed_report():
    report = json.loads((STUDY / rep.REPORT_FILE).read_text(encoding="utf-8"))
    png = STUDY / rep.FIGURE_FILE
    metrics = json.loads(
        png.with_name(png.stem + "_metrics.json").read_text(encoding="utf-8")
    )
    meta = json.loads(
        png.with_name(png.stem + "_run_metadata.json").read_text(encoding="utf-8")
    )
    assert metrics["outcome"] == report["outcome"]["outcome"]
    assert metrics["lines"] == json.loads(json.dumps(rep.figure_lines(report)))
    canonical = bpr.canonical_json(report).encode("utf-8")
    assert meta["report_sha256"] == hashlib.sha256(canonical).hexdigest()
    assert meta["png_sha256"] == hashlib.sha256(png.read_bytes()).hexdigest()
    assert meta["renderer_sha256"]
    for rel, sha in meta["renderer_sha256"].items():
        assert sha == hashlib.sha256((REPO / rel).read_bytes()).hexdigest(), rel
