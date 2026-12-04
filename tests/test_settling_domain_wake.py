"""The wake-front evidence behind the large domain's depth (add-settling-domain-check 7.3-7.5).

The committed ``wake_front_192.json`` holds #192's coarse wake-front series (built once from the
plotfiles on Z:). CI checks self-consistency only: no committed record anchors its Header hashes.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from mosquito_cfd.force_surrogate import settling_domain_figure as fig

REPO = Path(__file__).resolve().parents[1]
STUDY = REPO / "examples" / "settling_check_domain"
DATA = STUDY / "wake_front_192.json"
METRICS = STUDY / "wake_front_192_metrics.json"


# ----------------------------------------------------------------- synthetic data (7.3)


def _synthetic() -> dict:
    """Three runs whose front reaches depth d at t = d (beat t·f*); s35 never reaches 3.4375."""
    layers = list(fig.WAKE_192_LAYERS)
    runs = {}
    for config, f_star in fig.WAKE_192_RUNS.items():
        frames = []
        for i in range(161):
            t = i / (20 * f_star)
            reach = 3.0 if config == "s35_f085_p30" else 99.0
            q = [-10.0 if (t >= d and d <= reach) else 0.0 for d in layers]
            frames.append(
                {"step": i, "time": t, "header_sha256": "a" * 64, "q_foot": q}
            )
        runs[config] = {"frequency_fstar": f_star, "frames": frames}
    return {
        "source": "synthetic",
        "hinge": [4.0, 0.5, 4.0],
        "layers": layers,
        "runs": runs,
        "slices": {},
    }


def test_arrival_table_gives_time_beat_and_null():
    metrics = fig.wake_front_metrics(_synthetic())
    s55 = metrics["s55_f115_p30"]
    assert s55["0.9375"]["time"] == pytest.approx(
        22 / 23
    )  # the first frame at t >= 0.9375
    assert s55["0.9375"]["beat"] == pytest.approx(s55["0.9375"]["time"] * 1.15)
    assert metrics["s35_f085_p30"]["3.4375"] is None
    assert set(s55) == {"0.9375", "1.9375", "2.9375", "3.4375"}


def test_a_metrics_file_one_frame_off_is_named():
    data = _synthetic()
    metrics = {"arrivals": fig.wake_front_metrics(data)}
    assert fig.wake_front_problems(data, metrics) == []
    shifted = copy.deepcopy(metrics)
    hit = shifted["arrivals"]["s45_f100_p30"]["3.4375"]
    hit["time"] += 0.05
    problems = fig.wake_front_problems(data, shifted)
    assert (
        len(problems) == 1 and "s45_f100_p30" in problems[0] and "3.4375" in problems[0]
    )


def test_sidecars_hash_the_json_and_the_figure(tmp_path):
    data_path = tmp_path / "wake_front_192.json"
    fig.write_wake_front_data(_synthetic(), data_path)
    metrics = fig.write_wake_front_figure(data_path, tmp_path, git_commit="c" * 40)
    png = (tmp_path / "wake_front_192.png").read_bytes()
    assert metrics["figure_sha256"] == hashlib.sha256(png).hexdigest()
    assert metrics["inputs_sha256"] == {
        "wake_front_192.json": hashlib.sha256(data_path.read_bytes()).hexdigest()
    }
    on_disk = json.loads(
        (tmp_path / "wake_front_192_metrics.json").read_text(encoding="utf-8")
    )
    assert on_disk == metrics
    meta = json.loads(
        (tmp_path / "wake_front_192_run_metadata.json").read_text(encoding="utf-8")
    )
    assert meta["git_commit"] == "c" * 40 and meta["inputs"] == metrics["inputs_sha256"]


def test_rendering_reads_only_the_json(tmp_path, monkeypatch):
    import mosquito_cfd.field_surrogate.snapshot as snapshot

    monkeypatch.setattr(
        snapshot, "read_field_snapshot", lambda *a, **k: pytest.fail("read a plotfile")
    )
    data_path = tmp_path / "wake_front_192.json"
    fig.write_wake_front_data(_synthetic(), data_path)
    fig.write_wake_front_figure(data_path, tmp_path, git_commit="x")
    assert (tmp_path / "wake_front_192.png").stat().st_size > 0


def test_json_writer_is_lf_nan_free_and_refuses_a_missing_header_hash(tmp_path):
    data = _synthetic()
    path = tmp_path / "d.json"
    fig.write_wake_front_data(data, path)
    raw = path.read_bytes()
    assert b"\r" not in raw and b"NaN" not in raw
    data["runs"]["s45_f100_p30"]["frames"][3]["header_sha256"] = None
    with pytest.raises(ValueError, match="s45_f100_p30 step 3"):
        fig.write_wake_front_data(data, tmp_path / "e.json")
    data["runs"]["s45_f100_p30"]["frames"][3]["header_sha256"] = "a" * 64
    data["runs"]["s45_f100_p30"]["frames"][3]["q_foot"][0] = float("nan")
    with pytest.raises(ValueError):
        fig.write_wake_front_data(data, tmp_path / "f.json")


def test_building_the_data_from_plotfiles(tmp_path):
    for config in fig.WAKE_192_RUNS:
        for step in (0, 87, 174):
            plot = tmp_path / config / f"plt{step:05d}"
            plot.mkdir(parents=True)
            (plot / "Header").write_bytes(f"{config} {step}\n".encode())
    x = (np.arange(64) + 0.5) * 0.125
    y = (np.arange(32) + 0.5) * 0.125

    def reader(path, *, lo, hi, fields):
        return SimpleNamespace(
            arrays={"w": -np.ones((64, 32, 64))},
            x=x,
            y=y,
            z=x,
            time=int(Path(path).name[3:]) * 5e-4,
        )

    data = fig.build_wake_front_data(tmp_path, reader=reader)
    frames = data["runs"]["s55_f115_p30"]["frames"]
    assert [f["step"] for f in frames] == [0, 87, 174]
    assert (
        frames[1]["header_sha256"] == hashlib.sha256(b"s55_f115_p30 87\n").hexdigest()
    )
    assert len(frames[0]["q_foot"]) == 32
    assert frames[0]["q_foot"][0] == pytest.approx(-48 * 32 * 0.125**2)
    assert set(data["slices"]["beats"]) == {"1", "2", "3", "4"}
    (tmp_path / "s45_f100_p30" / "plt00087" / "Header").unlink()
    with pytest.raises(ValueError, match="no Header"):
        fig.build_wake_front_data(tmp_path, reader=reader)


# ----------------------------------------------------------------- the committed data (7.5)


@pytest.fixture(scope="module")
def committed():
    return json.loads(DATA.read_text(encoding="utf-8")), json.loads(
        METRICS.read_text(encoding="utf-8")
    )


def test_committed_json_recomputes_to_the_committed_metrics(committed):
    data, metrics = committed
    assert fig.wake_front_problems(data, metrics) == []
    assert (
        metrics["inputs_sha256"]["wake_front_192.json"]
        == hashlib.sha256(DATA.read_bytes()).hexdigest()
    )
    png = (STUDY / "wake_front_192.png").read_bytes()
    assert metrics["figure_sha256"] == hashlib.sha256(png).hexdigest()


def test_s55_reaches_the_near_wall_layer_at_t_2_61(committed):
    data, _ = committed
    arrivals = fig.wake_front_metrics(data)
    frame = 1 / (20 * 1.15)
    assert abs(arrivals["s55_f115_p30"]["3.4375"]["time"] - 2.61) <= frame
    assert arrivals["s35_f085_p30"]["3.4375"] is None


def test_committed_data_covers_every_frame(committed):
    data, _ = committed
    for config in fig.WAKE_192_RUNS:
        frames = data["runs"][config]["frames"]
        assert len(frames) == 161, config
        assert all(len(f["header_sha256"]) == 64 for f in frames)
