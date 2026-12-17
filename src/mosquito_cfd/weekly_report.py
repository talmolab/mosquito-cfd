"""Deterministic helpers for the ``/weekly-report`` command (OpenSpec ``add-weekly-report-command``).

The command (``.claude/commands/weekly-report.md``) does the judgment: what to say and why. This
module does the parts that must not drift between weeks, each tested against the
``weekly-report-command`` spec:

- :func:`report_window` / :func:`in_window`: which week a report covers;
- :func:`classify_pr`: which merged PRs are linked;
- :func:`lint_report`: the mechanical report rules;
- :func:`lint_figure` / :func:`save_report_figure`: the figure standard, drawn in the house
  style that :func:`report_style` (:func:`report_rc`) applies: Calibri words, Computer Modern
  math and tick numbers (:func:`apply_report_ticks`);
- :func:`reused_figure_is_current`: the reused-figure policy;
- :func:`report_image_refs` / :func:`count_words`: the image lines and word counts the
  lint and the deck share;
- :func:`build_metadata`: provenance.

Importing this module is cheap: matplotlib and the Pacific time zone are loaded only inside
the functions that need them. Every git call runs with ``LC_ALL=C`` and
``LANGUAGE=C`` so the stderr text it is classified by is never translated.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import posixpath
import re
import shutil
import struct
import subprocess
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import unquote

from mosquito_cfd._provenance import is_full_commit_sha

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
        "mm$^4$",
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
# The report text font (Figure Lint): Calibri, as in the user's lab-meeting figures and slides.
# Code reads both names from this module at call time, so a test can swap in a stand-in.
REPORT_TEXT_FONT = "Calibri"
REPORT_TEXT_FONT_FILE = "calibri"
# The house colour cycle (accent, primary, amber, red, sky, brown), from the lab-meeting figures.
_HOUSE_CYCLE = ("#0E7490", "#334155", "#B45309", "#C53030", "#38BDF8", "#7C2D12")
_MISSING_GLYPH_WARNING = re.compile(r"Glyph (\d+) .*missing from font")
_MATHTEXT_NO_GLYPH = re.compile(r"does not have a glyph for .*?\[U\+([0-9A-Fa-f]+)\]")
# Hints for non-ASCII characters inside math (Math Lines): Computer Modern draws some of them
# as other glyphs without any warning ($45°$ comes out as "45γ").
_MATH_ASCII_HINTS = {
    "°": r"^\circ",
    "±": r"\pm",
    "²": "^2",
    "³": "^3",
    "μ": r"\mu",
    "µ": r"\mu",
    "×": r"\times",
    "·": r"\cdot",
    "≈": r"\approx",
    "≤": r"\leq",
    "≥": r"\geq",
    "−": "-",
    "–": "move the en dash outside the math",
}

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


def _axes_title(ax) -> str:
    """The axes title, wherever it sits (the house style puts it on the left)."""
    for loc in ("center", "left", "right"):
        title = ax.get_title(loc=loc).strip()
        if title:
            return title
    return ""


def _axes_name(index: int, ax) -> str:
    title = _axes_title(ax)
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


def report_rc() -> dict[str, Any]:
    """The report figure style (Figure Lint), built from the module constants when called.

    Modelled on the user's lab-meeting figures: Calibri words, Computer Modern math, the house
    palette and grid. Deviations: 10 pt text (report figures are at most 6.5 in wide), tick
    numbers in Computer Modern (with :func:`apply_report_ticks`) and an explicit colour cycle.
    """
    from cycler import cycler

    text = "#1E293B"
    return {
        "font.family": [REPORT_TEXT_FONT],
        "mathtext.fontset": "cm",
        "axes.formatter.use_mathtext": True,
        "axes.unicode_minus": False,
        "font.size": 10,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": "#E2E8F0",
        "grid.linewidth": 0.8,
        "axes.edgecolor": "#64748B",
        "axes.labelcolor": text,
        "text.color": text,
        "xtick.color": text,
        "ytick.color": text,
        "legend.frameon": False,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.prop_cycle": cycler(color=list(_HOUSE_CYCLE)),
    }


def _register_bundled_fonts(*patterns: str) -> None:
    """Register matplotlib's bundled ``fonts/ttf/<pattern>`` files missing from ``ttflist``."""
    import matplotlib
    from matplotlib import font_manager

    manager = font_manager.fontManager
    known = {os.path.normcase(os.path.abspath(f.fname)) for f in manager.ttflist}
    ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    added = False
    for pattern in patterns:
        for path in sorted(ttf.glob(pattern)):
            if os.path.normcase(os.path.abspath(path)) not in known:
                manager.addfont(str(path))
                added = True
    if added:
        manager._findfont_cached.cache_clear()


@contextlib.contextmanager
def report_style():
    """Enter the report figure style (:func:`report_rc`), with the math fonts registered.

    A stale shared matplotlib font cache can omit matplotlib's own Computer Modern and STIX
    fonts (the maintainer's does), and mathtext then falls back to DejaVu Sans without a word.
    So every bundled ``fonts/ttf/cm*.ttf`` and ``STIX*.ttf`` not already in
    ``fontManager.ttflist`` is registered first; STIX is the ``cm`` set's fallback for symbols
    Computer Modern lacks. ``rcParams`` are restored on exit, including on an exception. Build
    report figures inside ``with report_style():``.
    """
    import matplotlib

    _register_bundled_fonts("cm*.ttf", "STIX*.ttf")
    with matplotlib.rc_context(report_rc()):
        yield


def _has_mathtext(text: str) -> bool:
    return text.replace(r"\$", "").count("$") >= 2


def math_spans(text: str) -> list[str]:
    r"""The math spans of ``text``: from an unescaped ``$`` to the next, dollars included.

    ``\$`` is a literal dollar. An unpaired final ``$`` starts no span.
    """
    spans: list[str] = []
    start: int | None = None
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            index += 2
            continue
        if char == "$":
            if start is None:
                start = index
            else:
                spans.append(text[start : index + 1])
                start = None
        index += 1
    return spans


def _ascii_hint(char: str) -> str:
    import unicodedata

    if char in _MATH_ASCII_HINTS:
        hint = _MATH_ASCII_HINTS[char]
        return hint if " " in hint else f"write {hint}"
    name = unicodedata.name(char, "")
    if name.startswith("GREEK "):
        letter = name.rsplit(" ", 1)[-1].lower()
        if "CAPITAL" in name:
            letter = letter.capitalize()
        return f"write \\{letter}"
    return "write it as a LaTeX command"


def math_ascii_problems(span: str) -> list[str]:
    """One problem per distinct non-ASCII character inside a math span, with a hint."""
    problems: list[str] = []
    for char in dict.fromkeys(span):
        if ord(char) > 127:
            problems.append(
                f"non-ASCII U+{ord(char):04X} ({char!r}) inside math {span!r}: "
                f"{_ascii_hint(char)}"
            )
    return problems


def _font_problems(fig) -> list[str]:
    """Texts that do not resolve to the report text font, and a non-``cm`` mathtext set."""
    import matplotlib
    from matplotlib import font_manager
    from matplotlib.text import Text

    problems: list[str] = []
    mathtext = False
    seen: set[tuple[str, str]] = set()
    for artist in fig.findobj(Text):
        text = artist.get_text()
        if not artist.get_visible() or not text.strip():
            continue
        mathtext = mathtext or _has_mathtext(text)
        props = artist.get_fontproperties()
        try:
            resolved = Path(
                font_manager.findfont(props, fallback_to_default=False)
            ).name
        except ValueError:
            families = ", ".join(props.get_family())
            key = (text, families)
            if key not in seen:
                seen.add(key)
                problems.append(
                    f"font: {text!r} asks for font family {families!r}, which is not installed"
                )
            continue
        if not resolved.lower().startswith(REPORT_TEXT_FONT_FILE):
            key = (text, resolved)
            if key not in seen:
                seen.add(key)
                problems.append(
                    f"font: {text!r} is drawn in {resolved}, not {REPORT_TEXT_FONT} "
                    "(build the figure inside report_style())"
                )
    fontset = matplotlib.rcParams["mathtext.fontset"]
    if mathtext and fontset != "cm":
        problems.append(
            f"font: mathtext.fontset is {fontset!r}, not 'cm' (lint inside report_style())"
        )
    return problems


def _ascii_math_problems(fig) -> list[str]:
    """Math written wrongly in any visible text (Figure Lint).

    Non-ASCII characters inside a math span, and ``_`` or ``^`` outside every math span (they
    would show as text, as ``Re_P`` did on the rejected deck).
    """
    from matplotlib.text import Text

    problems: list[str] = []
    for artist in fig.findobj(Text):
        text = artist.get_text()
        if not artist.get_visible() or not text.strip():
            continue
        outside = text
        for span in math_spans(text):
            problems += [f"figure: {p}" for p in math_ascii_problems(span)]
            outside = outside.replace(span, " ", 1)
        if "_" in outside or "^" in outside:
            problems.append(
                f"figure: {text!r} shows '_' or '^' as text; write the symbol in $…$ "
                "(for example $C_L$)"
            )
    return list(dict.fromkeys(problems))


_TICK_STRIP = re.compile(r"\\[A-Za-z]+|[${}^%×−\-+.\s]")


def _is_numeric_tick(text: str) -> bool:
    """A tick or offset text that shows a number (Figure Lint, "numeric")."""
    rest = _TICK_STRIP.sub("", text)
    return bool(rest) and rest.isdigit()


def _tick_texts(fig):
    """(where, text) for every visible tick label and offset text of every axis."""
    from matplotlib.text import Text

    for index, ax in enumerate(fig.axes):
        where = _axes_name(index, ax)
        axes = [("x", ax.xaxis), ("y", ax.yaxis)]
        if ax.name == "3d":
            axes.append(("z", ax.zaxis))
        for name, axis in axes:
            for label in axis.get_ticklabels(which="both"):
                if label.get_visible() and label.get_text().strip():
                    yield f"{where} {name}-tick", label.get_text()
            offset = axis.get_offset_text()
            if (
                isinstance(offset, Text)
                and offset.get_visible()
                and offset.get_text().strip()
            ):
                yield f"{where} {name}-offset", offset.get_text()


def _tick_problems(fig) -> list[str]:
    r"""Numeric tick and offset texts not written as one math span without ``\mathdefault``."""
    problems: list[str] = []
    for where, text in _tick_texts(fig):
        if not _is_numeric_tick(text):
            continue
        spans = math_spans(text)
        whole = len(spans) == 1 and spans[0] == text.strip()
        if not whole or r"\mathdefault" in text:
            problems.append(
                f"{where}: tick number {text!r} is not set in Computer Modern: "
                r"write $\mathrm{…}$ (save_report_figure applies apply_report_ticks)"
            )
    return list(dict.fromkeys(problems))


def _roman(text: str) -> str:
    return text.replace(r"\mathdefault{", r"\mathrm{")


_ROMAN_CLASSES: dict[type, type] = {}


def _roman_classes() -> dict[type, type]:
    """Subclasses of the formatters :func:`apply_report_ticks` swaps, built on first use."""
    if _ROMAN_CLASSES:
        return _ROMAN_CLASSES
    from matplotlib import ticker

    class _RomanScalarFormatter(ticker.ScalarFormatter):
        def __call__(self, x, pos=None):
            return _roman(super().__call__(x, pos))

        def get_offset(self):
            return _roman(super().get_offset())

    class _RomanLogFormatterSciNotation(ticker.LogFormatterSciNotation):
        def __call__(self, x, pos=None):
            return _roman(super().__call__(x, pos))

    class _RomanPercentFormatter(ticker.PercentFormatter):
        def __call__(self, x, pos=None):
            label = super().__call__(x, pos)
            if not label.strip() or label.startswith("$"):
                return _roman(label)
            body = label.replace("\\%", "%").replace("%", r"\%").replace("−", "-")
            return f"$\\mathrm{{{body}}}$"

    _ROMAN_CLASSES.update(
        {
            ticker.ScalarFormatter: _RomanScalarFormatter,
            ticker.LogFormatterSciNotation: _RomanLogFormatterSciNotation,
            ticker.PercentFormatter: _RomanPercentFormatter,
        }
    )
    return _ROMAN_CLASSES


def apply_report_ticks(fig) -> None:
    r"""Set every tick number of ``fig`` in Computer Modern (the user's choice, 2026-12-08).

    matplotlib's formatters write ``$\mathdefault{…}$``, which draws in the text font. On every
    axis (colorbar, twin and 3-D z axes included), for the major and the minor formatter, a
    formatter whose exact type is ``ScalarFormatter``, ``LogFormatterSciNotation`` or
    ``PercentFormatter`` has its class changed to a subclass that writes ``\mathrm{…}``,
    keeping its state. Other formatters are left alone (the tick rule then reports a number they
    write).
    """
    classes = _roman_classes()
    for ax in fig.axes:
        axes = [ax.xaxis, ax.yaxis] + ([ax.zaxis] if ax.name == "3d" else [])
        for axis in axes:
            for formatter in (axis.get_major_formatter(), axis.get_minor_formatter()):
                swap = classes.get(type(formatter))
                if swap is not None:
                    formatter.__class__ = swap


def _glyph_problem(codepoint: int, detail: str) -> str:
    return (
        f"figure: missing glyph U+{codepoint:04X} ({chr(codepoint)!r}) would render as a box: "
        f"{detail}"
    )


def _draw_and_collect_glyphs(fig) -> list[str]:
    """Draw ``fig`` and turn every missing-glyph warning or mathtext log record into a problem."""
    import logging
    import warnings

    records: list[logging.LogRecord] = []

    class _Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    logger = logging.getLogger("matplotlib.mathtext")
    handler = _Collect(level=logging.WARNING)
    old_level = logger.level
    logger.addHandler(handler)
    if logger.getEffectiveLevel() > logging.WARNING:
        logger.setLevel(logging.WARNING)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            fig.draw_without_rendering()
    finally:
        logger.removeHandler(handler)
        logger.setLevel(old_level)

    problems: list[str] = []
    for warning in caught:
        message = str(warning.message)
        match = _MISSING_GLYPH_WARNING.search(message)
        if match:
            problems.append(_glyph_problem(int(match.group(1)), message))
    for record in records:
        message = record.getMessage()
        match = _MATHTEXT_NO_GLYPH.search(message)
        if match:
            problems.append(_glyph_problem(int(match.group(1), 16), message))
    return list(dict.fromkeys(problems))


def lint_figure(fig, caption: str) -> list[str]:
    """Every way ``fig`` and ``caption`` break the report figure standard.

    The figure is drawn without rendering first, so tick labels and sizes are the real ones.
    Missing glyphs reported while drawing (a ``warnings`` warning for text, a
    ``matplotlib.mathtext`` log record for mathtext) are problems.

    Args:
        fig: A matplotlib ``Figure``.
        caption: The one-line caption that will sit under the figure.

    Returns:
        One message per problem (empty when the figure passes). Axes are named by index and
        title.
    """
    from matplotlib.text import Text

    problems: list[str] = _draw_and_collect_glyphs(fig)
    problems += _font_problems(fig)
    problems += _ascii_math_problems(fig)
    problems += _tick_problems(fig)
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
            if not _axes_title(main):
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
    apply_report_ticks(fig)
    with report_style():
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


# ---------------------------------------------------------------------------
# PNG facts and image paths
# ---------------------------------------------------------------------------

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _png_width_and_dpi(data: bytes, ref: str) -> tuple[int, int]:
    """IHDR width and ``pHYs`` dpi of a PNG; ``ValueError`` naming ``ref`` otherwise."""
    if not data.startswith(_PNG_MAGIC):
        raise ValueError(f"image {ref!r} is not a PNG")
    width = struct.unpack(">I", data[16:20])[0]
    offset = len(_PNG_MAGIC)
    while offset + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[offset : offset + 8])
        if kind == b"pHYs" and length == 9:
            ppu_x, _, unit = struct.unpack(">IIB", data[offset + 8 : offset + 17])
            if unit != 1:
                raise ValueError(f"image {ref!r} has a pHYs chunk without metre units")
            return width, round(ppu_x * 0.0254)
        if kind == b"IDAT" or kind == b"IEND":
            break
        offset += 12 + length
    raise ValueError(f"image {ref!r} has no pHYs chunk, so its print size is unknown")


def _read_report(path: Path) -> str:
    """``report.md`` as text: BOM dropped, CRLF and CR normalized to LF (the deck reads it so)."""
    return (
        path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    )


# ---------------------------------------------------------------------------
# Inline Markdown (the subset the slide plan carries), math spans and image lines
# ---------------------------------------------------------------------------

_MATH_SPAN = r"(?<!\\)\$(?:\\.|[^$\\\n])+\$"
_INLINE = re.compile(
    r"`(?P<code>[^`\n]*)`"
    rf"|(?P<math>{_MATH_SPAN})"
    r"|\[(?P<ltext>[^\]\n]*)\]\((?P<lurl><[^>\n]*>|[^)\s]*)(?:\s+\"[^\"]*\")?\)"
    r"|<(?P<auto>https?://[^>\s]+)>"
    r"|\*(?P<em>[^*\n]+)\*"
)
_MATH_SPAN_RE = re.compile(_MATH_SPAN)
_IMAGE_LINE = re.compile(r"^\s*!\[[^\]]*\]\((<[^>]*>|[^)\s]*)\)\s*$")
_FENCE = re.compile(r"^\s*(?:```|~~~)")
_LINK_MD = r"\[[^\]\n]*\]\((?:<[^>\n]*>|[^)\s]*)\)"
_LINK_GROUP = re.compile(rf"\s\(({_LINK_MD}(?:, {_LINK_MD})*)\)\s*$")


class InlineRun(NamedTuple):
    """One run of rendered inline Markdown: its text, style and link target."""

    text: str
    italic: bool = False
    code: bool = False
    url: str | None = None
    math: bool = False


def inline_runs(text: str) -> list[InlineRun]:
    r"""Render the inline subset: code spans, math spans, links, autolinks and ``*italic*``.

    A math span ``$…$`` is kept whole, with its dollars, so ``*`` and ``_`` inside it never
    become markup. Every other character is literal; ``\$`` outside math is a literal dollar.
    """
    runs: list[InlineRun] = []
    pos = 0

    def plain(chunk: str) -> None:
        if chunk:
            runs.append(InlineRun(chunk.replace("\\$", "$")))

    for match in _INLINE.finditer(text):
        plain(text[pos : match.start()])
        if match.group("code") is not None:
            runs.append(InlineRun(match.group("code"), code=True))
        elif match.group("math") is not None:
            runs.append(InlineRun(match.group("math"), math=True))
        elif match.group("ltext") is not None:
            url = match.group("lurl")
            if url.startswith("<") and url.endswith(">"):
                url = url[1:-1]
            runs.append(InlineRun(match.group("ltext"), url=url))
        elif match.group("auto") is not None:
            runs.append(InlineRun(match.group("auto"), url=match.group("auto")))
        else:
            runs.append(InlineRun(match.group("em"), italic=True))
        pos = match.end()
    plain(text[pos:])
    return [run for run in runs if run.text]


def render_inline(text: str) -> str:
    """The rendered text: a link as its text, an autolink as its URL, math kept with ``$``."""
    return "".join(run.text for run in inline_runs(text))


def trigger_text(text: str) -> str:
    """Rendered text with every link and autolink URL removed (the trigger and glossary text)."""
    return "".join(
        run.text for run in inline_runs(text) if not (run.url and run.text == run.url)
    )


# Letters and symbols that draw nothing: the Hangul fillers (the default-ignorable letters),
# the braille blank and the object replacement character.
_BLANK_LOOKING = frozenset("\u115f\u1160\u3164\uffa0\u2800\ufffc")


def has_visible(text: str) -> bool:
    """Whether ``text`` holds a letter, digit, symbol or punctuation mark: something drawn.

    Format characters (zero-width space, joiners, soft hyphen, BOM), spaces, combining marks
    and the blank-looking letters and symbols (Hangul fillers, braille blank, U+FFFC) alone
    draw nothing.
    """
    return any(
        unicodedata.category(char)[0] in "LNSP" and char not in _BLANK_LOOKING
        for char in text
    )


def count_words(text: str) -> int:
    """Whitespace-separated tokens of the rendered text that hold a visible character."""
    return sum(1 for token in render_inline(text).split() if has_visible(token))


def split_title(title: str) -> tuple[str, list[tuple[str, str]]]:
    """A ``###`` title's claim and its trailing link group, as ``(text, url)`` pairs."""
    match = _LINK_GROUP.search(title)
    if not match:
        return title.strip(), []
    links = [(run.text, run.url) for run in inline_runs(match.group(1)) if run.url]
    return title[: match.start()].strip(), links


def split_parts(text: str) -> list[str]:
    """Split at each ``; `` outside a link, an autolink or a math span (Also and Panel)."""
    protected = [
        (m.start(), m.end())
        for m in _INLINE.finditer(text)
        if m.group("ltext") is not None
        or m.group("auto") is not None
        or m.group("math") is not None
    ]
    parts: list[str] = []
    start = 0
    for match in re.finditer(r"; ", text):
        if any(a <= match.start() < b for a, b in protected):
            continue
        parts.append(text[start : match.start()])
        start = match.end()
    parts.append(text[start:])
    return [part.strip() for part in parts]


def split_also(text: str) -> list[str]:
    """The Also line's parts (see :func:`split_parts`)."""
    return split_parts(text)


def report_image_refs(report_md: str) -> list[str]:
    """The path of every image line, in order, as written and percent-decoded.

    Lines inside fenced blocks are skipped. ``build_plan`` uses the same function.
    """
    text = report_md.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    refs: list[str] = []
    fenced = False
    for line in text.split("\n"):
        if _FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = _IMAGE_LINE.match(line)
        if match:
            ref = match.group(1)
            if ref.startswith("<") and ref.endswith(">"):
                ref = ref[1:-1]
            refs.append(unquote(ref))
    return refs


def _figure_key(ref: str) -> str:
    return posixpath.normpath(ref.replace("\\", "/"))


def _unescaped_dollars(text: str) -> int:
    return len(re.findall(r"(?<!\\)\$", text))


# ---------------------------------------------------------------------------
# Numbers on slides (Report Lint, "Slide numbers")
# ---------------------------------------------------------------------------

_SIGNED_RUN = r"[-+]?\d+"
_POWER = rf"10\s*\^\s*(?:\{{\s*({_SIGNED_RUN})\s*\}}|({_SIGNED_RUN}))"
_TIMES_POWER = re.compile(rf"(\d+(?:\.\d+)?)\s*\\(?:times|cdot)\s*{_POWER}")
_BARE_POWER = re.compile(_POWER)
_E_NOTATION = re.compile(r"(\d)[eE]([-+]?\d+)")
_SCRIPT_GROUP = re.compile(r"[_^]\{[^}]*\}")
_SCRIPT_ONE = re.compile(rf"[_^](?:{_SIGNED_RUN}|[A-Za-z])")
_NUMBER = re.compile(
    r"(?<![A-Za-z0-9.])([-+]?)(\d+(?:\.\d+)?(?:e-?\d+)?|\.\d+(?:e-?\d+)?)"
)
# A digit group: 1-3 digits, then one or more ',' / thin-space groups of exactly 3 digits.
_DIGIT_GROUPS = re.compile(r"(?<![\d.,])\d{1,3}(?:[,\u2009\u202f]\d{3})+(?![\d,])")
# The gap of a spaced sign or a range, outside math: any space but a newline (tab, NBSP, the
# thin, figure and ideographic spaces among them).
_GAP = "[^\\S\\n]"
# Dashes that read as a minus before a digit but are not '-' or U+2212: hyphen, non-breaking
# hyphen, figure and en dash, small and full-width hyphen-minus, heavy minus and modifier
# minus may have spaces before the digit; the em dashes must touch it (a spaced em dash is
# prose). A dash after a digit, with or without one space, is a range.
_SPACED_DASHES = "\u2010\u2011\u2012\u2013\ufe63\uff0d\u2796\u02d7"
_TOUCHING_DASHES = "\u2014\ufe58"
_AMBIGUOUS_DASH = re.compile(
    f"(?<!\\d)(?<!\\d{_GAP})"
    f"(?:[{_SPACED_DASHES}](?={_GAP}*\\.?\\d)"
    f"|[{_TOUCHING_DASHES}](?=\\.?\\d))"
)
# Math spacing: spaces, thin-space commands, named spaces, `~` and empty groups (the spaces
# mathtext draws, with `\medspace` and `\thickspace`).
_SPACING_NAMES = ("thinspace", "medspace", "thickspace", "enspace", "quad", "qquad")
_SPACING = (
    r"(?:\s|\\[,;:! />]|\\(?:" + "|".join(_SPACING_NAMES) + r")(?![A-Za-z])|~|\{\})"
)
# The same spacing tokens, matched at the end of a string (read right to left).
_SPACING_ENDS = (
    *(f"\\{name}" for name in _SPACING_NAMES),
    *(f"\\{char}" for char in ",;:! />"),
    "{}",
    "~",
)
# Inside math: a sign, then spacing, then a digit. The gap is dropped when nothing (or an
# operator or command) comes before the sign, so `$C_L = - 1.2$` reads -1.2 while
# `$a - 1.2$` stays a subtraction.
_MATH_SIGN_GAP = re.compile(rf"([-+])({_SPACING}++)(?=\.?\d)")
_SPACING_AT = re.compile(_SPACING)
_COMMAND_AT = re.compile(r"\\(?:[A-Za-z]+|[^A-Za-z\n])")
# Function commands: the number after one is its argument, not a signed value, so a sign
# before one is not refused (`$-\ln 2$`, `$-\sqrt{2}$`). `\frac` is not one of them: a sign
# before it shows a negative fraction that is read unsigned.
_FUNCTION_COMMANDS = frozenset(r"\sin \cos \tan \exp \log \ln \max \min \sqrt".split())
# Characters that may stand between a sign and its digit and hold nothing a reader would take
# for content: markup, dollars, braces, brackets and bars.
_GAP_MARKS = frozenset("*`${}[]()|")
# The URL of a Markdown link and of an autolink: never read for numbers or signs.
_LINK_URL = re.compile(r"\[[^\]\n]*\]\((<[^>\n]*>|[^)\s]*)")
_AUTOLINK_URL = re.compile(r"<(https?://[^>\s]+)>")
_BRACED_SIGN = re.compile(r"\{\s*([-+])\s*\}")
# Commands after which a sign is unary (relations and operators), as in `\approx - 1.2`.
_RELATION = re.compile(
    r"\\(?:approx|sim|simeq|eq|equiv|le|leq|ge|geq|ne|neq|lt|gt|leqslant|geqslant"
    r"|lesssim|gtrsim|ll|gg|propto|times|cdot|pm|mp|to|in|colon)"
)
# What may end an operand: a letter, digit, `.`, closing bracket, bar, prime or factorial.
_OPERAND_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.)]}|'!"
)
# Opening delimiters that end in an operand character but open a group, so a sign after one
# is unary. A bare `|` cannot be told from a closing one and stays an operand.
_OPENING_DELIMITERS = (
    "\\left|",
    "\\left.",
    "\\left\\|",
    "\\lvert",
    "\\lVert",
    "\\langle",
)


def _skip_spacing_back(text: str, end: int, lo: int = 0) -> int:
    """Where the math spacing that ends ``text[lo:end]`` starts (read right to left)."""
    while end > lo:
        if text[end - 1].isspace() and not (end - 1 > lo and text[end - 2] == "\\"):
            end -= 1
            continue
        for token in _SPACING_ENDS:
            if text.endswith(token, lo, end):
                end -= len(token)
                break
        else:
            return end
    return end


def _binary_sign_at(span: str, index: int, lo: int = 0) -> bool:
    r"""Whether the sign at ``span[index]`` follows an operand (a subtraction or addition).

    The math span starts at ``lo``. Spacing before the sign is set aside. An operand ends in a
    letter, digit, `.`, closing bracket, bar, prime, factorial or `\%`, but not in a relation
    or operator command, nor in a command that takes an argument (a font, an accent,
    `\frac`, `\sqrt`, `\left`, `\right` or a function). Only the letter run before the sign
    is read back, so the cost is the length of that run, not of the span.
    """
    end = _skip_spacing_back(span, index, lo)
    if end == lo:
        return False
    if span.endswith("\\%", lo, end):
        return True
    if span[end - 1] not in _OPERAND_CHARS:
        return False
    if any(span.endswith(opening, lo, end) for opening in _OPENING_DELIMITERS):
        return False
    start = end
    while start > lo and span[start - 1].isascii() and span[start - 1].isalpha():
        start -= 1
    if start == lo or span[start - 1] != "\\":
        return True
    command = span[start - 1 : end]
    return command not in _NOT_OPERANDS and not _RELATION.fullmatch(command)


def _in_spans(positions: list[int], spans: list[tuple[int, int]]) -> list[bool]:
    """Whether each of the increasing ``positions`` lies in one of the sorted ``spans``.

    The spans must not overlap. Both lists are walked once.
    """
    flags: list[bool] = []
    j = 0
    for position in positions:
        while j < len(spans) and spans[j][1] <= position:
            j += 1
        flags.append(j < len(spans) and spans[j][0] <= position)
    return flags


def _draws_nothing(char: str) -> bool:
    """A space, a format character, a combining mark or a blank-looking character."""
    return (
        char.isspace()
        or unicodedata.category(char) in ("Cf", "Mn", "Mc", "Me")
        or char in _BLANK_LOOKING
    )


def _merged(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def unattached_signs(text: str) -> list[tuple[str, str]]:
    r"""Signs a person reads before a digit that :func:`slide_numbers` does not attach to it.

    The text is read as ``slide_numbers`` reads it, with italics and code markers dropped.
    A ``-`` or U+2212 (and, in math, a ``+``) is returned when a digit follows it with only
    things that draw nothing or are not content between them: spaces, format characters,
    combining marks, blank-looking characters, ``*``, backticks, dollars, braces, brackets,
    bars and commands. Outside math, a dash that reads as a minus (U+2013 and the like) is
    returned too when its gap holds more than spaces (a spaced dash is the dash rule's,
    and a spaced em dash is prose). Not returned: a sign touching its digit; in math, a sign
    with only spacing before the digit (read signed, or a subtraction); a sign before a
    function command (``$-\ln 2$``); in math, a sign after an operand (a subtraction);
    outside math, a sign after a digit or a digit and one space (a range). Signs in code
    spans and URLs are skipped. Every scan is linear in the length of the text.

    Returns:
        ``(sign, gap)`` pairs: the sign and the text between it and the digit.
    """
    parts: list[str] = []
    skipped: list[tuple[int, int]] = []
    length = pos = 0
    for match in _INLINE.finditer(text):
        parts.append(text[pos : match.start()])
        length += match.start() - pos
        if match.group("em") is not None:
            rendered = match.group("em")
        elif match.group("code") is not None:
            rendered = match.group("code")
            skipped.append((length, length + len(rendered)))
        else:
            rendered = match.group(0)
        parts.append(rendered)
        length += len(rendered)
        pos = match.end()
    parts.append(text[pos:])
    t = "".join(parts)
    skipped += [match.span(1) for match in _LINK_URL.finditer(t)]
    skipped += [match.span(1) for match in _AUTOLINK_URL.finditer(t)]
    maths = [match.span() for match in re.finditer(r"(?<!\\)\$[^$]*\$", t)]
    signs = list(
        re.finditer(f"[-+\N{MINUS SIGN}{_SPACED_DASHES}{_TOUCHING_DASHES}]", t)
    )
    flags = _in_spans([sign.start() for sign in signs], _merged(skipped))
    found: list[tuple[str, str]] = []
    m = 0
    for sign, skip in zip(signs, flags, strict=True):
        i = sign.start()
        while m < len(maths) and maths[m][1] <= i:
            m += 1
        in_math = m < len(maths) and maths[m][0] < i
        dash = sign.group(0) in _SPACED_DASHES + _TOUCHING_DASHES
        if skip or (sign.group(0) == "+" and not in_math) or (dash and in_math):
            continue
        # A braced sign, `{-}`, is read as the bare sign: its gap starts after the brace.
        start, gap_start, lo, close = i, i + 1, 0, 0
        if in_math:
            lo, close = maths[m][0], maths[m][1] - 1
            before, after = i, i + 1
            while before - 1 > lo and t[before - 1].isspace():
                before -= 1
            while after < close and t[after].isspace():
                after += 1
            if before - 1 > lo and t[before - 1] == "{" and t[after] == "}":
                start, gap_start = before - 1, after + 1
        k, spacing_only, at = gap_start, True, m
        while k < len(t) and not _starts_number(t, k):
            char = t[k]
            # Math spacing is skipped in any math span the gap enters. A gap that leaves the
            # sign's own span passes a dollar, so it is not spacing only.
            while at < len(maths) and maths[at][1] - 1 <= k:
                at += 1
            if at < len(maths) and maths[at][0] < k:
                spacing = _SPACING_AT.match(t, k)
                if spacing and spacing.end() < maths[at][1]:
                    k = spacing.end()
                    continue
            if char == "\\":
                command = _COMMAND_AT.match(t, k)
                if command is None or command.group(0) in _FUNCTION_COMMANDS:
                    break
                k, spacing_only = command.end(), False
            elif char in _GAP_MARKS or _draws_nothing(char):
                k, spacing_only = k + 1, False
            else:
                break
        if not _starts_number(t, k) or k == gap_start or (in_math and spacing_only):
            continue
        if in_math and _binary_sign_at(t, start, lo):
            continue
        if not in_math and _range_before(t, i):
            continue
        gap = t[gap_start:k]
        # A dash with only spaces before its digit is the dash rule's; a spaced em dash
        # is prose.
        if dash and (
            gap.isspace()
            or (sign.group(0) in _TOUCHING_DASHES and any(c.isspace() for c in gap))
        ):
            continue
        found.append((sign.group(0), gap))
    return found


def _range_before(text: str, index: int) -> bool:
    """Whether a digit, or a digit and one space (not a newline), comes before ``index``."""
    before = text[index - 1 : index]
    if before.isdecimal():
        return True
    return (
        before.isspace() and before != "\n" and text[index - 2 : index - 1].isdecimal()
    )


def _starts_number(text: str, index: int) -> bool:
    """Whether a number (a digit, or `.` and a digit) starts at ``text[index]``."""
    return text[index : index + 1].isdecimal() or (
        text[index : index + 1] == "." and text[index + 1 : index + 2].isdecimal()
    )


def _tighten_math_signs(span: str) -> str:
    """``span`` (one math span) with the gap between a unary sign and its digit removed."""
    span = _BRACED_SIGN.sub(r"\1", span)

    def tighten(match: re.Match[str]) -> str:
        return (
            match.group(0) if _binary_sign_at(span, match.start()) else match.group(1)
        )

    return _MATH_SIGN_GAP.sub(tighten, span)


# Characters a slide cannot hold. XML 1.0 has no C0 control but tab, newline and carriage
# return, no U+FFFE or U+FFFF and no lone surrogate; by policy, carriage return, DEL, the C1
# controls (U+0085 among them) and the line and paragraph separators are refused too. Tab and
# newline are allowed.
_NOT_XML_CHAR = re.compile(
    "[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff\ufffe\uffff]"
)


def non_xml_chars(text: str) -> list[str]:
    """The characters in ``text`` that a slide cannot hold, each once, in code-point order."""
    return sorted(set(_NOT_XML_CHAR.findall(text)))


def non_xml_problems(value: Any, name: str) -> list[str]:
    """One problem per string (or key) in ``value`` holding a character a slide cannot hold.

    Args:
        value: A JSON-like value: strings, numbers, lists and mappings, nested.
        name: The problem prefix, such as ``spec`` or ``deck.json``.

    Returns:
        Messages naming the path (``figures[0].caption``) and the code point.
    """
    problems: list[str] = []

    def report(where: str, text: str, what: str) -> None:
        for char in non_xml_chars(text):
            problems.append(
                f"{name}: {what} {where or 'the top level'} holds the character "
                f"U+{ord(char):04X}, which a slide cannot hold; remove it"
            )

    def walk(item: Any, where: str) -> None:
        if isinstance(item, str):
            report(where, item, "the string at")
        elif isinstance(item, Mapping):
            for key, child in item.items():
                if isinstance(key, str):
                    report(where, key, f"the key {key!r} in")
                walk(child, f"{where}.{key}" if where else str(key))
        elif isinstance(item, (list, tuple)):
            for index, child in enumerate(item):
                walk(child, f"{where}[{index}]")

    walk(value, "")
    return problems


def _exponent(value: str) -> str:
    value = value.replace("+", "")
    negative = value.startswith("-")
    digits = value.lstrip("-").lstrip("0") or "0"
    return ("-" if negative else "") + digits


def slide_numbers(text: str) -> list[str]:
    """The numbers of ``text``, with sign and exponent, normalised for exact comparison.

    The steps are the spec's (Report Lint, "Slide numbers"): minus and multiplication signs
    normalised, link text and autolinks removed; powers of ten to e-notation; other
    sub- and superscripts removed; LaTeX command names, braces and dollars to spaces; then
    each number with its sign.
    """
    t = _INLINE.sub(
        lambda m: (
            m.group("em")
            if m.group("em") is not None
            else m.group("code")
            if m.group("code") is not None
            else m.group(0)
        ),
        text,
    )
    t = (
        t.replace("\u2212", "-")
        .replace("\u00d7", r"\times")
        .replace("\u00b7", r"\cdot")
        .replace("{,}", ",")
    )
    t = re.sub(r"(?<!\\)\$[^$]*\$", lambda m: _tighten_math_signs(m.group(0)), t)
    t = re.sub(_LINK_MD, " ", t)
    t = re.sub(r"<https?://[^>]*>", " ", t)
    t = re.sub(r"\\[,;! ]", " ", t)
    t = _TIMES_POWER.sub(
        lambda m: f"{m.group(1)}e{_exponent(m.group(2) or m.group(3))}", t
    )
    t = _BARE_POWER.sub(lambda m: f"1e{_exponent(m.group(1) or m.group(2))}", t)
    t = _E_NOTATION.sub(lambda m: f"{m.group(1)}e{_exponent(m.group(2))}", t)
    t = _SCRIPT_GROUP.sub(" ", t)
    t = _SCRIPT_ONE.sub(" ", t)
    t = re.sub(r"\\[A-Za-z]+", " ", t)
    t = re.sub(r"[{}$]", " ", t)
    t = _DIGIT_GROUPS.sub(lambda m: re.sub(r"[,\u2009\u202f]", "", m.group(0)), t)
    numbers: list[str] = []
    for match in _NUMBER.finditer(t):
        sign, number = match.group(1), match.group(2)
        if number.startswith("."):
            number = "0" + number
        start = match.start(1)
        before = t[start - 1] if start > 0 else " "
        numbers.append(f"-{number}" if sign == "-" and not before.isalnum() else number)
    return numbers


# ---------------------------------------------------------------------------
# Math lines (Math Lines: check_math and the role styles)
# ---------------------------------------------------------------------------

# The one source of the slide roles' text style; the plan carries it to the vault helper.
ROLE_STYLE: dict[str, dict[str, Any]] = {
    "key": {"pt": 20, "color": "#0E7490", "bold": True},
    "panel": {"pt": 14, "color": "#1E293B", "bold": False},
    "scope": {"pt": 11, "color": "#64748B", "bold": False},
    "equation": {"pt": 24, "color": "#1E293B", "bold": False},
    "term": {"pt": 16, "color": "#1E293B", "bold": False},
}


def check_math(span: str) -> list[str]:
    """Every problem with one math span (with its dollars): non-ASCII, parse errors, glyphs.

    The span is drawn on an Agg canvas with the ``cm`` set (no text font is involved, so this
    runs anywhere). Every problem is a single line.
    """
    import matplotlib
    from matplotlib.figure import Figure

    problems = list(math_ascii_problems(span))
    _register_bundled_fonts("cm*.ttf", "STIX*.ttf")
    with matplotlib.rc_context({"mathtext.fontset": "cm"}):
        fig = Figure()
        fig.text(0, 0, span)
        try:
            problems += [
                p.removeprefix("figure: ").replace("\n", " ")
                for p in _draw_and_collect_glyphs(fig)
            ]
        except ValueError as exc:
            lines = [line.strip() for line in str(exc).splitlines() if line.strip()]
            reason = lines[-1] if lines else "parse error"
            problems.append(f"math {span!r} does not typeset: {reason}")
    return list(dict.fromkeys(problems))


# ---------------------------------------------------------------------------
# Symbol atoms (Report Lint, "Symbol atoms")
# ---------------------------------------------------------------------------

_GREEK_LOWER = (
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi "
    "rho sigma tau upsilon phi chi psi omega"
).split()
_GREEK_UPPER = "Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split()
# \pi is a constant, never a symbol: it is listed with the non-symbols, not here.
_LETTER_COMMANDS = frozenset(
    {"\\" + name for name in _GREEK_LOWER + _GREEK_UPPER if name != "pi"}
    | {r"\varphi", r"\vartheta", r"\varepsilon", r"\ell"}
)
_FONT_COMMANDS = frozenset({r"\mathrm", r"\mathbf", r"\mathit"})
_ACCENTS = frozenset({r"\bar", r"\hat", r"\tilde", r"\dot", r"\ddot", r"\vec"})
_NON_SYMBOLS = frozenset(
    (
        r"\pi \times \cdot \approx \sim \propto \leq \geq \neq \pm \mp \frac \sqrt \circ "
        r"\prime \infty \partial \nabla \sum \int \to \% \sin \cos \tan \exp \log \ln \max "
        r"\min \ldots \cdots \quad"
    ).split()
)
_UNITS = frozenset("m mm cm s ms Hz kHz rad deg N mN Pa kg g K W J min h d".split())
_REWRITES = {
    r"\text": r"\mathrm",
    r"\operatorname": r"\mathrm",
    r"\boldsymbol": r"\mathbf",
    r"\overline": r"\bar",
}
_DROPPED = frozenset({r"\,", r"\;", r"\!", "\\ ", r"\left", r"\right"})
# Commands that take an argument, so a sign after one is unary (`\mathrm{-}1.2` after the
# braces are dropped): fonts (with the forms rewritten to them), accents, \frac, \sqrt,
# \left, \right and the function commands.
_NOT_OPERANDS = (
    _FONT_COMMANDS
    | frozenset(_REWRITES)
    | _ACCENTS
    | _FUNCTION_COMMANDS
    | frozenset({r"\frac", r"\left", r"\right"})
)
_SUBSCRIPT_WRAPPER = re.compile(r"\\(?:mathrm|text|operatorname)\{([A-Za-z]+)\}")


class MathSymbolError(ValueError):
    """A math span holds a command, font argument or accent argument the atoms rule rejects."""


class _Token(NamedTuple):
    kind: str  # "cmd", "group", "op", "letter", "num" or "char"
    text: str  # as written (a group: its inner text)
    inner: tuple = ()  # a group's tokens


def _math_tokens(span: str) -> list[_Token]:
    """Step 1 and 2: tokens, with the rewrites applied and the spacing commands dropped."""
    tokens: list[_Token] = []
    i = 0
    while i < len(span):
        c = span[i]
        if c.isspace():
            i += 1
        elif c == "\\":
            match = re.match(r"\\[A-Za-z]+", span[i:])
            name = match.group(0) if match else span[i : i + 2]
            i += len(name)
            if name not in _DROPPED:
                tokens.append(_Token("cmd", _REWRITES.get(name, name)))
        elif c == "{":
            depth, j = 0, i
            while j < len(span):
                depth += {"{": 1, "}": -1}.get(span[j], 0)
                if depth == 0:
                    break
                j += 1
            inner = span[i + 1 : j]
            tokens.append(_Token("group", inner, tuple(_math_tokens(inner))))
            i = j + 1
        elif c in "_^'":
            tokens.append(_Token("op", c))
            i += 1
        elif c.isascii() and c.isalpha():
            tokens.append(_Token("letter", c))
            i += 1
        else:
            match = re.match(r"\d+(?:\.\d+)?", span[i:])
            if match:
                tokens.append(_Token("num", match.group(0)))
                i += len(match.group(0))
            else:
                tokens.append(_Token("char", c))
                i += 1
    return tokens


def _check_commands(tokens: Sequence[_Token], span: str) -> None:
    """Step 3: every command is known; any other fails closed."""
    for token in tokens:
        if token.kind == "group":
            _check_commands(token.inner, span)
        elif token.kind == "cmd" and not (
            token.text in _LETTER_COMMANDS
            or token.text in _FONT_COMMANDS
            or token.text in _ACCENTS
            or token.text in _NON_SYMBOLS
        ):
            raise MathSymbolError(
                f"unknown command {token.text} in {span}; use a Greek letter, \\mathrm, "
                "\\mathbf or \\mathit"
            )


def _at(tokens: Sequence[_Token], i: int) -> _Token | None:
    return tokens[i] if i < len(tokens) else None


def _unit_at(tokens: Sequence[_Token], i: int) -> bool:
    token, arg = _at(tokens, i), _at(tokens, i + 1)
    return (
        token is not None
        and token.kind == "cmd"
        and token.text == r"\mathrm"
        and arg is not None
        and arg.kind == "group"
        and arg.text.strip() in _UNITS
    )


def _script_arg(tokens: Sequence[_Token], i: int) -> tuple[list[_Token], str, int]:
    """The argument of ``_`` or ``^`` at ``i``: its tokens, its text and the next index.

    ``-`` and a number count as one argument, so ``^-3`` is one unit.
    """
    token = _at(tokens, i)
    if token is None:
        return [], "", i
    if token.kind == "char" and token.text == "-":
        after = _at(tokens, i + 1)
        if after is not None and after.kind == "num":
            return [token, after], "-" + after.text, i + 2
    if token.kind == "group":
        return list(token.inner), token.text, i + 1
    return [token], token.text, i + 1


def _is_power(text: str) -> bool:
    """A number, ``-`` and a number, or a degree sign: dropped from the atom."""
    value = text.replace(" ", "")
    return bool(re.fullmatch(r"-?\d+(?:\.\d+)?", value)) or value == r"\circ"


def _skip_superscript(
    tokens: Sequence[_Token], i: int, atoms: list[str], span: str
) -> int:
    """A superscript on a number, a group or ``)``: dropped if a power, else read again."""
    token = _at(tokens, i)
    if token is None or token.kind != "op" or token.text != "^":
        return i
    arg, text, after = _script_arg(tokens, i + 1)
    if not _is_power(text):
        atoms += _atoms(arg, span)
    return after


def _base(tokens: Sequence[_Token], i: int, span: str) -> tuple[str, int] | None:
    """The base at ``i`` in canonical form and the next index, or ``None``."""
    token = _at(tokens, i)
    if token is None:
        return None
    if token.kind == "letter":
        return token.text, i + 1
    if token.kind != "cmd":
        return None
    if token.text in _LETTER_COMMANDS:
        if token.text in (r"\Delta", r"\delta"):
            joined = _base(tokens, i + 1, span)
            if joined is not None:
                return f"{token.text} {joined[0]}", joined[1]
        return token.text, i + 1
    if token.text in _FONT_COMMANDS:
        arg = _at(tokens, i + 1)
        letters = (
            arg.text.strip()
            if arg is not None and arg.kind == "group"
            else (arg.text if arg is not None and arg.kind == "letter" else "")
        )
        shown = arg.text if arg is not None else ""
        if not re.search(r"[A-Za-z]", shown):
            return None  # a bold number: the group is read again, and holds no atom
        if not re.fullmatch(r"[A-Za-z]+", letters):
            raise MathSymbolError(
                f"{token.text}{{{shown}}} in {span}: a font command takes letters only; "
                f"write the subscript outside it"
            )
        return f"{token.text}{{{letters}}}", i + 2
    if token.text in _ACCENTS:
        arg = _at(tokens, i + 1)
        inner = list(arg.inner) if arg is not None and arg.kind == "group" else [arg]
        if (
            len(inner) == 1
            and inner[0] is not None
            and (
                inner[0].kind == "letter"
                or (inner[0].kind == "cmd" and inner[0].text in _LETTER_COMMANDS)
            )
        ):
            return f"{token.text}{{{inner[0].text}}}", i + 2
        shown = arg.text if arg is not None else ""
        raise MathSymbolError(
            f"{token.text}{{{shown}}} in {span}: an accent takes one letter or one Greek "
            "letter"
        )
    return None


def _subscript_text(arg: Sequence[_Token], text: str) -> str:
    if len(arg) == 1 and arg[0].kind != "group":
        return arg[0].text
    return _SUBSCRIPT_WRAPPER.sub(r"\1", text).replace(" ", "")


def _atoms(tokens: Sequence[_Token], span: str) -> list[str]:
    """Step 4: the atoms of ``tokens``, in order, in canonical form."""
    atoms: list[str] = []
    after_number = False  # a number or a unit came last, so a unit may follow
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token.kind == "num":
            i = _skip_superscript(tokens, i + 1, atoms, span)
            after_number = True
            continue
        if after_number:
            if (token.kind == "cmd" and token.text == r"\cdot") or (
                token.kind == "char" and token.text == "/"
            ):
                i += 1
                continue
            if (
                token.kind == "cmd"
                and token.text == r"\mu"
                and _unit_at(tokens, i + 1)
                and i > 0
                and tokens[i - 1].kind == "num"
            ):
                i += 1
                continue
            if _unit_at(tokens, i):
                i = _skip_superscript(tokens, i + 2, atoms, span)
                continue
        after_number = False
        found = _base(tokens, i, span)
        if found is None:
            if token.kind == "group":
                atoms += _atoms(token.inner, span)
                i = _skip_superscript(tokens, i + 1, atoms, span)
            elif token.kind == "char" and token.text == ")":
                i = _skip_superscript(tokens, i + 1, atoms, span)
            elif token.kind == "op" and token.text == "^":
                i = _skip_superscript(tokens, i, atoms, span)
            elif token.kind == "op" and token.text == "_":
                i = _script_arg(tokens, i + 1)[2]
            else:
                i += 1
            continue
        base, i = found
        sub = sup = ""
        again: list[list[_Token]] = []
        for _ in range(2):
            token = _at(tokens, i)
            if token is None or token.kind != "op":
                break
            if token.text == "_" and not sub:
                arg, text, i = _script_arg(tokens, i + 1)
                value = _subscript_text(arg, text)
                sub = f"_{value}" if len(value) == 1 else f"_{{{value}}}"
            elif token.text == "^" and not sup:
                arg, text, i = _script_arg(tokens, i + 1)
                value = text.strip()
                if value == "*":
                    sup = "^*"
                elif value == r"\prime":
                    sup = "'"
                elif _is_power(value):
                    if base in ("R", "r") and value == "2":
                        sup = "^2"
                else:
                    again.append(arg)
            elif token.text == "'" and not sup:
                sup = "'"
                i += 1
            else:
                break
        if sup == "^2" and sub:
            sup = ""
        atoms.append(base + sub + sup)
        for arg in again:
            atoms += _atoms(arg, span)
    return atoms


def math_symbols(span: str) -> list[str]:
    r"""The symbols of one math span, in order, in one canonical form (Report Lint).

    The span is read in four steps: tokens; the rewrites (``\text`` and ``\operatorname`` to
    ``\mathrm``, ``\boldsymbol`` to ``\mathbf``, ``\overline`` to ``\bar``, ``\left`` and
    ``\right`` dropped); the command classes, failing closed on any other command; then the
    atoms. Units after a number, powers and degree signs are not atoms.

    Raises:
        MathSymbolError: an unknown command, a font command around anything but letters, or
            an accent on anything but one letter or Greek letter.
    """
    text = span.strip()
    if len(text) >= 2 and text.startswith("$") and text.endswith("$"):
        text = text[1:-1]
    tokens = _math_tokens(text)
    _check_commands(tokens, span)
    return _atoms(tokens, span)


# ---------------------------------------------------------------------------
# Report lint
# ---------------------------------------------------------------------------

SLIDE_LABELS = ("Key", "Panel", "Scope", "Equation", "Terms")
NOTES_LABELS = ("Why", "Result", "Conclusion", "In plain terms", "Defined")
_LABELS = SLIDE_LABELS + NOTES_LABELS
_REQUIRED = ("Key", "Why", "Result", "Conclusion")
_SPOKEN = ("Why", "Result", "Conclusion")
_LABEL_LINE = re.compile(r"^\*\*([^*\n]+?):\*\*")
_GLOSSARY = re.compile(
    r"(?<![A-Za-z0-9])(?:(R²|R2|R\^2|r²|GCI|CFL|RMSE)(?![A-Za-z0-9])|(Re)(?![A-Za-z0-9-]))"
)
_DEFINED_TERMS = re.compile(
    r"(?<![A-Za-z0-9])(?:(?:R²|R2|R\^2|r²|N?RMSE|nRMSE|MAE|MSE|MAPE|GCI)s?(?![A-Za-z0-9])"
    r"|Re(?![A-Za-z0-9-]))"
)
_DEFINED_NUMBERS = re.compile(r"\d\s?%|\d\s?×")
_DEFINED_WORDS = re.compile(
    r"\b(?:skill|errors?(?![ -]bars?\b)|bias|deviations?|uncertaint(?:y|ies)(?! unknown)"
    r"|correlations?|relative (?:difference|error))\b",
    re.IGNORECASE,
)
_RAW_HTML = re.compile(r"<(?:[A-Za-z][A-Za-z0-9-]*(?=[\s/>])|/|!)")
_CODE_SPAN = re.compile(r"`[^`\n]*`")
_AUTOLINK = re.compile(r"<https?://[^>\s]*>")
_SEED_METRIC = re.compile(
    r"(?<![A-Za-z0-9])(?:R²|R2|R\^2|r²|r\^2|N?RMSE|nRMSE|MAE|MSE|MAPE|skill)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_SEEDS = re.compile(r"(?<!\w)(\d+)[- ]seeds?(?!\w)")
_SEEDS_IN_PARENS = re.compile(r"\((\d+)[- ]seeds?\)")
_URL = re.compile(r"https?://[^\s<>()\[\]]+")
_ITALIC_ON_MATH_LINE = re.compile(r"[A-Za-z. ]+")
_MAX_ITEMS = 5
_MAX_NEXT = 3
_MAX_LABEL_WORDS = 30
_MAX_SPOKEN_WORDS = 70
_MAX_TITLE_WORDS = 12
_MAX_KEY_WORDS = 10
_MAX_PANEL_PARTS = 2
_MIN_PANEL_WORDS = 6
_MAX_PANEL_WORDS = 20
_MAX_TERMS = 8
_MAX_TERM_WORDS = 14
_MAX_SCOPE_WORDS = 15
_MAX_NEXT_WORDS = 15
_MAX_ALSO_PARTS = 4
_MAX_ALSO_WORDS = 20


def normalize_trigger(text: str) -> str:
    r"""Trigger text with math normalised (Report Lint, "Trigger text").

    ``\mathrm{R}`` and ``{R}`` become ``R``; ``\,`` and spaces inside ``^{…}`` go; ``^{2}``
    becomes ``^2``; ``\%`` becomes ``%``; ``\times`` becomes ``×`` except in a power of ten;
    dollars are removed.
    """
    t = trigger_text(text)
    t = re.sub(r"\\math(?:rm|bf|it|sf)\{([A-Za-z])\}", r"\1", t)
    t = re.sub(r"\{([A-Za-z])\}", r"\1", t)
    t = re.sub(r"\\[,;!]", "", t)
    t = re.sub(
        r"\^\{([^}]*)\}", lambda m: "^{" + re.sub(r"\\ |\s", "", m.group(1)) + "}", t
    )
    t = re.sub(r"\^\{(\w)\}", r"^\1", t)
    t = t.replace("\\%", "%")
    t = re.sub(r"\\times(?!\s*10\s*\^)", "×", t)
    return t.replace("$", "")


def seed_count_ok(text: str) -> bool:
    """A seed count: ``N seeds`` with N >= 5, or ``(N seeds)`` in parentheses for any N."""
    for match in _SEEDS.finditer(text):
        if int(match.group(1)) >= 5:
            return True
    return any(_SEEDS_IN_PARENS.finditer(text))


def _link_targets(text: str) -> set[str]:
    targets = set()
    for match in re.finditer(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", text):
        targets.add(match.group(1))
    return targets


def _defined_trigger(text: str) -> str | None:
    """The first error or metric term in ``text`` (already normalised), or ``None``."""
    for pattern in (_DEFINED_TERMS, _DEFINED_NUMBERS, _DEFINED_WORDS):
        match = pattern.search(text)
        if match:
            return match.group(0)
    return None


def _outside_math(text: str) -> str:
    """Rendered text outside math spans, code spans and autolink URLs."""
    return "".join(
        run.text
        for run in inline_runs(text)
        if not run.math and not run.code and not (run.url and run.text == run.url)
    )


def _raw_html_problems(lines: Sequence[str]) -> list[str]:
    problems: list[str] = []
    for line in lines:
        if _IMAGE_LINE.match(line):
            continue
        if "![" in line:
            problems.append(f"image: '![' outside an image line: {line.strip()!r}")
        scrubbed = _AUTOLINK.sub("", _CODE_SPAN.sub("", line))
        scrubbed = _MATH_SPAN_RE.sub("", scrubbed)
        if _RAW_HTML.search(scrubbed):
            problems.append(
                f"HTML: raw HTML in {line.strip()!r}; no tags, and write k < n with spaces"
            )
    return problems


# ---------------------------------------------------------------------------
# Terms entries (Report Lint, "Terms entries" and "Symbol coverage")
# ---------------------------------------------------------------------------

_PLAIN_SYMBOL = re.compile(
    "[\u0370-\u03ff\u1f00-\u1fff\u00b5\u00b2\u00b3\u00b9\u2070-\u209f]"
)
_CITATION_YEAR = re.compile(r"et al\.,? \(?(\d{4})\)?")


def _protected(text: str, *groups: str) -> list[tuple[int, int]]:
    return [
        (m.start(), m.end())
        for m in _INLINE.finditer(text)
        if any(m.group(g) is not None for g in groups)
    ]


def split_terms(text: str) -> list[str]:
    """The Terms line's entries: split at each ``; `` outside a math or code span.

    A trailing ``;`` leaves an empty last entry, which the lint reports.
    """
    protected = _protected(text, "code", "math")
    entries: list[str] = []
    start = 0
    for match in re.finditer(r"; |;$", text):
        if any(a <= match.start() < b for a, b in protected):
            continue
        entries.append(text[start : match.start()])
        start = match.end()
    entries.append(text[start:])
    return [entry.strip() for entry in entries]


def _split_term(entry: str) -> tuple[str, str] | None:
    """A term entry's term and meaning, split at the first ``: `` outside a code span."""
    protected = _protected(entry, "code")
    for match in re.finditer(r": ", entry):
        if not any(a <= match.start() < b for a, b in protected):
            return entry[: match.start()].strip(), entry[match.end() :].strip()
    return None


def _span_atoms(span: str, where: str, problems: list[str]) -> list[str] | None:
    try:
        return math_symbols(span)
    except MathSymbolError as exc:
        problems.append(f"terms: {where}: {exc}")
        return None


def _item_terms(item: ReportItem, name: str) -> list[str]:
    """The Terms grammar and Symbol coverage of one item."""
    problems: list[str] = []
    labels = item.labels
    heads: list[str] = []
    used: list[str] = []
    for label in ("Key", "Panel", "Scope", "Equation"):
        for span in math_spans(labels.get(label, "")):
            used += _span_atoms(span, f"{name} {label}", problems) or []
    terms = labels.get("Terms")
    if terms is not None:
        if any(run.url for run in inline_runs(terms)):
            problems.append(
                f"terms: {name} Terms holds a link; put links in the title's link group"
            )
        entries = split_terms(terms)
        if len(entries) > _MAX_TERMS:
            problems.append(
                f"terms: {name} Terms has {len(entries)} entries; at most {_MAX_TERMS}"
            )
        for index, entry in enumerate(entries, start=1):
            where = f"{name} Terms entry {index}"
            if not entry:
                problems.append(f"terms: {where} is empty (a stray '; '?)")
                continue
            spans = math_spans(entry)
            first = _MATH_SPAN_RE.match(entry)
            if first:
                if not count_words(entry[first.end() :]):
                    problems.append(
                        f"terms: {where} gives a symbol but no meaning: {entry!r}"
                    )
                atoms = _span_atoms(spans[0], where, problems)
                if atoms == []:
                    problems.append(
                        f"terms: {where} defines no symbol: {spans[0]} has no atom"
                    )
                elif atoms:
                    heads.append(atoms[0])
                    used += atoms[1:]
                rest = spans[1:]
            else:
                split = _split_term(entry)
                if (
                    split is None
                    or "$" in split[0]
                    or any(run.url for run in inline_runs(split[0]))
                    or not split[0]
                    or not count_words(split[1])
                ):
                    problems.append(
                        f"terms: {where} is neither '$symbol$ meaning' nor "
                        f"'term: meaning': {entry!r}"
                    )
                else:
                    heads.append(split[0].lower())
                rest = spans
            for span in rest:
                used += _span_atoms(span, where, problems) or []
    for head in dict.fromkeys(h for h in heads if heads.count(h) > 1):
        problems.append(f"terms: {name} defines {head} twice")
    defined = set(heads)
    for atom in dict.fromkeys(used):
        if atom not in defined:
            problems.append(
                f"terms: {name} uses {atom} but its Terms line does not define it"
            )
    return problems


def _plain_symbols(where: str, text: str) -> list[str]:
    """Greek letters and Unicode sub- or superscripts outside math and code spans."""
    return [
        f"terms: {where} shows {char!r} (U+{ord(char):04X}) as plain text; write the "
        "symbol in $…$ and define it in Terms"
        for char in dict.fromkeys(_PLAIN_SYMBOL.findall(_outside_math(text)))
    ]


def _without_citation_years(text: str) -> str:
    """``text`` with the year of each ``et al.`` citation blanked (it is never traced)."""
    return _CITATION_YEAR.sub(lambda m: m.group(0).replace(m.group(1), " "), text)


class ReportItem(NamedTuple):
    """One parsed report item: its raw ``###`` text, its body lines and its labels."""

    title: str
    body: list[str]
    labels: dict[str, str]
    order: list[str]
    images: list[str]


class ParsedReport(NamedTuple):
    """A report split into its parts, with the grammar problems found while splitting."""

    title: str
    items: list[ReportItem]
    also: str | None
    bullets: list[str]
    problems: list[str]


def parse_report(report_md: str) -> ParsedReport:
    """Split ``report_md`` into its title, items, Also line and Next bullets.

    Grammar problems met while splitting are returned with the parts; :func:`lint_report`
    reports them and checks the rest.
    """
    text = report_md.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    problems: list[str] = []

    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    titles = [
        i
        for i, line in enumerate(lines)
        if line.startswith("## ") and line.strip() != "## Next"
    ]
    if first is None or first not in titles:
        problems.append("grammar: the report must start with one '## ' title line")
    if len(titles) != 1:
        problems.append(
            f"grammar: {len(titles)} '## ' title lines; exactly one is allowed"
        )
    next_rows = [i for i, line in enumerate(lines) if line.strip() == "## Next"]
    if not next_rows:
        problems.append("grammar: the '## Next' section is missing")
    end = next_rows[-1] if next_rows else len(lines)

    raw_items: list[tuple[str, list[str]]] = []
    also_text: str | None = None
    start = (titles[0] + 1) if titles else 0
    for line in lines[start:end]:
        if line.startswith("### "):
            if also_text is not None:
                problems.append(
                    f"grammar: item {line[4:].strip()!r} comes after the Also line"
                )
            raw_items.append((line[4:].strip(), []))
        elif line.startswith("**Also:**"):
            if also_text is not None:
                problems.append("grammar: only one '**Also:**' line is allowed")
            also_text = line[len("**Also:**") :].strip()
        elif not line.strip():
            continue
        elif also_text is not None or not raw_items:
            problems.append(
                f"grammar: unexpected line outside an item: {line.strip()!r}"
            )
        else:
            raw_items[-1][1].append(line)

    bullets: list[str] = []
    for line in lines[end + 1 :] if next_rows else []:
        if line.startswith("- "):
            bullets.append(line[2:])
        elif line.strip():
            problems.append(
                f"grammar: '## Next' holds a non-bullet line: {line.strip()!r}"
            )

    items: list[ReportItem] = []
    for title, body in raw_items:
        name = f"item {title!r}"
        labels: dict[str, str] = {}
        order: list[str] = []
        images: list[str] = []
        for line in body:
            match = _LABEL_LINE.match(line)
            if match:
                label = match.group(1).strip()
                if label == "Symbols":
                    problems.append(
                        f"grammar: {name} uses the retired '**Symbols:**' label; "
                        "write '**Terms:**'"
                    )
                    continue
                if label not in _LABELS:
                    problems.append(
                        f"grammar: {name} has an unknown label '**{label}:**'"
                    )
                    continue
                if label in order:
                    problems.append(f"grammar: {name} has a duplicate '**{label}:**'")
                order.append(label)
                labels[label] = line[match.end() :].strip()
            elif _IMAGE_LINE.match(line):
                images += report_image_refs(line)
            else:
                problems.append(
                    f"grammar: {name} has a line that is not a label, blank or image line "
                    f"(a wrapped label?): {line.strip()!r}"
                )
        items.append(ReportItem(title, body, labels, order, images))
    return ParsedReport(
        lines[titles[0]][3:].strip() if titles else "",
        items,
        also_text,
        bullets,
        problems,
    )


def _item_grammar(item: ReportItem, name: str) -> list[str]:
    problems: list[str] = []
    for required in _REQUIRED:
        if required not in item.labels:
            problems.append(f"grammar: {name} is missing '**{required}:**'")
    for label in item.order:
        if count_words(item.labels.get(label, "")) == 0:
            problems.append(
                f"grammar: {name} '**{label}:**' is empty; write it or drop it"
            )
    positions = [_LABELS.index(label) for label in item.order]
    if positions != sorted(positions):
        problems.append(
            f"grammar: {name} labels are out of order; use Key, Panel, Scope, Equation, "
            "Terms, then Why, Result, Conclusion, In plain terms, Defined"
        )
    if "Terms" not in item.labels:
        if "Equation" in item.labels:
            problems.append(
                f"grammar: {name} has '**Equation:**' without '**Terms:**'; the "
                "definitions slide needs both"
            )
        with_math = [
            label
            for label in ("Key", "Panel", "Scope", "Equation")
            if math_spans(item.labels.get(label, ""))
        ]
        if with_math:
            problems.append(
                f"grammar: {name} {with_math[0]} holds math but the item has no "
                "'**Terms:**' line defining its symbols"
            )
    if len(item.images) > 1:
        problems.append(
            f"grammar: {name} has {len(item.images)} image lines; at most one "
            "(a second figure is a second item)"
        )
    return problems


def _cap(problems: list[str], where: str, words: int, cap: int) -> None:
    if words > cap:
        problems.append(f"length: {where} has {words} words; at most {cap}")


def _item_lengths(item: ReportItem, name: str, claim: str) -> list[str]:
    problems: list[str] = []
    labels = item.labels
    _cap(problems, f"{name} title", count_words(claim), _MAX_TITLE_WORDS)
    _cap(problems, f"{name} Key", count_words(labels.get("Key", "")), _MAX_KEY_WORDS)
    if "Panel" in labels:
        parts = split_parts(labels["Panel"])
        if len(parts) > _MAX_PANEL_PARTS:
            problems.append(
                f"length: {name} Panel has {len(parts)} parts; at most {_MAX_PANEL_PARTS}"
            )
        for index, part in enumerate(parts, start=1):
            words = count_words(part)
            _cap(problems, f"{name} Panel part {index}", words, _MAX_PANEL_WORDS)
            if words < _MIN_PANEL_WORDS:
                problems.append(
                    f"length: {name} Panel part {index} has {words} words; at least "
                    f"{_MIN_PANEL_WORDS} (a full sentence)"
                )
    if "Terms" in labels:
        for index, entry in enumerate(split_terms(labels["Terms"]), start=1):
            _cap(
                problems,
                f"{name} Terms entry {index}",
                count_words(entry),
                _MAX_TERM_WORDS,
            )
    if "Scope" in labels:
        _cap(problems, f"{name} Scope", count_words(labels["Scope"]), _MAX_SCOPE_WORDS)
    total = 0
    for label in _SPOKEN:
        words = count_words(labels.get(label, ""))
        total += words
        _cap(problems, f"{name} {label}", words, _MAX_LABEL_WORDS)
    if total > _MAX_SPOKEN_WORDS:
        problems.append(
            f"length: {name} Why, Result and Conclusion have {total} words; "
            f"at most {_MAX_SPOKEN_WORDS}"
        )
    return problems


def _slide_lines(labels: Mapping[str, str]) -> list[tuple[str, str]]:
    """(label, text) of every slide label line, the Panel split into its parts."""
    lines: list[tuple[str, str]] = []
    for label in SLIDE_LABELS:
        if label not in labels:
            continue
        if label == "Panel":
            lines += [("Panel", part) for part in split_parts(labels[label])]
        else:
            lines.append((label, labels[label]))
    return lines


def _no_markup_symbols(where: str, text: str) -> list[str]:
    outside = _outside_math(text)
    if "_" in outside or "^" in outside:
        return [
            f"math: {where} shows '_' or '^' as text; write the symbol in $…$ "
            f"(for example $\\mathrm{{Re}}_P$): {text!r}"
        ]
    return []


def _item_math(item: ReportItem, name: str, claim: str) -> list[str]:
    problems: list[str] = []
    if _unescaped_dollars(item.title):
        problems.append(f"math: {name} title holds '$'; titles use words, not symbols")
    problems += _no_markup_symbols(f"{name} title", claim)
    for label in NOTES_LABELS:
        if label in item.labels and _unescaped_dollars(item.labels[label]):
            problems.append(
                f"math: {name} {label} holds '$'; the notes write symbols as text (Re_P)"
            )
    for label in SLIDE_LABELS:
        if label in item.labels and _unescaped_dollars(item.labels[label]) % 2:
            problems.append(f"math: {name} {label} has an unpaired '$'")
    for label, text in _slide_lines(item.labels):
        where = f"{name} {label}"
        problems += _no_markup_symbols(where, text)
        runs = inline_runs(text)
        if any(run.math for run in runs):
            if any(run.url for run in runs):
                problems.append(
                    f"math: {where} holds math and a link; a math line is drawn as an "
                    "image, so put links in the title's link group"
                )
            for run in runs:
                if run.italic and not _ITALIC_ON_MATH_LINE.fullmatch(run.text):
                    problems.append(
                        f"math: {where} italic {run.text!r} on a math line may hold only "
                        "letters, '.' and spaces"
                    )
        for span in math_spans(text):
            problems += [f"math: {where}: {p}" for p in check_math(span)]
    if "Equation" in item.labels:
        equation = item.labels["Equation"].strip()
        spans = math_spans(equation)
        if len(spans) != 1 or spans[0] != equation:
            problems.append(
                f"math: {name} Equation must be exactly one $…$ span: {equation!r}"
            )
    return problems


def _sign_problems(where: str, text: str) -> list[str]:
    """Signs a person reads that ``slide_numbers`` does not, and characters that draw nothing.

    A dash other than '-' or U+2212 before a digit, and any sign that :func:`unattached_signs`
    returns (refused by default: a sign split from its digit by spaces, invisible characters,
    markup, a math span's edge, a bracket or a command), reads as a minus to a person but not
    to ``slide_numbers``, so a slide could show a sign the notes do not. A dash between two
    numbers is a range and is fine. A format character (Unicode Cf) draws nothing, so it can
    hide a gap or reorder digits.
    """
    problems = [
        f"grammar: {where} holds the invisible character U+{ord(char):04X}, which the "
        "slide does not draw; remove it"
        for char in sorted(
            {char for char in text if unicodedata.category(char) == "Cf"}
        )
    ]
    # The rendered text between math spans, as segments; a code span is part of its segment
    # but no problem starts inside it.
    # Each segment is built from a list of pieces: `+=` on a string held in a list copies it.
    pieces: list[list[str]] = [[]]
    lengths = [0]
    code_spans: list[list[tuple[int, int]]] = [[]]
    for run in inline_runs(text):
        if run.math:
            pieces.append([])
            lengths.append(0)
            code_spans.append([])
            continue
        if run.code:
            code_spans[-1].append((lengths[-1], lengths[-1] + len(run.text)))
        pieces[-1].append(run.text)
        lengths[-1] += len(run.text)
    segments = ["".join(parts) for parts in pieces]
    for segment, spans in zip(segments, code_spans, strict=True):
        dashes = list(_AMBIGUOUS_DASH.finditer(segment))
        in_code = _in_spans([match.start() for match in dashes], spans)
        problems += [
            f"numbers: {where} has {match.group(0)!r} before a digit; write '-' "
            "or '\u2212' for a minus sign (a dash between two numbers is a range)"
            for match, code in zip(dashes, in_code, strict=True)
            if not code
        ]
    for sign, gap in unattached_signs(text):
        advice = (
            "write '-' or '\u2212' for a minus sign, touching the digit, as in $-1.2$"
            if sign not in "-+\N{MINUS SIGN}"
            else r"put the sign in the numerator, as in $\frac{-1}{2}$"
            if r"\frac" in gap
            else "write the sign touching the digit, as in $-1.2$, or put a subtraction "
            "inside one math span"
        )
        problems.append(
            f"numbers: {where} has the sign {sign!r} split from the digit after it by "
            f"{gap!r}, so the number is read without the sign; {advice}"
        )
    return problems


def _empty_link_problems(where: str, text: str) -> list[str]:
    """A Markdown link whose text is empty would vanish from the slide with its URL."""
    return [
        f"grammar: {where} has a link with empty text; give it words"
        for match in _INLINE.finditer(text)
        if match.group("ltext") is not None and not has_visible(match.group("ltext"))
    ]


def _link_problems(name: str, title: str, claim: str) -> list[str]:
    """A link in the claim is dropped from the slide; links go in the title's link group."""
    problems = _empty_link_problems(f"{name} title", title)
    if any(run.url for run in inline_runs(claim)):
        problems.append(
            f"grammar: {name} has a link in its claim; put it in the link group at the "
            "end of the title"
        )
    return problems


def _item_numbers(item: ReportItem, name: str, claim: str) -> list[str]:
    problems: list[str] = []
    labels = item.labels
    notes = set(slide_numbers(labels.get("Result", ""))) | set(
        slide_numbers(labels.get("Conclusion", ""))
    )
    traced = [("title", claim)]
    traced += [(label, labels.get(label, "")) for label in ("Key", "Panel", "Scope")]
    traced.append(("Terms", _MATH_SPAN_RE.sub(" ", labels.get("Terms", ""))))
    for label, text in traced:
        for number in slide_numbers(_without_citation_years(text)):
            if number not in notes:
                problems.append(
                    f"numbers: {name} {label} shows {number} but the Result and "
                    "Conclusion do not state it"
                )
    if (
        slide_numbers(_without_citation_years(claim))
        or slide_numbers(labels.get("Key", ""))
        or slide_numbers(labels.get("Panel", ""))
    ) and "Scope" not in labels:
        problems.append(
            f"content: {name} shows a number on the slide without a '**Scope:**' line"
        )
    slide = [labels.get(label, "") for label in ("Key", "Panel", "Scope")]
    shown = [*slide, labels.get("Equation", ""), labels.get("Terms", "")]
    if any(_SEED_METRIC.search(normalize_trigger(text)) for text in shown) and not any(
        seed_count_ok(text) for text in slide
    ):
        problems.append(
            f"content: {name} shows a surrogate metric on the slide without a seed count "
            "on the Key, Panel or Scope ('N seeds', N >= 5, or '(n seeds)')"
        )
    return problems


def _item_content(item: ReportItem, name: str) -> list[str]:
    problems: list[str] = []
    labels = item.labels
    result = trigger_text(labels.get("Result", ""))
    glossary = _GLOSSARY.search(result)
    if glossary and "In plain terms" not in labels:
        problems.append(
            f"content: {name} uses {glossary.group(1) or glossary.group(2)} in its "
            "Result without an '**In plain terms:**' line"
        )
    if "Defined" not in labels:
        for label in (
            "Key",
            "Panel",
            "Scope",
            "Equation",
            "Terms",
            "Result",
            "Conclusion",
            "In plain terms",
        ):
            term = _defined_trigger(normalize_trigger(labels.get(label, "")))
            if term:
                problems.append(
                    f"content: {name} {label} quotes an error or metric ({term!r}) "
                    "without a '**Defined:**' line"
                )
                break
    for label in ("Result", "Conclusion", "In plain terms"):
        value = labels.get(label, "")
        if _SEED_METRIC.search(normalize_trigger(value)) and not seed_count_ok(value):
            problems.append(
                f"content: {name} {label} quotes a surrogate metric without 'N seeds' "
                "(N >= 5) or '(n seeds)'"
            )
    return problems


def lint_report(report_md: str, spec: Mapping[str, Any]) -> list[str]:
    """Every way ``report_md`` breaks the report grammar and the mechanical content rules.

    Args:
        report_md: The report Markdown text.
        spec: The SPEC dict (``references``, ``excluded_prs``, ``figures`` and the optional
            ``no_figure``).

    Returns:
        One message per problem; empty when the report passes. Items are named by their
        ``###`` text.
    """
    text = report_md.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    report = parse_report(text)
    problems: list[str] = list(report.problems)

    if not report.items:
        problems.append("grammar: the report has no items")
    if len(report.items) > _MAX_ITEMS:
        problems.append(f"limit: {len(report.items)} items; at most {_MAX_ITEMS}")
    if len(report.bullets) > _MAX_NEXT:
        problems.append(
            f"limit: {len(report.bullets)} '## Next' bullets; at most {_MAX_NEXT}"
        )
    if not report.bullets and any(line.strip() == "## Next" for line in lines):
        problems.append("grammar: '## Next' has no bullets; add at least one")
    for row, line in enumerate(lines, start=1):
        for char in non_xml_chars(line):
            problems.append(
                f"grammar: line {row} holds the character U+{ord(char):04X}, which a "
                "slide cannot hold; remove it"
            )
    problems += non_xml_problems(spec, "spec")
    for index, bullet in enumerate(report.bullets, start=1):
        if count_words(bullet) == 0:
            problems.append(f"grammar: Next bullet {index} is empty")
        problems += _sign_problems(f"Next bullet {index}", bullet)
        problems += _empty_link_problems(f"Next bullet {index}", bullet)
        _cap(problems, f"Next bullet {index}", count_words(bullet), _MAX_NEXT_WORDS)
        if _unescaped_dollars(bullet):
            problems.append(f"math: Next bullet {index} holds '$'; write words")
        problems += _no_markup_symbols(f"Next bullet {index}", bullet)
        problems += _plain_symbols(f"Next bullet {index}", bullet)

    if report.also is not None:
        if not report.also:
            problems.append("length: the Also line is empty")
        else:
            parts = split_also(report.also)
            if len(parts) > _MAX_ALSO_PARTS:
                problems.append(
                    f"length: the Also line has {len(parts)} parts; "
                    f"at most {_MAX_ALSO_PARTS}"
                )
            for index, part in enumerate(parts, start=1):
                if count_words(part) == 0:
                    problems.append(f"length: Also part {index} is empty")
                problems += _sign_problems(f"Also part {index}", part)
                problems += _empty_link_problems(f"Also part {index}", part)
                _cap(problems, f"Also part {index}", count_words(part), _MAX_ALSO_WORDS)
                if _unescaped_dollars(part):
                    problems.append(f"math: Also part {index} holds '$'; write words")
                problems += _no_markup_symbols(f"Also part {index}", part)
                problems += _plain_symbols(f"Also part {index}", part)

    item_text: dict[str, str] = {}
    for item in report.items:
        name = f"item {item.title!r}"
        claim, _ = split_title(item.title)
        item_text[item.title] = "\n".join([f"### {item.title}", *item.body])
        if count_words(claim) == 0:
            problems.append(f"grammar: {name} has an empty claim; write one")
        problems += _item_grammar(item, name)
        problems += _item_lengths(item, name, claim)
        problems += _item_math(item, name, claim)
        problems += _item_numbers(item, name, claim)
        problems += _link_problems(name, item.title, claim)
        for label, value in item.labels.items():
            problems += _sign_problems(f"{name} {label}", value)
            problems += _empty_link_problems(f"{name} {label}", value)
        problems += _sign_problems(f"{name} title", claim)
        problems += _item_content(item, name)
        problems += _item_terms(item, name)
        problems += _plain_symbols(f"{name} title", claim)
        for label, line in _slide_lines(item.labels):
            problems += _plain_symbols(f"{name} {label}", line)

    problems += _raw_html_problems(lines)

    for ref in spec.get("references", []):
        url = ref.get("url")
        if not url:
            continue
        title = ref.get("item_title")
        if title not in item_text:
            problems.append(f"reference: item {title!r} for {url} is not in the report")
        elif url not in _link_targets(item_text[title]):
            problems.append(f"reference: item {title!r} does not link {url}")

    for pr in spec.get("excluded_prs", []):
        number = pr.get("number")
        if re.search(rf"/pull/{number}(?!\d)", text):
            problems.append(
                f"excluded: PR {number} ({pr.get('reason')}) is linked in the report"
            )

    scrubbed = re.sub(r"\]\([^)]*\)", "]()", text)
    scrubbed = re.sub(r"<https?://[^>]*>", "", scrubbed)
    for url in _URL.findall(scrubbed):
        problems.append(f"link: bare URL {url}; write it as [text](url) or <url>")

    keys = [_figure_key(ref) for ref in report_image_refs(text)]
    for key in sorted({k for k in keys if keys.count(k) > 1}):
        problems.append(f"figure: {key} is shown more than once")
    referenced = set(keys)
    known_files = {
        _figure_key(fig.get("file"))
        for fig in spec.get("figures", [])
        if fig.get("file")
    }
    for src in sorted(referenced - known_files):
        problems.append(f"figure: image {src} is not in the SPEC figures")
    for file in sorted(known_files - referenced):
        problems.append(f"figure: {file} is never shown in the report")
    problems += _no_figure_problems(report.items, spec.get("no_figure"))
    return problems


def _no_figure_problems(items: Sequence[ReportItem], no_figure: Any) -> list[str]:
    """The figure rule: every item has an image line or exactly one ``no_figure`` entry."""
    entries = no_figure if isinstance(no_figure, list) else []
    with_image = {item.title for item in items if item.images}
    titles = {item.title for item in items}
    problems: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, Mapping):
            problems.append(f"figure: no_figure entry {entry!r} is not an object")
            continue
        title = entry.get("item_title")
        reason = entry.get("reason")
        if title in seen:
            problems.append(f"figure: item {title!r} has two no_figure entries")
            continue
        seen.add(title)
        if title not in titles:
            problems.append(f"figure: no_figure entry {title!r} matches no item")
        elif title in with_image:
            problems.append(
                f"figure: no_figure entry {title!r} names an item that has an image line"
            )
        if not isinstance(reason, str) or not reason.strip():
            problems.append(f"figure: no_figure entry {title!r} has a blank reason")
    for item in items:
        if not item.images and item.title not in seen:
            problems.append(
                f"figure: item {item.title!r} has no image line and no no_figure entry; "
                "add a figure, or a SPEC no_figure entry giving the reason"
            )
    return problems


# ---------------------------------------------------------------------------
# Provenance metadata
# ---------------------------------------------------------------------------

_KINDS = ("merged_pr", "open_pr", "issue", "vault_commit", "run")
_URL_OPTIONAL = ("vault_commit", "run")
_SOURCE_REPOS = ("mosquito-cfd", "vault", "run-copy")
_REASONS = ("archive", "docs-only", "proposal")
_ORIGINS = {"reused": "visual", "generated": "automated"}
_SHA256 = re.compile(r"[0-9a-f]{64}")
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _need(mapping: Mapping[str, Any], key: str, where: str) -> Any:
    if not isinstance(mapping, Mapping) or key not in mapping:
        raise ValueError(f"{where}.{key}: missing")
    return mapping[key]


def _need_text(mapping: Mapping[str, Any], key: str, where: str) -> str:
    value = _need(mapping, key, where)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where}.{key}: must be non-blank text, got {value!r}")
    return value


def _need_sha(mapping: Mapping[str, Any], key: str, where: str) -> str:
    value = _need(mapping, key, where)
    if not is_full_commit_sha(value):
        raise ValueError(f"{where}.{key}: not a full 40-hex commit: {value!r}")
    return value


def _inside(folder: Path, rel: object, where: str) -> Path:
    if not isinstance(rel, str) or not rel.strip():
        raise ValueError(f"{where}: must be a relative path, got {rel!r}")
    if (
        Path(rel).is_absolute()
        or rel.startswith(("/", "\\"))
        or re.match(r"^[A-Za-z]:", rel)
    ):
        raise ValueError(
            f"{where}: {rel!r} is absolute; give a path inside the report folder"
        )
    target = (folder / rel).resolve()
    if folder not in target.parents:
        raise ValueError(f"{where}: {rel!r} points outside the report folder")
    return target


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


NOT_INSTALLED = "not installed"
NODE_VERSION_TIMEOUT_S = 10


def font_version_string(records: Iterable[Any]) -> str:
    """The font's version (name ID 5) from its ``name`` table records.

    The Windows English record (3, 1, 0x409, 5) is read as UTF-16BE; without it, the Mac Roman
    record (1, 0, 0, 5) as Latin-1. Each record has ``platformID``, ``platEncID``, ``langID``,
    ``nameID`` and ``string`` (bytes), as fontTools' name records do.
    """
    found: dict[tuple[int, int, int], bytes] = {}
    for record in records:
        if record.nameID == 5:
            found[(record.platformID, record.platEncID, record.langID)] = record.string
    if (3, 1, 0x409) in found:
        return found[(3, 1, 0x409)].decode("utf-16-be")
    if (1, 0, 0) in found:
        return found[(1, 0, 0)].decode("latin-1")
    return NOT_INSTALLED


class _NameRecord(NamedTuple):
    platformID: int  # noqa: N815 (the OpenType field names)
    platEncID: int  # noqa: N815
    langID: int  # noqa: N815
    nameID: int  # noqa: N815
    string: bytes


def _name_records(data: bytes) -> list[_NameRecord]:
    """The records of an sfnt font's ``name`` table (OpenType spec, 'name' table, format 0/1)."""
    num_tables = struct.unpack_from(">H", data, 4)[0]
    for i in range(num_tables):
        tag, _, offset, _ = struct.unpack_from(">4sIII", data, 12 + 16 * i)
        if tag == b"name":
            break
    else:
        return []
    _, count, storage = struct.unpack_from(">HHH", data, offset)
    records = []
    for j in range(count):
        platform_id, encoding, language, name_id, length, start = struct.unpack_from(
            ">HHHHHH", data, offset + 6 + 12 * j
        )
        begin = offset + storage + start
        records.append(
            _NameRecord(
                platform_id, encoding, language, name_id, data[begin : begin + length]
            )
        )
    return records


def _text_font_version() -> str:
    """The version string of the file ``REPORT_TEXT_FONT`` resolves to, or ``not installed``."""
    from matplotlib import font_manager

    try:
        path = Path(
            font_manager.findfont(
                font_manager.FontProperties(family=REPORT_TEXT_FONT),
                fallback_to_default=False,
            )
        )
    except ValueError:
        return NOT_INSTALLED
    if not path.name.lower().startswith(REPORT_TEXT_FONT_FILE):
        return NOT_INSTALLED
    try:
        return font_version_string(_name_records(path.read_bytes()))
    except (OSError, struct.error, UnicodeDecodeError):
        return NOT_INSTALLED


def _node_version() -> str:
    """``node --version``, or ``not installed`` when node is missing, fails or times out."""
    node = shutil.which("node")
    if node is None:
        return NOT_INSTALLED
    try:
        proc = subprocess.run(
            [node, "--version"],
            capture_output=True,
            text=True,
            timeout=NODE_VERSION_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError):
        return NOT_INSTALLED
    version = (proc.stdout or "").strip()
    return version if proc.returncode == 0 and version else NOT_INSTALLED


def _helper_package_version(helper_dir: Path | None, name: str) -> str:
    """The ``version`` in the helper's ``node_modules/<name>/package.json``."""
    if helper_dir is None:
        return NOT_INSTALLED
    path = Path(helper_dir) / "node_modules" / name / "package.json"
    try:
        version = json.loads(path.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError, AttributeError):
        return NOT_INSTALLED
    return version if isinstance(version, str) and version else NOT_INSTALLED


_TOOL_VERSION_KEYS = (
    "python",
    "matplotlib",
    "freetype",
    "pillow",
    "zlib",
    "platform",
    "text_font",
    "node",
    "pptxgenjs",
    "jszip",
)


def _tool_versions(
    helper_dir: Path | None = None, *, node_version: str | None = None
) -> dict[str, str]:
    """The versions the figure, math-image and deck bytes depend on (Report Provenance).

    ``node_version`` is what ``deck`` already read from ``node --version``; without it,
    ``node --version`` is run here.
    """
    import platform
    import zlib

    import matplotlib
    import PIL
    from matplotlib import ft2font

    return {
        "python": platform.python_version(),
        "matplotlib": matplotlib.__version__,
        "freetype": ft2font.__freetype_version__,
        "pillow": PIL.__version__,
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "platform": platform.platform(),
        "text_font": _text_font_version(),
        "node": _node_version() if node_version is None else node_version,
        "pptxgenjs": _helper_package_version(helper_dir, "pptxgenjs"),
        "jszip": _helper_package_version(helper_dir, "jszip"),
    }


_OUTPUT_FILES = ("report.md", "deck.json", "make_deck.js", "report.pptx")


def _plan_images(plan: Any) -> list[str]:
    """Every ``image`` path the plan names, in document order."""
    found: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            image = value.get("image")
            if isinstance(image, str):
                found.append(image)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(plan)
    return found


def _outputs(root: Path) -> dict[str, dict[str, str]]:
    """The sha256 of the report, the plan, the week's script, the deck and the plan's images."""
    outputs = {}
    for name in _OUTPUT_FILES:
        path = root / name
        if not path.is_file():
            raise ValueError(f"outputs: {name} is missing from {root}")
        outputs[name] = {"sha256": _sha256(path)}
    try:
        plan = json.loads((root / "deck.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"outputs: deck.json is not readable JSON: {exc}") from exc
    for image in _plan_images(plan):
        path = _inside(root, image, f"outputs: plan image {image}")
        if not path.is_file():
            raise ValueError(f"outputs: plan image {image} is missing from {root}")
        outputs[path.relative_to(root).as_posix()] = {"sha256": _sha256(path)}
    return outputs


# ---------------------------------------------------------------------------
# The build stamp: what `deck` built, and with which tools (Report Provenance Metadata)
# ---------------------------------------------------------------------------

BUILD_STAMP = "build.json"
# The tools a built deck needs; a stamp may not record any of them as not installed.
DECK_TOOL_KEYS = ("text_font", "node", "pptxgenjs", "jszip")
_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


def _stamp_files(root: Path) -> dict[str, str]:
    """``{path: sha256}`` of the outputs, every plan image and every plan item's figure."""
    files = {name: entry["sha256"] for name, entry in _outputs(root).items()}
    plan = json.loads((root / "deck.json").read_text(encoding="utf-8"))
    items = plan.get("items", []) if isinstance(plan, dict) else []
    for item in items:
        figure = item.get("figure") if isinstance(item, dict) else None
        if isinstance(figure, dict) and isinstance(figure.get("file"), str):
            path = _inside(
                root, figure["file"], f"build stamp: figure {figure['file']}"
            )
            if not path.is_file():
                raise ValueError(f"build stamp: figure {figure['file']} is missing")
            files[path.relative_to(root).as_posix()] = _sha256(path)
    return files


def spec_sha256(spec: Mapping[str, Any]) -> str:
    """The sha256 of ``spec`` as canonical JSON: sorted keys, no spaces, UTF-8."""
    text = json.dumps(spec, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_build_stamp(
    folder: Path | str,
    *,
    tool_versions: Mapping[str, str],
    deck_style: Mapping[str, Any],
    spec: Mapping[str, Any],
    mosquito_cfd: Mapping[str, Any],
) -> Path:
    """Write ``FOLDER/build.json`` after a deck build (Report Provenance Metadata).

    It records the sha256 of ``report.md``, ``deck.json``, ``make_deck.js``,
    ``report.pptx``, every plan image and every plan figure as they are now, with the tool
    versions and helper state the build used, the canonical sha256 of the SPEC it was built
    from (:func:`spec_sha256`) and the mosquito-cfd ``commit`` and ``dirty`` state that built
    it. ``metadata`` checks every file, the SPEC and the mosquito-cfd state against it.
    """
    root = Path(folder).resolve()
    stamp = {
        "schema_version": 1,
        "files": _stamp_files(root),
        "tool_versions": dict(tool_versions),
        "deck_style": dict(deck_style),
        "spec_sha256": spec_sha256(spec),
        "mosquito_cfd": dict(mosquito_cfd),
    }
    path = root / BUILD_STAMP
    _write_atomic(path, json.dumps(stamp, sort_keys=True, indent=2) + "\n")
    return path


def _check_build_stamp(root: Path, deck_style: Mapping[str, Any]) -> dict[str, Any]:
    """Read ``build.json`` and check it against the folder now; return the stamp.

    The SPEC and mosquito-cfd state it records are checked by :func:`_check_build_inputs`.

    Raises:
        ValueError: the stamp is missing or malformed; a stamped file was changed, added or
            removed since the build; a deck tool is ``not installed``; or the helper state
            ``deck_style`` (now) differs from the build's.
    """
    where = BUILD_STAMP
    again = "run deck again to rebuild the deck"
    try:
        stamp = json.loads((root / BUILD_STAMP).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(
            f"{where}: missing from {root}; {again} (only a built deck can be recorded)"
        ) from exc
    except (OSError, ValueError) as exc:
        raise ValueError(f"{where}: not readable JSON: {exc}") from exc
    if not isinstance(stamp, dict) or stamp.get("schema_version") != 1:
        raise ValueError(f"{where}: not a schema_version 1 object")
    files = stamp.get("files")
    if not isinstance(files, dict) or not all(
        isinstance(v, str) and _SHA256_HEX.fullmatch(v) for v in files.values()
    ):
        raise ValueError(f"{where}: files must map each path to a sha256")
    now = _stamp_files(root)
    for name in sorted(set(files) | set(now)):
        if name not in files:
            raise ValueError(f"{where}: {name} is not in the build; {again}")
        if name not in now:
            raise ValueError(f"{where}: {name} was built but is gone; {again}")
        if files[name] != now[name]:
            raise ValueError(f"{where}: {name} changed after the build; {again}")
    tools = stamp.get("tool_versions")
    keys = set(_TOOL_VERSION_KEYS)
    if not isinstance(tools, dict) or set(tools) != keys:
        raise ValueError(
            f"{where}: tool_versions must have exactly the keys {sorted(keys)}"
        )
    for key in sorted(keys):
        if not isinstance(tools[key], str) or not tools[key]:
            raise ValueError(f"{where}: tool_versions.{key} must be a non-empty string")
    for key in DECK_TOOL_KEYS:
        if tools[key] == NOT_INSTALLED:
            raise ValueError(
                f"{where}: tool_versions.{key} is {NOT_INSTALLED}, but a deck was built"
            )
    built = _check_deck_style(stamp.get("deck_style"))
    if built != dict(deck_style):
        raise ValueError(
            f"deck_style: the helper is now {dict(deck_style)}, but {where} records "
            f"{built}; {again}"
        )
    return stamp


def _check_build_inputs(
    stamp: Mapping[str, Any], spec: Mapping[str, Any], mosquito_cfd: Mapping[str, Any]
) -> None:
    """The SPEC and mosquito-cfd state now must be those the deck was built from."""
    where = BUILD_STAMP
    again = "run deck again to rebuild the deck"
    built_spec = stamp.get("spec_sha256")
    if not isinstance(built_spec, str) or not _SHA256_HEX.fullmatch(built_spec):
        raise ValueError(f"{where}: spec_sha256 must be a sha256")
    built = stamp.get("mosquito_cfd")
    if (
        not isinstance(built, Mapping)
        or set(built) != {"commit", "dirty"}
        or not is_full_commit_sha(built.get("commit"))
        or not isinstance(built.get("dirty"), bool)
    ):
        raise ValueError(
            f"{where}: mosquito_cfd must be {{commit: a full commit, dirty: a bool}}"
        )
    if spec_sha256(spec) != built_spec:
        raise ValueError(
            f"{where}: the spec differs from the one the deck was built from; {again}"
        )
    if dict(built) != dict(mosquito_cfd):
        raise ValueError(
            f"{where}: mosquito_cfd is now {dict(mosquito_cfd)}, but the deck was built "
            f"at {dict(built)}; {again}"
        )


def _check_deck_style(deck_style: Any) -> dict[str, Any]:
    """The helper state ``deck_style_state`` returned (Report Provenance Metadata)."""
    where = "deck_style"
    if not isinstance(deck_style, Mapping):
        raise ValueError(f"{where}: must be an object, got {deck_style!r}")
    path = _need_text(deck_style, "path", where)
    if "\\" in path or path.startswith("/") or re.match(r"^[A-Za-z]:", path):
        raise ValueError(f"{where}.path: {path!r} must be relative to its repo, with /")
    commit = _need(deck_style, "commit", where)
    if commit is not None and not is_full_commit_sha(commit):
        raise ValueError(f"{where}.commit: neither null nor a full commit: {commit!r}")
    dirty = _need(deck_style, "dirty", where)
    if not isinstance(dirty, bool):
        raise ValueError(f"{where}.dirty: must be a bool, got {dirty!r}")
    if commit is None and not dirty:
        raise ValueError(f"{where}: a helper with no commit cannot be clean")
    lock = _need(deck_style, "package_lock_sha256", where)
    if lock is not None and not (isinstance(lock, str) and _SHA256.fullmatch(lock)):
        raise ValueError(f"{where}.package_lock_sha256: not a sha256: {lock!r}")
    return {"path": path, "commit": commit, "dirty": dirty, "package_lock_sha256": lock}


def _check_repos(repos: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    checked = {}
    for name in ("mosquito_cfd", "vault"):
        entry = _need(repos, name, "repos")
        commit = _need_sha(entry, "commit", f"repos.{name}")
        dirty = _need(entry, "dirty", f"repos.{name}")
        if not isinstance(dirty, bool):
            raise ValueError(f"repos.{name}.dirty: must be a bool, got {dirty!r}")
        checked[name] = {"commit": commit, "dirty": dirty}
    return checked


def _check_run_copy(source: Any, at: str, folder: Path) -> None:
    """A run-copy source: ``runs/<name>`` in the folder, whose bytes match ``sha256``."""
    path = _need_text(source, "path", at)
    parts = path.split("/")
    if (
        "\\" in path
        or len(parts) != 2
        or parts[0] != "runs"
        or parts[1] in ("", ".", "..")
    ):
        raise ValueError(
            f"{at}.path: {path!r} must be runs/<name> inside the report folder"
        )
    digest = _need(source, "sha256", at)
    if not (isinstance(digest, str) and _SHA256.fullmatch(digest)):
        raise ValueError(f"{at}.sha256: not a sha256: {digest!r}")
    _need_text(source, "location", at)
    target = folder / "runs" / parts[1]
    if not target.is_file():
        raise ValueError(f"{at}.path: {path} does not exist in the report folder")
    if _sha256(target) != digest:
        raise ValueError(f"{at}.sha256: does not match {path}")


def _check_reference(ref: Any, index: int, folder: Path) -> dict[str, Any]:
    where = f"references[{index}]"
    title = _need_text(ref, "item_title", where)
    where = f"references[{index}] ({title!r})"
    kind = _need(ref, "kind", where)
    if kind not in _KINDS:
        raise ValueError(f"{where}.kind: {kind!r} is not one of {_KINDS}")
    _need_text(ref, "ref", where)
    if kind not in _URL_OPTIONAL:
        _need_text(ref, "url", where)
    sources = _need(ref, "sources", where)
    if not isinstance(sources, list) or not sources:
        raise ValueError(f"{where}.sources: must be a non-empty list")
    for j, source in enumerate(sources):
        at = f"{where}.sources[{j}]"
        repo = _need(source, "repo", at)
        if repo not in _SOURCE_REPOS:
            raise ValueError(f"{at}.repo: {repo!r} is not one of {_SOURCE_REPOS}")
        if repo == "run-copy":
            _check_run_copy(source, at, folder)
            continue
        _need_text(source, "path", at)
        _need_sha(source, "commit", at)
    return dict(ref)


def _check_excluded(pr: Any, index: int) -> dict[str, Any]:
    where = f"excluded_prs[{index}]"
    number = _need(pr, "number", where)
    if not isinstance(number, int) or isinstance(number, bool):
        raise ValueError(f"{where}.number: must be an int, got {number!r}")
    _need_text(pr, "title", where)
    _need_text(pr, "url", where)
    reason = _need(pr, "reason", where)
    if reason not in _REASONS:
        raise ValueError(f"{where}.reason: {reason!r} is not one of {_REASONS}")
    return dict(pr)


def _check_no_figure(no_figure: Any) -> list[dict[str, Any]]:
    if not isinstance(no_figure, list):
        raise ValueError(f"spec.no_figure: must be a list, got {no_figure!r}")
    seen: set[str] = set()
    checked = []
    for index, entry in enumerate(no_figure):
        where = f"no_figure[{index}]"
        if not isinstance(entry, Mapping):
            raise ValueError(f"{where}: must be an object, got {entry!r}")
        title = _need_text(entry, "item_title", where)
        _need_text(entry, "reason", f"{where} ({title!r})")
        if title in seen:
            raise ValueError(f"{where}: a second entry for item {title!r}")
        seen.add(title)
        checked.append(dict(entry))
    return checked


def _check_figure(
    fig: Any, index: int, folder: Path, repos: dict[str, Any], main_commit: str
) -> dict[str, Any]:
    where = f"figures[{index}]"
    file = _need(fig, "file", where)
    where = f"figures[{index}] ({file})"
    target = _inside(folder, file, f"{where}.file")
    if not target.is_file():
        raise ValueError(f"{where}.file: {file} does not exist in the report folder")
    caption = _need(fig, "caption", where)
    if not isinstance(caption, str) or not caption.strip():
        raise ValueError(f"{where}.caption: blank caption for {file}")
    if _need(fig, "sha256", where) != _sha256(target):
        raise ValueError(f"{where}.sha256: does not match {file}")
    dpi = _need(fig, "dpi", where)
    _, real_dpi = _png_width_and_dpi(target.read_bytes(), file)
    if dpi != real_dpi:
        raise ValueError(f"{where}.dpi: {dpi!r} but the PNG's pHYs says {real_dpi}")
    origin = _need(fig, "origin", where)
    if origin not in _ORIGINS:
        raise ValueError(f"{where}.origin: {origin!r} is not one of {tuple(_ORIGINS)}")
    label_check = _need(fig, "label_check", where)
    if label_check != _ORIGINS[origin]:
        raise ValueError(
            f"{where}.label_check: {label_check!r}; a {origin} figure is {_ORIGINS[origin]!r}"
        )
    provisional = fig.get("provisional_pr")
    if provisional is not None:
        if not isinstance(provisional, int) or isinstance(provisional, bool):
            raise ValueError(
                f"{where}.provisional_pr: must be an int, got {provisional!r}"
            )
        prefix = f"Provisional (unmerged PR #{provisional}):"
        if not caption.startswith(prefix):
            raise ValueError(
                f"{where}.caption: a provisional figure must start {prefix!r}"
            )
    if origin == "reused":
        source_repo = _need(fig, "source_repo", where)
        if source_repo != "mosquito-cfd":
            raise ValueError(
                f"{where}.source_repo: {source_repo!r}; only 'mosquito-cfd'"
            )
        _need_text(fig, "source_path", where)
        source_commit = _need_sha(fig, "source_commit", where)
        if provisional is None:
            ours = repos["mosquito_cfd"]["commit"]
            if source_commit != ours:
                raise ValueError(
                    f"{where}.source_commit: {file} is not from the mosquito-cfd commit {ours}"
                )
            if ours != main_commit:
                raise ValueError(
                    f"{where}: {file} is reused from {ours}, which is not origin/main "
                    f"({main_commit}); regenerate it or mark it provisional"
                )
    else:
        script = _need(fig, "script", where)
        script_path = _inside(folder, script, f"{where}.script")
        if not script_path.is_file():
            raise ValueError(
                f"{where}.script: {script} does not exist in the report folder"
            )
        if _need(fig, "script_sha256", where) != _sha256(script_path):
            raise ValueError(f"{where}.script_sha256: does not match {script}")
        inputs = _need(fig, "inputs", where)
        if not isinstance(inputs, list):
            raise ValueError(f"{where}.inputs: must be a list")
        for j, item in enumerate(inputs):
            path = _need_text(item, "path", f"{where}.inputs[{j}]")
            commit, digest = item.get("commit"), item.get("sha256")
            if commit is not None and not is_full_commit_sha(commit):
                raise ValueError(
                    f"{where}.inputs[{j}] ({path}).commit: not a full commit"
                )
            if digest is not None and not (
                isinstance(digest, str) and _SHA256.fullmatch(digest)
            ):
                raise ValueError(f"{where}.inputs[{j}] ({path}).sha256: not a sha256")
            if commit is None and digest is None:
                raise ValueError(
                    f"{where}.inputs[{j}]: {file} input {path} has neither a commit nor a sha256"
                )
    return dict(fig)


def build_metadata(
    folder: Path | str,
    spec: Mapping[str, Any],
    *,
    now: datetime,
    repos: Mapping[str, Any],
    main_commit: str,
    deck_style: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate ``spec`` against the report folder and write ``metadata.json``.

    Args:
        folder: The report folder, named for the meeting day.
        spec: The SPEC dict (``report_date``, ``references``, ``excluded_prs``, ``figures``
            and the optional ``no_figure``).
        now: The aware generation time.
        repos: ``{"mosquito_cfd": {...}, "vault": {...}}`` with ``commit`` and ``dirty``.
        main_commit: The full commit of mosquito-cfd ``origin/main``.
        deck_style: The helper state now, from :func:`deck_style_state`; it must equal the
            state ``build.json`` recorded when ``deck`` built the deck.

    Returns:
        The metadata written (sorted keys, LF, trailing newline, UTF-8). It records the
        sha256 of the report, the plan, ``make_deck.js``, the deck and every plan image under
        ``outputs``; the helper state under ``deck_style``; and under ``tool_versions`` the
        versions the figure, math-image and deck bytes depend on, as ``build.json``
        recorded them when the deck was built.

    Raises:
        ValueError: any missing or malformed field, naming the field and figure or reference,
            or a missing output file or plan image; or a ``build.json`` that is missing,
            malformed or out of step with the folder (see :func:`write_build_stamp`).
    """
    root = Path(folder).resolve()
    report_date = _need(spec, "report_date", "spec")
    if not isinstance(report_date, str) or not _ISO_DATE.fullmatch(report_date):
        raise ValueError(f"spec.report_date: {report_date!r} is not YYYY-MM-DD")
    day = date.fromisoformat(report_date)
    if root.name != report_date:
        raise ValueError(
            f"spec.report_date: {report_date} but the report folder is named {root.name}"
        )
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now: must be an aware datetime")
    if not is_full_commit_sha(main_commit):
        raise ValueError(f"main_commit: not a full commit: {main_commit!r}")
    checked_repos = _check_repos(repos)
    checked_style = _check_deck_style(deck_style)
    stamp = _check_build_stamp(root, checked_style)
    _check_build_inputs(stamp, spec, checked_repos["mosquito_cfd"])
    window = report_window(root.parent, day)
    references = [
        _check_reference(r, i, root)
        for i, r in enumerate(_need(spec, "references", "spec"))
    ]
    excluded = [
        _check_excluded(p, i) for i, p in enumerate(_need(spec, "excluded_prs", "spec"))
    ]
    figures = [
        _check_figure(f, i, root, checked_repos, main_commit)
        for i, f in enumerate(_need(spec, "figures", "spec"))
    ]
    no_figure = _check_no_figure(spec.get("no_figure", []))
    meta = {
        "schema_version": 1,
        "report_date": report_date,
        "window": {
            "start": window.start.isoformat(),
            "end": window.end.isoformat(),
            "start_source": window.start_source,
        },
        "generated_at": now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repos": checked_repos,
        "tool_versions": dict(stamp["tool_versions"]),
        "outputs": _outputs(root),
        "deck_style": checked_style,
        "references": references,
        "excluded_prs": excluded,
        "figures": figures,
        "no_figure": no_figure,
    }
    text = json.dumps(meta, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    _write_atomic(root / "metadata.json", text)
    return json.loads(text)


def _write_atomic(path: Path, text: str) -> None:
    """Write ``text`` (UTF-8, LF) to ``path`` via a temporary file and ``os.replace``."""
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


# ---------------------------------------------------------------------------
# Report folders and repository state (used by scripts/weekly_report.py)
# ---------------------------------------------------------------------------

_DRAFT_FILES = ("report.md", "report.pptx", "deck.json", "metadata.json", BUILD_STAMP)
_DRAFT_DIRS = ("figures", "scripts", "deck", "runs")
_NEW_DIRS = ("figures", "scripts", "deck")
GITATTRIBUTES = b"* -text\n"


def date_folder_tracked(reports_dir: Path | str, name: str) -> bool:
    """Whether git knows the report folder ``name`` (in the index or in HEAD).

    Pathspecs are relative to ``reports_dir``. A folder outside any repository is untracked; with
    an unborn HEAD only the index is checked.

    Raises:
        RuntimeError: a git listing failed.
    """
    path = Path(reports_dir)
    state = repo_head_state(path)
    if state == "no_repo":
        return False
    index = _run_git(path, "ls-files", "-z", "--", name)
    if index.returncode != 0:
        raise RuntimeError(f"git ls-files failed for {path}: {_stderr(index)}")
    if index.stdout.strip(b"\0"):
        return True
    if state == "unborn":
        return False
    tree = _run_git(path, "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", name)
    if tree.returncode != 0:
        raise RuntimeError(f"git ls-tree failed for {path}: {_stderr(tree)}")
    return bool(tree.stdout.strip(b"\0"))


def init_report_folder(
    reports_dir: Path | str, report_date: date, *, overwrite_draft: bool = False
) -> tuple[Path, ReportWindow, list[str]]:
    """Create ``reports_dir/<date>/{figures,scripts,deck}`` and ``.gitattributes``.

    A folder git already tracks is never touched. An untracked draft is cleared only with
    ``overwrite_draft``: its ``report.md``, ``report.pptx``, ``deck.json`` and
    ``metadata.json`` and the contents of ``figures/``, ``scripts/``, ``deck/`` and ``runs/``
    are deleted, and ``.gitattributes`` is rewritten; any other file is kept and returned.

    Returns:
        ``(folder, window, kept)``, where ``kept`` lists the other files left in place.

    Raises:
        ValueError: the folder is tracked, or is a draft and ``overwrite_draft`` is false.
    """
    root = Path(reports_dir)
    window = report_window(root, report_date)
    name = report_date.isoformat()
    folder = root / name
    kept: list[str] = []
    # Checked whether or not the folder is on disk: a committed report deleted from the
    # working tree is still in HEAD, and is not recreated as a draft.
    if date_folder_tracked(root, name):
        raise ValueError(
            f"report folder {folder} is tracked in git; a committed report is never "
            "overwritten"
        )
    if folder.exists():
        if not overwrite_draft:
            raise ValueError(
                f"draft report folder {folder} exists; pass --overwrite-draft (after the user "
                "confirms) to clear it"
            )
        for entry in sorted(folder.rglob("*")):
            rel = entry.relative_to(folder)
            if entry.is_dir():
                continue
            if rel.parts[0] in _DRAFT_DIRS or (
                len(rel.parts) == 1 and rel.name in _DRAFT_FILES
            ):
                entry.unlink()
            elif rel.as_posix() == ".gitattributes":
                continue  # rewritten below
            else:
                kept.append(rel.as_posix())
        for sub in _DRAFT_DIRS:
            target = folder / sub
            if target.is_dir():
                for child in sorted(target.rglob("*"), reverse=True):
                    if child.is_dir():
                        child.rmdir()
    for sub in _NEW_DIRS:
        (folder / sub).mkdir(parents=True, exist_ok=True)
    (folder / ".gitattributes").write_bytes(GITATTRIBUTES)
    return folder, window, kept


def vault_state(
    folder: Path | str, helper_dir: Path | str | None = None
) -> dict[str, Any]:
    """HEAD commit and tracked-change state of the repository holding ``folder``.

    ``dirty`` counts tracked changes outside ``folder`` and outside ``helper_dir`` (which has
    its own ``dirty``, :func:`deck_style_state`) only; untracked files are ignored.

    Raises:
        RuntimeError: ``folder`` is not in a repository, or the repository has no commits.
    """
    path = Path(folder)
    top = _run_git(path, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise RuntimeError(f"report folder {path} is not inside a git repository")
    root = Path(top.stdout.decode("utf-8", "surrogateescape").strip())
    head = _run_git(root, "rev-parse", "--verify", "-q", "HEAD")
    if head.returncode != 0:
        raise RuntimeError(f"vault {root} has an unborn HEAD (no commits yet)")
    prefix = _run_git(path, "rev-parse", "--show-prefix")
    rel = prefix.stdout.decode("utf-8", "surrogateescape").strip().rstrip("/")
    args = ["status", "--porcelain", "--untracked-files=no", "--", "."]
    if rel:
        args.append(f":(exclude){rel}")
    if helper_dir is not None:
        helper = Path(helper_dir).resolve()
        if helper.is_relative_to(root.resolve()) and helper != root.resolve():
            args.append(f":(exclude){helper.relative_to(root.resolve()).as_posix()}")
    status = _run_git(root, *args)
    if status.returncode != 0:
        raise RuntimeError(f"git status failed for vault {root}: {_stderr(status)}")
    return {
        "commit": head.stdout.decode().strip(),
        "dirty": bool(status.stdout.strip()),
    }


def deck_style_state(helper_dir: Path | str) -> dict[str, Any]:
    """The vault deck helper's state for ``metadata.json`` (Report Provenance Metadata).

    Returns:
        ``path`` (relative to its repo root, with ``/``), ``commit`` (the last commit touching
        the folder, or ``None``), ``dirty`` (tracked changes or untracked, not ignored, files;
        always true without a commit) and ``package_lock_sha256`` (or ``None``).

    Raises:
        RuntimeError: ``helper_dir`` is not in a git repository, or git fails.
    """
    helper = Path(helper_dir).resolve()
    top = _run_git(helper, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise RuntimeError(
            f"deck-style helper {helper} is not in a git repository: {_stderr(top)}"
        )
    root = Path(top.stdout.decode("utf-8", "surrogateescape").strip()).resolve()
    rel = helper.relative_to(root).as_posix() if helper != root else "."
    lock = helper / "package-lock.json"
    state: dict[str, Any] = {
        "path": rel,
        "commit": None,
        "dirty": True,
        "package_lock_sha256": _sha256(lock) if lock.is_file() else None,
    }
    if repo_head_state(root) == "unborn":
        return state
    log = _run_git(root, "log", "-1", "--format=%H", "--", rel)
    if log.returncode != 0:
        raise RuntimeError(f"git log failed for helper {helper}: {_stderr(log)}")
    commit = log.stdout.decode().strip()
    if not commit:
        return state
    status = _run_git(root, "status", "--porcelain", "--untracked-files=all", "--", rel)
    if status.returncode != 0:
        raise RuntimeError(f"git status failed for helper {helper}: {_stderr(status)}")
    state["commit"] = commit
    state["dirty"] = bool(status.stdout.strip())
    return state


def mosquito_state(repo: Path | str) -> tuple[dict[str, Any], str]:
    """``({"commit", "dirty"}, origin/main commit)`` for the mosquito-cfd checkout ``repo``.

    Raises:
        RuntimeError: git provenance is unavailable, ``dirty`` is not a bool, or ``origin/main``
            is missing.
    """
    from mosquito_cfd.benchmarks import metadata as bench_metadata

    path = Path(repo)
    info = bench_metadata.get_git_info(path)
    if "error" in info:
        raise RuntimeError(
            f"git provenance unavailable for repo {path}: {info['error']}"
        )
    commit, dirty = info.get("commit"), info.get("dirty")
    if not is_full_commit_sha(commit) or not isinstance(dirty, bool):
        raise RuntimeError(
            f"git provenance for repo {path} lacks a full commit and a bool dirty: {info!r}"
        )
    main = _run_git(path, "rev-parse", "--verify", "-q", "origin/main^{commit}")
    if main.returncode != 0:
        raise RuntimeError(
            f"origin/main is missing in repo {path}; run git fetch origin"
        )
    return {"commit": commit, "dirty": dirty}, main.stdout.decode().strip()
