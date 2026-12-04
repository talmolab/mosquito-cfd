r"""The domain-study figure (add-settling-domain-check, #204).

Writes ``examples/settling_check_domain/domain_figure.png`` with ``_metrics.json`` and
``_run_metadata.json``. Every plotted force number is recomputed from the committed datasets;
if any disagrees with ``domain_report.json``, it exits 1 and writes nothing.

Usage, from the repository root::

    uv run --group viz python scripts/make_domain_figure.py
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from mosquito_cfd.force_surrogate.settling_domain_figure import write_domain_figure


def main(argv: Sequence[str] | None = None) -> int:
    """Render the domain figure; exit 1, writing nothing, on any disagreement."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--study-dir", type=Path, default=Path("examples/settling_check_domain")
    )
    args = parser.parse_args(argv)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    try:
        write_domain_figure(
            args.study_dir, args.study_dir, git_commit=commit or "unknown"
        )
    except (OSError, ValueError, KeyError) as exc:
        print(f"figure not written: {' '.join(str(exc).split())}")
        return 1
    print(f"wrote {args.study_dir / 'domain_figure.png'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
