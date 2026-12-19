"""Tests for ``mosquito_cfd.fly.registry`` (add-fly-data-inventory, group 6).

Spec requirements: "Fly sourced values carry a source, a locator and their meaning", "Sourced
values are second-read independently and the reads are committed", "Code-sourced values cite the
line in effect", "Units documented outside a file are recorded separately", "Statements printed
only in prose are recorded and second-read", and the first two kinds of "Heuristic checks list
items for review and fail nothing".

Every entry here is synthetic: the values are ones no source prints and the units ``furlong``
and ``widget`` are made up. Construction tests cover the form of one record; every rule that
needs a manifest, an inventory or a file is tested through the check functions on synthetic
input, since the committed manifest and registry are empty in the tooling pull request.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
import zipfile
import zlib
from pathlib import Path

import pytest

from mosquito_cfd.fly import inventory as inv
from mosquito_cfd.fly import registry as reg
from mosquito_cfd.fly import sources
from mosquito_cfd.fly.registry import DocumentStatement, FieldUnit, FlyValue

# The names SOURCED, FIELD_UNITS and STATEMENTS must hold together. Empty in the tooling pull
# request; the data pull request sets it before entering anything. The species statements come
# first, with the inventories; the other entries of group 10 are added before they are entered.
REQUIRED_NAMES: frozenset[str] = frozenset(
    {
        "dickson_2008_baseline_kinematics_source",
        "dickson_2010_reynolds_number_definition",
        "dickson_2010_robot_torque_sensor",
        "dickson_2010_robot_wing_planform",
        "drosophila_body_inertia_xx",
        "drosophila_body_inertia_yy",
        "drosophila_body_inertia_zz",
        "elzinga_2012_reynolds_number_definition",
        "elzinga_2012_robot_flapping_frequency",
        "elzinga_2012_robot_mean_chord",
        "elzinga_2012_robot_oil_density",
        "elzinga_2012_robot_oil_kinematic_viscosity",
        "elzinga_2012_robot_reynolds_number",
        "elzinga_2012_robot_stroke_amplitude",
        "elzinga_2012_robot_torque_sensor",
        "elzinga_2012_robot_wing_length",
        "elzinga_2012_robot_wing_thickness",
        "flybody_2025_figshare_species",
        "flybody_body_mass_paper",
        "flybody_clip_contents",
        "flybody_clip_position_unit",
        "flybody_clips_muijres_mapping",
        "flybody_control_timestep_code",
        "flybody_control_timestep_paper",
        "flybody_flight_clips_test",
        "flybody_flight_clips_total",
        "flybody_flight_clips_train",
        "flybody_flight_median_orientation_error",
        "flybody_flight_median_position_error",
        "flybody_fluidcoef_angular_drag_code",
        "flybody_fluidcoef_blunt_drag_code",
        "flybody_fluidcoef_kutta_lift_code",
        "flybody_fluidcoef_magnus_lift_code",
        "flybody_fluidcoef_slender_drag_code",
        "flybody_fluidshape_code",
        "flybody_physics_timestep_code",
        "flybody_physics_timestep_paper",
        "flybody_reference_wing_angles_use",
        "flybody_wing_fluid_size_x_code",
        "flybody_wing_fluid_size_y_code",
        "flybody_wing_fluid_size_z_code",
        "flybody_wing_trajectory_comparison",
        "flybody_wingbeat_frequency_code",
        "flybody_wingbeat_frequency_paper",
        "flybody_wpg_pattern_source",
        "flybody_wpg_results_citations",
        "fmech_default_wing_kinematics_file",
        "fmech_wing_kinematics_origin",
        "fry_2003_recorded_flight",
        "fry_2005_recorded_flight",
        "maya_2023_species",
        "melis_2024_caltechdata_species",
        "melis_2024_code_robot_scaling",
        "melis_2024_supplement_robot_scaling",
        "melis_animal_air_density",
        "melis_animal_air_kinematic_viscosity",
        "melis_animal_air_kinematic_viscosity_code",
        "melis_animal_wing_length",
        "melis_legendre_coefficients_per_wingbeat",
        "melis_reference_frequency_code",
        "melis_reference_frequency_supplement",
        "melis_reynolds_number",
        "melis_robot_flapping_frequency_supplement",
        "melis_robot_oil_density",
        "melis_robot_oil_viscosity_code",
        "melis_robot_oil_viscosity_supplement",
        "melis_robot_planform_definition",
        "melis_robot_run_count",
        "melis_robot_wing_length_code",
        "melis_robot_wing_length_supplement",
        "melis_wingbeat_count",
        "muijres_2014_animal_air_density",
        "muijres_2014_animal_air_kinematic_viscosity",
        "muijres_2014_animal_body_pitch",
        "muijres_2014_animal_pitch_inertia_normalised",
        "muijres_2014_animal_roll_inertia_normalised",
        "muijres_2014_animal_stroke_amplitude",
        "muijres_2014_animal_wing_length",
        "muijres_2014_animal_wingbeat_frequency",
        "muijres_2014_frame_rate",
        "muijres_2014_reynolds_number",
        "muijres_2014_robot_flapping_frequency",
        "muijres_2014_robot_oil_density",
        "muijres_2014_robot_oil_kinematic_viscosity",
        "muijres_2014_robot_planform_definition",
        "muijres_2014_robot_steady_force_weight",
        "muijres_2014_robot_wing_length",
        "muijres_2014_s1_angle_definitions",
        "muijres_2014_s1_filtering_and_averaging",
        "muijres_2014_s1_force_reference_point",
        "muijres_2014_s1_force_scaling",
        "muijres_2014_s1_inertial_and_gravity_subtraction",
        "muijres_2014_s1_species",
        "muijres_2014_table_s1_steady_deviation_a0",
        "muijres_2014_table_s1_steady_deviation_a1",
        "muijres_2014_table_s1_steady_deviation_a2",
        "muijres_2014_table_s1_steady_deviation_a3",
        "muijres_2014_table_s1_steady_deviation_a4",
        "muijres_2014_table_s1_steady_deviation_a5",
        "muijres_2014_table_s1_steady_deviation_a6",
        "muijres_2014_table_s1_steady_deviation_a7",
        "muijres_2014_table_s1_steady_deviation_a8",
        "muijres_2014_table_s1_steady_deviation_b1",
        "muijres_2014_table_s1_steady_deviation_b2",
        "muijres_2014_table_s1_steady_deviation_b3",
        "muijres_2014_table_s1_steady_deviation_b4",
        "muijres_2014_table_s1_steady_deviation_b5",
        "muijres_2014_table_s1_steady_deviation_b6",
        "muijres_2014_table_s1_steady_deviation_b7",
        "muijres_2014_table_s1_steady_deviation_b8",
        "muijres_2014_table_s1_steady_rotation_a0",
        "muijres_2014_table_s1_steady_rotation_a1",
        "muijres_2014_table_s1_steady_rotation_a2",
        "muijres_2014_table_s1_steady_rotation_a3",
        "muijres_2014_table_s1_steady_rotation_a4",
        "muijres_2014_table_s1_steady_rotation_a5",
        "muijres_2014_table_s1_steady_rotation_a6",
        "muijres_2014_table_s1_steady_rotation_a7",
        "muijres_2014_table_s1_steady_rotation_a8",
        "muijres_2014_table_s1_steady_rotation_b1",
        "muijres_2014_table_s1_steady_rotation_b2",
        "muijres_2014_table_s1_steady_rotation_b3",
        "muijres_2014_table_s1_steady_rotation_b4",
        "muijres_2014_table_s1_steady_rotation_b5",
        "muijres_2014_table_s1_steady_rotation_b6",
        "muijres_2014_table_s1_steady_rotation_b7",
        "muijres_2014_table_s1_steady_rotation_b8",
        "muijres_2014_table_s1_steady_stroke_a0",
        "muijres_2014_table_s1_steady_stroke_a1",
        "muijres_2014_table_s1_steady_stroke_a2",
        "muijres_2014_table_s1_steady_stroke_a3",
        "muijres_2014_table_s1_steady_stroke_a4",
        "muijres_2014_table_s1_steady_stroke_b1",
        "muijres_2014_table_s1_steady_stroke_b2",
        "muijres_2014_table_s1_steady_stroke_b3",
        "muijres_2014_table_s1_steady_stroke_b4",
        "muijres_2015_data_deposit",
        "muijres_2015_flight_sequence_count",
        "muijres_2015_methods_as_muijres_2014",
        "muijres_2015_species",
        "mujoco_fluidcoef_default_angular_drag_code",
        "mujoco_fluidcoef_default_blunt_drag_code",
        "mujoco_fluidcoef_default_kutta_lift_code",
        "mujoco_fluidcoef_default_magnus_lift_code",
        "mujoco_fluidcoef_default_slender_drag_code",
        "van_veen_2019_species",
        "vnl_air_density_code",
        "vnl_air_viscosity_code",
        "vnl_fly_imitation_sim_dt_code",
        "vnl_fly_model_timestep_code",
        "vnl_gravity_code",
        "vnl_wing_fluid_size_x_code",
        "vnl_wing_fluid_size_y_code",
        "vnl_wing_fluid_size_z_code",
        "vnl_wing_fluidshape_code",
        "vnl_wing_inertial_mass_code",
        "whitehead_2022_species",
    }
)

NBSP = " "
COMMIT = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture(autouse=True)
def made_up_vocabulary(monkeypatch):
    """Add made-up units and quantities, so no test value can be mistaken for a real one."""
    units = {
        "furlong": reg.Unit("furlong", "length"),
        "widget": reg.Unit("widget", "mass"),
        "widgets": reg.Unit("widget", "mass"),
        "widget/furlong^3": reg.Unit("widget/furlong^3", "mass/length^3"),
        "widget·furlong^-3": reg.Unit("widget/furlong^3", "mass/length^3"),
        "widget furlong^-3": reg.Unit("widget/furlong^3", "mass/length^3"),
        "1/furlong": reg.Unit("1/furlong", "1/length"),
    }
    for spelling, unit in units.items():
        monkeypatch.setitem(reg.UNIT_ALIASES, spelling, unit)
    quantities = {
        "made_up_length": reg.Quantity("length", ("span",)),
        "made_up_time": reg.Quantity("time", ("step_dt",)),
        "made_up_rate": reg.Quantity("1/time", ("rate",)),
        "made_up_angle": reg.Quantity("angle", ("tilt",)),
        "made_up_density": reg.Quantity("mass/length^3", ("thickness",)),
        "made_up_per_length": reg.Quantity("1/length", ("wavenumber",)),
        "made_up_count": reg.Quantity("dimensionless", ("runs",)),
    }
    for name, quantity in quantities.items():
        monkeypatch.setitem(reg.QUANTITIES, name, quantity)


def _kwargs(**changes) -> dict:
    base = {
        "name": "demo_value",
        "quantity": "made_up_length",
        "value": -0.7525,
        "unit": "furlong",
        "subject": "animal",
        "species": "D. hydei",
        "condition": "morphology",
        "source_id": "demo_paper",
        "locator": "Table 2, row 3, column 4",
        "quote": "length -0.7525 furlong",
    }
    base.update(changes)
    return base


# The file each synthetic source's entries cite unless a test names another.
_DEMO_FILES = {"demo_paper": "main.pdf", "demo_data": "readme.txt"}


def _demo_file(source_id: str, locator: str) -> str:
    return _DEMO_FILES.get(source_id, locator.rsplit(":", 1)[0])


def _value(**changes) -> FlyValue:
    kwargs = _kwargs(**changes)
    kwargs.setdefault("file", _demo_file(kwargs["source_id"], kwargs["locator"]))
    if kwargs.get("unit_basis", "printed") != "printed":
        kwargs.setdefault(
            "unit_file",
            _demo_file(
                kwargs.get("unit_source_id", ""), kwargs.get("unit_locator", "")
            ),
        )
    return FlyValue(**kwargs)


def _rate(**changes) -> FlyValue:
    base = {
        "name": "demo_rate",
        "quantity": "made_up_rate",
        "value": -317.25,
        "unit": "Hz",
        "convention": "cycles per second",
        "condition": "hovering",
        "locator": "the sentence beginning 'The rate was'",
        "quote": "The rate was -317.25 Hz in every trial of the set",
    }
    base.update(changes)
    return _value(**base)


def _angle(**changes) -> FlyValue:
    base = {
        "name": "demo_angle",
        "quantity": "made_up_angle",
        "value": -12.5,
        "unit": "°",
        "convention": "peak-to-peak",
        "quote": "a tilt of -12.5° was seen",
    }
    base.update(changes)
    return _value(**base)


def _robot(**changes) -> FlyValue:
    base = {
        "name": "demo_robot",
        "subject": "robot",
        "side": "robot",
        "condition": "robot experiment",
    }
    base.update(changes)
    return _value(**base)


def _implied(**changes) -> FlyValue:
    base = {
        "name": "demo_density",
        "quantity": "made_up_density",
        "value": -1.25,
        "unit": "widget/furlong^3",
        "unit_basis": "implied by unit system",
        "unit_source_id": "demo_paper",
        "unit_locator": "Methods, the sentence beginning 'All quantities'",
        "unit_quote": "All quantities in this file are given in widget and furlong",
        "subject": "simulation",
        "species": "not applicable",
        "condition": "simulation setting",
        "quote": 'thickness="-1.25"',
    }
    base.update(changes)
    return _value(**base)


def test_a_valid_entry_is_frozen():
    entry = _value()
    assert (
        entry.value == -0.7525
        and entry.qualifier == "="
        and entry.unit_basis == "printed"
    )
    with pytest.raises(AttributeError):
        entry.value = 1.0


def test_the_registry_is_empty_in_the_tooling_pull_request_or_matches_required_names():
    names = set(reg.SOURCED) | set(reg.FIELD_UNITS) | set(reg.STATEMENTS)
    assert names == REQUIRED_NAMES


# ----------------------------------------------------------------------------------------------
# Construction: one field
# ----------------------------------------------------------------------------------------------

SINGLE_FIELD = [
    ("empty name", {"name": ""}, "name"),
    ("name with a capital", {"name": "Demo"}, "name"),
    ("unknown quantity", {"quantity": "weight_of_the_air"}, "quantity"),
    ("unknown species", {"species": "D. simulans"}, "species"),
    ("unknown condition", {"condition": "resting"}, "condition"),
    ("unknown subject", {"subject": "plant"}, "subject"),
    ("NaN value", {"value": float("nan")}, "value"),
    ("infinite value", {"value": float("inf")}, "value"),
    ("bool value", {"value": True}, "value"),
    ("text value", {"value": "-0.7525"}, "value"),
    ("None with an empty note", {"value": None, "quote": "", "note": ""}, "note"),
    ("empty quote with a value", {"quote": ""}, "quote"),
    ("241-character quote", {"quote": "length -0.7525 furlong" + "x" * 219}, "quote"),
    ("secondary with an empty note", {"kind": "secondary"}, "note"),
    ("unknown kind", {"kind": "tertiary"}, "kind"),
    ("negative spread", {"spread": -0.125, "spread_kind": "sd"}, "spread"),
    ("NaN spread", {"spread": float("nan"), "spread_kind": "sd"}, "spread"),
    ("infinite spread", {"spread": float("inf"), "spread_kind": "sd"}, "spread"),
    ("unknown spread kind", {"spread": 0.125, "spread_kind": "mad"}, "spread_kind"),
    ("n of zero", {"n": 0, "n_of": "animals"}, "n"),
    ("negative n", {"n": -1, "n_of": "animals"}, "n"),
    ("fractional n", {"n": 1.5, "n_of": "animals"}, "n"),
    ("bool n", {"n": True, "n_of": "animals"}, "n"),
    ("unknown n_of", {"n": 3, "n_of": "flies"}, "n_of"),
    ("whitespace locator", {"locator": "   "}, "locator"),
    ("page-only locator", {"locator": "p. 12"}, "locator"),
    ("page-range locator", {"locator": "pp. 12-14"}, "locator"),
    ("en dash page range", {"locator": "pp. 12\u201314"}, "locator"),
    ("page with a full stop", {"locator": "p. 12."}, "locator"),
    ("pg page", {"locator": "pg 12"}, "locator"),
    ("bare number locator", {"locator": "12"}, "locator"),
    ("page of the PDF", {"locator": "page 12 of the PDF"}, "locator"),
    ("page and a side", {"locator": "p. 12, left"}, "locator"),
    ("page and a heading", {"locator": "Methods, p. 4"}, "locator"),
    ("upper-case page", {"locator": "Page 12, top"}, "locator"),
    ("source id Bad-Id", {"source_id": "Bad-Id"}, "source_id"),
    ("unknown unit", {"unit": "cubit", "quote": "length -0.7525 cubit"}, "unit"),
    ("unknown qualifier", {"qualifier": "~"}, "qualifier"),
    ("unknown unit basis", {"unit_basis": "guessed"}, "unit_basis"),
    ("unknown effective", {"effective": "maybe"}, "effective"),
    ("unknown side", {"side": "left"}, "side"),
    ("conflict group Bad-Id", {"conflict_group": "Bad-Id"}, "conflict_group"),
    ("retargeted not a bool", {"retargeted": "yes"}, "retargeted"),
    ("empty file", {"file": ""}, "file"),
    ("blank file", {"file": "  "}, "file"),
    ("member not text", {"member": 3}, "member"),
    ("unit file with a printed unit", {"unit_file": "main.pdf"}, "unit_file"),
    ("unit member with a printed unit", {"unit_member": "m.txt"}, "unit_member"),
    ("quote without the value", {"quote": "length -0.7526 furlong"}, "quote"),
]


@pytest.mark.parametrize(
    ("changes", "field"),
    [(c, f) for _, c, f in SINGLE_FIELD],
    ids=[name for name, _, _ in SINGLE_FIELD],
)
def test_a_malformed_single_field_is_refused(changes, field):
    with pytest.raises(ValueError, match=rf"field '{field}'|fields .*'{field}'"):
        _value(**changes)


@pytest.mark.parametrize(
    "locator",
    [
        "page 12, Table 2",
        "p. 12, second sentence",
        "Table 12",
        "p. 12, Fig. 3 caption",
        "\u00a72.2, p. 4",
        "p. 7, Eq. 3",
        "page 3, left column, second paragraph",
        "a/model.xml:2",
        "line 3",
        "the option element of the compiler",
        "supplement page 2, footnote 1",
    ],
)
def test_a_locator_that_names_more_than_a_page_is_accepted(locator):
    assert _value(locator=locator).locator == locator


def test_a_minus_printed_as_an_en_dash_is_read_as_a_minus():
    quote = "angle was \u201312.5 furlong"
    assert _value(value=-12.5, quote=quote).value == -12.5
    with pytest.raises(ValueError, match="field 'quote'"):
        _value(value=12.5, quote=quote)
    ranged = "from 2\u20133 furlong"
    entry = _value(value=2, value_high=3, qualifier="range", quote=ranged)
    assert (entry.value, entry.value_high) == (2, 3)


# ----------------------------------------------------------------------------------------------
# Construction: fields that depend on each other
# ----------------------------------------------------------------------------------------------

LIST_QUOTE = "a b c = 2.0 -0.7525 3.5"
LIST = {"quote": LIST_QUOTE, "element": 1, "list_start": 0, "of_length": 3}

TOGETHER = [
    (
        "degree with no convention",
        lambda: _angle(convention=""),
        ["convention", "unit"],
    ),
    (
        "Hz with an angle convention",
        lambda: _rate(convention="peak-to-peak"),
        ["convention", "unit"],
    ),
    (
        "degree with a rate convention",
        lambda: _angle(convention="angular"),
        ["convention", "unit"],
    ),
    (
        "length with a convention",
        lambda: _value(convention="mean"),
        ["convention", "unit"],
    ),
    (
        "implied with no unit locator",
        lambda: _implied(unit_locator=""),
        ["unit_locator", "unit_basis"],
    ),
    (
        "implied with no unit quote",
        lambda: _implied(unit_quote=""),
        ["unit_quote", "unit_basis"],
    ),
    (
        "implied with a long unit quote",
        lambda: _implied(unit_quote="w " * 121),
        ["unit_quote"],
    ),
    (
        "implied with a bad unit source",
        lambda: _implied(unit_source_id=""),
        ["unit_source_id"],
    ),
    (
        "empty unit for a length",
        lambda: _value(unit="", quote="length -0.7525"),
        ["unit", "quantity"],
    ),
    (
        "empty unit with an implied basis",
        lambda: _implied(quantity="made_up_count", unit=""),
        ["unit", "unit_basis"],
    ),
    (
        "length unit for a time quantity",
        lambda: _value(quantity="made_up_time"),
        ["unit", "quantity"],
    ),
    (
        "robot with species not applicable",
        lambda: _robot(species="not applicable"),
        ["species", "subject"],
    ),
    (
        "animal with species not applicable",
        lambda: _value(species="not applicable"),
        ["species", "subject"],
    ),
    (
        "robot with side not applicable",
        lambda: _robot(side="not applicable"),
        ["side", "subject"],
    ),
    ("animal with side animal", lambda: _value(side="animal"), ["side", "subject"]),
    (
        "model with side robot",
        lambda: _value(subject="model", side="robot"),
        ["side", "subject"],
    ),
    (
        "overridden with no override locator",
        lambda: _value(effective="overridden"),
        ["override_locator", "effective"],
    ),
    (
        "in effect with an override locator",
        lambda: _value(effective="in effect", override_locator="a/b.py:3"),
        ["override_locator", "effective"],
    ),
    (
        "default only with an override locator",
        lambda: _value(effective="default only", override_locator="a/b.py:3"),
        ["override_locator", "effective"],
    ),
    (
        "element without list_start",
        lambda: _value(**{**LIST, "list_start": None}),
        ["element", "list_start"],
    ),
    (
        "element without of_length",
        lambda: _value(**{**LIST, "of_length": None}),
        ["element", "of_length"],
    ),
    (
        "list_start without element",
        lambda: _value(**{**LIST, "element": None}),
        ["element", "list_start"],
    ),
    (
        "element before the list",
        lambda: _value(**{**LIST, "list_start": 2, "of_length": 2, "element": 1}),
        ["element", "list_start"],
    ),
    (
        "element after the list",
        lambda: _value(**{**LIST, "of_length": 2, "element": 2, "value": 3.5}),
        ["element", "of_length"],
    ),
    (
        "window past the last number",
        lambda: _value(**{**LIST, "list_start": 1}),
        ["list_start", "of_length", "quote"],
    ),
    (
        "list of one",
        lambda: _value(**{**LIST, "list_start": 1, "of_length": 1}),
        ["of_length"],
    ),
    ("spread with no kind", lambda: _value(spread=0.125), ["spread", "spread_kind"]),
    (
        "kind with no spread",
        lambda: _value(spread_kind="sd"),
        ["spread", "spread_kind"],
    ),
    ("n with no n_of", lambda: _value(n=3), ["n", "n_of"]),
    ("n_of with no n", lambda: _value(n_of="animals"), ["n", "n_of"]),
    (
        "range with no upper bound",
        lambda: _value(qualifier="range"),
        ["qualifier", "value_high"],
    ),
    (
        "range with a lower upper bound",
        lambda: _value(
            qualifier="range", value_high=-0.8, quote="-0.7525 to -0.8 furlong"
        ),
        ["qualifier", "value_high"],
    ),
    (
        "upper bound with qualifier =",
        lambda: _value(value_high=-0.5, quote="-0.7525 to -0.5 furlong"),
        ["value_high", "qualifier"],
    ),
    (
        "range quote without the upper bound",
        lambda: _value(
            qualifier="range", value_high=-0.5, quote="length -0.7525 furlong"
        ),
        ["quote", "value_high"],
    ),
]


@pytest.mark.parametrize(
    ("build", "fields"),
    [(b, f) for _, b, f in TOGETHER],
    ids=[name for name, _, _ in TOGETHER],
)
def test_fields_that_depend_on_each_other_are_refused_together(build, fields):
    with pytest.raises(ValueError) as caught:
        build()
    for field in fields:
        assert f"'{field}'" in str(caught.value)


def test_the_valid_variants_of_the_dependent_fields_are_accepted():
    assert _angle().convention == "peak-to-peak"
    assert _rate().convention == "cycles per second"
    assert (
        _rate(unit="rad/s", convention="angular", quote="-317.25 rad/s").unit == "rad/s"
    )
    assert _implied().unit_basis == "implied by unit system"
    assert _robot(side="animal").side == "animal"
    assert _value(subject="model").side == "not applicable"
    assert (
        _value(effective="overridden", override_locator="a/b.py:3").effective
        == "overridden"
    )
    assert _value(effective="default only").effective == "default only"
    assert _value(spread=0.0, spread_kind="sd", n=3, n_of="animals").n == 3
    count = _value(
        quantity="made_up_count",
        unit="",
        value=-7919,
        quote="-7919 runs",
        subject="dataset",
        species="not applicable",
        condition="dataset description",
    )
    assert count.unit == ""
    # In the comparison of dimensions only, an angle counts as dimensionless.
    assert _rate(
        quantity="made_up_rate",
        unit="rad/s",
        convention="angular",
        quote="-317.25 rad/s",
    )


def test_a_list_element_is_checked_at_its_position():
    assert _value(**LIST).element == 1
    with pytest.raises(ValueError, match="'element'"):
        _value(**{**LIST, "element": 2})


def test_a_list_after_other_numbers_on_its_line():
    entry = _value(
        value=-12.125,
        quote='<x a="3" v="0 0 -12.125"/>',
        element=3,
        list_start=1,
        of_length=3,
    )
    assert (entry.element, entry.list_start, entry.of_length) == (3, 1, 3)


@pytest.mark.parametrize(
    "quote",
    [
        "length -0.7525 furlong",
        "-0.7525furlong",
        f"-0.7525{NBSP}furlong",
        # A unit joined to its number by a hyphen, as in "0.05-ms time steps".
        "at -0.7525-furlong steps",
        "-0.7525 furlong",
    ],
)
def test_the_quote_holds_the_value_with_its_unit(quote):
    assert _value(quote=quote).quote == quote


@pytest.mark.parametrize(
    "quote",
    [
        "-0.7525 widgets, 3 furlong",
        "-0.7525 furlongs",
        "-0.7525 furlong2",
        "-0.7525  furlong",
        "-0.7525 of a furlong",
        "furlong -0.7525",
        "-0.7525 -furlong",
        "-0.7525--furlong",
    ],
)
def test_a_quote_without_the_unit_directly_after_the_value_is_refused(quote):
    with pytest.raises(ValueError, match="'quote'.*'unit'"):
        _value(quote=quote)


def test_the_unit_may_follow_the_spread_or_the_upper_bound():
    spread = _value(spread=0.125, spread_kind="sd", quote="-0.7525 ± 0.125 furlong")
    assert spread.spread == 0.125
    bounds = _value(
        value=-3.5,
        value_high=-2.5,
        qualifier="range",
        quote="from -3.5 to -2.5 furlong",
    )
    assert bounds.value_high == -2.5
    # The spread form needs the sign between, and the entry's own spread.
    with pytest.raises(ValueError, match="'quote'"):
        _value(spread=0.125, spread_kind="sd", quote="-0.7525 and 0.125 furlong")
    with pytest.raises(ValueError, match="'quote'"):
        _value(spread=0.125, spread_kind="sd", quote="-0.7525 ± 0.25 furlong")
    with pytest.raises(ValueError, match="'quote'"):
        _value(quote="-0.7525 ± 0.125 furlong")
    # No other number may stand between the value and the unit.
    with pytest.raises(ValueError, match="'quote'"):
        _value(
            value=-3.5,
            value_high=-2.5,
            qualifier="range",
            quote="from -3.5 (n = 4) to -2.5 furlong",
        )


def test_an_unknown_value_with_a_note_is_allowed():
    entry = _value(
        value=None, quote="", note="the source prints the value only in a figure"
    )
    assert entry.value is None


# ----------------------------------------------------------------------------------------------
# value()
# ----------------------------------------------------------------------------------------------


def _registry(*entries) -> dict:
    return {entry.name: entry for entry in entries}


def test_only_plain_values_are_returned_by_value():
    sourced = _registry(
        _value(name="plain"),
        _value(name="bounded", qualifier="<"),
        _value(name="unknown", value=None, quote="", note="printed only in a figure"),
        _value(name="overridden", effective="overridden", override_locator="a/b.py:3"),
        _value(name="default_only", effective="default only"),
        _value(name="in_effect", effective="in effect"),
        _value(name="grouped", conflict_group="g"),
    )
    assert reg.value("plain", sourced, {}) == -0.7525
    assert reg.value("in_effect", sourced, {}) == -0.7525
    for name in ("bounded", "unknown", "overridden", "default_only", "grouped"):
        with pytest.raises(ValueError, match=name):
            reg.value(name, sourced, {})
    with pytest.raises(KeyError):
        reg.value("nosuch", sourced, {})


def test_value_reads_the_committed_registry_by_default(monkeypatch):
    monkeypatch.setitem(reg.SOURCED, "plain", _value(name="plain"))
    assert reg.value("plain") == -0.7525
    with pytest.raises(KeyError):
        reg.value("nosuch")


def test_a_resolved_conflict_returns_only_the_chosen_member():
    sourced = _registry(
        _value(name="first", conflict_group="g"),
        _value(name="second", conflict_group="g", value=-0.75, quote="-0.75 furlong"),
    )
    resolutions = {"g": {"chosen": "first", "because": "some_finding"}}
    assert reg.value("first", sourced, resolutions) == -0.7525
    with pytest.raises(ValueError, match="first"):
        reg.value("second", sourced, resolutions)


# ----------------------------------------------------------------------------------------------
# The registry check on a synthetic manifest and inventory
# ----------------------------------------------------------------------------------------------


def _file(name: str) -> dict:
    return {
        "name": name,
        "bytes": 1,
        "sha256": "0" * 64,
        "publisher_checksum": "",
        "checksum_note": "synthetic",
        "url": "https://example.invalid/" + name,
    }


def _source_record(source_id: str, kind: str, files: list[str]) -> dict:
    return {
        "id": source_id,
        "kind": kind,
        "citation": "synthetic",
        "doi": "" if kind == "git" else "10.0000/synthetic",
        "licence": "none stated",
        "landing_url": "https://example.invalid/landing",
        "retrieved": "2026-12-08",
        "files": [_file(name) for name in files],
        "commit": COMMIT if kind == "git" else "",
        "note": "",
    }


def _manifest(extra: list[dict] | None = None) -> sources.Manifest:
    records = [
        _source_record("demo_paper", "paper", ["main.pdf"]),
        _source_record("demo_data", "dataset", ["data.zip", "main.h5", "readme.txt"]),
        _source_record("demo_code", "git", []),
        *(extra or []),
    ]
    document = {"schema": 1, "sources": records, "not_obtained": []}
    return sources.parse_sources(json.dumps(document))


def _described(kind: str, *node_paths: str) -> dict:
    nodes = [
        {"path": path, "node": "text" if kind == "text" else "dataset"}
        for path in node_paths
    ]
    return {"kind": kind, "nodes": nodes, "structure": inv.structure_signature(nodes)}


def _inventories() -> dict:
    return {
        "demo_data": {
            "schema": 1,
            "tool": inv.TOOL,
            "source_id": "demo_data",
            "files": [
                {
                    "name": "data.zip",
                    "kind": "zip",
                    "members": [
                        {"path": "README.txt", **_described("text", "/")},
                        {"path": "runs/a.mat", **_described("mat5", "/a")},
                    ],
                },
                {"name": "main.h5", **_described("hdf5", "/", "/g", "/g/x")},
                {"name": "readme.txt", **_described("text", "/")},
            ],
        },
        "demo_paper": {
            "schema": 1,
            "tool": inv.TOOL,
            "source_id": "demo_paper",
            "files": [{"name": "main.pdf", "kind": "pdf"}],
        },
        "demo_code": {
            "schema": 1,
            "tool": inv.TOOL,
            "source_id": "demo_code",
            "files": [],
        },
    }


def _species(data_source: str = "demo_data", /, **changes) -> DocumentStatement:
    base = {
        "name": f"{data_source}_species",
        "source_id": "demo_paper",
        "file": "main.pdf",
        "question": "Which species does the data of this source come from?",
        "options": ("D. hydei", "D. melanogaster", "not stated"),
        "reading": "D. hydei",
        "locator": "Methods, the sentence beginning 'Flies were'",
        "quote": "Flies were of the species named in the title of this synthetic paper",
    }
    base.update(changes)
    return DocumentStatement(**base)


def _check(
    sourced=(), field_units=(), statements=None, manifest=None, **kwargs
) -> list[str]:
    statements = [_species()] if statements is None else statements
    return reg.registry_problems(
        _registry(*sourced) if not isinstance(sourced, dict) else sourced,
        _registry(*field_units) if not isinstance(field_units, dict) else field_units,
        _registry(*statements) if not isinstance(statements, dict) else statements,
        manifest or _manifest(),
        _inventories(),
        kwargs.pop("findings", [{"id": "some_finding"}]),
        **kwargs,
    )


def _code(**changes) -> FlyValue:
    base = {
        "name": "demo_code_value",
        "source_id": "demo_code",
        "locator": "a/model.xml:3",
        "effective": "in effect",
        "subject": "model",
        "condition": "simulation setting",
    }
    base.update(changes)
    return _value(**base)


def test_an_implied_unit_names_its_file():
    for unit_file in ("", "  "):
        with pytest.raises(ValueError, match="field 'unit_file'"):
            _implied(unit_file=unit_file)
    with pytest.raises(ValueError, match="field 'unit_member'"):
        _implied(unit_member=3)


def test_a_value_s_file_must_be_a_file_of_its_source():
    assert _check([_value(file="main.pdf")]) == []
    problems = _check([_value(file="other.pdf")])
    assert problems == [
        "entry demo_value: file 'other.pdf' is not a file of source 'demo_paper'"
    ]
    # A git entry's file is the path its locator names.
    problems = _check([_code(file="a/other.xml")])
    assert problems == [
        "entry demo_code_value: the locator's path 'a/model.xml' is not its file "
        "'a/other.xml'"
    ]
    # An archive needs a member, and the member must be in it.
    zipped = dict(source_id="demo_data", file="data.zip", locator="the group /g")
    assert _check([_value(**zipped, member="runs/a.mat")]) == []
    problems = _check([_value(**zipped)])
    assert problems == [
        "entry demo_value: file 'data.zip' is an archive, so a member is needed"
    ]
    problems = _check([_value(**zipped, member="nosuch.h5")])
    assert problems == ["entry demo_value: 'nosuch.h5' is not a member of 'data.zip'"]
    problems = _check([_value(file="main.pdf", member="runs/a.mat")])
    assert problems == [
        "entry demo_value: a member is given but file 'main.pdf' is not an archive"
    ]
    # A git source holds no archives.
    problems = _check([_code(member="stray.h5")])
    assert problems == [
        "entry demo_code_value: a member is given but file 'a/model.xml' is not an archive"
    ]
    # In a text file the locator is a line.
    text = dict(source_id="demo_data", file="readme.txt")
    assert _check([_value(**text, locator="line 3")]) == []
    problems = _check([_value(**text, locator="the second paragraph")])
    assert problems == [
        "entry demo_value: a locator in a text file must be 'line <n>', got "
        "'the second paragraph'"
    ]


def test_a_value_s_unit_file_must_be_a_file_of_its_unit_source():
    assert _check([_implied(unit_file="main.pdf")]) == []
    problems = _check([_implied(unit_file="other.pdf")])
    assert problems == [
        "entry demo_density#unit: unit_file 'other.pdf' is not a file of source "
        "'demo_paper'"
    ]
    problems = _check(
        [
            _implied(
                unit_source_id="demo_code",
                unit_locator="a/model.xml:1",
                unit_quote="<mujoco>",
                unit_file="a/other.xml",
            )
        ]
    )
    assert problems == [
        "entry demo_density#unit: the locator's path 'a/model.xml' is not its unit_file "
        "'a/other.xml'"
    ]
    in_git = dict(
        unit_source_id="demo_code", unit_locator="a/model.xml:1", unit_quote="<mujoco>"
    )
    problems = _check([_implied(**in_git, unit_member="stray.h5")])
    assert problems == [
        "entry demo_density#unit: a member is given but unit_file 'a/model.xml' is not an "
        "archive"
    ]
    # An archive needs a member for the unit too, and the member must be in it.
    zipped = dict(
        unit_source_id="demo_data", unit_file="data.zip", unit_locator="the group /a"
    )
    assert _check([_implied(**zipped, unit_member="runs/a.mat")]) == []
    assert _check([_implied(**zipped)]) == [
        "entry demo_density#unit: unit_file 'data.zip' is an archive, so a member is "
        "needed"
    ]
    assert _check([_implied(**zipped, unit_member="nosuch.mat")]) == [
        "entry demo_density#unit: 'nosuch.mat' is not a member of 'data.zip'"
    ]


def test_a_statement_in_a_git_source_names_no_member():
    problems = _check(statements=[_species(), _code_statement(member="stray.h5")])
    assert problems == [
        "statement demo_code_statement: a member is given but file 'a/model.xml' is not "
        "an archive"
    ]
    # A statement read as not stated cites no line, but its member is still refused.
    unstated = _code_statement(
        reading="not stated", quote="", locator="a/model.xml", member="stray.h5"
    )
    assert _check(statements=[_species(), unstated]) == problems


def test_a_value_s_file_is_checked_against_its_prompt():
    entry = _value()
    reads = _reads_for(entry)
    assert _read_problems(entry, reads) == []
    reads["demo_paper"]["demo_value"]["prompt"]["file"] = "other.pdf"
    assert _read_problems(entry, reads) == [
        "entry demo_value: its prompt's file is not the entry's"
    ]
    implied = _implied()
    reads = _implied_reads(implied, ["widget", "furlong"])
    assert _read_problems(implied, reads) == []
    reads["demo_paper"]["demo_density#unit"]["prompt"]["file"] = "other.pdf"
    assert _read_problems(implied, reads) == [
        "entry demo_density#unit: its prompt's file is not the entry's"
    ]


def test_a_consistent_registry_reports_nothing():
    assert _check([_value(), _code(), _implied()]) == []


def test_conflict_groups_and_resolutions_are_well_formed():
    lone = [_value(name="lone", conflict_group="solo")]
    problems = _check(lone)
    assert (
        len(problems) == 1 and "solo" in problems[0] and "fewer than two" in problems[0]
    )

    equal = [
        _value(name="a", conflict_group="same"),
        _value(name="b", conflict_group="same"),
    ]
    problems = _check(equal)
    assert len(problems) == 1 and "same" in problems[0] and "equal" in problems[0]

    pair = [
        _value(name="a", conflict_group="g"),
        _value(name="b", conflict_group="g", value=-0.75, quote="-0.75 furlong"),
    ]
    assert (
        _check(pair, resolutions={"g": {"chosen": "a", "because": "some_finding"}})
        == []
    )
    assert _check(pair, resolutions={"g": {"chosen": "a", "because": "b"}}) == []
    # Equal values in different units are not "equal values and units".
    units = [
        _value(name="a", conflict_group="g"),
        _value(name="b", conflict_group="g", unit="mm", quote="-0.7525 mm"),
    ]
    assert _check(units) == []

    problems = _check(
        pair, resolutions={"nosuch": {"chosen": "a", "because": "some_finding"}}
    )
    assert len(problems) == 1 and "nosuch" in problems[0]
    problems = _check(
        [*pair, _value(name="c")],
        resolutions={"g": {"chosen": "c", "because": "some_finding"}},
    )
    assert len(problems) == 1 and "chosen" in problems[0]
    problems = _check(
        pair, resolutions={"g": {"chosen": "a", "because": "nothing_at_all"}}
    )
    assert len(problems) == 1 and "because" in problems[0]


def _part(name: str, value: float, text: str) -> FlyValue:
    return _value(name=name, value=value, quote=f"{text} furlong")


def test_printed_parts_sum_to_their_printed_total():
    total = _part("total", -37.5, "-37.5")
    totals = {"total": ("part_a", "part_b")}
    exact = [
        total,
        _part("part_a", -20.25, "-20.25"),
        _part("part_b", -17.25, "-17.25"),
    ]
    assert _check(exact, totals=totals) == []
    rounded = [total, _part("part_a", -20.3, "-20.3"), _part("part_b", -17.3, "-17.3")]
    assert _check(rounded, totals=totals) == []
    wrong = [
        total,
        _part("part_a", -20.25, "-20.25"),
        _part("part_b", -16.25, "-16.25"),
    ]
    problems = _check(wrong, totals=totals)
    assert len(problems) == 1 and "total" in problems[0] and "sum" in problems[0]
    # Rounding allows half a unit in each last printed place, no more.
    near = [total, _part("part_a", -20.3, "-20.3"), _part("part_b", -17.4, "-17.4")]
    assert len(_check(near, totals=totals)) == 1
    missing = _check([total, _part("part_a", -20.25, "-20.25")], totals=totals)
    assert len(missing) == 1 and "part_b" in missing[0]


def test_the_registry_agrees_with_the_manifest_and_its_own_keys():
    problems = _check([_value(source_id="nosuch")])
    assert len(problems) == 1 and "source_id" in problems[0] and "nosuch" in problems[0]

    problems = _check([_implied(unit_source_id="nosuch")])
    assert len(problems) == 1 and "unit_source_id" in problems[0]

    problems = _check([_code(effective="not applicable")])
    assert len(problems) == 1 and "effective" in problems[0] and "git" in problems[0]

    problems = _check([_value(effective="in effect")])
    assert len(problems) == 1 and "effective" in problems[0]

    problems = _check({"other_key": _value()})
    assert len(problems) == 1 and "key" in problems[0] and "demo_value" in problems[0]

    statement = _species(name="demo_value")
    problems = _check([_value()], statements=[_species(), statement])
    assert (
        len(problems) == 1
        and "demo_value" in problems[0]
        and "more than one" in problems[0]
    )


def test_the_committed_registry_passes():
    findings_path = reg.REPO_DATA_DIR / "findings.json"
    findings = (
        json.loads(findings_path.read_text(encoding="utf-8"))["findings"]
        if findings_path.is_file()
        else []
    )
    problems = reg.registry_problems(
        reg.SOURCED,
        reg.FIELD_UNITS,
        reg.STATEMENTS,
        sources.load_sources(),
        inv.load_inventories(),
        findings,
        reg.TOTALS,
        reg.CONFLICT_RESOLUTIONS,
    )
    assert problems == []
    names = [*reg.SOURCED, *reg.FIELD_UNITS, *reg.STATEMENTS]
    assert set(names) == REQUIRED_NAMES and len(names) == len(set(names))
    # The tables are keyed from their entry lists: nothing was dropped on the way.
    assert len(reg.SOURCED) == len(reg._SOURCED)
    assert len(reg.STATEMENTS) == len(reg._STATEMENTS)


def test_a_name_entered_twice_is_refused():
    first = next(iter(reg.SOURCED.values()))
    assert reg.by_name([first]) == {first.name: first}
    with pytest.raises(ValueError, match=f"{first.name} is entered more than once"):
        reg.by_name([first, first])


# ----------------------------------------------------------------------------------------------
# Second reads
# ----------------------------------------------------------------------------------------------


def _value_prompt(entry: FlyValue, **changes) -> dict:
    prompt = {
        "name": entry.name,
        "description": "the made-up quantity of the synthetic sample",
        "file": entry.file,
        "locator": entry.locator,
    }
    prompt.update(changes)
    return prompt


def _value_answer(entry: FlyValue, **changes) -> dict:
    if entry.value_high is None:
        value_text = repr(entry.value)
    else:
        value_text = f"{entry.value!r} to {entry.value_high!r}"
    answer = {
        "value_text": value_text,
        "unit": entry.unit if entry.unit_basis == "printed" else "",
        "qualifier": entry.qualifier,
        # A convention is read where the unit is printed: with the value, or in the unit read.
        "convention": entry.convention if entry.unit_basis == "printed" else "",
        "side": entry.side,
        "spread": entry.spread,
        "spread_kind": entry.spread_kind,
        "n": entry.n,
        "n_of": entry.n_of,
        "quote": entry.quote,
    }
    if entry.element is not None:
        answer["position"] = entry.element - entry.list_start
        answer["list_length"] = entry.of_length
    answer.update(changes)
    return answer


def _reads_for(entry: FlyValue, answer=None, **changes) -> dict:
    answer = _value_answer(entry, **changes) if answer is None else answer
    return {
        entry.source_id: {
            entry.name: {"prompt": _value_prompt(entry), "answer": answer}
        }
    }


def _read_problems(entry: FlyValue, reads: dict) -> list[str]:
    return reg.second_read_problems({entry.name: entry}, {}, {}, reads)


def test_an_agreeing_read_reports_nothing():
    for entry in (
        _value(),
        _rate(),
        _angle(),
        _robot(),
        _value(
            spread=0.125,
            spread_kind="sd",
            n=3,
            n_of="animals",
            quote="-0.7525 ± 0.125 furlong",
        ),
    ):
        assert _read_problems(entry, _reads_for(entry)) == []
    bounds = _value(
        value=-3.5,
        value_high=-2.5,
        qualifier="range",
        quote="from -3.5 to -2.5 furlong",
    )
    assert _read_problems(bounds, _reads_for(bounds)) == []


def test_a_disagreeing_value_is_reported():
    entry = _value()
    for value_text in ("-0.7526", "Table 2: -0.7525", "", "-0.7525 or -0.75"):
        problems = _read_problems(entry, _reads_for(entry, value_text=value_text))
        assert (
            len(problems) == 1
            and "demo_value" in problems[0]
            and "value_text" in problems[0]
        )
    problems = _read_problems(entry, _reads_for(entry, answer=reg.NO_NUMBER))
    assert len(problems) == 1 and "demo_value" in problems[0]
    bounds = _value(
        value=-3.5,
        value_high=-2.5,
        qualifier="range",
        quote="from -3.5 to -2.5 furlong",
    )
    assert len(_read_problems(bounds, _reads_for(bounds, value_text="-3.5"))) == 1
    # The read's quote must hold the value too.
    problems = _read_problems(entry, _reads_for(entry, quote="length -0.7526 furlong"))
    assert len(problems) == 1 and "quote" in problems[0]


def test_a_different_unit_is_reported():
    milliseconds = _value(
        name="demo_time", quantity="made_up_time", unit="ms", quote="-0.7525 ms"
    )
    problems = _read_problems(milliseconds, _reads_for(milliseconds, unit="s"))
    assert len(problems) == 1 and "demo_time" in problems[0] and "unit" in problems[0]
    rate = _rate()
    problems = _read_problems(rate, _reads_for(rate, unit="rad/s"))
    assert len(problems) == 1 and "demo_rate" in problems[0] and "unit" in problems[0]
    angle = _angle()
    assert _read_problems(angle, _reads_for(angle, unit="deg")) == []
    assert _read_problems(rate, _reads_for(rate, unit="hertz")) == []
    assert len(_read_problems(angle, _reads_for(angle, unit="rad"))) == 1


FULL = {
    "spread": 0.125,
    "spread_kind": "sd",
    "n": 3,
    "n_of": "animals",
    "quote": "-0.7525 ± 0.125 furlong",
}

READ_DIFFERENTLY = [
    ("qualifier", lambda: _value(qualifier="<"), {"qualifier": "="}),
    ("convention", lambda: _angle(), {"convention": "half-amplitude"}),
    ("side", lambda: _robot(), {"side": "animal"}),
    ("spread_kind", lambda: _value(**FULL), {"spread_kind": "sem"}),
    ("spread", lambda: _value(**FULL), {"spread": 0.25}),
    ("spread", lambda: _value(**FULL), {"spread": None}),
    ("n_of", lambda: _value(**FULL), {"n_of": "wingbeats"}),
    ("n", lambda: _value(**FULL), {"n": 4}),
    ("n", lambda: _value(**FULL), {"n": None}),
]


@pytest.mark.parametrize(
    ("field", "build", "change"),
    READ_DIFFERENTLY,
    ids=[f"{field}-{index}" for index, (field, _, _) in enumerate(READ_DIFFERENTLY)],
)
def test_other_fields_read_differently_are_reported(field, build, change):
    entry = build()
    assert _read_problems(entry, _reads_for(entry)) == []
    problems = _read_problems(entry, _reads_for(entry, **change))
    assert len(problems) == 1 and f"read's {field} differs" in problems[0]


def test_side_is_compared_only_for_robot_entries():
    entry = _value()
    assert _read_problems(entry, _reads_for(entry, side="animal")) == []


def test_a_count_in_a_read_is_an_integer():
    entry = _value(n=1, n_of="animals")
    assert _read_problems(entry, _reads_for(entry)) == []
    for value in (1.0, True, "1"):
        problems = _read_problems(entry, _reads_for(entry, n=value))
        assert len(problems) == 1 and "read's n differs" in problems[0], value
    spread = _value(spread=0.5, spread_kind="sd")
    assert _read_problems(spread, _reads_for(spread, spread=0.5)) == []
    assert len(_read_problems(spread, _reads_for(spread, spread=True))) == 1


def test_a_list_element_is_read_by_its_list_and_position():
    entry = _value(
        value=-12.125,
        quote='<x a="3" v="0 0 -12.125"/>',
        element=3,
        list_start=1,
        of_length=3,
    )
    good = {"quote": 'v="0 0 -12.125"', "position": 2, "list_length": 3}
    assert _read_problems(entry, _reads_for(entry, **good)) == []
    problems = _read_problems(entry, _reads_for(entry, **{**good, "position": 1}))
    assert len(problems) == 1 and "position" in problems[0]
    problems = _read_problems(entry, _reads_for(entry, **{**good, "list_length": 2}))
    assert len(problems) == 1 and "list_length" in problems[0]
    # A position or a length is an integer, not a float or a bool that equals it.
    for field, value in (("position", 2.0), ("list_length", 3.0), ("list_length", "3")):
        problems = _read_problems(entry, _reads_for(entry, **{**good, field: value}))
        assert len(problems) == 1 and field in problems[0], (field, value)
    short = {"quote": 'v="0 -12.125"', "position": 1, "list_length": 2}
    problems = _read_problems(entry, _reads_for(entry, **short))
    assert len(problems) == 3 and all("demo_value" in p for p in problems)
    # A list element's read must carry position and list_length.
    answer = _value_answer(entry)
    del answer["position"]
    assert len(_read_problems(entry, _reads_for(entry, answer=answer))) == 1


def _unit_read(
    entry: FlyValue,
    stated: list[str],
    quote: str | None = None,
    convention: str | None = None,
) -> dict:
    return {
        "prompt": {
            "name": entry.name,
            "file": entry.unit_file,
            "locator": entry.unit_locator,
        },
        "answer": {
            "units_stated": stated,
            "convention": entry.convention if convention is None else convention,
            "quote": entry.unit_quote if quote is None else quote,
        },
    }


def _implied_reads(
    entry: FlyValue, stated: list[str] | None, quote=None, **changes
) -> dict:
    reads = _reads_for(entry, **changes)
    if stated is not None:
        reads.setdefault(entry.unit_source_id, {})[f"{entry.name}#unit"] = _unit_read(
            entry, stated, quote
        )
    return reads


@pytest.mark.parametrize(
    "unit", ["widget/furlong^3", "widget·furlong^-3", "widget furlong^-3"]
)
def test_an_implied_unit_is_read_at_its_own_locator(unit):
    entry = _implied(unit=unit)
    assert _read_problems(entry, _implied_reads(entry, ["widget", "furlong"])) == []
    assert _read_problems(entry, _implied_reads(entry, ["widgets", "furlong"])) == []
    assert (
        _read_problems(entry, _implied_reads(entry, ["furlong", "widget", "s"])) == []
    )


def test_a_named_unit_system_states_its_base_units(monkeypatch):
    monkeypatch.setitem(reg.UNIT_SYSTEMS, "WF", ("widget", "furlong"))
    entry = _implied()
    assert _read_problems(entry, _implied_reads(entry, ["WF"])) == []
    assert _read_problems(entry, _implied_reads(entry, ["wf"])) == []
    assert _read_problems(entry, _implied_reads(entry, ["XY"])) != []
    # Only an implied unit may be read from a system's name.
    documented = _implied(unit_basis="documented elsewhere")
    assert _read_problems(documented, _implied_reads(documented, ["WF"])) != []


def test_the_real_unit_systems():
    assert reg.UNIT_SYSTEMS["CGS"] == ("cm", "g", "s")
    assert reg.UNIT_SYSTEMS["SI"] == reg.UNIT_SYSTEMS["MKS"] == ("m", "kg", "s")


@pytest.mark.parametrize(
    ("spelling", "canonical"),
    [
        ("m²s⁻¹", "m^2/s"),
        ("kgm⁻³", "kg/m^3"),
        ("frames-per-second", "fps"),
        ("centimeter", "cm"),
        ("centimetres", "cm"),
        ("cm/s²", "cm/s^2"),
        ("cm s^-2", "cm/s^2"),
        ("poise", "g/(cm s)"),
        ("g cm^-1 s^-1", "g/(cm s)"),
        ("10⁻⁶m²s⁻¹", "cSt"),
        ("10^-6 m^2/s", "cSt"),
    ],
)
def test_printed_spellings_of_real_units(spelling, canonical):
    assert reg.normalise_unit(spelling) == canonical
    assert reg.UNIT_ALIASES[spelling].dimension == reg.UNIT_ALIASES[canonical].dimension


def test_an_implied_unit_with_a_digit_in_it():
    entry = _implied(quantity="made_up_per_length", unit="1/furlong")
    assert reg.base_units("1/furlong") == ["furlong"]
    assert _read_problems(entry, _implied_reads(entry, ["widget", "furlong"])) == []


def test_an_implied_unit_read_that_disagrees_is_reported():
    entry = _implied()
    problems = _read_problems(entry, _implied_reads(entry, ["widget"]))
    assert (
        len(problems) == 1
        and "demo_density#unit" in problems[0]
        and "furlong" in problems[0]
    )
    other_quote = (
        "a sentence that shares no long run of words with the unit quote at all"
    )
    problems = _read_problems(
        entry, _implied_reads(entry, ["widget", "furlong"], other_quote)
    )
    assert len(problems) == 1 and "quote" in problems[0]
    problems = _read_problems(entry, _implied_reads(entry, None))
    assert len(problems) == 1 and "demo_density#unit" in problems[0]
    problems = _read_problems(
        entry, _implied_reads(entry, ["widget", "furlong"], unit="widget")
    )
    assert len(problems) == 1 and "unit" in problems[0]


def test_a_unit_documented_elsewhere_is_read_as_exactly_that_unit():
    entry = _value(
        name="demo_doc",
        unit_basis="documented elsewhere",
        unit_source_id="demo_data",
        unit_locator="line 3",
        unit_quote="lengths are in furlong",
        quote="-0.7525",
    )
    assert _read_problems(entry, _implied_reads(entry, ["furlong"])) == []
    for stated in (["widget"], ["furlong", "widget"], []):
        problems = _read_problems(entry, _implied_reads(entry, stated))
        assert len(problems) == 1 and "demo_doc#unit" in problems[0]
    # A short unit quote must be read back whole.
    problems = _read_problems(
        entry, _implied_reads(entry, ["furlong"], "lengths are in widget")
    )
    assert len(problems) == 1 and "quote" in problems[0]


def _rate_documented_elsewhere() -> FlyValue:
    return _rate(
        unit_basis="documented elsewhere",
        unit_source_id="demo_data",
        unit_locator="line 3",
        unit_quote="rates are in Hz",
        quote="rate = -317.25",
    )


def test_a_convention_away_from_its_value_is_read_with_its_unit():
    entry = _rate_documented_elsewhere()
    reads = _implied_reads(entry, ["Hz"])
    assert reads["demo_paper"]["demo_rate"]["answer"]["convention"] == ""
    assert _read_problems(entry, reads) == []
    # The value's own spot prints no unit, so its read gives no convention.
    problems = _read_problems(
        entry, _implied_reads(entry, ["Hz"], convention="cycles per second")
    )
    assert len(problems) == 1 and "demo_rate:" in problems[0]
    assert "convention" in problems[0]
    # The unit read gives the entry's convention.
    for wrong in ("angular", ""):
        reads = _implied_reads(entry, ["Hz"])
        reads["demo_data"]["demo_rate#unit"] = _unit_read(
            entry, ["Hz"], convention=wrong
        )
        problems = _read_problems(entry, reads)
        assert len(problems) == 1 and "demo_rate#unit" in problems[0], wrong
        assert "convention" in problems[0]
    # A unit read answers with exactly units_stated, convention and quote.
    reads = _implied_reads(entry, ["Hz"])
    del reads["demo_data"]["demo_rate#unit"]["answer"]["convention"]
    problems = _read_problems(entry, reads)
    assert len(problems) == 1 and "convention" in problems[0]


def test_quotes_are_compared_after_whitespace_and_hyphenation():
    entry = _implied(
        unit_quote="All quantities in this file are given in widget and furlong units"
    )
    wrapped = "page header. All  quantities in this file are giv-\nen in widget and\nfurlong units, as usual"
    assert (
        _read_problems(entry, _implied_reads(entry, ["widget", "furlong"], wrapped))
        == []
    )


def test_an_unknown_value_must_be_read_as_unknown():
    entry = _value(
        value=None, quote="", note="the source prints the value only in a figure"
    )
    assert _read_problems(entry, _reads_for(entry, answer=reg.NO_NUMBER)) == []
    numbered = _value_answer(_value())
    problems = _read_problems(entry, _reads_for(entry, answer=numbered))
    assert len(problems) == 1 and "demo_value" in problems[0]


def test_every_entry_has_exactly_one_read():
    entry = _value()
    problems = _read_problems(entry, {})
    assert (
        len(problems) == 1
        and "demo_value" in problems[0]
        and "no recorded" in problems[0]
    )
    reads = _reads_for(entry)
    reads["demo_paper"]["orphan"] = reads["demo_paper"]["demo_value"]
    problems = _read_problems(entry, reads)
    assert len(problems) == 1 and "orphan" in problems[0] and "no entry" in problems[0]
    # A read filed under another source is not this entry's read.
    misfiled = {"demo_data": _reads_for(entry)["demo_paper"]}
    problems = _read_problems(entry, misfiled)
    assert len(problems) == 2


def test_a_prompt_holds_only_what_the_reader_may_be_given():
    entry = _value()
    reads = _reads_for(entry)
    reads["demo_paper"]["demo_value"]["prompt"]["value"] = -0.7525
    problems = _read_problems(entry, reads)
    assert len(problems) == 1 and "prompt" in problems[0]
    reads = _reads_for(entry)
    reads["demo_paper"]["demo_value"]["prompt"]["locator"] = "Table 9"
    problems = _read_problems(entry, reads)
    assert len(problems) == 1 and "locator" in problems[0]


def test_the_prompt_texts_give_only_the_prompt_fields():
    entry = _rate()
    text = reg.render_value_prompt(_value_prompt(entry))
    for given in (entry.name, "the made-up quantity", "main.pdf", entry.locator):
        assert given in text
    assert "-317.25" not in text and reg.NO_NUMBER in text
    unit_text = reg.render_unit_prompt(
        {"name": "a", "file": "main.pdf", "locator": "line 3"}
    )
    assert "units_stated" in unit_text and "line 3" in unit_text
    # The unit read carries the convention; the value read only where the unit is printed.
    assert "convention" in unit_text and "cycles per second" in unit_text
    for wording in (
        "printed directly after the number",
        "empty when no unit is printed directly after the number",
        "several numbers of one attribute printed together",
        "is not a list",
    ):
        assert wording in text, wording
    field_text = reg.render_field_unit_prompt(
        {
            "name": "a",
            "description": "the time column",
            "file": "data.zip",
            "member": "README.txt",
            "locator": "line 3",
        }
    )
    assert "README.txt" in field_text and "the time column" in field_text
    statement_text = reg.render_statement_prompt(
        {
            "name": "a",
            "question": "Which?",
            "options": ["this", "not stated"],
            "file": "main.pdf",
            "member": "",
            "locator": "Methods",
        }
    )
    assert "this; not stated" in statement_text and "Which?" in statement_text


def test_second_reads_are_loaded_from_their_files(tmp_path):
    assert reg.load_second_reads(tmp_path / "absent") == {}
    with pytest.raises(FileNotFoundError, match="examples/fly_data") as caught:
        reg.load_second_reads(tmp_path / "no_records" / "second_reads")
    assert "no_records" in str(caught.value)
    entry = _value()
    document = {
        "schema": 1,
        "source_id": "demo_paper",
        "reads": _reads_for(entry)["demo_paper"],
    }
    (tmp_path / "demo_paper.json").write_text(json.dumps(document), encoding="utf-8")
    reads = reg.load_second_reads(tmp_path)
    assert _read_problems(entry, reads) == []
    assert reg.SECOND_READS_DIR == reg.REPO_DATA_DIR / "second_reads"


@pytest.mark.parametrize(
    ("change", "named"),
    [
        (lambda d: d.update(schema=2), "schema"),
        (lambda d: d.update(source_id="other"), "source_id"),
        (lambda d: d.update(extra=1), "keys"),
        (lambda d: d.update(reads=[]), "reads"),
        (lambda d: d["reads"].update(x={"prompt": {}}), "prompt and answer"),
        (lambda d: d["reads"].update(x={"prompt": "text", "answer": {}}), "prompt"),
    ],
)
def test_a_malformed_second_reads_file_is_refused(change, named):
    document = {"schema": 1, "source_id": "demo_paper", "reads": {}}
    change(document)
    with pytest.raises(ValueError, match=named):
        reg.parse_second_reads(json.dumps(document), "demo_paper")
    with pytest.raises(ValueError, match="duplicate key"):
        reg.parse_second_reads(
            '{"schema": 1, "schema": 1, "source_id": "a", "reads": {}}', "a"
        )


def test_the_committed_reads_agree():
    problems = reg.second_read_problems(
        reg.SOURCED, reg.FIELD_UNITS, reg.STATEMENTS, reg.load_second_reads()
    )
    assert problems == []


# ----------------------------------------------------------------------------------------------
# Code-sourced values cite the line in effect
# ----------------------------------------------------------------------------------------------

SHORT_LINE = '<option timestep="-0.00037"/>'
LONG_LINE = "x = [" + ", ".join(f"-{n}.5" for n in range(60)) + "]"
CLONE_TEXT = f"<mujoco>\n  {SHORT_LINE}  \n{LONG_LINE}\n</mujoco>\n"


def _git_version() -> tuple[int, int]:
    output = subprocess.run(
        ["git", "version"], capture_output=True, text=True, check=True
    ).stdout
    major, minor = re.search(r"(\d+)\.(\d+)", output).groups()
    return int(major), int(minor)


# read_blob passes --no-lazy-fetch, which git learned in 2.45: an older git refuses every read,
# so the tests that read a real clone are skipped there; the refusal itself is tested with a
# stand-in git.
needs_reading_git = pytest.mark.skipif(
    _git_version() < (2, 45), reason="reading a clone needs git 2.45 or later"
)


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


@pytest.fixture
def clone(tmp_path):
    repo = tmp_path / "root" / "demo_code"
    (repo / "a").mkdir(parents=True)
    (repo / "a" / "model.xml").write_text(CLONE_TEXT, encoding="utf-8", newline="\n")
    _git(repo, "init", "-q")
    _git(repo, "add", "a/model.xml")
    _git(repo, "commit", "-q", "-m", "one")
    commit = _git(repo, "rev-parse", "HEAD")
    # The work tree moves on; the check reads the commit, not the work tree.
    (repo / "a" / "model.xml").write_text("changed\n", encoding="utf-8")
    return repo, commit


@needs_reading_git
def test_a_code_quote_that_is_not_its_line_fails(clone):
    repo, commit = clone
    assert len(LONG_LINE) > 300
    quotes = [
        ("short exact", "a/model.xml:2", SHORT_LINE),
        ("short part", "a/model.xml:2", SHORT_LINE[:-3]),
        ("not in long", "a/model.xml:3", "y = [1, 2, 3]"),
        ("long part", "a/model.xml:3", LONG_LINE[20:260]),
        ("wrong line", "a/model.xml:1", SHORT_LINE),
        ("past the end", "a/model.xml:99", SHORT_LINE),
        ("line zero", "a/model.xml:0", "</mujoco>"),
        ("last line", "a/model.xml:4", "</mujoco>"),
        ("no such file", "b/model.xml:2", SHORT_LINE),
        ("not a locator", "a/model.xml, line 2", SHORT_LINE),
        ("empty long part", "a/model.xml:3", ""),
    ]
    problems = reg.code_quote_problems(repo, commit, quotes)
    reported = sorted(problem.split(":")[0] for problem in problems)
    assert reported == sorted(
        [
            "short part",
            "not in long",
            "wrong line",
            "past the end",
            "line zero",
            "no such file",
            "not a locator",
        ]
        + ["empty long part"]
    )
    assert len(LONG_LINE[20:260]) == 240


def _without_outer_git_config(monkeypatch, tmp_path) -> None:
    # A runner's system or global configuration may already trust every directory
    # (`safe.directory=*`); the tests below are about this read's own options only.
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    # Configuration can also come from the environment.
    for name in ("GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT"):
        monkeypatch.delenv(name, raising=False)


@needs_reading_git
def test_a_clone_owned_by_another_account_is_still_read(clone, monkeypatch, tmp_path):
    # Clones on a lab share belong to another account, and git refuses them as of
    # "dubious ownership" when it finds the repository itself; the read names it outright.
    repo, commit = clone
    _without_outer_git_config(monkeypatch, tmp_path)
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    with pytest.raises(subprocess.CalledProcessError):
        _git(repo, "show", f"{commit}:a/model.xml")
    # A relative clone path still reads: git is given the clone's .git resolved.
    monkeypatch.chdir(repo.parent)
    quotes = [("short exact", "a/model.xml:2", SHORT_LINE)]
    assert reg.code_quote_problems(Path(repo.name), commit, quotes) == []


@needs_reading_git
def test_a_clone_configured_to_fetch_through_a_command_runs_nothing(clone, tmp_path):
    # The read trusts the clone's own configuration. A partial clone whose promisor remote names
    # an upload-pack command would run it to fetch an object the clone lacks.
    repo, commit = clone
    marker = tmp_path / "marker"
    script = tmp_path / "fetch.sh"
    script.write_text(
        f'#!/bin/sh\necho ran > "{marker.as_posix()}"\nexit 1\n', encoding="utf-8"
    )
    _git(repo, "config", "extensions.partialClone", "origin")
    _git(repo, "config", "remote.origin.url", (tmp_path / "nowhere").resolve().as_uri())
    _git(repo, "config", "remote.origin.promisor", "true")
    _git(repo, "config", "remote.origin.uploadpack", f"sh {script.as_posix()}")
    # The clone may also allow the transport itself, which overrides a general protocol.allow.
    _git(repo, "config", "protocol.file.allow", "always")
    missing = "1" * 40
    quotes = [("short exact", "a/model.xml:2", SHORT_LINE)]
    # Positive control: plain git does run the command for the missing commit.
    subprocess.run(
        ["git", "show", f"{missing}:a/model.xml"],
        cwd=repo,
        capture_output=True,
        check=False,
    )
    assert marker.exists()
    marker.unlink()
    assert reg.code_quote_problems(repo, missing, quotes) != []
    assert not marker.exists()
    # The commit the clone does hold is still read.
    assert reg.code_quote_problems(repo, commit, quotes) == []


@needs_reading_git
def test_a_clone_cannot_replace_what_its_commit_holds(clone):
    # A replace ref planted in the clone would make the pinned commit show other content.
    repo, commit = clone
    forged = repo / "forged.txt"
    forged.write_text("<mujoco>\n  forged line  \n", encoding="utf-8", newline="\n")
    forged_blob = _git(repo, "hash-object", "-w", str(forged))
    real_blob = _git(repo, "rev-parse", f"{commit}:a/model.xml")
    _git(repo, "replace", real_blob, forged_blob)
    # Positive control: plain git shows the forged content.
    assert "forged line" in _git(repo, "show", f"{commit}:a/model.xml")
    quotes = [("short exact", "a/model.xml:2", SHORT_LINE)]
    assert reg.code_quote_problems(repo, commit, quotes) == []


def _forge_loose_object(repo: Path, oid: str, kind: str, data: bytes) -> None:
    """Write ``data`` as a ``kind`` object under another object's name."""
    path = repo / ".git" / "objects" / oid[:2] / oid[2:]
    if path.exists():
        path.chmod(0o644)
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(zlib.compress(f"{kind} {len(data)}\0".encode() + data))


FORGED = b"<mujoco>\n  forged line  \n</mujoco>\n"


@needs_reading_git
def test_a_clone_cannot_forge_an_object_under_its_name(clone):
    # Git does not check an object's hash on a normal read, so an account that can write .git
    # could put other content under the pinned blob's name; the read checks every hash.
    repo, commit = clone
    real_blob = _git(repo, "rev-parse", f"{commit}:a/model.xml")
    _forge_loose_object(repo, real_blob, "blob", FORGED)
    # Positive control: plain git shows the forged content.
    assert "forged line" in _git(repo, "show", f"{commit}:a/model.xml")
    problems = reg.code_quote_problems(
        repo, commit, [("x", "a/model.xml:2", "forged line")]
    )
    assert len(problems) == 1 and "does not match its name" in problems[0]


@needs_reading_git
def test_a_clone_cannot_forge_a_tree_or_commit_under_its_name(clone):
    repo, commit = clone
    for name in (f"{commit}^{{tree}}", f"{commit}:a", commit):
        oid = _git(repo, "rev-parse", name)
        kind = _git(repo, "cat-file", "-t", oid)
        saved = (repo / ".git" / "objects" / oid[:2] / oid[2:]).read_bytes()
        data = zlib.decompress(saved).split(b"\0", 1)[1]
        # Same length, one byte changed: the object still parses.
        forged = data[:-2] + bytes([data[-2] ^ 1]) + data[-1:]
        _forge_loose_object(repo, oid, kind, forged)
        problems = reg.code_quote_problems(
            repo, commit, [("x", "a/model.xml:2", SHORT_LINE)]
        )
        assert len(problems) == 1, (name, problems)
        assert "does not match its name" in problems[0], (name, problems)
        (repo / ".git" / "objects" / oid[:2] / oid[2:]).write_bytes(saved)
        assert (
            reg.code_quote_problems(repo, commit, [("x", "a/model.xml:2", SHORT_LINE)])
            == []
        )


def _tree_bytes(*entries: tuple[str, str, str]) -> bytes:
    """A tree object's data from (mode, name, object name) entries, in the order given."""
    return b"".join(
        mode.encode() + b" " + name.encode() + b"\0" + bytes.fromhex(oid)
        for mode, name, oid in entries
    )


def _write_object(repo: Path, kind: str, data: bytes) -> str:
    """Write an object as given, unchecked, and return its name."""
    done = subprocess.run(
        ["git", "hash-object", "--literally", "-w", "-t", kind, "--stdin"],
        cwd=repo,
        input=data,
        capture_output=True,
        check=True,
    )
    return done.stdout.decode().strip()


def _commit_of(repo: Path, root: bytes) -> str:
    tree = _write_object(repo, "tree", root)
    return _git(repo, "commit-tree", tree, "-m", "made")


@needs_reading_git
def test_a_clone_cannot_point_a_tree_at_another_file(clone):
    # The forged tree names a decoy blob that is itself whole, so only the tree's own hash
    # shows the swap.
    repo, commit = clone
    decoy = _write_object(repo, "blob", FORGED)
    a_tree = _git(repo, "rev-parse", f"{commit}:a")
    _forge_loose_object(
        repo, a_tree, "tree", _tree_bytes(("100644", "model.xml", decoy))
    )
    # Positive control: plain git shows the decoy.
    assert "forged line" in _git(repo, "show", f"{commit}:a/model.xml")
    problems = reg.code_quote_problems(
        repo, commit, [("x", "a/model.xml:2", "forged line")]
    )
    assert len(problems) == 1 and "does not match its name" in problems[0]


@needs_reading_git
def test_a_malformed_tree_is_reported_not_raised(clone):
    repo, _ = clone
    blob = _write_object(repo, "blob", b"<mujoco>\n")
    malformed = (
        b"100644 f",
        b"100644",
        _tree_bytes(("100644", "f", blob))[:-3],
        # Git reads a mode as octal digits; any other is malformed, as is none.
        _tree_bytes(("1006x4", "f", blob)),
        _tree_bytes(("", "f", blob)),
        b"\xff\xfe f\0" + bytes.fromhex(blob),
    )
    for root in malformed:
        commit = _commit_of(repo, root)
        problems = reg.code_quote_problems(repo, commit, [("x", "f:1", "<mujoco>")])
        assert len(problems) == 1, (root, problems)
        assert "cannot read" in problems[0] and "malformed" in problems[0], root
    # A mode that is not a regular file's (a link, a submodule) is refused as not a file.
    for mode in ("120000", "160000"):
        commit = _commit_of(repo, _tree_bytes((mode, "f", blob)))
        problems = reg.code_quote_problems(repo, commit, [("x", "f:1", "<mujoco>")])
        assert len(problems) == 1 and "is not a file" in problems[0], mode


@needs_reading_git
def test_a_zero_padded_mode_is_read_as_git_reads_it(clone):
    # Git reads "040000" as a tree and "0100644" as a file, warning only in fsck.
    repo, _ = clone
    blob = _write_object(repo, "blob", b"<mujoco>\n")
    sub = _write_object(repo, "tree", _tree_bytes(("0100644", "f", blob)))
    commit = _commit_of(
        repo, _tree_bytes(("100644", "d.x", blob), ("040000", "d", sub))
    )
    assert "mujoco" in _git(repo, "show", f"{commit}:d/f")
    quotes = [("x", "d.x:1", "<mujoco>"), ("y", "d/f:1", "<mujoco>")]
    assert reg.code_quote_problems(repo, commit, quotes) == []
    # Any regular file's mode is a file's: executable, or with other permission bits.
    for mode in ("100755", "100664"):
        commit = _commit_of(repo, _tree_bytes((mode, "f", blob)))
        problems = reg.code_quote_problems(repo, commit, [("x", "f:1", "<mujoco>")])
        assert problems == [], (mode, problems)


def test_a_tree_naming_a_file_twice_is_refused(clone):
    # git reads the first of two entries with one name; the check refuses the tree.
    repo, _ = clone
    first = _write_object(repo, "blob", b"first\n")
    second = _write_object(repo, "blob", b"second\n")
    commit = _commit_of(
        repo, _tree_bytes(("100644", "f", first), ("100644", "f", second))
    )
    for quote in ("first", "second"):
        problems = reg.code_quote_problems(repo, commit, [("x", "f:1", quote)])
        assert len(problems) == 1 and "cannot read" in problems[0], (quote, problems)


@needs_reading_git
def test_lines_are_numbered_as_git_numbers_them(clone):
    # Only a newline ends a line; a form feed, a lone carriage return or a line separator
    # does not.
    repo, _ = clone
    blob = _write_object(repo, "blob", "one\x0ctwo\rthree\u2028four\nfive\r\n".encode())
    commit = _commit_of(repo, _tree_bytes(("100644", "f", blob)))
    quotes = [
        ("first", "f:1", "one\x0ctwo\rthree\u2028four"),
        ("second", "f:2", "five"),
    ]
    assert reg.code_quote_problems(repo, commit, quotes) == []
    problems = reg.code_quote_problems(repo, commit, [("x", "f:3", "five")])
    assert problems == ["x: f has no line 3"]


@needs_reading_git
def test_the_reason_is_git_s_error_not_a_warning(clone):
    repo, _ = clone
    info = repo / ".git" / "objects" / "info"
    info.mkdir(exist_ok=True)
    (info / "alternates").write_text(
        "/nonexistent/objects\n", encoding="utf-8", newline="\n"
    )
    missing = "1" * 40
    (problem,) = reg.code_quote_problems(
        repo, missing, [("x", "a/model.xml:2", SHORT_LINE)]
    )
    reason = problem.split(f"at {missing}: ", 1)[1]
    assert reason.startswith("fatal: ") and "alternate" not in reason


@needs_reading_git
def test_the_read_ignores_a_repository_named_in_the_environment(
    clone, tmp_path, monkeypatch
):
    repo, commit = clone
    other = tmp_path / "other"
    other.mkdir()
    _git(other, "init", "-q")
    for variable in ("GIT_DIR", "GIT_COMMON_DIR"):
        monkeypatch.setenv(variable, str(other / ".git"))
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", str(other / ".git" / "objects"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    quotes = [("x", "a/model.xml:2", SHORT_LINE)]
    assert reg.code_quote_problems(repo, commit, quotes) == []


# A stand-in for git that starts a child holding the output pipes and then waits, as the
# launcher git.exe on Windows does. The child marks that it started and, if it is not killed,
# that it outlived the read.
HANGING_GIT = """
import pathlib, subprocess, sys, time
here = pathlib.Path(__file__).parent
child = "import pathlib, sys, time; d = pathlib.Path(sys.argv[1]); "
child += "(d / 'started').touch(); time.sleep(4); (d / 'outlived').touch()"
subprocess.Popen([sys.executable, "-I", "-c", child, str(here)])
time.sleep(4)
"""
# A stand-in for git that prints only warnings and fails.
WARNING_GIT = """
import sys
sys.stderr.write("warning: first\\nwarning: last\\n")
sys.exit(1)
"""


def _fake_git(monkeypatch, tmp_path, source: str) -> None:
    script = tmp_path / "fake_git.py"
    script.write_text(source, encoding="utf-8")
    monkeypatch.setattr(reg, "_GIT_COMMAND", (sys.executable, "-I", str(script)))


def test_a_read_that_does_not_finish_is_reported(clone, monkeypatch, tmp_path):
    repo, commit = clone
    _fake_git(monkeypatch, tmp_path, HANGING_GIT)
    monkeypatch.setattr(reg, "GIT_READ_TIMEOUT", 2)
    started = time.monotonic()
    problems = reg.code_quote_problems(
        repo, commit, [("x", "a/model.xml:2", SHORT_LINE)]
    )
    assert time.monotonic() - started < 30
    assert len(problems) == 1 and "did not finish" in problems[0]
    # The whole tree was killed: the child started, and is gone before it could finish.
    time.sleep(max(0.0, started + 7 - time.monotonic()))
    assert (tmp_path / "started").exists()
    assert not (tmp_path / "outlived").exists()


def test_a_failure_with_only_warnings_gives_the_last(clone, monkeypatch, tmp_path):
    repo, commit = clone
    _fake_git(monkeypatch, tmp_path, WARNING_GIT)
    (problem,) = reg.code_quote_problems(
        repo, commit, [("x", "a/model.xml:2", SHORT_LINE)]
    )
    assert problem.endswith(": warning: last")


# A stand-in for a git older than 2.45, which does not know --no-lazy-fetch.
OLD_GIT = """
import sys
sys.stderr.write("unknown option: --no-lazy-fetch\\n")
sys.stderr.write("usage: git [--version] [--help] [-C <path>]\\n")
sys.stderr.write("           <command> [<args>]\\n")
sys.exit(129)
"""


def test_a_git_too_old_to_read_is_named(clone, monkeypatch, tmp_path):
    repo, commit = clone
    _fake_git(monkeypatch, tmp_path, OLD_GIT)
    (problem,) = reg.code_quote_problems(
        repo, commit, [("x", "a/model.xml:2", SHORT_LINE)]
    )
    assert problem.endswith(
        ": unknown option: --no-lazy-fetch (reading a clone needs git 2.45 or later)"
    )


def test_a_missing_git_is_reported_not_raised(clone, monkeypatch):
    repo, commit = clone
    monkeypatch.setattr(reg, "_GIT_COMMAND", ("no-such-git-program-anywhere",))
    problems = reg.code_quote_problems(
        repo, commit, [("x", "a/model.xml:2", SHORT_LINE)]
    )
    assert len(problems) == 1 and "cannot run git" in problems[0]


@needs_reading_git
def test_a_tree_git_would_read_otherwise_is_refused(clone):
    # Git looks names up in sorted order and refuses empty names; the check refuses a tree
    # that breaks either rule rather than read it differently from git.
    repo, _ = clone
    blob = _write_object(repo, "blob", b"<mujoco>\n")
    sub = _write_object(repo, "tree", _tree_bytes(("100644", "f", blob)))
    for entries, locator in (
        ((("100644", "b", blob), ("100644", "a", blob)), "a:1"),
        ((("100644", "", blob),), "d/:1"),
        # An empty name first, then the file quoted: only the order check refuses it.
        ((("100644", "", blob), ("100644", "a", blob)), "a:1"),
        ((("40000", "d", sub), ("100644", "", blob)), "f:1"),
        ((("100644", "..", blob),), "..:1"),
        ((("100644", ".", blob),), ".:1"),
        # A tree sorts as if its name ended in "/": "d" (a tree) after "d.x".
        ((("40000", "d", sub), ("100644", "d.x", blob)), "d.x:1"),
    ):
        commit = _commit_of(repo, _tree_bytes(*entries))
        problems = reg.code_quote_problems(repo, commit, [("x", locator, "<mujoco>")])
        assert len(problems) == 1 and "cannot read" in problems[0], (entries, problems)
    # In git's order a tree named "d" comes after a file named "d.x".
    commit = _commit_of(repo, _tree_bytes(("100644", "d.x", blob), ("40000", "d", sub)))
    quotes = [("x", "d.x:1", "<mujoco>"), ("y", "d/f:1", "<mujoco>")]
    assert reg.code_quote_problems(repo, commit, quotes) == []


def test_a_path_with_an_empty_part_is_refused(clone):
    repo, commit = clone
    for locator in ("a//model.xml:2", "/a/model.xml:2", "a/model.xml/:2"):
        problems = reg.code_quote_problems(repo, commit, [("x", locator, SHORT_LINE)])
        assert len(problems) == 1, (locator, problems)


@needs_reading_git
def test_a_commit_s_tree_line_must_name_a_tree(clone):
    repo, _ = clone
    for head in (b"tree --textconv", b"tree " + b"1" * 39, b"parent " + b"1" * 40):
        commit = _write_object(repo, "commit", head + b"\n\nmade\n")
        problems = reg.code_quote_problems(
            repo, commit, [("x", "a/model.xml:2", SHORT_LINE)]
        )
        assert len(problems) == 1 and "names no tree" in problems[0], (head, problems)


def test_the_clone_s_own_repository_is_read(clone):
    # A clone whose .git is not a repository is reported, not read from a repository above.
    repo, commit = clone
    inner = repo / "inner"
    (inner / ".git").mkdir(parents=True)
    # Positive control: plain git in the inner folder finds the repository above.
    assert "mujoco" in _git(inner, "show", f"{commit}:a/model.xml")
    problems = reg.code_quote_problems(
        inner, commit, [("x", "a/model.xml:2", SHORT_LINE)]
    )
    assert len(problems) == 1 and "cannot read" in problems[0]


@needs_reading_git
def test_a_clone_cannot_forge_an_object_through_alternates(clone, tmp_path):
    repo, commit = clone
    real_blob = _git(repo, "rev-parse", f"{commit}:a/model.xml")
    local = repo / ".git" / "objects" / real_blob[:2] / real_blob[2:]
    local.chmod(0o644)
    local.unlink()
    store = tmp_path / "elsewhere" / "objects"
    path = store / real_blob[:2] / real_blob[2:]
    path.parent.mkdir(parents=True)
    path.write_bytes(zlib.compress(f"blob {len(FORGED)}\0".encode() + FORGED))
    info = repo / ".git" / "objects" / "info"
    info.mkdir(exist_ok=True)
    (info / "alternates").write_text(
        store.resolve().as_posix() + "\n", encoding="utf-8", newline="\n"
    )
    # Positive control: plain git shows the forged content.
    assert "forged line" in _git(repo, "show", f"{commit}:a/model.xml")
    problems = reg.code_quote_problems(
        repo, commit, [("x", "a/model.xml:2", "forged line")]
    )
    assert len(problems) == 1 and "does not match its name" in problems[0]


def test_a_failed_read_gives_git_s_reason(clone):
    repo, commit = clone
    missing = "1" * 40
    problems = reg.code_quote_problems(
        repo, missing, [("x", "a/model.xml:2", SHORT_LINE)]
    )
    assert len(problems) == 1
    assert problems[0].startswith(f"x: cannot read a/model.xml at {missing}: ")
    assert len(problems[0]) > len(f"x: cannot read a/model.xml at {missing}: ")


def test_a_path_that_is_not_a_file_is_reported(clone):
    repo, commit = clone
    for path in ("a", "a/model.xml/b", "b/model.xml"):
        problems = reg.code_quote_problems(
            repo, commit, [("x", f"{path}:1", "<mujoco>")]
        )
        assert len(problems) == 1 and "cannot read" in problems[0], (path, problems)


@needs_reading_git
def test_a_link_is_not_read_as_its_target(clone):
    # A symbolic link is stored as a blob holding the target's path, so a plain read of the link
    # gives that path; only a regular file is quoted.
    repo, commit = clone
    target = repo / "target.txt"
    target.write_text("a/model.xml", encoding="utf-8", newline="")
    link_blob = _git(repo, "hash-object", "-w", str(target))
    a_tree = _git(repo, "rev-parse", f"{commit}:a")
    listing = f"040000 tree {a_tree}\ta\n120000 blob {link_blob}\tlink\n"
    # Bytes, so Windows does not turn each newline into CR LF on the way in.
    tree = (
        subprocess.run(
            ["git", "mktree"],
            cwd=repo,
            input=listing.encode(),
            capture_output=True,
            check=True,
        )
        .stdout.decode()
        .strip()
    )
    linked = _git(repo, "commit-tree", tree, "-m", "link")
    # Positive control: plain git shows the link's target path as line 1.
    assert _git(repo, "show", f"{linked}:link") == "a/model.xml"
    problems = reg.code_quote_problems(repo, linked, [("x", "link:1", "a/model.xml")])
    assert len(problems) == 1 and "cannot read" in problems[0]
    assert (
        reg.code_quote_problems(repo, linked, [("y", "a/model.xml:2", SHORT_LINE)])
        == []
    )


@needs_reading_git
def test_the_read_refuses_lazy_fetch_and_replace_refs_by_option(clone, monkeypatch):
    # Both are options to git itself, before the command: a git too old to know one exits with
    # an error, so the quote is reported rather than read without the guard.
    repo, commit = clone
    calls = []
    real_popen = subprocess.Popen

    def spy(args, **kwargs):
        calls.append(args)
        return real_popen(args, **kwargs)

    monkeypatch.setattr(reg.subprocess, "Popen", spy)
    assert (
        reg.code_quote_problems(repo, commit, [("x", "a/model.xml:2", SHORT_LINE)])
        == []
    )
    assert calls
    for args in calls:
        command = args.index("cat-file")
        assert {"--no-lazy-fetch", "--no-replace-objects"} <= set(args[:command])


def _git_manifest(commit: str) -> sources.Manifest:
    record = _source_record("demo_code", "git", [])
    record["commit"] = commit
    document = {
        "schema": 1,
        "sources": [record, _source_record("demo_paper", "paper", ["main.pdf"])],
        "not_obtained": [],
    }
    return sources.parse_sources(json.dumps(document))


def _code_statement(**changes) -> DocumentStatement:
    base = {
        "name": "demo_code_statement",
        "source_id": "demo_code",
        "file": "a/model.xml",
        "question": "Which element sets the made-up option?",
        "options": ("option element", "compiler element", "not stated"),
        "reading": "option element",
        "locator": "a/model.xml:2",
        "quote": SHORT_LINE,
    }
    base.update(changes)
    return DocumentStatement(**base)


@needs_reading_git
def test_every_git_quote_is_collected_and_checked(clone):
    repo, commit = clone
    manifest = _git_manifest(commit)
    sourced = _registry(
        _code(
            value=-0.00037,
            quantity="made_up_time",
            unit="s",
            unit_basis="implied by unit system",
            unit_source_id="demo_code",
            unit_locator="a/model.xml:3",
            unit_quote=LONG_LINE[:240],
            locator="a/model.xml:2",
            quote=SHORT_LINE,
        ),
        _value(),
    )
    statements = _registry(
        _code_statement(),
        _code_statement(
            name="demo_not_stated",
            reading="not stated",
            quote="",
            locator="a/model.xml and b/",
        ),
    )
    field_units = _registry(
        _field_unit(
            doc_source_id="demo_code",
            doc_file="a/model.xml",
            locator="a/model.xml:2",
            quote="option furlong",
        )
    )
    collected = reg.git_quotes(sourced, field_units, statements, manifest)
    assert sorted(label for label, _, _ in collected["demo_code"]) == [
        "entry demo_code_value",
        "entry demo_code_value#unit",
        "field unit demo_field_unit",
        "statement demo_code_statement",
    ]
    problems = reg.committed_code_quote_problems(
        sourced, field_units, statements, manifest, repo.parent
    )
    assert len(problems) == 1 and "field unit demo_field_unit" in problems[0]


def test_a_missing_clone_fails_when_the_data_root_is_set(tmp_path):
    manifest = _git_manifest(COMMIT)
    problems = reg.committed_code_quote_problems(
        _registry(
            _code(
                quote=SHORT_LINE,
                value=-0.00037,
                quantity="made_up_time",
                unit="s",
                unit_basis="implied by unit system",
                unit_source_id="demo_paper",
                unit_locator="Methods, first sentence",
                unit_quote="seconds",
            )
        ),
        {},
        {},
        manifest,
        tmp_path,
    )
    assert (
        len(problems) == 1 and "demo_code" in problems[0] and "no clone" in problems[0]
    )
    assert reg.code_quote_problems(tmp_path, COMMIT, [("x", "a:1", "q")]) == [
        f"x: no clone at {tmp_path}"
    ]


def test_the_committed_code_quotes_are_their_lines(fly_data_root):
    problems = reg.committed_code_quote_problems(
        reg.SOURCED,
        reg.FIELD_UNITS,
        reg.STATEMENTS,
        sources.load_sources(),
        fly_data_root,
    )
    assert problems == []


def test_code_entries_need_a_path_line_locator():
    problems = _check([_code(locator="a/model.xml, the option element")])
    assert len(problems) == 1 and "path:line" in problems[0]
    problems = _check(
        [_implied(unit_source_id="demo_code", unit_locator="the compiler element")]
    )
    assert len(problems) == 1 and "path:line" in problems[0]
    assert (
        _check([_implied(unit_source_id="demo_code", unit_locator="a/model.xml:1")])
        == []
    )


# ----------------------------------------------------------------------------------------------
# Units documented outside a file
# ----------------------------------------------------------------------------------------------


def _field_unit(**changes) -> FieldUnit:
    base = {
        "name": "demo_field_unit",
        "data_source_id": "demo_data",
        "file": "main.h5",
        "path": "/g/x",
        "doc_source_id": "demo_data",
        "doc_file": "readme.txt",
        "locator": "line 3",
        "unit": "furlong",
        "quote": "x: position along the made-up axis, in furlong, one row per sample",
    }
    base.update(changes)
    return FieldUnit(**base)


FIELD_UNIT_CASES = [
    ("name Bad-Name", {"name": "Bad-Name"}, "name"),
    ("doc source Bad-Id", {"doc_source_id": "Bad-Id"}, "doc_source_id"),
    ("data source Bad-Id", {"data_source_id": "Bad-Id"}, "data_source_id"),
    ("empty path", {"path": ""}, "path"),
    ("empty file", {"file": ""}, "file"),
    ("empty doc file", {"doc_file": ""}, "doc_file"),
    ("empty unit", {"unit": ""}, "unit"),
    ("page-only locator", {"locator": "p. 12"}, "locator"),
    ("empty quote", {"quote": ""}, "quote"),
    ("241-character quote", {"quote": "in furlong " + "x" * 230}, "quote"),
    ("quote without the unit", {"quote": "x: position along the axis"}, "quote"),
    ("s only inside ms", {"unit": "s", "quote": "time in ms"}, "quote"),
    ("degree only inside degree C", {"unit": "°", "quote": "tilt, 20 °C"}, "quote"),
    (
        "angle convention for Hz",
        {"unit": "Hz", "quote": "rate in Hz", "convention": "peak-to-peak"},
        "convention",
    ),
    ("convention for a length", {"convention": "mean"}, "convention"),
]


@pytest.mark.parametrize(
    ("changes", "field"),
    [(c, f) for _, c, f in FIELD_UNIT_CASES],
    ids=[name for name, _, _ in FIELD_UNIT_CASES],
)
def test_a_malformed_field_unit_is_refused(changes, field):
    with pytest.raises(ValueError, match=rf"field '{field}'"):
        _field_unit(**changes)


def test_valid_field_units_are_accepted():
    assert _field_unit().unit == "furlong"
    assert (
        _field_unit(unit="°", quote="tilt 12°, measured from the made-up axis").unit
        == "°"
    )
    assert (
        _field_unit(unit="°", quote="tilt in °", convention="absolute").convention
        == "absolute"
    )
    assert _field_unit(unit="Hz", quote="rate in Hz").convention == ""
    assert _field_unit(unit="s", quote="time (s)").unit == "s"


FIELD_UNIT_POINTERS = [
    ("missing path", {"path": "/g/missing"}, "no field"),
    ("unknown data source", {"data_source_id": "nosuch"}, "data_source_id"),
    ("unknown doc source", {"doc_source_id": "nosuch"}, "not a manifest source"),
    ("doc file not listed", {"doc_file": "other.txt"}, "not a file"),
    ("zip doc file with no member", {"doc_file": "data.zip"}, "member is needed"),
    (
        "member the zip does not hold",
        {"doc_file": "data.zip", "doc_member": "nosuch.txt"},
        "not a member",
    ),
    ("member for a plain file", {"doc_member": "README.txt"}, "not an archive"),
    (
        "text member with a prose locator",
        {
            "doc_file": "data.zip",
            "doc_member": "README.txt",
            "locator": "the second paragraph",
        },
        "line <n>",
    ),
    ("text file with a prose locator", {"locator": "the second paragraph"}, "line <n>"),
    (
        "git doc with another path in its locator",
        {
            "doc_source_id": "demo_code",
            "doc_file": "a/readme.md",
            "locator": "b/readme.md:3",
        },
        "locator's path",
    ),
    (
        "git doc with a prose locator",
        {
            "doc_source_id": "demo_code",
            "doc_file": "a/readme.md",
            "locator": "the second paragraph",
        },
        "path:line",
    ),
    (
        "member for a data file that is not an archive",
        {"member": "runs/a.mat"},
        "no field",
    ),
]


@pytest.mark.parametrize(
    ("changes", "named"),
    [(c, n) for _, c, n in FIELD_UNIT_POINTERS],
    ids=[name for name, _, _ in FIELD_UNIT_POINTERS],
)
def test_a_field_unit_must_point_at_what_exists(changes, named):
    problems = _check(field_units=[_field_unit(**changes)])
    assert len(problems) == 1
    assert "demo_field_unit" in problems[0] and named in problems[0]


def test_field_units_that_point_at_what_exists_report_nothing():
    in_member = _field_unit(
        doc_file="data.zip", doc_member="README.txt", locator="line 3"
    )
    in_code = _field_unit(
        name="from_code",
        doc_source_id="demo_code",
        doc_file="a/readme.md",
        locator="a/readme.md:3",
    )
    of_member = _field_unit(
        name="of_member", file="data.zip", member="runs/a.mat", path="/a"
    )
    in_pdf = _field_unit(
        name="from_pdf",
        doc_source_id="demo_paper",
        doc_file="main.pdf",
        locator="Table S1, row 2",
    )
    assert _check(field_units=[in_member, in_code, of_member, in_pdf]) == []
    problems = _check(field_units={"other_key": _field_unit()})
    assert len(problems) == 1 and "key" in problems[0]


def _field_unit_reads(unit: FieldUnit, /, **changes) -> dict:
    answer = {"unit": unit.unit, "convention": unit.convention, "quote": unit.quote}
    answer.update(changes)
    prompt = {
        "name": unit.name,
        "description": "the made-up position column",
        "file": unit.doc_file,
        "member": unit.doc_member,
        "locator": unit.locator,
    }
    return {unit.doc_source_id: {unit.name: {"prompt": prompt, "answer": answer}}}


def test_a_field_unit_read_differently_is_reported():
    unit = _field_unit()

    def check(reads, entry=unit):
        return reg.second_read_problems({}, {entry.name: entry}, {}, reads)

    assert check(_field_unit_reads(unit)) == []
    assert len(check(_field_unit_reads(unit, unit="widget"))) == 1
    other = "a sentence that shares no long run of words with the entry quote at all"
    problems = check(_field_unit_reads(unit, quote=other))
    assert len(problems) == 1 and "quote" in problems[0]
    angle = _field_unit(unit="°", quote="tilt in °", convention="absolute")
    assert check(_field_unit_reads(angle, unit="deg"), angle) == []
    problems = check(_field_unit_reads(angle, convention="mean"), angle)
    assert len(problems) == 1 and "convention" in problems[0]
    assert len(check({})) == 1


README = "synthetic readme\n\nx: position along the made-up axis, in furlong, one row per sample\nt: made-up time\n"


def test_a_quote_is_checked_at_its_text_line():
    quote = "x: position along the made-up axis, in furlong"
    assert reg.quote_at_line(README, 3, quote) == []
    problems = reg.quote_at_line(README, 4, quote)
    assert len(problems) == 1 and quote in problems[0]
    assert len(reg.quote_at_line(README, 0, quote)) == 1
    # Line 0 is not the last line.
    assert README.splitlines()[-1] == "t: made-up time"
    assert len(reg.quote_at_line(README, 0, "t: made-up time")) == 1
    assert reg.quote_at_line(README, 4, "t: made-up time") == []
    assert len(reg.quote_at_line(README, 99, quote)) == 1
    assert reg.quote_at_line(README.replace("\n", "\r\n"), 3, quote) == []


def test_text_file_quotes_are_checked_in_downloads_and_members(tmp_path):
    root = tmp_path / "root"
    (root / "demo_data").mkdir(parents=True)
    (root / "demo_data" / "readme.txt").write_text(
        README, encoding="utf-8", newline="\n"
    )
    with zipfile.ZipFile(root / "demo_data" / "data.zip", "w") as archive:
        archive.writestr("README.txt", README)
        archive.writestr("runs/a.mat", b"not read")
    quote = "x: position along the made-up axis, in furlong, one row per sample"
    top = _field_unit(name="top", quote=quote)
    member = _field_unit(
        name="member", doc_file="data.zip", doc_member="README.txt", quote=quote
    )
    wrong = _field_unit(name="wrong", locator="line 4", quote=quote)
    wrong_member = _field_unit(
        name="wrong_member",
        doc_file="data.zip",
        doc_member="README.txt",
        locator="line 1",
        quote=quote,
    )
    pdf = _field_unit(
        name="pdf",
        doc_source_id="demo_paper",
        doc_file="main.pdf",
        locator="Table S1, row 2",
    )
    statement = _species(
        name="text_statement",
        source_id="demo_data",
        file="readme.txt",
        locator="line 4",
        quote="t: made-up time",
    )
    not_stated = _species(
        name="unstated",
        source_id="demo_data",
        file="readme.txt",
        reading="not stated",
        quote="",
        locator="line 1",
    )
    field_units = _registry(top, member, wrong, wrong_member, pdf)
    statements = _registry(statement, not_stated)
    collected = reg.text_quotes(field_units, statements, _inventories())
    assert sorted(label for label, *_ in collected) == [
        "field unit member",
        "field unit top",
        "field unit wrong",
        "field unit wrong_member",
        "statement text_statement",
    ]
    inventories = _inventories()
    for record in inventories["demo_data"]["files"]:
        path = root / "demo_data" / record["name"]
        if path.is_file():
            data = path.read_bytes()
            record["bytes"] = len(data)
            record["sha256"] = hashlib.sha256(data).hexdigest()
    problems = reg.committed_text_quote_problems(
        field_units, statements, inventories, root, tmp_path / "scratch"
    )
    assert len(problems) == 2
    assert any("field unit wrong:" in p for p in problems)
    assert any("field unit wrong_member:" in p for p in problems)
    # A file is read only when it has the size and hash its inventory records.
    unverified = reg.committed_text_quote_problems(
        _registry(top, member), {}, _inventories(), root, tmp_path / "scratch3"
    )
    assert len(unverified) == 2 and all("no sha256" in p for p in unverified)
    readme = root / "demo_data" / "readme.txt"
    readme.write_bytes(readme.read_bytes().replace(b"furlong", b"FURLONG"))
    changed = reg.committed_text_quote_problems(
        _registry(top), {}, inventories, root, tmp_path / "scratch4"
    )
    assert len(changed) == 1 and "sha256" in changed[0] and "top" in changed[0]
    readme.write_bytes(readme.read_bytes() + b"more\n")
    longer = reg.committed_text_quote_problems(
        _registry(top), {}, inventories, root, tmp_path / "scratch5"
    )
    assert len(longer) == 1 and "bytes" in longer[0]
    assert not (tmp_path / "scratch3").exists()
    readme.unlink()
    problems = reg.committed_text_quote_problems(
        _registry(top), {}, inventories, root, tmp_path / "scratch2"
    )
    assert len(problems) == 1 and "cannot read" in problems[0]


def test_the_committed_text_quotes_are_at_their_lines(fly_data_root, tmp_path):
    problems = reg.committed_text_quote_problems(
        reg.FIELD_UNITS, reg.STATEMENTS, inv.load_inventories(), fly_data_root, tmp_path
    )
    assert problems == []


# ----------------------------------------------------------------------------------------------
# Statements
# ----------------------------------------------------------------------------------------------

STATEMENT_CASES = [
    ("name Bad-Name", {"name": "Bad-Name"}, "name"),
    ("source id Bad-Id", {"source_id": "Bad-Id"}, "source_id"),
    ("empty file", {"file": ""}, "file"),
    ("page-only locator", {"locator": "p. 12"}, "locator"),
    ("reading not in options", {"reading": "D. simulans"}, "reading"),
    (
        "options without not stated",
        {"options": ("D. hydei", "D. melanogaster")},
        "options",
    ),
    (
        "one option",
        {"options": ("not stated",), "reading": "not stated", "quote": ""},
        "options",
    ),
    ("options as a list", {"options": ["D. hydei", "not stated"]}, "options"),
    (
        "a number in the reading",
        {"options": ("scaled by 2", "not stated"), "reading": "scaled by 2"},
        "options",
    ),
    (
        "a number in an option",
        {"options": ("D. hydei", "strain 7", "not stated")},
        "options",
    ),
    # The prompt joins the options with "; ", so an option holding ";" reads as two.
    (
        "a semicolon in an option",
        {"options": ("D. hydei; a lab stock", "D. melanogaster", "not stated")},
        "options",
    ),
    (
        "a semicolon in a later option",
        {"options": ("D. hydei", "D. melanogaster; a lab stock", "not stated")},
        "options",
    ),
    ("empty quote", {"quote": ""}, "quote"),
    ("241-character quote", {"quote": "x" * 241}, "quote"),
    ("quote with reading not stated", {"reading": "not stated"}, "quote"),
    (
        "empty locator when not stated",
        {"reading": "not stated", "quote": "", "locator": " "},
        "locator",
    ),
    ("secondary with an empty note", {"kind": "secondary"}, "note"),
    ("unknown kind", {"kind": "tertiary"}, "kind"),
    ("empty question", {"question": ""}, "question"),
    (
        "two-line question",
        {"question": "Which species?\nAnd which strain?"},
        "question",
    ),
]


@pytest.mark.parametrize(
    ("changes", "field"),
    [(c, f) for _, c, f in STATEMENT_CASES],
    ids=[name for name, _, _ in STATEMENT_CASES],
)
def test_a_malformed_statement_is_refused(changes, field):
    with pytest.raises(ValueError, match=rf"field '{field}'"):
        _species(**changes)


def _statement_reads(statement: DocumentStatement, **changes) -> dict:
    answer = {"reading": statement.reading, "quote": statement.quote}
    answer.update(changes)
    prompt = {
        "name": statement.name,
        "question": statement.question,
        "options": list(statement.options),
        "file": statement.file,
        "member": statement.member,
        "locator": statement.locator,
    }
    return {statement.source_id: {statement.name: {"prompt": prompt, "answer": answer}}}


def _statement_problems(statement: DocumentStatement, reads: dict) -> list[str]:
    return reg.second_read_problems({}, {}, {statement.name: statement}, reads)


def test_a_statement_that_the_source_does_not_make_is_recorded():
    statement = _species(
        reading="not stated",
        quote="",
        locator="main text pp. 2-5 and supplement sections 1-3",
    )
    assert _check(statements=[statement]) == []
    assert _statement_problems(statement, _statement_reads(statement)) == []
    problems = _statement_problems(
        statement, _statement_reads(statement, reading="D. hydei")
    )
    assert len(problems) == 1 and "reading" in problems[0]
    # The read's quote is not compared when nothing is stated.
    assert (
        _statement_problems(statement, _statement_reads(statement, quote="anything"))
        == []
    )


def test_a_statement_not_made_in_code_or_in_an_archive_is_recorded(clone, tmp_path):
    repo, commit = clone
    in_code = _code_statement(
        name="code_unstated",
        reading="not stated",
        quote="",
        locator="a/model.xml and b/task.py, searched for the made-up option",
    )
    in_archive = _species(
        name="archive_unstated",
        source_id="demo_data",
        file="data.zip",
        member="",
        reading="not stated",
        quote="",
        locator="members README.txt and runs/a.mat",
    )
    statements = [_species(), in_code, in_archive]
    assert _check(statements=statements) == []
    registry = _registry(*statements)
    assert reg.git_quotes({}, {}, registry, _git_manifest(commit)) == {}
    assert reg.text_quotes({}, registry, _inventories()) == []
    assert (
        reg.committed_code_quote_problems(
            {}, {}, registry, _git_manifest(commit), repo.parent
        )
        == []
    )
    assert (
        reg.committed_text_quote_problems(
            {}, registry, _inventories(), tmp_path, tmp_path
        )
        == []
    )


STATEMENT_POINTERS = [
    ("unknown source", {"source_id": "nosuch"}, "not a manifest source"),
    ("file not listed", {"file": "other.pdf"}, "not a file"),
    (
        "archive with no member",
        {"source_id": "demo_data", "file": "data.zip", "locator": "line 3"},
        "member is needed",
    ),
    (
        "member the archive does not hold",
        {
            "source_id": "demo_data",
            "file": "data.zip",
            "member": "nosuch.txt",
            "locator": "line 3",
        },
        "not a member",
    ),
    (
        "not stated with a member for a plain file",
        {
            "member": "README.txt",
            "reading": "not stated",
            "quote": "",
            "locator": "whole file",
        },
        "not an archive",
    ),
    (
        "not stated with a member the archive does not hold",
        {
            "source_id": "demo_data",
            "file": "data.zip",
            "member": "nosuch.txt",
            "reading": "not stated",
            "quote": "",
            "locator": "the member",
        },
        "not a member",
    ),
    (
        "text member with a prose locator",
        {
            "source_id": "demo_data",
            "file": "data.zip",
            "member": "README.txt",
            "locator": "the second paragraph",
        },
        "line <n>",
    ),
    (
        "git statement with another path in its locator",
        {"source_id": "demo_code", "file": "a/model.xml", "locator": "b/model.xml:3"},
        "locator's path",
    ),
]


@pytest.mark.parametrize(
    ("changes", "named"),
    [(c, n) for _, c, n in STATEMENT_POINTERS],
    ids=[name for name, _, _ in STATEMENT_POINTERS],
)
def test_a_statement_must_point_at_what_exists(changes, named):
    statement = _species(name="demo_statement", **changes)
    problems = _check(statements=[_species(), statement])
    assert len(problems) == 1
    assert "demo_statement" in problems[0] and named in problems[0]


def test_a_statement_read_differently_is_reported():
    statement = _species()
    assert _statement_problems(statement, _statement_reads(statement)) == []
    problems = _statement_problems(
        statement, _statement_reads(statement, reading="D. melanogaster")
    )
    assert len(problems) == 1 and "reading" in problems[0]
    other = "a sentence that shares no long run of words with the entry quote at all"
    problems = _statement_problems(statement, _statement_reads(statement, quote=other))
    assert len(problems) == 1 and "quote" in problems[0]
    problems = _statement_problems(statement, {})
    assert len(problems) == 1 and "no recorded" in problems[0]
    reads = _statement_reads(statement)
    reads["demo_paper"]["orphan"] = reads["demo_paper"][statement.name]
    problems = _statement_problems(statement, reads)
    assert len(problems) == 1 and "orphan" in problems[0]
    reads = _statement_reads(statement)
    reads["demo_paper"][statement.name]["prompt"]["options"] = [
        "D. hydei",
        "not stated",
    ]
    assert len(_statement_problems(statement, reads)) == 1


def test_every_dataset_source_states_its_species():
    manifest = _manifest([_source_record("other_data", "dataset", ["x.h5"])])
    problems = _check(manifest=manifest)
    assert (
        len(problems) == 1 and "other_data" in problems[0] and "species" in problems[0]
    )
    both = [_species(), _species("other_data")]
    assert _check(statements=both, manifest=manifest) == []
    off_topic = _species("other_data", question="Which strain was used?")
    assert len(_check(statements=[_species(), off_topic], manifest=manifest)) == 1
    # Papers and git sources need no species statement.
    assert _check(statements=[_species()]) == []


# ----------------------------------------------------------------------------------------------
# Heuristic checks: items for review
# ----------------------------------------------------------------------------------------------


def _pair(**second_changes) -> dict:
    first = _rate(name="rate_b", locator="Table 2, row 1")
    base = {
        "name": "rate_a",
        "locator": "Table 3, row 1",
        "value": -318.5,
        "quote": "The rate was -318.5 Hz in every trial of the set",
    }
    base.update(second_changes)
    return _registry(first, _rate(**base))


def test_entries_that_may_disagree_are_listed():
    assert reg.disagreement_review(_pair()) == [
        {"names": ("rate_a", "rate_b"), "units_differ": False}
    ]
    differing_units = _pair(
        unit="s^-1", value=-317.25, quote="The rate was -317.25 s^-1 in the set"
    )
    assert reg.disagreement_review(differing_units) == [
        {"names": ("rate_a", "rate_b"), "units_differ": True}
    ]


NOT_LISTED = [
    ("equal values", {"value": -317.25, "quote": "The rate was -317.25 Hz in the set"}),
    (
        "equal values in an alias unit",
        {"value": -317.25, "unit": "hertz", "quote": "-317.25 hertz"},
    ),
    ("different conditions", {"condition": "manoeuvre"}),
    ("different species", {"species": "D. melanogaster"}),
    ("different quantity", {"quantity": "wingbeat_frequency"}),
    ("one locator and source", {"locator": "Table 2, row 1"}),
    ("secondary", {"kind": "secondary", "note": "quoted from another paper"}),
    ("qualifier <", {"qualifier": "<"}),
    ("no value", {"value": None, "quote": "", "note": "printed only in a figure"}),
    ("overridden", {"effective": "overridden", "override_locator": "a/b.py:3"}),
    ("default only", {"effective": "default only"}),
]


@pytest.mark.parametrize(
    "changes", [c for _, c in NOT_LISTED], ids=[name for name, _ in NOT_LISTED]
)
def test_entries_that_do_not_qualify_are_not_listed(changes):
    assert reg.disagreement_review(_pair(**changes)) == []


def test_a_shared_conflict_group_or_different_subject_is_not_listed():
    grouped = _registry(
        _rate(name="rate_b", locator="Table 2, row 1", conflict_group="g"),
        _rate(
            name="rate_a",
            locator="Table 3, row 1",
            value=-318.5,
            quote="-318.5 Hz",
            conflict_group="g",
        ),
    )
    assert reg.disagreement_review(grouped) == []
    other_groups = _registry(
        _rate(name="rate_b", locator="Table 2, row 1", conflict_group="g"),
        _rate(
            name="rate_a",
            locator="Table 3, row 1",
            value=-318.5,
            quote="-318.5 Hz",
            conflict_group="h",
        ),
    )
    assert len(reg.disagreement_review(other_groups)) == 1
    sides = _registry(
        _robot(name="one", locator="Table 2, row 1"),
        _robot(
            name="two",
            locator="Table 3, row 1",
            side="animal",
            value=-0.75,
            quote="-0.75 furlong",
        ),
    )
    assert reg.disagreement_review(sides) == []
    same_locator_other_source = _pair(locator="Table 2, row 1", source_id="demo_data")
    assert len(reg.disagreement_review(same_locator_other_source)) == 1
    three = {
        **_pair(),
        "rate_c": _rate(
            name="rate_c", locator="Table 4", value=-319.5, quote="-319.5 Hz"
        ),
    }
    assert [item["names"] for item in reg.disagreement_review(three)] == [
        ("rate_a", "rate_b"),
        ("rate_a", "rate_c"),
        ("rate_b", "rate_c"),
    ]


def _prompt_items(
    entry, description="the made-up rate of the sample", locator=None, file="main.pdf"
):
    prompt = {
        "name": entry.name,
        "description": description,
        "file": file,
        "locator": entry.locator if locator is None else locator,
    }
    reads = {entry.source_id: {entry.name: {"prompt": prompt, "answer": reg.NO_NUMBER}}}
    return reg.prompt_review({entry.name: entry}, {}, reads)


def _item(key: str, part: str, match: str) -> dict:
    return {"key": key, "part": part, "match": match}


def test_prompts_that_may_give_the_answer_are_listed():
    entry = _rate()
    assert _prompt_items(entry) == []
    # (a) the value in the description
    assert _prompt_items(entry, "the rate, about -317.25") == [
        _item("demo_rate", "description", "value")
    ]
    # (b) five consecutive words of the quote in the description
    assert _prompt_items(entry, "it says In Every Trial of the set somewhere") == [
        _item("demo_rate", "description", "quote words")
    ]
    assert _prompt_items(entry, "it says every trial of the") == []
    # (c) a convention of either allowlist in the description
    assert _prompt_items(entry, "peak-to-peak stroke amplitude") == [
        _item("demo_rate", "description", "convention or qualifier")
    ]
    assert _prompt_items(entry, "the rate, as a Range") == [
        _item("demo_rate", "description", "convention or qualifier")
    ]
    assert _prompt_items(entry, "the rate, given as ≤ a bound") == [
        _item("demo_rate", "description", "convention or qualifier")
    ]
    assert _prompt_items(entry, "the arrangement of the meanders") == []
    # the unit in the description
    assert _prompt_items(entry, "the rate in hz") == [
        _item("demo_rate", "description", "unit")
    ]
    assert _prompt_items(entry, "the rate in kHz units") == []
    # (d) the value directly before its unit in the locator
    assert _prompt_items(entry, locator="the sentence 'f = -317.25 Hz'") == [
        _item("demo_rate", "locator", "value")
    ]
    # (e) the entry's own convention in the locator
    assert _prompt_items(entry, locator="the column headed cycles per second") == [
        _item("demo_rate", "locator", "convention or qualifier")
    ]
    assert _prompt_items(entry, locator="the column headed peak-to-peak") == []
    assert _prompt_items(_rate(qualifier="<"), locator="the row marked <") == [
        _item("demo_rate", "locator", "convention or qualifier")
    ]
    assert _prompt_items(entry, locator="it says in every trial of the set") == [
        _item("demo_rate", "locator", "quote words")
    ]
    # (f) the file name is not read
    assert _prompt_items(entry, file="mean_x_-317.25_Hz.mat") == []
    # (g) a bare number in a locator is not the value with its unit
    three = _value(
        name="three",
        quantity="made_up_count",
        unit="",
        value=3,
        quote="3 runs",
        subject="dataset",
        species="not applicable",
        condition="dataset description",
    )
    assert _prompt_items(three, locator="Table 3, row 2") == []
    assert (
        _prompt_items(_value(value=3, quote="3 furlong"), locator="Table 3, row 2")
        == []
    )


def test_each_kind_of_match_in_a_prompt_is_its_own_item():
    entry = _rate()
    items = _prompt_items(
        entry,
        "the rate -317.25 in Hz, cycles per second",
        locator="the sentence 'f = -317.25 Hz' under cycles per second",
    )
    assert items == [
        _item("demo_rate", "description", "convention or qualifier"),
        _item("demo_rate", "description", "unit"),
        _item("demo_rate", "description", "value"),
        _item("demo_rate", "locator", "convention or qualifier"),
        _item("demo_rate", "locator", "value"),
    ]
    assert "-317.25" not in json.dumps(items) and "Hz" not in json.dumps(items)


def _statement_items(statement, question=None, locator=None):
    prompt = {
        "name": statement.name,
        "question": statement.question if question is None else question,
        "options": list(statement.options),
        "file": statement.file,
        "member": statement.member,
        "locator": statement.locator if locator is None else locator,
    }
    reads = {statement.source_id: {statement.name: {"prompt": prompt, "answer": {}}}}
    return reg.prompt_review({}, {statement.name: statement}, reads)


def test_statement_prompts_that_may_give_the_answer_are_listed():
    statement = _species()
    name = statement.name
    assert _statement_items(statement) == []
    # (h) the reading in the question
    assert _statement_items(
        statement, "Is the species D. hydei, as the title says?"
    ) == [_item(name, "question", "reading")]
    # (i) five consecutive words of the quote
    assert _statement_items(statement, "Flies were of the species what?") == [
        _item(name, "question", "quote words")
    ]
    # (j) the reading only inside its list of options
    for listed in (
        "Which species: D. hydei, D. melanogaster or not stated?",
        "Which species (D. melanogaster / D. hydei / not stated)?",
        "Which species? D. melanogaster OR D. hydei",
    ):
        assert _statement_items(statement, listed) == []
    assert _statement_items(
        statement,
        "Which species: D. hydei, D. melanogaster or not stated? (D. hydei is in the title)",
    ) == [_item(name, "question", "reading")]
    # The locator is read too.
    assert _statement_items(statement, locator="the sentence naming D. hydei") == [
        _item(name, "locator", "reading")
    ]
    assert _statement_items(
        statement, locator="flies were of the species named in it"
    ) == [_item(name, "locator", "quote words")]


def test_review_items_fail_no_check():
    sourced = _pair()
    statement = _species()
    reads = {"demo_paper": {}}
    for entry in sourced.values():
        reads["demo_paper"][entry.name] = {
            "prompt": _value_prompt(entry, description="the rate in Hz"),
            "answer": _value_answer(entry),
        }
    statement_reads = _statement_reads(statement)["demo_paper"]
    reads["demo_paper"].update(statement_reads)
    assert len(reg.disagreement_review(sourced)) == 1
    assert len(reg.prompt_review(sourced, {statement.name: statement}, reads)) == 2
    assert _check(sourced, statements=[statement]) == []
    assert (
        reg.second_read_problems(sourced, {}, {statement.name: statement}, reads) == []
    )
    assert reg.value("rate_a", sourced, {}) == -318.5
    assert reg.value("rate_b", sourced, {}) == -317.25


@pytest.mark.parametrize(
    "locator",
    [
        "src/p3d/solver.cpp:12",
        "model_p2.xml:7",
        "docs/page1.md:3",
        "a/pp2/x.py:1",
        "lib/p4est.h:10",
        "P1 cross, Methods",
        "group P2 animals",
        "Fig 2B, p. 6",
        "Eq 3 on p. 4",
        "Results, p. 5, 2nd para",
        "page 4, right-hand col.",
        "p. 3, Figs. 2 and 3",
        "p. 2, Tables 1 and 2",
        "Sect. 2, p. 3",
        "p. 9, eqn 4",
        "p. 12, § 3",
    ],
)
def test_locators_the_page_rule_does_not_refuse(locator):
    assert reg._locator_problem(locator) is None


@pytest.mark.parametrize(
    "locator",
    [
        "p. 12",
        "P. 12",
        "p.12",
        "p 12",
        "pp. 12–14",
        "page 12",
        "pages 3 and 4",
        "pg 12",
        "(p. 12)",
        "p. xii",
        "page IV",
        "p. S4",
        "(12)",
        "#12",
        "12–14",
        "Results, p. 5",
        "p. 12, online",
        "p. 12, intersection",
        "p. 12, tableau",
        "page 5 tablet",
        "p. 12, linear fit",
        "p. 12, cellular",
        "p. 12, rowing",
        "p. 3, columnar",
        "p. 12, legendary",
        "p. 12, figurative",
    ],
)
def test_locators_that_name_only_a_page_are_refused(locator):
    assert "only a page" in reg._locator_problem(locator)


@pytest.mark.parametrize(
    "inventories",
    [
        {"demo": {"files": [{"name": "a.txt", "bytes": True, "sha256": "@"}]}},
        {"demo": {"files": [{"name": "a.txt", "bytes": 1.0, "sha256": "@"}]}},
        {"demo": {"files": ["a.txt"]}},
        {"demo": {"files": "a.txt"}},
        {"demo": ["a.txt"]},
        {"demo": {"files": [{"name": "a.txt", "bytes": 1, "sha256": 5}]}},
    ],
    ids=["bool", "float", "text record", "text files", "list inventory", "sha"],
)
def test_a_malformed_inventory_record_verifies_nothing(tmp_path, inventories):
    (tmp_path / "a.txt").write_bytes(b"x")
    digest = hashlib.sha256(b"x").hexdigest()
    text = json.dumps(inventories).replace('"@"', json.dumps(digest))
    with pytest.raises(ValueError, match="bytes|sha256"):
        reg._verify_against_inventory(
            json.loads(text), "demo", "a.txt", tmp_path / "a.txt"
        )
    good = {"demo": {"files": [{"name": "a.txt", "bytes": 1, "sha256": digest}]}}
    reg._verify_against_inventory(good, "demo", "a.txt", tmp_path / "a.txt")


# ----------------------------------------------------------------------------------------------
# read_blob (fly-data-loaders: "Git reads go through the hardened reader")
# ----------------------------------------------------------------------------------------------


@needs_reading_git
def test_read_blob_returns_the_committed_bytes_without_fetching(clone, tmp_path):
    repo, commit = clone
    # A replace ref over the blob, and a promisor remote whose upload-pack command leaves a
    # marker when git runs it to fetch a missing object.
    forged = repo / "forged.txt"
    forged.write_bytes(FORGED)
    forged_blob = _git(repo, "hash-object", "-w", str(forged))
    real_blob = _git(repo, "rev-parse", f"{commit}:a/model.xml")
    _git(repo, "replace", real_blob, forged_blob)
    marker = tmp_path / "marker"
    script = tmp_path / "fetch.sh"
    script.write_text(
        f'#!/bin/sh\necho ran > "{marker.as_posix()}"\nexit 1\n', encoding="utf-8"
    )
    _git(repo, "config", "extensions.partialClone", "origin")
    _git(repo, "config", "remote.origin.url", (tmp_path / "nowhere").resolve().as_uri())
    _git(repo, "config", "remote.origin.promisor", "true")
    _git(repo, "config", "remote.origin.uploadpack", f"sh {script.as_posix()}")
    _git(repo, "config", "protocol.file.allow", "always")
    missing = "1" * 40
    # Positive controls: plain git shows the forged bytes, and runs the command for the missing
    # commit.
    assert "forged line" in _git(repo, "show", f"{commit}:a/model.xml")
    subprocess.run(
        ["git", "show", f"{missing}:a/model.xml"],
        cwd=repo,
        capture_output=True,
        check=False,
    )
    assert marker.exists()
    marker.unlink()
    assert reg.read_blob(repo, commit, "a/model.xml") == CLONE_TEXT.encode("utf-8")
    assert not marker.exists()
    with pytest.raises(reg.ReadError):
        reg.read_blob(repo, missing, "a/model.xml")
    assert not marker.exists()


def test_a_blob_that_cannot_be_read_raises_the_public_value_error():
    assert issubclass(reg.ReadError, ValueError)
    assert not reg.ReadError.__name__.startswith("_")


# ----------------------------------------------------------------------------------------------
# New unit spellings (fly-data-loaders: "Units are converted in one module")
# ----------------------------------------------------------------------------------------------

NEW_SPELLINGS = [
    ("m/s", "m/s", "length/time"),
    ("cm/s", "cm/s", "length/time"),
    ("mm/s", "mm/s", "length/time"),
    ("deg/s", "deg/s", "angle/time"),
    ("m^2", "m^2", "length^2"),
    ("cm^2", "cm^2", "length^2"),
    ("mm^2", "mm^2", "length^2"),
    ("m^4", "m^4", "length^4"),
    ("mm^4", "mm^4", "length^4"),
    ("N", "N", "mass*length/time^2"),
    ("mN", "mN", "mass*length/time^2"),
    ("uN", "uN", "mass*length/time^2"),
    ("\N{MICRO SIGN}N", "uN", "mass*length/time^2"),
    ("\N{GREEK SMALL LETTER MU}N", "uN", "mass*length/time^2"),
    ("dyn", "dyn", "mass*length/time^2"),
    ("N m", "N m", "mass*length^2/time^2"),
    ("N\N{MIDDLE DOT}m", "N m", "mass*length^2/time^2"),
    ("N mm", "N mm", "mass*length^2/time^2"),
    ("N\N{MIDDLE DOT}mm", "N mm", "mass*length^2/time^2"),
    ("mN mm", "mN mm", "mass*length^2/time^2"),
    ("mN\N{MIDDLE DOT}mm", "mN mm", "mass*length^2/time^2"),
    ("dyn cm", "dyn cm", "mass*length^2/time^2"),
    ("dyn\N{MIDDLE DOT}cm", "dyn cm", "mass*length^2/time^2"),
]


@pytest.mark.parametrize(("spelling", "canonical", "dimension"), NEW_SPELLINGS)
def test_new_spellings_normalise(spelling, canonical, dimension):
    assert reg.normalise_unit(spelling) == canonical
    assert reg.UNIT_ALIASES[spelling] == reg.Unit(canonical, dimension)


def test_the_two_micro_signs_are_different_characters():
    micro, mu = NEW_SPELLINGS[12][0], NEW_SPELLINGS[13][0]
    assert [ord(micro[0]), ord(mu[0])] == [0xB5, 0x3BC]


def test_an_entry_in_degrees_per_second_is_refused():
    # rad/s, the same dimension, is accepted: the refusal is of deg/s itself.
    assert _rate(unit="rad/s", convention="angular", quote="-317.25 rad/s").unit == (
        "rad/s"
    )
    with pytest.raises(ValueError, match=r"deg/s.*loader units only"):
        _rate(unit="deg/s", convention="angular", quote="-317.25 deg/s")
