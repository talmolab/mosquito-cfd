"""Tests for ``mosquito_cfd.weekly_report`` (OpenSpec change ``add-weekly-report-command``).

Each test maps to a scenario of the ``weekly-report-command`` spec delta; the scenario name is
in the test's docstring. Git behaviour is exercised on real temporary repositories built by
``_git_fakes.make_repo`` (isolated config, SHA-1, branch ``main``). No test calls ``gh``, the
network or the real vault.
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from _git_fakes import commit_all, git, make_repo, recording_run, write_file

from mosquito_cfd import weekly_report as wr

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "weekly_report"
MEETING = date(2026, 12, 7)
META = b"{}\n"


# ---------------------------------------------------------------------------
# Report Window
# ---------------------------------------------------------------------------

LAYOUTS = ["", "notes/weekly-reports/"]


def _reports_repo(tmp_path, monkeypatch, layout, files, *, commit=True):
    """A repo whose reports dir is the root ("") or a subdirectory, holding ``files``."""
    full = {f"{layout}{rel}": data for rel, data in files.items()}
    full.setdefault("README.txt", b"vault\n")
    repo = make_repo(tmp_path, monkeypatch, full, commit=commit)
    reports = repo / layout if layout else repo
    return repo, reports


@pytest.mark.parametrize("layout", LAYOUTS)
def test_previous_report_exists(tmp_path, monkeypatch, layout):
    """Scenario: Previous report exists (and: Reports dir below the repo root)."""
    _, reports = _reports_repo(
        tmp_path,
        monkeypatch,
        layout,
        {"2026-11-23/metadata.json": META, "2026-11-30/metadata.json": META},
    )
    assert wr.report_window(reports, MEETING) == wr.ReportWindow(
        date(2026, 11, 30), MEETING, "previous_report"
    )


def test_missed_week_is_not_lost(tmp_path, monkeypatch):
    """Scenario: Missed week is not lost."""
    _, reports = _reports_repo(
        tmp_path, monkeypatch, "", {"2026-11-23/metadata.json": META}
    )
    window = wr.report_window(reports, MEETING)
    assert window.start == date(2026, 11, 23)
    assert window.start_source == "previous_report"


@pytest.mark.parametrize("layout", LAYOUTS)
def test_rejected_draft_does_not_count(tmp_path, monkeypatch, layout):
    """Scenario: Rejected draft does not count (untracked metadata.json)."""
    repo, reports = _reports_repo(tmp_path, monkeypatch, layout, {})
    write_file(reports, "2026-11-30/metadata.json", META)
    assert wr.report_window(reports, MEETING).start_source == "fallback_7d"


@pytest.mark.parametrize("layout", LAYOUTS)
def test_staged_but_uncommitted_report_does_not_count(tmp_path, monkeypatch, layout):
    """Scenario: Staged but uncommitted report does not count."""
    repo, reports = _reports_repo(tmp_path, monkeypatch, layout, {})
    write_file(reports, "2026-11-30/metadata.json", META)
    git(repo, "add", "-A")
    assert wr.report_window(reports, MEETING).start_source == "fallback_7d"


@pytest.mark.parametrize("layout", LAYOUTS)
def test_reverted_report_does_not_count(tmp_path, monkeypatch, layout):
    """Scenario: Reverted report does not count."""
    repo, reports = _reports_repo(tmp_path, monkeypatch, layout, {})
    write_file(reports, "2026-11-30/metadata.json", META)
    commit_all(repo, "report")
    git(repo, "revert", "--no-edit", "HEAD")
    assert wr.report_window(reports, MEETING).start_source == "fallback_7d"


def test_unborn_head(tmp_path, monkeypatch):
    """Scenario: Unborn HEAD."""
    _, reports = _reports_repo(
        tmp_path, monkeypatch, "", {"2026-11-30/metadata.json": META}, commit=False
    )
    assert wr.repo_head_state(reports) == "unborn"
    assert wr.report_window(reports, MEETING).start_source == "fallback_7d"


def test_git_runs_untranslated(tmp_path, monkeypatch):
    """Scenario: Git runs untranslated (report_window half; init is in the CLI tests)."""
    _, reports = _reports_repo(
        tmp_path, monkeypatch, "", {"2026-11-30/metadata.json": META}
    )
    fake, calls = recording_run(subprocess.run)
    monkeypatch.setattr(wr.subprocess, "run", fake)
    wr.report_window(reports, MEETING)
    assert calls, "report_window ran no git command"
    for call in calls:
        assert call["argv"][0] == "git", call
        assert call["env"] is not None, call
        assert call["env"]["LC_ALL"] == "C", call
        assert call["env"]["LANGUAGE"] == "C", call


def test_not_a_git_repo(tmp_path, monkeypatch):
    """Scenario: Not a git repo."""
    make_repo(tmp_path, monkeypatch)  # isolates the git environment only
    plain = tmp_path / "plain"
    write_file(plain, "2026-11-30/metadata.json", META)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    assert wr.repo_head_state(plain) == "no_repo"
    assert wr.report_window(plain, MEETING).start_source == "fallback_7d"


def test_missing_reports_dir_is_no_repo(tmp_path, monkeypatch):
    """A reports dir that does not exist yet has no previous reports."""
    make_repo(tmp_path, monkeypatch)
    missing = tmp_path / "nowhere"
    assert wr.repo_head_state(missing) == "no_repo"
    assert wr.report_window(missing, MEETING).start_source == "fallback_7d"


def test_broken_branch_ref_raises(tmp_path, monkeypatch):
    """Scenario: Broken branch ref raises."""
    repo, reports = _reports_repo(
        tmp_path, monkeypatch, "", {"2026-11-30/metadata.json": META}
    )
    (repo / ".git" / "refs" / "heads" / "main").write_bytes(b"")
    with pytest.raises(RuntimeError, match=re.escape(str(reports))):
        wr.report_window(reports, MEETING)


def test_listing_failure_raises(tmp_path, monkeypatch):
    """Scenario: Listing failure raises (HEAD tree object deleted)."""
    repo, reports = _reports_repo(
        tmp_path, monkeypatch, "", {"2026-11-30/metadata.json": META}
    )
    tree = git(repo, "rev-parse", "HEAD^{tree}").decode().strip()
    obj = repo / ".git" / "objects" / tree[:2] / tree[2:]
    os.chmod(obj, stat.S_IWRITE)  # git object files are read-only on Windows
    obj.unlink()
    assert wr.repo_head_state(reports) == "head"
    with pytest.raises(RuntimeError, match=re.escape(str(reports))):
        wr.report_window(reports, MEETING)


def test_other_git_failure_raises(tmp_path, monkeypatch):
    """Scenario: Other git failure raises (no git binary on PATH)."""
    _, reports = _reports_repo(tmp_path, monkeypatch, "", {})
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    with pytest.raises(RuntimeError, match=re.escape(str(reports))):
        wr.report_window(reports, MEETING)


@pytest.mark.parametrize(
    ("code", "stderr"),
    [
        (128, b"fatal: detected dubious ownership in repository"),
        (129, b"usage: git rev-parse"),
        (1, b"error: something unexpected"),
    ],
)
def test_unexpected_rev_parse_outcome_raises(tmp_path, monkeypatch, code, stderr):
    """Only exit 128 with 'not a git repository' means no repo; anything else raises."""
    reports = tmp_path / "reports"
    reports.mkdir()

    def fake(argv, *args, **kwargs):
        return subprocess.CompletedProcess(argv, code, b"", stderr)

    monkeypatch.setattr(wr.subprocess, "run", fake)
    with pytest.raises(RuntimeError, match=re.escape(str(reports))):
        wr.report_window(reports, MEETING)


def test_invalid_folders_are_ignored(tmp_path, monkeypatch):
    """Scenario: Invalid folders are ignored."""
    names = [
        "2026-12-07",
        "2026-12-14",
        "2026-13-01",
        "2026-02-30",
        "2026-1-5",
        "2026-11-30.bak",
        "notes",
        "archive/2026-11-30",
        "2026-11-30/old",
    ]
    files = {f"{name}/metadata.json": META for name in names}
    files["2026-11-23"] = b"a file, not a folder\n"
    _, reports = _reports_repo(tmp_path, monkeypatch, "", files)
    assert wr.report_window(reports, MEETING).start_source == "fallback_7d"


def test_full_width_digits_are_ignored(tmp_path, monkeypatch):
    """Candidate names use ASCII digits only."""
    _, reports = _reports_repo(
        tmp_path,
        monkeypatch,
        "",
        {"２０２６-１１-３０/metadata.json": META},
    )
    assert wr.report_window(reports, MEETING).start_source == "fallback_7d"


def test_previous_report_exactly_seven_days_back(tmp_path, monkeypatch):
    """Scenario: Previous report exactly seven days back."""
    _, reports = _reports_repo(
        tmp_path, monkeypatch, "", {"2026-11-30/metadata.json": META}
    )
    assert wr.report_window(reports, MEETING).start_source == "previous_report"


def test_fallback_window_is_seven_days(tmp_path, monkeypatch):
    """With no previous report the window starts 7 days earlier."""
    _, reports = _reports_repo(tmp_path, monkeypatch, "", {})
    assert wr.report_window(reports, MEETING) == wr.ReportWindow(
        MEETING - timedelta(days=7), MEETING, "fallback_7d"
    )


def test_datetime_rejected(tmp_path):
    """Scenario: Datetime rejected."""
    with pytest.raises(TypeError, match=re.escape("datetime.date")):
        wr.report_window(tmp_path, datetime(2026, 12, 7))


def test_reports_path_is_a_file(tmp_path):
    """Scenario: Reports path is a file."""
    path = tmp_path / "reports"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape(str(path))):
        wr.report_window(path, MEETING)


# ---------------------------------------------------------------------------
# Window Membership
# ---------------------------------------------------------------------------

WINDOW = wr.ReportWindow(date(2026, 11, 30), MEETING, "previous_report")


def _pacific(*args):
    from zoneinfo import ZoneInfo

    return datetime(*args, tzinfo=ZoneInfo("America/Los_Angeles"))


def test_late_evening_pacific_merge_belongs_to_its_pacific_day():
    """Scenario: Late-evening Pacific merge belongs to its Pacific day."""
    utc = datetime(2026, 11, 30, 7, 0, tzinfo=UTC)
    assert wr.in_window(utc, WINDOW) is False


def test_start_boundary_is_inclusive():
    """Scenario: Start boundary is inclusive."""
    assert wr.in_window(_pacific(2026, 11, 30, 0, 0), WINDOW) is True


def test_end_boundary_is_exclusive():
    """Scenario: End boundary is exclusive."""
    assert wr.in_window(_pacific(2026, 12, 7, 0, 0), WINDOW) is False
    assert wr.in_window(_pacific(2026, 12, 6, 23, 59, 59), WINDOW) is True


def test_naive_timestamp_rejected():
    """Scenario: Naive timestamp rejected."""
    with pytest.raises(ValueError, match="tzinfo"):
        wr.in_window(datetime(2026, 12, 1, 12, 0), WINDOW)


def test_tzdata_alone_provides_the_pacific_zone():
    """The declared tzdata package is enough, without any system zoneinfo (task 2.2)."""
    code = (
        "import zoneinfo\n"
        "zoneinfo.reset_tzpath(to=[])\n"
        "print(zoneinfo.ZoneInfo('America/Los_Angeles'))\n"
    )
    import sys

    proc = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "America/Los_Angeles"


# ---------------------------------------------------------------------------
# PR Classification
# ---------------------------------------------------------------------------


def test_archive_pr_that_also_touches_tests_is_excluded():
    """Scenario: Archive PR that also touches tests is excluded."""
    assert wr.classify_pr(
        "chore(openspec): archive add-anopheles-flight-numbers",
        ["openspec/changes/archive/x/proposal.md", "tests/test_flight_scale.py"],
    ) == ("exclude", "archive")


def test_archive_title_with_leading_whitespace():
    """Scenario: Archive title with leading whitespace."""
    assert wr.classify_pr(
        "  chore(openspec): archive x", ["openspec/specs/x/spec.md"]
    ) == ("exclude", "archive")


def test_docs_only_pr_excluded():
    """Scenario: Docs-only PR excluded."""
    assert wr.classify_pr(
        "docs(future-work): add section 6", ["docs/future-work.md"]
    ) == ("exclude", "docs-only")


@pytest.mark.parametrize(
    "title",
    [
        "Propose correcting the mosquito-anchor claims",
        "Propose: a missing git.dirty is clean only for a commit baked into the image",
        "docs(openspec): propose decide-boundary-model",
        "  Propose x",
    ],
)
def test_proposal_pr_excluded(title):
    """Scenario: Proposal PR excluded (``Propose `` and ``Propose:`` both count)."""
    assert wr.classify_pr(
        title, ["openspec/changes/x/proposal.md", "openspec/changes/x/tasks.md"]
    ) == ("exclude", "proposal")


@pytest.mark.parametrize("title", ["Proposed fix", "Proposes x", "propose x"])
def test_propose_prefix_needs_space_or_colon(title):
    """A title that merely begins with the letters ``Propose`` is docs-only, not a proposal."""
    assert wr.classify_pr(title, ["openspec/changes/x/proposal.md"]) == (
        "exclude",
        "docs-only",
    )


def test_docs_titled_pr_with_code_is_kept():
    """Scenario: Docs-titled PR with code is kept."""
    assert wr.classify_pr(
        "docs: explain the figure", ["docs/a.md", "scripts/make_figure.py"]
    ) == ("include", None)


def test_figure_under_docs_is_real_work():
    """Scenario: Figure under docs is real work."""
    assert wr.classify_pr("docs: figure", ["docs/figures/a.png", "docs/a.md"]) == (
        "include",
        None,
    )


@pytest.mark.parametrize("path", ["docs-old/x.py", "openspecs/x.yaml", "README.MD"])
def test_directory_prefix_and_case(path):
    """Scenario: Directory prefix and case."""
    assert wr.classify_pr("docs: x", [path]) == ("include", None)


@pytest.mark.parametrize(
    "path", ["openspec\\changes\\x\\tasks.yaml", "./openspec/changes/x/tasks.yaml"]
)
def test_windows_separators_normalized(path):
    """Scenario: Windows separators normalized (and a leading ``./``)."""
    assert wr.classify_pr("update", [path]) == ("exclude", "docs-only")


def test_empty_file_list_rejected():
    """Scenario: Empty file list rejected."""
    with pytest.raises(ValueError, match=re.escape("Fix the thing (#1)")):
        wr.classify_pr("Fix the thing (#1)", [])


def test_truncated_file_list_rejected():
    """Scenario: Truncated file list rejected."""
    files = [f"src/m{i}.py" for i in range(100)]
    with pytest.raises(ValueError, match=re.escape("Big PR")):
        wr.classify_pr("Big PR", files)


def test_ninety_nine_files_accepted():
    """Scenario: Ninety-nine files accepted."""
    files = [f"src/m{i}.py" for i in range(99)]
    assert wr.classify_pr("Big PR", files) == ("include", None)


def _fixture_rows():
    return json.loads((FIXTURES / "merged_prs.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("row", _fixture_rows(), ids=lambda r: f"#{r['number']}")
def test_real_prs_regression_table(row):
    """Scenario: Real PRs regression table (hand-written verdicts, no gh call)."""
    verdict = wr.classify_pr(row["title"], [f["path"] for f in row["files"]])
    assert list(verdict) == row["expected"]


def test_regression_table_covers_the_spec_rows():
    """The fixture holds exactly the PRs the spec scenario lists, with those verdicts."""
    expected = {
        "proposal": {251, 241, 239, 230},
        "docs-only": {243, 240},
        "archive": {250, 249, 238, 236, 229},
        None: {242, 246, 231, 232},
    }
    got: dict[str | None, set[int]] = {}
    for row in _fixture_rows():
        got.setdefault(row["expected"][1], set()).add(row["number"])
    assert got == expected
