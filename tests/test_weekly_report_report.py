"""Report Lint and Report Provenance Metadata tests (add-weekly-report-command).

The clean-report fixture lives in ``tests/fixtures/weekly_report/good/``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from _git_fakes import make_repo

from mosquito_cfd import weekly_report as wr

GOOD = Path(__file__).resolve().parent / "fixtures" / "weekly_report" / "good"
SHA_A = "a" * 40
SHA_B = "b" * 40
NOW = datetime(2026, 12, 7, 18, 30, tzinfo=UTC)


def _good_spec():
    return json.loads((GOOD / "spec.json").read_text(encoding="utf-8"))


def _good_md():
    return (GOOD / "report.md").read_text(encoding="utf-8")


def _has(problems, *words):
    return any(all(w in p for w in words) for p in problems)


# ---------------------------------------------------------------------------
# Report Lint
# ---------------------------------------------------------------------------


def _item(
    title,
    *,
    why="A reason.",
    result="A result.",
    conclusion="A conclusion.",
    plain=None,
    defined=None,
):
    lines = [f"### {title}", f"**Why:** {why}", f"**Result:** {result}"]
    lines.append(f"**Conclusion:** {conclusion}")
    if plain is not None:
        lines.append(f"**In plain terms:** {plain}")
    if defined is not None:
        lines.append(f"**Defined:** {defined}")
    return "\n".join(lines)


def _words(n, word="word"):
    return " ".join([word] * n)


def _report(items, bullets=("Next step.",), also=None, title="## Weekly report"):
    parts = [title, ""]
    for item in items:
        parts += [item, ""]
    if also is not None:
        parts += [f"**Also:** {also}", ""]
    parts.append("## Next")
    parts += [f"- {b}" for b in bullets]
    return "\n".join(parts) + "\n"


EMPTY_SPEC = {"references": [], "excluded_prs": [], "figures": []}


def test_clean_report_passes():
    """Scenario: Clean report passes."""
    assert wr.lint_report(_good_md(), _good_spec()) == []


def test_bom_is_ignored():
    """A leading BOM does not break the title-first rule."""
    assert wr.lint_report("\ufeff" + _good_md(), _good_spec()) == []


def test_excluded_pr_leaked_into_the_report():
    """Scenario: Excluded PR leaked into the report."""
    md = _good_md().replace(
        "The IAMReX upstream survey was filed",
        "Archived ([#250](https://github.com/talmolab/mosquito-cfd/pull/250)); survey filed",
    )
    assert _has(wr.lint_report(md, _good_spec()), "PR 250")


def test_similar_pr_number_is_not_a_leak():
    """Scenario: Similar PR number is not a leak."""
    md = _good_md().replace("pull/240>", "pull/2501>")
    assert not _has(wr.lint_report(md, _good_spec()), "PR 250")


def test_item_limits():
    """Scenario: Item limits (6 items; 4 Next bullets)."""
    six = [_item(f"Item {i}") for i in range(6)]
    assert _has(wr.lint_report(_report(six), EMPTY_SPEC), "items")
    one = [_item("Item")]
    four = ("a.", "b.", "c.", "d.")
    assert _has(wr.lint_report(_report(one, bullets=four), EMPTY_SPEC), "Next")


def test_item_limits_at_the_boundary():
    """Scenario: Item limits at the boundary (exactly 5 items and 3 bullets)."""
    five = [_item(f"Item {i}") for i in range(5)]
    assert wr.lint_report(_report(five, bullets=("a.", "b.", "c.")), EMPTY_SPEC) == []


def test_image_line_inside_an_item_accepted():
    """Scenario: Image line inside an item accepted."""
    item = _item("Fig").replace(
        "**Conclusion:**", "![](figures/a.png)\n**Conclusion:**"
    )
    spec = {**EMPTY_SPEC, "figures": [{"file": "figures/a.png"}]}
    assert wr.lint_report(_report([item]), spec) == []


def test_wrapped_label_line_rejected():
    """Scenario: Wrapped label line rejected."""
    item = _item("Wrapped", result="A result that\ncontinues here.")
    assert _has(wr.lint_report(_report([item]), EMPTY_SPEC), "Wrapped")


def test_missing_label():
    """Scenario: Missing label."""
    item = "### No conclusion\n**Why:** x.\n**Result:** y."
    assert _has(
        wr.lint_report(_report([item]), EMPTY_SPEC), "No conclusion", "Conclusion"
    )


@pytest.mark.parametrize(
    ("item", "word"),
    [
        (
            "### Dup\n**Why:** a.\n**Why:** b.\n**Result:** c.\n**Conclusion:** d.",
            "duplicate",
        ),
        ("### Order\n**Result:** c.\n**Why:** a.\n**Conclusion:** d.", "order"),
        (
            "### Odd\n**Why:** a.\n**Result:** c.\n**Conclusion:** d.\n**Notes:** e.",
            "Notes",
        ),
        (
            "### Late\n**Why:** a.\n**Result:** c.\n**In plain terms:** e.\n**Conclusion:** d.",
            "order",
        ),
    ],
)
def test_label_grammar(item, word):
    """Duplicate, out-of-order and unknown labels are grammar problems."""
    assert _has(wr.lint_report(_report([item]), EMPTY_SPEC), word)


def test_missing_next_section():
    """A report without ``## Next`` is a grammar problem."""
    md = "## Weekly report\n\n" + _item("Only") + "\n"
    assert _has(wr.lint_report(md, EMPTY_SPEC), "## Next")


def test_title_must_come_first_and_once():
    """Exactly one ``## `` title line, first."""
    md = _report([_item("A")], title="Intro text\n\n## Weekly report")
    assert _has(wr.lint_report(md, EMPTY_SPEC), "title")
    md = _report([_item("A")], title="## Weekly report\n\n## Second title")
    assert _has(wr.lint_report(md, EMPTY_SPEC), "title")


def test_no_items():
    """At least one item."""
    assert _has(wr.lint_report(_report([]), EMPTY_SPEC), "item")


def test_also_line_rules():
    """One optional ``**Also:**`` line after the last item; no item may follow it."""
    ok = _report([_item("A")], also="Something small.")
    assert wr.lint_report(ok, EMPTY_SPEC) == []
    bad = ok.replace(
        "## Next",
        "### After also\n**Why:** a.\n**Result:** b.\n**Conclusion:** c.\n\n## Next",
    )
    assert _has(wr.lint_report(bad, EMPTY_SPEC), "Also")


def test_bare_url_rejected():
    """A bare URL is neither a link target nor inside <...>."""
    item = _item(
        "Bare", why="See https://github.com/talmolab/mosquito-cfd/pull/7 for detail."
    )
    assert _has(wr.lint_report(_report([item]), EMPTY_SPEC), "bare URL")


def test_reference_url_must_be_linked_in_its_item():
    """A reference URL that appears only in another item is a problem."""
    url = "https://github.com/talmolab/mosquito-cfd/pull/7"
    items = [_item("First", why=f"See [#7]({url})."), _item("Second")]
    ref = {"kind": "merged_pr", "item_title": "Second", "url": url}
    spec = {**EMPTY_SPEC, "references": [ref]}
    assert _has(wr.lint_report(_report(items), spec), "Second", url)
    ref_ok = {**ref, "item_title": "First"}
    assert wr.lint_report(_report(items), {**EMPTY_SPEC, "references": [ref_ok]}) == []


def test_reference_without_url_is_not_checked_for_a_link():
    """Vault commits and runs may have no URL."""
    ref = {"kind": "run", "item_title": "A", "ref": "run-1"}
    assert (
        wr.lint_report(_report([_item("A")]), {**EMPTY_SPEC, "references": [ref]}) == []
    )


def test_reference_to_unknown_item():
    """A reference whose item_title is not a report item is a problem."""
    ref = {
        "kind": "merged_pr",
        "item_title": "Missing",
        "url": "https://x.invalid/pull/1",
    }
    assert _has(
        wr.lint_report(_report([_item("A")]), {**EMPTY_SPEC, "references": [ref]}),
        "Missing",
    )


def test_unreferenced_figure_and_unknown_image():
    """Every image is a known figure, and every figure is shown."""
    spec = {**EMPTY_SPEC, "figures": [{"file": "figures/a.png"}]}
    assert _has(wr.lint_report(_report([_item("A")]), spec), "figures/a.png")
    item = _item("A").replace("**Conclusion:**", "![](figures/b.png)\n**Conclusion:**")
    assert _has(wr.lint_report(_report([item]), EMPTY_SPEC), "figures/b.png")


def test_image_reference_forms_resolve_like_report_image_refs():
    """``<…>`` and ``%20`` image paths match the figure file."""
    spec = {**EMPTY_SPEC, "figures": [{"file": "figures/a b.png"}]}
    for ref in ("<figures/a b.png>", "figures/a%20b.png"):
        item = _item("A").replace("**Conclusion:**", f"![]({ref})\n**Conclusion:**")
        assert wr.lint_report(_report([item]), spec) == [], ref


def test_jargon_without_explanation():
    """Scenario: Jargon without explanation."""
    item = _item("Grid", result="GCI is 3.7 % for CF_normal.")
    assert _has(wr.lint_report(_report([item]), EMPTY_SPEC), "Grid", "plain")
    explained = _item(
        "Grid",
        result="GCI is 3.7 %.",
        plain="That is the grid error bar.",
        defined="GCI compares the medium and fine grids, divided by the fine value.",
    )
    assert wr.lint_report(_report([explained]), EMPTY_SPEC) == []


def test_glossary_word_boundaries():
    """Scenario: Glossary word boundaries."""
    item = _item("Words", result="Retrained; Result unchanged.")
    assert wr.lint_report(_report([item]), EMPTY_SPEC) == []


def test_reynolds_subscript_is_a_glossary_term():
    """Scenario: Reynolds subscript is a glossary term."""
    item = _item("Re", result="Re_P = 120.")
    assert _has(wr.lint_report(_report([item]), EMPTY_SPEC), "plain")


@pytest.mark.parametrize(
    "result", ["R² = 0.91.", "R² = 0.91 over 3 seeds.", "RMSE 0.1."]
)
def test_seed_counts(result):
    """Scenario: Seed counts."""
    item = _item("Fit", result=result, plain="Explained.")
    assert _has(wr.lint_report(_report([item]), EMPTY_SPEC), "seed")


@pytest.mark.parametrize(
    "result",
    ["R² 0.88–0.93 over 5 seeds.", "5-seed R² range 0.88–0.93.", "R² = 0.91 (1 seed)."],
)
def test_seed_counts_accepted(result):
    """Scenario: Seed counts accepted."""
    item = _item("Fit", result=result, plain="Explained.")
    assert not _has(wr.lint_report(_report([item]), EMPTY_SPEC), "seed")


def test_seed_rule_applies_to_conclusion_and_plain_terms():
    """The seeds rule covers the Conclusion and In plain terms lines too."""
    item = _item("Fit", conclusion="Skill holds at R2 0.9.", plain="Fine.")
    assert _has(wr.lint_report(_report([item]), EMPTY_SPEC), "seed")


# ---------------------------------------------------------------------------
# Report Lint: deck revision (caps, Defined, images, raw HTML)
# ---------------------------------------------------------------------------


def _length(problems):
    return [p for p in problems if p.startswith("length:")]


def test_word_caps():
    """Scenario: Word caps (31-word Result, 71 in total, 13-word title, 16-word bullet)."""
    long_result = _item("Caps", result=_words(31))
    problems = wr.lint_report(_report([long_result]), EMPTY_SPEC)
    assert _has(problems, "length", "Caps", "Result", "31")

    total = _item("Total", why=_words(20), result=_words(26), conclusion=_words(25))
    assert _has(wr.lint_report(_report([total]), EMPTY_SPEC), "length", "Total", "71")

    title = " ".join(f"t{i}" for i in range(13))
    assert _has(wr.lint_report(_report([_item(title)]), EMPTY_SPEC), "length", "13")

    bullet = _words(16)
    problems = wr.lint_report(_report([_item("A")], bullets=(bullet,)), EMPTY_SPEC)
    assert _has(problems, "length", "Next", "16")


def test_word_caps_at_the_boundary():
    """Scenario: Word caps at the boundary (30, 70, 12 and 15 words pass)."""
    title = " ".join(f"t{i}" for i in range(12))
    item = _item(title, why=_words(10), result=_words(30), conclusion=_words(30))
    md = _report([item], bullets=(_words(15),))
    assert _length(wr.lint_report(md, EMPTY_SPEC)) == []


def test_link_urls_are_not_words():
    """Scenario: Link URLs are not words (a link counts as its text)."""
    result = _words(29) + " [#231](https://github.com/x/y/pull/231)"
    item = _item("Link", result=result)
    assert _length(wr.lint_report(_report([item]), EMPTY_SPEC)) == []


def test_also_parts():
    """Scenario: Also parts (5 parts, a 21-word part, an empty line; 4 x 20 words pass)."""
    five = "; ".join(f"part {i}" for i in range(5))
    assert _has(wr.lint_report(_report([_item("A")], also=five), EMPTY_SPEC), "Also")
    long_part = _words(21) + "; short"
    assert _has(wr.lint_report(_report([_item("A")], also=long_part), EMPTY_SPEC), "21")
    empty = _report([_item("A")], also="")
    assert _has(wr.lint_report(empty, EMPTY_SPEC), "Also")
    four = "; ".join([_words(20)] * 4)
    assert _length(wr.lint_report(_report([_item("A")], also=four), EMPTY_SPEC)) == []
    in_link = "[a; b; c; d; e](https://x.org/1); two"
    assert (
        _length(wr.lint_report(_report([_item("A")], also=in_link), EMPTY_SPEC)) == []
    )
    in_autolink = "see <https://x.org/a;%20b>; two; three; four"
    assert (
        _length(wr.lint_report(_report([_item("A")], also=in_autolink), EMPTY_SPEC))
        == []
    )


def _defined_problems(**kwargs):
    item = _item("Metric", plain="Plain.", **kwargs)
    return [
        p
        for p in wr.lint_report(_report([item]), EMPTY_SPEC)
        if "Defined" in p and "Metric" in p
    ]


@pytest.mark.parametrize(
    "result",
    [
        "RMSE 0.1 over 5 seeds.",
        "RMSEs 0.1 over 5 seeds.",
        "RMSE-based gap.",
        "GCI-limited.",
        "NRMSE 0.1 over 5 seeds.",
        "MAE 0.1.",
        "R² 0.9 over 5 seeds.",
        "GCI 3.7.",
        "Re_P 120.",
        "12% lower.",
        "12 % lower.",
        "1.31× higher.",
        "Skill holds over 5 seeds.",
        "The error grows.",
        "A relative difference of half.",
    ],
)
def test_metric_needs_a_definition(result):
    """Scenario: Metric needs a definition (Result)."""
    assert _defined_problems(result=result), result


def test_metric_needs_a_definition_in_conclusion_and_plain_terms():
    """Scenario: Metric needs a definition (Conclusion; In plain terms; Why is not scanned)."""
    assert _defined_problems(conclusion="The error stays below 5 %.")
    item = _item("Metric", plain="RMSE is the typical gap.")
    assert _has(wr.lint_report(_report([item]), EMPTY_SPEC), "Defined", "Metric")
    assert not _defined_problems(why="RMSE and 12% and error.")


@pytest.mark.parametrize(
    "result",
    [
        "With error bars shown.",
        "With an error-bar band.",
        "R2D2 ran.",
        "Retrained it.",
        "Re-ran it.",
        "The grid uncertainty unknown here.",
        "See [x](https://a.org/v2%20c).",
        "See <https://a.org/v2%20c>.",
    ],
)
def test_not_a_metric(result):
    """Scenario: Not a metric."""
    assert not _defined_problems(result=result), result


def test_url_removal_matters_for_autolinks():
    """Scenario: Not a metric (the autolink would fire if its URL were kept)."""
    rendered = wr.render_inline("See <https://a.org/v2%20c>.")
    assert "v2%20c" in rendered  # an autolink renders as its URL
    assert "v2%20c" not in wr.trigger_text("See <https://a.org/v2%20c>.")
    assert "v2%20c" not in wr.render_inline("See [x](https://a.org/v2%20c).")


def test_definition_present():
    """Scenario: Definition present (with or without In plain terms; order enforced)."""
    with_plain = _item("D", result="RMSE 0.1 over 5 seeds.", plain="P.", defined="D.")
    assert wr.lint_report(_report([with_plain]), EMPTY_SPEC) == []
    no_plain = _item("D", result="12% lower.", defined="D.")
    assert wr.lint_report(_report([no_plain]), EMPTY_SPEC) == []
    swapped = (
        "### D\n**Why:** a.\n**Result:** 12% lower.\n**Conclusion:** c.\n"
        "**Defined:** d.\n**In plain terms:** p."
    )
    assert _has(wr.lint_report(_report([swapped]), EMPTY_SPEC), "order")


@pytest.mark.parametrize(
    "line",
    [
        "**Result:** See ![](figures/a.png) here.",
        '**Result:** A <img src="figures/a.png"> here.',
        "**Result:** A<br>break.",
        "**Result:** A <!-- note --> here.",
        "**Result:** See <figures/a.png> here.",
        "**Result:** If k<n and m holds.",
    ],
)
def test_stray_image_syntax_and_raw_html(line):
    """Scenario: Stray image syntax and raw HTML."""
    item = _item("Raw").replace("**Result:** A result.", line)
    problems = wr.lint_report(_report([item]), EMPTY_SPEC)
    assert _has(problems, "Raw") or _has(problems, "image") or _has(problems, "HTML")
    assert any(("HTML" in p) or ("![" in p) for p in problems), problems


@pytest.mark.parametrize(
    "line",
    [
        "**Result:** See <https://example.org>.",
        "**Result:** Use `<br>` in code.",
        "**Result:** If k < n and m holds.",
        "**Result:** φ₀<α₀ holds.",
    ],
)
def test_not_raw_html(line):
    """Scenario: Stray image syntax and raw HTML (the exemptions)."""
    item = _item("Ok").replace("**Result:** A result.", line)
    assert wr.lint_report(_report([item]), EMPTY_SPEC) == []


def test_image_path_in_angle_brackets_is_not_raw_html():
    """An image line's ``<…>`` path is not raw HTML."""
    item = _item("A").replace(
        "**Conclusion:**", "![](<figures/a b.png>)\n**Conclusion:**"
    )
    spec = {**EMPTY_SPEC, "figures": [{"file": "figures/a b.png"}]}
    assert wr.lint_report(_report([item]), spec) == []


def test_image_line_inside_a_fence():
    """Scenario: Image line inside a fence."""
    fenced = _item("Fenced").replace(
        "**Conclusion:**", "```\n![](figures/a.png)\n```\n**Conclusion:**"
    )
    md = _report([fenced])
    assert "figures/a.png" not in wr.report_image_refs(md)
    assert _has(wr.lint_report(md, EMPTY_SPEC), "grammar", "Fenced")


def test_figure_referenced_twice():
    """Scenario: Figure referenced twice (paths compared after resolving)."""
    item = _item("Twice").replace(
        "**Conclusion:**",
        "![](figures/a%20b.png)\n![](<figures/a b.png>)\n**Conclusion:**",
    )
    spec = {**EMPTY_SPEC, "figures": [{"file": "figures/a b.png"}]}
    assert _has(
        wr.lint_report(_report([item]), spec), "figures/a b.png", "more than once"
    )
    dotted = _item("Dot").replace(
        "**Conclusion:**", "![](figures/a.png)\n![](./figures/a.png)\n**Conclusion:**"
    )
    spec = {**EMPTY_SPEC, "figures": [{"file": "figures/a.png"}]}
    assert _has(wr.lint_report(_report([dotted]), spec), "more than once")


def test_image_references():
    """Scenario: Image references."""
    md = _report(
        [
            _item("A").replace(
                "**Conclusion:**",
                "![a](figures/a.png)\n![](<figures/a b.png>)\n![](figures/c%20d.png)\n"
                "**Conclusion:**",
            )
        ]
    )
    assert wr.report_image_refs(md) == [
        "figures/a.png",
        "figures/a b.png",
        "figures/c d.png",
    ]


def test_word_counting():
    """Scenario: Word counting (every token counts; markup is rendered first)."""
    assert wr.count_words("φ₀ = 19.5 deg") == 4
    assert wr.count_words("*Anopheles coluzzii* uses `ns.cfl`") == 4
    assert (
        wr.count_words("[#231](https://github.com/x/y/pull/231) and <https://a.org>")
        == 3
    )


def test_image_line_in_next_or_after_also_is_a_grammar_problem():
    """Images belong inside items."""
    md = _report([_item("A")], bullets=("x",)).replace("- x", "![](figures/a.png)")
    assert _has(wr.lint_report(md, EMPTY_SPEC), "grammar")
    md = _report([_item("A")], also="y").replace(
        "## Next", "![](figures/a.png)\n\n## Next"
    )
    assert _has(wr.lint_report(md, EMPTY_SPEC), "grammar")


def test_glossary_runs_on_trigger_text():
    """The glossary rule reads the rendered Result with URLs removed, and sees hyphenated terms."""
    url_only = _item("Url", result="See [the PR](https://x.org/RMSE/Re/1).")
    assert not _has(wr.lint_report(_report([url_only]), EMPTY_SPEC), "plain")
    hyphen = _item("Hyphen", result="An RMSE-based gap.", defined="D.")
    assert _has(wr.lint_report(_report([hyphen]), EMPTY_SPEC), "Hyphen", "plain")


def test_title_with_link_counts_rendered_words():
    """A ``([#242](url))`` title counts its link text, not the URL."""
    link = "([#242](https://github.com/x/y/pull/242))"
    eleven = " ".join(f"t{i}" for i in range(11)) + " " + link
    assert _length(wr.lint_report(_report([_item(eleven)]), EMPTY_SPEC)) == []
    twelve = " ".join(f"t{i}" for i in range(12)) + " " + link
    assert _has(wr.lint_report(_report([_item(twelve)]), EMPTY_SPEC), "length", "13")


# ---------------------------------------------------------------------------
# PNG helper (metadata fixtures)
# ---------------------------------------------------------------------------


def _png(path: Path, width: int, dpi: int | None = 200):
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (width, 2), "white")
    if dpi is None:
        image.save(path, format="PNG")
    else:
        image.save(path, format="PNG", dpi=(dpi, dpi))
    return path


# ---------------------------------------------------------------------------
# Report Provenance Metadata
# ---------------------------------------------------------------------------


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """``<tmp>/reports/2026-12-07`` with one generated and one reused figure."""
    make_repo(tmp_path, monkeypatch)  # isolate the git environment
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    folder = tmp_path / "reports" / "2026-12-07"
    _png(folder / "figures" / "gen.png", 600, 200)
    _png(folder / "figures" / "reused.png", 900, 150)
    script = folder / "scripts" / "gen.py"
    script.parent.mkdir(parents=True)
    script.write_text("print('figure')\n", encoding="utf-8", newline="\n")
    (folder / "report.md").write_text(FOLDER_REPORT, encoding="utf-8", newline="\n")
    _write_deck(folder, _spec(folder))
    return folder


FOLDER_REPORT = """\
## Weekly report, 2026-12-07

### Lift

**Why:** See [#231](https://github.com/talmolab/mosquito-cfd/pull/231).

**Result:** A result.

![gen](figures/gen.png)

![reused](figures/reused.png)

**Conclusion:** A conclusion.

## Next

- Next step.
"""


def _write_deck(folder: Path, spec: dict) -> Path:
    """Build ``report.pptx`` with the committed STIX Two Text charmap (no font install needed)."""
    from mosquito_cfd.weekly_report_deck import write_report_deck

    charmap = GOOD.parent / "stix_two_text_charmap.json"
    glyphs = frozenset(json.loads(charmap.read_text(encoding="utf-8"))["codepoints"])
    window = wr.ReportWindow(
        datetime(2026, 11, 30).date(), datetime(2026, 12, 7).date(), "fallback_7d"
    )
    return write_report_deck(folder, spec, glyphs=glyphs, window=window)


def _spec(folder: Path) -> dict:
    return {
        "report_date": "2026-12-07",
        "references": [
            {
                "kind": "merged_pr",
                "item_title": "Lift",
                "ref": "#231",
                "url": "https://github.com/talmolab/mosquito-cfd/pull/231",
                "sources": [
                    {"repo": "mosquito-cfd", "path": "docs/x.md", "commit": SHA_A}
                ],
            },
            {
                "kind": "run",
                "item_title": "Lift",
                "ref": "run_metadata.json",
                "sources": [{"repo": "vault", "path": "runs/a.json", "commit": SHA_B}],
            },
        ],
        "excluded_prs": [
            {
                "number": 250,
                "title": "chore(openspec): archive x",
                "url": "https://github.com/talmolab/mosquito-cfd/pull/250",
                "reason": "archive",
            }
        ],
        "figures": [
            {
                "file": "figures/gen.png",
                "sha256": _sha(folder / "figures" / "gen.png"),
                "caption": "Generated lift, normalized by F_ref.",
                "dpi": 200,
                "origin": "generated",
                "label_check": "automated",
                "script": "scripts/gen.py",
                "script_sha256": _sha(folder / "scripts" / "gen.py"),
                "inputs": [{"path": "data/lift.csv", "sha256": "c" * 64}],
            },
            {
                "file": "figures/reused.png",
                "sha256": _sha(folder / "figures" / "reused.png"),
                "caption": "Reused comparison figure.",
                "dpi": 150,
                "origin": "reused",
                "label_check": "visual",
                "source_repo": "mosquito-cfd",
                "source_path": "docs/figures/x.png",
                "source_commit": SHA_A,
            },
        ],
    }


REPOS = {
    "mosquito_cfd": {"commit": SHA_A, "dirty": False},
    "vault": {"commit": SHA_B, "dirty": True},
}


def _build(folder, spec=None, *, now=NOW, repos=None, main_commit=SHA_A):
    return wr.build_metadata(
        folder,
        _spec(folder) if spec is None else spec,
        now=now,
        repos=copy.deepcopy(REPOS) if repos is None else repos,
        main_commit=main_commit,
    )


def test_metadata_round_trip(folder):
    """A valid spec writes metadata.json with every required section."""
    meta = _build(folder)
    on_disk = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    assert on_disk == meta
    assert meta["schema_version"] == 1
    assert meta["report_date"] == "2026-12-07"
    assert meta["window"] == {
        "start": "2026-11-30",
        "end": "2026-12-07",
        "start_source": "fallback_7d",
    }
    assert meta["generated_at"] == "2026-12-07T18:30:00Z"
    assert meta["repos"] == REPOS
    assert set(meta["tool_versions"]) == {
        "python",
        "matplotlib",
        "freetype",
        "pillow",
        "python_pptx",
        "lxml",
        "libxml2",
        "zlib",
        "deck_font",
        "platform",
    }
    assert meta["figures"] == _spec(folder)["figures"]


def test_outputs_hashed(folder):
    """Scenario: Outputs hashed (report.md and report.pptx; each is required)."""
    meta = _build(folder)
    assert meta["outputs"] == {
        "report.md": {"sha256": _sha(folder / "report.md")},
        "report.pptx": {"sha256": _sha(folder / "report.pptx")},
    }
    (folder / "report.pptx").unlink()
    with pytest.raises(ValueError, match=re.escape("report.pptx")):
        _build(folder)
    (folder / "report.md").unlink()
    with pytest.raises(ValueError, match=re.escape("report.md")):
        _build(folder)


def test_tool_versions(folder, monkeypatch):
    """Scenario: Tool versions (ten keys; no STIX Two Text installed reads 'not installed')."""
    from matplotlib import font_manager

    monkeypatch.setattr(font_manager, "findSystemFonts", lambda *a, **k: [])
    versions = _build(folder)["tool_versions"]
    assert set(versions) == {
        "python",
        "matplotlib",
        "freetype",
        "pillow",
        "python_pptx",
        "lxml",
        "libxml2",
        "zlib",
        "deck_font",
        "platform",
    }
    assert versions["deck_font"] == "not installed"
    assert re.fullmatch(r"\d+(\.\d+)+", versions["libxml2"]), versions["libxml2"]


def test_metadata_relative_folder(folder, monkeypatch):
    """A relative ``.`` folder is resolved before its name and parent are used."""
    monkeypatch.chdir(folder)
    assert _build(Path("."))["report_date"] == "2026-12-07"


def test_deterministic_output(folder):
    """Scenario: Deterministic output (sorted keys, LF, trailing newline)."""
    _build(folder)
    first = (folder / "metadata.json").read_bytes()
    _build(folder)
    assert (folder / "metadata.json").read_bytes() == first
    assert first.endswith(b"}\n") and b"\r\n" not in first
    keys = list(json.loads(first))
    assert keys == sorted(keys)


def test_short_sha_rejected(folder):
    """Scenario: Short SHA rejected."""
    repos = copy.deepcopy(REPOS)
    repos["vault"]["commit"] = "9005f62"
    with pytest.raises(ValueError, match=re.escape("repos.vault.commit")):
        _build(folder, repos=repos)


@pytest.mark.parametrize("dirty", ["false", 0])
def test_non_bool_dirty_rejected(folder, dirty):
    """Scenario: Non-bool dirty rejected."""
    repos = copy.deepcopy(REPOS)
    repos["vault"]["dirty"] = dirty
    with pytest.raises(ValueError, match=re.escape("repos.vault.dirty")):
        _build(folder, repos=repos)


def test_caption_less_figure_rejected(folder):
    """Scenario: Caption-less figure rejected."""
    spec = _spec(folder)
    spec["figures"][0]["caption"] = "  "
    with pytest.raises(ValueError, match=re.escape("figures/gen.png")):
        _build(folder, spec)


def test_unhashed_input_rejected(folder):
    """Scenario: Unhashed input rejected."""
    spec = _spec(folder)
    spec["figures"][0]["inputs"] = [{"path": "data/raw.csv"}]
    with pytest.raises(ValueError, match=r"figures/gen\.png.*data/raw\.csv"):
        _build(folder, spec)


def test_off_main_reuse_rejected(folder):
    """Scenario: Off-main reuse rejected."""
    with pytest.raises(ValueError, match=re.escape("figures/reused.png")):
        _build(folder, main_commit=SHA_B)


def test_stale_source_commit_rejected(folder):
    """A reused figure's source_commit must be the mosquito-cfd commit."""
    spec = _spec(folder)
    spec["figures"][1]["source_commit"] = SHA_B
    with pytest.raises(ValueError, match=re.escape("figures/reused.png")):
        _build(folder, spec)


def test_provisional_caption_enforced(folder):
    """Scenario: Provisional caption enforced (and the provisional exemption)."""
    spec = _spec(folder)
    spec["figures"][1]["provisional_pr"] = 260
    spec["figures"][1]["source_commit"] = SHA_B
    with pytest.raises(ValueError, match=re.escape("figures/reused.png")):
        _build(folder, spec, main_commit=SHA_B)
    spec["figures"][1]["caption"] = "Provisional (unmerged PR #260): draft comparison."
    _build(folder, spec, main_commit=SHA_B)
    spec["figures"][1]["caption"] = "Provisional (unmerged PR #261): draft comparison."
    with pytest.raises(ValueError, match=re.escape("figures/reused.png")):
        _build(folder, spec, main_commit=SHA_B)


def test_naive_now_rejected(folder):
    """``now`` must be aware."""
    with pytest.raises(ValueError, match="now"):
        _build(folder, now=datetime(2026, 12, 7, 18, 30))


def _mutate(folder, path, value):
    spec = _spec(folder)
    target = spec
    for key in path[:-1]:
        target = target[key]
    if value is KeyError:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return spec


@pytest.mark.parametrize(
    ("path", "value", "named"),
    [
        (("references", 0, "kind"), "pr", "kind"),
        (("references", 0, "url"), KeyError, "url"),
        (("references", 0, "sources"), [], "sources"),
        (("references", 0, "sources"), [{"path": "x", "commit": SHA_A}], "repo"),
        (
            ("references", 0, "sources"),
            [{"repo": "x", "path": "x", "commit": SHA_A}],
            "repo",
        ),
        (
            ("references", 0, "sources"),
            [{"repo": "vault", "path": "x", "commit": "abc"}],
            "commit",
        ),
        (("references", 0, "item_title"), "", "item_title"),
        (("excluded_prs", 0, "reason"), "wontfix", "reason"),
        (("excluded_prs", 0, "number"), "250", "number"),
        (("figures", 0, "origin"), "drawn", "origin"),
        (("figures", 0, "label_check"), "visual", "label_check"),
        (("figures", 1, "label_check"), "automated", "label_check"),
        (("figures", 0, "file"), "/abs/gen.png", "file"),
        (("figures", 0, "file"), "../gen.png", "file"),
        (("figures", 0, "file"), "figures/missing.png", "figures/missing.png"),
        (("figures", 0, "sha256"), "0" * 64, "sha256"),
        (("figures", 0, "dpi"), 150, "dpi"),
        (("figures", 0, "script"), "scripts/missing.py", "scripts/missing.py"),
        (("figures", 0, "script"), "../gen.py", "script"),
        (("figures", 0, "script_sha256"), "0" * 64, "script_sha256"),
        (("figures", 0, "inputs"), [{"path": "d.csv", "commit": "abc"}], "d.csv"),
        (("figures", 1, "source_repo"), "vault", "source_repo"),
        (("figures", 1, "source_commit"), "abc", "source_commit"),
        (("figures", 0, "caption"), KeyError, "caption"),
    ],
)
def test_malformed_fields_rejected(folder, path, value, named):
    """Each malformed or missing field raises a ValueError naming it."""
    with pytest.raises(ValueError, match=re.escape(named)):
        _build(folder, _mutate(folder, path, value))


def test_run_reference_may_omit_url(folder):
    """A ``run`` (or ``vault_commit``) reference needs no URL."""
    assert "url" not in _build(folder)["references"][1]


@pytest.mark.parametrize(
    ("key", "rel", "source"),
    [
        ("file", "../gen.png", "figures/gen.png"),
        ("script", "../gen.py", "scripts/gen.py"),
    ],
)
def test_existing_file_outside_the_folder_rejected(folder, key, rel, source):
    """A path that escapes the folder is rejected even when the file exists there."""
    outside = (folder / rel).resolve()
    outside.write_bytes((folder / source).read_bytes())
    spec = _mutate(folder, ("figures", 0, key), rel)
    with pytest.raises(ValueError, match="outside"):
        _build(folder, spec)


def test_folder_name_must_match_report_date(folder):
    """``folder.name`` equals ``report_date``."""
    spec = _spec(folder)
    spec["report_date"] = "2026-12-14"
    with pytest.raises(ValueError, match="2026-12-14"):
        _build(folder, spec)


def test_non_png_figure_rejected(folder):
    """A figure file that is not a PNG (by magic bytes) fails the dpi check."""
    (folder / "figures" / "gen.png").write_bytes(b"not a png at all")
    with pytest.raises(ValueError, match=re.escape("not a PNG")):
        _build(folder)


def test_figure_without_phys_rejected(folder):
    """A PNG without a pHYs chunk has no print size, so its dpi cannot be checked."""
    _png(folder / "figures" / "gen.png", 600, None)
    with pytest.raises(ValueError, match=re.escape("has no pHYs chunk")):
        _build(folder)


def _tool_versions():
    import platform
    import zlib

    import lxml.etree
    import matplotlib
    import PIL
    import pptx
    from matplotlib import ft2font

    from mosquito_cfd.weekly_report_deck import deck_font_version

    return {
        "python": platform.python_version(),
        "matplotlib": matplotlib.__version__,
        "freetype": ft2font.__freetype_version__,
        "pillow": PIL.__version__,
        "python_pptx": pptx.__version__,
        "lxml": lxml.etree.__version__,
        "libxml2": ".".join(str(n) for n in lxml.etree.LIBXML_VERSION),
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "deck_font": deck_font_version(),
        "platform": platform.platform(),
    }


SCRIPT = """\
import csv
import sys
from pathlib import Path

import matplotlib
from matplotlib import font_manager
from matplotlib.figure import Figure

from mosquito_cfd import weekly_report
from mosquito_cfd.weekly_report import report_style, save_report_figure

# The Figure Lint stand-in, applied here because a monkeypatch does not reach a subprocess:
# the bundled DejaVu Serif is the text font, registered in case the font cache lacks it.
ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
known = {f.fname for f in font_manager.fontManager.ttflist}
for path in sorted(ttf.glob("DejaVuSerif*.ttf")):
    if str(path) not in known:
        font_manager.fontManager.addfont(str(path))
font_manager.fontManager._findfont_cached.cache_clear()
weekly_report.REPORT_TEXT_FONT = "DejaVu Serif"
weekly_report.REPORT_TEXT_FONT_FILE = "dejavuserif"

here = Path(__file__).resolve().parent
out = Path(sys.argv[1])
rows = list(csv.reader((here.parent / "data.csv").open()))
x = [float(r[0]) for r in rows]
y = [float(r[1]) for r in rows]
with report_style():
    fig = Figure(figsize=(3.0, 2.0))
    ax = fig.add_subplot()
    ax.plot(x, y)
    ax.set_xlabel("Time (wingbeats)")
    ax.set_ylabel("Speed (m/s)")
    ax.set_title("Speed")
save_report_figure(fig, out, "Speed over one beat.")
"""


def _run_script(script: Path, out: Path, tmp_path: Path, tag: str):
    env = {
        **__import__("os").environ,
        "MPLCONFIGDIR": str(tmp_path / f"mplconfig-{tag}"),
        "MPLBACKEND": "Agg",
    }
    proc = subprocess.run(
        [sys.executable, str(script), str(out)], capture_output=True, text=True, env=env
    )
    assert proc.returncode == 0, proc.stderr
    assert "Traceback" not in proc.stderr


def test_generated_figure_is_reproducible_from_the_folder(folder, tmp_path):
    """Scenario: Generated figure is reproducible from the folder."""
    (folder / "data.csv").write_text("0,0\n0.5,1\n1,0\n", encoding="utf-8")
    script = folder / "scripts" / "speed.py"
    script.write_text(SCRIPT, encoding="utf-8", newline="\n")
    _run_script(script, folder / "figures" / "speed.png", tmp_path, "one")

    spec = _spec(folder)
    spec["figures"] = [
        {
            "file": "figures/speed.png",
            "sha256": _sha(folder / "figures" / "speed.png"),
            "caption": "Speed over one beat.",
            "dpi": 200,
            "origin": "generated",
            "label_check": "automated",
            "script": "scripts/speed.py",
            "script_sha256": _sha(script),
            "inputs": [{"path": "data.csv", "sha256": _sha(folder / "data.csv")}],
        }
    ]
    meta = _build(folder, spec)

    second = tmp_path / "second.png"
    _run_script(script, second, tmp_path, "two")
    assert _sha(second) == meta["figures"][0]["sha256"]
    assert meta["tool_versions"] == _tool_versions()


# ---------------------------------------------------------------------------
# Lazy imports
# ---------------------------------------------------------------------------


def test_import_is_lazy():
    """Importing the module loads no matplotlib and no time zone (task 4.4)."""
    code = (
        "import sys, zoneinfo\n"
        "def boom(*a, **k):\n"
        "    raise RuntimeError('ZoneInfo built at import')\n"
        "zoneinfo.ZoneInfo = boom\n"
        "import mosquito_cfd.weekly_report\n"
        "bad = [m for m in ('matplotlib', 'matplotlib.pyplot') if m in sys.modules]\n"
        "print(','.join(bad))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == ""
