"""Task 8.1: the committed results of the production settling study (#204, #192).

The committed report regenerates from the committed coefficient table and records, every
committed record is accepted (its pins equal the code or lie on a ``deviations.json`` chain), and
``decision --check`` passes on the committed ``DECISION.md``. The "history" refusal takes its
ancestry check from a stub built from the records' own ``start_commit``s: CI clones shallow.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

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


def test_the_figure_and_its_sidecars_are_committed():
    stem = (STUDY / rep.FIGURE_FILE).with_suffix("")
    for path in (
        STUDY / rep.FIGURE_FILE,
        stem.with_name(stem.name + "_metrics.json"),
        stem.with_name(stem.name + "_run_metadata.json"),
    ):
        assert path.is_file(), path
