"""Guard the canonical boundary-model section and the retired term (change ``decide-boundary-model``).

Two spec scenarios:

- ``flapping-wing-boundary-model`` / "Canonical section and links": the boundaries of every
  flapping-wing deck are described once, in ``## Boundary model`` of
  ``docs/coordinate-convention.md``, and the linking documents point there instead of restating
  the values.
- ``coordinate-convention`` / "The retired term is absent from live docs, effective specs and
  tests": the old name for the y-periodic box (the pattern ``RETIRED`` below) is gone from every
  tracked text file, except the excluded paths and three decks that are exempt by name.

Only ``git ls-files`` touches git, which works in CI's shallow checkout.
"""

from __future__ import annotations

import os
import posixpath
import re
import subprocess
from pathlib import Path

import pytest
from _spec_claims import effective_text

REPO_ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------------------------
# Retired-term guard
# ---------------------------------------------------------------------------------------------

#: The retired term, case-insensitive: "infinite", any run of whitespace, ASCII hyphen, the
#: Unicode dashes U+2010..U+2015 or underscores, then "span".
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


def scan_targets(
    tracked: list[str],
    root: Path,
    *,
    specs_dir: Path,
    changes_dir: Path,
) -> list[tuple[str, str]]:
    """``(label, text)`` for every scanned file and every capability's effective spec."""
    targets = []
    for rel in tracked:
        if is_excluded(rel):
            continue
        text = read_text_or_none(root / rel)
        if text is not None:
            targets.append((rel, text))
    for cap in capabilities(specs_dir, changes_dir):
        text = effective_text(cap, specs_dir=specs_dir, changes_dir=changes_dir)
        targets.append((f"effective spec: {cap}", text))
    return targets


def retired_hits(targets: list[tuple[str, str]]) -> list[str]:
    """``label: match`` for each target that contains the retired term."""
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
    except (OSError, subprocess.CalledProcessError) as exc:
        pytest.fail(f"cannot list tracked files with git: {exc!r}")
    return [p for p in out.decode("utf-8").split("\0") if p]


def _repo_targets() -> list[tuple[str, str]]:
    return scan_targets(
        tracked_files(),
        REPO_ROOT,
        specs_dir=REPO_ROOT / "openspec" / "specs",
        changes_dir=REPO_ROOT / "openspec" / "changes",
    )


def test_retired_term_absent_from_live_docs_effective_specs_and_tests():
    hits = retired_hits(_repo_targets())
    assert hits == [], "retired term found:\n" + "\n".join(hits)


def test_every_capability_effective_spec_is_scanned():
    """Each live capability and each capability an active change adds is scanned once."""
    labels = [label for label, _ in _repo_targets()]
    specs = REPO_ROOT / "openspec" / "specs"
    expected = {p.name for p in specs.iterdir() if p.is_dir()}
    expected.add(
        "flapping-wing-boundary-model"
    )  # added by decide-boundary-model until archive
    scanned = {
        label.removeprefix("effective spec: ")
        for label in labels
        if label.startswith("effective spec: ")
    }
    assert expected <= scanned
    assert not any(label.startswith("openspec/specs/") for label in labels)


def test_effective_spec_replaces_the_live_text(tmp_path):
    """A live spec that keeps the term is caught unless an active delta replaces its block."""
    specs = tmp_path / "specs"
    changes = tmp_path / "changes"
    (specs / "cap").mkdir(parents=True)
    (changes / "chg" / "specs" / "cap").mkdir(parents=True)
    (specs / "cap" / "spec.md").write_text(
        "# cap\n\n## Requirements\n\n### Requirement: Old\n\nAn infinite-span box.\n\n"
        "#### Scenario: S\n\n- x\n",
        encoding="utf-8",
    )
    delta = changes / "chg" / "specs" / "cap" / "spec.md"
    delta.write_text(
        "## ADDED Requirements\n\n### Requirement: New\n\nOther.\n", encoding="utf-8"
    )
    kw = {"specs_dir": specs, "changes_dir": changes}
    assert retired_hits(scan_targets([], tmp_path, **kw)) != []
    delta.write_text(
        "## MODIFIED Requirements\n\n### Requirement: Old\n\nA y-periodic box.\n\n"
        "#### Scenario: S\n\n- x\n",
        encoding="utf-8",
    )
    assert retired_hits(scan_targets([], tmp_path, **kw)) == []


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
    specs = tmp_path / "specs"
    changes = tmp_path / "changes"
    specs.mkdir()
    changes.mkdir()
    targets = scan_targets(["doc.md"], tmp_path, specs_dir=specs, changes_dir=changes)
    assert len(retired_hits(targets)) == 1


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


def test_binary_files_are_skipped_and_bad_utf8_fails(tmp_path):
    binary = tmp_path / "blob.bin"
    binary.write_bytes(b"infinite span\0\xff")
    assert read_text_or_none(binary) is None
    bad = tmp_path / "bad.txt"
    bad.write_bytes(b"infinite span \xff")
    with pytest.raises(UnicodeDecodeError):
        read_text_or_none(bad)
    specs = tmp_path / "specs"
    changes = tmp_path / "changes"
    specs.mkdir()
    changes.mkdir()
    with pytest.raises(UnicodeDecodeError):
        scan_targets(
            ["blob.bin", "bad.txt"], tmp_path, specs_dir=specs, changes_dir=changes
        )
    assert (
        scan_targets(["blob.bin"], tmp_path, specs_dir=specs, changes_dir=changes) == []
    )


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

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
_BC_TRIPLE = re.compile(r"(?<![\d.])[0-4] [0-4] [0-4](?![\d.])")


def github_slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation dropped, spaces to hyphens."""
    text = re.sub(r"[`*]", "", heading).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def heading_slugs(markdown: str) -> list[str]:
    """Slugs of every ATX heading outside fenced code, with GitHub's ``-1`` suffix for repeats."""
    seen: dict[str, int] = {}
    slugs = []
    fenced = False
    for line in markdown.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        m = _HEADING.match(line)
        if fenced or not m:
            continue
        base = github_slug(m.group(2))
        n = seen.get(base, 0)
        seen[base] = n + 1
        slugs.append(base if n == 0 else f"{base}-{n}")
    return slugs


def section(markdown: str, heading: str) -> str:
    """Text after the exact ``heading`` line, up to the next heading of the same or higher level."""
    level = len(heading) - len(heading.lstrip("#"))
    lines = markdown.splitlines()
    start = lines.index(heading)  # ValueError when the heading is missing
    out = []
    for line in lines[start + 1 :]:
        m = _HEADING.match(line)
        if m and len(m.group(1)) <= level:
            break
        out.append(line)
    return "\n".join(out)


def links_to(doc: str, markdown: str, target: str, slug: str) -> list[str]:
    """Relative links in ``markdown`` (from repo path ``doc``) that resolve to ``target#slug``."""
    found = []
    for href in _LINK.findall(markdown):
        if "://" in href or href.startswith(("/", "#", "mailto:")):
            continue
        path, _, fragment = href.partition("#")
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(doc), path))
        if resolved == target and fragment == slug:
            found.append(href)
    return found


def restated_bc(text: str) -> list[str]:
    """Every BC deck key and every BC-like code triple (``2 0 4``) in ``text``."""
    keys = [k for k in ("ns.lo_bc", "ns.hi_bc", "geometry.is_periodic") if k in text]
    return keys + _BC_TRIPLE.findall(text)


def has_table(body: str) -> bool:
    """True when any line of ``body`` is a markdown table row."""
    return any(line.lstrip().startswith("|") for line in body.splitlines())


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
    assert SLUG in heading_slugs(_read(CONVENTION))


@pytest.mark.parametrize("doc", [d for d in LINKING_DOCS if d != HISTORICAL_BC_DOC])
def test_linking_document_does_not_restate_bc_values(doc):
    assert restated_bc(_read(doc)) == []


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
        ("ratio 1.2 0 4 and 12 0 4 and 2 0 40", []),
        ("no values here", []),
    ],
)
def test_restated_bc_detects_keys_and_triples(text, found):
    assert restated_bc(text) == found


def test_has_table():
    assert has_table("intro\n| a | b |\n|---|---|\n")
    assert has_table("  | indented |")
    assert not has_table("one sentence and a [link](x.md#y).")


def test_roadmap_link_is_in_the_t2a_row():
    doc = HISTORICAL_BC_DOC
    rows = [line for line in _read(doc).splitlines() if line.startswith("| ✅ **T2a**")]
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


def test_section_keeps_subheadings_and_stops_at_same_level():
    page = "## A\nx\n### sub\ny\n## B\nz\n"
    body = section(page, "## A")
    assert "y" in body and "z" not in body
    with pytest.raises(ValueError):
        section(page, "## C")


def test_heading_slugs_dedupe_and_skip_fenced_code():
    page = "# A\n\n## A\n\n```\n## Boundary model\n```\n\n### B c\n"
    assert heading_slugs(page) == ["a", "a-1", "b-c"]


def test_link_resolution_rejects_wrong_targets():
    doc = "examples/prelim_sweep/README.md"
    good = "[b](../../docs/coordinate-convention.md#boundary-model)"
    assert links_to(doc, good, CONVENTION, SLUG)
    for bad in (
        "[b](../docs/coordinate-convention.md#boundary-model)",
        "[b](../../docs/coordinate-convention.md#boundary)",
        "[b](../../docs/coordinate-convention.md)",
        "[b](https://github.com/x/y/blob/main/docs/coordinate-convention.md#boundary-model)",
        "[b](/docs/coordinate-convention.md#boundary-model)",
    ):
        assert not links_to(doc, bad, CONVENTION, SLUG), bad
