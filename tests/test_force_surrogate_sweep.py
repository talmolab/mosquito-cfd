"""Tests for force_surrogate.sweep.

Cluster-free (roadmap CC-2): every test runs against the committed sweep base inputs
(``examples/prelim_sweep/base_inputs.3d.validation`` — a decoupled snapshot, NOT the live
``examples/flapping_wing/inputs.3d.validation``; see the ``BASE_INPUTS`` comment below),
``tests/fixtures/micro_sweep.json``, and the committed ``examples/prelim_sweep/`` corpus — no
RunAI, GPU, or plotfiles. The unit tests use the base inputs + micro-sweep fixture; the artifact
tests at the end of this module additionally read the committed ``examples/prelim_sweep/`` sweep
corpus.
"""

import itertools
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from mosquito_cfd.benchmarks.metadata import hash_file
from mosquito_cfd.force_surrogate import (
    build_kinematic_grid,
    compute_reynolds,
    derive_run_duration,
    generate_sweep,
    iso8601_timestamp,
    read_units_sidecar,
    render_inputs,
    select_holdout,
)
from mosquito_cfd.force_surrogate.constants import (
    PRELIM_GRID_FREQUENCY_FSTAR,
    PRELIM_GRID_PITCH_AMP_DEG,
    PRELIM_GRID_STROKE_AMP_DEG,
    VALIDATED_NU_STAR,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
# Track-B templates off a snapshot of the pre-T2a validation deck, NOT the live
# examples/flapping_wing/inputs.3d.validation (which T2a re-oriented to the van Veen convention).
# T2a froze this snapshot decoupled from the live deck specifically to avoid regenerating the
# corpus (CC-V6) -- but froze it WITH a hinge value that was only correct under the pre-refactor
# geometry convention, producing a midspan-pivot defect once wing.vertex moved to the new
# convention. fix-force-surrogate-sweep-hinge corrected the hinge here and regenerated the corpus
# once -- a documented, one-time exception to CC-V6 (see that change's proposal.md), not a
# reversion to "regenerate on every convention change." The snapshot otherwise remains decoupled
# from the live deck's future edits.
BASE_INPUTS = REPO_ROOT / "examples" / "prelim_sweep" / "base_inputs.3d.validation"
MICRO_SWEEP = REPO_ROOT / "tests" / "fixtures" / "micro_sweep.json"
TS = "2020-01-01T00:00:00+00:00"

TARGET_KEYS = {
    "particle_inputs.kinematics_stroke_amp",
    "particle_inputs.kinematics_frequency",
    "particle_inputs.kinematics_pitch_amp",
    "max_step",
    "stop_time",
    "amr.plot_int",
}


def _parse_inputs(text: str) -> dict[str, str]:
    """Parse an IAMReX inputs deck into a key->value map (inline comments stripped)."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.split("#", 1)[0].strip()
        if not stripped or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def _is_corner(config: dict, configs: list[dict]) -> bool:
    """A config is a corner if every parameter is at an extreme level of the grid."""
    for key in ("stroke_amp_deg", "frequency_fstar", "pitch_amp_deg"):
        values = sorted({c[key] for c in configs})
        if config[key] not in {values[0], values[-1]}:
            return False
    return True


def _render_default(base: str, **overrides) -> str:
    """Render with sensible defaults, overriding selected kwargs."""
    kwargs = dict(
        stroke_amp_deg=35.0,
        frequency_fstar=0.85,
        pitch_amp_deg=30.0,
        max_step=4706,
        stop_time=2.3529411764705883,
        plot_int=-1,
    )
    kwargs.update(overrides)
    return render_inputs(base, **kwargs)


# --- 1.1 / 1.1b / 1.2: grid ------------------------------------------------------------


def test_build_kinematic_grid_default():
    """27 configs over the preliminary-grid levels, canonical product order, exact schema keys."""
    grid = build_kinematic_grid()
    assert len(grid) == 27
    assert {c["stroke_amp_deg"] for c in grid} == {35.0, 45.0, 55.0}
    assert {c["frequency_fstar"] for c in grid} == {0.85, 1.0, 1.15}
    assert {c["pitch_amp_deg"] for c in grid} == {30.0, 45.0, 60.0}
    combos = {
        (c["stroke_amp_deg"], c["frequency_fstar"], c["pitch_amp_deg"]) for c in grid
    }
    assert len(combos) == 27
    assert set(grid[0]) == {"stroke_amp_deg", "frequency_fstar", "pitch_amp_deg"}

    expected = list(
        itertools.product(
            PRELIM_GRID_STROKE_AMP_DEG,
            PRELIM_GRID_FREQUENCY_FSTAR,
            PRELIM_GRID_PITCH_AMP_DEG,
        )
    )
    for i in (0, 13, 26):
        assert (
            grid[i]["stroke_amp_deg"],
            grid[i]["frequency_fstar"],
            grid[i]["pitch_amp_deg"],
        ) == expected[i]


def test_preliminary_grid_constants_keep_their_values():
    """The level constants hold the committed corpora's values, pinned as literals."""
    assert PRELIM_GRID_STROKE_AMP_DEG == (35.0, 45.0, 55.0)
    assert PRELIM_GRID_FREQUENCY_FSTAR == (0.85, 1.0, 1.15)
    assert PRELIM_GRID_PITCH_AMP_DEG == (30.0, 45.0, 60.0)


def test_build_kinematic_grid_custom_levels():
    """A pure function of its level inputs: 2x2x2 -> 8 configs, each combination once."""
    grid = build_kinematic_grid([10.0, 20.0], [1.0, 2.0], [5.0, 6.0])
    assert len(grid) == 8
    combos = {
        (c["stroke_amp_deg"], c["frequency_fstar"], c["pitch_amp_deg"]) for c in grid
    }
    assert len(combos) == 8


def test_manifest_config_order_canonical(tmp_path):
    """configs[].index == position; manifest order == grid order == filename sort."""
    manifest = generate_sweep(BASE_INPUTS, tmp_path, timestamp=TS)
    configs = manifest["configs"]
    assert [c["index"] for c in configs] == list(range(27))
    grid = build_kinematic_grid()
    assert [
        (c["stroke_amp_deg"], c["frequency_fstar"], c["pitch_amp_deg"]) for c in configs
    ] == [(g["stroke_amp_deg"], g["frequency_fstar"], g["pitch_amp_deg"]) for g in grid]
    names = [c["name"] for c in configs]
    assert names == sorted(names)


# --- 1.3 / 1.4: caller-supplied configs ------------------------------------------------


def test_generator_consumes_micro_sweep_fixture(tmp_path):
    """The 2-config micro-sweep fixture drives the generator cluster-free (CC-2)."""
    configs = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    manifest = generate_sweep(
        BASE_INPUTS, tmp_path, configs=configs, n_holdout=0, timestamp=TS
    )
    files = sorted((tmp_path / "inputs").glob("inputs.3d.*"))
    assert len(files) == 2
    assert manifest["holdout"]["n_holdout"] == 0
    assert manifest["holdout"]["config_names"] == []
    assert all(c["split"] == "train" for c in manifest["configs"])


def test_generate_sweep_rejects_malformed_config(tmp_path):
    """Empty / missing-key / unknown-key configs raise; nothing is written (atomicity)."""
    with pytest.raises(ValueError):
        generate_sweep(BASE_INPUTS, tmp_path / "empty", configs=[], timestamp=TS)

    with pytest.raises(ValueError) as exc:
        generate_sweep(
            BASE_INPUTS,
            tmp_path / "missing",
            configs=[{"stroke_amp_deg": 35.0, "frequency_fstar": 1.0}],
            timestamp=TS,
        )
    assert "pitch_amp_deg" in str(exc.value)

    with pytest.raises(ValueError):
        generate_sweep(
            BASE_INPUTS,
            tmp_path / "unknown",
            configs=[
                {
                    "stroke_amp_deg": 35.0,
                    "frequency_fstar": 1.0,
                    "pitch_amp_deg": 45.0,
                    "bogus": 1,
                }
            ],
            timestamp=TS,
        )

    with pytest.raises(ValueError):
        generate_sweep(
            BASE_INPUTS, tmp_path / "notdict", configs=["nope"], timestamp=TS
        )

    atomic = tmp_path / "atomic"
    with pytest.raises(ValueError):
        generate_sweep(
            BASE_INPUTS, atomic, configs=[{"stroke_amp_deg": 35.0}], timestamp=TS
        )
    assert not atomic.exists()


# --- 1.5 / 1.6 / 1.7: Reynolds ---------------------------------------------------------


def test_compute_reynolds_validated_point():
    """Re ~ 100 at the validated phi=70, f*=1.0, nu*=0.115 point."""
    assert compute_reynolds(70.0, 1.0, 0.115) == pytest.approx(100.0, rel=1e-2)


def test_compute_reynolds_uses_midspan_arm():
    """r_mid=1.5 (default) vs r_mid=3.0 differ by exactly R_TIP/r_mid = 2."""
    midspan = compute_reynolds(45.0, 1.0, 0.115)
    tip = compute_reynolds(45.0, 1.0, 0.115, r_mid=3.0)
    assert tip == pytest.approx(2.0 * midspan, rel=1e-12)


def test_compute_reynolds_rejects_nonpositive_viscosity():
    """nu_star <= 0 raises (parity with PR1 compute_force_coefficients guard)."""
    with pytest.raises(ValueError):
        compute_reynolds(45.0, 1.0, 0.0)
    with pytest.raises(ValueError):
        compute_reynolds(45.0, 1.0, -0.1)


# --- 1.8: run duration -----------------------------------------------------------------


def test_derive_run_duration():
    """stop_time = n/f*, max_step = round(stop_time/dt)."""
    max_step, stop_time = derive_run_duration(0.85, n_wingbeats=2, dt=5e-4)
    assert stop_time == pytest.approx(2.3529411764705883, rel=1e-6)
    assert max_step == 4706
    max_step1, stop_time1 = derive_run_duration(1.0, n_wingbeats=2, dt=5e-4)
    assert (max_step1, stop_time1) == (4000, 2.0)
    with pytest.raises(ValueError):
        derive_run_duration(0.0)


# --- 1.9 / 1.10: holdout ---------------------------------------------------------------


def test_select_holdout_seeded_noncorner():
    """6 non-corner holdout indices, deterministic; 19 eligible, 8 corners."""
    grid = build_kinematic_grid()
    eligible = sorted(i for i, c in enumerate(grid) if not _is_corner(c, grid))
    assert len(eligible) == 19  # 27 - 8 corners

    holdout = select_holdout(grid)
    assert len(set(holdout)) == 6
    assert set(holdout).issubset(set(eligible))
    assert all(not _is_corner(grid[i], grid) for i in holdout)
    assert select_holdout(grid) == holdout  # deterministic by seed
    # regression lock for HOLDOUT_SEED (run-once-and-lock, layered on the properties above)
    assert sorted(holdout) == [1, 11, 14, 17, 19, 25]


def test_select_holdout_rejects_too_many():
    """n_holdout greater than the eligible set raises (no replacement / no loop)."""
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        select_holdout(micro, n_holdout=6)
    with pytest.raises(ValueError):
        select_holdout(build_kinematic_grid(), n_holdout=20)


def test_select_holdout_empty_configs():
    """Empty configs: n_holdout=0 -> []; n_holdout>0 -> clean ValueError (not a min() error)."""
    assert select_holdout([], n_holdout=0) == []
    with pytest.raises(ValueError):
        select_holdout([], n_holdout=1)


def test_generate_sweep_rejects_name_collision(tmp_path):
    """Distinct configs that round to the same file name raise before any file is written."""
    colliding = [
        {"stroke_amp_deg": 35.2, "frequency_fstar": 1.0, "pitch_amp_deg": 45.0},
        {"stroke_amp_deg": 35.8, "frequency_fstar": 1.0, "pitch_amp_deg": 45.0},
    ]
    out = tmp_path / "collide"
    with pytest.raises(ValueError) as exc:
        generate_sweep(BASE_INPUTS, out, configs=colliding, n_holdout=0, timestamp=TS)
    assert "s35_f100_p45" in str(exc.value)
    assert not out.exists()


def test_generate_sweep_prunes_stale_decks(tmp_path):
    """Regenerating a smaller config set leaves no orphan decks from the larger run."""
    generate_sweep(BASE_INPUTS, tmp_path, timestamp=TS)  # 27 decks
    assert len(list((tmp_path / "inputs").glob("inputs.3d.*"))) == 27
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))  # 2 configs
    generate_sweep(BASE_INPUTS, tmp_path, configs=micro, n_holdout=0, timestamp=TS)
    assert len(list((tmp_path / "inputs").glob("inputs.3d.*"))) == 2


# --- 1.11 / 1.12 / 1.13 / 1.14 / 1.15 / 1.15b: render_inputs ---------------------------


def test_render_inputs_minimal_diff():
    """Only the swept/derived keys change; comments, blanks, and unrelated keys persist."""
    base = BASE_INPUTS.read_text(encoding="utf-8")
    out = _render_default(base)
    base_map, out_map = _parse_inputs(base), _parse_inputs(out)
    differing = {
        k for k in set(base_map) | set(out_map) if base_map.get(k) != out_map.get(k)
    }
    assert differing == TARGET_KEYS
    for key in (
        "particle_inputs.geometry_type",
        "particle_inputs.geometry_file",
        "particle_inputs.hinge_x",
        "ns.vel_visc_coef",
        "nodal_proj.proj_tol",
    ):
        assert base_map[key] == out_map[key]
    assert len(base.splitlines()) == len(out.splitlines())
    assert "# Simulation control" in out


def test_render_inputs_no_prefix_collision():
    """kinematics_deviation_amp (prefix sibling) is byte-unchanged: exact-key match."""
    out = _render_default(BASE_INPUTS.read_text(encoding="utf-8"))
    assert "particle_inputs.kinematics_deviation_amp = 0.0" in out


def test_render_inputs_preserves_inline_comment():
    """A trailing inline comment on a rewritten key keeps its spacing + text (D6)."""
    base = (
        "max_step        = 2000  # the step cap\n"
        "stop_time = 1.0\n"
        "amr.plot_int = 100\n"
        "particle_inputs.kinematics_stroke_amp = 70.0\n"
        "particle_inputs.kinematics_frequency = 1.0\n"
        "particle_inputs.kinematics_pitch_amp = 45.0\n"
    )
    out = _render_default(base)
    assert "max_step        = 4706  # the step cap\n" in out


def test_render_inputs_rejects_duplicate_key():
    """A targeted key appearing twice in the base raises rather than silently rewriting both."""
    base = "max_step = 2000\nstop_time = 1.0\namr.plot_int = 100\nmax_step = 3000\n"
    with pytest.raises(ValueError) as exc:
        render_inputs(
            base,
            stroke_amp_deg=35.0,
            frequency_fstar=0.85,
            pitch_amp_deg=30.0,
            max_step=4706,
            stop_time=2.35,
            plot_int=-1,
        )
    assert "duplicate" in str(exc.value) and "max_step" in str(exc.value)


def test_render_inputs_defaults_to_force_only():
    """With no plot_int/init_iter argument, plot_int defaults to -1 and init_iter is untouched.

    ``plot_int`` is a *default*, not an unconditional *force* -- ``render_inputs`` already
    accepts an explicit override (see ``test_render_inputs_accepts_plot_int_override``); this
    pins today's exact no-override behavior as a regression guard.
    """
    base = BASE_INPUTS.read_text(encoding="utf-8")
    out = _render_default(base)
    assert _parse_inputs(out)["amr.plot_int"] == "-1"
    assert _parse_inputs(out)["ns.init_iter"] == _parse_inputs(base)["ns.init_iter"]


def test_render_inputs_accepts_plot_int_override():
    """plot_int=100 is written verbatim; no other targeted key is affected."""
    base = BASE_INPUTS.read_text(encoding="utf-8")
    out = _render_default(base, plot_int=100)
    out_map = _parse_inputs(out)
    assert out_map["amr.plot_int"] == "100"
    for key in TARGET_KEYS - {"amr.plot_int"}:
        assert out_map[key] == _parse_inputs(_render_default(base))[key]


def test_render_inputs_accepts_init_iter_override():
    """init_iter=2 rewrites ns.init_iter even though the base has 0."""
    base = BASE_INPUTS.read_text(encoding="utf-8")
    assert _parse_inputs(base)["ns.init_iter"] == "0"
    out = _render_default(base, init_iter=2)
    assert _parse_inputs(out)["ns.init_iter"] == "2"


def test_render_inputs_init_iter_none_preserves_base_value():
    """init_iter=None (the default) leaves a non-zero base ns.init_iter untouched."""
    base = (
        "max_step        = 2000\n"
        "stop_time = 1.0\n"
        "amr.plot_int = -1\n"
        "ns.init_iter = 3\n"
        "particle_inputs.kinematics_stroke_amp = 70.0\n"
        "particle_inputs.kinematics_frequency = 1.0\n"
        "particle_inputs.kinematics_pitch_amp = 45.0\n"
    )
    out = _render_default(base, init_iter=None)
    assert _parse_inputs(out)["ns.init_iter"] == "3"


def test_render_inputs_missing_init_iter_key_raises_when_overridden():
    """init_iter is only validated as a required key when an override is actually requested."""
    base = (
        "max_step        = 2000\n"
        "stop_time = 1.0\n"
        "amr.plot_int = -1\n"
        "particle_inputs.kinematics_stroke_amp = 70.0\n"
        "particle_inputs.kinematics_frequency = 1.0\n"
        "particle_inputs.kinematics_pitch_amp = 45.0\n"
    )
    # No init_iter override requested: no ns.init_iter key needed, no error.
    _render_default(base, init_iter=None)
    with pytest.raises(ValueError) as exc:
        _render_default(base, init_iter=2)
    assert "ns.init_iter" in str(exc.value)


# --- ns.cfl: an additional optional targeted key, mirroring init_iter's pass-through --------
#
# NOT added to TARGET_KEYS -- that set is the keys _render_default's no-override call always
# rewrites; ns.cfl (like ns.init_iter) is pass-through by default, so it must never appear in a
# no-override `differing` set (test_render_inputs_minimal_diff asserts `differing == TARGET_KEYS`
# exactly against exactly such a no-override call).


def test_render_inputs_accepts_cfl_override():
    """cfl=0.6 rewrites ns.cfl even though the base has 0.3."""
    base = BASE_INPUTS.read_text(encoding="utf-8")
    assert _parse_inputs(base)["ns.cfl"] == "0.3"
    out = _render_default(base, cfl=0.6)
    assert _parse_inputs(out)["ns.cfl"] == "0.6"


def test_render_inputs_cfl_none_preserves_base_value():
    """cfl=None (the default) leaves the base ns.cfl untouched."""
    base = (
        "max_step        = 2000\n"
        "stop_time = 1.0\n"
        "amr.plot_int = -1\n"
        "ns.cfl = 0.3\n"
        "particle_inputs.kinematics_stroke_amp = 70.0\n"
        "particle_inputs.kinematics_frequency = 1.0\n"
        "particle_inputs.kinematics_pitch_amp = 45.0\n"
    )
    out = _render_default(base, cfl=None)
    assert _parse_inputs(out)["ns.cfl"] == "0.3"


def test_render_inputs_missing_cfl_key_raises_when_overridden():
    """cfl is only validated as a required key when an override is actually requested."""
    base = (
        "max_step        = 2000\n"
        "stop_time = 1.0\n"
        "amr.plot_int = -1\n"
        "particle_inputs.kinematics_stroke_amp = 70.0\n"
        "particle_inputs.kinematics_frequency = 1.0\n"
        "particle_inputs.kinematics_pitch_amp = 45.0\n"
    )
    _render_default(base, cfl=None)  # no override requested: no error
    with pytest.raises(ValueError) as exc:
        _render_default(base, cfl=0.6)
    assert "ns.cfl" in str(exc.value)


def test_render_inputs_cfl_override_independent_of_plot_int_and_init_iter():
    """cfl overridden alone doesn't implicitly touch plot_int or init_iter."""
    base = BASE_INPUTS.read_text(encoding="utf-8")
    base_init_iter = _parse_inputs(base)["ns.init_iter"]
    out = _render_default(base, cfl=0.6)
    out_map = _parse_inputs(out)
    assert out_map["ns.cfl"] == "0.6"
    assert out_map["amr.plot_int"] == "-1"
    assert out_map["ns.init_iter"] == base_init_iter


# --- add-mosquito-reference-point 1.1: nu_star reaches the deck (design D1) -------------
#
# ns.vel_visc_coef is an optional targeted key of render_inputs with ns.cfl's pass-through
# semantics; generate_sweep always supplies it, so the manifest's nu_star is the value the solver
# reads. Like ns.cfl it is NOT in TARGET_KEYS: a no-override render leaves it untouched.

_NU_BASE = (
    "max_step        = 2000\n"
    "stop_time = 1.0\n"
    "amr.plot_int = -1\n"
    "ns.vel_visc_coef    = 0.115   # nu* = V_tip* / Re\n"
    "particle_inputs.kinematics_stroke_amp = 70.0\n"
    "particle_inputs.kinematics_frequency = 1.0\n"
    "particle_inputs.kinematics_pitch_amp = 45.0\n"
)

# The three committed base decks the corpora are rendered from, named rather than globbed: other
# decks under examples/ hold other nu* values (design D1).
_NU_NEUTRAL_BASE_DECKS = (
    "examples/flapping_wing/inputs.3d.validation",
    "examples/prelim_sweep/base_inputs.3d.validation",
    "examples/prelim_sweep_fine_pilot/base_inputs.3d.fine",
)


def test_render_inputs_nu_star_rewrites_only_the_value_token():
    """nu_star rewrites just the token, keeping alignment and the inline comment."""
    plain = _render_default(_NU_BASE)
    out = _render_default(_NU_BASE, nu_star=0.02774)
    assert "ns.vel_visc_coef    = 0.02774   # nu* = V_tip* / Re\n" in out
    changed = [
        (a, b)
        for a, b in zip(plain.splitlines(), out.splitlines(), strict=True)
        if a != b
    ]
    assert changed == [
        (
            "ns.vel_visc_coef    = 0.115   # nu* = V_tip* / Re",
            "ns.vel_visc_coef    = 0.02774   # nu* = V_tip* / Re",
        )
    ]


def test_render_inputs_nu_star_uses_the_deterministic_float_formatter():
    """An int nu_star is written as str(float(...)), like every other float override."""
    out = _render_default(_NU_BASE, nu_star=1)
    assert _parse_inputs(out)["ns.vel_visc_coef"] == "1.0"


def test_render_inputs_nu_star_on_the_real_base_changes_one_line():
    """On the committed sweep base, nu_star changes exactly the ns.vel_visc_coef line."""
    base = BASE_INPUTS.read_text(encoding="utf-8")
    plain = _render_default(base)
    out = _render_default(base, nu_star=0.02774)
    changed = [
        b for a, b in zip(plain.splitlines(), out.splitlines(), strict=True) if a != b
    ]
    assert changed == ["ns.vel_visc_coef    = 0.02774"]


def test_render_inputs_nu_star_none_preserves_the_line():
    """Regression guard (green before the change): no nu_star leaves the line byte-unchanged.

    The base token is not the default, so a mutant that writes VALIDATED_NU_STAR when nu_star is
    None fails here.
    """
    base = _NU_BASE.replace("= 0.115 ", "= 0.0277 ")
    assert "ns.vel_visc_coef    = 0.0277   # nu* = V_tip* / Re\n" in base
    out = _render_default(base)
    assert "ns.vel_visc_coef    = 0.0277   # nu* = V_tip* / Re\n" in out


def test_render_inputs_writes_a_zero_nu_star_verbatim():
    """render_inputs does not bounds-check: nu_star=0.0 is written, not treated as absent."""
    out = _render_default(_NU_BASE, nu_star=0.0)
    assert _parse_inputs(out)["ns.vel_visc_coef"] == "0.0"


def test_render_inputs_minimal_diff_with_default_nu_star_supplied():
    """generate_sweep's path (nu_star always supplied) still changes only the swept keys."""
    base = BASE_INPUTS.read_text(encoding="utf-8")
    out = _render_default(base, nu_star=VALIDATED_NU_STAR)
    base_map, out_map = _parse_inputs(base), _parse_inputs(out)
    differing = {
        k for k in set(base_map) | set(out_map) if base_map.get(k) != out_map.get(k)
    }
    assert differing == TARGET_KEYS


def test_render_inputs_missing_nu_star_key_raises_only_when_supplied():
    """A base without ns.vel_visc_coef raises naming it, but only when nu_star is given."""
    base = "".join(
        line for line in _NU_BASE.splitlines(keepends=True) if "vel_visc" not in line
    )
    _render_default(base)  # no nu_star requested: no error
    with pytest.raises(ValueError, match=r"ns\.vel_visc_coef"):
        _render_default(base, nu_star=0.02774)


@pytest.mark.parametrize("rel_path", _NU_NEUTRAL_BASE_DECKS)
def test_default_nu_star_is_byte_neutral(rel_path):
    """At VALIDATED_NU_STAR, writing nu_star changes no byte of a committed corpus base deck."""
    base = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    assert _render_default(base, nu_star=VALIDATED_NU_STAR) == _render_default(base)


def _micro_configs() -> list[dict]:
    return json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))


def test_generate_sweep_writes_a_non_default_nu_star_into_decks_and_manifest(tmp_path):
    """nu_star=0.05 is in every deck and in the manifest, top level and per config."""
    manifest = generate_sweep(
        BASE_INPUTS,
        tmp_path,
        configs=_micro_configs(),
        n_holdout=0,
        nu_star=0.05,
        timestamp=TS,
    )
    decks = sorted((tmp_path / "inputs").glob("inputs.3d.*"))
    assert len(decks) == 2
    for deck in decks:
        assert (
            _parse_inputs(deck.read_text(encoding="utf-8"))["ns.vel_visc_coef"]
            == "0.05"
        )
    on_disk = json.loads((tmp_path / "sweep_manifest.json").read_text(encoding="utf-8"))
    for record in (manifest, on_disk):
        assert record["nu_star"] == 0.05
        assert len(record["configs"]) == 2
        for config in record["configs"]:
            assert config["nu_star"] == 0.05
            assert config["reynolds"] == compute_reynolds(
                config["stroke_amp_deg"], config["frequency_fstar"], 0.05
            )


def _tree_bytes(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


_BAD_NU_STAR = [0.0, -1.0, float("inf"), float("nan")]
# generate_sweep's own guard, not compute_reynolds' later "must be positive" check: the
# up-front validation must not depend on where compute_reynolds happens to be called.
_BAD_NU_STAR_MESSAGE = "nu_star must be finite and positive"


@pytest.mark.parametrize("bad", _BAD_NU_STAR, ids=["zero", "negative", "inf", "nan"])
def test_generate_sweep_rejects_bad_nu_star_leaving_a_stale_dir_untouched(
    tmp_path, bad
):
    """A bad nu_star raises before the prune: a stale deck and manifest survive byte for byte."""
    generate_sweep(
        BASE_INPUTS, tmp_path, configs=_micro_configs(), n_holdout=0, timestamp=TS
    )
    before = _tree_bytes(tmp_path)
    assert "sweep_manifest.json" in before
    assert sum(k.startswith("inputs/inputs.3d.") for k in before) == 2
    with pytest.raises(ValueError, match=_BAD_NU_STAR_MESSAGE):
        generate_sweep(
            BASE_INPUTS,
            tmp_path,
            configs=_micro_configs(),
            n_holdout=0,
            nu_star=bad,
            timestamp=TS,
        )
    assert _tree_bytes(tmp_path) == before


@pytest.mark.parametrize("bad", _BAD_NU_STAR, ids=["zero", "negative", "inf", "nan"])
def test_generate_sweep_rejects_bad_nu_star_creating_nothing(tmp_path, bad):
    """A bad nu_star raises before mkdir: an absent output directory is not created."""
    out = tmp_path / "absent"
    with pytest.raises(ValueError, match=_BAD_NU_STAR_MESSAGE):
        generate_sweep(
            BASE_INPUTS,
            out,
            configs=_micro_configs(),
            n_holdout=0,
            nu_star=bad,
            timestamp=TS,
        )
    assert not out.exists()


def _seed_stale_corpus(out: Path) -> dict[str, bytes]:
    """Generate the micro corpus into ``out``, add an orphan deck, and return the snapshot.

    The orphan makes the snapshot differ from what a successful regeneration would leave (the
    prune removes it), so a refusal that came after the prune or the writes is detected even
    when the rewritten files would be byte-identical.
    """
    generate_sweep(
        BASE_INPUTS, out, configs=_micro_configs(), n_holdout=0, timestamp=TS
    )
    (out / "inputs" / "inputs.3d.orphan").write_bytes(b"orphan deck\n")
    before = _tree_bytes(out)
    assert sum(k.startswith("inputs/inputs.3d.") for k in before) == 3
    return before


def _write_base(tmp_path: Path, text: str) -> Path:
    base = tmp_path / "base.3d"
    base.write_bytes(text.encode("utf-8"))
    return base


_KEYLESS_BASE = "".join(
    line for line in _NU_BASE.splitlines(keepends=True) if "vel_visc" not in line
)


@pytest.mark.parametrize("stale", [True, False], ids=["stale_dir", "absent_dir"])
def test_generate_sweep_requires_nu_star_key_before_touching_disk(tmp_path, stale):
    """A base without ns.vel_visc_coef is refused before the prune and before mkdir."""
    out = tmp_path / "out"
    before = _seed_stale_corpus(out) if stale else None
    base = _write_base(tmp_path, _KEYLESS_BASE)
    with pytest.raises(ValueError, match=r"ns\.vel_visc_coef"):
        generate_sweep(base, out, configs=_micro_configs(), n_holdout=0, timestamp=TS)
    if stale:
        assert _tree_bytes(out) == before
    else:
        assert not out.exists()


@pytest.mark.parametrize("stale", [True, False], ids=["stale_dir", "absent_dir"])
def test_generate_sweep_deck_safety_failure_touches_nothing(tmp_path, stale):
    """Every deck is rendered and linted before the prune, so a landmine deletes nothing."""
    out = tmp_path / "out"
    before = _seed_stale_corpus(out) if stale else None
    base = _write_base(tmp_path, _NU_BASE + "ns.prescribed_vel = 1\n")
    with pytest.raises(ValueError, match=r"ns\.prescribed_vel"):
        generate_sweep(base, out, configs=_micro_configs(), n_holdout=0, timestamp=TS)
    if stale:
        assert _tree_bytes(out) == before
    else:
        assert not out.exists()


# Arguments json cannot serialise. Before, _write_json emptied the manifest (or provenance) and
# failed mid-stream after the decks were rewritten; both are now serialised before the prune.
_UNSERIALISABLE = {
    "cfl_float32": {"cfl": np.float32(0.6)},
    "plot_int_int64": {"plot_int": np.int64(100)},
    "timestamp_object": {"timestamp": object()},
    # Only in the manifest (cfl and plot_int are also in the provenance, which would fail first).
    "seed_int64": {"seed": np.int64(7)},
}

# Text json.dumps accepts (ensure_ascii=False keeps the lone surrogate) but UTF-8 cannot encode.
_UNENCODABLE = {
    "timestamp_lone_surrogate": {"timestamp": "2026-01-01\ud800"},
}


@pytest.mark.parametrize("kwargs", _UNENCODABLE.values(), ids=_UNENCODABLE)
@pytest.mark.parametrize("stale", [True, False], ids=["stale_dir", "absent_dir"])
def test_generate_sweep_unencodable_sidecar_touches_nothing(tmp_path, kwargs, stale):
    """Text UTF-8 cannot encode raises before mkdir and the prune, not as an empty file."""
    out = tmp_path / "out"
    before = _seed_stale_corpus(out) if stale else None
    with pytest.raises(UnicodeEncodeError):
        generate_sweep(
            BASE_INPUTS, out, configs=_micro_configs(), n_holdout=0, **kwargs
        )
    if stale:
        assert _tree_bytes(out) == before
    else:
        assert not out.exists()


@pytest.mark.parametrize("kwargs", _UNSERIALISABLE.values(), ids=_UNSERIALISABLE)
@pytest.mark.parametrize("stale", [True, False], ids=["stale_dir", "absent_dir"])
def test_generate_sweep_unserialisable_sidecar_touches_nothing(tmp_path, kwargs, stale):
    """A manifest or provenance value json cannot write raises before mkdir and the prune."""
    out = tmp_path / "out"
    before = _seed_stale_corpus(out) if stale else None
    call = {"timestamp": TS, **kwargs}
    with pytest.raises(TypeError, match="not JSON serializable"):
        generate_sweep(BASE_INPUTS, out, configs=_micro_configs(), n_holdout=0, **call)
    if stale:
        assert _tree_bytes(out) == before
    else:
        assert not out.exists()


@pytest.mark.parametrize("sign", [1, -1], ids=["positive", "negative"])
@pytest.mark.parametrize("stale", [True, False], ids=["stale_dir", "absent_dir"])
def test_generate_sweep_rejects_an_int_nu_star_too_large_for_float(
    tmp_path, sign, stale
):
    """A huge int overflows float(): a ValueError naming nu_star and its sign, touching nothing."""
    out = tmp_path / "out"
    before = _seed_stale_corpus(out) if stale else None
    with pytest.raises(ValueError, match=_BAD_NU_STAR_MESSAGE) as exc:
        generate_sweep(
            BASE_INPUTS,
            out,
            configs=_micro_configs(),
            n_holdout=0,
            nu_star=sign * 10**400,
            timestamp=TS,
        )
    assert ("got -" in str(exc.value)) == (sign < 0)
    assert "got inf" not in str(exc.value)
    if stale:
        assert _tree_bytes(out) == before
    else:
        assert not out.exists()


def test_non_finite_reynolds_message_names_r_mid(tmp_path):
    """The non-finite Reynolds refusal names both inputs it depends on."""
    with pytest.raises(ValueError, match=r"nu_star=0\.115, r_mid=inf"):
        generate_sweep(
            BASE_INPUTS,
            tmp_path / "out",
            configs=_micro_configs(),
            n_holdout=0,
            r_mid=float("inf"),
            timestamp=TS,
        )


_BAD_NU_STAR_TYPES = [True, "0.05", Decimal("0.05"), None]


@pytest.mark.parametrize(
    "bad", _BAD_NU_STAR_TYPES, ids=["bool", "str", "decimal", "none"]
)
@pytest.mark.parametrize("stale", [True, False], ids=["stale_dir", "absent_dir"])
def test_generate_sweep_rejects_non_real_nu_star_before_touching_disk(
    tmp_path, bad, stale
):
    """bool and non-numbers.Real values raise TypeError naming nu_star, touching nothing."""
    out = tmp_path / "out"
    before = _seed_stale_corpus(out) if stale else None
    with pytest.raises(TypeError, match="nu_star"):
        generate_sweep(
            BASE_INPUTS,
            out,
            configs=_micro_configs(),
            n_holdout=0,
            nu_star=bad,
            timestamp=TS,
        )
    if stale:
        assert _tree_bytes(out) == before
    else:
        assert not out.exists()


@pytest.mark.parametrize(
    "value",
    [1, np.float32(0.02774), np.float64(0.02774), Fraction(1, 20)],
    ids=["int", "float32", "float64", "fraction"],
)
def test_generate_sweep_records_the_deck_value_as_a_float(tmp_path, value):
    """Any real nu_star is coerced once: manifest text and type equal the deck token."""
    manifest = generate_sweep(
        BASE_INPUTS,
        tmp_path,
        configs=_micro_configs(),
        n_holdout=0,
        nu_star=value,
        timestamp=TS,
    )
    expected = float(value)
    on_disk = json.loads((tmp_path / "sweep_manifest.json").read_text(encoding="utf-8"))
    for deck in sorted((tmp_path / "inputs").glob("inputs.3d.*")):
        token = _parse_inputs(deck.read_text(encoding="utf-8"))["ns.vel_visc_coef"]
        assert token == repr(expected)
    for record in (manifest, on_disk):
        for nu in [record["nu_star"], *(c["nu_star"] for c in record["configs"])]:
            assert type(nu) is float
            assert repr(nu) == repr(expected)


@pytest.mark.parametrize("stale", [True, False], ids=["stale_dir", "absent_dir"])
def test_generate_sweep_rejects_a_nu_star_that_makes_reynolds_infinite(tmp_path, stale):
    """A subnormal nu_star is finite and positive but overflows Re: refused before the prune."""
    out = tmp_path / "out"
    before = _seed_stale_corpus(out) if stale else None
    with pytest.raises(ValueError, match="reynolds"):
        generate_sweep(
            BASE_INPUTS,
            out,
            configs=_micro_configs(),
            n_holdout=0,
            nu_star=5e-324,
            timestamp=TS,
        )
    if stale:
        assert _tree_bytes(out) == before
    else:
        assert not out.exists()


@pytest.mark.parametrize("key", sorted(TARGET_KEYS))
def test_render_inputs_missing_key_raises(key):
    """A targeted key absent from the base raises ValueError naming it."""
    base = BASE_INPUTS.read_text(encoding="utf-8")
    kept = [
        line
        for line in base.splitlines()
        if line.split("#", 1)[0].split("=", 1)[0].strip() != key
    ]
    with pytest.raises(ValueError) as exc:
        _render_default("\n".join(kept) + "\n")
    assert key in str(exc.value)


def test_render_inputs_formatting():
    """Deterministic float formatting (shortest repr) for the rewritten values."""
    out = _render_default(BASE_INPUTS.read_text(encoding="utf-8"))
    out_map = _parse_inputs(out)
    assert out_map["particle_inputs.kinematics_frequency"] == "0.85"
    assert out_map["particle_inputs.kinematics_stroke_amp"] == "35.0"
    assert out_map["stop_time"] == "2.3529411764705883"
    assert out_map["max_step"] == "4706"


def test_generated_files_are_lf_on_disk(tmp_path):
    """The WRITE step (newline="") yields LF on disk regardless of platform."""
    generate_sweep(BASE_INPUTS, tmp_path, timestamp=TS)
    a_file = sorted((tmp_path / "inputs").glob("inputs.3d.*"))[0]
    assert b"\r" not in a_file.read_bytes()
    for sidecar in (
        "sweep_manifest.json",
        "sweep_manifest.units.json",
        "sweep_provenance.json",
    ):
        assert b"\r" not in (tmp_path / sidecar).read_bytes(), sidecar


# --- 1.16 / 1.17 / 1.18: generate_sweep manifest --------------------------------------


def test_generate_sweep_all_configs_and_split(tmp_path):
    """27 files; 6 holdout / 21 train; holdout block consistent with per-config split."""
    manifest = generate_sweep(BASE_INPUTS, tmp_path, timestamp=TS)
    files = sorted((tmp_path / "inputs").glob("inputs.3d.*"))
    assert len(files) == 27
    holdout = [c for c in manifest["configs"] if c["split"] == "holdout"]
    train = [c for c in manifest["configs"] if c["split"] == "train"]
    assert len(holdout) == 6
    assert len(train) == 21
    assert set(manifest["holdout"]["config_names"]) == {c["name"] for c in holdout}


def test_generate_sweep_nu_fixed_and_reynolds_recorded(tmp_path):
    """nu* held at 0.115 in every file; per-config Re recorded with canonical format."""
    manifest = generate_sweep(BASE_INPUTS, tmp_path, timestamp=TS)
    for f in (tmp_path / "inputs").glob("inputs.3d.*"):
        assert (
            _parse_inputs(f.read_text(encoding="utf-8"))["ns.vel_visc_coef"] == "0.115"
        )
    assert manifest["reynolds_policy"] == "nu_star_fixed"
    assert manifest["nu_star"] == 0.115
    for c in manifest["configs"]:
        assert c["reynolds"] == compute_reynolds(
            c["stroke_amp_deg"], c["frequency_fstar"], 0.115
        )
    text = (tmp_path / "sweep_manifest.json").read_text(encoding="utf-8")
    assert '"reynolds": 42.5537291206389' in text  # s35_f085 config
    assert '"reynolds": 90.47137367665243' in text  # s55_f115 config (distinct value)
    assert '"nu_star": 0.115' in text


def test_generate_sweep_duration_per_config(tmp_path):
    """Every config covers >= n_wingbeats whole beats; dt unchanged from the base."""
    manifest = generate_sweep(BASE_INPUTS, tmp_path, timestamp=TS)
    for c in manifest["configs"]:
        assert c["stop_time"] * c["frequency_fstar"] >= 2 - 1e-9
        assert (c["max_step"], c["stop_time"]) == derive_run_duration(
            c["frequency_fstar"]
        )
    for f in (tmp_path / "inputs").glob("inputs.3d.*"):
        assert _parse_inputs(f.read_text(encoding="utf-8"))["ns.fixed_dt"] == "0.0005"


# --- 1.19 / 1.20: provenance + units ---------------------------------------------------


def test_provenance_sidecar_no_digest(tmp_path):
    """Provenance records git + base hash + caller timestamp; no digest; not in manifest."""
    generate_sweep(BASE_INPUTS, tmp_path, timestamp=TS)
    prov_text = (tmp_path / "sweep_provenance.json").read_text(encoding="utf-8")
    prov = json.loads(prov_text)
    assert (
        "git_commit" in prov
    )  # may be a SHA, None, or {"error": ...} on odd checkouts
    assert prov["base_inputs"]["sha256"] == hash_file(BASE_INPUTS)
    assert prov["generated_at"] == TS
    assert "sha256:" not in prov_text  # no content-addressable image digest
    assert "docker_image" not in prov_text
    manifest = (tmp_path / "sweep_manifest.json").read_text(encoding="utf-8")
    assert "git_commit" not in manifest  # kept out so the manifest is byte-reproducible


def test_units_sidecar_roundtrips_via_pr1_helper(tmp_path):
    """The emitted units sidecar parses via the PR1 helper and maps the right units."""
    generate_sweep(BASE_INPUTS, tmp_path, timestamp=TS)
    units = read_units_sidecar(tmp_path / "sweep_manifest.units.json")
    assert units["stroke_amp_deg"] == "deg"
    assert units["pitch_amp_deg"] == "deg"
    assert units["frequency_fstar"] == "dimensionless (f*)"
    for key in ("nu_star", "reynolds", "stop_time"):
        assert units[key] == "dimensionless"


# --- 1.21: byte-identical regeneration -------------------------------------------------


def test_regeneration_byte_identical(tmp_path):
    """Same seed + timestamp -> byte-identical inputs and manifest + units sidecar."""
    run_a, run_b = tmp_path / "a", tmp_path / "b"
    generate_sweep(BASE_INPUTS, run_a, timestamp=TS)
    generate_sweep(BASE_INPUTS, run_b, timestamp=TS)
    for fa in sorted((run_a / "inputs").glob("inputs.3d.*")):
        assert fa.read_bytes() == (run_b / "inputs" / fa.name).read_bytes()
    for name in ("sweep_manifest.json", "sweep_manifest.units.json"):
        assert (run_a / name).read_bytes() == (run_b / name).read_bytes()


# --- 1.22-1.25: generate_sweep() field-capture parameter threading --------------------


def test_generate_sweep_defaults_are_byte_identical_to_before(tmp_path):
    """No plot_int/init_iter argument -> byte-identical to the committed coarse corpus.

    Mirrors test_committed_sweep_matches_regeneration's byte-identity pattern (not a per-key
    spot-check) -- the load-bearing regression pin proving this change is purely additive for
    every caller (the coarse corpus especially) that doesn't opt in.
    """
    manifest = json.loads(
        (PRELIM_SWEEP / "sweep_manifest.json").read_text(encoding="utf-8")
    )
    provenance = json.loads(
        (PRELIM_SWEEP / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    generate_sweep(
        BASE_INPUTS,
        tmp_path,
        seed=manifest["holdout"]["seed"],
        n_holdout=manifest["holdout"]["n_holdout"],
        timestamp=provenance["generated_at"],
    )
    committed = sorted((PRELIM_SWEEP / "inputs").glob("inputs.3d.*"))
    for deck in committed:
        assert deck.read_bytes() == (tmp_path / "inputs" / deck.name).read_bytes()
    for name in ("sweep_manifest.json", "sweep_manifest.units.json"):
        assert (PRELIM_SWEEP / name).read_bytes() == (tmp_path / name).read_bytes()


def test_generate_sweep_threads_plot_int_and_init_iter_to_every_config(tmp_path):
    """Both overrides land in every deck AND every manifest record (both hardcode sites)."""
    manifest = generate_sweep(
        BASE_INPUTS,
        tmp_path,
        configs=json.loads(MICRO_SWEEP.read_text(encoding="utf-8")),
        n_holdout=0,
        plot_int=100,
        init_iter=2,
        timestamp=TS,
    )
    for f in (tmp_path / "inputs").glob("inputs.3d.*"):
        out_map = _parse_inputs(f.read_text(encoding="utf-8"))
        assert out_map["amr.plot_int"] == "100"
        assert out_map["ns.init_iter"] == "2"
    for record in manifest["configs"]:
        assert record["plot_int"] == 100
        assert record["init_iter"] == 2


def test_generate_sweep_plot_int_override_alone_leaves_init_iter_at_default(tmp_path):
    """plot_int alone doesn't implicitly thread init_iter (independence at generate_sweep level)."""
    manifest = generate_sweep(
        BASE_INPUTS,
        tmp_path,
        configs=json.loads(MICRO_SWEEP.read_text(encoding="utf-8")),
        n_holdout=0,
        plot_int=100,
        timestamp=TS,
    )
    base_init_iter = _parse_inputs(BASE_INPUTS.read_text(encoding="utf-8"))[
        "ns.init_iter"
    ]
    for f in (tmp_path / "inputs").glob("inputs.3d.*"):
        out_map = _parse_inputs(f.read_text(encoding="utf-8"))
        assert out_map["amr.plot_int"] == "100"
        assert out_map["ns.init_iter"] == base_init_iter
    for record in manifest["configs"]:
        assert record["plot_int"] == 100
        assert "init_iter" not in record


def test_generate_sweep_init_iter_override_alone_leaves_plot_int_at_default(tmp_path):
    """init_iter alone doesn't implicitly thread plot_int (independence at generate_sweep level)."""
    manifest = generate_sweep(
        BASE_INPUTS,
        tmp_path,
        configs=json.loads(MICRO_SWEEP.read_text(encoding="utf-8")),
        n_holdout=0,
        init_iter=2,
        timestamp=TS,
    )
    for f in (tmp_path / "inputs").glob("inputs.3d.*"):
        out_map = _parse_inputs(f.read_text(encoding="utf-8"))
        assert out_map["ns.init_iter"] == "2"
        assert out_map["amr.plot_int"] == "-1"
    for record in manifest["configs"]:
        assert record["init_iter"] == 2
        assert record["plot_int"] == -1


def test_generate_sweep_explicit_init_iter_zero_is_recorded_as_requested(tmp_path):
    """init_iter=0 (falsy but not None) is still treated as an explicit override, not "omit".

    Distinguishes "explicitly requested 0" from "not requested" (None) -- the exact seam an
    `is not None` check protects against a future truthiness-check regression.
    """
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    manifest = generate_sweep(
        BASE_INPUTS,
        tmp_path,
        configs=micro,
        n_holdout=0,
        init_iter=0,
        timestamp=TS,
    )
    for record in manifest["configs"]:
        assert record["init_iter"] == 0
    provenance = json.loads(
        (tmp_path / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    assert provenance["field_capture"]["init_iter"] == 0


def test_generate_sweep_plot_int_zero_and_explicit_default_are_both_accepted(tmp_path):
    """plot_int=0 (unvalidated but accepted) and plot_int=-1 passed explicitly (still "no
    override", matching the omitted-default case) both behave as documented, not by accident.
    """
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    manifest_zero = generate_sweep(
        BASE_INPUTS,
        tmp_path / "zero",
        configs=micro,
        n_holdout=0,
        plot_int=0,
        timestamp=TS,
    )
    for record in manifest_zero["configs"]:
        assert record["plot_int"] == 0
    provenance_zero = json.loads(
        (tmp_path / "zero" / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    assert provenance_zero["field_capture"]["plot_int"] == 0
    # amr.plot_int's real enabling gate (AMReX's own writePlotNow()) is `plot_int > 0`, not
    # `plot_int != -1` -- 0 is neither the force-only default nor a real periodic-write interval,
    # so the rationale must not claim output is enabled for it.
    assert "enabled" not in provenance_zero["field_capture"]["rationale"].lower()

    manifest_explicit_default = generate_sweep(
        BASE_INPUTS,
        tmp_path / "explicit_default",
        configs=micro,
        n_holdout=0,
        plot_int=-1,
        timestamp=TS,
    )
    for record in manifest_explicit_default["configs"]:
        assert record["plot_int"] == -1
    provenance_explicit_default = json.loads(
        (tmp_path / "explicit_default" / "sweep_provenance.json").read_text(
            encoding="utf-8"
        )
    )
    assert "field_capture" not in provenance_explicit_default


# --- ns.cfl override at the generate_sweep level (#92) ---------------------------------


def test_generate_sweep_cfl_override_threaded_to_every_deck_and_manifest(tmp_path):
    """cfl lands in every deck AND every manifest record, mirroring init_iter/plot_int."""
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    manifest = generate_sweep(
        BASE_INPUTS, tmp_path, configs=micro, n_holdout=0, cfl=0.6, timestamp=TS
    )
    for f in (tmp_path / "inputs").glob("inputs.3d.*"):
        out_map = _parse_inputs(f.read_text(encoding="utf-8"))
        assert out_map["ns.cfl"] == "0.6"
    for record in manifest["configs"]:
        assert record["cfl"] == 0.6


def test_generate_sweep_cfl_override_independent_of_plot_int_and_init_iter(tmp_path):
    """cfl alone doesn't implicitly thread plot_int/init_iter (independence at this level too)."""
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    manifest = generate_sweep(
        BASE_INPUTS, tmp_path, configs=micro, n_holdout=0, cfl=0.6, timestamp=TS
    )
    for f in (tmp_path / "inputs").glob("inputs.3d.*"):
        out_map = _parse_inputs(f.read_text(encoding="utf-8"))
        assert out_map["amr.plot_int"] == "-1"
    for record in manifest["configs"]:
        assert "init_iter" not in record
        assert "plot_int" in record and record["plot_int"] == -1


def test_generate_sweep_omitting_cfl_is_byte_identical_to_before(tmp_path):
    """Absent cfl override reproduces the previous arithmetic byte-for-byte -- the hard
    constraint: this MUST NOT regenerate the coarse corpus's committed decks."""
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    with_cfl_none = generate_sweep(
        BASE_INPUTS, tmp_path / "a", configs=micro, n_holdout=0, timestamp=TS
    )
    without_cfl_kwarg = generate_sweep(
        BASE_INPUTS, tmp_path / "b", configs=micro, n_holdout=0, cfl=None, timestamp=TS
    )
    assert with_cfl_none == without_cfl_kwarg
    for record in with_cfl_none["configs"]:
        assert "cfl" not in record
    a_decks = sorted((tmp_path / "a" / "inputs").glob("inputs.3d.*"))
    b_decks = sorted((tmp_path / "b" / "inputs").glob("inputs.3d.*"))
    for a, b in zip(a_decks, b_decks, strict=True):
        assert a.read_bytes() == b.read_bytes()


def test_manifest_records_cfl_per_config_and_omits_when_absent(tmp_path):
    """cfl present when overridden; absent entirely (not null) when left at default."""
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    with_override = generate_sweep(
        BASE_INPUTS,
        tmp_path / "with",
        configs=micro,
        n_holdout=0,
        cfl=0.6,
        timestamp=TS,
    )
    for record in with_override["configs"]:
        assert record["cfl"] == 0.6

    without_override = generate_sweep(
        BASE_INPUTS, tmp_path / "without", configs=micro, n_holdout=0, timestamp=TS
    )
    for record in without_override["configs"]:
        assert "cfl" not in record
    assert "cfl" not in json.dumps(without_override)  # not even as a null anywhere


def test_generate_sweep_cfl_override_recorded_in_provenance_timestep_policy(tmp_path):
    """A cfl override adds a timestep_policy provenance block; its absence omits the block."""
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    with_cfl = generate_sweep(
        BASE_INPUTS,
        tmp_path / "with",
        configs=micro,
        n_holdout=0,
        cfl=0.6,
        timestamp=TS,
    )
    provenance_with = json.loads(
        (tmp_path / "with" / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    assert provenance_with["timestep_policy"]["cfl"] == 0.6
    assert provenance_with["timestep_policy"]["fixed_dt"] == with_cfl["dt"]
    assert provenance_with["timestep_policy"]["rationale"]

    generate_sweep(
        BASE_INPUTS, tmp_path / "without", configs=micro, n_holdout=0, timestamp=TS
    )
    provenance_without = json.loads(
        (tmp_path / "without" / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    assert "timestep_policy" not in provenance_without


def test_regenerating_from_manifest_recorded_cfl_reproduces_decks_byte_identically(
    tmp_path,
):
    """The replay path test_committed_fine_corpus_matches_regeneration depends on: a manifest's
    recorded cfl must be sufficient, on its own, to regenerate byte-identical decks."""
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    first = generate_sweep(
        BASE_INPUTS,
        tmp_path / "first",
        configs=micro,
        n_holdout=0,
        cfl=0.6,
        timestamp=TS,
    )
    recorded_cfl = first["configs"][0]["cfl"]
    generate_sweep(
        BASE_INPUTS,
        tmp_path / "second",
        configs=micro,
        n_holdout=0,
        cfl=recorded_cfl,
        timestamp=TS,
    )
    first_decks = sorted((tmp_path / "first" / "inputs").glob("inputs.3d.*"))
    second_decks = sorted((tmp_path / "second" / "inputs").glob("inputs.3d.*"))
    for a, b in zip(first_decks, second_decks, strict=True):
        assert a.read_bytes() == b.read_bytes()


# --- 1.26-1.27: manifest/provenance field-capture schema -------------------------------


def test_manifest_records_init_iter_per_config(tmp_path):
    """init_iter present when overridden; absent entirely (not null) when left at default."""
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    with_override = generate_sweep(
        BASE_INPUTS,
        tmp_path / "with",
        configs=micro,
        n_holdout=0,
        init_iter=2,
        timestamp=TS,
    )
    for record in with_override["configs"]:
        assert record["init_iter"] == 2

    without_override = generate_sweep(
        BASE_INPUTS, tmp_path / "without", configs=micro, n_holdout=0, timestamp=TS
    )
    for record in without_override["configs"]:
        assert "init_iter" not in record


def test_provenance_records_field_capture_block(tmp_path):
    """field_capture block present + populated only when an override was actually requested.

    The block's `init_iter` key follows the same omit-not-null convention as the manifest's
    own per-config `init_iter` field (rather than encoding "not requested" two different ways
    across the two sidecars) -- checked explicitly via the plot_int-only case below.
    """
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    generate_sweep(
        BASE_INPUTS,
        tmp_path / "with",
        configs=micro,
        n_holdout=0,
        plot_int=100,
        init_iter=2,
        timestamp=TS,
    )
    provenance = json.loads(
        (tmp_path / "with" / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    assert provenance["field_capture"]["plot_int"] == 100
    assert provenance["field_capture"]["init_iter"] == 2
    assert "CC-F1" in provenance["field_capture"]["rationale"]

    generate_sweep(
        BASE_INPUTS,
        tmp_path / "plot_int_only",
        configs=micro,
        n_holdout=0,
        plot_int=100,
        timestamp=TS,
    )
    provenance_plot_int_only = json.loads(
        (tmp_path / "plot_int_only" / "sweep_provenance.json").read_text(
            encoding="utf-8"
        )
    )
    assert provenance_plot_int_only["field_capture"]["plot_int"] == 100
    assert "init_iter" not in provenance_plot_int_only["field_capture"]

    generate_sweep(
        BASE_INPUTS, tmp_path / "without", configs=micro, n_holdout=0, timestamp=TS
    )
    provenance_default = json.loads(
        (tmp_path / "without" / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    assert "field_capture" not in provenance_default


def test_field_capture_rationale_does_not_overclaim_when_init_iter_alone_is_set(
    tmp_path,
):
    """The rationale text must not say "output enabled" when plot_int is still -1.

    init_iter alone (plot_int left at its force-only default) is a real, spec'd, independent
    override -- but it produces no plotfile at all (amr.plot_int=-1 means no field output),
    so a rationale that unconditionally claims "field-capture output enabled" would mislead a
    reader of the provenance record into thinking a plotfile was actually written.
    """
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    generate_sweep(
        BASE_INPUTS,
        tmp_path,
        configs=micro,
        n_holdout=0,
        init_iter=2,
        timestamp=TS,
    )
    provenance = json.loads(
        (tmp_path / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    rationale = provenance["field_capture"]["rationale"]
    assert "enabled" not in rationale.lower()


# --- 4. Artifact tests (depend on the committed examples/prelim_sweep/ corpus) ---------

PRELIM_SWEEP = REPO_ROOT / "examples" / "prelim_sweep"


def test_committed_sweep_matches_regeneration(tmp_path):
    """The committed corpus is byte-identical to a fresh regen with its recorded seed/ts."""
    manifest = json.loads(
        (PRELIM_SWEEP / "sweep_manifest.json").read_text(encoding="utf-8")
    )
    provenance = json.loads(
        (PRELIM_SWEEP / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    generate_sweep(
        BASE_INPUTS,
        tmp_path,
        seed=manifest["holdout"]["seed"],
        n_holdout=manifest["holdout"]["n_holdout"],
        timestamp=provenance["generated_at"],
    )
    committed = sorted((PRELIM_SWEEP / "inputs").glob("inputs.3d.*"))
    assert len(committed) == 27
    for deck in committed:
        assert deck.read_bytes() == (tmp_path / "inputs" / deck.name).read_bytes()
    for name in ("sweep_manifest.json", "sweep_manifest.units.json"):
        assert (PRELIM_SWEEP / name).read_bytes() == (tmp_path / name).read_bytes()


def test_coarse_corpus_provenance_flags_downstream_regeneration_source():
    """The committed sweep_provenance.json records the change that actually produced the
    committed dataset.parquet/surrogate/*/figures/* -- a completed-state record, not a "still
    pending" flag (a reader trusting a "pending" flag against already-regenerated artifacts
    would wrongly distrust good data).

    The dataset was last re-extracted by fix-wing-force-sign-convention (#109), which negated
    the coefficients, and the same change retrained the surrogate and regenerated the figures.
    #108's re-extraction (PR2, #118) and retrain (PR3, #126) are kept, in that order, in
    ``history``, as the fine corpus keeps a supersession_history. None of these re-ran the CFD. The record keeps the
    CFD run's own provenance (the corrected-hinge-geometry #71 cluster workflows and their image
    digest) under a key that says so, and states that neither the re-extraction nor the retrain
    ran on the cluster, so the old workflow IDs cannot be read as having produced them.
    ``pull_request`` names the PR of each stage (PR2b #146, PR3 #147).
    """
    provenance = json.loads(
        (PRELIM_SWEEP / "sweep_provenance.json").read_text(encoding="utf-8")
    )
    assert "downstream_artifacts_pending_regeneration" not in provenance, (
        "stale 'pending' flag left in place after downstream artifacts were regenerated"
    )
    record = provenance.get("downstream_artifacts_regenerated_from")
    assert record, (
        "sweep_provenance.json is missing 'downstream_artifacts_regenerated_from'"
    )
    assert "fix-moment-reference-hinge" in record["reason"]
    assert "#108" in record["reason"]
    assert "fix-wing-force-sign-convention" in record["reason"]
    assert "#109" in record["reason"]
    assert "cluster_workflows" not in record, (
        "ambiguous: say whether the workflows produced the CFD or the derived artifacts"
    )
    assert record["cfd_cluster_workflows"], (
        "must name the CFD run's cluster workflow(s)"
    )
    assert record["docker_image_digest"].startswith("sha256:")  # the CFD run's image

    stages = {
        "re_extraction": ["dataset.parquet"],
        "retrain": ["surrogate/", "figures/"],
    }
    changes = {
        "re_extraction": "fix-wing-force-sign-convention",  # #109 PR2b
        "retrain": "fix-wing-force-sign-convention",  # #109 PR3
    }
    prs = {"re_extraction": 146, "retrain": 147}
    for stage, expected in stages.items():
        step = record[stage]
        assert step["change"] == changes[stage], stage
        assert step["pull_request"] == prs[stage], stage
        assert step["cluster_workflows"] == [], (
            f"{stage} ran locally, not on the cluster"
        )
        for prefix in expected:
            assert any(a.startswith(prefix) for a in step["affected"]), (stage, prefix)

    assert "surrogate/seed_variation.json" in record["retrain"]["affected"]

    # #108's stages are kept, not overwritten: a list, so later stages accumulate.
    history = record["history"]
    assert isinstance(history, list)
    assert history == [
        {
            "stage": "re_extraction",
            "change": "fix-moment-reference-hinge",
            "pull_request": 118,
            "cluster_workflows": [],
            "affected": ["dataset.parquet", "run_metadata.json"],
        },
        {
            "stage": "retrain",
            "change": "fix-moment-reference-hinge",
            "pull_request": 126,
            "cluster_workflows": [],
            "affected": [
                "surrogate/holdout_predictions.parquet",
                "surrogate/metrics.json",
                "surrogate/surrogate.pt",
                "surrogate/run_metadata.json",
                "figures/evidence_figure.png",
                "figures/evidence_figure_metrics.json",
                "figures/run_metadata.json",
            ],
        },
    ]
    assert "affected" not in record, "affected is recorded per stage, not twice"


def test_committed_manifest_shape():
    """The committed manifest has 27 configs, 6 holdout / 21 train, nu* fixed; units valid."""
    manifest = json.loads(
        (PRELIM_SWEEP / "sweep_manifest.json").read_text(encoding="utf-8")
    )
    assert len(manifest["configs"]) == 27
    assert manifest["reynolds_policy"] == "nu_star_fixed"
    splits = [c["split"] for c in manifest["configs"]]
    assert splits.count("holdout") == 6
    assert splits.count("train") == 21
    units = read_units_sidecar(PRELIM_SWEEP / "sweep_manifest.units.json")
    assert units["reynolds"] == "dimensionless"


def test_driver_base_inputs_matches_the_frozen_snapshot():
    """The CLI driver's BASE_INPUTS must be the frozen snapshot, not the live flapping_wing deck.

    Regression (fix-force-surrogate-sweep-hinge): the driver's BASE_INPUTS pointed at
    examples/flapping_wing/inputs.3d.validation since its original commit (PR2, before the T2a
    refactor, when the two files were byte-identical). T2a froze a snapshot at
    examples/prelim_sweep/base_inputs.3d.validation specifically so the corpus would NOT track the
    live deck's future edits (CC-V6) -- but never updated this constant, silently reintroducing
    exactly that tracking. Undetected until this session because nobody re-ran this driver between
    T2a landing and the hinge fix (the corpus was "frozen, never regenerated"). Running it with the
    stale BASE_INPUTS would have regenerated all 27 decks with the live deck's full content (new
    axis-convention headers, ns.init_iter, ns.lo_bc/hi_bc, etc.) -- not just the intended hinge fix.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "prelim_sweep_driver", PRELIM_SWEEP / "generate_sweep.py"
    )
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)

    assert driver.BASE_INPUTS.resolve() == BASE_INPUTS.resolve()


def test_driver_smoke(tmp_path):
    """The driver's main() runs end-to-end into tmp_path: exit 0, 27 decks + sidecars."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "prelim_sweep_driver", PRELIM_SWEEP / "generate_sweep.py"
    )
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)

    rc = driver.main(["--output", str(tmp_path), "--timestamp", TS])
    assert rc == 0
    assert len(list((tmp_path / "inputs").glob("inputs.3d.*"))) == 27
    for name in (
        "sweep_manifest.json",
        "sweep_manifest.units.json",
        "sweep_provenance.json",
    ):
        assert (tmp_path / name).exists()


def test_main_requires_timestamp(tmp_path):
    """Omitting --timestamp is rejected before any file is read or written (fix-force-surrogate-sweep-hinge).

    A real regeneration must supply a fresh, caller-chosen timestamp -- never silently reuse a
    stale literal from the script's original authoring session.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "prelim_sweep_driver", PRELIM_SWEEP / "generate_sweep.py"
    )
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)

    decoy = tmp_path / "decoy_output"
    with pytest.raises(SystemExit):
        driver.main(["--output", str(decoy)])
    assert not decoy.exists(), (
        "no file should be read or written before the missing --timestamp is rejected"
    )


@pytest.mark.parametrize("bad_timestamp", ["", "not-a-timestamp", "2026-13-45"])
def test_main_rejects_malformed_timestamp(tmp_path, bad_timestamp):
    """--timestamp being *present* isn't enough -- an empty/garbage value must also be rejected.

    required=True on its own only rejects omission; a careless or scripted caller could otherwise
    pass "" or a garbage string straight into sweep_provenance.json unvalidated.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "prelim_sweep_driver", PRELIM_SWEEP / "generate_sweep.py"
    )
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)

    decoy = tmp_path / "decoy_output"
    with pytest.raises(SystemExit):
        driver.main(["--output", str(decoy), "--timestamp", bad_timestamp])
    assert not decoy.exists()


def test_iso8601_timestamp_returns_value_verbatim():
    """A valid timestamp round-trips unchanged (never reformatted)."""
    assert iso8601_timestamp("2026-08-10T00:00:00+00:00") == "2026-08-10T00:00:00+00:00"


@pytest.mark.parametrize("bad_timestamp", ["", "not-a-timestamp", "2026-13-45"])
def test_iso8601_timestamp_rejects_malformed_value(bad_timestamp):
    """The shared validator itself (not just a driver's CLI wiring) rejects bad input.

    Both examples/prelim_sweep/generate_sweep.py and
    examples/prelim_sweep_fine/generate_full_corpus.py wire this in as their --timestamp
    argparse `type=` -- a single shared implementation, not duplicated per driver
    (fix-force-surrogate-sweep-hinge review).
    """
    import argparse

    with pytest.raises(argparse.ArgumentTypeError):
        iso8601_timestamp(bad_timestamp)


# --- Deck safety lint (design D1): two landmines that silently invalidate the ns.cfl sizing --

_LINT_BASE_DECK = (
    "max_step        = 4706\n"
    "stop_time = 2.3529411764705883\n"
    "amr.plot_int = -1\n"
    "ns.init_iter = 0\n"
    "ns.cfl = 0.3\n"
    # generate_sweep always writes its nu_star (add-mosquito-reference-point D1), so every base
    # it renders must hold the key.
    "ns.vel_visc_coef = 0.115\n"
    "particle_inputs.kinematics_stroke_amp = 35.0\n"
    "particle_inputs.kinematics_frequency = 0.85\n"
    "particle_inputs.kinematics_pitch_amp = 30.0\n"
)


def test_generate_sweep_rejects_deck_with_nonzero_prescribed_vel(tmp_path):
    """ns.prescribed_vel != 0 disables the CFL limiter entirely (design D1's landmine) --
    invalidating the ns.cfl sizing this sweep depends on. Must be caught, not silently written.
    """
    base = tmp_path / "base.3d"
    base.write_text(_LINT_BASE_DECK + "ns.prescribed_vel = 1\n", encoding="utf-8")
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="ns.prescribed_vel"):
        generate_sweep(base, tmp_path / "out", configs=micro, n_holdout=0, timestamp=TS)


def test_generate_sweep_rejects_deck_with_num_steps_below_max_step(tmp_path):
    """ns.num_steps below max_step silently lowers the effective step cap (main.cpp:94-100)
    regardless of what max_step says -- must be caught, not silently written."""
    base = tmp_path / "base.3d"
    base.write_text(_LINT_BASE_DECK + "ns.num_steps = 10\n", encoding="utf-8")
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="ns.num_steps"):
        generate_sweep(base, tmp_path / "out", configs=micro, n_holdout=0, timestamp=TS)


def test_generate_sweep_accepts_deck_without_landmine_keys(tmp_path):
    """Neither landmine key is present in any real deck today -- the lint must not false-positive
    on the common case of the keys being absent entirely."""
    base = tmp_path / "base.3d"
    base.write_text(_LINT_BASE_DECK, encoding="utf-8")
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    generate_sweep(
        base, tmp_path / "out", configs=micro, n_holdout=0, timestamp=TS
    )  # no raise


def test_generate_sweep_accepts_zero_prescribed_vel_and_sufficient_num_steps(tmp_path):
    """The lint only fires on the UNSAFE values, not on the keys' mere presence."""
    base = tmp_path / "base.3d"
    base.write_text(
        _LINT_BASE_DECK + "ns.prescribed_vel = 0\nns.num_steps = 100000\n",
        encoding="utf-8",
    )
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    generate_sweep(
        base, tmp_path / "out", configs=micro, n_holdout=0, timestamp=TS
    )  # no raise


def test_generate_sweep_accepts_disabled_num_steps_sentinel(tmp_path):
    """ns.num_steps=-1 is IAMReX's own default/disabled sentinel (main.cpp: `num_steps = -1`,
    only gated `if (num_steps > 0)`) -- an operator who explicitly writes it back is not
    invoking the landmine the lint exists to catch. Review round 1 on PR #97: the lint compared
    `num_steps < max_step` unconditionally, false-positiving on this safe value."""
    base = tmp_path / "base.3d"
    base.write_text(_LINT_BASE_DECK + "ns.num_steps = -1\n", encoding="utf-8")
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    generate_sweep(
        base, tmp_path / "out", configs=micro, n_holdout=0, timestamp=TS
    )  # no raise


def test_generate_sweep_accepts_num_steps_zero(tmp_path):
    """`ns.num_steps=0` takes the same disabled branch as `-1` per `main.cpp`'s `if (num_steps
    > 0)` gate -- pinned explicitly since 0 is a more plausible operator typo than -1 and round
    1 only tested the -1 sentinel (review round 2 on PR #97)."""
    base = tmp_path / "base.3d"
    base.write_text(_LINT_BASE_DECK + "ns.num_steps = 0\n", encoding="utf-8")
    micro = json.loads(MICRO_SWEEP.read_text(encoding="utf-8"))
    generate_sweep(
        base, tmp_path / "out", configs=micro, n_holdout=0, timestamp=TS
    )  # no raise
