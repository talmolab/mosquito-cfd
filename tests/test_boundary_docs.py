"""Guard the canonical boundary-model section and the retired term (change ``decide-boundary-model``).

Two spec scenarios:

- ``flapping-wing-boundary-model`` / "Canonical section and links": the boundaries of every
  flapping-wing deck are described once, in ``## Boundary model`` of
  ``docs/coordinate-convention.md``, and the linking documents point there instead of restating
  the values. The section's table is also checked against every tracked flapping-wing deck.
- ``coordinate-convention`` / "The retired term is absent from live docs, effective specs and
  tests": the old name for the y-periodic box (the pattern ``RETIRED`` below) is gone from every
  tracked text file, except the excluded paths and three decks that are exempt by name.

It also holds the checks of the decision: "The decision is recorded consistently", and the two
``coordinate-convention`` scenarios of the decided model ("The requirement, the section, the
report and the confirmation decks agree" and "Every deck is listed, a study deck, or uses the
decided box").

Only ``git ls-files`` touches git, which works in CI's shallow checkout. Untracked files are not
scanned until they are added.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import posixpath
import re
import subprocess
import time
from pathlib import Path

import pytest
from _spec_claims import effective_block, effective_text, requirement_blocks

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import boundary_pilot_report as rep

REPO_ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------------------------
# Retired-term guard
# ---------------------------------------------------------------------------------------------

#: The retired term, case-insensitive: "infinite", any run of whitespace, ASCII hyphen, the
#: Unicode dashes U+2010..U+2015 or underscores, then "span". This is the spec's class exactly;
#: spellings outside it (soft hyphen, U+2212, markdown emphasis between the words) are not
#: caught, as recorded in tasks.md.
RETIRED = re.compile(r"infinite[\s\-‐-―_]*span", re.IGNORECASE)

#: Pinned or identity-checked decks that keep the term. Never edited (see the spec delta).
EXEMPT_DECKS: frozenset[str] = frozenset(
    {
        "examples/flapping_wing/inputs.3d.validation",
        "examples/flapping_wing/inputs.3d.convergence_medium",
        "examples/flapping_wing/inputs.3d.convergence_fine",
    }
)

#: Excluded single files (paths as ``git ls-files`` prints them).
EXCLUDED_FILES: frozenset[str] = frozenset(
    {"docs/CHANGELOG.md", "tests/test_boundary_docs.py"}
)

#: Excluded trees. ``openspec/specs/`` is not dropped: it is replaced by the effective text.
EXCLUDED_PREFIXES: tuple[str, ...] = ("openspec/changes/", "openspec/specs/")

_REQUIREMENT = re.compile(r"^###\s+Requirement:", re.MULTILINE)


def is_excluded(path: str) -> bool:
    """True when the tracked ``path`` is not scanned as a file."""
    return (
        path in EXCLUDED_FILES
        or path in EXEMPT_DECKS
        or any(path.startswith(prefix) for prefix in EXCLUDED_PREFIXES)
    )


def read_text_or_none(path: Path) -> str | None:
    """The file's text; None for a binary file (one with a NUL byte).

    Raises:
        UnicodeDecodeError: a file without a NUL byte that is not strict UTF-8.
        OSError: the file is missing or cannot be read.
    """
    data = path.read_bytes()
    if b"\0" in data:
        return None
    return data.decode("utf-8", errors="strict")


def capabilities(specs_dir: Path, changes_dir: Path) -> list[str]:
    """Every capability with a live spec directory or a delta in an active change."""
    names = {p.name for p in specs_dir.iterdir() if p.is_dir()}
    for change in changes_dir.iterdir():
        if change.is_dir() and change.name != "archive" and (change / "specs").is_dir():
            names.update(p.name for p in (change / "specs").iterdir() if p.is_dir())
    return sorted(names)


def live_preamble(live: str) -> tuple[str, list[str]]:
    """A live spec's text before its first requirement, and its lines in no requirement block.

    The effective text holds only requirement blocks, so the preamble (title, Purpose) is scanned
    separately. A non-blank line in neither is returned, so no part of a live spec goes unscanned
    (the same coverage rule as ``tests/test_grid_anchor_claims.scan_specs``).
    """
    live = live.replace("\r\n", "\n")
    first = _REQUIREMENT.search(live)
    preamble = live[: first.start()] if first else live
    covered = set(preamble.split("\n"))
    for block in requirement_blocks(live).values():
        covered.update(block.split("\n"))
    uncovered = [ln for ln in live.split("\n") if ln.strip() and ln not in covered]
    return preamble, uncovered


def scan_targets(
    tracked: list[str],
    root: Path,
    *,
    specs_dir: Path,
    changes_dir: Path,
) -> tuple[list[tuple[str, str]], list[str]]:
    """``(label, text)`` for every scanned file and capability, and the files that failed.

    A scanned file that is missing, unreadable or not strict UTF-8 is an error, never a skip.
    Each capability's target is its effective text plus its live preamble.
    """
    targets: list[tuple[str, str]] = []
    errors: list[str] = []
    for rel in tracked:
        if is_excluded(rel):
            continue
        try:
            text = read_text_or_none(root / rel)
        except FileNotFoundError:
            errors.append(f"{rel}: tracked file is missing from disk")
            continue
        except UnicodeDecodeError:
            errors.append(f"{rel}: file is not UTF-8")
            continue
        except OSError as err:
            errors.append(f"{rel}: cannot be read ({type(err).__name__})")
            continue
        if text is not None:
            targets.append((rel, text))
    for cap in capabilities(specs_dir, changes_dir):
        live_path = specs_dir / cap / "spec.md"
        try:
            text = effective_text(cap, specs_dir=specs_dir, changes_dir=changes_dir)
            live = (
                live_path.read_text(encoding="utf-8") if live_path.is_file() else None
            )
        except (OSError, UnicodeDecodeError, ValueError, NotImplementedError) as err:
            errors.append(f"spec {cap}: cannot build the effective text ({err!r})")
            continue
        if live is not None:
            preamble, uncovered = live_preamble(live)
            errors.extend(
                f"spec {cap}: line outside the scan: {ln!r}" for ln in uncovered
            )
            text = f"{text}\n\n{preamble}"
        targets.append((f"effective spec: {cap}", text))
    return targets, errors


def retired_term_hits(targets: list[tuple[str, str]]) -> list[str]:
    """``label: match`` for each match of the retired term in ``targets``."""
    hits = []
    for label, text in targets:
        for match in RETIRED.finditer(text):
            hits.append(f"{label}: {match.group(0)!r}")
    return hits


def tracked_files() -> list[str]:
    """Every tracked path, as ``git ls-files -z`` prints it. Fails, never skips, without git."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "ls-files", "-z"],
            capture_output=True,
            check=True,
            env=env,
        ).stdout
        return [p for p in out.decode("utf-8").split("\0") if p]
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError) as exc:
        pytest.fail(f"cannot list tracked files with git: {exc!r}")


def _repo_scan() -> tuple[list[tuple[str, str]], list[str]]:
    return scan_targets(
        tracked_files(),
        REPO_ROOT,
        specs_dir=REPO_ROOT / "openspec" / "specs",
        changes_dir=REPO_ROOT / "openspec" / "changes",
    )


def _empty_spec_dirs(tmp_path: Path) -> dict[str, Path]:
    specs = tmp_path / "specs"
    changes = tmp_path / "changes"
    specs.mkdir()
    changes.mkdir()
    return {"specs_dir": specs, "changes_dir": changes}


def test_retired_term_absent_from_live_docs_effective_specs_and_tests():
    targets, errors = _repo_scan()
    assert errors == [], "files the guard could not scan:\n" + "\n".join(errors)
    hits = retired_term_hits(targets)
    assert hits == [], "retired term found:\n" + "\n".join(hits)


_LIVE_SPEC = re.compile(r"^openspec/specs/([^/]+)/spec\.md$")
_DELTA_SPEC = re.compile(r"^openspec/changes/([^/]+)/specs/([^/]+)/spec\.md$")


def test_every_capability_effective_spec_is_scanned():
    """The scanned capabilities are exactly those with a tracked live spec or active delta."""
    tracked = tracked_files()
    expected = set()
    for path in tracked:
        if m := _LIVE_SPEC.match(path):
            expected.add(m.group(1))
        elif (m := _DELTA_SPEC.match(path)) and m.group(1) != "archive":
            expected.add(m.group(2))
    targets, _ = _repo_scan()
    labels = [label for label, _ in targets]
    scanned = [
        label.removeprefix("effective spec: ")
        for label in labels
        if label.startswith("effective spec: ")
    ]
    assert sorted(scanned) == sorted(expected)
    assert (
        "flapping-wing-boundary-model" in scanned
    )  # added by this change until archive
    assert not any(label.startswith("openspec/specs/") for label in labels)


def _write_live_spec(specs: Path, body: str) -> None:
    (specs / "cap").mkdir()
    (specs / "cap" / "spec.md").write_text(body, encoding="utf-8")


_REQ_OLD = "### Requirement: Old\n\n{text}\n\n#### Scenario: S\n\n- x\n"


def test_effective_spec_replaces_the_live_text(tmp_path):
    """A live spec that keeps the term is caught unless an active delta replaces its block."""
    kw = _empty_spec_dirs(tmp_path)
    _write_live_spec(
        kw["specs_dir"],
        "# cap\n\n## Requirements\n\n" + _REQ_OLD.format(text="An infinite-span box."),
    )
    delta_dir = kw["changes_dir"] / "chg" / "specs" / "cap"
    delta_dir.mkdir(parents=True)
    delta = delta_dir / "spec.md"
    delta.write_text(
        "## ADDED Requirements\n\n### Requirement: New\n\nOther.\n", encoding="utf-8"
    )
    targets, errors = scan_targets([], tmp_path, **kw)
    assert errors == []
    assert retired_term_hits(targets) != []
    delta.write_text(
        "## MODIFIED Requirements\n\n" + _REQ_OLD.format(text="A y-periodic box."),
        encoding="utf-8",
    )
    targets, errors = scan_targets([], tmp_path, **kw)
    assert errors == []
    assert retired_term_hits(targets) == []


def test_live_spec_preamble_is_scanned(tmp_path):
    """The term in a live spec's Purpose (outside every requirement block) is caught."""
    kw = _empty_spec_dirs(tmp_path)
    _write_live_spec(
        kw["specs_dir"],
        "# cap\n\n## Purpose\n\nAn infinite-span box.\n\n## Requirements\n\n"
        + _REQ_OLD.format(text="Clean."),
    )
    targets, errors = scan_targets([], tmp_path, **kw)
    assert errors == []
    assert [h.split(":")[0] for h in retired_term_hits(targets)] == ["effective spec"]


def test_live_spec_line_outside_every_block_is_an_error(tmp_path):
    """A section after the requirements is in no block and not in the preamble: refused."""
    kw = _empty_spec_dirs(tmp_path)
    _write_live_spec(
        kw["specs_dir"],
        "# cap\n\n## Requirements\n\n"
        + _REQ_OLD.format(text="Clean.")
        + "\n## Notes\n\nA note.\n",
    )
    _, errors = scan_targets([], tmp_path, **kw)
    assert errors == [
        "spec cap: line outside the scan: '## Notes'",
        "spec cap: line outside the scan: 'A note.'",
    ]


def test_unreadable_spec_is_a_named_error(tmp_path):
    kw = _empty_spec_dirs(tmp_path)
    (kw["changes_dir"] / "chg" / "specs" / "cap").mkdir(parents=True)  # no spec.md
    targets, errors = scan_targets([], tmp_path, **kw)
    assert targets == []
    assert len(errors) == 1 and errors[0].startswith("spec cap: cannot build")


def test_capabilities_live_and_active_only(tmp_path):
    kw = _empty_spec_dirs(tmp_path)
    (kw["specs_dir"] / "a").mkdir()
    (kw["changes_dir"] / "archive" / "x" / "specs" / "b").mkdir(parents=True)
    (kw["changes_dir"] / "archive" / "specs" / "f").mkdir(parents=True)
    (kw["changes_dir"] / "c" / "specs" / "d").mkdir(parents=True)
    (kw["changes_dir"] / "e").mkdir()
    assert capabilities(kw["specs_dir"], kw["changes_dir"]) == ["a", "d"]


def test_live_preamble_reports_uncovered_lines():
    live = "# cap\n\n## Requirements\n\n### Requirement: A\n\nText.\n"
    assert live_preamble(live) == ("# cap\n\n## Requirements\n\n", [])
    preamble, uncovered = live_preamble("# cap\n")
    assert preamble == "# cap\n" and uncovered == []


@pytest.mark.parametrize(
    "spelling",
    [
        "infinite span",
        "Infinite-span",
        "INFINITE_SPAN",
        "infinitespan",
        "infinite‐span",
        "infinite – span",
        "infinite―span",
        "infinite\n  span",
        "infinite\t-_span",
    ],
)
def test_positive_control_temporary_file(tmp_path, spelling):
    """Every spelling the pattern covers is found in a scanned file."""
    (tmp_path / "doc.md").write_text(f"before {spelling} after\n", encoding="utf-8")
    targets, errors = scan_targets(["doc.md"], tmp_path, **_empty_spec_dirs(tmp_path))
    assert errors == []
    assert len(retired_term_hits(targets)) == 1


@pytest.mark.parametrize("deck", sorted(EXEMPT_DECKS))
def test_exempt_decks_keep_the_term_and_are_exempt_by_name(deck):
    """Each exempt deck is tracked and does contain the term, so its exemption is not an accident."""
    assert deck in tracked_files()
    assert is_excluded(deck)
    assert RETIRED.search((REPO_ROOT / deck).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("path", "excluded"),
    [
        ("openspec/changes/decide-boundary-model/proposal.md", True),
        ("openspec/changes/archive/x/spec.md", True),
        ("openspec/specs/coordinate-convention/spec.md", True),
        ("docs/CHANGELOG.md", True),
        ("tests/test_boundary_docs.py", True),
        ("examples/flapping_wing/inputs.3d.validation", True),
        ("examples/flapping_wing/inputs.3d.convergence_medium", True),
        ("examples/flapping_wing/inputs.3d.convergence_fine", True),
        ("docs/coordinate-convention.md", False),
        ("openspec/project.md", False),
        ("openspec/AGENTS.md", False),
        ("openspec/changes.md", False),
        ("docs/CHANGELOG.md.bak", False),
        ("examples/flapping_wing/CHANGELOG.md", False),
        ("examples/flapping_wing/inputs.3d.validation_v2", False),
        ("examples/flapping_wing/inputs.3d.production", False),
        ("examples/flapping_wing/RESULTS.md", False),
        ("tests/test_new_convention_deck_and_docs.py", False),
    ],
)
def test_exclusions_are_exact(path, excluded):
    assert is_excluded(path) is excluded


def test_binary_files_are_skipped_and_unreadable_files_fail(tmp_path):
    binary = tmp_path / "blob.bin"
    binary.write_bytes(b"infinite span\0\xff")
    assert read_text_or_none(binary) is None
    bad = tmp_path / "bad.txt"
    bad.write_bytes(b"infinite span \xff")
    with pytest.raises(UnicodeDecodeError):
        read_text_or_none(bad)
    (tmp_path / "adir").mkdir()
    kw = _empty_spec_dirs(tmp_path)
    targets, errors = scan_targets(
        ["blob.bin", "bad.txt", "gone.md", "adir"], tmp_path, **kw
    )
    assert targets == []
    assert errors[:2] == [
        "bad.txt: file is not UTF-8",
        "gone.md: tracked file is missing from disk",
    ]
    assert len(errors) == 3 and errors[2].startswith("adir: cannot be read (")


# ---------------------------------------------------------------------------------------------
# Canonical section and links
# ---------------------------------------------------------------------------------------------

CONVENTION = "docs/coordinate-convention.md"
SLUG = "boundary-model"

#: Documents that link to the section (paths relative to the repository root).
LINKING_DOCS: tuple[str, ...] = (
    "examples/flapping_wing/RESULTS.md",
    "examples/prelim_sweep/README.md",
    "examples/prelim_sweep_fine/README.md",
    "docs/aerodynamics_validation/roadmap.md",
    "openspec/project.md",
)

#: The roadmap's historical T2a row is the one place allowed to keep BC values.
HISTORICAL_BC_DOC = "docs/aerodynamics_validation/roadmap.md"
T2A_ROW_PREFIX = "| ✅ **T2a**"

_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LINK = re.compile(
    r"(?<!!)\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)"
)
_CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1")
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
#: Leading block-quote markers of a line.
_QUOTE = re.compile(r"^ {0,3}(?:> ?)+")
#: A table's delimiter row, stripped, with or without outer pipes; a rule (``---``) has
#: no pipe.
_DELIMITER_ROW = re.compile(r"\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?")
_BC_TRIPLE = re.compile(r"(?<![\d.])[0-4] [0-4] [0-4](?![\d.])")
_BC_WORDS = re.compile(r"outflow|slip[\s\-]wall", re.IGNORECASE)
_BC_KEYS = ("ns.lo_bc", "ns.hi_bc", "geometry.is_periodic")


def _unfenced(markdown: str) -> list[str | None]:
    """The lines of ``markdown``, with None for fence lines and lines inside fenced code.

    As in CommonMark, a fence closes only on a line of the same character, at least as long as
    the opening run, with nothing after it.
    """
    out: list[str | None] = []
    fence: str | None = None
    for line in markdown.splitlines():
        m = _FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)
            out.append(None)
        elif fence is not None:
            closing = re.fullmatch(r" {0,3}(`+|~+)\s*", line)
            if (
                closing
                and closing.group(1)[0] == fence[0]
                and len(closing.group(1)) >= len(fence)
            ):
                fence = None
            out.append(None)
        else:
            out.append(line)
    return out


def github_slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation dropped, spaces to hyphens."""
    text = re.sub(r"[`*]", "", heading).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def heading_slugs(markdown: str) -> list[str]:
    """Slugs of every ATX heading outside fenced code, with GitHub's ``-1`` suffix for repeats.

    Setext headings are not recognised; none of the guarded pages uses them.
    """
    seen: dict[str, int] = {}
    slugs = []
    for line in _unfenced(markdown):
        m = _HEADING.match(line) if line is not None else None
        if not m:
            continue
        base = github_slug(m.group(2))
        n = seen.get(base, 0)
        seen[base] = n + 1
        slugs.append(base if n == 0 else f"{base}-{n}")
    return slugs


def section(markdown: str, heading: str) -> str:
    """Text after the ``heading`` line, up to the next heading of the same or higher level.

    Fenced code is kept but never ends the section. Raises ValueError without the heading.
    """
    level = len(heading) - len(heading.lstrip("#"))
    raw = markdown.splitlines()
    plain = _unfenced(markdown)
    stripped = [None if ln is None else ln.rstrip() for ln in plain]
    try:
        start = stripped.index(heading)
    except ValueError:
        raise ValueError(f"{heading!r} not found outside fenced code") from None
    out = []
    for line, unfenced in zip(raw[start + 1 :], plain[start + 1 :], strict=True):
        m = _HEADING.match(unfenced) if unfenced is not None else None
        if m and len(m.group(1)) <= level:
            break
        out.append(line)
    return "\n".join(out)


def prose(markdown: str) -> str:
    """``markdown`` without fenced code, inline code spans and HTML comments."""
    text = _COMMENT.sub("", markdown)
    lines = [ln for ln in _unfenced(text) if ln is not None]
    return "\n".join(_CODE_SPAN.sub("", ln) for ln in lines)


def links_to(doc: str, markdown: str, target: str, slug: str) -> list[str]:
    """Relative links in ``markdown`` (from repo path ``doc``) that resolve to ``target#slug``.

    Links in code, in HTML comments and image links do not count.
    """
    found = []
    for href in _LINK.findall(prose(markdown)):
        if "://" in href or href.startswith(("/", "#", "mailto:")):
            continue
        path, _, fragment = href.partition("#")
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(doc), path))
        if resolved == target and fragment == slug:
            found.append(href)
    return found


def restated_bc(text: str) -> list[str]:
    """Every BC deck key, BC code triple (``2 0 4``) and BC word in ``text``.

    A tripwire: it may flag an unrelated digit triple, which should then be reworded.
    """
    keys = [k for k in _BC_KEYS if k in text]
    return keys + _BC_TRIPLE.findall(text) + _BC_WORDS.findall(text)


def has_table(body: str) -> bool:
    """True when any line of ``body`` is a markdown table row."""
    return any(line.lstrip().startswith("|") for line in body.splitlines())


def without_t2a_row(text: str) -> str:
    """The roadmap's text with its historical T2a row removed."""
    return "\n".join(
        ln for ln in text.splitlines() if not ln.startswith(T2A_ROW_PREFIX)
    )


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def test_boundary_model_section_is_canonical():
    page = _read(CONVENTION)
    assert "## Simulation deck mapping" not in page.splitlines()
    body = section(page, "## Boundary model")
    for token in ("2 0 4", "2 0 2", "0 1 0"):
        assert token in body, f"{token!r} missing from ## Boundary model"
    # Either still undecided, or (PR 2) a relative link to the decision record.
    decision = links_to(CONVENTION, body, "examples/boundary_pilot/DECISION.md", "")
    assert "undecided, #247/#248" in body or decision
    assert SLUG in heading_slugs(page)


@pytest.mark.parametrize("doc", LINKING_DOCS)
def test_linking_document_resolves_to_the_section(doc):
    hrefs = links_to(doc, _read(doc), CONVENTION, SLUG)
    assert hrefs, f"{doc} has no relative link to {CONVENTION}#{SLUG}"


@pytest.mark.parametrize("doc", LINKING_DOCS)
def test_linking_document_does_not_restate_bc_values(doc):
    text = _read(doc)
    if doc == HISTORICAL_BC_DOC:
        text = without_t2a_row(text)
    assert restated_bc(text) == []


def test_results_keeps_heading_without_bc_table():
    doc = "examples/flapping_wing/RESULTS.md"
    body = section(_read(doc), "### Boundary Conditions")
    assert not has_table(body)
    assert links_to(doc, body, CONVENTION, SLUG)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("z uses `2 0 4` here", ["2 0 4"]),
        ("ns.hi_bc = 2 0 2", ["ns.hi_bc", "2 0 2"]),
        ("set geometry.is_periodic", ["geometry.is_periodic"]),
        ("ns.lo_bc only", ["ns.lo_bc"]),
        ("| y | Periodic | z Pressure Outflow |", ["Outflow"]),
        ("z slip walls and a slip-wall", ["slip wall", "slip-wall"]),
        ("ratio 1.2 0 4 and 12 0 4 and 2 0 40", []),
        ("no values here", []),
    ],
)
def test_restated_bc_detects_keys_triples_and_words(text, found):
    assert restated_bc(text) == found


def test_without_t2a_row_drops_only_that_row():
    text = "| ✅ **T2a** | `2 0 4` |\n| ✅ **T2b** | outflow |\n"
    assert without_t2a_row(text) == "| ✅ **T2b** | outflow |"


def test_has_table():
    assert has_table("intro\n| a | b |\n|---|---|\n")
    assert has_table("  | indented |")
    assert not has_table("one sentence and a [link](x.md#y).")


def test_roadmap_link_is_in_the_t2a_row():
    doc = HISTORICAL_BC_DOC
    rows = [ln for ln in _read(doc).splitlines() if ln.startswith(T2A_ROW_PREFIX)]
    assert len(rows) == 1
    assert links_to(doc, rows[0], CONVENTION, SLUG)


def test_project_md_has_one_line_boundary_section():
    doc = "openspec/project.md"
    body = section(_read(doc), "## Flapping-wing boundary model")
    lines = [line for line in body.splitlines() if line.strip()]
    assert len(lines) == 1
    assert links_to(doc, lines[0], CONVENTION, SLUG)


@pytest.mark.parametrize(
    ("heading", "slug"),
    [
        ("Boundary model", "boundary-model"),
        ("Force and moment sign", "force-and-moment-sign"),
        ("`ns.lo_bc` values (x/y/z)", "nslo_bc-values-xyz"),
        ("Axes (wing reference frame)", "axes-wing-reference-frame"),
    ],
)
def test_github_slug(heading, slug):
    assert github_slug(heading) == slug


def test_section_keeps_subheadings_and_code_and_stops_at_same_level():
    page = "## A \nx\n### sub\ny\n```bash\n# comment\n```\nw\n## B\nz\n"
    body = section(page, "## A")
    assert "y" in body and "# comment" in body and "w" in body and "z" not in body
    with pytest.raises(ValueError):
        section(page, "## C")


def test_heading_slugs_dedupe_and_skip_fenced_code():
    page = (
        "# A\n\n## A\n\n```\n## Boundary model\n```\n\n~~~\n## X\n~~~\n\n  ### B c ##\n"
    )
    assert heading_slugs(page) == ["a", "a-1", "b-c"]


def test_link_resolution_rejects_wrong_targets():
    doc = "examples/prelim_sweep/README.md"
    href = "../../docs/coordinate-convention.md#boundary-model"
    for good in (
        f"[b]({href})",
        f"[`b`]({href})",
        f"[b]({href} 'title')",
        f'[b](<{href}> "title")',
    ):
        assert links_to(doc, good, CONVENTION, SLUG), good
    for bad in (
        "[b](../docs/coordinate-convention.md#boundary-model)",
        "[b](../../docs/coordinate-convention.md#boundary)",
        "[b](../../docs/coordinate-convention.md)",
        "[b](https://github.com/x/y/blob/main/docs/coordinate-convention.md#boundary-model)",
        "[b](/docs/coordinate-convention.md#boundary-model)",
        f"`[b]({href})`",
        f"```\n[b]({href})\n```",
        f"~~~\n[b]({href})\n~~~",
        f"<!-- [b]({href}) -->",
        f"![b]({href})",
    ):
        assert not links_to(doc, bad, CONVENTION, SLUG), bad


# ---------------------------------------------------------------------------------------------
# The section's table against the decks
# ---------------------------------------------------------------------------------------------

_TICKED = re.compile(r"`([^`]+)`")
_NUMBER = re.compile(r"-?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?")
_TABLE_HEADER = [
    "Deck family",
    "Decks",
    "Domain (`prob_lo` to `prob_hi`)",
    "`geometry.is_periodic`",
    "`ns.lo_bc` / `ns.hi_bc`",
    "Declared pivot (`hinge_y`, `hinge_z`)",
]
_SEPARATOR = re.compile(r"\|[\s:|\-]+\|")
_PIVOT = re.compile(
    r"(-?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?),\s*(-?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)"
)
#: A floor on the number of decks found, so a broken filter cannot pass by finding none
#: (72 when written: 3 demo, 28 + 27 corpus, 4 fine pilot, 8 settling, 2 older).
MIN_DECKS = 70


def _numbers(text: str) -> tuple[float, ...]:
    return tuple(float(x) for x in _NUMBER.findall(text))


def boundary_table(body: str) -> list[dict]:
    """The rows of the section's table: deck paths and the values each row states.

    Raises ValueError for a table whose header or row shape is not the expected one.
    """
    lines = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
    if not lines:
        raise ValueError("no table in the section")
    header = [c.strip() for c in lines[0].strip("|").split("|")]
    if header != _TABLE_HEADER:
        raise ValueError(f"unexpected table header: {header}")
    rows = []
    for line in lines[1:]:
        if _SEPARATOR.fullmatch(line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) != len(_TABLE_HEADER):
            raise ValueError(f"row with {len(cells)} cells: {line!r}")
        lo, hi = cells[2].split(" to ")
        bc_lo, bc_hi = _TICKED.findall(cells[4])
        pivot = _PIVOT.fullmatch(cells[5])
        if not pivot:
            raise ValueError(f"pivot cell is not 'y, z': {cells[5]!r}")
        rows.append(
            {
                "family": cells[0],
                "decks": _TICKED.findall(cells[1]),
                "geometry.prob_lo": _numbers(lo),
                "geometry.prob_hi": _numbers(hi),
                "geometry.is_periodic": _numbers(cells[3]),
                "ns.lo_bc": _numbers(bc_lo),
                "ns.hi_bc": _numbers(bc_hi),
                "pivot": (float(pivot.group(1)), float(pivot.group(2))),
            }
        )
    return rows


def deck_values(text: str) -> dict[str, tuple[float, ...]]:
    """The keys the table states, parsed from a deck (comments stripped)."""
    kv = deck_keys(text)
    keys = ("geometry.prob_lo", "geometry.prob_hi", "geometry.is_periodic")
    out = {k: _numbers(kv[k]) for k in (*keys, "ns.lo_bc", "ns.hi_bc")}
    out["pivot"] = (
        float(kv["particle_inputs.hinge_y"]),
        float(kv["particle_inputs.hinge_z"]),
    )
    return out


def flapping_wing_decks(tracked: list[str], read=None) -> list[str]:
    """Tracked hand-maintained flapping-wing decks under ``examples/``.

    Boundary-study decks (every ``STUDY_PATHS`` entry) are excluded: they need no row of the
    table. So are test fixtures outside ``examples/``, which are not run. ``read`` reads a path
    (the checkout by default), so synthetic decks can be injected.
    """
    read = _read if read is None else read
    decks = []
    for path in tracked:
        if not path.startswith("examples/") or any(
            _under(path, s) for s in STUDY_PATHS
        ):
            continue
        name = path.rsplit("/", 1)[-1]
        if "inputs.3d" not in name:
            continue
        text = read(path)
        if re.search(r"^\s*particle_inputs\.hinge_y\s*=", text, re.MULTILINE):
            decks.append(path)
    return decks


def row_for(deck: str, rows: list[dict]) -> dict:
    """The row whose most specific path (a file, or a directory ending in ``/``) names ``deck``."""
    best: list[tuple[int, dict]] = []
    for row in rows:
        for token in row["decks"]:
            if token == deck or (token.endswith("/") and deck.startswith(token)):
                best.append((len(token), row))
    if not best:
        raise LookupError(f"{deck}: no row of the boundary table names it")
    best.sort(key=lambda t: -t[0])
    if len(best) > 1 and best[0][0] == best[1][0] and best[0][1] is not best[1][1]:
        raise LookupError(f"{deck}: two rows name it equally")
    return best[0][1]


def test_boundary_table_matches_every_flapping_wing_deck():
    rows = boundary_table(section(_read(CONVENTION), "## Boundary model"))
    decks = flapping_wing_decks(tracked_files())
    assert len(decks) >= MIN_DECKS
    used: set[str] = set()
    for deck in decks:
        row = row_for(deck, rows)
        try:
            values = deck_values(_read(deck))
        except (KeyError, ValueError) as err:
            pytest.fail(f"{deck}: cannot read the boundary keys ({err!r})")
        stated = {k: row[k] for k in values}
        assert values == stated, f"{deck} disagrees with row {row['family']!r}"
        used.update(
            t
            for t in row["decks"]
            if t == deck or (t.endswith("/") and deck.startswith(t))
        )
    stale = [t for row in rows for t in row["decks"] if t not in used]
    assert stale == [], f"table paths that name no deck: {stale}"


def test_study_decks_need_no_table_row():
    """The table test skips every ``STUDY_PATHS`` deck, and only those (synthetic paths)."""
    deck = "particle_inputs.hinge_y = 0.\n"
    texts = {
        "examples/boundary_pilot/decks/inputs.3d.a": deck,
        "examples/production_settling/reference/inputs.3d.R_s55": deck,
        "examples/production_settling/reference/r3/inputs.3d.R3_s55": deck,
        "examples/production_settling/reference_x/inputs.3d.R_s55": deck,
        "examples/production_settling/reference.inputs.3d.a": deck,
        "examples/production_settling/decks/inputs.3d.P_s55": deck,
        "examples/boundary_pilot_2/inputs.3d.a": deck,
        "examples/production_settling/README.md": deck,
        "examples/production_settling/decks/inputs.3d.none": "amr.n_cell = 64 96 64\n",
        "tests/fixtures/inputs.3d.a": deck,
    }
    assert flapping_wing_decks(list(texts), read=texts.__getitem__) == [
        "examples/production_settling/reference_x/inputs.3d.R_s55",
        "examples/production_settling/reference.inputs.3d.a",
        "examples/production_settling/decks/inputs.3d.P_s55",
        "examples/boundary_pilot_2/inputs.3d.a",
    ]


_HEADER_LINE = "| " + " | ".join(_TABLE_HEADER) + " |"
_ROW = "| F | `a/` | 0 0 0 to 8 4 8 | `0 1 0` | `2 0 4` / `2 0 4` | 0.5, 4.0 |"


def test_boundary_table_parses_and_refuses_bad_shapes():
    rows = boundary_table(
        f"{_HEADER_LINE}\n| --- | :-- | --- | --- | --- | --- |\n{_ROW}\n"
    )
    assert rows == [
        {
            "family": "F",
            "decks": ["a/"],
            "geometry.prob_lo": (0.0, 0.0, 0.0),
            "geometry.prob_hi": (8.0, 4.0, 8.0),
            "geometry.is_periodic": (0.0, 1.0, 0.0),
            "ns.lo_bc": (2.0, 0.0, 4.0),
            "ns.hi_bc": (2.0, 0.0, 4.0),
            "pivot": (0.5, 4.0),
        }
    ]
    for bad in (
        "no table",
        _HEADER_LINE.replace("Deck family", "Family") + "\n" + _ROW,
        _HEADER_LINE + "\n" + _ROW.replace(" | 0.5, 4.0 |", " |"),
        _HEADER_LINE + "\n" + _ROW.replace("0.5, 4.0", "0.5, 4.0 (see #108)"),
        _HEADER_LINE + "\n" + _ROW.replace("0.5, 4.0", "0.5.1, 4.0"),
    ):
        with pytest.raises(ValueError):
            boundary_table(bad)


def test_deck_values_parse():
    deck = (
        "geometry.prob_lo = 0. 0. 0.  # lo\ngeometry.prob_hi = 8. 4. 8.\n"
        "geometry.is_periodic = 0 1 0\nns.lo_bc = 2 0 4\nns.hi_bc = 2 0 4\n"
        "  particle_inputs.hinge_y = 0.5\nparticle_inputs.hinge_z = 4.0e0\n"
    )
    assert deck_values(deck)["pivot"] == (0.5, 4.0)
    assert deck_values(deck)["geometry.prob_hi"] == (8.0, 4.0, 8.0)
    # Lines are read as ``deck_keys`` reads them: a form feed does not end a comment.
    assert deck_values(deck + "# y\x0cns.lo_bc = 1 1 1\n") == deck_values(deck)
    assert _numbers("1e-3 2.5E+1") == (0.001, 25.0)


def test_fences_close_only_on_a_matching_run():
    page = "````\n```\nhidden\n```\n````\nshown\n~~~\n```python\nhidden2\n~~~\nshown2\n"
    assert [ln for ln in _unfenced(page) if ln is not None] == ["shown", "shown2"]
    info = "```\n```python\nhidden3\n```\nshown3\n"
    assert [ln for ln in _unfenced(info) if ln is not None] == ["shown3"]


def test_row_for_prefers_the_most_specific_path():
    rows = [
        {"family": "dir", "decks": ["a/"]},
        {"family": "file", "decks": ["a/b.inputs.3d"]},
    ]
    assert row_for("a/b.inputs.3d", rows)["family"] == "file"
    assert row_for("a/c.inputs.3d", rows)["family"] == "dir"
    with pytest.raises(LookupError):
        row_for("z/c.inputs.3d", rows)
    with pytest.raises(LookupError):
        row_for("a/c", rows + [{"family": "dup", "decks": ["a/"]}])


# ---------------------------------------------------------------------------------------------
# The boundary decision is recorded (PR 2)
# ---------------------------------------------------------------------------------------------

DECISION = "examples/boundary_pilot/DECISION.md"
PILOT_REPORT = "examples/boundary_pilot/pilot_report.json"
PROJECT = "openspec/project.md"


def _pilot_report() -> dict:
    return json.loads(_read(PILOT_REPORT))


def test_the_decision_is_recorded_consistently():
    """Scenario: The decision is recorded consistently."""
    report = _pilot_report()
    assert report["outcome"] == "DECIDED"
    # DECISION.md: its generated block (choices, defaults by force and by moment, tables) is
    # exactly what the report renders to.
    assert rep.decision_region(_read(DECISION)) == rep.decision_block(report)
    box = rep.production_box_label(report["production_box"])
    body = section(_read(CONVENTION), "## Boundary model")
    assert links_to(CONVENTION, body, DECISION, ""), (
        "section has no link to DECISION.md"
    )
    assert box in body
    for axis, choice in report["choices"].items():
        assert f"{axis} `{choice}`" in body, (axis, choice)
    assert "undecided" not in body.lower()
    # project.md may not restate BC words (the z choice is `outflow_current`), so its one line
    # names the choices in BC-free words, and the box, and links to the record.
    line = section(_read(PROJECT), "## Flapping-wing boundary model")
    assert links_to(PROJECT, line, DECISION, ""), (
        "project.md has no link to DECISION.md"
    )
    assert box in line
    assert rep.choice_phrase(report["choices"]) in line
    for axis, options in rep.CHOICE_PHRASES.items():
        for option, phrase in options.items():
            if option != report["choices"][axis]:
                assert phrase not in line, (axis, option)
    assert "undecided" not in line.lower()


def test_choice_phrases_tell_every_option_apart_without_bc_words():
    assert set(rep.CHOICE_PHRASES) == {"y", "z", "x"}
    for axis, options in rep.CHOICE_PHRASES.items():
        assert set(options) == set(bp.AXIS_OPTIONS[axis]), axis
        phrases = list(options.values())
        for a in phrases:
            assert restated_bc(a) == [], a
            assert sum(a in b for b in phrases) == 1, a
    # The project.md check would see a flipped z choice.
    report = _pilot_report()
    flipped = dict(report["choices"], z="wall_current")
    assert rep.choice_phrase(flipped) not in _read(PROJECT)


def test_decision_block_states_choices_and_how_each_was_defaulted():
    report = _pilot_report()
    block = rep.decision_block(report)
    for axis, choice in report["choices"].items():
        assert f"{axis} = {choice} (not defaulted)" in block
    for by, text in (
        (["force"], "defaulted by force"),
        (["moment"], "defaulted by moment"),
        (["force", "moment"], "defaulted by force and by moment"),
    ):
        changed = copy.deepcopy(report)
        changed["defaulted"]["z"] = {"defaulted": True, "by": by}
        assert f"z = {report['choices']['z']} ({text})" in rep.decision_block(changed)


def test_decision_block_names_every_factor_box_and_statement():
    report = _pilot_report()
    block = rep.decision_block(report)
    for box in report["boxes"]:
        assert f"| `{box}` |" in block, box
    assert "Y_HALF − R" in block
    for key in ("corpus", "validation"):
        assert report["statements"][key]["data"] in block


def test_decision_block_refuses_an_undecided_report():
    report = _pilot_report()
    for outcome in ("CONTROL_FAILED", "REFERENCE_INADMISSIBLE"):
        with pytest.raises(ValueError, match=outcome):
            rep.decision_block(dict(report, outcome=outcome, production_box=None))
    # The outcome alone refuses, even with a production box left in the report.
    with pytest.raises(ValueError, match="UNDECIDED"):
        rep.decision_block(dict(report, outcome="UNDECIDED"))
    with pytest.raises(ValueError, match="no production box"):
        rep.decision_block(dict(report, production_box={}))


def test_write_decision_block_replaces_only_the_block(tmp_path):
    report = _pilot_report()
    block = rep.decision_block(report)
    stale = block.replace("tag = confirmed", "tag = STALE")
    path = tmp_path / "DECISION.md"
    path.write_bytes(f"head\n{stale}tail\n".encode())
    assert rep.write_decision_block(path, report) is True
    assert path.read_bytes().decode() == f"head\n{block}tail\n"
    assert rep.write_decision_block(path, report) is False


@pytest.mark.parametrize("ending", ["", " trailing text\n"])
def test_an_end_marker_that_does_not_end_its_line_is_refused(tmp_path, ending):
    report = _pilot_report()
    stale = rep.decision_block(report).replace("tag = confirmed", "tag = STALE")
    text = stale[: -len("\n")] + ending
    path = tmp_path / "DECISION.md"
    path.write_bytes(text.encode())
    with pytest.raises(ValueError, match="end its line"):
        rep.write_decision_block(path, report)
    assert path.read_bytes() == text.encode()


def test_the_decision_cli_refuses_cleanly(tmp_path, capsys):
    cli = _decision_cli()
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    (pilot / "pilot_report.json").write_text(_read(PILOT_REPORT), encoding="utf-8")
    code = cli.main(["decision", "--pilot-dir", str(pilot)])
    err = capsys.readouterr().err
    assert code == 1 and err.startswith("refused:") and "DECISION.md" in err
    report = dict(_pilot_report(), outcome="CONTROL_FAILED", production_box=None)
    (pilot / "pilot_report.json").write_text(json.dumps(report), encoding="utf-8")
    (pilot / "DECISION.md").write_text(_read(DECISION), encoding="utf-8")
    before = (pilot / "DECISION.md").read_bytes()
    for argv in (["decision"], ["decision", "--check"]):
        code = cli.main([*argv, "--pilot-dir", str(pilot)])
        err = capsys.readouterr().err
        assert code == 1 and "CONTROL_FAILED" in err, argv
    assert (pilot / "DECISION.md").read_bytes() == before
    (pilot / "pilot_report.json").write_text("[1, 2]", encoding="utf-8")
    code = cli.main(["decision", "--pilot-dir", str(pilot)])
    assert code == 1 and capsys.readouterr().err.startswith("refused:")
    # A DECIDED report with a missing entry names the entry.
    broken = {k: v for k, v in _pilot_report().items() if k != "tag"}
    (pilot / "pilot_report.json").write_text(json.dumps(broken), encoding="utf-8")
    code = cli.main(["decision", "--pilot-dir", str(pilot)])
    err = capsys.readouterr().err
    assert code == 1 and "the report has no 'tag' entry" in err


def _decision_cli():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_boundary_pilot_cli_docs", REPO_ROOT / "scripts" / "boundary_pilot.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: What DECISION.md must keep (spec "The boundary decision is recorded", and the user's scope
#: note of 2026-12-09), each as a literal the text has to contain.
DECISION_MUST_SAY = (
    "#192",
    "#204",
    "#220",
    "#142",
    "#40",
    "#219",
    "#211",
    "#166",
    "T2a, T4 and T3c",
    "Y_HALF − R",
    "coarse",
    "dx = 0.125",
    "256³",
    "512³",
    "4 beats",
    "One factor at a time",
    "Two kinematics only",
    "ε\\* = K · d1",
    "9d2ed8a8",
    "371bcfd0",
    "records/CONFIRM_s55.json",
    "records/CONFIRM_val.json",
    "`box` is `null`",
    "3 × the cells",
    "ran stably",
)


@pytest.mark.parametrize("phrase", DECISION_MUST_SAY)
def test_decision_md_keeps_its_required_statements(phrase):
    assert phrase in _read(DECISION)


def test_decision_block_marks_a_withheld_statement():
    report = _pilot_report()
    changed = copy.deepcopy(report)
    changed["statements"]["validation"]["withheld"] = True
    st = changed["statements"]["validation"]
    block = rep.decision_block(changed)
    assert f"for {st['data']}: withheld." in block
    assert f"for {st['data']}: {st['verdict']}." not in block


def test_a_hand_edit_of_the_decision_block_is_caught():
    report = _pilot_report()
    text = _read(DECISION)
    edited = text.replace("y = isolated", "y = periodic", 1)
    assert edited != text
    assert rep.decision_region(edited) != rep.decision_block(report)


@pytest.mark.parametrize(
    "text",
    [
        "no markers",
        f"{rep.DECISION_START}\nx\n",
        f"{rep.DECISION_START}\nx\n{rep.DECISION_END}\n{rep.DECISION_START}\n{rep.DECISION_END}",
        f"{rep.DECISION_END}\nx\n{rep.DECISION_START}",
    ],
)
def test_decision_region_needs_one_pair_of_markers(text):
    with pytest.raises(ValueError, match="marker"):
        rep.decision_region(text)


def test_production_box_label():
    box = {"prob_lo": [0, -4, 0], "prob_hi": [8, 8, 8], "n_cell": [64, 96, 64]}
    assert (
        rep.production_box_label(box)
        == "x [0, 8], y [-4, 8], z [0, 8], 64 × 96 × 64 cells at dx = 0.125"
    )
    # Spacings equal up to round-off are one spacing.
    tenths = {"prob_lo": [0, 0, 0], "prob_hi": [0.7, 1.1, 0.7], "n_cell": [7, 11, 7]}
    assert rep.production_box_label(tenths).endswith("7 × 11 × 7 cells at dx = 0.1")
    uneven = dict(box, n_cell=[64, 48, 64])
    assert rep.production_box_label(uneven).endswith(
        "64 × 48 × 64 cells at dx, dy, dz = 0.125, 0.25, 0.125"
    )


def test_decision_block_renders_a_box_without_distances_as_n_a():
    """An inadmissible box has no D: its cells say n/a instead of a number or a crash."""
    report = copy.deepcopy(_pilot_report())
    section = report["boxes"]["Y_PER"]["s55"]
    section.update(worst=None, D={})
    report["y_half_minus_r"]["s55"]["D"] = {"1": {c: None for c in bp.COEFFICIENTS}}
    report["boxes"]["Y_PER"]["val"]["D"] = {
        b: {c: None for c in row}
        for b, row in report["boxes"]["Y_PER"]["val"]["D"].items()
    }
    block = rep.decision_block(report)
    (s55_row,) = [
        r for r in block.splitlines() if r.startswith("| `Y_PER` |") and "| s55 |" in r
    ]
    assert s55_row.split(" | ")[4:6] == ["n/a", "n/a"]
    (val_row,) = [
        r for r in block.splitlines() if r.startswith("| `Y_PER` |") and "| val |" in r
    ]
    assert val_row.split(" | ")[5] == "n/a"
    assert "s55 inconclusive, worst n/a" in block


# ---------------------------------------------------------------------------------------------
# The decided boundary model in the coordinate-convention spec (task 8.3)
# ---------------------------------------------------------------------------------------------

CAPABILITY = "coordinate-convention"
DECIDED_REQ = "Decided boundary model"
NEW_DECK_REQ = "New flapping-wing decks use the decided box"
POINTING_REQ = "Wing geometry, kinematics, and deck are expressed in the new convention"
#: The sentence the section must contain (whitespace collapsed).
DECIDED_SENTENCE = (
    'New flapping-wing decks follow the requirement "Decided boundary model"'
)
MANIFEST = "examples/boundary_pilot/pilot_manifest.json"
CONFIRM_DECKS = (
    "examples/boundary_pilot/decks/inputs.3d.CONFIRM_s55",
    "examples/boundary_pilot/decks/inputs.3d.CONFIRM_val",
)

#: The keys of the ``boundary-decided`` block, with the number of values each takes.
BLOCK_ARITY: dict[str, int] = {
    "geometry.prob_lo": 3,
    "geometry.prob_hi": 3,
    "geometry.is_periodic": 3,
    "ns.lo_bc": 3,
    "ns.hi_bc": 3,
    "particle_inputs.x": 1,
    "particle_inputs.y": 1,
    "particle_inputs.z": 1,
    "particle_inputs.hinge_x": 1,
    "particle_inputs.hinge_y": 1,
    "particle_inputs.hinge_z": 1,
}
DECK_ARITY: dict[str, int] = {**BLOCK_ARITY, "amr.n_cell": 3}
#: Block key -> ``production_box`` key of the report.
REPORT_KEYS = {
    "geometry.prob_lo": "prob_lo",
    "geometry.prob_hi": "prob_hi",
    "geometry.is_periodic": "is_periodic",
    "ns.lo_bc": "lo_bc",
    "ns.hi_bc": "hi_bc",
}
HINGE_KEYS = tuple(f"particle_inputs.hinge_{a}" for a in "xyz")
PILOT_SPACING = 0.125
#: The production box's extents (``prob_hi`` minus ``prob_lo``), checked against the block.
PRODUCTION_EXTENT = (8.0, 12.0, 8.0)

_DECIDED_BLOCK = re.compile(
    r"^```boundary-decided[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL
)

#: Decks that predate the decision: path -> number of decks. The test's own copy of the table
#: in the requirement ``NEW_DECK_REQ``; the two are compared.
PRE_DECISION: dict[str, int] = {
    "examples/flapping_wing/inputs.3d.validation": 1,
    "examples/flapping_wing/inputs.3d.convergence_medium": 1,
    "examples/flapping_wing/inputs.3d.convergence_fine": 1,
    "examples/flapping_wing/inputs.3d.production": 1,
    "examples/flapping_wing/inputs.3d.validation_v2": 1,
    "examples/prelim_sweep/base_inputs.3d.validation": 1,
    "examples/prelim_sweep/inputs/": 27,
    "examples/prelim_sweep_fine/inputs/": 27,
    "examples/prelim_sweep_fine_pilot/base_inputs.3d.fine": 1,
    "examples/prelim_sweep_fine_pilot/inputs/": 3,
    "examples/settling_check/coarse/": 4,
    "examples/settling_check/fine/": 4,
}
#: The sha256 of the 72 listed deck paths, sorted, one per line (``listed_paths_sha256``).
PRE_DECISION_PATHS_SHA256 = (
    "f6e4ac22b5fda4567383a7b06ff5d35b45b9883ee7c9e2fdb00e1f94435ebccc"
)
#: Paths of boundary-study decks, which neither the rule for new decks nor the boundary-table
#: test checks (``deck_rule_failures`` and ``flapping_wing_decks`` read it when called).
STUDY_PATHS: tuple[str, ...] = (
    "examples/boundary_pilot/",
    "examples/production_settling/reference/",
)


def collapse(text: str) -> str:
    """``text`` with every run of whitespace as one space."""
    return " ".join(text.split())


def deck_keys(text: str) -> dict[str, str]:
    """Every ``key = value`` of a deck, comments stripped; a repeated key keeps its last value.

    One definition per line. Lines end only at ``\\n``, ``\\r\\n`` or ``\\r``, so another
    line-break character inside a comment does not start a new line. A leading BOM is dropped.
    """
    return dict(deck_definitions(text))


def deck_definitions(text: str) -> list[tuple[str, str]]:
    """Each ``key = value`` line of a deck in order, comments stripped, as ``deck_keys`` reads."""
    found = []
    for line in re.split(r"\r\n|\r|\n", text.removeprefix("\ufeff")):
        key, sep, value = line.split("#", 1)[0].partition("=")
        if sep:
            found.append((key.strip(), value.strip()))
    return found


def read_keys(
    kv: dict[str, str], arity: dict[str, int]
) -> tuple[dict[str, tuple[float, ...]], list[str]]:
    """The numeric values of the keys in ``arity``, and a problem line for each unreadable key."""
    values: dict[str, tuple[float, ...]] = {}
    problems: list[str] = []
    for key, n in arity.items():
        if key not in kv:
            problems.append(f"{key}: missing")
            continue
        tokens = kv[key].split()
        if len(tokens) != n:
            problems.append(f"{key}: {len(tokens)} values, expected {n}")
            continue
        try:
            values[key] = tuple(float(t) for t in tokens)
        except ValueError:
            problems.append(f"{key}: not a number")
    return values, problems


def decided_block(requirement: str) -> str:
    """The body of the one fenced ``boundary-decided`` block of ``requirement``."""
    found = _DECIDED_BLOCK.findall(requirement)
    if len(found) != 1:
        raise ValueError(f"{len(found)} boundary-decided blocks, expected one")
    return found[0]


def decided_model_failures(
    requirement: str,
    section_body: str,
    report: dict,
    manifest: dict,
    decks: dict[str, str],
) -> list[str]:
    """Each disagreement between the sources of the decided model, as ``source: key``."""
    failures: list[str] = []
    block_text = decided_block(requirement)
    block, problems = read_keys(deck_keys(block_text), BLOCK_ARITY)
    failures += [f"block: {p}" for p in problems]
    set_keys = [key for key, _ in deck_definitions(block_text)]
    for key in BLOCK_ARITY:
        n = set_keys.count(key)
        if n > 1:
            failures.append(f"block: {key}: set {n} times")
    box = report["production_box"]
    n_cell = tuple(float(n) for n in box["n_cell"])
    for name, text in decks.items():
        values, problems = read_keys(deck_keys(text), DECK_ARITY)
        failures += [f"{name}: {p}" for p in problems]
        for key in BLOCK_ARITY:
            if key in values and key in block and values[key] != block[key]:
                failures.append(f"{name}: {key}")
        if "amr.n_cell" in values and values["amr.n_cell"] != n_cell:
            failures.append(f"{name}: amr.n_cell")
    for key, report_key in REPORT_KEYS.items():
        if key in block and block[key] != tuple(float(v) for v in box[report_key]):
            failures.append(f"report: {report_key}")
    if "geometry.prob_lo" in block and "geometry.prob_hi" in block:
        lo, hi = block["geometry.prob_lo"], block["geometry.prob_hi"]
        if any((hi[i] - lo[i]) / n_cell[i] != PILOT_SPACING for i in range(3)):
            failures.append("report: spacing")
    if all(k in block for k in HINGE_KEYS):
        hinge = tuple(block[k][0] for k in HINGE_KEYS)
        if hinge != tuple(float(v) for v in manifest["hinge"]):
            failures.append("manifest: hinge")
    prose = collapse(requirement)
    if f"outcome is `{report['outcome']}`" not in prose:
        failures.append("requirement: outcome")
    if f"the tag `{report['tag']}`" not in prose:
        failures.append("requirement: tag")
    for axis in ("y", "z", "x"):
        choice = re.escape(f"{axis} `{report['choices'][axis]}`")
        if not re.search(rf"(?<!\w){choice}", prose):
            failures.append(f"requirement: choice {axis}")
    label = rep.production_box_label(box)
    if label not in prose:
        failures.append("requirement: box label")
    body = collapse(narrative(section_body))
    if label not in body:
        failures.append("section: box label")
    periodic = " ".join(str(v) for v in box["is_periodic"])
    if f"`geometry.is_periodic = {periodic}`" not in body:
        failures.append("section: is_periodic stated")
    codes = {" ".join(str(v) for v in box[k]) for k in ("lo_bc", "hi_bc")}
    if any(f"`{c}`" not in body for c in codes):
        failures.append("section: codes stated")
    if DECIDED_SENTENCE not in body:
        failures.append("section: sentence")
    return failures


def is_flapping_wing_deck(path: str, text: str) -> bool:
    """A file under ``examples/`` named ``*inputs.3d*`` that sets ``geometry_type = 4``."""
    if not path.startswith("examples/") or "inputs.3d" not in path.rsplit("/", 1)[-1]:
        return False
    tokens = deck_keys(text).get("particle_inputs.geometry_type", "").split()
    try:
        return len(tokens) == 1 and float(tokens[0]) == 4
    except ValueError:
        return False


def _under(path: str, entry: str) -> bool:
    return path == entry or (entry.endswith("/") and path.startswith(entry))


def deck_rule_failures(
    tracked: list[str],
    read,
    block: dict[str, tuple[float, ...]],
    listed: dict[str, int] | None = None,
    study: tuple[str, ...] | None = None,
) -> tuple[list[str], dict[str, int]]:
    """Failures of the rule for every flapping-wing deck, and the decks found per listed path.

    A deck under a ``study`` path is not checked. A deck under a ``listed`` path is counted, and
    each count must equal the listed one; with the default list, the set of those paths must also
    equal the pinned one. Every other deck must set the block's keys to the
    block's values and have cubic cells on the production box (``amr.n_cell`` = 8k 12k 8k).
    """
    pinned = PRE_DECISION_PATHS_SHA256 if listed is None else None
    listed = PRE_DECISION if listed is None else listed
    study = STUDY_PATHS if study is None else study
    failures: list[str] = []
    counts = dict.fromkeys(listed, 0)
    found: list[str] = []
    for path in tracked:
        if any(_under(path, s) for s in study):
            continue
        if (
            not path.startswith("examples/")
            or "inputs.3d" not in path.rsplit("/", 1)[-1]
        ):
            continue
        text = read(path)
        if not is_flapping_wing_deck(path, text):
            continue
        entries = [e for e in listed if _under(path, e)]
        if entries:
            for entry in entries:
                counts[entry] += 1
            found.append(path)
            continue
        values, problems = read_keys(deck_keys(text), DECK_ARITY)
        failures += [f"{path}: {p}" for p in problems]
        for key in BLOCK_ARITY:
            if key in values and values[key] != block[key]:
                failures.append(f"{path}: {key}")
        if "amr.n_cell" in values:
            # Whole numbers written in ASCII digits only, so the comparison is exact.
            tokens = deck_keys(text)["amr.n_cell"].split()
            extent = tuple(int(e) for e in PRODUCTION_EXTENT)
            cubic = all(re.fullmatch(r"[0-9]+", t) for t in tokens)
            if cubic:
                cells = tuple(int(t) for t in tokens)
                k = cells[0] // extent[0]
                cubic = k >= 1 and cells == tuple(e * k for e in extent)
            if not cubic:
                failures.append(f"{path}: amr.n_cell: not cubic on the production box")
    for entry, count in listed.items():
        if counts[entry] != count:
            failures.append(f"{entry}: {counts[entry]} decks, listed {count}")
    if pinned is not None and listed_paths_sha256(found) != pinned:
        failures.append("listed decks: the paths differ from the pinned set")
    return failures, counts


def path_table(requirement: str, second: str) -> dict[str, str]:
    """The rows of the requirement's table headed ``| path | <second> |``: path -> cell."""
    lines = [ln.strip() for ln in requirement.splitlines()]
    header = f"| path | {second} |"
    if lines.count(header) != 1:
        raise ValueError(f"{lines.count(header)} tables headed {header!r}")
    rows: dict[str, str] = {}
    for line in lines[lines.index(header) + 1 :]:
        if not line.startswith("|"):
            break
        if _SEPARATOR.fullmatch(line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        (path,) = _TICKED.findall(cells[0])
        if len(cells) != 2 or path in rows:
            raise ValueError(f"bad row: {line!r}")
        rows[path] = cells[1]
    return rows


def narrative(markdown: str) -> str:
    """``markdown`` without code blocks, HTML comments and tables (code spans kept).

    Fenced code is dropped first, so a quoted fence line inside a fence stays code. Quote
    markers are removed next, so a quoted fence or table row is dropped like any other.
    Then, in this order: fenced code again; HTML comments, and everything after a ``<!--`` that is
    never closed; each run of lines up to a blank line that holds a table's delimiter row
    (``---|---``), which is how a table without leading pipes is recognised; and lines that
    start with ``|`` or are indented by a tab or four spaces.
    """
    outer = "\n".join(ln for ln in _unfenced(markdown) if ln is not None)
    unquoted = "\n".join(_QUOTE.sub("", ln) for ln in outer.split("\n"))
    text = "\n".join(ln for ln in _unfenced(unquoted) if ln is not None)
    text = re.sub(r"<!--.*\Z", "", _COMMENT.sub("", text), flags=re.DOTALL)
    kept = []
    for run in re.split(r"\n(?:[ \t]*\n)+", text):
        lines = run.split("\n")
        if any("|" in ln and _DELIMITER_ROW.fullmatch(ln.strip()) for ln in lines):
            continue
        kept.append(
            "\n".join(
                ln
                for ln in lines
                if not (ln.lstrip().startswith("|") or re.match(r" {4}| *\t", ln))
            )
        )
    return "\n\n".join(kept)


def listed_paths_sha256(paths: list[str]) -> str:
    """The sha256 of the sorted ``paths``, one per line."""
    text = "".join(f"{path}\n" for path in sorted(paths))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_named(path: str, read=None) -> str:
    """A deck's text; an unreadable deck fails the test with its path."""
    try:
        return (_read if read is None else read)(path)
    except (OSError, UnicodeDecodeError) as err:
        pytest.fail(f"{path}: cannot be read ({err!r})")


def _decided_sources() -> dict:
    return {
        "requirement": effective_block(CAPABILITY, DECIDED_REQ),
        "section_body": section(_read(CONVENTION), "## Boundary model"),
        "report": _pilot_report(),
        "manifest": json.loads(_read(MANIFEST)),
        "decks": {d.rsplit(".", 1)[-1]: _read(d) for d in CONFIRM_DECKS},
    }


def _block_values() -> dict[str, tuple[float, ...]]:
    values, problems = read_keys(
        deck_keys(decided_block(effective_block(CAPABILITY, DECIDED_REQ))),
        BLOCK_ARITY,
    )
    assert problems == []
    return values


def test_the_requirement_section_report_and_confirmation_decks_agree():
    """Scenario: The requirement, the section, the report and the confirmation decks agree."""
    sources = _decided_sources()
    assert set(sources["decks"]) == {"CONFIRM_s55", "CONFIRM_val"}
    assert decided_model_failures(**sources) == []
    # The MODIFIED requirement points to this one, which exists in the effective spec.
    assert f'"{DECIDED_REQ}"' in collapse(effective_block(CAPABILITY, POINTING_REQ))
    assert set(deck_keys(decided_block(sources["requirement"]))) == set(BLOCK_ARITY)


_PRODUCTION_ROW = (
    "| New corpus | `examples/new_corpus/inputs/` | 0 -4 0 to 8 8 8 | `0 0 0` "
    "| `2 2 2` / `2 2 2` | 0.5, 4.0 |"
)


def _with_row(body: str) -> str:
    """``body`` with a production-box row added to the section's table."""
    lines = body.splitlines()
    last = max(i for i, ln in enumerate(lines) if ln.startswith("|"))
    lines.insert(last + 1, _PRODUCTION_ROW)
    return "\n".join(lines)


def test_narrative_drops_tables_fences_and_comments():
    text = "a `2 2 2`\n| `2 2 2` |\n```\nb\n```\n<!-- c\nd -->\n  | e |\nf\n"
    assert narrative(text).split() == ["a", "`2", "2", "2`", "f"]
    for hidden in (
        "h | i\n---|---\nj | KEPT",  # a table without leading pipes
        "h | i\n:--|--:\nj | KEPT",
        "h | i\n  |---|---|  \nj | KEPT",
        "    KEPT",  # indented code
        "\tKEPT",
        "- item\n\n    ```\n    KEPT\n    ```",
        "<!-- KEPT",  # a comment that is never closed
        "```\n> ```\nKEPT\n```",  # a quoted fence line inside a fence is code
        "~~~\n>~~~\nKEPT\n~~~",
        "  \tKEPT",  # spaces, then a tab
        "<!-- open\n\nKEPT",
        "> | a | KEPT |",  # a table row and a fence in a quote
        "> ```\n> KEPT\n> ```",
        ">> | KEPT |",
        "~~~\n<!--\n~~~\nreal\n<!-- -->\n~~~\nKEPT\n~~~",
    ):
        assert "KEPT" not in narrative(f"before\n\n{hidden}\n"), hidden
        assert "before" in narrative(f"before\n\n{hidden}\n"), hidden
    # Text after a table without leading pipes, past a blank line, is narrative again.
    assert "after" in narrative("h | i\n---|---\nj | k\n\nafter\n")
    # A rule or a dash list is not a table.
    assert "KEPT" in narrative("a\n\n---\n\nKEPT\n")
    assert "KEPT" in narrative("- a\n- KEPT\n")
    assert "KEPT" in narrative("KEPT\n---\n")
    # A line of spaces ends a table's run, as a blank line does.
    assert "after" in narrative("h | i\n---|---\n   \nafter\n")
    # A long run of spaces is read in linear time.
    start = time.perf_counter()
    narrative(" " * 60000 + "|x")
    assert time.perf_counter() - start < 1.0
    assert "KEPT" in narrative("> KEPT\n")


def _set_key(text: str, key: str, value: str) -> str:
    """``text`` with the one uncommented ``key = ...`` line given ``value``."""
    pattern = re.compile(rf"^(\s*{re.escape(key)}\s*=).*$", re.MULTILINE)
    assert len(pattern.findall(text)) == 1, key
    return pattern.sub(lambda m: f"{m.group(1)} {value}", text)


_CHANGED = {
    "geometry.prob_lo": "0. -3.875 0.",
    "geometry.prob_hi": "8. 8. 8.125",
    "geometry.is_periodic": "0 1 0",
    "ns.lo_bc": "2 2 4",
    "ns.hi_bc": "4 2 2",
    "particle_inputs.x": "4.5",
    "particle_inputs.y": "2.5",
    "particle_inputs.z": "3.5",
    "particle_inputs.hinge_x": "4.5",
    "particle_inputs.hinge_y": "0.0",
    "particle_inputs.hinge_z": "3.5",
}


@pytest.mark.parametrize("key", list(BLOCK_ARITY))
def test_a_changed_block_value_fails_naming_the_key(key):
    assert set(_CHANGED) == set(BLOCK_ARITY)
    sources = _decided_sources()
    sources["requirement"] = _set_key(sources["requirement"], key, _CHANGED[key])
    failures = decided_model_failures(**sources)
    expected = [f"CONFIRM_s55: {key}", f"CONFIRM_val: {key}"]
    if key in REPORT_KEYS:
        expected.append(f"report: {REPORT_KEYS[key]}")
    if key in ("geometry.prob_lo", "geometry.prob_hi"):
        expected.append("report: spacing")
    if key in HINGE_KEYS:
        expected.append("manifest: hinge")
    assert failures == expected


@pytest.mark.parametrize("deck", ["CONFIRM_s55", "CONFIRM_val"])
@pytest.mark.parametrize("key", list(DECK_ARITY))
def test_a_changed_confirmation_deck_fails_naming_the_deck(deck, key):
    sources = _decided_sources()
    value = "64 96 128" if key == "amr.n_cell" else _CHANGED[key]
    sources["decks"][deck] = _set_key(sources["decks"][deck], key, value)
    assert decided_model_failures(**sources) == [f"{deck}: {key}"]


def test_an_unreadable_block_or_deck_key_is_named():
    sources = _decided_sources()
    sources["requirement"] = sources["requirement"].replace("ns.lo_bc = 2 2 2\n", "")
    assert "block: ns.lo_bc: missing" in decided_model_failures(**sources)
    sources = _decided_sources()
    text = _set_key(sources["decks"]["CONFIRM_val"], "amr.n_cell", "64 96")
    sources["decks"]["CONFIRM_val"] = text
    assert decided_model_failures(**sources) == [
        "CONFIRM_val: amr.n_cell: 2 values, expected 3"
    ]
    with pytest.raises(ValueError, match="0 boundary-decided blocks"):
        decided_block("no block")
    twice = "```boundary-decided\na = 1\n```\n" * 2
    with pytest.raises(ValueError, match="2 boundary-decided blocks"):
        decided_block(twice)
    assert decided_block("x\n```boundary-decided  \na = 1\n```\ny\n") == "a = 1\n"


@pytest.mark.parametrize(
    ("path", "value", "expected"),
    [
        (("production_box", "prob_lo"), [0, -3, 0], ["report: prob_lo"]),
        (("production_box", "prob_hi"), [8, 8, 9], ["report: prob_hi"]),
        (("production_box", "is_periodic"), [0, 1, 0], ["report: is_periodic"]),
        (("production_box", "lo_bc"), [2, 2, 4], ["report: lo_bc"]),
        (("production_box", "hi_bc"), [2, 4, 2], ["report: hi_bc"]),
        (
            ("production_box", "n_cell"),
            [64, 96, 128],
            ["CONFIRM_s55: amr.n_cell", "CONFIRM_val: amr.n_cell", "report: spacing"],
        ),
        (("outcome",), "UNDECIDED", ["requirement: outcome"]),
        (("tag",), "fallback_to_confirmed", ["requirement: tag"]),
        (("choices", "y"), "periodic", ["requirement: choice y"]),
        (("choices", "z"), "wall_current", ["requirement: choice z"]),
        (("choices", "x"), "far", ["requirement: choice x"]),
    ],
)
def test_a_changed_report_fails_naming_the_key(path, value, expected):
    sources = _decided_sources()
    node = sources["report"]
    for step in path[:-1]:
        node = node[step]
    assert node[path[-1]] != value
    node[path[-1]] = value
    failures = decided_model_failures(**sources)
    # A changed box also changes the label and the values the section must state.
    core = [
        f
        for f in failures
        if not f.endswith(("box label", "is_periodic stated", "codes stated"))
    ]
    assert core == expected
    if path[0] == "production_box" and path[1] in ("prob_lo", "prob_hi", "n_cell"):
        assert "requirement: box label" in failures
        assert "section: box label" in failures
    if path == ("production_box", "is_periodic"):
        assert "section: is_periodic stated" in failures
    if path[-1] in ("lo_bc", "hi_bc"):
        assert "section: codes stated" in failures


def test_a_changed_manifest_requirement_prose_or_section_fails():
    def failures(**changed):
        return decided_model_failures(**{**_decided_sources(), **changed})

    base = _decided_sources()
    manifest = dict(base["manifest"], hinge=[4.0, 2.0, 4.0])
    assert failures(manifest=manifest) == ["manifest: hinge"]
    req = base["requirement"]
    label = rep.production_box_label(base["report"]["production_box"])
    for old, new, expected in (
        ("`DECIDED`", "`UNDECIDED`", "requirement: outcome"),
        ("`confirmed`", "`fallback_to_confirmed`", "requirement: tag"),
        ("y `isolated`", "y `periodic`", "requirement: choice y"),
        ("z `outflow_current`", "z `wall_current`", "requirement: choice z"),
        ("x `current`", "x `far`", "requirement: choice x"),
        ("64 × 96 × 64 cells", "64 × 32 × 64 cells", "requirement: box label"),
    ):
        assert req.count(old) == 1, old
        assert failures(requirement=req.replace(old, new)) == [expected], old
    body = base["section_body"]
    assert collapse(narrative(body)).count(label) == 1
    for old, new, expected in (
        ("64 × 96 × 64 cells", "64 × 32 × 64 cells", "section: box label"),
        (
            "`geometry.is_periodic = 0 0 0`",
            "`geometry.is_periodic = 0 1 0`",
            "section: is_periodic stated",
        ),
        ("`2 2 2`", "`2 2 4`", "section: codes stated"),
        ('"Decided boundary model"', '"Decided model"', "section: sentence"),
    ):
        assert narrative(body).count(old) == 1, old
        assert failures(section_body=body.replace(old, new)) == [expected], old
        # A production-box row in the table does not stand in for the paragraph.
        assert failures(section_body=_with_row(body.replace(old, new))) == [expected], (
            old
        )
    assert failures(section_body=_with_row(body)) == []
    # The label and the sentence are found across a line break.
    wrapped = body.replace("64 × 96 × 64 cells", "64 × 96 ×\n64 cells")
    assert failures(section_body=wrapped) == []
    # Text in a comment, in fenced code or in a table row is not the section's statement.
    sentence = f"{DECIDED_SENTENCE} of the spec."
    removed = body.replace('"Decided boundary model"', '"Decided model"')
    for hidden in (
        f"<!-- {sentence} -->",
        f"```\n{sentence}\n```",
        f"| {sentence} |",
        f"deck | note\n---|---\nnew | {sentence}",
        f"    {sentence}",
        f"<!-- {sentence}",
        f"> | {sentence} |",
    ):
        assert failures(section_body=f"{removed}\n\n{hidden}\n") == [
            "section: sentence"
        ], hidden
    # A choice is matched as a whole axis name, not as the end of another word.
    moved = req.replace("x `current`", "x `far`") + "\nThe box `current` is kept.\n"
    assert failures(requirement=moved) == ["requirement: choice x"]
    for before in ("box_", "2", "\u00e9"):
        moved = req.replace("x `current`", "x `far`") + f"\nThe {before}x `current`.\n"
        assert failures(requirement=moved) == ["requirement: choice x"], before
    # A key set twice in the block is refused, whatever its last value.
    twice = req.replace("ns.hi_bc = 2 2 2\n", "ns.hi_bc = 4 4 4\nns.hi_bc = 2 2 2\n")
    assert twice != req
    assert failures(requirement=twice) == ["block: ns.hi_bc: set 2 times"]
    # The count reads lines as the deck reader does: a bare CR ends a line, and a key
    # alone on its line, or commented, is not a definition.
    cr = req.replace("ns.hi_bc = 2 2 2\n", "ns.hi_bc = 4 4 4\rns.hi_bc = 2 2 2\n")
    assert failures(requirement=cr) == ["block: ns.hi_bc: set 2 times"]
    for once in (
        "ns.hi_bc\nns.hi_bc = 2 2 2\n",
        "# ns.hi_bc = 4 4 4\nns.hi_bc = 2 2 2\n",
    ):
        assert failures(requirement=req.replace("ns.hi_bc = 2 2 2\n", once)) == []


def test_the_pointing_requirement_and_both_lists_match_the_spec():
    requirement = effective_block(CAPABILITY, NEW_DECK_REQ)
    listed = path_table(requirement, "decks")
    assert {p: int(n) for p, n in listed.items()} == PRE_DECISION
    assert sum(PRE_DECISION.values()) == 72
    assert "closed list of 72 decks" in collapse(requirement)
    assert tuple(path_table(requirement, "study")) == STUDY_PATHS
    rows = boundary_table(section(_read(CONVENTION), "## Boundary model"))
    tokens = {t for row in rows for t in row["decks"]}
    assert set(PRE_DECISION) <= tokens
    with pytest.raises(ValueError, match="0 tables"):
        path_table(requirement, "nothing")
    with pytest.raises(ValueError, match="bad row"):
        path_table("| path | decks |\n|---|---|\n| `a/` | 1 |\n| `a/` | 2 |", "decks")
    assert path_table(
        "| path | decks |\n|---|---|\n| `a/` | 1 |\n\n| `b/` | 2 |", "decks"
    ) == {"a/": "1"}


def test_every_deck_is_listed_a_study_deck_or_uses_the_decided_box():
    """Scenario: Every deck is listed, a study deck, or uses the decided box."""
    block = _block_values()
    failures, counts = _repository_rule(tracked_files())
    assert failures == []
    assert counts == PRE_DECISION
    lo, hi = block["geometry.prob_lo"], block["geometry.prob_hi"]
    assert tuple(h - low for h, low in zip(hi, lo, strict=True)) == PRODUCTION_EXTENT


def _repository_rule(tracked: list[str]) -> tuple[list[str], dict[str, int]]:
    """The rule on ``tracked``, read from the checkout as the repository's test reads it."""
    return deck_rule_failures(tracked, _read_named, _block_values())


def test_an_unreadable_deck_is_named(tmp_path):
    ghost = "examples/ghost/inputs.3d.z"
    with pytest.raises(pytest.fail.Exception, match=f"{ghost}: cannot be read"):
        _repository_rule([*tracked_files(), ghost])

    def read(path):
        return (tmp_path / "bad").read_text(encoding="utf-8")

    (tmp_path / "bad").write_bytes(b"\xff\xfe")
    with pytest.raises(pytest.fail.Exception, match="inputs.3d.a: cannot be read"):
        _read_named("examples/x/inputs.3d.a", read=read)


def _confirm(**changes: str) -> str:
    text = _read(CONFIRM_DECKS[1])
    for key, value in changes.items():
        text = _set_key(text, key.replace("__", "."), value)
    return text


def _check(decks: dict[str, str], listed=None, study=None) -> list[str]:
    """The failures of injected decks alone (nothing is written to the repository)."""
    failures, _ = deck_rule_failures(
        list(decks),
        decks.__getitem__,
        _block_values(),
        listed={} if listed is None else listed,
        study=STUDY_PATHS if study is None else study,
    )
    return failures


NEW = "examples/new_corpus/inputs/inputs.3d.a"


def test_a_new_deck_in_the_decided_box_is_accepted():
    assert is_flapping_wing_deck(NEW, _confirm())
    assert _check({NEW: _confirm()}) == []
    assert _check({NEW: _confirm(amr__n_cell="256 384 256")}) == []


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"geometry__is_periodic": "0 1 0"}, ["geometry.is_periodic"]),
        *[
            (
                {f"ns__{side}_bc": " ".join(code if j == i else "2" for j in range(3))},
                [f"ns.{side}_bc"],
            )
            for side in ("lo", "hi")
            for i in range(3)
            for code in ("3", "4")
        ],
        *[
            (
                {
                    "geometry__prob_lo": " ".join(
                        str(v - (dx if j == i else 0))
                        for j, v in enumerate((0.0, -4.0, 0.0))
                    ),
                    "amr__n_cell": n,
                },
                ["geometry.prob_lo"],
            )
            for dx, n in ((0.125, "64 96 64"), (0.03125, "256 384 256"))
            for i in range(3)
        ],
        *[
            (
                {
                    "geometry__prob_hi": " ".join(
                        str(v + (dx if j == i else 0))
                        for j, v in enumerate((8.0, 8.0, 8.0))
                    ),
                    "amr__n_cell": n,
                },
                ["geometry.prob_hi"],
            )
            for dx, n in ((0.125, "64 96 64"), (0.03125, "256 384 256"))
            for i in range(3)
        ],
        ({"particle_inputs__y": "2.5"}, ["particle_inputs.y"]),
        ({"particle_inputs__x": "3.0"}, ["particle_inputs.x"]),
        ({"particle_inputs__z": "3.0"}, ["particle_inputs.z"]),
        ({"particle_inputs__hinge_x": "3.0"}, ["particle_inputs.hinge_x"]),
        ({"particle_inputs__hinge_y": "0.25"}, ["particle_inputs.hinge_y"]),
        ({"particle_inputs__hinge_z": "3.0"}, ["particle_inputs.hinge_z"]),
        ({"amr__n_cell": "64 64 64"}, ["amr.n_cell: not cubic on the production box"]),
        ({"amr__n_cell": "64 96 128"}, ["amr.n_cell: not cubic on the production box"]),
        ({"amr__n_cell": "60 90 60"}, ["amr.n_cell: not cubic on the production box"]),
        ({"amr__n_cell": "0 0 0"}, ["amr.n_cell: not cubic on the production box"]),
        (
            {"amr__n_cell": "inf inf inf"},
            ["amr.n_cell: not cubic on the production box"],
        ),
        (
            {"amr__n_cell": "1e400 1e400 1e400"},
            ["amr.n_cell: not cubic on the production box"],
        ),
        (
            {"amr__n_cell": "nan nan nan"},
            ["amr.n_cell: not cubic on the production box"],
        ),
        (
            {"amr__n_cell": "64.5 96.75 64.5"},
            ["amr.n_cell: not cubic on the production box"],
        ),
        *[
            ({"amr__n_cell": cells}, ["amr.n_cell: not cubic on the production box"])
            for cells in (
                "65 96 64",
                "71 96 64",
                "64 96 64.0",
                "6.4e1 9.6e1 6.4e1",
                "64_0 96_0 64_0",
                "+64 +96 +64",
                "8e300 12e300 8e300",
                "\uff16\uff14 \uff19\uff16 \uff16\uff14",
                "-64 -96 -64",
                "9007199254740993 13510798882111489 9007199254740993",
            )
        ],
        ({"amr__n_cell": "64 96"}, ["amr.n_cell: 2 values, expected 3"]),
        ({"ns__lo_bc": "2 2 2 2"}, ["ns.lo_bc: 4 values, expected 3"]),
        ({"ns__hi_bc": "2 two 2"}, ["ns.hi_bc: not a number"]),
        (
            {"particle_inputs__hinge_y": "0.5 0.5"},
            ["particle_inputs.hinge_y: 2 values, expected 1"],
        ),
        (
            {
                "geometry__is_periodic": "0 1 0",
                "ns__lo_bc": "2 0 2",
                "ns__hi_bc": "2 0 2",
            },
            ["geometry.is_periodic", "ns.lo_bc", "ns.hi_bc"],
        ),
    ],
)
def test_a_new_deck_that_departs_is_refused_for_exactly_that(changes, expected):
    assert _check({NEW: _confirm(**changes)}) == [f"{NEW}: {e}" for e in expected]


@pytest.mark.parametrize("key", list(DECK_ARITY))
def test_a_new_deck_that_lacks_a_key_is_refused_naming_it(key):
    text = _confirm()
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=.*\n", re.MULTILINE)
    assert len(pattern.findall(text)) == 1
    assert _check({NEW: pattern.sub("", text)}) == [f"{NEW}: {key}: missing"]


def test_comments_and_repeated_keys_in_a_deck():
    # A key on a commented line is not read; a repeated key keeps its last value.
    text = _confirm() + "# geometry.is_periodic = 0 1 0\n"
    assert _check({NEW: text}) == []
    text = _confirm() + "geometry.is_periodic = 0 1 0\n"
    assert _check({NEW: text}) == [f"{NEW}: geometry.is_periodic"]
    text = _confirm(geometry__is_periodic="0 1 0") + "geometry.is_periodic = 0 0 0\n"
    assert _check({NEW: text}) == []
    assert _check({NEW: _confirm(ns__lo_bc="2 2 2  # 2 0 4")}) == []
    assert deck_keys("  a.b = 1 2 # c\n# d = 3\ne=4\ne = 5\n") == {
        "a.b": "1 2",
        "e": "5",
    }


@pytest.mark.parametrize(
    ("path", "text", "is_deck"),
    [
        (NEW, "particle_inputs.geometry_type = 4\n", True),
        (NEW, "  particle_inputs.geometry_type=4 # wing\n", True),
        (NEW, "particle_inputs.geometry_type = 4.0\n", True),
        (NEW, "# particle_inputs.geometry_type = 4\n", False),
        (NEW, "particle_inputs.geometry_type = 2\n", False),
        (NEW, "particle_inputs.geometry_type = four\n", False),
        (NEW, "particle_inputs.geometry_type =\n", False),
        (NEW, "particle_inputs.hinge_y = 0.5\n", False),
        (NEW, "\ufeffparticle_inputs.geometry_type = 4\n", True),
        (NEW, "a = 1\r\nparticle_inputs.geometry_type = 4\r\n", True),
        (NEW, "# note\rparticle_inputs.geometry_type = 4\n", True),
        (NEW, "# note\r\nparticle_inputs.geometry_type = 4\r\n", True),
        (NEW, "# note\u2028particle_inputs.geometry_type = 4\n", False),
        (NEW, "# note\x0cparticle_inputs.geometry_type = 4\n", False),
        ("examples/new/deck.in", "particle_inputs.geometry_type = 4\n", False),
        (
            "examples/inputs.3d.dir/notes.txt",
            "particle_inputs.geometry_type = 4\n",
            False,
        ),
        ("tests/fixtures/inputs.3d.a", "particle_inputs.geometry_type = 4\n", False),
        ("examples_2/inputs.3d.a", "particle_inputs.geometry_type = 4\n", False),
    ],
)
def test_what_counts_as_a_flapping_wing_deck(path, text, is_deck):
    assert is_flapping_wing_deck(path, text) is is_deck


def test_decks_outside_the_rule_are_not_checked():
    bad = _confirm(geometry__is_periodic="0 1 0")
    # A study path is skipped; a path that only starts like one is not.
    assert _check({"examples/boundary_pilot/decks/inputs.3d.a": bad}) == []
    other = "examples/boundary_pilot_2/decks/inputs.3d.a"
    assert _check({other: bad}) == [f"{other}: geometry.is_periodic"]
    assert _check({other: bad}, study=()) == [f"{other}: geometry.is_periodic"]
    pilot = "examples/boundary_pilot/decks/inputs.3d.a"
    assert _check({pilot: bad}, study=()) == [f"{pilot}: geometry.is_periodic"]
    # Not a flapping-wing deck: never read as one.
    assert _check({"examples/new/deck.in": bad, "tests/inputs.3d.a": bad}) == []
    not_wing = bad.replace(
        "particle_inputs.geometry_type = 4", "particle_inputs.geometry_type = 2"
    )
    assert not_wing != bad
    assert _check({NEW: not_wing}) == []


def test_the_settling_study_reference_decks_are_study_decks():
    """Scenario bullet: ``reference/`` is not checked, ``reference_x/`` is, ``decks/`` is refused.

    The study list is the one parsed from the requirement, so the test does not depend on
    ``STUDY_PATHS`` (the pointing test ties the two together).
    """
    study = tuple(path_table(effective_block(CAPABILITY, NEW_DECK_REQ), "study"))
    assert "examples/production_settling/reference/" in study
    bad = _confirm(geometry__is_periodic="0 1 0")
    root = "examples/production_settling"
    reference = f"{root}/reference/inputs.3d.R_s55"
    assert _check({reference: bad}, study=study) == []
    deep = f"{root}/reference/r3/inputs.3d.R3_s55"
    assert _check({deep: bad}, study=study) == []
    near = f"{root}/reference_x/inputs.3d.R_s55"
    assert _check({near: bad}, study=study) == [f"{near}: geometry.is_periodic"]
    bare = f"{root}/reference"
    assert _check({f"{bare}.inputs.3d.a": bad}, study=study) == [
        f"{bare}.inputs.3d.a: geometry.is_periodic"
    ]
    # A production deck in another box (the retired 8 x 4 x 8 span) is refused, by name.
    production = f"{root}/decks/inputs.3d.P_s55"
    other_box = _confirm(geometry__prob_lo="0. -2. 0.", geometry__prob_hi="8. 2. 8.")
    assert _check({production: other_box}, study=study) == [
        f"{production}: geometry.prob_lo",
        f"{production}: geometry.prob_hi",
    ]
    assert _check({production: _confirm()}, study=study) == []


def test_the_listed_paths_are_closed_and_counted():
    bad = _confirm(geometry__is_periodic="0 1 0")
    listed = {"examples/old/inputs/": 2, "examples/old/base_inputs.3d.v": 1}
    decks = {
        "examples/old/inputs/inputs.3d.a": bad,
        "examples/old/inputs/deep/er/inputs.3d.b": bad,
        "examples/old/base_inputs.3d.v": bad,
    }
    failures, counts = deck_rule_failures(
        list(decks), decks.__getitem__, _block_values(), listed=listed, study=()
    )
    assert failures == [] and counts == listed
    # One more deck under a listed directory is refused, even in the decided box.
    more = {**decks, "examples/old/inputs/inputs.3d.c": _confirm()}
    assert _check(more, listed=listed) == ["examples/old/inputs/: 3 decks, listed 2"]
    # A removed deck is reported too.
    fewer = {k: v for k, v in decks.items() if not k.endswith(".a")}
    assert _check(fewer, listed=listed) == ["examples/old/inputs/: 1 decks, listed 2"]
    gone = {k: v for k, v in decks.items() if "base" not in k}
    assert _check(gone, listed=listed) == [
        "examples/old/base_inputs.3d.v: 0 decks, listed 1"
    ]
    # A file path is not a prefix: a longer name is a new deck.
    longer = {**decks, "examples/old/base_inputs.3d.v2": bad}
    assert _check(longer, listed=listed) == [
        "examples/old/base_inputs.3d.v2: geometry.is_periodic"
    ]
    # A deck swapped for another under the same directory keeps the count, not the pin.
    real = tracked_files()
    gone_path = "examples/prelim_sweep/inputs/inputs.3d.s55_f115_p30"
    assert gone_path in real
    swapped = [p for p in real if p != gone_path]
    swapped.append("examples/prelim_sweep/inputs/inputs.3d.REGENERATED")
    read = lambda p: bad if p.endswith(".REGENERATED") else _read(p)  # noqa: E731
    failures, counts = deck_rule_failures(swapped, read, _block_values())
    assert counts == PRE_DECISION
    assert failures == ["listed decks: the paths differ from the pinned set"]
    assert listed_paths_sha256(["b", "a"]) == listed_paths_sha256(["a", "b"])
    assert listed_paths_sha256(["a", "b"]) != listed_paths_sha256(["ab"])
    # The real list: a 28th deck under the coarse corpus, in the decided box.
    tracked = [*tracked_files(), "examples/prelim_sweep/inputs/inputs.3d.extra"]
    read = lambda p: _confirm() if p.endswith(".extra") else _read(p)  # noqa: E731
    failures, _ = deck_rule_failures(tracked, read, _block_values())
    assert failures == [
        "examples/prelim_sweep/inputs/: 28 decks, listed 27",
        "listed decks: the paths differ from the pinned set",
    ]


# --------------------------------------------------------------------------- "(decided box)" rows
# OpenSpec change add-mosquito-reference-point (advances #201, #237, #79), task 3.8: a table row
# for decks made after the boundary decision names itself "(decided box)", and a predating row
# does not. #204's deck rule checks the decks' values; no other test checks the family cell.

DECIDED_SUFFIX = "(decided box)"


def decided_family_failures(
    rows: list[dict],
    predating: dict[str, int] | None = None,
    study: tuple[str, ...] | None = None,
) -> list[str]:
    """Rows whose family cell breaks the rule (predating rows: every deck path is listed)."""
    predating = PRE_DECISION if predating is None else predating
    study = STUDY_PATHS if study is None else study
    out = []
    for row in rows:
        decks = row["decks"]
        if decks and all(any(_under(d, s) for s in study) for d in decks):
            continue
        old = bool(decks) and all(d in predating for d in decks)
        decided = row["family"].endswith(DECIDED_SUFFIX)
        if old and decided:
            out.append(f"{row['family']}: a predating row ends in {DECIDED_SUFFIX!r}")
        elif not old and not decided:
            out.append(f"{row['family']}: a new row does not end in {DECIDED_SUFFIX!r}")
    return out


def test_new_rows_and_only_new_rows_say_decided_box():
    rows = boundary_table(section(_read(CONVENTION), "## Boundary model"))
    assert decided_family_failures(rows) == []
    families = [r["family"] for r in rows]
    assert "Mosquito reference pilot (decided box)" in families
    assert "Production settling study (decided box)" in families


def test_the_decided_box_family_rule_has_teeth():
    new = {
        "family": "Mosquito reference pilot",
        "decks": ["examples/mosquito_reference/decks/"],
    }
    old = {
        "family": "Fine corpus (decided box)",
        "decks": ["examples/prelim_sweep_fine/inputs/"],
    }
    mixed = {
        "family": "Mixed",
        "decks": ["examples/prelim_sweep_fine/inputs/", "examples/new/inputs.3d.x"],
    }
    study = {"family": "Pilot", "decks": ["examples/boundary_pilot/decks/"]}
    assert decided_family_failures([new, old, mixed, study]) == [
        "Mosquito reference pilot: a new row does not end in '(decided box)'",
        "Fine corpus (decided box): a predating row ends in '(decided box)'",
        "Mixed: a new row does not end in '(decided box)'",
    ]
