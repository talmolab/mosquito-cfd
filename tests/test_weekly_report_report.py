"""Report Lint and Report Provenance Metadata tests (add-weekly-report-command).

The clean-report fixture lives in ``tests/fixtures/weekly_report/good/``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from _git_fakes import commit_all, git, make_repo, write_file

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
    key="A key line.",
    panel=None,
    scope=None,
    equation=None,
    terms=None,
    why="A reason.",
    result="A result.",
    conclusion="A conclusion.",
    plain=None,
    defined=None,
):
    lines = [f"### {title}"]
    if key is not None:
        lines.append(f"**Key:** {key}")
    for label, value in (
        ("Panel", panel),
        ("Scope", scope),
        ("Equation", equation),
        ("Terms", terms),
    ):
        if value is not None:
            lines.append(f"**{label}:** {value}")
    lines += [f"**Why:** {why}", f"**Result:** {result}"]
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


def _spec_for(report_md, **overrides):
    """``EMPTY_SPEC`` plus a ``no_figure`` entry for each item with no image line.

    Most lint tests use figureless items; the entry keeps the figure rule out of their
    problem lists. A test that passes ``no_figure`` itself gets exactly that.
    """
    no_figure = [
        {"item_title": item.title, "reason": "test item without a figure"}
        for item in wr.parse_report(report_md).items
        if not item.images
    ]
    return {**EMPTY_SPEC, "no_figure": no_figure, **overrides}


def _lint(report_md, **overrides):
    return wr.lint_report(report_md, _spec_for(report_md, **overrides))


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
    assert _has(_lint(_report(six)), "items")
    one = [_item("Item")]
    four = ("a.", "b.", "c.", "d.")
    assert _has(_lint(_report(one, bullets=four)), "Next")


def test_item_limits_at_the_boundary():
    """Scenario: Item limits at the boundary (exactly 5 items and 3 bullets)."""
    five = [_item(f"Item {letter}") for letter in "ABCDE"]
    assert _lint(_report(five, bullets=("a.", "b.", "c."))) == []


def test_image_line_inside_an_item_accepted():
    """Scenario: Image line inside an item accepted."""
    item = _item("Fig").replace(
        "**Conclusion:**", "![](figures/a.png)\n**Conclusion:**"
    )
    assert _lint(_report([item]), figures=[{"file": "figures/a.png"}]) == []


def test_wrapped_label_line_rejected():
    """Scenario: Wrapped label line rejected."""
    item = _item("Wrapped", result="A result that\ncontinues here.")
    assert _has(_lint(_report([item])), "Wrapped")


def test_missing_label():
    """Scenario: Missing label."""
    item = "### No conclusion\n**Why:** x.\n**Result:** y."
    assert _has(_lint(_report([item])), "No conclusion", "Conclusion")


@pytest.mark.parametrize("label", ["Key", "Why", "Result", "Conclusion"])
def test_each_required_label_missing(label):
    """Each required label, removed on its own, is named as missing."""
    lines = _item("Item").split("\n")
    kept = [line for line in lines if not line.startswith(f"**{label}:**")]
    assert len(kept) == len(lines) - 1
    problems = _lint(_report(["\n".join(kept)]))
    assert _has(problems, "Item", f"missing '**{label}:**'"), problems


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
    assert _has(_lint(_report([item])), word)


def test_missing_next_section():
    """A report without ``## Next`` is a grammar problem."""
    md = "## Weekly report\n\n" + _item("Only") + "\n"
    assert _has(_lint(md), "## Next")


def test_title_must_come_first_and_once():
    """Exactly one ``## `` title line, first."""
    md = _report([_item("A")], title="Intro text\n\n## Weekly report")
    assert _has(_lint(md), "title")
    md = _report([_item("A")], title="## Weekly report\n\n## Second title")
    assert _has(_lint(md), "title")


def test_no_items():
    """At least one item."""
    assert _has(_lint(_report([])), "item")


def test_also_line_rules():
    """One optional ``**Also:**`` line after the last item; no item may follow it."""
    ok = _report([_item("A")], also="Something small.")
    assert _lint(ok) == []
    bad = ok.replace(
        "## Next",
        "### After also\n**Why:** a.\n**Result:** b.\n**Conclusion:** c.\n\n## Next",
    )
    assert _has(_lint(bad), "Also")


def test_bare_url_rejected():
    """A bare URL is neither a link target nor inside <...>."""
    item = _item(
        "Bare", why="See https://github.com/talmolab/mosquito-cfd/pull/7 for detail."
    )
    assert _has(_lint(_report([item])), "bare URL")


def test_reference_url_must_be_linked_in_its_item():
    """A reference URL that appears only in another item is a problem."""
    url = "https://github.com/talmolab/mosquito-cfd/pull/7"
    items = [_item("First", why=f"See [#7]({url})."), _item("Second")]
    ref = {"kind": "merged_pr", "item_title": "Second", "url": url}
    assert _has(_lint(_report(items), references=[ref]), "Second", url)
    ref_ok = {**ref, "item_title": "First"}
    assert _lint(_report(items), references=[ref_ok]) == []


def test_reference_without_url_is_not_checked_for_a_link():
    """Vault commits and runs may have no URL."""
    ref = {"kind": "run", "item_title": "A", "ref": "run-1"}
    assert _lint(_report([_item("A")]), references=[ref]) == []


def test_reference_to_unknown_item():
    """A reference whose item_title is not a report item is a problem."""
    ref = {
        "kind": "merged_pr",
        "item_title": "Missing",
        "url": "https://x.invalid/pull/1",
    }
    assert _has(
        _lint(_report([_item("A")]), references=[ref]),
        "Missing",
    )


def test_unreferenced_figure_and_unknown_image():
    """Every image is a known figure, and every figure is shown."""
    figures = [{"file": "figures/a.png"}]
    assert _has(_lint(_report([_item("A")]), figures=figures), "figures/a.png")
    item = _item("A").replace("**Conclusion:**", "![](figures/b.png)\n**Conclusion:**")
    assert _has(_lint(_report([item])), "figures/b.png")


def test_image_reference_forms_resolve_like_report_image_refs():
    """``<…>`` and ``%20`` image paths match the figure file."""
    figures = [{"file": "figures/a b.png"}]
    for ref in ("<figures/a b.png>", "figures/a%20b.png"):
        item = _item("A").replace("**Conclusion:**", f"![]({ref})\n**Conclusion:**")
        assert _lint(_report([item]), figures=figures) == [], ref


def test_jargon_without_explanation():
    """Scenario: Jargon without explanation."""
    item = _item("Grid", result="GCI is 3.7 % for CF_normal.")
    assert _has(_lint(_report([item])), "Grid", "plain")
    explained = _item(
        "Grid",
        result="GCI is 3.7 %.",
        plain="That is the grid error bar.",
        defined="GCI compares the medium and fine grids, divided by the fine value.",
    )
    assert _lint(_report([explained])) == []


def test_glossary_word_boundaries():
    """Scenario: Glossary word boundaries."""
    item = _item("Words", result="Retrained; Result unchanged.")
    assert _lint(_report([item])) == []


def test_reynolds_subscript_is_a_glossary_term():
    """Scenario: Reynolds subscript is a glossary term."""
    item = _item("Re", result="Re_P = 120.")
    assert _has(_lint(_report([item])), "plain")


@pytest.mark.parametrize(
    "result", ["R² = 0.91.", "R² = 0.91 over 3 seeds.", "RMSE 0.1."]
)
def test_seed_counts(result):
    """Scenario: Seed counts."""
    item = _item("Fit", result=result, plain="Explained.")
    assert _has(_lint(_report([item])), "seed")


@pytest.mark.parametrize(
    "result",
    ["R² 0.88–0.93 over 5 seeds.", "5-seed R² range 0.88–0.93.", "R² = 0.91 (1 seed)."],
)
def test_seed_counts_accepted(result):
    """Scenario: Seed counts accepted."""
    item = _item("Fit", result=result, plain="Explained.")
    assert not _has(_lint(_report([item])), "seed")


def test_seed_rule_applies_to_conclusion_and_plain_terms():
    """The seeds rule covers the Conclusion and In plain terms lines too."""
    item = _item("Fit", conclusion="Skill holds at R2 0.9.", plain="Fine.")
    assert _has(_lint(_report([item])), "seed")


# ---------------------------------------------------------------------------
# Report Lint: deck revision (caps, Defined, images, raw HTML)
# ---------------------------------------------------------------------------


def _length(problems):
    return [p for p in problems if p.startswith("length:")]


def test_word_caps():
    """Scenario: Word caps (31-word Result, 71 in total, 13-word title, 16-word bullet)."""
    long_result = _item("Caps", result=_words(31))
    problems = _lint(_report([long_result]))
    assert _has(problems, "length", "Caps", "Result", "31")

    total = _item("Total", why=_words(20), result=_words(26), conclusion=_words(25))
    assert _has(_lint(_report([total])), "length", "Total", "71")

    title = " ".join(f"t{i}" for i in range(13))
    assert _has(_lint(_report([_item(title)])), "length", "13")

    bullet = _words(16)
    problems = _lint(_report([_item("A")], bullets=(bullet,)))
    assert _has(problems, "length", "Next", "16")


def test_word_caps_at_the_boundary():
    """Scenario: Word caps at the boundary (30, 70, 12 and 15 words pass)."""
    title = " ".join(f"t{i}" for i in range(12))
    item = _item(title, why=_words(10), result=_words(30), conclusion=_words(30))
    md = _report([item], bullets=(_words(15),))
    assert _length(_lint(md)) == []


def test_link_urls_are_not_words():
    """Scenario: Link URLs are not words (a link counts as its text)."""
    result = _words(29) + " [#231](https://github.com/x/y/pull/231)"
    item = _item("Link", result=result)
    assert _length(_lint(_report([item]))) == []


def test_also_parts():
    """Scenario: Also parts (5 parts, a 21-word part, an empty line; 4 x 20 words pass)."""
    five = "; ".join(f"part {i}" for i in range(5))
    assert _has(_lint(_report([_item("A")], also=five)), "Also")
    long_part = _words(21) + "; short"
    assert _has(_lint(_report([_item("A")], also=long_part)), "21")
    empty = _report([_item("A")], also="")
    assert _has(_lint(empty), "Also")
    four = "; ".join([_words(20)] * 4)
    assert _length(_lint(_report([_item("A")], also=four))) == []
    in_link = "[a; b; c; d; e](https://x.org/1); two"
    assert _length(_lint(_report([_item("A")], also=in_link))) == []
    in_autolink = "see <https://x.org/a;%20b>; two; three; four"
    assert _length(_lint(_report([_item("A")], also=in_autolink))) == []


def _defined_problems(**kwargs):
    item = _item("Metric", plain="Plain.", **kwargs)
    return [p for p in _lint(_report([item])) if "Defined" in p and "Metric" in p]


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
    assert _has(_lint(_report([item])), "Defined", "Metric")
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
    assert _lint(_report([with_plain])) == []
    no_plain = _item("D", result="12% lower.", defined="D.")
    assert _lint(_report([no_plain])) == []
    swapped = (
        "### D\n**Why:** a.\n**Result:** 12% lower.\n**Conclusion:** c.\n"
        "**Defined:** d.\n**In plain terms:** p."
    )
    assert _has(_lint(_report([swapped])), "order")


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
    problems = _lint(_report([item]))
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
    assert _lint(_report([item])) == []


def test_image_path_in_angle_brackets_is_not_raw_html():
    """An image line's ``<…>`` path is not raw HTML."""
    item = _item("A").replace(
        "**Conclusion:**", "![](<figures/a b.png>)\n**Conclusion:**"
    )
    figures = [{"file": "figures/a b.png"}]
    assert _lint(_report([item]), figures=figures) == []


def test_image_line_inside_a_fence():
    """Scenario: Image line inside a fence."""
    fenced = _item("Fenced").replace(
        "**Conclusion:**", "```\n![](figures/a.png)\n```\n**Conclusion:**"
    )
    md = _report([fenced])
    assert "figures/a.png" not in wr.report_image_refs(md)
    assert _has(_lint(md), "grammar", "Fenced")


def test_figure_referenced_twice():
    """Scenario: Figure referenced twice (paths compared after resolving)."""
    item = _item("Twice").replace(
        "**Conclusion:**",
        "![](figures/a%20b.png)\n![](<figures/a b.png>)\n**Conclusion:**",
    )
    figures = [{"file": "figures/a b.png"}]
    assert _has(
        _lint(_report([item]), figures=figures), "figures/a b.png", "more than once"
    )
    dotted = _item("Dot").replace(
        "**Conclusion:**", "![](figures/a.png)\n![](./figures/a.png)\n**Conclusion:**"
    )
    figures = [{"file": "figures/a.png"}]
    assert _has(_lint(_report([dotted]), figures=figures), "more than once")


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
    assert _has(_lint(md), "grammar")
    md = _report([_item("A")], also="y").replace(
        "## Next", "![](figures/a.png)\n\n## Next"
    )
    assert _has(_lint(md), "grammar")


def test_glossary_runs_on_trigger_text():
    """The glossary rule reads the rendered Result with URLs removed, and sees hyphenated terms."""
    url_only = _item("Url", result="See [the PR](https://x.org/RMSE/Re/1).")
    assert not _has(_lint(_report([url_only])), "plain")
    hyphen = _item("Hyphen", result="An RMSE-based gap.", defined="D.")
    assert _has(_lint(_report([hyphen])), "Hyphen", "plain")


def test_title_link_group_is_not_counted():
    """A title's trailing link group is not part of the claim's 12-word cap."""
    link = "([#242](https://github.com/x/y/pull/242))"
    twelve = " ".join(f"t{i}" for i in range(12)) + " " + link
    assert _length(_lint(_report([_item(twelve)]))) == []
    thirteen = " ".join(f"t{i}" for i in range(13)) + " " + link
    problems = _lint(_report([_item(thirteen)]))
    assert _has(problems, "length", "title", "13")


# ---------------------------------------------------------------------------
# Report Lint: house-style revision (slide labels, math, numbers)
# ---------------------------------------------------------------------------

URL_231 = "https://github.com/x/y/pull/231"
URL_242 = "https://github.com/x/y/pull/242"


def _lint_item(**kwargs):
    return _lint(_report([_item("Item", **kwargs)]))


def _term_entries(count, words):
    """``count`` term entries (``tK: …``), each ``words`` words long."""
    return "; ".join(f"t{k}: " + _words(words - 1) for k in range(1, count + 1))


def test_word_caps_for_slide_labels():
    """Scenario: Word caps (Key 11, Panel part 21 or 5, Terms entry 15, Scope 16)."""
    assert _has(_lint_item(key=_words(11)), "length", "Key", "11")
    assert _has(_lint_item(panel=_words(21)), "length", "Panel part 1", "21")
    short = _lint_item(panel=_words(6) + "; " + _words(5))
    assert _has(short, "length", "Panel part 2", "5", "at least 6"), short
    terms = _lint_item(terms=_term_entries(1, 15))
    assert _has(terms, "length", "Terms entry 1", "15"), terms
    assert _has(_lint_item(scope=_words(16)), "length", "Scope", "16")
    assert _has(_lint_item(conclusion=_words(31)), "length", "Conclusion", "31")


def test_word_caps_for_slide_labels_at_the_boundary():
    """Scenario: Word caps at the boundary.

    A claim of 12 words before a group of three links, Key 10, Panel parts of 20 and 6, eight
    Terms entries of 14, Scope 15, a Result of 30 and the three spoken labels at 70.
    """
    links = f"[#1]({URL_231}), [#2]({URL_242}), [#3](https://github.com/x/y/pull/3)"
    title = " ".join(f"t{i}" for i in range(12)) + f" ({links})"
    item = _item(
        title,
        key=_words(10),
        panel=_words(20) + "; " + _words(6),
        scope=_words(15),
        terms=_term_entries(8, 14),
        why=_words(20),
        result=_words(30),
        conclusion=_words(20),
    )
    problems = _lint(_report([item], bullets=(_words(15),)))
    assert _length(problems) == [], problems
    assert not _has(problems, "entries"), problems


def test_terms_entry_count():
    """Scenario: Terms entry forms (9 entries return a count problem, 8 pass)."""
    nine = _lint_item(terms=_term_entries(9, 3))
    assert _has(nine, "terms:", "Item", "9 entries"), nine
    eight = _lint_item(terms=_term_entries(8, 3))
    assert not _has(eight, "terms:"), eight


def test_title_link_group():
    """Scenario: Title link group (a group of two links; a link without parentheses)."""
    claim, links = wr.split_title(f"Claim words ([#231]({URL_231}), [#242]({URL_242}))")
    assert claim == "Claim words"
    assert links == [("#231", URL_231), ("#242", URL_242)]
    claim, links = wr.split_title(f"Claim words [#231]({URL_231})")
    assert claim == f"Claim words [#231]({URL_231})" and links == []
    ref = {"kind": "merged_pr", "item_title": f"Claim words [#231]({URL_231})"}
    md = _report([_item(f"Claim words [#231]({URL_231})")])
    problems = _lint(md, references=[{**ref, "url": URL_231}])
    assert len(problems) == 1 and "link in its claim" in problems[0], problems


@pytest.mark.parametrize(
    ("kwargs", "words"),
    [
        ({"key": None}, ("Item", "Key")),
        ({"panel": "x", "scope": "y"}, None),  # order is fine
        ({"scope": "y", "equation": "$x$", "terms": "$x$ a value"}, None),
        ({"equation": "$x$"}, ("grammar", "Item", "Equation", "Terms")),
        # No math, so only the Equation-needs-Terms rule catches it.
        ({"equation": "x"}, ("grammar", "Item", "Equation", "Terms")),
        ({"key": "Shows $k$"}, ("grammar", "Item", "Terms")),
        ({"panel": "a; b; c"}, ("Item", "3 parts")),
        ({"key": "Shows 118.6"}, ("Item", "Scope")),
    ],
)
def test_slide_labels_in_order(kwargs, words):
    """Scenario: Slide labels in order (missing Key, pairs, Panel parts, Scope required)."""
    problems = _lint_item(**kwargs)
    if words is None:
        assert not _has(problems, "grammar"), problems
    else:
        assert _has(problems, *words), problems


def test_terms_before_equation_is_out_of_order():
    """Scenario: Slide labels in order (``**Terms:**`` before ``**Equation:**``)."""
    swapped = (
        "### Item\n**Key:** k.\n**Terms:** $x$ a value\n**Equation:** $x$\n"
        "**Why:** a.\n**Result:** b.\n**Conclusion:** c."
    )
    problems = _lint(_report([swapped]))
    assert _has(problems, "grammar", "Item", "order"), problems


def test_retired_symbols_label():
    """Scenario: Slide labels in order (a ``**Symbols:**`` line)."""
    item = _item("Item").replace("**Why:**", "**Symbols:** $x$ a value\n**Why:**")
    problems = _lint(_report([item]))
    assert _has(problems, "grammar", "Item", "Symbols", "Terms"), problems


def test_slide_labels_order_and_one_image():
    """Scenario: Slide labels in order (Scope before Panel; two image lines)."""
    item = "### Order\n**Key:** k.\n**Scope:** s.\n**Panel:** p.\n" + (
        "**Why:** a.\n**Result:** b.\n**Conclusion:** c."
    )
    assert _has(_lint(_report([item])), "Order", "order")
    two = _item("Two").replace(
        "**Why:**", "![](figures/a.png)\n![](figures/b.png)\n**Why:**"
    )
    spec = {
        **EMPTY_SPEC,
        "figures": [{"file": "figures/a.png"}, {"file": "figures/b.png"}],
    }
    assert _has(wr.lint_report(_report([two]), spec), "Two", "image lines")


def test_panel_split_outside_math_and_links():
    """Scenario: Slide labels in order (a '; ' inside math or a link does not split a part)."""
    inside = _lint_item(panel=r"$a; b$ x; y", scope="s")
    assert not _has(inside, "parts"), inside
    link = _lint_item(panel=f"[a; b; c]({URL_231}) x; y")
    assert not _has(link, "parts"), link


@pytest.mark.parametrize(
    ("kwargs", "title"),
    [
        ({"key": "Mosquito Re_P = 118.6"}, "Item"),
        ({}, "Re_P lies beyond the corpus"),
        ({}, "Uses $k$"),
        ({"why": "$k = 0.988$"}, "Item"),
        ({"result": "$k = 0.988$"}, "Item"),
        ({"conclusion": "$k = 0.988$"}, "Item"),
        ({"plain": "$k = 0.988$"}, "Item"),
        ({"defined": "$k = 0.988$"}, "Item"),
        ({"key": "One $ dollar"}, "Item"),
        ({"equation": "$k$ and $c$", "terms": "$k$ one; $c$ two"}, "Item"),
        ({"panel": f"$k = 0.988$ [#231]({URL_231})", "scope": "s"}, "Item"),
        ({"key": "*A. coluzzii's* $k$"}, "Item"),
    ],
)
def test_math_placement(kwargs, title):
    """Scenario: Math placement (every location it names)."""
    item = _item(title, **kwargs)
    problems = _lint(_report([item]))
    assert _has(problems, "math", title), problems


@pytest.mark.parametrize(
    ("where", "text"),
    [
        ("also", "Re_P moved."),
        ("also", "$k$ moved."),
        ("next", "Check Re_P."),
        ("next", "Fit $k$."),
    ],
)
def test_math_placement_in_also_and_next(where, text):
    """Scenario: Math placement (Also parts and Next bullets)."""
    if where == "also":
        md = _report([_item("Item")], also=text)
    else:
        md = _report([_item("Item")], bullets=(text,))
    assert _has(_lint(md), "math"), text


@pytest.mark.parametrize(
    "kwargs",
    [
        {"key": r"Mosquito $\mathrm{Re}_P$ ok"},
        {"key": "See it", "panel": "[the PR](https://x.org/a_b/c^d)"},
        {"panel": "Uses `ns.fixed_dt` here"},
        {"panel": r"Costs \$5 here"},
        {"panel": "$x<y z$ here", "scope": "s"},
        {"key": r"*A. coluzzii* $\mathrm{Re}_P$"},
    ],
)
def test_math_placement_accepted(kwargs):
    """Scenario: Math placement (the accepted forms)."""
    problems = _lint_item(**kwargs)
    assert not [p for p in problems if p.startswith("math:")], problems
    assert not _has(problems, "HTML"), problems


@pytest.mark.parametrize(
    ("kwargs", "words"),
    [
        ({"panel": r"$\frac{a}{$", "scope": "s"}, ("Item", r"\frac{a}{", "typeset")),
        ({"equation": "$x₀$", "terms": "$x$ a value"}, ("Item", "U+2080")),
        ({"key": r"$\alpha_0 = 45°$"}, ("Item", "U+00B0", r"^\circ")),
    ],
)
def test_math_that_does_not_typeset(kwargs, words):
    """Scenario: Math that does not typeset."""
    assert _has(_lint_item(**kwargs), *words)


def test_slide_numbers_known_answers():
    """Scenario: Slide numbers traced to the notes (every row of the known-answer table)."""
    table = [
        (["$C_{F,z} = -0.5$", "−0.5"], ["-0.5"]),
        (["+0.5"], ["0.5"]),
        (
            [
                r"$5\times10^{-4}$",
                r"$5 \times 10^{-4}$",
                r"$5\cdot10^{-4}$",
                "5×10^-4",
                "5e-4",
                "5E-04",
            ],
            ["5e-4"],
        ),
        ([r"$10^{-3}$", "10^-3", r"$\nu = 10^{-3}$"], ["1e-3"]),
        (
            [r"$\mathbf{0.91}$", "$k = {0.91}$", r"$\mathrm{Re}_P \approx0.91$"],
            ["0.91"],
        ),
        ([r"$\frac{1}{2}$"], ["1", "2"]),
        (["$r_2$", "$r_{2}$", "$x^2$", "$x^{-2}$", "$x_{1,2}$"], []),
        (["42.6–90.5"], ["42.6", "90.5"]),
        (["3-4 seeds"], ["3", "4"]),
        ([f"[#231]({URL_231})", f"<{URL_231}>"], []),
        (["118.60"], ["118.60"]),
        (["1,101", "1\u2009101", "1\u202f101", r"$1{,}101$", "1101"], ["1101"]),
        (["12,345,678"], ["12345678"]),
        (["1,2", "1, 101", "1,1010"], None),
        ([".7", "$C_L = .7$", "0.7"], ["0.7"]),
        (["−.5", "-.5"], ["-0.5"]),
        (["v1.2.3"], []),
        (
            [
                "$C_L = -1.2$",
                "$C_L = - 1.2$",
                "$C_L = {-}1.2$",
                "$C_L = { - }1.2$",
                r"$C_L = -\,1.2$",
                r"$C_L = -\; 1.2$",
                r"$C_L \approx - 1.2$",
                r"$C_L \approx -\,1.2$",
                r"$(-\,1.2)$",
                "$- 1.2$",
                r"$C_L = -\quad 1.2$",
                r"$C_L = -\thinspace1.2$",
                "$C_L = -{}1.2$",
                r"$C_L \sim - 1.2$",
                r"$C_L \le\, - 1.2$",
                r"$C_L = \quad - 1.2$",
                r"$C_L = \qquad -\,1.2$",
                r"$C_L \approx \thinspace - 1.2$",
                "$C_L = -~1.2$",
                r"$C_L = -\enspace 1.2$",
                r"$C_L = -\> 1.2$",
                r"$C_L = -\/1.2$",
                r"$C_L \geqslant - 1.2$",
                r"$C_L \leqslant -\,1.2$",
                "*\u22121.2*",
                "\u2212*1.2*",
                "*\u2212*1.2",
                "\u2212`1.2`",
            ],
            ["-1.2"],
        ),
        ([r"$x \lt - 3$", r"$x \gt -\,3$"], ["-3"]),
        (
            [
                "$a - 1.2$",
                "$x) - 1.2$",
                "$2 - 1.2$",
                "$[x] - 1.2$",
                r"$\{x\} - 1.2$",
                "$|x| - 1.2$",
                r"$a\,-\,1.2$",
                r"$a \; - 1.2$",
                r"$\alpha\, - 1.2$",
                "$k' - 1.2$",
                r"$5\% - 1$",
                r"\$- 1.2$",
                r"$a \quad - 1.2$",
                r"$a~-~1.2$",
                "$n! - 1.2$",
                "$x. - 1.2$",
                r"$a\ - 1.2$",
            ],
            None,
        ),
    ]
    split = {
        "1,2": ["1", "2"],
        "1, 101": ["1", "101"],
        "1,1010": ["1", "1010"],
        # A minus after an operand is subtraction: the number keeps no sign.
        "$a - 1.2$": ["1.2"],
        "$x) - 1.2$": ["1.2"],
        "$2 - 1.2$": ["2", "1.2"],
        "$[x] - 1.2$": ["1.2"],
        r"$\{x\} - 1.2$": ["1.2"],
        "$|x| - 1.2$": ["1.2"],
        # Spacing commands before the minus do not make it a sign; a prime or \% ends an
        # operand.
        r"$a\,-\,1.2$": ["1.2"],
        r"$a \; - 1.2$": ["1.2"],
        r"$\alpha\, - 1.2$": ["1.2"],
        "$k' - 1.2$": ["1.2"],
        r"$5\% - 1$": ["5", "1"],
        # An escaped dollar opens no math span, so the gap is not closed (the lint refuses it).
        r"\$- 1.2$": ["1.2"],
        # Spacing commands after an operand are set aside, so the minus stays a subtraction;
        # a factorial or a trailing '.' ends an operand.
        r"$a \quad - 1.2$": ["1.2"],
        r"$a~-~1.2$": ["1.2"],
        "$n! - 1.2$": ["1.2"],
        "$x. - 1.2$": ["1.2"],
        r"$a\ - 1.2$": ["1.2"],
    }
    for texts, expected in table:
        for text in texts:
            want = split[text] if expected is None else expected
            assert wr.slide_numbers(text) == want, text


@pytest.mark.parametrize(
    "line",
    [
        "Lift falls to \u20131.2 here.",
        "Lift falls to \u20121.2 here.",
        "Lift falls to \ufe631.2 here.",
        "Lift falls to \uff0d1.2 here.",
        "Lift falls to $-$1.2 here.",
        "Lift falls to $+$1.2 here.",
        "Lift falls to \u2013.5 here.",
        "Lift falls to \u20101.2 here.",
        "Lift falls to \u20111.2 here.",
        "Lift falls to \u20141.2 here.",
        "Lift falls to \u27961.2 here.",
        "Lift falls to \ufe581.2 here.",
        "Lift falls to \u02d71.2 here.",
        "Lift falls to \u2013 1.2 here.",
        "Lift falls to \u2011 1.2 here.",
        "Lift falls to $C_L = -$1.2 here.",
        "Lift falls to $C_L = +$ 1.2 here.",
        "Lift falls to - 1.2 here.",
        "Lift falls to \u2212 1.2 here.",
        "Lift falls to -\u00a01.2 here.",
        "Lift falls to \u2212\u20091.2 here.",
        "Lift falls to \u2212\u202f1.2 here.",
        "Lift falls to \u2212  .5 here.",
        "Lift falls to $C_L =$ \u2212 1.2 here.",
        r"Lift falls to $C_L = -\,$1.2 here.",
        "Lift falls to $C_L = - {}$1.2 here.",
        "Lift falls to $C_L = -$\u00a01.2 here.",
        "Lift falls to $C_L = -$  1.2 here.",
        "Lift falls to \u2212\t1.2 here.",
        "Lift falls to -\u20071.2 here.",
        "Lift falls to \u2212\u30001.2 here.",
        "Lift falls to \u2212\u20021.2 here.",
        "Lift falls to \u2212\u205f1.2 here.",
        "Lift falls to \u2212 *1.2* here.",
        "Lift falls to *\u2212* 1.2 here.",
        "Lift falls to \u2212 `1.2` here.",
        "Lift falls to -$1.2$ here.",
        "Lift falls to \u2212 $1.2$ here.",
        r"Lift falls to -$\,1.2$ here.",
        "Lift falls to $C_L = -$\u20091.2 here.",
        "Lift falls to $C_L = -$\u202f1.2 here.",
        "Lift falls to $C_L = -$\t1.2 here.",
        "Lift falls to $C_L = -$*1.2* here.",
        "Lift falls to $C_L = -$`1.2` here.",
        r"Lift falls to $C_L = -\quad$1.2 here.",
        r"Lift falls to $C_L = -\thinspace$ 1.2 here.",
        "Lift falls to $C_L = -~$1.2 here.",
        "Lift falls to $C_L = -(1.2)$ here.",
        "Lift falls to $C_L = -{1.2}$ here.",
        r"Lift falls to $C_L = -\mathrm{1.2}$ here.",
        r"Lift falls to $C_L = -\left(1.2\right)$ here.",
        r"Lift falls to $C_L \approx -\,(1.2)$ here.",
        r"Lift falls to $C_L = \quad -(1.2)$ here.",
        r"Lift falls to $-\frac{1}{2}$ here.",
        "Lift falls to $C_L = {-}{1.2}$ here.",
        "Lift falls to $C_L = {-}(1.2)$ here.",
        r"Lift falls to $C_L = {-}\mathrm{1.2}$ here.",
        "Lift falls to $C_L = -$$1.2$ here.",
        "Lift falls to $C_L = -$ $1.2$ here.",
        "Lift falls to \u2212$(1.2)$ here.",
        "Lift falls to \u2212$\\frac{1}{2}$ here.",
        "Lift falls to -${1.2}$ here.",
        "Lift falls to -$~1.2$ here.",
        "Lift falls to \u2212\u200b1.2 here.",
        "Lift falls to `x`- 1.2 here.",
        r"Lift falls to -$\quad 1.2$ here.",
        r"Lift falls to $x$ - $\,1.2$ here.",
        r"Lift falls to -$\mathrm{1.2}$ here.",
        "Lift falls to \u2212\u034f1.2 here.",
        "Lift falls to \u2212\ufe0f1.2 here.",
        "Lift falls to \u2212\u31641.2 here.",
        "Lift falls to \u2212\u03011.2 here.",
        "Lift falls to -(1.2) here.",
        "Lift falls to -[1.2](https://x.org/a) here.",
        "Lift falls to -*1.2 here.",
        r"Lift falls to $C_L = -\left|1.2\right|$ here.",
        r"Lift falls to $C_L = -\{1.2\}$ here.",
        "Lift falls to \u2013$1.2$ here.",
        "Lift falls to \u2013 $1.2$ here.",
        "Lift falls to \u2011$1.2$ here.",
        "Lift falls to \u2014$1.2$ here.",
        "Lift falls to \u2013(1.2) here.",
        "Lift falls to \u2013$\\,1.2$ here.",
        "Lift falls to $C_L = -[1.2]$ here.",
    ],
)
def test_ambiguous_sign_before_a_digit(line):
    """A dash other than '-' or U+2212, or a lone sign in math, before a digit is a problem."""
    problems = _lint_item(
        key=line, scope="One scope line.", result="1.2 and .5 and -1.2."
    )
    assert _has(problems, "numbers:", "'Item' Key", "sign"), problems


@pytest.mark.parametrize(
    "line",
    [
        "Range 42.6\u201390.5 here.",
        "Lift falls to \u22121.2 here.",
        "Wait \u2013 then.",
        "Range 42.6 \u2013 90.5 here.",
        "Range 42.6\u00a0\u2013 90.5 here.",
        "The drift \u2014 then 12 seeds.",
        "The drift \u2014 12 seeds later.",
        "Range 42.6\u2009\u2013 90.5 here.",
        "Range 42.6\u202f\u2013 90.5 here.",
        "Range 42.6 - 90.5 here.",
        "Range 42.6 \u2212 90.5 here.",
        "Range 42.6\u00a0- 90.5 here.",
        "Wait - then.",
        "Lift falls to -1.2 here.",
        "Lift falls by $a - 1.2$ here.",
        "Lift falls to $C_L = - 1.2$ here.",
        "Range 42.6- 90.5 here.",
        "Range 42.6\u2009- 90.5 here.",
        "Range 42.6\t- 90.5 here.",
        "Range 42.6\u2007\u2212 90.5 here.",
        "Range *42.6* - 90.5 here.",
        "Range 42.6 - *90.5* here.",
        "Lift falls to *\u22121.2* here.",
        r"Lift falls to $C_L = -\,1.2$ here.",
        "Lift falls to $C_L = -~1.2$ here.",
        r"Lift falls by $a \quad - 1.2$ here.",
        r"Lift falls by $a - (1.2)$ here.",
        r"Lift falls by $a - \frac{1}{2}$ here.",
        r"Lift falls to $C_L = -1.2 \pm 0.1$ here.",
        "Range 42.6 - $90.5$ here.",
        r"Lift falls to $\Delta G = -\ln 2$ here.",
        r"Lift falls to $y = -\sin 30$ here.",
        r"Lift falls to $-\sqrt{2}$ here.",
        r"Lift falls to $-\log_{10} 2$ here.",
        r"Lift falls to $C_L = -\mathrm{\ln} 2$ here.",
        "Lift falls to $C_L = {-}1.2$ here.",
        "Lift falls to $C_L = { - } 1.2$ here.",
        "Lift falls by $a {-} (1.2)$ here.",
        "Lift rises by + 1.2 here.",
        "Ran `- 1` again.",
        "Lift falls to \u2212`1.2` here.",
        "Lift falls by $a -$ 1.2 here.",
        "Range 42.6-$90.5$ here.",
        "Range 42.6 -$90.5$ here.",
        "Ran `sweep - 1` and `x -$1` again.",
        "See <https://x.org/a-*1> here.",
        "Range 42.6\u2013$90.5$ here.",
        "Range 42.6 \u2013 $90.5$ here.",
        "The drift \u2014 $12$ seeds later.",
        "Lift falls to $C_L = {-} 1.2$ here.",
        "See [run](https://x.org/a-*1) here.",
    ],
)
def test_range_dash_and_true_minus_accepted(line):
    """A dash between two numbers is a range; U+2212 is a minus; a dash before a space is prose."""
    problems = _lint_item(
        key=line, scope="One scope line.", result="42.6 to 90.5, and -1.2."
    )
    assert not _has(problems, "sign"), problems


@pytest.mark.parametrize(
    "text",
    [
        r"$\left| - 1.2 \right|$",
        r"$\left|-\,1.2\right|$",
        r"$\left\| - 1.2 \right\|$",
        r"$\lvert - 1.2 \rvert$",
        r"$\lVert - 1.2 \rVert$",
        r"$\langle - 1.2 \rangle$",
        r"$\left. - 1.2 \right|$",
    ],
)
def test_sign_after_an_opening_delimiter_is_unary(text):
    """An opening delimiter command is not an operand, so a spaced sign after it is read."""
    assert wr.slide_numbers(text) == ["-1.2"], text


def test_relation_is_matched_whole():
    r"""`\infty` is an operand although it starts with the relation `\in`."""
    assert wr.slide_numbers(r"$\infty - 1$") == ["1"]
    assert wr.slide_numbers(r"$x \in - 1$") == ["-1"]


def test_sign_before_frac_advises_the_numerator():
    r"""A sign before \frac is refused (it reads the fraction unsigned); the advice puts
    the sign in the numerator, where it is read."""
    problems = _lint_item(key=r"Lift falls to $-\frac{1}{2}$ here.")
    assert _has(problems, "numbers:", "sign", r"\frac{-1}{2}"), problems
    problems = _lint_item(key=r"Lift falls to $C_L = {-}(1.2)$ here.")
    assert not _has(problems, "numerator"), problems


@pytest.mark.parametrize(
    "line",
    [
        r"$-\ln 2$",
        r"$-\sqrt{2}$",
        r"$C_L = -\sin 30$",
    ],
)
def test_function_command_reads_unsigned(line):
    """A function command after a sign: the number it takes is read unsigned, and no problem."""
    assert all(not n.startswith("-") for n in wr.slide_numbers(line)), line


@pytest.mark.parametrize(
    "line",
    ["Lift falls to \u2013 1.2 here.", "Lift falls to \u2013$1.2$ here."],
)
def test_dash_before_a_digit_is_one_problem(line):
    """A dash read as a minus gives one problem, which says to write '-' or U+2212."""
    problems = _lint_item(key=line, scope="One scope line.", result="1.2 and -1.2.")
    signs = [p for p in problems if p.startswith("numbers:") and "Key" in p]
    assert len(signs) == 1, problems
    assert "'-'" in signs[0] and "'\u2212'" in signs[0], signs


def test_dash_inside_math_is_left_to_the_math_rule():
    """An en dash in math is refused once, by the math rule, not again as a split sign."""
    line = "$C_L = \u2013(1.2)$"
    assert wr._sign_problems("K", line) == []
    problems = _lint_item(key=line, scope="One scope line.", result="-1.2.")
    assert _has(problems, "en dash"), problems


def test_trigger_text_examples():
    """Scenario examples: a math percent and a spaced exponent normalise for the triggers."""
    assert wr.normalize_trigger("$12$%") == "12%"
    assert wr.normalize_trigger(r"$R^{\,2}$") == "R^2"


def test_ambiguous_sign_in_claim_also_and_next():
    """The sign rule covers the claim, Also parts and Next bullets, not only label lines."""
    problems = _lint(
        _report(
            [
                _item(
                    "Lift falls to \u20131.2",
                    scope="One scope line.",
                    result="To -1.2.",
                )
            ],
            bullets=("Rerun at \u20132 deg next.",),
            also="Moved the offset to \u20133 here",
        )
    )
    assert _has(problems, "title", "minus sign"), problems
    assert _has(problems, "Also part 1", "minus sign"), problems
    assert _has(problems, "Next bullet 1", "minus sign"), problems


def test_ambiguous_sign_in_code_span_accepted():
    """A dash inside a code span is code, not a number on the slide."""
    problems = _lint_item(why="Ran `sweep --offset \u20131` again.")
    assert not _has(problems, "minus sign"), problems


@pytest.mark.parametrize(
    "key",
    [
        "Lift falls to \u2212*1.2* here.",
        "Lift falls to *\u2212*1.2 here.",
        "Lift falls to \u2212`1.2` here.",
        r"Lift falls to $C_L = \mathrm{-}\,1.2$ here.",
        r"Lift falls to $C_L = \mathrm{-}1.2$ here.",
        r"Lift falls to $C_L = \bar{-} 1.2$ here.",
    ],
)
def test_sign_drawn_against_its_digit_is_traced(key):
    """A minus drawn touching its digit across italics, a code span or a font command's
    braces reads as a minus (a font command is not an operand, so the sign is unary)."""
    problems = _lint_item(key=key, scope="One scope line.", result="Lift is 1.2 here.")
    assert _has(problems, "numbers:", "'Item' Key", "-1.2"), problems


@pytest.mark.parametrize(
    "char", ["\u200b", "\u2060", "\u00ad", "\u200d", "\u202e", "\ufeff"]
)
@pytest.mark.parametrize("place", ["key", "claim", "also", "next"])
def test_invisible_format_character_is_refused(char, place):
    """A format character (Unicode Cf) draws nothing; between a sign and a digit it hides
    the gap, and a direction override reorders digits, so slide text may not hold one."""
    code = f"U+{ord(char):04X}"
    if place == "key":
        problems = _lint_item(key=f"Lift falls to \u2212{char}1.2 here.")
        where = "'Item' Key"
    elif place == "claim":
        problems = _lint(_report([_item(f"Lift{char} falls")]))
        where = "title"
    elif place == "also":
        problems = _lint(_report([_item("Item")], also=f"One{char} part; two"))
        where = "Also part 1"
    else:
        problems = _lint(_report([_item("Item")], bullets=(f"Next{char} step.",)))
        where = "Next bullet 1"
    assert _has(problems, where, code, "invisible"), problems


def test_link_with_blank_text_is_a_problem():
    """A link whose text is only spaces counts as empty."""
    problems = _lint_item(key="See [ ](https://x.org/a) now.")
    assert _has(problems, "link with empty text"), problems


def test_claim_numbers_are_traced():
    """A number in the claim (the slide headline) must be in the Result or Conclusion."""
    problems = _lint(_report([_item("Lift peaks at 9.9", scope="Scope line.")]))
    assert _has(problems, "numbers:", "title", "9.9"), problems


def test_claim_number_needs_a_scope():
    """A number in the claim needs a Scope line, as one in the Key or Panel does."""
    problems = _lint(_report([_item("Lift peaks at 9.9", result="It peaks at 9.9.")]))
    assert _has(problems, "without a '**Scope:**' line"), problems


def test_claim_citation_year_is_not_traced():
    """A citation year in the claim is not traced and does not ask for a Scope."""
    problems = _lint(_report([_item("Matches Bomphrey et al. 2017")]))
    assert not _has(problems, "numbers:"), problems
    assert not _has(problems, "Scope"), problems


@pytest.mark.parametrize(
    ("kwargs", "label"),
    [
        ({"key": ""}, "Key"),
        ({"panel": ""}, "Panel"),
        ({"scope": ""}, "Scope"),
        ({"why": ""}, "Why"),
        ({"result": ""}, "Result"),
        ({"conclusion": ""}, "Conclusion"),
        ({"plain": " "}, "In plain terms"),
        ({"defined": ""}, "Defined"),
    ],
)
def test_empty_label_is_a_problem(kwargs, label):
    """A label with no words counts as a problem, not as present."""
    problems = _lint_item(**kwargs)
    assert _has(problems, "Item", f"'**{label}:**' is empty"), problems


INVISIBLE = [
    "\u200b",
    "\ufeff",
    "\u2060",
    "\u00ad",
    "\u200d",
    "\u200e",
    "\u180e",
    "\u200b \u00a0\u2060",
    "\u3164",
    "\u115f",
    "\u1160",
    "\uffa0",
    "\u2800",
    "\ufffc",
    "\u0301",
    "\u3164\u2800 \u115f",
]


@pytest.mark.parametrize("blank", INVISIBLE)
@pytest.mark.parametrize("place", ["key", "plain", "next", "also", "claim"])
def test_invisible_only_text_is_empty(blank, place):
    """Text made only of invisible characters draws nothing, so it counts as empty."""
    if place == "key":
        problems = _lint_item(key=blank)
        assert _has(problems, "Item", "'**Key:**' is empty"), problems
    elif place == "plain":
        problems = _lint_item(plain=blank)
        assert _has(problems, "Item", "'**In plain terms:**' is empty"), problems
    elif place == "next":
        problems = _lint(_report([_item("Item")], bullets=(blank, "Next step.")))
        assert _has(problems, "Next bullet 1", "empty"), problems
    elif place == "also":
        problems = _lint(_report([_item("Item")], also=f"One part here; {blank}; two"))
        assert _has(problems, "Also part 2", "empty"), problems
    else:
        problems = _lint(_report([_item(blank)]))
        assert _has(problems, "grammar:", "empty claim"), problems


@pytest.mark.parametrize("blank", INVISIBLE)
def test_invisible_link_text_is_a_problem(blank):
    """A link whose text is only invisible characters cannot be seen or clicked."""
    problems = _lint_item(key=f"See [{blank}](https://x.org/a) now.")
    assert _has(problems, "link with empty text"), problems


def test_empty_claim_is_a_problem():
    """A '### ' title with no claim is a problem."""
    problems = _lint(_report([_item("")]))
    assert _has(problems, "grammar:", "empty claim"), problems


@pytest.mark.parametrize(
    "text", ["x\u200by", "\u00adRe", "$k$", "19.5°", "→", "—", "?"]
)
def test_visible_text_with_invisible_characters_counts(text):
    """One visible letter, digit, symbol or punctuation mark is enough."""
    assert wr.count_words(text) == 1
    problems = _lint_item(key=f"See [{text}](https://x.org/a) now.")
    assert not _has(problems, "link with empty text"), problems


def test_invisible_tokens_are_not_words():
    """A token made only of invisible characters adds no word."""
    assert wr.count_words("one \u200b two \ufeff\u2060 three") == 3


def test_empty_next_bullet_is_a_problem():
    """An empty '- ' bullet is a problem (the deck helper cannot draw it)."""
    problems = _lint(_report([_item("Item")], bullets=("", "Next step.")))
    assert _has(problems, "Next bullet 1", "empty"), problems


def test_next_without_bullets_is_a_problem():
    """'## Next' with no bullets is a grammar problem."""
    problems = _lint(_report([_item("Item")], bullets=()))
    assert _has(problems, "grammar:", "'## Next' has no bullets"), problems


def test_empty_also_part_is_a_problem():
    """An empty Also part (from '; ; ') is a problem, not only an empty Also line."""
    problems = _lint(_report([_item("Item")], also="One part here; ; another part"))
    assert _has(problems, "Also part 2", "empty"), problems


@pytest.mark.parametrize(
    "char",
    [
        "\x00",
        "\x01",
        "\x07",
        "\x0b",
        "\x0c",
        "\x1f",
        "\x7f",
        "\x85",
        "\u2028",
        "\u2029",
        "\x80",
        "\x9f",
        "\ufffe",
        "\uffff",
    ],
)
def test_control_character_is_a_problem(char):
    """A control or line-separator character anywhere is a problem naming its code point."""
    problems = _lint_item(why=f"A{char}reason.")
    assert _has(problems, "grammar:", f"U+{ord(char):04X}"), problems


def test_tab_is_not_a_control_character_problem():
    """A tab is allowed."""
    problems = _lint_item(why="A\treason.")
    assert not _has(problems, "U+0009"), problems


@pytest.mark.parametrize(
    "place",
    ["title", "key", "next", "also"],
)
def test_non_xml_character_in_each_part_is_a_problem(place):
    """U+FFFF in a title, a label, a Next bullet or an Also part names the line."""
    bad = "\uffff"
    if place == "title":
        md = _report([_item(f"Lift{bad} peaks twice")])
    elif place == "key":
        md = _report([_item("Item", key=f"Lift peaks{bad} twice per beat.")])
    elif place == "next":
        md = _report([_item("Item")], bullets=(f"Decide the{bad} boundary.",))
    else:
        md = _report([_item("Item")], also=f"One part{bad} here; another part")
    row = next(i for i, line in enumerate(md.split("\n"), 1) if bad in line)
    problems = _lint(md)
    assert _has(problems, "grammar:", f"line {row}", "U+FFFF"), problems


@pytest.mark.parametrize(
    "path",
    [
        ("figures", 0, "caption"),
        ("no_figure", 0, "reason"),
        ("excluded_prs", 0, "title"),
        ("excluded_prs", 1, "reason"),
        ("references", 0, "ref"),
        ("references", 1, "sources", 0, "path"),
        ("report_date",),
    ],
)
@pytest.mark.parametrize("char", ["\x07", "\x1b", "\x9f", "\ufffe", "\ud800"])
def test_non_xml_character_in_a_spec_string_is_a_problem(path, char):
    """Every spec string reaches the deck or its notes: one that XML cannot hold is refused."""
    spec = _good_spec()
    parent = spec
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = f"{parent[path[-1]]}{char}"
    where = "".join(f"[{k}]" if isinstance(k, int) else f".{k}" for k in path)
    problems = wr.lint_report(_good_md(), spec)
    assert _has(problems, "spec:", where.lstrip("."), f"U+{ord(char):04X}"), problems


def test_non_xml_character_in_a_spec_key_is_a_problem():
    """A key is a string too: an unknown key holding U+0007 is named."""
    spec = _good_spec()
    spec["figures"][0]["note\x07"] = "x"
    problems = wr.lint_report(_good_md(), spec)
    assert _has(problems, "spec:", "figures[0]", "U+0007"), problems


def test_clean_spec_strings_give_no_spec_problem():
    """Tabs, newlines and ordinary non-ASCII in spec strings are allowed."""
    spec = _good_spec()
    spec["excluded_prs"][0]["reason"] = "tab\there, newline\nthere, 19.5° and Re ≈ 118"
    problems = wr.lint_report(_good_md(), spec)
    assert not _has(problems, "spec:"), problems


@pytest.mark.parametrize(
    "title",
    ["Lift [peaks](https://x.org/g) twice", "Lift peaks <https://x.org/g> twice"],
)
def test_link_in_the_claim_is_a_problem(title):
    """A link in the claim would be lost; it goes in the link group."""
    problems = _lint(_report([_item(title)]))
    assert _has(problems, "link in its claim"), problems


@pytest.mark.parametrize(
    "kwargs",
    [{"key": "See [](https://x.org/a) now."}, {"why": "See [](https://x.org/a) now."}],
)
def test_link_with_empty_text_is_a_problem(kwargs):
    """A link with empty text would vanish with its URL."""
    problems = _lint_item(**kwargs)
    assert _has(problems, "link with empty text"), problems


def test_empty_link_text_in_also_and_next():
    """Also parts and Next bullets are checked for empty link text too."""
    problems = _lint(
        _report(
            [_item("Item")],
            bullets=("Read [](https://x.org/b) next.",),
            also="See [](https://x.org/a) here",
        )
    )
    assert _has(problems, "Also part 1", "empty text"), problems
    assert _has(problems, "Next bullet 1", "empty text"), problems


@pytest.mark.parametrize(
    ("key", "result", "missing"),
    [
        (r"Mosquito $\mathrm{Re}_P = 118.6$, $k = 0.988$", "Re_P 118.6.", "0.988"),
        ("$C_{F,z} = -0.5$", "CF_z +0.5.", "-0.5"),
        (r"$5\times10^{-4}$", "dt 5e-3.", "5e-4"),
        ("Shows 118.6", "It is 118.60.", "118.6"),
    ],
)
def test_slide_numbers_traced_to_the_notes(key, result, missing):
    """Scenario: Slide numbers traced to the notes."""
    problems = _lint_item(key=key, result=result, scope="s", plain="p.", defined="d.")
    assert _has(problems, "numbers", "Item", missing), problems


def test_slide_numbers_found_in_the_conclusion():
    """Scenario: Slide numbers traced to the notes (the Conclusion counts too)."""
    problems = _lint_item(
        key=r"Mosquito $\mathrm{Re}_P = 118.6$, $k = 0.988$",
        result="Re_P 118.6.",
        conclusion="k is 0.988.",
        scope="s",
        plain="p.",
        defined="d.",
    )
    assert not _has(problems, "numbers"), problems


@pytest.mark.parametrize(
    ("key", "scope", "flagged"),
    [
        ("Held-out $R^2 = 0.91$", None, True),
        ("Held-out $R^2 = 0.91$", "21 train, 6 held out, 5 seeds", False),
        ("Held-out $R^2 = 0.91$, 3 seeds", None, True),
        ("Held-out $R^2 = 0.91$ (3 seeds)", None, False),
        ("Fit $r^2 = 0.91$", None, True),
        (r"Fit $\mathrm{R}^2 = 0.91$", None, True),
        ("MAE 0.2", None, True),
        ("Skill 0.62", None, True),
    ],
)
def test_seed_count_on_the_slide(key, scope, flagged):
    """Scenario: Seed count on the slide."""
    problems = _lint_item(
        key=key,
        scope=scope or "s",
        result="R² = 0.91 over 5 seeds; MAE 0.2; skill 0.62; 21 train, 6 held out, 3 seeds.",
        plain="p.",
        defined="d.",
    )
    seeds = [p for p in problems if "seed count on the" in p]
    assert bool(seeds) is flagged, problems


# Report Lint, "Symbol atoms": every row of the known-answer table.
_SYMBOL_ATOMS = [
    (
        [
            r"$\mathrm{Re}_P = 118.6$",
            r"$\mathrm{Re}_{P}$",
            r"$\text{Re}_P$",
            r"$\operatorname{Re}_{\mathrm{P}}$",
        ],
        [r"\mathrm{Re}_P"],
    ),
    (
        [r"$k = \pi \bar{c} / (2 \Phi r_2)$", r"$k=\pi\bar c/(2\Phi r_{2})$"],
        ["k", r"\bar{c}", r"\Phi", "r_2"],
    ),
    ([r"$\overline{c}$"], [r"\bar{c}"]),
    ([r"$\nu^* = 0.115$", r"$\nu^{*}$"], [r"\nu^*"]),
    ([r"$\phi_0 = 45^\circ$", r"$\phi_{0}$", r"$\phi_0=35^{\circ}$"], [r"\phi_0"]),
    ([r"$\varphi$"], [r"\varphi"]),
    ([r"$R^2 = 0.91$", r"$R^{2}$"], ["R^2"]),
    ([r"$R = 3\,\mathrm{mm}$"], ["R"]),
    ([r"$x^2 + y^{-1}$"], ["x", "y"]),
    ([r"$C_{F,z} = -0.5$", r"$C_{F, z}$"], ["C_{F,z}"]),
    ([r"$C_{\mathrm{L}}$", r"$C_L$"], ["C_L"]),
    ([r"$u_\infty$", r"$u_{\infty}$"], [r"u_{\infty}"]),
    ([r"$\Delta t = 5\times10^{-4}\,\mathrm{s}$"], [r"\Delta t"]),
    ([r"$\Delta\phi$"], [r"\Delta \phi"]),
    ([r"$f'$", r"$f^\prime$"], ["f'"]),
    ([r"$\mathbf{u}$", r"$\boldsymbol{u}$"], [r"\mathbf{u}"]),
    ([r"$m_j \times g_k$"], ["m_j", "g_k"]),
    ([r"$\lambda N$"], [r"\lambda", "N"]),
    ([r"$\ell$"], [r"\ell"]),
    ([r"$N = 27$"], ["N"]),
    ([r"$F = 2\,\mathrm{mN}$"], ["F"]),
    ([r"$\mathrm{N}$"], [r"\mathrm{N}"]),
    ([r"$\mathrm{g}$"], [r"\mathrm{g}"]),
    (
        [
            r"$5\times10^{-4}$",
            r"$12\%$",
            r"$\mathbf{0.91}$",
            r"$\frac{1}{2}$",
            r"$\pi$",
            r"$40\,\mu\mathrm{m}$",
            r"$200\,\mathrm{Hz}$",
            r"$3\,\mathrm{mm}^4$",
            r"$9.8\,\mathrm{m}\,\mathrm{s}^{-2}$",
        ],
        [],
    ),
    ([r"$\frac{F}{q S}$"], ["F", "q", "S"]),
    ([r"$\sqrt{q S}^{-1} F$"], ["q", "S", "F"]),
    ([r"$k = \frac{\pi\bar{c}}{2\Phi r_2}$"], ["k", r"\bar{c}", r"\Phi", "r_2"]),
    ([r"$x^n$"], ["x", "n"]),
    ([r"$r_2^2$"], ["r_2"]),
    ([r"$\rho U^2 (R)^2$"], [r"\rho", "U", "R"]),
    ([r"$\phi_0 \sin 2\pi\tau$"], [r"\phi_0", r"\tau"]),
    ([r"$c_{\max}$"], [r"c_{\max}"]),
    ([r"$\Delta\mathrm{Re}$"], [r"\Delta \mathrm{Re}"]),
    ([r"$10^{n}$"], ["n"]),
]
_SYMBOL_PROBLEMS = [
    (r"$\mathsf{F}$", r"\mathsf"),
    (r"$\mathcal{L}$", r"\mathcal"),
    (r"$\foo$", r"\foo"),
    (r"$\hat{\mathbf{u}}$", r"\hat"),
    (r"$\mathbf{F_x}$", r"\mathbf"),
]


@pytest.mark.parametrize(
    ("span", "expected"),
    [(span, expected) for spans, expected in _SYMBOL_ATOMS for span in spans],
)
def test_symbol_atoms(span, expected):
    """Scenario: Symbol atoms (every row of the known-answer table)."""
    assert wr.math_symbols(span) == expected


def test_symbol_atoms_table_size():
    """The table has the 60 spans the spec lists (so a dropped row is noticed)."""
    spans = [span for spans, _ in _SYMBOL_ATOMS for span in spans]
    assert len(spans) + len(_SYMBOL_PROBLEMS) == 60


@pytest.mark.parametrize(("span", "command"), _SYMBOL_PROBLEMS)
def test_symbol_atoms_unknown_command(span, command):
    """Scenario: Symbol atoms (the last row raises, and the lint names the command)."""
    with pytest.raises(ValueError, match=re.escape(command)):
        wr.math_symbols(span)
    problems = _lint_item(key=f"Shows {span}", terms="$x$ a value")
    assert _has(problems, "terms:", "Item", command), problems


_RE_P_TERMS = (
    r"$\mathrm{Re}_{P}$ peak stroke speed at mid-span times maximum chord, over kinematic"
    r" viscosity; $k$ reduced frequency; $\bar{c}$ mean chord; $\Phi$ total stroke"
    r" angle, peak to peak, equal to $2\phi_0$ in radians; $r_2$ radius of gyration of"
    r" the wing"
)
_RE_P_KEY = r"Mosquito $\mathrm{Re}_P = 118.6$, $k = 0.988$"
_RE_P_EQUATION = r"$k = \pi \bar{c} / (2 \Phi r_2)$"
_PHI_0_ENTRY = r"; $\phi_0$ stroke half-amplitude, quoted in degrees"


def _terms_problems(items):
    return [p for p in _lint(_report(items)) if p.startswith("terms:")]


def _symbol_item(title="Item", key=_RE_P_KEY, terms=_RE_P_TERMS):
    return _item(
        title,
        key=key,
        scope="s",
        equation=_RE_P_EQUATION,
        terms=terms,
        result="Re_P 118.6, k 0.988, 0.9.",
        plain="p.",
        defined="d.",
    )


def test_every_symbol_defined():
    """Scenario: Every symbol defined."""
    only_phi = _terms_problems([_symbol_item()])
    assert len(only_phi) == 1, only_phi
    assert "'Item'" in only_phi[0] and r"\phi_0" in only_phi[0], only_phi
    assert _terms_problems([_symbol_item(terms=_RE_P_TERMS + _PHI_0_ENTRY)]) == []


def test_every_symbol_defined_missing_and_twice():
    """Scenario: Every symbol defined (no ``$k$`` entry; a second ``$k$`` entry)."""
    no_k = _RE_P_TERMS.replace("; $k$ reduced frequency", "")
    problems = _terms_problems([_symbol_item(terms=no_k)])
    assert any("'Item'" in p and "uses k " in p for p in problems), problems
    twice = _terms_problems([_symbol_item(terms=_RE_P_TERMS + "; $k$ again")])
    assert _has(twice, "'Item'", "twice"), twice


def test_every_symbol_defined_per_item():
    """Scenario: Every symbol defined (coverage is per item)."""
    second = _item(
        "Second", key="Shows $k = 0.9$", scope="s", terms=r"$\nu$ a viscosity"
    )
    problems = _terms_problems([_symbol_item(), second])
    assert any("'Second'" in p and "uses k " in p for p in problems), problems


@pytest.mark.parametrize(
    "kwargs",
    [
        {"key": "Shows $q$ here", "terms": "$x$ a value"},
        {"panel": "The panel sentence shows $q$ on the slide", "terms": "$x$ a value"},
        {"scope": "Holds for $q$ only", "terms": "$x$ a value"},
        {"equation": "$x = q$", "terms": "$x$ a value"},
        {"terms": "$x$ a value, equal to $2q$"},
        {"terms": "$x = q$ a value"},
    ],
)
def test_every_symbol_defined_in_each_location(kwargs):
    """Report Lint, Symbol coverage: Key, Panel, Scope, Equation and Terms atoms all count.

    The last case: only the head (the first atom of an entry's first span) is defined by it.
    """
    problems = _terms_problems([_item("Item", **kwargs)])
    assert _has(problems, "'Item'", "uses q "), problems


def test_term_entries_split_outside_code_spans():
    """Scenario: Terms entry forms (each code-span term is its own head)."""
    terms = "`ns.cfl: 0.6`: the CFL cap; `ns.cfl: 0.7`: a looser cap"
    item = _item("Item", terms=terms, result="0.6 and 0.7.")
    assert _terms_problems([item]) == []


@pytest.mark.parametrize(
    ("entry", "words"),
    [
        ("the flow slides along it", ("Terms entry 2", "neither")),
        ("$k$", ("Terms entry 2", "no meaning")),
        ("$k$ \u3164", ("Terms entry 2", "no meaning")),
        ("$k$ \u2800", ("Terms entry 2", "no meaning")),
        ("slip: \u3164", ("Terms entry 2", "neither")),
        ("slip $k$: a term", ("Terms entry 2", "neither")),
        (f"no-slip wall: see [#231]({URL_231})", ("Terms holds a link",)),
        (r"$^\circ$ degrees", ("Terms entry 2", "no atom")),
    ],
)
def test_terms_entry_forms_rejected(entry, words):
    """Scenario: Terms entry forms (each rejected form names the item and the fault)."""
    problems = _terms_problems(
        [_item("Item", terms="slip wall: the flow slides along it; " + entry)]
    )
    assert _has(problems, "'Item'", *words), problems


def test_terms_entry_forms_accepted():
    """Scenario: Terms entry forms (a term entry; '; ' in math; ': ' in code)."""
    term = "slip wall: the flow slides along it but not through it"
    assert _terms_problems([_item("Item", terms=term)]) == []
    in_math = "$x$ a value; $f(x; x)$ a function of x"
    assert _terms_problems([_item("Item", terms=in_math)]) == []
    code = "`ns.cfl: 0.6`: the solver's CFL cap"
    item = _item("Item", terms=code, result="CFL cap 0.6.", plain="p.")
    assert _terms_problems([item]) == []


def test_terms_trailing_separator_is_an_empty_entry():
    """Scenario: Terms entry forms (a trailing '; ')."""
    problems = _terms_problems([_item("Item", terms="slip wall: a wall; ")])
    assert _has(problems, "'Item'", "empty"), problems


@pytest.mark.parametrize(
    ("kwargs", "char"),
    [
        ({"key": "Stroke φ₀ is 35 degrees", "scope": "s", "result": "35."}, "φ"),
        ({"panel": "R² of 0.91", "scope": "s", "result": "0.91."}, "²"),
        ({"scope": "40 µm", "result": "40."}, "µ"),
    ],
)
def test_plain_text_symbols_on_slide_lines(kwargs, char):
    """Scenario: Plain-text symbols (Key, Panel, Scope)."""
    problems = _terms_problems([_item("Item", **kwargs)])
    assert _has(problems, "'Item'", char), problems


def test_plain_text_symbols_in_claim_and_next():
    """Scenario: Plain-text symbols (a claim; a Next bullet)."""
    assert _has(_terms_problems([_item("Fit at ν* fails")]), "ν")
    md = _report([_item("Item")], bullets=("Vary φ₀ next.",))
    problems = [p for p in _lint(md) if p.startswith("terms:")]
    assert _has(problems, "Next bullet 1", "φ"), problems
    also = _report([_item("Item")], also="Tooling for ν* sweeps.")
    problems = [p for p in _lint(also) if p.startswith("terms:")]
    assert _has(problems, "Also part 1", "ν"), problems


def test_plain_text_symbols_allowed():
    """Scenario: Plain-text symbols (math on the Key, a Why line, a code span)."""
    ok = _item(
        "Item",
        key=r"Stroke $\phi_0$ varies",
        terms=r"$\phi_0$ stroke half-amplitude",
        panel="The `ν` flag sets the viscosity for every run",
        why="φ₀ is the stroke half-amplitude.",
    )
    assert _terms_problems([ok]) == []


def test_terms_numbers_traced():
    """Scenario: Terms numbers traced."""
    entry = "$N$ number of corpus configurations, 27 in all"
    problems = _lint_item(terms=entry)
    assert _has(problems, "numbers", "Item", "27"), problems
    clean = _lint_item(
        terms=r"$\Phi$ total stroke angle, equal to $2\phi_0$ in radians; "
        r"$\phi_0$ half-amplitude measured by Bomphrey et al. 2017"
    )
    assert not _has(clean, "numbers"), clean


@pytest.mark.parametrize(
    "citation",
    ["Bomphrey et al. 2017", "Bomphrey et al., 2017", "Bomphrey et al. (2017)"],
)
def test_citation_year_not_traced(citation):
    """Report Lint: a citation year is not traced; a single-author year is."""
    panel = f"The stroke was measured by {citation} in another species"
    assert not _has(_lint_item(panel=panel, scope="s"), "numbers")
    single = _lint_item(
        panel="The stroke was measured by Bomphrey 2017 in a lab", scope="s"
    )
    assert _has(single, "numbers", "2017"), single


def test_terms_code_span_numbers_traced():
    """Report Lint: a code span's numbers are traced."""
    problems = _lint_item(terms="`ns.cfl: 0.6`: the solver's CFL cap", plain="p.")
    assert _has(problems, "numbers", "0.6"), problems


def test_terms_seed_metric_needs_a_seed_count():
    """Scenario: Terms numbers traced (a seed metric in Terms needs a slide seed count)."""
    problems = _lint_item(terms="$R^2$ coefficient of determination", defined="d.")
    assert _has(problems, "seed count on the", "Item"), problems


def test_equation_and_terms_trigger_the_definition():
    """Report Lint: the Defined trigger reads Equation and Terms too."""
    equation = _lint_item(equation=r"$e = 12\%$", terms="$e$ a value")
    assert _has(equation, "Defined", "Equation"), equation
    terms = _lint_item(terms="$e$ the RMSE of the fit")
    assert _has(terms, "Defined", "Terms"), terms


def _figure_problems(md, no_figure=None, figures=()):
    spec = {**EMPTY_SPEC, "figures": [{"file": f} for f in figures]}
    if no_figure is not None:
        spec["no_figure"] = no_figure
    problems = [p for p in wr.lint_report(md, spec) if p.startswith("figure:")]
    for problem in problems:
        assert "math" not in problem, problem
    return problems


_NOTHING_TO_PLOT = "literature correction, nothing to plot"
_WITH_IMAGE = _item("Shown") + "\n![Lift.](figures/a.png)"


def test_every_item_has_a_figure():
    """Scenario: Every item has a figure."""
    md = _report([_item("A")])
    missing = _figure_problems(md)
    assert len(missing) == 1 and "'A'" in missing[0], missing
    entry = {"item_title": "A", "reason": _NOTHING_TO_PLOT}
    assert _figure_problems(md, [entry]) == []
    blank = _figure_problems(md, [{"item_title": "A", "reason": "  "}])
    assert len(blank) == 1 and "'A'" in blank[0] and "reason" in blank[0], blank
    both = _report([_item("A"), _WITH_IMAGE])
    shown = _figure_problems(
        both, [entry, {"item_title": "Shown", "reason": "x"}], ["figures/a.png"]
    )
    assert len(shown) == 1 and "'Shown'" in shown[0], shown
    unknown = _figure_problems(md, [entry, {"item_title": "B", "reason": "x"}])
    assert len(unknown) == 1 and "'B'" in unknown[0], unknown
    twice = _figure_problems(md, [entry, {"item_title": "A", "reason": "again"}])
    assert len(twice) == 1 and "'A'" in twice[0], twice


def test_an_item_with_an_image_needs_no_entry():
    """An item with an image line passes without a ``no_figure`` entry."""
    md = _report([_WITH_IMAGE])
    assert _figure_problems(md, figures=["figures/a.png"]) == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"key": r"Mosquito $\mathrm{Re}_P = 118.6$", "scope": "s"},
        {"panel": r"$12\%$", "scope": "s"},
        {"panel": r"$12\,\%$", "scope": "s"},
        {"panel": r"1.31$\times$ faster", "scope": "s"},
        {"scope": "$R^{2}$"},
        {"scope": r"$\mathrm{R}^2$"},
    ],
)
def test_metric_on_the_slide_needs_a_definition(kwargs):
    """Scenario: Metric on the slide needs a definition."""
    problems = _lint_item(result="118.6, 12, 1.31.", **kwargs)
    assert _has(problems, "Defined", "Item"), problems


def test_power_of_ten_is_not_a_ratio():
    """Scenario: Metric on the slide needs a definition (a power of ten is not a ratio)."""
    problems = _lint_item(
        panel=r"$\nu = 1.5\times10^{-5}$", scope="s", result="1.5e-5."
    )
    assert not _has(problems, "Defined"), problems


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
    _write_plan_files(folder)
    return folder


# A plan with two math images. build_metadata hashes the plan and every image it names; it does
# not rebuild the plan from report.md (the CLI tests run the real `deck --plan-only`).
FOLDER_PLAN = {
    "schema_version": 2,
    "items": [
        {
            "key": {"image": "deck/1-key.png", "runs": [], "source": "$x$"},
            "panel": [{"image": None, "runs": [], "source": "words"}],
            "scope": None,
            "definitions": {
                "equation": None,
                "terms": [
                    {"image": "deck/1-term-1.png", "runs": [], "source": "$x$ x"}
                ],
            },
        }
    ],
    "closing": {"also": [], "next": []},
}
PLAN_IMAGES = ("deck/1-key.png", "deck/1-term-1.png")


def _write_plan_files(folder: Path) -> None:
    (folder / "deck.json").write_text(
        json.dumps(FOLDER_PLAN, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    for image in PLAN_IMAGES:
        _png(folder / image, 40, 300)
    (folder / "make_deck.js").write_text(
        "// the week's deck\n", encoding="ascii", newline="\n"
    )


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
    """A placeholder ``report.pptx``: the metadata only hashes the file (the deck is built by
    the vault helper, which the tests never run)."""
    path = folder / "report.pptx"
    path.write_bytes(b"placeholder deck for the metadata tests\n")
    return path


TOOL_KEYS = {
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
}
FIGURE_TOOL_KEYS = ("python", "matplotlib", "freetype", "pillow", "zlib", "platform")
DECK_STYLE = {
    "path": "deck-style",
    "commit": SHA_B,
    "dirty": False,
    "package_lock_sha256": "d" * 64,
}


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


# The deck tools as a build stamp records them; the figure tools are this machine's.
DECK_TOOLS = {
    "text_font": "Version 6.30",
    "node": "v22.17.1",
    "pptxgenjs": "4.0.1",
    "jszip": "3.10.2",
}


def _stamp_tools(**change) -> dict[str, str]:
    return {**wr._tool_versions(), **DECK_TOOLS, **change}


def _stamp(folder, *, tool_versions=None, deck_style=None, spec=None, repos=None):
    """Write build.json as ``deck`` does after a build, from the folder as it is now."""
    return wr.write_build_stamp(
        folder,
        tool_versions=_stamp_tools() if tool_versions is None else tool_versions,
        deck_style=copy.deepcopy(DECK_STYLE) if deck_style is None else deck_style,
        spec=_spec(folder) if spec is None else spec,
        mosquito_cfd=copy.deepcopy((REPOS if repos is None else repos)["mosquito_cfd"]),
    )


def _meta(
    folder, spec=None, *, now=NOW, repos=None, main_commit=SHA_A, deck_style=None
):
    return wr.build_metadata(
        folder,
        _spec(folder) if spec is None else spec,
        now=now,
        repos=copy.deepcopy(REPOS) if repos is None else repos,
        main_commit=main_commit,
        deck_style=copy.deepcopy(DECK_STYLE) if deck_style is None else deck_style,
    )


def _build(
    folder,
    spec=None,
    *,
    now=NOW,
    repos=None,
    main_commit=SHA_A,
    deck_style=None,
    tool_versions=None,
):
    """Stamp the folder as a build would, then write the metadata."""
    _stamp(
        folder,
        tool_versions=tool_versions,
        deck_style=deck_style,
        spec=spec,
        repos=repos,
    )
    return _meta(
        folder,
        spec,
        now=now,
        repos=repos,
        main_commit=main_commit,
        deck_style=deck_style,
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
    assert set(meta["tool_versions"]) == TOOL_KEYS
    assert meta["tool_versions"] == _stamp_tools()
    assert meta["figures"] == _spec(folder)["figures"]
    assert meta["deck_style"] == DECK_STYLE


# ---------------------------------------------------------------------------
# The build stamp (Report Provenance Metadata, R13-I1)
# ---------------------------------------------------------------------------

STAMPED = ("report.md", "deck.json", "make_deck.js", "report.pptx", *PLAN_IMAGES)


def test_build_stamp_written(folder):
    """Scenario: Build stamp (what ``write_build_stamp`` writes)."""
    path = _stamp(folder)
    assert path == folder / "build.json"
    raw = path.read_bytes()
    assert raw.endswith(b"\n") and b"\r" not in raw
    stamp = json.loads(raw)
    assert raw.decode("utf-8") == json.dumps(stamp, sort_keys=True, indent=2) + "\n"
    assert set(stamp) == {
        "schema_version",
        "files",
        "tool_versions",
        "deck_style",
        "spec_sha256",
        "mosquito_cfd",
    }
    assert stamp["schema_version"] == 1
    assert stamp["files"] == {name: _sha(folder / name) for name in STAMPED}
    assert stamp["tool_versions"] == _stamp_tools()
    assert stamp["deck_style"] == DECK_STYLE
    assert stamp["spec_sha256"] == wr.spec_sha256(_spec(folder))
    assert stamp["mosquito_cfd"] == REPOS["mosquito_cfd"]


def test_spec_sha256_is_canonical(folder):
    """Key order and indentation do not change the spec's hash; any value does."""
    spec = _spec(folder)
    shuffled = json.loads(json.dumps(dict(reversed(list(spec.items())))))
    assert wr.spec_sha256(shuffled) == wr.spec_sha256(spec)
    canonical = json.dumps(
        spec, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    assert wr.spec_sha256(spec) == hashlib.sha256(canonical).hexdigest()
    spec["figures"][0]["caption"] += "."
    assert wr.spec_sha256(spec) != wr.spec_sha256(shuffled)


def test_spec_changed_after_the_build_is_refused(folder):
    """Scenario: Build stamp (a spec edited after ``deck``, such as a caption, is refused)."""
    _stamp(folder)
    spec = _spec(folder)
    spec["figures"][0]["caption"] += " Edited after the build."
    with pytest.raises(ValueError, match="spec") as info:
        _meta(folder, spec)
    assert "build.json" in str(info.value) and "deck again" in str(info.value)
    assert not (folder / "metadata.json").exists()


@pytest.mark.parametrize(
    "later",
    [{"commit": "c" * 40, "dirty": False}, {"commit": SHA_A, "dirty": True}],
    ids=["commit", "dirty"],
)
def test_mosquito_state_changed_after_the_build_is_refused(folder, later):
    """Scenario: Build stamp (mosquito-cfd moved on between ``deck`` and ``metadata``)."""
    _stamp(folder)
    repos = {**copy.deepcopy(REPOS), "mosquito_cfd": later}
    with pytest.raises(ValueError, match="mosquito_cfd") as info:
        _meta(folder, repos=repos)
    assert "build.json" in str(info.value)
    assert not (folder / "metadata.json").exists()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("spec_sha256", "ABC"),
        ("spec_sha256", None),
        ("mosquito_cfd", {"commit": "abc", "dirty": False}),
        ("mosquito_cfd", {"commit": SHA_A, "dirty": "no"}),
        ("mosquito_cfd", None),
    ],
)
def test_stamp_build_inputs_validated(folder, key, value):
    """A stamp's spec hash and mosquito-cfd state must be well formed."""
    path = _stamp(folder)
    stamp = json.loads(path.read_text(encoding="utf-8"))
    if value is None:
        del stamp[key]
    else:
        stamp[key] = value
    path.write_text(json.dumps(stamp), encoding="utf-8")
    with pytest.raises(ValueError, match=f"{key} must be"):
        _meta(folder)


def test_build_stamp_lists_the_plan_figures(folder):
    """A plan item's figure is stamped with the images."""
    plan = json.loads((folder / "deck.json").read_text(encoding="utf-8"))
    plan["items"][0]["figure"] = {"file": "figures/gen.png"}
    (folder / "deck.json").write_text(json.dumps(plan), encoding="utf-8")
    stamp = json.loads(_stamp(folder).read_text(encoding="utf-8"))
    assert stamp["files"]["figures/gen.png"] == _sha(folder / "figures" / "gen.png")
    _meta(folder)
    _png(folder / "figures" / "gen.png", 601, 200)
    with pytest.raises(ValueError, match="figures/gen.png") as info:
        _meta(folder)
    assert "build.json" in str(info.value)


def test_metadata_needs_the_build_stamp(folder):
    with pytest.raises(ValueError, match="build.json"):
        _meta(folder)
    assert not (folder / "metadata.json").exists()


@pytest.mark.parametrize("name", STAMPED)
def test_file_changed_after_the_build_is_refused(folder, name):
    """Scenario: Build stamp (a file edited after ``deck`` is refused)."""
    _stamp(folder)
    path = folder / name
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match=re.escape(name)) as info:
        _meta(folder)
    assert "build.json" in str(info.value) and "deck again" in str(info.value)
    assert not (folder / "metadata.json").exists()


@pytest.mark.parametrize("change", ["drop", "extra", "not-hex"])
def test_stamp_file_list_must_match(folder, change):
    _stamp(folder)
    path = folder / "build.json"
    stamp = json.loads(path.read_text(encoding="utf-8"))
    if change == "drop":
        del stamp["files"]["deck/1-key.png"]
    elif change == "extra":
        stamp["files"]["deck/9-old.png"] = "0" * 64
    else:
        stamp["files"]["report.md"] = "ABC"
    path.write_text(json.dumps(stamp), encoding="utf-8")
    word = {"drop": "deck/1-key.png", "extra": "deck/9-old.png", "not-hex": "sha256"}
    with pytest.raises(ValueError, match="build.json") as info:
        _meta(folder)
    assert word[change] in str(info.value)


@pytest.mark.parametrize(
    "content",
    [b"", b"{", b"[]", b'{"schema_version": 2}', b'{"schema_version": 1}'],
    ids=["empty", "bad-json", "list", "schema-2", "no-files"],
)
def test_unreadable_stamp_is_refused(folder, content):
    (folder / "build.json").write_bytes(content)
    with pytest.raises(ValueError, match="build.json"):
        _meta(folder)


def test_stamp_of_another_schema_is_refused(folder):
    """A complete stamp with ``schema_version`` 2 is refused for its schema alone."""
    path = _stamp(folder)
    stamp = json.loads(path.read_text(encoding="utf-8"))
    stamp["schema_version"] = 2
    path.write_text(json.dumps(stamp), encoding="utf-8")
    with pytest.raises(ValueError, match="schema_version"):
        _meta(folder)


def test_tool_versions_come_from_the_stamp(folder):
    """Scenario: Build stamp (the versions recorded are the build's, not this run's)."""
    tools = _stamp_tools(node="v22.0.1", pptxgenjs="4.0.0")
    meta = _build(folder, tool_versions=tools)
    assert meta["tool_versions"] == tools


@pytest.mark.parametrize("key", ["text_font", "node", "pptxgenjs", "jszip"])
def test_not_installed_deck_tool_is_refused(folder, key):
    """A deck exists, so the tools that built it cannot be ``not installed`` (R13-I1)."""
    with pytest.raises(ValueError, match=f"{key}.*not installed"):
        _build(folder, tool_versions=_stamp_tools(**{key: "not installed"}))
    assert not (folder / "metadata.json").exists()


@pytest.mark.parametrize("change", ["drop", "extra", "not-a-string", "empty"])
def test_stamp_tool_versions_validated(folder, change):
    tools = _stamp_tools()
    if change == "drop":
        del tools["jszip"]
    elif change == "extra":
        tools["image-size"] = "1.1.1"
    elif change == "not-a-string":
        tools["node"] = 22
    else:
        tools["python"] = ""
    with pytest.raises(ValueError, match="tool_versions"):
        _build(folder, tool_versions=tools)


def test_helper_changed_after_the_build_is_refused(folder):
    """The helper state now must equal the stamp's: the deck was built by that helper."""
    _stamp(folder)
    later = {**DECK_STYLE, "commit": SHA_A}
    with pytest.raises(ValueError, match="deck_style") as info:
        _meta(folder, deck_style=later)
    assert "build.json" in str(info.value)
    assert not (folder / "metadata.json").exists()


OUTPUT_FILES = ("report.md", "deck.json", "make_deck.js", "report.pptx", *PLAN_IMAGES)


def test_outputs_hashed(folder):
    """Scenario: Outputs hashed (report, plan, script, deck and the plan's images)."""
    meta = _build(folder)
    assert meta["outputs"] == {
        name: {"sha256": _sha(folder / name)} for name in OUTPUT_FILES
    }
    assert all("\\" not in key for key in meta["outputs"])


@pytest.mark.parametrize("name", OUTPUT_FILES)
def test_each_output_is_required(folder, name):
    (folder / name).unlink()
    with pytest.raises(ValueError, match=re.escape(name)):
        _build(folder)


def test_plan_that_is_not_json_is_named(folder):
    (folder / "deck.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape("deck.json")):
        _build(folder)


def test_plan_image_outside_the_folder_is_refused(folder):
    plan = json.loads((folder / "deck.json").read_text(encoding="utf-8"))
    plan["items"][0]["key"]["image"] = "../outside.png"
    (folder / "deck.json").write_text(json.dumps(plan), encoding="utf-8")
    _png(
        folder.parent / "outside.png", 40, 300
    )  # it exists: only the path rule refuses it
    with pytest.raises(ValueError, match=re.escape("../outside.png")):
        _build(folder)


def _no_node(monkeypatch):
    real = shutil.which
    monkeypatch.setattr(
        wr.shutil,
        "which",
        lambda name, *a, **k: None if name == "node" else real(name, *a, **k),
    )


def _fake_node(tmp_path: Path, monkeypatch, version: str = "v22.17.1") -> None:
    """A ``node`` on PATH that prints ``version`` for ``--version``."""
    bin_dir = tmp_path / "fake-node-bin"
    bin_dir.mkdir()
    if sys.platform == "win32":
        (bin_dir / "node.cmd").write_text(
            f"@echo off\r\necho {version}\r\n", encoding="ascii"
        )
    else:
        script = bin_dir / "node"
        script.write_text(f"#!/bin/sh\necho {version}\n", encoding="ascii")
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])


def _helper_with_pptxgenjs(root: Path, version: str = "4.0.1") -> Path:
    """A helper whose node_modules holds pptxgenjs ``version`` and jszip 3.10.2."""
    helper = root / "deck-style"
    for name, number in (("pptxgenjs", version), ("jszip", "3.10.2")):
        write_file(
            helper,
            f"node_modules/{name}/package.json",
            json.dumps({"name": name, "version": number}).encode(),
        )
    return helper


def test_tool_versions_without_the_deck_tools(folder, monkeypatch, tmp_path):
    """Scenario: Tool versions (Calibri hidden, no node, no helper node_modules)."""
    _no_node(monkeypatch)
    helper = tmp_path / "bare-helper"
    helper.mkdir()
    versions = wr._tool_versions(helper)
    assert set(versions) == TOOL_KEYS
    assert versions["text_font"] == "not installed"
    assert versions["node"] == "not installed"
    assert versions["pptxgenjs"] == "not installed"
    assert versions["jszip"] == "not installed"
    assert re.fullmatch(r"\d+(\.\d+)+", versions["zlib"]), versions["zlib"]
    bare = wr._tool_versions()  # no helper
    assert bare["pptxgenjs"] == bare["jszip"] == "not installed"


def _stand_in_version() -> str:
    from fontTools.ttLib import TTFont
    from matplotlib import font_manager

    path = font_manager.findfont(
        font_manager.FontProperties(family=wr.REPORT_TEXT_FONT),
        fallback_to_default=False,
    )
    return TTFont(path)["name"].getName(5, 3, 1, 0x409).toUnicode()


def test_tool_versions_with_the_deck_tools(folder, monkeypatch, tmp_path, stand_in):
    """Scenario: Tool versions (stand-in font, fake node v22.17.1, pptxgenjs 4.0.1)."""
    _fake_node(tmp_path, monkeypatch)
    helper = _helper_with_pptxgenjs(tmp_path)
    versions = wr._tool_versions(helper)
    assert set(versions) == TOOL_KEYS
    assert versions["text_font"] == _stand_in_version()
    assert versions["text_font"].startswith("Version")
    assert versions["node"] == "v22.17.1"
    assert versions["pptxgenjs"] == "4.0.1"
    assert versions["jszip"] == "3.10.2"


@pytest.mark.parametrize("package", ["pptxgenjs", "jszip"])
@pytest.mark.parametrize("content", ["", "{", "[]", '{"version": 4}'])
def test_unreadable_pptxgenjs_package_is_not_installed(
    folder, tmp_path, content, package
):
    helper = _helper_with_pptxgenjs(tmp_path)
    write_file(helper, f"node_modules/{package}/package.json", content.encode())
    versions = wr._tool_versions(helper)
    assert versions[package] == "not installed"
    other = "jszip" if package == "pptxgenjs" else "pptxgenjs"
    assert versions[other] != "not installed"


def test_node_that_fails_is_not_installed(folder, monkeypatch, tmp_path):
    bin_dir = tmp_path / "failing-node"
    bin_dir.mkdir()
    if sys.platform == "win32":
        (bin_dir / "node.cmd").write_text(
            "@echo off\r\necho v1.0.0\r\nexit /b 3\r\n", encoding="ascii"
        )
    else:
        script = bin_dir / "node"
        script.write_text("#!/bin/sh\necho v1.0.0\nexit 3\n", encoding="ascii")
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    assert wr._tool_versions()["node"] == "not installed"


def test_node_that_times_out_is_not_installed(folder, monkeypatch):
    monkeypatch.setattr(wr.shutil, "which", lambda name, *a, **k: "/fake/node")
    real_run = subprocess.run

    def run(argv, *args, **kwargs):
        if argv and argv[0] == "/fake/node":
            assert kwargs.get("timeout") == 10
            raise subprocess.TimeoutExpired(argv, 10)
        return real_run(argv, *args, **kwargs)

    monkeypatch.setattr(wr.subprocess, "run", run)
    assert wr._tool_versions()["node"] == "not installed"


def test_text_font_resolving_to_another_file_is_not_installed(
    folder, monkeypatch, stand_in
):
    """A family that resolves to a file other than the expected one is not the text font."""
    monkeypatch.setattr(wr, "REPORT_TEXT_FONT_FILE", "calibri")
    assert wr._tool_versions()["text_font"] == "not installed"


def _sfnt(tables: list[tuple[bytes, bytes]]) -> bytes:
    """A minimal sfnt: the offset table, the table directory, then each table's bytes."""
    import struct

    header = struct.pack(">IHHHH", 0x00010000, len(tables), 0, 0, 0)
    offset = 12 + 16 * len(tables)
    directory, body = b"", b""
    for tag, data in tables:
        directory += struct.pack(">4sIII", tag, 0, offset + len(body), len(data))
        body += data
    return header + directory + body


def _name_table(records: list[tuple[int, int, int, int, bytes]]) -> bytes:
    import struct

    storage = 6 + 12 * len(records)
    head = struct.pack(">HHH", 0, len(records), storage)
    rows, strings = b"", b""
    for platform, encoding, language, name_id, data in records:
        rows += struct.pack(
            ">HHHHHH", platform, encoding, language, name_id, len(data), len(strings)
        )
        strings += data
    return head + rows + strings


@pytest.mark.parametrize("first", [True, False])
def test_name_records_read_from_the_font_bytes(first):
    """The name table is found wherever it sits in the table directory."""
    name = _name_table(
        [
            (3, 1, 0x409, 4, "Text".encode("utf-16-be")),
            (3, 1, 0x409, 5, "Version 9.1".encode("utf-16-be")),
        ]
    )
    other = (b"head", b"\0" * 54)
    tables = [(b"name", name), other] if first else [other, (b"name", name)]
    records = wr._name_records(_sfnt(tables))
    assert wr.font_version_string(records) == "Version 9.1"


def test_name_records_without_a_name_table():
    assert wr._name_records(_sfnt([(b"head", b"\0" * 54)])) == []


class _Record:
    def __init__(self, platform, encoding, language, name_id, data):
        self.platformID, self.platEncID, self.langID = platform, encoding, language
        self.nameID, self.string = name_id, data


def test_font_version_reads_the_mac_roman_record():
    """Scenario: Tool versions (a name table with only the (1, 0, 0, 5) record)."""
    records = [_Record(1, 0, 0, 5, "Version 6.23 é".encode("latin-1"))]
    assert wr.font_version_string(records) == "Version 6.23 é"


def test_font_version_prefers_the_windows_record():
    records = [
        _Record(1, 0, 0, 5, b"Version mac"),
        _Record(3, 1, 0x409, 5, "Version win".encode("utf-16-be")),
        _Record(3, 1, 0x409, 4, "Calibri".encode("utf-16-be")),
    ]
    assert wr.font_version_string(records) == "Version win"


@pytest.mark.parametrize(
    "records",
    [
        [],
        [_Record(3, 1, 0x409, 4, "Calibri".encode("utf-16-be"))],
        [_Record(3, 1, 0x407, 5, "Version de".encode("utf-16-be"))],
        [_Record(1, 0, 1, 5, b"Version other language")],
    ],
)
def test_font_version_without_a_record(records):
    assert wr.font_version_string(records) == "not installed"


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


_NO_FIGURE_ENTRY = {"item_title": "Lift", "reason": "literature correction"}


@pytest.mark.parametrize(
    ("no_figure", "named"),
    [
        ({"item_title": "Lift", "reason": "x"}, "no_figure: must be a list"),
        (["Lift"], "no_figure[0]: must be an object"),
        ([{"reason": "x"}], "no_figure[0].item_title"),
        ([{"item_title": 3, "reason": "x"}], "no_figure[0].item_title"),
        ([{"item_title": " ", "reason": "x"}], "no_figure[0].item_title"),
        ([{"item_title": "Lift"}], "no_figure[0]"),
        ([{"item_title": "Lift", "reason": None}], "no_figure[0]"),
        ([{"item_title": "Lift", "reason": ""}], "no_figure[0]"),
        ([_NO_FIGURE_ENTRY, _NO_FIGURE_ENTRY], "no_figure[1]"),
    ],
)
def test_malformed_no_figure_rejected(folder, no_figure, named):
    """A malformed ``no_figure`` raises a ValueError naming the entry."""
    spec = {**_spec(folder), "no_figure": no_figure}
    with pytest.raises(ValueError, match=re.escape(named)):
        _build(folder, spec)


@pytest.mark.parametrize(
    ("reason_key", "named"), [("reason", "reason"), ("item_title", "item_title")]
)
def test_malformed_no_figure_names_the_field(folder, reason_key, named):
    """A missing field is named in the message."""
    entry = dict(_NO_FIGURE_ENTRY)
    del entry[reason_key]
    with pytest.raises(ValueError, match=re.escape(f".{named}")):
        _build(folder, {**_spec(folder), "no_figure": [entry]})


def test_duplicate_no_figure_names_the_title(folder):
    """Two entries for one item name the item."""
    spec = {**_spec(folder), "no_figure": [_NO_FIGURE_ENTRY, _NO_FIGURE_ENTRY]}
    with pytest.raises(ValueError, match="'Lift'"):
        _build(folder, spec)


def test_no_figure_recorded(folder):
    """``no_figure`` is recorded as given, and as an empty list when SPEC omits it."""
    assert _build(folder)["no_figure"] == []
    meta = _build(folder, {**_spec(folder), "no_figure": [_NO_FIGURE_ENTRY]})
    assert meta["no_figure"] == [_NO_FIGURE_ENTRY]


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
    recorded = meta["tool_versions"]
    assert {key: recorded[key] for key in FIGURE_TOOL_KEYS} == _tool_versions()


# ---------------------------------------------------------------------------
# The deck helper's state and run copies (Report Provenance Metadata)
# ---------------------------------------------------------------------------


def _helper_repo(tmp_path, monkeypatch):
    repo = make_repo(
        tmp_path,
        monkeypatch,
        {
            ".gitignore": b"node_modules/\n",
            "deck-style/house_style.js": b"// helper\n",
            "deck-style/package-lock.json": b'{"lockfileVersion": 3}\n',
            "notes/other.md": b"note\n",
        },
        name="vault",
    )
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    # A later commit elsewhere, so "the last commit touching the folder" is not just HEAD.
    write_file(repo, "notes/other.md", b"note, edited\n")
    commit_all(repo, "notes only")
    return repo, repo / "deck-style"


def _last_helper_commit(repo):
    return git(repo, "log", "-1", "--format=%H", "--", "deck-style").decode().strip()


def test_helper_state(tmp_path, monkeypatch):
    """Scenario: Helper state (clean, edited, untracked file, ignored node_modules)."""
    repo, helper = _helper_repo(tmp_path, monkeypatch)
    last = _last_helper_commit(repo)
    assert last != git(repo, "rev-parse", "HEAD").decode().strip()
    lock_sha = _sha(helper / "package-lock.json")

    state = wr.deck_style_state(helper)
    assert state == {
        "path": "deck-style",
        "commit": last,
        "dirty": False,
        "package_lock_sha256": lock_sha,
    }

    original = (helper / "house_style.js").read_bytes()
    (helper / "house_style.js").write_bytes(b"// edited\n")
    assert wr.deck_style_state(helper)["dirty"] is True
    (helper / "house_style.js").write_bytes(original)

    write_file(helper, "draft.js", b"// new\n")
    assert wr.deck_style_state(helper)["dirty"] is True
    (helper / "draft.js").unlink()

    write_file(helper, "node_modules/pptxgenjs/package.json", b"{}")
    state = wr.deck_style_state(helper)
    assert state["dirty"] is False and state["commit"] == last


def test_untracked_helper_in_a_repo_with_commits(tmp_path, monkeypatch):
    repo, _ = _helper_repo(tmp_path, monkeypatch)
    other = repo / "tools" / "my-style"
    write_file(other, "house_style.js", b"// untracked\n")
    state = wr.deck_style_state(other)
    assert state == {
        "path": "tools/my-style",
        "commit": None,
        "dirty": True,
        "package_lock_sha256": None,
    }


def test_helper_in_an_unborn_repo(tmp_path, monkeypatch):
    repo = make_repo(
        tmp_path,
        monkeypatch,
        {"deck-style/house_style.js": b"// helper\n"},
        name="vault",
        commit=False,
    )
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    state = wr.deck_style_state(repo / "deck-style")
    assert state["commit"] is None and state["dirty"] is True


def test_helper_in_a_corrupt_repo_raises(tmp_path, monkeypatch):
    repo, helper = _helper_repo(tmp_path, monkeypatch)
    (repo / ".git").rename(repo / ".git-moved")  # git objects are read-only
    (repo / ".git").write_text("gitdir: nowhere-at-all\n", encoding="utf-8")
    with pytest.raises(RuntimeError):
        wr.deck_style_state(helper)


def test_helper_outside_any_repo_raises(tmp_path, monkeypatch):
    make_repo(tmp_path, monkeypatch, name="_isolation")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    helper = tmp_path / "loose" / "deck-style"
    helper.mkdir(parents=True)
    with pytest.raises(RuntimeError):
        wr.deck_style_state(helper)


@pytest.mark.parametrize(
    "change",
    [
        {"commit": "abc1234"},
        {"commit": "B" * 40},
        {"dirty": "false"},
        {"dirty": 0},
        {"commit": None, "dirty": False},
        {"package_lock_sha256": "abc"},
        {"path": ""},
        {"path": "C:\\vault\\deck-style"},
    ],
)
def test_helper_state_validated(folder, change):
    """Scenario: Helper state validated."""
    deck_style = {**DECK_STYLE, **change}
    with pytest.raises(ValueError, match="deck_style"):
        _build(folder, deck_style=deck_style)
    assert not (folder / "metadata.json").exists()


@pytest.mark.parametrize("missing", ["path", "commit", "dirty", "package_lock_sha256"])
def test_helper_state_field_missing(folder, missing):
    deck_style = {k: v for k, v in DECK_STYLE.items() if k != missing}
    with pytest.raises(ValueError, match="deck_style"):
        _build(folder, deck_style=deck_style)


@pytest.mark.parametrize("deck_style", [None, "deck-style", []])
def test_helper_state_not_an_object(folder, deck_style):
    _stamp(folder)
    with pytest.raises(ValueError, match="deck_style"):
        wr.build_metadata(
            folder,
            _spec(folder),
            now=NOW,
            repos=copy.deepcopy(REPOS),
            main_commit=SHA_A,
            deck_style=deck_style,
        )


def test_helper_state_untracked_is_accepted(folder):
    untracked = {
        **DECK_STYLE,
        "commit": None,
        "dirty": True,
        "package_lock_sha256": None,
    }
    meta = _build(folder, deck_style=untracked)
    assert meta["deck_style"] == untracked


def _run_copy_spec(folder, path="runs/a.json", digest=None):
    spec = _spec(folder)
    spec["references"][1]["sources"] = [
        {
            "repo": "run-copy",
            "path": path,
            "sha256": digest or _sha(folder / "runs" / "a.json"),
            "location": "gh-04:/data/runs/x/run_metadata.json",
        }
    ]
    return spec


def test_run_copy(folder):
    """Scenario: Run copy (a matching copy passes; the outputs keys use /)."""
    write_file(folder, "runs/a.json", b'{"run": "x"}\n')
    meta = _build(folder, _run_copy_spec(folder))
    source = meta["references"][1]["sources"][0]
    assert source["repo"] == "run-copy" and source["path"] == "runs/a.json"
    assert all("\\" not in key for key in meta["outputs"])
    assert "deck/1-key.png" in meta["outputs"]


@pytest.mark.parametrize(
    "case",
    [
        "edited",
        "missing",
        "../a.json",
        "runs/sub/a.json",
        "runs\\a.json",
        "absolute",
        "runs/",
        "runs/../a.json",
        "runs/a.json/x",
        "runs/a\\b.json",
    ],
)
def test_run_copy_rejected(folder, case):
    """Scenario: Run copy (edited, missing, or a path not directly under runs/)."""
    write_file(folder, "runs/a.json", b'{"run": "x"}\n')
    spec = _run_copy_spec(folder)
    source = spec["references"][1]["sources"][0]
    if case == "edited":
        write_file(folder, "runs/a.json", b'{"run": "edited"}\n')
    elif case == "missing":
        (folder / "runs" / "a.json").unlink()
    elif case == "absolute":
        source["path"] = str((folder / "runs" / "a.json").resolve())
    else:
        if case == "runs/sub/a.json":
            write_file(folder, "runs/sub/a.json", b'{"run": "x"}\n')
        if case == "runs/a\\b.json":
            # On Windows this path names runs/a/b.json: make that file exist, and the
            # literal name elsewhere, so only the backslash rule can refuse it.
            write_file(folder, "runs/a/b.json", b'{"run": "x"}\n')
            (folder / "runs" / "a\\b.json").write_bytes(b'{"run": "x"}\n')
        if case in ("../a.json", "runs/../a.json"):
            write_file(folder.parent, "a.json", b'{"run": "x"}\n')
            write_file(folder, "a.json", b'{"run": "x"}\n')
        source["path"] = case
    with pytest.raises(ValueError, match=re.escape("references[1]")):
        _build(folder, spec)
    assert not (folder / "metadata.json").exists()


@pytest.mark.parametrize("field", ["sha256", "location", "path"])
def test_run_copy_needs_its_fields(folder, field):
    write_file(folder, "runs/a.json", b'{"run": "x"}\n')
    spec = _run_copy_spec(folder)
    del spec["references"][1]["sources"][0][field]
    with pytest.raises(ValueError, match=re.escape("references[1]")):
        _build(folder, spec)


def test_run_copy_bad_sha_format(folder):
    write_file(folder, "runs/a.json", b'{"run": "x"}\n')
    with pytest.raises(ValueError, match=re.escape("references[1]")):
        _build(folder, _run_copy_spec(folder, digest="ABC"))


def test_run_copy_blank_location(folder):
    write_file(folder, "runs/a.json", b'{"run": "x"}\n')
    spec = _run_copy_spec(folder)
    spec["references"][1]["sources"][0]["location"] = "  "
    with pytest.raises(ValueError, match=re.escape("references[1]")):
        _build(folder, spec)


# ---------------------------------------------------------------------------
# Lazy imports
# ---------------------------------------------------------------------------


def test_import_is_lazy():
    """Importing either module loads no matplotlib and no time zone (task 4.4)."""
    code = (
        "import sys, zoneinfo\n"
        "def boom(*a, **k):\n"
        "    raise RuntimeError('ZoneInfo built at import')\n"
        "zoneinfo.ZoneInfo = boom\n"
        "import mosquito_cfd.weekly_report\n"
        "import mosquito_cfd.weekly_report_deck\n"
        "bad = [m for m in ('matplotlib', 'matplotlib.pyplot') if m in sys.modules]\n"
        "print(','.join(bad))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == ""
