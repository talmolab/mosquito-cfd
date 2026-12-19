"""Tests for the flybody checks, ``mosquito_cfd.fly.checks_flybody`` (add-fly-data-loaders).

Spec requirement: "The flybody checks and the gate check", with its scenarios for these four
checks. The pass, fail and boundary cases of every check are in ``tests/_fly_check_cases.py``;
this file holds the family's definition tests and the scenarios that need more than one case.
Every number is made up.
"""

from __future__ import annotations

import _fly_flybody_synthetic as syn
import numpy as np
import pytest
from _fly_check_cases import registry_in_place

from mosquito_cfd.fly import checks
from mosquito_cfd.fly import checks_flybody as fb_checks

FLYBODY = "load_flybody"

# Each check's settled fields, written from its Settles line in the spec.
SETTLED = {
    "flybody_clip_counts": set(),
    "flybody_reflection_pairs": set(),
    "flybody_timestep": {("FlybodyClips", "timestep_seconds", "s", "unit and sign")},
    "flybody_wing_pattern_from_fmech": {
        ("FlybodyClips", "wing_pattern", "rad", "unit")
    },
}

NUMERIC = {
    "flybody_clip_counts": set(),
    "flybody_reflection_pairs": {"reflection"},
    "flybody_timestep": {"timestep"},
    "flybody_wing_pattern_from_fmech": {"agreement", "margin"},
}


def _definitions():
    checks.discover()
    return {
        check_id: checks.DEFINED[check_id]
        for check_id in checks.DEFINED
        if checks.DEFINED[check_id].module == "mosquito_cfd.fly.checks_flybody"
    }


def test_the_family_defines_the_checks_the_spec_names():
    assert set(_definitions()) == set(SETTLED)


def test_each_check_settles_the_fields_of_its_settles_line():
    for check_id, definition in _definitions().items():
        settled = {
            (s.result_class.__name__, s.field, s.unit, s.grades)
            for s in definition.settles
        }
        assert settled == SETTLED[check_id], check_id


def test_the_numeric_conditions_are_the_spec_s():
    numeric = {
        check_id: {c.name for c in definition.conditions if c.numeric}
        for check_id, definition in _definitions().items()
    }
    assert numeric == NUMERIC


def _run(check_id, result, sourced=None, text=None):
    checks.discover()
    root, manifest = syn.fmech_root(syn.yan_text(syn.yan()) if text is None else text)
    with registry_in_place(syn.sourced() if sourced is None else sourced):
        with checks.recording_blobs(root, manifest) as read:
            outcome = checks.DEFINED[check_id].function(**{FLYBODY: result})
    return outcome, read


# ----------------------------------------------------------------------------------------------
# Scenarios
# ----------------------------------------------------------------------------------------------


def test_a_reflected_quaternion_of_opposite_overall_sign_still_pairs():
    clips, indices = syn.clip_arrays()
    reflected = clips[indices["saccade_reflected"][0]]
    reflected["quaternions"] = -reflected["quaternions"]
    outcome, _ = _run(
        "flybody_reflection_pairs", syn.result(clips=clips, indices=indices)
    )
    assert outcome.result == "pass", outcome
    assert outcome.values["pairs"] == sum(syn.COUNTS.values())


def test_a_quaternion_off_in_one_component_fails_the_reflection():
    clips, indices = syn.clip_arrays()
    reflected = clips[indices["evasion_reflected"][2]]
    quaternions = reflected["quaternions"].copy()
    quaternions[3, 2] += 2e-6
    reflected["quaternions"] = quaternions
    outcome, _ = _run(
        "flybody_reflection_pairs", syn.result(clips=clips, indices=indices)
    )
    assert outcome.failed == ("reflection",)


def test_a_reflected_clip_with_no_partner_fails_the_reflection():
    clips, indices = syn.clip_arrays()
    indices["evasion_reflected"] = indices["evasion_reflected"][:-1] + [
        indices["saccade_original"][0]
    ]
    outcome, _ = _run(
        "flybody_reflection_pairs", syn.result(clips=clips, indices=indices)
    )
    assert outcome.failed == ("reflection",)
    assert outcome.values["unpaired"] == 1


def test_the_velocities_are_recorded_under_their_maps_without_grading():
    clips, indices = syn.clip_arrays()
    reflected = clips[indices["evasion_reflected"][0]]
    linear = reflected["linear_velocity"].copy()
    linear[1, 1] += 0.25
    angular = reflected["angular_velocity"].copy()
    angular[4, 0] += 0.5
    reflected["linear_velocity"], reflected["angular_velocity"] = linear, angular
    outcome, _ = _run(
        "flybody_reflection_pairs", syn.result(clips=clips, indices=indices)
    )
    assert outcome.result == "pass"
    assert outcome.values["linear_velocity_difference"] == pytest.approx(0.25)
    assert outcome.values["angular_velocity_difference"] == pytest.approx(0.5)
    assert outcome.values["position_difference"] == 0.0


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["LF", "CRLF"])
def test_yan_1_is_read_with_either_line_ending(newline):
    text = syn.yan_text(syn.yan(), newline=newline)
    outcome, read = _run("flybody_wing_pattern_from_fmech", syn.result(), text=text)
    assert outcome.result == "pass", outcome
    assert outcome.values["assignment"] == list(syn.ASSIGNMENT)
    assert outcome.values["signs"] == [int(s) for s in syn.SIGNS]
    assert outcome.values["offsets"] == pytest.approx(list(syn.OFFSETS), abs=1e-12)
    root, manifest = syn.fmech_root(text)
    assert read == [
        {
            "source_id": "fmech_code",
            "path": "fmech/data/yan_1.txt",
            "commit": manifest["fmech_code"].commit,
        }
    ]
    del root


def test_the_time_step_compares_cgs_values():
    outcome, _ = _run("flybody_timestep", syn.result())
    assert outcome.result == "pass"
    assert outcome.values["printed_seconds"] == pytest.approx(syn.TIMESTEP, rel=1e-15)


def test_the_clip_counts_record_each_type():
    outcome, _ = _run("flybody_clip_counts", syn.result())
    assert outcome.values == {
        "evasion_original_count": 3,
        "evasion_reflected_count": 3,
        "saccade_original_count": 2,
        "saccade_reflected_count": 2,
        "total": 10,
        "printed_total": 10.0,
    }


# ----------------------------------------------------------------------------------------------
# Malformed inputs raise, naming what cannot be graded
# ----------------------------------------------------------------------------------------------


def _text_with(change) -> bytes:
    lines = syn.yan_text(syn.yan()).decode("ascii").split("\n")
    change(lines)
    return "\n".join(lines).encode("latin-1")


def _without(name):
    held = syn.sourced()
    del held[name]
    return held


def _nan_clip():
    clips, indices = syn.clip_arrays()
    positions = clips[0]["positions"].copy()
    positions[1, 0] = np.nan
    clips[0]["positions"] = positions
    return syn.result(clips=clips, indices=indices)


def _short_line(lines):
    lines[3] = "1.0 2.0"


def _word(lines):
    lines[4] = "1.0 two 3.0"


def _infinite(lines):
    lines[5] = "1.0 inf 3.0"


def _extra_row(lines):
    lines.insert(0, "1.0 2.0 3.0")


def _not_ascii(lines):
    lines[6] = lines[6] + chr(0xE9)


def _lone_return(lines):
    lines[7] = lines[7] + "\r1.0 2.0 3.0"


MALFORMED = [
    (
        "flybody_wing_pattern_from_fmech",
        syn.result,
        None,
        _text_with(_short_line),
        "line 4",
    ),
    ("flybody_wing_pattern_from_fmech", syn.result, None, _text_with(_word), "line 5"),
    (
        "flybody_wing_pattern_from_fmech",
        syn.result,
        None,
        _text_with(_infinite),
        "line 6",
    ),
    (
        "flybody_wing_pattern_from_fmech",
        syn.result,
        None,
        _text_with(_extra_row),
        "row count",
    ),
    (
        "flybody_wing_pattern_from_fmech",
        syn.result,
        None,
        _text_with(_not_ascii),
        "not ASCII",
    ),
    (
        "flybody_wing_pattern_from_fmech",
        syn.result,
        None,
        _text_with(_lone_return),
        "line 8",
    ),
    (
        "flybody_wing_pattern_from_fmech",
        lambda: syn.result(pattern=syn.pattern_from(syn.yan())[:, :2]),
        None,
        None,
        "three columns",
    ),
    (
        "flybody_wing_pattern_from_fmech",
        lambda: syn.result(
            pattern=np.where(np.arange(3) == 1, np.nan, syn.pattern_from(syn.yan()))
        ),
        None,
        None,
        "wing_pattern",
    ),
    (
        "flybody_timestep",
        lambda: syn.result(timestep=np.inf),
        None,
        None,
        "/timestep_seconds",
    ),
    (
        "flybody_timestep",
        syn.result,
        _without("flybody_control_timestep_paper"),
        None,
        "flybody_control_timestep_paper",
    ),
    (
        "flybody_timestep",
        syn.result,
        syn.sourced(timestep_ms=0.0),
        None,
        "flybody_control_timestep_paper",
    ),
    (
        "flybody_clip_counts",
        syn.result,
        _without("flybody_flight_clips_total"),
        None,
        "flybody_flight_clips_total",
    ),
    ("flybody_reflection_pairs", _nan_clip, None, None, "trajectory 0 and 3"),
]


@pytest.mark.parametrize(
    ("check_id", "result", "sourced", "text", "name"),
    MALFORMED,
    ids=[
        "yan-short-line",
        "yan-word",
        "yan-infinite",
        "yan-row-count",
        "yan-not-ascii",
        "yan-lone-carriage-return",
        "pattern-columns",
        "pattern-nan",
        "timestep-infinite",
        "timestep-entry-missing",
        "timestep-entry-zero",
        "total-entry-missing",
        "clip-nan",
    ],
)
def test_a_malformed_input_raises_naming_it(check_id, result, sourced, text, name):
    with pytest.raises(ValueError, match=name):
        _run(check_id, result(), sourced=sourced, text=text)


# ----------------------------------------------------------------------------------------------
# Thresholds
# ----------------------------------------------------------------------------------------------

CONDITION_THRESHOLDS = [
    ("flybody_reflection_pairs", "reflection", fb_checks.REFLECTION_TOLERANCE),
    ("flybody_timestep", "timestep", fb_checks.TIMESTEP_TOLERANCE),
    ("flybody_wing_pattern_from_fmech", "agreement", fb_checks.PATTERN_AGREEMENT),
    ("flybody_wing_pattern_from_fmech", "margin", fb_checks.PATTERN_MARGIN),
]


@pytest.mark.parametrize(("check_id", "condition", "threshold"), CONDITION_THRESHOLDS)
def test_each_condition_states_the_threshold_its_check_applies(
    check_id, condition, threshold
):
    text = next(
        c.tolerance for c in _definitions()[check_id].conditions if c.name == condition
    )
    assert fb_checks._text(threshold) in text
