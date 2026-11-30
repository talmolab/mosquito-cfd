"""Settling figures (add-settled-beat-corpus tasks 5.4 and 13.0).

Every plotted number is recomputed from the datasets and checked against ``settling_report.json``
before any file is written. The synthetic settling directory below is built so that each case the
spec names actually occurs; ``test_fixture_exercises_each_case`` asserts that on the fixture
itself, so a fixture that drifted into another branch of the rule fails loudly.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless: no display on CI or in a Windows test run

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402
from matplotlib.colors import to_rgb  # noqa: E402

from mosquito_cfd.force_surrogate import settling_figure as sf  # noqa: E402
from mosquito_cfd.force_surrogate.constants import DT  # noqa: E402
from mosquito_cfd.force_surrogate.settling import (  # noqa: E402
    AT_FLOOR_FACTOR,
    FIRST_RATIO_BEAT,
    SETTLED_TOLERANCE,
    TARGETS,
    build_settling_report,
    settling_metrics,
)

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "make_settling_figure.py"
CONFIGS = ("s35_f085_p30", "s45_f100_p30", "s55_f115_p30")
PNGS = (
    "settling_figure",
    "settling_rule_figure",
    "settling_traces_coarse",
    "settling_traces_fine",
)
SPIKE = 10.0

# One run per (grid, configuration) slot. ``ratios`` are the step ratios s_b / s_{b-1} for
# b = 3 .. (last amplitude); the names are labels only (the colours key on them).
RUNS = {
    # f* = 0.85, last row a clamped short step carrying a spike; fast then slower decay, so
    # E_N > T_trunc(N) at N = 5.
    "coarse_s35_f085_p30": dict(
        f=0.85, stop=8 / 0.85, n=8, ratios=[0.3, 0.3, 0.3, 0.6, 0.6, 0.6], spike=True
    ),
    # Rising ratios: the cut run's bound exceeds the full run's estimate.
    "coarse_s45_f100_p30": dict(
        f=1.0, stop=8.0, n=8, ratios=[0.3, 0.3, 0.45, 0.6, 0.6, 0.6]
    ),
    # Steps that stop shrinking: rho >= 1 on the full run.
    "coarse_s55_f115_p30": dict(f=1.0, stop=8.0, n=8, ratios=[1.02] * 6),
    # f* = 0.85 with a trailing incomplete ninth beat.
    "fine_s35_f085_p30": dict(f=0.85, stop=8.3 / 0.85, n=8, ratios=[0.5] * 7),
    # Full run contracts; the cut at N = 5 (ratios 0.4, 0.8) has rho = 1.2.
    "fine_s45_f100_p30": dict(
        f=1.0, stop=8.0, n=8, ratios=[0.4, 0.4, 0.8, 0.5, 0.5, 0.5]
    ),
    # Six beats whose ratio beats are all noise (the AT_FLOOR bound).
    "fine_s55_f115_p30": dict(f=1.0, stop=6.0, n=6, ratios=[1e-5] * 4),
}


def _amplitudes(ratios: list[float]) -> list[float]:
    """Per-beat amplitudes whose successive differences have the given ratios."""
    amps = [0.06, 0.01]
    step = amps[1] - amps[0]
    for r in ratios:
        step *= r
        amps.append(amps[-1] + step)
    return amps


def _frame(name: str, spec: dict) -> pd.DataFrame:
    config = name.split("_", 1)[1]
    f = spec["f"]
    n_rows = round(spec["stop"] / DT)
    time = np.arange(n_rows) * DT
    x = time * f
    wingbeat = np.floor(x).astype(np.int64)
    phase = x - wingbeat
    amps = np.array(_amplitudes(spec["ratios"]))
    amp = amps[np.minimum(wingbeat, len(amps) - 1)]
    base = np.sin(2 * np.pi * phase) + 0.3 * np.cos(4 * np.pi * phase) + 0.2
    shape = np.cos(2 * np.pi * phase) + 0.5
    data = {
        "config_name": config,
        "time": time,
        "phase": phase,
        "wingbeat": wingbeat,
        "frequency_fstar": f,
    }
    for j, target in enumerate(TARGETS):
        values = (1.0 + 0.1 * j) * (base + amp * shape)
        if spec.get("spike"):
            values = values.copy()
            values[-1] += SPIKE
        data[target] = values
    return pd.DataFrame(data)


def _write_settling_dir(root: Path) -> Path:
    settling_dir = root / "settling_check"
    entries = []
    frames: dict[str, list[pd.DataFrame]] = {"coarse": [], "fine": []}
    for name, spec in RUNS.items():
        grid, config = name.split("_", 1)
        frames[grid].append(_frame(name, spec))
        entries.append(
            {
                "name": name,
                "grid": grid,
                "config": config,
                "stop_time": spec["stop"],
                "n_wingbeats": spec["n"],
            }
        )
    for grid, parts in frames.items():
        (settling_dir / grid).mkdir(parents=True)
        pd.concat(parts, ignore_index=True).to_parquet(
            settling_dir / grid / "dataset.parquet", index=False
        )
    (settling_dir / "settling_manifest.json").write_text(
        json.dumps({"runs": entries, "controls": []}, indent=2), encoding="utf-8"
    )
    report = build_settling_report(settling_dir, repo_root=REPO, git_commit="c" * 40)
    _write_report(settling_dir, report)
    return settling_dir


def _write_report(settling_dir: Path, report: dict) -> None:
    (settling_dir / "settling_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )


def _read_report(settling_dir: Path) -> dict:
    return json.loads(
        (settling_dir / "settling_report.json").read_text(encoding="utf-8")
    )


@pytest.fixture(scope="module")
def settling_dir(tmp_path_factory) -> Path:
    return _write_settling_dir(tmp_path_factory.mktemp("settling"))


@pytest.fixture(scope="module")
def prepared(settling_dir):
    return sf.prepare_figures(settling_dir)


@pytest.fixture
def copy_dir(settling_dir, tmp_path) -> Path:
    target = tmp_path / "settling_check"
    shutil.copytree(settling_dir, target)
    return target


def _run_frame(name: str) -> pd.DataFrame:
    return _frame(name, RUNS[name])


def _cut_metrics(name: str, n: int):
    """``settling_metrics`` on the run cut at its first ``n`` beats, as ``evaluate_run`` cuts it."""
    spec = RUNS[name]
    frame = _run_frame(name)
    if n == spec["n"]:
        return settling_metrics(
            frame,
            config_name=name,
            frequency_fstar=spec["f"],
            dt=DT,
            stop_time=spec["stop"],
        )
    return settling_metrics(
        frame[frame["wingbeat"] < n],
        config_name=name,
        frequency_fstar=spec["f"],
        dt=DT,
        stop_time=n / spec["f"],
    )


def _full_metrics(name: str):
    return _cut_metrics(name, RUNS[name]["n"])


def _driver(settling_dir: Path, out: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--settling-dir",
            str(settling_dir),
            "--out-dir",
            str(out),
            "--git-commit",
            "c" * 40,
            "--timestamp",
            "2026-11-30T12:00:00+00:00",
            *extra,
        ],
        capture_output=True,
        text=True,
    )


def _written(out: Path) -> list[str]:
    return sorted(p.name for p in out.glob("*")) if out.exists() else []


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------- the fixture


def test_fixture_exercises_each_case(settling_dir):
    report = _read_report(settling_dir)
    runs = report["runs"]
    assert set(runs) == set(RUNS)
    assert report["decision"]["action"] == "stop"

    # Rising ratios: the cut run's bound exceeds the full run's estimate somewhere.
    full = _full_metrics("coarse_s45_f100_p30")
    assert any(
        _cut_metrics("coarse_s45_f100_p30", n).targets[t].tail
        > 1.1 * full.targets[t].estimate[n]
        for n in range(5, 8)
        for t in TARGETS
    )
    # Fast then slower decay: the full run's estimate exceeds the cut run's bound somewhere.
    full = _full_metrics("coarse_s35_f085_p30")
    assert any(
        full.targets[t].estimate[n]
        > _cut_metrics("coarse_s35_f085_p30", n).targets[t].tail
        for n in range(5, 8)
        for t in TARGETS
    )
    # Not contracting on the full run, with every step well above the noise floor.
    for t in TARGETS:
        target = runs["coarse_s55_f115_p30"]["targets"][t]
        assert target["contracting"] is False
        assert target["rho"] >= 1.0
        assert min(target["steps"].values()) > 2 * target["noise_floor"]
    # Full run contracts, cut at N = 5 does not.
    assert runs["fine_s45_f100_p30"]["contracting"] is True
    assert not _cut_metrics("fine_s45_f100_p30", 5).targets["CF_z"].contracting
    # Six beats, every ratio beat skipped as noise.
    assert runs["fine_s55_f115_p30"]["b_last"] == 6
    for t in TARGETS:
        target = runs["fine_s55_f115_p30"]["targets"][t]
        assert target["skipped"] == [4, 5, 6]
        assert target["contracting"] is True
    # The trailing partial beat is not a beat.
    assert runs["fine_s35_f085_p30"]["b_last"] == 8
    assert runs["fine_s35_f085_p30"]["incomplete_beats"] == [9]


# --------------------------------------------------------------------------- rule figure


def test_rule_value_is_the_larger_of_the_two_bounds(prepared):
    rule = prepared.rule
    for name, spec in RUNS.items():
        full = _full_metrics(name)
        values = rule["runs"][name]["values"]
        for t in TARGETS:
            assert sorted(values[t], key=int) == [
                str(n) for n in range(5, spec["n"] + 1)
            ]
            for n in range(5, spec["n"] + 1):
                cut = _cut_metrics(name, n).targets[t]
                e_n = full.targets[t].estimate[n]
                expected = max(cut.tail, e_n)
                got = values[t][str(n)]
                if math.isfinite(expected):
                    assert got["v"] == pytest.approx(expected, rel=1e-12, abs=0)
                    assert got["reason"] is None
                else:
                    assert got["v"] is None
                    assert got["reason"]


def test_cut_run_is_not_a_shortcut_over_the_full_steps(prepared):
    from mosquito_cfd.force_surrogate.settling import tail_bound

    name = "coarse_s35_f085_p30"
    full = _full_metrics(name)
    for t in TARGETS:
        expected = _cut_metrics(name, 6).targets[t].tail
        got = prepared.rule["runs"][name]["values"][t]["6"]["t_trunc"]
        assert got == pytest.approx(expected, rel=1e-12, abs=0)
        shortcut = tail_bound(
            {b: s for b, s in full.targets[t].steps.items() if b <= 6},
            b_last=6,
            nu=full.targets[t].noise_floor,
        ).tail
        assert shortcut != pytest.approx(expected, rel=1e-12, abs=0)


def test_non_contraction_names_its_side_and_cause(prepared):
    values = prepared.rule["runs"]["coarse_s55_f115_p30"]["values"]
    for t in TARGETS:
        assert values[t]["8"]["v"] is None
        # At N = B the cut run is the full run: one side, not "both".
        assert (
            values[t]["8"]["reason"] == "not contracting (full run; full run: rho >= 1)"
        )
        # Below B, the cut run (ratios 1.02) and the full run both fail.
        assert values[t]["7"]["reason"].startswith("not contracting (both; cut run: ")
        assert "full run: rho >= 1" in values[t]["7"]["reason"]
    cut_only = prepared.rule["runs"]["fine_s45_f100_p30"]["values"]["CF_z"]
    assert cut_only["5"]["v"] is None
    assert cut_only["5"]["reason"] == "not contracting (cut run; cut run: rho >= 1)"
    assert cut_only["8"]["v"] is not None


def test_noise_floor_bound_is_a_point(prepared):
    name = "fine_s55_f115_p30"
    report_targets = prepared.inputs.report["runs"][name]["targets"]
    for t in TARGETS:
        v = prepared.rule["runs"][name]["values"][t]["6"]["v"]
        steps = report_targets[t]["steps"]
        expected_tail = AT_FLOOR_FACTOR * max(steps[str(b)] for b in (4, 5, 6))
        assert v == pytest.approx(expected_tail, rel=1e-12, abs=0)


def _rule_axes(prepared):
    fig = sf.render_rule(prepared.rule)
    return fig, [ax for ax in fig.axes if ax.get_title(loc="left") in TARGETS]


def test_rule_figure_draws_markers_tolerance_and_title(prepared):
    fig, axes = _rule_axes(prepared)
    try:
        assert len(axes) == len(TARGETS)
        for ax in axes:
            target = ax.get_title(loc="left")
            tolerance = [
                line
                for line in ax.get_lines()
                if np.allclose(np.asarray(line.get_ydata(), float), SETTLED_TOLERANCE)
            ]
            assert tolerance, f"{target}: no tolerance line"
            markers = [a for a in ax.get_lines() if a.get_gid() == "not-contracting"]
            n_markers = sum(len(a.get_xdata()) for a in markers)
            n_null = sum(
                1
                for run in prepared.rule["runs"].values()
                for v in run["values"][target].values()
                if v["v"] is None
            )
            assert n_markers == n_null
            top = ax.get_ylim()[1]
            for a in markers:
                assert np.allclose(np.asarray(a.get_ydata(), float), top)
        decision = prepared.inputs.report["decision"]
        title = fig._suptitle.get_text()
        for word in (
            decision["action"],
            decision["run"],
            str(decision["beat"]),
            decision["target"],
        ):
            assert word in title
        assert "first deciding run in manifest order" in title
        assert "N* = none" in title
        ylabel = fig._supylabel.get_text()
        assert "estimated bound" in ylabel and "not a measured change" in ylabel
        caption = " ".join(" ".join(t.get_text() for t in fig.texts).split())
        for needle in ("first N beats only", "plus their rise", "need not decrease"):
            assert needle in caption, needle
    finally:
        plt.close(fig)


def test_rule_markers_sit_at_the_null_n_values(prepared):
    fig, axes = _rule_axes(prepared)
    try:
        for ax in axes:
            target = ax.get_title(loc="left")
            drawn = sorted(
                round(float(x))
                for a in ax.get_lines()
                if a.get_gid() == "not-contracting"
                for x in a.get_xdata()
            )
            nulls = sorted(
                int(n)
                for run in prepared.rule["runs"].values()
                for n, v in run["values"][target].items()
                if v["v"] is None
            )
            assert drawn == nulls, target
    finally:
        plt.close(fig)


def test_noise_floor_bound_is_drawn_as_a_point(prepared):
    fig, axes = _rule_axes(prepared)
    try:
        for ax in axes:
            target = ax.get_title(loc="left")
            v = prepared.rule["runs"]["fine_s55_f115_p30"]["values"][target]["6"]["v"]
            points = [
                (float(x), float(y))
                for line in ax.get_lines()
                if line.get_label().startswith("s55_f115_p30 (fine)")
                for x, y in zip(line.get_xdata(), line.get_ydata(), strict=True)
            ]
            assert (6.0, pytest.approx(v, rel=1e-12)) in points, target
    finally:
        plt.close(fig)


def test_rule_figure_legend_names_each_runs_count(prepared):
    fig, _ = _rule_axes(prepared)
    try:
        labels = [t.get_text() for legend in fig.legends for t in legend.get_texts()]
        for run in prepared.rule["runs"].values():
            expected = "none" if run["n_star"] is None else str(run["n_star"])
            label = f"{run['config']} ({run['grid']})"
            assert any(s.startswith(label) and expected in s for s in labels), label
    finally:
        plt.close(fig)


# --------------------------------------------------------------------------- cross-checks


def _flip_pass(report: dict, run: str, n: str) -> None:
    report["runs"][run]["passes"][n] = not report["runs"][run]["passes"][n]


@pytest.mark.parametrize(
    "run",
    # passes[7] true (flipped to false) and false (flipped to true); asserted below.
    ["coarse_s45_f100_p30", "coarse_s55_f115_p30"],
)
def test_flipped_pass_stops_the_driver_and_writes_nothing(copy_dir, tmp_path, run):
    report = _read_report(copy_dir)
    _flip_pass(report, run, "7")
    _write_report(copy_dir, report)
    out = tmp_path / "out"
    proc = _driver(copy_dir, out)
    assert proc.returncode != 0
    assert run in proc.stderr and "N = 7" in proc.stderr
    assert _written(out) == []


def test_both_pass_directions_are_covered(settling_dir):
    runs = _read_report(settling_dir)["runs"]
    assert runs["coarse_s45_f100_p30"]["passes"]["7"] is True
    assert runs["coarse_s55_f115_p30"]["passes"]["7"] is False


def test_every_flipped_pass_names_run_and_n(copy_dir):
    report = _read_report(copy_dir)
    for n in report["runs"]["coarse_s45_f100_p30"]["passes"]:
        flipped = json.loads(json.dumps(report))
        _flip_pass(flipped, "coarse_s45_f100_p30", n)
        _write_report(copy_dir, flipped)
        with pytest.raises(ValueError, match=rf"coarse_s45_f100_p30.*N = {n}"):
            sf.prepare_figures(copy_dir)


def test_null_estimate_matches_only_an_infinite_recomputation(copy_dir):
    report = _read_report(copy_dir)
    null_run = report["runs"]["coarse_s55_f115_p30"]["targets"]["CF_x"]["estimate"]
    assert null_run["7"] is None
    null_run["7"] = 0.5
    _write_report(copy_dir, report)
    with pytest.raises(ValueError, match=r"coarse_s55_f115_p30.*N = 7"):
        sf.prepare_figures(copy_dir)

    report = _read_report(copy_dir)
    report["runs"]["coarse_s55_f115_p30"]["targets"]["CF_x"]["estimate"]["7"] = None
    finite = report["runs"]["fine_s45_f100_p30"]["targets"]["CF_x"]["estimate"]
    assert finite["7"] is not None
    finite["7"] = None
    _write_report(copy_dir, report)
    with pytest.raises(ValueError, match=r"fine_s45_f100_p30.*N = 7"):
        sf.prepare_figures(copy_dir)


def test_changed_estimate_is_caught(copy_dir):
    report = _read_report(copy_dir)
    estimate = report["runs"]["fine_s45_f100_p30"]["targets"]["CF_my"]["estimate"]
    estimate["6"] *= 1 + 1e-9
    _write_report(copy_dir, report)
    with pytest.raises(ValueError, match=r"fine_s45_f100_p30.*N = 6"):
        sf.prepare_figures(copy_dir)


@pytest.mark.parametrize("key", ["steps", "steps_max_abs"])
def test_changed_step_is_caught(copy_dir, key):
    report = _read_report(copy_dir)
    report["runs"]["fine_s35_f085_p30"]["targets"]["CF_z"][key]["5"] *= 1 + 1e-9
    _write_report(copy_dir, report)
    with pytest.raises(ValueError, match=r"fine_s35_f085_p30.*beat 5"):
        sf.prepare_figures(copy_dir)


def test_unmodified_report_with_non_contracting_runs_renders(settling_dir, tmp_path):
    out = tmp_path / "out"
    proc = _driver(settling_dir, out)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    expected = sorted(
        [f"{stem}.png" for stem in PNGS]
        + [f"{stem}_metrics.json" for stem in PNGS]
        + [f"{stem}_run_metadata.json" for stem in PNGS]
    )
    assert _written(out) == expected
    inputs = {
        "settling_report.json": _sha(settling_dir / "settling_report.json"),
        "settling_manifest.json": _sha(settling_dir / "settling_manifest.json"),
        "coarse/dataset.parquet": _sha(settling_dir / "coarse" / "dataset.parquet"),
        "fine/dataset.parquet": _sha(settling_dir / "fine" / "dataset.parquet"),
    }
    for stem in PNGS:
        meta = json.loads(
            (out / f"{stem}_run_metadata.json").read_text(encoding="utf-8")
        )
        assert meta["png_sha256"] == _sha(out / f"{stem}.png")
        assert meta["inputs_sha256"] == inputs
        assert set(meta["renderer_sha256"]) == {
            "scripts/make_settling_figure.py",
            "src/mosquito_cfd/force_surrogate/settling_figure.py",
            "src/mosquito_cfd/force_surrogate/settling.py",
        }
        for rel, sha in meta["renderer_sha256"].items():
            assert sha == _sha(REPO / rel)
        assert meta["git_commit"] == "c" * 40
        assert meta["timestamp"] == "2026-11-30T12:00:00+00:00"
        # Sidecars are strict JSON (no NaN / Infinity).
        json.loads(
            (out / f"{stem}_metrics.json").read_text(encoding="utf-8"),
            parse_constant=lambda c: pytest.fail(f"{stem}: non-strict JSON {c}"),
        )
        # LF on every platform, matching *.json eol=lf, so committed bytes equal written bytes.
        for suffix in ("_metrics.json", "_run_metadata.json"):
            assert b"\r" not in (out / f"{stem}{suffix}").read_bytes(), stem + suffix


def test_unknown_trace_target_is_refused(settling_dir, tmp_path):
    out = tmp_path / "out"
    proc = _driver(settling_dir, out, "--trace-targets", "CF_q")
    assert proc.returncode != 0
    assert "CF_q" in proc.stderr
    for target in TARGETS:
        assert target in proc.stderr
    assert _written(out) == []


def test_unknown_trace_target_is_refused_by_the_library(settling_dir):
    with pytest.raises(ValueError, match=r"CF_q.*CF_x.*CF_mz"):
        sf.prepare_figures(settling_dir, trace_targets=("CF_q",))


def _omit_fine_s35(settling_dir: Path) -> None:
    report = _read_report(settling_dir)
    del report["runs"]["fine_s35_f085_p30"]
    report["data_missing"] = ["fine_s35_f085_p30: no dataset rows"]
    # No run records in this fixture, so the builder's precedence keeps controls_incomplete.
    report["decision"] = (
        None  # build_settling_report decides only when no data is missing
    )
    _write_report(settling_dir, report)


def test_missing_run_is_omitted(copy_dir):
    _omit_fine_s35(copy_dir)
    prepared = sf.prepare_figures(copy_dir)
    for metrics in (prepared.step, prepared.rule, prepared.trace):
        assert metrics["omitted"] == ["fine_s35_f085_p30"]
    assert "fine_s35_f085_p30" not in prepared.rule["runs"]


def test_missing_run_through_the_driver_is_omitted_in_every_sidecar(copy_dir, tmp_path):
    _omit_fine_s35(copy_dir)
    out = tmp_path / "out"
    proc = _driver(copy_dir, out)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # A trace figure lists only its own grid's omitted runs; the others list every one.
    expected = {stem: ["fine_s35_f085_p30"] for stem in PNGS}
    expected["settling_traces_coarse"] = []
    for stem in PNGS:
        metrics = json.loads((out / f"{stem}_metrics.json").read_text(encoding="utf-8"))
        assert metrics["omitted"] == expected[stem], stem


def test_incomplete_status_is_stated_in_every_title(copy_dir):
    _omit_fine_s35(copy_dir)
    prepared = sf.prepare_figures(copy_dir)
    figs = {
        "step": sf.render(prepared.inputs.report, omitted=prepared.step["omitted"]),
        "rule": sf.render_rule(prepared.rule),
        **{g: sf.render_traces(prepared.trace, prepared.curves, g) for g in sf.GRIDS},
    }
    try:
        for key, fig in figs.items():
            title = fig._suptitle.get_text()
            assert "[report status: controls_incomplete]" in title, key
            # The omitted run is named in each figure that would have drawn it.
            assert ("fine_s35_f085_p30" in title) == (key != "coarse"), key
    finally:
        for fig in figs.values():
            plt.close(fig)


def test_report_passes_keys_must_match_the_data(copy_dir):
    report = _read_report(copy_dir)
    del report["runs"]["coarse_s45_f100_p30"]["passes"]["8"]
    _write_report(copy_dir, report)
    with pytest.raises(ValueError, match=r"coarse_s45_f100_p30.*evaluates N"):
        sf.prepare_figures(copy_dir)


def _set(path: tuple, value):
    def apply(report: dict) -> None:
        node = report
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value(node[path[-1]]) if callable(value) else value

    return apply


def _delete(path: tuple):
    def apply(report: dict) -> None:
        node = report
        for key in path[:-1]:
            node = node[key]
        del node[path[-1]]

    return apply


S45 = ("runs", "coarse_s45_f100_p30")

# Every report field a figure or sidecar copies is checked against the data, not trusted.
TAMPERS = {
    "step of a non-trace target": (
        _set((*S45, "targets", "CF_x", "steps", "6"), lambda v: v * 10),
        r"coarse_s45_f100_p30.*beat 6",
    ),
    "beat-2 step": (
        _set((*S45, "targets", "CF_z", "steps", "2"), lambda v: v * 10),
        r"coarse_s45_f100_p30.*beat 2",
    ),
    "noise floor": (
        _set((*S45, "targets", "CF_y", "noise_floor"), lambda v: v * 2),
        r"coarse_s45_f100_p30.*noise floor",
    ),
    "n_star": (
        _set((*S45, "n_star"), lambda v: 99 if v != 99 else 5),
        r"coarse_s45_f100_p30.*N\*",
    ),
    "b_last": (_set((*S45, "b_last"), 99), r"coarse_s45_f100_p30.*b_last"),
    "grid": (
        _set((*S45, "grid"), "fine"),
        r"coarse_s45_f100_p30: grid is 'fine' in the report",
    ),
    "config": (
        _set((*S45, "config"), "s35_f085_p30"),
        r"coarse_s45_f100_p30: config is 's35_f085_p30' in the report",
    ),
    "missing estimate key": (
        _delete(("runs", "coarse_s55_f115_p30", "targets", "CF_z", "estimate", "6")),
        r"coarse_s55_f115_p30.*N = 6",
    ),
    "decision": (_set(("decision", "run"), "bogus"), r"decision"),
    "noise floor null": (
        _set((*S45, "targets", "CF_y", "noise_floor"), None),
        r"coarse_s45_f100_p30: CF_y noise floor is None, not a number",
    ),
    "constant as text": (
        _set(("constants", "MAX_NOISE"), "0.0006"),
        r"constant MAX_NOISE is '0.0006', not a number",
    ),
    "missing passes": (
        _delete((*S45, "passes")),
        r"coarse_s45_f100_p30: the report has no passes",
    ),
    "unknown status": (_set(("status",), "totally_fine"), r"status 'totally_fine'"),
    # The status must be the one the report's own lists give, in the builder's precedence.
    "forged complete": (
        _set(("status",), "complete"),
        r"status 'complete'.*give 'controls_incomplete'",
    ),
    "forged complete over precedence": (
        lambda r: r.update(missing=[], failed=[], precedence=["x"], status="complete"),
        r"status 'complete'.*give 'precedence_failed'",
    ),
    "data_incomplete with nothing missing": (
        lambda r: r.update(missing=[], status="data_incomplete"),
        r"status 'data_incomplete'.*give 'complete'",
    ),
    "estimate as text": (
        _set(
            ("runs", "fine_s45_f100_p30", "targets", "CF_z", "estimate", "6"),
            lambda v: str(v),
        ),
        r"fine_s45_f100_p30 N = 6: CF_z estimate is '.*', not a number",
    ),
    "unknown data_missing entry": (
        _set(("data_missing",), ["bogus: no rows"]),
        r"data_missing entry 'bogus: no rows' names no manifest run",
    ),
    "constants": (
        _set(("constants", "SETTLED_TOLERANCE"), 0.02),
        r"SETTLED_TOLERANCE",
    ),
}


@pytest.mark.parametrize("case", sorted(TAMPERS))
def test_every_copied_report_field_is_checked(copy_dir, case):
    tamper, message = TAMPERS[case]
    report = _read_report(copy_dir)
    tamper(report)
    _write_report(copy_dir, report)
    with pytest.raises(ValueError, match=message):
        sf.prepare_figures(copy_dir)


def _edit_manifest(settling_dir: Path, edit) -> None:
    path = settling_dir / "settling_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    edit(manifest)
    path.write_text(json.dumps(manifest), encoding="utf-8")


def _entry(manifest: dict, name: str) -> dict:
    return next(e for e in manifest["runs"] if e["name"] == name)


@pytest.mark.parametrize(
    "edit, message",
    [
        (
            lambda m: m["runs"].remove(_entry(m, "fine_s45_f100_p30")),
            r"fine_s45_f100_p30.*not in the manifest",
        ),
        (
            lambda m: _entry(m, "fine_s45_f100_p30").pop("stop_time"),
            r"fine_s45_f100_p30.*stop_time",
        ),
        (
            lambda m: _entry(m, "fine_s45_f100_p30").update(config="s99_f100_p30"),
            r"fine_s45_f100_p30.*no rows",
        ),
    ],
    ids=["run not in manifest", "no stop_time", "no dataset rows"],
)
def test_inconsistent_inputs_name_the_run(copy_dir, edit, message):
    _edit_manifest(copy_dir, edit)
    with pytest.raises(ValueError, match=message):
        sf.prepare_figures(copy_dir)


def test_a_run_dropped_from_the_report_must_be_listed_as_missing(copy_dir):
    """A run can only leave the report as a ``data_missing`` run, and then no decision is made."""
    report = _read_report(copy_dir)
    del report["runs"]["coarse_s35_f085_p30"]
    _write_report(
        copy_dir, report
    )  # data_missing still [], decision still the 6-run one
    with pytest.raises(
        ValueError, match=r"coarse_s35_f085_p30.*not listed in data_missing"
    ):
        sf.prepare_figures(copy_dir)


def test_a_short_run_must_be_listed_as_missing(copy_dir):
    """Fewer complete beats than the manifest declares is data_missing, as in the report."""
    _edit_manifest(
        copy_dir, lambda m: _entry(m, "fine_s45_f100_p30").update(n_wingbeats=9)
    )
    with pytest.raises(
        ValueError, match=r"fine_s45_f100_p30.*declares 9.*data_missing"
    ):
        sf.prepare_figures(copy_dir)


def test_a_complete_status_with_a_missing_run_is_refused(copy_dir):
    _omit_fine_s35(copy_dir)
    report = _read_report(copy_dir)
    report["status"] = "complete"
    _write_report(copy_dir, report)
    with pytest.raises(ValueError, match=r"status 'complete'.*missing"):
        sf.prepare_figures(copy_dir)


def test_each_trace_sidecar_holds_only_its_grid(prepared):
    for grid in sf.GRIDS:
        sidecar = sf.trace_for_grid(prepared.trace, grid)
        assert sidecar["runs"], grid
        assert {run["grid"] for run in sidecar["runs"].values()} == {grid}
        assert sidecar["grid"] == grid


def test_two_runs_in_one_trace_row_are_refused(copy_dir):
    """A second run with the same grid and configuration would silently replace a row."""
    _edit_manifest(
        copy_dir,
        lambda m: m["runs"].append(
            dict(_entry(m, "fine_s45_f100_p30"), name="fine_s45_f100_p30_again")
        ),
    )
    report = _read_report(copy_dir)
    report["runs"]["fine_s45_f100_p30_again"] = report["runs"]["fine_s45_f100_p30"]
    _write_report(copy_dir, report)
    inputs = sf.load_inputs(copy_dir)
    with pytest.raises(
        ValueError, match="fine_s45_f100_p30.*both s45_f100_p30 on the fine"
    ):
        sf.trace_metrics(inputs, ("CF_z",))


def test_a_null_estimate_matches_infinity_only():
    assert sf._estimate_matches(None, math.inf)
    assert not sf._estimate_matches(None, math.nan)
    assert not sf._estimate_matches(None, 0.01)
    assert not sf._estimate_matches(0.01, math.inf)
    assert not sf._estimate_matches(0.01, math.nan)
    assert sf._estimate_matches(0.01, 0.01 * (1 + 1e-14))
    assert not sf._estimate_matches(0.01, 0.01 * (1 + 1e-9))


def test_repeated_trace_target_is_refused(settling_dir):
    with pytest.raises(ValueError, match="CF_z.*more than once"):
        sf.prepare_figures(settling_dir, trace_targets=("CF_z", "CF_z"))


def test_driver_survives_a_non_ascii_out_dir_on_a_cp1252_console(
    settling_dir, tmp_path
):
    out = tmp_path / "out_é_日本"
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--settling-dir",
            str(settling_dir),
            "--out-dir",
            str(out),
            "--git-commit",
            "c" * 40,
            "--timestamp",
            "2026-11-30T12:00:00+00:00",
        ],
        capture_output=True,
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
    )
    assert proc.returncode == 0, proc.stderr.decode("cp1252", "replace")
    assert len(_written(out)) == 3 * len(PNGS)


# --------------------------------------------------------------------------- trace figures


def test_step_waveform_reproduces_the_reported_step(prepared):
    report = prepared.inputs.report
    for name in RUNS:
        values = prepared.trace["runs"][name]["values"]
        b_last = report["runs"][name]["b_last"]
        for t in sf.DEFAULT_TRACE_TARGETS:
            steps = values[t]["steps"]
            assert sorted(steps, key=int) == [
                str(b) for b in range(FIRST_RATIO_BEAT - 1, b_last + 1)
            ]
            reported = report["runs"][name]["targets"][t]
            for b, got in steps.items():
                assert got["rms"] == pytest.approx(
                    reported["steps"][b], rel=1e-12, abs=0
                )
                assert got["max_abs"] == pytest.approx(
                    reported["steps_max_abs"][b], rel=1e-12, abs=0
                )
    curves = prepared.curves["fine_s35_f085_p30"]["CF_z"]
    assert max(curves["beats"]) == 8 and min(curves["beats"]) == 2


def test_clamped_spike_is_not_in_the_traces(prepared):
    curves = prepared.curves["coarse_s35_f085_p30"]["CF_z"]
    assert max(np.max(np.abs(v)) for _, v in curves["beats"].values()) < SPIKE / 2


def test_step_waveform_is_aligned_in_phase():
    a, r, w_inf = 0.05, 0.6, 0.2
    n_rows = round(8.0 / DT)
    time = np.arange(n_rows) * DT
    wingbeat = np.floor(time).astype(np.int64)
    phase = time - wingbeat
    frame = pd.DataFrame(
        {
            "config_name": "s45_f100_p30",
            "time": time,
            "phase": phase,
            "wingbeat": wingbeat,
            "frequency_fstar": 1.0,
            **{
                t: w_inf + a * r ** (wingbeat + 1) * np.sin(2 * np.pi * phase)
                for t in TARGETS
            },
        }
    )
    curves = sf.step_waveforms(frame, {"stop_time": 8.0}, ["CF_z"])["CF_z"]
    peak = curves["peak"]
    assert peak == pytest.approx(w_inf + a * r**8, rel=1e-12)
    for b in range(FIRST_RATIO_BEAT - 1, 9):
        ph, values = curves["steps"][b]
        i = int(np.argmin(np.abs(ph - 0.25)))
        assert ph[i] == pytest.approx(0.25, abs=1e-12)
        expected = a * r ** (b - 1) * (r - 1) / peak
        assert values[i] == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize("grid", ["coarse", "fine"])
def test_trace_figure_lines_colours_and_colourbar(prepared, grid):
    fig = sf.render_traces(prepared.trace, prepared.curves, grid)
    try:
        beat_axes = [
            ax
            for ax in fig.axes
            if any(
                (line.get_gid() or "").startswith("beat-") for line in ax.get_lines()
            )
        ]
        assert len(beat_axes) == len(CONFIGS) * 2 * len(sf.DEFAULT_TRACE_TARGETS)
        b_by_config = {
            run["config"]: run["b_last"]
            for run in prepared.trace["runs"].values()
            if run["grid"] == grid
        }
        colour_of_beat: dict[int, tuple] = {}
        for ax in beat_axes:
            lines = [
                ln for ln in ax.get_lines() if (ln.get_gid() or "").startswith("beat-")
            ]
            beats = [int(ln.get_gid().split("-")[1]) for ln in lines]
            b_last = b_by_config[ax.get_label()]
            if ax.get_gid() == "force":
                assert sorted(beats) == list(range(2, b_last + 1))
            else:
                assert ax.get_gid() == "step"
                assert sorted(beats) == list(range(FIRST_RATIO_BEAT - 1, b_last + 1))
            ordered = sorted(lines, key=lambda ln: int(ln.get_gid().split("-")[1]))
            lum = [sum(to_rgb(ln.get_color())) for ln in ordered]
            assert lum == sorted(lum, reverse=True), "beats must go light to dark"
            for ln in lines:
                b = int(ln.get_gid().split("-")[1])
                rgb = to_rgb(ln.get_color())
                # One colour per beat across every run, so the colour bar reads for all.
                assert colour_of_beat.setdefault(b, rgb) == pytest.approx(rgb), b
        bars = [ax for ax in fig.axes if ax.get_label() == "<colorbar>"]
        assert len(bars) == 1
        colourbar = bars[0]._colorbar  # the Colorbar that owns this axes
        for b, rgb in colour_of_beat.items():
            bar_rgb = to_rgb(colourbar.cmap(colourbar.norm(b)))
            assert bar_rgb == pytest.approx(rgb), (
                f"beat {b}: line and colour bar differ"
            )
        caption = " ".join(t.get_text() for t in fig.texts)
        assert "beat 1" in caption.lower() and "left out" in caption
        assert "P is" in caption
        # The caption states the rule (ratios, rho, the noise floor), not a reading of shapes.
        flat = " ".join(caption.split())
        for needle in ("last three step ratios", "rho = largest r", "noise floor"):
            assert needle in flat, needle
        assert "shape" not in flat
        # The start-up factor is measured, not a fixed claim: the largest |beat 1| / P drawn.
        worst = max(
            run["values"][t]["beat1_peak_over_p"]
            for run in prepared.trace["runs"].values()
            if run["grid"] == grid
            for t in prepared.trace["targets"]
        )
        assert f"up to {worst:.1f} times P" in caption
    finally:
        plt.close(fig)


def test_trace_targets_change_panels_and_sidecar(settling_dir):
    prepared = sf.prepare_figures(settling_dir, trace_targets=("CF_x",))
    for run in prepared.trace["runs"].values():
        assert list(run["values"]) == ["CF_x"]
    assert prepared.trace["targets"] == ["CF_x"]


# --------------------------------------------------------------------------- step figure


def test_step_figure_draws_no_tolerance_and_names_the_rule_figure(prepared):
    fig = sf.render(prepared.inputs.report, omitted=prepared.step["omitted"])
    try:
        for ax in fig.axes:
            for line in ax.get_lines():
                y = np.asarray(line.get_ydata(), float)
                assert not np.allclose(y, SETTLED_TOLERANCE), "tolerance line drawn"
            for coll in ax.collections:
                for path in coll.get_paths():
                    ys = path.vertices[:, 1]
                    assert not np.allclose(ys, SETTLED_TOLERANCE), (
                        "tolerance band drawn"
                    )
            for patch in ax.patches:  # an axhspan band is a Rectangle patch
                ys = patch.get_path().transformed(patch.get_patch_transform()).vertices
                assert not np.any(np.isclose(ys[:, 1], SETTLED_TOLERANCE)), (
                    "tolerance band drawn"
                )
        title = fig._suptitle.get_text()
        assert "inputs" in title
        assert "settling_rule_figure.png" in title
    finally:
        plt.close(fig)


def test_step_metrics_carry_every_plotted_number(prepared):
    report = prepared.inputs.report
    metrics = prepared.step
    assert metrics["tolerance"] == SETTLED_TOLERANCE
    for name, run in report["runs"].items():
        for target in TARGETS:
            series = metrics["series"][name][target]
            assert series["steps"] == run["targets"][target]["steps"]
            assert series["noise_floor"] == run["targets"][target]["noise_floor"]


def test_colours_follow_the_configuration_in_fixed_order():
    assert list(sf.CONFIG_COLORS) == list(CONFIGS)
    assert list(sf.CONFIG_COLORS.values()) == ["#2a78d6", "#eb6834", "#1baf7a"]


def test_unknown_configuration_is_rejected(prepared):
    report = json.loads(json.dumps(prepared.inputs.report))
    report["runs"]["fine_other"] = dict(
        report["runs"]["fine_s35_f085_p30"], config="other"
    )
    with pytest.raises(ValueError, match="other"):
        sf.figure_metrics(report)
