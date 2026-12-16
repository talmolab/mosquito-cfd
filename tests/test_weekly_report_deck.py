"""Slide Plan, Math Lines and Deck Speaker Notes tests (OpenSpec ``add-weekly-report-command``).

The plan is built from a copy of ``tests/fixtures/weekly_report/good/`` under ``tmp_path`` with a
fixed window, so no test runs git, needs Calibri, or runs Node or PowerPoint. Calibri is hidden in
every weekly-report test (``tests/conftest.py``); tests that render math lines use the DejaVu
Serif stand-in. Each test docstring names its spec scenario.

To regenerate the golden plan ``good/deck.json`` after a deliberate change, run from the
repository root::

    uv run python tests/test_weekly_report_deck.py --regenerate-golden

and review the diff field by field before committing it.
"""

from __future__ import annotations

import copy
import getpass
import json
import os
import re
import shutil
import stat
import sys
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import pytest  # noqa: E402

from mosquito_cfd import weekly_report as wr  # noqa: E402
from mosquito_cfd import weekly_report_deck as deck  # noqa: E402

GOOD = Path(__file__).resolve().parent / "fixtures" / "weekly_report" / "good"
WINDOW = wr.ReportWindow(date(2026, 11, 30), date(2026, 12, 7), "fallback_7d")


def _spec():
    return json.loads((GOOD / "spec.json").read_text(encoding="utf-8"))


def _copy_good(root: Path) -> Path:
    folder = root / "reports" / "2026-12-07"
    folder.mkdir(parents=True)
    shutil.copy(GOOD / "report.md", folder / "report.md")
    shutil.copytree(GOOD / "figures", folder / "figures")
    shutil.copytree(GOOD / "scripts", folder / "scripts")
    return folder


def _golden_text(root: Path) -> str:
    return deck.plan_json(deck.build_plan(_copy_good(root), _spec(), window=WINDOW))


def _plan(tmp_path, md=None, spec=None):
    folder = _copy_good(tmp_path)
    if md is not None:
        (folder / "report.md").write_text(md, encoding="utf-8", newline="\n")
    return folder, deck.build_plan(folder, spec or _spec(), window=WINDOW)


# ---------------------------------------------------------------------------
# Slide Plan
# ---------------------------------------------------------------------------


def test_golden_plan(tmp_path):
    """Scenario: Golden plan (regenerate with the command in this module's docstring)."""
    expected = (GOOD / "deck.json").read_text(encoding="utf-8")
    assert _golden_text(tmp_path) == expected


def test_write_plan_bytes_match_the_golden(tmp_path):
    """Scenario: Golden plan (write_plan writes exactly the golden bytes)."""
    folder = _copy_good(tmp_path)
    path = deck.write_plan(folder, _spec(), window=WINDOW)
    assert path == folder / "deck.json"
    assert path.read_bytes() == (GOOD / "deck.json").read_bytes()


def test_plan_layout_block(tmp_path, monkeypatch):
    """The plan carries the layout the helper must agree with, from the Python constants."""
    _, plan = _plan(tmp_path)
    assert plan["layout"] == {
        "math_dpi": 300,
        "math_pad_in": 0.04,
        "panel_width_in": 2.95,
        "wide_width_in": 9.2,
        "terms_width_in": 8.8,
        "build_seconds": 0.3,
        "definitions_title": "Terms and symbols",
        "project_title": "Physics surrogates for flapping-wing CFD",
        "closing_title": "Also this week, and next",
        "text_font": "Calibri",
    }
    monkeypatch.setattr(deck, "PANEL_WIDTH_IN", 3.0)
    monkeypatch.setattr(deck, "PROJECT_TITLE", "Another project")
    monkeypatch.setattr(deck, "CLOSING_TITLE", "Later")
    monkeypatch.setattr(deck, "MATH_PAD_IN", 0.05)
    monkeypatch.setattr(deck, "BUILD_SECONDS", 0.4)
    monkeypatch.setattr(deck, "DEFINITIONS_TITLE", "Symbols")
    layout = deck.build_plan(_copy_good(tmp_path / "b"), _spec(), window=WINDOW)[
        "layout"
    ]
    assert (
        layout["panel_width_in"],
        layout["math_pad_in"],
        layout["build_seconds"],
        layout["definitions_title"],
        layout["project_title"],
        layout["closing_title"],
    ) == (3.0, 0.05, 0.4, "Symbols", "Another project", "Later")


def test_deck_font_is_the_report_text_font():
    """The deck's font constant is the report's text font (no stand-in in force)."""
    assert deck.DECK_FONT == wr.REPORT_TEXT_FONT == "Calibri"


def test_plan_shape(tmp_path):
    """Scenario: Plan shape."""
    from PIL import Image

    _, plan = _plan(tmp_path)
    assert plan["schema_version"] == 3 and plan["report_date"] == "2026-12-07"
    assert [i["claim"] for i in plan["items"]] == [
        "Lift peaks twice per beat in this fixture",
        "The grid is a synthetic sweep, not real flight",
    ]
    first, second = plan["items"]
    figure = first["figure"]
    with Image.open(GOOD / "figures" / "lift.png") as image:
        assert (figure["width_px"], figure["height_px"]) == image.size
    assert figure["file"] == "figures/lift.png"
    assert figure["alt"] == "Lab-frame lift over one beat, normalized by F_ref."
    assert first["no_figure"] is None
    assert second["figure"] is None
    assert second["no_figure"] == _spec()["no_figure"][0]["reason"]
    definitions = first["definitions"]
    assert set(definitions) == {"equation", "terms", "builds", "notes"}
    assert definitions["equation"]["source"] == r"$C_L = 1.2\,\sin^2(2\pi\tau)$"
    assert [t["source"] for t in definitions["terms"]] == [
        "$C_L$ lift coefficient, lift over dynamic pressure times wing area",
        "analytic curve: the exact formula above, with no noise",
        r"$\tau$ phase in the beat, one beat long",
    ]
    assert second["definitions"] is None
    assert "equation" not in first and "symbols" not in first
    assert len(plan["closing"]["also"]) == 2
    assert len(plan["closing"]["next"]) == 1
    assert set(plan["title_slide"]) == {"date", "notes"}
    assert plan["title_slide"]["date"] == "7 December 2026"
    assert plan["style"] == wr.ROLE_STYLE


def test_role_style():
    """Math Lines: ROLE_STYLE is the one source of the slide roles' text style."""
    assert wr.ROLE_STYLE == {
        "key": {"pt": 20, "color": "#0E7490", "bold": True},
        "panel": {"pt": 14, "color": "#1E293B", "bold": False},
        "scope": {"pt": 11, "color": "#64748B", "bold": False},
        "equation": {"pt": 24, "color": "#1E293B", "bold": False},
        "term": {"pt": 16, "color": "#1E293B", "bold": False},
    }


def test_builds(tmp_path):
    """Scenario: Builds (good/; no panel; no Also; a text-only term keeps its index)."""
    _, plan = _plan(tmp_path)
    first = plan["items"][0]
    assert first["builds"] == ["key", "panel-1", "panel-2"]
    assert first["definitions"]["builds"] == ["term-1", "term-2", "term-3"]
    assert plan["closing"]["builds"] == ["also-1", "also-2", "next-1"]
    assert plan["items"][1]["builds"] == ["key"]
    terms = first["definitions"]["terms"]
    assert [t["image"] for t in terms] == [
        "deck/1-term-1.png",
        None,
        "deck/1-term-3.png",
    ]

    md = (GOOD / "report.md").read_text(encoding="utf-8")
    panel = next(line for line in md.splitlines() if line.startswith("**Panel:**"))
    also = next(line for line in md.splitlines() if line.startswith("**Also:**"))
    no_panel = md.replace(panel + "\n\n", "").replace(also + "\n\n", "")
    _, plan = _plan(tmp_path / "bare", md=no_panel)
    assert plan["items"][0]["builds"] == ["key"]
    assert plan["closing"]["builds"] == ["next-1"]
    assert plan["closing"]["also"] == []


def test_title_split(tmp_path):
    """Scenario: Title split."""
    url = "https://github.com/x/y/pull/226"
    claim, links = wr.split_title(f"The corpus is not regenerated ([#226]({url}))")
    assert claim == "The corpus is not regenerated"
    assert links == [("#226", url)]
    _, plan = _plan(tmp_path)
    assert plan["items"][0]["links"] == [
        {"text": "#231", "url": "https://github.com/talmolab/mosquito-cfd/pull/231"},
        {"text": "#237", "url": "https://github.com/talmolab/mosquito-cfd/issues/237"},
    ]


def test_math_lines_get_an_image_path(tmp_path):
    """Scenario: Math lines get an image path, text lines do not."""
    md = (GOOD / "report.md").read_text(encoding="utf-8")
    old = "### The grid is a synthetic sweep"
    assert old in md
    item = (
        "### Second item\n\n"
        r"**Key:** *A. coluzzii* $\mathrm{Re}_P = 118.6$" + "\n\n"
        "**Panel:** Our corpus spans Reynolds numbers from 42.6 to 90.5 at one "
        "viscosity; This comparison uses the kinematics only and runs no CFD\n\n"
        r"**Scope:** 27 configurations at $\nu^* = 0.115$" + "\n\n"
        r"**Terms:** $\mathrm{Re}_P$ peak-stroke Reynolds number; $\nu^*$ "
        "nondimensional viscosity\n\n"
        "**Why:** w.\n\n**Result:** Re_P 118.6, 42.6–90.5, 27 configurations, 0.115.\n\n"
        "**Conclusion:** c.\n\n**In plain terms:** p.\n\n**Defined:** d.\n\n"
    )
    spec = _spec()
    spec["no_figure"].append({"item_title": "Second item", "reason": "test item"})
    _, plan = _plan(tmp_path, md=md.replace(old, item + old), spec=spec)
    second = plan["items"][1]
    assert second["key"]["image"] == "deck/2-key.png"
    assert second["key"]["runs"][0] == {"text": "A. coluzzii", "italic": True}
    assert {"text": r"$\mathrm{Re}_P = 118.6$", "math": True} in second["key"]["runs"]
    assert [p["image"] for p in second["panel"]] == [None, None]
    assert second["scope"]["image"] == "deck/2-scope.png"
    assert [t["image"] for t in second["definitions"]["terms"]] == [
        "deck/2-term-1.png",
        "deck/2-term-2.png",
    ]
    assert second["definitions"]["equation"] is None
    first = plan["items"][0]
    assert first["panel"][0]["image"] == "deck/1-panel-1.png"
    assert first["panel"][1]["image"] is None
    assert first["definitions"]["equation"]["image"] == "deck/1-equation.png"


def test_inline_runs(tmp_path):
    """Scenario: Inline runs (a link, an italic species, a code span)."""
    md = (GOOD / "report.md").read_text(encoding="utf-8")
    old = "**Key:** Grid is synthetic, not a sample of real flight"
    assert old in md
    new = (
        old
        + "\n\n**Panel:** see [#231](https://github.com/x/y/pull/231) and "
        + "*Anopheles coluzzii* with `ns.cfl`"
    )
    _, plan = _plan(tmp_path, md=md.replace(old, new))
    assert plan["items"][1]["panel"][0]["runs"] == [
        {"text": "see "},
        {"text": "#231", "url": "https://github.com/x/y/pull/231"},
        {"text": " and "},
        {"text": "Anopheles coluzzii", "italic": True},
        {"text": " with ns.cfl"},
    ]


@pytest.mark.parametrize(
    ("text", "runs"),
    [
        ('[a](https://x.org/p "A title")', [wr.InlineRun("a", url="https://x.org/p")]),
        ("[a](<https://x.org/a b>)", [wr.InlineRun("a", url="https://x.org/a b")]),
        ("x `` y", [wr.InlineRun("x "), wr.InlineRun(" y")]),
    ],
    ids=["link title dropped", "angle-bracket url", "empty code span dropped"],
)
def test_inline_link_forms_and_empty_runs(text, runs):
    """A link title is not part of the URL, ``<url>`` loses its brackets, empty runs go."""
    assert wr.inline_runs(text) == runs


def test_line_endings_and_bom(tmp_path):
    """Scenario: Line endings and BOM."""
    md = (GOOD / "report.md").read_text(encoding="utf-8")
    plans = []
    for name, text in (
        ("lf", md),
        ("crlf", md.replace("\n", "\r\n")),
        ("bom", "﻿" + md),
    ):
        root = tmp_path / name
        folder = _copy_good(root)
        (folder / "report.md").write_bytes(text.encode("utf-8"))
        plans.append(deck.build_plan(folder, _spec(), window=WINDOW))
    assert plans[0] == plans[1] == plans[2]


def test_lint_failure_blocks_the_plan(tmp_path):
    """Scenario: Lint failure blocks the plan."""
    md = (GOOD / "report.md").read_text(encoding="utf-8")
    old = "**Conclusion:** The curve is synthetic, so it supports no physical claim."
    assert old in md
    long = "**Conclusion:** " + " ".join(["word"] * 31)
    folder = _copy_good(tmp_path)
    (folder / "report.md").write_text(md.replace(old, long), encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape("has 31 words")):
        deck.build_plan(folder, _spec(), window=WINDOW)


@pytest.mark.parametrize("char", ["\x07", "\uffff"])
@pytest.mark.parametrize("where", ["report", "spec"])
def test_plan_refuses_a_string_xml_cannot_hold(tmp_path, monkeypatch, where, char):
    """A last refusal: with the lint bypassed, a plan string XML cannot hold is still an error."""
    monkeypatch.setattr(wr, "lint_report", lambda *args: [])
    md = (GOOD / "report.md").read_text(encoding="utf-8")
    spec = _spec()
    if where == "report":
        old = "**Conclusion:** The curve is synthetic"
        assert old in md
        md = md.replace(old, f"**Conclusion:** The{char} curve is synthetic")
    else:
        spec["figures"][0]["caption"] += char
    with pytest.raises(ValueError, match=re.escape(f"U+{ord(char):04X}")):
        _plan(tmp_path, md=md, spec=spec)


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
    folder = _copy_good(tmp_path)
    (folder / "figures" / "fake.png").write_bytes(b"not a png")
    md = (folder / "report.md").read_text(encoding="utf-8")
    old = "![Lift over one beat](figures/lift.png)"
    assert old in md
    (folder / "report.md").write_text(md.replace(old, f"![x]({ref})"), encoding="utf-8")
    spec = _spec()
    spec["figures"][0]["file"] = ref
    with pytest.raises(error, match=re.escape(ref)):
        deck.build_plan(folder, spec, window=WINDOW)


def test_failed_write_keeps_the_old_plan(tmp_path, monkeypatch):
    """Scenario: Failed write keeps the old plan (a build error; a failing os.replace)."""
    folder = _copy_good(tmp_path)
    (folder / "deck.json").write_bytes(b"old plan")
    (folder / "figures" / "lift.png").unlink()
    with pytest.raises(FileNotFoundError):
        deck.write_plan(folder, _spec(), window=WINDOW)
    assert (folder / "deck.json").read_bytes() == b"old plan"

    folder = _copy_good(tmp_path / "again")
    (folder / "deck.json").write_bytes(b"old plan")

    def refuse(src, dst):
        raise PermissionError("deck.json is locked")

    monkeypatch.setattr(deck.os, "replace", refuse)
    with pytest.raises(PermissionError):
        deck.write_plan(folder, _spec(), window=WINDOW)
    assert (folder / "deck.json").read_bytes() == b"old plan"
    assert sorted(p.name for p in folder.iterdir() if p.is_file()) == [
        "deck.json",
        "report.md",
    ]


def test_plan_holds_no_machine_path_or_person(tmp_path):
    """Scenario: Plan holds no machine path or person."""
    text = _golden_text(tmp_path)
    plan = json.loads(text)
    assert str(tmp_path) not in text

    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for v in value.values():
                yield from strings(v)
        elif isinstance(value, list):
            for v in value:
                yield from strings(v)

    # The definitions notes read each symbol as its LaTeX source, without dollars: there,
    # every backslash must start a known math command.
    commands = (
        wr._LETTER_COMMANDS | wr._FONT_COMMANDS | wr._ACCENTS | wr._NON_SYMBOLS
    ) | {r"\,"}
    for item in plan["items"]:
        if item["definitions"]:
            notes = item["definitions"].pop("notes")
            for match in re.finditer(r"\\(?:[A-Za-z]+|.)", notes):
                assert match.group(0) in commands, (match.group(0), notes)
    for value in strings(plan):
        # Elsewhere a backslash belongs only to LaTeX inside a math span, never to a path.
        assert "\\" not in value or "$" in value, value
        assert not re.search(r"\b[A-Za-z]:[\\/]", value), value
    user = getpass.getuser()
    if len(user) > 3:
        assert user not in text
    assert plan["items"][0]["figure"]["file"] == "figures/lift.png"
    assert plan["style"] == wr.ROLE_STYLE


# ---------------------------------------------------------------------------
# Math Lines
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "span",
    [
        r"$\mathrm{Re}_P = 118.6$",
        r"$k = \pi \bar{c} / (2 \Phi r_2)$",
        r"$\nu^* = 0.115$",
        r"$\alpha_0 = 45^\circ$",
    ],
)
def test_math_checks_accept(span):
    """Scenario: Math checks (spans that typeset)."""
    assert wr.check_math(span) == []


@pytest.mark.parametrize(
    ("span", "words"),
    [
        (r"$\frac{a}{$", ("does not typeset", "Exception")),
        ("$x₀$", ("U+2080",)),
        ("$\\alpha_0 = 45°$", ("U+00B0", "^\\circ")),
        ("$x²$", ("U+00B2", "^2")),
        ("$φ_0$", ("\\phi",)),
        ("$42.6–90.5$", ("move the en dash outside the math",)),
    ],
)
def test_math_checks_reject(span, words):
    """Scenario: Math checks (problems are single lines, also under simplefilter('ignore'))."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        problems = wr.check_math(span)
    assert problems, span
    assert all("\n" not in p for p in problems), problems
    assert any(all(w in p for w in words) for p in problems), problems


def test_stale_cache_does_not_change_the_math_font(monkeypatch):
    """Scenario: Stale cache does not change the math font."""
    import matplotlib._mathtext as internals
    from matplotlib import font_manager
    from matplotlib.mathtext import MathTextParser

    manager = font_manager.fontManager
    monkeypatch.setattr(
        manager,
        "ttflist",
        [
            f
            for f in manager.ttflist
            if not Path(f.fname).name.startswith(("cm", "STIX"))
        ],
    )
    manager._findfont_cached.cache_clear()
    seen = []
    original = internals.TruetypeFonts._get_font

    def spy(self, font):
        result = original(self, font)
        seen.append(Path(result.fname).name)
        return result

    monkeypatch.setattr(internals.TruetypeFonts, "_get_font", spy)
    cached = getattr(MathTextParser, "_parse_cached", None)
    if cached is not None and hasattr(cached, "cache_clear"):
        cached.cache_clear()
    try:
        assert wr.check_math(r"$\mathrm{Re}_P$") == []
        assert wr.check_math(r"$\nexists$") == []
    finally:
        manager._findfont_cached.cache_clear()
    assert any(name.startswith("cm") for name in seen), seen
    assert "STIXGeneral.ttf" in seen, seen
    assert not [name for name in seen if name.startswith("DejaVu")], seen


def test_line_rendered_with_the_stand_in(tmp_path, monkeypatch, stand_in):
    """Scenario: Line rendered with the stand-in."""
    from matplotlib import font_manager
    from matplotlib.figure import Figure
    from PIL import Image

    seen = []
    original = Figure.savefig

    def spy(self, *args, **kwargs):
        for text in self.texts:
            seen.append(
                (
                    Path(
                        font_manager.findfont(
                            text.get_fontproperties(), fallback_to_default=False
                        )
                    ).name,
                    matplotlib.rcParams["mathtext.fontset"],
                )
            )
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Figure, "savefig", spy)
    path = tmp_path / "deck" / "2-key.png"
    deck.render_math_line(r"Mosquito $\mathrm{Re}_P = 118.6$", path, role="key")
    with Image.open(path) as image:
        assert image.mode == "RGBA"
        assert image.getpixel((0, 0))[3] == 0
        assert "Software" not in image.info
        assert image.info["dpi"][0] == pytest.approx(300, abs=0.01)
        assert 84 <= image.size[1] <= 167, image.size
    assert seen and all(name.lower().startswith("dejavuserif") for name, _ in seen), (
        seen
    )
    assert all("bold" in name.lower() for name, _ in seen), seen
    assert {fontset for _, fontset in seen} == {"cm"}


def test_role_errors_and_missing_word_glyphs(tmp_path, monkeypatch, stand_in):
    """Scenario: Role errors and missing word glyphs."""
    path = tmp_path / "x.png"
    with pytest.raises(ValueError, match=re.escape("'title'")):
        deck.render_math_line("a $x$", path, role="title")
    assert not path.exists()
    from _weekly_report_fonts import register_bundled

    register_bundled("cm*.ttf")
    monkeypatch.setattr(wr, "REPORT_TEXT_FONT", "cmr10")
    monkeypatch.setattr(wr, "REPORT_TEXT_FONT_FILE", "cmr10")
    with pytest.raises(ValueError, match=re.escape("U+2013")):
        deck.render_math_line("a – b $x$", path, role="panel")
    assert not path.exists()
    assert list(tmp_path.iterdir()) == []


def test_refuses_a_font_that_resolves_to_another_file(tmp_path, monkeypatch, stand_in):
    """Scenario: Refuses without the text font (a family that resolves to the wrong file)."""
    monkeypatch.setattr(wr, "REPORT_TEXT_FONT_FILE", "calibri")
    path = tmp_path / "x.png"
    with pytest.raises(ValueError, match="DejaVuSerif"):
        deck.render_math_line("a $x$", path, role="panel")
    assert not path.exists()


def test_italic_runs_on_a_math_line_become_mathit():
    """Math Lines: an italic run is drawn as \\mathit with its spaces kept; '$' is escaped."""
    assert (
        deck._mathtext_source(r"*A. coluzzii* $\mathrm{Re}_P$ costs \$5")
        == r"$\mathit{A.\ coluzzii}$ $\mathrm{Re}_P$ costs \$5"
    )


def test_math_line_runs_keep_italics_and_math(tmp_path):
    """Slide Plan: a math line's runs keep its italic and math runs (the image is drawn from them)."""
    line = deck._line(r"*A. coluzzii* $k = 0.988$, more", "deck/1-key.png")
    assert line["runs"] == [
        {"text": "A. coluzzii", "italic": True},
        {"text": " "},
        {"text": "$k = 0.988$", "math": True},
        {"text": ", more"},
    ]
    assert line["source"] == "A. coluzzii $k = 0.988$, more"
    assert (
        deck._mathtext_source(line["runs"])
        == r"$\mathit{A.\ coluzzii}$ $k = 0.988$, more"
    )


def test_math_lines_wrap_to_the_panel_width(tmp_path, stand_in):
    """Math Lines: a line wider than its box wraps between words; it is never shrunk."""
    from PIL import Image

    text = (
        r"Mosquito $\mathrm{Re}_P = 118.6$ and $k = 0.988$ against a corpus at "
        r"$\nu^* = 0.115$"
    )
    narrow = tmp_path / "narrow.png"
    wide = tmp_path / "wide.png"
    deck.render_math_line(text, narrow, role="panel", max_width_in=deck.PANEL_WIDTH_IN)
    deck.render_math_line(text, wide, role="panel", max_width_in=deck.WIDE_WIDTH_IN)
    with Image.open(narrow) as a, Image.open(wide) as b:
        assert a.size[0] <= deck.PANEL_WIDTH_IN * deck.MATH_DPI + 0.1 * deck.MATH_DPI
        assert a.size[1] > 1.5 * b.size[1]  # wrapped onto more lines
        assert b.size[0] > a.size[0]


def test_math_image_widths_follow_the_layout(tmp_path, monkeypatch, stand_in):
    """Math Lines: panel lines wrap at the panel width beside a figure, else at the full width."""
    seen = {}

    def record(text, path, *, role, max_width_in):
        # The image is drawn from the plan runs (italics kept), not the flat source text.
        assert isinstance(text, list) and all(isinstance(r, dict) for r in text), text
        seen[Path(path).name] = max_width_in
        Path(path).write_bytes(b"png")
        return Path(path)

    monkeypatch.setattr(deck, "render_math_line", record)
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    plan["items"][0]["scope"]["image"] = "deck/1-scope.png"
    deck.write_math_images(folder, plan)
    assert deck.TERMS_WIDTH_IN == 8.8
    assert seen["1-key.png"] == deck.PANEL_WIDTH_IN  # the first item has a figure
    assert seen["1-panel-1.png"] == deck.PANEL_WIDTH_IN
    assert seen["1-scope.png"] == deck.WIDE_WIDTH_IN
    assert seen["1-equation.png"] == deck.WIDE_WIDTH_IN
    assert seen["1-term-1.png"] == deck.TERMS_WIDTH_IN
    assert seen["1-term-3.png"] == deck.TERMS_WIDTH_IN
    assert "1-term-2.png" not in seen  # a text-only entry is measured, never written
    plan["items"][0]["figure"] = None
    deck.write_math_images(folder, plan)
    assert seen["1-key.png"] == deck.WIDE_WIDTH_IN
    assert seen["1-panel-1.png"] == deck.WIDE_WIDTH_IN


@pytest.mark.parametrize("entry", [0, 1])
def test_terms_entry_that_wraps_is_refused(tmp_path, stand_in, entry):
    """Math Lines: a Terms entry that would wrap raises, naming the item and the entry.

    Entry 0 holds math; entry 1 is text only, and is measured all the same. Nothing is written.
    """
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    term = plan["items"][0]["definitions"]["terms"][entry]
    long = " ".join(["unwrappable"] * 14)
    term["runs"] = [*term["runs"], {"text": " " + long}]
    (folder / "deck").mkdir()
    (folder / "deck" / "9-key.png").write_bytes(b"stale")
    with pytest.raises(ValueError) as caught:
        deck.write_math_images(folder, plan)
    message = str(caught.value)
    assert "Lift peaks twice per beat" in message, message
    assert f"Terms entry {entry + 1}" in message, message
    assert [p.name for p in (folder / "deck").iterdir()] == ["9-key.png"]


def _png_width_in(path: Path) -> float:
    import struct

    return struct.unpack(">I", path.read_bytes()[16:20])[0] / deck.MATH_DPI


def test_math_images_fit_their_box(tmp_path, stand_in):
    """Math Lines: every image, pad included, is at most its box's width (never shrunk)."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    plan["items"][0]["panel"][0]["runs"] = deck._runs(
        "Here the drag $C_D$ falls when the Reynolds number $\\mathrm{Re}$ grows past "
        "the threshold value seen in the sweep"
    )
    deck.write_math_images(folder, plan)
    checked = 0
    for _, width, line in deck._plan_lines(plan):
        if line.get("image"):
            assert _png_width_in(folder / line["image"]) <= width + 1 / deck.MATH_DPI, (
                line["image"],
                width,
            )
            checked += 1
    assert checked >= 5
    assert deck.MATH_PAD_IN == 0.04


@pytest.mark.keep_calibri
def test_math_lines_render_in_calibri(tmp_path, monkeypatch):
    """Math Lines with the real text font (skipped where Calibri does not resolve).

    Every role draws its words in Calibri, Bold for a bold role, and its math in ``cm``; the
    good plan's images, measured with Calibri's own metrics, each fit their box; a long panel
    line wraps.
    """
    from matplotlib import font_manager
    from matplotlib.figure import Figure
    from matplotlib.ft2font import FT2Font
    from PIL import Image

    try:
        calibri = font_manager.findfont(
            font_manager.FontProperties(family="Calibri"), fallback_to_default=False
        )
    except ValueError:
        pytest.skip("Calibri is not installed here")
    if not Path(calibri).name.lower().startswith("calibri"):
        pytest.skip(f"Calibri resolves to {Path(calibri).name}")
    assert (wr.REPORT_TEXT_FONT, wr.REPORT_TEXT_FONT_FILE) == ("Calibri", "calibri")

    seen = []
    original = Figure.savefig

    def spy(self, *args, **kwargs):
        for text in self.texts:
            path = font_manager.findfont(
                text.get_fontproperties(), fallback_to_default=False
            )
            seen.append(
                (
                    FT2Font(path).family_name,
                    FT2Font(path).style_name,
                    matplotlib.rcParams["mathtext.fontset"],
                )
            )
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Figure, "savefig", spy)
    line = r"Mosquito $\mathrm{Re}_P = 118.6$ and $k = 0.988$, about 19.5° per beat"
    for role, style in wr.ROLE_STYLE.items():
        seen.clear()
        path = tmp_path / f"{role}.png"
        deck.render_math_line(line, path, role=role, max_width_in=deck.WIDE_WIDTH_IN)
        assert len(seen) == 1, seen
        family, face, fontset = seen[0]
        assert family == "Calibri" and fontset == "cm", seen
        assert ("Bold" in face) is style["bold"], (role, face)
        assert _png_width_in(path) <= deck.WIDE_WIDTH_IN + 1 / deck.MATH_DPI, role

    folder = _copy_good(tmp_path / "good")
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    deck.write_math_images(folder, plan)
    checked = 0
    for _, width, item_line in deck._plan_lines(plan):
        if item_line.get("image"):
            image = folder / item_line["image"]
            assert _png_width_in(image) <= width + 1 / deck.MATH_DPI, (image, width)
            checked += 1
    assert checked >= 5

    long = (
        r"Mosquito $\mathrm{Re}_P = 118.6$ and $k = 0.988$ against a corpus at "
        r"$\nu^* = 0.115$"
    )
    narrow, wide = tmp_path / "narrow.png", tmp_path / "wide.png"
    deck.render_math_line(long, narrow, role="panel", max_width_in=deck.PANEL_WIDTH_IN)
    deck.render_math_line(long, wide, role="panel", max_width_in=deck.WIDE_WIDTH_IN)
    with Image.open(narrow) as a, Image.open(wide) as b:
        assert a.size[1] > 1.5 * b.size[1]  # wrapped onto more lines


def test_wrap_width_and_save_pad_agree(tmp_path, monkeypatch, stand_in):
    """The line wraps at the box less both save pads, and is saved with that same pad,
    so the PNG, pad included, fits the box."""
    from matplotlib.figure import Figure

    widths, pads = [], []
    real_wrapped, real_savefig = deck._wrapped, Figure.savefig

    def wrapped(artist, tokens, renderer, max_width_in):
        widths.append(max_width_in)
        return real_wrapped(artist, tokens, renderer, max_width_in)

    def savefig(self, *args, **kwargs):
        pads.append(kwargs.get("pad_inches"))
        return real_savefig(self, *args, **kwargs)

    monkeypatch.setattr(deck, "_wrapped", wrapped)
    monkeypatch.setattr(Figure, "savefig", savefig)
    deck.render_math_line(
        "Peak $C_L$ twice", tmp_path / "a.png", role="key", max_width_in=2.95
    )
    assert widths == [pytest.approx(2.95 - 2 * deck.MATH_PAD_IN)]
    assert pads == [deck.MATH_PAD_IN]


def test_math_line_wider_than_its_box_is_refused(tmp_path, stand_in):
    """Math Lines: one math span wider than its box cannot wrap, so it is refused, naming
    the item; nothing is written."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    span = "$C_L = 1.2" + "\\times\\tau" * 12 + "$"
    plan["items"][0]["key"]["runs"] = deck._runs(f"Peak {span} twice")
    (folder / "deck").mkdir()
    (folder / "deck" / "9-key.png").write_bytes(b"stale")
    with pytest.raises(ValueError) as caught:
        deck.write_math_images(folder, plan)
    message = str(caught.value)
    assert "wider than its" in message and "Lift peaks twice per beat" in message, (
        message
    )
    assert [p.name for p in (folder / "deck").iterdir()] == ["9-key.png"]
    assert not [p for p in folder.iterdir() if p.name.startswith(".deck-")]
    with pytest.raises(ValueError, match="wider than its"):
        deck.render_math_line(
            f"Peak {span} twice",
            tmp_path / "x.png",
            role="key",
            max_width_in=deck.PANEL_WIDTH_IN,
        )
    assert not (tmp_path / "x.png").exists()


def test_math_images_ignore_global_rcparams(tmp_path, monkeypatch, stand_in):
    """Math Lines: a matplotlibrc (global rcParams) does not change the image bytes."""
    import matplotlib

    line = "Peak $C_L = 1.2$ twice"
    first = deck.render_math_line(line, tmp_path / "a.png", role="panel").read_bytes()
    monkeypatch.setitem(matplotlib.rcParams, "mathtext.default", "regular")
    monkeypatch.setitem(matplotlib.rcParams, "text.antialiased", False)
    second = deck.render_math_line(line, tmp_path / "b.png", role="panel").read_bytes()
    assert first == second


def test_failed_render_keeps_the_old_images(tmp_path, monkeypatch, stand_in):
    """A render that fails part way leaves deck/ as it was and no temporary folder."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    deck.write_math_images(folder, plan)
    before = {p.name: p.read_bytes() for p in (folder / "deck").glob("*.png")}
    real = deck.render_math_line
    calls = []

    def fail_third(*args, **kwargs):
        calls.append(1)
        if len(calls) == 3:
            raise RuntimeError("disk full")
        return real(*args, **kwargs)

    monkeypatch.setattr(deck, "render_math_line", fail_third)
    with pytest.raises(RuntimeError):
        deck.write_math_images(folder, plan)
    after = {p.name: p.read_bytes() for p in (folder / "deck").glob("*.png")}
    assert after == before
    assert not [p for p in folder.iterdir() if p.name.startswith(".deck-")]


def test_failed_swap_restores_the_old_images(tmp_path, monkeypatch, stand_in):
    """A move that fails part way through the swap (a full disk) puts the old images back."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    deck.write_math_images(folder, plan)
    # The old image's name is not in the new set, so a new image left behind (not
    # overwritten by an old one moving back) shows.
    for old in (folder / "deck").glob("*.png"):
        old.unlink()
    (folder / "deck" / "9-key.png").write_bytes(b"old extra")
    before = {p.name: p.read_bytes() for p in (folder / "deck").iterdir()}
    real = os.replace
    moves_in = []

    def full_disk_on_second(src, dst):
        src, dst = Path(src), Path(dst)
        staged = src.parent.name.startswith(
            ".deck-"
        ) and not src.parent.name.startswith(".deck-old-")
        if staged and dst.parent.name == "deck":
            moves_in.append(dst.name)
            if len(moves_in) == 2:
                raise OSError(28, "No space left on device")
        return real(src, dst)

    monkeypatch.setattr(deck.os, "replace", full_disk_on_second)
    with pytest.raises(OSError, match="No space"):
        deck.write_math_images(folder, plan)
    after = {p.name: p.read_bytes() for p in (folder / "deck").iterdir()}
    assert after == before
    assert not [p for p in folder.iterdir() if p.name.startswith(".deck-")]


def test_failed_swap_restores_old_images_that_share_new_names(
    tmp_path, monkeypatch, stand_in
):
    """Old and new images with the same names (every week's case): the old bytes come back."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    deck.write_math_images(folder, plan)
    for old in (folder / "deck").glob("*.png"):
        old.write_bytes(b"old " + old.name.encode())
    before = {p.name: p.read_bytes() for p in (folder / "deck").iterdir()}
    real = os.replace
    moves_in = []

    def full_disk_on_second(src, dst):
        src, dst = Path(src), Path(dst)
        staged = src.parent.name.startswith(
            ".deck-"
        ) and not src.parent.name.startswith(".deck-old-")
        if staged and dst.parent.name == "deck":
            moves_in.append(dst.name)
            if len(moves_in) == 2:
                raise OSError(28, "No space left on device")
        return real(src, dst)

    monkeypatch.setattr(deck.os, "replace", full_disk_on_second)
    with pytest.raises(OSError, match="No space"):
        deck.write_math_images(folder, plan)
    assert moves_in[0] in before  # the first new image did replace an old name
    after = {p.name: p.read_bytes() for p in (folder / "deck").iterdir()}
    assert after == before
    assert not [p for p in folder.iterdir() if p.name.startswith(".deck-")]


def test_failed_restore_names_where_the_old_images_are(tmp_path, monkeypatch, stand_in):
    """If the old images cannot be put back, the error message names the folder keeping them."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    deck.write_math_images(folder, plan)
    before = {p.name: p.read_bytes() for p in (folder / "deck").glob("*.png")}
    real = os.replace

    def fail_in_and_back(src, dst):
        src, dst = Path(src), Path(dst)
        if src.parent.name.startswith(".deck-old-"):
            raise PermissionError("locked")
        if src.parent.name.startswith(".deck-") and dst.parent.name == "deck":
            raise OSError(28, "No space left on device")
        return real(src, dst)

    monkeypatch.setattr(deck.os, "replace", fail_in_and_back)
    with pytest.raises(OSError, match="No space") as caught:
        deck.write_math_images(folder, plan)
    # In the message itself (the CLI prints str(error) on one line), with the restore's error.
    message = str(caught.value)
    kept = [p for p in folder.iterdir() if p.name.startswith(".deck-old-")]
    assert len(kept) == 1 and str(kept[0]) in message, (message, kept)
    assert "locked" in message, message
    assert len(before) > 1
    for name in before:  # each restore error, not only the first
        assert name in message, (name, message)
    assert "could not be removed" not in message, message
    assert "No space" in str(caught.value.__cause__)  # the first error stays chained
    assert {p.name: p.read_bytes() for p in kept[0].glob("*.png")} == before


def _full_disk_on_second_move_in(monkeypatch, moves_in):
    real = os.replace

    def replace(src, dst):
        src, dst = Path(src), Path(dst)
        staged = src.parent.name.startswith(
            ".deck-"
        ) and not src.parent.name.startswith(".deck-old-")
        if staged and dst.parent.name == "deck":
            moves_in.append(dst.name)
            if len(moves_in) == 2:
                raise OSError(28, "No space left on device")
        return real(src, dst)

    monkeypatch.setattr(deck.os, "replace", replace)


def _locked_new_image(monkeypatch, moves_in):
    real = Path.unlink

    def unlink(self, missing_ok=False):
        if self.parent.name == "deck" and moves_in and self.name == moves_in[0]:
            raise PermissionError("in use")
        return real(self, missing_ok=missing_ok)

    monkeypatch.setattr(deck.Path, "unlink", unlink)


def test_failed_delete_of_a_new_image_is_reported_apart(
    tmp_path, monkeypatch, stand_in
):
    """A new image that cannot be deleted is named as left in deck/, not as an old image that
    could not be put back: every old image is back and no aside folder is kept."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    deck.write_math_images(folder, plan)
    for old in (folder / "deck").glob("*.png"):  # no new image shares an old name
        old.rename(old.with_name("old-" + old.name))
    before = {p.name: p.read_bytes() for p in (folder / "deck").iterdir()}
    moves_in: list[str] = []
    _full_disk_on_second_move_in(monkeypatch, moves_in)
    _locked_new_image(monkeypatch, moves_in)
    with pytest.raises(OSError, match="No space") as caught:
        deck.write_math_images(folder, plan)
    message = str(caught.value)
    assert moves_in[0] in message and "in use" in message, message
    assert "could not be removed" in message, message
    assert "put back" not in message and ".deck-old-" not in message, message
    after = {p.name: p.read_bytes() for p in (folder / "deck").iterdir()}
    assert after == {**before, moves_in[0]: after[moves_in[0]]}
    assert not [p for p in folder.iterdir() if p.name.startswith(".deck-")]


def test_stuck_new_image_replaced_by_its_old_one_is_not_reported(
    tmp_path, monkeypatch, stand_in
):
    """A new image that could not be deleted but was replaced by the old image of the same
    name is gone, so nothing is reported beyond the first error."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    deck.write_math_images(folder, plan)
    for old in (folder / "deck").glob("*.png"):
        old.write_bytes(b"old " + old.name.encode())
    before = {p.name: p.read_bytes() for p in (folder / "deck").iterdir()}
    moves_in: list[str] = []
    _full_disk_on_second_move_in(monkeypatch, moves_in)
    _locked_new_image(monkeypatch, moves_in)
    with pytest.raises(OSError, match="No space") as caught:
        deck.write_math_images(folder, plan)
    assert moves_in[0] in before
    assert "could not be removed" not in str(caught.value), str(caught.value)
    assert {p.name: p.read_bytes() for p in (folder / "deck").iterdir()} == before
    assert not [p for p in folder.iterdir() if p.name.startswith(".deck-")]


def test_interrupted_swap_notes_where_the_old_images_are(
    tmp_path, monkeypatch, stand_in
):
    """An interrupt keeps its type; the folder holding old images it could not put back is
    in a note on it."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    deck.write_math_images(folder, plan)
    real = os.replace

    def interrupt_in_and_lock_back(src, dst):
        src, dst = Path(src), Path(dst)
        if src.parent.name.startswith(".deck-old-"):
            raise PermissionError("locked")
        if src.parent.name.startswith(".deck-") and dst.parent.name == "deck":
            raise KeyboardInterrupt
        return real(src, dst)

    monkeypatch.setattr(deck.os, "replace", interrupt_in_and_lock_back)
    with pytest.raises(KeyboardInterrupt) as caught:
        deck.write_math_images(folder, plan)
    kept = [p for p in folder.iterdir() if p.name.startswith(".deck-old-")]
    notes = " ".join(getattr(caught.value, "__notes__", []))
    assert len(kept) == 1 and str(kept[0]) in notes and "locked" in notes, notes


def test_failed_restore_puts_back_every_image_it_can(tmp_path, monkeypatch, stand_in):
    """One old image that cannot move back does not strand the others in the aside folder."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    deck.write_math_images(folder, plan)
    before = {p.name: p.read_bytes() for p in (folder / "deck").glob("*.png")}
    locked = sorted(before)[0]
    real = os.replace

    def fail_one_back(src, dst):
        src, dst = Path(src), Path(dst)
        if src.parent.name.startswith(".deck-old-") and src.name == locked:
            raise PermissionError("locked")
        if src.parent.name.startswith(".deck-") and dst.parent.name == "deck":
            if not src.parent.name.startswith(".deck-old-"):
                raise OSError(28, "No space left on device")
        return real(src, dst)

    monkeypatch.setattr(deck.os, "replace", fail_one_back)
    with pytest.raises(OSError, match="No space") as caught:
        deck.write_math_images(folder, plan)
    after = {p.name: p.read_bytes() for p in (folder / "deck").glob("*.png")}
    assert after == {k: v for k, v in before.items() if k != locked}
    kept = [p for p in folder.iterdir() if p.name.startswith(".deck-old-")]
    assert len(kept) == 1 and str(kept[0]) in str(caught.value)
    assert [p.name for p in kept[0].iterdir()] == [locked]


def test_read_only_old_image_is_replaced(tmp_path, stand_in):
    """A read-only old image is moved aside and removed, not a failure half way."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    (folder / "deck").mkdir()
    stale = folder / "deck" / "9-key.png"
    stale.write_bytes(b"stale")
    stale.chmod(stat.S_IREAD)
    written = deck.write_math_images(folder, plan)
    names = sorted(p.name for p in (folder / "deck").iterdir())
    assert names == sorted(p.name for p in written)
    assert not [p for p in folder.iterdir() if p.name.startswith(".deck-")]


def test_refuses_without_the_text_font(tmp_path):
    """Scenario: Refuses without the text font (Calibri hidden, no stand-in)."""
    path = tmp_path / "x.png"
    with pytest.raises(ValueError, match="Calibri"):
        deck.render_math_line("a $x$", path, role="key")
    assert not path.exists()


def test_stale_images_removed(tmp_path, monkeypatch, stand_in):
    """Scenario: Stale images removed (and deck/ created; no temporary file on failure)."""
    folder = _copy_good(tmp_path)
    plan = deck.build_plan(folder, _spec(), window=WINDOW)
    (folder / "deck").mkdir()
    (folder / "deck" / "9-key.png").write_bytes(b"stale")
    (folder / "deck" / "notes.txt").write_bytes(b"keep me")
    written = deck.write_math_images(folder, plan)
    assert not (folder / "deck" / "9-key.png").exists()
    assert (folder / "deck" / "notes.txt").read_bytes() == b"keep me"
    expected = {
        line["image"]
        for _, _, line in deck._plan_lines(plan)
        if line.get("image") is not None
    }
    assert {p.relative_to(folder).as_posix() for p in written} == expected
    assert all((folder / name).is_file() for name in expected)

    fresh = _copy_good(tmp_path / "fresh")
    deck.write_math_images(fresh, plan)
    assert (fresh / "deck").is_dir()

    broken = _copy_good(tmp_path / "broken")

    def refuse(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr(deck.os, "replace", refuse)
    with pytest.raises(PermissionError):
        deck.write_math_images(broken, plan)
    assert not (broken / "deck").exists() or not any((broken / "deck").iterdir())
    assert not [p for p in broken.iterdir() if p.name.startswith(".deck-")]


# ---------------------------------------------------------------------------
# Deck Speaker Notes
# ---------------------------------------------------------------------------


def test_notes_on_every_slide(tmp_path):
    """Scenario: Notes on every slide (every reference URL is in its item's notes)."""
    _, plan = _plan(tmp_path)
    assert plan["title_slide"]["notes"].strip()
    assert plan["closing"]["notes"].strip()
    spec = _spec()
    for item, title in zip(
        plan["items"],
        [
            "Lift peaks twice per beat in this fixture "
            "([#231](https://github.com/talmolab/mosquito-cfd/pull/231), "
            "[#237](https://github.com/talmolab/mosquito-cfd/issues/237))",
            "The grid is a synthetic sweep, not real flight "
            "([#242](https://github.com/talmolab/mosquito-cfd/pull/242))",
        ],
        strict=True,
    ):
        assert item["notes"].strip()
        for ref in spec["references"]:
            if ref["item_title"] == title:
                assert ref["url"] in item["notes"]
    definitions = plan["items"][0]["definitions"]["notes"]
    assert definitions == (
        "WHAT TO SAY\n"
        "Each click adds one term. Read each symbol and its meaning aloud.\n"
        "\n"
        "TERMS\n"
        "1. C_L lift coefficient, lift over dynamic pressure times wing area\n"
        "2. analytic curve: the exact formula above, with no noise\n"
        "3. \\tau phase in the beat, one beat long\n"
        "\n"
        "EQUATION\n"
        "C_L = 1.2\\,\\sin^2(2\\pi\\tau)"
    )
    reason = spec["no_figure"][0]["reason"]
    assert f"NO FIGURE\n{reason}" in plan["items"][1]["notes"]


def test_optional_blocks(tmp_path):
    """Scenario: Optional blocks (with In plain terms, Defined and a figure; with none)."""
    _, plan = _plan(tmp_path)
    full, bare = plan["items"][0]["notes"], plan["items"][1]["notes"]
    order = [
        full.index(h)
        for h in ("IN PLAIN TERMS", "THE ERROR, DEFINED", "DETAILS IF ASKED", "SOURCES")
    ]
    assert order == sorted(order)
    assert "NO FIGURE" not in full
    for heading in ("IN PLAIN TERMS", "THE ERROR, DEFINED", "DETAILS IF ASKED"):
        assert heading not in bare
    assert bare.index("WHAT TO SAY") < bare.index("NO FIGURE") < bare.index("SOURCES")

    md = (GOOD / "report.md").read_text(encoding="utf-8")
    equation = next(
        line for line in md.splitlines() if line.startswith("**Equation:**")
    )
    _, plan = _plan(tmp_path / "no-equation", md=md.replace(equation + "\n\n", ""))
    notes = plan["items"][0]["definitions"]["notes"]
    assert "TERMS\n" in notes and "EQUATION" not in notes
    assert plan["items"][0]["definitions"]["equation"] is None


def test_title_notes(tmp_path):
    """Scenario: Title notes (two excluded PRs; none)."""
    _, plan = _plan(tmp_path)
    notes = plan["title_slide"]["notes"]
    assert "This covers 2026-11-30 to 2026-12-07, Pacific time." in notes
    assert "EXCLUDED PRS\n#250 " in notes and "\n#243 " in notes
    spec = _spec()
    spec["excluded_prs"] = []
    _, plan = _plan(tmp_path / "none", spec=spec)
    assert plan["title_slide"]["notes"].endswith("EXCLUDED PRS\nNone.")
    assert set(plan["title_slide"]) == {"date", "notes"}


def test_sources_without_a_url(tmp_path):
    """Scenario: Sources without a URL (a run copy; a vault commit)."""
    spec = _spec()
    title = spec["references"][0]["item_title"]
    spec["references"] += [
        {
            "kind": "run",
            "item_title": title,
            "ref": "run-a",
            "sources": [
                {
                    "repo": "run-copy",
                    "path": "runs/a.json",
                    "sha256": "f" * 64,
                    "location": "gh-04:/data/runs/a/run_metadata.json",
                }
            ],
        },
        {
            "kind": "vault_commit",
            "item_title": title,
            "ref": "notes",
            "sources": [{"repo": "vault", "path": "x.md", "commit": "e" * 40}],
        },
    ]
    _, plan = _plan(tmp_path, spec=spec)
    notes = plan["items"][1]["notes"]
    assert (
        f"run run-a: run copy runs/a.json sha256 {'f' * 64}, "
        "from gh-04:/data/runs/a/run_metadata.json"
    ) in notes
    assert f"vault_commit notes: vault @ {'e' * 40}" in notes


def test_figure_details(tmp_path):
    """Scenario: Figure details (generated; reused; reused with provisional_pr 260)."""
    _, plan = _plan(tmp_path)
    notes = plan["items"][0]["notes"]
    assert "DETAILS IF ASKED\nLab-frame lift over one beat" in notes
    assert "script: scripts/lift.py" in notes

    spec = _spec()
    figure = spec["figures"][0]
    for key in ("script", "script_sha256", "inputs"):
        figure.pop(key)
    figure.update(
        origin="reused",
        label_check="visual",
        source_repo="mosquito-cfd",
        source_path="docs/figures/lift.png",
        source_commit="d" * 40,
    )
    _, plan = _plan(tmp_path / "reused", spec=spec)
    notes = plan["items"][0]["notes"]
    assert f"source: docs/figures/lift.png @ {'d' * 40}" in notes
    assert "provisional_pr" not in notes

    provisional = copy.deepcopy(spec)
    provisional["figures"][0]["provisional_pr"] = 260
    _, plan = _plan(tmp_path / "provisional", spec=provisional)
    assert "provisional_pr 260" in plan["items"][0]["notes"]


# ---------------------------------------------------------------------------
# The week's script (House Style Deck)
# ---------------------------------------------------------------------------


def test_week_script(tmp_path, monkeypatch):
    """Scenario: Week script (relative require; never overwritten; another drive)."""
    folder = _copy_good(tmp_path)
    helper = tmp_path / "vault's deck style" / "deck-style"
    helper.mkdir(parents=True)
    path = deck.write_week_script(folder, helper)
    text = path.read_text(encoding="ascii")
    match = re.search(r"path\.join\(__dirname, (\"[^\"]*\")\)\);", text)
    assert match, text
    rel = json.loads(match.group(1))
    assert "\\" not in rel
    assert (folder / rel).resolve() == (helper / "house_style.js").resolve()
    assert str(tmp_path) not in text and not re.search(r"[A-Za-z]:[\\/]", text)

    path.write_text(text + "// a hand-added slide\n", encoding="ascii")
    before = path.read_bytes()
    deck.write_week_script(folder, helper)
    assert path.read_bytes() == before

    def no_relative(*args, **kwargs):
        raise ValueError("path is on mount 'C:', start on mount 'D:'")

    monkeypatch.setattr(deck.os.path, "relpath", no_relative)
    text = deck.week_script(folder, helper)
    absolute = (helper / "house_style.js").resolve().as_posix()
    assert f"require({json.dumps(absolute)})" in text


def test_week_script_helper_reads_both_require_forms(tmp_path, monkeypatch):
    """``week_script_helper`` gives the house_style.js a make_deck.js requires (R13-I6)."""
    folder = _copy_good(tmp_path)
    helper = tmp_path / "vault" / "deck-style"
    helper.mkdir(parents=True)
    wanted = (helper / "house_style.js").resolve()
    text = deck.week_script(folder, helper)
    assert deck.week_script_helper(text, folder) == wanted
    edited = text.replace(
        "extraSlides: (pres, blocks) => {},",
        'extraSlides: (pres, blocks) => { blocks.contentSlide(pres, "Extra"); },',
    )
    assert deck.week_script_helper(edited, folder) == wanted

    def no_relative(*args, **kwargs):
        raise ValueError("path is on mount 'C:', start on mount 'D:'")

    monkeypatch.setattr(deck.os.path, "relpath", no_relative)
    absolute = deck.week_script(folder, helper)
    assert deck.week_script_helper(absolute, folder) == wanted


@pytest.mark.parametrize(
    "text",
    [
        "",
        'const { buildWeeklyDeck } = require("./house_style.js");\n',
        "const { buildWeeklyDeck } = require(helperPath);\n",
        'const x = require(path.join(__dirname, "../deck-style/house_style.js"));\n',
        'const { buildWeeklyDeck } = require(path.join(__dirname, "a.js"));\n'
        'const { buildWeeklyDeck } = require(path.join(__dirname, "b.js"));\n',
        'const { buildWeeklyDeck } = require(path.join(__dirname, "a.js);\n',
        'const { buildWeeklyDeck } = require(path.join(__dirname, "a\\q.js"));\n',
    ],
    ids=[
        "empty",
        "bare-relative",
        "variable",
        "not-buildWeeklyDeck",
        "two",
        "bad-json",
        "bad-escape",
    ],
)
def test_week_script_helper_none_when_unreadable(tmp_path, text):
    """A require it cannot read, or two of them, gives ``None``."""
    assert deck.week_script_helper(text, tmp_path) is None


def test_week_script_shows_the_extra_slides_hook(tmp_path):
    """make_deck.js passes an options object and shows how to add a one-off slide."""
    text = deck.week_script(_copy_good(tmp_path), tmp_path / "deck-style")
    call = text[text.index("buildWeeklyDeck(\n") :]
    assert re.search(r"\{\s*extraSlides: \(pres, blocks\) => \{\},\s*\}", call), text


if __name__ == "__main__" and "--regenerate-golden" in sys.argv:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        (GOOD / "deck.json").write_bytes(_golden_text(Path(tmp)).encode("utf-8"))
    print("wrote", GOOD / "deck.json", "from", os.getcwd())
