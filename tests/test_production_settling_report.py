"""Tests for the production-box settling study's report, figure and decision (PR 1d).

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirements "Study report and data products are reproducible",
"Study noise and timestep flags" and "The study decision is recorded". Each test names the
scenario it implements. The fixture in ``tests/fixtures/production_settling/`` is written by the
committed generator ``make_fixture.py`` there; its docstring gives the waveform from which the
hand-computed values below follow. Git is always injected: no test calls git on this repository.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks import production_settling_report as rep
from mosquito_cfd.force_surrogate import settling

REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "tests" / "fixtures" / "production_settling"
COEFFICIENTS = bp.COEFFICIENTS
N_PHASE = 200
K55, K35, K45 = "s55_f115_p30", "s35_f085_p30", "s45_f100_p30"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gen = _load("production_settling_make_fixture", FIXTURE / "make_fixture.py")


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ------------------------------------------------------------------ synthetic runs


def _row(run, role, kinematics, settle_beats=16):
    box = ps.ROLE_BOXES[role]
    frames = ps.PRODUCTION_FRAMES if box == "production" else ps.REFERENCE_FRAMES
    overrides = ps.PROBE_OVERRIDES if role == ps.ROLE_PROBE else ()
    return ps.RunRow(
        run, box, kinematics, role, frames, settle_beats, "a5000", None, overrides
    )


def _beats(fn, *, n=N_PHASE, beats=ps.STUDY_BEATS, offset=None):
    """Beats on phase (k + offset(b)) / n; ``fn(b, c, phase)`` gives each coefficient.

    ``offset(b)`` (from 0 to 1, default 0) shifts each beat's phase grid by part of a sample,
    as a run whose dt does not divide the period does.
    """
    out = []
    for b in range(1, beats + 1):
        phase = (np.arange(n) + (0.0 if offset is None else offset(b))) / n
        frame = pd.DataFrame({"phase": phase, "wingbeat": b - 1})
        for c in COEFFICIENTS:
            frame[c] = fn(b, c, phase)
        out.append(frame)
    return tuple(out)


def _sin(p):
    return np.sin(2 * np.pi * p)


def _verdict(run, settled=True):
    """A ``RunVerdict`` that settles at 6, or one with no settled beat."""
    return settling.RunVerdict(
        run, 6 if settled else None, True, 0.0, "CF_z", binding_beat=6
    )


def _state(run, settled=True, fn=None):
    fn = fn or (lambda b, c, p: _sin(p))
    study = ps.StudyRun(run, True, None, _beats(fn), _verdict(run, settled))
    return ps.RunState(study)


def _inadmissible(run):
    return ps.RunState(ps.StudyRun(run, False, "beats: ValueError: 15 complete beats"))


class _Untouchable:
    """Stands in for the module's run table: any access raises."""

    def _refuse(self, *args, **kwargs):
        raise AssertionError("the module's own run table was read")

    __iter__ = __len__ = __getitem__ = __bool__ = __contains__ = _refuse

    def __getattr__(self, name):
        self._refuse()


def _synthetic_table():
    """Three non-corpus kinematics; ``zz`` (listed last) has every reference role."""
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


# ------------------------------------------------------------------ attribution

#: (P, R, R3) as settled (True), unsettled (False), inadmissible ("x") or missing (None).
ATTRIBUTIONS = [
    ((True, False, False), "not_needed"),
    ((True, True, "x"), "not_needed"),
    ((False, True, True), "box"),
    ((False, False, True), "box"),
    ((False, False, False), "not_box"),
    ((False, True, False), "unattributed"),
    ((False, False, "x"), "unattributed"),
    ((False, True, "x"), "unattributed"),
    (("x", True, True), "unattributed"),  # S43
    ((None, False, True), "unattributed"),  # S43
    ((False, False, None), "unattributed"),
    ((False, "x", False), "unattributed"),
]


def _attribution_states(p, r, r3, names=("P_s55", "R_s55", "R3_s55")):
    states = {}
    for run, value in zip(names, (p, r, r3), strict=True):
        if value is None:
            continue
        states[run] = _inadmissible(run) if value == "x" else _state(run, value)
    return states


@pytest.mark.parametrize(("settled", "label"), ATTRIBUTIONS, ids=str)
def test_the_attribution(settled, label):
    """Scenario: Reported items (attribution), on the run table's reference_3 kinematics."""
    result = rep.attribution(ps.RUN_TABLE, _attribution_states(*settled))
    assert result["label"] == label
    assert result["kinematics"] == K55
    assert result["runs"] == {
        ps.ROLE_PRODUCTION: "P_s55",
        ps.ROLE_REFERENCE: "R_s55",
        ps.ROLE_REFERENCE_3: "R3_s55",
    }


def test_the_attribution_labels_are_the_spec_s():
    assert (rep.NOT_NEEDED, rep.BOX, rep.NOT_BOX, rep.UNATTRIBUTED) == (
        "not_needed",
        "box",
        "not_box",
        "unattributed",
    )


def test_no_attribution_without_a_reference_3_row():
    table = tuple(r for r in _synthetic_table() if r.role != ps.ROLE_REFERENCE_3)
    assert rep.attribution(table, {}) is None


# ------------------------------------------------------------------ correlation


def _q(p):
    """A second shape, so a change in it is not a change in the base sine."""
    return np.cos(4 * np.pi * p)


def _change_runs(p_change, r3_change, base=_sin):
    """Beats whose CF_x is ``base + u(b) q``; ``*_change(b)`` gives u(b) (cumulative)."""

    def maker(change):
        return lambda b, c, p: base(p) + change(b) * _q(p)

    return _beats(maker(p_change)), _beats(maker(r3_change))


def _geometric(scale):
    return lambda b: scale * 0.7**b


def test_the_correlation_known_answers():
    """Scenario: Reported items (correlation 1, -1, null)."""
    p, r3 = _change_runs(_geometric(0.1), _geometric(0.2))
    assert rep.change_correlation(p, r3, "CF_x") == pytest.approx(1.0, abs=1e-12)
    p, r3 = _change_runs(_geometric(0.1), _geometric(-0.1))
    assert rep.change_correlation(p, r3, "CF_x") == pytest.approx(-1.0, abs=1e-12)
    p, r3 = _change_runs(_geometric(0.1), lambda b: 0.0)
    assert rep.change_correlation(p, r3, "CF_x") is None
    assert rep.change_correlation(r3, p, "CF_x") is None


def test_the_correlation_leaves_out_beat_2():
    """A large change shared in beat 2 only, opposite changes in beats 3-16: r = -1.

    Kills the mutant that includes beat 2 (about -0.87).
    """

    def shared(sign):
        def u(b):
            jump = 50.0 if b >= 2 else 0.0
            return jump + sign * 0.01 * max(0, b - 2)

        return u

    p, r3 = _change_runs(shared(+1), shared(-1))
    assert rep.change_correlation(p, r3, "CF_x") == pytest.approx(-1.0, abs=1e-12)


def test_the_correlation_normalises_each_beat():
    """A large change shared in beat 3 and small opposite ones in beats 4-16.

    Normalised per beat, beat 3 is one beat of 14 that agrees: r is about -12/14. Without the
    normalisation beat 3 dominates and r is near +1.
    """

    def shared(sign):
        def u(b):
            jump = 50.0 if b >= 3 else 0.0
            return jump + sign * 0.01 * max(0, b - 3)

        return u

    p, r3 = _change_runs(shared(+1), shared(-1))
    r = rep.change_correlation(p, r3, "CF_x")
    assert -0.9 < r < -0.8


def test_the_correlation_reads_only_rows_from_phase_start():
    """Changes that differ only in rows with phase < PHASE_START do not change r."""

    def spike(b, c, p):
        return np.where(p < bp.PHASE_START, 7.0 * (b % 3), 0.0)

    p_runs, r3_runs = _change_runs(_geometric(0.1), _geometric(0.3))
    spiked = tuple(
        beat.assign(CF_x=beat["CF_x"] + spike(b, "CF_x", beat["phase"].to_numpy()))
        for b, beat in enumerate(r3_runs, start=1)
    )
    plain = rep.change_correlation(p_runs, r3_runs, "CF_x")
    assert plain == pytest.approx(1.0, abs=1e-12)
    assert rep.change_correlation(p_runs, spiked, "CF_x") == pytest.approx(
        plain, abs=1e-12
    )


def _offset(b):
    return (0.37 * b) % 1.0


@pytest.mark.parametrize("spiked_run", ["P", "R3"])
def test_rows_before_phase_start_never_enter_the_correlation(spiked_run):
    """S46: on phase grids that differ between beats, a spike in rows with phase <
    PHASE_START changes nothing, neither at the cut nor through a wrap at phase 1."""
    p = _beats(lambda b, c, ph: _sin(ph) + 0.1 * 0.7**b * _q(ph), offset=_offset)
    r3 = _beats(
        lambda b, c, ph: _sin(ph) + 0.3 * 0.7**b * _q(ph) + 0.002 * b * _sin(3 * ph),
        offset=lambda b: _offset(b + 5),
    )
    plain = rep.change_correlation(p, r3, "CF_x")
    assert plain is not None and plain < 1 - 1e-6

    def spiked(beats):
        return tuple(
            beat.assign(
                CF_x=beat["CF_x"]
                + np.where(beat["phase"] < bp.PHASE_START, 7.0 * (b % 3 + 1), 0.0)
            )
            for b, beat in enumerate(beats, start=1)
        )

    if spiked_run == "P":
        assert rep.change_correlation(spiked(p), r3, "CF_x") == plain
    else:
        assert rep.change_correlation(p, spiked(r3), "CF_x") == plain


def test_the_interpolation_is_linear_and_not_periodic():
    """S46: beyond the first or last node the node's value; no wrap through phase 1."""
    phase, values = np.array([0.1, 0.5, 0.9]), np.array([1.0, 2.0, 3.0])
    got = rep._interpolate(np.array([0.06, 0.3, 0.99]), phase, values)
    assert got.tolist() == [1.0, 1.5, 3.0]
    assert rep._interpolate(np.array([0.5]), np.array([]), np.array([])).tolist() == [
        0.0
    ]


def test_the_correlation_interpolates_r3_at_the_production_phases():
    """R3 on another phase grid: its normalised change is read at P's phases."""
    p = _beats(lambda b, c, ph: _sin(ph) + 0.1 * 0.7**b * _q(ph))
    r3 = _beats(lambda b, c, ph: _sin(ph) + 0.2 * 0.7**b * _q(ph), n=331)
    assert rep.change_correlation(p, r3, "CF_x") == pytest.approx(1.0, abs=1e-4)


def test_correlations_select_the_runs_by_role(monkeypatch):
    """Scenario: Reported items (attribution and correlation by role on a synthetic table)."""
    table = _synthetic_table()
    ps.validate_run_table(table)
    monkeypatch.setattr(ps, "RUN_TABLE", _Untouchable())
    p_fn = lambda b, c, ph: _sin(ph) + 0.1 * 0.7**b * _q(ph)  # noqa: E731
    r3_fn = lambda b, c, ph: _sin(ph) - 0.1 * 0.7**b * _q(ph)  # noqa: E731
    states = {
        "C_P": _state("C_P", False, p_fn),
        "C_R": _state("C_R", False),
        "C_R3": _state("C_R3", True, r3_fn),
        # The other kinematics' P runs change like R3: read as P, they would give r = +1.
        "A_P": _state("A_P", False, r3_fn),
        "B_P": _state("B_P", False, r3_fn),
    }
    result = rep.correlations(table, states)
    assert result["kinematics"] == "zz"
    assert result["values"] == {c: pytest.approx(-1.0, abs=1e-12) for c in COEFFICIENTS}
    attribution = rep.attribution(table, states)
    assert (attribution["kinematics"], attribution["label"]) == ("zz", "box")
    assert attribution["runs"][ps.ROLE_REFERENCE_3] == "C_R3"


def test_correlations_are_null_when_a_run_is_unusable():
    states = {"P_s55": _state("P_s55"), "R3_s55": _inadmissible("R3_s55")}
    result = rep.correlations(ps.RUN_TABLE, states)
    assert result["values"] == dict.fromkeys(COEFFICIENTS)


# ------------------------------------------------------------------ R's late floor effect


def test_far_field_distances_take_r3_s_peak():
    """``D(R, R3)`` and ``D(P, R3)`` per beat, each with R3's peak (2 here)."""
    states = {
        "R3_s55": _state("R3_s55", fn=lambda b, c, p: 2 * _sin(p)),
        "R_s55": _state("R_s55", fn=lambda b, c, p: 2 * _sin(p) + 0.01),
        "P_s55": _state("P_s55", fn=lambda b, c, p: 2 * _sin(p) + 0.03),
    }
    result = rep.far_field_distances(ps.RUN_TABLE, states)
    assert result["kinematics"] == K55
    for key in ps.STUDY_KEYS:
        assert result["D_R_R3"][key] == pytest.approx(0.005, abs=1e-12)
        assert result["D_P_R3"][key] == pytest.approx(0.015, abs=1e-12)


def test_far_field_distances_of_an_unusable_run_are_infinite():
    states = {"R3_s55": _state("R3_s55"), "P_s55": _state("P_s55")}
    result = rep.far_field_distances(ps.RUN_TABLE, states)
    assert all(math.isinf(v) for v in result["D_R_R3"].values())
    assert all(v == pytest.approx(0.0, abs=1e-12) for v in result["D_P_R3"].values())


# ------------------------------------------------------------------ adequacy, sensitivity


def _cells(epsilon=0.01, **changes):
    """Measured cells with ``epsilon`` everywhere, ``changes`` keyed ``"b,c"``."""
    out = {}
    for key in ps.STUDY_KEYS:
        value = changes.get(f"{key[0]},{key[1]}", epsilon)
        out[key] = ps.Cell(1.5, ps.REASON_MEASURED, value, None)
    return out


def test_reference_adequacy():
    """Scenario: Reported items (R's adequacy: 0.0101 at beat 7, exactly 0.01, NaN)."""
    result = rep.reference_adequacy(_cells(**{"7,CF_my": 0.0101}))
    assert result["first_failing_beat"] == 7
    assert result["passes"][(7, "CF_my")] is False
    assert result["passes"][(7, "CF_x")] is True
    assert rep.reference_adequacy(_cells())["first_failing_beat"] is None
    assert (
        rep.reference_adequacy(_cells(**{"3,CF_z": math.nan}))["first_failing_beat"]
        == 3
    )
    assert (
        rep.reference_adequacy(_cells(**{"2,CF_z": math.inf}))["first_failing_beat"]
        == 2
    )


def _distances(table, d1, d_p, d_noise=0.0):
    k3 = next((r.kinematics for r in table if r.role == ps.ROLE_REFERENCE_3), None)
    full = dict.fromkeys(ps.STUDY_KEYS)

    def every(value):
        return {key: value(key) if callable(value) else value for key in full}

    return ps.Distances(
        d_p={k: every(d_p) for k in ps.kinematics_of(table, ps.ROLE_PRODUCTION)},
        d1={
            k: every(d1[k] if isinstance(d1, dict) else d1)
            for k in ps.kinematics_of(table, ps.ROLE_REFERENCE_2)
        },
        d2=every(0.001),
        d_noise=every(d_noise),
        reference_3_kinematics=k3,
    )


def test_the_k_sensitivity_known_answer():
    """Scenario: Reported items (d1 0.002, D_P 0.012: holds, holds, inconclusive)."""
    distances = _distances(ps.RUN_TABLE, 0.002, 0.012)
    result = rep.sensitivity_verdicts(ps.RUN_TABLE, distances, n_star=16)
    assert list(result) == list(ps.SENSITIVITY_K)
    for k in ps.kinematics_of(ps.RUN_TABLE, ps.ROLE_PRODUCTION):
        assert [result[K][k] for K in ps.SENSITIVITY_K] == [
            ps.HOLDS,
            ps.HOLDS,
            ps.INCONCLUSIVE,
        ]


def test_the_k_sensitivity_is_through_n_star():
    """A departure at beat 9 only: through N* = 8 it holds, through 9 it departs."""
    distances = _distances(
        ps.RUN_TABLE, 0.002, lambda key: 0.05 if key[0] == 9 else 0.0
    )
    assert set(
        rep.sensitivity_verdicts(ps.RUN_TABLE, distances, n_star=8)[1.6].values()
    ) == {ps.HOLDS}
    assert set(
        rep.sensitivity_verdicts(ps.RUN_TABLE, distances, n_star=9)[1.6].values()
    ) == {ps.DEPARTS}
    nulls = rep.sensitivity_verdicts(ps.RUN_TABLE, distances, n_star=None)
    assert all(v is None for by_k in nulls.values() for v in by_k.values())


@pytest.mark.parametrize("order", ["xa-first", "zz-first"])
def test_the_k_sensitivity_without_a_reference_2_run(order):
    """yb has no R2: it takes the larger of the others' d1, +inf if any is not finite."""
    table = _synthetic_table()
    if order == "zz-first":
        table = tuple(sorted(table, key=lambda r: r.kinematics != "zz"))
    big = rep.sensitivity_verdicts(
        table, _distances(table, {"xa": 0.002, "zz": 0.004}, 0.012), n_star=16
    )
    # yb: d1 0.004, so K 1.6 gives 0.0064 + 0.012 <= 0.02 (holds), K 3 0.024 (inconclusive).
    assert [big[K]["yb"] for K in ps.SENSITIVITY_K] == [
        ps.HOLDS,
        ps.INCONCLUSIVE,
        ps.INCONCLUSIVE,
    ]
    nan = rep.sensitivity_verdicts(
        table, _distances(table, {"xa": math.nan, "zz": 0.002}, 0.0), n_star=16
    )
    assert [nan[K]["yb"] for K in ps.SENSITIVITY_K] == [ps.INCONCLUSIVE] * 3
    nan = rep.sensitivity_verdicts(
        table, _distances(table, {"xa": 0.002, "zz": math.nan}, 0.0), n_star=16
    )
    assert [nan[K]["yb"] for K in ps.SENSITIVITY_K] == [ps.INCONCLUSIVE] * 3


def test_the_last_holds_beat():
    """Scenario: Reported items (the last ``holds`` beat is 15 for a departure at 16)."""
    cells = _cells(0.004)
    d_p = dict.fromkeys(ps.STUDY_KEYS, 0.0159)
    assert rep.last_holds_beat(d_p, cells) == ps.STUDY_BEATS
    assert rep.last_holds_beat({**d_p, (16, "CF_x"): 0.0241}, cells) == 15
    assert rep.last_holds_beat({**d_p, (1, "CF_y"): 0.0241}, cells) == 0
    assert rep.last_holds_beat({**d_p, (5, "CF_mx"): 0.0161}, cells) == 4


# ------------------------------------------------------------------ settling items


def test_mean_cf_z_per_beat():
    """Mean CF_z over every row of each beat (as #192's ``mean_cf_z``): known answers."""

    def cf_z(b, c, p):
        return _sin(p) + 0.3 * b + np.where(p < bp.PHASE_START, 1.0, 0.0)

    means = rep.mean_cf_z(_beats(cf_z))
    assert list(means) == list(range(1, ps.STUDY_BEATS + 1))
    extra = 10 / N_PHASE  # the ten rows with phase < PHASE_START
    for b, value in means.items():
        assert value == pytest.approx(0.3 * b + extra, abs=1e-12)


def _drifting_frame(late_drift):
    """16 beats at f* = 10 (200 rows each), a settling CF_z, and a drift in beats 9-16."""
    n = np.arange(ps.STUDY_BEATS * N_PHASE)
    k, beat = n % N_PHASE, n // N_PHASE
    w = gen.waveform(k)
    frame = pd.DataFrame({"time": n * gen.DT, "phase": k / N_PHASE, "wingbeat": beat})
    for c in COEFFICIENTS:
        settle = 0.25 * np.ldexp(1.0, -beat)
        late = np.where(beat >= 8, late_drift * (beat - 7), 0.0)
        frame[c] = (1.0 + settle + late) * w
    return frame


def test_the_8_beat_cut():
    """Scenario: Reported items (the 8-beat cut is unaffected by beats 9-16)."""
    first8 = _drifting_frame(0.0)
    first8 = first8[first8["wingbeat"] < ps.SETTLING_CUT_BEATS]
    alone = settling.evaluate_run(
        "x",
        first8,
        frequency_fstar=gen.F_STAR,
        dt=gen.DT,
        stop_time=ps.SETTLING_CUT_BEATS / gen.F_STAR,
    )
    drifting = rep.cut_verdict("x", _drifting_frame(0.2), gen.F_STAR)
    assert drifting == alone
    assert drifting.n_star is not None
    full = ps.settle_verdict("x", _drifting_frame(0.2), f_star=gen.F_STAR, beats=16)
    assert full.n_star is None  # the drift is there, and only the cut ignores it


# ------------------------------------------------------------------ the fixture


@pytest.fixture(scope="module")
def fixture_records():
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((FIXTURE / rep.RECORDS_DIR).glob("*.json"))
    }


@pytest.fixture(scope="module")
def fixture_table():
    return pd.read_parquet(FIXTURE / rep.COEFFICIENTS_FILE)


@pytest.fixture(scope="module")
def fixture_report():
    return json.loads((FIXTURE / rep.REPORT_FILE).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def report(fixture_table, fixture_records):
    return gen.build_fixture_report(fixture_table, fixture_records)


def test_the_fixture_records_are_accepted(fixture_records):
    assert set(fixture_records) == {r.run for r in ps.RUN_TABLE}
    refused = rep.record_problems(
        fixture_records,
        table=ps.RUN_TABLE,
        repo_root=REPO,
        is_ancestor=lambda a, b: True,
    )
    assert refused == {}


def test_report_regenerates(report, fixture_report):
    """Scenario: Report regenerates and matches hand-computed values (regeneration, keys)."""
    assert rep.report_differences(report, fixture_report) == []
    assert set(report) == set(rep.REPORT_KEYS)
    text = json.dumps(report, allow_nan=False)
    assert json.loads(text) == report


def test_the_report_differences_tolerance():
    a = {"x": 1.0, "y": [1e-16, "s"]}
    assert rep.report_differences(a, {"x": 1.0 + 1e-13, "y": [0.0, "s"]}) == []
    assert rep.report_differences(a, {"x": 1.0 + 1e-11, "y": [0.0, "s"]})


def _key(report, section, k, b, c):
    values = report["distances"][section]
    return (values if k is None else values[k])[str(b)][c]


#: (kinematics, beat, coefficient): D_P, d1, d2, K, reason, epsilon without D_noise.
HAND = [
    (K55, 3, "CF_x", 0.005, 0.003, 0.001, 1.5, ps.REASON_MEASURED, 1.5 * 0.003),
    (K55, 7, "CF_y", 0.002, 0.01, 0.001, bp.K_MIN, ps.REASON_FLOORED, bp.K_MIN * 0.01),
    (K55, 12, "CF_z", 0.004, 0.001, 0.0012, None, ps.REASON_NOT_MONOTONE, 6 * 0.001),
    (K35, 3, "CF_x", 0.003, 0.002, 0.001, 3.0, ps.REASON_MEASURED, 3 * 0.002),
]


@pytest.mark.parametrize("hand", HAND, ids=lambda h: f"{h[0]}-{h[1]}-{h[2]}")
def test_the_fixture_s_hand_computed_values(report, hand):
    """Scenario: Report regenerates and matches hand-computed values (D_P, d1, d2, K, ε*).

    Offsets from ``make_fixture.OFFSETS``; every reference has offset 0 and no drift in these
    coefficients, so each distance is an offset difference over a peak of 1 (C3 against P:
    0.0001 over P's peak, 1 + P's offset).
    """
    k, b, c, d_p, d1, d2, big_k, reason, eps = hand
    noise = 0.0001 / (1 + gen.OFFSETS["P_s55"][c])
    assert _key(report, "D_P", k, b, c) == pytest.approx(d_p, abs=1e-12)
    assert _key(report, "d1", k, b, c) == pytest.approx(d1, abs=1e-12)
    assert _key(report, "d2", None, b, c) == pytest.approx(d2, abs=1e-12)
    assert _key(report, "D_noise", None, b, c) == pytest.approx(noise, abs=1e-12)
    cell = report["cells"][k][str(b)][c]
    assert cell["reason"] == reason
    assert cell["K"] == (None if big_k is None else pytest.approx(big_k, abs=1e-12))
    assert cell["epsilon"] == pytest.approx(eps + noise, abs=1e-12)
    assert cell["borrowed"] is (k != K55)
    assert cell["fallback"] == (
        ps.REASON_NOT_MONOTONE if reason == ps.REASON_NOT_MONOTONE else None
    )


def test_the_fixture_s_reported_items(report):
    """Mean CF_z, D(R, R3), D(P, R3), the correlation and the attribution of the fixture."""
    # P_s55's CF_z: amplitude 2, offset 0.004, so its mean is 0.008 in every beat.
    for b in range(1, ps.STUDY_BEATS + 1):
        assert report["mean_cf_z"]["P_s55"][str(b)] == pytest.approx(0.008, abs=1e-12)
        assert report["mean_cf_z"]["R_s55"][str(b)] == pytest.approx(0.0, abs=1e-12)
    far = report["far_field_distances"]
    assert far["kinematics"] == K55
    # R3's CF_x offset 0.004 (peak 1.004); R's is 0 and P's 0.005.
    assert far["D_R_R3"]["3"]["CF_x"] == pytest.approx(0.004 / 1.004, abs=1e-12)
    assert far["D_P_R3"]["3"]["CF_x"] == pytest.approx(0.001 / 1.004, abs=1e-12)
    # Every s55 run drifts the same way in CF_my: the changes correlate exactly.
    values = report["correlation"]["values"]
    assert values["CF_my"] == pytest.approx(1.0, abs=1e-12)
    assert all(values[c] is None for c in COEFFICIENTS if c != "CF_my")
    assert report["attribution"]["label"] == rep.NOT_NEEDED


def test_the_fixture_s_outcome(report):
    """The drifting runs settle at 6, the others at 5; CF_z is not_monotone everywhere."""
    out = report["outcome"]
    assert out["outcome"] == ps.BOX_INCONCLUSIVE
    assert out["n"] is None
    assert out["decision"]["n_star"] == 6
    assert out["decision"]["action"] == "regenerate"
    assert out["verdicts"] == dict.fromkeys((K35, K45, K55), ps.INCONCLUSIVE)
    assert out["n_star_run"]["P_s35"] == 6 and out["n_star_run"]["P_s45"] == 5
    assert report["last_holds_beat"] == dict.fromkeys((K35, K45, K55), 0)
    assert report["flags"] == {"dt": [], "noise": []}
    assert set(report["refused_records"]) == set()
    assert report["runs"]["probe_P_s55"]["c5"]["status"] == ps.C5_PASSED


def test_the_report_carries_every_settle_beats_verdict(report):
    """Every run's settle-beats verdict; R2_s45 (13) also over all sixteen beats."""
    runs = report["runs"]
    for row in ps.RUN_TABLE:
        entry = runs[row.run]
        assert entry["settle_beats"] == row.settle_beats
        if row.role == ps.ROLE_PROBE:
            continue
        assert entry["settling"]["n_star"] in (5, 6)
        has_full = row.settle_beats < ps.STUDY_BEATS
        assert (entry["settling_study_beats"] is not None) is has_full
    assert runs["R2_s45"]["settle_beats"] == 13


def test_the_8_beat_cut_beside_192(report):
    """The cut of each production and reference run, beside #192's coarse ``N*_run``."""
    coarse = json.loads((REPO / ps.SETTLING_REPORT).read_text(encoding="utf-8"))["runs"]
    cut = report["settling_cut"]
    expected = {
        r.run for r in ps.RUN_TABLE if r.role in (ps.ROLE_PRODUCTION, ps.ROLE_REFERENCE)
    }
    assert set(cut) == expected
    for run, entry in cut.items():
        row = gen.row_of(run)
        assert entry["issue_192_n_star"] == coarse[f"coarse_{row.kinematics}"]["n_star"]
        assert entry["settling"]["n_star"] in (5, 6)


def test_the_fixture_s_tables_columns(fixture_table):
    """Scenario: Report regenerates (the table's columns and no probe row)."""
    assert list(fixture_table.columns) == list(rep.TABLE_COLUMNS)
    probe = {r.run for r in ps.RUN_TABLE if r.role == ps.ROLE_PROBE}
    assert set(fixture_table["run"]) == {r.run for r in ps.RUN_TABLE} - probe
    assert rep.table_problems(fixture_table, ps.RUN_TABLE) == []


def test_table_problems_name_the_problem(fixture_table):
    probe = gen.run_frame(gen.row_of("probe_P_s55"))
    with_probe = pd.concat([fixture_table, probe], ignore_index=True)
    assert any("probe_P_s55" in p for p in rep.table_problems(with_probe, ps.RUN_TABLE))
    extra = fixture_table.assign(extra=1.0)
    assert any("extra" in p for p in rep.table_problems(extra, ps.RUN_TABLE))
    unknown = fixture_table.copy()
    unknown.loc[0, "run"] = "Q_s35"
    assert any("Q_s35" in p for p in rep.table_problems(unknown, ps.RUN_TABLE))


def test_the_generator_regenerates_the_fixture(
    tmp_path, fixture_records, fixture_report
):
    """Scenario: Report regenerates (byte for byte; the parquet as parsed data).

    The report's own regeneration rule is "within 1e-12 relative or 1e-15 absolute", since
    its numbers come from reductions whose last bit may differ between platforms.
    """
    gen.write_fixture(tmp_path)
    committed = sorted(p.name for p in (FIXTURE / rep.RECORDS_DIR).glob("*.json"))
    written = sorted(p.name for p in (tmp_path / rep.RECORDS_DIR).glob("*.json"))
    assert written == committed
    for name in committed:
        new = (tmp_path / rep.RECORDS_DIR / name).read_bytes()
        assert new == (FIXTURE / rep.RECORDS_DIR / name).read_bytes(), name
        assert b"\r" not in new
    pd.testing.assert_frame_equal(
        pd.read_parquet(tmp_path / rep.COEFFICIENTS_FILE),
        pd.read_parquet(FIXTURE / rep.COEFFICIENTS_FILE),
        check_exact=True,
    )
    new_report = json.loads((tmp_path / rep.REPORT_FILE).read_text(encoding="utf-8"))
    assert rep.report_differences(new_report, fixture_report) == []
    assert b"\r" not in (tmp_path / rep.REPORT_FILE).read_bytes()


def test_no_fixture_file_holds_a_carriage_return():
    # Only the committed kinds: importing the generator can leave a __pycache__ beside it.
    paths = [*FIXTURE.glob("*.py"), *FIXTURE.glob("*.json"), *FIXTURE.glob("records/*")]
    assert len(paths) >= 3
    for path in paths:
        assert b"\r" not in path.read_bytes(), path


# ------------------------------------------------------------------ flags in the built report


def _with(records, base, run, dts):
    out = dict(records)
    out[run] = gen.anchored(gen.build(base, run, dts=dts, steps=len(dts)))
    return out


def test_the_built_report_shows_the_dt_flag(
    tmp_path, fixture_table, fixture_records, report
):
    """Scenario: Flags and failed runs (C4 in the built report, without changing the outcome).

    An interior step of 4.9e-4 is flagged; a short clamped final step is not.
    """
    dt = gen.DT
    records = _with(
        fixture_records, tmp_path, "R_s35", [dt] * 50 + [4.9e-4] + [dt] * 50
    )
    records = _with(records, tmp_path / "b", "R_s45", [dt] * 100 + [3e-4])
    built = gen.build_fixture_report(fixture_table, records)
    assert built["flags"]["dt"] == ["R_s35"]
    assert built["runs"]["R_s45"]["dt_observations"] is not None
    assert built["outcome"] == report["outcome"]


@pytest.mark.parametrize(
    ("run", "dts"),
    [
        ("R_s35", [5e-4] * 50 + [math.nan] + [5e-4] * 50),
        ("R_s45", [5e-4] * 100 + [math.nan]),
        ("R2_s35", [5e-4]),
    ],
    ids=["nan-interior", "nan-final", "single-step"],
)
def test_a_failed_dt_series_is_inadmissible_in_the_report(
    tmp_path, fixture_table, fixture_records, run, dts
):
    """Scenario: Flags and failed runs (inadmissible, null timing fields)."""
    built = gen.build_fixture_report(
        fixture_table, _with(fixture_records, tmp_path, run, dts)
    )
    entry = built["runs"][run]
    assert entry["admissible"] is False
    assert entry["reason"].startswith("timing: ")
    assert entry["dt_observations"] is None
    assert entry["dt_problem"]
    assert built["outcome"]["outcome"] == ps.INADMISSIBLE
    assert run not in built["flags"]["dt"]


def test_the_built_report_shows_the_noise_flags(fixture_table, fixture_records, report):
    """Scenario: Flags and failed runs (D_noise above 0.1 τ is flagged, below it is not).

    C3 is P plus 0.003 of P's peak in CF_x and 0.0019 in CF_y. The exact boundary (0.002) is
    tested on ``noise_flags`` itself (task 4.3): a computed RMS lands within an ulp of it.
    """
    table = fixture_table.copy()
    noise = table["run"] == "C3_s55"
    production = (table["run"] == "P_s55").to_numpy()
    for c, fraction in (("CF_x", 0.003), ("CF_y", 0.0019)):
        peak = gen.AMPLITUDE[c] * (1 + gen.OFFSETS["P_s55"][c])
        table.loc[noise, c] = table.loc[production, c].to_numpy() + fraction * peak
    built = gen.build_fixture_report(table, fixture_records)
    flagged = {(f["beat"], f["coefficient"]) for f in built["flags"]["noise"]}
    assert flagged == {(b, "CF_x") for b in range(1, ps.STUDY_BEATS + 1)}
    entry = next(f for f in built["flags"]["noise"] if f["beat"] == 4)
    assert entry["D_noise"] == pytest.approx(0.003, abs=1e-12)
    assert built["outcome"]["outcome"] == report["outcome"]["outcome"]


# ------------------------------------------------------------------ raw data


@pytest.fixture
def raw(tmp_path):
    """One real-f* run directory under ``raw/`` and its record."""
    row = gen.row_of("R_s35")
    steps = gen.n_steps(ps.STUDY_BEATS, gen.real_f_star(row))
    directory = gen.run_dir(tmp_path / "raw", row, steps=steps)
    record = gen.build(tmp_path, row.run, directory=directory)
    return tmp_path / "raw", {row.run: record}


def test_the_coefficient_table_from_raw_csvs(raw):
    raw_dir, records = raw
    table = rep.coefficient_table(raw_dir, records, repo_root=REPO, table=ps.RUN_TABLE)
    assert list(table.columns) == list(rep.TABLE_COLUMNS)
    assert set(table["run"]) == {"R_s35"}
    assert (
        rep.check_raw(table, records, raw_dir, repo_root=REPO, table=ps.RUN_TABLE) == []
    )


def test_raw_data_disagrees(raw):
    """Scenario: Raw data disagrees (a changed table row; a CSV whose sha256 is not the record's)."""
    raw_dir, records = raw
    table = rep.coefficient_table(raw_dir, records, repo_root=REPO, table=ps.RUN_TABLE)
    changed = table.copy()
    changed.loc[5, "CF_y"] += 1e-9
    problems = rep.check_raw(
        changed, records, raw_dir, repo_root=REPO, table=ps.RUN_TABLE
    )
    assert len(problems) == 1
    assert "R_s35" in problems[0] and "row 5" in problems[0]
    csv = raw_dir / "R_s35" / "IB_Particle_1.csv"
    with csv.open("ab") as handle:
        handle.write(b"\n")
    problems = rep.check_raw(
        table, records, raw_dir, repo_root=REPO, table=ps.RUN_TABLE
    )
    assert len(problems) == 1
    assert "R_s35" in problems[0] and "sha256" in problems[0]


def test_check_raw_skips_absent_csvs_and_names_runs_without_records(raw, fixture_table):
    raw_dir, records = raw
    table = rep.coefficient_table(raw_dir, records, repo_root=REPO, table=ps.RUN_TABLE)
    # Only R_s35's CSV is present: the other fixture runs are not checked.
    both = pd.concat(
        [table, fixture_table[fixture_table["run"] != "R_s35"]], ignore_index=True
    )
    assert (
        rep.check_raw(both, records, raw_dir, repo_root=REPO, table=ps.RUN_TABLE) == []
    )
    problems = rep.check_raw(table, {}, raw_dir, repo_root=REPO, table=ps.RUN_TABLE)
    assert problems and "R_s35" in problems[0] and "record" in problems[0]


def test_the_coefficient_table_needs_each_recorded_run_s_csv(raw, tmp_path):
    raw_dir, records = raw
    (raw_dir / "R_s35" / "IB_Particle_1.csv").unlink()
    with pytest.raises(ValueError, match="R_s35"):
        rep.coefficient_table(raw_dir, records, repo_root=REPO, table=ps.RUN_TABLE)


# ------------------------------------------------------------------ figure


def test_the_figure_and_its_sidecars(tmp_path, fixture_report):
    """Every figure is written with its ``_metrics.json`` and ``_run_metadata.json``."""
    pytest.importorskip("matplotlib")
    out = tmp_path / rep.FIGURE_FILE
    paths = rep.write_figure(
        fixture_report,
        out,
        repo_root=REPO,
        git_commit="1" * 40,
        timestamp="2026-12-20T00:00:00+00:00",
    )
    stem = out.stem
    assert paths == {
        "png": out,
        "metrics": tmp_path / f"{stem}_metrics.json",
        "run_metadata": tmp_path / f"{stem}_run_metadata.json",
    }
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    metrics = json.loads(paths["metrics"].read_text(encoding="utf-8"))
    assert metrics["lines"] == rep.figure_lines(fixture_report)
    assert metrics["outcome"] == fixture_report["outcome"]["outcome"]
    meta = json.loads(paths["run_metadata"].read_text(encoding="utf-8"))
    assert meta["git_commit"] == "1" * 40
    assert meta["png_sha256"] == _sha(out)
    canonical = bpr.canonical_json(fixture_report).encode("utf-8")
    assert meta["report_sha256"] == hashlib.sha256(canonical).hexdigest()
    assert set(meta["renderer_sha256"]) == {
        "src/mosquito_cfd/benchmarks/production_settling_report.py",
        "src/mosquito_cfd/benchmarks/production_settling.py",
    }
    for path in paths.values():
        if path.suffix == ".json":
            assert b"\r" not in path.read_bytes()


def test_the_figure_lines(fixture_report):
    """Per production kinematics, the worst D_P and D_P + ε* per beat; and R3's panel."""
    lines = {(x["panel"], x["series"]): x for x in rep.figure_lines(fixture_report)}
    worst = lines[(K55, "D_P")]["values"]
    assert worst[2] == pytest.approx(0.005, abs=1e-12)  # beat 3, CF_x
    assert len(worst) == ps.STUDY_BEATS
    bound = lines[(K55, "D_P + eps")]["values"]
    assert all(b >= w for b, w in zip(bound, worst, strict=True))
    d_p, cells = fixture_report["distances"]["D_P"][K55], fixture_report["cells"][K55]
    assert bound[2] == max(
        d_p["3"][c] + cells["3"][c]["epsilon"] for c in bp.COEFFICIENTS
    )
    assert bound[2] > worst[2]
    assert lines[("far field", "D(P, R3)")]["values"][2] == pytest.approx(
        max(fixture_report["far_field_distances"]["D_P_R3"]["3"].values()), abs=1e-15
    )
    assert lines[("far field", "D(R, R3)")]["values"][2] == pytest.approx(
        max(fixture_report["far_field_distances"]["D_R_R3"]["3"].values()), abs=1e-15
    )


# ------------------------------------------------------------------ review fixes (S47, S48)


def test_a_table_without_a_recorded_run_is_refused(fixture_table, fixture_records):
    """S48: a recorded run other than the probe must have rows; the run is named."""
    table = fixture_table[fixture_table["run"] != "R_s45"].reset_index(drop=True)
    problems = rep.table_problems(table, ps.RUN_TABLE, fixture_records)
    assert len(problems) == 1 and "R_s45" in problems[0], problems
    with pytest.raises(ValueError, match="R_s45"):
        gen.build_fixture_report(table, fixture_records)
    records = {k: v for k, v in fixture_records.items() if k != "R_s45"}
    assert rep.table_problems(table, ps.RUN_TABLE, records) == []
    # The probe has a record and never has rows.
    assert rep.table_problems(fixture_table, ps.RUN_TABLE, fixture_records) == []


def test_reasons_hold_no_absolute_path():
    """S48: a reason that names a file in the checkout, in any spelling, is made relative."""
    root = REPO.resolve()
    target = root / "examples" / "nope.in"
    for text in (
        str(FileNotFoundError(2, "No such file or directory", str(target))),
        f"read {target}",
        f"read {target.as_posix()}",
        f"read {target!r}",
    ):
        out = rep._relative(text, root)
        for spelling in (str(root), root.as_posix(), repr(str(root))[1:-1]):
            assert spelling not in out, (text, out)
        assert "nope.in" in out


def test_a_failed_study_beats_verdict_keeps_its_reason(
    monkeypatch, fixture_table, fixture_records, fixture_report
):
    real = ps.settle_verdict

    def failing(run, frame, **kw):
        if run == "R2_s45" and kw.get("beats") == ps.STUDY_BEATS:
            raise ValueError("no sixteen-beat verdict here")
        return real(run, frame, **kw)

    monkeypatch.setattr(ps, "settle_verdict", failing)
    built = gen.build_fixture_report(fixture_table, fixture_records)
    entry = built["runs"]["R2_s45"]
    assert entry["settling_study_beats"] is None
    assert "no sixteen-beat verdict here" in entry["settling_study_beats_reason"]
    assert fixture_report["runs"]["R2_s45"]["settling_study_beats_reason"] is None
    assert fixture_report["runs"]["R2_s45"]["settling_study_beats"] is not None


def test_a_configuration_missing_from_192_is_refused(fixture_table, fixture_records):
    """S48: a missing key of #192's report is refused, not read as unsettled."""
    coarse = json.loads((REPO / ps.SETTLING_REPORT).read_text(encoding="utf-8"))
    key = f"{rep.ISSUE_192_GRID}_{K35}"
    assert coarse["runs"][key]["n_star"] is None  # #192's own null, kept apart
    runs = {k: v for k, v in coarse["runs"].items() if k != key}
    with pytest.raises(ValueError, match=K35):
        rep.build_report(
            fixture_table,
            fixture_records,
            repo_root=REPO,
            is_ancestor=lambda a, b: True,
            f_star=gen.f_star,
            settling_report={**coarse, "runs": runs},
        )


def _table_digest(table):
    digest = hashlib.sha256()
    for column in rep.TABLE_COLUMNS:
        digest.update(column.encode("utf-8") + b"\n")
        if column == "run":
            digest.update(("\n".join(table["run"]) + "\n").encode("utf-8"))
        else:
            digest.update(table[column].to_numpy(dtype="<f8").tobytes())
    return digest.hexdigest()


def test_the_table_digest(fixture_table):
    """S47: the sha256 of the table's data, column by column (float64 little-endian)."""
    assert rep.table_sha256(fixture_table) == _table_digest(fixture_table)
    changed = fixture_table.copy()
    changed.loc[7, "CF_mz"] = np.nextafter(changed.loc[7, "CF_mz"], np.inf)
    assert rep.table_sha256(changed) != rep.table_sha256(fixture_table)
    swapped = fixture_table.iloc[[1, 0, *range(2, len(fixture_table))]]
    assert rep.table_sha256(swapped.reset_index(drop=True)) != rep.table_sha256(
        fixture_table
    )


def test_the_report_records_its_inputs(fixture_report, fixture_records, fixture_table):
    """S47: each record's sha256, each table run's CSV sha256 and rows, the table's sha256."""
    inputs = fixture_report["inputs"]
    assert set(inputs) == {"records", "runs", "table_sha256"}
    assert inputs["records"] == {
        name: hashlib.sha256(bpr.canonical_json(rec).encode("utf-8")).hexdigest()
        for name, rec in fixture_records.items()
    }
    assert set(inputs["runs"]) == set(fixture_table["run"])
    for run, entry in inputs["runs"].items():
        assert entry == {
            "force_csv_sha256": fixture_records[run]["force_csv_sha256"],
            "rows": int((fixture_table["run"] == run).sum()),
        }
    assert inputs["table_sha256"] == _table_digest(fixture_table)
    assert "inputs" in rep.REPORT_KEYS


def test_build_report_passes_n_star_and_all_beats(
    monkeypatch, fixture_table, fixture_records, report
):
    """The verdicts over all beats use STUDY_BEATS, the outcome and sensitivity use N*."""
    throughs = []
    real = ps.box_verdicts

    def spy(*args, **kw):
        throughs.append(kw.get("through"))
        return real(*args, **kw)

    monkeypatch.setattr(ps, "box_verdicts", spy)
    seen = {}
    real_sensitivity = rep.sensitivity_verdicts

    def sensitivity(table, distances, n_star, **kw):
        seen["n_star"] = n_star
        return real_sensitivity(table, distances, n_star, **kw)

    monkeypatch.setattr(rep, "sensitivity_verdicts", sensitivity)
    gen.build_fixture_report(fixture_table, fixture_records)
    n_star = report["outcome"]["decision"]["n_star"]
    assert report["outcome"]["n_star"] == n_star == 6
    assert sorted(throughs) == [n_star, ps.STUDY_BEATS]
    assert seen["n_star"] == n_star


def test_a_stop_decision_gives_no_n_star(monkeypatch, fixture_table, fixture_records):
    real = ps.outcome

    def stopping(*args, **kw):
        result = real(*args, **kw)
        return dataclasses.replace(
            result, decision=dataclasses.replace(result.decision, action=ps.STOP)
        )

    monkeypatch.setattr(ps, "outcome", stopping)
    built = gen.build_fixture_report(fixture_table, fixture_records)
    assert built["outcome"]["n_star"] is None
    assert built["outcome"]["decision"]["action"] == ps.STOP
    for entry in built["sensitivity"]:
        assert set(entry["verdicts"].values()) == {None}


def test_check_raw_compares_nan_rows_as_equal(tmp_path):
    """A raw CSV with a NaN force value: the table built from it matches it."""
    row = gen.row_of("R_s35")
    steps = gen.n_steps(ps.STUDY_BEATS, gen.real_f_star(row))
    directory = gen.run_dir(tmp_path / "raw", row, steps=steps)
    csv = directory / "IB_Particle_1.csv"
    frame = pd.read_csv(csv)
    frame.loc[500, settling.FORCE_COLUMNS[0]] = math.nan
    frame.to_csv(csv, index=False, lineterminator="\n", na_rep="nan")
    records = {row.run: gen.build(tmp_path, row.run, directory=directory)}
    table = rep.coefficient_table(
        tmp_path / "raw", records, repo_root=REPO, table=ps.RUN_TABLE
    )
    assert table[list(bp.COEFFICIENTS)].isna().any().any()
    assert (
        rep.check_raw(
            table, records, tmp_path / "raw", repo_root=REPO, table=ps.RUN_TABLE
        )
        == []
    )


def test_check_raw_names_a_missing_row(raw):
    raw_dir, records = raw
    table = rep.coefficient_table(raw_dir, records, repo_root=REPO, table=ps.RUN_TABLE)
    problems = rep.check_raw(
        table.drop(index=10).reset_index(drop=True),
        records,
        raw_dir,
        repo_root=REPO,
        table=ps.RUN_TABLE,
    )
    assert len(problems) == 1
    assert "R_s35" in problems[0] and "rows" in problems[0]


def test_the_report_says_whether_each_record_is_present_refused_or_missing(
    fixture_table, fixture_records
):
    """A refused record's run reads ``refused`` (its reason starts with the loader's
    ``record:`` step), an absent one ``missing``, the others ``present``."""
    records = {k: v for k, v in fixture_records.items() if k != "R2_s35"}
    records["R_s35"] = {**records["R_s35"], "python_minor": "0.0"}
    built = gen.build_fixture_report(fixture_table, records)
    assert built["runs"]["R_s35"]["record"] == "refused"
    assert built["runs"]["R_s35"]["reason"].startswith("record:")
    assert "R_s35" in built["refused_records"]
    assert built["runs"]["R2_s35"]["record"] == "missing"
    assert built["runs"]["P_s35"]["record"] == "present"
