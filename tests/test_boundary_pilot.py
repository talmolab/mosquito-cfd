"""Tests for the pre-registered boundary pilot (OpenSpec change ``decide-boundary-model``).

Each test names the spec scenario it implements (capability ``flapping-wing-boundary-model``).
"""

from __future__ import annotations

from pathlib import Path

import _spec_claims as sc
import pytest

from mosquito_cfd.benchmarks import boundary_pilot as bp

REPO = Path(__file__).resolve().parents[1]
PILOT_DIR = REPO / "examples" / "boundary_pilot"
PREREGISTRATION = PILOT_DIR / "PREREGISTRATION.md"
CAPABILITY = "flapping-wing-boundary-model"


# ------------------------------------------------------------------ Pre-registered constants


def _spec_constants_text() -> str:
    return sc.effective_block(CAPABILITY, "Pre-registered constants")


def test_constants_agree():
    """Scenario: Constants agree (all 14 names, equal values, in all three sources)."""
    spec = bp.parse_constants_table(_spec_constants_text())
    prereg = bp.read_constants_block(PREREGISTRATION.read_text(encoding="utf-8"))
    module = bp.preregistered_values()
    assert len(bp.PREREGISTERED_NAMES) == 14
    for source in (spec, prereg, module):
        assert sorted(source) == sorted(bp.PREREGISTERED_NAMES)
    assert bp.constants_mismatches(spec=spec, preregistration=prereg) == []


def test_the_constants_have_their_registered_values():
    assert bp.preregistered_values() == {
        "TAU_FORCE": 0.02,
        "TAU_MOMENT": 0.02,
        "TAU_VV_NORMAL": 0.05,
        "TAU_VV_CHORD": 0.10,
        "EPS_INFLATION": 3.0,
        "REFERENCE_FRACTION": 0.5,
        "PHASE_START": 0.05,
        "GATE_CELLS": 2,
        "N_BEATS": 4,
        "STEP_HEADROOM": 1.1,
        "R_MARGIN_RATIO": 1.5,
        "K_MIN": 1.42,
        "K_MAX": 6.0,
        "NOISE_GATE_FRACTION": 0.05,
    }


def _sources():
    return (
        bp.parse_constants_table(_spec_constants_text()),
        bp.read_constants_block(PREREGISTRATION.read_text(encoding="utf-8")),
    )


@pytest.mark.parametrize("which", ["spec", "preregistration", "module"])
def test_one_edited_value_is_a_mismatch(which, monkeypatch):
    """Scenario: Constants agree -- an edit in one place only fails."""
    spec, prereg = _sources()
    name = {"spec": "TAU_MOMENT", "preregistration": "K_MAX", "module": "GATE_CELLS"}[
        which
    ]
    if which == "spec":
        spec = {**spec, name: 0.05}
    elif which == "preregistration":
        prereg = {**prereg, name: 5.0}
    else:
        monkeypatch.setattr(bp, name, 3)
    problems = bp.constants_mismatches(spec=spec, preregistration=prereg)
    assert problems and all(p.startswith(f"{name}:") for p in problems)


@pytest.mark.parametrize("which", ["spec", "preregistration", "module"])
def test_a_missing_constant_is_a_mismatch(which, monkeypatch):
    """Scenario: Constants agree -- a constant missing from any one place fails."""
    spec, prereg = _sources()
    if which == "spec":
        spec.pop("PHASE_START")
    elif which == "preregistration":
        prereg.pop("PHASE_START")
    else:
        monkeypatch.setattr(
            bp,
            "PREREGISTERED_NAMES",
            tuple(n for n in bp.PREREGISTERED_NAMES if n != "PHASE_START"),
        )
    assert any("PHASE_START" in p for p in bp.constants_mismatches(spec, prereg))


def test_an_empty_parse_raises():
    """Scenario: Constants agree -- a parse that finds zero rows fails."""
    with pytest.raises(ValueError, match="no constant"):
        bp.parse_constants_table("| constant | value |\n|---|---|\n")
    with pytest.raises(ValueError, match="boundary-constants"):
        bp.read_constants_block("no block here")
    empty_block = f"{bp.CONSTANTS_BLOCK_START}\n```\n```\n{bp.CONSTANTS_BLOCK_END}\n"
    with pytest.raises(ValueError, match="no constant"):
        bp.read_constants_block(empty_block)


def test_the_parsers_refuse_a_repeated_or_malformed_constant():
    with pytest.raises(ValueError, match="twice"):
        bp.parse_constants_table("| `K_MAX` | 6.0 |\n| `K_MAX` | 6.0 |\n")
    block = f"{bp.CONSTANTS_BLOCK_START}\nK_MAX = 6.0\nK_MAX = 6.0\n{bp.CONSTANTS_BLOCK_END}"
    with pytest.raises(ValueError, match="twice"):
        bp.read_constants_block(block)
    block = f"{bp.CONSTANTS_BLOCK_START}\nK_MAX: 6.0\n{bp.CONSTANTS_BLOCK_END}"
    with pytest.raises(ValueError, match="NAME = value"):
        bp.read_constants_block(block)
