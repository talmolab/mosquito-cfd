"""Figures of the domain study (add-settling-domain-check, #204). Not gated.

- The **wake-front figure** of #192's coarse runs (``wake_front_192.png``): the measurement that
  set the large domain's depth. Its data (``wake_front_192.json``) is built once from #192's
  plotfiles on ``Z:`` and committed; the figure and its numbers are rendered from the JSON alone.

Each figure is written as ``<name>.png``, ``<name>_metrics.json`` (the plotted numbers and the
SHA-256 of the figure and every input) and ``<name>_run_metadata.json``, in that order.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Mapping
from pathlib import Path

import numpy as np

from mosquito_cfd.force_surrogate.settling_domain import (
    WAKE_ARRIVAL_FRACTION,
    WAKE_REF_DEPTH,
)
from mosquito_cfd.force_surrogate.settling_domain_report import wake_arrival, wake_flux

WAKE_192_RUNS = {"s55_f115_p30": 1.15, "s45_f100_p30": 1.0, "s35_f085_p30": 0.85}
WAKE_192_HINGE = (4.0, 0.5, 4.0)
WAKE_192_DOMAIN_HI = (8.0, 4.0, 8.0)
# Every cell-centre layer between the hinge and the lower wall (depths 0.0625 .. 3.9375).
WAKE_192_LAYERS = tuple(0.0625 + 0.125 * k for k in range(32))
# The depths the figure marks and the metrics report.
WAKE_192_DEPTHS = (0.9375, 1.9375, 2.9375, 3.4375)
WAKE_192_SLICE_RUN = "s55_f115_p30"
WAKE_192_SLICE_BEATS = (1, 2, 3, 4)
WAKE_192_SOURCE = (
    "Z:/users/eberrigan/mosquito-cfd/examples/settling_check_2026-11/coarse"
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dumps(payload: object) -> str:
    return json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"


def _key(depth: float) -> str:
    return repr(float(depth))


# --------------------------------------------------------------------------- data


def build_wake_front_data(
    plot_root: Path | str, *, reader: Callable | None = None
) -> dict:
    """Measure the wake front of #192's three coarse runs from their plotfiles (read-only).

    For each run, every plotfile's step, time, ``Header`` SHA-256 and footprint flux at every
    layer between the hinge and the lower wall; for ``s55``, the span-averaged ``w(x, z)`` at
    the frame nearest the end of beats 1-4.

    Raises:
        ValueError: If a plotfile has no ``Header``.
    """
    if reader is None:
        from mosquito_cfd.field_surrogate.snapshot import read_field_snapshot as reader
    root = Path(plot_root)
    runs: dict[str, dict] = {}
    slices: dict[str, dict] = {}
    for config, f_star in WAKE_192_RUNS.items():
        plots = sorted(p for p in (root / config).glob("plt*") if p.is_dir())
        frames = []
        targets = (
            {b: b / f_star for b in WAKE_192_SLICE_BEATS}
            if config == WAKE_192_SLICE_RUN
            else {}
        )
        snaps = {}
        for plot in plots:
            header = plot / "Header"
            if not header.is_file():
                raise ValueError(f"{plot} has no Header")
            snap = reader(
                plot, lo=(0.0, 0.0, 0.0), hi=WAKE_192_DOMAIN_HI, fields=("w",)
            )
            w = np.asarray(snap.arrays["w"])
            flux = wake_flux(
                w, snap.x, snap.y, snap.z, hinge=WAKE_192_HINGE, depths=WAKE_192_LAYERS
            )
            frames.append(
                {
                    "step": int(plot.name[3:]),
                    "time": float(snap.time),
                    "header_sha256": _sha(header.read_bytes()),
                    "q_foot": [flux["q_foot"][d] for d in WAKE_192_LAYERS],
                }
            )
            for beat, t in targets.items():
                best = snaps.get(beat)
                if best is None or abs(float(snap.time) - t) < abs(best["time"] - t):
                    snaps[beat] = {
                        "step": int(plot.name[3:]),
                        "time": float(snap.time),
                        "header_sha256": frames[-1]["header_sha256"],
                        "w_yavg": np.asarray(w.mean(axis=1)).round(6).tolist(),
                        "x": np.asarray(snap.x).tolist(),
                        "z": np.asarray(snap.z).tolist(),
                    }
        runs[config] = {"frequency_fstar": f_star, "frames": frames}
        if snaps:
            first = snaps[WAKE_192_SLICE_BEATS[0]]
            slices = {
                "run": config,
                "x": first["x"],
                "z": first["z"],
                "beats": {
                    str(b): {k: v for k, v in s.items() if k not in ("x", "z")}
                    for b, s in sorted(snaps.items())
                },
            }
    return {
        "source": WAKE_192_SOURCE,
        "hinge": list(WAKE_192_HINGE),
        "layers": list(WAKE_192_LAYERS),
        "footprint": "x within 3 of the hinge, y in [0, 4)",
        "runs": runs,
        "slices": slices,
    }


def write_wake_front_data(data: Mapping, path: Path | str) -> None:
    """Write the wake-front JSON (LF, no NaN), refusing a frame without a ``Header`` hash."""
    for config, run in data["runs"].items():
        for frame in run["frames"]:
            if (
                not isinstance(frame.get("header_sha256"), str)
                or len(frame["header_sha256"]) != 64
            ):
                raise ValueError(
                    f"{config} step {frame.get('step')}: no Header SHA-256"
                )
    Path(path).write_text(_dumps(data), encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- metrics


def wake_front_metrics(data: Mapping) -> dict:
    """Each run's footprint arrival at :data:`WAKE_192_DEPTHS`, as time and beat (or null)."""
    layers = [float(d) for d in data["layers"]]
    out = {}
    for config, run in data["runs"].items():
        times = [f["time"] for f in run["frames"]]
        series = {
            d: [f["q_foot"][layers.index(d)] for f in run["frames"]]
            for d in (WAKE_REF_DEPTH, *WAKE_192_DEPTHS)
        }
        arrival = wake_arrival(
            times,
            series,
            frequency_fstar=float(run["frequency_fstar"]),
            ref_depth=WAKE_REF_DEPTH,
            fraction=WAKE_ARRIVAL_FRACTION,
        )
        out[config] = {_key(d): arrival[d] for d in WAKE_192_DEPTHS}
    return out


def wake_front_problems(data: Mapping, metrics: Mapping) -> list[str]:
    """Where committed metrics disagree with arrivals recomputed from the data."""
    want = wake_front_metrics(data)
    problems = []
    got = metrics.get("arrivals", {})
    for config, per_depth in want.items():
        for depth, value in per_depth.items():
            have = (got.get(config) or {}).get(depth, "missing")
            if have != value:
                problems.append(
                    f"{config} at depth {depth}: metrics {have}, data {value}"
                )
    for config in sorted(set(got) - set(want)):
        problems.append(f"{config}: in the metrics but not in the data")
    return problems


# --------------------------------------------------------------------------- figure


def render_wake_front(data: Mapping):
    """The wake-front figure: flux against depth and beat per run, and ``s55``'s downwash."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    metrics = wake_front_metrics(data)
    layers = np.asarray(data["layers"], dtype=float)
    fig = plt.figure(figsize=(15, 9.5), layout="constrained")
    grid = fig.add_gridspec(2, 12)
    image = None
    for i, (config, run) in enumerate(data["runs"].items()):
        f_star = float(run["frequency_fstar"])
        times = np.asarray([f["time"] for f in run["frames"]])
        q = -np.asarray([f["q_foot"] for f in run["frames"]])
        last = times > times[-1] - 1.0 / f_star + 1e-9
        reference = float(np.mean(q[last, list(layers).index(WAKE_REF_DEPTH)]))
        ax = fig.add_subplot(grid[0, 4 * i : 4 * i + 4])
        image = ax.pcolormesh(
            times * f_star,
            layers,
            (q / reference).T,
            shading="nearest",
            cmap="viridis",
            vmin=0,
            vmax=1.5,
        )
        wall = data["hinge"][2]
        ax.axhline(wall, color="w", lw=2.5)
        ax.text(
            times[-1] * f_star * 0.98,
            wall - 0.08,
            "lower wall (z = 0)",
            color="w",
            ha="right",
            va="bottom",
            fontsize=9,
        )
        ax.axvline(2, color="w", ls="--", lw=1)
        ax.text(2.05, 0.15, "end of 2-beat\ncorpus", color="w", fontsize=8, va="top")
        for depth in WAKE_192_DEPTHS:
            ax.axhline(depth, color="w", ls=":", lw=0.6)
            hit = metrics[config][_key(depth)]
            if hit is None:
                ax.text(
                    times[-1] * f_star * 0.98,
                    depth - 0.05,
                    "not reached",
                    color="tab:red",
                    ha="right",
                    fontsize=9,
                    fontweight="bold",
                )
            else:
                ax.plot(hit["beat"], depth, "o", ms=8, mfc="tab:red", mec="w")
        ax.set_ylim(wall + 0.02, 0)
        ax.set_xlabel("wingbeat")
        ax.set_ylabel("depth below hinge")
        ax.set_title(f"{config}: downward flux / reference")
    if image is not None:
        fig.colorbar(image, ax=ax, label="|downward flux| / last-beat mean at 0.94")
    slices = data.get("slices") or {}
    if slices:
        x, z = np.asarray(slices["x"]), np.asarray(slices["z"])
        fields = [np.asarray(s["w_yavg"]) for s in slices["beats"].values()]
        limit = float(np.percentile(np.abs(np.stack(fields)), 99.5)) or 1.0
        mesh = None
        for j, (beat, s) in enumerate(slices["beats"].items()):
            ax = fig.add_subplot(grid[1, 3 * j : 3 * j + 3])
            mesh = ax.pcolormesh(
                x,
                z,
                np.asarray(s["w_yavg"]).T,
                shading="nearest",
                cmap="RdBu_r",
                vmin=-limit,
                vmax=limit,
            )
            ax.plot(data["hinge"][0], data["hinge"][2], "k+", ms=12, mew=2)
            ax.axhline(0.02, color="k", lw=3)
            ax.set_aspect("equal")
            ax.set_title(
                f"{slices['run'][:3]}, end of beat {beat}\n(step {s['step']}, t = {s['time']:.2f})",
                fontsize=9,
            )
            ax.set_xlabel("x")
            if j == 0:
                ax.set_ylabel("z (hinge at +, wall at z = 0)")
        if mesh is not None:
            fig.colorbar(mesh, ax=ax, label="w, averaged over y (blue = down)")
    fig.suptitle(
        "#192 coarse runs (8x4x8 box): when the downwash reaches the lower wall",
        fontsize=13,
    )
    return fig


def write_wake_front_figure(
    data_path: Path | str,
    out_dir: Path | str,
    *,
    git_commit: str,
    git_dirty: bool | None = None,
    git_diff_hash: str | None = None,
) -> dict:
    """Render ``wake_front_192.png`` and its sidecars from the committed JSON alone.

    Writes the PNG, then ``_metrics.json`` (the arrivals, and the SHA-256 of the JSON and the
    figure), then ``_run_metadata.json``. Returns the metrics.
    """
    import matplotlib.pyplot as plt

    data_path, out_dir = Path(data_path), Path(out_dir)
    raw = data_path.read_bytes()
    data = json.loads(raw)
    fig = render_wake_front(data)
    png = out_dir / "wake_front_192.png"
    fig.savefig(png, dpi=110, metadata={"Software": None})
    plt.close(fig)
    metrics = {
        "arrivals": wake_front_metrics(data),
        "reference": f"last-beat mean footprint flux at depth {WAKE_REF_DEPTH}",
        "arrival_fraction": WAKE_ARRIVAL_FRACTION,
        "inputs_sha256": {data_path.name: _sha(raw)},
        "figure_sha256": _sha(png.read_bytes()),
    }
    (out_dir / "wake_front_192_metrics.json").write_text(
        _dumps(metrics), encoding="utf-8", newline="\n"
    )
    metadata = {
        "script": "scripts/make_wake_front_figure.py",
        "git_commit": git_commit,
        "git_dirty": git_dirty,
        "git_diff_hash": git_diff_hash,
        "source": data["source"],
        "inputs": {data_path.name: _sha(raw)},
        "outputs": ["wake_front_192.png", "wake_front_192_metrics.json"],
    }
    (out_dir / "wake_front_192_run_metadata.json").write_text(
        _dumps(metadata), encoding="utf-8", newline="\n"
    )
    return metrics


# --------------------------------------------------------------------------- domain figure

DOMAIN_FIGURE = "domain_figure"
_RELATIVE = 1e-9


def _close(a: object, b: object) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(float(a), float(b), rel_tol=_RELATIVE, abs_tol=1e-15)


def domain_figure_metrics(
    study_dir: Path | str, report: Mapping
) -> tuple[dict, list[str]]:
    """Recompute every plotted force number from the datasets; list disagreements with the report.

    Per run: ``s_b`` per beat in ``CF_z`` and in the run's binding target (``settling_metrics``)
    and mean ``CF_z`` per beat. Wake arrivals are carried from the report (field values).
    """
    import pandas as pd

    from mosquito_cfd.force_surrogate.constants import DT
    from mosquito_cfd.force_surrogate.settling import settling_metrics

    study_dir = Path(study_dir)
    manifest = json.loads(
        (study_dir / "settling_manifest.json").read_text(encoding="utf-8")
    )
    runs_report = report.get("settling", {}).get("runs", {})
    metrics: dict = {"runs": {}, "wake_arrivals": {}}
    problems: list[str] = []
    for entry in manifest["runs"]:
        name = entry["name"]
        path = study_dir / entry["grid"] / "dataset.parquet"
        frame = pd.read_parquet(path, filters=[("config_name", "==", entry["config"])])
        run = runs_report.get(name)
        if frame.empty or run is None:
            problems.append(f"{name}: no dataset rows or no report entry")
            continue
        settled = settling_metrics(
            frame,
            config_name=entry["config"],
            frequency_fstar=float(frame["frequency_fstar"].iloc[0]),
            dt=DT,
            stop_time=float(entry["stop_time"]),
        )
        targets = sorted({"CF_z", run.get("binding_target") or "CF_z"})
        steps = {
            t: {str(b): v for b, v in settled.targets[t].steps.items()} for t in targets
        }
        means = {str(b): v for b, v in settled.mean_cf_z.items()}
        for t in targets:
            for beat, value in steps[t].items():
                have = run["targets"][t]["steps"].get(beat)
                if not _close(have, value):
                    problems.append(
                        f"{name} {t} step at beat {beat}: report {have}, data {value}"
                    )
        for beat, value in means.items():
            if not _close(run["mean_cf_z"].get(beat), value):
                problems.append(
                    f"{name} mean CF_z at beat {beat}: report differs from the data"
                )
        metrics["runs"][name] = {"steps": steps, "mean_cf_z": means}
    for name, section in (
        (report.get("reported") or {}).get("wake_front") or {}
    ).items():
        metrics["wake_arrivals"][name] = section.get("arrivals", {}).get("q_foot")
    return metrics, problems


def render_domain_figure(metrics: Mapping):
    """Three panels: ``s_b`` per beat, mean ``CF_z`` per beat, wake arrival against depth."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(16, 5), layout="constrained")
    for name, run in metrics["runs"].items():
        style = (
            "-"
            if name.startswith("current")
            else "--"
            if name.startswith("large")
            else ":"
        )
        for target, steps in run["steps"].items():
            beats = [int(b) for b in steps]
            axes[0].semilogy(
                beats,
                list(steps.values()),
                style,
                marker="o",
                ms=3,
                label=f"{name} {target}",
            )
        axes[1].plot(
            [int(b) for b in run["mean_cf_z"]],
            list(run["mean_cf_z"].values()),
            style,
            marker="o",
            ms=3,
            label=name,
        )
    for name, arrivals in metrics["wake_arrivals"].items():
        if not arrivals:
            continue
        points = [(float(d), a["beat"]) for d, a in arrivals.items() if a is not None]
        if points:
            depth, beat = zip(*sorted(points), strict=True)
            axes[2].plot(beat, depth, marker="o", label=name)
    axes[0].set(
        xlabel="beat",
        ylabel="s_b (RMS step change / peak)",
        title="step change per beat",
    )
    axes[1].set(xlabel="beat", ylabel="mean CF_z", title="mean CF_z per beat")
    axes[2].set(
        xlabel="arrival beat",
        ylabel="depth below hinge",
        title="wake-front arrival (footprint)",
    )
    axes[2].invert_yaxis()
    for ax in axes:
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=6)
    return fig


def write_domain_figure(
    study_dir: Path | str,
    out_dir: Path | str,
    *,
    git_commit: str,
    git_dirty: bool | None = None,
    git_diff_hash: str | None = None,
) -> dict:
    """Write ``domain_figure.png`` and sidecars, or raise (writing nothing) on a disagreement."""
    import matplotlib.pyplot as plt

    study_dir, out_dir = Path(study_dir), Path(out_dir)
    report_path = study_dir / "domain_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    metrics, problems = domain_figure_metrics(study_dir, report)
    if problems:
        raise ValueError(
            "the report disagrees with the datasets: " + "; ".join(problems[:5])
        )
    inputs = {"domain_report.json": _sha(report_path.read_bytes())}
    for path in sorted(study_dir.glob("*/dataset.parquet")):
        inputs[path.relative_to(study_dir).as_posix()] = _sha(path.read_bytes())
    fig = render_domain_figure(metrics)
    png = out_dir / f"{DOMAIN_FIGURE}.png"
    fig.savefig(png, dpi=110, metadata={"Software": None})
    plt.close(fig)
    payload = {
        **metrics,
        "inputs_sha256": inputs,
        "figure_sha256": _sha(png.read_bytes()),
    }
    (out_dir / f"{DOMAIN_FIGURE}_metrics.json").write_text(
        _dumps(payload), encoding="utf-8", newline="\n"
    )
    meta = {
        "script": "scripts/make_domain_figure.py",
        "git_commit": git_commit,
        "git_dirty": git_dirty,
        "git_diff_hash": git_diff_hash,
        "inputs": inputs,
    }
    (out_dir / f"{DOMAIN_FIGURE}_run_metadata.json").write_text(
        _dumps(meta), encoding="utf-8", newline="\n"
    )
    return payload


# --------------------------------------------------------------------------- decision block

_DECISION_START = "<!-- domain-decision:start -->"
_DECISION_END = "<!-- domain-decision:end -->"
DECISION_FIELDS = (
    "action",
    "n",
    "s55_verdict",
    "deciding_run",
    "confinement_biased",
    "fine_grid_confirmation",
    "wake_flags",
)


def decision_block(text: str) -> dict[str, str]:
    """Parse the ``domain-decision`` block of ``DECISION.md``: one ``field: value`` per line."""
    if text.count(_DECISION_START) != 1 or text.count(_DECISION_END) != 1:
        raise ValueError("DECISION.md needs exactly one domain-decision block")
    body = text.split(_DECISION_START, 1)[1].split(_DECISION_END, 1)[0]
    out = {}
    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith(
            "```"
        ):  # a fence, with or without a language tag
            continue
        line = line.strip("`")
        key, sep, value = line.partition(":")
        if not sep:
            raise ValueError(f"not a 'field: value' line: {line!r}")
        out[key.strip()] = value.strip()
    return out


def decision_problems(text: str, report: Mapping) -> list[str]:
    """Fields where the ``domain-decision`` block disagrees with the report.

    Besides the outcome, the block states the fine-grid confirmation (``required`` for a
    regenerate action, ``not needed`` otherwise) and the wake-flagged runs (``none`` when no run
    is flagged). They are block fields, compared exactly, rather than prose matched by keywords,
    which cannot tell "required" from "not needed".
    """
    outcome = report["outcome"]
    flagged = sorted(
        run for run, flag in (report.get("wake_flags") or {}).items() if flag
    )
    want = {
        "action": str(outcome["action"]),
        "n": "none" if outcome["n"] is None else str(outcome["n"]),
        "s55_verdict": str(outcome["headline_verdict"]),
        "deciding_run": "none" if outcome["run"] is None else str(outcome["run"]),
        "confinement_biased": ", ".join(outcome["confinement_biased"]) or "none",
        "fine_grid_confirmation": (
            "required"
            if str(outcome["action"]).startswith("regenerate")
            else "not needed"
        ),
        "wake_flags": ", ".join(flagged) or "none",
    }
    have = decision_block(text)
    return [
        f"{field}: DECISION.md says {have.get(field)!r}, the report {want[field]!r}"
        for field in DECISION_FIELDS
        if have.get(field) != want[field]
    ]
