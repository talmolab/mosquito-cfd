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


# --------------------------------------------------------------------------- 3.2 distances

N_PHASE = 200
ALL_KEYS = {(b, c) for b in range(1, ps.STUDY_BEATS + 1) for c in COEFFICIENTS}


def _beats(fn, *, n=N_PHASE, beats=16):
    """Synthetic beats on phase k / n; ``fn(b, c, phase)`` gives each coefficient."""
    phase = np.arange(n) / n
    out = []
    for b in range(1, beats + 1):
        frame = pd.DataFrame({"phase": phase, "wingbeat": b - 1})
        for c in COEFFICIENTS:
            frame[c] = fn(b, c, phase)
        out.append(frame)
    return tuple(out)


def _sin(scale=1.0):
    return lambda b, c, p: scale * np.sin(2 * np.pi * p)


def _admissible(run, fn):
    return ps.StudyRun(run, True, None, _beats(fn))


def _ladder_table(kinematics="ka", *, with_r3=True, noise_on=None):
    """One kinematics with every role (R3 optional); the noise run on ``noise_on``."""
    rows = [
        _row("A_P", ps.ROLE_PRODUCTION, kinematics),
        _row("A_R", ps.ROLE_REFERENCE, kinematics),
        _row("A_R2", ps.ROLE_REFERENCE_2, kinematics),
    ]
    if with_r3:
        rows.append(_row("A_R3", ps.ROLE_REFERENCE_3, kinematics))
    rows.append(_row("A_N", ps.ROLE_NOISE, noise_on or kinematics))
    return tuple(rows)


def _runs(**fns):
    return {name: _admissible(name, fn) for name, fn in fns.items()}


def test_a_beat_13_offset_in_one_coefficient():
    """Scenario: Distances over sixteen beats (P = R + 0.01 in CF_z, beat 13 only)."""

    def p(b, c, phase):
        return np.sin(2 * np.pi * phase) + (0.01 if (b, c) == (13, "CF_z") else 0.0)

    runs = _runs(A_P=p, A_R=_sin(), A_R2=_sin(), A_R3=_sin(), A_N=p)
    d = ps.study_distances(_ladder_table(), runs)
    assert set(d.d_p["ka"]) == ALL_KEYS
    assert d.d_p["ka"][(13, "CF_z")] == pytest.approx(0.01, abs=1e-9)
    assert all(v == 0.0 for key, v in d.d_p["ka"].items() if key != (13, "CF_z"))
    assert set(d.d1["ka"]) == set(d.d2) == set(d.d_noise) == ALL_KEYS


def test_beat_1_drops_start_up_rows_and_beat_13_does_not():
    def p(b, c, phase):
        return np.sin(2 * np.pi * phase) + np.where(phase < ps.PHASE_START, 0.3, 0.0)

    runs = _runs(A_P=p, A_R=_sin(), A_R2=_sin(), A_R3=_sin(), A_N=p)
    d = ps.study_distances(_ladder_table(), runs)
    assert d.d_p["ka"][(1, "CF_z")] == 0.0
    assert d.d_p["ka"][(13, "CF_z")] > 0.0


def test_each_distance_has_its_arguments_and_peak():
    """Peaks R 2, R2 1, R3 1, P 1, noise 3: a swap or R2's peak for d2 changes the value.

    With s = sin(2 pi phase) on a whole period, RMS(a s - b s) = |a - b| / sqrt(2).
    """
    runs = _runs(A_P=_sin(1), A_R=_sin(2), A_R2=_sin(1), A_R3=_sin(-1), A_N=_sin(3))
    d = ps.study_distances(_ladder_table(), runs)
    root2 = math.sqrt(2)
    for b in range(2, ps.STUDY_BEATS + 1):
        for c in COEFFICIENTS:
            assert d.d_p["ka"][(b, c)] == pytest.approx(1 / root2 / 2, abs=1e-12)
            assert d.d1["ka"][(b, c)] == pytest.approx(1 / root2 / 2, abs=1e-12)
            assert d.d2[(b, c)] == pytest.approx(2 / root2 / 2, abs=1e-12)
            assert d.d_noise[(b, c)] == pytest.approx(2 / root2 / 1, abs=1e-12)
    assert d.reference_3_kinematics == "ka"


def test_d_noise_is_against_the_noise_kinematics_production_run():
    table = (
        *_ladder_table("ka", noise_on="kb")[:-1],
        _row("B_P", ps.ROLE_PRODUCTION, "kb"),
        _row("B_R", ps.ROLE_REFERENCE, "kb"),
        _row("B_N", ps.ROLE_NOISE, "kb"),
    )
    runs = _runs(
        A_P=_sin(1),
        A_R=_sin(1),
        A_R2=_sin(1),
        A_R3=_sin(1),
        B_P=_sin(2),
        B_R=_sin(2),
        B_N=_sin(3),
    )
    d = ps.study_distances(table, runs)
    # (3 - 2) / sqrt(2) over B_P's peak 2; against A_P it would be 2 / sqrt(2).
    assert d.d_noise[(5, "CF_x")] == pytest.approx(1 / math.sqrt(2) / 2, abs=1e-12)
    assert set(d.d_p) == {"ka", "kb"}
    assert set(d.d1) == {"ka"}


def test_without_a_reference_3_row_d2_is_infinite():
    runs = _runs(A_P=_sin(), A_R=_sin(), A_R2=_sin(), A_N=_sin())
    d = ps.study_distances(_ladder_table(with_r3=False), runs)
    assert d.reference_3_kinematics is None
    assert set(d.d2) == ALL_KEYS and all(v == math.inf for v in d.d2.values())


def _all_inf(cells):
    return set(cells) == ALL_KEYS and all(v == INF for v in cells.values())


def test_an_unusable_run_gives_infinite_distances():
    """A missing or inadmissible run's distances are +inf in every cell (review of 1b-i)."""
    runs = _runs(A_P=_sin(), A_R2=_sin(), A_R3=_sin(), A_N=_sin())
    runs["A_R"] = ps.StudyRun("A_R", False, "record: OSError: missing")
    d = ps.study_distances(_ladder_table(), runs)
    assert _all_inf(d.d_p["ka"]) and _all_inf(d.d1["ka"]) and _all_inf(d.d2)
    assert all(v == 0.0 for v in d.d_noise.values())  # noise vs P: both usable
    assert d.unusable == {"A_R": "record: OSError: missing"}

    runs["A_R"] = _admissible("A_R", _sin())
    runs["A_R3"] = ps.StudyRun("A_R3", False, "beats: ValueError: short")
    d = ps.study_distances(_ladder_table(), runs)
    assert _all_inf(d.d2)
    assert not _all_inf(d.d_p["ka"]) and not _all_inf(d.d1["ka"])
    assert d.unusable == {"A_R3": "beats: ValueError: short"}

    del runs["A_N"]
    d = ps.study_distances(_ladder_table(), runs)
    assert _all_inf(d.d_noise)
    assert d.unusable["A_N"] == "missing"


def test_an_unusable_reference_3_run_makes_every_cell_unmeasurable():
    runs = _runs(A_P=_sin(), A_R=_sin(), A_R2=_sin(), A_N=_sin())
    runs["A_R3"] = ps.StudyRun("A_R3", False, "record: OSError: missing")
    table = _ladder_table()
    d = ps.study_distances(table, runs)
    cells = ps.error_cells(table, d)
    assert all(
        c.reason == "unmeasurable" and c.epsilon == INF for c in cells["ka"].values()
    )
    assert ps.box_verdicts(table, d, cells, through=16) == {"ka": "inconclusive"}


def test_distances_refuse_a_bad_table():
    with pytest.raises(ps.RunTableError):
        ps.study_distances(_ladder_table()[:-1], _runs(A_P=_sin()))


def test_a_table_without_a_reference_3_row_is_only_ever_inconclusive():
    """Every cell: reason no_reference_3, an unmeasurable-kind fallback, ε* +inf."""
    table = _ladder_table(with_r3=False)
    runs = _runs(A_P=_sin(), A_R=_sin(), A_R2=_sin(), A_N=_sin())
    d = ps.study_distances(table, runs)
    cells = ps.error_cells(table, d)
    for cell in cells["ka"].values():
        assert cell.reason == "no_reference_3" == ps.REASON_NO_REFERENCE_3
        assert cell.fallback == "unmeasurable" and cell.k is None
        assert cell.epsilon == INF
    assert ps.box_verdicts(table, d, cells, through=16) == {"ka": "inconclusive"}


def test_a_table_without_a_reference_2_row_is_only_ever_inconclusive():
    table = (
        _row("A_P", ps.ROLE_PRODUCTION, "ka"),
        _row("A_R", ps.ROLE_REFERENCE, "ka"),
        _row("A_N", ps.ROLE_NOISE, "ka"),
    )
    runs = _runs(A_P=_sin(), A_R=_sin(), A_N=_sin())
    d = ps.study_distances(table, runs)
    cells = ps.error_cells(table, d)
    for cell in cells["ka"].values():
        assert cell.fallback == "unmeasurable" and cell.epsilon == INF
        assert cell.reason == ps.REASON_NO_REFERENCE_3 and cell.k is None
    assert ps.box_verdicts(table, d, cells, through=16) == {"ka": "inconclusive"}


def test_every_unusable_run_is_listed_even_when_a_distance_is_already_infinite():
    """R and R3 of the reference_3 kinematics both unusable: both listed (re-review of 1b-i)."""
    runs = _runs(A_P=_sin(), A_R2=_sin(), A_N=_sin())
    runs["A_R"] = ps.StudyRun("A_R", False, "record: OSError: r")
    runs["A_R3"] = ps.StudyRun("A_R3", False, "beats: ValueError: r3")
    d = ps.study_distances(_ladder_table(), runs)
    assert d.unusable == {
        "A_R": "record: OSError: r",
        "A_R3": "beats: ValueError: r3",
    }
    del runs["A_R2"]
    d = ps.study_distances(_ladder_table(), runs)
    assert set(d.unusable) == {"A_R", "A_R2", "A_R3"}
    assert d.unusable["A_R2"] == "missing"
    assert _all_inf(d.d2) and _all_inf(d.d1["ka"])


def test_without_a_reference_3_row_every_kinematics_has_reason_no_reference_3():
    """Also a production kinematics without a reference_2 row (re-review of 1b-i)."""
    table = (
        *_ladder_table(with_r3=False)[:-1],
        _row("B_P", ps.ROLE_PRODUCTION, "kb"),
        _row("B_R", ps.ROLE_REFERENCE, "kb"),
        _row("A_N", ps.ROLE_NOISE, "ka"),
    )
    runs = _runs(
        A_P=_sin(), A_R=_sin(), A_R2=_sin(), A_N=_sin(), B_P=_sin(), B_R=_sin()
    )
    d = ps.study_distances(table, runs)
    cells = ps.error_cells(table, d)
    assert set(cells) == {"ka", "kb"}
    for k in ("ka", "kb"):
        for cell in cells[k].values():
            assert cell.reason == ps.REASON_NO_REFERENCE_3
            assert cell.k is None and cell.epsilon == INF
            assert cell.fallback == "unmeasurable" and cell.borrowed is False
    verdicts = ps.box_verdicts(table, d, cells, through=16)
    assert verdicts == {"ka": "inconclusive", "kb": "inconclusive"}


def test_a_null_k_is_not_flagged_as_borrowed():
    """``borrowed`` only when a K was taken from the reference_3 kinematics."""
    not_monotone = ps.reference_3_cell(0.001, 0.002, 0.0)
    assert not_monotone.k is None and not_monotone.fallback == "not_monotone"
    cell = ps.borrowed_cell(0.003, 0.002, 0.0, not_monotone)
    assert cell.k is None and cell.borrowed is False
    assert cell.reason == "not_monotone" and cell.fallback == "not_monotone"
    unmeasurable = ps.reference_3_cell(0.003, 0.001, 0.001)
    assert unmeasurable.k is None
    assert ps.borrowed_cell(0.003, 0.001, 0.001, unmeasurable).borrowed is False
    none = ps.borrowed_cell(0.003, INF, 0.0, ps.NO_REFERENCE_3_CELL)
    assert none.borrowed is False and none.reason == ps.REASON_NO_REFERENCE_3


# --------------------------------------------------------------------------- 3.3 K and eps*

NAN, INF = math.nan, math.inf


@pytest.mark.parametrize(
    ("d1", "d2", "noise", "reason", "k", "eps"),
    [
        (0.003, 0.001, 0.0, "measured", 1.5, 0.0045),
        (0.006, 0.002, 0.0005, "measured", 1.5, 0.0095),
        (0.0011, 0.001, 0.0, "measured", 11.0, 0.0121),
        (0.01, 0.001, 0.0, "floored", 1.42, 0.0142),
        (0.001, 0.001, 0.0, "not_monotone", None, 0.006),
        (0.003, 0.001, 0.0005, "unmeasurable", None, 0.0185),
        (0.0005, 0.001, 0.0005, "unmeasurable", None, 0.0035),
        (0.003, NAN, 0.0, "unmeasurable", None, INF),
    ],
)
def test_k_and_eps_known_answers(d1, d2, noise, reason, k, eps):
    """Scenario: K and ε* known answers (the reference_3 kinematics)."""
    cell = ps.reference_3_cell(d1, d2, noise)
    assert cell.reason == reason
    if k is None:
        assert cell.k is None
        assert cell.fallback == reason
    else:
        assert cell.k == pytest.approx(k, abs=1e-12)
        assert cell.fallback is None
    if eps == INF:
        assert cell.epsilon == INF
    else:
        assert cell.epsilon == pytest.approx(eps, abs=1e-12)


@pytest.mark.parametrize("bad", [NAN, INF])
@pytest.mark.parametrize("where", ["d1", "d2", "noise"])
def test_a_non_finite_input_is_unmeasurable_with_infinite_eps(where, bad):
    values = {"d1": 0.003, "d2": 0.001, "noise": 0.0}
    values[where] = bad
    cell = ps.reference_3_cell(values["d1"], values["d2"], values["noise"])
    assert cell.reason == "unmeasurable" and cell.k is None
    assert cell.epsilon == INF


def test_the_reason_names_are_constants():
    assert (
        ps.REASON_MEASURED,
        ps.REASON_FLOORED,
        ps.REASON_NOT_MONOTONE,
        ps.REASON_UNMEASURABLE,
    ) == ("measured", "floored", "not_monotone", "unmeasurable")
    assert ps.reference_3_cell(0.0, 0.001, 0.0).reason == "not_monotone"


@pytest.mark.parametrize(
    ("source", "own_d1", "k", "eps"),
    [
        ((0.003, 0.001), 0.003, 3.0, 0.009),
        ((0.0011, 0.001), 0.003, 11.0, 0.033),
        ((0.003, 0.001), NAN, 3.0, INF),
        ((0.001, 0.001), 0.003, None, 0.018),
    ],
)
def test_a_borrowed_k(source, own_d1, k, eps):
    """A kinematics without a reference_3 run: K raised to 3, a null K stays null."""
    ref3 = ps.reference_3_cell(*source, 0.0)
    cell = ps.borrowed_cell(own_d1, source[1], 0.0, ref3)
    if k is None:
        assert cell.k is None and cell.fallback == "not_monotone"
    else:
        assert cell.k == pytest.approx(k, abs=1e-12) and cell.fallback is None
    assert cell.reason == ref3.reason
    if eps == INF:
        assert cell.epsilon == INF
    else:
        assert cell.epsilon == pytest.approx(eps, abs=1e-12)


def test_a_borrowed_k_with_non_finite_own_d1_or_noise_is_infinite():
    ref3 = ps.reference_3_cell(0.003, 0.001, 0.0)
    assert ps.borrowed_cell(INF, 0.001, 0.0, ref3).epsilon == INF
    assert ps.borrowed_cell(0.003, 0.001, NAN, ref3).epsilon == INF
    null = ps.reference_3_cell(0.001, 0.001, 0.0)
    assert ps.borrowed_cell(NAN, 0.001, 0.0, null).epsilon == INF
    assert ps.borrowed_cell(0.003, 0.001, INF, null).epsilon == INF


def _cell(eps, fallback=None):
    reason = fallback or "measured"
    return ps.Cell(None if fallback else 1.5, reason, eps, fallback)


def test_the_largest_of_the_others():
    a, b = _cell(0.004), _cell(0.006)
    assert ps.combined_cell([a, b]).epsilon == 0.006
    assert ps.combined_cell([b, a]).epsilon == 0.006
    assert ps.combined_cell([a, b]).fallback is None


@pytest.mark.parametrize("bad", [NAN, INF])
def test_a_non_finite_source_gives_infinity_in_either_order(bad):
    a, b = _cell(0.004), _cell(bad)
    assert ps.combined_cell([a, b]).epsilon == INF
    assert ps.combined_cell([b, a]).epsilon == INF


def test_mixed_fallback_kinds_give_not_monotone_in_either_order():
    u = _cell(0.0185, "unmeasurable")
    n = _cell(0.006, "not_monotone")
    assert ps.combined_cell([u, n]).fallback == "not_monotone"
    assert ps.combined_cell([n, u]).fallback == "not_monotone"
    assert ps.combined_cell([u, _cell(0.004)]).fallback == "unmeasurable"
    assert ps.combined_cell([_cell(0.004), u]).fallback == "unmeasurable"
    assert ps.combined_cell([u, n]).k is None


def _flat(value):
    return {key: value for key in ps.STUDY_KEYS}


def test_error_cells_wire_each_kinematics_to_its_rule():
    """K from the reference_3 kinematics' d1; borrowed for the other reference_2 kinematics;
    the largest of the others for a kinematics with no reference_2 run."""
    d = ps.Distances(
        d_p={"ka": _flat(0.0), "kb": _flat(0.0), "kc": _flat(0.0)},
        d1={"ka": _flat(0.0011), "kb": _flat(0.003)},
        d2=_flat(0.001),
        d_noise=_flat(0.0),
        reference_3_kinematics="ka",
    )
    table = (
        _row("A_P", ps.ROLE_PRODUCTION, "ka"),
        _row("A_R", ps.ROLE_REFERENCE, "ka"),
        _row("A_R2", ps.ROLE_REFERENCE_2, "ka"),
        _row("A_R3", ps.ROLE_REFERENCE_3, "ka"),
        _row("A_N", ps.ROLE_NOISE, "ka"),
        _row("B_P", ps.ROLE_PRODUCTION, "kb"),
        _row("B_R", ps.ROLE_REFERENCE, "kb"),
        _row("B_R2", ps.ROLE_REFERENCE_2, "kb"),
        _row("C_P", ps.ROLE_PRODUCTION, "kc"),
        _row("C_R", ps.ROLE_REFERENCE, "kc"),
    )
    cells = ps.error_cells(table, d)
    assert set(cells) == {"ka", "kb", "kc"}
    key = (7, "CF_my")
    assert cells["ka"][key].k == pytest.approx(11, abs=1e-12)
    assert cells["ka"][key].epsilon == pytest.approx(0.0121, abs=1e-12)
    assert cells["kb"][key].k == pytest.approx(11, abs=1e-12)
    assert cells["kb"][key].epsilon == pytest.approx(0.033, abs=1e-12)
    assert cells["kc"][key].epsilon == pytest.approx(0.033, abs=1e-12)
    assert set(cells["kc"]) == set(ps.STUDY_KEYS)


def test_no_source_cell_is_an_unbounded_fallback():
    """A table with no reference_2 run: nothing bounds the reference's error."""
    cell = ps.combined_cell([])
    assert cell.epsilon == INF and cell.fallback == "unmeasurable" and cell.k is None


# --------------------------------------------------------------------------- 3.4 box verdict


def _measured(eps):
    return ps.Cell(1.5, "measured", eps, None)


def _verdict(changes=None, *, through=16, d_p=0.0159, eps=0.004, cells=None):
    """The verdict with ``D_P`` and ε* constant except where ``changes``/``cells`` say."""
    dp = {key: d_p for key in ps.STUDY_KEYS}
    cs = {key: _measured(eps) for key in ps.STUDY_KEYS}
    dp.update(changes or {})
    cs.update(cells or {})
    return ps.box_verdict(dp, cs, through=through)


def test_box_verdict_holds_departs_and_is_inconclusive():
    """Scenario: Box verdict (the first four cases)."""
    assert _verdict() == "holds"
    assert _verdict({(16, "CF_x"): 0.0241}) == "departs"
    assert _verdict({(1, "CF_y"): 0.0241}) == "departs"
    assert _verdict({(5, "CF_mx"): 0.0161}) == "inconclusive"


def test_the_verdict_runs_through_beat_b_inclusive():
    assert _verdict({(16, "CF_x"): 0.0241}, through=9) == "holds"
    assert _verdict({(9, "CF_x"): 0.0241}, through=9) == "departs"
    assert _verdict({(9, "CF_x"): 0.0241}, through=8) == "holds"


def _one(key, d_p, cell):
    """One named cell; every other cell has ``D_P`` 0 and ε* 0.004."""
    return _verdict({key: d_p}, d_p=0.0, cells={key: cell})


KEY = (6, "CF_mz")


@pytest.mark.parametrize("d_p", [0.005, 0.03])
def test_a_not_monotone_cell_neither_holds_nor_departs(d_p):
    cell = ps.reference_3_cell(0.001, 0.0012, 0.0)
    assert cell.fallback == "not_monotone"
    assert _one(KEY, d_p, cell) == "inconclusive"


def test_an_unmeasurable_cell_departs_but_never_holds():
    cell = ps.reference_3_cell(0.003, 0.001, 0.0005)
    assert cell.fallback == "unmeasurable"
    assert cell.epsilon == pytest.approx(0.0185, abs=1e-12)
    assert _one(KEY, 0.001, cell) == "inconclusive"
    assert _one(KEY, 0.04, cell) == "departs"


def test_a_cell_from_mixed_sources_is_inconclusive():
    u = ps.reference_3_cell(0.003, 0.001, 0.0005)
    n = ps.reference_3_cell(0.001, 0.0012, 0.0)
    assert _one(KEY, 0.04, ps.combined_cell([u, n])) == "inconclusive"
    assert _one(KEY, 0.04, ps.combined_cell([n, u])) == "inconclusive"


def test_an_uncapped_k_keeps_the_verdict_inconclusive():
    cell = ps.reference_3_cell(0.0011, 0.001, 0.0)
    assert cell.epsilon == pytest.approx(0.0121, abs=1e-12)
    assert _one(KEY, 0.01, cell) == "inconclusive"


@pytest.mark.parametrize(
    ("d_p", "eps"),
    [(NAN, 0.004), (0.0159, NAN), (INF, 0.004), (NAN, NAN), (0.03, INF)],
)
def test_a_non_finite_value_never_holds_or_departs(d_p, eps):
    assert _one(KEY, d_p, _measured(eps)) == "inconclusive"


@pytest.mark.parametrize("through", [0, 17, None, 9.0, True])
def test_the_verdict_refuses_a_beat_outside_the_study(through):
    with pytest.raises(ValueError, match="through"):
        _verdict(through=through)


def test_the_pilot_labels_map_to_the_study_labels():
    assert ps.PILOT_LABELS == {
        bp.DOESNT_MATTER: "holds",
        bp.MATTERS: "departs",
        bp.INCONCLUSIVE: "inconclusive",
    }
    assert (ps.HOLDS, ps.DEPARTS, ps.INCONCLUSIVE) == (
        "holds",
        "departs",
        "inconclusive",
    )


def test_box_verdicts_per_kinematics_and_none_without_n_star():
    table = _ladder_table()
    d = ps.Distances(
        d_p={"ka": {key: 0.0159 for key in ps.STUDY_KEYS}},
        d1={"ka": {key: 0.003 for key in ps.STUDY_KEYS}},
        d2={key: 0.001 for key in ps.STUDY_KEYS},
        d_noise={key: 0.0 for key in ps.STUDY_KEYS},
        reference_3_kinematics="ka",
    )
    d.d_p["ka"][(12, "CF_x")] = 0.03
    cells = ps.error_cells(table, d)
    # ε* = 1.5 * 0.003 = 0.0045: 0.0159 + 0.0045 > 0.02 is inconclusive; 0.03 departs.
    assert ps.box_verdicts(table, d, cells, through=11) == {"ka": "inconclusive"}
    assert ps.box_verdicts(table, d, cells, through=12) == {"ka": "departs"}
    assert ps.box_verdicts(table, d, cells, through=None) == {"ka": None}


def test_the_threshold_itself_holds_and_does_not_depart():
    """``D_P - ε* > τ`` and ``D_P + ε* <= τ`` are strict and non-strict: D_P = τ, ε* = 0."""
    assert _one(KEY, ps.TAU_MOMENT, _measured(0.0)) == "holds"
    assert _one((6, "CF_z"), ps.TAU_FORCE, _measured(0.0)) == "holds"


# --------------------------------------------------------------------------- 3.5 synthetic table


class _Untouchable:
    """Stands in for the module's run table: any access raises."""

    def _refuse(self, *args, **kwargs):
        raise AssertionError("the module's own run table was read")

    __iter__ = __len__ = __getitem__ = __bool__ = __contains__ = _refuse

    def __getattr__(self, name):
        self._refuse()


def _synthetic_table():
    """Three non-corpus kinematics: ``xa`` (R, R2), ``yb`` (R only), ``zz`` (all, listed last)."""
    return (
        _row("A_P", ps.ROLE_PRODUCTION, "xa"),
        _row("A_R", ps.ROLE_REFERENCE, "xa"),
        _row("A_R2", ps.ROLE_REFERENCE_2, "xa"),
        _row("B_P", ps.ROLE_PRODUCTION, "yb"),
        _row("B_R", ps.ROLE_REFERENCE, "yb"),
        _row("C_P", ps.ROLE_PRODUCTION, "zz"),
        _row("C_R", ps.ROLE_REFERENCE, "zz"),
        _row("C_R2", ps.ROLE_REFERENCE_2, "zz"),
        _row("C_R3", ps.ROLE_REFERENCE_3, "zz"),
        _row("C_N", ps.ROLE_NOISE, "zz"),
        _row("C_probe", ps.ROLE_PROBE, "zz"),
    )


def _amp(a):
    return lambda wingbeat, phase: a * np.sin(2 * np.pi * phase)


def _xa_r2(wingbeat, phase):
    s = np.sin(2 * np.pi * phase)
    return {c: (1.0005 if c == "CF_x" else 1.006) * s for c in COEFFICIENTS}


def test_a_synthetic_run_table(monkeypatch):
    """Scenario: A synthetic run table.

    zz: d1 = 0.0011 / sqrt(2), d2 = 0.001 / sqrt(2), so K = 11 (rho 1.1). xa's own d1 is
    0.006 / sqrt(2) (its own rho would be 6), except 0.0005 / sqrt(2) in CF_x; it borrows
    K = 11. yb takes the larger ε*: zz's in CF_x, xa's elsewhere.
    """
    table = _synthetic_table()
    ps.validate_run_table(table)
    monkeypatch.setattr(ps, "RUN_TABLE", _Untouchable())
    f_star = 1.0
    amplitudes = {
        "A_P": 1.0, "A_R": 1.0, "A_R2": 1.006,
        "B_P": 1.0, "B_R": 1.0,
        "C_P": 1.0, "C_R": 1.0, "C_R2": 1.0011, "C_R3": 1.0021, "C_N": 1.0,
    }  # fmt: skip
    runs = {}
    for row in table:
        if row.role == ps.ROLE_PROBE:
            frame = _frame(f_star, 1)  # 400-step probe: never 16 beats
        elif row.run == "A_R2":
            frame = _frame(f_star, 16, _xa_r2)
        else:
            frame = _frame(f_star, 16, _amp(amplitudes[row.run]))
        runs[row.run] = _build(row, frame, f_star)
    assert not runs["C_probe"].admissible
    assert all(r.admissible for name, r in runs.items() if name != "C_probe")

    d = ps.study_distances(table, runs)
    cells = ps.error_cells(table, d)
    verdicts = ps.box_verdicts(table, d, cells, through=ps.STUDY_BEATS)

    assert d.reference_3_kinematics == "zz"
    assert set(cells) == set(verdicts) == {"xa", "yb", "zz"}
    # D_P is 0 everywhere; xa's ε* (11 * 0.006 / sqrt 2) exceeds τ, zz's does not.
    assert verdicts == {"xa": "inconclusive", "yb": "inconclusive", "zz": "holds"}
    root2 = math.sqrt(2)
    for b in range(2, ps.STUDY_BEATS + 1):
        for c in COEFFICIENTS:
            key = (b, c)
            assert cells["zz"][key].k == pytest.approx(11, rel=1e-6)
            assert cells["xa"][key].k == pytest.approx(11, rel=1e-6)
            xa_d1 = 0.0005 if c == "CF_x" else 0.006
            assert cells["xa"][key].epsilon == pytest.approx(
                11 * xa_d1 / root2, rel=1e-6
            )
            assert cells["zz"][key].epsilon == pytest.approx(
                11 * 0.0011 / root2, rel=1e-6
            )
            larger = "zz" if c == "CF_x" else "xa"
            assert cells["yb"][key].epsilon == cells[larger][key].epsilon
    for key in ps.STUDY_KEYS:
        assert cells["yb"][key].epsilon == max(
            cells["xa"][key].epsilon, cells["zz"][key].epsilon
        )


# --------------------------------------------------------------------------- review of 1b-i: runs


def test_the_reason_names_the_exception_type():
    run = _build(_row(), _frame(1.0), 1.0, coefficients=KeyError("CF_x"))
    assert run.reason == "coefficients: KeyError: 'CF_x'"
    run = _build(_row(), _frame(1.0), 1.0, load_record=ValueError())
    assert run.reason == "record: ValueError: "


def test_a_memory_error_is_not_a_property_of_the_run():
    with pytest.raises(MemoryError):
        _build(_row(), _frame(1.0), 1.0, coefficients=MemoryError())


def test_the_loaded_record_is_kept_whatever_fails_later():
    record = {"run": "A_P", "c5_status": "failed"}

    def build(**raises):
        return ps.build_run(
            _row(),
            load_record=lambda row: record,
            check_timing=lambda row, rec: None,
            f_star=lambda row: 1.0,
            coefficients=lambda row, rec: (
                _frame(1.0, 15) if raises.get("short") else _frame(1.0)
            ),
        )

    assert build().record is record
    short = build(short=True)
    assert not short.admissible and short.record is record
    failed = _build(_row(), _frame(1.0), 1.0, load_record=OSError("gone"))
    assert failed.record is None


@pytest.mark.parametrize("returned", [["dt is NaN at step 7"], False, "bad", 0])
def test_a_timing_check_that_returns_a_value_fails_the_run(returned):
    run = ps.build_run(
        _row(),
        load_record=lambda row: {},
        check_timing=lambda row, rec: returned,
        f_star=lambda row: 1.0,
        coefficients=lambda row, rec: _frame(1.0),
    )
    assert not run.admissible
    assert run.reason.startswith("timing: ") and repr(returned) in run.reason


@pytest.mark.parametrize("value", [0.0, -1.0, NAN, INF, None, "1.0", True])
def test_a_bad_f_star_is_refused_at_its_own_step(value):
    run = _build(_row(), _frame(1.0), value)
    assert not run.admissible
    assert run.reason.startswith("f*: ")


def test_f_star_is_stored():
    assert _build(_row(), _frame(1.15), 1.15).f_star == 1.15


def test_a_longer_frame_keeps_its_first_sixteen_beats():
    run = _build(_row(), _frame(1.0, 18), 1.0)
    assert run.admissible and len(run.beats) == 16
    assert int(run.beats[-1]["wingbeat"].iloc[0]) == 15


def test_a_nan_in_the_clamped_final_row_is_inadmissible():
    """Deliberate: every force value must be finite, the clamped row included (as the pilot)."""
    frame = _frame(0.85)
    frame.loc[frame.index[-1], "CF_z"] = np.nan
    run = _build(_row(), frame, 0.85)
    assert not run.admissible and "not finite" in run.reason


@pytest.mark.parametrize(
    "fields",
    [
        {"admissible": True, "reason": None, "beats": _beats(_sin(), beats=10)},
        {"admissible": True, "reason": "why", "beats": _beats(_sin())},
        {"admissible": False, "reason": None},
        {"admissible": False, "reason": ""},
        {"admissible": False, "reason": "bad", "beats": _beats(_sin())},
    ],
)
def test_a_study_run_refuses_an_inconsistent_state(fields):
    with pytest.raises(ValueError, match="StudyRun"):
        ps.StudyRun("x", **fields)


def test_settle_decision_is_decide_beat_count():
    verdict = settling.evaluate_run(
        "x", _late_drift(1.0), frequency_fstar=1.0, dt=DT, stop_time=16.0
    )
    assert ps.settle_decision(verdict) == settling.decide_beat_count([verdict])
    assert ps.settle_decision(verdict).action == ps.STOP


@pytest.mark.parametrize("beats", [0, 17, 4.0, True])
def test_settle_verdict_refuses_a_beat_count_outside_the_study(beats):
    with pytest.raises(ValueError, match="beats"):
        ps.settle_verdict("x", _frame(1.0), f_star=1.0, beats=beats)


# --------------------------------------------------------------------------- review of 1b-i: cells


def test_a_borrowed_k_is_a_float_and_flagged():
    source = ps.reference_3_cell(0.003, 0.001, 0.0)
    cell = ps.borrowed_cell(0.003, 0.001, 0.0, source)
    assert cell.k == 3.0 and type(cell.k) is float
    assert cell.borrowed is True
    assert source.borrowed is False
    assert ps.combined_cell([cell, source]).borrowed is False
    raised = ps.borrowed_cell(
        0.003, 0.001, 0.0, ps.reference_3_cell(0.0011, 0.001, 0.0)
    )
    assert raised.borrowed is True and raised.k == pytest.approx(11, abs=1e-12)


def test_a_cell_without_k_is_not_necessarily_a_fallback():
    """``fallback``, not ``k is None``, marks a fallback cell (a combined cell has no K)."""
    cell = ps.combined_cell([_measured(0.004), _measured(0.006)])
    assert cell.k is None and cell.fallback is None
    assert _one(KEY, 0.001, cell) == "holds"


def test_box_verdicts_pass_the_thresholds_through():
    table = _ladder_table()
    flat = {key: 0.03 for key in ps.STUDY_KEYS}
    d = ps.Distances(
        d_p={"ka": flat},
        d1={"ka": {key: 0.003 for key in ps.STUDY_KEYS}},
        d2={key: 0.001 for key in ps.STUDY_KEYS},
        d_noise={key: 0.0 for key in ps.STUDY_KEYS},
        reference_3_kinematics="ka",
    )
    cells = ps.error_cells(table, d)
    assert ps.box_verdicts(table, d, cells, through=16) == {"ka": "departs"}
    loose = bp.Thresholds(force=0.05, moment=0.05)
    got = ps.box_verdicts(table, d, cells, through=16, thresholds=loose)
    assert got == {"ka": "holds"}


def _distances_for(kinematics, *, k3="ka"):
    flat = {key: 0.0 for key in ps.STUDY_KEYS}
    return ps.Distances(
        d_p={k: dict(flat) for k in kinematics},
        d1={"ka": dict(flat)},
        d2=dict(flat),
        d_noise=dict(flat),
        reference_3_kinematics=k3,
    )


def test_error_cells_refuse_distances_from_another_table():
    table = _ladder_table()
    with pytest.raises(ValueError, match="distances"):
        ps.error_cells(table, _distances_for(["ka", "kb"]))
    with pytest.raises(ValueError, match="distances"):
        ps.error_cells(table, _distances_for(["ka"], k3=None))
    with pytest.raises(ValueError, match="distances"):
        ps.error_cells(_ladder_table(with_r3=False), _distances_for(["ka"]))
    extra_d1 = _distances_for(["ka"])
    extra_d1.d1["kb"] = dict(extra_d1.d1["ka"])
    with pytest.raises(ValueError, match="distances"):
        ps.error_cells(table, extra_d1)


def test_box_verdicts_refuse_cells_or_distances_from_another_table():
    table = _ladder_table()
    d = _distances_for(["ka"])
    cells = ps.error_cells(table, d)
    with pytest.raises(ValueError, match="cells"):
        ps.box_verdicts(table, d, {}, through=16)
    with pytest.raises(ValueError, match="distances"):
        ps.box_verdicts(table, _distances_for(["ka", "kb"]), cells, through=16)


def test_the_verdict_through_beat_1():
    assert _verdict({(1, "CF_x"): 0.0241}, through=1) == "departs"
    assert _verdict({(2, "CF_x"): 0.0241}, through=1) == "holds"
