"""Generated blocks, drift coverage and static guards for docs/mosquito-flight-scale.md (#217).

Spec requirements "Generated blocks equal their rendering, and every input reaches them",
"The page states the definitions first" and the page-literal parts of the reversal and matched
requirements.
"""

import ast
import dataclasses
import json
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

ALL = {"inputs", "comparison", "matched", "frequency", "reversal", "notes", "headline"}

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
    mp = fs.matched_point()
    assert f"{mp['nu_factor']:.2f}× lower than the validated" in block
    assert "matches the mosquito's k and Re_L only" in block
    assert "outside the corpus range" in block
    assert _REGISTERED in block
    assert "#204" not in block
    assert "not a recommendation for a corpus" in block


_DECK_VALUES = "φ₀ = 21.33°, α₀ = 30°, f* = 1.0 and ν* = 0.02774"
_PROPOSED = (
    "Grid resolution there has not been checked; a pre-registered pilot is proposed in "
    "OpenSpec change `add-mosquito-reference-point` (#201)."
)
_REGISTERED = (
    "Grid resolution there has not been checked; the pilot that checks it is "
    "pre-registered in "
    "[PREREGISTRATION.md](../examples/mosquito_reference/PREREGISTRATION.md)."
)


def test_matched_block_gives_the_reference_deck_values():
    """Spec: the matched block gives the reference point's deck values."""
    block = fb.render("matched")
    assert f"The reference point's deck values are {_DECK_VALUES}" in block
    assert "`MOSQUITO_REF_*`" in block


def test_matched_block_names_the_proposal_without_a_link(monkeypatch):
    """At ``proposed`` the sentence names the change and links nothing.

    The committed stage is ``registered`` since PR 2b (``PREREGISTRATION.md`` committed), so the
    ``proposed`` rendering is checked with the stage set here.
    """
    monkeypatch.setattr(fb, "PILOT_STAGE", "proposed")
    block = fb.render("matched")
    assert _PROPOSED in block
    assert "](" not in block
    assert "PREREGISTRATION" not in block


def test_the_committed_pilot_stage_is_consistent():
    assert fb.PILOT_DIR == _REPO / "examples" / "mosquito_reference"
    assert fb.stage_problems() == []


_P_ = "PREREGISTRATION.md"
_R_ = "mref_report.json"
_D_ = "DECISION.md"


@pytest.mark.parametrize(
    ("stage", "files", "expected"),
    [
        ("proposed", (), []),
        ("proposed", (_P_,), ["pilot stage 'proposed' forbids PREREGISTRATION.md"]),
        ("proposed", (_R_,), ["pilot stage 'proposed' forbids mref_report.json"]),
        ("proposed", (_D_,), ["pilot stage 'proposed' forbids DECISION.md"]),
        ("registered", (_P_,), []),
        ("registered", (), ["pilot stage 'registered' requires PREREGISTRATION.md"]),
        (
            "registered",
            (_P_, _R_),
            ["pilot stage 'registered' forbids mref_report.json"],
        ),
        ("registered", (_P_, _D_), ["pilot stage 'registered' forbids DECISION.md"]),
        ("decided", (_P_, _R_, _D_), []),
        ("decided", (_P_, _R_), ["pilot stage 'decided' requires DECISION.md"]),
        ("decided", (_P_, _D_), ["pilot stage 'decided' requires mref_report.json"]),
        ("decided", (_R_, _D_), ["pilot stage 'decided' requires PREREGISTRATION.md"]),
        (
            "decided",
            (),
            [
                "pilot stage 'decided' requires PREREGISTRATION.md",
                "pilot stage 'decided' requires mref_report.json",
                "pilot stage 'decided' requires DECISION.md",
            ],
        ),
        (
            "planned",
            (),
            [
                "pilot stage 'planned' is not one of "
                "['decided', 'proposed', 'registered']"
            ],
        ),
    ],
)
def test_stage_check_pairs_each_stage_with_its_files(tmp_path, stage, files, expected):
    """Spec "The pilot sentence follows the pilot's stage": the exact problems."""
    for name in files:
        (tmp_path / name).write_text("x", encoding="utf-8")
    assert fb.stage_problems(stage=stage, pilot_dir=tmp_path) == expected


def test_stage_check_does_not_count_a_directory_as_a_file(tmp_path):
    (tmp_path / _P_).mkdir()
    assert fb.stage_problems(stage="registered", pilot_dir=tmp_path) == [
        "pilot stage 'registered' requires PREREGISTRATION.md"
    ]
    assert fb.stage_problems(stage="proposed", pilot_dir=tmp_path) == [
        "pilot stage 'proposed' forbids PREREGISTRATION.md"
    ]


def _pilot(tmp_path, monkeypatch, stage, outcome=None):
    """Point the renderer at a temporary pilot directory at ``stage``."""
    pilot = tmp_path / "examples" / "mosquito_reference"
    pilot.mkdir(parents=True)
    if stage in ("registered", "decided"):
        (pilot / "PREREGISTRATION.md").write_text(
            "# Pre-registration\n", encoding="utf-8"
        )
    if stage == "decided":
        (pilot / "mref_report.json").write_text(
            json.dumps({"outcome": outcome}), encoding="utf-8"
        )
        (pilot / "DECISION.md").write_text("# Decision\n", encoding="utf-8")
    monkeypatch.setattr(fb, "PILOT_STAGE", stage)
    monkeypatch.setattr(fb, "PILOT_DIR", pilot)
    assert fb.stage_problems() == []
    return pilot


def test_matched_block_links_the_preregistration_once_registered(tmp_path, monkeypatch):
    _pilot(tmp_path, monkeypatch, "registered")
    block = fb.render("matched")
    assert (
        "Grid resolution there has not been checked; the pilot that checks it is "
        "pre-registered in "
        "[PREREGISTRATION.md](../examples/mosquito_reference/PREREGISTRATION.md)."
    ) in block
    assert "proposed in OpenSpec" not in block


@pytest.mark.parametrize("outcome", ["AS_RESOLVED_AS_VAL", "LESS_RESOLVED_THAN_VAL"])
def test_matched_block_states_the_decided_outcome(tmp_path, monkeypatch, outcome):
    _pilot(tmp_path, monkeypatch, "decided", outcome)
    block = fb.render("matched")
    assert (
        f"The pre-registered grid-resolution pilot's outcome is `{outcome}` "
        "([DECISION.md](../examples/mosquito_reference/DECISION.md))."
    ) in block
    assert "has not been checked" not in block


@pytest.mark.parametrize(
    "report",
    [
        "{}",
        '{"outcome": 3}',
        '{"outcome": ""}',
        "not json",
        "[]",
        "null",
        '{"outcome": "PASSED"}',
        '{"outcome": ["INCONCLUSIVE"]}',
        '{"outcome": {"INCONCLUSIVE": 1}}',
        pytest.param("[" * 100000, id="deeply-nested"),
        '{"outcome": "AS_RESOLVED_AS_VAL` and\\n\\n# Injected"}',
    ],
)
def test_decided_stage_refuses_a_report_without_an_outcome(
    tmp_path, monkeypatch, report
):
    pilot = _pilot(tmp_path, monkeypatch, "decided", "AS_RESOLVED_AS_VAL")
    (pilot / "mref_report.json").write_text(report, encoding="utf-8")
    with pytest.raises(ValueError, match="outcome"):
        fb.render("matched")


def test_another_outcome_breaks_exactly_the_matched_block(tmp_path, monkeypatch):
    """Spec: at ``decided``, a report with another outcome makes ``check`` name ``matched``."""
    pilot = _pilot(tmp_path, monkeypatch, "decided", "AS_RESOLVED_AS_VAL")
    paths = _copies(tmp_path)
    fb.rewrite(paths)
    fb.check(paths)
    (pilot / "mref_report.json").write_text(
        json.dumps({"outcome": "INCONCLUSIVE"}), encoding="utf-8"
    )
    with pytest.raises(AssertionError):
        fb.check(paths)
    assert fb.mismatched(paths) == ["matched"]


def test_an_unknown_stage_has_no_sentence(monkeypatch):
    monkeypatch.setattr(fb, "PILOT_STAGE", "planned")
    with pytest.raises(ValueError, match="planned"):
        fb.render("matched")


# --- the equivalent-frequency table (design D3) ---------------------------------------------

# Parsed rows: label, f*, ν*, Hz (cell labels and unit stripped by _frequency_rows, so this
# file, which the grid-anchor scan reads, holds no deck-frequency-to-hertz literal).
_FREQUENCY_ROWS = [
    ["Matched point (exact ν*)", "1.0", "0.027743", "579.00"],
    ["Reference point (deck values)", "1.0", "0.02774", "579.06"],
    ["Validated point", "1.0", "0.115", "139.68"],
    ["Corpus level", "0.85", "0.115", "118.73"],
    ["Corpus level", "1.0", "0.115", "139.68"],
    ["Corpus level", "1.15", "0.115", "160.63"],
]


def test_frequency_block_rows_in_order():
    """Spec "The block states its rows and assumptions": six rows, in order."""
    block = fb.render("frequency")
    header = next(line for line in block.splitlines() if line.startswith("| "))
    assert [cell.strip() for cell in header.strip("|").split("|")] == [
        "Configuration",
        "Deck frequency",
        "Deck viscosity",
        "Equivalent frequency",
    ]
    assert _frequency_rows(block) == _FREQUENCY_ROWS


def test_frequency_block_states_its_assumptions():
    block = " ".join(fb.render("frequency").split())
    for phrase in (
        "ℓ = 0.99309 mm",
        "The mosquito's maximum chord is 0.92969 mm, so under this choice our maximum "
        "chord is the longer",
        "The first row returns the measured frequency because the matched point "
        "reproduces the mosquito's k and Re_L in the same air, and ℓ makes the two "
        "mean chords equal; it checks the algebra, not the physics",
        "28.5 °C",
        "ν = 1.5842e-05 m²/s",
        "USSA 1976",
        "multiplies every row by 1.1411",
        "Only the ratio of the deck frequency to ν*, together with φ₀, sets the Reynolds "
        "number (Re_L ∝ φ₀·f*/ν*)",
        "k does not depend on frequency",
        "the corpus's frequency axis is a Reynolds-number axis",
        "the decks hold `ns.fixed_dt` fixed, so the steps per wingbeat vary along it",
        "so the reference point can keep f* = 1.0, the validated time scale, and lower ν* "
        "instead",
    ):
        assert phrase in block, phrase
    # ν in e-notation, read as one token (× 10⁻⁵ would leave a bare "1.5842").
    assert "× 10" not in block


def test_frequency_block_is_its_own_section_after_the_matched_section():
    text = fb.PAGE.read_text(encoding="utf-8")
    headings = [(m.start(), m.group(0)) for m in re.finditer(r"(?m)^#{2,3} .+$", text)]
    names = [h for _, h in headings]
    i = names.index("### A matched configuration")
    assert names[i + 1] == "### Equivalent frequencies"
    start = headings[i + 1][0]
    stop = headings[i + 2][0]
    assert text.index(fb.begin("frequency")) > start
    assert text.index(fb.end("frequency")) < stop
    assert text.index(fb.end("matched")) < start


def test_comparison_text_points_to_the_frequency_section():
    outside = fb.strip_blocks(fb.PAGE.read_text(encoding="utf-8"))
    what_it_shows = outside[outside.index("**What it shows.**") :]
    what_it_shows = what_it_shows[: what_it_shows.index("\n\n")]
    assert "[equivalent frequencies](#equivalent-frequencies)" in what_it_shows


def test_derived_values_include_the_frequency_block_outputs():
    values = fb.derived_values()
    mp = fs.matched_point()
    expected = [
        fs.equivalent_frequency(mp["f_star"], mp["nu_star"]),
        fs.equivalent_frequency(c.MOSQUITO_REF_F_STAR, c.MOSQUITO_REF_NU_STAR),
        *(
            fs.equivalent_frequency(f, c.VALIDATED_NU_STAR)
            for f in c.PRELIM_GRID_FREQUENCY_FSTAR
        ),
        1e3 * fs.deck_unit_length_m(),
        1e3 * fs.deck_unit_length_m(match="max"),
        (fs.deck_unit_length_m() / fs.deck_unit_length_m(match="max")) ** 2,
    ]
    for v in expected:
        assert any(v == pytest.approx(d, rel=1e-12) for d in values), v


def test_matched_caveat_renders_the_other_branches(monkeypatch):
    mp = dict(fs.matched_point())
    mp.update(
        nu_vs_validated="higher",
        nu_factor=1.5,
        re_p_vs_validated="below",
        re_p_outside_corpus=False,
    )
    monkeypatch.setattr(fs, "matched_point", lambda registry=None: mp)
    block = fb.render("matched")
    assert "1.50× higher than the validated" in block
    assert "below the validated run's" in block
    assert "inside the corpus range" in block


def test_comparison_states_the_re_ratios():
    block = fb.render("comparison")
    cmp_ = fs.comparison()
    for label, key in (
        ("Mosquito Re_L ÷ simulation Re_L", "re_l_ratio"),
        ("Mosquito Re_P ÷ simulation Re_P", "re_p_ratio"),
    ):
        row = _row(block, label)
        assert fb._ratio(cmp_["validation"][key]) in row
        for v in cmp_["corpus"][key]:
            assert fb._ratio(v) in row


def test_page_states_the_re_direction_and_quotes_the_speed():
    prose = fb.strip_blocks(fb.PAGE.read_text(encoding="utf-8"))
    flat = " ".join(prose.split())
    assert (
        "both higher than every corpus configuration's and the validation run's" in flat
    )
    assert "slow forward flight speed" not in prose
    assert "0.23 m s⁻¹" in prose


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
    for p in c.PRELIM_GRID_PITCH_AMP_DEG:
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


def _norm_exp(lit: str) -> str:
    """Exponent spelled one way: ``1.6e-05`` and ``1.6e-5`` compare equal."""
    return re.sub(r"[eE]([+-]?)0*(\d)", r"e\1\2", lit).replace("e+", "e")


def _prose_violations(text: str) -> list[str]:
    values = fb.derived_values()
    bad = []
    for token in number_tokens(fb.strip_blocks(text)):
        if "." not in token and "e" not in token.lower():
            continue
        if _token_known(token.replace(",", ""), values):
            bad.append(token)
    return bad


def test_page_prose_has_no_derived_number():
    assert _prose_violations(fb.PAGE.read_text(encoding="utf-8")) == []


def test_prose_guard_catches_a_derived_number():
    m = fs.comparison()["mosquito"]
    assert _prose_violations(f"The mosquito Re_L is {m['re_l']:.1f}.") != []


def _input_values() -> list[float]:
    """Sourced inputs (as displayed) and module constants, with the exact multiples shown."""
    out: list[float] = []
    for e in fs.SOURCED.values():
        if e.value is None:
            continue
        scale = fb._SI.get(e.unit, (None, 1.0))[1]
        out.append(e.value * scale)
        if e.sd is not None:
            out.append(e.sd * scale)
    for mod, attr in fs.MODULE_INPUTS:
        value = getattr(_MODULES[mod], attr)
        for v in value if isinstance(value, tuple) else (value,):
            out.extend([v, 2.0 * v])
    return out


def _token_known(lit: str, values: list[float]) -> bool:
    lit = _norm_exp(lit)
    return any(_norm_exp(format_like(abs(v), lit)) == lit for v in values)


@pytest.mark.parametrize("name", sorted(fb.BLOCKS))
def test_every_rendered_decimal_is_derived_or_an_input(name):
    """derived_values() must cover every number the renderer computes itself."""
    values = fb.derived_values() + _input_values()
    # numbers quoted verbatim from a source inside registry text (e.g. "below 0.25 g")
    quoted = set(
        number_tokens(
            " ".join(f"{e.source} {e.locator} {e.note}" for e in fs.SOURCED.values())
        )
    )
    unknown = [
        tok
        for tok in number_tokens(fb.render(name))
        if ("." in tok or "e" in tok.lower())
        and tok not in quoted
        and not _token_known(tok.replace(",", ""), values)
    ]
    assert unknown == [], f"block {name!r} renders numbers outside derived_values()"


def _renderer_computed() -> list[str]:
    cmp_ = fs.comparison()
    m, cor, val = cmp_["mosquito"], cmp_["corpus"], cmp_["validation"]
    s2 = fs.reversal_summary()["s2"]
    n = fs.notes()
    nu = fs.air_kinematic_viscosity_ussa1976(m["temperature"])
    return [
        f"The mean chord is {1e3 * m['mean_chord']:.3f} mm.",
        f"The k ratio is {m['k'] / cor['k'][1]:.2f} to {m['k'] / val['k']:.2f}.",
        f"The offset is {s2['rotation_at_reversals'][1] - s2['rotation_midpoint']:.1f}°.",
        f"Fig. 4C shows {s2['rotation_midpoint'] - 90:.1f}°.",
        f"R_GYRATION is {100 * (n['r_gyration_ratio'] - 1):.2f} % high.",
        f"ν is {nu:.4e} m²/s.",
        f"ν is {nu:.4e} m²/s.".replace("e-05", "e-5"),
    ]


@pytest.mark.parametrize("text", _renderer_computed())
def test_prose_guard_catches_renderer_computed_numbers(text):
    assert _prose_violations(text) != []


# ---------------------------------------------------------------------------
# Drift coverage
# ---------------------------------------------------------------------------

_P = {"comparison", "matched", "headline"}
_PF = {*_P, "frequency"}  # also moves the equivalent-frequency table
_USSA = _PF

SOURCED_DRIFTS: dict[str, set[str]] = {
    "frequency": {"inputs", *_PF},
    "stroke_amplitude": {"inputs", *_P},
    "pitch_amplitude": {"inputs", "comparison"},
    "frequency_steady": {"inputs"},
    "frequency_van_veen": {"inputs"},
    "body_mass": {"inputs"},
    "wing_length_measured": {"inputs", "notes"},
    "arena_temperature": {"inputs", *_PF},
    "wing_length_R": {"inputs", *_PF, "notes"},
    "wing_area_S": {"inputs", *_PF},
    "S_yy": {"inputs", *_P, "notes"},
    "c_max": {"inputs", *_PF},  # matched quotes the mosquito Re_P; frequency its c_max
}

# A tuple constant maps to one block set per element (spec: "A tuple SHALL be perturbed
# element by element"). A middle grid level moves no range, so it reaches only the
# comparison block's level list.
_LEVEL = {"comparison"}
_FLEVEL = {"comparison", "frequency"}  # every f* level is a frequency row

MODULE_DRIFTS: dict[tuple[str, str], set[str] | tuple[set[str], ...]] = {
    ("constants", "CHORD"): _PF,
    ("constants", "SPAN"): {*_P, "notes"},
    ("constants", "R_TIP"): {*_P, "notes"},
    ("constants", "R_GYRATION"): {"notes"},
    ("constants", "VALIDATED_NU_STAR"): _PF,
    ("constants", "VALIDATED_F_STAR"): _PF,
    ("constants", "VALIDATED_PHI_AMP_DEG"): {*_P, "reversal"},
    ("constants", "VALIDATED_PITCH_AMP_DEG"): {"comparison", "reversal"},
    ("constants", "PRELIM_GRID_STROKE_AMP_DEG"): (_P, _LEVEL, _P),
    ("constants", "PRELIM_GRID_FREQUENCY_FSTAR"): (_PF, _FLEVEL, _PF),
    ("constants", "PRELIM_GRID_PITCH_AMP_DEG"): (_LEVEL, _LEVEL, _LEVEL),
    ("constants", "MOSQUITO_REF_PHI_AMP_DEG"): {"matched"},
    ("constants", "MOSQUITO_REF_PITCH_AMP_DEG"): {"matched"},
    ("constants", "MOSQUITO_REF_F_STAR"): {"matched", "frequency"},
    ("constants", "MOSQUITO_REF_NU_STAR"): {"matched", "frequency"},
    ("flight_scale", "USSA_BETA"): _USSA,
    ("flight_scale", "USSA_SUTHERLAND_S_K"): _USSA,
    ("flight_scale", "USSA_R_STAR"): _USSA,
    ("flight_scale", "USSA_P0_PA"): _USSA,
    ("flight_scale", "USSA_M0"): _USSA,
    ("flight_scale", "_ABSOLUTE_ZERO_C"): _USSA,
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


def test_chord_drift_names_exactly_four_blocks(monkeypatch):
    """Spec "A changed constant breaks exactly the named blocks"."""
    monkeypatch.setattr(c, "CHORD", 1.1 * c.CHORD)
    with pytest.raises(AssertionError) as err:
        fb.check()
    assert set(fb.mismatched()) == {"comparison", "matched", "frequency", "headline"}
    for name in ("comparison", "matched", "frequency", "headline"):
        assert name in str(err.value)


@pytest.mark.parametrize("index", range(len(c.PRELIM_GRID_PITCH_AMP_DEG)))
def test_pitch_levels_reach_the_comparison(monkeypatch, index):
    """Spec "The pitch levels reach the comparison", one element at a time."""
    bumped = list(c.PRELIM_GRID_PITCH_AMP_DEG)
    bumped[index] *= 1.1
    monkeypatch.setattr(c, "PRELIM_GRID_PITCH_AMP_DEG", tuple(bumped))
    with pytest.raises(AssertionError) as err:
        fb.check()
    assert set(fb.mismatched()) == {"comparison"}
    assert "comparison" in str(err.value)


def test_comparison_lists_every_grid_level_and_the_configuration_count():
    block = fb.render("comparison")
    cor = fs.comparison()["corpus"]
    n = len(c.PRELIM_GRID_STROKE_AMP_DEG) * len(c.PRELIM_GRID_FREQUENCY_FSTAR)
    n *= len(c.PRELIM_GRID_PITCH_AMP_DEG)
    assert cor["n_configs"] == n
    assert f"Corpus ({n} configurations)" in block
    stroke = _row(block, "Total stroke Φ, peak-to-peak")
    for s in c.PRELIM_GRID_STROKE_AMP_DEG:
        assert fb._deg(2 * s) in stroke
    freq = _row(block, "Frequency")
    for f in c.PRELIM_GRID_FREQUENCY_FSTAR:
        assert fb._fstar(f) in freq
    pitch = _row(block, "Pitch, peak-to-peak")
    for p in c.PRELIM_GRID_PITCH_AMP_DEG:
        assert fb._deg(2 * p) in pitch


# ---------------------------------------------------------------------------
# Static guards
# ---------------------------------------------------------------------------

# Constants that are not numeric model inputs (spec: "an explicit exemption set"), each with
# its reason. Private (leading-underscore) names count as constants too.
EXEMPT = {
    "SOURCED",  # the registry; its entries drift through SOURCED_DRIFTS
    "MODULE_INPUTS",  # the list this test checks
    "SOURCE_ALLOWLIST",  # strings
    "TAGS",  # strings
    "VAN_VEEN_DB_PATH",  # path; guarded by its sha256
    "VAN_VEEN_DB_SHA256",
    "MUIJRES_S2_PATH",
    "MUIJRES_S2_SHA256",
    "_FIXTURES",  # path
    "_VV_DB",  # locator string
    "_ENTRIES",  # the registry rows behind SOURCED
    "PAGE",  # paths and block names
    "FUTURE_WORK",
    "BLOCKS",
    "_REPO",
    "_SI",  # display units: exact SI prefixes (m -> mm), not model inputs
    "_LENGTH_TO_M",  # exact SI prefixes for registry length units
    "_UNIT",  # unit suffix strings
    "_LABELS",  # row labels
    "PILOT_STAGE",  # a stage name, not a number
    "PILOT_DIR",  # path
    "_PILOT_LINK",  # relative link prefix
    "_STAGE_FILES",  # stage -> which pilot files must exist (booleans)
    "_PILOT_FILES",  # file names
    "_OUTCOMES",  # outcome names
}

# Modules whose UPPER_CASE attributes are inputs, by the last part of their import path.
_INPUT_MODULES = {"constants", "sweep", "flight_scale"}


def _upper(name: str) -> bool:
    """UPPER_CASE, with or without leading underscores (``_ABSOLUTE_ZERO_C`` counts)."""
    core = name.lstrip("_")
    return bool(core) and core.isupper()


def _aliases(tree: ast.AST) -> dict[str, str]:
    """Local name -> input module, from every import in the file."""
    out: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                last = a.name.rsplit(".", 1)[-1]
                if last in _INPUT_MODULES and a.asname:
                    out[a.asname] = last
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                if a.name in _INPUT_MODULES:
                    out[a.asname or a.name] = a.name
    return out


def _module_of(node: ast.AST, aliases: dict[str, str]) -> str | None:
    """The input module an expression names: an alias, or a chained ``x.constants``."""
    if isinstance(node, ast.Name):
        return aliases.get(node.id)
    if isinstance(node, ast.Attribute) and node.attr in _INPUT_MODULES:
        return node.attr
    return None


def _scan(src: str, own: str) -> tuple[set[tuple[str, str]], set[str]]:
    """(module, ATTR) constants read, and UPPER_CASE names defined at top level.

    Reads are attribute access on an input module (aliased or chained), ``getattr`` with a
    literal name, and bare reads of the file's own top-level constants (as ``(own, NAME)``).
    A ``getattr`` on an input module with a non-literal name, ``vars()`` or ``__dict__`` on
    one, or a star import from one fails the scan (the names read cannot be seen).
    Deliberate evasion (``inspect``, ``importlib``, ``__getattribute__``) is out of scope.
    """
    tree = ast.parse(src)
    aliases = _aliases(tree)
    reads: set[tuple[str, str]] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            last = node.module.rsplit(".", 1)[-1]
            assert not (
                last in _INPUT_MODULES and any(a.name == "*" for a in node.names)
            ), f"opaque star import from {last}"
        elif isinstance(node, ast.Attribute) and node.attr == "__dict__":
            mod = _module_of(node.value, aliases)
            assert mod is None, f"opaque __dict__ access on {mod}"
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "vars"
            and node.args
        ):
            mod = _module_of(node.args[0], aliases)
            assert mod is None, f"opaque vars() on {mod}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and _upper(node.attr):
            mod = _module_of(node.value, aliases)
            if mod is not None:
                reads.add((mod, node.attr))
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and node.args
        ):
            mod = _module_of(node.args[0], aliases)
            if mod is None:
                continue
            name = node.args[1] if len(node.args) > 1 else None
            assert isinstance(name, ast.Constant) and isinstance(name.value, str), (
                f"dynamic getattr on {mod}"
            )
            if _upper(name.value):
                reads.add((mod, name.value))
    defined = set()
    for node in tree.body:
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        for tgt in targets:
            if isinstance(tgt, ast.Name) and _upper(tgt.id):
                defined.add(tgt.id)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in defined:
            reads.add((own, node.id))
    return reads, defined


def _completeness_violations(
    reads: set[tuple[str, str]], defined: set[str], listed: set[tuple[str, str]]
) -> list[str]:
    """Every read or defined constant is listed or exempt; every listed entry is read."""
    bad = [
        f"unlisted input {mod}.{attr}"
        for mod, attr in sorted(reads)
        if (mod, attr) not in listed and attr not in EXEMPT
    ]
    bad += [
        f"unlisted {name}"
        for name in sorted(defined)
        if ("flight_scale", name) not in listed and name not in EXEMPT
    ]
    bad += [
        f"MODULE_INPUTS lists {entry} but it is never read"
        for entry in sorted(listed)
        if entry not in reads
    ]
    return bad


def test_ast_inputs_are_listed_or_exempt_and_listed_are_read():
    reads, defined = set(), set()
    for path, own in ((_FS_SRC, "flight_scale"), (_BLOCKS_SRC, "blocks")):
        r, d = _scan(path.read_text(encoding="utf-8"), own=own)
        reads |= r
        defined |= d
    assert _completeness_violations(reads, defined, set(fs.MODULE_INPUTS)) == []


def _default_violations(src: str) -> list[str]:
    """Constant names used as function, lambda or class-body (dataclass) defaults."""
    tree = ast.parse(src)
    defaults: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            defaults += [d for d in (*node.args.defaults, *node.args.kw_defaults) if d]
        elif isinstance(node, ast.ClassDef):
            for stmt in node.body:
                if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and stmt.value:
                    defaults.append(stmt.value)
    bad = []
    for default in defaults:
        for sub in ast.walk(default):
            name = (
                sub.id
                if isinstance(sub, ast.Name)
                else sub.attr
                if isinstance(sub, ast.Attribute)
                else None
            )
            if name and _upper(name):
                bad.append(name)
    return bad


@pytest.mark.parametrize("path", [_FS_SRC, _BLOCKS_SRC])
def test_ast_no_uppercase_from_imports_or_constant_defaults(path):
    src = path.read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(src)):
        if (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.rsplit(".", 1)[-1] in _INPUT_MODULES
        ):
            for alias in node.names:
                assert not _upper(alias.name), f"from-import of {alias.name}"
    assert _default_violations(src) == []


_C = "from mosquito_cfd.force_surrogate import constants\n"

_SCAN_CASES = [
    pytest.param(
        "from mosquito_cfd.force_surrogate import constants as k\nx = k.CHORD\n",
        ("constants", "CHORD"),
        id="from-import-alias",
    ),
    pytest.param(
        "import mosquito_cfd.force_surrogate.constants as k\nx = k.SPAN\n",
        ("constants", "SPAN"),
        id="import-alias",
    ),
    pytest.param(
        "from mosquito_cfd import flight_scale as fs\nx = fs.constants.R_TIP\n",
        ("constants", "R_TIP"),
        id="chained",
    ),
    pytest.param(
        _C + "x = getattr(constants, 'R_GYRATION')\n",
        ("constants", "R_GYRATION"),
        id="getattr",
    ),
    pytest.param(
        "from mosquito_cfd.force_surrogate import sweep\nx = sweep.LEVELS\n",
        ("sweep", "LEVELS"),
        id="sweep",
    ),
    pytest.param(
        "from mosquito_cfd import flight_scale as fs\nx = fs._OFFSET_K\n",
        ("flight_scale", "_OFFSET_K"),
        id="private",
    ),
]


@pytest.mark.parametrize(("src", "expected"), _SCAN_CASES)
def test_ast_scan_sees_every_way_of_reading_a_constant(src, expected):
    reads, _ = _scan(src, own="snippet")
    assert expected in reads


def test_ast_scan_counts_private_constants_as_defined_and_read():
    reads, defined = _scan(
        "_K = 1.0\nX = 2\n_helper = 3\ndef f():\n    return _K\n", own="snippet"
    )
    assert defined == {"_K", "X"}
    assert ("snippet", "_K") in reads


def test_ast_scan_rejects_a_dynamic_getattr():
    with pytest.raises(AssertionError, match="dynamic getattr"):
        _scan(_C + "n = 'CHORD'\nx = getattr(constants, n)\n", own="snippet")


_DEFAULT_CASES = [
    pytest.param(
        _C + "async def f(x=constants.CHORD):\n    return x\n", id="async-default"
    ),
    pytest.param(
        "from dataclasses import dataclass\n"
        + _C
        + "@dataclass\nclass A:\n    x: float = constants.CHORD\n",
        id="dataclass-default",
    ),
    pytest.param(
        "from dataclasses import dataclass, field\n"
        + _C
        + "@dataclass\nclass A:\n    x: float = field(default=constants.SPAN)\n",
        id="dataclass-field-default",
    ),
    pytest.param("_K = 1.0\ndef f(x=_K):\n    return x\n", id="private-default"),
    pytest.param(_C + "f = lambda x=constants.SPAN: x\n", id="lambda-default"),
]


@pytest.mark.parametrize("src", _DEFAULT_CASES)
def test_default_guard_catches_constant_defaults(src):
    assert _default_violations(src) != []


def test_default_guard_passes_plain_defaults():
    src = "def f(x=None, n=3):\n    return x\nclass A:\n    y: int = 0\n"
    assert _default_violations(src) == []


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


def test_rewrite_checks_every_file_before_writing_any(tmp_path):
    paths = _copies(tmp_path)
    page_before = paths["page"].read_bytes()
    future = paths["future-work"]
    future.write_text(
        future.read_text(encoding="utf-8").replace(fb.end("headline"), ""),
        encoding="utf-8",
        newline="\n",
    )
    # make the page stale so a write would change it
    stale = page_before.decode("utf-8").replace(fb.render("notes"), "stale notes")
    paths["page"].write_text(stale, encoding="utf-8", newline="\n")
    with pytest.raises(AssertionError, match="headline"):
        fb.rewrite(paths)
    assert paths["page"].read_text(encoding="utf-8") == stale


_CONDITIONAL = "Conditional on η = 90° being perpendicular to the stroke plane"
# A claim depends on where eta's zero points when it places the measured wing at an
# orientation: an orientation word in a sentence that refers to the measured wing.
_ORIENTATION = re.compile(
    r"vertical|perpendicular|upright|horizontal|normal to|90° to|right angle",
    re.IGNORECASE,
)
_MEASURED = re.compile(
    r"mosquito|measured|\bS2\b|η|Muijres|coluzzii|Anopheles|insect|Dryad",
    re.IGNORECASE,
)
# phrasings that make the same claim without an orientation word
_ETA_CLAIMS = ("mosquito's wing rotates", "closest to our lowest pitch level")


def _eta_dependent(sentence: str) -> bool:
    # a direct quote is the source's own claim (e.g. Muijres's stroke plane "oriented
    # nearly horizontally"), so its words don't count as ours
    own = re.sub(r'"[^"]*"|“[^”]*”', "", sentence)
    by_kind = _ORIENTATION.search(own) and _MEASURED.search(own)
    return bool(by_kind) or any(c in sentence for c in _ETA_CLAIMS)


def _sentences(text: str) -> list[str]:
    out = []
    for para in re.split(r"\n\s*\n", text):  # a paragraph break always ends a sentence
        flat = re.sub(r"\s+", " ", para)
        out += [s.strip(" -") for s in re.split(_SENTENCE_BREAK, flat)]
    return out


def _eta_violations(prose: str) -> list[str]:
    return [
        s
        for s in _sentences(prose)
        if _eta_dependent(s) and not s.startswith(_CONDITIONAL)
    ]


def _block_prose(name: str) -> str:
    """A generated block's text without its table rows (cells are checked separately)."""
    lines = fb.render(name).splitlines()
    return "\n".join("" if ln.lstrip().startswith("|") else ln for ln in lines)


# sentence ends: . ? ! (not after "et al.", "p.", "pp.", "Fig.", "e.g.", "i.e.", nor after
# a lone capital letter when an unformatted lowercase letter follows, as in "A. coluzzii"), or ; : before a
# capital, or a list bullet
_SENTENCE_BREAK = (
    r"(?<!\bal\.)(?<!\bp\.)(?<!\bpp\.)(?<!Fig\.)(?<!e\.g\.)(?<!i\.e\.)"
    r"(?<=[.?!])(?!(?<=[A-Z]\.)\s+[a-z])\s+"
    r"|(?<=[;:])\s+(?=[A-Z])|\s+(?=- )"
)


@pytest.mark.parametrize("path", [fb.PAGE, fb.FUTURE_WORK])
def test_eta_dependent_prose_opens_with_the_conditional(path):
    """Spec: a statement that depends on eta's zero reference begins with the literal."""
    assert _eta_violations(fb.strip_blocks(path.read_text(encoding="utf-8"))) == []


@pytest.mark.parametrize("name", list(fb.BLOCKS))
def test_eta_dependent_block_prose_opens_with_the_conditional(name):
    """Generated prose is on the page too, so the same rule applies (#231 re-review)."""
    assert _eta_violations(_block_prose(name)) == []


@pytest.mark.parametrize(
    "claim",
    [
        "The measured mean wingbeat never passes through horizontal at reversal.",
        "Our pitch rotates through horizontal and the mosquito's through vertical.",
        "The measured chord stands nearly perpendicular when the stroke reverses.",
        "In S2 the wing is upright at reversal.",
        "At reversal the measured chord is normal to the stroke plane.",
        "The measured wing is at 90° to the stroke plane at reversal.",
        "The measured wing is nearly at right angles to the stroke plane at reversal.",
        "In Anopheles the wing is upright at reversal.",
        "The insect's wing is upright at reversal.",
        "The wing in the Dryad record is upright at reversal.",
        "In *A. coluzzii* the wing is upright at reversal.",
    ],
)
def test_eta_check_flags_rewordings(claim):
    """The check catches the kind of claim, not one phrasing of it."""
    assert _eta_violations(f"Some context.\n\n{claim}") == [claim]
    assert _eta_violations(f"{_CONDITIONAL}, {claim[0].lower()}{claim[1:]}") == []


def test_eta_check_lets_a_paragraph_break_end_a_conditional_fragment():
    text = f"{_CONDITIONAL}, see below\n\nThe measured wing is upright at reversal."
    assert _eta_violations(text) == ["The measured wing is upright at reversal."]


@pytest.mark.parametrize(
    "ending", ["Fig. 4, panel C.", "Table S3 column B.", "Fig. 4C."]
)
def test_eta_check_ends_a_conditional_sentence_at_a_letter_before_a_capital(ending):
    """A conditional sentence ending in a lone letter must not cover the next one."""
    claim = "The measured wing is vertical at reversal."
    text = f"{_CONDITIONAL}, the measured wing is upright, see {ending} {claim}"
    assert _eta_violations(text) == [claim]


@pytest.mark.parametrize(
    "claim",
    [
        # contrasting ours with "insect-like" says where the insect's wing is
        "Our wing is horizontal at reversal, which is not insect-like.",
        "An insect-like wing stands vertical at reversal.",
    ],
)
def test_eta_check_reads_insect_like_as_the_measured_wing(claim):
    assert _eta_violations(claim) == [claim]


def test_eta_check_ends_a_sentence_before_a_lowercase_word_after_a_word():
    """Only a lone capital and full stop keep a lowercase word in the same sentence."""
    claim = "the measured wing is vertical at reversal."
    for ending in ("see the table.", "see S2a.", "see 4."):
        assert _eta_violations(f"{_CONDITIONAL}, {ending} {claim}") == [claim]


def test_eta_check_passes_claims_about_our_wing_only():
    assert _eta_violations("Our pitch rotates through horizontal at mid-stroke.") == []


def test_eta_check_ignores_quoted_source_text():
    quoted = 'Muijres\'s stroke plane "is oriented nearly horizontally" (p. 3755).'
    assert _eta_violations(quoted) == []
    curly = "Muijres's stroke plane “is oriented nearly horizontally” (p. 3755)."
    assert _eta_violations(curly) == []
    assert _eta_violations('The measured wing "x" is upright.') != []


def test_eta_dependent_table_cells_carry_the_full_conditional():
    lowered = _CONDITIONAL[0].lower() + _CONDITIONAL[1:]
    for name in ("comparison", "reversal"):
        row = _row(fb.render(name), "Angle to stroke plane at mid-stroke")
        cell = row.split(" | ")[1]
        assert cell.endswith(f"({lowered})"), name


@pytest.mark.parametrize("path", [fb.PAGE, fb.FUTURE_WORK])
def test_prose_does_not_call_k_a_different_order_from_re(path):
    """The ratio rows show k and Re differ from ours by similar factors (#231 re-review)."""
    prose = fb.strip_blocks(path.read_text(encoding="utf-8"))
    assert "not of the same order" not in prose
    assert "The reduced frequency is not" not in prose


def test_future_work_says_the_matched_point_matches_k_and_re_l():
    sec = _future_work_section_1()
    assert "k and Re_L" in sec
    assert "match the mosquito's k and Re," not in sec


def test_configuration_count_follows_the_grid(monkeypatch):
    monkeypatch.setattr(c, "PRELIM_GRID_PITCH_AMP_DEG", (30.0, 60.0))
    assert "Corpus (18 configurations)" in fb.render("comparison")


def test_completeness_check_flags_unlisted_sweep_and_private_reads():
    listed = {("constants", "CHORD")}
    reads = {("constants", "CHORD"), ("sweep", "LEVELS"), ("flight_scale", "_K")}
    bad = _completeness_violations(reads, defined={"_K"}, listed=listed)
    assert "unlisted input sweep.LEVELS" in bad
    assert "unlisted input flight_scale._K" in bad
    assert "unlisted _K" in bad
    assert _completeness_violations({("constants", "CHORD")}, set(), listed) == []
    stale = _completeness_violations(set(), set(), listed)
    assert stale == ["MODULE_INPUTS lists ('constants', 'CHORD') but it is never read"]


@pytest.mark.parametrize(
    "src",
    [
        pytest.param(_C + "x = vars(constants)['CHORD']\n", id="vars"),
        pytest.param(_C + "x = constants.__dict__['CHORD']\n", id="dunder-dict"),
        pytest.param(
            "from mosquito_cfd.force_surrogate.constants import *\n", id="star-import"
        ),
    ],
)
def test_ast_scan_rejects_opaque_access(src):
    with pytest.raises(AssertionError, match="opaque"):
        _scan(src, own="snippet")


def test_inputs_row_keeps_spread_and_n_after_a_unit_change(monkeypatch):
    e = fs.SOURCED["wing_length_measured"]
    reg = dict(fs.SOURCED)
    reg["wing_length_measured"] = dataclasses.replace(
        e, value=e.value * 1e-3, sd=e.sd * 1e-3, unit="m"
    )
    row = _row(fb.render("inputs", reg), "Wing length, measured")
    assert "±" in row and f"(n = {e.n})" in row
    assert "3.0247 ± 0.13 mm" in row


def test_frequency_block_says_which_maximum_chord_is_longer(monkeypatch):
    entry = fs.SOURCED["c_max"]
    monkeypatch.setitem(
        fs.SOURCED, "c_max", dataclasses.replace(entry, value=1.2 * entry.value)
    )
    block = " ".join(fb.render("frequency").split())
    assert "our maximum chord is the shorter" in block


def _frequency_rows(block: str) -> list[list[str]]:
    """Body rows as [label, f*, ν*, Hz] with the cell labels and unit removed."""
    rows = []
    for line in block.splitlines():
        if not line.startswith("| ") or line.startswith(("| ---", "| Configuration")):
            continue
        label, f_star, nu_star, hz = (
            cell.strip() for cell in line.strip("|").split("|")
        )
        assert f_star.startswith("f* = ") and nu_star.startswith("ν* = ")
        assert hz.endswith(" Hz")
        rows.append([label, f_star[5:], nu_star[5:], hz[:-3]])
    return rows


def test_every_frequency_row_is_computed_from_its_own_cells(monkeypatch):
    """Each row's Hz is equivalent_frequency(f*, ν*) of the values it shows, read at call time."""
    monkeypatch.setattr(c, "MOSQUITO_REF_NU_STAR", 0.03)
    monkeypatch.setattr(c, "VALIDATED_NU_STAR", 0.2)
    rows = _frequency_rows(fb.render("frequency"))
    assert [r[2] for r in rows[1:]] == ["0.03", "0.2", "0.2", "0.2", "0.2"]
    for label, f_star, nu_star, hz in rows:
        assert hz == f"{fs.equivalent_frequency(float(f_star), float(nu_star)):.2f}", (
            label
        )


def test_frequency_block_uses_the_registry_it_is_given():
    reg = dict(fs.SOURCED)
    entry = reg["arena_temperature"]
    reg["arena_temperature"] = dataclasses.replace(entry, value=entry.value + 10.0)
    rows = _frequency_rows(fb.render("frequency", reg))
    validated = rows[2]
    assert validated[0] == "Validated point"
    assert validated[3] == f"{fs.equivalent_frequency(1.0, 0.115, registry=reg):.2f}"
    assert validated[3] != _frequency_rows(fb.render("frequency"))[2][3]


def test_frequency_block_quotes_the_mosquito_maximum_chord_whatever_our_chord(
    monkeypatch,
):
    monkeypatch.setattr(c, "CHORD", 1.1 * c.CHORD)
    block = " ".join(fb.render("frequency").split())
    mm = 1e3 * fs.mosquito_planform().max_chord
    assert f"The mosquito's maximum chord is {mm:.5f} mm" in block


def test_frequency_rows_label_their_own_cells_so_the_guard_sees_them():
    """Each row names f* and Hz itself, so the frequency rule fires on it outside the block."""
    from test_grid_anchor_claims import frequency, units

    rows = [u for u in units(fb.render("frequency")) if u.startswith("| ")]
    body = [u for u in rows if not u.startswith(("| ---", "| Configuration"))]
    assert len(body) == 6
    assert all(frequency(u) for u in body)


def test_the_matched_row_uses_the_matched_points_own_frequency(monkeypatch):
    mp = dict(fs.matched_point())
    mp["f_star"] = 1.2
    monkeypatch.setattr(fs, "matched_point", lambda registry=None: mp)
    label, f_star, nu_star, hz = _frequency_rows(fb.render("frequency"))[0]
    assert label == "Matched point (exact ν*)"
    assert f_star == "1.2"
    assert hz == f"{fs.equivalent_frequency(1.2, mp['nu_star']):.2f}"


def test_frequency_block_says_when_the_maximum_chords_are_equal(monkeypatch):
    ell = fs.deck_unit_length_m()
    planform = fs.mosquito_planform
    monkeypatch.setattr(
        fs,
        "mosquito_planform",
        lambda registry=None: dataclasses.replace(planform(registry), max_chord=ell),
    )
    block = " ".join(fb.render("frequency").split())
    assert "our maximum chord is the same length" in block


# The spec lists, verbatim ("Every drift that changes a value the frequency block renders").
_SHALL_NAME_FREQUENCY = {
    ("SOURCED", "frequency"),
    ("SOURCED", "arena_temperature"),
    ("SOURCED", "wing_length_R"),
    ("SOURCED", "wing_area_S"),
    ("SOURCED", "c_max"),
    ("constants", "CHORD"),
    ("constants", "VALIDATED_NU_STAR"),
    ("constants", "VALIDATED_F_STAR"),
    ("constants", "MOSQUITO_REF_F_STAR"),
    ("constants", "MOSQUITO_REF_NU_STAR"),
    ("constants", "PRELIM_GRID_FREQUENCY_FSTAR"),
    ("flight_scale", "USSA_BETA"),
    ("flight_scale", "USSA_SUTHERLAND_S_K"),
    ("flight_scale", "USSA_R_STAR"),
    ("flight_scale", "USSA_P0_PA"),
    ("flight_scale", "USSA_M0"),
    ("flight_scale", "_ABSOLUTE_ZERO_C"),
}
_SHALL_NOT_NAME_FREQUENCY = {
    ("SOURCED", "stroke_amplitude"),
    ("SOURCED", "S_yy"),
    ("constants", "SPAN"),
    ("constants", "R_TIP"),
    ("constants", "R_GYRATION"),
    ("constants", "VALIDATED_PHI_AMP_DEG"),
    ("constants", "VALIDATED_PITCH_AMP_DEG"),
    ("constants", "PRELIM_GRID_STROKE_AMP_DEG"),
    ("constants", "PRELIM_GRID_PITCH_AMP_DEG"),
    ("constants", "MOSQUITO_REF_PHI_AMP_DEG"),
    ("constants", "MOSQUITO_REF_PITCH_AMP_DEG"),
}


def _drift_sets(key) -> list[set[str]]:
    if key[0] == "SOURCED":
        return [SOURCED_DRIFTS[key[1]]]
    blocks = MODULE_DRIFTS[key]
    return list(blocks) if isinstance(blocks, tuple) else [blocks]


def test_drift_sets_follow_the_spec_lists():
    for key in _SHALL_NAME_FREQUENCY:
        assert all("frequency" in s for s in _drift_sets(key)), key
    for key in _SHALL_NOT_NAME_FREQUENCY:
        assert all("frequency" not in s for s in _drift_sets(key)), key
    for name in ("MOSQUITO_REF_PHI_AMP_DEG", "MOSQUITO_REF_PITCH_AMP_DEG"):
        assert MODULE_DRIFTS[("constants", name)] == {"matched"}
    for name in ("MOSQUITO_REF_F_STAR", "MOSQUITO_REF_NU_STAR"):
        assert MODULE_DRIFTS[("constants", name)] == {"matched", "frequency"}


def test_future_work_states_the_pilot_as_proposed():
    text = " ".join(fb.FUTURE_WORK.read_text(encoding="utf-8").split())
    assert "is being checked" not in text
    assert "a pre-registered pilot is to check" not in text
    assert "whether the grid resolves it is proposed for a pilot (#201)" in text


def test_frequency_prose_quotes_the_reference_frequency(monkeypatch):
    monkeypatch.setattr(c, "MOSQUITO_REF_F_STAR", 1.2)
    block = " ".join(fb.render("frequency").split())
    assert "so the reference point can keep f* = 1.2, the validated time scale" in block
