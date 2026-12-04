"""The domain study's outcome rule and beat-12 domain difference (add-settling-domain-check 6.1).

Pure functions: ``domain_difference`` on synthetic beats, ``decide_domain_outcome`` on a
synthetic report. Every scenario names every run.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.force_surrogate import settling
from mosquito_cfd.force_surrogate import settling_domain as sd

C = ("s35_f085_p30", "s45_f100_p30", "s55_f115_p30")
TARGETS = settling.TARGETS


# ----------------------------------------------------------------- domain_difference


def _frame(
    n_beats: int, *, scale: float = 1.0, f_star: float = 1.0, shift: float = 0.0
) -> pd.DataFrame:
    dt = 5e-4
    n = round(n_beats / f_star / dt)
    time = np.arange(n) * dt
    phase = np.mod(time * f_star + shift, 1.0)
    data = {
        "time": time,
        "phase": phase,
        "wingbeat": np.floor(time * f_star + 1e-9).astype(int),
    }
    base = np.sin(2 * np.pi * phase) + 0.3 * np.cos(4 * np.pi * phase) + 0.1
    for target in TARGETS:
        data[target] = scale * base
    return pd.DataFrame(data)


def test_domain_difference_of_a_scaled_beat():
    current = _frame(12)
    large = _frame(12, scale=1.01)
    d = sd.domain_difference(
        large,
        current,
        beat=12,
        large_stop_time=12.0,
        current_stop_time=12.0,
        names=("large_cfg", "current_cfg"),
    )
    assert set(d) == set(TARGETS)
    beat = current[current["wingbeat"] == 11]["CF_z"].to_numpy()
    want = math.sqrt(np.mean((0.01 * beat) ** 2)) / np.max(np.abs(beat))
    for target in TARGETS:
        assert d[target] == pytest.approx(want, rel=1e-9)


def test_domain_difference_equals_settlings_distance():
    current = _frame(12)
    large = _frame(12, scale=1.02, shift=0.003)
    d = sd.domain_difference(
        large,
        current,
        beat=12,
        large_stop_time=12.0,
        current_stop_time=12.0,
        names=("a", "b"),
    )
    a = large[large["wingbeat"] == 11]
    c = current[current["wingbeat"] == 11]
    for target in TARGETS:
        peak = float(np.max(np.abs(c[target].to_numpy())))
        assert d[target] == settling._dist(a, c, target, peak)[0]


def test_domain_difference_drops_clamped_rows():
    current = _frame(12)
    large = _frame(12)
    # A clamped final row (step past stop_time) with a spike: it must not be compared.
    spike = large.iloc[[-1]].copy()
    spike["time"] = 12.0 - 1e-4
    spike["phase"] = 0.9999
    for target in TARGETS:
        spike[target] = 50.0
    large = pd.concat([large, spike], ignore_index=True)
    d = sd.domain_difference(
        large,
        current,
        beat=12,
        large_stop_time=12.0,
        current_stop_time=12.0,
        names=("a", "b"),
    )
    assert max(d.values()) < 1e-12


def test_domain_difference_missing_beat_names_the_run():
    with pytest.raises(ValueError, match="large_cfg.*beat 12"):
        sd.domain_difference(
            _frame(11),
            _frame(12),
            beat=12,
            large_stop_time=11.0,
            current_stop_time=12.0,
            names=("large_cfg", "current_cfg"),
        )
    with pytest.raises(ValueError, match="current_cfg.*beat 12"):
        sd.domain_difference(
            _frame(12),
            _frame(11),
            beat=12,
            large_stop_time=12.0,
            current_stop_time=11.0,
            names=("large_cfg", "current_cfg"),
        )


# ----------------------------------------------------------------- decide_domain_outcome


def _report(
    n_star: dict[str, int | None], *, status="complete", noise=None, missing=()
) -> dict:
    runs = {}
    for c in C:
        for domain in ("current", "large"):
            runs[f"{domain}_{c}"] = None
    runs["zonly_s55_f115_p30"] = None
    for name in runs:
        runs[name] = {
            "n_star": n_star.get(name),
            "max_noise": (noise or {}).get(name, 1e-4),
            "noise_target": f"CF_target_of_{name}",
        }
    for name in missing:
        del runs[name]
    return {"status": status, "runs": runs}


def _d12(value=0.005, **overrides) -> dict:
    out = {c: {t: value for t in TARGETS} for c in C}
    for key, v in overrides.items():
        config, target = key.split("__")
        out[config][target] = v
    return out


def _decide(report, d12=None, precedence=()):
    return sd.decide_domain_outcome(
        report, precedence=list(precedence), d12=_d12() if d12 is None else d12
    )


EVERY_SETTLES = {
    "current_s35_f085_p30": 10,
    "current_s45_f100_p30": 7,
    "current_s55_f115_p30": 11,
    "large_s35_f085_p30": 9,
    "large_s45_f100_p30": 8,
    "large_s55_f115_p30": 10,
    "zonly_s55_f115_p30": 10,
}


def test_every_current_run_settles_to_the_large_state():
    out = _decide(_report(EVERY_SETTLES), _d12(0.008))
    assert out["action"] == sd.REGENERATE_CURRENT and out["row"] == 4
    assert out["n"] == 11 and out["run"] == "current_s55_f115_p30"
    assert out["verdicts"]["s55_f115_p30"] == "needs_more_beats"
    assert out["headline_verdict"] == "needs_more_beats"
    assert out["confinement_biased"] == []
    assert "fine grid" in out["fine_grid_confirmation"]


def test_confinement_biased_state_moves_regeneration_to_the_large_domain():
    out = _decide(_report(EVERY_SETTLES), _d12(0.008, s55_f115_p30__CF_my=0.02))
    assert out["action"] == sd.REGENERATE_LARGE and out["row"] == 5
    assert out["n"] == 10 and out["run"] == "large_s55_f115_p30"
    assert out["confinement_biased"] == ["s55_f115_p30"]
    assert "fine grid" in out["fine_grid_confirmation"]


def test_only_the_large_domain_settles():
    n = {
        "current_s35_f085_p30": 10,
        "current_s45_f100_p30": 7,
        "large_s35_f085_p30": 12,
        "large_s45_f100_p30": 8,
        "large_s55_f115_p30": 9,
    }
    out = _decide(_report(n))
    assert out["action"] == sd.REGENERATE_LARGE and out["n"] == 12
    assert out["run"] == "large_s35_f085_p30"
    assert out["verdicts"]["s55_f115_p30"] == "domain_effect"


def test_confinement_assisted_keeps_the_two_beat_corpora():
    n = {**EVERY_SETTLES, "large_s35_f085_p30": None}
    out = _decide(_report(n))
    assert out["action"] == sd.KEEP and out["row"] == 3
    assert out["verdicts"]["s35_f085_p30"] == "confinement_assisted"
    assert "s35_f085_p30" in out["reason"]
    assert out["n"] is None and out["fine_grid_confirmation"] is None


def test_confinement_assisted_takes_precedence_over_row_4():
    n = {**EVERY_SETTLES, "large_s45_f100_p30": None}
    out = _decide(_report(n), _d12(0.005))
    assert out["action"] == sd.KEEP and out["row"] == 3


def test_neither_domain_settles():
    n = {"current_s45_f100_p30": 7, "large_s45_f100_p30": 8}
    out = _decide(_report(n))
    assert out["action"] == sd.KEEP and out["row"] == 6
    assert out["verdicts"]["s55_f115_p30"] == "not_shown"
    assert out["verdicts"]["s45_f100_p30"] == "needs_more_beats"


def test_noise_in_a_deciding_run_stops_but_not_in_zonly():
    out = _decide(_report(EVERY_SETTLES, noise={"large_s45_f100_p30": 7e-4}))
    assert out["action"] == sd.STOP and out["row"] == 2
    assert "large_s45_f100_p30" in out["reason"]
    assert "CF_target_of_large_s45_f100_p30" in out["reason"]
    assert "CF_target_of_current" not in out["reason"]
    out = _decide(_report(EVERY_SETTLES, noise={"zonly_s55_f115_p30": 7e-4}))
    assert out["action"] == sd.REGENERATE_CURRENT
    out = _decide(
        _report(EVERY_SETTLES, noise={"large_s45_f100_p30": settling.MAX_NOISE})
    )
    assert out["action"] == sd.REGENERATE_CURRENT
    for bad in (None, math.nan, math.inf):
        out = _decide(_report(EVERY_SETTLES, noise={"current_s35_f085_p30": bad}))
        assert out["action"] == sd.STOP and out["row"] == 2, bad


def test_incomplete_report_or_missing_run_stops():
    out = _decide(_report(EVERY_SETTLES, status="controls_incomplete"))
    assert (
        out["action"] == sd.STOP
        and out["row"] == 1
        and "controls_incomplete" in out["reason"]
    )
    out = _decide(_report(EVERY_SETTLES, missing=["large_s35_f085_p30"]))
    assert (
        out["action"] == sd.STOP
        and out["row"] == 1
        and "large_s35_f085_p30" in out["reason"]
    )


def test_failed_precedence_stops():
    out = _decide(_report(EVERY_SETTLES), precedence=["records/x.json: changed"])
    assert (
        out["action"] == sd.STOP and out["row"] == 1 and "precedence" in out["reason"]
    )


def test_missing_d12_stops_naming_it():
    d12 = _d12()
    del d12["s45_f100_p30"]["CF_y"]
    out = _decide(_report(EVERY_SETTLES), d12)
    assert (
        out["action"] == sd.STOP
        and "s45_f100_p30" in out["reason"]
        and "CF_y" in out["reason"]
    )


def test_d12_exactly_at_tolerance_passes_the_gate():
    out = _decide(_report(EVERY_SETTLES), _d12(sd.DOMAIN_TOLERANCE))
    assert out["action"] == sd.REGENERATE_CURRENT
    assert out["confinement_biased"] == []


def test_non_finite_d12_fails_the_gate():
    out = _decide(_report(EVERY_SETTLES), _d12(0.005, s35_f085_p30__CF_x=math.nan))
    assert out["action"] == sd.REGENERATE_LARGE
    assert out["confinement_biased"] == ["s35_f085_p30"]


@pytest.mark.parametrize(
    ("current", "large", "verdict"),
    [
        (5, 6, "needs_more_beats"),
        (None, 6, "domain_effect"),
        (None, None, "not_shown"),
        (5, None, "confinement_assisted"),
    ],
)
def test_the_four_verdicts(current, large, verdict):
    n = {**EVERY_SETTLES, "current_s55_f115_p30": current, "large_s55_f115_p30": large}
    assert _decide(_report(n))["verdicts"]["s55_f115_p30"] == verdict


@pytest.mark.parametrize(
    ("current_s55", "zonly", "reading"),
    [
        (None, 9, "the z walls are implicated (the lower one, given the −z downwash)"),
        (None, None, "the span period or the x outflow is implicated"),
        (11, 9, "no attribution: `s55` shows no domain effect"),
        (11, None, "no attribution: `s55` shows no domain effect"),
    ],
)
def test_zonly_reading_is_conditioned_on_a_domain_effect(current_s55, zonly, reading):
    n = {
        **EVERY_SETTLES,
        "current_s55_f115_p30": current_s55,
        "zonly_s55_f115_p30": zonly,
    }
    assert _decide(_report(n))["zonly_reading"] == reading


def test_inputs_round_trip_through_json():
    report = json.loads(
        json.dumps(_report(EVERY_SETTLES, noise={"large_s55_f115_p30": None}))
    )
    assert report["runs"]["large_s55_f115_p30"]["max_noise"] is None
    out = sd.decide_domain_outcome(
        report, precedence=[], d12=json.loads(json.dumps(_d12()))
    )
    assert out["action"] == sd.STOP
    json.dumps(out, allow_nan=False)


# ----------------------------------------------------------------- compute_outcome, end to end


def _beats(
    n_beats: int, *, scale: float = 1.0, spike_at: float | None = None
) -> pd.DataFrame:
    dt = 5e-4
    time = np.arange(round(n_beats / dt)) * dt
    phase = np.mod(time, 1.0)
    data = {
        "time": time,
        "phase": phase,
        "wingbeat": np.floor(time + 1e-9).astype(int),
        "frequency_fstar": 1.0,
    }
    base = np.sin(2 * np.pi * phase) + 0.3 * np.cos(4 * np.pi * phase) + 0.1
    for target in TARGETS:
        data[target] = scale * base
    frame = pd.DataFrame(data)
    if spike_at is not None:
        # A clamped final row (its step would end past stop_time): dropped only with the run's
        # own stop_time.
        spike = frame.iloc[[-1]].copy()
        spike["time"] = spike_at
        spike["phase"] = np.mod(spike_at, 1.0)
        for target in TARGETS:
            spike[target] = 50.0
        frame = pd.concat([frame, spike], ignore_index=True)
    return frame


def _study(tmp_path, *, large_scale=1.0, current_scale=1.0, large_beats=12):
    study = tmp_path / "study"
    runs = []
    frames: dict[str, list[pd.DataFrame]] = {"current": [], "large": [], "zonly": []}
    for domain, configs in (("current", C), ("large", C), ("zonly", ("s55_f115_p30",))):
        for c in configs:
            stop = 11.9999 if domain == "current" else 12.5
            beats = large_beats if domain == "large" else 12
            scale = {"current": current_scale, "large": large_scale, "zonly": 1.0}[
                domain
            ]
            # Dropped with the current run's own stop time (11.9997 + dt > 11.9999), kept with
            # the large run's (12.5): passing the wrong stop time puts a spike into d12.
            spike = 11.9997 if domain == "current" else None
            frame = _beats(beats, scale=scale, spike_at=spike)
            frames[domain].append(frame.assign(config_name=c))
            runs.append(
                {
                    "name": f"{domain}_{c}",
                    "grid": domain,
                    "config": c,
                    "stop_time": stop,
                }
            )
    for domain, parts in frames.items():
        (study / domain).mkdir(parents=True)
        pd.concat(parts).to_parquet(study / domain / "dataset.parquet", index=False)
    (study / "settling_manifest.json").write_text(
        json.dumps({"runs": runs}), encoding="utf-8"
    )
    return study


def _report_all(n: dict[str, int | None] | None = None) -> dict:
    return _report(n or EVERY_SETTLES)


def test_compute_outcome_reaches_row_4_when_the_domains_agree(tmp_path):
    out = sd.compute_outcome(
        _study(tmp_path), settling_report=_report_all(), precedence=[]
    )
    assert out["action"] == sd.REGENERATE_CURRENT and out["row"] == 4
    assert out["d12_errors"] == {}
    assert max(max(v.values()) for v in out["d12"].values()) < 1e-4


def test_compute_outcome_reaches_row_5_when_the_states_differ(tmp_path):
    out = sd.compute_outcome(
        _study(tmp_path, large_scale=1.05), settling_report=_report_all(), precedence=[]
    )
    assert out["action"] == sd.REGENERATE_LARGE and out["row"] == 5
    assert out["confinement_biased"] == list(C)
    assert out["d12"]["s55_f115_p30"]["CF_z"] == pytest.approx(
        0.05 / 1.0 * _rms_over_peak(), rel=1e-6
    )


def _rms_over_peak() -> float:
    beat = _beats(12)
    b = beat[beat["wingbeat"] == 11]["CF_z"].to_numpy()
    return float(np.sqrt(np.mean(b**2)) / np.max(np.abs(b)))


def test_compute_outcome_uses_the_current_run_as_the_reference(tmp_path):
    # large = base, current = 2 base: with current as the reference d = RMS(b)/peak(2b)·... = 0.5·r;
    # with the order swapped it would be 1.0·r.
    out = sd.compute_outcome(
        _study(tmp_path, current_scale=2.0),
        settling_report=_report_all(),
        precedence=[],
    )
    assert out["d12"]["s35_f085_p30"]["CF_x"] == pytest.approx(
        0.5 * _rms_over_peak(), rel=1e-6
    )


def test_compute_outcome_names_why_d12_is_missing(tmp_path):
    out = sd.compute_outcome(
        _study(tmp_path, large_beats=11), settling_report=_report_all(), precedence=[]
    )
    assert out["action"] == sd.STOP and out["row"] == 1
    assert "beat 12" in out["reason"] and "large_s35_f085_p30" in out["reason"]
    assert set(out["d12_errors"]) == set(C)


def test_repeated_times_in_a_dataset_stop_with_a_reason(tmp_path):
    study = _study(tmp_path)
    data = pd.read_parquet(study / "large" / "dataset.parquet")
    twice = data[data["config_name"] == "s45_f100_p30"]
    pd.concat([data, twice]).to_parquet(
        study / "large" / "dataset.parquet", index=False
    )
    out = sd.compute_outcome(study, settling_report=_report_all(), precedence=[])
    assert out["action"] == sd.STOP and "repeated times" in out["reason"]
    assert out["d12_errors"] == {
        "s45_f100_p30": "repeated times in the dataset rows of large_s45_f100_p30"
    }
