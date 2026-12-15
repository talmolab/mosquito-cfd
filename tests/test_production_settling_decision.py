"""The study decision and the ``report``, ``figure`` and ``decision`` subcommands (task 6.2).

Spec requirement "The study decision is recorded", scenario "The decision matches the report";
and the subcommands of design D6. The report is the committed fixture report
(``tests/fixtures/production_settling/``), built with f* = 10 (S42).
"""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks import production_settling_report as rep

REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "tests" / "fixtures" / "production_settling"
SCRIPT = REPO / "scripts" / "production_settling.py"
K35, K45, K55 = "s35_f085_p30", "s45_f100_p30", "s55_f115_p30"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gen = _load("production_settling_fixture", FIXTURE / "make_fixture.py")


def _cli():
    return _load("production_settling_cli", SCRIPT)


@pytest.fixture(scope="module")
def report():
    return json.loads((FIXTURE / rep.REPORT_FILE).read_text(encoding="utf-8"))


def _filled(text):
    """``text`` with a statement under every heading (the prompts kept)."""
    for heading, _ in rep.DECISION_HEADINGS:
        line = f"## {heading}\n"
        assert text.count(line) == 1
        text = text.replace(line, f"{line}\nA statement about {heading}.\n")
    return text


# ------------------------------------------------------------------ the block


def test_the_block_holds_the_report_s_values(report):
    block = rep.decision_block(report)
    assert block.startswith(rep.DECISION_START + "\n")
    assert block.endswith(rep.DECISION_END + "\n")
    lines = block.splitlines()
    assert "outcome = box_inconclusive" in lines
    assert "N = none" in lines
    assert "settling action = regenerate" in lines
    for k in (K35, K45, K55):
        assert f"box verdict {k} = inconclusive" in lines
        assert f"last holds beat {k} = 0" in lines
    assert "N*_run P_s35 = 6" in lines
    assert "N*_run P_s45 = 5" in lines
    for run, n in report["outcome"]["n_star_run"].items():
        assert f"N*_run {run} = {'none' if n is None else n}" in lines


def test_the_block_follows_the_report(report):
    changed = json.loads(json.dumps(report))
    changed["outcome"]["outcome"] = ps.SETTLED
    changed["outcome"]["n"] = 7
    changed["outcome"]["verdicts"][K55] = ps.HOLDS
    changed["last_holds_beat"][K55] = 16
    lines = rep.decision_block(changed).splitlines()
    assert "outcome = settled" in lines
    assert "N = 7" in lines
    assert f"box verdict {K55} = holds" in lines
    assert f"last holds beat {K55} = 16" in lines


# ------------------------------------------------------------------ the template and the check


def test_the_template_holds_the_block_and_every_heading_with_its_prompt(report):
    text = rep.decision_template(report)
    assert rep.decision_region(text) == rep.decision_block(report)
    for heading, prompt in rep.DECISION_HEADINGS:
        assert f"\n## {heading}\n" in text
        assert f"<!-- {prompt} -->" in text
    assert "\r" not in text


def test_decision_check_passes_on_a_completed_record(report):
    """Scenario: The decision matches the report (the first run passes)."""
    assert rep.decision_problems(_filled(rep.decision_template(report)), report) == []


@pytest.mark.parametrize(
    ("line", "changed"),
    [
        ("outcome = box_inconclusive", "outcome = settled"),
        ("N*_run P_s45 = 5", "N*_run P_s45 = 4"),
        (f"last holds beat {K35} = 0", f"last holds beat {K35} = 3"),
    ],
)
def test_a_changed_value_of_the_block_fails_naming_it(report, line, changed):
    """Scenario: The decision matches the report (a value of the block changed)."""
    text = _filled(rep.decision_template(report))
    assert text.count(line + "\n") == 1
    problems = rep.decision_problems(text.replace(line + "\n", changed + "\n"), report)
    assert problems
    assert any(changed in p for p in problems), problems
    assert any(line in p for p in problems), problems


def test_a_removed_line_of_the_block_fails_naming_it(report):
    text = _filled(rep.decision_template(report))
    line = f"box verdict {K45} = inconclusive\n"
    problems = rep.decision_problems(text.replace(line, ""), report)
    assert any(line.strip() in p for p in problems), problems


@pytest.mark.parametrize("index", range(7))
def test_a_removed_heading_fails_naming_it(report, index):
    """Scenario: The decision matches the report (a required heading removed)."""
    heading, _ = rep.DECISION_HEADINGS[index]
    text = _filled(rep.decision_template(report))
    text = text.replace(f"## {heading}\n", "")
    problems = rep.decision_problems(text, report)
    assert len(problems) == 1
    assert heading in problems[0] and "missing" in problems[0]


def test_a_renamed_heading_is_missing(report):
    heading, _ = rep.DECISION_HEADINGS[5]
    text = _filled(rep.decision_template(report))
    text = text.replace(f"## {heading}\n", f"## {heading} (draft)\n")
    problems = rep.decision_problems(text, report)
    assert len(problems) == 1 and heading in problems[0]


def test_a_section_holding_only_its_prompt_fails_naming_its_heading(report):
    """Scenario: a copy whose section holds only the template's prompt fails naming it."""
    heading, _ = rep.DECISION_HEADINGS[2]
    text = _filled(rep.decision_template(report))
    text = text.replace(f"\nA statement about {heading}.\n", "")
    problems = rep.decision_problems(text, report)
    assert len(problems) == 1
    assert heading in problems[0] and "no statement" in problems[0]


def test_a_section_of_comments_and_whitespace_holds_no_statement(report):
    heading, _ = rep.DECISION_HEADINGS[-1]
    text = _filled(rep.decision_template(report))
    text = text.replace(
        f"\nA statement about {heading}.\n",
        "\n   \n<!-- a note\nover two lines -->\n\t\n<!-- another -->\n",
    )
    problems = rep.decision_problems(text, report)
    assert len(problems) == 1 and heading in problems[0]


def test_the_last_section_ends_at_the_end_of_the_file(report):
    """The last heading's section runs to the end; a statement before it does not count."""
    heading, _ = rep.DECISION_HEADINGS[-1]
    text = _filled(rep.decision_template(report))
    text = text.replace(f"\nA statement about {heading}.\n", "")
    problems = rep.decision_problems(text, report)
    assert len(problems) == 1 and heading in problems[0]


def test_the_template_alone_fails_naming_every_heading(report):
    problems = rep.decision_problems(rep.decision_template(report), report)
    assert len(problems) == len(rep.DECISION_HEADINGS)
    for (heading, _), problem in zip(rep.DECISION_HEADINGS, problems, strict=True):
        assert heading in problem


@pytest.mark.parametrize(
    "mangle",
    [
        lambda t: t.replace(rep.DECISION_START, ""),
        lambda t: t.replace(rep.DECISION_END, ""),
        lambda t: t + rep.DECISION_START + "\n",
    ],
)
def test_malformed_markers_are_a_problem(report, mangle):
    problems = rep.decision_problems(
        mangle(_filled(rep.decision_template(report))), report
    )
    assert problems and any("marker" in p for p in problems)


# ------------------------------------------------------------------ writing DECISION.md


def test_write_decision_writes_the_template_when_the_file_is_missing(tmp_path, report):
    path = tmp_path / rep.DECISION_FILE
    assert rep.write_decision(path, report) == "template"
    assert path.read_bytes() == rep.decision_template(report).encode("utf-8")
    assert len(rep.decision_problems(path.read_text(encoding="utf-8"), report)) == 7


def test_write_decision_rewrites_only_the_block(tmp_path, report):
    path = tmp_path / rep.DECISION_FILE
    path.write_text(
        _filled(rep.decision_template(report)), encoding="utf-8", newline="\n"
    )
    before = path.read_text(encoding="utf-8")
    assert rep.write_decision(path, report) == "unchanged"
    assert path.read_text(encoding="utf-8") == before
    changed = json.loads(json.dumps(report))
    changed["outcome"]["outcome"] = ps.SETTLED
    assert rep.write_decision(path, changed) == "changed"
    after = path.read_text(encoding="utf-8")
    assert rep.decision_region(after) == rep.decision_block(changed)
    start, end = before.index(rep.DECISION_START), before.index(rep.DECISION_END)
    tail = len(rep.DECISION_END) + 1
    assert after[:start] == before[:start]
    assert after.endswith(before[end + tail :])
    assert rep.decision_problems(after, changed) == []
    assert b"\r" not in path.read_bytes()


def test_write_decision_refuses_malformed_markers(tmp_path, report):
    path = tmp_path / rep.DECISION_FILE
    path.write_text("# a decision without markers\n", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="marker"):
        rep.write_decision(path, report)
    assert path.read_text(encoding="utf-8") == "# a decision without markers\n"


# ------------------------------------------------------------------ the subcommands


@pytest.fixture
def study(tmp_path, monkeypatch):
    """A study folder holding the fixture's records and table; f* = 10 and every ancestor."""
    study_dir = tmp_path / "study"
    shutil.copytree(FIXTURE / rep.RECORDS_DIR, study_dir / rep.RECORDS_DIR)
    shutil.copy2(FIXTURE / rep.COEFFICIENTS_FILE, study_dir / rep.COEFFICIENTS_FILE)
    monkeypatch.setattr(ps, "read_f_star", lambda text: float(gen.F_STAR))
    monkeypatch.setattr(
        rep, "git_is_ancestor", lambda root, *a, **kw: lambda a, b: True
    )
    return study_dir


def _main(*argv):
    return _cli().main([*argv, "--repo-root", str(REPO)])


def test_report_writes_the_report(study, capsys):
    assert _main("report", "--study-dir", str(study)) == 0
    written = json.loads((study / rep.REPORT_FILE).read_text(encoding="utf-8"))
    want = json.loads((FIXTURE / rep.REPORT_FILE).read_text(encoding="utf-8"))
    assert rep.report_differences(written, want) == []
    assert b"\r" not in (study / rep.REPORT_FILE).read_bytes()
    assert "box_inconclusive" in capsys.readouterr().out


def test_report_refuses_a_refused_table(study, capsys):
    table = pd.read_parquet(study / rep.COEFFICIENTS_FILE)
    table.loc[0, "run"] = "Q_s35"
    table.to_parquet(study / rep.COEFFICIENTS_FILE, index=False)
    assert _main("report", "--study-dir", str(study)) == 1
    assert "Q_s35" in capsys.readouterr().err
    assert not (study / rep.REPORT_FILE).exists()


def test_report_refuses_a_missing_table(study, capsys):
    (study / rep.COEFFICIENTS_FILE).unlink()
    assert _main("report", "--study-dir", str(study)) == 1
    assert rep.COEFFICIENTS_FILE in capsys.readouterr().err


def test_report_refuses_a_record_that_is_not_json(study, capsys):
    (study / rep.RECORDS_DIR / "R_s35.json").write_text("{", encoding="utf-8")
    assert _main("report", "--study-dir", str(study)) == 1
    assert "R_s35.json" in capsys.readouterr().err


@pytest.fixture
def raw_study(tmp_path, monkeypatch):
    """A study folder with R_s35's record only, and R_s35's real-f* raw directory."""
    monkeypatch.setattr(
        rep, "git_is_ancestor", lambda root, *a, **kw: lambda a, b: True
    )
    row = gen.row_of("R_s35")
    steps = gen.n_steps(ps.STUDY_BEATS, gen.real_f_star(row))
    directory = gen.run_dir(tmp_path / "raw", row, steps=steps)
    record = gen.anchored(gen.build(tmp_path, row.run, directory=directory))
    study_dir = tmp_path / "study"
    (study_dir / rep.RECORDS_DIR).mkdir(parents=True)
    rep.write_json(study_dir / rep.RECORDS_DIR / "R_s35.json", record)
    return study_dir, tmp_path / "raw"


def test_report_with_raw_csvs_writes_the_table(raw_study, capsys):
    study_dir, raw = raw_study
    assert _main("report", "--study-dir", str(study_dir), "--raw-dir", str(raw)) == 0
    table = pd.read_parquet(study_dir / rep.COEFFICIENTS_FILE)
    assert set(table["run"]) == {"R_s35"}
    assert list(table.columns) == list(rep.TABLE_COLUMNS)
    assert (study_dir / rep.REPORT_FILE).is_file()


def test_report_with_raw_csvs_checks_an_existing_table(raw_study, capsys):
    """Scenario: Raw data disagrees, through the subcommand."""
    study_dir, raw = raw_study
    assert _main("report", "--study-dir", str(study_dir), "--raw-dir", str(raw)) == 0
    (study_dir / rep.REPORT_FILE).unlink()
    table = pd.read_parquet(study_dir / rep.COEFFICIENTS_FILE)
    table.loc[5, "CF_y"] += 1e-9
    table.to_parquet(study_dir / rep.COEFFICIENTS_FILE, index=False)
    capsys.readouterr()
    assert _main("report", "--study-dir", str(study_dir), "--raw-dir", str(raw)) == 1
    err = capsys.readouterr().err
    assert "R_s35" in err and "row 5" in err
    assert not (study_dir / rep.REPORT_FILE).exists()


def test_figure_writes_the_figure_and_its_sidecars(tmp_path, capsys):
    pytest.importorskip("matplotlib")
    shutil.copy2(FIXTURE / rep.REPORT_FILE, tmp_path / rep.REPORT_FILE)
    assert _main("figure", "--study-dir", str(tmp_path)) == 0
    stem = Path(rep.FIGURE_FILE).stem
    for name in (rep.FIGURE_FILE, f"{stem}_metrics.json", f"{stem}_run_metadata.json"):
        assert (tmp_path / name).is_file(), name
    meta = json.loads(
        (tmp_path / f"{stem}_run_metadata.json").read_text(encoding="utf-8")
    )
    assert len(meta["git_commit"]) == 40


def test_figure_refuses_without_a_report(tmp_path, capsys):
    assert _main("figure", "--study-dir", str(tmp_path)) == 1
    assert rep.REPORT_FILE in capsys.readouterr().err


def test_decision_writes_the_template_which_check_refuses(tmp_path, capsys):
    """Scenario: ``decision`` on a missing DECISION.md writes the template; --check refuses it."""
    shutil.copy2(FIXTURE / rep.REPORT_FILE, tmp_path / rep.REPORT_FILE)
    assert _main("decision", "--study-dir", str(tmp_path)) == 0
    assert "template" in capsys.readouterr().out
    assert _main("decision", "--check", "--study-dir", str(tmp_path)) == 1
    err = capsys.readouterr().err
    for heading, _ in rep.DECISION_HEADINGS:
        assert heading in err


def test_decision_check_passes_then_fails_on_a_changed_value(tmp_path, report, capsys):
    shutil.copy2(FIXTURE / rep.REPORT_FILE, tmp_path / rep.REPORT_FILE)
    path = tmp_path / rep.DECISION_FILE
    path.write_text(
        _filled(rep.decision_template(report)), encoding="utf-8", newline="\n"
    )
    assert _main("decision", "--check", "--study-dir", str(tmp_path)) == 0
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace("N*_run P_s35 = 6\n", "N*_run P_s35 = 7\n"),
        encoding="utf-8",
        newline="\n",
    )
    capsys.readouterr()
    assert _main("decision", "--check", "--study-dir", str(tmp_path)) == 1
    assert "N*_run P_s35 = 7" in capsys.readouterr().err
    assert _main("decision", "--study-dir", str(tmp_path)) == 0
    assert _main("decision", "--check", "--study-dir", str(tmp_path)) == 0


def test_decision_refuses_without_a_report(tmp_path, capsys):
    assert _main("decision", "--study-dir", str(tmp_path)) == 1
    assert rep.REPORT_FILE in capsys.readouterr().err
    assert not (tmp_path / rep.DECISION_FILE).exists()


def test_decision_check_refuses_a_missing_decision(tmp_path, capsys):
    shutil.copy2(FIXTURE / rep.REPORT_FILE, tmp_path / rep.REPORT_FILE)
    assert _main("decision", "--check", "--study-dir", str(tmp_path)) == 1
    assert rep.DECISION_FILE in capsys.readouterr().err
    assert not (tmp_path / rep.DECISION_FILE).exists()
