r"""Render the settling figures (OpenSpec change add-settled-beat-corpus, #192).

Thin driver over :mod:`mosquito_cfd.force_surrogate.settling_figure`; the figures and their
checks are specified by the force-surrogate requirement "The settling figure driver cross-checks
the report before writing". Reads ``settling_report.json``, ``settling_manifest.json`` and each
``<grid>/dataset.parquet`` from ``--settling-dir``; runs every cross-check before writing; then
writes ``settling_figure``, ``settling_rule_figure``, ``settling_traces_coarse`` and
``settling_traces_fine`` (``.png``, ``_metrics.json``, ``_run_metadata.json``) to ``--out-dir``.

Usage, from the repository root::

    uv run python scripts/make_settling_figure.py --settling-dir examples/settling_check \
        --out-dir examples/settling_check \
        --git-commit "$(git rev-parse HEAD)" --timestamp 2026-12-01T00:00:00+00:00
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib

from mosquito_cfd.force_surrogate import settling_figure
from mosquito_cfd.force_surrogate.settling import TARGETS

if TYPE_CHECKING:
    from matplotlib.figure import Figure

RENDERERS = (
    "scripts/make_settling_figure.py",
    "src/mosquito_cfd/force_surrogate/settling_figure.py",
    "src/mosquito_cfd/force_surrogate/settling.py",
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _png(fig: Figure) -> bytes:
    buffer = io.BytesIO()
    fig.savefig(
        buffer,
        format="png",
        dpi=150,
        facecolor=fig.get_facecolor(),
        metadata={"Software": None},
    )
    return buffer.getvalue()


def main(argv: Sequence[str] | None = None) -> int:
    """Check, render and write the four settling figures and their sidecars."""
    parser = argparse.ArgumentParser(description="Render the settling figures.")
    parser.add_argument("--settling-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--git-commit", required=True)
    parser.add_argument(
        "--timestamp", required=True, help="Caller-supplied ISO-8601 time."
    )
    parser.add_argument(
        "--trace-targets",
        nargs="+",
        choices=TARGETS,
        default=list(settling_figure.DEFAULT_TRACE_TARGETS),
        help="Coefficients drawn in the trace figures.",
    )
    args = parser.parse_args(argv)
    matplotlib.use("Agg")  # headless: the driver only writes files
    import matplotlib.pyplot as plt

    # Every cross-check runs here, before anything is drawn or written.
    prepared = settling_figure.prepare_figures(
        args.settling_dir, trace_targets=args.trace_targets
    )
    report = prepared.inputs.report
    figures = {
        "settling_figure": (
            settling_figure.render(report, omitted=prepared.step["omitted"]),
            prepared.step,
        ),
        "settling_rule_figure": (
            settling_figure.render_rule(prepared.rule),
            prepared.rule,
        ),
    }
    for grid in settling_figure.GRIDS:
        figures[f"settling_traces_{grid}"] = (
            settling_figure.render_traces(prepared.trace, prepared.curves, grid),
            settling_figure.trace_for_grid(prepared.trace, grid),
        )
    outputs: dict[str, tuple[bytes, str]] = {}
    for stem, (fig, metrics) in figures.items():
        outputs[stem] = (
            _png(fig),
            json.dumps(metrics, indent=2, sort_keys=True, allow_nan=False) + "\n",
        )
        plt.close(fig)
    # Hash the modules that actually ran, keyed by their repository-relative paths.
    renderers = {
        rel: _sha(path.read_bytes()) for rel, path in _renderer_paths().items()
    }
    files: dict[str, bytes] = {}
    metadata: dict[str, bytes] = {}
    for stem, (png, metrics_text) in outputs.items():
        meta = {
            "inputs_sha256": prepared.inputs.inputs_sha256,
            "renderer_sha256": renderers,
            "git_commit": args.git_commit,
            "timestamp": args.timestamp,
            "png_sha256": _sha(png),
        }
        files[f"{stem}.png"] = png
        # LF on every platform: *.json is eol=lf in .gitattributes, so the bytes written here
        # are the bytes every checkout has.
        files[f"{stem}_metrics.json"] = metrics_text.encode("utf-8")
        metadata[f"{stem}_run_metadata.json"] = (
            json.dumps(meta, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8")
    # Metadata last: a failure part-way leaves old metadata, never metadata whose PNG hash
    # describes a PNG that was not written.
    files.update(metadata)
    _write_all(args.out_dir, files)
    # After every write, and ASCII-safe: a console that cannot encode the path must not
    # abort the run half-way.
    shown = str(args.out_dir).encode("ascii", "backslashreplace").decode("ascii")
    print(f"wrote {len(files)} files to {shown}")
    return 0


def _renderer_paths() -> dict[str, Path]:
    from mosquito_cfd.force_surrogate import settling

    return {
        RENDERERS[0]: Path(__file__).resolve(),
        RENDERERS[1]: Path(settling_figure.__file__).resolve(),
        RENDERERS[2]: Path(settling.__file__).resolve(),
    }


def _write_all(out_dir: Path, files: dict[str, bytes]) -> None:
    """Write every file to a staging directory beside its target, then move each into place.

    Rendering and serialising finish before anything reaches ``out_dir``, and each move is an
    atomic replace, so a failure leaves at most the moves already made, never a half-written
    file.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".settling-figures-", dir=out_dir))
    try:
        for name, data in files.items():
            (staging / name).write_bytes(data)
        for name in files:
            os.replace(staging / name, out_dir / name)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
