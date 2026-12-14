"""Tests for ``compare_deck`` and the deck check script (House Style Deck).

CI runs neither Node nor PowerPoint. ``good/observed.json`` is what PowerPoint read back from the
``good/`` deck, so ``compare_deck`` is tested against a real read-back without either.
"""

from __future__ import annotations

import copy
import getpass
import json
import re
import subprocess
import sys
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
    "`node make_deck.js`, then run `powershell.exe -File scripts/weekly_report_deck_check.ps1 "
    "-Deck <abs report.pptx> -Out <abs observed.json> -Preview <abs dir>` and copy observed.json "
    "here."
)

# Slides of the good/ deck, 1-based.
TITLE, TERMS, ITEM, NO_FIGURE, CLOSING = 1, 2, 3, 4, 5


def _plan() -> dict:
    return json.loads((GOOD / "deck.json").read_text(encoding="utf-8"))


def _observed() -> list:
    return json.loads((GOOD / "observed.json").read_text(encoding="utf-8-sig"))


def test_plan_and_deck_agree():
    """Scenario: Plan and deck agree.

    ``good/observed.json`` was captured on 2026-12-11 from the deck the vault helper built
    (``deck-style`` at vault commit ``be04f03``; pptxgenjs 4.0.1, jszip 3.10.2, image-size
    1.1.1, Node 22) and read back by ``scripts/weekly_report_deck_check.ps1`` in PowerPoint
    16.0 (build 20625) on Windows 11. To recapture it, follow ``RECAPTURE``.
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


@pytest.mark.parametrize("value", [1, "true", None])
def test_build_flags_must_be_bools(value):
    observed = _observed()
    _slide(observed, ITEM)["builds"][0]["click"] = value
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
    assert deck.compare_deck(plan, observed) == ([], [])
    _slide(observed, CLOSING)["hyperlinks"].insert(
        0, _slide(observed, CLOSING)["hyperlinks"].pop()
    )
    problems, _ = deck.compare_deck(plan, observed)
    assert _names(CLOSING, "hyperlinks")(problems), problems


def test_closing_without_also():
    plan = _plan()
    plan["closing"]["also"] = []
    plan["closing"]["builds"] = ["next-1"]
    observed = _observed()
    closing = _slide(observed, CLOSING)
    closing["hyperlinks"] = []
    closing["builds"] = [b for b in closing["builds"] if b["shape"] == "next-1"]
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
