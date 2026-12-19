"""Tests for the Database S1 checks, ``mosquito_cfd.fly.checks_muijres_s1`` (add-fly-data-loaders).

Spec requirement: "The Database S1 checks", with its scenarios. The pass, fail and boundary cases
of every check are in ``tests/_fly_check_cases.py``; this file holds the family's definition
tests and the scenarios that need more than one case. Every number is made up.
"""

from __future__ import annotations

import math

import _fly_s1_synthetic as syn
import numpy as np
import pytest
from _fly_check_cases import registry_in_place

from mosquito_cfd.fly import checks
from mosquito_cfd.fly import checks_muijres_s1 as s1_checks
from mosquito_cfd.fly.checks_muijres_s1 import ROBOT_ANGLES

S1 = "load_muijres_s1"

# Each check's settled fields, written from its Settles line in the spec: (class, field, unit or
# the recorded value naming the unit).
SETTLED = {
    "s1_settings_vs_print": {("S1Settings", "fps", "fps"), ("MuijresS1", "t", "s")},
    "s1_robot_steady_force_weight": {("S1ForceModulations", "Fz_norm_all", "1")},
    "s1_robot_kinematics_table_s1": {
        ("S1ForceModulations", "stroke", "deg"),
        ("S1ForceModulations", "deviation", "deg"),
        ("S1ForceModulations", "rotation", "deg"),
    },
    "s1_robot_frequency": {("S1ForceModulations", "t_NOfreq", "s")},
    "s1_fly_wing_angles": {
        ("S1Sequence", "stroke_L", "unit_L"),
        ("S1Sequence", "dev_L", "unit_L"),
        ("S1Sequence", "pitch_L", "unit_L"),
        ("S1Sequence", "stroke_R", "unit_R"),
        ("S1Sequence", "dev_R", "unit_R"),
        ("S1Sequence", "pitch_R", "unit_R"),
    },
    "s1_body_pitch": {("S1Sequence", "qbody", "1")},
    "s1_robot_constant_offset": set(),
    "s1_robot_torque_slopes": set(),
    "s1_robot_reynolds_reproduction": set(),
    "s1_robot_operating_point": set(),
}

# The family's numeric conditions, by check.
NUMERIC = {
    "s1_settings_vs_print": {"frame_rate", "time_step"},
    "s1_robot_steady_force_weight": {"steady_column", "weight"},
    "s1_robot_kinematics_table_s1": {"agreement", "margin"},
    "s1_robot_frequency": {"frequency"},
    "s1_fly_wing_angles": {"agreement", "margin"},
    "s1_body_pitch": {"agreement", "margin"},
}


def _definitions():
    checks.discover()
    return {
        check_id: checks.DEFINED[check_id]
        for check_id in checks.DEFINED
        if checks.DEFINED[check_id].module == "mosquito_cfd.fly.checks_muijres_s1"
    }


def test_the_family_defines_the_checks_the_spec_names():
    assert set(_definitions()) == set(SETTLED)


def test_each_check_settles_the_fields_of_its_settles_line():
    for check_id, definition in _definitions().items():
        settled = {
            (s.result_class.__name__, s.field, s.unit or s.unit_value)
            for s in definition.settles
        }
        assert settled == SETTLED[check_id], check_id
        assert all(s.grades == "unit and sign" for s in definition.settles)


def test_the_numeric_conditions_are_the_spec_s():
    numeric = {
        check_id: {c.name for c in definition.conditions if c.numeric}
        for check_id, definition in _definitions().items()
        if definition.conditions
    }
    assert numeric == NUMERIC
    margin = next(
        c for c in _definitions()["s1_fly_wing_angles"].conditions if c.name == "margin"
    )
    assert margin.bounds == 2


def _run(check_id, result, sourced=None):
    checks.discover()
    with registry_in_place(syn.sourced() if sourced is None else sourced):
        return checks.DEFINED[check_id].function(**{S1: result})


# ----------------------------------------------------------------------------------------------
# s1_fly_wing_angles: the rule, restated, and its scenarios
# ----------------------------------------------------------------------------------------------


def _restated_mean(result, side, series):
    """The mean wingbeat of one wing, by the spec's splitting and averaging rule."""
    half = math.floor(syn.FPS / syn.FREQUENCY / 2)
    phases = np.arange(100) / 100
    beats = []
    for key, sequence in result.sequences.items():
        rising = np.flatnonzero(result.teta[:, key] > result.teta[0, key])
        if rising.size == 0:
            continue
        stimulus = rising[0]
        stroke = getattr(sequence, f"stroke_{side}")
        starts = [
            i
            for i in range(half, stroke.size - half)
            if stroke[i] == stroke[i - half : i + half + 1].max()
        ]
        for first, last in zip(starts, starts[1:], strict=False):
            if int(sequence.wing_start) + last >= stimulus:
                continue
            x = first + phases * (last - first)
            beats.append(
                {
                    name: np.interp(
                        x, np.arange(stroke.size), getattr(sequence, f"{name}_{side}")
                    )
                    for name, _ in syn.FLY_ANGLES
                }
            )
    return {
        name: np.mean([b[name] for b in beats], axis=0) for name, _ in syn.FLY_ANGLES
    }, len(beats)


def _stored_six_ways():
    radians = dict(syn.CORRECT, k=syn.RADIANS)
    return {
        "radians": ({"L": radians, "R": radians}, {"start": "max", "unit": "rad"}),
        "no-pitch-offset": (
            {"L": dict(syn.CORRECT, offset=0.0), "R": dict(syn.CORRECT, offset=0.0)},
            {"offset": 0},
        ),
        "deviation-reversed": (
            {
                side: dict(syn.CORRECT, signs={"stroke": 1, "dev": -1, "pitch": 1})
                for side in "LR"
            },
            {"signs": (1, -1, 1)},
        ),
        "stroke-reversed": (
            {
                side: dict(syn.CORRECT, signs={"stroke": -1, "dev": 1, "pitch": 1})
                for side in "LR"
            },
            {"start": "min", "signs": (-1, 1, 1)},
        ),
        "mixed-units": ({"L": syn.CORRECT, "R": radians}, {}),
        "correct": (
            {"L": syn.CORRECT, "R": syn.CORRECT},
            {"start": "max", "signs": (1, 1, 1), "offset": 90, "unit": "deg"},
        ),
    }


def _six_way_result(stores):
    sequences = [
        syn.sequence((96, 104, 100, 98, 102), stores=stores),
        syn.sequence((102, 97, 100, 103, 99), stores=stores, wing_start=7),
    ]
    return syn.result(sequences, [600, 620])


@pytest.mark.parametrize("way", list(_stored_six_ways()))
def test_the_stored_convention_is_chosen_each_way(way):
    stores, expected = _stored_six_ways()[way]
    result = _six_way_result(stores)
    outcome = _run("s1_fly_wing_angles", result)
    assert outcome.result == "pass", outcome
    values = outcome.values
    for side in "LR":
        if "start" in expected:
            assert values[f"start_{side}"] == expected["start"]
        if "signs" in expected:
            got = tuple(values[f"s_{name}_{side}"] for name, _ in syn.FLY_ANGLES)
            assert got == expected["signs"]
        if "offset" in expected:
            assert values[f"o_{side}"] == expected["offset"]
        if "unit" in expected:
            assert values[f"unit_{side}"] == expected["unit"]
        store = stores[side]
        assert values[f"k_{side}"] == store["k"]
    if way == "mixed-units":
        assert values["unit_L"] == "deg" and values["unit_R"] == "rad"
    if way == "correct":
        for side in "LR":
            mean, count = _restated_mean(result, side, syn.SERIES)
            best = syn.candidate_scores(mean, syn.SERIES)[0][1]
            assert values[f"wingbeats_{side}"] == count
            for name, _ in syn.FLY_ANGLES:
                assert values[f"score_{name}_{side}"] == pytest.approx(
                    best["scores"][name], rel=0, abs=1e-9
                )


def _odd(names):
    return {
        angle: syn.odd_only(s) if angle in names else s
        for angle, s in syn.SERIES.items()
    }


@pytest.mark.parametrize(
    ("odd", "signs", "result", "start"),
    [
        pytest.param(
            ("stroke",),
            {"stroke": -1, "dev": 1, "pitch": 1},
            "pass",
            "min",
            id="stroke",
        ),
        pytest.param(
            ("stroke", "deviation", "rotation"),
            {"stroke": -1, "dev": 1, "pitch": 1},
            "fail",
            None,
            id="all-reversed",
        ),
        pytest.param(
            ("stroke", "deviation", "rotation"),
            {"stroke": 1, "dev": 1, "pitch": 1},
            "fail",
            None,
            id="all-correct",
        ),
    ],
)
def test_only_a_fully_odd_wingbeat_cannot_fix_the_stroke_sign(
    odd, signs, result, start
):
    series = _odd(odd)
    store = dict(syn.CORRECT, signs=signs)
    sequences = [
        syn.sequence(
            (96, 104, 100, 98, 102), series=series, stores={"L": store, "R": store}
        ),
        syn.sequence(
            (102, 97, 100, 103, 99),
            series=series,
            stores={"L": store, "R": store},
            wing_start=7,
        ),
    ]
    outcome = _run(
        "s1_fly_wing_angles", syn.result(sequences, [600, 620]), syn.sourced(series)
    )
    assert outcome.result == result
    if result == "pass":
        assert outcome.values["start_L"] == start and outcome.values["s_stroke_L"] == -1
    else:
        assert "margin" in outcome.failed


@pytest.mark.parametrize(
    ("stimulus", "late_beats"),
    [
        # The last wingbeat of ``late`` ends at its local sample 60 + 500 = 560, which is sample
        # 567 of the grid, since its wing span starts at 7. It is taken only when it ends
        # strictly before the stimulus's first sample, counted on the grid.
        pytest.param(540, 4, id="stimulus-inside-the-last-beat"),
        pytest.param(565, 4, id="ends-after-the-stimulus-on-the-grid-not-locally"),
        pytest.param(567, 4, id="ends-at-the-stimulus"),
        pytest.param(568, 5, id="ends-just-before-the-stimulus"),
    ],
)
def test_wingbeats_are_taken_only_before_the_stimulus(stimulus, late_beats):
    durations = (96, 104, 100, 98, 102)
    never = syn.sequence(durations)
    late = syn.sequence(durations, wing_start=7)
    early = syn.sequence(durations, lead=30, wing_start=5)
    result = syn.result([never, late, early], [None, stimulus, 620])
    outcome = _run("s1_fly_wing_angles", result)
    # never: none; early: its last four of five (the first maximum's window starts before the
    # valid span).
    assert outcome.values["wingbeats_L"] == late_beats + 4
    assert outcome.values["wingbeats_R"] == late_beats + 4
    with pytest.raises(ValueError, match="no usable wingbeat"):
        _run("s1_fly_wing_angles", syn.result([never], [None]))


# ----------------------------------------------------------------------------------------------
# s1_robot_constant_offset
# ----------------------------------------------------------------------------------------------

LENGTHS = (60, 50, 40, 30, 24)
RATIOS = np.array([60 / n for n in LENGTHS])
NOISE = np.array([0.004, -0.003, 0.002, -0.004, 0.001])

FREQUENCY_SERIES = {
    "quadratic": 0.8 * RATIOS**2 + NOISE,
    "constant": 0.8 * RATIOS**2 + 0.3 + NOISE,
    "power": 0.8 * RATIOS**1.7 + NOISE,
    "negative": -(0.8 * RATIOS**2.3) + NOISE,
    "sign-changing": 0.5 * RATIOS**2 - 1.2 + NOISE,
}


def _closed_form(x, y):
    design = np.stack([x, np.ones_like(x)], axis=1)
    (a, b), rss, *_ = np.linalg.lstsq(design, y, rcond=None)
    residuals = y - design @ np.array([a, b])
    s2 = float(residuals @ residuals) / (x.size - 2)
    covariance = s2 * np.linalg.inv(design.T @ design)
    return a, b, math.sqrt(covariance[0, 0]), math.sqrt(covariance[1, 1])


@pytest.mark.parametrize("name", list(FREQUENCY_SERIES))
def test_the_frequency_series_report_follows_its_definitions(name, monkeypatch):
    import scipy.optimize
    from scipy.optimize import curve_fit

    starts = []

    def spy(function, x, y, p0, **kwargs):
        starts.append(tuple(p0))
        return curve_fit(function, x, y, p0=p0, **kwargs)

    # The check imports curve_fit when it fits, so the spy is the one it reaches.
    monkeypatch.setattr(scipy.optimize, "curve_fit", spy)
    means = FREQUENCY_SERIES[name]
    force = syn.frequency_series(
        {"Fz": list(means), "My": list(means)}, lengths=LENGTHS, steady=60, spacing=0.5
    )
    outcome = _run("s1_robot_constant_offset", syn.result(force=force))
    monkeypatch.undo()
    values = outcome.values
    np.testing.assert_allclose(values["ratios"], RATIOS, rtol=1e-12)
    a, b, a_se, b_se = _closed_form(RATIOS**2, means)
    for component in ("Fz", "My"):
        got = [
            values[f"{component}_quadratic_{key}"] for key in ("a", "b", "a_se", "b_se")
        ]
        np.testing.assert_allclose(got, [a, b, a_se, b_se], rtol=1e-9)
        fitted = values[f"{component}_power_law_fitted"]
        if name == "sign-changing":
            assert fitted == 0 and values[f"{component}_power_law_a"] == []
            continue
        assert fitted == 1
        slope, intercept = np.polyfit(np.log(RATIOS), np.log(np.abs(means)), 1)
        start = (np.sign(means[0]) * math.exp(intercept), slope)
        # Each component is fitted once, from the start the definition names.
        np.testing.assert_allclose(starts.pop(0), start, rtol=1e-12)
        (expected_a, expected_p), _ = curve_fit(
            lambda r, a, p: a * r**p, RATIOS, means, p0=start
        )
        np.testing.assert_allclose(
            [
                values[f"{component}_power_law_a"][0],
                values[f"{component}_power_law_p"][0],
            ],
            [expected_a, expected_p],
            rtol=1e-6,
        )
        if name == "negative":
            assert values[f"{component}_power_law_a"][0] < 0
    assert starts == []


# ----------------------------------------------------------------------------------------------
# s1_robot_operating_point and s1_robot_reynolds_reproduction
# ----------------------------------------------------------------------------------------------

ROBOT_RE = 2 * 30 * math.radians(150) * 0.2 * 8 / 0.9
FLY_RE = 2 * 0.25 * math.radians(136) * 12.5 * 0.08 / 0.15
FLY_GEOMETRY = ("muijres_2014_animal_wing_length", "muijres_2014_animal_mean_chord")
ROBOT_FREQUENCY = "muijres_2014_robot_flapping_frequency"


@pytest.mark.parametrize("fly", [True, False], ids=["fly-printed", "fly-not-printed"])
@pytest.mark.parametrize(
    "robot", [True, False], ids=["robot-printed", "robot-not-printed"]
)
def test_the_operating_point_covers_both_branches(fly, robot):
    drop = ()
    if not fly:
        drop += FLY_GEOMETRY
    if not robot:
        drop += (ROBOT_FREQUENCY,)
    sourced = syn.sourced(drop=drop, **syn.BOTH_BRANCHES)
    values = _run("s1_robot_operating_point", syn.result(), sourced).values
    assert values["fly_geometry_printed"] == int(fly)
    assert values["robot_frequency_printed"] == int(robot)
    assert values["fly_reynolds_number"] == pytest.approx(
        [FLY_RE] if fly else [], rel=1e-12
    )
    assert values["robot_reynolds_number"] == pytest.approx(
        [ROBOT_RE] if robot else [], rel=1e-12
    )


def test_an_unprinted_entry_closes_its_branch_like_a_missing_one():
    # The committed registry's 2014 robot frequency and fly geometry print no value.
    changes = {
        name: fields
        for name, fields in syn.BOTH_BRANCHES.items()
        if name not in (ROBOT_FREQUENCY, *FLY_GEOMETRY)
    }
    values = _run(
        "s1_robot_operating_point", syn.result(), syn.sourced(**changes)
    ).values
    assert (
        values["fly_geometry_printed"] == 0 and values["robot_frequency_printed"] == 0
    )


PEAK_TO_PEAK = 2 * 30 * math.radians(150) * 0.25 * 8 / 0.9


@pytest.mark.parametrize(
    ("convention", "value"),
    [("peak-to-peak", 150), ("half-amplitude", 75), ("absolute", 150)],
)
def test_the_reynolds_reproduction_reads_the_amplitude_convention(convention, value):
    sourced = syn.sourced(
        elzinga_2012_robot_stroke_amplitude={
            "value": value,
            "quote": f"{value}°",
            "convention": convention,
        }
    )
    if convention == "absolute":
        with pytest.raises(ValueError, match="elzinga_2012_robot_stroke_amplitude"):
            _run("s1_robot_reynolds_reproduction", syn.result(), sourced)
        return
    values = _run("s1_robot_reynolds_reproduction", syn.result(), sourced).values
    assert values["reynolds_peak_to_peak"] == pytest.approx(PEAK_TO_PEAK, rel=1e-12)
    assert values["reynolds_half_amplitude"] == pytest.approx(
        PEAK_TO_PEAK / 2, rel=1e-12
    )


# ----------------------------------------------------------------------------------------------
# Malformed inputs: each raises naming the field, since no condition can grade it
# ----------------------------------------------------------------------------------------------


def _with(change):
    """A default synthetic result with ``change`` applied to it."""
    result = syn.result()
    change(result)
    return result


def _set_fps(value):
    def change(result):
        result.settings.fps = np.array(value)

    return change


def _nan_in_first_body_span(result):
    time = result.t.copy()
    time[int(result.sequences[0].body_start) + 5] = np.nan
    result.t = time


def _short_time_base(result):
    result.t = result.t[:10]


def _nan_level(result):
    result.force.force_norm = np.array([np.nan, 1.0, 1.5])


def _zero_quaternion(result):
    qbody = result.sequences[0].qbody.copy()
    qbody[3] = 0.0
    result.sequences[0].qbody = qbody


def _equal_accelerations(result):
    result.roll = syn.torque_series(
        "Mx_norm_all", "roll_accel_norm", 0.02, (4.0, 4.0, 4.0)
    )


def _steady_time(make):
    def change(result):
        result.force.t_NOfreq = make(np.asarray(result.force.t_NOfreq, dtype=float))

    return change


def _roll_time_leading_nan(result):
    result.roll.t = np.concatenate([[np.nan], result.roll.t])


def _steady_entry(field, row, value):
    """Set one row of the steady (second) column of a ForceModulations trace."""

    def change(result):
        trace = np.array(getattr(result.force, field), dtype=float)
        trace[row, 1] = value
        setattr(result.force, field, trace)

    return change


def _quaternion_row(value):
    def change(result):
        qbody = result.sequences[0].qbody.copy()
        qbody[3, 0] = value
        result.sequences[0].qbody = qbody

    return change


def _wing_entry(field, value):
    def change(result):
        angles = np.array(getattr(result.sequences[0], field), dtype=float)
        angles[100] = value
        setattr(result.sequences[0], field, angles)

    return change


def _teta_starts_nan(result):
    teta = np.array(result.teta, dtype=float)
    teta[0, 0] = np.nan
    result.teta = teta


def _accelerations(values):
    def change(result):
        result.roll.roll_accel_norm = np.asarray(values, dtype=float)

    return change


def _viscosity_registry(name):
    """A synthetic registry, both operating-point branches open, with viscosity ``name`` zero."""

    def make():
        unit = "cSt" if "oil" in name else "m^2/s"
        zero = {name: {"value": 0.0, "quote": f"0 {unit}", "element": None}}
        return syn.sourced(**{**syn.BOTH_BRANCHES, **zero})

    return make


def _frequency_registry(value, branches=False):
    """A synthetic registry whose fly wingbeat frequency is ``value``."""

    def make():
        frequency = {
            "muijres_2014_animal_wingbeat_frequency": {
                "value": value,
                "spread": 0.25,
                "quote": f"at {value} ± 0.25 Hz",
            }
        }
        return syn.sourced(**(syn.BOTH_BRANCHES if branches else {}), **frequency)

    return make


# A deviation series that is zero at every phase, so no score can be scaled by it.
_CONSTANT_DEVIATION = {
    **syn.SERIES,
    "deviation": ((0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
}

MALFORMED = [
    pytest.param("s1_settings_vs_print", _set_fps(np.nan), None, "fps", id="fps-nan"),
    pytest.param("s1_settings_vs_print", _set_fps(0.0), None, "fps", id="fps-zero"),
    pytest.param("s1_settings_vs_print", _set_fps(np.inf), None, "fps", id="fps-inf"),
    pytest.param(
        "s1_settings_vs_print", _set_fps(-syn.FPS), None, "fps", id="fps-negative"
    ),
    pytest.param(
        "s1_settings_vs_print", _nan_in_first_body_span, None, "t:", id="t-nan-in-span"
    ),
    pytest.param(
        "s1_settings_vs_print", _short_time_base, None, "t:", id="t-shorter-than-a-span"
    ),
    pytest.param(
        "s1_robot_steady_force_weight", _nan_level, None, "force_norm", id="level-nan"
    ),
    pytest.param(
        "s1_robot_kinematics_table_s1",
        _nan_level,
        None,
        "force_norm",
        id="level-nan-kinematics",
    ),
    pytest.param(
        "s1_body_pitch", _zero_quaternion, None, "qbody", id="zero-quaternion"
    ),
    pytest.param(
        "s1_fly_wing_angles",
        lambda result: None,
        lambda: syn.sourced(series=_CONSTANT_DEVIATION),
        "deviation",
        id="constant-reference-series",
    ),
    pytest.param(
        "s1_robot_torque_slopes",
        _equal_accelerations,
        None,
        "roll_accel_norm",
        id="equal-abscissae",
    ),
    *(
        pytest.param(
            "s1_fly_wing_angles",
            _set_fps(value),
            None,
            "fps: the stored frame rate",
            id=f"wing-angles-fps-{label}",
        )
        for value, label in (
            (np.nan, "nan"),
            (0.0, "zero"),
            (np.inf, "inf"),
            (-syn.FPS, "negative"),
        )
    ),
    pytest.param(
        "s1_fly_wing_angles",
        lambda result: None,
        lambda: syn.sourced(
            muijres_2014_animal_wingbeat_frequency={
                "value": 0.0,
                "spread": 0.0,
                "quote": "at 0 ± 0 Hz",
            }
        ),
        "muijres_2014_animal_wingbeat_frequency",
        id="wing-angles-frequency-zero",
    ),
    *(
        pytest.param(
            check_id,
            lambda result: None,
            _frequency_registry(value, branches=check_id == "s1_robot_operating_point"),
            "muijres_2014_animal_wingbeat_frequency: not a positive finite frequency",
            id=f"{check_id}-frequency-{label}",
        )
        for check_id in ("s1_robot_frequency", "s1_robot_operating_point")
        for value, label in ((0.0, "zero"), (-3.5, "negative"))
    ),
    *(
        pytest.param(
            check_id,
            lambda result: None,
            _viscosity_registry(name),
            f"{name}: not a positive finite viscosity",
            id=f"{check_id}-{name.split('_')[0]}-viscosity-zero",
        )
        for check_id, name in (
            (
                "s1_robot_reynolds_reproduction",
                "elzinga_2012_robot_oil_kinematic_viscosity",
            ),
            ("s1_robot_operating_point", "elzinga_2012_robot_oil_kinematic_viscosity"),
            ("s1_robot_operating_point", "muijres_2014_animal_air_kinematic_viscosity"),
        )
    ),
    pytest.param(
        "s1_robot_frequency",
        _steady_time(lambda t: np.concatenate([[np.nan], t])),
        None,
        "steady period: a NaN comes before",
        id="steady-time-leading-nan",
    ),
    pytest.param(
        "s1_robot_steady_force_weight",
        _steady_time(lambda t: np.insert(t, 20, np.nan)),
        None,
        "steady period: a NaN comes before",
        id="steady-time-interior-nan",
    ),
    pytest.param(
        "s1_robot_frequency",
        _steady_time(lambda t: np.array([-1.7e308, 1.7e308])),
        None,
        "steady period: its time spacing is not a finite number",
        id="steady-time-infinite-spacing",
    ),
    pytest.param(
        "s1_robot_torque_slopes",
        _roll_time_leading_nan,
        None,
        "roll t: a NaN comes before",
        id="roll-time-leading-nan",
    ),
    pytest.param(
        "s1_robot_steady_force_weight",
        _steady_entry("Fz_norm_all", 5, np.inf),
        None,
        "Fz_norm_all: a valid row is not a finite number",
        id="force-inf",
    ),
    pytest.param(
        "s1_robot_kinematics_table_s1",
        _steady_entry("stroke", 5, np.inf),
        None,
        "stroke: a valid row is not a finite number",
        id="robot-stroke-inf",
    ),
    pytest.param(
        "s1_body_pitch",
        _quaternion_row(np.nan),
        None,
        "qbody: a body quaternion is not a finite number",
        id="quaternion-nan",
    ),
    pytest.param(
        "s1_body_pitch",
        _quaternion_row(np.inf),
        None,
        "qbody: a body quaternion is not a finite number",
        id="quaternion-inf",
    ),
    pytest.param(
        "s1_fly_wing_angles",
        _wing_entry("dev_L", np.inf),
        None,
        "dev_L: sequence 0 holds a value that is not a finite number",
        id="wing-inf",
    ),
    pytest.param(
        "s1_fly_wing_angles",
        _wing_entry("stroke_L", np.nan),
        None,
        "stroke_L: sequence 0 holds a value that is not a finite number",
        id="wing-nan",
    ),
    pytest.param(
        "s1_fly_wing_angles",
        _teta_starts_nan,
        None,
        "teta: sequence 0 starts with a value that is not a finite number",
        id="teta-starts-nan",
    ),
    pytest.param(
        "s1_robot_torque_slopes",
        _accelerations((4.0, np.nan, 12.0)),
        None,
        "roll_accel_norm: a fit value is not a finite number",
        id="acceleration-nan",
    ),
    pytest.param(
        "s1_robot_torque_slopes",
        _accelerations((4.0, 12.0)),
        None,
        "roll_accel_norm: the fit's abscissae and ordinates differ in number",
        id="acceleration-count",
    ),
]


@pytest.mark.parametrize(("check_id", "change", "sourced", "name"), MALFORMED)
def test_a_malformed_input_raises_naming_it(check_id, change, sourced, name):
    result = _with(change)
    registry_values = None if sourced is None else sourced()
    with pytest.raises(ValueError, match=name):
        _run(check_id, result, registry_values)


def _padded_time(time, rows=5):
    return np.concatenate([time, np.full(rows, np.nan)])


@pytest.mark.parametrize(
    "check_id",
    ["s1_robot_frequency", "s1_robot_steady_force_weight", "s1_robot_torque_slopes"],
)
def test_a_robot_time_base_counts_its_valid_rows(check_id):
    plain = _run(check_id, syn.result())

    def pad(result):
        result.force.t_NOfreq = _padded_time(result.force.t_NOfreq)
        result.roll.t = _padded_time(result.roll.t)
        result.pitch.t = _padded_time(result.pitch.t)

    padded = _run(check_id, _with(pad))
    assert padded.result == plain.result
    assert padded.failed == plain.failed
    assert padded.values == plain.values


@pytest.mark.parametrize(
    "fit",
    [
        pytest.param("raises", id="no-convergence"),
        pytest.param("nan", id="non-finite-parameters"),
    ],
)
def test_a_power_law_fit_that_fails_is_recorded_as_not_fitted(fit, monkeypatch):
    import scipy.optimize

    def failing(function, x, y, p0, **kwargs):
        if fit == "raises":
            raise RuntimeError("Optimal parameters not found")
        return np.array([np.nan, np.nan]), np.full((2, 2), np.nan)

    monkeypatch.setattr(scipy.optimize, "curve_fit", failing)
    means = FREQUENCY_SERIES["power"]
    force = syn.frequency_series(
        {"Fz": list(means), "My": list(means)}, lengths=LENGTHS, steady=60, spacing=0.5
    )
    values = _run("s1_robot_constant_offset", syn.result(force=force)).values
    for component in ("Fz", "My"):
        assert values[f"{component}_power_law_fitted"] == 0
        for name in ("a", "p", "rms"):
            assert values[f"{component}_power_law_{name}"] == []
        assert math.isfinite(values[f"{component}_quadratic_a"])


# ----------------------------------------------------------------------------------------------
# The rules the case table's labels do not reach
# ----------------------------------------------------------------------------------------------


def test_a_stroke_mean_drops_the_rows_past_the_last_whole_wingbeat():
    plain = _run("s1_robot_steady_force_weight", syn.result())

    def partial_beat(result):
        fz = result.force.Fz_norm_all.copy()
        valid = int(np.sum(~np.isnan(fz[:, syn.STEADY_COLUMN])))
        extended = np.full((fz.shape[0] + 10, fz.shape[1]), np.nan)
        extended[: fz.shape[0]] = fz
        extended[valid : valid + 10, syn.STEADY_COLUMN] = -5.0
        result.force.Fz_norm_all = extended

    outcome = _run("s1_robot_steady_force_weight", _with(partial_beat))
    assert outcome.result == "pass"
    assert outcome.values["stroke_mean_weight"] == plain.values["stroke_mean_weight"]


def test_a_trace_shorter_than_its_wingbeat_raises_naming_it():
    def short_column(result):
        trace = result.roll.Mx_norm_all.copy()
        trace[-3:, 0] = np.nan
        result.roll.Mx_norm_all = trace

    with pytest.raises(ValueError, match="Mx_norm_all: its valid rows hold no whole"):
        _run("s1_robot_torque_slopes", _with(short_column))


@pytest.mark.parametrize(
    ("scalar_first", "chosen"),
    [(False, "scalar-last"), (True, "scalar-first")],
    ids=["scalar-last", "scalar-first"],
)
def test_the_body_pitch_records_the_reading_it_chose(scalar_first, chosen):
    result = syn.result()
    for sequence in result.sequences.values():
        count = sequence.qbody.shape[0]
        sequence.qbody = syn.pitched(np.full(count, 40.0), scalar_first)
    outcome = _run("s1_body_pitch", result)
    assert outcome.result == "pass"
    assert outcome.values["chosen"] == chosen


def test_the_body_pitch_divides_by_the_quaternion_s_norm():
    result = syn.result()
    for sequence in result.sequences.values():
        sequence.qbody = 2.0 * sequence.qbody
    outcome = _run("s1_body_pitch", result)
    assert outcome.result == "pass"
    assert outcome.values["median_scalar_last"] == pytest.approx(40.0, abs=1e-9)


def test_the_body_pitch_is_the_median_over_every_sequence():
    # 493 rows at 35°, then 800 at 40.2° and 93 at 90°: the pooled median is 40.2°, within 1° of
    # the printed 40°, while the pooled mean (about 41.7°) and the first sequence alone (35°) are
    # not.
    first = syn.sequence((96, 104, 100, 98, 102), samples=500)
    second = syn.sequence((96, 104, 100, 98, 102), samples=900)
    first.qbody = syn.pitched(np.full(first.qbody.shape[0], 35.0))
    elevations = np.full(second.qbody.shape[0], 40.2)
    elevations[-93:] = 90.0
    second.qbody = syn.pitched(elevations)
    outcome = _run(
        "s1_body_pitch", syn.result([first, second], [450, 850], samples=900)
    )
    assert first.qbody.shape[0] == 493 and second.qbody.shape[0] == 893
    assert outcome.result == "pass"
    assert outcome.values["median_scalar_last"] == pytest.approx(40.2, abs=1e-9)


def test_the_robot_kinematics_record_the_sign_of_each_angle():
    outcome = _run("s1_robot_kinematics_table_s1", syn.result())
    assert outcome.result == "pass"
    # The synthetic robot stores its deviation with the sign reversed.
    assert [outcome.values[f"sign_{angle}"] for angle in ROBOT_ANGLES] == [1, -1, 1]


def test_the_fly_branch_reads_the_amplitude_convention():
    half = {
        **syn.BOTH_BRANCHES,
        "muijres_2014_animal_stroke_amplitude": {
            "value": 68,
            "quote": "68°",
            "note": "",
            "convention": "half-amplitude",
        },
    }
    values = _run("s1_robot_operating_point", syn.result(), syn.sourced(**half)).values
    assert values["fly_reynolds_number"] == pytest.approx([FLY_RE], rel=1e-12)


@pytest.mark.parametrize(
    ("relative", "result"),
    [(-0.95e-6, "pass"), (-1.05e-6, "fail")],
    ids=["short-inside", "short-outside"],
)
def test_a_time_step_short_by_the_tolerance_is_graded_like_a_long_one(relative, result):
    def shorter(synthetic):
        step = synthetic.t[1] - synthetic.t[0]
        t = synthetic.t.copy()
        t[301:] += relative * step
        synthetic.t = t

    outcome = _run("s1_settings_vs_print", _with(shorter))
    assert outcome.result == result
    assert ("time_step" in outcome.failed) is (result == "fail")


def test_the_synthetic_wingbeat_s_minimum_is_far_from_half_a_beat():
    # The six-way scenario needs a start at the minimum that differs from a start at the maximum
    # shifted by half a beat: the minimum lies at least a twentieth of a beat off that.
    extremes = syn.extremes(syn.SERIES)
    gap = (extremes["min"] - extremes["max"]) % 1.0
    assert abs(gap - 0.5) >= 1 / 20


# The condition texts as the records hold them, and the module threshold each one states: the
# text and the comparison read the same name, so they cannot drift apart.
CONDITION_THRESHOLDS = [
    pytest.param(
        "s1_settings_vs_print",
        "time_step",
        "each difference within a relative 1e-6 of 1 / fps",
        {"TIME_STEP_TOLERANCE": 1e-6},
        id="time-step",
    ),
    pytest.param(
        "s1_robot_steady_force_weight",
        "steady_column",
        "force_norm within 1e-9 of 1",
        {"STEADY_LEVEL_TOLERANCE": 1e-9},
        id="steady-column",
    ),
    pytest.param(
        "s1_robot_steady_force_weight",
        "weight",
        "within 0.005 of the printed steady force",
        {"WEIGHT_TOLERANCE": 0.005},
        id="weight",
    ),
    pytest.param(
        "s1_robot_kinematics_table_s1",
        "agreement",
        "within 0.5 degrees at every sample",
        {"KINEMATICS_AGREEMENT": 0.5},
        id="kinematics-agreement",
    ),
    pytest.param(
        "s1_robot_kinematics_table_s1",
        "margin",
        "the other sign more than 10 degrees off somewhere",
        {"KINEMATICS_MARGIN": 10},
        id="kinematics-margin",
    ),
    pytest.param(
        "s1_fly_wing_angles",
        "agreement",
        "the chosen candidate's score at most 0.25",
        {"WING_AGREEMENT": 0.25},
        id="wing-agreement",
    ),
    pytest.param(
        "s1_fly_wing_angles",
        "margin",
        "every other candidate's score at least 3 times the chosen one's, and at least 0.5",
        {"WING_MARGIN_RATIO": 3, "WING_MARGIN_FLOOR": 0.5},
        id="wing-margin",
    ),
    pytest.param(
        "s1_body_pitch",
        "agreement",
        "the chosen median within 1 degree of the printed pitch",
        {"PITCH_AGREEMENT": 1},
        id="pitch-agreement",
    ),
    pytest.param(
        "s1_body_pitch",
        "margin",
        "every other candidate at least 3 degrees away",
        {"PITCH_MARGIN": 3},
        id="pitch-margin",
    ),
]


@pytest.mark.parametrize(
    ("check_id", "condition", "text", "thresholds"), CONDITION_THRESHOLDS
)
def test_each_condition_states_the_threshold_its_check_applies(
    check_id, condition, text, thresholds
):
    checks.discover()
    found = {c.name: c.tolerance for c in checks.DEFINED[check_id].conditions}
    assert found[condition] == text
    for name, value in thresholds.items():
        assert getattr(s1_checks, name) == value


def _starts_by_loop(stroke: np.ndarray, half: int) -> list[int]:
    starts = []
    for index in range(half, stroke.size - half):
        if int(np.argmax(stroke[index - half : index + half + 1])) == half:
            starts.append(index)
    return starts


@pytest.mark.parametrize(
    ("size", "half"), [(0, 2), (4, 2), (5, 2), (6, 2), (40, 0), (40, 1), (200, 7)]
)
def test_the_wingbeat_search_finds_each_sample_largest_in_its_window(size, half):
    rng = np.random.default_rng(size * 31 + half)
    stroke = np.round(rng.normal(size=size), 1)  # rounding makes ties
    if size > 10:
        stroke[size // 3] = np.nan
    found = s1_checks._wingbeat_starts(stroke, half)
    assert found == _starts_by_loop(stroke, half)
    assert all(type(index) is int for index in found)


@pytest.mark.parametrize(
    ("x", "y"),
    [
        pytest.param([1.0, 2.0, 3.0], [1.0, np.nan, 3.0], id="ordinate-nan"),
        pytest.param([1.0, 2.0, 3.0], [1.0, np.inf, 3.0], id="ordinate-inf"),
        pytest.param([1.0, np.inf, 3.0], [1.0, 2.0, 3.0], id="abscissa-inf"),
    ],
)
def test_a_fit_refuses_a_value_that_is_not_finite(x, y):
    with pytest.raises(ValueError, match="level: a fit value is not a finite number"):
        s1_checks._line(np.asarray(x), np.asarray(y), "level")


@pytest.mark.parametrize(
    ("number", "text"),
    [
        (1e-6, "1e-6"),
        (1e-9, "1e-9"),
        (0.005, "0.005"),
        (10, "10"),
        (1234567, "1234567"),
    ],
)
def test_a_condition_writes_a_threshold_in_full(number, text):
    assert s1_checks._text(number) == text
