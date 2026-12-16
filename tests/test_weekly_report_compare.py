"""Tests for ``compare_deck`` and the deck check script (House Style Deck).

CI runs neither Node nor PowerPoint. ``good/observed.json`` is what PowerPoint read back from the
``good/`` deck, so ``compare_deck`` is tested against a real read-back without either.
"""

from __future__ import annotations

import copy
import getpass
import hashlib
import json
import re
import struct
import subprocess
import sys
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path

import pytest

from mosquito_cfd import weekly_report_deck as deck

ROOT = Path(__file__).resolve().parents[1]
GOOD = ROOT / "tests" / "fixtures" / "weekly_report" / "good"
CHECK_SCRIPT = ROOT / "scripts" / "weekly_report_deck_check.ps1"

RECAPTURE = (
    "Recapture: copy tests/fixtures/weekly_report/good into a scratch git repo, run "
    "`weekly_report.py deck --plan-only --deck-style <vault>/deck-style` there, build with "
    "`node make_deck.js` (NODE_PATH=<vault>/deck-style/node_modules), then run "
    "`powershell.exe -File scripts/weekly_report_deck_check.ps1 -Deck <abs report.pptx> "
    "-Out <abs observed.json> -Preview <abs dir>` and copy observed.json here with LF line "
    "endings (the script writes CRLF)."
)

# Slides of the good/ deck, 1-based.
TITLE, TERMS, ITEM, NO_FIGURE, CLOSING = 1, 2, 3, 4, 5


def _plan() -> dict:
    return json.loads((GOOD / "deck.json").read_text(encoding="utf-8"))


def _observed() -> list:
    return json.loads((GOOD / "observed.json").read_text(encoding="utf-8-sig"))


def test_plan_and_deck_agree():
    """Scenario: Plan and deck agree.

    ``good/observed.json`` was captured on 2026-12-15 from the deck the vault helper built
    (``deck-style`` at vault commit ``0a3fc77``; pptxgenjs 4.0.1, jszip 3.10.2, Node
    v22.17.1) and read back by ``scripts/weekly_report_deck_check.ps1`` in PowerPoint 16.0
    (build 20625) on Windows 11, then saved with LF line endings. To recapture it, follow
    ``RECAPTURE``.
    """
    assert deck.compare_deck(_plan(), _observed()) == ([], []), RECAPTURE


def _slide(observed: list, number: int) -> dict:
    return observed[number - 1]


def _drop_last_item(o):
    del o[NO_FIGURE - 1]


def _retitle(o):
    _slide(o, ITEM)["title"] = "Another claim"


def _drop_link(o):
    _slide(o, ITEM)["hyperlinks"].pop()


def _drop_terms_link(o):
    _slide(o, TERMS)["hyperlinks"].pop()


def _swap_closing_links(o):
    links = _slide(o, CLOSING)["hyperlinks"]
    links[0], links[1] = links[1], links[0]


def _join_note_lines(o):
    slide = _slide(o, ITEM)
    slide["notes"] = slide["notes"].replace("\n", " ", 1)


def _swap_links(o):
    links = _slide(o, ITEM)["hyperlinks"]
    links[0], links[1] = links[1], links[0]


def _drop_closing_link(o):
    _slide(o, CLOSING)["hyperlinks"].pop()


def _drop_figure(o):
    _slide(o, ITEM)["pictures"] -= 1


def _drop_line_image(o):
    _slide(o, TERMS)["pictures"] -= 1


def _change_note(o):
    _slide(o, ITEM)["notes"] += " (edited)"


def _stix(o):
    _slide(o, ITEM)["fonts"] = ["Calibri", "STIX Two Text"]


def _arial(o):
    _slide(o, ITEM)["fonts"] = [deck.DECK_FONT, "Arial"]


def _drop_terms(o):
    del o[TERMS - 1]


def _retitle_terms(o):
    _slide(o, TERMS)["title"] = "Symbols"


def _drop_build(o):
    _slide(o, ITEM)["builds"].pop()


def _swap_builds(o):
    b = _slide(o, ITEM)["builds"]
    b[0], b[1] = b[1], b[0]


def _set_build(key, value):
    def change(o):
        _slide(o, ITEM)["builds"][1][key] = value

    return change


def _build_row_string(o):
    _slide(o, ITEM)["builds"][0] = "key"


def _build_row_without_click(o):
    del _slide(o, ITEM)["builds"][0]["click"]


def _title_build(o):
    _slide(o, TITLE)["builds"] = [copy.deepcopy(_slide(o, ITEM)["builds"][0])]


def _text_entry(o, number, name):
    return next(e for e in _slide(o, number)["texts"] if e["name"] == name)


def _set_text(number, name, text):
    def change(o):
        _text_entry(o, number, name)["text"] = text

    return change


def _drop_text(number, name):
    def change(o):
        texts = _slide(o, number)["texts"]
        texts.remove(_text_entry(o, number, name))

    return change


def _swap_texts(o):
    texts = _slide(o, CLOSING)["texts"]
    texts[0], texts[1] = texts[1], texts[0]


def _image_line_as_text(o):
    _slide(o, ITEM)["texts"].insert(0, {"name": "key", "text": "Peak lab-frame C_L"})


def _duplicate_text(o):
    texts = _slide(o, NO_FIGURE)["texts"]
    texts.append(copy.deepcopy(texts[-1]))


def _set_key(number, key, value):
    def change(o):
        _slide(o, number)[key] = value

    return change


def _drop_key(number, key):
    def change(o):
        del _slide(o, number)[key]

    return change


def _count_problem(problems):
    return any("slide count" in p for p in problems)


def _names(number: int, *words: str) -> Callable[[list[str]], bool]:
    def check(problems):
        return any(
            re.search(rf"\bslide {number}\b", p) and all(w in p for w in words)
            for p in problems
        )

    return check


COMPARE_RULES = [
    ("last item slide removed", _drop_last_item, _count_problem),
    ("item title changed", _retitle, _names(ITEM, "title")),
    ("item hyperlink dropped", _drop_link, _names(ITEM, "hyperlinks")),
    ("item hyperlinks swapped", _swap_links, _names(ITEM, "hyperlinks")),
    ("closing hyperlink dropped", _drop_closing_link, _names(CLOSING, "hyperlinks")),
    ("closing hyperlinks swapped", _swap_closing_links, _names(CLOSING, "hyperlinks")),
    ("definitions hyperlink dropped", _drop_terms_link, _names(TERMS, "hyperlinks")),
    ("note lines joined", _join_note_lines, _names(ITEM, "notes")),
    ("figure picture removed", _drop_figure, _names(ITEM, "pictures")),
    ("line-image picture removed", _drop_line_image, _names(TERMS, "pictures")),
    ("note changed", _change_note, _names(ITEM, "notes")),
    ("font STIX Two Text", _stix, _names(ITEM, "STIX Two Text")),
    ("font Arial", _arial, _names(ITEM, "Arial")),
    ("definitions slide removed", _drop_terms, _count_problem),
    ("definitions title changed", _retitle_terms, _names(TERMS, "title")),
    ("build removed", _drop_build, _names(ITEM, "builds")),
    ("builds swapped", _swap_builds, _names(ITEM, "builds")),
    ("build not on click", _set_build("click", False), _names(ITEM, "builds")),
    ("build not an entrance", _set_build("entrance", False), _names(ITEM, "builds")),
    ("build effect Fly", _set_build("effect", 2), _names(ITEM, "builds")),
    ("build duration 0.5", _set_build("duration", 0.5), _names(ITEM, "builds")),
    ("builds row a string", _build_row_string, _names(ITEM, "builds")),
    ("builds row without click", _build_row_without_click, _names(ITEM, "builds")),
    ("builds duration a string", _set_build("duration", "0.3"), _names(ITEM, "builds")),
    ("build on the title slide", _title_build, _names(TITLE, "builds")),
    (
        "hyperlinks a string",
        _set_key(ITEM, "hyperlinks", "x"),
        _names(ITEM, "hyperlinks"),
    ),
    ("fonts null", _set_key(ITEM, "fonts", None), _names(ITEM, "fonts")),
    ("notes missing", _drop_key(ITEM, "notes"), _names(ITEM, "notes")),
    (
        "panel text changed",
        _set_text(ITEM, "panel-2", "Lift peaks once per beat"),
        _names(ITEM, "panel-2", "Lift peaks once per beat"),
    ),
    (
        "scope text changed",
        _set_text(ITEM, "scope", "Synthetic curve; CFD"),
        _names(ITEM, "scope"),
    ),
    ("scope text dropped", _drop_text(ITEM, "scope"), _names(ITEM, "text")),
    (
        "term text changed",
        _set_text(TERMS, "term-2", "analytic curve"),
        _names(TERMS, "term-2"),
    ),
    (
        "no-figure key changed",
        _set_text(NO_FIGURE, "key", "Something else"),
        _names(NO_FIGURE, "key"),
    ),
    (
        "closing next changed",
        _set_text(CLOSING, "next-1", "Decide later."),
        _names(CLOSING, "next-1"),
    ),
    ("closing texts swapped", _swap_texts, _names(CLOSING, "text")),
    ("image line drawn as text", _image_line_as_text, _names(ITEM, "text", "key")),
    ("named text shape twice", _duplicate_text, _names(NO_FIGURE, "text")),
    ("texts missing", _drop_key(ITEM, "texts"), _names(ITEM, "texts")),
    ("texts a string", _set_key(ITEM, "texts", "panel-2"), _names(ITEM, "texts")),
    (
        "texts entry without text",
        _set_key(ITEM, "texts", [{"name": "panel-2"}]),
        _names(ITEM, "texts"),
    ),
    (
        "texts entry name not a string",
        _set_key(ITEM, "texts", [{"name": 2, "text": "x"}]),
        _names(ITEM, "texts"),
    ),
    (
        "title slide title changed",
        _set_key(TITLE, "title", "Other"),
        _names(TITLE, "title"),
    ),
    (
        "closing title changed",
        _set_key(CLOSING, "title", "Next"),
        _names(CLOSING, "title"),
    ),
    (
        "byline date changed",
        _set_text(TITLE, "byline", "8 December 2026"),
        _names(TITLE, "byline"),
    ),
    ("byline dropped", _drop_text(TITLE, "byline"), _names(TITLE, "text")),
    (
        "footer page changed",
        _set_text(ITEM, "footer", "9 | 2026-12-07"),
        _names(ITEM, "footer"),
    ),
    (
        "footer date changed",
        _set_text(CLOSING, "footer", "4 | 2026-12-08"),
        _names(CLOSING, "footer"),
    ),
    ("footer dropped", _drop_text(TERMS, "footer"), _names(TERMS, "text")),
    (
        "link text changed",
        _set_text(ITEM, "links", "#231   #999"),
        _names(ITEM, "links"),
    ),
    (
        "definitions link text changed",
        _set_text(TERMS, "links", "#231"),
        _names(TERMS, "links"),
    ),
    ("fonts empty", _set_key(ITEM, "fonts", []), _names(ITEM, "fonts")),
    ("title slide fonts empty", _set_key(TITLE, "fonts", []), _names(TITLE, "fonts")),
    (
        "title slide gains a named text",
        _set_key(TITLE, "texts", [{"name": "next-1", "text": "x"}]),
        _names(TITLE, "text"),
    ),
]


@pytest.mark.parametrize(
    ("change", "found"),
    [(c, f) for _, c, f in COMPARE_RULES],
    ids=[name for name, _, _ in COMPARE_RULES],
)
def test_each_compare_rule_detects(change, found):
    """Scenario: Each compare rule detects."""
    observed = _observed()
    change(observed)
    problems, extra = deck.compare_deck(_plan(), observed)
    assert found(problems), problems
    assert extra == []


def test_a_good_deck_has_no_problem_under_any_rule_check():
    """Each detector above is silent on the unchanged read-back (no detector is always true)."""
    problems, _ = deck.compare_deck(_plan(), _observed())
    for name, _, found in COMPARE_RULES:
        assert not found(problems), name


def test_one_build_swap_is_one_problem():
    observed = _observed()
    _swap_builds(observed)
    problems, _ = deck.compare_deck(_plan(), observed)
    assert len(problems) == 1, problems


def test_build_duration_within_tolerance():
    observed = _observed()
    _slide(observed, ITEM)["builds"][0]["duration"] = 0.305
    assert deck.compare_deck(_plan(), observed) == ([], [])


@pytest.mark.parametrize("value", [True, 10.0, "10"])
def test_build_effect_must_be_an_int(value):
    observed = _observed()
    _slide(observed, ITEM)["builds"][0]["effect"] = value
    problems, _ = deck.compare_deck(_plan(), observed)
    assert _names(ITEM, "builds")(problems), problems


@pytest.mark.parametrize("flag", ["click", "entrance"])
@pytest.mark.parametrize("value", [1, "true", None])
def test_build_flags_must_be_bools(flag, value):
    observed = _observed()
    _slide(observed, ITEM)["builds"][0][flag] = value
    problems, _ = deck.compare_deck(_plan(), observed)
    assert _names(ITEM, "builds")(problems), problems


@pytest.mark.parametrize(
    "observed",
    [None, "slides", {"index": 1}, [1, 2, 3, 4, 5], [None] * 5],
    ids=["null", "string", "object", "ints", "nulls"],
)
def test_malformed_observed_is_one_problem_never_raises(observed):
    problems, extra = deck.compare_deck(_plan(), observed)
    assert problems and extra == []


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("title", None),
        ("title", 3),
        ("pictures", "3"),
        ("pictures", True),
        ("pictures", None),
        ("hyperlinks", [1]),
        ("fonts", "Calibri"),
        ("notes", ["a"]),
        ("builds", None),
        ("builds", "key"),
    ],
)
def test_malformed_key_names_slide_and_key(key, value):
    observed = _observed()
    _slide(observed, ITEM)[key] = value
    problems, _ = deck.compare_deck(_plan(), observed)
    assert _names(ITEM, key)(problems), problems


@pytest.mark.parametrize(
    ("key", "value"),
    [("pictures", True), ("hyperlinks", [1]), ("fonts", [1]), ("hyperlinks", [None])],
)
def test_malformed_key_on_a_slide_whose_value_is_not_compared(key, value):
    """The title slide's pictures and hyperlinks are not compared: only the type check sees them."""
    observed = _observed()
    _slide(observed, TITLE)[key] = value
    problems, _ = deck.compare_deck(_plan(), observed)
    assert any(p.startswith(f"slide {TITLE}: {key} is not") for p in problems), problems


@pytest.mark.parametrize(("key", "value"), [("duration", True), ("effect", True)])
def test_a_bool_is_not_a_number_in_a_build_row(key, value):
    observed = _observed()
    _slide(observed, ITEM)["builds"][0][key] = value
    problems, _ = deck.compare_deck(_plan(), observed)
    assert any(p.startswith(f"slide {ITEM}: builds is not") for p in problems), problems


def test_slide_not_an_object():
    observed = _observed()
    observed[ITEM - 1] = "slide"
    problems, _ = deck.compare_deck(_plan(), observed)
    assert any(re.search(rf"\bslide {ITEM}\b", p) for p in problems), problems


@pytest.mark.parametrize(
    "rewrite",
    [
        lambda s: s.replace("\n", "\r\n"),
        lambda s: s.replace("\n", "\r"),
        lambda s: s.replace("\n", "\x0b"),
        lambda s: s.replace("\n", "  \n") + "   ",
    ],
    ids=["crlf", "cr", "vt", "trailing-spaces"],
)
def test_tolerated_note_differences(rewrite):
    """Scenario: Tolerated differences (notes)."""
    observed = _observed()
    for slide in observed:
        slide["notes"] = rewrite(slide["notes"])
    assert deck.compare_deck(_plan(), observed) == ([], [])


def test_extra_slide_after_the_closing_slide():
    """Scenario: Tolerated differences (a hand-added slide)."""
    observed = _observed()
    extra = copy.deepcopy(_slide(observed, CLOSING))
    extra.update(
        index=6, title="Backup", fonts=["Arial"], builds=[], notes="", hyperlinks=[]
    )
    extra["texts"] = [{"name": "key", "text": "anything"}]
    observed.append(extra)
    assert deck.compare_deck(_plan(), observed) == ([], [6])


def test_extra_slides_are_not_checked_even_when_malformed():
    observed = _observed() + [None, {"index": 7}]
    assert deck.compare_deck(_plan(), observed) == ([], [6, 7])


def test_item_without_a_figure():
    """Scenario: Item without a figure."""
    plan = _plan()
    item = next(i for i in plan["items"] if i["no_figure"])
    assert item["figure"] is None and item["definitions"] is None
    lines = [item["key"], *item["panel"], *([item["scope"]] if item["scope"] else [])]
    assert all(not line["image"] for line in lines)
    assert _slide(_observed(), NO_FIGURE)["pictures"] == 0
    observed = _observed()
    _slide(observed, NO_FIGURE)["pictures"] = 1
    problems, _ = deck.compare_deck(plan, observed)
    assert _names(NO_FIGURE, "pictures")(problems), problems


def test_scope_image_counts_as_a_picture():
    """A scope line with math is drawn as an image, so it adds one expected picture."""
    plan = _plan()
    plan["items"][0]["scope"] = {
        "image": "deck/1-scope.png",
        "runs": [{"math": True, "text": "$x$"}],
        "source": "$x$",
    }
    problems, _ = deck.compare_deck(plan, _observed())
    assert _names(ITEM, "pictures")(problems), problems
    observed = _observed()
    _slide(observed, ITEM)["pictures"] += 1
    _drop_text(ITEM, "scope")(observed)
    assert deck.compare_deck(plan, observed) == ([], [])


def test_run_urls_follow_the_links_in_order():
    """An item slide's hyperlinks are its links, then every run url of its lines, in order."""
    plan = _plan()
    url = "https://github.com/talmolab/mosquito-cfd/pull/999"
    plan["items"][0]["panel"][1]["runs"].append({"text": "#999", "url": url})
    problems, _ = deck.compare_deck(plan, _observed())
    assert _names(ITEM, "hyperlinks")(problems), problems
    observed = _observed()
    _slide(observed, ITEM)["hyperlinks"].append(url)
    _text_entry(observed, ITEM, "panel-2")["text"] += "#999"
    assert deck.compare_deck(plan, observed) == ([], [])
    # The definitions slide shows only the item's links.
    assert _slide(observed, TERMS)["hyperlinks"] == [
        link["url"] for link in plan["items"][0]["links"]
    ]


def test_closing_links_are_also_then_next():
    plan = _plan()
    url = "https://github.com/talmolab/mosquito-cfd/issues/999"
    plan["closing"]["next"][0]["runs"].append({"text": "#999", "url": url})
    observed = _observed()
    _slide(observed, CLOSING)["hyperlinks"].append(url)
    _text_entry(observed, CLOSING, "next-1")["text"] += "#999"
    assert deck.compare_deck(plan, observed) == ([], [])
    _slide(observed, CLOSING)["hyperlinks"].insert(
        0, _slide(observed, CLOSING)["hyperlinks"].pop()
    )
    problems, _ = deck.compare_deck(plan, observed)
    assert _names(CLOSING, "hyperlinks")(problems), problems


def _plain(line) -> str:
    return "".join(run["text"] for run in line["runs"])


def test_named_text_shapes_follow_the_plan():
    """The read-back names exactly the plan's text lines, in order (image lines are pictures)."""
    plan = _plan()
    observed = _observed()
    item = plan["items"][0]
    want = [
        ("links", "#231   #237"),
        ("panel-2", _plain(item["panel"][1])),
        ("scope", _plain(item["scope"])),
        ("footer", "2 | 2026-12-07"),
    ]
    assert [(e["name"], e["text"]) for e in _slide(observed, ITEM)["texts"]] == want
    assert [e["name"] for e in _slide(observed, TERMS)["texts"]] == [
        "links",
        "term-2",
        "footer",
    ]
    assert _slide(observed, TITLE)["texts"] == [
        {"name": "byline", "text": "7 December 2026"}
    ]
    assert [e["name"] for e in _slide(observed, NO_FIGURE)["texts"]] == [
        "links",
        "key",
        "footer",
    ]
    assert [e["name"] for e in _slide(observed, CLOSING)["texts"]] == [
        "also-1",
        "also-2",
        "next-1",
        "footer",
    ]
    assert _slide(observed, TITLE)["title"] == deck.PROJECT_TITLE
    assert _slide(observed, CLOSING)["title"] == deck.CLOSING_TITLE


@pytest.mark.parametrize(
    "rewrite",
    [lambda s: s + "\r", lambda s: s + "\r\n", lambda s: s.replace(" ", "\x0b", 1)],
    ids=["cr", "crlf", "vt"],
)
def test_text_line_breaks_are_not_tolerated(rewrite):
    """A plan line is one paragraph with no break, so any break is a problem."""
    observed = _observed()
    entry = _text_entry(observed, ITEM, "scope")
    entry["text"] = rewrite(entry["text"])
    problems, _ = deck.compare_deck(_plan(), observed)
    assert _names(ITEM, "scope")(problems), problems


def test_text_equation_is_read_back_by_name():
    """A math-free equation is drawn as text named ``equation``, before the terms."""
    plan = _plan()
    defs = plan["items"][0]["definitions"]
    defs["equation"] = {
        "image": None,
        "runs": [{"text": "L = q S"}],
        "source": "L = q S",
    }
    observed = _observed()
    _slide(observed, TERMS)["pictures"] -= 1
    problems, _ = deck.compare_deck(plan, observed)
    assert _names(TERMS, "text")(problems), problems
    # After the link line, before the terms.
    _slide(observed, TERMS)["texts"].insert(1, {"name": "equation", "text": "L = q S"})
    assert deck.compare_deck(plan, observed) == ([], [])


# ---------------------------------------------------------------------------
# compare_media: the deck's pictures are the plan's files
# ---------------------------------------------------------------------------


def _media_folder(tmp_path: Path) -> tuple[dict, Path, dict[str, bytes]]:
    """A report folder holding a distinct file at each plan image and figure path."""
    plan = _plan()
    folder = tmp_path / "2026-12-07"
    files: dict[str, bytes] = {}
    paths = [
        line
        for item in plan["items"]
        for line in [
            item["key"],
            *item["panel"],
            item["scope"],
            *(
                [item["definitions"]["equation"], *item["definitions"]["terms"]]
                if item["definitions"]
                else []
            ),
        ]
        if line and line.get("image")
    ]
    names = [line["image"] for line in paths] + [
        item["figure"]["file"] for item in plan["items"] if item["figure"]
    ]
    for name in names:
        data = f"PNG bytes of {name}".encode()
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
        files[name] = data
    return plan, folder, files


# The pictures each plan slide of good/ holds, by shape name (the helper's objectName).
GOOD_PICTURES = {
    TERMS: {
        "equation": "deck/1-equation.png",
        "term-1": "deck/1-term-1.png",
        "term-3": "deck/1-term-3.png",
    },
    ITEM: {
        "figure": "figures/lift.png",
        "key": "deck/1-key.png",
        "panel-1": "deck/1-panel-1.png",
    },
}
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"


def _pptx(path: Path, slides: list[list[tuple[str, bytes]]]) -> Path:
    """A minimal deck: ``slides[k]`` holds the (shape name, picture bytes) of slide k + 1.

    The slide files are numbered in reverse, so only the presentation's slide list gives the
    order; each picture has its own media file.
    """
    count = len(slides)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        ids = "".join(
            f'<p:sldId id="{256 + k}" r:id="rId{k + 1}"/>' for k in range(count)
        )
        archive.writestr(
            "ppt/presentation.xml",
            f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>{ids}'
            "</p:sldIdLst></p:presentation>",
        )
        rels = "".join(
            f'<Relationship Id="rId{k + 1}" Type="slide" Target="slides/slide{count - k}.xml"/>'
            for k in range(count)
        )
        archive.writestr(
            "ppt/_rels/presentation.xml.rels",
            f'<Relationships xmlns="{PR}">{rels}</Relationships>',
        )
        media = 0
        for k, pictures in enumerate(slides):
            file = count - k
            pics, links = [], []
            for index, (name, data) in enumerate(pictures, start=1):
                media += 1
                archive.writestr(f"ppt/media/image-{media}.png", data)
                links.append(
                    f'<Relationship Id="rId{index}" Type="image" '
                    f'Target="../media/image-{media}.png"/>'
                )
                pics.append(
                    f'<p:pic><p:nvPicPr><p:cNvPr id="{index + 1}" name="{name}"/>'
                    f'</p:nvPicPr><p:blipFill><a:blip r:embed="rId{index}"/></p:blipFill>'
                    "</p:pic>"
                )
            archive.writestr(
                f"ppt/slides/slide{file}.xml",
                f'<p:sld xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:cSld><p:spTree>'
                + "".join(pics)
                + "</p:spTree></p:cSld></p:sld>",
            )
            archive.writestr(
                f"ppt/slides/_rels/slide{file}.xml.rels",
                f'<Relationships xmlns="{PR}">{"".join(links)}</Relationships>',
            )
    return path


def _good_slides(files: dict[str, bytes], count: int = CLOSING) -> list:
    return [
        [(name, files[file]) for name, file in GOOD_PICTURES.get(number, {}).items()]
        for number in range(1, count + 1)
    ]


def test_media_match_the_plan_files(tmp_path):
    plan, folder, files = _media_folder(tmp_path)
    assert len(files) == 6  # 5 math images and the figure
    assert (
        deck.compare_media(
            plan, folder, _pptx(tmp_path / "a.pptx", _good_slides(files))
        )
        == []
    )
    # Pictures on hand-added slides are not the plan's business.
    slides = [*_good_slides(files), [("photo", b"a hand-added picture")]]
    assert deck.compare_media(plan, folder, _pptx(tmp_path / "b.pptx", slides)) == []


def test_swapped_pictures_are_found(tmp_path):
    """Both files are in the deck, but on each other's shapes: each shape is named."""
    plan, folder, files = _media_folder(tmp_path)
    slides = _good_slides(files)
    item = dict(slides[ITEM - 1])
    item["key"], item["panel-1"] = item["panel-1"], item["key"]
    slides[ITEM - 1] = list(item.items())
    problems = deck.compare_media(plan, folder, _pptx(tmp_path / "a.pptx", slides))
    assert any(
        "slide 3" in p and "key" in p and "deck/1-key.png" in p for p in problems
    )
    assert any("slide 3" in p and "panel-1" in p for p in problems), problems


def test_picture_moved_to_another_slide_is_found(tmp_path):
    plan, folder, files = _media_folder(tmp_path)
    slides = _good_slides(files)
    moved = slides[TERMS - 1].pop()
    slides[ITEM - 1].append(moved)
    problems = deck.compare_media(plan, folder, _pptx(tmp_path / "a.pptx", slides))
    assert any("slide 2" in p and "term-3" in p for p in problems), problems
    assert any("slide 3" in p and "term-3" in p for p in problems), problems


@pytest.mark.parametrize("number", [TITLE, NO_FIGURE, CLOSING, ITEM])
def test_extra_picture_on_a_plan_slide_is_found(tmp_path, number):
    plan, folder, files = _media_folder(tmp_path)
    slides = _good_slides(files)
    slides[number - 1].append(("Picture 9", b"a stray picture"))
    problems = deck.compare_media(plan, folder, _pptx(tmp_path / "a.pptx", slides))
    assert any(f"slide {number}" in p and "Picture 9" in p for p in problems), problems


def test_picture_named_twice_is_found(tmp_path):
    plan, folder, files = _media_folder(tmp_path)
    slides = _good_slides(files)
    slides[ITEM - 1].append(("key", files["deck/1-key.png"]))
    problems = deck.compare_media(plan, folder, _pptx(tmp_path / "a.pptx", slides))
    assert any("slide 3" in p and "key" in p and "twice" in p for p in problems), (
        problems
    )


def test_missing_slide_pictures_are_found(tmp_path):
    plan, folder, files = _media_folder(tmp_path)
    slides = _good_slides(files, count=TERMS)
    problems = deck.compare_media(plan, folder, _pptx(tmp_path / "a.pptx", slides))
    assert any("slide 3" in p and "figure" in p for p in problems), problems


@pytest.mark.parametrize("name", ["figures/lift.png", "deck/1-term-3.png"])
def test_media_changed_is_named(tmp_path, name):
    plan, folder, files = _media_folder(tmp_path)
    changed = {k: v + b" changed" if k == name else v for k, v in files.items()}
    problems = deck.compare_media(
        plan, folder, _pptx(tmp_path / "a.pptx", _good_slides(changed))
    )
    digest = hashlib.sha256(files[name]).hexdigest()
    assert len(problems) == 1 and name in problems[0] and digest[:12] in problems[0]
    assert problems[0].startswith("media:"), problems


def test_media_of_a_file_that_is_not_a_zip(tmp_path):
    plan, folder, _ = _media_folder(tmp_path)
    bad = tmp_path / "bad.pptx"
    bad.write_bytes(b"PK not really a zip")
    problems = deck.compare_media(plan, folder, bad)
    assert len(problems) == 1 and "media" in problems[0] and "zip" in problems[0]


def test_media_of_a_zip_that_is_not_a_deck(tmp_path):
    plan, folder, _ = _media_folder(tmp_path)
    with zipfile.ZipFile(tmp_path / "a.pptx", "w") as archive:
        archive.writestr("ppt/media/image-1.png", b"x")
    problems = deck.compare_media(plan, folder, tmp_path / "a.pptx")
    assert len(problems) == 1 and problems[0].startswith("media:"), problems


@pytest.mark.parametrize(
    "part",
    [
        "ppt/presentation.xml",
        "ppt/_rels/presentation.xml.rels",
        "ppt/slides/slide1.xml",
        "ppt/slides/_rels/slide3.xml.rels",
    ],
)
def test_media_of_a_deck_with_malformed_xml(tmp_path, part):
    """A part that is not well-formed XML is one ``media:`` problem, not a traceback."""
    plan, folder, files = _media_folder(tmp_path)
    good = _pptx(tmp_path / "good.pptx", _good_slides(files))
    bad = tmp_path / "bad.pptx"
    with zipfile.ZipFile(good) as src, zipfile.ZipFile(bad, "w") as dst:
        for info in src.infolist():
            data = src.read(info)
            dst.writestr(info, data[:-7] if info.filename == part else data)
    problems = deck.compare_media(plan, folder, bad)
    assert len(problems) == 1 and problems[0].startswith("media:"), problems


def test_media_of_a_deck_with_an_unknown_encoding(tmp_path):
    """A part declaring an encoding Python does not know is one ``media:`` problem."""
    plan, folder, files = _media_folder(tmp_path)
    good = _pptx(tmp_path / "good.pptx", _good_slides(files))
    bad = tmp_path / "bad.pptx"
    with zipfile.ZipFile(good) as src, zipfile.ZipFile(bad, "w") as dst:
        for info in src.infolist():
            data = src.read(info)
            if info.filename == "ppt/presentation.xml":
                data = b'<?xml version="1.0" encoding="bogus"?><a/>'
            dst.writestr(info, data)
    problems = deck.compare_media(plan, folder, bad)
    assert len(problems) == 1 and problems[0].startswith("media:"), problems


def test_media_of_a_deck_with_corrupt_compressed_data(tmp_path):
    """A deflate stream that does not decompress is one ``media:`` problem."""
    plan, folder, files = _media_folder(tmp_path)
    good = _pptx(tmp_path / "good.pptx", _good_slides(files))
    bad = tmp_path / "bad.pptx"
    part = "ppt/presentation.xml"
    with zipfile.ZipFile(good) as src, zipfile.ZipFile(bad, "w") as dst:
        for info in src.infolist():
            dst.writestr(info.filename, src.read(info), zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(bad) as archive:
        info = archive.getinfo(part)
    raw = bytearray(bad.read_bytes())
    header = info.header_offset
    name_len, extra_len = struct.unpack("<HH", raw[header + 26 : header + 30])
    # 0xFF opens a final block of the reserved type 3, which zlib refuses.
    raw[header + 30 + name_len + extra_len] = 0xFF
    bad.write_bytes(bytes(raw))
    with zipfile.ZipFile(bad) as archive, pytest.raises(zlib.error):
        archive.read(part)
    problems = deck.compare_media(plan, folder, bad)
    assert len(problems) == 1 and problems[0].startswith("media:"), problems


def test_closing_without_also():
    plan = _plan()
    plan["closing"]["also"] = []
    plan["closing"]["builds"] = ["next-1"]
    observed = _observed()
    closing = _slide(observed, CLOSING)
    closing["hyperlinks"] = []
    closing["builds"] = [b for b in closing["builds"] if b["shape"] == "next-1"]
    closing["texts"] = [
        e for e in closing["texts"] if e["name"] in ("next-1", "footer")
    ]
    assert deck.compare_deck(plan, observed) == ([], [])


# ---------------------------------------------------------------------------
# The check script and the captured read-back
# ---------------------------------------------------------------------------


def test_check_script_is_plain_windows_powershell():
    """Scenario: Check script is plain Windows PowerShell."""
    data = CHECK_SCRIPT.read_bytes()
    data.decode("ascii")
    text = data.decode("ascii")
    for needle in (
        "$ErrorActionPreference = 'Stop'",
        "GetTypeFromProgID",
        "-Depth 10",
        "UTF8Encoding",
        "MainSequence",
        "texts",
    ):
        assert needle in text, needle


@pytest.mark.skipif(
    sys.platform != "win32", reason="Windows PowerShell 5.1 only on Windows"
)
def test_check_script_parses_in_windows_powershell():
    """Scenario: Check script is plain Windows PowerShell (5.1 parser, not pwsh)."""
    command = (
        "$errors = $null; $tokens = $null; "
        "[void][System.Management.Automation.Language.Parser]::ParseFile("
        f"'{CHECK_SCRIPT}', [ref]$tokens, [ref]$errors); "
        "if ($PSVersionTable.PSVersion.Major -ne 5) { Write-Output 'not 5.1'; exit 3 }; "
        "foreach ($e in $errors) { Write-Output $e.Message }; exit $errors.Count"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_observed_holds_no_absolute_path_or_user_name():
    """The committed read-back holds no absolute path and no user name."""
    text = (GOOD / "observed.json").read_text(encoding="utf-8-sig")
    assert not re.search(r"\b[A-Za-z]:[\\/]", text)
    assert not re.search(r"(?<![\w.])/(?:home|Users|mnt|tmp|c)/", text)
    lowered = text.lower()
    for name in _local_identities():
        assert name not in lowered, name


def _local_identities() -> set[str]:
    """This machine's user name and git identity, as lower-case words of 4+ letters.

    Read at run time so the test names no one: the login name, each word of
    ``git config user.name`` and the local part of ``git config user.email``.
    """
    words = {getpass.getuser()}
    for key in ("user.name", "user.email"):
        proc = subprocess.run(
            ["git", "config", "--get", key], capture_output=True, text=True
        )
        value = proc.stdout.strip() if proc.returncode == 0 else ""
        if key == "user.email":
            value = value.split("@", 1)[0]
        words.update(re.split(r"[\s._-]+", value))
    return {w.lower() for w in words if len(w) > 3}


def test_local_identities_are_read_at_run_time(monkeypatch):
    """The identities come from the login name and git config, not from the test file."""
    monkeypatch.setattr(getpass, "getuser", lambda: "Probe-Login")
    assert "probe-login" in _local_identities()
