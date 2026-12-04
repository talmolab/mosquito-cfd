r"""The boundary pilot's command line (OpenSpec change decide-boundary-model; #247, #248).

``decks [--check] [--fallback]``
    Generate ``examples/boundary_pilot/decks/`` (20 box decks and 2 C3 decks) and
    ``pilot_manifest.json``. Every box passes the boundary-proximity gate first. ``--check``
    writes nothing and exits 1 on any drift from the committed files. ``--fallback`` also
    generates the fallback (R′) decks; it needs the user's go-ahead and a ``deviations.json``
    entry. Once the committed manifest lists fallback decks, they stay generated.

Usage, from the repository root::

    uv run python scripts/boundary_pilot.py decks --check
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from mosquito_cfd.benchmarks import boundary_pilot as bp

REPO = Path(__file__).resolve().parents[1]


def _committed_fallback(pilot_dir: Path) -> bool:
    path = pilot_dir / bp.MANIFEST_NAME
    if not path.is_file():
        return False
    return bool(json.loads(path.read_text(encoding="utf-8")).get("fallback"))


def cmd_decks(args: argparse.Namespace) -> int:
    """Generate the pilot files, or with ``--check`` compare them with the committed ones."""
    root = Path(args.repo_root)
    pilot_dir = root / bp.PILOT_DIR
    fallback = args.fallback or _committed_fallback(pilot_dir)
    files = bp.build_pilot_files(root, fallback=fallback)
    if args.check:
        problems = bp.check_pilot_files(files, pilot_dir)
        for problem in problems:
            print(f"drift: {problem}", file=sys.stderr)
        if problems:
            print(
                "the pilot files differ from a regeneration; run "
                "`uv run python scripts/boundary_pilot.py decks` and review the diff",
                file=sys.stderr,
            )
            return 1
        print(f"{len(files)} pilot files match their regeneration")
        return 0
    bp.write_pilot_files(files, pilot_dir)
    print(f"wrote {len(files)} pilot files under {bp.PILOT_DIR}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """The argument parser with every subcommand."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--repo-root", default=str(REPO), help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)
    decks = sub.add_parser(
        "decks", help="generate or check the pilot decks and manifest"
    )
    decks.add_argument(
        "--check", action="store_true", help="exit 1 on drift; write nothing"
    )
    decks.add_argument(
        "--fallback", action="store_true", help="also generate fallback decks"
    )
    decks.set_defaults(func=cmd_decks)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one subcommand; return its exit code."""
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
