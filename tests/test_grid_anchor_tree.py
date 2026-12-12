"""The repository states nothing that ties the preliminary sweep grid to a mosquito.

Change ``fix-mosquito-anchor-claims`` (#201, #237, #79). The rules, their tests and the forbidden
literals are in ``test_grid_anchor_claims.py``; this file runs them over every tracked file and
over the effective specifications, checks that the corrected documents state the facts, and pins
the numbers the correction rests on. It holds no forbidden literal and is itself scanned.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import _flight_scale_blocks as blocks
import _spec_claims
import pytest
from test_grid_anchor_claims import (
    BINARY_EXTENSIONS,
    CONVERTED_FREQUENCY,
    EXCLUDED_FILES,
    EXCLUDED_PREFIXES,
    EXEMPTION_ANCHOR,
    EXEMPTION_SPECIES,
    GENUS,
    frequency,
    in_scope,
    reynolds_values,
    scan,
    scan_specs,
    tracked_files,
    units,
)

from mosquito_cfd import flight_scale as fs
from mosquito_cfd.force_surrogate import constants as c

_REPO = Path(__file__).resolve().parents[1]
_FLIGHT_SCALE_PAGE = "mosquito-flight-scale.md"


def _collapsed(path: str) -> str:
    return " ".join((_REPO / path).read_text(encoding="utf-8").split())


# --------------------------------------------------------------------------------------------
# The scans
# --------------------------------------------------------------------------------------------


def test_no_tracked_file_claims_a_mosquito_anchor():
    tracked = tracked_files(_REPO)
    scanned: list[str] = []
    assert scan(_REPO, tracked, scanned=scanned) == []
    # What scan() read is exactly what in_scope() admits, so a skip added inside scan()
    # cannot shrink the scan unnoticed.
    assert scanned == [p for p in tracked if in_scope(p)]


def test_no_specification_claims_a_mosquito_anchor():
    scanned: list[str] = []
    found = scan_specs(
        _spec_claims.SPECS_DIR, _spec_claims.CHANGES_DIR, scanned=scanned
    )
    assert found == []
    assert scanned == sorted(
        p.parent.name for p in _spec_claims.SPECS_DIR.glob("*/spec.md")
    )


_PLANTED = f"the {GENUS.capitalize()} grid"


def test_scan_reads_the_whole_text_of_every_in_scope_file(tmp_path):
    """A stale phrase appended to a copy of every in-scope file is reported, and only it.

    The phrase follows each file's own text, so a scan that read only the start of a file, or
    skipped some files by their content (size, line endings), would miss it. ``scanned`` alone
    checks neither.
    """
    paths = [p for p in tracked_files(_REPO) if in_scope(p)]
    for path in paths:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(
            (_REPO / path).read_bytes() + b"\n\n" + _PLANTED.encode() + b"\n"
        )
    assert scan(tmp_path, paths) == [f"{p}: [species] {_PLANTED!r}" for p in paths]


def test_scan_specs_reads_the_whole_effective_text_of_every_capability(tmp_path):
    """A stale scenario appended to every real live spec is reported, and only it.

    The phrase is in the scenario of a requirement after all the others, so a scan that read
    only the first requirements, a prefix of the text or no scenarios would miss it.
    """
    specs, changes = tmp_path / "specs", tmp_path / "changes"
    shutil.copytree(_spec_claims.SPECS_DIR, specs)
    shutil.copytree(
        _spec_claims.CHANGES_DIR, changes, ignore=shutil.ignore_patterns("archive")
    )
    (changes / "archive").mkdir()
    scenario = f"- **Then** {_PLANTED} exists"
    capabilities = sorted(p.parent.name for p in specs.glob("*/spec.md"))
    for capability in capabilities:
        spec = specs / capability / "spec.md"
        text = spec.read_text(encoding="utf-8").rstrip("\n")
        spec.write_text(
            f"{text}\n\n### Requirement: Planted last\n\nThe planted text SHALL be read.\n\n"
            f"#### Scenario: planted\n\n{scenario}\n",
            encoding="utf-8",
        )
    assert scan_specs(specs, changes) == [
        f"spec {cap}: [species] {scenario!r}" for cap in capabilities
    ]


def test_scan_specs_reads_the_requirements_of_every_capability(tmp_path):
    """A stale requirement planted in every capability is reported for every one."""
    capabilities = sorted(
        p.parent.name for p in _spec_claims.SPECS_DIR.glob("*/spec.md")
    )
    specs, changes = tmp_path / "specs", tmp_path / "changes"
    (changes / "archive").mkdir(parents=True)
    for capability in capabilities:
        spec = specs / capability / "spec.md"
        spec.parent.mkdir(parents=True)
        spec.write_text(
            f"# {capability}\n\n## Requirements\n\n### Requirement: Planted\n\n"
            f"{_PLANTED} SHALL exist.\n\n#### Scenario: s\n\n- **Then** ok\n",
            encoding="utf-8",
        )
    assert scan_specs(specs, changes) == [
        f"spec {cap}: [species] {_PLANTED + ' SHALL exist.'!r}" for cap in capabilities
    ]


_SENTINELS = (
    "src/mosquito_cfd/force_surrogate/constants.py",
    "docs/force_surrogate/roadmap.md",
    "examples/prelim_sweep/README.md",
    "examples/heaving_ellipsoid/RESULTS.md",
    "examples/prelim_sweep/inputs/inputs.3d.s35_f085_p30",
    "cluster/argo/scripts/submit_workflow.sh",
    "openspec/project.md",
    "README.md",
    "benchmarks/METHODS.md",
)


def test_the_scan_set_is_the_tree():
    scanned = [p for p in tracked_files(_REPO) if in_scope(p)]
    assert len(scanned) > 400
    assert set(_SENTINELS) <= set(scanned)
    assert not [p for p in scanned if p.startswith("openspec/changes/")]
    assert "docs/CHANGELOG.md" not in scanned
    assert "tests/test_grid_anchor_claims.py" not in scanned
    assert "tests/test_grid_anchor_tree.py" in scanned


# A second, literal copy of the exclusions (design D4), so that widening them in the claims
# file fails here instead of silently shrinking the scan.
_UNSCANNED_PREFIXES = ("openspec/changes/", "openspec/specs/", "tests/fixtures/")
_UNSCANNED_FILES = ("docs/CHANGELOG.md", "tests/test_grid_anchor_claims.py")
_UNSCANNED_EXTENSIONS = frozenset(
    "png jpg jpeg gif ico pdf xlsx xls parquet pt pth ckpt mat npy npz".split()
)


def test_the_exclusions_are_exactly_the_listed_ones():
    assert tuple(EXCLUDED_PREFIXES) == _UNSCANNED_PREFIXES
    assert tuple(EXCLUDED_FILES) == _UNSCANNED_FILES
    assert BINARY_EXTENSIONS == _UNSCANNED_EXTENSIONS


def test_nothing_else_is_skipped():
    for path in tracked_files(_REPO):
        if in_scope(path):
            continue
        name = path.rsplit("/", 1)[-1]
        extension = name.rsplit(".", 1)[-1].lower() if "." in name else None
        assert (
            path.startswith(_UNSCANNED_PREFIXES)
            or path in _UNSCANNED_FILES
            or extension in _UNSCANNED_EXTENSIONS
        ), path


def test_the_specification_scan_reads_every_capability():
    specs = _spec_claims.SPECS_DIR
    capabilities = sorted(p.parent.name for p in specs.glob("*/spec.md"))
    assert len(capabilities) >= 15
    assert {"force-surrogate", "mosquito-flight-scale", "arbitrary-geometry"} <= set(
        capabilities
    )
    # Every tracked file under openspec/specs/ is a capability's spec.md, the only file
    # the specification scan reads there.
    stray = [
        p
        for p in tracked_files(_REPO)
        if p.startswith("openspec/specs/")
        and not re.fullmatch(r"openspec/specs/[^/]+/spec\.md", p)
    ]
    assert stray == []


# --------------------------------------------------------------------------------------------
# The frequency-table exemption (add-mosquito-reference-point, design D4)
# --------------------------------------------------------------------------------------------

_PAGE = f"docs/{_FLIGHT_SCALE_PAGE}"
_OTHER = "docs/other.md"
_BEGIN = blocks.begin("frequency")
_END = blocks.end("frequency")
_NEUTRAL = "| row | value |"
_EXEMPTION = "[frequency exemption]"


def _doc(*parts: str) -> str:
    return "\n\n".join(("# Page", "Intro.", *parts, "Outro.")) + "\n"


def _block(inner: str = _NEUTRAL) -> str:
    return f"{_BEGIN}\n\n{inner}\n\n{_END}"


def _scan(tmp_path: Path, files: dict[str, str]) -> list[str]:
    for path, text in files.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return scan(tmp_path, list(files))


def _rules(found: list[str]) -> set[str]:
    return {v.split("[", 1)[1].split("]", 1)[0] for v in found}


def test_the_page_may_convert_a_deck_frequency_inside_the_block(tmp_path):
    assert _scan(tmp_path, {_PAGE: _doc(_block(CONVERTED_FREQUENCY))}) == []


_OUTSIDE = {
    "a, above the begin marker": {
        _PAGE: _doc(CONVERTED_FREQUENCY, _block()),
    },
    "b, below the end marker": {
        _PAGE: _doc(_block(), CONVERTED_FREQUENCY),
    },
    "c, in another file": {
        _PAGE: _doc(_block()),
        _OTHER: _doc(CONVERTED_FREQUENCY),
    },
}


@pytest.mark.parametrize("case", list(_OUTSIDE))
def test_a_conversion_outside_the_block_fails_on_the_frequency_rule(tmp_path, case):
    found = _scan(tmp_path, _OUTSIDE[case])
    assert len(found) == 1, found
    assert _rules(found) == {"frequency"}
    assert repr(CONVERTED_FREQUENCY) in found[0]


_ADJACENT = "a line next to a marker is not blank"


@pytest.mark.parametrize(
    "page",
    [
        _doc(f"{CONVERTED_FREQUENCY}\n{_block()}"),
        _doc(f"{_block()}\n{CONVERTED_FREQUENCY}"),
        _doc(f"{CONVERTED_FREQUENCY}\n{_block(CONVERTED_FREQUENCY)}"),
        _doc(f"{_block(CONVERTED_FREQUENCY)}\n{CONVERTED_FREQUENCY}"),
    ],
    ids=["i, directly above", "directly below", "above, block too", "below, block too"],
)
def test_text_touching_a_marker_fails_closed(tmp_path, page):
    """Case (i) and its mirror: rendered Markdown would join the line to the block, so the
    file is a malformed exemption, scanned whole, and the conversion fails the frequency rule.
    """
    found = _scan(tmp_path, {_PAGE: page})
    assert f"{_PAGE}: {_EXEMPTION} {_ADJACENT}" in found, found
    hits = [v for v in found if v.startswith(f"{_PAGE}: [frequency] ")]
    assert len(hits) == page.count(CONVERTED_FREQUENCY)


def test_a_marker_at_the_start_or_end_of_the_file_needs_no_blank_line(tmp_path):
    page = f"{_BEGIN}\n\n{CONVERTED_FREQUENCY}\n\n{_END}"
    assert _scan(tmp_path, {_PAGE: page}) == []
    assert _scan(tmp_path, {_PAGE: page + "\n"}) == []


def test_a_whitespace_only_line_next_to_a_marker_counts_as_blank(tmp_path):
    page = _doc(f"Text.\n   \n{_BEGIN}\n\n{CONVERTED_FREQUENCY}\n\n{_END}\n\t\nMore.")
    assert _scan(tmp_path, {_PAGE: page}) == []


def test_a_valid_block_in_a_crlf_file_is_exempt(tmp_path):
    page = _doc(_block(CONVERTED_FREQUENCY)).replace("\n", "\r\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / _PAGE).write_bytes(page.encode("utf-8"))
    assert scan(tmp_path, [_PAGE]) == []


def _malformed(sentence: str) -> dict[str, tuple[dict[str, str], str, str]]:
    """Case → (files, file named, fault named)."""
    return {
        "d, a second pair": (
            {_PAGE: _doc(_block(), _block(sentence))},
            _PAGE,
            "a second pair of markers",
        ),
        "e, a begin marker without an end marker": (
            {_PAGE: _doc(_block(), _BEGIN, sentence)},
            _PAGE,
            "a begin marker has no end marker",
        ),
        "e, a begin marker without an end marker, before the pair": (
            {_PAGE: _doc(_BEGIN, sentence, _block())},
            _PAGE,
            "a begin marker has no end marker",
        ),
        "f, a full pair in another file": (
            {_PAGE: _doc(_block()), _OTHER: _doc(_block(sentence))},
            _OTHER,
            f"a marker outside {_PAGE}",
        ),
        "g, between an end marker and a later begin marker": (
            {_PAGE: _doc(_END, sentence, _BEGIN)},
            _PAGE,
            "an end marker comes before its begin marker",
        ),
        "h, an end marker without a begin marker": (
            {_PAGE: _doc(_block(), _END, sentence)},
            _PAGE,
            "an end marker has no begin marker",
        ),
    }


@pytest.mark.parametrize(
    "with_sentence", [True, False], ids=["sentence", "no-sentence"]
)
@pytest.mark.parametrize("case", list(_malformed("")))
def test_a_malformed_exemption_fails(tmp_path, case, with_sentence):
    sentence = CONVERTED_FREQUENCY if with_sentence else "Neutral text."
    files, path, fault = _malformed(sentence)[case]
    found = _scan(tmp_path, files)
    assert f"{path}: {_EXEMPTION} {fault}" in found, found
    if with_sentence:
        # No exemption is applied in a malformed file, so the sentence is reported too.
        assert f"{path}: [frequency] {CONVERTED_FREQUENCY!r}" in found


@pytest.mark.parametrize(
    "line",
    [f"  {_BEGIN}", f"{_BEGIN} trailing", f"text {_BEGIN}", f"{_BEGIN}  "],
    ids=["indented", "trailing", "leading", "trailing-space"],
)
def test_a_marker_that_is_not_a_whole_line_is_malformed(tmp_path, line):
    page = _doc(f"{line}\n\n{CONVERTED_FREQUENCY}\n\n{_END}")
    found = _scan(tmp_path, {_PAGE: page})
    assert f"{_PAGE}: {_EXEMPTION} a marker is not a whole line" in found, found
    assert f"{_PAGE}: [frequency] {CONVERTED_FREQUENCY!r}" in found


@pytest.mark.parametrize(
    ("sentence", "rule"),
    [(EXEMPTION_SPECIES, "species"), (EXEMPTION_ANCHOR, "anchor")],
)
def test_every_other_rule_applies_inside_the_block(tmp_path, sentence, rule):
    found = _scan(
        tmp_path, {_PAGE: _doc(_block(f"{sentence}\n\n{CONVERTED_FREQUENCY}"))}
    )
    assert found == [f"{_PAGE}: [{rule}] {sentence!r}"]


def test_a_line_next_to_a_marker_is_scanned_once(tmp_path):
    """Text touching a marker is reported once per rule, beside the adjacency fault."""
    page = _doc(f"{EXEMPTION_SPECIES}\n{_block()}\n{EXEMPTION_ANCHOR}")
    found = _scan(tmp_path, {_PAGE: page})
    assert found[0] == f"{_PAGE}: {_EXEMPTION} {_ADJACENT}"
    assert _rules(found[1:]) == {"species", "anchor"}
    assert len(found) == 3


def test_the_real_block_needs_the_exemption():
    """Without the exemption the committed page fails the frequency rule, inside the block
    only; with it the page passes. A copy of the block in any other file fails.
    """
    text = (_REPO / _PAGE).read_text(encoding="utf-8")
    inside = blocks.extract(text, "frequency")
    flagged = [u for u in units(inside) if frequency(u)]
    assert len(flagged) == 6
    assert [u for u in units(blocks.strip_blocks(text)) if frequency(u)] == []
    assert scan(_REPO, [_PAGE]) == []


def test_a_copy_of_the_block_elsewhere_fails(tmp_path):
    found = _scan(tmp_path, {_OTHER: _doc(blocks.render("frequency"))})
    assert len([v for v in found if "[frequency]" in v]) == 6
    assert _rules(found) == {"frequency"}


def test_a_marker_in_a_specification_is_malformed(tmp_path):
    specs, changes = tmp_path / "specs", tmp_path / "changes"
    (changes / "archive").mkdir(parents=True)
    spec = specs / "cap" / "spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(
        "# cap\n\n## Requirements\n\n### Requirement: R\n\nThe system SHALL work.\n\n"
        f"{_block()}\n\n#### Scenario: s\n\n- **Then** ok\n",
        encoding="utf-8",
    )
    found = scan_specs(specs, changes)
    assert f"spec cap: {_EXEMPTION} a marker outside {_PAGE}" in found, found


# --------------------------------------------------------------------------------------------
# Positive anchors: the corrected documents state the facts
# --------------------------------------------------------------------------------------------


def _section(path: str, heading: str) -> str:
    text = (_REPO / path).read_text(encoding="utf-8")
    start = text.index(f"\n{heading}\n")
    ends = [
        i for i in (text.find(m, start + 1) for m in ("\n## ", "\n### ")) if i != -1
    ]
    return " ".join(text[start : min(ends) if ends else None].split())


def test_section_ends_at_the_next_heading_of_either_level():
    assert _section("docs/force_surrogate/roadmap.md", "## Sweep design").endswith(
        "not a mosquito value."
    )


@pytest.mark.parametrize(
    "phrase",
    [
        "*Culex quinquefasciatus*",
        "peak-to-peak",
        "not anchored on measured mosquito kinematics",
        "time unit",
        "*Anopheles coluzzii*",
        _FLIGHT_SCALE_PAGE,
        # One per statement the force-surrogate delta requires of this section.
        "the project's own choices",
        "half-amplitudes; the peak-to-peak values are twice the levels",
        "Stroke half-amplitude φ₀",
        "Pitch half-amplitude α₀",
        "717 ± 59 Hz",
        "39° ± 4° peak-to-peak",
        "Their time unit is ℓ²ν\\*/ν",
        "The peak-to-peak stroke of every level is above it",
        "centred on the validated α₀ = 45°",
        "own choice; no value in hertz",
        "(*Nature* 544:92–95, doi:10.1038/nature21727)",
        "Its Fig. 1d prints 44° on the mosquito's stroke sector",
        "its Fig. 1c, the stroke cycle of one individual, spans a similar range",
        "This is a cited measurement, not a basis of the grid",
        "**Why f\\* has no value in hertz.** The decks are dimensionless",
        "ℓ is the physical length given to the deck's unit length",
        "So once ℓ and the fluid are chosen, ν\\* fixes the time unit",
        'The paper\'s word is "amplitude"',
        "ν is the fluid's kinematic viscosity and ν\\* is the deck's dimensionless viscosity",
        "(the simulated wing's nominal maximum chord)",
        "is above it, and above the stroke of *Anopheles coluzzii*",
    ],
)
def test_the_roadmap_home_states_the_facts(phrase):
    assert phrase in _section("docs/force_surrogate/roadmap.md", "## Sweep design")


def _raw_section(path: str, heading: str) -> str:
    text = (_REPO / path).read_text(encoding="utf-8").replace("\r\n", "\n")
    start = text.index(f"\n{heading}\n")
    ends = [
        i for i in (text.find(m, start + 1) for m in ("\n## ", "\n### ")) if i != -1
    ]
    return text[start : min(ends) if ends else None]


_HZ_VALUE = re.compile(r"\d+(?:\.\d+)?(?:\s*±\s*\d+(?:\.\d+)?)?\s*Hz\b")


def test_the_roadmap_links_to_the_table_and_converts_no_deck_frequency():
    """Spec "The roadmap links to the table and converts no deck frequency"."""
    section = _raw_section("docs/force_surrogate/roadmap.md", "## Sweep design")
    assert "](../mosquito-flight-scale.md#equivalent-frequencies)" in section
    assert [u for u in units(section) if frequency(u)] == []
    assert _HZ_VALUE.findall(section) == ["717 ± 59 Hz"]


def test_the_hertz_scan_sees_a_converted_value():
    """Positive control for the scan above (the sentence is defined in the claims file)."""
    assert _HZ_VALUE.findall(f"{CONVERTED_FREQUENCY} Bomphrey: 717 ± 59 Hz") == [
        "579.06 Hz",
        "717 ± 59 Hz",
    ]


@pytest.mark.parametrize(
    ("path", "phrases"),
    [
        ("openspec/project.md", ("*Anopheles coluzzii*", "ellipse", "quasi-steady")),
        ("README.md", ("*Anopheles coluzzii*", "quasi-steady")),
        (
            "examples/prelim_sweep/README.md",
            ("project's own choices", _FLIGHT_SCALE_PAGE),
        ),
        (
            "examples/prelim_sweep_fine/README.md",
            ("project's own choices", _FLIGHT_SCALE_PAGE),
        ),
    ],
)
def test_the_corrected_documents_state_the_facts(path, phrases):
    text = _collapsed(path)
    for phrase in phrases:
        assert phrase in text


def _comment_above(path: str, name: str) -> str:
    """The run of ``#`` lines directly above the line that assigns ``name``."""
    lines = (_REPO / path).read_text(encoding="utf-8").splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith(f"{name} = "))
    block = []
    for line in reversed(lines[:index]):
        if not line.startswith("#"):
            break
        block.append(line.lstrip("# "))
    return " ".join(" ".join(reversed(block)).split())


@pytest.mark.parametrize(
    "phrase",
    [
        "the project's own choices",
        "not anchored on measured mosquito kinematics",
        "half-amplitudes",
        _FLIGHT_SCALE_PAGE,
    ],
)
def test_the_comment_above_the_grid_constants_says_what_they_are(phrase):
    comment = _comment_above(
        "src/mosquito_cfd/force_surrogate/constants.py", "PRELIM_GRID_STROKE_AMP_DEG"
    )
    assert phrase in comment


# --------------------------------------------------------------------------------------------
# Known answers
# --------------------------------------------------------------------------------------------

# Bomphrey et al. 2017, Nature 544:92-95, doi:10.1038/nature21727: male Culex
# quinquefasciatus. The stroke mean and s.d. in degrees are from the text; they are read as
# peak-to-peak from its Fig. 1c and 1d.
BOMPHREY_STROKE_PEAK_TO_PEAK_DEG = (39.0, 4.0)


def test_every_stroke_level_is_above_the_measured_strokes():
    smallest = 2.0 * min(c.PRELIM_GRID_STROKE_AMP_DEG)
    measured = fs.SOURCED["stroke_amplitude"]
    assert measured.unit == "deg"
    assert "peak-to-peak" in measured.note
    assert smallest > measured.value
    assert smallest > measured.value + 3.0 * measured.sd
    mean, sd = BOMPHREY_STROKE_PEAK_TO_PEAK_DEG
    assert smallest > mean
    assert smallest > mean + 3.0 * sd


_KEY = re.compile(r"^\s*([\w.]+)\s*=\s*(\S+)")


def _deck_keys(path: str) -> dict[str, str]:
    keys = {}
    for line in (_REPO / path).read_text(encoding="utf-8").splitlines():
        m = _KEY.match(line.split("#", 1)[0])
        if m:
            keys[m.group(1).rsplit(".", 1)[-1]] = m.group(2)
    return keys


def test_every_deck_with_wing_motion_sets_a_dimensionless_frequency():
    decks = [p for p in tracked_files(_REPO) if "inputs.3d." in p.rsplit("/", 1)[-1]]
    moving = [p for p in decks if _deck_keys(p).get("do_prescribed_motion") == "1"]
    assert len(moving) >= 73
    for path in moving:
        frequency = _deck_keys(path).get("kinematics_frequency")
        assert frequency is not None, path
        assert 0.0 < float(frequency) <= 2.0, path


def test_reference_kinematics_requirement_gives_no_reynolds_value():
    block = _spec_claims.effective_block(
        "arbitrary-geometry", "Reference Kinematic Parameters"
    )
    assert reynolds_values(block) == []
    assert "typical tip velocit" not in block
    assert f"docs/{_FLIGHT_SCALE_PAGE}" in block
