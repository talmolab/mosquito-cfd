"""Outcome, C5 control and flags of the production-box settling study.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``:
- "Pre-registered study outcome" / "Every outcome and the precedence" (task 4.1);
- "C5 control" / "C5 passes and fails" (task 4.2);
- "Study noise and timestep flags" / "Flags and failed runs" (task 4.3).

The outcome cases run on the study's own run table. Each run's coefficients are synthetic: a
sinusoid scaled per role, so that d1 = 0.003, d2 = 0.001 and D_noise = 0 in every cell (K 1.5
measured for the reference_3 kinematics, 3 borrowed for the others), and a production run can be
given an offset in one beat to set D_P there. The settle-beats verdicts come from an injected
evaluator; one case runs the default ``settling.evaluate_run`` end to end.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.force_surrogate import settling
from mosquito_cfd.force_surrogate.metadata_capture import read_dt_series_from_run_log

DT = 5e-4
F_STAR = 1.0
ROOT2 = math.sqrt(2)
#: Role scales: d1 = |R2 - R| = 0.003, d2 = |R3 - R2| = 0.001 (RMS of sin is 1 / sqrt 2).
SCALE = {
    ps.ROLE_PRODUCTION: 1.0,
    ps.ROLE_REFERENCE: 1.0,
    ps.ROLE_REFERENCE_2: 1.0 + 0.003 * ROOT2,
    ps.ROLE_REFERENCE_3: 1.0 + 0.004 * ROOT2,
    ps.ROLE_NOISE: 1.0,
    ps.ROLE_PROBE: 1.0,
}
TABLE = ps.RUN_TABLE
KINEMATICS = ps.kinematics_of(TABLE, ps.ROLE_PRODUCTION)
VERDICT_ROLES = (
    ps.ROLE_PRODUCTION,
    ps.ROLE_REFERENCE,
    ps.ROLE_REFERENCE_2,
    ps.ROLE_REFERENCE_3,
)


def _one(role, kinematics):
    (row,) = ps.rows_of(TABLE, role, kinematics)
    return row


S35, S45, S55 = KINEMATICS
P55 = _one(ps.ROLE_PRODUCTION, S55)
R55 = _one(ps.ROLE_REFERENCE, S55)
R3_55 = _one(ps.ROLE_REFERENCE_3, S55)
(PROBE,) = ps.rows_of(TABLE, ps.ROLE_PROBE)
(NOISE,) = ps.rows_of(TABLE, ps.ROLE_NOISE)


# --------------------------------------------------------------------------- helpers


def _frame(signal) -> pd.DataFrame:
    """16 beats at f* = 1 on the solver's grid; every coefficient is ``signal``."""
    time = np.arange(round(ps.STUDY_BEATS / F_STAR / DT)) * DT
    cycles = time * F_STAR
    phase = np.mod(cycles, 1.0)
    wingbeat = np.floor(cycles).astype(np.int64)
    data = {"time": time, "phase": phase, "wingbeat": wingbeat}
    values = signal(wingbeat, phase)
    for c in ps.bp.COEFFICIENTS:
        data[c] = values
    return pd.DataFrame(data)


def _scaled(scale, offset=0.0, beat=None):
    """``(scale + offset in beat) * sin``: D_P = offset / sqrt 2 in that beat against R."""

    def signal(wingbeat, phase):
        extra = 0.0 if beat is None else np.where(wingbeat == beat - 1, offset, 0.0)
        return (scale + extra) * np.sin(2 * np.pi * phase)

    return signal


def _verdict(run, n_star, *, contracting=True):
    return settling.RunVerdict(
        run,
        n_star,
        contracting,
        0.0,
        "CF_z",
        binding_beat=n_star,
        binding_target="CF_z",
    )


@functools.cache
def _study(run, offset, beat, n_star):
    """``build_run`` with stand-ins; the evaluator is injected and returns ``N*_run``."""
    (row,) = (r for r in TABLE if r.run == run)
    frame = _frame(_scaled(SCALE[row.role], offset, beat))
    return ps.build_run(
        row,
        load_record=lambda r: {"run": r.run},
        check_timing=lambda r, record: None,
        f_star=lambda r: F_STAR,
        coefficients=lambda r, record: frame,
        evaluate=lambda name, rows, **kwargs: _verdict(name, n_star),
    )


@pytest.fixture(autouse=True, scope="module")
def _clear_the_study_cache():
    """Release the cached runs (about 2.3 MB each) when this module finishes."""
    yield
    _study.cache_clear()


def _states(
    *,
    n_star=6,
    n_run=None,
    d_p=None,
    c5=None,
    inadmissible=(),
    missing=(),
    refused=None,
):
    """One :class:`ps.RunState` per run of the study's table.

    Args:
        n_star: Every run's ``N*_run`` unless ``n_run`` names it (``None``: not settled).
        n_run: ``{run: N*_run}``.
        d_p: ``{kinematics: (offset, beat)}``: the production run's offset (and the noise run's,
            which copies its kinematics' production run).
        c5: ``{run: status}``; a run with a C5 reference otherwise has ``passed``.
        inadmissible: Runs whose record loaded but which failed a later step.
        missing: Runs with no state.
        refused: ``{run: stored status}``: runs whose record was refused.
    """
    n_run, d_p, c5, refused = n_run or {}, d_p or {}, c5 or {}, refused or {}
    out = {}
    for row in TABLE:
        if row.run in missing:
            continue
        status = c5.get(row.run, "passed") if row.c5_reference else None
        if row.run in refused:
            study = ps.StudyRun(row.run, False, "record: ValueError: refused")
            out[row.run] = ps.RunState(study, refused[row.run])
            continue
        if row.run in inadmissible:
            study = ps.StudyRun(
                row.run, False, "beats: ValueError: short", record={"run": row.run}
            )
            out[row.run] = ps.RunState(study, status)
            continue
        offset, beat = (0.0, None)
        if row.role in (ps.ROLE_PRODUCTION, ps.ROLE_NOISE, ps.ROLE_PROBE):
            offset, beat = d_p.get(row.kinematics, (0.0, None))
        study = _study(row.run, offset, beat, n_run.get(row.run, n_star))
        out[row.run] = ps.RunState(study, status)
    return out


def _outcome(**kwargs):
    return ps.outcome(TABLE, _states(**kwargs))


DEPARTS = (0.04 * ROOT2, 3)  # D_P 0.04: departs whatever ε* (0.0045 or 0.009)
INCONCLUSIVE = (0.018 * ROOT2, 3)  # D_P 0.018: neither holds nor departs


# --------------------------------------------------------------------------- 4.1 outcome


def test_the_synthetic_runs_hold_everywhere():
    """The helper's premise: with no offset every kinematics holds, K as designed."""
    states = _states()
    study = {name: s.study for name, s in states.items()}
    cells = ps.error_cells(TABLE, ps.study_distances(TABLE, study))
    cell = cells[S55][(5, "CF_x")]
    assert cell.reason == ps.REASON_MEASURED and cell.k == pytest.approx(1.5, rel=1e-6)
    assert cells[S35][(5, "CF_x")].k == ps.K_FLOOR_BORROWED


def test_settled_carries_every_field():
    result = _outcome()
    assert result.outcome == "settled" == ps.SETTLED
    assert result.n == 6 and type(result.n) is int
    assert result.decision.action == "regenerate" and result.decision.n_star == 6
    assert result.decision.reason
    assert result.verdicts == {k: "holds" for k in KINEMATICS}
    expected_runs = {r.run for r in TABLE if r.role in VERDICT_ROLES}
    assert set(result.n_star_run) == expected_runs
    assert all(v == 6 for v in result.n_star_run.values())
    assert set(result.far_field) == set(KINEMATICS)
    assert result.far_field[S55].run == R3_55.run
    assert result.far_field[S35].run == _one(ps.ROLE_REFERENCE_2, S35).run
    assert all(d.action == "regenerate" and d.reason for d in result.far_field.values())


@pytest.mark.parametrize(
    ("kinematics", "d_p", "expected"),
    [
        (S55, DEPARTS, "box_departs"),
        (S55, INCONCLUSIVE, "box_inconclusive"),
        (S35, DEPARTS, "box_departs"),
        (S35, INCONCLUSIVE, "box_inconclusive"),
    ],
)
def test_measured_and_borrowed_k_kinematics_depart_and_are_inconclusive(
    kinematics, d_p, expected
):
    """s55 has K 1.5 measured (ε* 0.0045), s35 K 3 borrowed (ε* 0.009)."""
    result = _outcome(d_p={kinematics: d_p})
    assert result.outcome == expected
    assert result.verdicts[kinematics] == expected.removeprefix("box_")


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({"c5": {P55.run: "failed"}}, "control_failed"),
        ({"inadmissible": {_one(ps.ROLE_REFERENCE, S35).run}}, "inadmissible"),
        ({"missing": {_one(ps.ROLE_REFERENCE_2, S45).run}}, "inadmissible"),
        ({"inadmissible": {NOISE.run}}, "inadmissible"),
        ({"n_run": {_one(ps.ROLE_PRODUCTION, S35).run: None}}, "stop_not_settled"),
        ({"d_p": {S45: DEPARTS}}, "box_departs"),
        ({"n_run": {_one(ps.ROLE_REFERENCE_2, S35).run: 8}}, "box_assisted"),
        ({"n_run": {_one(ps.ROLE_REFERENCE_2, S35).run: None}}, "box_assisted"),
        ({"d_p": {S45: INCONCLUSIVE}}, "box_inconclusive"),
    ],
    ids=[
        "1-c5-failed",
        "2-inadmissible",
        "2-missing",
        "2-noise-inadmissible",
        "3-stop",
        "4-departs",
        "5-far-field-late",
        "5-far-field-unsettled",
        "6-inconclusive",
    ],
)
def test_each_condition_alone(kwargs, expected):
    assert _outcome(**kwargs).outcome == expected


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        (
            {
                "c5": {P55.run: "failed"},
                "inadmissible": {_one(ps.ROLE_REFERENCE, S35).run},
            },
            "control_failed",
        ),
        ({"c5": {R55.run: "reference_missing"}}, "control_failed"),
        ({"inadmissible": {PROBE.run}}, "settled"),
        ({"c5": {PROBE.run: "failed"}}, "control_failed"),
        ({"missing": {PROBE.run}}, "control_failed"),
        ({"refused": {PROBE.run: "passed"}}, "control_failed"),
        ({"refused": {P55.run: "failed"}}, "control_failed"),
        (
            {
                "inadmissible": {_one(ps.ROLE_REFERENCE, S35).run},
                "n_run": {_one(ps.ROLE_PRODUCTION, S45).run: None},
            },
            "inadmissible",
        ),
        (
            {"n_run": {_one(ps.ROLE_PRODUCTION, S35).run: None}, "d_p": {S45: DEPARTS}},
            "stop_not_settled",
        ),
        (
            {
                "d_p": {S45: DEPARTS},
                "n_run": {_one(ps.ROLE_REFERENCE_2, S35).run: None},
            },
            "box_departs",
        ),
        (
            {
                "n_run": {_one(ps.ROLE_REFERENCE_2, S35).run: None},
                "d_p": {S45: INCONCLUSIVE},
            },
            "box_assisted",
        ),
    ],
    ids=[
        "c5-and-inadmissible",
        "c5-reference-missing",
        "probe-inadmissible-alone",
        "probe-c5-failed",
        "no-probe-record",
        "refused-probe-stores-passed",
        "refused-p55-stores-failed",
        "inadmissible-and-stop",
        "stop-and-departs",
        "departs-and-unsettled-far-field",
        "unsettled-far-field-and-inconclusive",
    ],
)
def test_the_precedence(kwargs, expected):
    assert _outcome(**kwargs).outcome == expected


def test_far_field_is_compared_with_n_star_not_its_own_production_run():
    """N* = 10; s35's production settled at 7 and its far-field run (R2) at 8: not assisted."""
    p35 = _one(ps.ROLE_PRODUCTION, S35).run
    r2_35 = _one(ps.ROLE_REFERENCE_2, S35).run
    result = _outcome(n_star=10, n_run={p35: 7, r2_35: 8})
    assert result.n == 10
    assert result.outcome == "settled"


@pytest.mark.parametrize(("far", "expected"), [(11, "box_assisted"), (10, "settled")])
def test_far_field_after_n_star_is_assisted_and_at_n_star_is_not(far, expected):
    r2_35 = _one(ps.ROLE_REFERENCE_2, S35).run
    assert _outcome(n_star=10, n_run={r2_35: far}).outcome == expected


def test_the_far_field_run_is_r2_when_there_is_no_r3():
    """R2 unsettled and R settled at 6, N* = 10: R2 is s35's far-field run, so assisted."""
    r_35 = _one(ps.ROLE_REFERENCE, S35).run
    r2_35 = _one(ps.ROLE_REFERENCE_2, S35).run
    result = _outcome(n_star=10, n_run={r2_35: None, r_35: 6})
    assert result.outcome == "box_assisted"
    assert result.far_field[S35].action == "stop"


def test_the_far_field_run_is_r3_when_there_is_one():
    """R_s55 unsettled, R3_s55 settled at N*: not assisted."""
    result = _outcome(n_star=10, n_run={R55.run: None, R3_55.run: 10})
    assert result.outcome == "settled"
    assert result.n_star_run[R55.run] is None
    assert result.far_field[S55].run == R3_55.run


@pytest.mark.parametrize(("beat", "expected"), [(16, "settled"), (9, "box_departs")])
def test_a_departure_counts_only_through_n_star(beat, expected):
    result = _outcome(n_star=9, d_p={S45: (0.04 * ROOT2, beat)})
    assert result.outcome == expected


@pytest.mark.parametrize(
    ("n_star", "action"),
    [(5, "regenerate"), (7, "regenerate_needs_cost_approval")],
)
def test_both_regenerate_actions_give_settled_with_n(n_star, action):
    result = _outcome(n_star=n_star)
    assert result.outcome == "settled" and result.n == n_star
    assert result.decision.action == action


def test_stop_not_settled_has_no_n_and_no_verdicts():
    p35 = _one(ps.ROLE_PRODUCTION, S35).run
    result = _outcome(n_run={p35: None})
    assert result.outcome == "stop_not_settled"
    assert result.n is None
    assert result.verdicts == {k: None for k in KINEMATICS}
    assert result.decision.action == "stop" and p35 in result.decision.reason
    assert result.n_star_run[p35] is None


def test_an_unsettled_outcome_carries_its_verdicts_but_no_n():
    result = _outcome(d_p={S45: DEPARTS})
    assert result.outcome == "box_departs" and result.n is None
    assert result.verdicts == {S35: "holds", S45: "departs", S55: "holds"}


def test_a_numpy_n_star_reaches_the_verdict_as_an_int():
    """``evaluate_run`` may give numpy integers; ``box_verdict`` takes only an int."""
    states = _states()
    for name, state in states.items():
        verdict = state.study.verdict
        if verdict is not None:
            v = dataclasses.replace(verdict, n_star=np.int64(verdict.n_star))
            states[name] = ps.RunState(
                dataclasses.replace(state.study, verdict=v), state.c5_status
            )
    result = ps.outcome(TABLE, states)
    assert result.outcome == "settled"
    assert result.n == 6 and type(result.n) is int


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("passed", "settled"),
        ("failed", "control_failed"),
        ("reference_missing", "control_failed"),
        ("reference_refused", "control_failed"),
    ],
)
def test_the_outcome_reads_each_stored_status_and_no_csv(monkeypatch, status, expected):
    """Built from stored statuses alone: any CSV read or C5 call would raise."""
    states = _states(c5={R3_55.run: status})

    def refuse(*args, **kwargs):
        raise AssertionError("the outcome read a file")

    monkeypatch.setattr(ps.pd, "read_csv", refuse)
    monkeypatch.setattr(ps, "c5_control", refuse)
    monkeypatch.setattr(Path, "read_bytes", refuse)
    assert ps.outcome(TABLE, states).outcome == expected


def test_the_default_evaluator_end_to_end():
    """``settling.evaluate_run`` itself on periodic synthetic frames."""
    states = {}
    for row in TABLE:
        frame = _frame(_scaled(SCALE[row.role]))
        study = ps.build_run(
            row,
            load_record=lambda r: {"run": r.run},
            check_timing=lambda r, record: None,
            f_star=lambda r: F_STAR,
            coefficients=lambda r, record, frame=frame: frame,
        )
        assert study.admissible, study.reason
        states[row.run] = ps.RunState(study, "passed" if row.c5_reference else None)
    result = ps.outcome(TABLE, states)
    production = [
        states[r.run].study.verdict for r in ps.rows_of(TABLE, ps.ROLE_PRODUCTION)
    ]
    expected = settling.decide_beat_count(production)
    assert result.decision == expected
    assert result.outcome == "settled" and result.n == expected.n_star
    assert result.n == settling.MIN_BEATS  # periodic frames settle at the first count


def test_outcome_refuses_a_bad_table():
    with pytest.raises(ps.RunTableError):
        ps.outcome(tuple(r for r in TABLE if r.role != ps.ROLE_NOISE), _states())


def test_outcome_passes_the_thresholds_through():
    """D_P 0.018 is inconclusive at τ 0.02 and holds at τ 0.05."""
    states = _states(d_p={S45: INCONCLUSIVE})
    assert ps.outcome(TABLE, states).outcome == "box_inconclusive"
    loose = ps.bp.Thresholds(force=0.05, moment=0.05)
    assert ps.outcome(TABLE, states, thresholds=loose).outcome == "settled"


# --------------------------------------------------------------------------- 4.2 C5

F_S55 = 1.15
FORCES = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")


def _forces(steps: np.ndarray) -> pd.DataFrame:
    """``iStep``, ``time`` and ``Fx..Mz`` at ``steps``; values near 2, so 1 print unit is 1e-5."""
    time = steps * DT
    data = {"iStep": steps, "time": time}
    for i, c in enumerate(FORCES):
        data[c] = 2.0 + 0.5 * np.sin(2 * np.pi * F_S55 * time + i)
    return pd.DataFrame(data)


def _n_steps(beats):
    return math.ceil(round(beats / F_S55 / DT, 9))


def _reference_csv(path, *, clamped_value=1e6):
    """4 beats: the t = 0 row repeated (a zero placeholder first) and a large clamped row."""
    frame = _forces(np.arange(_n_steps(ps.C5_BEATS)))
    frame.loc[frame.index[-1], FORCES] = clamped_value
    placeholder = frame.iloc[[0]].copy()
    placeholder[list(FORCES)] = 0.0
    pd.concat([placeholder, frame]).to_csv(path, index=False)
    return path


def _run_csv(path, *, steps=None, change=None):
    """16 beats (or ``steps`` rows); ``change = (step, column, delta)`` edits one value."""
    frame = _forces(np.arange(_n_steps(ps.STUDY_BEATS) if steps is None else steps))
    if change is not None:
        step, column, delta = change
        frame.loc[frame["iStep"] == step, column] += delta
    frame.to_csv(path, index=False)
    return path


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _c5(row, run_csv, reference_csv, *, sha=None):
    return ps.c5_control(
        row,
        run_csv,
        reference_csv,
        reference_sha256=_sha(reference_csv) if sha is None else sha,
        f_star=F_S55,
    )


def test_c5_passes_with_n_compared_after_dedup_and_the_clamped_drop(tmp_path):
    ref = _reference_csv(tmp_path / "ref.csv")
    result = _c5(P55, _run_csv(tmp_path / "run.csv"), ref)
    assert result.status == "passed" == ps.C5_PASSED
    assert result.n_compared == 6956
    assert result.max_print_units == 0.0
    assert result.exact is None  # only the probe states exact equality


def test_c5_needs_the_reference_de_duplicated(tmp_path, monkeypatch):
    ref = _reference_csv(tmp_path / "ref.csv")
    run = _run_csv(tmp_path / "run.csv")
    monkeypatch.setattr(ps, "deduplicate_init_iter_rows", lambda raw, **kw: raw)
    assert _c5(P55, run, ref).status == "failed"


def test_c5_fails_with_the_stop_times_swapped(tmp_path, monkeypatch):
    """Swapped, the run stops at 4 beats and lacks the reference's last step (6956)."""
    ref = _reference_csv(tmp_path / "ref.csv")
    run = _run_csv(tmp_path / "run.csv")
    reference = ps.deduplicate_init_iter_rows(
        pd.read_csv(ref), name="ref", csv_path=ref
    )
    swapped = settling.compare_force_csv(
        run,
        reference,
        config_name="swapped",
        dt=DT,
        run_stop_time=ps.C5_BEATS / F_S55,
        reference_stop_time=ps.STUDY_BEATS / F_S55,
        declared_steps=None,
    )
    assert not swapped.passed and "missing step 6956" in swapped.failures[0]
    assert _c5(P55, run, ref).status == "passed"
    compare = ps.compare_force_csv

    def swap(*args, run_stop_time, reference_stop_time, **kwargs):
        return compare(
            *args,
            run_stop_time=reference_stop_time,
            reference_stop_time=run_stop_time,
            **kwargs,
        )

    monkeypatch.setattr(ps, "compare_force_csv", swap)
    assert _c5(P55, run, ref).status == "failed"


@pytest.mark.parametrize(("units", "status"), [(3.0, "failed"), (1.4, "passed")])
def test_c5_tolerance_in_print_units(tmp_path, units, status):
    """At Fy near 2, 1.5 print units (1.5e-5) exceed 1e-9 times the column maximum."""
    ref = _reference_csv(tmp_path / "ref.csv")
    run = _run_csv(tmp_path / "run.csv", change=(100, "Fy", units * 1e-5))
    result = _c5(P55, run, ref)
    assert result.status == status
    assert result.max_print_units == pytest.approx(units, rel=1e-6)


def test_a_reference_with_another_sha256_is_refused(tmp_path):
    ref = _reference_csv(tmp_path / "ref.csv")
    result = _c5(P55, _run_csv(tmp_path / "run.csv"), ref, sha="0" * 64)
    assert result.status == "reference_refused" == ps.C5_REFERENCE_REFUSED
    assert P55.run in result.detail and result.n_compared == 0


def test_a_missing_reference_is_reported(tmp_path):
    result = _c5(
        P55, _run_csv(tmp_path / "run.csv"), tmp_path / "absent.csv", sha="0" * 64
    )
    assert result.status == "reference_missing" == ps.C5_REFERENCE_MISSING
    assert P55.run in result.detail


def test_the_probe_compares_its_steps_and_states_exact_equality(tmp_path):
    ref = _reference_csv(tmp_path / "ref.csv")
    run = _run_csv(tmp_path / "probe.csv", steps=ps.PROBE_STEPS + 1)
    result = _c5(PROBE, run, ref)
    assert result.status == "passed" and result.n_compared == ps.PROBE_STEPS
    assert result.exact is True


def test_a_probe_one_print_unit_off_passes_but_is_not_exact(tmp_path):
    ref = _reference_csv(tmp_path / "ref.csv")
    run = _run_csv(
        tmp_path / "probe.csv", steps=ps.PROBE_STEPS + 1, change=(7, "Mz", 1e-5)
    )
    result = _c5(PROBE, run, ref)
    assert result.status == "passed" and result.exact is False
    assert result.max_print_units == pytest.approx(1.0, rel=1e-6)


def test_a_failed_probe_is_not_exact(tmp_path):
    ref = _reference_csv(tmp_path / "ref.csv")
    run = _run_csv(
        tmp_path / "probe.csv", steps=ps.PROBE_STEPS + 1, change=(7, "Mz", 1.0)
    )
    result = _c5(PROBE, run, ref)
    assert result.status == "failed" and result.exact is False


def test_c5_refuses_a_run_without_a_c5_reference(tmp_path):
    row = _one(ps.ROLE_PRODUCTION, S35)
    assert row.c5_reference is None
    with pytest.raises(ValueError, match=row.run):
        _c5(row, tmp_path / "run.csv", tmp_path / "ref.csv", sha="0" * 64)


# --------------------------------------------------------------------------- 4.3 flags


def _run_log(path, dts):
    """A ``run.log`` with one ``STEP = .. TIME = .. DT = ..`` line per step.

    As the solver prints it: TIME is the time after the step, so a non-finite dt makes TIME
    non-finite on its line and on every later one.
    """
    lines, time = [], 0.0
    for i, dt in enumerate(dts, start=1):
        time += dt
        lines.append(f"STEP = {i} TIME = {time!r} DT = {dt!r}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _series(tmp_path, dts):
    return read_dt_series_from_run_log(_run_log(tmp_path / "run.log", dts))


def test_an_interior_step_below_dt_is_flagged(tmp_path):
    series = _series(tmp_path, [DT] * 5 + [4.9e-4] + [DT] * 5)
    fields = ps.timing_fields(series)
    assert fields is not None and ps.dt_flag(fields) is True


def test_a_short_clamped_final_step_is_not_flagged(tmp_path):
    series = _series(tmp_path, [DT] * 10 + [3e-4])
    fields = ps.timing_fields(series)
    assert fields is not None and ps.dt_flag(fields) is False


@pytest.mark.parametrize(
    "dts",
    [[DT] * 4 + [math.nan] + [DT] * 4, [DT] * 8 + [math.nan], [DT]],
    ids=["nan-interior", "nan-final", "single-step"],
)
def test_a_failed_dt_series_has_null_fields_and_is_inadmissible(tmp_path, dts):
    series = _series(tmp_path, dts)
    assert ps.timing_fields(series) is None
    with pytest.raises(ValueError):
        ps.check_dt_series(series)
    run = ps.build_run(
        P55,
        load_record=lambda r: {"dt": series},
        check_timing=lambda r, record: ps.check_dt_series(record["dt"]),
        f_star=lambda r: F_STAR,
        coefficients=lambda r, record: _frame(_scaled(1.0)),
    )
    assert not run.admissible and run.reason.startswith("timing: ValueError: ")


def test_d_noise_above_a_tenth_of_tau_is_flagged():
    d_noise = {key: 0.0 for key in ps.STUDY_KEYS}
    d_noise[(5, "CF_x")] = 0.003
    d_noise[(6, "CF_y")] = 0.002
    assert ps.noise_flags(d_noise) == [(5, "CF_x")]
    loose = ps.bp.Thresholds(force=0.05, moment=0.05)
    assert ps.noise_flags(d_noise, thresholds=loose) == []


def test_a_non_finite_d_noise_is_flagged():
    d_noise = {key: 0.0 for key in ps.STUDY_KEYS}
    d_noise[(2, "CF_z")] = math.inf
    d_noise[(3, "CF_z")] = math.nan
    assert ps.noise_flags(d_noise) == [(2, "CF_z"), (3, "CF_z")]


def test_no_flag_changes_the_outcome(monkeypatch):
    """The outcome is the same when every flag function raises: it consults none."""
    cases = [{}, {"d_p": {S45: INCONCLUSIVE}}, {"d_p": {S45: DEPARTS}}]
    before = [_outcome(**kwargs) for kwargs in cases]

    def refuse(*args, **kwargs):
        raise AssertionError("the outcome consulted a flag")

    for name in ("noise_flags", "dt_flag", "timing_fields"):
        monkeypatch.setattr(ps, name, refuse)
    assert [_outcome(**kwargs) for kwargs in cases] == before


def test_a_dt_flag_does_not_change_the_outcome(tmp_path):
    """A run with a flagged interior step stays admissible; the outcome is still settled."""
    series = _series(tmp_path, [DT] * 5 + [4.9e-4] + [DT] * 5)
    assert ps.dt_flag(ps.timing_fields(series))
    states = _states()
    frame = _frame(_scaled(1.0))
    flagged = ps.build_run(
        P55,
        load_record=lambda r: {"dt": series},
        check_timing=lambda r, record: ps.check_dt_series(record["dt"]),
        f_star=lambda r: F_STAR,
        coefficients=lambda r, record: frame,
        evaluate=lambda name, rows, **kwargs: _verdict(name, 6),
    )
    assert flagged.admissible
    states[P55.run] = ps.RunState(flagged, "passed")
    assert ps.outcome(TABLE, states).outcome == "settled"


# --------------------------------------------------------------------------- 4.2 C5, review of 1b-ii


def test_c5_stores_the_tolerance_fraction(tmp_path):
    """``max |diff| / tolerance``: the pass rule's own measure, at most 1 exactly on a pass."""
    ref = _reference_csv(tmp_path / "ref.csv")
    run = _run_csv(tmp_path / "run.csv")
    assert _c5(P55, run, ref).max_tolerance_fraction == 0.0
    for units, status in ((1.4, "passed"), (3.0, "failed")):
        run = _run_csv(tmp_path / "run.csv", change=(100, "Fy", units * 1e-5))
        result = _c5(P55, run, ref)
        assert result.status == status
        assert result.max_tolerance_fraction == pytest.approx(units / 1.5, rel=1e-6)


def test_a_near_zero_reference_passes_on_the_column_tolerance(tmp_path):
    """An exact-zero reference value has no print unit; the pass rule uses 1e-9 of the column
    maximum there. The print-unit maximum is then not finite and is stored as None."""
    ref_path = tmp_path / "ref.csv"
    _reference_csv(ref_path)
    frame = pd.read_csv(ref_path)
    frame.loc[frame["iStep"] == 50, "Fz"] = 0.0
    frame.to_csv(ref_path, index=False)
    run = _run_csv(tmp_path / "run.csv")
    data = pd.read_csv(run)
    data.loc[data["iStep"] == 50, "Fz"] = 1e-12
    data.to_csv(run, index=False)
    result = _c5(P55, run, ref_path)
    assert result.status == "passed"
    assert result.max_print_units is None
    assert 0.0 < result.max_tolerance_fraction <= 1.0


def test_a_non_finite_run_value_fails_with_null_numbers(tmp_path):
    ref = _reference_csv(tmp_path / "ref.csv")
    run = _run_csv(tmp_path / "run.csv", change=(200, "Mx", math.nan))
    result = _c5(P55, run, ref)
    assert result.status == "failed" and result.n_compared == 6956
    assert result.max_print_units is None and result.max_tolerance_fraction is None


def test_nothing_compared_gives_null_numbers(tmp_path):
    ref = _reference_csv(tmp_path / "ref.csv")
    frame = pd.read_csv(_run_csv(tmp_path / "run.csv"))
    frame[frame["iStep"] != 300].to_csv(tmp_path / "gap.csv", index=False)
    result = _c5(P55, tmp_path / "gap.csv", ref)
    assert result.status == "failed" and result.n_compared == 0
    assert result.max_print_units is None and result.max_tolerance_fraction is None
    probe = _c5(PROBE, _run_csv(tmp_path / "short.csv", steps=300), ref)
    assert probe.status == "failed" and probe.n_compared == 0
    assert probe.max_print_units is None and probe.exact is False


def test_the_detail_names_no_directory(tmp_path):
    """A run CSV the extractor's de-duplication refuses: its message names the file only."""
    ref = _reference_csv(tmp_path / "ref.csv")
    frame = pd.read_csv(_run_csv(tmp_path / "run.csv"))
    frame.loc[frame.index[10], "iStep"] = 3
    frame.to_csv(tmp_path / "backwards.csv", index=False)
    result = _c5(P55, tmp_path / "backwards.csv", ref)
    assert result.status == "failed"
    assert "backwards.csv" in result.detail
    assert str(tmp_path) not in result.detail
    assert tmp_path.as_posix() not in result.detail


# --------------------------------------------------------------------------- 4.1 outcome, review of 1b-ii


def test_outcome_refuses_a_state_under_another_run_s_name():
    states = _states()
    p35 = _one(ps.ROLE_PRODUCTION, S35).run
    states[P55.run] = ps.RunState(states[p35].study, "passed")
    with pytest.raises(ValueError, match=p35):
        ps.outcome(TABLE, states)


def test_n_star_run_is_the_verdict_s_n_star_even_when_the_run_stops():
    """The spec's N*_run is the RunVerdict's n_star; whether it settled is the far-field
    decision (a noise floor above MAX_NOISE stops a run that has an n_star)."""
    states = _states()
    r3 = states[R3_55.run]
    noisy = dataclasses.replace(r3.study.verdict, max_noise=2 * settling.MAX_NOISE)
    states[R3_55.run] = ps.RunState(
        dataclasses.replace(r3.study, verdict=noisy), r3.c5_status
    )
    result = ps.outcome(TABLE, states)
    assert result.n_star_run[R3_55.run] == 6
    assert result.far_field[S55].action == "stop"
    assert result.outcome == "box_assisted"


# --------------------------------------------------------------------------- 4.2 C5, re-review of 1b-ii


def _prepend_negative_step(path):
    """A row at ``iStep -1``, ``time -dt`` (forces 2.0) before the CSV's first row."""
    frame = pd.read_csv(path)
    row = frame.iloc[[0]].copy()
    row["iStep"], row["time"] = -1, -DT
    row[list(FORCES)] = 2.0
    pd.concat([row, frame]).to_csv(path, index=False)
    return path


def test_c5_numbers_cover_only_the_compared_steps(tmp_path):
    """Steps below 0 do not widen the range: step 400 is not one of the probe's 400 steps."""
    ref = _prepend_negative_step(_reference_csv(tmp_path / "ref.csv"))
    run = _run_csv(
        tmp_path / "probe.csv", steps=ps.PROBE_STEPS + 1, change=(400, "Fy", 1.0)
    )
    _prepend_negative_step(run)
    result = _c5(PROBE, run, ref)
    assert result.status == "passed"
    assert result.max_tolerance_fraction <= 1.0
    assert result.exact is True


def test_the_hashed_reference_bytes_are_the_parsed_bytes(tmp_path, monkeypatch):
    """The file on disk changes after it was read: C5 judges the bytes it hashed."""
    ref = _reference_csv(tmp_path / "ref.csv")
    pinned = ref.read_bytes()
    sha = _sha(ref)
    changed = pd.read_csv(ref)
    changed[list(FORCES)] += 1.0
    changed.to_csv(ref, index=False)
    read_bytes = Path.read_bytes

    def pinned_read(self):
        return pinned if self == ref else read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", pinned_read)
    result = _c5(P55, _run_csv(tmp_path / "run.csv"), ref, sha=sha)
    assert result.status == "passed"


@pytest.mark.parametrize("spelling", ["str", "posix", "relative"])
def test_the_detail_names_no_directory_however_the_path_is_given(
    tmp_path, monkeypatch, spelling
):
    ref = _reference_csv(tmp_path / "ref.csv")
    frame = pd.read_csv(_run_csv(tmp_path / "run.csv"))
    frame.loc[frame.index[10], "iStep"] = 3
    sub = tmp_path / "sub"
    sub.mkdir()
    frame.to_csv(sub / "backwards.csv", index=False)
    if spelling == "relative":
        monkeypatch.chdir(tmp_path)
        run = "sub/backwards.csv"
    else:
        run = (
            str(sub / "backwards.csv")
            if spelling == "str"
            else (sub / "backwards.csv").as_posix()
        )
    result = _c5(P55, run, ref)
    assert result.status == "failed" and "backwards.csv" in result.detail
    assert "sub/" not in result.detail and "sub\\" not in result.detail
    assert tmp_path.name not in result.detail


def test_a_row_before_step_0_is_judged_and_measured(tmp_path):
    """compare_force_csv judges it, so the numbers include it: failed, fraction above 1."""
    ref = _prepend_negative_step(_reference_csv(tmp_path / "ref.csv"))
    run = _prepend_negative_step(
        _run_csv(tmp_path / "probe.csv", steps=ps.PROBE_STEPS + 1)
    )
    frame = pd.read_csv(run)
    frame.loc[frame["iStep"] == -1, "Fy"] += 1.0
    frame.to_csv(run, index=False)
    result = _c5(PROBE, run, ref)
    assert result.status == "failed"
    assert result.max_tolerance_fraction > 1.0
