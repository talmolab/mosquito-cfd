"""Tests for mosquito_cfd.flight_scale (add-anopheles-flight-numbers, #217).

Spec: openspec/specs/mosquito-flight-scale/spec.md.
Every expected value here was recomputed independently in the proposal reviews; none is
read back from the implementation.
"""

import ast
import dataclasses
import json
import math
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

from mosquito_cfd import flight_scale as fs
from mosquito_cfd.force_surrogate import constants as c
from mosquito_cfd.force_surrogate import sweep

_REPO = Path(__file__).resolve().parents[1]
_MANIFEST = _REPO / "examples" / "prelim_sweep" / "sweep_manifest.json"

_BAD = [0.0, -1.0, math.nan, math.inf, -math.inf]

# ---------------------------------------------------------------------------
# C1: air (U.S. Standard Atmosphere 1976)
# ---------------------------------------------------------------------------


def test_sea_level_air_matches_ussa_tables():
    """Spec "Sea-level values": mu, rho and nu at 15 C to rel 5e-5."""
    assert fs.air_dynamic_viscosity_ussa1976(15.0) == pytest.approx(1.7894e-5, rel=5e-5)
    assert fs.air_density_ussa1976(15.0) == pytest.approx(1.2250, rel=5e-5)
    assert fs.air_kinematic_viscosity_ussa1976(15.0) == pytest.approx(
        1.4607e-5, rel=5e-5
    )


def test_sutherland_110k_mutant_fails_the_sea_level_check(monkeypatch):
    """The Table 2 misprint S = 110 K gives mu = 1.7912e-5, outside the tolerance."""
    monkeypatch.setattr(fs, "USSA_SUTHERLAND_S_K", 110.0)
    mu = fs.air_dynamic_viscosity_ussa1976(15.0)
    assert mu == pytest.approx(1.7912e-5, rel=5e-5)
    assert mu != pytest.approx(1.7894e-5, rel=5e-5)


def test_arena_temperature_viscosity():
    """Spec "Arena temperature": nu(28.5 C) = 1.5842e-5 to rel 1e-4."""
    assert fs.air_kinematic_viscosity_ussa1976(28.5) == pytest.approx(
        1.5842e-5, rel=1e-4
    )


@pytest.mark.parametrize(
    "func",
    [
        fs.air_dynamic_viscosity_ussa1976,
        fs.air_density_ussa1976,
        fs.air_kinematic_viscosity_ussa1976,
    ],
)
@pytest.mark.parametrize("t", [-273.15, -274.0, math.nan, math.inf, -math.inf])
def test_air_functions_reject_non_physical_temperature(func, t):
    with pytest.raises(ValueError):
        func(t)


# ---------------------------------------------------------------------------
# C1: Definitions L and P
# ---------------------------------------------------------------------------


def test_definition_l_known_answers():
    """Phi = 180 deg, f = 1, r2 = 1, cbar = 1: U = 2*pi exactly, k = 0.5 exactly.

    A half-amplitude reading gives pi; no degree-to-radian conversion gives 360; a peak speed
    gives pi**2. All three fail.
    """
    assert fs.mean_speed_at_r2(180.0, 1.0, 1.0) == pytest.approx(2 * math.pi, rel=1e-12)
    assert fs.reduced_frequency(180.0, 1.0, 1.0) == pytest.approx(0.5, rel=1e-12)


def test_mean_speed_equals_numerical_mean_of_sinusoid():
    """For phi0*sin(2*pi*tau), the mean |phi_dot|*r2 equals U(Phi = 2*phi0); peak/mean = pi/2."""
    phi0_deg, f, r2 = 35.0, 1.15, 1.677
    tau = np.linspace(0.0, 1.0, 200_001)[:-1]
    phidot = 2 * math.pi * f * math.radians(phi0_deg) * np.cos(2 * math.pi * tau)
    mean_speed = np.mean(np.abs(phidot)) * r2
    u = fs.mean_speed_at_r2(2 * phi0_deg, f, r2)
    assert mean_speed == pytest.approx(u, rel=1e-6)
    assert np.max(np.abs(phidot)) * r2 / u == pytest.approx(math.pi / 2, rel=1e-6)


def test_reynolds_mean_chord_r2_is_u_cbar_over_nu():
    u = fs.mean_speed_at_r2(42.0, 579.0, 1.7e-3)
    assert fs.reynolds_mean_chord_r2(42.0, 579.0, 1.7e-3, 0.78e-3, 1.58e-5) == (
        pytest.approx(u * 0.78e-3 / 1.58e-5, rel=1e-12)
    )


def test_reduced_frequency_is_scale_free():
    k = fs.reduced_frequency(42.0, 0.78e-3, 1.69e-3)
    for s in (0.5, 2.0, 1e3):
        assert fs.reduced_frequency(42.0, s * 0.78e-3, s * 1.69e-3) == pytest.approx(
            k, rel=1e-12
        )


def test_definition_p_reproduces_the_corpus_manifest():
    """Spec "Definition P reproduces the corpus": min/max equal the manifest's reynolds."""
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    nu = manifest["nu_star"]
    assert nu == c.VALIDATED_NU_STAR
    grid = sweep.build_kinematic_grid(
        c.PRELIM_GRID_STROKE_AMP_DEG,
        c.PRELIM_GRID_FREQUENCY_FSTAR,
        c.PRELIM_GRID_PITCH_AMP_DEG,
    )
    re = [
        fs.reynolds_repo(
            2 * g["stroke_amp_deg"], g["frequency_fstar"], nu, c.R_TIP, c.CHORD
        )
        for g in grid
    ]
    expected = [cfg["reynolds"] for cfg in manifest["configs"]]
    assert min(re) == pytest.approx(min(expected), rel=1e-12)
    assert max(re) == pytest.approx(max(expected), rel=1e-12)
    assert manifest["r_mid"] == c.R_TIP / 2


def test_definition_p_validation_point():
    re = fs.reynolds_repo(
        2 * c.VALIDATED_PHI_AMP_DEG,
        c.VALIDATED_F_STAR,
        c.VALIDATED_NU_STAR,
        c.R_TIP,
        c.CHORD,
    )
    assert re == pytest.approx(100.126, rel=1e-5)


def test_definition_p_passes_half_amplitude_and_multiplies_by_chord():
    """Total stroke 42 deg must reach compute_reynolds as 21 deg, then x c_max."""
    re = fs.reynolds_repo(42.0, 579.0, 1.5842e-5, 3.03108e-3, 0.92969e-3)
    core = sweep.compute_reynolds(21.0, 579.0, 1.5842e-5, r_mid=3.03108e-3 / 2)
    assert re == pytest.approx(core * 0.92969e-3, rel=1e-12)


@pytest.mark.parametrize("pos", range(3))
@pytest.mark.parametrize("bad", _BAD)
def test_mean_speed_rejects_non_physical(pos, bad):
    args = [42.0, 579.0, 1.7e-3]
    args[pos] = bad
    with pytest.raises(ValueError):
        fs.mean_speed_at_r2(*args)


@pytest.mark.parametrize("pos", range(3))
@pytest.mark.parametrize("bad", _BAD)
def test_reduced_frequency_rejects_non_physical(pos, bad):
    args = [42.0, 0.78e-3, 1.7e-3]
    args[pos] = bad
    with pytest.raises(ValueError):
        fs.reduced_frequency(*args)


@pytest.mark.parametrize("pos", range(5))
@pytest.mark.parametrize("bad", _BAD)
def test_reynolds_mean_chord_r2_rejects_non_physical(pos, bad):
    args = [42.0, 579.0, 1.7e-3, 0.78e-3, 1.58e-5]
    args[pos] = bad
    with pytest.raises(ValueError):
        fs.reynolds_mean_chord_r2(*args)


@pytest.mark.parametrize("pos", range(5))
@pytest.mark.parametrize("bad", _BAD)
def test_reynolds_repo_rejects_non_physical(pos, bad):
    """Includes a NaN nu, which compute_reynolds itself lets through."""
    args = [42.0, 579.0, 1.58e-5, 3.03e-3, 0.93e-3]
    args[pos] = bad
    with pytest.raises(ValueError):
        fs.reynolds_repo(*args)


# ---------------------------------------------------------------------------
# C2: planforms and fixture integrity
# ---------------------------------------------------------------------------

_VV_README = _REPO / "tests" / "fixtures" / "van_veen_2022" / "README.md"
_S2_README = _REPO / "tests" / "fixtures" / "muijres_2017" / "README.md"


def _readme_sha(readme: Path, filename: str) -> str:
    for line in readme.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"| `{filename}` |"):
            return line.split("`")[3]
    raise AssertionError(f"{filename} not in {readme}")


def test_sha_constants_match_fixture_readmes():
    assert fs.VAN_VEEN_DB_SHA256 == _readme_sha(_VV_README, "wing_geometry_DB.mat")
    assert fs.MUIJRES_S2_SHA256 == _readme_sha(
        _S2_README, "databaseS2_FourierSeries.mat"
    )


def test_mosquito_wing_values_over_all_stored_samples():
    """Spec "Mosquito wing values": trapezoid over all stored samples (y0 is 22 um inboard)."""
    w = fs.van_veen_mosquito_wing()
    assert w.length == pytest.approx(3.03108e-3, rel=1e-5)
    assert w.area == pytest.approx(2.36417e-6, rel=1e-5)
    assert w.r2 == pytest.approx(1.69174e-3, rel=1e-5)
    assert w.mean_chord == pytest.approx(w.area / w.length, rel=1e-15)
    assert w.max_chord == pytest.approx(0.9296875e-3, rel=1e-12)
    assert w.s_yy == pytest.approx(w.stored_s_yy, rel=1e-3)


def test_mosquito_wing_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="nope.mat"):
        fs.van_veen_mosquito_wing(tmp_path / "nope.mat")


def test_mosquito_wing_altered_file(tmp_path):
    src = _REPO / "tests" / "fixtures" / "van_veen_2022" / "wing_geometry_DB.mat"
    data = bytearray(src.read_bytes())
    data[-1] ^= 0xFF
    bad = tmp_path / "wing_geometry_DB.mat"
    bad.write_bytes(bytes(data))
    with pytest.raises(ValueError, match="sha256"):
        fs.van_veen_mosquito_wing(bad)


def test_sim_planform_is_the_nominal_outline():
    p = fs.sim_planform()
    assert p.mean_chord == pytest.approx(math.pi / 4, rel=1e-6)
    assert p.r2 == pytest.approx(1.677051, rel=1e-6)
    assert p.length == c.R_TIP
    assert p.max_chord == c.CHORD


# ---------------------------------------------------------------------------
# C2: registry
# ---------------------------------------------------------------------------

_GOOD = dict(
    name="x",
    value=1.0,
    unit="Hz",
    sd=None,
    n=None,
    source="Muijres 2017",
    locator="p. 3758",
    tag="steady free flight",
    note="",
)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("source", "Bomphrey 2017"),
        ("tag", "hover"),
        ("value", math.nan),
        ("value", math.inf),
    ],
)
def test_malformed_sourced_value_names_the_field(field, bad):
    with pytest.raises(ValueError, match=field):
        fs.SourcedValue(**{**_GOOD, field: bad})


def test_unknown_value_needs_a_note():
    with pytest.raises(ValueError, match="note"):
        fs.SourcedValue(**{**_GOOD, "value": None, "note": ""})
    fs.SourcedValue(**{**_GOOD, "value": None, "note": "not printed"})


def test_registry_keys_are_names():
    assert all(k == v.name for k, v in fs.SOURCED.items())


@pytest.mark.parametrize(
    ("name", "value", "sd", "n", "source", "tag"),
    [
        (
            "frequency",
            579.0,
            38.0,
            29,
            "Muijres 2017 supplement",
            "take-off aerial phase",
        ),
        (
            "stroke_amplitude",
            42.0,
            5.0,
            29,
            "Muijres 2017 supplement",
            "take-off aerial phase",
        ),
        (
            "pitch_amplitude",
            121.0,
            10.0,
            29,
            "Muijres 2017 supplement",
            "take-off aerial phase",
        ),
        ("frequency_steady", 577.0, 41.0, 264, "Muijres 2017", "steady free flight"),
        ("frequency_van_veen", 600.0, None, None, "van Veen 2022", "hovering"),
        ("body_mass", 1.23, 0.08, 31, "Muijres 2017", "estimated"),
        ("arena_temperature", 28.5, 1.08, None, "Muijres 2017", "assumption"),
        (
            "wing_length_measured",
            3.024727,
            0.129582,
            38,
            "Dryad 1b312",
            "take-off aerial phase",
        ),
    ],
)
def test_registry_rows(name, value, sd, n, source, tag):
    e = fs.SOURCED[name]
    assert e.value == pytest.approx(value, rel=1e-6)
    assert (e.sd is None) == (sd is None)
    if sd is not None:
        assert e.sd == pytest.approx(sd, rel=1e-5)
    assert e.n == n
    assert (e.source, e.tag) == (source, tag)
    assert e.locator


def test_air_composition_is_a_valueless_assumption():
    e = fs.SOURCED["air_composition"]
    assert e.value is None and e.tag == "assumption" and "1 atm" in e.note


def test_planform_rows_equal_the_fixture():
    w = fs.van_veen_mosquito_wing()
    for name, attr in (
        ("wing_length_R", "length"),
        ("wing_area_S", "area"),
        ("S_yy", "s_yy"),
        ("c_max", "max_chord"),
    ):
        e = fs.SOURCED[name]
        assert e.tag == "CFD model" and e.source == "van Veen 2022"
        assert e.value == pytest.approx(getattr(w, attr), rel=1e-12)


# ---------------------------------------------------------------------------
# C2: Dryad S2 mean wingbeat
# ---------------------------------------------------------------------------


def _extreme_offsets(wb):
    """Beat fraction from stroke max to rotation max, and from stroke min to rotation min."""
    tau = wb["tau"]
    d_max = (tau[np.argmax(wb["rotation"])] - tau[np.argmax(wb["stroke"])]) % 1.0
    d_min = (tau[np.argmin(wb["rotation"])] - tau[np.argmin(wb["stroke"])]) % 1.0
    return d_max, d_min


def test_s2_blocks_order_matches_table_s3_and_timing():
    wb = fs.mean_wingbeat_s2(n=20_000)
    assert 37.0 <= np.ptp(wb["stroke"]) <= 47.0
    assert 111.0 <= np.ptp(wb["rotation"]) <= 131.0
    d_max, d_min = _extreme_offsets(wb)
    assert d_max == pytest.approx(0.25, abs=0.05)
    assert d_min == pytest.approx(0.25, abs=0.05)
    assert wb["frequency"] == pytest.approx(576.6, abs=0.05)


def test_s2_interleaved_order_fails_timing():
    wb = fs.mean_wingbeat_s2(n=20_000, order="interleaved")
    d_max, d_min = _extreme_offsets(wb)
    assert not (abs(d_max - 0.25) <= 0.05 and abs(d_min - 0.25) <= 0.05)


def test_s2_altered_file(tmp_path):
    src = _REPO / "tests" / "fixtures" / "muijres_2017" / "databaseS2_FourierSeries.mat"
    data = bytearray(src.read_bytes())
    data[-1] ^= 0xFF
    bad = tmp_path / "s2.mat"
    bad.write_bytes(bytes(data))
    with pytest.raises(ValueError, match="sha256"):
        fs.mean_wingbeat_s2(path=bad)


# ---------------------------------------------------------------------------
# C3: computed comparison, matched point and reversal
# ---------------------------------------------------------------------------


def test_mosquito_comparison_values():
    """Spec "Mosquito comparison values" (579 Hz, 42 deg, 28.5 C)."""
    m = fs.comparison()["mosquito"]
    assert m["k"] == pytest.approx(0.98796, rel=1e-4)
    assert m["re_l"] == pytest.approx(70.703, rel=1e-4)
    assert m["re_l_20c"] == pytest.approx(74.374, rel=1e-4)
    assert m["re_l_30c"] == pytest.approx(70.086, rel=1e-4)
    assert m["re_p"] == pytest.approx(118.59, rel=1e-4)


def test_half_amplitude_misread_fails_the_mosquito_k():
    """21 deg (the half-amplitude) passed as Phi gives k = 1.976, which must not match."""
    w = fs.van_veen_mosquito_wing()
    k_wrong = fs.reduced_frequency(21.0, w.mean_chord, w.r2)
    assert k_wrong == pytest.approx(1.976, rel=1e-3)
    assert k_wrong != pytest.approx(fs.comparison()["mosquito"]["k"], rel=1e-4)


def test_simulation_comparison_values():
    """Spec "Simulation comparison values"."""
    cmp_ = fs.comparison()
    corpus, val = cmp_["corpus"], cmp_["validation"]
    assert corpus["k"] == pytest.approx((0.38317, 0.60213), rel=1e-4)
    assert corpus["re_l"] == pytest.approx((23.788, 50.575), rel=1e-4)
    assert val["k"] == pytest.approx(0.30106, rel=1e-4)
    assert val["re_l"] == pytest.approx(55.972, rel=1e-4)
    assert val["re_p"] == pytest.approx(100.126, rel=1e-5)
    assert corpus["stroke_pp"] == (70.0, 90.0, 110.0)
    assert corpus["pitch_pp"] == (60.0, 90.0, 120.0)
    assert corpus["frequency"] == (0.85, 1.0, 1.15)
    assert corpus["n_configs"] == 27
    assert val["stroke_pp"] == 140.0 and val["pitch_pp"] == 90.0


def test_comparison_uses_registry_values():
    """A changed registry entry reaches the mosquito row (registry resolved at call time)."""
    reg = dict(fs.SOURCED)
    reg["frequency"] = dataclasses.replace(reg["frequency"], value=579.0 * 2)
    m = fs.comparison(registry=reg)["mosquito"]
    assert m["re_l"] == pytest.approx(2 * 70.703, rel=1e-4)
    assert m["k"] == pytest.approx(0.98796, rel=1e-4)


def test_matched_point_round_trips():
    """Spec "The matched point round-trips"."""
    mp = fs.matched_point()
    m = fs.comparison()["mosquito"]
    sim = fs.sim_planform()
    assert mp["phi0_deg"] == pytest.approx(21.331, rel=1e-4)
    assert mp["nu_star"] == pytest.approx(0.027743, rel=1e-4)
    k = fs.reduced_frequency(2 * mp["phi0_deg"], sim.mean_chord, sim.r2)
    re = fs.reynolds_mean_chord_r2(
        2 * mp["phi0_deg"], c.VALIDATED_F_STAR, sim.r2, sim.mean_chord, mp["nu_star"]
    )
    assert k == pytest.approx(m["k"], rel=1e-12)
    assert re == pytest.approx(m["re_l"], rel=1e-12)


def test_matched_caveat_comparisons(monkeypatch):
    mp = fs.matched_point()
    assert mp["nu_vs_validated"] == "lower"
    assert mp["nu_factor"] == pytest.approx(4.1452, rel=1e-4)
    assert mp["re_p_vs_validated"] == "above"
    assert mp["re_p_outside_corpus"] is True
    monkeypatch.setattr(c, "VALIDATED_NU_STAR", 0.02)
    flipped = fs.matched_point()
    assert flipped["nu_vs_validated"] == "higher"
    assert flipped["nu_factor"] == pytest.approx(flipped["nu_star"] / 0.02, rel=1e-12)
    assert flipped["nu_factor"] > 1.0


def test_known_answers_for_ratios_and_reversal():
    """Independent recomputation (#231 review) pinned, so a refactor cannot move them."""
    cmp_ = fs.comparison()
    cor, val = cmp_["corpus"], cmp_["validation"]
    assert cor["k_ratio"] == pytest.approx((1.6408, 2.5784), rel=1e-4)
    assert val["k_ratio"] == pytest.approx(3.2816, rel=1e-4)
    assert cor["re_l_ratio"] == pytest.approx((1.3980, 2.9722), rel=1e-4)
    assert val["re_l_ratio"] == pytest.approx(1.2632, rel=1e-4)
    assert cor["re_p_ratio"] == pytest.approx((1.3108, 2.7868), rel=1e-4)
    assert val["re_p_ratio"] == pytest.approx(1.1844, rel=1e-4)
    mp = fs.matched_point()
    assert mp["re_p"] == pytest.approx(126.48, rel=1e-4)
    s2 = fs.reversal_summary()["s2"]
    assert s2["stroke_pp"] == pytest.approx(40.00, abs=0.01)
    assert s2["rotation_pp"] == pytest.approx(117.83, abs=0.01)
    assert s2["deviation_pp"] == pytest.approx(9.01, abs=0.01)
    assert s2["rotation_at_reversals"] == pytest.approx((83.22, 109.22), abs=0.01)
    assert s2["rotation_offset_at_reversals"] == pytest.approx((-7.65, 18.35), abs=0.01)
    assert s2["fig4c_midpoint"] == pytest.approx(0.87, abs=0.01)
    n = fs.notes()
    assert n["r_gyration_ratio"] == pytest.approx(1.01278, rel=1e-5)
    assert n["measured_vs_model_length"] == pytest.approx(0.99790, rel=1e-5)
    assert n["s_yy_vs_stored"] == pytest.approx(0.99972, rel=1e-5)


# ---------------------------------------------------------------------------
# The mosquito reference point (add-mosquito-reference-point, design D2)
# ---------------------------------------------------------------------------

_CONSTANTS_SRC = _REPO / "src" / "mosquito_cfd" / "force_surrogate" / "constants.py"
_REFERENCE = {
    "MOSQUITO_REF_PHI_AMP_DEG": 21.33,
    "MOSQUITO_REF_NU_STAR": 0.02774,
    "MOSQUITO_REF_F_STAR": 1.0,
    "MOSQUITO_REF_PITCH_AMP_DEG": 30.0,
}


def reference_point_mismatches(registry=None) -> list[str]:
    """The rounded constants that no longer equal the matched point, rounded to 4 s.f."""
    mp = fs.matched_point(registry)
    rounded = {
        "MOSQUITO_REF_PHI_AMP_DEG": float(f"{mp['phi0_deg']:.4g}"),
        "MOSQUITO_REF_NU_STAR": float(f"{mp['nu_star']:.4g}"),
    }
    return [name for name, value in rounded.items() if getattr(c, name) != value]


def test_reference_constants_are_four_literals_defined_once():
    """Spec "The mosquito reference point is the rounded matched point": literals, by AST."""
    tree = ast.parse(_CONSTANTS_SRC.read_text(encoding="utf-8"))
    found: dict[str, list[object]] = {}
    for node in ast.walk(tree):
        targets = []
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        for target in targets:
            if isinstance(target, ast.Name) and target.id.startswith("MOSQUITO_REF"):
                literal = value.value if isinstance(value, ast.Constant) else value
                found.setdefault(target.id, []).append(literal)
    assert found == {name: [v] for name, v in _REFERENCE.items()}
    for name, value in _REFERENCE.items():
        assert getattr(c, name) == value
        assert type(getattr(c, name)) is float


def test_reference_constants_are_the_rounded_matched_point():
    """Spec "The constants are the matched point, rounded"."""
    assert reference_point_mismatches() == []
    mp = fs.matched_point()
    assert c.MOSQUITO_REF_PHI_AMP_DEG == float(f"{mp['phi0_deg']:.4g}")
    assert c.MOSQUITO_REF_NU_STAR == float(f"{mp['nu_star']:.4g}")
    assert c.MOSQUITO_REF_F_STAR == c.VALIDATED_F_STAR
    assert c.MOSQUITO_REF_PITCH_AMP_DEG in c.PRELIM_GRID_PITCH_AMP_DEG


def test_rounding_keeps_the_match():
    """Spec "Rounding keeps the match": k and Re_L at the deck values, rel 1e-4."""
    m = fs.comparison()["mosquito"]
    sim = fs.sim_planform()
    stroke = 2 * c.MOSQUITO_REF_PHI_AMP_DEG
    k = fs.reduced_frequency(stroke, sim.mean_chord, sim.r2)
    re_l = fs.reynolds_mean_chord_r2(
        stroke, c.MOSQUITO_REF_F_STAR, sim.r2, sim.mean_chord, c.MOSQUITO_REF_NU_STAR
    )
    assert k == pytest.approx(m["k"], rel=1e-4)
    assert re_l == pytest.approx(m["re_l"], rel=1e-4)
    # Design D2's values, recomputed on the branch.
    assert k == pytest.approx(0.98802, rel=1e-4)
    assert re_l == pytest.approx(70.706, rel=1e-4)


@pytest.mark.parametrize(
    ("entry", "named", "nu_rounded", "phi_rounded"),
    [
        ("frequency", ["MOSQUITO_REF_NU_STAR"], 0.02522, 21.33),
        ("stroke_amplitude", ["MOSQUITO_REF_PHI_AMP_DEG"], 0.02774, 23.46),
    ],
)
def test_a_moved_sourced_value_is_caught(entry, named, nu_rounded, phi_rounded):
    """Spec "A moved sourced value is caught": the exact list, and only the one constant."""
    reg = dict(fs.SOURCED)
    reg[entry] = dataclasses.replace(reg[entry], value=1.1 * reg[entry].value)
    assert reference_point_mismatches(reg) == named
    mp = fs.matched_point(reg)
    assert float(f"{mp['nu_star']:.4g}") == nu_rounded
    assert float(f"{mp['phi0_deg']:.4g}") == phi_rounded


# ---------------------------------------------------------------------------
# Equivalent frequency (add-mosquito-reference-point, design D3)
# ---------------------------------------------------------------------------


def test_matched_point_reproduces_the_measured_frequency():
    """Spec "The matched point reproduces the measured frequency" (an algebra check)."""
    mp = fs.matched_point()
    hz = fs.equivalent_frequency(c.VALIDATED_F_STAR, mp["nu_star"])
    assert hz == pytest.approx(fs.SOURCED["frequency"].value, rel=1e-12)


@pytest.mark.parametrize(
    ("f_star", "nu_star", "hz"),
    [
        (1.0, 0.02774, 579.06),
        (1.0, 0.115, 139.68),
        (0.85, 0.115, 118.73),
        (1.15, 0.115, 160.63),
    ],
)
def test_equivalent_frequency_known_answers(f_star, nu_star, hz):
    """Spec "Known answers" (design D3's table, recomputed independently)."""
    assert fs.equivalent_frequency(f_star, nu_star) == pytest.approx(hz, rel=1e-4)


def test_deck_unit_length_known_answers():
    """ℓ under each choice, the mosquito's maximum chord and the factor (design D3)."""
    mean = fs.deck_unit_length_m()
    peak = fs.deck_unit_length_m(match="max")
    assert mean == pytest.approx(0.99309e-3, rel=1e-4)
    assert peak == pytest.approx(0.92969e-3, rel=1e-4)
    assert fs.mosquito_planform().max_chord == pytest.approx(0.92969e-3, rel=1e-4)
    assert (mean / peak) ** 2 == pytest.approx(1.1411, rel=1e-4)
    assert fs.equivalent_frequency(1.0, 0.115, match="max") == pytest.approx(
        1.1411 * 139.68, rel=2e-4
    )


def test_equivalent_frequency_scales_as_f_star_over_nu_star():
    base = fs.equivalent_frequency(1.0, 0.1)
    assert fs.equivalent_frequency(2.0, 0.1) == pytest.approx(2 * base, rel=1e-12)
    assert fs.equivalent_frequency(1.0, 0.2) == pytest.approx(base / 2, rel=1e-12)


def test_equivalent_frequency_follows_the_registry():
    reg = dict(fs.SOURCED)
    reg["arena_temperature"] = dataclasses.replace(
        reg["arena_temperature"], value=reg["arena_temperature"].value + 10.0
    )
    assert fs.equivalent_frequency(1.0, 0.115, registry=reg) > fs.equivalent_frequency(
        1.0, 0.115
    )


@pytest.mark.parametrize("bad", _BAD)
@pytest.mark.parametrize("argument", ["f_star", "nu_star"])
def test_equivalent_frequency_rejects_non_physical_inputs(argument, bad):
    """Spec "Non-physical inputs": ValueError naming the argument."""
    kwargs = {"f_star": 1.0, "nu_star": 0.115, argument: bad}
    with pytest.raises(ValueError, match=argument):
        fs.equivalent_frequency(**kwargs)


def test_deck_unit_length_rejects_an_unknown_choice():
    with pytest.raises(ValueError, match="match"):
        fs.deck_unit_length_m(match="tip")
    with pytest.raises(ValueError, match="match"):
        fs.equivalent_frequency(1.0, 0.115, match="tip")


class _FloatOnly:
    """Converts to a float but is not a real number."""

    def __float__(self) -> float:
        return 1.0


@pytest.mark.parametrize("argument", ["f_star", "nu_star"])
@pytest.mark.parametrize(
    "bad",
    [
        True,
        False,
        np.True_,
        np.False_,
        10**400,
        -(10**400),
        "1.0",
        b"1",
        None,
        1j,
        np.complex128(1),
        Decimal("1"),
        np.array(1.0),
        _FloatOnly(),
    ],
    ids=[
        "True",
        "False",
        "np.True_",
        "np.False_",
        "1e400",
        "-1e400",
        "str",
        "bytes",
        "None",
        "complex",
        "np.complex128",
        "Decimal",
        "0-d array",
        "float-only object",
    ],
)
def test_equivalent_frequency_rejects_bools_huge_ints_and_non_numbers(argument, bad):
    kwargs = {"f_star": 1.0, "nu_star": 0.115, argument: bad}
    with pytest.raises(ValueError, match=argument):
        fs.equivalent_frequency(**kwargs)


@pytest.mark.parametrize(
    ("f_star", "nu_star"), [(1e308, 0.115), (1.0, 1e-308), (1.0, 5e-324), (5e-324, 1.0)]
)
def test_equivalent_frequency_refuses_a_result_that_is_not_finite_and_positive(
    f_star, nu_star
):
    with pytest.raises(ValueError, match="equivalent frequency"):
        fs.equivalent_frequency(f_star, nu_star)


def test_equivalent_frequency_accepts_ints_and_numpy_scalars():
    ref = fs.equivalent_frequency(1.0, 0.115)
    assert fs.equivalent_frequency(1, 0.115) == ref
    assert fs.equivalent_frequency(np.float64(1.0), np.float32(0.115)) == pytest.approx(
        ref, rel=1e-6
    )


def test_arena_air_viscosity_is_the_ussa_value_at_the_arena_temperature():
    t = fs.SOURCED["arena_temperature"].value
    assert fs.arena_kinematic_viscosity() == fs.air_kinematic_viscosity_ussa1976(t)
    assert fs.arena_kinematic_viscosity() == pytest.approx(1.5842e-5, rel=1e-4)
    reg = dict(fs.SOURCED)
    reg["arena_temperature"] = dataclasses.replace(
        reg["arena_temperature"], value=t + 10
    )
    assert fs.arena_kinematic_viscosity(reg) == fs.air_kinematic_viscosity_ussa1976(
        t + 10
    )


def test_mosquito_re_is_higher_than_every_simulation_value():
    cmp_ = fs.comparison()
    m, cor, val = cmp_["mosquito"], cmp_["corpus"], cmp_["validation"]
    for key in ("re_l", "re_p"):
        assert m[key] > max(cor[key]) and m[key] > val[key]


def test_reversal_facts():
    """Spec "Reversal facts" (the values; the page literal is tested with the blocks)."""
    r = fs.reversal_summary()
    ours, s2 = r["ours"], r["s2"]
    for at in ours["rotation_at_reversals"]:
        assert at == pytest.approx(ours["rotation_midpoint"], abs=1e-12)
    assert ours["deviation_pp"] == 0.0
    assert ours["stroke_pp"] == pytest.approx(2 * c.VALIDATED_PHI_AMP_DEG, rel=1e-9)
    assert ours["rotation_pp"] == pytest.approx(2 * c.VALIDATED_PITCH_AMP_DEG, rel=1e-9)
    lo, hi = (a - s2["rotation_midpoint"] for a in s2["rotation_at_reversals"])
    assert lo * hi < 0
    assert abs(abs(lo) - abs(hi)) > 1.0
    assert s2["deviation_pp"] > 0.0
    assert s2["rotation_midpoint"] == pytest.approx(90.87, abs=0.05)


def test_midstroke_angle_to_stroke_plane():
    """The like-for-like pitch number (#231 review): angle to the stroke plane at mid-stroke.

    Ours: alpha = alpha0 cos(2 pi tau) with phi = phi0 sin(2 pi tau), so at mid-stroke
    (phi = 0) the chord is alpha0 from the stroke plane. The mosquito's value is read off S2
    where the stroke crosses its midpoint, as 90 - |eta - 90| (conditional on eta = 90 deg
    being perpendicular to the stroke plane). Pairs are (downstroke, upstroke).
    """
    r = fs.reversal_summary()
    s2, ours = r["s2"], r["ours"]
    a, b = s2["midstroke_angle_to_plane"]
    assert a == pytest.approx(30.22, abs=0.02)
    assert b == pytest.approx(33.53, abs=0.02)
    eta = s2["rotation_at_midstroke"]
    assert eta[0] == pytest.approx(149.78, abs=0.02)
    assert eta[1] == pytest.approx(33.53, abs=0.02)
    for e, angle in zip(eta, (a, b), strict=True):
        assert angle == pytest.approx(90.0 - abs(e - 90.0), abs=1e-12)
    assert ours["midstroke_angle_to_plane"] == pytest.approx(
        (c.VALIDATED_PITCH_AMP_DEG, c.VALIDATED_PITCH_AMP_DEG), abs=1e-12
    )
    cmp_ = fs.comparison()
    assert cmp_["corpus"]["midstroke_angle"] == tuple(c.PRELIM_GRID_PITCH_AMP_DEG)
    assert cmp_["validation"]["midstroke_angle"] == c.VALIDATED_PITCH_AMP_DEG


def test_midstroke_angle_follows_the_pitch_constant(monkeypatch):
    monkeypatch.setattr(c, "VALIDATED_PITCH_AMP_DEG", 20.0)
    assert fs.reversal_summary()["ours"]["midstroke_angle_to_plane"] == pytest.approx(
        (20.0, 20.0), abs=1e-12
    )


@pytest.mark.parametrize("load", [fs.van_veen_mosquito_wing, fs.mean_wingbeat_s2])
def test_missing_scipy_names_the_viz_group(monkeypatch, load):
    monkeypatch.setitem(sys.modules, "scipy.io", None)
    with pytest.raises(ImportError, match="uv sync --group viz"):
        load()


def test_missing_fixture_says_it_needs_a_source_checkout(tmp_path):
    with pytest.raises(FileNotFoundError, match="source checkout"):
        fs.van_veen_mosquito_wing(tmp_path / "absent.mat")


def test_checked_bytes_returns_the_bytes_it_hashed():
    data = fs._checked_bytes(fs.MUIJRES_S2_PATH, fs.MUIJRES_S2_SHA256)
    assert data == fs.MUIJRES_S2_PATH.read_bytes()


def test_notes_length_ratio_follows_the_unit_field(monkeypatch):
    before = fs.notes()["measured_vs_model_length"]
    e = fs.SOURCED["wing_length_measured"]
    monkeypatch.setitem(
        fs.SOURCED,
        "wing_length_measured",
        dataclasses.replace(e, value=e.value * 1e-3, sd=e.sd * 1e-3, unit="m"),
    )
    assert fs.notes()["measured_vs_model_length"] == pytest.approx(before, rel=1e-12)
    monkeypatch.setitem(
        fs.SOURCED, "wing_length_measured", dataclasses.replace(e, unit="furlong")
    )
    with pytest.raises(ValueError, match="furlong"):
        fs.notes()


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("sd", -1.0),
        ("sd", math.nan),
        ("sd", True),
        ("sd", np.timedelta64(1)),
        ("n", 0),
        ("n", np.timedelta64(5)),
        ("n", 2.5),
        ("n", True),
    ],
)
def test_sourced_value_rejects_bad_sd_and_n(field, bad):
    e = fs.SOURCED["frequency"]
    with pytest.raises(ValueError, match=f"{field} must be"):
        dataclasses.replace(e, **{field: bad})


@pytest.mark.parametrize("n", [0, 3, -5, 2.5])
def test_mean_wingbeat_rejects_too_few_samples(n):
    with pytest.raises(ValueError, match="n must be"):
        fs.mean_wingbeat_s2(n=n)


def test_numpy_integers_are_accepted_as_counts():
    e = dataclasses.replace(fs.SOURCED["frequency"], n=np.int64(29))
    assert e.n == 29
    assert len(fs.mean_wingbeat_s2(n=np.int64(1000))["tau"]) == 1000


def test_midstroke_crossings_are_ordered_downstroke_first():
    """Falling stroke = downstroke, whichever crossing comes first; exact zeros allowed."""
    tau = np.arange(8) / 8.0
    stroke = np.round(
        np.sin(2 * np.pi * tau), 15
    )  # rising through 0 at tau = 0 exactly
    rotation = 10.0 + 100.0 * tau
    down, up = fs._rotation_at_midstroke(tau, stroke, rotation)
    assert down == pytest.approx(60.0, abs=1e-12)  # tau = 0.5, stroke falling
    assert up == pytest.approx(10.0, abs=1e-12)  # tau = 0, stroke rising


@pytest.mark.parametrize("shift", [0, 6000, 10000, 15000])
def test_midstroke_order_does_not_depend_on_where_the_beat_starts(shift):
    wb = fs.mean_wingbeat_s2(n=20_000)
    pair = fs._rotation_at_midstroke(
        wb["tau"], np.roll(wb["stroke"], shift), np.roll(wb["rotation"], shift)
    )
    assert pair == pytest.approx((149.78, 33.53), abs=0.02)


def test_our_midstroke_rotation_uses_the_same_rule():
    """Ours: phi = phi0 sin, so the downstroke (falling) is at tau = 0.5, alpha = -alpha0."""
    ours = fs.reversal_summary()["ours"]
    a = c.VALIDATED_PITCH_AMP_DEG
    assert ours["rotation_at_midstroke"] == pytest.approx((-a, a), abs=1e-12)


def test_unknown_s2_order_is_rejected():
    with pytest.raises(ValueError, match="order must be"):
        fs.mean_wingbeat_s2(order="bogus")


def test_comparison_refuses_an_unknown_registry_value():
    reg = dict(fs.SOURCED)
    reg["frequency"] = dataclasses.replace(
        reg["frequency"], value=None, note="not printed"
    )
    with pytest.raises(ValueError, match="has no value"):
        fs.comparison(reg)


def test_midstroke_needs_exactly_two_crossings():
    tau = np.arange(400) / 400.0
    with pytest.raises(ValueError, match="found 4"):
        fs._rotation_at_midstroke(tau, np.sin(4 * np.pi * tau), np.zeros_like(tau))


def test_time_unit_relation_matches_the_matched_point():
    """A deck's time unit is ``l**2 * nu_star / nu`` (change ``fix-mosquito-anchor-claims``).

    ``l`` is the physical length given to the deck's unit length, ``nu`` the fluid's kinematic
    viscosity and ``nu_star`` the deck's dimensionless viscosity. At the matched point, with
    ``l`` chosen so that the mean chords are equal, the dimensionless frequency converts to
    exactly the mosquito's measured wingbeat frequency. With the mosquito's maximum chord as
    ``l`` it does not, so the choice of length matters.
    """
    mosquito = fs.mosquito_planform()
    nu = fs.air_kinematic_viscosity_ussa1976(fs.SOURCED["arena_temperature"].value)
    nu_star = fs.matched_point()["nu_star"]
    measured = fs.SOURCED["frequency"].value

    def physical_frequency(unit_length: float) -> float:
        return c.VALIDATED_F_STAR * nu / (unit_length**2 * nu_star)

    matched_length = mosquito.mean_chord / fs.sim_planform().mean_chord
    assert physical_frequency(matched_length) == pytest.approx(measured, rel=1e-12)
    assert abs(physical_frequency(mosquito.max_chord) - measured) > 0.1 * measured
    # Known answer for the maximum chord (the change's design.md gives 661, rounded).
    assert physical_frequency(mosquito.max_chord) == pytest.approx(660.67, abs=0.01)
