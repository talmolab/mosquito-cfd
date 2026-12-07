"""The ``/weekly-report`` meeting deck (OpenSpec ``add-weekly-report-command``, Report Deck).

``report.md`` is the checked source; this module turns it into ``report.pptx``:

- :func:`build_deck` / :func:`write_report_deck`: one item slide per item with click-by-click
  bullets, one figure slide per image line, an Also slide, a Next slide, speaker notes on every
  slide, every run in STIX Two Text, and deterministic bytes;
- :func:`check_deck`: the structural checks a deck must pass before it replaces the old one;
- :func:`describe_deck`: the structure the golden fixture and the tests compare;
- :func:`deck_font_glyphs`: the code points the installed deck font has.

python-pptx (dev group) is imported only inside the functions that need it.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import struct
import tempfile
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

from mosquito_cfd import weekly_report as wr

DECK_FONT = "STIX Two Text"
FONT_SOURCE = (
    "https://github.com/stipub/stixfonts (release v2.13b171, fonts/static_ttf)"
)

EMU_PER_IN = 914400
SLIDE_WIDTH = 12192000
SLIDE_HEIGHT = 6858000


def _emu(inches: float) -> int:
    return int(round(inches * EMU_PER_IN))


# (left, top, width, height) in EMU (Report Deck, Layout)
TITLE_BOX = (_emu(0.5), _emu(0.3), _emu(12.33), _emu(1.2))
BODY_BOX = (_emu(0.5), _emu(1.6), _emu(12.33), _emu(5.4))
FIGURE_AREA = (_emu(0.5), _emu(1.5), _emu(12.33), _emu(4.9))
CAPTION_BOX = (_emu(0.5), _emu(6.5), _emu(12.33), _emu(0.6))
TITLE_PT = 32
BULLET_PT = 24
SMALL_PT = 16

ALSO_TITLE = "Also this week"
NEXT_TITLE = "Next"
_HINTS = {0x2248: "about", 0x2264: "at most", 0x2265: "at least"}
_HINT_TEXT = "write about, at most or at least"

_NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)


def _pptx():
    try:
        import pptx
    except ImportError as exc:
        raise ImportError(
            "building the deck needs python-pptx from the dev dependency group: run `uv sync`"
        ) from exc
    return pptx


# ---------------------------------------------------------------------------
# Reading report.md (it has passed lint_report)
# ---------------------------------------------------------------------------


class Item(NamedTuple):
    """One report item: its raw ``###`` text, its labels and its image paths, in order."""

    title: str
    labels: dict[str, str]
    images: list[str]


class Report(NamedTuple):
    """A parsed report."""

    title: str
    items: list[Item]
    also: str | None
    bullets: list[str]


def parse_report(text: str) -> Report:
    """Split a linted ``report.md`` into its title, items, Also line and Next bullets."""
    lines = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    title = ""
    items: list[Item] = []
    also: str | None = None
    bullets: list[str] = []
    in_next = False
    for line in lines:
        if line.strip() == "## Next":
            in_next = True
        elif in_next:
            if line.startswith("- "):
                bullets.append(line[2:])
        elif line.startswith("## "):
            title = line[3:].strip()
        elif line.startswith("### "):
            items.append(Item(line[4:].strip(), {}, []))
        elif line.startswith("**Also:**"):
            also = line[len("**Also:**") :].strip()
        elif items:
            match = wr._LABEL_LINE.match(line)
            if match:
                items[-1].labels[match.group(1).strip()] = line[match.end() :].strip()
            else:
                refs = wr.report_image_refs(line)
                if refs:
                    items[-1].images.extend(refs)
    return Report(title, items, also, bullets)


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
    return struct.unpack(">II", head[16:24])


def _fit(size: tuple[int, int]) -> tuple[int, int, int, int]:
    """(left, top, width, height) of a picture fitted and centred in ``FIGURE_AREA``."""
    px_w, px_h = size
    left, top, width, height = FIGURE_AREA
    scale = min(width / px_w, height / px_h)
    w = min(width, int(round(px_w * scale)))
    h = min(height, int(round(px_h * scale)))
    return left + (width - w) // 2, top + (height - h) // 2, w, h


# ---------------------------------------------------------------------------
# Notes (Deck Speaker Notes)
# ---------------------------------------------------------------------------


def _note_text(text: str) -> str:
    """Rendered text for the notes: a link as ``text (url)``, an autolink as its URL."""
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


def _window_line(window: wr.ReportWindow) -> str:
    return f"Window: {window.start} to {window.end}, Pacific time, end day excluded"


def _title_notes(
    report: Report, spec: Mapping[str, Any], window: wr.ReportWindow
) -> str:
    say = [_window_line(window) + "."]
    say += [
        f"{i}. {wr.render_inline(item.title)}" for i, item in enumerate(report.items, 1)
    ]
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
        if source.get("repo") == "vault":
            parts.append(f"vault @ {source.get('commit')}")
        else:
            parts.append(
                f"{source.get('repo')} {source.get('path')} @ {source.get('commit')}"
            )
    return f"{head}: " + "; ".join(parts)


def _item_notes(item: Item, spec: Mapping[str, Any]) -> str:
    say = [
        f"{i}. {label}: {_note_text(item.labels.get(label, ''))}"
        for i, label in enumerate(("Why", "Result", "Conclusion"), 1)
    ]
    blocks = [("WHAT TO SAY", say)]
    if "In plain terms" in item.labels:
        blocks.append(("IN PLAIN TERMS", [_note_text(item.labels["In plain terms"])]))
    if "Defined" in item.labels:
        blocks.append(("THE ERROR, DEFINED", [_note_text(item.labels["Defined"])]))
    sources = [
        _source_line(ref)
        for ref in spec.get("references", [])
        if ref.get("item_title") == item.title
    ]
    blocks.append(("SOURCES", sources or ["None listed."]))
    return _blocks(*blocks)


def _figure_notes(figure: Mapping[str, Any]) -> str:
    details = [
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
            details.append(f"provisional_pr: {figure['provisional_pr']}")
    return _blocks(
        ("WHAT TO SAY", [str(figure.get("caption", ""))]), ("DETAILS IF ASKED", details)
    )


def _also_notes(parts: Sequence[str], also: str) -> str:
    say = [f"{i}. {_note_text(part)}" for i, part in enumerate(parts, 1)]
    links = [f"{run.text}: {run.url}" for run in wr.inline_runs(also) if run.url]
    return _blocks(("WHAT TO SAY", say), ("SOURCES", links or ["None listed."]))


def _next_notes(bullets: Sequence[str]) -> str:
    return _blocks(
        ("WHAT TO SAY", [f"{i}. {_note_text(b)}" for i, b in enumerate(bullets, 1)])
    )


# ---------------------------------------------------------------------------
# Slide building
# ---------------------------------------------------------------------------


def _check_glyphs(text: str, glyphs: frozenset[int], where: str) -> None:
    for char in text:
        if char in "\n\r\t\v":
            continue
        if ord(char) not in glyphs:
            hint = f"; {_HINT_TEXT}" if ord(char) in _HINTS else ""
            raise ValueError(
                f"{where}: {char!r} (U+{ord(char):04X}) is not in {DECK_FONT}{hint}"
            )


def _set_bullet(paragraph, bullet: bool) -> None:
    from pptx.oxml.ns import qn

    p_pr = paragraph._p.get_or_add_pPr()
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
        for old in p_pr.findall(qn(tag)):
            p_pr.remove(old)
    if bullet:
        p_pr.set("marL", str(_emu(0.35)))
        p_pr.set("indent", str(-_emu(0.35)))
        char = p_pr.makeelement(qn("a:buChar"), {"char": "•"})
        p_pr.append(char)
    else:
        p_pr.append(p_pr.makeelement(qn("a:buNone"), {}))


def _add_runs(
    paragraph,
    text: str,
    size: int,
    *,
    bold_prefix: str | None = None,
    markdown: bool = True,
) -> None:
    from pptx.util import Pt

    pieces: list[tuple[str, bool, bool, str | None]] = []
    if bold_prefix:
        pieces.append((bold_prefix, True, False, None))
    if markdown:
        for run in wr.inline_runs(text):
            pieces.append((run.text, False, run.italic, run.url))
    elif text:
        pieces.append((text, False, False, None))
    for text_piece, bold, italic, url in pieces:
        run = paragraph.add_run()
        run.text = text_piece
        run.font.name = DECK_FONT
        run.font.size = Pt(size)
        if bold:
            run.font.bold = True
        if italic:
            run.font.italic = True
        if url:
            run.hyperlink.address = url


def _text_box(
    slide,
    box,
    paragraphs: Sequence[tuple[str, int, bool, str | None]],
    *,
    markdown: bool = True,
):
    """A text box whose paragraphs are ``(text, size, bullet, bold_prefix)``.

    ``text`` is inline Markdown unless ``markdown`` is false (captions, the window line).
    """
    shape = slide.shapes.add_textbox(*box)
    frame = shape.text_frame
    frame.word_wrap = True
    for index, (text, size, bullet, prefix) in enumerate(paragraphs):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        _set_bullet(paragraph, bullet)
        _add_runs(paragraph, text, size, bold_prefix=prefix, markdown=markdown)
    return shape


def _timing_xml(spid: int, count: int) -> str:
    """One click-triggered Appear entrance per paragraph of shape ``spid`` (Deck Animation)."""
    ids = iter(range(3, 3 + 4 * count))
    clicks = []
    for index in range(count):
        outer, middle, effect, behaviour = (next(ids) for _ in range(4))
        clicks.append(
            f'<p:par><p:cTn id="{outer}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/>'
            f'</p:stCondLst><p:childTnLst><p:par><p:cTn id="{middle}" fill="hold"><p:stCondLst>'
            f'<p:cond delay="0"/></p:stCondLst><p:childTnLst><p:par><p:cTn id="{effect}" '
            f'presetID="1" presetClass="entr" presetSubtype="0" fill="hold" grpId="0" '
            f'nodeType="clickEffect"><p:stCondLst><p:cond delay="0"/></p:stCondLst>'
            f'<p:childTnLst><p:set><p:cBhvr><p:cTn id="{behaviour}" dur="1" fill="hold">'
            f'<p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn><p:tgtEl>'
            f'<p:spTgt spid="{spid}"><p:txEl><p:pRg st="{index}" end="{index}"/></p:txEl>'
            f"</p:spTgt></p:tgtEl><p:attrNameLst><p:attrName>style.visibility</p:attrName>"
            f'</p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set>'
            f"</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par></p:childTnLst>"
            f"</p:cTn></p:par>"
        )
    return (
        f'<p:timing xmlns:p="{_NS["p"]}"><p:tnLst><p:par><p:cTn id="1" dur="indefinite" '
        f'restart="never" nodeType="tmRoot"><p:childTnLst><p:seq concurrent="1" '
        f'nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst>'
        f'{"".join(clicks)}</p:childTnLst></p:cTn><p:prevCondLst><p:cond evt="onPrev" '
        f'delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst><p:nextCondLst>'
        f'<p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond>'
        f"</p:nextCondLst></p:seq></p:childTnLst></p:cTn></p:par></p:tnLst><p:bldLst>"
        f'<p:bldP spid="{spid}" grpId="0" build="p"/></p:bldLst></p:timing>'
    )


def _animate(slide, shape, count: int) -> None:
    from lxml import etree

    timing = etree.fromstring(_timing_xml(shape.shape_id, count))
    slide._element.append(timing)


def _bullet_slide(
    prs, title: str, bullets: Sequence[tuple[str, str | None]], notes: str
):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _text_box(slide, TITLE_BOX, [(title, TITLE_PT, False, None)])
    body = _text_box(
        slide, BODY_BOX, [(text, BULLET_PT, True, prefix) for text, prefix in bullets]
    )
    _animate(slide, body, len(bullets))
    slide.notes_slide.notes_text_frame.text = notes
    return slide


def _slide_texts(report: Report, spec: Mapping[str, Any], window: wr.ReportWindow):
    """Every slide's visible text, by slide label, for the glyph check."""
    figures = {wr._figure_key(f.get("file", "")): f for f in spec.get("figures", [])}
    texts: list[tuple[str, str]] = [
        ("slide 1 (title)", report.title + "\n" + _window_line(window))
    ]
    number = 2
    for item in report.items:
        body = "\n".join(
            f"{label}: {item.labels.get(label, '')}"
            for label in ("Why", "Result", "Conclusion")
        )
        texts.append(
            (
                f"slide {number} (item)",
                wr.render_inline(item.title) + "\n" + wr.render_inline(body),
            )
        )
        number += 1
        for ref in item.images:
            caption = str(figures.get(wr._figure_key(ref), {}).get("caption", ""))
            texts.append(
                (
                    f"slide {number} (figure)",
                    wr.render_inline(item.title) + "\n" + caption,
                )
            )
            number += 1
    if report.also is not None:
        texts.append(
            (
                f"slide {number} (also)",
                ALSO_TITLE + "\n" + wr.render_inline(report.also),
            )
        )
        number += 1
    texts.append(
        (
            f"slide {number} (next)",
            NEXT_TITLE + "\n" + "\n".join(wr.render_inline(b) for b in report.bullets),
        )
    )
    return texts


def build_deck(
    folder: Path | str,
    spec: Mapping[str, Any],
    *,
    glyphs: Iterable[int],
    window: wr.ReportWindow,
) -> bytes:
    """Build the meeting deck for ``folder/report.md`` and return its bytes.

    Args:
        folder: The report folder (``report.md`` and ``figures/``).
        spec: The SPEC dict (``report_date``, ``references``, ``excluded_prs``, ``figures``).
        glyphs: The code points the deck font has.
        window: The report window, as ``report_window`` computes it.

    Returns:
        The ``.pptx`` bytes, deterministic for fixed inputs and library versions.

    Raises:
        ValueError: the report fails the lint, a slide character is not in ``glyphs``, or an
            image path is remote, absolute, escaping or not a PNG.
        FileNotFoundError: an image file is missing.
        ImportError: python-pptx (dev group) is not installed.
    """
    pptx = _pptx()
    root = Path(folder)
    text = wr._read_report(root / "report.md")
    problems = wr.lint_report(text, spec)
    if problems:
        raise ValueError("report.md fails the lint:\n- " + "\n- ".join(problems))
    report = parse_report(text)
    glyph_set = frozenset(glyphs)
    for where, slide_text in _slide_texts(report, spec, window):
        _check_glyphs(slide_text, glyph_set, where)
    figures = {wr._figure_key(f.get("file", "")): f for f in spec.get("figures", [])}

    prs = pptx.Presentation()
    prs.slide_width = SLIDE_WIDTH
    prs.slide_height = SLIDE_HEIGHT
    blank = prs.slide_layouts[6]

    slide = prs.slides.add_slide(blank)
    _text_box(slide, TITLE_BOX, [(report.title, TITLE_PT, False, None)])
    _text_box(
        slide, BODY_BOX, [(_window_line(window), SMALL_PT, False, None)], markdown=False
    )
    slide.notes_slide.notes_text_frame.text = _title_notes(report, spec, window)

    for item in report.items:
        bullets = [
            (item.labels.get(label, ""), f"{label}: ")
            for label in ("Why", "Result", "Conclusion")
        ]
        _bullet_slide(prs, item.title, bullets, _item_notes(item, spec))
        for ref in item.images:
            path = _resolve_figure(root, ref)
            figure = figures.get(wr._figure_key(ref), {"file": ref})
            slide = prs.slides.add_slide(blank)
            _text_box(slide, TITLE_BOX, [(item.title, TITLE_PT, False, None)])
            left, top, width, height = _fit(_png_size(path))
            slide.shapes.add_picture(str(path), left, top, width, height)
            caption = str(figure.get("caption", ""))
            _text_box(
                slide, CAPTION_BOX, [(caption, SMALL_PT, False, None)], markdown=False
            )
            slide.notes_slide.notes_text_frame.text = _figure_notes(figure)

    if report.also is not None:
        parts = wr.split_also(report.also)
        _bullet_slide(
            prs,
            ALSO_TITLE,
            [(part, None) for part in parts],
            _also_notes(parts, report.also),
        )
    _bullet_slide(
        prs,
        NEXT_TITLE,
        [(b, None) for b in report.bullets],
        _next_notes(report.bullets),
    )

    props = prs.core_properties
    props.title = wr.render_inline(report.title)
    for field in (
        "author",
        "last_modified_by",
        "comments",
        "subject",
        "keywords",
        "category",
    ):
        setattr(props, field, "")
    props.revision = 1
    day = datetime.fromisoformat(str(spec.get("report_date")))
    props.created = day
    props.modified = day

    raw = io.BytesIO()
    prs.save(raw)
    return _rezip(raw.getvalue())


def _rezip(data: bytes) -> bytes:
    """Re-zip in the same member order with fixed timestamps and attributes (Deck Determinism)."""
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as src,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst,
    ):
        for info in src.infolist():
            member = zipfile.ZipInfo(info.filename, date_time=_ZIP_DATE)
            member.compress_type = zipfile.ZIP_DEFLATED
            member.create_system = 0
            member.external_attr = 0o600 << 16
            dst.writestr(member, src.read(info.filename))
    return out.getvalue()


def write_report_deck(
    folder: Path | str,
    spec: Mapping[str, Any],
    *,
    glyphs: Iterable[int],
    window: wr.ReportWindow,
) -> Path:
    """Build the deck, check it, and move it into ``folder/report.pptx`` atomically.

    On any failure the temporary file is removed and an existing ``report.pptx`` is untouched.

    Returns:
        The path of ``report.pptx``.

    Raises:
        ValueError: as :func:`build_deck`, or a :func:`check_deck` problem.
        OSError: the deck cannot be written or replaced (for example while it is open).
    """
    root = Path(folder)
    target = root / "report.pptx"
    data = build_deck(root, spec, glyphs=glyphs, window=window)
    handle, tmp_name = tempfile.mkstemp(prefix=".report-", suffix=".pptx.tmp", dir=root)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        problems = check_deck(tmp)
        if problems:
            raise ValueError(
                "the built deck fails check_deck:\n- " + "\n- ".join(problems)
            )
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return target


# ---------------------------------------------------------------------------
# Reading a deck back
# ---------------------------------------------------------------------------


def _slide_kind(index: int, count: int, slide) -> str:
    if index == 0:
        return "title"
    if index == count - 1:
        return "next"
    if any(shape.shape_type == 13 for shape in slide.shapes):
        return "figure"
    first = next((s for s in slide.shapes if s.has_text_frame), None)
    if first is not None and first.text_frame.text == ALSO_TITLE:
        return "also"
    return "item"


def _is_bullet(paragraph) -> bool:
    from pptx.oxml.ns import qn

    p_pr = paragraph._p.pPr
    return p_pr is not None and p_pr.find(qn("a:buChar")) is not None


def _xpath(element, query: str) -> list:
    from lxml import etree

    return etree.XPath(query, namespaces=_NS)(element)


def _animated(slide) -> tuple[list[tuple[int, int]], list[int]]:
    """(spid, paragraph) of each click entrance in order, and every ``bldP`` spid."""
    root = slide._element
    clicks = []
    for effect in _xpath(root, ".//p:cTn[@nodeType='clickEffect']"):
        if effect.get("presetClass") != "entr":
            continue
        for target in _xpath(effect, ".//p:spTgt"):
            rng = target.find("p:txEl/p:pRg", _NS)
            if rng is not None and rng.get("st") == rng.get("end"):
                clicks.append((int(target.get("spid")), int(rng.get("st"))))
    builds = [int(b.get("spid")) for b in _xpath(root, ".//p:bldP[@build='p']")]
    return clicks, builds


def _sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def describe_deck(path: Path | str) -> dict:
    """The structure of a deck, as the golden fixture and the tests compare it."""
    pptx = _pptx()
    prs = pptx.Presentation(str(path))
    slides = list(prs.slides)
    described = []
    for index, slide in enumerate(slides):
        kind = _slide_kind(index, len(slides), slide)
        text_shapes = [s for s in slide.shapes if s.has_text_frame]
        title = text_shapes[0].text_frame.text if text_shapes else ""
        body = text_shapes[1] if len(text_shapes) > 1 else None
        bullets = (
            [p.text for p in body.text_frame.paragraphs if _is_bullet(p)]
            if body is not None
            else []
        )
        clicks, _ = _animated(slide)
        pictures = [s for s in slide.shapes if s.shape_type == 13]
        fonts: set[str] = set()
        sizes: set[int] = set()
        for shape in text_shapes:
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    if run.font.name:
                        fonts.add(run.font.name)
                    if run.font.size is not None:
                        sizes.add(int(run.font.size.pt))
        described.append(
            {
                "kind": kind,
                "title": title,
                "bullets": bullets,
                "animated": [paragraph for _, paragraph in clicks],
                "notes": slide.notes_slide.notes_text_frame.text
                if slide.has_notes_slide
                else "",
                "pictures": len(pictures),
                "picture_sha256": [_sha(p.image.blob) for p in pictures],
                "caption": body.text_frame.text
                if kind == "figure" and body is not None
                else None,
                "fonts": sorted(fonts),
                "sizes": sorted(sizes),
            }
        )
    return {"slides": described}


def check_deck(path: Path | str) -> list[str]:
    """Every structural problem of a deck (Deck Font and Checks); empty when it passes."""
    pptx = _pptx()
    prs = pptx.Presentation(str(path))
    slides = list(prs.slides)
    problems: list[str] = []
    for index, slide in enumerate(slides):
        where = f"slide {index + 1}"
        kind = _slide_kind(index, len(slides), slide)
        root = slide._element
        for element in _xpath(root, ".//a:off | .//a:ext"):
            for attr in ("x", "y", "cx", "cy"):
                value = element.get(attr)
                if value is not None and not value.isdigit():
                    problems.append(f"{where}: {attr}={value!r} is not an integer EMU")
        for run in _xpath(root, ".//a:r/a:rPr"):
            latin = run.find("a:latin", _NS)
            face = latin.get("typeface") if latin is not None else None
            if face != DECK_FONT:
                problems.append(f"{where}: a run uses {face!r}, not {DECK_FONT!r}")
        notes = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""
        if not notes.strip():
            problems.append(f"{where}: the speaker notes are empty")
        text_shapes = [s for s in slide.shapes if s.has_text_frame]
        pictures = [s for s in slide.shapes if s.shape_type == 13]
        clicks, builds = _animated(slide)
        if kind == "figure":
            bulleted = [
                p for s in text_shapes for p in s.text_frame.paragraphs if _is_bullet(p)
            ]
            if len(pictures) != 1 or bulleted:
                problems.append(
                    f"{where}: a figure slide needs exactly one picture and no bullet "
                    f"({len(pictures)} pictures, {len(bulleted)} bullets)"
                )
            continue
        for shape in text_shapes:
            bullet_rows = [
                i for i, p in enumerate(shape.text_frame.paragraphs) if _is_bullet(p)
            ]
            if not bullet_rows:
                continue
            if shape.shape_id not in builds:
                problems.append(
                    f"{where}: no bldP build='p' for shape {shape.shape_id}"
                )
            got = [p for spid, p in clicks if spid == shape.shape_id]
            for row in bullet_rows:
                count = got.count(row)
                if count != 1:
                    problems.append(
                        f"{where}: paragraph {row} has {count} click entrances, not 1"
                    )
            if got != sorted(got):
                problems.append(f"{where}: click entrances are not in paragraph order")
    return problems


# ---------------------------------------------------------------------------
# The deck font
# ---------------------------------------------------------------------------


def deck_font_glyphs(paths: Iterable[Path | str] | None = None) -> frozenset[int]:
    """The code points every style of the deck font has (the intersection of their charmaps).

    Args:
        paths: Font files to read as they are. By default, a live scan of the system font
            folders for files whose family is ``STIX Two Text``.

    Raises:
        LookupError: the scan finds no STIX Two Text file.
    """
    from matplotlib.ft2font import FT2Font

    if paths is not None:
        files = [Path(p) for p in paths]
    else:
        files = deck_font_files()
        if not files:
            raise LookupError(
                f"{DECK_FONT} is not installed; install it from {FONT_SOURCE}"
            )
    charmaps = [set(FT2Font(str(path)).get_charmap()) for path in files]
    return frozenset(set.intersection(*charmaps)) if charmaps else frozenset()


def _font_version(path: Path) -> str | None:
    """The name-ID-5 version string: the Windows (3, 1, 0x409) record, else the Mac one."""
    from matplotlib.ft2font import FT2Font

    names = FT2Font(str(path)).get_sfnt()
    record = names.get((3, 1, 0x409, 5))
    if record is not None:
        return record.decode("utf-16-be")
    record = names.get((1, 0, 0, 5))
    return record.decode("latin-1") if record is not None else None


def deck_font_version() -> str:
    """``tool_versions.deck_font``: the installed versions, sorted and distinct, or not installed."""
    versions = {v for v in (_font_version(p) for p in deck_font_files()) if v}
    return "; ".join(sorted(versions)) if versions else "not installed"


def deck_font_files() -> list[Path]:
    """Installed files whose family is STIX Two Text, sorted (a live scan, not the cache)."""
    from matplotlib import font_manager
    from matplotlib.ft2font import FT2Font

    found = []
    for name in sorted(set(font_manager.findSystemFonts())):
        try:
            family = FT2Font(name).family_name
        except Exception:  # noqa: BLE001  (an unreadable font file is skipped)
            continue
        if family == DECK_FONT:
            found.append(Path(name))
    return found
