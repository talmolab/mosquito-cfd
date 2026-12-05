"""Deterministic helpers for the ``/weekly-report`` command (OpenSpec ``add-weekly-report-command``).

The command (``.claude/commands/weekly-report.md``) does the judgment: what to say and why. This
module does the parts that must not drift between weeks, each tested against the
``weekly-report-command`` spec:

- :func:`report_window` / :func:`in_window`: which week a report covers;
- :func:`classify_pr`: which merged PRs are linked;
- :func:`lint_report`: the mechanical report rules;
- :func:`lint_figure` / :func:`save_report_figure`: the figure standard;
- :func:`reused_figure_is_current`: the reused-figure policy;
- :func:`render_html`: the paste-ready page;
- :func:`build_metadata`: provenance.

Importing this module is cheap: matplotlib, ``markdown`` and the Pacific time zone are loaded
only inside the functions that need them. Every git call runs with ``LC_ALL=C`` and
``LANGUAGE=C`` so the stderr text it is classified by is never translated.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple

PACIFIC = "America/Los_Angeles"
FALLBACK_DAYS = 7

_REPORT_NAME = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})/metadata\.json")
_PROPOSAL_TITLE = re.compile(r"Propose[ :]|docs\(openspec\): propose")
_ARCHIVE_TITLE = "chore(openspec): archive"
_GH_FILE_LIMIT = 100


class ReportWindow(NamedTuple):
    """The dates a report covers: ``[start, end)`` in Pacific days."""

    start: date
    end: date
    start_source: str


# ---------------------------------------------------------------------------
# git
# ---------------------------------------------------------------------------


def _git_env() -> dict[str, str]:
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    env["LANGUAGE"] = "C"
    return env


def _run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    """Run ``git -C cwd args`` with an untranslated environment; never raises for exit codes.

    Raises:
        RuntimeError: git could not be started at all (for example, not on ``PATH``).
    """
    try:
        return subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            check=False,
            env=_git_env(),
        )
    except OSError as exc:
        raise RuntimeError(f"git could not run for {cwd}: {exc}") from exc


def _stderr(proc: subprocess.CompletedProcess[bytes]) -> str:
    return proc.stderr.decode("utf-8", "replace").strip()


def repo_head_state(reports_dir: Path | str) -> str:
    """Classify the git repository holding ``reports_dir`` as ``head``, ``unborn`` or ``no_repo``.

    Args:
        reports_dir: The reports folder (may sit anywhere below the repository root).

    Returns:
        ``"head"`` when HEAD names a commit, ``"unborn"`` for a repository with no commits, and
        ``"no_repo"`` when ``reports_dir`` does not exist or is not inside a repository.

    Raises:
        ValueError: ``reports_dir`` is an existing regular file.
        RuntimeError: any other git outcome, including a broken branch ref or git missing.
    """
    path = Path(reports_dir)
    if path.is_file():
        raise ValueError(f"reports dir is a file, not a folder: {path}")
    if not path.exists():
        return "no_repo"
    proc = _run_git(path, "rev-parse", "--verify", "-q", "HEAD")
    err = _stderr(proc)
    if proc.returncode == 0:
        return "head"
    if proc.returncode == 1 and not err:
        refs = _run_git(path, "for-each-ref")
        refs_err = _stderr(refs)
        if refs.returncode == 0 and not refs_err:
            return "unborn"
        raise RuntimeError(
            f"git HEAD of {path} cannot be resolved and a ref is broken: "
            f"{refs_err or refs.returncode}"
        )
    if proc.returncode == 128 and "not a git repository" in err:
        return "no_repo"
    raise RuntimeError(
        f"git rev-parse failed for {path} (exit {proc.returncode}): {err}"
    )


def _committed_report_dates(reports_dir: Path) -> list[date]:
    proc = _run_git(
        reports_dir, "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", "."
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git ls-tree failed for {reports_dir} (exit {proc.returncode}): "
            f"{_stderr(proc)}"
        )
    dates = []
    for raw in proc.stdout.split(b"\0"):
        match = _REPORT_NAME.fullmatch(raw.decode("utf-8", "surrogateescape"))
        if match is None:
            continue
        try:
            dates.append(date.fromisoformat(match.group(1)))
        except ValueError:
            continue  # 2026-13-01, 2026-02-30: not a calendar date
    return dates


def report_window(reports_dir: Path | str, report_date: date) -> ReportWindow:
    """The window a report for ``report_date`` covers.

    It starts at the newest committed earlier report (a ``YYYY-MM-DD/metadata.json`` in HEAD)
    or, when there is none, 7 days before ``report_date``; it ends at ``report_date``.

    Args:
        reports_dir: The reports folder, inside a git repository or not.
        report_date: The meeting day.

    Returns:
        The :class:`ReportWindow`.

    Raises:
        TypeError: ``report_date`` is a ``datetime`` or not a ``datetime.date``.
        ValueError: ``reports_dir`` is a regular file.
        RuntimeError: git failed in a way that could hide a previous report.
    """
    if isinstance(report_date, datetime) or not isinstance(report_date, date):
        raise TypeError(
            f"report_date must be a datetime.date, got {type(report_date).__name__}"
        )
    path = Path(reports_dir)
    previous: list[date] = []
    if repo_head_state(path) == "head":
        previous = [d for d in _committed_report_dates(path) if d < report_date]
    if previous:
        return ReportWindow(max(previous), report_date, "previous_report")
    return ReportWindow(
        report_date - timedelta(days=FALLBACK_DAYS), report_date, "fallback_7d"
    )


def in_window(timestamp: datetime, window: ReportWindow) -> bool:
    """Whether ``timestamp`` falls in ``[window.start 00:00, window.end 00:00)`` Pacific.

    Raises:
        ValueError: ``timestamp`` is naive (no ``tzinfo``).
    """
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError(f"timestamp {timestamp!r} is naive: it needs a tzinfo")
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(PACIFIC)
    start = datetime.combine(window.start, time(0), tzinfo=tz)
    end = datetime.combine(window.end, time(0), tzinfo=tz)
    return start <= timestamp.astimezone(tz) < end


# ---------------------------------------------------------------------------
# PR classification
# ---------------------------------------------------------------------------


def _normalize_path(path: str) -> str:
    path = path.replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def _is_documentation(path: str) -> bool:
    path = _normalize_path(path)
    return path.startswith("openspec/") or path.endswith(".md")


def classify_pr(
    title: str, files: Sequence[str] | Iterable[str]
) -> tuple[str, str | None]:
    """Whether a merged PR is linked in the report.

    Args:
        title: The PR title.
        files: The changed file paths (as gh reports them).

    Returns:
        ``("include", None)``, or ``("exclude", reason)`` with reason ``archive``,
        ``proposal`` or ``docs-only``.

    Raises:
        ValueError: the file list is empty (not fetched) or has 100+ entries (gh truncates).
    """
    paths = list(files)
    if not paths:
        raise ValueError(
            f"PR {title!r} has an empty file list: the files were not fetched"
        )
    if len(paths) >= _GH_FILE_LIMIT:
        raise ValueError(
            f"PR {title!r} lists {len(paths)} files, at gh's limit of {_GH_FILE_LIMIT}: "
            "list them with gh api --paginate and classify it by hand"
        )
    stripped = title.lstrip()
    if stripped.startswith(_ARCHIVE_TITLE):
        return ("exclude", "archive")
    if all(_is_documentation(p) for p in paths):
        if _PROPOSAL_TITLE.match(stripped):
            return ("exclude", "proposal")
        return ("exclude", "docs-only")
    return ("include", None)
