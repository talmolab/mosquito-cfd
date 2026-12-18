"""The ``/weekly-report`` slide plan (OpenSpec ``add-weekly-report-command``).

``report.md`` is the checked source. This module turns it into what the vault's deck helper
(``deck-style/house_style.js``) draws, so everything that decides what a slide says is tested
here:

- :func:`build_plan` / :func:`write_plan`: the slide plan ``deck.json`` (Slide Plan): one item
  slide per item with its claim, PR links, key, panel, scope and figure; a definitions slide
  before it with the equation and the Terms entries; a title slide and a closing slide; the
  lines each slide reveals one click at a time; and the speaker notes of every slide (Deck
  Speaker Notes);
- :func:`render_math_line` / :func:`write_math_images`: each slide line that holds math,
  rendered whole to a transparent PNG with Calibri words and Computer Modern math (Math Lines);
- :func:`write_week_script`: the week's ``make_deck.js``, which calls the helper on the plan.
- :func:`compare_deck`: the plan against what PowerPoint read back from the deck (House Style
  Deck), through ``scripts/weekly_report_deck_check.ps1``.

matplotlib is imported only inside the functions that draw.
"""

from __future__ import annotations

import contextlib
import copy
import json
import os
import re
import shutil
import stat
import struct
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from mosquito_cfd import weekly_report as wr

# 3: the plan carries a `layout` block, which the helper checks against its own constants.
PLAN_SCHEMA_VERSION = 3
# The deck's one text font (the report's REPORT_TEXT_FONT; tests swap that one, not this).
DECK_FONT = "Calibri"
MATH_DPI = 300
# The pad savefig adds on each side of a math image (bbox_inches="tight").
MATH_PAD_IN = 0.04
# The widths a math line wraps to (House Style Deck): the side panel beside a figure, and the
# full content width for the scope line and for an item without a figure.
PANEL_WIDTH_IN = 2.95
WIDE_WIDTH_IN = 9.2
# The width of a Terms entry's box on the definitions slide; an entry must fit on one line.
TERMS_WIDTH_IN = 8.8
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_ROLES = ("key", "panel", "scope", "equation", "term")


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------


def _resolve_figure(folder: Path, ref: str) -> Path:
    """The PNG inside ``folder`` that ``ref`` (already percent-decoded) names."""
    if _SCHEME.match(ref) or ref.startswith(("/", "\\", "//")):
        raise ValueError(
            f"image {ref!r} is not a relative path inside the report folder"
        )
    root = folder.resolve()
    target = (root / ref).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"image {ref!r} points outside the report folder")
    if not target.is_file():
        raise FileNotFoundError(f"image {ref!r} not found at {target}")
    with target.open("rb") as handle:
        head = handle.read(24)
    if not head.startswith(_PNG_MAGIC):
        raise ValueError(f"image {ref!r} is not a PNG")
    return target


def _png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        head = handle.read(24)
    width, height = struct.unpack(">II", head[16:24])
    return width, height


# ---------------------------------------------------------------------------
# Lines and runs
# ---------------------------------------------------------------------------


def _runs(text: str) -> list[dict[str, Any]]:
    """The inline runs of a line, merged where adjacent runs have the same kind.

    A run is ``{"text"}`` plus ``"url"``, ``"italic": true`` or ``"math": true`` where they
    apply; a math run keeps its dollars, so it never merges with plain text.
    """
    merged: list[dict[str, Any]] = []
    for run in wr.inline_runs(text):
        entry: dict[str, Any] = {"text": run.text}
        if run.url:
            entry["url"] = run.url
        if run.italic:
            entry["italic"] = True
        if run.math:
            entry["math"] = True
        same_kind = merged and {k: v for k, v in merged[-1].items() if k != "text"} == {
            k: v for k, v in entry.items() if k != "text"
        }
        if same_kind:
            merged[-1]["text"] += entry["text"]
        else:
            merged.append(entry)
    return merged


def _line(text: str, image: str | None) -> dict[str, Any]:
    return {"source": wr.render_inline(text), "runs": _runs(text), "image": image}


def _image_name(number: int, role: str, part: int | None = None) -> str:
    suffix = f"{role}-{part}" if part is not None else role
    return f"deck/{number}-{suffix}.png"


def _has_math(text: str) -> bool:
    return bool(wr.math_spans(text))


# ---------------------------------------------------------------------------
# Notes (Deck Speaker Notes)
# ---------------------------------------------------------------------------


def _note_text(text: str) -> str:
    """Plain text for the notes: a link as ``text (url)``, an autolink as its URL."""
    out = []
    for run in wr.inline_runs(text):
        if run.url and run.text != run.url:
            out.append(f"{run.text} ({run.url})")
        else:
            out.append(run.text)
    return "".join(out)


def _blocks(*blocks: tuple[str, Sequence[str]]) -> str:
    return "\n\n".join(
        "\n".join([heading, *lines]) for heading, lines in blocks if lines
    )


def _title_notes(
    claims: Sequence[str], spec: Mapping[str, Any], window: wr.ReportWindow
) -> str:
    say = [
        f"This covers {window.start} to {window.end}, Pacific time. Work on the meeting "
        "day itself goes in next week's report."
    ]
    say += [f"{i}. {claim}" for i, claim in enumerate(claims, 1)]
    excluded = [
        f"#{pr.get('number')} {pr.get('title')}: {pr.get('reason')}, {pr.get('url')}"
        for pr in spec.get("excluded_prs", [])
    ] or ["None."]
    return _blocks(("WHAT TO SAY", say), ("EXCLUDED PRS", excluded))


def _source_line(ref: Mapping[str, Any]) -> str:
    head = f"{ref.get('kind')} {ref.get('ref')}"
    if ref.get("url"):
        return f"{head}: {ref['url']}"
    parts = []
    for source in ref.get("sources", []):
        repo = source.get("repo")
        if repo == "vault":
            parts.append(f"vault @ {source.get('commit')}")
        elif repo == "run-copy":
            parts.append(
                f"run copy {source.get('path')} sha256 {source.get('sha256')}, "
                f"from {source.get('location')}"
            )
        else:
            parts.append(f"{repo} {source.get('path')} @ {source.get('commit')}")
    return f"{head}: " + "; ".join(parts)


def _figure_details(figure: Mapping[str, Any]) -> list[str]:
    details = [
        str(figure.get("caption", "")),
        f"file: {figure.get('file')}",
        f"origin: {figure.get('origin')}",
        f"sha256: {figure.get('sha256')}",
    ]
    if figure.get("origin") == "generated":
        details.append(f"script: {figure.get('script')}")
        for source in figure.get("inputs", []):
            name = Path(str(source.get("path", ""))).name
            pin = source.get("commit") or source.get("sha256")
            details.append(f"input: {name} {pin}")
    else:
        details.append(
            f"source: {figure.get('source_path')} @ {figure.get('source_commit')}"
        )
        if figure.get("provisional_pr") is not None:
            details.append(f"provisional_pr {figure['provisional_pr']}")
    return details


def _item_notes(
    item: wr.ReportItem,
    spec: Mapping[str, Any],
    figure: Mapping[str, Any] | None,
    no_figure: str | None,
) -> str:
    labels = item.labels
    say = [
        f"{i}. {label}: {_note_text(labels.get(label, ''))}"
        for i, label in enumerate(("Why", "Result", "Conclusion"), 1)
    ]
    blocks: list[tuple[str, Sequence[str]]] = [("WHAT TO SAY", say)]
    if "In plain terms" in labels:
        blocks.append(("IN PLAIN TERMS", [_note_text(labels["In plain terms"])]))
    if "Defined" in labels:
        blocks.append(("THE ERROR, DEFINED", [_note_text(labels["Defined"])]))
    if no_figure is not None:
        blocks.append(("NO FIGURE", [no_figure]))
    if figure is not None:
        blocks.append(("DETAILS IF ASKED", _figure_details(figure)))
    sources = [
        _source_line(ref)
        for ref in spec.get("references", [])
        if ref.get("item_title") == item.title
    ]
    blocks.append(("SOURCES", sources or ["None listed."]))
    return _blocks(*blocks)


def _definitions_notes(terms: Sequence[str], equation: str | None) -> str:
    say = ["Each click adds one term. Read each symbol and its meaning aloud."]
    numbered = [
        f"{i}. {wr.render_inline(term).replace('$', '')}"
        for i, term in enumerate(terms, 1)
    ]
    blocks: list[tuple[str, Sequence[str]]] = [
        ("WHAT TO SAY", say),
        ("TERMS", numbered),
    ]
    if equation is not None:
        blocks.append(("EQUATION", [wr.render_inline(equation).replace("$", "")]))
    return _blocks(*blocks)


def _closing_notes(
    parts: Sequence[str], bullets: Sequence[str], also: str | None
) -> str:
    say: list[str] = []
    if parts:
        say.append("Also:")
        say += [f"{i}. {_note_text(part)}" for i, part in enumerate(parts, 1)]
    say.append("Next:")
    say += [f"{i}. {_note_text(bullet)}" for i, bullet in enumerate(bullets, 1)]
    links = [
        f"{run.text}: {run.url}" for run in wr.inline_runs(also or "") if run.url
    ] or ["None."]
    return _blocks(("WHAT TO SAY", say), ("SOURCES", links))


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------


def meeting_date(day) -> str:
    """``D Month YYYY`` with English month names, independent of locale."""
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def _figure_entry(
    folder: Path, item: wr.ReportItem, spec: Mapping[str, Any]
) -> tuple[dict[str, Any] | None, Mapping[str, Any] | None]:
    if not item.images:
        return None, None
    ref = item.images[0]
    target = _resolve_figure(folder, ref)
    width, height = _png_size(target)
    key = wr._figure_key(ref)
    figure = next(
        (
            f
            for f in spec.get("figures", [])
            if wr._figure_key(f.get("file", "")) == key
        ),
        {},
    )
    rel = target.relative_to(folder.resolve()).as_posix()
    entry = {
        "file": rel,
        "width_px": width,
        "height_px": height,
        "alt": str(figure.get("caption", "")),
    }
    return entry, figure


def build_plan(
    folder: Path | str, spec: Mapping[str, Any], *, window: wr.ReportWindow
) -> dict[str, Any]:
    """The slide plan for the report in ``folder`` (Slide Plan).

    Args:
        folder: The report folder, holding ``report.md`` and ``figures/``.
        spec: The SPEC dict.
        window: The report window (the CLI computes it; the builder never runs git).

    Returns:
        The plan as a dict, ready for :func:`write_plan`.

    Raises:
        ValueError: the report fails the lint (every problem listed), or an image line names a
            remote, absolute, escaping or non-PNG path.
        FileNotFoundError: an image line names a missing file.
    """
    folder = Path(folder)
    text = wr._read_report(folder / "report.md")
    problems = wr.lint_report(text, spec)
    if problems:
        raise ValueError("report.md fails the lint:\n- " + "\n- ".join(problems))
    report = wr.parse_report(text)

    no_figure = {
        entry.get("item_title"): entry.get("reason")
        for entry in spec.get("no_figure", [])
        if isinstance(entry, Mapping)
    }
    items: list[dict[str, Any]] = []
    claims: list[str] = []
    for number, item in enumerate(report.items, 1):
        labels = item.labels
        claim, links = wr.split_title(item.title)
        claim_text = wr.render_inline(claim)
        claims.append(claim_text)

        def line(
            label: str, role: str, part: int | None = None, text: str = ""
        ) -> dict:
            value = text if part is not None else labels[label]
            image = _image_name(number, role, part) if _has_math(value) else None
            return _line(value, image)

        panel = [
            line("Panel", "panel", index, part)
            for index, part in enumerate(wr.split_parts(labels.get("Panel", "")), 1)
            if "Panel" in labels
        ]
        figure_entry, figure = _figure_entry(folder, item, spec)
        reason = no_figure.get(item.title) if figure_entry is None else None
        definitions = None
        if "Terms" in labels:
            terms = wr.split_terms(labels["Terms"])
            definitions = {
                "equation": line("Equation", "equation")
                if "Equation" in labels
                else None,
                "terms": [
                    line("Terms", "term", index, entry)
                    for index, entry in enumerate(terms, 1)
                ],
                "builds": [f"term-{index}" for index in range(1, len(terms) + 1)],
                "notes": _definitions_notes(terms, labels.get("Equation")),
            }
        items.append(
            {
                "claim": claim_text,
                "links": [{"text": t, "url": u} for t, u in links],
                "key": line("Key", "key"),
                "panel": panel,
                "scope": line("Scope", "scope") if "Scope" in labels else None,
                "figure": figure_entry,
                "no_figure": reason,
                "definitions": definitions,
                "builds": ["key"] + [f"panel-{k}" for k in range(1, len(panel) + 1)],
                "notes": _item_notes(
                    item, spec, figure if figure_entry else None, reason
                ),
            }
        )

    parts = wr.split_also(report.also) if report.also else []
    from datetime import date as _date

    day = _date.fromisoformat(str(spec.get("report_date")))
    plan = {
        "schema_version": PLAN_SCHEMA_VERSION,
        "report_date": day.isoformat(),
        "style": copy.deepcopy(wr.ROLE_STYLE),
        "layout": _layout(),
        "title_slide": {
            "date": meeting_date(day),
            "notes": _title_notes(claims, spec, window),
        },
        "items": items,
        "closing": {
            "also": [_line(part, None) for part in parts],
            "next": [_line(bullet, None) for bullet in report.bullets],
            "builds": [f"also-{k}" for k in range(1, len(parts) + 1)]
            + [f"next-{k}" for k in range(1, len(report.bullets) + 1)],
            "notes": _closing_notes(parts, report.bullets, report.also),
        },
    }
    # A last refusal: the lint should already have caught these, but a string a slide
    # cannot hold gives a pptx that is not well formed, so a lint gap must be an error.
    problems = wr.non_xml_problems(plan, "deck.json")
    if problems:
        raise ValueError(
            "the plan holds characters a slide cannot hold:\n- " + "\n- ".join(problems)
        )
    return plan


def _layout() -> dict[str, Any]:
    """The layout values the helper must share with this module, read when called."""
    return {
        "math_dpi": MATH_DPI,
        "math_pad_in": MATH_PAD_IN,
        "panel_width_in": PANEL_WIDTH_IN,
        "wide_width_in": WIDE_WIDTH_IN,
        "terms_width_in": TERMS_WIDTH_IN,
        "build_seconds": BUILD_SECONDS,
        "definitions_title": DEFINITIONS_TITLE,
        "project_title": PROJECT_TITLE,
        "closing_title": CLOSING_TITLE,
        "text_font": DECK_FONT,
    }


def plan_json(plan: Mapping[str, Any]) -> str:
    """The plan as ``deck.json`` text: sorted keys, 2-space indent, UTF-8, trailing newline."""
    return json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_plan(
    folder: Path | str, spec: Mapping[str, Any], *, window: wr.ReportWindow
) -> Path:
    """Build the plan and write ``folder/deck.json`` atomically; return its path."""
    folder = Path(folder)
    return save_plan(folder, build_plan(folder, spec, window=window))


def save_plan(folder: Path | str, plan: Mapping[str, Any]) -> Path:
    """Write ``plan`` to ``folder/deck.json`` atomically; return its path."""
    target = Path(folder) / "deck.json"
    _write_bytes_atomic(target, plan_json(plan).encode("utf-8"))
    return target


# ---------------------------------------------------------------------------
# Math lines (Math Lines)
# ---------------------------------------------------------------------------


def _run_tokens(runs: Sequence[Mapping[str, Any]]) -> list[str]:
    r"""The line as matplotlib words.

    Plain text is split at spaces with ``$`` escaped; a math run stays whole and joins the
    word it touches; an italic run becomes ``\mathit{…}`` with its spaces kept as ``\ ``.
    """
    tokens: list[str] = []
    current = ""
    for run in runs:
        text = run["text"]
        if run.get("math"):
            current += text
        elif run.get("italic"):
            current += "$\\mathit{" + text.replace(" ", "\\ ") + "}$"
        else:
            for piece in re.split(r"(\s+)", text):
                if not piece:
                    continue
                if piece.isspace():
                    if current:
                        tokens.append(current)
                    current = ""
                else:
                    current += piece.replace("$", "\\$")
    if current:
        tokens.append(current)
    return tokens


def _mathtext_source(line: str | Sequence[Mapping[str, Any]]) -> str:
    r"""The line as one matplotlib string, from its Markdown text or its plan runs.

    Plain text has its ``$`` escaped, math is kept, and ``*italic*`` becomes
    ``\mathit{…}`` with its spaces kept as ``\ ``.
    """
    runs = _runs(line) if isinstance(line, str) else line
    pieces: list[str] = []
    for run in runs:
        if run.get("math"):
            pieces.append(run["text"])
        elif run.get("italic"):
            pieces.append("$\\mathit{" + run["text"].replace(" ", "\\ ") + "}$")
        else:
            pieces.append(run["text"].replace("$", "\\$"))
    return "".join(pieces)


def _wrapped(artist, tokens: Sequence[str], renderer, max_width_in: float) -> str:
    """Join ``tokens`` with spaces, breaking lines so each fits in ``max_width_in``."""
    lines: list[str] = []
    current: list[str] = []
    for token in tokens:
        artist.set_text(" ".join([*current, token]))
        width_in = artist.get_window_extent(renderer=renderer).width / artist.figure.dpi
        if current and width_in > max_width_in:
            lines.append(" ".join(current))
            current = [token]
        else:
            current.append(token)
    if current:
        lines.append(" ".join(current))
    return "\n".join(lines)


@contextlib.contextmanager
def _laid_out(runs: Sequence[Mapping[str, Any]], role: str, max_width_in: float):
    """Lay a line out, wrapped to ``max_width_in``; yield ``(figure, artist)``.

    The checks of :func:`render_math_line` run first: the role, the word font and the glyphs.
    """
    if role not in wr.ROLE_STYLE:
        raise ValueError(
            f"unknown slide line role {role!r}; one of {', '.join(_ROLES)}"
        )
    style = wr.ROLE_STYLE[role]
    import matplotlib
    from matplotlib import font_manager
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    source = _mathtext_source(runs)
    wr._register_bundled_fonts("cm*.ttf", "STIX*.ttf")
    weight = "bold" if style["bold"] else "normal"
    with matplotlib.rc_context():
        # From matplotlib's own defaults, so a matplotlibrc cannot change the image.
        matplotlib.rcdefaults()
        matplotlib.rcParams.update(
            {"font.family": [wr.REPORT_TEXT_FONT], "mathtext.fontset": "cm"}
        )
        fig = Figure(figsize=(0.5, 0.5), dpi=MATH_DPI)
        canvas = FigureCanvasAgg(fig)
        artist = fig.text(
            0,
            0,
            source,
            fontsize=style["pt"],
            color=style["color"],
            fontweight=weight,
        )
        props = artist.get_fontproperties()
        try:
            resolved = Path(font_manager.findfont(props, fallback_to_default=False))
        except ValueError as exc:
            raise ValueError(
                f"the slide text font {wr.REPORT_TEXT_FONT} is not installed: {exc}"
            ) from exc
        if not resolved.name.lower().startswith(wr.REPORT_TEXT_FONT_FILE):
            raise ValueError(
                f"slide line {source!r} would be drawn in {resolved.name}, not "
                f"{wr.REPORT_TEXT_FONT}"
            )
        # Check the glyphs before measuring anything: matplotlib caches text metrics, so a
        # missing glyph warns only the first time a string is laid out.
        problems = wr._draw_and_collect_glyphs(fig)
        if problems:
            raise ValueError(
                f"slide line {source!r}: "
                + "; ".join(p.removeprefix("figure: ") for p in problems)
            )
        renderer = canvas.get_renderer()
        inner = max_width_in - 2 * MATH_PAD_IN
        artist.set_text(_wrapped(artist, _run_tokens(runs), renderer, inner))
        width_in = artist.get_window_extent(renderer=renderer).width / fig.dpi
        if width_in > inner:
            raise ValueError(
                f"slide line {source!r} is {width_in + 2 * MATH_PAD_IN:.2f} in wide after "
                f"wrapping, wider than its {max_width_in} in box; a math span cannot "
                "wrap, so shorten or split it"
            )
        yield fig, artist


def line_count(
    line: str | Sequence[Mapping[str, Any]], *, role: str, max_width_in: float
) -> int:
    """How many lines ``line`` takes when wrapped to ``max_width_in`` (nothing is written)."""
    runs = _runs(line) if isinstance(line, str) else list(line)
    with _laid_out(runs, role, max_width_in) as (_, artist):
        return artist.get_text().count("\n") + 1


def render_math_line(
    line: str | Sequence[Mapping[str, Any]],
    path: Path | str,
    *,
    role: str,
    max_width_in: float = WIDE_WIDTH_IN,
) -> Path:
    """Render a whole slide line, words and math, to a transparent PNG (Math Lines).

    ``line`` is the label's Markdown text or its plan runs. Words are set in
    ``REPORT_TEXT_FONT`` (read when called), bold when the role is bold; math in Computer
    Modern; size and colour from ``ROLE_STYLE``. A line wider than ``max_width_in`` wraps
    between words, so the deck helper never shrinks it. 300 dpi, tight box.

    Raises:
        ValueError: an unknown role, a word font that does not resolve to
            ``REPORT_TEXT_FONT_FILE`` (so a machine without Calibri refuses rather than
            falling back), or a missing glyph. Nothing is written.
    """
    runs = _runs(line) if isinstance(line, str) else list(line)
    target = Path(path)
    with _laid_out(runs, role, max_width_in) as (fig, _):
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".png", dir=target.parent
        )
        os.close(fd)
        try:
            fig.savefig(
                tmp,
                format="png",
                dpi=MATH_DPI,
                bbox_inches="tight",
                pad_inches=MATH_PAD_IN,
                transparent=True,
                metadata={"Software": None},
            )
            os.replace(tmp, target)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
    return target


def _plan_lines(plan: Mapping[str, Any]):
    """(role, width, line) of every slide line in the plan's items, in slide order.

    A key or panel line wraps at ``PANEL_WIDTH_IN`` beside a figure and at ``WIDE_WIDTH_IN``
    otherwise; the scope line and the equation at ``WIDE_WIDTH_IN``; a Terms entry at
    ``TERMS_WIDTH_IN``.
    """
    for _, role, width, line in _item_lines(plan):
        yield role, width, line


def _item_lines(plan: Mapping[str, Any]):
    """(item, role, width, line) of every slide line, as :func:`_plan_lines` gives them."""
    for item in plan.get("items", []):
        side = PANEL_WIDTH_IN if item.get("figure") else WIDE_WIDTH_IN
        definitions = item.get("definitions") or {}
        if definitions.get("equation") is not None:
            yield item, "equation", WIDE_WIDTH_IN, definitions["equation"]
        for term in definitions.get("terms", []):
            yield item, "term", TERMS_WIDTH_IN, term
        yield item, "key", side, item["key"]
        for part in item.get("panel", []):
            yield item, "panel", side, part
        if item.get("scope") is not None:
            yield item, "scope", WIDE_WIDTH_IN, item["scope"]


def _check_terms_fit(plan: Mapping[str, Any]) -> None:
    """Every Terms entry, with or without math, fits on one line of its box."""
    for item in plan.get("items", []):
        definitions = item.get("definitions") or {}
        for index, term in enumerate(definitions.get("terms", []), 1):
            lines = line_count(term["runs"], role="term", max_width_in=TERMS_WIDTH_IN)
            if lines > 1:
                raise ValueError(
                    f"item {item.get('claim')!r} Terms entry {index} wraps to {lines} "
                    f"lines at {TERMS_WIDTH_IN} in; the definitions slide has one line "
                    f"per entry, so shorten it: {term.get('source')!r}"
                )


def write_math_images(folder: Path | str, plan: Mapping[str, Any]) -> list[Path]:
    """Render every plan line with an ``image`` to that path (Math Lines).

    Every Terms entry is measured first, and one that would wrap raises before anything is
    written. Every image is then rendered into a temporary ``folder/.deck-*/``; only when all
    have rendered is ``folder/deck/`` created if needed and the swap made (:func:`_swap_images`):
    its ``*.png`` files (only those) moved aside, the new images moved in and the old ones
    removed, so a line that no longer holds math leaves no stale image. Any failure leaves
    ``deck/`` as it was. Each line wraps at the width
    :func:`_plan_lines` gives it; a line wider than that raises, naming its item.
    """
    folder = Path(folder)
    _check_terms_fit(plan)
    staging = Path(tempfile.mkdtemp(prefix=".deck-", dir=folder))
    try:
        images: list[str] = []
        for item, role, width, line in _item_lines(plan):
            if not line.get("image"):
                continue
            try:
                render_math_line(
                    line["runs"],
                    staging / Path(line["image"]).name,
                    role=role,
                    max_width_in=width,
                )
            except ValueError as exc:
                raise ValueError(f"item {item.get('claim')!r}: {exc}") from exc
            images.append(line["image"])
        deck_dir = folder / "deck"
        deck_dir.mkdir(exist_ok=True)
        return _swap_images(folder, deck_dir, staging, images)
    finally:
        _remove_tree(staging)


def _remove_tree(path: Path) -> None:
    """Remove ``path`` and everything in it, read-only files included; never raise."""

    def writable_then_retry(func, target, _exc_info) -> None:
        with contextlib.suppress(OSError):
            os.chmod(target, stat.S_IWRITE)
            func(target)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=writable_then_retry)
    else:  # onerror is deprecated from 3.12; its third argument differs but is unused
        shutil.rmtree(path, onerror=writable_then_retry)
    with contextlib.suppress(OSError):
        shutil.rmtree(path)


def _swap_images(
    folder: Path, deck_dir: Path, staging: Path, images: Sequence[str]
) -> list[Path]:
    """Move ``deck_dir``'s old PNGs aside, the staged ``images`` in, and drop the old ones.

    Renames, not deletions, so a read-only old image does not stop the swap half way. On any
    failure the new images are removed and each old one is moved back on its own. A new image
    that cannot be removed (and that no old image replaced) is named as left in ``deck_dir``;
    an old image that cannot be put back is named with the aside folder, which is then kept.
    Either way the error raised is an OSError whose message says so (the CLI prints only the
    message); an interrupt keeps its type and carries that text as a note.
    """
    aside = Path(tempfile.mkdtemp(prefix=".deck-old-", dir=folder))
    moved: list[tuple[Path, Path]] = []
    written: list[Path] = []
    try:
        for stale in sorted(deck_dir.glob("*.png")):
            os.replace(stale, aside / stale.name)
            moved.append((aside / stale.name, stale))
        for image in images:
            target = folder / image
            os.replace(staging / Path(image).name, target)
            written.append(target)
    except BaseException as exc:
        left: dict[Path, str] = {}
        for target in written:
            try:
                target.unlink(missing_ok=True)
            except OSError as error:
                left[target] = f"{target.name}: {error}"
        stranded: list[str] = []
        for kept, original in moved:
            try:
                os.replace(kept, original)
            except OSError as error:
                stranded.append(f"{original.name}: {error}")
            else:
                left.pop(original, None)  # the old image replaced the stuck new one
        notes: list[str] = []
        if left:
            notes.append(
                f"new images could not be removed from {deck_dir} "
                f"({'; '.join(left.values())})"
            )
        if stranded:
            notes.append(
                f"the old images could not all be put back ({'; '.join(stranded)}); "
                f"they are in {aside}"
            )
        else:
            _remove_tree(aside)
        if notes:
            message = "; ".join(notes)
            if isinstance(exc, Exception):
                raise OSError(f"{exc}; {message}") from exc
            exc.add_note(message)
        raise
    _remove_tree(aside)
    return written


# ---------------------------------------------------------------------------
# The week's script
# ---------------------------------------------------------------------------


def week_script(folder: Path | str, helper_dir: Path | str) -> str:
    """The text of ``make_deck.js`` for ``folder``, calling the helper in ``helper_dir``."""
    helper = Path(helper_dir).resolve() / "house_style.js"
    try:
        rel = os.path.relpath(helper, Path(folder).resolve()).replace(os.sep, "/")
        require = f"path.join(__dirname, {json.dumps(rel)})"
    except ValueError:  # another drive: no relative path exists
        require = json.dumps(helper.as_posix())
    return (
        "// The week's deck, built from deck.json by the vault helper. Written once by\n"
        "// `weekly_report.py deck`, never overwritten. To add a one-off slide after the\n"
        "// plan's, write it in extraSlides with the helper's blocks, for example\n"
        '// blocks.contentSlide(pres, "A one-off slide").\n'
        'const path = require("path");\n'
        f"const {{ buildWeeklyDeck }} = require({require});\n"
        "Promise.resolve(\n"
        "  buildWeeklyDeck(\n"
        '    path.join(__dirname, "deck.json"),\n'
        '    process.argv[2] || path.join(__dirname, "report.pptx"),\n'
        "    {\n"
        "      extraSlides: (pres, blocks) => {},\n"
        "    },\n"
        "  ),\n"
        ").catch((error) => {\n"
        "  console.error(error && error.stack ? error.stack : String(error));\n"
        "  process.exit(1);\n"
        "});\n"
    )


_WEEK_REQUIRE = re.compile(
    r"\{\s*buildWeeklyDeck\s*\}\s*=\s*require\(\s*"
    r'(?:path\.join\(\s*__dirname\s*,\s*(?P<rel>"(?:[^"\\]|\\.)*")\s*\)'
    r'|(?P<abs>"(?:[^"\\]|\\.)*"))\s*\)'
)


def week_script_helper(text: str, folder: Path | str) -> Path | None:
    """The resolved ``house_style.js`` that a ``make_deck.js`` takes ``buildWeeklyDeck`` from.

    Reads the two forms ``week_script`` writes: ``require(path.join(__dirname, "<rel>"))``,
    relative to ``folder``, and ``require("<absolute path>")``. Gives ``None`` when there is
    no such require, more than one, or one whose path is not a JSON string of either form.
    """
    found = list(_WEEK_REQUIRE.finditer(text))
    if len(found) != 1:
        return None
    match = found[0]
    try:
        if match.group("rel") is not None:
            return (Path(folder).resolve() / json.loads(match.group("rel"))).resolve()
        target = Path(json.loads(match.group("abs")))
    except ValueError:
        return None
    return target.resolve() if target.is_absolute() else None


def write_week_script(folder: Path | str, helper_dir: Path | str) -> Path:
    """Write ``folder/make_deck.js`` if it is missing; never overwrite it."""
    target = Path(folder) / "make_deck.js"
    if not target.exists():
        _write_bytes_atomic(target, week_script(folder, helper_dir).encode("ascii"))
    return target


# ---------------------------------------------------------------------------
# Deck check (House Style Deck)
# ---------------------------------------------------------------------------

FADE_EFFECT = 10  # msoAnimEffectFade
BUILD_SECONDS = 0.3
BUILD_TOLERANCE_S = 0.01
DEFINITIONS_TITLE = "Terms and symbols"
# The title slide's and the closing slide's titles; the plan's layout block carries them so
# the helper draws exactly these.
PROJECT_TITLE = "Physics surrogates for flapping-wing CFD"
CLOSING_TITLE = "Also this week, and next"
_BUILD_KEYS = ("shape", "click", "entrance", "effect", "duration")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _is_strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _text_row_ok(row: Any) -> bool:
    return (
        isinstance(row, dict)
        and isinstance(row.get("name"), str)
        and isinstance(row.get("text"), str)
    )


def _build_row_ok(row: Any) -> bool:
    return (
        isinstance(row, dict)
        and all(key in row for key in _BUILD_KEYS)
        and isinstance(row["shape"], str)
        and isinstance(row["click"], bool)
        and isinstance(row["entrance"], bool)
        and _is_int(row["effect"])
        and _is_number(row["duration"])
    )


# What each observed key must be, and how a problem describes it.
_OBSERVED_KEYS: dict[str, tuple[Any, str]] = {
    "title": (lambda v: isinstance(v, str), "a string"),
    "hyperlinks": (_is_strings, "a list of strings"),
    "pictures": (_is_int, "an integer"),
    "notes": (lambda v: isinstance(v, str), "a string"),
    "fonts": (_is_strings, "a list of strings"),
    "builds": (
        lambda v: isinstance(v, list) and all(_build_row_ok(r) for r in v),
        "a list of {shape, click, entrance, effect, duration} rows of the right types",
    ),
    "texts": (
        lambda v: isinstance(v, list) and all(_text_row_ok(r) for r in v),
        "a list of {name, text} rows of strings",
    ),
}


def _line_urls(lines: Sequence[Mapping[str, Any] | None]) -> list[str]:
    return [
        run["url"] for line in lines if line for run in line["runs"] if run.get("url")
    ]


def _image_count(lines: Sequence[Mapping[str, Any] | None]) -> int:
    return sum(1 for line in lines if line and line.get("image"))


def _named_texts(
    named: Sequence[tuple[str, Mapping[str, Any] | None]],
) -> list[tuple[str, str]]:
    """``(shape name, text)`` of each plan line drawn as text; image lines are pictures."""
    return [
        (name, "".join(run["text"] for run in line["runs"]))
        for name, line in named
        if line and not line.get("image")
    ]


def _numbered(prefix: str, lines: Sequence[Any]) -> list[tuple[str, Any]]:
    return [(f"{prefix}-{index}", line) for index, line in enumerate(lines, start=1)]


def _expected_slides(plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One entry per plan slide; a key set to ``None`` is not checked on that slide."""
    date = plan["report_date"]
    slides: list[dict[str, Any]] = [
        {
            "title": PROJECT_TITLE,
            "hyperlinks": [],
            "pictures": 0,
            "builds": [],
            "notes": plan["title_slide"]["notes"],
            "texts": [("byline", plan["title_slide"]["date"])],
        }
    ]

    def footer() -> tuple[str, str]:
        # The check script reports only the footer's first and last fields (page, date).
        return ("footer", f"{len(slides)} | {date}")

    for item in plan["items"]:
        links = [link["url"] for link in item["links"]]
        link_text = [("links", "   ".join(link["text"] for link in item["links"]))]
        link_text = link_text if item["links"] else []
        definitions = item["definitions"]
        if definitions:
            slides.append(
                {
                    "title": DEFINITIONS_TITLE,
                    "hyperlinks": links,
                    "pictures": _image_count(
                        [definitions["equation"], *definitions["terms"]]
                    ),
                    "builds": list(definitions["builds"]),
                    "notes": definitions["notes"],
                    "texts": link_text
                    + _named_texts(
                        [
                            ("equation", definitions["equation"]),
                            *_numbered("term", definitions["terms"]),
                        ]
                    )
                    + [footer()],
                }
            )
        lines = [item["key"], *item["panel"], item["scope"]]
        slides.append(
            {
                "title": item["claim"],
                "hyperlinks": links + _line_urls(lines),
                "pictures": (1 if item["figure"] else 0) + _image_count(lines),
                "builds": list(item["builds"]),
                "notes": item["notes"],
                "texts": link_text
                + _named_texts(
                    [
                        ("key", item["key"]),
                        *_numbered("panel", item["panel"]),
                        ("scope", item["scope"]),
                    ]
                )
                + [footer()],
            }
        )
    closing = plan["closing"]
    slides.append(
        {
            "title": CLOSING_TITLE,
            "hyperlinks": _line_urls([*closing["also"], *closing["next"]]),
            "pictures": 0,
            "builds": list(closing["builds"]),
            "notes": closing["notes"],
            "texts": _named_texts(
                [
                    *_numbered("also", closing["also"]),
                    *_numbered("next", closing["next"]),
                ]
            )
            + [footer()],
        }
    )
    return slides


def _normal_notes(text: str) -> str:
    text = re.sub(r"\r\n|\r|\x0b", "\n", text)
    return "\n".join(line.rstrip() for line in text.split("\n"))


def _text_problems(
    where: str, want: Sequence[tuple[str, str]], rows: Sequence[Mapping[str, str]]
) -> list[str]:
    """The named text shapes must be the plan's text lines, in order, with the same text."""
    got = [(row["name"], row["text"]) for row in rows]
    names, wanted_names = [n for n, _ in got], [n for n, _ in want]
    if names != wanted_names:
        return [f"{where}: named text shapes {names}, plan {wanted_names}"]
    return [
        f"{where}: text of {name} is {text!r}, plan {plan_text!r}"
        for (name, text), (_, plan_text) in zip(got, want, strict=True)
        if text != plan_text
    ]


def _slide_problems(number: int, want: Mapping[str, Any], got: Any) -> list[str]:
    where = f"slide {number}"
    if not isinstance(got, dict):
        return [f"{where}: not a slide object"]
    problems: list[str] = []
    valid: dict[str, Any] = {}
    for key, (check, kind) in _OBSERVED_KEYS.items():
        if key not in got:
            problems.append(f"{where}: {key} is missing")
        elif not check(got[key]):
            problems.append(f"{where}: {key} is not {kind}")
        else:
            valid[key] = got[key]

    if (
        want["title"] is not None
        and "title" in valid
        and valid["title"] != want["title"]
    ):
        problems.append(f"{where}: title {valid['title']!r}, plan {want['title']!r}")
    if (
        want["hyperlinks"] is not None
        and "hyperlinks" in valid
        and valid["hyperlinks"] != want["hyperlinks"]
    ):
        problems.append(
            f"{where}: hyperlinks {valid['hyperlinks']}, plan {want['hyperlinks']}"
        )
    if (
        want["pictures"] is not None
        and "pictures" in valid
        and valid["pictures"] != want["pictures"]
    ):
        problems.append(
            f"{where}: pictures {valid['pictures']}, plan {want['pictures']}"
        )
    if "notes" in valid and _normal_notes(valid["notes"]) != _normal_notes(
        want["notes"]
    ):
        problems.append(f"{where}: notes differ from the plan's")
    if "fonts" in valid and valid["fonts"] != [DECK_FONT]:
        others = sorted(set(valid["fonts"]) - {DECK_FONT})
        problems.append(
            f"{where}: fonts {valid['fonts']}, not exactly [{DECK_FONT!r}]"
            + (f"; fonts other than {DECK_FONT}: {', '.join(others)}" if others else "")
        )
    if "texts" in valid:
        problems.extend(_text_problems(where, want["texts"], valid["texts"]))
    if "builds" in valid:
        rows = valid["builds"]
        names = [row["shape"] for row in rows]
        if names != want["builds"]:
            problems.append(f"{where}: builds {names}, plan {want['builds']}")
        wrong = [
            row["shape"]
            for row in rows
            if not (
                row["click"]
                and row["entrance"]
                and row["effect"] == FADE_EFFECT
                and abs(row["duration"] - BUILD_SECONDS) <= BUILD_TOLERANCE_S
            )
        ]
        if wrong:
            problems.append(
                f"{where}: builds not a {BUILD_SECONDS} s Fade entrance on click: "
                f"{', '.join(wrong)}"
            )
    return problems


def compare_deck(plan: Mapping[str, Any], observed: Any) -> tuple[list[str], list[int]]:
    """Compare the plan with what PowerPoint read back from the deck (House Style Deck).

    Args:
        plan: The slide plan (``deck.json``).
        observed: The check script's JSON: one object per slide.

    Returns:
        ``(problems, extra_slides)``. Each problem names its slide. ``extra_slides`` holds the
        1-based numbers of the slides after the closing slide, which are hand-added and not
        checked. A malformed ``observed`` gives problems, never an exception.
    """
    if not isinstance(observed, list):
        return ["observed: not a list of slide objects"], []
    expected = _expected_slides(plan)
    problems: list[str] = []
    if len(observed) < len(expected):
        problems.append(
            f"slide count: the deck has {len(observed)} slides, the plan {len(expected)}"
        )
    for number, (want, got) in enumerate(
        zip(expected, observed, strict=False), start=1
    ):
        problems.extend(_slide_problems(number, want, got))
    extra = list(range(len(expected) + 1, len(observed) + 1))
    return problems, extra


def _deck_pictures(deck_path: Path | str) -> list[list[tuple[str, str]]]:
    """Each slide's pictures, in the presentation's slide order, as ``(name, sha256)``.

    The name is the picture's ``p:cNvPr`` name (the helper's ``objectName``); the hash is of the
    media file its ``a:blip`` embeds, found through the slide's relationships.

    Raises:
        OSError, zipfile.BadZipFile, zlib.error, KeyError, ValueError, LookupError,
            ElementTree.ParseError: the file is not a readable deck.
    """
    import hashlib
    import posixpath
    import zipfile
    from xml.etree import ElementTree

    ns = {
        "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
        "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
    }
    rid = f"{{{ns['r']}}}id"
    embed = f"{{{ns['r']}}}embed"

    def targets(archive: zipfile.ZipFile, part: str) -> dict[str, str]:
        folder, name = posixpath.split(part)
        rels = posixpath.join(folder, "_rels", f"{name}.rels")
        root = ElementTree.fromstring(archive.read(rels))
        return {
            rel.get("Id"): posixpath.normpath(posixpath.join(folder, rel.get("Target")))
            for rel in root.findall("pr:Relationship", ns)
        }

    slides: list[list[tuple[str, str]]] = []
    with zipfile.ZipFile(deck_path) as archive:
        presentation = "ppt/presentation.xml"
        links = targets(archive, presentation)
        root = ElementTree.fromstring(archive.read(presentation))
        for slide_id in root.findall("p:sldIdLst/p:sldId", ns):
            part = links[slide_id.get(rid)]
            media = targets(archive, part)
            tree = ElementTree.fromstring(archive.read(part))
            pictures = []
            for pic in tree.iter(f"{{{ns['p']}}}pic"):
                name = pic.find("p:nvPicPr/p:cNvPr", ns).get("name")
                target = media[pic.find("p:blipFill/a:blip", ns).get(embed)]
                pictures.append(
                    (name, hashlib.sha256(archive.read(target)).hexdigest())
                )
            slides.append(pictures)
    return slides


def _expected_pictures(plan: Mapping[str, Any]) -> list[dict[str, str]]:
    """``{shape name: plan file}`` of the pictures on each plan slide, in slide order."""
    slides: list[dict[str, str]] = [{}]
    for item in plan["items"]:
        definitions = item["definitions"]
        if definitions:
            named = [
                ("equation", definitions["equation"]),
                *_numbered("term", definitions["terms"]),
            ]
            slides.append(
                {n: line["image"] for n, line in named if line and line.get("image")}
            )
        named = [
            ("key", item["key"]),
            *_numbered("panel", item["panel"]),
            ("scope", item["scope"]),
        ]
        pictures = {n: line["image"] for n, line in named if line and line.get("image")}
        if item["figure"]:
            pictures["figure"] = item["figure"]["file"]
        slides.append(pictures)
    slides.append({})
    return slides


def compare_media(
    plan: Mapping[str, Any], folder: Path | str, deck_path: Path | str
) -> list[str]:
    """Check each plan slide's pictures, by shape name, against the plan's files.

    The helper copies each picture file into the deck unchanged and names its shape (``key``,
    ``panel-<k>``, ``scope``, ``equation``, ``term-<k>``, ``figure``). On each plan slide the
    pictures must be exactly the plan's, each name once, and each must embed the file the plan
    names, byte for byte (by sha256, read from ``folder``). Slides after the plan's (hand-added)
    are not checked. Gives one problem per difference, each starting ``media:``.
    """
    import hashlib
    import zipfile
    import zlib
    from xml.etree import ElementTree

    try:
        found = _deck_pictures(deck_path)
    except zipfile.BadZipFile as exc:
        return [f"media: cannot read the deck as a zip: {exc}"]
    except (
        OSError,
        KeyError,
        ValueError,
        AttributeError,
        TypeError,
        LookupError,
        zlib.error,
        ElementTree.ParseError,
    ) as exc:
        return [f"media: cannot read the deck's slides and pictures: {exc!r}"]
    problems: list[str] = []
    for number, want in enumerate(_expected_pictures(plan), start=1):
        where = f"media: slide {number}"
        got = found[number - 1] if number <= len(found) else []
        names = [name for name, _ in got]
        for name in sorted({n for n in names if names.count(n) > 1}):
            problems.append(f"{where}: a picture named {name} is there twice")
        shas = dict(got)
        for name in sorted(set(shas) - set(want)):
            problems.append(f"{where}: picture {name} is not in the plan")
        for name, file in want.items():
            digest = hashlib.sha256((Path(folder) / file).read_bytes()).hexdigest()
            if name not in shas:
                problems.append(f"{where}: no picture {name} ({file})")
            elif shas[name] != digest:
                problems.append(
                    f"{where}: picture {name} is not {file} (sha256 {digest[:12]})"
                )
    return problems
