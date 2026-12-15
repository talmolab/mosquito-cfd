"""y–z slice at the hinge of #192's coarse s55_f115_p30 run, tiled over two span periods (#247).

Context for the boundary pilot (OpenSpec change decide-boundary-model). It shows the current
y-periodic box: the corpus box is 8 x 4 x 8 with BCs ``2 0 4`` (x outflow, y periodic, z slip
walls) and the hinge at (4, 0.5, 4). The slice is at x = 4 (the mean of the two cell columns at
x = 3.9375 and 4.0625), at the ends of beats 1, 2, 4 and 8, where phi = 0 and the wing lies along
the span in the slice. It is tiled over y in [0, 8] so the periodic copy is visible.

Top row: w (blue = down). Bottom row: streamwise vorticity omega_x = dw/dy - dv/dz, with the y
derivative taken periodically. Qualitative only; it is not part of any pilot verdict.

It reads #192's plotfiles read-only from the lab share, so it regenerates only where the share
is mounted::

    uv run --frozen --group viz python examples/boundary_pilot/context/yz_slice_247.py

Writes ``yz_slice_247.png`` with ``yz_slice_247_metrics.json`` and
``yz_slice_247_run_metadata.json`` next to this script.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from mosquito_cfd.field_surrogate.snapshot import read_field_snapshot  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
RUN = Path(
    "Z:/users/eberrigan/mosquito-cfd/examples/settling_check_2026-11/coarse/s55_f115_p30"
)
F_STAR = 1.15
DT = 5e-4
BEATS = (1, 2, 4, 8)
HINGE = (4.0, 0.5, 4.0)
TIP_Y = 0.5 + 2 * 1.475  # root at the hinge, half-span 1.475 about the centre y = 2
PERIOD = 4.0


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    """Draw the slice and write the figure and its two sidecars."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--run-dir", default=str(RUN))
    parser.add_argument("--out", default=str(HERE / "yz_slice_247.png"))
    args = parser.parse_args()
    run, out = Path(args.run_dir), Path(args.out)

    plots = sorted(
        p for p in run.iterdir() if p.name.startswith("plt") and p.name[3:].isdigit()
    )
    steps = {int(p.name[3:]): p for p in plots}
    frames = []
    fig, axes = plt.subplots(2, len(BEATS), figsize=(18, 8.5), layout="constrained")
    for j, beat in enumerate(BEATS):
        target = round(beat / F_STAR / DT)
        step = min(steps, key=lambda s: abs(s - target))
        snap = read_field_snapshot(
            steps[step], lo=(3.875, 0.0, 0.0), hi=(4.125, 4.0, 8.0), fields=("v", "w")
        )
        v = np.asarray(snap.arrays["v"]).mean(axis=0)  # the two x cells either side of x = 4
        w = np.asarray(snap.arrays["w"]).mean(axis=0)
        y, z = np.asarray(snap.y), np.asarray(snap.z)
        dy, dz = y[1] - y[0], z[1] - z[0]
        # streamwise vorticity, periodic in y
        omega_x = (np.roll(w, -1, axis=0) - np.roll(w, 1, axis=0)) / (2 * dy) - np.gradient(
            v, dz, axis=1
        )
        y2 = np.concatenate([y, y + PERIOD])
        frame = {
            "beat": beat,
            "step": step,
            "time": float(snap.time),
            "plotfile_header_sha256": _sha256(steps[step] / "Header"),
        }
        for i, (name, field, label, cmap) in enumerate(
            (
                ("w", w, "w (blue = down)", "RdBu_r"),
                ("omega_x", omega_x, "ω_x (streamwise vorticity)", "PuOr"),
            )
        ):
            ax = axes[i, j]
            tiled = np.concatenate([field, field], axis=0)
            lim = float(np.percentile(np.abs(field), 99.5)) or 1.0
            frame[name] = {
                "min": float(field.min()),
                "max": float(field.max()),
                "color_limit": lim,
            }
            mesh = ax.pcolormesh(
                y2, z, tiled.T, shading="nearest", cmap=cmap, vmin=-lim, vmax=lim
            )
            for copy, style in ((0.0, "k-"), (PERIOD, "k--")):
                ax.plot([HINGE[1] + copy, TIP_Y + copy], [HINGE[2]] * 2, style, lw=3)
                ax.plot(HINGE[1] + copy, HINGE[2], "ko", ms=5)
            ax.axvline(PERIOD, color="0.3", lw=1, ls=":")
            ax.axhline(0.03, color="k", lw=3)
            ax.axhline(7.97, color="k", lw=3)
            ax.set_aspect("equal")
            ax.set_xlim(0, 2 * PERIOD)
            ax.set_ylim(0, 8)
            ax.set_xlabel("y (span)")
            if j == 0:
                ax.set_ylabel("z")
            title = f"end of beat {beat} (step {step}, t = {float(snap.time):.2f})"
            ax.set_title(title if i == 0 else label, fontsize=10)
            fig.colorbar(mesh, ax=ax, shrink=0.7)
        frames.append(frame)
    fig.suptitle(
        "#192 coarse s55_f115_p30, y–z slice at the hinge (x = 4), two span periods side by "
        "side. Solid: the wing (root ● at y = 0.5, tip at 3.45); dashed: its periodic copy "
        "(y + 4). Dotted: the periodic seam y = 4. Thick lines: the z slip walls.",
        fontsize=11,
    )
    fig.savefig(out, dpi=100)

    metrics = {
        "source_run": "#192 coarse settling run s55_f115_p30",
        "box": {"prob_lo": [0, 0, 0], "prob_hi": [8, 4, 8], "lo_bc": [2, 0, 4], "hi_bc": [2, 0, 4]},
        "slice": {"x": 4.0, "x_cells": [3.9375, 4.0625], "tiled_periods": 2},
        "wing": {"root_y": HINGE[1], "tip_y": TIP_Y, "z": HINGE[2]},
        "frames": frames,
        "note": "qualitative context for #247; not part of any pilot verdict",
    }
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True
    ).stdout.strip()
    meta = {
        "git_commit": head,
        "source_run_dir": run.as_posix(),
        "png_sha256": _sha256(out),
        "renderer_sha256": {
            Path(__file__).resolve().relative_to(REPO).as_posix(): _sha256(Path(__file__))
        },
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    for path, payload in (
        (out.with_name(f"{out.stem}_metrics.json"), metrics),
        (out.with_name(f"{out.stem}_run_metadata.json"), meta),
    ):
        path.write_bytes((json.dumps(payload, indent=2) + "\n").encode("utf-8"))
    print("wrote", out)


if __name__ == "__main__":
    main()
