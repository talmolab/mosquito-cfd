"""Generated blocks, drift coverage and static guards for docs/mosquito-flight-scale.md (#217).

Spec requirements "Generated blocks equal their rendering, and every input reaches them",
"The page states the definitions first" and the page-literal parts of the reversal and matched
requirements.
"""

import ast
import dataclasses
import re
import shutil
import subprocess
import sys
from pathlib import Path

import _flight_scale_blocks as fb
import pytest
from _spec_claims import format_like, number_tokens

from mosquito_cfd import flight_scale as fs
from mosquito_cfd.force_surrogate import constants as c

_REPO = Path(__file__).resolve().parents[1]
_FS_SRC = _REPO / "src" / "mosquito_cfd" / "flight_scale.py"
_BLOCKS_SRC = Path(fb.__file__)

ALL = {"inputs", "comparison", "matched", "reversal", "notes", "headline"}

# ---------------------------------------------------------------------------
# Block structure and equality
# ---------------------------------------------------------------------------


def test_every_block_is_present_once_and_current():
    fb.check()


def test_blocks_live_in_the_expected_files():
    page = fb.PAGE.read_text(encoding="utf-8")
    future = fb.FUTURE_WORK.read_text(encoding="utf-8")
    for name in ALL - {"headline"}:
        assert page.count(fb.begin(name)) == 1
    assert future.count(fb.begin("headline")) == 1
    assert fb.begin("headline") not in page


def _copies(tmp_path):
    page = tmp_path / "page.md"
    future = tmp_path / "future.md"
    shutil.copy(fb.PAGE, page)
    shutil.copy(fb.FUTURE_WORK, future)
    return {"page": page, "future-work": future}


def _bump_first_digit(text: str, name: str) -> str:
    start, stop = fb.bounds(text, name)
    body = text[start:stop]
    m = re.search(r"\d", body)
    assert m, f"block {name} has no digit"
    i = m.start()
    new = "1" if body[i] != "1" else "2"
    return text[:start] + body[:i] + new + body[i + 1 :] + text[stop:]


def test_hand_edit_is_caught_and_rewrite_restores(tmp_path):
    """Spec "A hand edit is caught and the rewrite restores the file"."""
    paths = _copies(tmp_path)
    originals = {k: p.read_bytes() for k, p in paths.items()}
    for key, names in (("page", ALL - {"headline"}), ("future-work", {"headline"})):
        text = paths[key].read_text(encoding="utf-8")
        for name in names:
            text = _bump_first_digit(text, name)
        paths[key].write_text(text, encoding="utf-8", newline="\n")
    with pytest.raises(AssertionError) as err:
        fb.check(paths)
    for name in ALL:
        assert name in str(err.value)
    assert set(fb.mismatched(paths)) == ALL
    fb.rewrite(paths)
    for key, p in paths.items():
        assert p.read_bytes() == originals[key]
        assert b"\r" not in p.read_bytes()
    fb.rewrite(paths)
    for key, p in paths.items():
        assert p.read_bytes() == originals[key]


# ---------------------------------------------------------------------------
# Rendered content
# ---------------------------------------------------------------------------


def _row(block: str, label: str) -> str:
    rows = [line for line in block.splitlines() if line.startswith(f"| {label}")]
    assert len(rows) == 1, f"row {label!r}: {len(rows)} matches"
    return rows[0]


def test_inputs_block_primary_and_context_rows():
    """Spec "The primary kinematics rows carry source, n and tag"."""
    block = fb.render("inputs")
    f = _row(block, "Wingbeat frequency (primary)")
    for s in ("579 ± 38 Hz", "n = 29", "Table S3", "take-off aerial phase"):
        assert s in f
    stroke = _row(block, "Stroke amplitude")
    assert "42 ± 5°" in stroke and "peak-to-peak" in stroke
    pitch = _row(block, "Pitch amplitude")
    assert "121 ± 10°" in pitch and "peak-to-peak" in pitch
    steady = _row(block, "Wingbeat frequency (steady)")
    for s in ("577 ± 41 Hz", "n = 264", "p. 3759", "steady free flight"):
        assert s in steady
    vv = _row(block, "Wingbeat frequency (van Veen)")
    for s in ("600 Hz", "p. A3-9", "hovering"):
        assert s in vv


def test_unknown_row_renders_as_unknown():
    """Spec "An unknown value renders as unknown"."""
    reg = dict(fs.SOURCED)
    reg["body_mass"] = dataclasses.replace(
        reg["body_mass"], value=None, sd=None, n=None, note="not printed anywhere"
    )
    row = _row(fb.render("inputs", registry=reg), "Body mass")
    cells = [cell.strip() for cell in row.strip("|").split("|")]
    assert cells[1] == "unknown"
    assert "not printed anywhere" in cells[-1]


def test_one_call_path():
    """Spec "One call path": each function feeds both the mosquito and simulation cells."""
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(fs, "reynolds_mean_chord_r2", lambda *a: 1111.0)
        mp.setattr(fs, "reduced_frequency", lambda *a: 2222.0)
        mp.setattr(fs, "reynolds_repo", lambda *a: 3333.0)
        block = fb.render("comparison")
    finally:
        mp.undo()
    for label, token in (
        ("Re_L", "1111"),
        ("Reduced frequency k", "2222"),
        ("Re_P", "3333"),
    ):
        cells = _row(block, label).strip("|").split("|")
        mosquito, corpus, validation = cells[1], cells[2], cells[3]
        for cell in (mosquito, corpus, validation):
            assert token in cell, f"{label}: {cell!r}"


def test_matched_block_carries_its_caveat():
    block = fb.render("matched")
    assert "Grid resolution" in block and "not been checked" in block
    assert "below the validated" in block
    assert "#204" in block


def test_reversal_block_marks_conditional_statements():
    block = fb.render("reversal")
    assert "Conditional on η = 90° being perpendicular to the stroke plane" in block
    assert "minus 90°" in block
    assert "A_deviation" in block  # named only to say the row is not it


def test_comparison_has_the_conditional_midstroke_angle_row():
    """Peak-to-peak pitch is not comparable; the mid-stroke angle is (#231 review)."""
    block = fb.render("comparison")
    row = _row(block, "Angle to stroke plane at mid-stroke")
    s2 = fs.reversal_summary()["s2"]
    for v in s2["midstroke_angle_to_plane"]:
        assert fb._d1(v) in row
    assert "conditional" in row
    for p in c.AEDES_PITCH_AMP_DEG:
        assert fb._deg(p) in row
    assert "not comparable" in _row(block, "Pitch, peak-to-peak")


def test_reversal_block_has_the_midstroke_angle_row():
    block = fb.render("reversal")
    row = _row(block, "Angle to stroke plane at mid-stroke")
    for v in fs.reversal_summary()["s2"]["midstroke_angle_to_plane"]:
        assert fb._d1(v) in row


def test_page_explains_why_peak_to_peak_pitch_is_not_comparable():
    prose = fb.strip_blocks(fb.PAGE.read_text(encoding="utf-8"))
    assert "through horizontal" in prose and "through vertical" in prose
    assert "lowest pitch level" in prose
    assert "#142" in prose


def test_page_states_definitions_before_comparison():
    """Spec "The page states the definitions first"."""
    page = fb.PAGE.read_text(encoding="utf-8")
    cut = page.index(fb.begin("comparison"))
    before = page[:cut]
    for anchor in (
        "Definition L",
        "Definition P",
        "this project's own definition",
        "U = 2Φ f r₂",
        "compute_reynolds(Φ/2, f, ν, R/2) × c_max",
    ):
        assert anchor in before, anchor


# ---------------------------------------------------------------------------
# Prose carries no derived number
# ---------------------------------------------------------------------------


def _prose_violations(text: str) -> list[str]:
    values = fb.derived_values()
    bad = []
    for token in number_tokens(fb.strip_blocks(text)):
        if "." not in token and "e" not in token.lower():
            continue
        lit = token.replace(",", "")
        for v in values:
            if format_like(abs(v), lit) == lit:
                bad.append(token)
                break
    return bad


def test_page_prose_has_no_derived_number():
    assert _prose_violations(fb.PAGE.read_text(encoding="utf-8")) == []


def test_prose_guard_catches_a_derived_number():
    m = fs.comparison()["mosquito"]
    assert _prose_violations(f"The mosquito Re_L is {m['re_l']:.1f}.") != []


# ---------------------------------------------------------------------------
# Drift coverage
# ---------------------------------------------------------------------------

_P = {"comparison", "matched", "headline"}
_USSA = _P

SOURCED_DRIFTS: dict[str, set[str]] = {
    "frequency": {"inputs", *_P},
    "stroke_amplitude": {"inputs", *_P},
    "pitch_amplitude": {"inputs", "comparison"},
    "frequency_steady": {"inputs"},
    "frequency_van_veen": {"inputs"},
    "body_mass": {"inputs"},
    "wing_length_measured": {"inputs", "notes"},
    "arena_temperature": {"inputs", *_P},
    "wing_length_R": {"inputs", *_P, "notes"},
    "wing_area_S": {"inputs", *_P},
    "S_yy": {"inputs", *_P, "notes"},
    "c_max": {"inputs", "comparison", "headline"},
}

# A tuple constant maps to one block set per element (spec: "A tuple SHALL be perturbed
# element by element"). A middle grid level moves no range, so it reaches only the
# comparison block's level list.
_LEVEL = {"comparison"}

MODULE_DRIFTS: dict[tuple[str, str], set[str] | tuple[set[str], ...]] = {
    ("constants", "CHORD"): _P,
    ("constants", "SPAN"): {*_P, "notes"},
    ("constants", "R_TIP"): {*_P, "notes"},
    ("constants", "R_GYRATION"): {"notes"},
    ("constants", "VALIDATED_NU_STAR"): _P,
    ("constants", "VALIDATED_F_STAR"): _P,
    ("constants", "VALIDATED_PHI_AMP_DEG"): {*_P, "reversal"},
    ("constants", "VALIDATED_PITCH_AMP_DEG"): {"comparison", "reversal"},
    ("constants", "AEDES_STROKE_AMP_DEG"): (_P, _LEVEL, _P),
    ("constants", "AEDES_FREQUENCY_FSTAR"): (_P, _LEVEL, _P),
    ("constants", "AEDES_PITCH_AMP_DEG"): (_LEVEL, _LEVEL, _LEVEL),
    ("flight_scale", "USSA_BETA"): _USSA,
    ("flight_scale", "USSA_SUTHERLAND_S_K"): _USSA,
    ("flight_scale", "USSA_R_STAR"): _USSA,
    ("flight_scale", "USSA_P0_PA"): _USSA,
    ("flight_scale", "USSA_M0"): _USSA,
}

_MODULES = {"constants": c, "flight_scale": fs}


def _module_cases() -> list[tuple[tuple[str, str], int | None]]:
    """One case per scalar constant and one per element of each tuple constant."""
    cases = []
    for key, blocks in sorted(MODULE_DRIFTS.items()):
        if isinstance(blocks, tuple):
            cases.extend((key, i) for i in range(len(blocks)))
        else:
            cases.append((key, None))
    return cases


def test_drift_tables_cover_exactly_the_inputs():
    """Spec "Coverage is complete"."""
    with_value = {k for k, v in fs.SOURCED.items() if v.value is not None}
    assert set(SOURCED_DRIFTS) == with_value
    assert set(MODULE_DRIFTS) == set(fs.MODULE_INPUTS)
    for (mod, attr), blocks in MODULE_DRIFTS.items():
        value = getattr(_MODULES[mod], attr)
        if isinstance(value, tuple):
            assert isinstance(blocks, tuple) and len(blocks) == len(value), attr
        else:
            assert isinstance(blocks, set), attr


@pytest.mark.parametrize("name", sorted(SOURCED_DRIFTS))
def test_sourced_drift(monkeypatch, name):
    assert fb.mismatched() == []
    entry = fs.SOURCED[name]
    monkeypatch.setitem(
        fs.SOURCED, name, dataclasses.replace(entry, value=1.1 * entry.value)
    )
    with pytest.raises(AssertionError):
        fb.check()
    assert set(fb.mismatched()) == SOURCED_DRIFTS[name]


@pytest.mark.parametrize(("key", "index"), _module_cases())
def test_module_drift(monkeypatch, key, index):
    assert fb.mismatched() == []
    module = _MODULES[key[0]]
    value = getattr(module, key[1])
    if index is None:
        monkeypatch.setattr(module, key[1], 1.1 * value)
        expected = MODULE_DRIFTS[key]
    else:
        bumped = list(value)
        bumped[index] *= 1.1
        monkeypatch.setattr(module, key[1], tuple(bumped))
        expected = MODULE_DRIFTS[key][index]
    with pytest.raises(AssertionError):
        fb.check()
    assert set(fb.mismatched()) == expected


def test_chord_drift_names_exactly_three_blocks(monkeypatch):
    """Spec "A changed constant breaks exactly the named blocks"."""
    monkeypatch.setattr(c, "CHORD", 1.1 * c.CHORD)
    with pytest.raises(AssertionError) as err:
        fb.check()
    assert set(fb.mismatched()) == {"comparison", "matched", "headline"}
    for name in ("comparison", "matched", "headline"):
        assert name in str(err.value)


@pytest.mark.parametrize("index", range(len(c.AEDES_PITCH_AMP_DEG)))
def test_pitch_levels_reach_the_comparison(monkeypatch, index):
    """Spec "The pitch levels reach the comparison", one element at a time."""
    bumped = list(c.AEDES_PITCH_AMP_DEG)
    bumped[index] *= 1.1
    monkeypatch.setattr(c, "AEDES_PITCH_AMP_DEG", tuple(bumped))
    with pytest.raises(AssertionError) as err:
        fb.check()
    assert set(fb.mismatched()) == {"comparison"}
    assert "comparison" in str(err.value)


def test_comparison_lists_every_grid_level_and_the_configuration_count():
    block = fb.render("comparison")
    cor = fs.comparison()["corpus"]
    n = len(c.AEDES_STROKE_AMP_DEG) * len(c.AEDES_FREQUENCY_FSTAR)
    n *= len(c.AEDES_PITCH_AMP_DEG)
    assert cor["n_configs"] == n
    assert f"Corpus ({n} configurations)" in block
    stroke = _row(block, "Total stroke Φ, peak-to-peak")
    for s in c.AEDES_STROKE_AMP_DEG:
        assert fb._deg(2 * s) in stroke
    freq = _row(block, "Frequency")
    for f in c.AEDES_FREQUENCY_FSTAR:
        assert fb._fstar(f) in freq
    pitch = _row(block, "Pitch, peak-to-peak")
    for p in c.AEDES_PITCH_AMP_DEG:
        assert fb._deg(2 * p) in pitch


# ---------------------------------------------------------------------------
# Static guards
# ---------------------------------------------------------------------------

EXEMPT = {
    "SOURCED",
    "MODULE_INPUTS",
    "SOURCE_ALLOWLIST",
    "TAGS",
    "VAN_VEEN_DB_PATH",
    "VAN_VEEN_DB_SHA256",
    "MUIJRES_S2_PATH",
    "MUIJRES_S2_SHA256",
    "PAGE",
    "FUTURE_WORK",
    "BLOCKS",
}

_MODULE_ALIASES = {"constants": "constants", "c": "constants", "sweep": "sweep"}


def _upper(name: str) -> bool:
    return name.isupper() and not name.startswith("_")


def _names_used(path: Path) -> tuple[set[tuple[str, str]], set[str]]:
    """(module, ATTR) read off constants/sweep/fs, and UPPER_CASE names defined at top level."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    reads: set[tuple[str, str]] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and _upper(node.attr)
        ):
            mod = node.value.id
            if mod in _MODULE_ALIASES:
                reads.add((_MODULE_ALIASES[mod], node.attr))
            elif mod in {"fs", "flight_scale"}:
                reads.add(("flight_scale", node.attr))
    defined = set()
    for node in tree.body:
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        for t in targets:
            if isinstance(t, ast.Name) and _upper(t.id):
                defined.add(t.id)
    if path == _FS_SRC:
        # module-level names read as bare names inside flight_scale functions
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and _upper(node.id) and node.id in defined:
                reads.add(("flight_scale", node.id))
    return reads, defined


def test_ast_inputs_are_listed_or_exempt_and_listed_are_read():
    reads, defined = set(), set()
    for path in (_FS_SRC, _BLOCKS_SRC):
        r, d = _names_used(path)
        reads |= r
        defined |= d
    listed = set(fs.MODULE_INPUTS)
    for mod, attr in reads:
        if mod == "sweep":
            continue
        assert (mod, attr) in listed or attr in EXEMPT, f"unlisted input {mod}.{attr}"
    for name in defined:
        assert ("flight_scale", name) in listed or name in EXEMPT, f"unlisted {name}"
    for entry in listed:
        assert entry in reads, f"MODULE_INPUTS lists {entry} but it is never read"


@pytest.mark.parametrize("path", [_FS_SRC, _BLOCKS_SRC])
def test_ast_no_uppercase_from_imports_or_constant_defaults(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.module
            and (node.module.endswith("constants") or node.module.endswith("sweep"))
        ):
            for alias in node.names:
                assert not _upper(alias.name), f"from-import of {alias.name}"
        if isinstance(node, (ast.FunctionDef, ast.Lambda)):
            for default in [*node.args.defaults, *node.args.kw_defaults]:
                if default is None:
                    continue
                for sub in ast.walk(default):
                    name = (
                        sub.id
                        if isinstance(sub, ast.Name)
                        else sub.attr
                        if isinstance(sub, ast.Attribute)
                        else None
                    )
                    assert not (name and _upper(name)), f"constant default {name}"


def test_import_does_not_load_scipy():
    code = "import sys, mosquito_cfd.flight_scale; assert 'scipy' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True)


# ---------------------------------------------------------------------------
# C5: pointer docs and future-work section 1
# ---------------------------------------------------------------------------

LINKING_DOCS = [
    _REPO / "docs" / "force_surrogate" / "roadmap.md",
    _REPO / "examples" / "prelim_sweep" / "README.md",
    _REPO / "examples" / "prelim_sweep_fine" / "README.md",
    _REPO / "examples" / "settling_check" / "DECISION.md",
]
_RELEVANT = re.compile(r"coluzzii|Anopheles|reduced frequency|Re_L", re.IGNORECASE)


def _relevant_line_violations(text: str) -> list[str]:
    bad = []
    for line in text.splitlines():
        if _RELEVANT.search(line) and _prose_violations(line):
            bad.append(line)
    return bad


@pytest.mark.parametrize("path", LINKING_DOCS, ids=lambda p: p.parent.name)
def test_linking_doc_points_to_the_page_without_restating(path):
    """Spec "Links present, numbers absent"."""
    text = path.read_text(encoding="utf-8")
    assert "mosquito-flight-scale.md" in text
    assert _relevant_line_violations(text) == []


@pytest.mark.parametrize("path", LINKING_DOCS, ids=lambda p: p.parent.name)
def test_linking_doc_guard_catches_a_restated_number(path):
    m = fs.comparison()["mosquito"]
    text = (
        path.read_text(encoding="utf-8") + f"\n*A. coluzzii* Re_L = {m['re_l']:.1f}\n"
    )
    assert _relevant_line_violations(text) != []


def test_decision_record_no_longer_says_still_to_be_sourced():
    text = (_REPO / "examples" / "settling_check" / "DECISION.md").read_text(
        encoding="utf-8"
    )
    assert "still to be sourced" not in text


def _future_work_section_1() -> str:
    text = fb.FUTURE_WORK.read_text(encoding="utf-8")
    start = text.index("## 1. Real mosquito flight numbers")
    stop = text.index("## 2.", start)
    return text[start:stop]


def test_future_work_section_1_is_answered():
    """Spec "Future-work §1 is answered"."""
    sec = _future_work_section_1()
    assert fb.begin("headline") in sec
    assert "mosquito-flight-scale.md" in sec
    assert "mid-span" in sec
    for stale in ("to source", "(root)", "page to confirm"):
        assert stale not in sec, stale


def test_future_work_section_1_prose_has_no_derived_number():
    assert _prose_violations(_future_work_section_1()) == []


def test_future_work_intro_names_the_page_for_section_1():
    text = fb.FUTURE_WORK.read_text(encoding="utf-8")
    intro = text[: text.index("## 1.")]
    assert "mosquito-flight-scale.md" in intro
