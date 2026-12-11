"""Guard: no text says the preliminary sweep grid is anchored on a mosquito.

Change ``fix-mosquito-anchor-claims`` (#201, #237, #79). The grid's levels are the project's own
choices. Earlier text named a species no cited source measured, said the stroke levels surrounded
a stroke that is in fact a peak-to-peak value, below every level's peak-to-peak value, and gave
the dimensionless frequency a value in hertz.

This file holds the helpers, the rules and every test that needs a forbidden literal. It is the
one file the tree scan excludes, so no other test may quote the stale strings. The scan of the
repository itself is in ``test_grid_anchor_tree.py``.
"""

from __future__ import annotations

import os
import re
import subprocess
import unicodedata
from collections.abc import Callable, Iterable
from pathlib import Path

import _flight_scale_blocks
import _spec_claims
import pytest

from mosquito_cfd.force_surrogate import constants

_REPO = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------------------------
# Scope
# --------------------------------------------------------------------------------------------

OWN_PATH = "tests/test_grid_anchor_claims.py"
EXCLUDED_PREFIXES = (
    "openspec/changes/",  # active proposals and the archive
    "openspec/specs/",  # scanned as effective text by scan_specs
    "tests/fixtures/",  # frozen copies of earlier pages
)
EXCLUDED_FILES = (
    "docs/CHANGELOG.md",  # dated history; its entry must name what was wrong
    OWN_PATH,
)
BINARY_EXTENSIONS = frozenset(
    "png jpg jpeg gif ico pdf xlsx xls parquet pt pth ckpt mat npy npz".split()
)


def in_scope(posix_path: str) -> bool:
    """Whether the guard reads the tracked file at ``posix_path`` (repo-relative)."""
    if posix_path.startswith(EXCLUDED_PREFIXES) or posix_path in EXCLUDED_FILES:
        return False
    name = posix_path.rsplit("/", 1)[-1]
    return not ("." in name and name.rsplit(".", 1)[-1].lower() in BINARY_EXTENSIONS)


def tracked_files(root: Path) -> list[str]:
    """Every tracked path under ``root``, as POSIX paths (``git ls-files``)."""
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True
    ).stdout.decode("utf-8")
    return [p for p in out.split("\0") if p]


# --------------------------------------------------------------------------------------------
# Scan units
# --------------------------------------------------------------------------------------------

_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_QUOTE_MARKERS = re.compile(r"^\s*(?:>\s?)+")
_BLANK_LINES = re.compile(r"\n\s*\n")


def units(text: str) -> list[str]:
    """Split ``text`` into scan units: paragraphs, table rows and list items.

    The masculine ordinal indicator and the ring-above character are mapped to the degree sign
    before NFKC, which would otherwise turn them into a letter and a space. A line holding only
    a block-quote marker or only ``#`` counts as blank, and leading block-quote markers are
    stripped. A label in one unit never excuses a value in another.
    """
    text = text.replace("º", "°").replace("˚", "°")
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in text.split("\n"):
        if line.strip() in (">", "#"):
            lines.append("")
        else:
            lines.append(_QUOTE_MARKERS.sub("", line))
    out: list[str] = []
    for paragraph in _BLANK_LINES.split("\n".join(lines)):
        current: list[str] = []
        for line in paragraph.split("\n"):
            is_row = line.lstrip().startswith("|")
            if (is_row or _LIST_ITEM.match(line)) and current:
                out.append("\n".join(current))
                current = []
            current.append(line)
            if is_row:
                out.append("\n".join(current))
                current = []
        if current:
            out.append("\n".join(current))
    return [u.strip("\n") for u in out if u.strip()]


# --------------------------------------------------------------------------------------------
# Rules (design D4). Each takes one unit and says whether it fires.
# --------------------------------------------------------------------------------------------

GENUS = "aedes"
EPITHET = "aegypti"
OLD_PREFIX = "AEDES_"
_I = re.IGNORECASE

_SPECIES = re.compile(rf"\b{GENUS}\b|\b{EPITHET}\b", _I)
_IDENT = re.compile(rf"(?<![a-z0-9])(?:{GENUS}|{EPITHET})_", _I)
_DEGREE_UNITS = ("°", r"deg\b", r"degrees?\b", "-degree")
_D39_HEAD = r"(?<![\w.])39(?:\.0)?(?:\s*±\s*\d+(?:\.\d+)?)?\s*"
_D39_TAIL = r"(?!\s*(?-i:C)(?![A-Za-z]))"
_D39 = re.compile(f"{_D39_HEAD}(?:{'|'.join(_DEGREE_UNITS)}){_D39_TAIL}", _I)
_LABEL = re.compile(r"peak[- –]to[- –]peak|total stroke", _I)
_HALF = re.compile(
    r"±\s*39(?:\.0)?(?!\d|\.\d)"
    r"|(?:φ0|φ_0|phi_?0|phi_amp|half-amplitude)"
    # One whitespace run per gap: three adjacent optional \s* backtrack cubically on spaces.
    r"\s*(?:(?:=|:|≈|~|of|is|was)\s*)?(?:±\s*)?39(?:\.0)?(?!\d|\.\d)",
    _I,
)
_ENCL = re.compile(r"bracket\w*", _I)
_BOMPHREY = re.compile("Bomphrey", _I)
_ANCHOR = re.compile(
    r"biologically[-\s]+anchored|mosquito[-\s]+anchored|(?<![a-z])re(?:-\s*)?anchor\w*",
    _I,
)
# f* itself after a non-word character; f_star and fstar also after an underscore, as in
# the repo's own names (frequency_fstar, VALIDATED_F_STAR).
_FSTAR_SRC = r"(?:(?<!\w)f\\?\*|(?<![A-Za-z0-9])(?:f_star|fstar)(?![a-z]))"
_FSTAR = re.compile(_FSTAR_SRC, _I)
_FHZ = re.compile(_FSTAR_SRC + r".{0,60}?\d+(?:\.\d+)?\s*Hz", _I)


def _hz_token(numbers: str) -> re.Pattern[str]:
    # The number may not follow a letter, a digit or a dot, and Hz must stand alone, so base64 data such as
    # "825z5kvJdT3l55YJhz" does not match.
    n = rf"(?<![A-Za-z\d.])(?:{numbers})(?![\d.])"
    hz = r"(?<![A-Za-z])Hz(?![A-Za-z0-9])"
    return re.compile(rf"{n}.{{0,20}}{hz}|{hz}.{{0,20}}{n}", _I)


_HZ_PRODUCTS = _hz_token("609|825")  # the outer f* levels times Bomphrey's frequency
_HZ_BOMPHREY = _hz_token("717")


def _one_line(unit: str) -> str:
    return " ".join(unit.split("\n"))


def species(unit: str) -> bool:
    """The genus or the epithet, as a whole word in any case."""
    return bool(_SPECIES.search(unit))


def identifier(unit: str) -> bool:
    """The genus or the epithet joined to an underscore, as in the earlier constant prefix."""
    return bool(_IDENT.search(unit))


def stroke_label(unit: str) -> bool:
    """A 39-degree value in a unit that says neither "peak-to-peak" nor "total stroke"."""
    return bool(_D39.search(unit)) and not _LABEL.search(unit)


def half_amplitude(unit: str) -> bool:
    """39 written as a half-amplitude: after a plus-minus sign or a half-amplitude name."""
    return bool(_HALF.search(unit))


def enclosure(unit: str) -> bool:
    """The enclosure verb in a unit that also has a 39-degree value or Bomphrey's name."""
    return bool(_ENCL.search(unit)) and bool(
        _D39.search(unit) or _BOMPHREY.search(unit)
    )


def anchor(unit: str) -> bool:
    """The phrases that called the grid anchored on biology or on a mosquito."""
    return bool(_ANCHOR.search(unit))


def frequency(unit: str) -> bool:
    """A value in hertz given to f*, or one of the earlier hertz equivalents."""
    flat = _one_line(unit)
    return bool(
        _FHZ.search(flat)
        or _HZ_PRODUCTS.search(flat)
        or (_HZ_BOMPHREY.search(flat) and _FSTAR.search(flat))
    )


RULES: dict[str, Callable[[str], bool]] = {
    "species": species,
    "identifier": identifier,
    "stroke label": stroke_label,
    "half-amplitude": half_amplitude,
    "enclosure": enclosure,
    "anchor": anchor,
    "frequency": frequency,
}

# (file, phrase) pairs whose phrase may name the species in that file. Empty at merge.
ALLOWLIST: frozenset[tuple[str, str]] = frozenset()


def _hits(text: str, excused: Iterable[str] = ()) -> list[tuple[str, str]]:
    """``(rule, unit)`` for every rule that fires on a unit of ``text``.

    The one loop both :func:`fired` and the scans use. An excused phrase is removed before the
    species rule only; no other rule is ever excused.
    """
    found = []
    for unit in units(text):
        for name, rule in RULES.items():
            subject = unit
            if name == "species":
                for phrase in excused:
                    # A space, not "", so the text either side cannot join into one word.
                    subject = subject.replace(phrase, " ")
            if rule(subject):
                found.append((name, unit))
    return found


def fired(text: str) -> set[str]:
    """The rules that fire on any unit of ``text``, by the path a scanned file takes."""
    return {name for name, _ in _hits(text)}


def _violations(
    label: str,
    text: str,
    excused: Iterable[str] = (),
    skipped: frozenset[str] = frozenset(),
) -> list[str]:
    return [
        f"{label}: [{name}] {unit[:200]!r}"
        for name, unit in _hits(text, excused)
        if name not in skipped
    ]


# --------------------------------------------------------------------------------------------
# The frequency-table exemption (add-mosquito-reference-point, design D4)
# --------------------------------------------------------------------------------------------

EXEMPT_PATH = "docs/mosquito-flight-scale.md"
EXEMPT_RULE = "frequency"
_EXEMPT_BEGIN = _flight_scale_blocks.begin("frequency")
_EXEMPT_END = _flight_scale_blocks.end("frequency")
_EXEMPTION = "frequency exemption"


def exemption_segments(
    path: str | None, text: str
) -> tuple[list[str], list[tuple[str, frozenset[str]]]]:
    """Malformed-exemption faults, and ``(segment, rules skipped)`` pairs covering ``text``.

    Only the lines strictly between the one pair of whole-line ``frequency`` markers of
    :data:`EXEMPT_PATH` skip :data:`EXEMPT_RULE`. The text is split at both marker lines, so
    no scan unit runs across one. Any fault (a marker in another file, a marker that is not a
    whole line, a second pair, a missing or misplaced marker) is reported and the whole file
    is scanned with every rule: the exemption fails closed.
    """
    whole: list[tuple[str, frozenset[str]]] = [(text, frozenset())]
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    events: list[tuple[int, bool]] = []  # (line index, is_begin)
    faults: list[str] = []
    for i, line in enumerate(lines):
        for marker, is_begin in ((_EXEMPT_BEGIN, True), (_EXEMPT_END, False)):
            if marker in line:
                if line != marker:
                    faults.append("a marker is not a whole line")
                # The scan's units join touching lines into one paragraph, so the line
                # outside each marker must be blank (or absent) for the block to stay apart.
                outside = i - 1 if is_begin else i + 1
                if 0 <= outside < len(lines) and lines[outside].strip():
                    faults.append("a line next to a marker is not blank")
                events.append((i, is_begin))
    if not events:
        return [], whole
    if path != EXEMPT_PATH:
        return [f"a marker outside {EXEMPT_PATH}"], whole
    pairs = []
    open_at = None
    for n, (i, is_begin) in enumerate(events):
        if is_begin:
            if open_at is not None:
                faults.append("a begin marker has no end marker")
            open_at = i
        elif open_at is not None:
            pairs.append((open_at, i))
            open_at = None
        elif any(b for _, b in events[n + 1 :]):
            faults.append("an end marker comes before its begin marker")
        else:
            faults.append("an end marker has no begin marker")
    if open_at is not None:
        faults.append("a begin marker has no end marker")
    if len(pairs) > 1:
        faults.append("a second pair of markers")
    if faults:
        return list(dict.fromkeys(faults)), whole
    start, stop = pairs[0]
    # The marker lines themselves are fixed text and belong to no segment.
    return [], [
        ("\n".join(lines[:start]), frozenset()),
        ("\n".join(lines[start + 1 : stop]), frozenset({EXEMPT_RULE})),
        ("\n".join(lines[stop + 1 :]), frozenset()),
    ]


def _file_violations(
    label: str, path: str | None, text: str, excused: Iterable[str]
) -> list[str]:
    """Every violation in one file's ``text``, with the frequency-table exemption applied."""
    faults, segments = exemption_segments(path, text)
    found = [f"{label}: [{_EXEMPTION}] {fault}" for fault in faults]
    for segment, skipped in segments:
        found.extend(_violations(label, segment, excused, skipped))
    return found


def scan(
    root: Path,
    paths: Iterable[str],
    allowlist: frozenset[tuple[str, str]] = ALLOWLIST,
    scanned: list[str] | None = None,
) -> list[str]:
    """Violations in the in-scope files among ``paths`` (POSIX, relative to ``root``).

    A path out of scope is not read. An in-scope file that is missing, unreadable (a directory
    entry) or not UTF-8 is a violation, never a skip. Each file whose text was scanned is
    appended to ``scanned``, when given, so a test can check what was read.
    """
    found = []
    for path in paths:
        if not in_scope(path):
            continue
        try:
            text = (root / path).read_text(encoding="utf-8")
        except FileNotFoundError:
            found.append(f"{path}: tracked file is missing from disk")
            continue
        except UnicodeDecodeError:
            found.append(f"{path}: file is not UTF-8")
            continue
        except OSError as err:
            # A directory entry, such as a submodule or a symlink to a directory.
            found.append(f"{path}: cannot be read ({type(err).__name__})")
            continue
        excused = [phrase for file, phrase in allowlist if file == path]
        found.extend(_file_violations(path, path, text, excused))
        if scanned is not None:
            scanned.append(path)
    return found


_REQUIREMENT = re.compile(r"^###\s+Requirement:", re.MULTILINE)


def scan_specs(
    specs_dir: Path, changes_dir: Path, scanned: list[str] | None = None
) -> list[str]:
    """Violations in the effective text of every capability under ``specs_dir``.

    The effective text is the live requirements with every active change's delta applied. The
    text before a live spec's first requirement is scanned too. A non-blank line of a live spec
    that is in neither is a violation, so a section added later cannot go unscanned. Each
    capability scanned is appended to ``scanned``, when given.
    """
    found = []
    for spec in sorted(specs_dir.glob("*/spec.md")):
        capability = spec.parent.name
        live = spec.read_text(encoding="utf-8").replace("\r\n", "\n")
        first = _REQUIREMENT.search(live)
        preamble = live[: first.start()] if first else live
        blocks = _spec_claims.requirement_blocks(live)
        covered = set(preamble.split("\n"))
        for block in blocks.values():
            covered.update(block.split("\n"))
        for line in live.split("\n"):
            if line.strip() and line not in covered:
                found.append(
                    f"{capability}: live spec line is outside the scan: {line[:120]!r}"
                )
        effective = _spec_claims.effective_text(
            capability, specs_dir=specs_dir, changes_dir=changes_dir
        )
        # A specification is never the page (path None), so a marker in one is a fault.
        found.extend(
            _file_violations(
                f"spec {capability}",
                None,
                effective + "\n\n" + preamble,
                (),
            )
        )
        if scanned is not None:
            scanned.append(capability)
    return found


_RE_NAME = re.compile(r"Re_\w+")
_RE_MENTION = re.compile(r"\bRe\b|Re_\w+|Reynolds")
_SENTENCE_END = re.compile(r"(?<=[.?!])\s+(?=[A-Z*`#])")


def reynolds_values(block: str) -> list[str]:
    """Sentences of ``block`` that give a Reynolds number a numerical value.

    A sentence that names a Reynolds number (``Re``, ``Re_L``, "Reynolds") must hold no digit
    outside those names.
    """
    found = []
    for paragraph in _BLANK_LINES.split(block.replace("\r\n", "\n")):
        for sentence in _SENTENCE_END.split(" ".join(paragraph.split())):
            if _RE_MENTION.search(sentence) and re.search(
                r"\d", _RE_NAME.sub("", sentence)
            ):
                found.append(sentence)
    return found


# --------------------------------------------------------------------------------------------
# The constants
# --------------------------------------------------------------------------------------------

_SPECIES_NAMES = (
    GENUS,
    EPITHET,
    "culex",
    "quinquefasciatus",
    "anopheles",
    "coluzzii",
    "gambiae",
    "mosquito",
)


def test_old_constant_names_are_gone():
    for suffix in ("STROKE_AMP_DEG", "FREQUENCY_FSTAR", "PITCH_AMP_DEG"):
        assert not hasattr(constants, OLD_PREFIX + suffix)


# The mosquito reference point (add-mosquito-reference-point, #201): the rounded matched point
# of the Anopheles coluzzii comparison, so these names state a true source. Exactly these four.
REFERENCE_POINT_NAMES = frozenset(
    {
        "MOSQUITO_REF_PHI_AMP_DEG",
        "MOSQUITO_REF_NU_STAR",
        "MOSQUITO_REF_F_STAR",
        "MOSQUITO_REF_PITCH_AMP_DEG",
    }
)


def species_named(names: Iterable[str]) -> list[str]:
    """The names that carry a species word, other than the four reference-point names."""
    return [
        name
        for name in names
        if name not in REFERENCE_POINT_NAMES
        and any(word in name.lower() for word in _SPECIES_NAMES)
    ]


def test_no_constant_is_named_after_a_species():
    assert species_named(dir(constants)) == []
    # The exemption is used: all four reference-point names exist in the module.
    assert REFERENCE_POINT_NAMES <= set(dir(constants))


@pytest.mark.parametrize(
    "name",
    [
        "MOSQUITO_REF_REYNOLDS",
        "MOSQUITO_REF_NU_STAR_2",
        "MOSQUITO_STROKE_AMP_DEG",
        "COLUZZII_FREQUENCY",
        "REF_MOSQUITO_NU_STAR",
    ],
)
def test_only_the_four_reference_names_are_exempt(name):
    assert species_named([*REFERENCE_POINT_NAMES, name]) == [name]


# --------------------------------------------------------------------------------------------
# Rules: each sentence fires exactly the rule it is listed under
# --------------------------------------------------------------------------------------------

_MUST_FIRE = {
    "species": (
        "the aedes grid",
        "The AEDES grid",
        "an *Aedes aegypti* wing",
        "the aegypti levels",
        "the AEGYPTI levels",
    ),
    "identifier": (
        "the `AEDES_*` constants",
        "see AEDES_`STROKE`",
        "constants.AEDES_STROKE_AMP_DEG",
        "aegypti_levels",
        "AEGYPTI_LEVELS",
    ),
    "stroke label": (
        "a stroke of 39° compared with ours",
        "the 39° total sweep",
        "39° Culex stroke",
        "a stroke amplitude of 39 ± 4° in male Culex",
        "| Stroke amplitude | 39±4° | 2017 |",
        "a 39.0° stroke",
        "the 39-degree stroke",
        "a stroke of 39 DEG compared with ours",
    ),
    "half-amplitude": (
        "±39",
        "φ₀ = 39",
        "the value was φ₀ = 39.",
        "phi0 = 39.0",
        "the half-amplitude is 39.0 in that file",
        "phi_amp: 39,",
        "φ_0 = 39",
        "PHI_0 = 39",
        "Half-amplitude of 39",
    ),
    "enclosure": (
        "the levels bracket Bomphrey's stroke",
        "the levels bracket the 39° peak-to-peak stroke",
        "levels bracketing bomphrey",
        "the levels BRACKET BOMPHREY's stroke",
    ),
    "anchor": (
        "a biologically-anchored grid",
        "a biologically anchored grid",
        "the mosquito-anchored grid",
        "the mosquito anchored grid",
        "the sweep re-anchors on it",
        "the sweep re-anchored on it",
        "re-anchoring the sweep",
        "the grid is biologically\nanchored on the insect",
        "the mosquito-\nanchored grid",
        "the sweep reanchors on it",
        "the sweep re-\nanchors on it",
        "- the sweep re-\n  anchors on it",
        "the sweep re-\n\tanchors on it",
        "the sweep re-\n        anchors on it",
        "Re-anchoring the sweep",
        "a Biologically-Anchored grid",
        "## Mosquito-Anchored Sweep",
        "call do_reanchor() here",
    ),
    "frequency": (
        "f* = 1.0 corresponds to\n717 Hz",
        "f* = 1.0 corresponds to\nabout 700 Hz",
        "f\\* = 1.0 is about 700 Hz",
        "f_star 1.15, or 825 Hz",
        "f_star 1.0 is 700 Hz",
        "fstar = 1 is 700 Hz",
        "frequency_fstar = 1.0 corresponds to 700 Hz",
        "VALIDATED_F_STAR = 1.0  # 700 Hz",
        "F_STAR_DEFAULT = 1.0  # 700 Hz",
        "f* = 1.0, which in the old notes corresponded to 700 Hz",
        "(609/825 Hz)",
        "(609 hz)",
        "about 825 Hz",
        "Hz: 609",
        "the 825Hz level",
        "FREQ_825_HZ",
        # The windows at their limits; the must-pass list holds each one character beyond.
        "f*" + "a" * 60 + "700 Hz",
        "609" + "-" * 20 + "Hz",
        "Hz" + "-" * 20 + "609",
        "Bomphrey's 717 Hz corresponds to f* = 1.0.",
        "f* = 1 is 700 HZ",
        "717 Hz corresponds to F_STAR = 1",
        "FSTAR = 1 is 700 Hz",
        "the 825x Hz level",
    ),
}


@pytest.mark.parametrize(
    ("rule", "text"),
    [(rule, text) for rule, texts in _MUST_FIRE.items() for text in texts],
)
def test_each_sentence_fires_only_its_rule(rule, text):
    assert fired(text) == {rule}


def test_every_rule_has_a_sentence():
    assert set(_MUST_FIRE) == set(RULES)


# Sentences for the frequency-table exemption (add-mosquito-reference-point, design D4). They
# are defined here, the one file the scan excludes, and imported by test_grid_anchor_tree.py.
CONVERTED_FREQUENCY = "At this length and fluid, f* = 1.0 is 579.06 Hz."
EXEMPTION_SPECIES = "the aedes grid"
EXEMPTION_ANCHOR = "a Biologically-Anchored grid"


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        (CONVERTED_FREQUENCY, "frequency"),
        (EXEMPTION_SPECIES, "species"),
        (EXEMPTION_ANCHOR, "anchor"),
    ],
)
def test_the_exemption_sentences_fire_only_their_rule(text, rule):
    assert fired(text) == {rule}


# The coarse corpus README's earlier note on the kinematics, as it stood.
_OLD_README_NOTE = (
    "**Note on the kinematics.** The validated demo (`examples/flapping_wing/`) uses a **70°** "
    "stroke —\na generic large-amplitude case. This sweep deliberately re-anchors on the *Aedes* "
    "39° stroke\n(Bomphrey 2017), which the {35, 45, 55}° levels bracket."
)


def test_the_old_readme_note_fires_four_rules():
    assert len(units(_OLD_README_NOTE)) == 1
    assert fired(_OLD_README_NOTE) == {"species", "stroke label", "enclosure", "anchor"}


@pytest.mark.parametrize(
    "unit_text", ["39°", "39 deg", "39 degree", "39 degrees", "39-degree", "39º", "39˚"]
)
def test_every_degree_unit_is_recognised_through_units(unit_text):
    assert fired(f"a stroke of {unit_text} was measured") == {"stroke label"}


# The docs are required to make these statements, or text like them is already in the tree.
_MUST_PASS = (
    "39 %",
    "about ~39; then",
    "139° and 1.39°",
    "#39",
    "39 °C",
    "39°C.",
    "1609 Hz",
    "495.825 Hz",
    "8250 Hz",
    "717 ± 59 Hz",
    "φ₀ ≈ 19.5°",
    "39.5°",
    "phi0 = 39.5",
    "f* is dimensionless. " + "x" * 61 + " The mosquito flaps at 579 Hz.",
    "AAAAAAAEDEsifHS and QWxsAEDESx",
    "825z5kvJdT3l55YJhz and 609h3+eVmJhZ",
    "Q825q0Hzk and x609yHZ2",
    "39° ± 4° peak-to-peak",
    "Bomphrey's 39° ± 4° is peak to peak.",
    "a 39° peak–to–peak stroke",
    "The total stroke sweep is 1.8–2.8\ntimes the 39° measured in male *Culex*",
    "| Frequency | 579 Hz | f* 0.85, 1.0, 1.15 | f* 1.0 |",
    "| Frequency | 579 ± 38 Hz | f\\* 0.85 to 1.15 |",
    "φ₀ ≈ 19.5° (Bomphrey's 39° peak-to-peak)",
    "the half-amplitude of Bomphrey's 39° peak-to-peak stroke is 19.5°",
    "The levels are not anchored on measured mosquito kinematics.",
    "anchored to the hinge",
    "Comparing f* with Hz needs a chosen time scale",
    # Controls for each boundary in the patterns.
    "609 samples were taken over a long while at 50 Hz",
    "a footnote mark: shelf* (sampled at 600 Hz)",
    "paraedes_x",
    "buff_star 1.0 is 700 Hz",
    "t_f_start = 0  # sampled at 50 Hz",
    "T_F_START = 0  # sampled at 50 Hz",
    "a 39° PEAK-TO-PEAK stroke",
    "the 39° TOTAL STROKE",
    "x_f* is 700 Hz",
    "2fstar is 700 Hz",
    "the pre-anchored hinge and a preanchored mesh",
    "THE PRE-ANCHORED HINGE",
    "kQ825+Hz/a",
    "the 825 Hz7 and 609 Hzq",
    "f*" + "a" * 61 + "7 Hz",
    "609" + "-" * 21 + "Hz",
    "Hz" + "-" * 21 + "609",
    "a 825.5 Hz tone",
    "the T39° probe",
    # Sentences this change writes.
    "# They are the project's own choices and are not anchored on\n"
    "# measured mosquito kinematics. The stroke and pitch levels are half-amplitudes (phi_0 and\n"
    "# alpha_0; the peak-to-peak values are twice the levels), and f* is dimensionless.",
    "the CFL-WORST config of the 27-config preliminary grid",
    "Defaults to the preliminary-grid levels.",
    "**What was measured.** Bomphrey et al. 2017 (*Nature* 544:92–95, doi:10.1038/nature21727)\n"
    "measured male *Culex quinquefasciatus*: a wingbeat frequency of 717 ± 59 Hz and a stroke of\n"
    "39° ± 4° peak-to-peak, so φ₀ ≈ 19.5°. The peak-to-peak stroke of every level is above it.",
    "**Why f\\* has no value in hertz.** The decks are dimensionless. Their time unit is "
    "ℓ²ν\\*/ν. So once ℓ and the fluid are chosen, ν\\* fixes the time unit.",
    "| Dimensionless frequency f\\* | **{0.85, 1.0, 1.15}** | own choice; no value in hertz |",
    "> **Provenance note.** The validated demo run uses φ₀ = 70° (140° peak-to-peak), a generic\n"
    "> large-amplitude case, not a mosquito value.",
    "> **Note on the kinematics.** These levels are the project's own choices; they are not\n"
    "> measured mosquito kinematics.",
    "f\\* has no value in hertz until a wing size and a fluid are chosen, which with ν\\*, the\n"
    "deck's dimensionless viscosity, fix the time unit. Bomphrey et al. 2017 measured male\n"
    "*Culex*, not *Anopheles*.",
)


@pytest.mark.parametrize("text", _MUST_PASS)
def test_look_alikes_and_corrected_text_pass(text):
    assert fired(text) == set()


@pytest.mark.parametrize("name", ["phi0", "half-amplitude", "PHI_AMP"])
def test_half_amplitude_rule_is_linear_in_padding(name):
    import time

    text = name + " " * 1500 + "x"
    start = time.perf_counter()
    assert not half_amplitude(text)
    # Linear matching takes well under a millisecond; the cubic pattern took seconds.
    assert time.perf_counter() - start < 0.5


@pytest.mark.parametrize(
    "text",
    [
        "phi0=39",
        "phi0 = 39",
        "phi0   :   39",
        "φ₀ ≈ ±39",
        "φ₀ ≈ 39",
        "phi0 ±39",
        "phi0 ± 39.0",
        "half-amplitude of 39",
        "half-amplitude is39",
        "half-amplitude was 39",
        "phi_amp ~ 39",
    ],
)
def test_half_amplitude_spacing_forms_fire(text):
    assert half_amplitude(units(text)[0])


def test_total_alone_and_a_word_starting_with_c_do_not_excuse():
    assert fired("the 39° total sweep") == {"stroke label"}
    assert fired("39° compared with ours") == {"stroke label"}
    assert fired("39° c is not a temperature") == {"stroke label"}
    assert fired("39° Celsius-like words") == {"stroke label"}


# --------------------------------------------------------------------------------------------
# Units
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "| stroke | 39° |\n| note | peak-to-peak |",
        "- a stroke of 39°\n- measured peak-to-peak",
        "1. a stroke of 39°\n2) measured peak-to-peak",
        "A stroke of 39°.\n\nIt is peak-to-peak.",
        "> - a stroke of 39°\n> - measured peak-to-peak",
        "> | stroke | 39° |\n> | note | peak-to-peak |",
        "> A stroke of 39°.\n>\n> It is peak-to-peak.",
        "| stroke (peak-to-peak) | value |\n|---|---|\n| Culex | 39° |",
        "# A stroke of 39°.\n#\n# It is peak-to-peak.",
        "  | stroke | 39° |\n  | note | peak-to-peak |",
    ],
)
def test_a_label_in_another_unit_does_not_excuse(text):
    assert fired(text) == {"stroke label"}


def test_a_label_in_the_same_unit_excuses():
    assert fired("The total stroke\nis 39° here.") == set()
    assert fired("- a stroke of 39°,\n  measured peak-to-peak") == set()
    assert fired("> a stroke of 39°,\n> measured peak-to-peak") == set()


def test_units_are_the_same_for_both_line_endings():
    text = "one\ntwo\n\n| a |\n| b |\n\n- x\n  y\n- z\n"
    assert units(text.replace("\n", "\r\n")) == units(text)
    assert units(text) == ["one\ntwo", "| a |", "| b |", "- x\n  y", "- z"]


# --------------------------------------------------------------------------------------------
# Scope
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("openspec/changes/archive/2026-01-01-x/proposal.md", False),
        ("openspec/changes/add-apex-benchmarking/proposal.md", False),
        ("openspec/specs/force-surrogate/spec.md", False),
        ("docs/CHANGELOG.md", False),
        ("tests/fixtures/flight_scale/page.md", False),
        ("tests/test_grid_anchor_claims.py", False),
        ("docs/figures/a.PNG", False),
        ("experiments/data/arr.npz", False),
        ("examples/other/test_grid_anchor_claims.py", True),
        ("docs/notes/tests/fixtures/copy.md", True),
        ("tests/test_grid_anchor_tree.py", True),
        ("openspec/project.md", True),
        ("README.md", True),
        ("src/mosquito_cfd/force_surrogate/constants.py", True),
        ("docs/force_surrogate/roadmap.md", True),
        ("examples/prelim_sweep/inputs/inputs.3d.s35_f085_p30", True),
        ("examples/heaving_ellipsoid/inputs.3d.heaving_ellipsoid", True),
        ("cluster/argo/scripts/submit_workflow.sh", True),
        ("benchmarks/METHODS.md", True),
        ("scripts/run.py", True),
        ("docker/Dockerfile.fp64", True),
        (".claude/commands/review-pr.md", True),
        (".github/workflows/ci.yml", True),
        ("docs/CHANGELOG.md.bak", True),
        ("pyproject.toml", True),
    ],
)
def test_in_scope(path, expected):
    assert in_scope(path) is expected


# --------------------------------------------------------------------------------------------
# scan, on a temporary tree
# --------------------------------------------------------------------------------------------


def _write(root: Path, path: str, data: str | bytes) -> str:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        target.write_bytes(data)
    else:
        target.write_text(data, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("rule", "text"),
    [(rule, text) for rule, texts in _MUST_FIRE.items() for text in texts],
)
def test_scan_reports_each_rule_on_a_scanned_file(tmp_path, rule, text):
    path = _write(tmp_path, "docs/page.md", f"Intro.\n\n{text}\n")
    found = scan(tmp_path, [path])
    assert {v.split("[", 1)[1].split("]", 1)[0] for v in found} == {rule}


def test_scan_reports_file_rule_and_unit(tmp_path):
    long_unit = "- Bomphrey et al. (2017). Kinematics (phi_0=39 deg) " + "x" * 300
    path = _write(tmp_path, "examples/a/README.md", "Fine.\n\n" + long_unit + "\n")
    found = scan(tmp_path, [path])
    assert len(found) == 2
    assert all(v.startswith("examples/a/README.md: [") for v in found)
    assert {v.split("[")[1].split("]")[0] for v in found} == {
        "stroke label",
        "half-amplitude",
    }
    assert repr(long_unit[:200]) in found[0]
    assert long_unit[:201] not in found[0]


def test_scan_fails_on_a_file_that_is_not_utf8(tmp_path):
    path = _write(tmp_path, "docs/latin1.md", "caf\xe9".encode("latin-1"))
    assert scan(tmp_path, [path]) == ["docs/latin1.md: file is not UTF-8"]


def test_scan_fails_on_a_tracked_file_missing_from_disk(tmp_path):
    assert scan(tmp_path, ["docs/gone.md"]) == [
        "docs/gone.md: tracked file is missing from disk"
    ]


def test_scan_does_not_read_what_is_out_of_scope(tmp_path):
    paths = [
        _write(tmp_path, "docs/figure.png", b"\xff\xfe aedes"),
        _write(tmp_path, "tests/fixtures/old.md", b"\xff aedes"),
        _write(tmp_path, "openspec/changes/x/proposal.md", "the Aedes grid"),
        _write(tmp_path, "docs/CHANGELOG.md", "the Aedes grid"),
        _write(tmp_path, OWN_PATH, "the Aedes grid"),
        "openspec/changes/archive/moved-away.md",
    ]
    assert scan(tmp_path, paths) == []


def test_scan_reads_a_file_with_the_guards_basename_elsewhere(tmp_path):
    path = _write(tmp_path, "examples/test_grid_anchor_claims.py", "# the Aedes grid\n")
    assert len(scan(tmp_path, [path])) == 1


def test_the_allowlist_is_narrow(tmp_path):
    phrase = "formerly called the Aedes grid"
    a = _write(tmp_path, "docs/a.md", f"It was {phrase}.\n")
    b = _write(tmp_path, "docs/b.md", f"It was {phrase}.\n")
    c = _write(tmp_path, "docs/c.md", f"It was {phrase}.\n\nAn Aedes wing.\n")
    d = _write(tmp_path, "docs/d.md", f"It was {phrase}, AEDES_X.\n")
    allow = frozenset(
        {("docs/a.md", phrase), ("docs/c.md", phrase), ("docs/d.md", phrase)}
    )
    assert scan(tmp_path, [a], allow) == []
    assert len(scan(tmp_path, [a])) == 1
    assert len(scan(tmp_path, [b], allow)) == 1
    assert len(scan(tmp_path, [c], allow)) == 1
    found = scan(tmp_path, [d], allow)
    assert len(found) == 1 and "[identifier]" in found[0]
    e = _write(tmp_path, "docs/e.md", "The AEDES_X name.\n")
    found = scan(tmp_path, [e], frozenset({("docs/e.md", "AEDES_X")}))
    assert len(found) == 1 and "[identifier]" in found[0]


def test_an_excused_phrase_cannot_hide_a_neighbouring_mention(tmp_path):
    path = _write(
        tmp_path, "docs/j.md", "The Aedes (formerly the Aedes grid) levels.\n"
    )
    found = scan(tmp_path, [path], frozenset({(path, " (formerly the Aedes grid) ")}))
    assert len(found) == 1 and "[species]" in found[0]


def test_scan_reports_a_directory_entry(tmp_path):
    (tmp_path / "vendor" / "sub").mkdir(parents=True)
    assert scan(tmp_path, ["vendor/sub"]) == [
        "vendor/sub: cannot be read ("
        + ("PermissionError" if os.name == "nt" else "IsADirectoryError")
        + ")"
    ]


def test_the_allowlist_is_empty():
    assert ALLOWLIST == frozenset()


def test_tracked_files_fails_outside_a_checkout(tmp_path, monkeypatch):
    # Stop git's repository discovery at tmp_path, and drop variables a git hook sets, so an
    # enclosing repository cannot be found (as in tests/test_git_dirty.py).
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    target = tmp_path / "not-a-repo"
    target.mkdir()
    with pytest.raises(subprocess.CalledProcessError):
        tracked_files(target)


# --------------------------------------------------------------------------------------------
# scan_specs, on a temporary specification tree
# --------------------------------------------------------------------------------------------

_SPEC_HEAD = "# cap\n\n## Purpose\n\nA purpose.\n\n## Requirements\n\n"


def _requirement(name: str, body: str) -> str:
    return f"### Requirement: {name}\n\n{body}\n\n#### Scenario: s\n\n- **Then** ok\n"


def _spec_tree(
    tmp_path: Path, live: dict[str, str], changes: dict[str, dict[str, str]]
) -> tuple[Path, Path]:
    specs, changes_dir = tmp_path / "specs", tmp_path / "changes"
    specs.mkdir()
    (changes_dir / "archive").mkdir(parents=True)
    for capability, text in live.items():
        _write(specs, f"{capability}/spec.md", text)
    for change, deltas in changes.items():
        for capability, text in deltas.items():
            _write(changes_dir, f"{change}/specs/{capability}/spec.md", text)
    return specs, changes_dir


_STALE = _requirement("Grid", "The Aedes grid SHALL exist.")
_CLEAN = _requirement("Other", "The system SHALL work.")


def test_scan_specs_fails_on_a_phrase_in_a_live_requirement(tmp_path):
    specs, changes = _spec_tree(
        tmp_path, {"cap": _SPEC_HEAD + _STALE + "\n" + _CLEAN}, {}
    )
    found = scan_specs(specs, changes)
    assert len(found) == 1 and found[0].startswith("spec cap: [species]")


def test_scan_specs_passes_once_an_active_change_removes_the_requirement(tmp_path):
    delta = "## REMOVED Requirements\n\n### Requirement: Grid\n\n**Reason**: wrong.\n"
    specs, changes = _spec_tree(
        tmp_path, {"cap": _SPEC_HEAD + _STALE + "\n" + _CLEAN}, {"chg": {"cap": delta}}
    )
    assert scan_specs(specs, changes) == []


def test_scan_specs_reads_added_and_modified_text_of_a_change(tmp_path):
    delta = "## MODIFIED Requirements\n\n" + _requirement(
        "Other", "The mosquito-anchored system SHALL work."
    )
    specs, changes = _spec_tree(
        tmp_path, {"cap": _SPEC_HEAD + _CLEAN}, {"chg": {"cap": delta}}
    )
    found = scan_specs(specs, changes)
    assert len(found) == 1 and "[anchor]" in found[0]


def test_scan_specs_reads_the_text_before_the_first_requirement(tmp_path):
    head = _SPEC_HEAD.replace("A purpose.", "The Aedes grid.")
    specs, changes = _spec_tree(tmp_path, {"cap": head + _CLEAN}, {})
    found = scan_specs(specs, changes)
    assert len(found) == 1 and "[species]" in found[0]


def test_scan_specs_reads_every_capability(tmp_path):
    specs, changes = _spec_tree(
        tmp_path, {"aaa": _SPEC_HEAD + _CLEAN, "zzz": _SPEC_HEAD + _STALE}, {}
    )
    found = scan_specs(specs, changes)
    assert len(found) == 1 and found[0].startswith("spec zzz:")


def test_scan_specs_fails_on_a_section_after_the_requirements(tmp_path):
    live = _SPEC_HEAD + _CLEAN + "\n## Notes\n\nUnscanned text.\n"
    specs, changes = _spec_tree(tmp_path, {"cap": live}, {})
    found = scan_specs(specs, changes)
    assert found == [
        "cap: live spec line is outside the scan: '## Notes'",
        "cap: live spec line is outside the scan: 'Unscanned text.'",
    ]


# --------------------------------------------------------------------------------------------
# The Reynolds helper
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "The wing runs at Re ≈ 150.",
        "Re is 100–300 for typical tip velocities.",
        "A Reynolds number of about 100 is used.",
        "**Then** Re_L is 71",
    ],
)
def test_reynolds_helper_rejects_a_value(text):
    assert reynolds_values("The default is 600 Hz. " + text) == [text]


def test_reynolds_helper_accepts_names_and_other_numbers():
    block = (
        "The default frequency is 600 (van Veen et al. 2022, p. A3-9).\n\n"
        "**And** it points to the page, where Re_L and Re_P are defined with their speed,\n"
        "their length and their viscosity\n\n"
        "**When** it is searched for a numerical Reynolds number or range"
    )
    assert reynolds_values(block) == []


# --------------------------------------------------------------------------------------------
# Corrected passages no rule reaches, and a deck left alone on purpose
# --------------------------------------------------------------------------------------------

# (file, stale phrase that must be absent, phrase that must be present)
_ROADMAP = "docs/force_surrogate/roadmap.md"
_CORRECTED: tuple[tuple[str, str, str], ...] = (
    (_ROADMAP, "pre-APEX", "| own choice |"),
    (_ROADMAP, "cfd-approach.md", "Validated-baseline provenance (this repo's values)"),
    (_ROADMAP, "biological fidelity", "Re is a function of the inputs"),
    (
        _ROADMAP,
        "Verified source numbers",
        "This is a cited measurement, not a basis of the",
    ),
    (
        _ROADMAP,
        "No frequency was an input to the grid",
        "not from a frequency in hertz, so nothing in the decks fixes a physical frequency",
    ),
    (
        "examples/heaving_ellipsoid/README.md",
        "Matches mosquito wing",
        "3:1 (span : maximum chord)",
    ),
    (
        "examples/heaving_ellipsoid/RESULTS.md",
        "Matches mosquito wing",
        "3:1 (span : maximum chord)",
    ),
    ("benchmarks/METHODS.md", "matches mosquito wing", "3:1 (span : maximum chord;"),
    ("benchmarks/METHODS.md", "Bomphrey", "Johnson, T. A., & Patel, V. C. (1999)"),
    ("examples/heaving_ellipsoid/README.md", "## References", "## Future Work"),
    (
        "examples/heaving_ellipsoid/RESULTS.md",
        "Bomphrey",
        "The added-mass fractions (15% lift, 31% drag)",
    ),
    (
        "README.md",
        "validating against",
        "The target species is the malaria mosquito *Anopheles coluzzii*.",
    ),
    (
        "openspec/project.md",
        "experimental data",
        "a consistency check against a model, not against measurements",
    ),
    (
        "openspec/project.md",
        "validating against van Veen",
        "The target species is the malaria mosquito *Anopheles coluzzii*",
    ),
    (
        "openspec/project.md",
        "wings via",
        "the committed wing is an ellipse, not a digitized mosquito wing",
    ),
    (
        "docs/coordinate-convention.md",
        "literature the project validates against",
        "The angle names (stroke φ, pitch α, deviation θ) follow **Bomphrey et al. (2017)**",
    ),
)


@pytest.mark.parametrize(("path", "stale", "required"), _CORRECTED)
def test_corrected_passages_stay_corrected(path, stale, required):
    text = " ".join((_REPO / path).read_text(encoding="utf-8").split())
    assert stale not in text
    assert required in text


def test_heaving_ellipsoid_deck_is_deliberately_untouched():
    """The deck's comment still likens its aspect ratio to a mosquito wing's.

    Its hash is pinned by the run metadata, so the comment is left as it is; it is the one known
    exception to the aspect-ratio rows above.
    """
    import hashlib
    import json

    deck = _REPO / "examples/heaving_ellipsoid/inputs.3d.heaving_ellipsoid"
    meta = json.loads(
        (_REPO / "examples/heaving_ellipsoid/run_metadata_t2b.json").read_text(
            encoding="utf-8"
        )
    )
    assert meta["inputs"]["hash"] == hashlib.sha256(deck.read_bytes()).hexdigest()
    assert "matching mosquito wing AR=3" in deck.read_text(encoding="utf-8")
