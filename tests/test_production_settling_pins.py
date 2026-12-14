"""Tests for the production-box settling study's pin closure and pins (PR 1c).

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirement "Study records and pins", scenario "Pin closure and
frozen files". Repository files are never edited: changed files are temporary copies, and
source text reaches the hashes through an injected provider.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks import production_settling_report as rep

REPO = Path(__file__).resolve().parents[1]

# ------------------------------------------------------------------ closure (task 5.3)


def test_the_pins_close_over_the_gated_module():
    """Scenario: Pin closure and frozen files -- the closure check reports no problem."""
    assert rep.closure_problems() == []


def test_the_pin_tuples_are_sorted_unique_and_resolve():
    for pins in (ps.PINNED_FUNCTIONS, ps.PINNED_CLASSES, ps.PINNED_CONSTANTS):
        assert list(pins) == sorted(set(pins))
        assert all(not key.startswith(f"{rep.GATED_MODULE}:") for key in pins)
    hashes = rep.dependency_hashes()
    assert set(hashes) == {
        *ps.PINNED_FUNCTIONS,
        *ps.PINNED_CLASSES,
        *ps.PINNED_CONSTANTS,
    }


def test_the_gated_files_are_the_preregistration_and_the_module():
    assert ps.GATED_FILES == (
        "examples/production_settling/PREREGISTRATION.md",
        "src/mosquito_cfd/benchmarks/production_settling.py",
    )


def test_the_coefficient_builder_is_pinned():
    """The loader's coefficient builder decides every number the outcome sees."""
    assert "mosquito_cfd.benchmarks.boundary_pilot:coefficient_frame" in (
        ps.PINNED_FUNCTIONS
    )


REMOVALS = [
    # used directly by the gated module
    ("function", "mosquito_cfd.force_surrogate.settling:evaluate_run"),
    # used only through another pinned definition (coefficient_frame's normalisation)
    ("function", "mosquito_cfd.force_surrogate.normalization:force_on_wing"),
    ("class", "mosquito_cfd.force_surrogate.settling:RunVerdict"),
    ("constant", "mosquito_cfd.benchmarks.boundary_pilot:K_MIN"),
]


@pytest.mark.parametrize(("kind", "key"), REMOVALS)
def test_removing_a_pin_fails_the_closure_check(kind, key):
    """Scenario: Pin closure and frozen files -- each removal is found, naming the pin."""
    pins = {
        "function": list(ps.PINNED_FUNCTIONS),
        "class": list(ps.PINNED_CLASSES),
        "constant": list(ps.PINNED_CONSTANTS),
    }
    pins[kind].remove(key)
    problems = rep.closure_problems(
        functions=pins["function"], classes=pins["class"], constants=pins["constant"]
    )
    assert problems
    assert all(p.startswith(f"{kind} {key} is used by ") for p in problems)


def test_a_definition_used_only_through_a_pinned_one_is_not_used_directly():
    """The second removal tests the walk through pinned definitions, not the module."""
    import ast

    direct = rep.references(
        rep.GATED_MODULE, ast.parse(rep.module_source(rep.GATED_MODULE))
    )
    assert (
        "function",
        "mosquito_cfd.force_surrogate.normalization:force_on_wing",
    ) not in (direct)


def test_a_changed_field_of_a_pinned_dataclass_constant_changes_its_hash(monkeypatch):
    """``BOXES`` and ``DEFAULT_THRESHOLDS`` hold dataclasses; each field is hashed."""
    import dataclasses

    from mosquito_cfd.benchmarks import boundary_pilot as bp

    key = "mosquito_cfd.benchmarks.boundary_pilot:BOXES"
    before = rep.constant_hash(key)
    name, box = next(iter(bp.BOXES.items()))
    changed = dataclasses.replace(box, n_cell=tuple(n + 1 for n in box.n_cell))
    monkeypatch.setattr(bp, "BOXES", {**bp.BOXES, name: changed})
    assert rep.constant_hash(key) != before
    thresholds = "mosquito_cfd.benchmarks.boundary_pilot:DEFAULT_THRESHOLDS"
    before = rep.constant_hash(thresholds)
    first = dataclasses.fields(bp.DEFAULT_THRESHOLDS)[0].name
    monkeypatch.setattr(
        bp,
        "DEFAULT_THRESHOLDS",
        dataclasses.replace(
            bp.DEFAULT_THRESHOLDS, **{first: getattr(bp.DEFAULT_THRESHOLDS, first) * 2}
        ),
    )
    assert rep.constant_hash(thresholds) != before
