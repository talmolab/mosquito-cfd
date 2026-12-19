"""The synthetic cases of every defined fly check, and the rules that judge them.

Spec requirement (fly-data-loaders): "Checks are defined functions with synthetic pass, fail and
boundary cases". Each case is labelled:

- ``pass``: for a ``report`` check, its values are compared with a literal hand evaluation;
- ``fail:<condition>``: ``failed`` must contain the condition; for a ``report`` check,
  ``fail:<input>`` must raise ``ValueError`` naming the input;
- ``inside:<condition>`` and ``outside:<condition>`` for a numeric condition, each within a tenth
  of the tolerance of its edge: ``inside`` must not fail the condition and ``outside`` must; a
  condition with two bounds has ``inside:<condition>:<n>`` and ``outside:<condition>:<n>``.

A case may carry a synthetic registry, ``sourced``, which ``outcome_problem`` puts in place of
``registry.SOURCED`` while the check runs, since a check reads the registry, not its arguments.
A case may also carry ``blobs``, a data root and manifest under which ``outcome_problem`` lets
the check read git blobs, for a check that reads a git source.

Every value is made up. The family sections are added with their checks, from PR 2b on.
"""

from __future__ import annotations

import contextlib
import math
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass

import _fly_flybody_synthetic as _fb
import _fly_s1_synthetic as _syn
import numpy as np

from mosquito_cfd.fly import checks, registry
from mosquito_cfd.fly.checks import Checks, Definition


@dataclass(frozen=True)
class Case:
    """One synthetic case.

    Attributes:
        check: The check's id.
        label: ``pass``, ``fail:<name>``, ``inside:<condition>[:<n>]`` or
            ``outside:<condition>[:<n>]``.
        inputs: Builds the keyword arguments the check is called with.
        values: For a report's ``pass`` case, the values worked out by hand.
        sourced: Builds the synthetic registry the check reads; the real one when ``None``.
        blobs: Builds the data root and manifest the check reads git blobs under; none when
            ``None``.
    """

    check: str
    label: str
    inputs: Callable[[], Mapping[str, object]]
    values: Mapping[str, object] | None = None
    sourced: Callable[[], Mapping[str, registry.FlyValue]] | None = None
    blobs: Callable[[], tuple[object, Mapping]] | None = None


@contextlib.contextmanager
def registry_in_place(
    sourced: Mapping[str, registry.FlyValue] | None,
) -> Iterator[None]:
    """Put ``sourced`` in place of ``registry.SOURCED`` for the block, then restore it."""
    if sourced is None:
        yield
        return
    saved = registry.SOURCED
    registry.SOURCED = sourced
    try:
        yield
    finally:
        registry.SOURCED = saved


def _needed(definition: Definition) -> set[str]:
    """Return the labels a definition needs cases for."""
    labels = {"pass"}
    if definition.kind == "report":
        return labels | {f"fail:{name}" for name in definition.inputs}
    for condition in definition.conditions:
        labels.add(f"fail:{condition.name}")
        if not condition.numeric:
            continue
        if condition.bounds == 1:
            labels |= {f"inside:{condition.name}", f"outside:{condition.name}"}
        else:
            for bound in range(1, condition.bounds + 1):
                labels |= {
                    f"inside:{condition.name}:{bound}",
                    f"outside:{condition.name}:{bound}",
                }
    return labels


def _label_problem(definition: Definition, label: str) -> str | None:
    """Return why a label names nothing the definition has, or ``None``."""
    if label == "pass":
        return None
    kind, _, rest = label.partition(":")
    if kind == "fail":
        names = (
            definition.inputs
            if definition.kind == "report"
            else [c.name for c in definition.conditions]
        )
        return None if rest in names else f"{rest!r} is not a condition or input"
    if kind not in ("inside", "outside"):
        return f"{label!r} is not a case label"
    name, _, bound = rest.partition(":")
    conditions = {c.name: c for c in definition.conditions}
    condition = conditions.get(name)
    if condition is None:
        return f"{name!r} is not a condition"
    if not condition.numeric:
        return f"condition {name!r} has no numeric tolerance"
    if condition.bounds == 1:
        return None if bound == "" else f"condition {name!r} has one bound"
    if bound not in {str(n) for n in range(1, condition.bounds + 1)}:
        return f"condition {name!r} needs a bound from 1 to {condition.bounds}"
    return None


def coverage_problems(definitions: Checks, cases: Iterable[Case]) -> list[str]:
    """Report missing cases and cases that name something that does not exist.

    Args:
        definitions: The registry object of the checks.
        cases: The case table.
    """
    problems = []
    present: dict[str, set[str]] = {}
    for case in cases:
        if case.check not in definitions:
            problems.append(
                f"case {case.label!r} names no defined check {case.check!r}"
            )
            continue
        problem = _label_problem(definitions[case.check], case.label)
        if problem is not None:
            problems.append(f"{case.check}: case {case.label!r}: {problem}")
            continue
        present.setdefault(case.check, set()).add(case.label)
    for check_id in definitions:
        missing = _needed(definitions[check_id]) - present.get(check_id, set())
        problems.extend(f"{check_id}: no {label!r} case" for label in sorted(missing))
    return problems


def _same_value(other: object, value: object) -> bool:
    """Compare one recorded value with its hand value: a float (or a float in a list) within a
    relative 1e-12, anything else exactly."""
    if isinstance(value, list) or isinstance(other, list):
        return (
            isinstance(value, list)
            and isinstance(other, list)
            and len(other) == len(value)
            and all(_same_value(o, v) for o, v in zip(other, value, strict=True))
        )
    if isinstance(value, float) or isinstance(other, float):
        return isinstance(other, (int, float)) and math.isclose(
            other, value, rel_tol=1e-12, abs_tol=0.0
        )
    return other == value


def _same_values(got: Mapping[str, object], expected: Mapping[str, object]) -> bool:
    if set(got) != set(expected):
        return False
    return all(_same_value(got[name], value) for name, value in expected.items())


def outcome_problem(definition: Definition, case: Case) -> str | None:
    """Run one case and return why its outcome differs from its label, or ``None``.

    Args:
        definition: The case's check.
        case: The case.
    """
    root, manifest = (None, None) if case.blobs is None else case.blobs()
    with (
        registry_in_place(None if case.sourced is None else case.sourced()),
        checks.recording_blobs(root, manifest),
    ):
        return _outcome_problem(definition, case)


def _outcome_problem(definition: Definition, case: Case) -> str | None:
    where = f"{definition.id}: case {case.label!r}"
    kind, _, rest = case.label.partition(":")
    if definition.kind == "report" and kind == "fail":
        try:
            definition.function(**case.inputs())
        except ValueError as error:
            if rest in str(error):
                return None
            return f"{where}: raised without naming {rest!r}: {error}"
        except Exception as error:  # any other error is the case's failure
            return f"{where}: raised {type(error).__name__}, not ValueError"
        return f"{where}: did not raise"
    outcome = definition.function(**case.inputs())
    name = rest.partition(":")[0]
    if definition.kind == "report":
        if outcome.result != "report":
            return f"{where}: result {outcome.result!r}, not 'report'"
        if case.values is None or not _same_values(outcome.values, case.values):
            return (
                f"{where}: values {dict(outcome.values)!r} differ from {case.values!r}"
            )
        return None
    if kind == "pass":
        if outcome.result != "pass" or outcome.failed:
            return f"{where}: result {outcome.result!r}, failed {outcome.failed!r}"
        return None
    if kind == "inside":
        if name in outcome.failed:
            return f"{where}: fails {name!r}"
        return None
    # fail and outside cases must fail the named condition itself.
    if outcome.result != "fail" or name not in outcome.failed:
        return f"{where}: result {outcome.result!r}, failed {outcome.failed!r}"
    return None


# ----------------------------------------------------------------------------------------------
# Database S1 (checks_muijres_s1)
# ----------------------------------------------------------------------------------------------

S1 = "load_muijres_s1"


def _s1(**changes) -> Callable[[], Mapping[str, object]]:
    """Inputs: a synthetic Database S1 result, built when the case runs."""
    return lambda: {S1: _syn.result(**changes)}


def _with_force(**changes) -> Callable[[], Mapping[str, object]]:
    return lambda: {S1: _syn.result(force=_syn.robot_force(**changes))}


def _registry(*drop: str, series=None, **changes) -> Callable[[], Mapping[str, object]]:
    return lambda: _syn.sourced(series=series, drop=drop, **changes)


def _time_step_off(relative: float) -> Callable[[], Mapping[str, object]]:
    def inputs():
        result = _syn.result()
        step = result.t[1] - result.t[0]
        t = result.t.copy()
        t[301:] += relative * step
        result.t = t
        return {S1: result}

    return inputs


def _robot_angles(stroke_change) -> Callable[[], Mapping[str, object]]:
    def inputs():
        phases = np.arange(_syn.ROBOT_SAMPLES) / _syn.ROBOT_SAMPLES
        angles = {
            "stroke": stroke_change(_syn.evaluate(_syn.SERIES["stroke"], phases)),
            "deviation": -_syn.evaluate(_syn.SERIES["deviation"], phases),
            "rotation": _syn.evaluate(_syn.SERIES["rotation"], phases),
        }
        return {S1: _syn.result(force=_syn.robot_force(angles=angles))}

    return inputs


def _constant_deviation(mean: float) -> dict[str, tuple]:
    return {**_syn.SERIES, "deviation": ((mean,), ())}


def _wing_case(
    series=None, store=None, durations=(96, 104, 100, 98, 102)
) -> Callable[[], Mapping[str, object]]:
    def inputs():
        stores = None if store is None else {"L": store, "R": store}
        sequences = [
            _syn.sequence(durations, series=series, stores=stores),
            _syn.sequence(durations[::-1], series=series, stores=stores, wing_start=7),
        ]
        return {S1: _syn.result(sequences, [600, 620])}

    return inputs


def _tuned(target: float, store: Mapping) -> dict[str, tuple]:
    scale = _syn.even_scale_for_runner_up(target, store)
    return {angle: _syn.scaled_even(s, scale) for angle, s in _syn.SERIES.items()}


def _margin_case(target: float, store: Mapping) -> tuple[Callable, Callable]:
    """Inputs and registry for a wing case whose runner-up candidate scores ``target``."""
    series = {}

    def sourced():
        series.update(_tuned(target, store))
        return _syn.sourced(series=series)

    def inputs():
        return _wing_case(series or _tuned(target, store), store, (100,) * 5)()

    return inputs, sourced


def _pitched(
    elevation: float, scalar_first: bool = False
) -> Callable[[], Mapping[str, object]]:
    def inputs():
        result = _syn.result()
        for sequence in result.sequences.values():
            count = sequence.qbody.shape[0]
            sequence.qbody = _syn.pitched(np.full(count, elevation), scalar_first)
        return {S1: result}

    return inputs


def _pitch_registry(printed: float) -> Callable[[], Mapping[str, object]]:
    return _registry(
        muijres_2014_animal_body_pitch={"value": printed, "quote": f"{printed}°"}
    )


def _series_case(**changes) -> Callable[[], Mapping[str, object]]:
    return lambda: {S1: _syn.result(force=_syn.frequency_series(**changes))}


_PASS_MEANS = {"Fz": [-3.0, 3.0, 13.0], "My": [0.0, -3.0, -8.0]}
_STRAIGHT_STORE = dict(_syn.CORRECT, scale={"stroke": 1.2})
_MARGIN_1_INSIDE = _margin_case(0.64, _STRAIGHT_STORE)
_MARGIN_1_OUTSIDE = _margin_case(0.56, _STRAIGHT_STORE)
_MARGIN_2_INSIDE = _margin_case(0.52, _syn.CORRECT)
_MARGIN_2_OUTSIDE = _margin_case(0.48, _syn.CORRECT)
_KHZ = {"value": 1.25, "unit": "kHz", "quote": "at 1.25 kHz"}
_ROBOT_INPUTS = (
    "elzinga_2012_robot_wing_length",
    "elzinga_2012_robot_mean_chord",
    "elzinga_2012_robot_oil_kinematic_viscosity",
    "elzinga_2012_robot_flapping_frequency",
    "elzinga_2012_robot_stroke_amplitude",
    "elzinga_2012_robot_reynolds_number",
)
_OPERATING_INPUTS = (
    "muijres_2014_animal_stroke_amplitude",
    "muijres_2014_animal_wingbeat_frequency",
    "muijres_2014_animal_air_kinematic_viscosity",
    "elzinga_2012_robot_wing_length",
    "elzinga_2012_robot_mean_chord",
    "elzinga_2012_robot_oil_kinematic_viscosity",
    "elzinga_2012_robot_stroke_amplitude",
)

S1_CASES: tuple[Case, ...] = (
    # s1_settings_vs_print
    Case("s1_settings_vs_print", "pass", _s1(), sourced=_registry()),
    # At the edge: the difference is exactly half the printed last digit.
    Case("s1_settings_vs_print", "pass", _s1(fps=1250.5), sourced=_registry()),
    Case(
        "s1_settings_vs_print", "fail:frame_rate", _s1(fps=1251.0), sourced=_registry()
    ),
    Case(
        "s1_settings_vs_print",
        "inside:frame_rate",
        _s1(fps=1254.5),
        sourced=_registry(muijres_2014_frame_rate=_KHZ),
    ),
    Case(
        "s1_settings_vs_print",
        "outside:frame_rate",
        _s1(fps=1255.5),
        sourced=_registry(muijres_2014_frame_rate=_KHZ),
    ),
    Case(
        "s1_settings_vs_print",
        "fail:time_step",
        _time_step_off(1e-5),
        sourced=_registry(),
    ),
    Case(
        "s1_settings_vs_print",
        "inside:time_step",
        _time_step_off(0.95e-6),
        sourced=_registry(),
    ),
    Case(
        "s1_settings_vs_print",
        "outside:time_step",
        _time_step_off(1.05e-6),
        sourced=_registry(),
    ),
    # s1_robot_steady_force_weight
    Case("s1_robot_steady_force_weight", "pass", _s1(), sourced=_registry()),
    Case(
        "s1_robot_steady_force_weight",
        "fail:steady_column",
        _with_force(force_norm=(0.5, 1.002, 1.5)),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_steady_force_weight",
        "inside:steady_column",
        _with_force(force_norm=(0.5, 1 + 0.95e-9, 1.5)),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_steady_force_weight",
        "outside:steady_column",
        _with_force(force_norm=(0.5, 1 + 1.05e-9, 1.5)),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_steady_force_weight",
        "fail:weight",
        _with_force(weight=_syn.WEIGHT + 0.006),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_steady_force_weight",
        "inside:weight",
        _with_force(weight=_syn.WEIGHT + 0.0045),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_steady_force_weight",
        "outside:weight",
        _with_force(weight=_syn.WEIGHT + 0.0055),
        sourced=_registry(),
    ),
    # s1_robot_kinematics_table_s1
    Case("s1_robot_kinematics_table_s1", "pass", _s1(), sourced=_registry()),
    Case(
        "s1_robot_kinematics_table_s1",
        "fail:agreement",
        _robot_angles(lambda stroke: 0.9 * stroke),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_kinematics_table_s1",
        "inside:agreement",
        _robot_angles(lambda stroke: stroke + 0.45),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_kinematics_table_s1",
        "outside:agreement",
        _robot_angles(lambda stroke: stroke + 0.55),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_kinematics_table_s1",
        "fail:margin",
        _with_force(series=_constant_deviation(4.0)),
        sourced=_registry(series=_constant_deviation(4.0)),
    ),
    Case(
        "s1_robot_kinematics_table_s1",
        "inside:margin",
        _with_force(series=_constant_deviation(5.25)),
        sourced=_registry(series=_constant_deviation(5.25)),
    ),
    Case(
        "s1_robot_kinematics_table_s1",
        "outside:margin",
        _with_force(series=_constant_deviation(4.75)),
        sourced=_registry(series=_constant_deviation(4.75)),
    ),
    # s1_robot_frequency
    Case("s1_robot_frequency", "pass", _s1(), sourced=_registry()),
    Case(
        "s1_robot_frequency",
        "fail:frequency",
        _with_force(frequency=_syn.FREQUENCY + 4 * _syn.SPREAD),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_frequency",
        "inside:frequency",
        _with_force(frequency=_syn.FREQUENCY + 0.95 * _syn.SPREAD),
        sourced=_registry(),
    ),
    Case(
        "s1_robot_frequency",
        "outside:frequency",
        _with_force(frequency=_syn.FREQUENCY + 1.05 * _syn.SPREAD),
        sourced=_registry(),
    ),
    # s1_fly_wing_angles
    Case("s1_fly_wing_angles", "pass", _wing_case(), sourced=_registry()),
    Case(
        "s1_fly_wing_angles",
        "fail:agreement",
        _wing_case(store=dict(_syn.CORRECT, scale={"pitch": 0.5})),
        sourced=_registry(),
    ),
    Case(
        "s1_fly_wing_angles",
        "inside:agreement",
        _wing_case(store=dict(_syn.CORRECT, scale={"stroke": 1.24})),
        sourced=_registry(),
    ),
    Case(
        "s1_fly_wing_angles",
        "outside:agreement",
        _wing_case(store=dict(_syn.CORRECT, scale={"stroke": 1.26})),
        sourced=_registry(),
    ),
    Case(
        "s1_fly_wing_angles",
        "fail:margin",
        _wing_case(series={a: _syn.odd_only(s) for a, s in _syn.SERIES.items()}),
        sourced=_registry(series={a: _syn.odd_only(s) for a, s in _syn.SERIES.items()}),
    ),
    Case(
        "s1_fly_wing_angles",
        "inside:margin:1",
        _MARGIN_1_INSIDE[0],
        sourced=_MARGIN_1_INSIDE[1],
    ),
    Case(
        "s1_fly_wing_angles",
        "outside:margin:1",
        _MARGIN_1_OUTSIDE[0],
        sourced=_MARGIN_1_OUTSIDE[1],
    ),
    Case(
        "s1_fly_wing_angles",
        "inside:margin:2",
        _MARGIN_2_INSIDE[0],
        sourced=_MARGIN_2_INSIDE[1],
    ),
    Case(
        "s1_fly_wing_angles",
        "outside:margin:2",
        _MARGIN_2_OUTSIDE[0],
        sourced=_MARGIN_2_OUTSIDE[1],
    ),
    # s1_body_pitch
    Case("s1_body_pitch", "pass", _s1(), sourced=_registry()),
    # Stored scalar-first, the reading that agrees is the scalar-first one.
    Case(
        "s1_body_pitch",
        "pass",
        _pitched(40.0, scalar_first=True),
        sourced=_registry(),
    ),
    Case("s1_body_pitch", "fail:agreement", _pitched(45.0), sourced=_registry()),
    Case("s1_body_pitch", "inside:agreement", _pitched(40.95), sourced=_registry()),
    Case("s1_body_pitch", "outside:agreement", _pitched(41.05), sourced=_registry()),
    Case(
        "s1_body_pitch",
        "fail:margin",
        _pitched(1.0, scalar_first=True),
        sourced=_pitch_registry(1.0),
    ),
    Case(
        "s1_body_pitch",
        "inside:margin",
        _pitched(1.525),
        sourced=_pitch_registry(1.525),
    ),
    Case(
        "s1_body_pitch",
        "outside:margin",
        _pitched(1.475),
        sourced=_pitch_registry(1.475),
    ),
    # s1_robot_constant_offset
    Case(
        "s1_robot_constant_offset",
        "pass",
        _series_case(means=_PASS_MEANS),
        values={
            "ratios": [1.0, 2.0, 3.0],
            "Fz_means": [-3.0, 3.0, 13.0],
            "My_means": [0.0, -3.0, -8.0],
            "Fz_quadratic_a": 2.0,
            "Fz_quadratic_b": -5.0,
            "Fz_quadratic_a_se": 0.0,
            "Fz_quadratic_b_se": 0.0,
            "Fz_quadratic_rms": 0.0,
            "My_quadratic_a": -1.0,
            "My_quadratic_b": 1.0,
            "My_quadratic_a_se": 0.0,
            "My_quadratic_b_se": 0.0,
            "My_quadratic_rms": 0.0,
            "Fz_power_law_fitted": 0,
            "My_power_law_fitted": 0,
            "Fz_power_law_a": [],
            "Fz_power_law_p": [],
            "Fz_power_law_rms": [],
            "My_power_law_a": [],
            "My_power_law_p": [],
            "My_power_law_rms": [],
        },
    ),
    Case(
        "s1_robot_constant_offset",
        "fail:Fz_norm_freq",
        _series_case(means={"Fz": [2.0, 2.0], "My": [1.0, 1.0]}, lengths=(12, 6)),
    ),
    Case(
        "s1_robot_constant_offset",
        "fail:My_norm_freq",
        _series_case(means={"Fz": [1.0, 2.0, 3.0], "My": [1.0, math.nan, 3.0]}),
    ),
    Case(
        "s1_robot_constant_offset",
        "fail:t_INCfreq",
        _series_case(
            means={"Fz": [1.0, 2.0, 3.0], "My": [1.0, 2.0, 3.0]}, lengths=(12, 1, 4)
        ),
    ),
    Case(
        "s1_robot_constant_offset",
        "fail:steady period",
        _series_case(means=_PASS_MEANS, steady=1),
    ),
    # s1_robot_torque_slopes
    Case(
        "s1_robot_torque_slopes",
        "pass",
        _s1(),
        values={
            "roll_slope": 0.02 * 180 / math.pi,
            "pitch_slope": -0.03 * 180 / math.pi,
            "roll_inertia_printed": 1.65,
            "pitch_inertia_printed": 2.3,
        },
        sourced=_registry(),
    ),
    Case(
        "s1_robot_torque_slopes",
        "fail:muijres_2014_animal_roll_inertia_normalised",
        _s1(),
        sourced=_registry("muijres_2014_animal_roll_inertia_normalised"),
    ),
    Case(
        "s1_robot_torque_slopes",
        "fail:muijres_2014_animal_pitch_inertia_normalised",
        _s1(),
        sourced=_registry("muijres_2014_animal_pitch_inertia_normalised"),
    ),
    # s1_robot_reynolds_reproduction: R 30 cm, Φ 150°, f 0.25 Hz, c̄ 8 cm, ν 0.9 cm²/s
    Case(
        "s1_robot_reynolds_reproduction",
        "pass",
        _s1(),
        values={
            "reynolds_peak_to_peak": 2 * 30 * math.radians(150) * 0.25 * 8 / 0.9,
            "reynolds_half_amplitude": 2 * 30 * math.radians(75) * 0.25 * 8 / 0.9,
            "reynolds_printed": 120.0,
        },
        sourced=_registry(),
    ),
    *(
        Case(
            "s1_robot_reynolds_reproduction",
            f"fail:{name}",
            _s1(),
            sourced=_registry(name),
        )
        for name in _ROBOT_INPUTS
    ),
    # s1_robot_operating_point, both branches printed: the fly with R 0.25 cm, Φ 136°,
    # f 12.5 Hz, c̄ 0.08 cm, ν 0.15 cm²/s; the 2014 robot at 0.2 Hz with the robot papers' wing
    # and oil.
    Case(
        "s1_robot_operating_point",
        "pass",
        _s1(),
        values={
            "fly_geometry_printed": 1,
            "robot_frequency_printed": 1,
            "fly_reynolds_number": [2 * 0.25 * math.radians(136) * 12.5 * 0.08 / 0.15],
            "robot_reynolds_number": [2 * 30 * math.radians(150) * 0.2 * 8 / 0.9],
        },
        sourced=_registry(**_syn.BOTH_BRANCHES),
    ),
    *(
        Case(
            "s1_robot_operating_point",
            f"fail:{name}",
            _s1(),
            sourced=_registry(name, **_syn.BOTH_BRANCHES),
        )
        for name in _OPERATING_INPUTS
    ),
)

# ----------------------------------------------------------------------------------------------
# flybody (checks_flybody)
# ----------------------------------------------------------------------------------------------

FLYBODY = "load_flybody"


def _flybody(**parts) -> Callable[[], Mapping[str, object]]:
    """Inputs: a synthetic flybody result, built when the case runs."""
    return lambda: {FLYBODY: _fb.result(**parts)}


def _flybody_changed(change) -> Callable[[], Mapping[str, object]]:
    """Inputs: the synthetic clip set with ``change(clips, indices)`` applied first."""

    def build():
        clips, indices = _fb.clip_arrays()
        change(clips, indices)
        return {FLYBODY: _fb.result(clips=clips, indices=indices)}

    return build


def _extra_original(clips, indices) -> None:
    clips[len(clips)] = dict(clips[0], trajectory_type="evasion_original")
    indices["evasion_original"].append(len(clips) - 1)


def _reflection_off(amount: float):
    def change(clips, indices) -> None:
        reflected = clips[indices["evasion_reflected"][1]]
        positions = reflected["positions"].copy()
        positions[2, 1] += amount
        reflected["positions"] = positions

    return change


def _timestep(relative: float) -> Callable[[], Mapping[str, object]]:
    return _flybody(timestep=_fb.TIMESTEP * (1 + relative))


def _pattern_off(residual: float) -> Callable[[], Mapping[str, object]]:
    """A pattern with one sample moved so the fitted residual is ``residual``."""

    def build():
        pattern = _fb.pattern_from(_fb.yan()).copy()
        pattern[5, 1] += residual / (1 - 1 / _fb.ROWS)
        return {FLYBODY: _fb.result(pattern=pattern)}

    return build


def _yan_blobs(close: float | None = None) -> Callable[[], tuple[object, Mapping]]:
    return lambda: _fb.fmech_root(_fb.yan_text(_fb.yan(close)))


def _close_case(label: str, close: float) -> Case:
    return Case(
        "flybody_wing_pattern_from_fmech",
        label,
        _flybody(pattern=_fb.pattern_from(_fb.yan(close))),
        blobs=_yan_blobs(close),
    )


_TOTAL = sum(2 * count for count in _fb.COUNTS.values())

FLYBODY_CASES: tuple[Case, ...] = (
    # flybody_clip_counts
    Case("flybody_clip_counts", "pass", _flybody(), sourced=_fb.sourced),
    Case(
        "flybody_clip_counts",
        "fail:pairs",
        _flybody_changed(_extra_original),
        sourced=lambda: _fb.sourced(total=_TOTAL + 1),
    ),
    Case(
        "flybody_clip_counts",
        "fail:total",
        _flybody(),
        sourced=lambda: _fb.sourced(total=_TOTAL + 2),
    ),
    # flybody_reflection_pairs
    Case("flybody_reflection_pairs", "pass", _flybody()),
    Case(
        "flybody_reflection_pairs",
        "fail:reflection",
        _flybody_changed(_reflection_off(2e-6)),
    ),
    Case(
        "flybody_reflection_pairs",
        "inside:reflection",
        _flybody_changed(_reflection_off(0.9e-6)),
    ),
    Case(
        "flybody_reflection_pairs",
        "outside:reflection",
        _flybody_changed(_reflection_off(1.1e-6)),
    ),
    # flybody_timestep: the file in seconds, the registry in milliseconds
    Case("flybody_timestep", "pass", _flybody(), sourced=_fb.sourced),
    Case("flybody_timestep", "fail:timestep", _timestep(2.7e-6), sourced=_fb.sourced),
    Case(
        "flybody_timestep", "inside:timestep", _timestep(0.9e-12), sourced=_fb.sourced
    ),
    Case(
        "flybody_timestep", "outside:timestep", _timestep(1.1e-12), sourced=_fb.sourced
    ),
    # flybody_wing_pattern_from_fmech
    Case("flybody_wing_pattern_from_fmech", "pass", _flybody(), blobs=_yan_blobs()),
    Case(
        "flybody_wing_pattern_from_fmech",
        "fail:agreement",
        _pattern_off(2e-6),
        blobs=_yan_blobs(),
    ),
    Case(
        "flybody_wing_pattern_from_fmech",
        "inside:agreement",
        _pattern_off(0.9e-6),
        blobs=_yan_blobs(),
    ),
    Case(
        "flybody_wing_pattern_from_fmech",
        "outside:agreement",
        _pattern_off(1.1e-6),
        blobs=_yan_blobs(),
    ),
    _close_case("fail:margin", 0.5e-3),
    _close_case("inside:margin", 1.1e-3),
    _close_case("outside:margin", 0.9e-3),
)

CASES: tuple[Case, ...] = (*S1_CASES, *FLYBODY_CASES)
