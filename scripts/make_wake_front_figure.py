r"""The wake-front figure of #192's coarse runs (add-settling-domain-check, #204).

Renders ``examples/settling_check_domain/wake_front_192.png`` with ``_metrics.json`` and
``_run_metadata.json`` from the committed ``wake_front_192.json`` alone. With ``--plot-root``
(the directory holding #192's coarse run folders, read-only), it first rebuilds the JSON from
every plotfile.

Usage, from the repository root::

    uv run --group viz python scripts/make_wake_front_figure.py
    uv run --group viz python scripts/make_wake_front_figure.py \
        --plot-root Z:/users/eberrigan/mosquito-cfd/examples/settling_check_2026-11/coarse
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from mosquito_cfd.benchmarks.metadata import get_git_info
from mosquito_cfd.force_surrogate.settling_domain_figure import (
    build_wake_front_data,
    write_wake_front_data,
    write_wake_front_figure,
)

STUDY = Path("examples/settling_check_domain")


def main(argv: Sequence[str] | None = None) -> int:
    """Rebuild the data (with ``--plot-root``) and render the figure."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plot-root", type=Path, default=None)
    parser.add_argument("--data", type=Path, default=STUDY / "wake_front_192.json")
    parser.add_argument("--out-dir", type=Path, default=STUDY)
    args = parser.parse_args(argv)
    if args.plot_root is not None:
        write_wake_front_data(build_wake_front_data(args.plot_root), args.data)
        print(f"wrote {args.data}")
    git = get_git_info()
    commit = git.get("commit")
    if not commit:
        print("figure not written: the git commit is unknown (run from a git checkout)")
        return 1
    # The results PR renders figures before committing the records, datasets and report, so
    # the tree is dirty then: the dirty state is recorded, not refused.
    dirty = git.get("dirty")
    metrics = write_wake_front_figure(
        args.data,
        args.out_dir,
        git_commit=commit,
        git_dirty=dirty,
        git_diff_hash=git.get("diff_hash"),
    )
    for config, arrivals in metrics["arrivals"].items():
        cells = [
            f"{depth}: "
            + (
                "not reached"
                if a is None
                else f"t {a['time']:.2f} (beat {a['beat']:.1f})"
            )
            for depth, a in arrivals.items()
        ]
        print(f"{config}: " + "; ".join(cells))
    return 0


if __name__ == "__main__":
    sys.exit(main())
