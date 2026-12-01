"""Tests for mosquito_cfd.flight_scale (add-anopheles-flight-numbers, #217).

Spec: openspec/changes/add-anopheles-flight-numbers/specs/mosquito-flight-scale/spec.md.
Every expected value here was recomputed independently in the proposal reviews; none is
read back from the implementation.
"""

import json
import math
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
        c.AEDES_STROKE_AMP_DEG, c.AEDES_FREQUENCY_FSTAR, c.AEDES_PITCH_AMP_DEG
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
