"""Report Deck tests (OpenSpec ``add-weekly-report-command``, deck revision of 2026-12-07).

Covers the Report Deck, Deck Animation, Deck Speaker Notes, Deck Determinism and Deck Font and
Checks requirements. Every deck is built from a copy of ``good/`` (or a synthetic report) under
``tmp_path`` with a fixed window and the committed STIX Two Text charmap, so no test runs git,
needs the font installed, or opens PowerPoint. Each test docstring names its spec scenario.

To regenerate the golden structure ``good/deck.json`` after a deliberate change (for example a
python-pptx upgrade that changes what ``describe_deck`` reads), run from the repository root::

    uv run python tests/test_weekly_report_deck.py --regenerate-golden

and review the diff field by field before committing it.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

import pytest

from mosquito_cfd import weekly_report as wr

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "weekly_report"
GOOD = FIXTURES / "good"
CHARMAP = FIXTURES / "stix_two_text_charmap.json"
DATE = "2026-12-07"
WINDOW = wr.ReportWindow(date(2026, 11, 30), date(2026, 12, 7), "fallback_7d")
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _deck():
    from mosquito_cfd import weekly_report_deck

    return weekly_report_deck


def _glyphs():
    return frozenset(json.loads(CHARMAP.read_text(encoding="utf-8"))["codepoints"])


def _good_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "reports" / DATE
    shutil.copytree(GOOD, folder)
    return folder


def _spec(folder: Path) -> dict:
    return json.loads((folder / "spec.json").read_text(encoding="utf-8"))


def _build(folder: Path, spec=None, *, glyphs=None) -> bytes:
    return _deck().build_deck(
        folder,
        _spec(folder) if spec is None else spec,
        glyphs=_glyphs() if glyphs is None else glyphs,
        window=WINDOW,
    )


def _write(folder: Path, spec=None, *, glyphs=None) -> Path:
    return _deck().write_report_deck(
        folder,
        _spec(folder) if spec is None else spec,
        glyphs=_glyphs() if glyphs is None else glyphs,
        window=WINDOW,
    )


def _describe(data: bytes, tmp_path: Path, name="deck.pptx") -> dict:
    path = tmp_path / name
    path.write_bytes(data)
    return _deck().describe_deck(path)


def _png(path: Path, width: int, height: int) -> Path:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width, height), "white").save(path, format="PNG", dpi=(200, 200))
    return path


def _item(
    title, *, images=(), why="A reason.", result="A result.", plain=None, defined=None
):
    lines = [f"### {title}", "", f"**Why:** {why}", ""]
    for image in images:
        lines += [f"![figure]({image})", ""]
    lines += [f"**Result:** {result}", "", "**Conclusion:** A conclusion.", ""]
    if plain is not None:
        lines += [f"**In plain terms:** {plain}", ""]
    if defined is not None:
        lines += [f"**Defined:** {defined}", ""]
    return "\n".join(lines)


def _synthetic(
    tmp_path: Path,
    items,
    *,
    also=None,
    bullets=("Next step.",),
    figures=(),
    refs=(),
    excluded=(),
):
    folder = tmp_path / "synth" / DATE
    folder.mkdir(parents=True)
    parts = ["## Weekly report, synthetic", ""] + list(items)
    if also is not None:
        parts += [f"**Also:** {also}", ""]
    parts += ["## Next", ""] + [f"- {b}" for b in bullets]
    (folder / "report.md").write_text(
        "\n".join(parts) + "\n", encoding="utf-8", newline="\n"
    )
    spec = {
        "report_date": DATE,
        "references": list(refs),
        "excluded_prs": list(excluded),
        "figures": [],
    }
    for file, size in figures:
        _png(folder / file, *size)
        spec["figures"].append(
            {
                "file": file,
                "sha256": hashlib.sha256((folder / file).read_bytes()).hexdigest(),
                "caption": f"Caption of {file}.",
                "dpi": 200,
                "origin": "generated",
                "label_check": "automated",
                "script": "scripts/x.py",
                "script_sha256": "0" * 64,
                "inputs": [{"path": "data/in.csv", "sha256": "1" * 64}],
            }
        )
    return folder, spec


def _slides_xml(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return {
            name: zf.read(name)
            for name in zf.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        }


def _rezip(data: bytes, edit) -> bytes:
    """Return ``data`` with each slide XML passed through ``edit(name, xml_bytes)``."""
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            blob = src.read(info.filename)
            dst.writestr(info.filename, edit(info.filename, blob))
    return out.getvalue()


# ---------------------------------------------------------------------------
# Report Deck
# ---------------------------------------------------------------------------


def test_slide_order(tmp_path):
    """Scenario: Slide order."""
    desc = _describe(_build(_good_folder(tmp_path)), tmp_path)
    assert [s["kind"] for s in desc["slides"]] == [
        "title",
        "item",
        "item",
        "figure",
        "also",
        "next",
    ]
    assert desc["slides"][3]["title"] == desc["slides"][2]["title"]


def test_figures_follow_their_item_in_order(tmp_path):
    """Scenario: Figures follow their item in order."""
    item = _item("Two figures", images=("figures/b.png",)).replace(
        "**Result:**", "![second](figures/a.png)\n\n**Result:**"
    )
    folder, spec = _synthetic(
        tmp_path,
        [item],
        figures=[("figures/a.png", (40, 20)), ("figures/b.png", (40, 20))],
    )
    desc = _describe(_build(folder, spec), tmp_path)
    kinds = [s["kind"] for s in desc["slides"]]
    assert kinds == ["title", "item", "figure", "figure", "next"]
    captions = [s["caption"] for s in desc["slides"] if s["kind"] == "figure"]
    assert captions == ["Caption of figures/b.png.", "Caption of figures/a.png."]

    folder2, spec2 = _synthetic(tmp_path / "none", [_item("No figures")])
    desc2 = _describe(_build(folder2, spec2), tmp_path, "none.pptx")
    assert "figure" not in [s["kind"] for s in desc2["slides"]]


def test_no_also_line_no_also_slide(tmp_path):
    """Scenario: No Also line, no Also slide."""
    folder, spec = _synthetic(tmp_path, [_item("Only")])
    desc = _describe(_build(folder, spec), tmp_path)
    assert [s["kind"] for s in desc["slides"]] == ["title", "item", "next"]


def test_figure_slides_hold_one_picture_and_no_bullets(tmp_path):
    """Scenario: Figure slides hold one picture and no bullets."""
    folder = _good_folder(tmp_path)
    desc = _describe(_build(folder), tmp_path)
    figures = [s for s in desc["slides"] if s["kind"] == "figure"]
    assert figures
    for slide in figures:
        assert (
            slide["pictures"] == 1
            and slide["bullets"] == []
            and slide["animated"] == []
        )
        assert slide["caption"] == _spec(folder)["figures"][0]["caption"]
    xml = _slides_xml(_build(folder))
    assert b"p:timing" not in xml["ppt/slides/slide4.xml"]


@pytest.mark.parametrize("size", [(3000, 500), (500, 3000)])
def test_picture_fit(tmp_path, size):
    """Scenario: Picture fit (inside the area, aspect kept, centred)."""
    deck = _deck()
    folder, spec = _synthetic(
        tmp_path,
        [_item("Fit", images=("figures/a.png",))],
        figures=[("figures/a.png", size)],
    )
    from pptx import Presentation

    prs = Presentation(io.BytesIO(_build(folder, spec)))
    slide = prs.slides[2]
    pic = next(s for s in slide.shapes if s.shape_type == 13)
    ax, ay, aw, ah = deck.FIGURE_AREA
    assert ax <= pic.left and pic.left + pic.width <= ax + aw
    assert ay <= pic.top and pic.top + pic.height <= ay + ah
    assert abs(pic.width * size[1] - pic.height * size[0]) <= max(size)
    assert abs((pic.left - ax) - (ax + aw - pic.left - pic.width)) <= 1
    assert abs((pic.top - ay) - (ay + ah - pic.top - pic.height)) <= 1


def test_line_endings_and_bom(tmp_path):
    """Scenario: Line endings and BOM."""
    folder = _good_folder(tmp_path)
    text = (folder / "report.md").read_text(encoding="utf-8")
    descs = []
    for name, body in (
        ("lf", text),
        ("crlf", text.replace("\n", "\r\n")),
        ("bom", "\ufeff" + text),
    ):
        (folder / "report.md").write_bytes(body.encode("utf-8"))
        descs.append(_describe(_build(folder), tmp_path, f"{name}.pptx"))
    assert descs[0] == descs[1] == descs[2]


def test_inline_markdown(tmp_path):
    """Scenario: Inline Markdown."""
    from pptx import Presentation

    title = "Inline ([#242](https://github.com/x/y/pull/242))"
    result = "See [#231](https://github.com/x/y/pull/231), *Anopheles coluzzii*, `ns.cfl` and Re_P."
    folder, spec = _synthetic(
        tmp_path, [_item(title, result=result, plain="P.", defined="D.")]
    )
    prs = Presentation(io.BytesIO(_build(folder, spec)))
    slide = prs.slides[1]
    runs = [
        r
        for shape in slide.shapes
        if shape.has_text_frame
        for p in shape.text_frame.paragraphs
        for r in p.runs
    ]
    by_text = {r.text: r for r in runs}
    assert by_text["#231"].hyperlink.address == "https://github.com/x/y/pull/231"
    assert by_text["#242"].hyperlink.address == "https://github.com/x/y/pull/242"
    assert by_text["Anopheles coluzzii"].font.italic is True
    assert "ns.cfl" in by_text and not by_text["ns.cfl"].font.italic
    assert any("Re_P" in r.text for r in runs)
    assert not any("*" in r.text or "`" in r.text for r in runs)


def test_lint_failure_blocks_the_build(tmp_path):
    """Scenario: Lint failure blocks the build."""
    folder, spec = _synthetic(tmp_path, [_item("Long", result=" ".join(["w"] * 31))])
    with pytest.raises(ValueError, match=re.escape("31 words")):
        _build(folder, spec)


@pytest.mark.parametrize(
    ("ref", "error"),
    [
        ("figures/missing.png", FileNotFoundError),
        ("../x.png", ValueError),
        ("https://example.org/x.png", ValueError),
        ("figures/fake.png", ValueError),
    ],
)
def test_image_references_rejected(tmp_path, ref, error):
    """Scenario: Image references rejected."""
    folder, spec = _synthetic(tmp_path, [_item("Img", images=(ref,))])
    (folder / "figures").mkdir(exist_ok=True)
    (folder / "figures" / "fake.png").write_bytes(b"not a png")
    (folder.parent / "x.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    spec["figures"] = [{"file": ref, "caption": "C."}]
    with pytest.raises(error, match=re.escape(ref)):
        _build(folder, spec)


def test_percent_encoded_image_found(tmp_path):
    """An image line written with %20 finds the file whose name has a space."""
    folder, spec = _synthetic(
        tmp_path,
        [_item("Space", images=("figures/a%20b.png",))],
        figures=[("figures/a b.png", (40, 20))],
    )
    desc = _describe(_build(folder, spec), tmp_path)
    assert [s["kind"] for s in desc["slides"]].count("figure") == 1


def test_failed_write_keeps_the_old_deck(tmp_path, monkeypatch):
    """Scenario: Failed write keeps the old deck (build error, check_deck problem, PermissionError)."""
    deck = _deck()
    folder = _good_folder(tmp_path)
    target = folder / "report.pptx"
    target.write_bytes(b"old deck")
    before = {p.name for p in folder.iterdir()}

    def leftovers():
        return sorted({p.name for p in folder.iterdir()} - before)

    (folder / "figures" / "lift.png").rename(folder / "figures" / "gone.png")
    with pytest.raises(FileNotFoundError):
        _write(folder)
    assert target.read_bytes() == b"old deck" and leftovers() == []
    (folder / "figures" / "gone.png").rename(folder / "figures" / "lift.png")

    monkeypatch.setattr(deck, "check_deck", lambda path: ["slide 1: broken on purpose"])
    with pytest.raises(ValueError, match="broken on purpose"):
        _write(folder)
    assert target.read_bytes() == b"old deck" and leftovers() == []
    monkeypatch.undo()

    def denied(src, dst):
        raise PermissionError(13, "The process cannot access the file", str(dst))

    monkeypatch.setattr(deck.os, "replace", denied)
    with pytest.raises(PermissionError):
        _write(folder)
    assert target.read_bytes() == b"old deck" and leftovers() == []


def test_python_pptx_missing(tmp_path, monkeypatch):
    """Scenario: python-pptx missing."""
    folder = _good_folder(tmp_path)
    monkeypatch.setitem(sys.modules, "pptx", None)
    with pytest.raises(ImportError, match="dev"):
        _build(folder)


# ---------------------------------------------------------------------------
# Deck Animation
# ---------------------------------------------------------------------------


def test_every_bullet_is_click_animated(tmp_path):
    """Scenario: Every bullet is click-animated (a maximal deck: 3, 4 and 3 bullets)."""
    items = [_item(f"Item {i}") for i in range(5)]
    folder, spec = _synthetic(
        tmp_path, items, also="a; b; c; d", bullets=("x.", "y.", "z.")
    )
    desc = _describe(_build(folder, spec), tmp_path)
    for slide in desc["slides"]:
        expected = {"item": [0, 1, 2], "also": [0, 1, 2, 3], "next": [0, 1, 2]}.get(
            slide["kind"], []
        )
        assert slide["animated"] == expected, slide
        assert len(slide["bullets"]) == len(expected)
    assert _deck().check_deck(tmp_path / "deck.pptx") == []


def test_missing_animation_detected(tmp_path):
    """Scenario: Missing animation detected."""
    data = _build(_good_folder(tmp_path))

    def drop_last_click(name, blob):
        if name != "ppt/slides/slide2.xml":
            return blob
        from lxml import etree

        root = etree.fromstring(blob)
        click_group = root.xpath(
            "//p:pRg[@st='2']/ancestor::p:par"
            "[p:cTn/p:stCondLst/p:cond[@delay='indefinite']][1]",
            namespaces={"p": P[1:-1]},
        )[0]
        click_group.getparent().remove(click_group)
        return etree.tostring(
            root, xml_declaration=True, encoding="UTF-8", standalone=True
        )

    broken = tmp_path / "broken.pptx"
    broken.write_bytes(_rezip(data, drop_last_click))
    problems = _deck().check_deck(broken)
    assert any("slide 2" in p and "paragraph 2" in p for p in problems), problems


# ---------------------------------------------------------------------------
# Deck Speaker Notes
# ---------------------------------------------------------------------------


def test_notes_on_every_slide(tmp_path):
    """Scenario: Notes on every slide."""
    folder = _good_folder(tmp_path)
    desc = _describe(_build(folder), tmp_path)
    assert all(s["notes"].strip() for s in desc["slides"])
    spec = _spec(folder)
    items = [s for s in desc["slides"] if s["kind"] == "item"]
    for ref in spec["references"]:
        holder = next(
            s for s in items if s["title"] in wr.render_inline(ref["item_title"])
        )
        assert ref["url"] in holder["notes"]


def test_optional_blocks(tmp_path):
    """Scenario: Optional blocks."""
    items = [
        _item("With", result="RMSE 0.1 (1 seed).", plain="Plain.", defined="Defined."),
        _item("Without"),
    ]
    folder, spec = _synthetic(tmp_path, items)
    desc = _describe(_build(folder, spec), tmp_path)
    with_notes = desc["slides"][1]["notes"]
    without = desc["slides"][2]["notes"]
    assert with_notes.index("IN PLAIN TERMS") < with_notes.index("THE ERROR, DEFINED")
    assert "IN PLAIN TERMS" not in without and "THE ERROR, DEFINED" not in without
    assert with_notes.startswith("WHAT TO SAY\n1. Why: A reason.\n2. Result: ")
    assert "\n\nSOURCES\n" in with_notes


def test_title_notes(tmp_path):
    """Scenario: Title notes."""
    excluded = [
        {
            "number": 250,
            "title": "chore: archive x",
            "url": "https://x.org/pull/250",
            "reason": "archive",
        },
        {
            "number": 243,
            "title": "docs: y",
            "url": "https://x.org/pull/243",
            "reason": "docs-only",
        },
    ]
    folder, spec = _synthetic(tmp_path, [_item("One")], excluded=excluded)
    notes = _describe(_build(folder, spec), tmp_path)["slides"][0]["notes"]
    assert "#250 chore: archive x: archive, https://x.org/pull/250" in notes
    assert "#243 docs: y: docs-only, https://x.org/pull/243" in notes
    assert notes.startswith("WHAT TO SAY\nWindow: 2026-11-30 to 2026-12-07")
    assert "\n1. One\n" in notes
    folder2, spec2 = _synthetic(tmp_path / "b", [_item("One")])
    notes2 = _describe(_build(folder2, spec2), tmp_path, "b.pptx")["slides"][0]["notes"]
    assert "EXCLUDED PRS\nNone." in notes2


def test_sources_without_a_url(tmp_path):
    """Scenario: Sources without a URL (a vault entry names only its commit)."""
    refs = [
        {
            "kind": "run",
            "item_title": "Run",
            "ref": "run_metadata.json",
            "sources": [
                {"repo": "mosquito-cfd", "path": "docs/x.md", "commit": "a" * 40},
                {"repo": "vault", "path": "private/runs/a.json", "commit": "b" * 40},
            ],
        }
    ]
    folder, spec = _synthetic(tmp_path, [_item("Run")], refs=refs)
    notes = _describe(_build(folder, spec), tmp_path)["slides"][1]["notes"]
    assert f"mosquito-cfd docs/x.md @ {'a' * 40}" in notes
    assert f"vault @ {'b' * 40}" in notes
    assert "private/runs" not in notes


def test_figure_details(tmp_path):
    """Scenario: Figure details (generated; reused; reused with provisional_pr)."""
    item = _item("Figs", images=("figures/g.png", "figures/r.png", "figures/p.png"))
    folder, spec = _synthetic(
        tmp_path,
        [item],
        figures=[
            ("figures/g.png", (40, 20)),
            ("figures/r.png", (40, 20)),
            ("figures/p.png", (40, 20)),
        ],
    )
    for fig, extra in zip(
        spec["figures"][1:],
        ({}, {"provisional_pr": 260}),
        strict=True,
    ):
        for key in ("script", "script_sha256", "inputs"):
            fig.pop(key)
        fig.update(
            origin="reused",
            label_check="visual",
            source_repo="mosquito-cfd",
            source_path="docs/figures/old.png",
            source_commit="c" * 40,
            **extra,
        )
    notes = [
        s["notes"]
        for s in _describe(_build(folder, spec), tmp_path)["slides"]
        if s["kind"] == "figure"
    ]
    assert (
        "script: scripts/x.py" in notes[0]
        and "in.csv" in notes[0]
        and "data/" not in notes[0]
    )
    assert f"source: docs/figures/old.png @ {'c' * 40}" in notes[1]
    assert "provisional_pr" not in notes[1]
    assert "provisional_pr: 260" in notes[2]
    assert all(n.startswith("WHAT TO SAY\nCaption of figures/") for n in notes)


# ---------------------------------------------------------------------------
# Deck Determinism
# ---------------------------------------------------------------------------

_BUILD_SCRIPT = """\
import json, sys
from datetime import date
from pathlib import Path
from mosquito_cfd import weekly_report as wr
from mosquito_cfd.weekly_report_deck import build_deck
folder = Path(sys.argv[1])
spec = json.loads((folder / "spec.json").read_text(encoding="utf-8"))
glyphs = frozenset(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["codepoints"])
window = wr.ReportWindow(date(2026, 11, 30), date(2026, 12, 7), "fallback_7d")
sys.stdout.buffer.write(build_deck(folder, spec, glyphs=glyphs, window=window))
"""


def test_deterministic_bytes(tmp_path):
    """Scenario: Deterministic bytes (two subprocesses, different PYTHONHASHSEED)."""
    import os

    folder = _good_folder(tmp_path)
    script = tmp_path / "build.py"
    script.write_text(_BUILD_SCRIPT, encoding="utf-8")
    outputs = []
    for seed in ("1", "98765"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        proc = subprocess.run(
            [sys.executable, str(script), str(folder), str(CHARMAP)],
            capture_output=True,
            env=env,
            check=True,
        )
        outputs.append(proc.stdout)
    assert outputs[0] == outputs[1] and outputs[0][:2] == b"PK"


def test_zip_members_and_core_properties(tmp_path):
    """Scenario: Zip members and core properties."""
    from datetime import datetime

    from pptx import Presentation

    data = _build(_good_folder(tmp_path))
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            assert info.date_time == (1980, 1, 1, 0, 0, 0), info.filename
            assert info.compress_type == zipfile.ZIP_DEFLATED, info.filename
            assert info.create_system == 0, info.filename
            assert info.external_attr == 0o600 << 16, info.filename
    props = Presentation(io.BytesIO(data)).core_properties
    assert props.title == "Weekly report, 2026-12-07 (window 2026-11-30 to 2026-12-07)"
    for field in (
        "author",
        "last_modified_by",
        "comments",
        "subject",
        "keywords",
        "category",
    ):
        assert getattr(props, field) == "", field
    assert props.revision == 1
    assert props.created == props.modified == datetime(2026, 12, 7, 0, 0, 0)


# ---------------------------------------------------------------------------
# Deck Font and Checks
# ---------------------------------------------------------------------------


def _golden_description(tmp_path: Path) -> dict:
    return _describe(_build(_good_folder(tmp_path)), tmp_path)


def test_golden_structure(tmp_path):
    """Scenario: Golden structure (regenerate with the command in this module's docstring)."""
    got = _golden_description(tmp_path)
    expected = json.loads((GOOD / "deck.json").read_text(encoding="utf-8"))
    assert got == expected
    assert _deck().check_deck(tmp_path / "deck.pptx") == []


def test_font_on_every_run(tmp_path):
    """Scenario: Font on every run."""
    desc = _golden_description(tmp_path)
    for slide in desc["slides"]:
        assert slide["fonts"] == ["STIX Two Text"], slide["kind"]
    sizes = sorted({size for slide in desc["slides"] for size in slide["sizes"]})
    assert sizes == [16, 24, 32]


def test_float_coordinate_detected(tmp_path):
    """Scenario: Float coordinate detected."""
    data = _build(_good_folder(tmp_path))

    def floaty(name, blob):
        if name == "ppt/slides/slide2.xml":
            return re.sub(rb'<a:off x="\d+"', b'<a:off x="1.5"', blob, count=1)
        return blob

    broken = tmp_path / "float.pptx"
    broken.write_bytes(_rezip(data, floaty))
    problems = _deck().check_deck(broken)
    assert any("slide 2" in p and "1.5" in p for p in problems), problems


def _alter(tmp_path, data, name, edit):
    path = tmp_path / name
    path.write_bytes(_rezip(data, edit))
    return _deck().check_deck(path)


def test_each_check_deck_rule_detects(tmp_path):
    """Scenario: Each check_deck rule detects."""
    data = _build(_good_folder(tmp_path))
    item = "ppt/slides/slide2.xml"
    figure = "ppt/slides/slide4.xml"

    def on(target, fn):
        return lambda name, blob: fn(blob) if name == target else blob

    no_bld = on(
        item, lambda b: re.sub(rb"<p:bldLst>.*?</p:bldLst>", b"", b, flags=re.S)
    )
    wrong_spid = on(item, lambda b: re.sub(rb'(<p:bldP spid=")\d+', rb"\g<1>9999", b))
    calibri = on(
        item, lambda b: b.replace(b'typeface="STIX Two Text"', b'typeface="Calibri"', 1)
    )

    def empty_notes(name, blob):
        if re.fullmatch(r"ppt/notesSlides/notesSlide2\.xml", name):
            return re.sub(rb"<a:t>[^<]*</a:t>", b"<a:t></a:t>", blob)
        return blob

    def two_pictures(name, blob):
        if name != figure:
            return blob
        pic = re.search(rb"<p:pic>.*?</p:pic>", blob, re.S).group(0)
        second = re.sub(rb'(<p:cNvPr id=")\d+', rb"\g<1>99", pic)
        return blob.replace(pic, pic + second)

    for label, edit in (
        ("bldLst", no_bld),
        ("spid", wrong_spid),
        ("notes", empty_notes),
        ("font", calibri),
        ("pictures", two_pictures),
    ):
        problems = _alter(tmp_path, data, f"{label}.pptx", edit)
        assert problems, label
        assert all(re.search(r"slide \d+", p) for p in problems), (label, problems)
    clean = tmp_path / "clean.pptx"
    clean.write_bytes(data)
    assert _deck().check_deck(clean) == []


def test_missing_glyph_fails_the_build(tmp_path):
    """Scenario: Missing glyph fails the build (slide text only; notes are exempt)."""
    glyphs = _glyphs() - {0x2080}
    for where in ("result", "title", "caption", "also"):
        folder, spec = _synthetic(
            tmp_path / where,
            [
                _item(
                    "T₀" if where == "title" else "T",
                    images=("figures/a.png",),
                    result="φ₀ here." if where == "result" else "R.",
                )
            ],
            also="φ₀ part" if where == "also" else None,
            figures=[("figures/a.png", (40, 20))],
        )
        if where == "caption":
            spec["figures"][0]["caption"] = "Caption with φ₀."
        if where == "title":  # no figure slide, so only the item slide shows the title
            (folder / "report.md").write_text(
                (folder / "report.md")
                .read_text(encoding="utf-8")
                .replace("![figure](figures/a.png)\n", ""),
                encoding="utf-8",
                newline="\n",
            )
            spec["figures"] = []
        with pytest.raises(ValueError, match=re.escape("U+2080")) as err:
            _build(folder, spec, glyphs=glyphs)
        assert "₀" in str(err.value) and "slide" in str(err.value)
        if where == "title":
            assert "slide 2 (item)" in str(err.value)
    folder, spec = _synthetic(
        tmp_path / "notes", [_item("T", plain="Only in notes: φ₀.")]
    )
    _build(folder, spec, glyphs=glyphs)


def test_unsupported_math_symbol_gets_a_hint(tmp_path):
    """Scenario: Unsupported math symbol gets a hint."""
    folder, spec = _synthetic(tmp_path, [_item("Approx", result="Speed ≈ 2 m/s.")])
    with pytest.raises(ValueError, match=re.escape("U+2248")) as err:
        _build(folder, spec)
    assert "about" in str(err.value)


def test_stix_two_text_has_the_house_notation():
    """Scenario: STIX Two Text has the house notation (and the fixture's shape)."""
    data = json.loads(CHARMAP.read_text(encoding="utf-8"))
    assert set(data) == {"release", "source_url", "files", "freetype", "codepoints"}
    assert data["release"] == "v2.13b171"
    assert [f["name"] for f in data["files"]] == [
        "STIXTwoText-Regular.ttf",
        "STIXTwoText-Bold.ttf",
        "STIXTwoText-Italic.ttf",
        "STIXTwoText-BoldItalic.ttf",
    ]
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) for f in data["files"])
    codes = data["codepoints"]
    assert codes == sorted(set(codes))
    for ch in "τφ₀αν*λNR²–×μ·°":
        assert ord(ch) in codes, ch
    assert ord("≈") not in codes


def test_glyph_intersection():
    """Scenario: Glyph intersection."""
    import matplotlib
    from matplotlib.ft2font import FT2Font

    ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    paths = [ttf / "STIXGeneral.ttf", ttf / "STIXGeneralBol.ttf"]
    maps = [set(FT2Font(str(p)).get_charmap()) for p in paths]
    got = _deck().deck_font_glyphs(paths=paths)
    assert got == frozenset(maps[0] & maps[1])
    assert got != frozenset(maps[0] | maps[1])


def test_deck_font_not_installed(tmp_path, monkeypatch):
    """Scenario: Deck font not installed (wrong family and unreadable files are skipped)."""
    import matplotlib
    from matplotlib import font_manager

    bad = tmp_path / "bad.ttf"
    bad.write_bytes(b"")
    general = str(
        Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "STIXGeneral.ttf"
    )
    monkeypatch.setattr(
        font_manager, "findSystemFonts", lambda *a, **k: [general, str(bad)]
    )
    fake = font_manager.FontEntry(fname=general, name="STIX Two Text")
    monkeypatch.setattr(font_manager.fontManager, "ttflist", [fake])
    with pytest.raises(LookupError, match=re.escape("STIX Two Text")):
        _deck().deck_font_glyphs()


def test_deck_font_found_by_a_live_scan(monkeypatch):
    """The scan reads findSystemFonts (a newly installed font is not in the cached ttflist)."""
    import matplotlib.ft2font
    from matplotlib import font_manager

    class FakeFont:
        def __init__(self, path):
            self.family_name = "STIX Two Text" if "Fake" in str(path) else "Other"

        def get_charmap(self):
            return {65: 1, 0x2080: 2}

    monkeypatch.setattr(
        font_manager, "findSystemFonts", lambda *a, **k: ["C:/fonts/FakeTwo.ttf"]
    )
    monkeypatch.setattr(font_manager.fontManager, "ttflist", [])
    monkeypatch.setattr(matplotlib.ft2font, "FT2Font", FakeFont)
    assert _deck().deck_font_glyphs() == frozenset({65, 0x2080})
    assert _deck().deck_font_files() == [Path("C:/fonts/FakeTwo.ttf")]


def test_deck_font_version_is_sorted(monkeypatch):
    """tool_versions.deck_font: sorted, distinct name-ID-5 strings, whatever the scan order."""
    import matplotlib.ft2font
    from matplotlib import font_manager

    versions = {
        "A.ttf": {(3, 1, 0x409, 5): "Version 2.13".encode("utf-16-be")},
        "B.ttf": {(1, 0, 0, 5): b"Version 2.12"},
        "C.ttf": {(3, 1, 0x409, 5): "Version 2.13".encode("utf-16-be")},
        "D.ttf": {(1, 0, 0, 5): b"Version 2.10"},
        "E.ttf": {(3, 1, 0x409, 5): "Version 2.15".encode("utf-16-be")},
        "F.ttf": {(1, 0, 0, 5): b"Version 2.11"},
        "G.ttf": {(3, 1, 0x409, 5): "Version 2.14".encode("utf-16-be")},
    }
    expected = "; ".join(f"Version 2.1{i}" for i in range(6))

    class FakeFont:
        def __init__(self, path):
            self.name = Path(path).name
            self.family_name = "STIX Two Text"

        def get_sfnt(self):
            return versions[self.name]

        def get_charmap(self):
            return {65: 1}

    monkeypatch.setattr(matplotlib.ft2font, "FT2Font", FakeFont)
    paths = [f"C:/f/{name}" for name in versions]
    for order in (paths, list(reversed(paths))):
        monkeypatch.setattr(font_manager, "findSystemFonts", lambda *a, o=order, **k: o)
        assert _deck().deck_font_version() == expected
    monkeypatch.setattr(font_manager, "findSystemFonts", lambda *a, **k: [])
    assert _deck().deck_font_version() == "not installed"


def test_import_is_lazy():
    """Importing the deck module loads neither pptx, lxml nor matplotlib (task 4.4, revised)."""
    code = (
        "import sys\n"
        "import mosquito_cfd.weekly_report, mosquito_cfd.weekly_report_deck\n"
        "bad = [m for m in ('pptx', 'lxml', 'matplotlib') if m in sys.modules]\n"
        "print(','.join(bad))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == ""


if __name__ == "__main__" and "--regenerate-golden" in sys.argv:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        description = _golden_description(Path(tmp))
    (GOOD / "deck.json").write_text(
        json.dumps(description, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print("wrote", GOOD / "deck.json")
