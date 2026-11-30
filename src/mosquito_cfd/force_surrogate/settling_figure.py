"""Settling figures (OpenSpec change add-settled-beat-corpus, tasks 5.4 and 13.0).

Four figures, specified by the force-surrogate requirements "The settling figure driver
cross-checks the report before writing", "The rule figure plots the value the rule compares with
the tolerance", "The trace figures show each beat and each beat-to-beat change" and "The step
figure does not compare steps with the tolerance":

- the step figure: ``s_b`` per beat, the rule's inputs;
- the rule figure: ``v(N) = max(T_trunc(N), E_N)``, the value the rule compares with the
  tolerance;
- one trace figure per grid: each beat's forces and each beat-to-beat change.

:func:`prepare_figures` recomputes every plotted number and every report field a figure copies
(steps, noise floors, estimates, passes, ``N*``, ``B``, grid, configuration, constants and the
decision) from the datasets with ``settling.py`` as committed, including its private
``_split_beats`` (whose bytes the run records pin). It raises :class:`ValueError` on any mismatch
before anything is drawn or written. Reported only: nothing here enters the decision.
"""

from __future__ import annotations

import io
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from mosquito_cfd.force_surrogate import settling
from mosquito_cfd.force_surrogate.constants import DT
from mosquito_cfd.force_surrogate.settling import (
    FIRST_RATIO_BEAT,
    MIN_BEATS,
    PREREGISTERED_NAMES,
    SETTLED_TOLERANCE,
    TARGETS,
    TargetSettling,
    _split_beats,
    decide_beat_count,
    drop_clamped_rows,
    evaluate_run,
    settling_metrics,
)

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

# Categorical slots 1-3 of the reference palette, validated on the light surface (worst adjacent
# CVD Delta E 9.2; aqua is below 3:1 contrast, so the legend and the metrics sidecar carry
# identity as well as colour).
CONFIG_COLORS = {
    "s35_f085_p30": "#2a78d6",
    "s45_f100_p30": "#eb6834",
    "s55_f115_p30": "#1baf7a",
}
GRID_STYLES = {"fine": "-", "coarse": "--"}
GRIDS = ("coarse", "fine")
SURFACE = "#fcfcfb"
INK = "#2b2b29"
MUTED = "#6b6a64"
TOLERANCE_GREY = "#8a8983"
GRIDLINE = "#e4e3df"
SPINE = "#c9c8c2"
# Single-hue sequential ramp (blue), light (early beats) to dark (late beats).
BEAT_RAMP = ("#b7d3f2", "#1f4f8c")
DEFAULT_TRACE_TARGETS: tuple[str, ...] = ("CF_z", "CF_my")
REL = 1e-12
NOT_CONTRACTING_GID = "not-contracting"
# The statuses build_settling_report writes.
REPORT_STATUSES = (
    "controls_incomplete",
    "control_failed",
    "precedence_failed",
    "data_incomplete",
    "complete",
)
# Horizontal spacing (in units of N) between runs' not-contracting markers at one N.
MARKER_SPREAD = 0.07
# Rule-figure y range: the smallest finite v over this, the largest times this (the top is where
# the not-contracting markers sit).
YLIM_PAD_LOW = 3.0
YLIM_PAD_HIGH = 6.0


@dataclass(frozen=True)
class SettlingInputs:
    """What the driver reads from ``--settling-dir``."""

    report: dict[str, Any]
    entries: dict[str, dict[str, Any]]
    frames: dict[str, pd.DataFrame]
    omitted: list[str]
    inputs_sha256: dict[str, str]
    omitted_grids: dict[str, str]


@dataclass(frozen=True)
class PreparedFigures:
    """Every checked number the four figures plot, plus the waveforms the traces draw."""

    inputs: SettlingInputs
    step: dict[str, Any]
    rule: dict[str, Any]
    trace: dict[str, Any]
    curves: dict[str, dict[str, Any]]


# --------------------------------------------------------------------------- inputs


def _read_hashed(settling_dir: Path, rel: str, hashes: dict[str, str]) -> bytes:
    """Read one input once, record its SHA-256 under ``rel``, and return the bytes parsed."""
    path = settling_dir / rel
    if not path.is_file():
        raise ValueError(f"settling figures: {path} does not exist")
    blob = path.read_bytes()
    hashes[rel] = sha256(blob).hexdigest()
    return blob


def load_inputs(settling_dir: Path | str) -> SettlingInputs:
    """Read the report, the manifest and each grid's dataset, and hash exactly the bytes parsed.

    Args:
        settling_dir: The settling directory (``examples/settling_check``).

    Raises:
        ValueError: If a file is missing, a report run is not in the manifest, a manifest entry
            lacks ``stop_time``, or a run's configuration has no dataset rows.
    """
    settling_dir = Path(settling_dir)
    hashes: dict[str, str] = {}
    report = json.loads(_read_hashed(settling_dir, "settling_report.json", hashes))
    manifest = json.loads(_read_hashed(settling_dir, "settling_manifest.json", hashes))
    manifest_runs = {e["name"]: e for e in manifest.get("runs", [])}
    stray = [name for name in report.get("runs", {}) if name not in manifest_runs]
    if stray:
        raise ValueError(
            f"settling figures: {', '.join(stray)}: in the report but not in the manifest"
        )
    datasets: dict[str, pd.DataFrame] = {}
    entries: dict[str, dict[str, Any]] = {}
    frames: dict[str, pd.DataFrame] = {}
    omitted: list[str] = []
    omitted_grids: dict[str, str] = {}
    for name, entry in manifest_runs.items():
        if name not in report.get("runs", {}):
            omitted.append(name)
            omitted_grids[name] = entry["grid"]
            continue
        if "stop_time" not in entry:
            raise ValueError(
                f"settling figures: {name}: the manifest entry has no stop_time"
            )
        grid = entry["grid"]
        if grid not in datasets:
            rel = f"{grid}/dataset.parquet"
            datasets[grid] = pd.read_parquet(
                io.BytesIO(_read_hashed(settling_dir, rel, hashes))
            )
        data = datasets[grid]
        frame = data[data["config_name"] == entry["config"]]
        if frame.empty:
            raise ValueError(
                f"settling figures: {name}: no rows for config {entry['config']!r} in "
                f"{grid}/dataset.parquet"
            )
        entries[name] = entry
        frames[name] = frame
    return SettlingInputs(report, entries, frames, omitted, hashes, omitted_grids)


def _estimate_matches(reported: float | None, recomputed: float) -> bool:
    """A ``null`` estimate matches only an infinite recomputation; a number matches to ``REL``."""
    if reported is None:
        return math.isinf(recomputed)
    return math.isfinite(recomputed) and _close(recomputed, float(reported))


def check_report(inputs: SettlingInputs) -> None:
    """Check every report field a figure copies against the data and ``settling.py``.

    Recomputes each run with :func:`settling.evaluate_run` and the decision with
    :func:`settling.decide_beat_count`, exactly as ``build_settling_report`` does.

    Raises:
        ValueError: Naming the constant, the decision, or the run and the field (and the beat)
            that disagree.
    """
    report = inputs.report
    constants = report.get("constants", {})
    for constant in PREREGISTERED_NAMES:
        want = float(getattr(settling, constant))
        got = _number(constants.get(constant), f"constant {constant}")
        if got != want:
            raise ValueError(
                f"settling figures: constant {constant} is {got} in the report, {want} in "
                "settling.py"
            )
    status = report.get("status")
    if status not in REPORT_STATUSES:
        raise ValueError(
            f"settling figures: report status {status!r} is not one of {REPORT_STATUSES}"
        )
    for key in ("missing", "failed", "precedence", "data_missing"):
        if not isinstance(report.get(key, []), list):
            raise ValueError(f"settling figures: the report's {key} is not a list")
    # The status build_settling_report derives from its own lists, in its precedence.
    implied = next(
        (
            s
            for s, key in (
                ("controls_incomplete", "missing"),
                ("control_failed", "failed"),
                ("precedence_failed", "precedence"),
                ("data_incomplete", "data_missing"),
            )
            if report.get(key)
        ),
        "complete",
    )
    if status != implied:
        raise ValueError(
            f"settling figures: report status {status!r}, but its missing, failed, "
            f"precedence and data_missing lists give {implied!r}"
        )
    # build_settling_report lists a run in data_missing (as "<name>: <cause>") when it has no
    # rows, too few beats or a dataset from another CSV, and then makes no decision.
    data_missing = report.get("data_missing") or []
    known = set(inputs.entries) | set(inputs.omitted)
    listed: set[str] = set()
    for item in data_missing:
        run_name = str(item).split(":", 1)[0]
        if run_name not in known:
            raise ValueError(
                f"settling figures: data_missing entry {item!r} names no manifest run"
            )
        listed.add(run_name)
    for name in inputs.omitted:
        if name not in listed:
            raise ValueError(
                f"settling figures: {name}: absent from the report's runs but not listed in "
                "data_missing"
            )
    verdicts = []
    for name, entry in inputs.entries.items():
        run = report["runs"][name]
        for key in ("grid", "config", "b_last", "n_star", "passes", "targets"):
            if key not in run:
                raise ValueError(f"settling figures: {name}: the report has no {key}")
        for t in TARGETS:
            for key in ("noise_floor", "steps", "steps_max_abs", "estimate"):
                if key not in run["targets"].get(t, {}):
                    raise ValueError(
                        f"settling figures: {name}: the report has no {t} {key}"
                    )
        for key in ("grid", "config"):
            if run.get(key) != entry[key]:
                raise ValueError(
                    f"settling figures: {name}: {key} is {run.get(key)!r} in the report, "
                    f"{entry[key]!r} in the manifest"
                )
        frame = inputs.frames[name]
        verdict = evaluate_run(
            name,
            frame,
            frequency_fstar=float(frame["frequency_fstar"].iloc[0]),
            dt=DT,
            stop_time=float(entry["stop_time"]),
        )
        verdicts.append(verdict)
        full = verdict.settling
        declared = entry.get("n_wingbeats")
        if declared is None:
            raise ValueError(
                f"settling figures: {name}: the manifest entry has no n_wingbeats"
            )
        if full.b_last != int(declared) and name not in listed:
            raise ValueError(
                f"settling figures: {name}: {full.b_last} complete beats, the manifest "
                f"declares {declared}, but the report does not list it in data_missing"
            )
        if run.get("b_last") != full.b_last:
            raise ValueError(
                f"settling figures: {name}: b_last is {run.get('b_last')!r} in the report, "
                f"{full.b_last} in the data"
            )
        if run.get("n_star") != verdict.n_star:
            raise ValueError(
                f"settling figures: {name}: N* is {run.get('n_star')} in the report, "
                f"{verdict.n_star} recomputed"
            )
        for t in TARGETS:
            reported, target = run["targets"][t], full.targets[t]
            floor = _number(reported["noise_floor"], f"{name}: {t} noise floor")
            if not _close(target.noise_floor, floor):
                raise ValueError(
                    f"settling figures: {name}: {t} noise floor is {reported['noise_floor']} "
                    f"in the report, {target.noise_floor!r} recomputed"
                )
            for key, values in (
                ("steps", target.steps),
                ("steps_max_abs", target.steps_max_abs),
            ):
                if sorted(reported[key], key=int) != [str(b) for b in sorted(values)]:
                    raise ValueError(
                        f"settling figures: {name}: {t} {key} has beats "
                        f"{sorted(reported[key], key=int)}, the data give {sorted(values)}"
                    )
                for b, value in values.items():
                    want = reported[key][str(b)]
                    if not isinstance(want, int | float) or not _close(
                        value, float(want)
                    ):
                        raise ValueError(
                            f"settling figures: {name} beat {b}: {t} {key} is {want} in the "
                            f"report, {value!r} recomputed"
                        )
    expected = None
    if verdicts and not data_missing:
        d = decide_beat_count(verdicts)
        expected = {
            "action": d.action,
            "n_star": d.n_star,
            "run": d.run,
            "beat": d.beat,
            "target": d.target,
            "reason": d.reason,
        }
    if report.get("decision") != expected:
        raise ValueError(
            f"settling figures: the report's decision {report.get('decision')} differs from "
            f"the recomputed decision {expected}"
        )


def _number(value: object, where: str) -> float:
    """``value`` as a float, or a ``ValueError`` naming ``where`` (``None``, text, bools fail)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"settling figures: {where} is {value!r}, not a number")
    return float(value)


def _close(got: float, want: float) -> bool:
    return math.isclose(got, want, rel_tol=REL, abs_tol=0.0)


# --------------------------------------------------------------------------- step figure


def figure_metrics(
    report: dict[str, Any], omitted: Sequence[str] = ()
) -> dict[str, Any]:
    """Every number the step figure plots, keyed by run and target.

    Raises:
        ValueError: If a run's configuration or grid has no assigned colour or line style.
    """
    series: dict[str, dict[str, Any]] = {}
    for name, run in sorted(report["runs"].items()):
        _check_style(run)
        series[name] = {
            target: {
                "steps": dict(run["targets"][target]["steps"]),
                "noise_floor": run["targets"][target]["noise_floor"],
            }
            for target in TARGETS
        }
    return {
        "tolerance": report["constants"]["SETTLED_TOLERANCE"],
        "decision": report.get("decision"),
        "status": report.get("status"),
        "omitted": list(omitted),
        "series": series,
    }


def _check_style(run: Mapping[str, Any]) -> None:
    if run["config"] not in CONFIG_COLORS:
        raise ValueError(
            f"settling figure: no colour for configuration {run['config']!r}"
        )
    if run["grid"] not in GRID_STYLES:
        raise ValueError(f"settling figure: no line style for grid {run['grid']!r}")


def _legend_order(runs: Mapping[str, Any]) -> list[tuple[str, Any]]:
    """Runs ordered by configuration (fixed colour order), then fine before coarse."""
    config_rank = {c: i for i, c in enumerate(CONFIG_COLORS)}
    grid_rank = {g: i for i, g in enumerate(GRID_STYLES)}
    return sorted(
        runs.items(),
        key=lambda item: (config_rank[item[1]["config"]], grid_rank[item[1]["grid"]]),
    )


# --------------------------------------------------------------------------- rule figure


def _reason(
    cut_ok: bool, full_ok: bool, cut: TargetSettling, full: TargetSettling
) -> str | None:
    """Which side is not contracting, and why (``rho >= 1`` or growth from the noise floor)."""
    if cut_ok and full_ok:
        return None
    sides = []
    for label, ok, target in (("cut run", cut_ok, cut), ("full run", full_ok, full)):
        if not ok:
            cause = "growth from the noise floor" if target.rho is None else "rho >= 1"
            sides.append(f"{label}: {cause}")
    side = "both" if len(sides) == 2 else sides[0].split(":")[0]
    return f"not contracting ({side}; " + "; ".join(sides) + ")"


def rule_values(frame: pd.DataFrame, entry: Mapping[str, Any]) -> dict[str, Any]:
    """``T_trunc(N)``, ``E_N`` and ``v(N)`` for one run, cut exactly as ``evaluate_run`` cuts it.

    Args:
        frame: One run's dataset rows.
        entry: Its settling-manifest entry (``name``, ``stop_time``).

    Returns:
        ``{"values": {target: {N: {"v", "t_trunc", "e_n", "reason"}}}}`` with infinite values
        as ``math.inf`` (the sidecar writes them as ``None``).
    """
    name = entry["name"]
    f_star = float(frame["frequency_fstar"].iloc[0])
    full = settling_metrics(
        frame,
        config_name=name,
        frequency_fstar=f_star,
        dt=DT,
        stop_time=float(entry["stop_time"]),
    )
    values: dict[str, dict[int, dict[str, Any]]] = {t: {} for t in TARGETS}
    for n in range(MIN_BEATS, full.b_last + 1):
        if n == full.b_last:
            cut = full
        else:
            cut = settling_metrics(
                frame[frame["wingbeat"] < n],
                config_name=name,
                frequency_fstar=f_star,
                dt=DT,
                stop_time=n / f_star,
            )
        for t in TARGETS:
            c, g = cut.targets[t], full.targets[t]
            e_n = g.estimate[n]
            v = max(c.tail, e_n)
            values[t][n] = {
                "v": v,
                "t_trunc": c.tail,
                "e_n": e_n,
                # At N = B the cut run is the full run: name one side, not "both".
                "reason": _reason(
                    c.contracting or n == full.b_last, g.contracting, c, g
                ),
            }
    return {"values": values}


def _json_number(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def rule_metrics(inputs: SettlingInputs) -> dict[str, Any]:
    """Every number the rule figure plots, checked against the report.

    Raises:
        ValueError: If a recomputed ``E_N`` differs from the report's ``estimate`` (a ``null``
            matches only an infinite value), or ``v(N) <= SETTLED_TOLERANCE`` for every target
            disagrees with the report's ``passes[N]``; the message names the run and ``N``.
    """
    report = inputs.report
    runs: dict[str, Any] = {}
    for name, run in report["runs"].items():
        _check_style(run)
        computed = rule_values(inputs.frames[name], inputs.entries[name])
        values = computed["values"]
        passes = run["passes"]
        if sorted(passes, key=int) != [str(n) for n in sorted(values[TARGETS[0]])]:
            raise ValueError(
                f"settling figures: {name}: the report evaluates N = "
                f"{sorted(passes, key=int)}, the data give {sorted(values[TARGETS[0]])}"
            )
        for n_key, reported_pass in passes.items():
            n = int(n_key)
            for t in TARGETS:
                e_n = values[t][n]["e_n"]
                estimates = run["targets"][t]["estimate"]
                if n_key not in estimates:
                    raise ValueError(
                        f"settling figures: {name} N = {n}: {t} has no estimate in the report"
                    )
                reported = estimates[n_key]
                if reported is not None:
                    reported = _number(reported, f"{name} N = {n}: {t} estimate")
                if not _estimate_matches(reported, e_n):
                    raise ValueError(
                        f"settling figures: {name} N = {n}: {t} estimate is {reported} in "
                        f"the report, {e_n!r} recomputed"
                    )
            passed = all(values[t][n]["v"] <= SETTLED_TOLERANCE for t in TARGETS)
            if passed != reported_pass:
                raise ValueError(
                    f"settling figures: {name} N = {n}: the report says pass = "
                    f"{reported_pass}, the plotted values give {passed}"
                )
        runs[name] = {
            "grid": run["grid"],
            "config": run["config"],
            "n_star": run["n_star"],
            "values": {
                t: {
                    str(n): {
                        "v": _json_number(item["v"]),
                        "t_trunc": _json_number(item["t_trunc"]),
                        "e_n": _json_number(item["e_n"]),
                        "reason": item["reason"],
                    }
                    for n, item in sorted(values[t].items())
                }
                for t in TARGETS
            },
        }
    return {
        "tolerance": SETTLED_TOLERANCE,
        "decision": report.get("decision"),
        "status": report.get("status"),
        "omitted": list(inputs.omitted),
        "runs": runs,
    }


# --------------------------------------------------------------------------- trace figures


def step_waveforms(
    frame: pd.DataFrame, entry: Mapping[str, Any], targets: Sequence[str]
) -> dict[str, dict[str, Any]]:
    """Each beat's forces and each beat-to-beat change, from the beats ``settling_metrics`` uses.

    Beats come from ``_split_beats`` after ``drop_clamped_rows`` with the manifest's
    ``stop_time`` and ``DT``; the step waveform of beat ``b`` is beat ``b`` minus beat ``b - 1``
    periodically interpolated at beat ``b``'s phases (``_dist``'s interpolation), over ``P``, the
    peak of ``|w_B|``.

    Returns:
        ``{target: {"peak": P, "b_last": B, "beat1_peak": max |w_1|, "beats": {b: (phase,
        w_b)}, "steps": {b: (phase, (w_b - L_{b-1}) / P)}}}`` with beats ``2 .. B`` and steps
        ``FIRST_RATIO_BEAT - 1 .. B``.
    """
    name = entry.get("name", "run")
    f_star = float(frame["frequency_fstar"].iloc[0])
    kept = drop_clamped_rows(frame, stop_time=float(entry["stop_time"]), dt=DT)
    beats, _ = _split_beats(kept, name, f_star, DT)
    b_last = len(beats)
    out: dict[str, dict[str, Any]] = {}
    for target in targets:
        last = beats[-1][target].to_numpy(dtype=float)
        peak = float(np.max(np.abs(last)))
        curves: dict[str, Any] = {
            "peak": peak,
            "b_last": b_last,
            "beat1_peak": float(np.max(np.abs(beats[0][target].to_numpy(dtype=float)))),
            "beats": {},
            "steps": {},
        }
        for b in range(2, b_last + 1):
            beat = beats[b - 1]
            curves["beats"][b] = (
                beat["phase"].to_numpy(dtype=float),
                beat[target].to_numpy(dtype=float),
            )
        for b in range(FIRST_RATIO_BEAT - 1, b_last + 1):
            a, c = beats[b - 1], beats[b - 2]
            phase_a = a["phase"].to_numpy(dtype=float)
            interp = np.interp(
                phase_a,
                c["phase"].to_numpy(dtype=float),
                c[target].to_numpy(dtype=float),
                period=1.0,
            )
            diff = a[target].to_numpy(dtype=float) - interp
            curves["steps"][b] = (phase_a, diff / peak)
        out[target] = curves
    return out


def trace_metrics(
    inputs: SettlingInputs, targets: Sequence[str]
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """The trace sidecar and the waveforms, each step's RMS and max-abs checked against the report.

    Raises:
        ValueError: If a step waveform's RMS or max-abs differs from the report's ``steps[b]``
            or ``steps_max_abs[b]`` by more than ``rel = 1e-12``; the message names the run and
            the beat.
    """
    report = inputs.report
    runs: dict[str, Any] = {}
    curves: dict[str, dict[str, Any]] = {}
    seen: dict[tuple[str, str], str] = {}
    for name, run in report["runs"].items():
        _check_style(run)
        slot = (run["grid"], run["config"])
        if slot in seen:
            raise ValueError(
                f"settling figures: {name} and {seen[slot]} are both {slot[1]} on the "
                f"{slot[0]} grid; a trace figure has one row per configuration"
            )
        seen[slot] = name
        waves = step_waveforms(inputs.frames[name], inputs.entries[name], targets)
        curves[name] = waves
        values: dict[str, Any] = {}
        for t in targets:
            reported = run["targets"][t]
            steps: dict[str, Any] = {}
            for b, (_, d) in sorted(waves[t]["steps"].items()):
                rms = float(np.sqrt(np.mean(d**2)))
                max_abs = float(np.max(np.abs(d)))
                for label, got, key in (
                    ("RMS", rms, "steps"),
                    ("max-abs", max_abs, "steps_max_abs"),
                ):
                    want = _number(
                        reported[key].get(str(b)), f"{name} beat {b}: {t} step {label}"
                    )
                    if not _close(got, want):
                        raise ValueError(
                            f"settling figures: {name} beat {b}: {t} step {label} is {want} "
                            f"in the report, {got!r} recomputed"
                        )
                steps[str(b)] = {"rms": rms, "max_abs": max_abs}
            values[t] = {
                "peak": waves[t]["peak"],
                "beat1_peak_over_p": waves[t]["beat1_peak"] / waves[t]["peak"],
                "steps": steps,
            }
        runs[name] = {
            "grid": run["grid"],
            "config": run["config"],
            "b_last": run["b_last"],
            "values": values,
        }
    sidecar = {
        "targets": list(targets),
        "status": report.get("status"),
        "omitted": list(inputs.omitted),
        "omitted_grids": dict(inputs.omitted_grids),
        "runs": runs,
    }
    return sidecar, curves


def trace_for_grid(trace: dict[str, Any], grid: str) -> dict[str, Any]:
    """The trace sidecar of one grid's figure: only the runs that figure draws."""
    return {
        **trace,
        "grid": grid,
        "runs": {n: r for n, r in trace["runs"].items() if r["grid"] == grid},
        "omitted": [
            n for n in trace["omitted"] if trace.get("omitted_grids", {}).get(n) == grid
        ],
    }


# --------------------------------------------------------------------------- all checks


def prepare_figures(
    settling_dir: Path | str, trace_targets: Sequence[str] = DEFAULT_TRACE_TARGETS
) -> PreparedFigures:
    """Load the inputs and run every cross-check; nothing is drawn or written.

    Raises:
        ValueError: On an unknown trace target or any disagreement with the report.
    """
    unknown = [t for t in trace_targets if t not in TARGETS]
    if unknown:
        raise ValueError(
            f"settling figures: unknown trace target(s) {unknown}; valid: {list(TARGETS)}"
        )
    repeated = sorted({t for t in trace_targets if list(trace_targets).count(t) > 1})
    if repeated:
        raise ValueError(
            f"settling figures: trace target(s) {repeated} given more than once"
        )
    inputs = load_inputs(settling_dir)
    check_report(inputs)
    step = figure_metrics(inputs.report, inputs.omitted)
    rule = rule_metrics(inputs)
    trace, curves = trace_metrics(inputs, trace_targets)
    return PreparedFigures(inputs, step, rule, trace, curves)


# --------------------------------------------------------------------------- drawing


def _style_axes(ax: Axes) -> None:
    ax.set_facecolor(SURFACE)
    ax.grid(True, which="major", color=GRIDLINE, linewidth=0.6)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(SPINE)
    ax.tick_params(colors=MUTED, labelsize=9)


def _status_note(status: str | None, omitted: Sequence[str] = ()) -> str:
    """Title suffix naming a non-complete report status and any run left out."""
    note = "" if status == "complete" else f" [report status: {status}]"
    if omitted:
        note += f" [not drawn: {', '.join(omitted)}]"
    return note


def _percent(tolerance: float) -> str:
    return f"{100 * tolerance:g}%"


def _decision_text(decision: Mapping[str, Any] | None) -> str:
    if not decision:
        return "decision: not computed"
    n_star = decision.get("n_star")
    return f"decision: {decision.get('action')}, N* = {'none' if n_star is None else n_star}"


def render(report: dict[str, Any], omitted: Sequence[str] = ()) -> Figure:
    """Draw the step figure (the rule's inputs); returns the matplotlib ``Figure``."""
    import matplotlib.pyplot as plt

    metrics = figure_metrics(report, omitted)
    fig, axes = plt.subplots(
        2, 3, figsize=(12, 7), sharex=True, sharey=True, facecolor=SURFACE
    )
    for ax, target in zip(axes.flat, TARGETS, strict=True):
        _style_axes(ax)
        for name, run in _legend_order(report["runs"]):
            steps = metrics["series"][name][target]["steps"]
            beats = sorted(int(b) for b in steps)
            ax.plot(
                beats,
                [steps[str(b)] for b in beats],
                color=CONFIG_COLORS[run["config"]],
                linestyle=GRID_STYLES[run["grid"]],
                linewidth=2,
                marker="o",
                markersize=5,
                markeredgecolor=SURFACE,
                markeredgewidth=1,
                label=f"{run['config']} ({run['grid']})",
            )
        ax.set_yscale("log")
        ax.set_title(target, color=INK, fontsize=11, loc="left")
    for ax in axes[1]:
        ax.set_xlabel("wingbeat b", color=MUTED)
    fig.supylabel(
        "step change from previous beat (RMS, fraction of peak)",
        color=MUTED,
        fontsize=10,
    )
    handles, labels = axes.flat[0].get_legend_handles_labels()
    # A long sample so solid (fine) and dashed (coarse) read apart around the marker.
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=3,
        frameon=False,
        fontsize=9,
        labelcolor=INK,
        handlelength=4.5,
    )
    fig.suptitle(
        "Step change per beat: the rule's inputs, not what it tests"
        + _status_note(metrics["status"], metrics["omitted"])
        + "\nThe rule extrapolates these steps; the value it compares with "
        + _percent(metrics["tolerance"])
        + " is in settling_rule_figure.png. "
        + _decision_text(metrics["decision"]),
        color=INK,
        fontsize=12,
        x=0.01,
        ha="left",
    )
    fig.tight_layout(rect=(0, 0.08, 1, 0.92))
    return fig


def render_rule(rule: dict[str, Any]) -> Figure:
    """Draw the rule figure: ``v(N)`` per run against the tolerance; returns the ``Figure``."""
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    runs = rule["runs"]
    tol = _percent(rule["tolerance"])
    finite = [
        item["v"]
        for run in runs.values()
        for per_target in run["values"].values()
        for item in per_target.values()
        if item["v"] is not None and item["v"] > 0
    ]
    low = min([*finite, rule["tolerance"]]) / YLIM_PAD_LOW
    high = max([*finite, rule["tolerance"]]) * YLIM_PAD_HIGH
    fig, axes = plt.subplots(
        2, 3, figsize=(12, 7.6), sharex=True, sharey=True, facecolor=SURFACE
    )
    n_values = sorted(
        {int(n) for run in runs.values() for n in run["values"][TARGETS[0]]}
    )
    for ax, target in zip(axes.flat, TARGETS, strict=True):
        _style_axes(ax)
        ax.set_yscale("log")
        ax.set_ylim(low, high)
        ax.axhline(
            rule["tolerance"],
            color=TOLERANCE_GREY,
            linewidth=1.2,
            linestyle=":",
            label=f"{tol} tolerance",
        )
        ordered = _legend_order(runs)
        for index, (_, run) in enumerate(ordered):
            items = run["values"][target]
            ns = sorted(int(n) for n in items)
            ys = [items[str(n)]["v"] for n in ns]
            color = CONFIG_COLORS[run["config"]]
            n_star = "none" if run["n_star"] is None else run["n_star"]
            ax.plot(
                ns,
                [np.nan if y is None else y for y in ys],
                color=color,
                linestyle=GRID_STYLES[run["grid"]],
                linewidth=2,
                marker="o",
                markersize=5,
                markeredgecolor=SURFACE,
                markeredgewidth=1,
                label=f"{run['config']} ({run['grid']}): N* = {n_star}",
            )
            nulls = [n for n, y in zip(ns, ys, strict=True) if y is None]
            if nulls:
                # One small x offset per run so six runs' markers at one N stay visible;
                # filled for fine, hollow for coarse (the grid's line style cannot show here).
                offset = (index - (len(ordered) - 1) / 2) * MARKER_SPREAD
                fine = run["grid"] == "fine"
                ax.plot(
                    [n + offset for n in nulls],
                    [high] * len(nulls),
                    linestyle="none",
                    marker="^",
                    markersize=7,
                    color=color,
                    markerfacecolor=color if fine else SURFACE,
                    markeredgecolor=color,
                    markeredgewidth=1.4,
                    clip_on=False,
                    gid=NOT_CONTRACTING_GID,
                )
        # Padded so the not-contracting markers at the top do not hit the title.
        ax.set_title(target, color=INK, fontsize=11, loc="left", pad=16)
        ax.set_xticks(n_values)
    for ax in axes[1]:
        ax.set_xlabel("candidate beat count N", color=MUTED)
    fig.supylabel(
        "v(N): the rule's estimated bound on the distance to the periodic state\n"
        "(fraction of peak; an extrapolation, not a measured change)",
        color=MUTED,
        fontsize=10,
    )
    handles, labels = axes.flat[0].get_legend_handles_labels()
    handles.append(
        Line2D([], [], linestyle="none", marker="^", markersize=7, color=MUTED)
    )
    labels.append("not contracting: v infinite (filled fine, hollow coarse)")
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=3,
        frameon=False,
        fontsize=9,
        labelcolor=INK,
        handlelength=4.5,
        bbox_to_anchor=(0.5, 0.045),
    )
    fig.text(
        0.01,
        0.008,
        "v(N) = max(T on the first N beats only, E_N on the full run); pass(N) needs "
        f"v(N) <= {tol} for all six targets. T = s * rho/(1 - rho), rho = largest of the last "
        "step ratios plus their rise.\nIt is an extrapolation, not a measured change, and "
        "v(N) need not decrease with N. Each not-contracting point's reason (which side, "
        "and why) is in settling_rule_figure_metrics.json.",
        color=MUTED,
        fontsize=8,
        ha="left",
        va="bottom",
    )
    decision = rule.get("decision") or {}
    decided_by = (
        f"; first deciding run in manifest order: {decision.get('run')}, beat "
        f"{decision.get('beat')}, {decision.get('target')}"
        if decision
        else ""
    )
    fig.suptitle(
        f"What the rule tests: v(N) per candidate beat count against the {tol} tolerance"
        + _status_note(rule.get("status"), rule.get("omitted", ()))
        + "\n"
        + _decision_text(decision)
        + decided_by,
        color=INK,
        fontsize=12,
        x=0.01,
        ha="left",
    )
    fig.tight_layout(rect=(0, 0.13, 1, 0.92))
    return fig


def _beat_colors(beats: Sequence[int]) -> dict[int, tuple[float, float, float, float]]:
    """One colour per beat from the single-hue ramp, light (first) to dark (last)."""
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("beats", list(BEAT_RAMP))
    ordered = sorted(beats)
    span = max(len(ordered) - 1, 1)
    return {b: cmap(i / span) for i, b in enumerate(ordered)}


def render_traces(
    trace: dict[str, Any], curves: Mapping[str, Mapping[str, Any]], grid: str
) -> Figure:
    """Draw one grid's trace figure; returns the matplotlib ``Figure``.

    Every run in the figure shares one beat ramp, so a beat has one colour across rows and the
    colour bar reads for all of them.
    """
    import matplotlib.pyplot as plt
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import BoundaryNorm, ListedColormap

    targets = trace["targets"]
    by_config = {
        run["config"]: name
        for name, run in trace["runs"].items()
        if run["grid"] == grid
    }
    configs = list(CONFIG_COLORS)
    drawn_beats = sorted(
        {
            b
            for name in by_config.values()
            for t in targets
            for b in (*curves[name][t]["beats"], *curves[name][t]["steps"])
        }
    )
    colors = _beat_colors(drawn_beats)
    ncols = 2 * len(targets)
    fig, axes = plt.subplots(
        len(configs),
        ncols,
        figsize=(3.6 * ncols, 2.6 * len(configs) + 1.2),
        sharex=True,
        squeeze=False,
        facecolor=SURFACE,
    )
    for row, config in enumerate(configs):
        name = by_config.get(config)
        for j, target in enumerate(targets):
            ax_force, ax_step = axes[row][2 * j], axes[row][2 * j + 1]
            for ax in (ax_force, ax_step):
                _style_axes(ax)
                ax.set_label(config)
            ax_force.set_gid("force")
            ax_step.set_gid("step")
            if row == 0:
                ax_force.set_title(
                    f"{target}: beats", color=INK, fontsize=10, loc="left"
                )
                ax_step.set_title(
                    f"{target}: change from previous beat / P",
                    color=INK,
                    fontsize=10,
                    loc="left",
                )
            if name is None:
                for ax in (ax_force, ax_step):
                    ax.text(
                        0.5,
                        0.5,
                        "no run",
                        transform=ax.transAxes,
                        ha="center",
                        color=MUTED,
                    )
                continue
            wave = curves[name][target]
            for b, (phase, values) in sorted(wave["beats"].items()):
                ax_force.plot(
                    phase, values, color=colors[b], linewidth=1.1, gid=f"beat-{b}"
                )
            for b, (phase, values) in sorted(wave["steps"].items()):
                ax_step.plot(
                    phase, values, color=colors[b], linewidth=1.1, gid=f"beat-{b}"
                )
        axes[row][0].set_ylabel(config, color=INK, fontsize=10)
    for ax in axes[-1]:
        ax.set_xlabel("phase (fraction of a beat)", color=MUTED)
    if drawn_beats:
        cmap = ListedColormap([colors[b] for b in drawn_beats])
        bounds = [b - 0.5 for b in drawn_beats] + [drawn_beats[-1] + 0.5]
        bar = fig.colorbar(
            ScalarMappable(norm=BoundaryNorm(bounds, cmap.N), cmap=cmap),
            ax=axes.ravel().tolist(),
            ticks=drawn_beats,
            fraction=0.025,
            pad=0.02,
        )
        bar.set_label("beat", color=MUTED)
    startup = [
        run["values"][t]["beat1_peak_over_p"]
        for run in trace["runs"].values()
        if run["grid"] == grid
        for t in targets
    ]
    startup_note = (
        f"Beat 1, the start-up transient (its peak up to {max(startup):.1f} times P), is left "
        "out. "
        if startup
        else "Beat 1, the start-up transient, is left out. "
    )
    fig.text(
        0.01,
        0.01,
        "Coefficients are dimensionless; P is the peak |value| of the run's last beat. "
        + startup_note
        + "\nThe rule uses only the sizes of these changes, through the last three step "
        "ratios r: rho = largest r + any rise from first to last. Below 1 the run counts as "
        "contracting and its remaining change is bounded; steps at the noise floor are "
        "bounded directly. Whether a run passes is in settling_rule_figure.png.",
        color=MUTED,
        fontsize=8,
        ha="left",
        va="bottom",
    )
    fig.suptitle(
        f"Force traces per beat, {grid} grid"
        + _status_note(trace.get("status"), trace_for_grid(trace, grid)["omitted"]),
        color=INK,
        fontsize=12,
        x=0.01,
        ha="left",
    )
    return fig
