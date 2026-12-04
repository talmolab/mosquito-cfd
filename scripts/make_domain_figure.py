r"""The domain-study figure (add-settling-domain-check, #204).

Writes ``examples/settling_check_domain/domain_figure.png`` with ``_metrics.json`` and
``_run_metadata.json``. Every plotted force number is recomputed from the committed datasets;
if any disagrees with ``domain_report.json``, it exits 1 and writes nothing.

Usage, from the repository root::

    uv run --group viz python scripts/make_domain_figure.py
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from mosquito_cfd.benchmarks.metadata import get_git_info
from mosquito_cfd.force_surrogate.settling_domain_figure import write_domain_figure


def main(argv: Sequence[str] | None = None) -> int:
    """Render the domain figure; exit 1, writing nothing, on any disagreement."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--study-dir", type=Path, default=Path("examples/settling_check_domain")
    )
    args = parser.parse_args(argv)
    git = get_git_info()
    commit = git.get("commit")
    if not commit:
        print("figure not written: the git commit is unknown (run from a git checkout)")
        return 1
    # The results PR renders figures before committing the records, datasets and report, so
    # the tree is dirty then: the dirty state is recorded, not refused.
    dirty = git.get("dirty")
    try:
        write_domain_figure(
            args.study_dir,
            args.study_dir,
            git_commit=commit,
            git_dirty=dirty,
            git_diff_hash=git.get("diff_hash"),
        )
    except (OSError, ValueError, KeyError) as exc:
        print(f"figure not written: {' '.join(str(exc).split())}")
        return 1
    print(f"wrote {args.study_dir / 'domain_figure.png'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
