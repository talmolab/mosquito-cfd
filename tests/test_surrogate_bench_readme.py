"""The fine README's bench section equals ``bench/summary.json`` and states its limits.

Spec: "The README quotes the scope"; tasks 11.1/11.2; design D8. The bench tables and the 2 × 2
reading are generated blocks (``tests/_bench_readme.py``) that must equal their rendering from the
committed ``summary.json``. The 2 × 2 subsection's hand-written prose may carry no digit (other than
"2 × 2" and issue numbers) and no number word, so every count in that subsection is generated.
The guards are also run on synthetic text, so each can fail.

These tests read the committed ``bench/``; ``SURROGATE_BENCH_DIR`` redirects only
``test_surrogate_bench_committed.py``.
"""

import json
import re
from pathlib import Path

import pytest
from _bench_readme import (
    BLOCKS,
    SUMMARY,
    begin,
    end,
    extract_block,
    render_all,
    strip_blocks,
)

from mosquito_cfd.surrogate_bench import BENCH_SCOPE
from mosquito_cfd.surrogate_bench.runner import ENTRIES

README = (
    Path(__file__).resolve().parents[1] / "examples" / "prelim_sweep_fine" / "README.md"
)

BENCH_HEADING = "## Comparison bench (F3a)"
TWO_BY_TWO_HEADING = "### Model size and phase harmonics (2 × 2)"

# In the 2 × 2 prose: "2 × 2" and issue references are the only digits allowed.
# "the/a 2 × 2" names the design; an issue number only as "(#N)" or a link "[#N](...)".
_ALLOWED_DIGITS = re.compile(r"\b(the|a) 2 × 2|\(#\d+\)|\[#\d+\]", re.IGNORECASE)
_DIGIT = re.compile(r"\d")
_NUMBER_WORD = re.compile(
    r"\b(zero|one|two|three|four|five|six|seven|eight|nine|ten|dozen|twice|half|single|"
    r"both|none|most|majority|pair|couple|few|several|many|minority|fewer|except|first|second|third|last)\b|\ball but\b|\bbut one\b",
    re.IGNORECASE,
)
# Entry labels, not counts: "one harmonic", "three harmonics", "three phase harmonics".
_ALLOWED_WORDS = re.compile(
    r"\bthree (phase )?harmonics\b|\bone harmonic\b", re.IGNORECASE
)

# Inline code that names an entry, a split or a metric is an identifier, never a count.
_IDENTIFIER = re.compile(
    r"`(?:"
    + "|".join(re.escape(e) for e in ENTRIES)
    + r"|interpolation|face:\w+=[\d.]+|control:\w+|rmse_frac_component_peak"
    + r"|per_seed_skill|faces_without_holdouts)`"
)

# Phrases the 2 × 2 subsection must carry (design D8's limits).
TWO_BY_TWO_REQUIRED = (
    "at least as well",
    "untuned",
    "conditional on",
    "does not separate width from depth",
    "without the labelled holdouts",
    "`rmse_frac_component_peak`",
    "descriptive",
)
TWO_BY_TWO_FORBIDDEN = re.compile(
    r"\bbeats?\b|\boutperform|\bhelp(s|ed)?\b|\baccounts? for\b", re.IGNORECASE
)

SHIPPED_MODEL_SENTENCE = (
    "The shipped surrogate is the `phase_harmonics = 1` model; the `h3` model in "
    "`surrogate_h3/` is an alternative, trained on the same 2-beat corpus."
)


def _readme() -> str:
    return README.read_text(encoding="utf-8")


def _flat(text: str) -> str:
    """Whitespace-normalised text with blockquote markers removed (the README wraps quotes)."""
    return " ".join(re.sub(r"^\s*>\s?", "", text, flags=re.M).split())


def _section(text: str, heading: str) -> str:
    """The text from ``heading`` to the next heading of the same or a higher level.

    Lines inside fenced code blocks are never headings (a ``# comment`` in a bash fence).
    """
    assert text.count(heading) == 1, f"{heading!r} found {text.count(heading)} times"
    level = len(heading) - len(heading.lstrip("#"))
    lines = text[text.index(heading) :].split("\n")
    out = [lines[0]]
    fenced = False
    for line in lines[1:]:
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(rf"#{{1,{level}}} ", line):
            break
        out.append(line)
    return "\n".join(out)


def check_blocks(readme: str, summary: dict) -> None:
    for name, body in render_all(summary).items():
        assert extract_block(readme, name) == body, (
            f"block {name!r} differs from summary.json"
        )


def check_two_by_two(readme: str) -> None:
    section = _section(readme, TWO_BY_TWO_HEADING)
    prose = strip_blocks(section)
    for name in BLOCKS:
        prose = prose.replace(begin(name), "").replace(end(name), "")
    flat = " ".join(prose.split())  # the README wraps lines mid-phrase
    for phrase in TWO_BY_TWO_REQUIRED:
        assert phrase in flat, f"the 2 × 2 subsection does not say {phrase!r}"
    # Inline code is an identifier (`mlp_w256d5`), never a count; fenced code is not prose.
    words = re.sub(r"```.*?```", "", prose, flags=re.S)
    words = _IDENTIFIER.sub("", words.replace(TWO_BY_TWO_HEADING, ""))
    words = _ALLOWED_WORDS.sub("", _ALLOWED_DIGITS.sub("", words))
    digit = _DIGIT.search(words)
    assert digit is None, (
        "a digit outside the generated blocks: "
        f"{words[max(0, digit.start() - 30) : digit.end() + 30]!r}"
    )
    word = _NUMBER_WORD.search(words)
    assert word is None, (
        f"a number word outside the generated blocks: {word.group(0)!r}"
    )
    hit = TWO_BY_TWO_FORBIDDEN.search(flat)
    assert hit is None, f"the 2 × 2 subsection says {hit.group(0)!r}"
    for name in ("contrasts", "reading"):
        assert begin(name) in section, f"the 2 × 2 subsection lacks the {name!r} block"


def check_bench_section(readme: str) -> None:
    section = _section(readme, BENCH_HEADING)
    assert BENCH_SCOPE in _flat(section), "BENCH_SCOPE is not quoted verbatim"
    assert "issues/173" in section, "the bench section does not link #173"
    assert TWO_BY_TWO_HEADING in section
    for name in BLOCKS:
        assert begin(name) in section and end(name) in section, name


def test_readme_quotes_the_scope_verbatim():
    """Spec: The README quotes the scope (whitespace-normalised, since the README wraps)."""
    assert BENCH_SCOPE in _flat(_readme())


def test_scope_guard_rejects_an_edited_quote():
    quoted = "> " + BENCH_SCOPE.replace(", a 3", ",\n> a 3")
    assert BENCH_SCOPE in _flat(quoted)
    assert BENCH_SCOPE not in _flat(quoted.replace("has not settled", "has settled"))


def test_readme_blocks_equal_the_committed_summary():
    check_blocks(_readme(), json.loads(SUMMARY.read_text(encoding="utf-8")))


def test_readme_two_by_two_states_its_limits():
    check_two_by_two(_readme())


def test_readme_bench_section_is_complete():
    check_bench_section(_readme())


def test_readme_states_which_model_is_shipped():
    text = _flat(_readme())
    assert SHIPPED_MODEL_SENTENCE in text
    assert "holdout-informed" in text


def test_readme_records_the_h3_twice_run_gate():
    """Spec scenario "The h3 binaries passed the twice-run gate": recorded in the README."""
    text = _flat(_readme())
    assert "training ran twice from one clean commit" in text
    assert "byte-identical" in text


# --- Each guard can fail -------------------------------------------------------------------


def _synthetic_two_by_two() -> str:
    return (
        f"{TWO_BY_TWO_HEADING}\n\nThe three harmonics entry is read from the 2 × 2 (#195). "
        "Its learning rate is untuned, so every reading is conditional on it; the 2 × 2 "
        "does not separate width from depth. Read without the labelled holdouts, on "
        "`rmse_frac_component_peak`; the interaction is descriptive. A sign result reads "
        "at least as well.\n\n"
        f"{begin('contrasts')}\n| a |\n| 0.5 |\n{end('contrasts')}\n\n"
        f"{begin('reading')}\n- higher on 4 of 5 seeds\n{end('reading')}\n\n"
        "```bash\n# a comment in a fence is not a heading\n```\n\nEnd.\n\n## Next\n"
    )


def test_two_by_two_guard_accepts_a_correct_subsection():
    check_two_by_two(_synthetic_two_by_two())


def test_two_by_two_guard_reads_past_a_fenced_comment():
    """A ``# comment`` inside a code fence is not a heading: prose after it is still read."""
    text = _synthetic_two_by_two().replace("End.", "On five faces.")
    with pytest.raises(AssertionError, match="number word"):
        check_two_by_two(text)


@pytest.mark.parametrize(
    "old, new, reason",
    [
        ("at least as well", "much better", "does not say"),
        ("untuned", "tuned", "does not say"),
        ("conditional on it", "independent of it", "does not say"),
        (
            "does not separate width from depth",
            "separates width and depth",
            "does not say",
        ),
        ("without the labelled holdouts", "on the holdouts", "does not say"),
        ("descriptive", "significant", "does not say"),
        (
            "reads at least as well",
            "reads at least as well; it beats it",
            "subsection says",
        ),
        (
            "reads at least as well",
            "reads at least as well; it helped",
            "subsection says",
        ),
        (
            "reads at least as well",
            "reads at least as well; size accounts for the gain",
            "subsection says",
        ),
        ("reads at least as well", "reads at least as well on 4 of 5 seeds", "a digit"),
        (
            "reads at least as well",
            "reads at least as well on four faces",
            "number word",
        ),
        ("reads at least as well", "reads at least as well by 0,5", "a digit"),
        ("reads at least as well", "reads at least as well by 12 %", "a digit"),
        ("reads at least as well", "reads at least as well (`4 of 5`)", "a digit"),
        (
            "reads at least as well",
            "reads at least as well (`seeds_4_of_5`)",
            "a digit",
        ),
        ("reads at least as well", "reads at least as well on #4 faces", "a digit"),
        ("reads at least as well", "reads at least as well on 2 × 2 faces", "a digit"),
        (
            "reads at least as well",
            "reads at least as well on all but a pair of seeds",
            "number word",
        ),
        (
            "reads at least as well",
            "reads at least as well on several faces",
            "number word",
        ),
        (
            "reads at least as well",
            "reads at least as well on zero faces",
            "number word",
        ),
        (
            "reads at least as well",
            "reads at least as well on many faces",
            "number word",
        ),
        (
            "reads at least as well",
            "reads at least as well on a minority of seeds",
            "number word",
        ),
        (
            "reads at least as well",
            "reads at least as well on every face except pitch",
            "number word",
        ),
        (
            "reads at least as well",
            "reads at least as well on the first and second seeds",
            "number word",
        ),
    ],
)
def test_two_by_two_guard_rejects_each_defect(old, new, reason):
    text = _synthetic_two_by_two()
    assert old in text, old
    with pytest.raises(AssertionError, match=reason):
        check_two_by_two(text.replace(old, new, 1))


def test_block_guard_rejects_an_edited_number():
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    blocks = render_all(summary)
    text = "\n".join(f"{begin(n)}\n{b}\n{end(n)}" for n, b in blocks.items())
    check_blocks(text, summary)
    digit = re.search(r"\d\.\d{3}(\d)", blocks["skill"])
    assert digit, "no 4-decimal number to perturb"
    last = digit.group(1)
    edited = blocks["skill"].replace(
        digit.group(0), digit.group(0)[:-1] + str((int(last) + 1) % 10), 1
    )
    with pytest.raises(AssertionError):
        check_blocks(text.replace(blocks["skill"], edited), summary)


def test_block_guard_rejects_an_edited_reading():
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    blocks = render_all(summary)
    text = "\n".join(f"{begin(n)}\n{b}\n{end(n)}" for n, b in blocks.items())
    assert "at least as well on every seed" in blocks["reading"]
    edited = text.replace("at least as well on every seed", "lower on every seed", 1)
    with pytest.raises(AssertionError):
        check_blocks(edited, summary)


@pytest.mark.parametrize(
    "diffs, phrase",
    [
        ([0.1, 0.2, 0.3, 0.4, 0.5], "at least as well on every seed"),
        ([-0.1, -0.2, -0.3, -0.4, -0.5], "lower on every seed"),
        ([0.0, 0.0, 0.0, 0.0, 0.0], "higher on 0 of 5 seeds"),
        ([0.0, 0.0, -1.0, -1.0, -1.0], "higher on 0 of 5 seeds"),
        ([0.1, 0.0, 0.1, 0.1, 0.1], "higher on 4 of 5 seeds"),
        ([0.1, float("nan"), 0.1, 0.1, 0.1], "not available (a seed is NaN)"),
    ],
)
def test_sign_phrase_reads_each_case(diffs, phrase):
    """A zero difference is neither "at least as well" nor "lower" (design D8)."""
    from _bench_readme import _sign_phrase

    assert _sign_phrase(diffs) == phrase


def test_reading_names_a_nan_face_apart():
    """A face whose interaction is NaN is named, never counted as excluding zero."""
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    face = next(r for r in summary["faces_without_holdouts"] if r["entry"] == "mlp_h3")
    face["skill"] = None
    reading = render_all(summary)["reading"]
    line = next(ln for ln in reading.splitlines() if ln.startswith("- **interaction"))
    assert f"not available (a seed is NaN) on `{face['split']}`" in line
    assert f"`{face['split']}`" not in line.split(";")[0]
    # The last contrast reads mlp_h3 too: the face is named as not available, not "scores".
    which = next(ln for ln in reading.splitlines() if ln.startswith("- **which"))
    assert f"`{face['split']}`: not available (a seed is NaN)" in which
    assert "scores not available" not in reading
