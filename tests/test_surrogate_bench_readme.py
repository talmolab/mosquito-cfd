"""The fine README's bench section equals ``bench/summary.json`` and states its limits.

Spec: "The README quotes the scope"; tasks 11.1/11.2; design D8. Every number in the bench section
sits in a generated block (``tests/_bench_readme.py``) that must equal its rendering from the
committed ``summary.json``; the 2 × 2 subsection's prose carries no decimal number, so every
number in it is checked. The guards are also run on synthetic text, so each can fail.
"""

import json
import re
from pathlib import Path

import pytest
from _bench_readme import BLOCKS, begin, end, extract_block, render_all

from mosquito_cfd.surrogate_bench import BENCH_SCOPE

REPO = Path(__file__).resolve().parents[1]
FINE = REPO / "examples" / "prelim_sweep_fine"
README = FINE / "README.md"
SUMMARY = FINE / "bench" / "summary.json"

BENCH_HEADING = "## Comparison bench (F3a)"
TWO_BY_TWO_HEADING = "### Model size and phase harmonics (2 × 2)"
_DECIMAL = re.compile(r"\d\.\d")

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
TWO_BY_TWO_FORBIDDEN = re.compile(r"\bbeats?\b|\boutperform", re.IGNORECASE)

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
    """The text from ``heading`` to the next heading of the same or a higher level."""
    assert text.count(heading) == 1, f"{heading!r} found {text.count(heading)} times"
    level = len(heading) - len(heading.lstrip("#"))
    start = text.index(heading)
    rest = text[start + len(heading) :]
    stop = re.search(rf"^#{{1,{level}}} ", rest, re.M)
    return heading + (rest[: stop.start()] if stop else rest)


def _strip_blocks(text: str) -> str:
    for name in BLOCKS:
        if begin(name) in text:
            text = text.replace(extract_block(text, name), "")
    return text


def check_blocks(readme: str, summary: dict) -> None:
    for name, body in render_all(summary).items():
        assert extract_block(readme, name) == body, (
            f"block {name!r} differs from summary.json"
        )


def check_two_by_two(readme: str) -> None:
    section = _section(readme, TWO_BY_TWO_HEADING)
    prose = _strip_blocks(section)
    assert not _DECIMAL.search(prose), (
        f"a decimal number outside the generated blocks: {_DECIMAL.search(prose)}"
    )
    for phrase in TWO_BY_TWO_REQUIRED:
        assert phrase in prose, f"the 2 × 2 subsection does not say {phrase!r}"
    hit = TWO_BY_TWO_FORBIDDEN.search(prose)
    assert hit is None, f"the 2 × 2 subsection says {hit.group(0)!r}"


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


# --- Each guard can fail -------------------------------------------------------------------


def _synthetic_two_by_two() -> str:
    return (
        f"{TWO_BY_TWO_HEADING}\n\nThe larger network does at least as well on every seed. "
        "Its learning rate is untuned, so every reading is conditional on it; the 2 × 2 "
        "does not separate width from depth. Read without the labelled holdouts, on "
        "`rmse_frac_component_peak`; the interaction is descriptive.\n\n"
        f"{begin('contrasts')}\n| a |\n| 0.5 |\n{end('contrasts')}\n\n## Next\n"
    )


def test_two_by_two_guard_accepts_a_correct_subsection():
    check_two_by_two(_synthetic_two_by_two())


@pytest.mark.parametrize(
    "old, new",
    [
        ("at least as well", "much better"),
        ("untuned", "tuned"),
        ("conditional on it", "independent of it"),
        ("does not separate width from depth", "separates width and depth"),
        ("without the labelled holdouts", "on the holdouts"),
        ("descriptive", "significant"),
        ("on every seed", "on every seed and beats it by 0.003"),
    ],
)
def test_two_by_two_guard_rejects_each_defect(old, new):
    text = _synthetic_two_by_two().replace(old, new)
    with pytest.raises(AssertionError):
        check_two_by_two(text)


def test_block_guard_rejects_an_edited_number():
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    blocks = render_all(summary)
    text = "\n".join(f"{begin(n)}\n{b}\n{end(n)}" for n, b in blocks.items())
    check_blocks(text, summary)
    digit = re.search(r"\d\.\d{3}(\d)", blocks["skill"])
    last = digit.group(1)
    edited = blocks["skill"].replace(
        digit.group(0), digit.group(0)[:-1] + str((int(last) + 1) % 10), 1
    )
    with pytest.raises(AssertionError):
        check_blocks(text.replace(blocks["skill"], edited), summary)
