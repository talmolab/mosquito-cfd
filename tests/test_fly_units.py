"""Tests for ``mosquito_cfd.fly.units`` (add-fly-data-loaders, group 2).

Spec requirement: "Units are converted in one module". Every number is made up; the known answers
are literals worked out by hand in CGS from the made-up inputs.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from mosquito_cfd.fly import registry as reg
from mosquito_cfd.fly import units
from mosquito_cfd.fly.registry import FlyValue

DEG = math.pi / 180

# Every canonical unit of the registry's table -> (CGS unit, k with factor 10.0 ** k, or "deg"
# for math.pi / 180). Written here from the definitions of the units, not read from the module.
EXPECTED_FACTORS = {
    "s": ("s", 0),
    "ms": ("s", -3),
    "us": ("s", -6),
    "Hz": ("Hz", 0),
    "kHz": ("Hz", 3),
    "s^-1": ("s^-1", 0),
    "fps": ("fps", 0),
    "rad/s": ("rad/s", 0),
    "deg/s": ("rad/s", "deg"),
    "deg": ("rad", "deg"),
    "rad": ("rad", 0),
    "m": ("cm", 2),
    "cm": ("cm", 0),
    "mm": ("cm", -1),
    "um": ("cm", -4),
    "kg": ("g", 3),
    "g": ("g", 0),
    "mg": ("g", -3),
    "ug": ("g", -6),
    "kg/m^3": ("g/cm^3", -3),
    "g/cm^3": ("g/cm^3", 0),
    "Pa s": ("g/(cm s)", 1),
    "mPa s": ("g/(cm s)", -2),
    "g/(cm s)": ("g/(cm s)", 0),
    "m^2/s": ("cm^2/s", 4),
    "cSt": ("cm^2/s", -2),
    "m/s^2": ("cm/s^2", 2),
    "cm/s^2": ("cm/s^2", 0),
    "kg m^2": ("g cm^2", 7),
    "g cm^2": ("g cm^2", 0),
    "m/s": ("cm/s", 2),
    "cm/s": ("cm/s", 0),
    "mm/s": ("cm/s", -1),
    "m^2": ("cm^2", 4),
    "cm^2": ("cm^2", 0),
    "mm^2": ("cm^2", -2),
    "m^4": ("cm^4", 8),
    "mm^4": ("cm^4", -4),
    "N": ("dyn", 5),
    "mN": ("dyn", 2),
    "uN": ("dyn", -1),
    "dyn": ("dyn", 0),
    "N m": ("dyn cm", 7),
    "N mm": ("dyn cm", 4),
    "mN mm": ("dyn cm", 1),
    "dyn cm": ("dyn cm", 0),
    # A percentage converts to a plain fraction, whose unit is empty.
    "%": ("", -2),
}


def _canonical_units() -> set[str]:
    return {unit.canonical for unit in reg.UNIT_ALIASES.values()}


def test_the_expected_table_names_every_canonical_unit():
    assert set(EXPECTED_FACTORS) == _canonical_units()


@pytest.mark.parametrize("unit", sorted(EXPECTED_FACTORS))
def test_factors_are_exact_and_keep_the_dimension(unit):
    cgs_unit, k = EXPECTED_FACTORS[unit]
    factor = DEG if k == "deg" else 10.0**k
    converted, got_unit = units.to_cgs(1.0, unit)
    assert got_unit == cgs_unit
    assert converted == factor
    assert units.FACTORS[unit] == (cgs_unit, factor)
    assert units.dimension(cgs_unit) == reg.UNIT_ALIASES[unit].dimension


@pytest.mark.parametrize(
    ("value", "unit", "expected", "expected_unit"),
    [
        (-12.5, "mm", -1.25, "cm"),
        (
            np.array([-90.0, 0.0, 180.0]),
            "deg",
            np.array([-math.pi / 2, 0.0, math.pi]),
            "rad",
        ),
        (-36.0, "deg/s", -math.pi / 5, "rad/s"),
        (0.25, "kHz", 250.0, "Hz"),
        (-7.0, "s^-1", -7.0, "s^-1"),
        (3.0, "frames per second", 3.0, "fps"),
    ],
)
def test_negative_values_arrays_and_rates_convert(value, unit, expected, expected_unit):
    converted, got_unit = units.to_cgs(value, unit)
    assert got_unit == expected_unit
    np.testing.assert_allclose(converted, expected, rtol=1e-15, atol=0)
    assert np.sign(converted).tolist() == np.sign(expected).tolist()


def test_an_array_is_returned_as_a_new_float_array():
    stored = np.array([1, -2, 3], dtype=np.int16)
    converted, unit = units.to_cgs(stored, "mm")
    assert unit == "cm"
    assert converted.dtype == np.float64
    np.testing.assert_allclose(converted, [0.1, -0.2, 0.3], rtol=1e-15)
    assert stored.tolist() == [1, -2, 3]


@pytest.mark.parametrize(
    "call",
    [
        lambda: units.to_cgs(1.0, "furlong"),
        lambda: units.to_cgs(True, "mm"),
        lambda: units.to_cgs("1.0", "mm"),
        lambda: units.to_cgs(np.array([True, False]), "mm"),
        lambda: units.reynolds_number((1.0, "m/s"), (1.0, "s"), (1.0, "cSt")),
        lambda: units.reynolds_number((1.0, "m/s"), (0.0, "mm"), (1.0, "cSt")),
        lambda: units.reynolds_number((1.0, "m/s"), (math.nan, "mm"), (1.0, "cSt")),
        lambda: units.reynolds_number((True, "m/s"), (1.0, "mm"), (1.0, "cSt")),
        lambda: units.reynolds_number((1.0, "m/s"), (1.0, "mm"), (-1.0, "cSt")),
        lambda: units.reynolds_number((1.0, "m/s"), (1.0, "mm"), (1.0, "m/s")),
        lambda: units.reduced_frequency((1.0, "Hz"), (1.0, "mm"), (math.inf, "m/s")),
    ],
    ids=[
        "unknown unit",
        "bool value",
        "string value",
        "bool array",
        "length scale in seconds",
        "zero scale",
        "nan scale",
        "True as a speed",
        "negative viscosity",
        "viscosity of the wrong dimension",
        "infinite speed",
    ],
)
def test_unsupported_or_mismatched_input_is_refused(call):
    with pytest.raises(ValueError):
        call()


@pytest.mark.parametrize("unit", ["rad/s", "deg/s", "s^-1", "1/s", "fps"])
def test_reduced_frequency_takes_only_a_cyclic_frequency_unit(unit):
    with pytest.raises(ValueError, match="Hz or kHz"):
        units.reduced_frequency((1.0, unit), (1.0, "mm"), (1.0, "m/s"))


_SCALES = {"length": (2.0, "mm"), "time": (4.0, "ms"), "mass": (5.0, "mg")}


@pytest.mark.parametrize(
    ("unit", "reason"),
    [
        ("rad/s", "holds an angle"),
        ("deg", "holds an angle"),
        ("Hz", "rate"),
        ("s^-1", "rate"),
        ("fps", "rate"),
        ("mm/deg", "holds an angle"),
    ],
)
def test_nondimensionalise_refuses_angles_and_rates(monkeypatch, unit, reason):
    monkeypatch.setitem(reg.UNIT_ALIASES, "mm/deg", reg.Unit("mm/deg", "length/angle"))
    with pytest.raises(ValueError, match=reason):
        units.nondimensionalise(1.0, unit, **_SCALES)


@pytest.mark.parametrize(
    "scales",
    [
        {**_SCALES, "length": (2.0, "s")},
        {**_SCALES, "time": (4.0, "mg")},
        {**_SCALES, "mass": (5.0, "mm")},
        {**_SCALES, "mass": (0.0, "mg")},
        {**_SCALES, "time": (math.nan, "ms")},
        {**_SCALES, "length": (True, "mm")},
    ],
    ids=["length", "time", "mass", "zero", "nan", "bool"],
)
def test_nondimensionalise_refuses_bad_scales(scales):
    with pytest.raises(ValueError):
        units.nondimensionalise(1.0, "mN", **scales)


def test_nondimensionalise_refuses_a_dimension_it_cannot_split(monkeypatch):
    monkeypatch.setitem(reg.UNIT_ALIASES, "furlong", reg.Unit("furlong", "furlongs"))
    monkeypatch.setitem(units.FACTORS, "furlong", ("furlong", 1.0))
    with pytest.raises(ValueError, match="cannot split"):
        units.nondimensionalise(1.0, "furlong", **_SCALES)


# Made-up inputs and their hand evaluation in CGS:
#   speed 2.5 m/s = 250 cm/s, length 4 mm = 0.4 cm, viscosity 0.5 cSt = 0.005 cm^2/s
#     Re = 250 * 0.4 / 0.005 = 20000
#   frequency 0.25 kHz = 250 Hz, length 3 mm = 0.3 cm, speed 1.5 m/s = 150 cm/s
#     k = pi * 250 * 0.3 / 150 = pi / 2
#   scales: length 2 mm = 0.2 cm, time 4 ms = 0.004 s, mass 5 mg = 0.005 g
#     force 3 mN = 300 dyn; force scale = 0.005 * 0.2 / 0.004^2 = 62.5 dyn; 300 / 62.5 = 4.8
#     density 1.2 kg/m^3 = 0.0012 g/cm^3; density scale = 0.005 / 0.2^3 = 0.625; ratio 0.00192
#     speed 2.5 m/s = 250 cm/s; speed scale = 0.2 / 0.004 = 50 cm/s; ratio 5
@pytest.mark.parametrize(
    ("speed", "length", "viscosity"),
    [
        ((2.5, "m/s"), (4.0, "mm"), (0.5, "cSt")),
        ((250.0, "cm/s"), (0.4, "cm"), (5e-7, "m^2/s")),
        ((2500.0, "mm/s"), (4e-3, "m"), (0.5, "mm^2/s")),
    ],
)
def test_reynolds_number_follows_its_definition(speed, length, viscosity):
    assert units.reynolds_number(speed, length, viscosity) == pytest.approx(
        20000.0, rel=1e-12
    )


@pytest.mark.parametrize(
    ("frequency", "length", "speed"),
    [
        ((0.25, "kHz"), (3.0, "mm"), (1.5, "m/s")),
        ((250.0, "Hz"), (0.3, "cm"), (150.0, "cm/s")),
        ((250.0, "hertz"), (3e-3, "m"), (1500.0, "mm/s")),
    ],
)
def test_reduced_frequency_follows_its_definition(frequency, length, speed):
    assert units.reduced_frequency(frequency, length, speed) == pytest.approx(
        1.5707963267948966, rel=1e-12
    )


@pytest.mark.parametrize(
    ("value", "unit", "scales", "expected"),
    [
        (3.0, "mN", _SCALES, 4.8),
        (
            3e-3,
            "N",
            {"length": (0.2, "cm"), "time": (4e-3, "s"), "mass": (5e-6, "kg")},
            4.8,
        ),
        (300.0, "dyn", _SCALES, 4.8),
        (1.2, "kg/m^3", _SCALES, 0.00192),
        (
            1.2e-3,
            "g/cm^3",
            {"length": (2e-3, "m"), "time": (4.0, "ms"), "mass": (5.0, "mg")},
            0.00192,
        ),
        (2.5, "m/s", _SCALES, 5.0),
        (-2.5, "m/s", _SCALES, -5.0),
    ],
)
def test_nondimensionalise_follows_its_definition(value, unit, scales, expected):
    got = units.nondimensionalise(value, unit, **scales)
    assert got == pytest.approx(expected, rel=1e-12)


def test_nondimensionalise_divides_an_array_element_by_element():
    got = units.nondimensionalise(np.array([3.0, -6.0]), "mN", **_SCALES)
    np.testing.assert_allclose(got, [4.8, -9.6], rtol=1e-12)


@pytest.fixture
def made_up_quantities(monkeypatch):
    monkeypatch.setitem(
        reg.QUANTITIES, "made_up_length", reg.Quantity("length", ("span",))
    )
    monkeypatch.setitem(
        reg.QUANTITIES, "made_up_angle", reg.Quantity("angle", ("tilt",))
    )


def _entry(**changes) -> FlyValue:
    base = {
        "name": "demo_length",
        "quantity": "made_up_length",
        "value": 12.5,
        "unit": "mm",
        "subject": "animal",
        "species": "D. hydei",
        "condition": "morphology",
        "source_id": "demo_paper",
        "locator": "Table 2, row 3, column 4",
        "quote": "span 12.5 mm",
        "file": "main.pdf",
    }
    base.update(changes)
    return FlyValue(**base)


def test_registry_values_convert_through_the_registry_s_refusals(made_up_quantities):
    entries = [
        _entry(),
        _entry(
            name="demo_list",
            quantity="made_up_angle",
            value=-45.0,
            unit="deg",
            convention="peak-to-peak",
            quote="tilts of 10, -45 and 90 deg",
            element=1,
            list_start=0,
            of_length=3,
        ),
        _entry(name="unknown", value=None, quote="", note="printed only in a figure"),
        _entry(name="approximate", qualifier="≈"),
        _entry(name="overridden", effective="overridden", override_locator="a/b.py:3"),
        _entry(name="grouped", conflict_group="made_up_group"),
    ]
    sourced = {entry.name: entry for entry in entries}
    value, unit = units.registry_cgs("demo_length", sourced)
    assert unit == "cm"
    assert value == pytest.approx(1.25, rel=1e-15)
    value, unit = units.registry_cgs("demo_list", sourced)
    assert unit == "rad"
    assert value == pytest.approx(-math.pi / 4, rel=1e-15)
    for name in ("unknown", "approximate", "overridden", "grouped"):
        with pytest.raises(ValueError, match=name) as caught:
            units.registry_cgs(name, sourced)
        with pytest.raises(ValueError) as direct:
            reg.value(name, sourced)
        assert str(caught.value) == str(direct.value)
