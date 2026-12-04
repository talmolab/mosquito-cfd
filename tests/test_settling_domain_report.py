"""Reported diagnostics of the domain study (add-settling-domain-check task 7.1, #204)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.field_surrogate.snapshot import _region_bounds
from mosquito_cfd.force_surrogate import settling_domain_report as rep
from mosquito_cfd.force_surrogate.settling import NEAR_WING_BOX, TARGETS

DX = 0.125


def _centres(n: int) -> np.ndarray:
    return (np.arange(n) + 0.5) * DX


# ----------------------------------------------------------------- translated boxes


def test_translated_boxes_select_the_same_cells():
    lo, hi = (np.array(v, dtype=float) for v in NEAR_WING_BOX)
    cur_lo, cur_hi = _region_bounds(
        lo,
        hi,
        0,
        dle=np.zeros(3),
        dre=np.array([8.0, 4.0, 8.0]),
        ddims=np.array([64, 32, 64]),
    )
    shift = np.array([4.0, 0.0, 14.0])
    big_lo, big_hi = _region_bounds(
        lo + shift,
        hi + shift,
        0,
        dle=np.zeros(3),
        dre=np.array([16.0, 8.0, 24.0]),
        ddims=np.array([128, 64, 192]),
    )
    assert (cur_hi - cur_lo).tolist() == [48, 32, 24] == (big_hi - big_lo).tolist()
    assert (big_lo - cur_lo).tolist() == [32, 0, 112]


# ----------------------------------------------------------------- wake flux


def _jet(x, y, z, *, hinge):
    """A downward jet: w = -2 inside |x - hx| <= 1, y < 2, every layer; +1 elsewhere."""
    w = np.ones((len(x), len(y), len(z)))
    inside = (np.abs(x - hinge[0]) <= 1.0)[:, None] & (y < 2.0)[None, :]
    w[inside] = -2.0
    w[
        (np.abs(x - hinge[0]) > 3.5)[:, None] & (y >= 0)[None, :]
    ] = -1.0  # outside the footprint
    return w


def test_wake_flux_has_an_analytic_known_answer_and_follows_the_hinge():
    x, y, z = _centres(64), _centres(32), _centres(64)
    hinge = (4.0, 0.5, 4.0)
    flux = rep.wake_flux(
        _jet(x, y, z, hinge=hinge), x, y, z, hinge=hinge, depths=(0.9375, 2.9375)
    )
    # Footprint: x in [1, 7] (48 cells), y in [0, 4); the jet is 16 x 16 cells of w = -2.
    want_foot = 16 * 16 * -2.0 * DX * DX
    # Plane: the jet, plus the cells with |x - 4| > 3.5 (x < 0.5 or > 7.5: 4 + 4 columns) at -1.
    want_plane = want_foot + 8 * 32 * -1.0 * DX * DX
    for depth in (0.9375, 2.9375):
        assert flux["q_foot"][depth] == pytest.approx(want_foot)
        assert flux["q_plane"][depth] == pytest.approx(want_plane)
    xl, yl, zl = _centres(128), _centres(64), _centres(192)
    hinge_l = (8.0, 0.5, 18.0)
    big = rep.wake_flux(
        _jet(xl, yl, zl, hinge=hinge_l), xl, yl, zl, hinge=hinge_l, depths=(0.9375,)
    )
    assert big["q_foot"][0.9375] == pytest.approx(want_foot)


def test_depth_outside_the_domain_is_skipped():
    x, y, z = _centres(64), _centres(32), _centres(64)
    flux = rep.wake_flux(
        np.zeros((64, 32, 64)), x, y, z, hinge=(4.0, 0.5, 4.0), depths=(3.4375, 5.9375)
    )
    assert list(flux["q_foot"]) == [3.4375] and list(flux["q_plane"]) == [3.4375]


def test_wake_flux_series_carries_header_hashes(tmp_path):
    x, y, z = _centres(64), _centres(32), _centres(64)
    plots = {}
    for step in (0, 87):
        path = tmp_path / f"plt{step:05d}"
        path.mkdir()
        (path / "Header").write_bytes(f"header {step}\n".encode())
        plots[step] = path

    def reader(path, *, lo, hi, fields):
        assert fields == ("w",) and tuple(hi) == (8.0, 4.0, 8.0)
        return SimpleNamespace(
            arrays={"w": -np.ones((64, 32, 64))},
            x=x,
            y=y,
            z=z,
            time=int(Path(path).name[3:]) * 5e-4,
        )

    frames = rep.wake_flux_series(
        plots,
        hinge=(4.0, 0.5, 4.0),
        domain_hi=(8.0, 4.0, 8.0),
        depths=(0.9375,),
        reader=reader,
    )
    assert [f["step"] for f in frames] == [0, 87]
    for frame, step in zip(frames, (0, 87), strict=True):
        assert (
            frame["header_sha256"]
            == hashlib.sha256(f"header {step}\n".encode()).hexdigest()
        )
        assert frame["q_foot"]["0.9375"] == pytest.approx(-48 * 32 * DX * DX)


# ----------------------------------------------------------------- arrival and flag


def _series(times, *, f_star=1.0):
    t = np.asarray(times)
    return {
        0.9375: np.where(t >= 0.5, -10.0, 0.0),
        2.9375: np.where(t >= 2.0, -5.0, -1.0),  # exactly half the reference from t = 2
        13.9375: np.full(len(t), -1.0),
    }


def test_arrival_counts_equality_and_reports_time_and_beat():
    t = np.arange(0, 241) * 0.05
    out = rep.wake_arrival(t, _series(t), frequency_fstar=1.0)
    assert out[0.9375] == {"time": 0.5, "beat": 0.5}
    assert out[2.9375] == {"time": 2.0, "beat": 2.0}
    assert out[13.9375] is None
    f = rep.wake_arrival(t, _series(t), frequency_fstar=1.15)
    assert f[2.9375]["beat"] == pytest.approx(2.0 * 1.15)


def test_reference_is_the_last_beat_mean():
    t = np.arange(0, 241) * 0.05
    series = {
        0.9375: np.where(t > 11.0 + 1e-9, -10.0, -100.0),
        2.9375: np.full(len(t), -5.0),
    }
    out = rep.wake_arrival(t, series, frequency_fstar=1.0)
    assert (
        out[2.9375]["time"] == 0.0
    )  # 5 >= 0.5 * 10: the reference is 10, not a mix with 100


def test_a_wake_that_never_reaches_a_depth_is_not_flagged():
    t = np.arange(0, 241) * 0.05
    arrivals = {
        "q_foot": rep.wake_arrival(t, _series(t), frequency_fstar=1.0),
        "q_plane": rep.wake_arrival(t, _series(t), frequency_fstar=1.0),
    }
    assert arrivals["q_foot"][13.9375] is None and arrivals["q_plane"][13.9375] is None
    assert rep.wake_flagged(arrivals, n_wingbeats=12) is False


def test_the_flag_fires_from_either_series():
    hit = {13.9375: {"time": 9.0, "beat": 9.0}}
    miss = {13.9375: None}
    assert rep.wake_flagged({"q_foot": hit, "q_plane": miss}, n_wingbeats=12)
    assert rep.wake_flagged({"q_foot": miss, "q_plane": hit}, n_wingbeats=12)
    late = {13.9375: {"time": 12.0, "beat": 12.0}}
    assert not rep.wake_flagged({"q_foot": late, "q_plane": miss}, n_wingbeats=12)


# ----------------------------------------------------------------- force differences


def _frame(n_beats: int, *, scale: float = 1.0) -> pd.DataFrame:
    time = np.arange(round(n_beats / 5e-4)) * 5e-4
    phase = np.mod(time, 1.0)
    data = {"time": time, "phase": phase, "wingbeat": np.floor(time + 1e-9).astype(int)}
    for target in TARGETS:
        data[target] = scale * (np.sin(2 * np.pi * phase) + 0.2)
    return pd.DataFrame(data)


def test_the_current_domain_is_the_force_difference_reference():
    names = ["current_s35_f085_p30", "large_s35_f085_p30"]
    datasets = {names[0]: _frame(12), names[1]: _frame(12, scale=1.01)}
    entries = {n: {"stop_time": 12.0} for n in names}
    out = rep.force_differences(datasets, entries)
    assert list(out) == ["large_s35_f085_p30/current_s35_f085_p30"]
    beat = _frame(12)
    b2 = beat[beat["wingbeat"] == 1]["CF_z"].to_numpy()
    want = np.sqrt(np.mean((0.01 * b2) ** 2)) / np.max(np.abs(b2))
    assert out["large_s35_f085_p30/current_s35_f085_p30"]["2"]["CF_z"] == pytest.approx(
        want
    )
    assert set(out["large_s35_f085_p30/current_s35_f085_p30"]) == {"2", "8"}


def test_force_difference_pairs_and_missing_beats():
    datasets = {
        "current_s55_f115_p30": _frame(12),
        "zonly_s55_f115_p30": _frame(5),
        "large_s55_f115_p30": _frame(12),
    }
    entries = {
        "current_s55_f115_p30": {"stop_time": 12.0},
        "zonly_s55_f115_p30": {"stop_time": 5.0},
        "large_s55_f115_p30": {"stop_time": 12.0},
    }
    out = rep.force_differences(datasets, entries)
    assert set(out) == {
        "large_s55_f115_p30/current_s55_f115_p30",
        "zonly_s55_f115_p30/current_s55_f115_p30",
    }
    assert set(out["zonly_s55_f115_p30/current_s55_f115_p30"]) == {
        "2"
    }  # beat 8 missing


# ----------------------------------------------------------------- fields


def test_field_domain_difference_statistics():
    rng = np.random.default_rng(0)
    a = rng.normal(size=(4, 4, 4, 3))
    b = a.copy()
    b[..., 0] += 2.0
    out = rep.field_domain_difference(a, b, u_ref=4.0)
    assert out == {"median": pytest.approx(0.5), "p90": pytest.approx(0.5)}


@pytest.mark.parametrize(
    ("a", "b", "u_ref", "match"),
    [
        (np.zeros((2, 3)), np.zeros((3, 3)), 1.0, "shapes"),
        (np.full((2, 3), np.nan), np.zeros((2, 3)), 1.0, "non-finite"),
        (np.zeros((2, 3)), np.zeros((2, 3)), 0.0, "u_ref"),
    ],
)
def test_field_domain_difference_raises(a, b, u_ref, match):
    with pytest.raises(ValueError, match=match):
        rep.field_domain_difference(a, b, u_ref=u_ref)


def test_frames_pair_by_frame_index_and_a_missing_frame_raises():
    from mosquito_cfd.force_surrogate.settling_domain import expected_outputs

    deck = {
        "max_step": "20870",
        "stop_time": "10.434782608695652",
        "ns.fixed_dt": "0.0005",
        "amr.plot_per": str(1 / 23),
        "amr.plot_int": "-1",
    }
    steps = expected_outputs(deck)["plotfile_steps"]
    pairs = rep.pair_frames(steps, steps, frequency_fstar=1.15, beats=(2, 8, 12))
    assert len(pairs) == 60 and all(a == b for a, b in pairs.values())
    with pytest.raises(ValueError, match="beat 8 frame 3"):
        missing = [s for s in steps if pairs[(8, 3)][0] != s]
        rep.pair_frames(missing, steps, frequency_fstar=1.15, beats=(2, 8, 12))


# ----------------------------------------------------------------- cost


def test_cost_projection_at_n():
    out = rep.cost_projection(10, k=5.0)
    assert out["beats"] == [10, 11, 12]
    row = out["by_beats"]["10"]
    assert row["current_gpu_hours"] == pytest.approx(353.5, abs=0.05)
    assert row["large_gpu_hours_times_k"] == pytest.approx(1767.5, abs=0.3)
    assert row["large_gpu_hours_times_cell_ratio"] == pytest.approx(4242, abs=0.6)
    assert "A40" in out["memory_note"] and "not established" in out["memory_note"]


def test_cost_projection_without_n_or_k():
    out = rep.cost_projection(None, k=None)
    assert out["beats"] == [8, 10, 12]
    assert out["by_beats"]["8"]["large_gpu_hours_times_k"] is None


def test_k_follows_the_long_records_only():
    entries = {
        "current_a": {"kind": "long", "grid": "current"},
        "current_c1": {"kind": "C1", "grid": "current"},
        "large_a": {"kind": "long", "grid": "large"},
        "large_b": {"kind": "long", "grid": "large"},
        "probe_large": {"kind": "probe", "grid": "large"},
    }
    seconds = {
        "current_a": 0.1,
        "current_c1": 0.9,  # 400 steps: start-up cost, not counted
        "large_a": 0.5,
        "large_b": 0.7,
        "probe_large": 5.0,
    }
    assert rep.measured_k(seconds, entries) == pytest.approx(6.0, rel=1e-12)
    assert rep.measured_k({"current_a": 0.1}, entries) is None


# ----------------------------------------------------------------- carried field sections


def _real_entries():
    names = [f"{d}_{c}" for d in ("current", "large") for c in rep.CONFIGS]
    return {n: {} for n in [*names, rep.ZONLY_RUN]}


def _records(entries):
    """Each run's record holds Header hashes at steps 0 and 1."""
    return {
        n: {"field_output": {"plotfile_header_sha256": {"0": "a" * 64, "1": "b" * 64}}}
        for n in entries
    }


def _complete_fields(entries):
    wake = {
        n: {
            "frames": [
                {"step": 0, "header_sha256": "a" * 64},
                {"step": 1, "header_sha256": "b" * 64},
            ],
            "flagged": False,
        }
        for n in entries
    }
    near = {
        f"{o}/{c}": {
            "other_header_sha256": {"0": "a" * 64},
            "current_header_sha256": {"1": "b" * 64},
        }
        for o, c in rep.domain_pairs()
    }
    return {"wake_front": wake, "near_wing": near}


def test_complete_field_sections_pass():
    entries = _real_entries()
    assert (
        rep.field_section_problems(
            _complete_fields(entries), entries, _records(entries)
        )
        == []
    )
    assert len(rep.domain_pairs()) == 4


@pytest.mark.parametrize(
    ("edit", "match"),
    [
        (
            lambda f: f["near_wing"].pop("zonly_s55_f115_p30/current_s55_f115_p30"),
            "missing",
        ),
        (
            lambda f: f["near_wing"]["large_s35_f085_p30/current_s35_f085_p30"].update(
                other_header_sha256={}
            ),
            "no plotfile hashes",
        ),
        (
            lambda f: f["near_wing"]["large_s45_f100_p30/current_s45_f100_p30"][
                "current_header_sha256"
            ].update({"1": None}),
            "not a SHA-256",
        ),
        (
            lambda f: f["wake_front"]["zonly_s55_f115_p30"].update(flagged=None),
            "flagged",
        ),
        (
            lambda f: f["wake_front"]["large_s55_f115_p30"]["frames"][0].pop(
                "header_sha256"
            ),
            "not a SHA-256",
        ),
        (lambda f: f.update(wake_front={}), "no frames"),
        (
            lambda f: f["wake_front"].update(ghost={"frames": [], "flagged": "no"}),
            "not a long run",
        ),
        (
            lambda f: f["near_wing"]["large_s35_f085_p30/current_s35_f085_p30"].update(
                other_header_sha256={"0": "c" * 64}
            ),
            "record holds",
        ),
        (
            lambda f: f["wake_front"]["current_s35_f085_p30"].update(frames=[]),
            "no frames",
        ),
    ],
)
def test_field_sections_fail_closed(edit, match):
    entries = _real_entries()
    fields = _complete_fields(entries)
    edit(fields)
    problems = rep.field_section_problems(fields, entries, _records(entries))
    assert problems and any(match in p for p in problems)


def test_wake_flux_reads_the_layer_below_the_hinge_not_above():
    x, y, z = _centres(64), _centres(32), _centres(64)
    w = np.zeros((64, 32, 64))
    w[:, :, :] = -1.0 * z[None, None, :]  # depends on z: each layer is distinguishable
    flux = rep.wake_flux(w, x, y, z, hinge=(4.0, 0.5, 4.0), depths=(0.9375,))
    level = 4.0 - 0.9375  # 3.0625 (below); 4.9375 would be the sign-flipped layer
    assert flux["q_plane"][0.9375] == pytest.approx(-level * 64 * 32 * DX * DX)


def test_non_finite_values_are_written_as_null():
    out = rep._json_safe(
        {"a": float("inf"), "b": [float("nan"), 1.0], "c": {"d": -float("inf")}}
    )
    assert out == {"a": None, "b": [None, 1.0], "c": {"d": None}}
