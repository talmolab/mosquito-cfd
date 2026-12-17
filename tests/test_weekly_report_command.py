"""Structural guard for ``.claude/commands/weekly-report.md`` (OpenSpec ``add-weekly-report-command``).

The command is a prompt, not code: this test pins its text contract (spec requirement
"CI-Enforced Command Structure"), so a deleted, moved or negated gate, or a lost rule, fails CI.
It cannot check what the model does at runtime. These are covered only by this text pin and the
manual acceptance run:

- Vault Commit Gate step 8 ("Wrong committed set is not auto-repaired");
- "Failed deck check is revised, not committed";
- the recorded deck-check answer;
- "Deck handed to the user, not uploaded".

Each anchor is searched only inside its own section (from its ``## `` heading to the next ``## ``
line outside a fenced block), case-insensitively and whitespace-collapsed. Failures are
``AssertionError``s naming the heading or anchor, never ``KeyError``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from mosquito_cfd import weekly_report as wr

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMAND = REPO_ROOT / ".claude" / "commands" / "weekly-report.md"

HEADINGS = (
    "## Prerequisites",
    "## Content rules",
    "## Step 0: Confirm the meeting date and unrecorded runs",
    "## Step 1: Window and folder",
    "## Step 2: Collect",
    "## Step 3: Classify PRs",
    "## Step 4: Figures",
    "## Step 5: Draft the report",
    "## Step 6: Lint, deck and metadata",
    "## Step 7: Review gate",
    "## Step 8: Vault commit gate",
    "## Step 9: Port-issue gate",
)

ANCHORS: dict[str, tuple[str, ...]] = {
    "## Prerequisites": ("Calibri", "node", "PowerPoint", "deck-style"),
    "## Content rules": (
        "about 20 seconds",
        "no internal code names",
        "N seeds",
        "GCI",
        "grid uncertainty unknown",
        "realized dt",
        "would flip the conclusion",
        "never claims more",
        "reduced frequency k is not matched",
        "Anopheles coluzzii",
        "τ for phase",
        "λN for the penalty",
        "never φ for phase",
        "never α for the penalty",
        "30 words",
        "at most 70",
        "never drop the qualifier",
        "name the species measured",
        "defined in the item's `**Defined:**` line",
        "never shows `_` or `^` as text",
        "Every item has a figure",
        "Every symbol on a slide is defined in the item's `**Terms:**` line",
        "one full sentence that a CFD scientist outside this project can follow",
        "The Also line is for tooling, provenance, refactors and process",
        "only ASCII is allowed",
        "also appears, with the same sign, digits and exponent",
        "copied into lab-meeting decks without its notes",
    ),
    "## Step 0: Confirm the meeting date and unrecorded runs": (
        "Any cluster or GPU runs this week not recorded in a PR or issue? "
        "Give the run_metadata.json paths.",
    ),
    "## Step 1: Window and folder": ("--reports-dir",),
    "## Step 2: Collect": (
        "in_window",
        "mergedAt",
        "updatedAt",
        "createdAt",
        "closedAt",
        "committer date",
    ),
    "## Step 3: Classify PRs": ("gh api --paginate",),
    "## Step 4: Figures": (
        "save_report_figure",
        "lint_figure",
        "REPORT_UNITS",
        "frame phrase",
        "normalized by F_ref",
        "normalized by M_ref",
        "about the hinge",
        "reused_figure_is_current",
        "origin/main",
        "#202",
        "#203",
        "#207",
        "#208",
        "Provisional (unmerged PR #N):",
        "report_style()",
        "apply_report_ticks",
        "Step 3's file list",
        "no_figure",
    ),
    "## Step 5: Draft the report": ("**Defined:**", "**Terms:**", "result PRs"),
    "## Step 6: Lint, deck and metadata": ("scripts/weekly_report.py deck",),
    "## Step 7: Review gate": (
        "file:///",
        "slide-<n>.png",
        "scratch folder",
        "crowding",
        "Slide Show",
        "room between lines",
        "look like LaTeX",
        "open the PR",
        "speaker notes",
        "each click add one line",
        "outside the project",
        "lab-meeting deck",
        "figure's labels",
        "`no_figure` entry",
        "until the user has confirmed the deck check",
    ),
    "## Step 8: Vault commit gate": (
        "rev-parse --show-toplevel",
        "git diff --cached --quiet",
        "git branch --show-current",
        "git rev-parse HEAD",
        "repos.vault.commit",
        'git add -- "<folder>"',
        "git rm -r --cached --quiet",
        "rev-parse --show-prefix",
        "git diff --cached --name-only -z",
        "git check-ignore",
        'git commit -m "weekly-report: <date>"',
        "git show -z --name-only --format= HEAD",
        "git reset --soft HEAD~1",
        "git update-ref -d HEAD",
        "git rm -r --cached",
        "report.pptx",
        "deck.json",
        "make_deck.js",
        ".gitattributes",
        "deck check",
        "rebuilt and checked again",
        "deck_style_state",
        "deck-style:",
    ),
    "## Step 9: Port-issue gate": ("advances #N", "/new-feature", "drag `report.pptx`"),
}

GATE = "only after the user's explicit OK"
GATE_SECTIONS = ("## Step 8: Vault commit gate", "## Step 9: Port-issue gate")
# gh returns 30 items unless told otherwise, so every list call names its limit.
LIST_CALL = re.compile(r"gh (?:pr|issue) list\b")
GOOGLE = "never write to Google Docs or Google Drive"
RETIRED = (
    "report.html",
    "weekly_report.py render",
    "import markdown",
    "markdown>=",
    "STIX",
    "python-pptx",
    "**Symbols:**",
)
GOOGLE_TOOL = re.compile(r"mcp__\w*Google\w*")
NEVER_TOKENS = ("git add -A", "git push", "--amend", "--no-verify")
NEGATIONS = re.compile(r"\b(?:not|never|don't)\b")


def _norm(text: str) -> str:
    return " ".join(text.replace("’", "'").split()).lower()


def sections(doc: str) -> dict[str, str]:
    """Split ``doc`` at ``## `` lines outside fenced blocks."""
    found: dict[str, list[str]] = {}
    current = None
    fenced = False
    for line in doc.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if not fenced and line.startswith("## "):
            current = line.strip()
            found[current] = []
            continue
        if current is not None:
            found[current].append(line)
    return {key: "\n".join(lines) for key, lines in found.items()}


def _section(secs: dict[str, str], heading: str) -> str:
    if heading not in secs:
        raise AssertionError(f"missing heading {heading!r}")
    return secs[heading]


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.;])\s+|\n", text) if s.strip()]


def gate_present(text: str, anchor: str = GATE) -> bool:
    """Whether some sentence holds ``anchor`` with no negation before it."""
    target = _norm(anchor)
    for sentence in _sentences(text):
        norm = _norm(sentence)
        at = norm.find(target)
        if at >= 0 and not NEGATIONS.search(norm[:at]):
            return True
    return False


def _never_sentence(text: str) -> str | None:
    for sentence in _sentences(text):
        norm = _norm(sentence)
        if norm.startswith("never") and all(_norm(t) in norm for t in NEVER_TOKENS):
            return sentence
    return None


def check_document(doc: str) -> None:
    """Raise ``AssertionError`` naming the first broken part of the command contract."""
    secs = sections(doc)
    order = [h for h in secs if h in HEADINGS]
    for heading in HEADINGS:
        _section(secs, heading)
    if order != list(HEADINGS):
        raise AssertionError(f"headings out of order: {order}")
    if [h for h in secs if h not in HEADINGS]:
        raise AssertionError(
            f"unexpected '## ' headings: {[h for h in secs if h not in HEADINGS]}"
        )
    for heading, anchors in ANCHORS.items():
        text = _norm(_section(secs, heading))
        for anchor in anchors:
            if _norm(anchor) not in text:
                raise AssertionError(f"anchor {anchor!r} missing from {heading!r}")
    for heading in GATE_SECTIONS:
        if not gate_present(_section(secs, heading)):
            raise AssertionError(
                f"gate anchor {GATE!r} missing or negated in {heading!r}"
            )
    for heading in HEADINGS[: HEADINGS.index("## Step 8: Vault commit gate")]:
        if _norm(GATE) in _norm(_section(secs, heading)):
            raise AssertionError(
                f"gate anchor {GATE!r} must not be in {heading!r} (deck check first)"
            )
    for line in _section(secs, "## Step 2: Collect").splitlines():
        if LIST_CALL.search(line) and "--limit" not in line:
            raise AssertionError(f"a gh list call in Step 2 has no --limit: {line!r}")
    if _norm(GOOGLE) not in _norm(_section(secs, "## Step 9: Port-issue gate")):
        raise AssertionError(f"anchor {GOOGLE!r} missing from Step 9")
    for pattern in RETIRED:
        if _norm(pattern) in _norm(doc):
            raise AssertionError(f"retired {pattern!r} appears in the command file")
    tool = GOOGLE_TOOL.search(doc)
    if tool:
        raise AssertionError(f"the command names a Google tool: {tool.group(0)}")
    never = _never_sentence(_section(secs, "## Step 8: Vault commit gate"))
    if never is None:
        raise AssertionError("never-rule sentence missing from Step 8")
    rest = _norm(doc.replace(never, "", 1))
    for token in NEVER_TOKENS:
        if _norm(token) in rest:
            raise AssertionError(f"{token!r} appears outside the never-rule sentence")


# ---------------------------------------------------------------------------
# the real command file
# ---------------------------------------------------------------------------


def _doc() -> str:
    return COMMAND.read_text(encoding="utf-8")


def test_command_file_meets_the_contract():
    """Scenario: Rules present in the command (and every other pinned anchor)."""
    check_document(_doc())


def _worked_example(doc: str) -> str:
    content = _section(sections(doc), "## Content rules")
    match = re.search(r"```[^\n]*\n(.*?)\n```", content, re.DOTALL)
    assert match, "no fenced worked example in Content rules"
    return match.group(1)


def _example_spec(block: str) -> dict:
    title = next(
        line[4:].strip() for line in block.splitlines() if line.startswith("### ")
    )
    urls = re.findall(r"\]\(([^)\s]+)\)", block)
    assert urls, "the worked example links no PR"
    refs = [
        {"kind": "merged_pr", "item_title": title, "ref": u, "url": u} for u in urls
    ]
    no_figure = [{"item_title": title, "reason": "the example has no image file"}]
    return {
        "references": refs,
        "figures": [],
        "excluded_prs": [],
        "no_figure": no_figure,
    }


def _wrap(block: str) -> str:
    return f"## Example\n\n{block}\n\n## Next\n\n- x\n"


def test_worked_example_passes_the_lint():
    """Scenario: Worked example passes the lint."""
    block = _worked_example(_doc())
    assert "pull/231" in block
    assert wr.lint_report(_wrap(block), _example_spec(block)) == []


def test_example_without_its_plain_terms_line_fails():
    """Scenario: Example without its plain-terms line fails."""
    block = _worked_example(_doc())
    stripped = "\n".join(
        line
        for line in block.splitlines()
        if not line.startswith("**In plain terms:**")
    )
    title = next(line[4:] for line in block.splitlines() if line.startswith("### "))
    problems = wr.lint_report(_wrap(stripped), _example_spec(block))
    assert any(
        title in p and "'**In plain terms:**'" in p and "Result" in p for p in problems
    ), problems


def test_example_without_its_terms_line_fails():
    """Scenario: Example without its Terms line fails (its key holds math)."""
    block = _worked_example(_doc())
    assert "**Terms:**" in block
    stripped = "\n".join(
        line for line in block.splitlines() if not line.startswith("**Terms:**")
    )
    problems = wr.lint_report(_wrap(stripped), _example_spec(block))
    assert any(p.startswith("terms:") for p in problems), problems


def test_example_without_its_definition_fails():
    """Scenario: Example without its definition fails (the example states Re_P)."""
    block = _worked_example(_doc())
    assert "**Defined:**" in block
    stripped = "\n".join(
        line for line in block.splitlines() if not line.startswith("**Defined:**")
    )
    problems = wr.lint_report(_wrap(stripped), _example_spec(block))
    assert any("Defined" in p for p in problems), problems


def _maintainer_path(doc: str) -> str:
    step1 = _section(sections(doc), "## Step 1: Window and folder")
    match = re.search(r'--reports-dir\s+"([^"]+)"', step1)
    assert match, "Step 1 has no quoted --reports-dir example"
    return match.group(1)


def find_path_leaks(value: str, roots: list[Path]) -> list[Path]:
    """Files under ``roots`` whose text contains ``value``."""
    leaks = []
    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                if value in path.read_text(encoding="utf-8", errors="replace"):
                    leaks.append(path)
    return leaks


def test_maintainer_path_stays_out_of_code():
    """Requirement: Maintainer Path Stays Out of Code."""
    value = _maintainer_path(_doc())
    leaks = find_path_leaks(value, [REPO_ROOT / "src", REPO_ROOT / "scripts"])
    assert leaks == [], f"maintainer path {value!r} found in {leaks}"


def test_path_leak_fails(tmp_path):
    """Scenario: Path leak fails (the finder names the leaking file)."""
    value = _maintainer_path(_doc())
    leak = tmp_path / "scripts" / "x.py"
    leak.parent.mkdir()
    leak.write_text(f'DEFAULT = r"{value}"\n', encoding="utf-8")
    assert find_path_leaks(value, [tmp_path / "scripts"]) == [leak]


@pytest.mark.parametrize("name", ["check.ps1", "make.js", "run.sh", "notes"])
def test_path_leak_in_any_file_fails(tmp_path, name):
    """Every file under the roots is read, not only Python and Markdown."""
    value = _maintainer_path(_doc())
    leak = tmp_path / "scripts" / name
    leak.parent.mkdir()
    leak.write_text(f'$Dir = "{value}"\n', encoding="utf-8")
    assert find_path_leaks(value, [tmp_path / "scripts"]) == [leak]


# ---------------------------------------------------------------------------
# self-tests of the checker on synthetic documents
# ---------------------------------------------------------------------------


def _replace_in(doc: str, heading: str, old: str, new: str) -> str:
    secs = sections(doc)
    body = _section(secs, heading)
    assert old in body, f"{old!r} not in {heading}"
    return doc.replace(body, body.replace(old, new), 1)


STEP8_GATE_LINE = (
    "Commit only after the user's explicit OK on the shown report and deck, after the deck "
    "check."
)


def _step8_without_gate(doc: str) -> str:
    doc = _replace_in(
        doc,
        "## Step 8: Vault commit gate",
        STEP8_GATE_LINE,
        "Commit the report and deck, after the deck check.",
    )
    return _replace_in(
        doc,
        "## Step 8: Vault commit gate",
        "which runs only after the user's explicit OK",
        "which runs at once",
    )


def test_deleted_gate_fails():
    """Scenario: Deleted gate fails."""
    with pytest.raises(AssertionError, match=re.escape(GATE)):
        check_document(_step8_without_gate(_doc()))


def test_moved_gate_fails():
    """Scenario: Moved gate fails."""
    doc = _step8_without_gate(_doc())
    doc = _replace_in(
        doc,
        "## Step 7: Review gate",
        "Show the user",
        f"{STEP8_GATE_LINE}\nShow the user",
    )
    with pytest.raises(AssertionError, match=re.escape(GATE)):
        check_document(doc)


def test_negated_gate_fails():
    """Scenario: Negated gate fails."""
    doc = _step8_without_gate(_doc())
    doc = _replace_in(
        doc,
        "## Step 8: Vault commit gate",
        "Commit the report and deck, after the deck check.",
        "Do not commit only after the user's explicit OK, after the deck check.",
    )
    with pytest.raises(AssertionError, match=re.escape(GATE)):
        check_document(doc)


def test_push_outside_the_never_rule_fails():
    """Scenario: Push outside the never-rule fails."""
    doc = _replace_in(
        _doc(),
        "## Step 8: Vault commit gate",
        STEP8_GATE_LINE,
        f"{STEP8_GATE_LINE}\nThen `git push` the folder.",
    )
    with pytest.raises(AssertionError, match="git push"):
        check_document(doc)


def test_add_all_outside_the_never_rule_fails():
    """Scenario: Add-all outside the never-rule fails."""
    doc = _replace_in(
        _doc(),
        "## Step 5: Draft the report",
        "Write `report.md`",
        "Run `git add -A`. Write `report.md`",
    )
    with pytest.raises(AssertionError, match="git add -A"):
        check_document(doc)


def test_missing_heading_fails():
    """Scenario: Missing heading fails (AssertionError, not KeyError)."""
    doc = _doc().replace("## Step 4: Figures", "## Figures", 1)
    with pytest.raises(AssertionError, match=re.escape("## Step 4: Figures")):
        check_document(doc)


def test_deleted_deck_check_anchor_fails():
    """Scenario: Deleted deck-check anchor fails (Step 7 confirmation; Step 8 report.pptx)."""
    anchor = "until the user has confirmed the deck check"
    doc = _replace_in(_doc(), "## Step 7: Review gate", anchor, "once the user replies")
    with pytest.raises(AssertionError, match=re.escape(anchor)):
        check_document(doc)
    secs = sections(_doc())
    step8 = _section(secs, "## Step 8: Vault commit gate")
    doc = _doc().replace(step8, step8.replace("report.pptx", "the deck"), 1)
    with pytest.raises(AssertionError, match=re.escape("report.pptx")):
        check_document(doc)


@pytest.mark.parametrize(
    ("extra", "word"),
    [
        ("Open `report.html` too.", "report.html"),
        ("Run `uv run python scripts/weekly_report.py render <folder>`.", "render"),
        ("Upload with mcp__claude_ai_Google_Drive__create_file.", "Google"),
        ("Set the slides in STIX Two Text.", "STIX"),
        ("Install `python-pptx` first.", "python-pptx"),
        ("Add a `**Symbols:**` line.", "**Symbols:**"),
    ],
)
def test_retired_output_or_google_tool_fails(extra, word):
    """Scenario: Retired output or Google tool fails."""
    doc = _replace_in(
        _doc(),
        "## Step 5: Draft the report",
        "Write `report.md`",
        f"{extra} Write `report.md`",
    )
    with pytest.raises(AssertionError, match=re.escape(word)):
        check_document(doc)


def test_commit_gate_in_step_7_fails():
    """Scenario: Deck check comes before the commit OK (the commit gate is not in Step 7)."""
    doc = _replace_in(
        _doc(),
        "## Step 7: Review gate",
        "Show the user",
        f"{STEP8_GATE_LINE}\nShow the user",
    )
    with pytest.raises(AssertionError, match="Step 7"):
        check_document(doc)


@pytest.mark.parametrize(
    "heading",
    [
        "## Step 0: Confirm the meeting date and unrecorded runs",
        "## Step 5: Draft the report",
    ],
)
def test_commit_gate_before_the_deck_check_fails(heading):
    """Scenario: Deck check comes before the commit OK (the commit gate is in no earlier
    section)."""
    secs = sections(_doc())
    first = _section(secs, heading).splitlines()[1]
    doc = _replace_in(_doc(), heading, first, f"{STEP8_GATE_LINE}\n{first}")
    with pytest.raises(AssertionError, match=re.escape(heading)):
        check_document(doc)


@pytest.mark.parametrize(
    "call", ["gh pr list --state open", "gh issue list --state all"]
)
def test_list_call_without_a_limit_fails(call):
    """Scenario: every gh list call in Step 2 passes --limit (gh returns 30 by default)."""
    step = _section(sections(_doc()), "## Step 2: Collect")
    line = next(x for x in step.splitlines() if call in x)
    doc = _doc().replace(line, re.sub(r" --limit \d+", "", line))
    assert doc != _doc()
    with pytest.raises(AssertionError, match="--limit"):
        check_document(doc)


def test_never_rule_missing_fails():
    """The never-rule sentence itself is pinned."""
    doc = _doc().replace(
        "Never `git add -A`, `git push`, `--amend` or `--no-verify`.", "", 1
    )
    with pytest.raises(AssertionError, match="never-rule"):
        check_document(doc)


def test_heading_inside_a_fence_is_not_a_section():
    """A ``## `` line inside a fenced block does not start a section."""
    doc = "## A\n```\n## B\n```\ntext\n"
    assert list(sections(doc)) == ["## A"]
