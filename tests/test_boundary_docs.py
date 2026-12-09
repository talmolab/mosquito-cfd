"""Guard the canonical boundary-model section and the retired term (change ``decide-boundary-model``).

Two spec scenarios:

- ``flapping-wing-boundary-model`` / "Canonical section and links": the boundaries of every
  flapping-wing deck are described once, in ``## Boundary model`` of
  ``docs/coordinate-convention.md``, and the linking documents point there instead of restating
  the values. The section's table is also checked against every tracked flapping-wing deck.
- ``coordinate-convention`` / "The retired term is absent from live docs, effective specs and
  tests": the old name for the y-periodic box (the pattern ``RETIRED`` below) is gone from every
  tracked text file, except the excluded paths and three decks that are exempt by name.

Only ``git ls-files`` touches git, which works in CI's shallow checkout. Untracked files are not
scanned until they are added.
"""

from __future__ import annotations

import copy
import json
import os
import posixpath
import re
import subprocess
from pathlib import Path

import pytest
from _spec_claims import effective_text, requirement_blocks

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
    kv = {}
    for line in text.splitlines():
        key, sep, value = line.split("#", 1)[0].partition("=")
        if sep:
            kv[key.strip()] = value.strip()
    keys = ("geometry.prob_lo", "geometry.prob_hi", "geometry.is_periodic")
    out = {k: _numbers(kv[k]) for k in (*keys, "ns.lo_bc", "ns.hi_bc")}
    out["pivot"] = (
        float(kv["particle_inputs.hinge_y"]),
        float(kv["particle_inputs.hinge_z"]),
    )
    return out


def flapping_wing_decks(tracked: list[str]) -> list[str]:
    """Tracked hand-maintained flapping-wing decks under ``examples/``.

    The generated pilot decks are excluded (the section links their README), and so are test
    fixtures outside ``examples/``, which are not run.
    """
    decks = []
    for path in tracked:
        if not path.startswith("examples/") or path.startswith(
            "examples/boundary_pilot/"
        ):
            continue
        name = path.rsplit("/", 1)[-1]
        if "inputs.3d" not in name:
            continue
        text = _read(path)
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
