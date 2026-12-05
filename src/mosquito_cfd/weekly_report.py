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

REPORT_DPI = 200
MAX_FIGURE_WIDTH_IN = 6.5
MIN_FONT_PT = 9.0
MAX_CAPTION_CHARS = 200

REPORT_UNITS = frozenset(
    {
        "–",
        "wingbeats",
        "chords",
        "deg",
        "deg/s",
        "rad",
        "rad/s",
        "%",
        "s",
        "ms",
        "Hz",
        "1/s",
        "m/s",
        "mm/s",
        "mm",
        "mm²",
        "mm⁴",
        "m²/s",
        "mg",
        "N",
        "mN",
        "μN",
        "N·m",
        "Pa",
        "°C",
        "GPU-h",
        "h",
        "cells",
        "steps",
    }
)
_UNIT_HINTS = {
    "-": "use (–)",
    "−": "use (–)",
    "—": "use (–)",
    "\u00b5N": "use μN (U+03BC)",
    "N⋅m": "use N·m",
}

# Merge commits of the PRs that fixed the force/moment conventions: #126 (fixes #108, moment
# reference), #147 (#109, force sign), #168 (#141, van Veen model), #209 (#181, frames and
# ω_peak in F_ref). Earlier fixes are ancestors of these.
CONVENTION_FIXES = (
    "de081f3db296c30264fece2bbade3d54cf21bfa2",
    "e1ee11de57dddaf7b0473605978a607225d76c98",
    "5fd6b2c696dbba16dcf26a38d50985dfb5303e65",
    "7a507b742dbcebf64a451f333445bbcc7b3ac53d",
)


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


# ---------------------------------------------------------------------------
# Figure lint
# ---------------------------------------------------------------------------

_UNIT_AT_END = re.compile(r"^(.*)\(([^()]*)\)$", re.DOTALL)
_TIME_WORD = re.compile(r"(?i)\btime\b")
_TIME_SCALED = ("t/T", "t·f*", "t⋅f*", "tU/c")
_TIME_QUANTITY = re.compile(
    r"(?i)\btime[- ](?:averaged|average|mean|resolved|step(?:s|ping)?|fraction)\b"
)
_COMPUTE_COST = re.compile(
    r"(?i)wall[- ]?(?:clock|time)|\bruntime\b|\bcost\b|per[- ]step"
)
_COMPUTE_UNITS = ("h", "GPU-h")

_FORCE_SYMBOL = re.compile(
    r"\bC_?[FMLD]_?[xyz]?\b|\bC[FM]_|\bCd\b|\b[FM]_?(?:[xyz]|normal|chord)\b"
)
_FORCE_WORD = re.compile(
    r"\b(?:lift|drag|thrust|forces?|torque)\b|\bmoments?\b(?! of (?:area|inertia)|[- ]arm)",
    re.IGNORECASE,
)
_MOMENT_SYMBOL = re.compile(r"\bC_?M(?:_?[xyz])?\b|\bCM_|\bCF_m[xyz]\b|\bM_?[xyz]\b")
_MOMENT_WORD = re.compile(
    r"\b(?:moments?(?! of (?:area|inertia)|[- ]arm)|torque)\b", re.IGNORECASE
)
_FORCE_UNITS = ("N", "mN", "μN", "N·m")
_FRAME_PHRASES = (
    "lab-frame",
    "lab frame",
    "wing-frame",
    "wing frame",
    "body-frame",
    "body frame",
)
_OLD_F_REF = "624.79"


def _split_unit(label: str) -> tuple[str, str | None]:
    """``(quantity, unit)`` for a label ending in ``(unit)``; ``unit`` is None otherwise."""
    match = _UNIT_AT_END.match(label.rstrip())
    if match is None:
        return label.strip(), None
    return match.group(1).strip(), match.group(2)


def _label_forms(label: str) -> tuple[str, str]:
    """The glued and spaced normalizations of a label (spec: Figure Lint, Frames)."""
    base = label.replace("$", "")
    base = re.sub(r"\\[ ,;:!]", " ", base)
    base = base.replace("\u00b5", "\u03bc")
    glued = re.sub(r"\\[A-Za-z]+ ?", "", base).replace("{", "").replace("}", "")
    spaced = re.sub(r"\\[A-Za-z]+", " ", base).replace("{", " ").replace("}", " ")
    return glued, spaced


def _force_kind(label: str) -> tuple[bool, bool, bool]:
    """``(is_force, is_moment, has_frame_phrase)`` for one label or legend entry."""
    forms = _label_forms(label)
    _, unit = _split_unit(label.replace("\u00b5", "\u03bc"))
    is_force = unit in _FORCE_UNITS or any(
        _FORCE_SYMBOL.search(f) or _FORCE_WORD.search(f) for f in forms
    )
    is_moment = unit == "N·m" or any(
        _MOMENT_SYMBOL.search(f) or _MOMENT_WORD.search(f) for f in forms
    )
    framed = any(
        re.search(rf"(?<![\w-]){re.escape(p)}(?![\w-])", f, re.IGNORECASE)
        for p in _FRAME_PHRASES
        for f in forms
    )
    return is_force, is_moment, framed


def _unit_problems(where: str, label: str) -> list[str]:
    quantity, unit = _split_unit(label)
    if unit is None:
        return [f"{where}: label {label!r} does not end with a (unit)"]
    if unit in REPORT_UNITS:
        return []
    hint = _UNIT_HINTS.get(unit.strip())
    suffix = f": {hint}" if hint else "; allowed units are REPORT_UNITS"
    return [f"{where}: label {label!r} has unit ({unit}), not in REPORT_UNITS{suffix}"]


def _time_problems(where: str, label: str, caption: str) -> list[str]:
    quantity, unit = _split_unit(label)
    if unit is None:
        return []
    is_time = quantity == "t" or bool(_TIME_WORD.search(quantity))
    if not is_time:
        return []
    if any(token in quantity for token in _TIME_SCALED) or _TIME_QUANTITY.search(
        quantity
    ):
        return []
    if _COMPUTE_COST.search(quantity) or unit in _COMPUTE_UNITS:
        return []
    if unit == "–":
        return [
            f"{where}: label {label!r} is unscaled time: use (wingbeats) for t·f*, t/T, or τ"
        ]
    if unit in ("s", "ms") and "flight-scale" not in caption:
        return [
            f"{where}: label {label!r} is time in ({unit}): the caption must name the "
            "flight-scale mapping"
        ]
    return []


def _force_problems(
    where: str, label: str, caption: str, *, with_unit: bool
) -> list[str]:
    is_force, is_moment, framed = _force_kind(label)
    if not is_force:
        return []
    problems = []
    if not framed:
        problems.append(
            f"{where}: {label!r} is a force or moment without a frame phrase "
            "(lab-frame, wing-frame or body-frame; 'on wing' names a sign, not a frame)"
        )
    if with_unit and _split_unit(label)[1] == "–":
        ref = "M_ref" if is_moment else "F_ref"
        if "normalized by" not in caption or ref not in caption:
            problems.append(
                f"{where}: {label!r} is a coefficient: the caption must say "
                f"'normalized by {ref}'"
            )
    if is_moment and "about the hinge" not in caption:
        problems.append(
            f"{where}: {label!r} is a moment: the caption must say 'about the hinge'"
        )
    return problems


def _axes_name(index: int, ax) -> str:
    title = ax.get_title().strip()
    return f"axes {index} ({title!r})" if title else f"axes {index}"


def _shares_label(ax, axis_name: str, all_axes) -> bool:
    """Whether another axes sharing this axis carries a non-blank label for it."""
    group = ax.get_shared_x_axes() if axis_name == "x" else ax.get_shared_y_axes()
    getter = "get_xlabel" if axis_name == "x" else "get_ylabel"
    for other in group.get_siblings(ax):
        if other is not ax and other in all_axes and getattr(other, getter)().strip():
            return True
    return False


def _is_twin(ax, earlier) -> bool:
    bounds = ax.get_position().bounds
    for other in earlier:
        if getattr(other, "_colorbar", None) is not None:
            continue
        shares = other in ax.get_shared_x_axes().get_siblings(ax) or other in (
            ax.get_shared_y_axes().get_siblings(ax)
        )
        if shares and other.get_position().bounds == bounds:
            return True
    return False


def lint_figure(fig, caption: str) -> list[str]:
    """Every way ``fig`` and ``caption`` break the report figure standard.

    The figure is drawn without rendering first, so tick labels and sizes are the real ones.

    Args:
        fig: A matplotlib ``Figure``.
        caption: The one-line caption that will sit under the figure.

    Returns:
        One message per problem (empty when the figure passes). Axes are named by index and
        title.
    """
    from matplotlib.text import Text

    fig.draw_without_rendering()
    problems: list[str] = []
    all_axes = list(fig.axes)
    counted = 0

    for index, ax in enumerate(all_axes):
        where = _axes_name(index, ax)
        cbar = getattr(ax, "_colorbar", None)
        if cbar is not None:
            label = (
                ax.get_ylabel() if cbar.orientation == "vertical" else ax.get_xlabel()
            )
            if not label.strip():
                problems.append(f"{where}: colorbar is unlabeled")
            else:
                problems += _unit_problems(f"{where} colorbar", label)
                problems += _force_problems(
                    f"{where} colorbar", label, caption, with_unit=True
                )
            continue
        if not _is_twin(ax, all_axes[:index]):
            counted += 1
        # Axes3D draws its own axes: `axison` is always False there; `_axis3don` is its switch.
        axes_on = getattr(ax, "_axis3don", True) if ax.name == "3d" else ax.axison
        if not ax.get_visible() or not axes_on:
            continue
        if not ax.has_data():
            problems.append(f"{where}: axes is empty (no data)")
            continue
        axis_labels = [("x", ax.get_xlabel()), ("y", ax.get_ylabel())]
        if ax.name == "3d":
            axis_labels.append(("z", ax.get_zlabel()))
        for axis_name, label in axis_labels:
            if not label.strip():
                if axis_name in ("x", "y") and _shares_label(ax, axis_name, all_axes):
                    continue
                problems.append(f"{where}: {axis_name}-label is missing")
                continue
            problems += _unit_problems(f"{where} {axis_name}-label", label)
            problems += _time_problems(f"{where} {axis_name}-label", label, caption)
            problems += _force_problems(
                f"{where} {axis_name}-label", label, caption, with_unit=True
            )
        _, entries = ax.get_legend_handles_labels()
        if len(entries) >= 2 and ax.get_legend() is None and not fig.legends:
            problems.append(f"{where}: {len(entries)} labelled series but no legend")

    legends = [ax.get_legend() for ax in all_axes if ax.get_legend() is not None]
    for legend in [*legends, *fig.legends]:
        for text in legend.get_texts():
            problems += _force_problems(
                "legend", text.get_text(), caption, with_unit=False
            )

    suptitle = fig.get_suptitle().strip()
    if not suptitle:
        if counted > 1:
            problems.append("figure: several axes need a suptitle")
        elif counted == 1:
            main = next(a for a in all_axes if getattr(a, "_colorbar", None) is None)
            if not main.get_title().strip():
                problems.append("figure: title is missing (suptitle or axes title)")
        else:
            problems.append("figure: title is missing")

    width = fig.get_figwidth()
    if width > MAX_FIGURE_WIDTH_IN:
        problems.append(
            f"figure: size {width:.2f} in wide exceeds {MAX_FIGURE_WIDTH_IN} in (Google Doc width)"
        )
    small = sorted(
        {
            (t.get_fontsize(), t.get_text())
            for t in fig.findobj(Text)
            if t.get_visible()
            and t.get_text().strip()
            and t.get_fontsize() < MIN_FONT_PT
        }
    )
    for size, text in small:
        problems.append(
            f"figure: text size {size:g} pt is below {MIN_FONT_PT:g} pt: {text!r}"
        )

    if not caption.strip():
        problems.append("caption: blank")
    if "\n" in caption or "\r" in caption:
        problems.append("caption: must be a single line")
    if len(caption) > MAX_CAPTION_CHARS:
        problems.append(f"caption: {len(caption)} characters, over {MAX_CAPTION_CHARS}")
    if _OLD_F_REF in caption:
        problems.append(f"caption: {_OLD_F_REF} is the superseded tip-speed F_ref")
    return problems


def save_report_figure(fig, path: Path | str, caption: str) -> str:
    """Lint ``fig`` and, only if it passes, save it as a report PNG.

    Args:
        fig: A matplotlib ``Figure``.
        path: Destination ``.png`` (its folder must exist).
        caption: The figure's one-line caption.

    Returns:
        The caption, for the report metadata.

    Raises:
        ValueError: a non-``.png`` path, or any lint problem (all listed); nothing is written.
        FileNotFoundError: the destination folder does not exist.
    """
    target = Path(path)
    if target.suffix != ".png":
        raise ValueError(f"report figures are PNG: {target} does not end in .png")
    if not target.parent.is_dir():
        raise FileNotFoundError(f"folder for the figure is missing: {target.parent}")
    problems = lint_figure(fig, caption)
    if problems:
        raise ValueError(
            "figure fails the report standard:\n- " + "\n- ".join(problems)
        )
    fig.savefig(
        target,
        format="png",
        dpi=REPORT_DPI,
        metadata={"Software": None},
        backend="agg",
    )
    return caption


# ---------------------------------------------------------------------------
# Reused figures
# ---------------------------------------------------------------------------


def reused_figure_is_current(
    repo: Path | str,
    path: str,
    commit: str,
    fixes: Sequence[str] = CONVENTION_FIXES,
) -> bool:
    """Whether a committed figure can be reused as it is.

    True only when the figure's exact content first appeared at or after every convention fix,
    and the local file matches the committed bytes. A rename or a revert to old bytes does not
    make old content current.

    Args:
        repo: The mosquito-cfd checkout.
        path: The figure path relative to the repository root (forward slashes).
        commit: The commit to take the figure from (current ``origin/main``).
        fixes: Commits the figure's content must equal or descend from.

    Returns:
        Whether the figure may be reused.

    Raises:
        ValueError: a commit in ``fixes`` is not in the repository.
        RuntimeError: git failed unexpectedly.
    """
    root = Path(repo)
    for fix in fixes:
        if _run_git(root, "cat-file", "-e", f"{fix}^{{commit}}").returncode != 0:
            raise ValueError(f"convention-fix commit {fix} is not in {root}")
    blob = _run_git(root, "rev-parse", "--verify", "-q", f"{commit}:{path}")
    if blob.returncode != 0:
        return False
    blob_id = blob.stdout.decode().strip()
    log = _run_git(
        root, "log", "--no-renames", "--format=%H", f"--find-object={blob_id}", commit
    )
    if log.returncode != 0:
        raise RuntimeError(f"git log failed for {path} in {root}: {_stderr(log)}")
    shas = log.stdout.decode().split()
    if not shas:
        return False
    introduced = shas[-1]
    for fix in fixes:
        ancestor = _run_git(root, "merge-base", "--is-ancestor", fix, introduced)
        if ancestor.returncode == 1:
            return False
        if ancestor.returncode != 0:
            raise RuntimeError(
                f"git merge-base failed for {fix} and {introduced}: {_stderr(ancestor)}"
            )
    committed = _run_git(root, "cat-file", "blob", blob_id)
    if committed.returncode != 0:
        raise RuntimeError(f"git cat-file failed for {path}: {_stderr(committed)}")
    local = root / path
    if not local.is_file():
        return False
    return local.read_bytes() == committed.stdout
