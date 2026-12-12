"""Beats, distances, K, ε* and the box verdict of the production-box settling study.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``:
- "Study beats and admissibility" / "Inadmissible runs", "The clamped final row", "Settle beats
  below the study length" (task 3.1);
- "Per-beat error budget" / "Distances over sixteen beats and their arguments" (task 3.2),
  "K and ε* known answers" (task 3.3);
- "Study box verdict" / "Box verdict" (task 3.4);
- "Study run set" / "A synthetic run table" (task 3.5).

Synthetic runs are built on the solver's sampling grid (``time = step * dt``, ``phase = (time *
f*) mod 1``, ``wingbeat = floor(time * f*)``) with ``ceil`` steps, so a non-integer ``stop_time /
dt`` (f* 0.85) leaves the clamped final row the solver writes.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.force_surrogate import settling

DT = 5e-4
COEFFICIENTS = bp.COEFFICIENTS


# --------------------------------------------------------------------------- helpers


def _grid(f_star: float, n_beats: int) -> np.ndarray:
    """The run's step times: ``ceil(stop_time / dt)`` steps from 0, as the solver writes."""
    stop = n_beats / f_star
    return np.arange(math.ceil(round(stop / DT, 9))) * DT


def _base(wingbeat: np.ndarray, phase: np.ndarray) -> np.ndarray:
    return np.sin(2 * np.pi * phase) + 0.3 * np.cos(4 * np.pi * phase)


def _frame(f_star: float, n_beats: int = 16, signal=_base) -> pd.DataFrame:
    """A coefficient frame (``time``, ``phase``, ``wingbeat``, ``CF_*``); every CF is ``signal``."""
    time = _grid(f_star, n_beats)
    cycles = time * f_star
    phase = np.mod(cycles, 1.0)
    wingbeat = np.floor(cycles).astype(np.int64)
    data = {"time": time, "phase": phase, "wingbeat": wingbeat}
    for c in COEFFICIENTS:
        values = signal(wingbeat, phase)
        data[c] = values[c] if isinstance(values, dict) else values
    return pd.DataFrame(data)


def _row(run="A_P", role=ps.ROLE_PRODUCTION, kinematics="ka", settle_beats=16):
    box = ps.ROLE_BOXES[role]
    frames = ps.PRODUCTION_FRAMES if box == "production" else ps.REFERENCE_FRAMES
    overrides = ps.PROBE_OVERRIDES if role == ps.ROLE_PROBE else ()
    return ps.RunRow(
        run, box, kinematics, role, frames, settle_beats, "a5000", None, overrides
    )


def _build(row, frame, fstar, *, evaluate=settling.evaluate_run, **raises):
    """``build_run`` with stand-ins; ``raises`` names the stand-ins that raise."""

    def maybe(name, value):
        def call(*args, **kwargs):
            if name in raises:
                raise raises[name]
            return value(*args, **kwargs) if callable(value) else value

        return call

    return ps.build_run(
        row,
        load_record=maybe("load_record", {"run": row.run}),
        check_timing=maybe("check_timing", None),
        f_star=maybe("f_star", fstar),
        coefficients=maybe("coefficients", lambda r, record: frame),
        evaluate=evaluate,
    )


# --------------------------------------------------------------------------- 3.1 admissibility


def test_an_admissible_run_keeps_its_first_sixteen_beats():
    run = _build(_row(), _frame(1.0), 1.0)
    assert run.admissible and run.reason is None
    assert len(run.beats) == ps.STUDY_BEATS
    assert [int(b["wingbeat"].iloc[0]) for b in run.beats] == list(range(16))
    assert run.verdict is not None and run.verdict.n_star is not None


def _drop_half_of_beat_6(frame: pd.DataFrame) -> pd.DataFrame:
    gone = (frame["wingbeat"] == 5) & (frame["phase"] >= 0.5)
    return frame.loc[~gone]


def _with(frame: pd.DataFrame, value: float) -> pd.DataFrame:
    out = frame.copy()
    out.loc[out.index[1234], "CF_z"] = value
    return out


@pytest.mark.parametrize(
    ("label", "frame", "words"),
    [
        ("15 beats", _frame(1.0, 15), "15 complete beats"),
        ("one NaN", _with(_frame(1.0), np.nan), "not finite"),
        ("one +inf", _with(_frame(1.0), np.inf), "not finite"),
        ("beat 6 incomplete", _drop_half_of_beat_6(_frame(1.0)), "beat 6"),
    ],
)
def test_inadmissible_frames(label, frame, words):
    """Scenario: Inadmissible runs (the frame cases)."""
    run = _build(_row(), frame, 1.0)
    assert not run.admissible, label
    assert words in run.reason
    assert run.beats == () and run.verdict is None


@pytest.mark.parametrize(
    ("raiser", "step"),
    [
        ("load_record", "record"),
        ("check_timing", "timing"),
        ("coefficients", "coefficients"),
        ("f_star", "f*"),
    ],
)
def test_a_raising_step_makes_the_run_inadmissible(raiser, step):
    """Scenario: Inadmissible runs (record loader, timing check, coefficients raise)."""
    run = _build(_row(), _frame(1.0), 1.0, **{raiser: OSError("boom 42")})
    assert not run.admissible
    assert step in run.reason and "boom 42" in run.reason


def test_a_raising_evaluate_run_makes_the_run_inadmissible():
    def evaluate(*args, **kwargs):
        raise settling.SettlingDataError("evaluator broke")

    run = _build(_row(), _frame(1.0), 1.0, evaluate=evaluate)
    assert not run.admissible
    assert "evaluate_run" in run.reason and "evaluator broke" in run.reason


def test_the_timing_check_runs_on_the_loaded_record():
    seen = []
    record = {"run": "A_P", "marker": 7}
    ps.build_run(
        _row(),
        load_record=lambda row: record,
        check_timing=lambda row, rec: seen.append((row.run, rec)),
        f_star=lambda row: 1.0,
        coefficients=lambda row, rec: _frame(1.0),
    )
    assert seen == [("A_P", record)]


# --------------------------------------------------------------------------- 3.1 clamped row


def test_the_clamped_final_row_is_dropped():
    """Scenario: The clamped final row (f* 0.85: 16 / 0.85 / dt is not a whole number)."""
    f_star = 0.85
    stop = ps.STUDY_BEATS / f_star
    clean = _frame(f_star)
    assert float(clean["time"].iloc[-1]) + DT > stop + 1e-9  # the last row is clamped
    spiked = clean.copy()
    spiked.loc[spiked.index[-1], list(COEFFICIENTS)] = 1e6
    a = _build(_row(), spiked, f_star)
    b = _build(_row(run="A_R", role=ps.ROLE_REFERENCE), clean, f_star)
    assert a.admissible and b.admissible
    assert max(float(beat["time"].max()) for beat in a.beats) + DT <= stop + 1e-9
    for c in COEFFICIENTS:
        assert bp.distance(list(a.beats), list(b.beats), 16, c) == 0.0


# --------------------------------------------------------------------------- 3.1 settle beats


def _late_drift(f_star: float):
    """Steady through beat 13, then 5% of its peak per beat in beats 14-16."""
    peak = float(np.max(np.abs(_base(None, np.linspace(0, 1, 100001)))))

    def signal(wingbeat, phase):
        return _base(wingbeat, phase) + 0.05 * peak * np.maximum(wingbeat - 12, 0)

    return _frame(f_star, 16, signal)


def test_settle_beats_below_the_study_length():
    """Scenario: Settle beats below the study length."""
    f_star = 1.0
    frame = _late_drift(f_star)
    far = _row(run="A_R2", role=ps.ROLE_REFERENCE_2, settle_beats=13)
    run = _build(far, frame, f_star)
    assert run.admissible
    assert ps.is_settled(run.verdict)
    full = _build(_row(run="A_R2", role=ps.ROLE_REFERENCE_2), frame, f_star)
    assert full.admissible
    assert not ps.is_settled(full.verdict)


class _Spy:
    def __init__(self):
        self.calls = []

    def __call__(self, run, frame, **kwargs):
        self.calls.append((run, frame, kwargs))
        return settling.evaluate_run(run, frame, **kwargs)


@pytest.mark.parametrize("settle_beats", [13, 16])
def test_evaluate_run_gets_the_settle_beats_rows_and_stop_time(settle_beats):
    """The spy on ``evaluate_run``'s arguments (task 3.1)."""
    f_star = 1.15
    frame = _frame(f_star)
    spy = _Spy()
    row = _row(run="A_R2", role=ps.ROLE_REFERENCE_2, settle_beats=settle_beats)
    run = _build(row, frame, f_star, evaluate=spy)
    assert run.admissible
    assert len(spy.calls) == 1
    name, given, kwargs = spy.calls[0]
    assert name == "A_R2"
    assert kwargs == {
        "frequency_fstar": f_star,
        "dt": DT,
        "stop_time": settle_beats / f_star,
    }
    expected = frame if settle_beats == 16 else frame[frame["wingbeat"] < settle_beats]
    pd.testing.assert_frame_equal(given, expected)


def test_the_eight_beat_cut_uses_the_same_rule():
    """The report's 8-beat cut: rows with ``wingbeat < 8`` and ``stop_time = 8 / f*``."""
    f_star = 0.85
    frame = _frame(f_star)
    spy = _Spy()
    ps.settle_verdict(
        "A_P", frame, f_star=f_star, beats=ps.SETTLING_CUT_BEATS, evaluate=spy
    )
    name, given, kwargs = spy.calls[0]
    assert kwargs["stop_time"] == ps.SETTLING_CUT_BEATS / f_star
    pd.testing.assert_frame_equal(given, frame[frame["wingbeat"] < 8])


def test_settled_means_decide_beat_count_does_not_stop():
    steady = settling.evaluate_run(
        "x", _frame(1.0), frequency_fstar=1.0, dt=DT, stop_time=16.0
    )
    assert ps.is_settled(steady) is True
    drifting = settling.evaluate_run(
        "x", _late_drift(1.0), frequency_fstar=1.0, dt=DT, stop_time=16.0
    )
    assert ps.is_settled(drifting) is False


@pytest.mark.parametrize(
    ("contracting", "noise"),
    [(False, 0.0), (True, 2 * settling.MAX_NOISE), (True, math.nan)],
)
def test_a_run_with_an_n_star_can_still_stop(contracting, noise):
    """Settled is ``decide_beat_count``'s verdict, not ``n_star is not None``."""
    verdict = settling.RunVerdict(
        run="x", n_star=6, contracting=contracting, max_noise=noise, noise_target="CF_x"
    )
    assert ps.is_settled(verdict) is False
    ok = settling.RunVerdict(
        run="x", n_star=6, contracting=True, max_noise=0.0, noise_target="CF_x"
    )
    assert ps.is_settled(ok) is True
