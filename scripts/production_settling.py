"""Command line of the production-box settling study (OpenSpec change add-production-box-settling).

Subcommands:
- ``decks``: write the study decks and ``study_manifest.json`` (``protected_files`` is copied
  from the committed manifest, never recomputed);
- ``decks --check``: exit non-zero when a regeneration differs from the committed files, or a deck
  is missing, extra or outside its directory;
- ``protected --init``: write the manifest's ``protected_files`` section once;
- ``launch --records-dir DIR``: check the launch checkout and write ``DIR/launch.json`` (``DIR``
  must be outside the repository).

The rules are the spec capability ``production-box-settling``; see
``examples/production_settling/README.md``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks import production_settling_report as rep

REPO = Path(__file__).resolve().parents[1]


def cmd_decks(args: argparse.Namespace) -> int:
    """Generate the study files, or with ``--check`` compare them with the committed ones."""
    root = Path(args.repo_root)
    study_dir = root / ps.STUDY_DIR
    try:
        files = ps.build_study_files(root, ps.RUN_TABLE)
        if args.check:
            problems = ps.check_study_files(files, study_dir, ps.RUN_TABLE)
        else:
            removed = ps.write_study_files(files, study_dir)
    except (ValueError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    if args.check:
        for problem in problems:
            print(f"drift: {problem}", file=sys.stderr)
        if problems:
            print(
                "the study files differ from a regeneration; run "
                "`uv run python scripts/production_settling.py decks` and review the diff",
                file=sys.stderr,
            )
            return 1
        print(f"{len(files)} study files match their regeneration")
        return 0
    for rel in removed:
        print(f"removed {rel} (no longer generated)")
    print(f"wrote {len(files)} study files under {ps.STUDY_DIR}")
    return 0


def cmd_protected(args: argparse.Namespace) -> int:
    """Write the manifest's ``protected_files`` section (``--init``, once)."""
    root = Path(args.repo_root)
    path = root / ps.STUDY_DIR / ps.MANIFEST_NAME
    if not path.is_file():
        print(f"refused: {path} does not exist; run `decks` first", file=sys.stderr)
        return 1
    try:
        manifest = ps.init_protected(root, ps.load_study_manifest(root), ps.RUN_TABLE)
        path.write_bytes(ps.manifest_bytes(manifest))
    except (ValueError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(
        f"wrote protected_files ({len(manifest['protected_files'])} paths) to {path.name}"
    )
    return 0


def cmd_launch(args: argparse.Namespace) -> int:
    """Check the launch checkout and write ``launch.json`` outside the repository."""
    try:
        state = rep.launch(args.repo_root, args.records_dir)
    except (ValueError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(f"launch.json written: start commit {state['start_commit']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """The argument parser."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    decks = sub.add_parser("decks", help="write (or --check) the decks and manifest")
    decks.add_argument("--check", action="store_true", help="compare, do not write")
    decks.add_argument("--repo-root", default=str(REPO), help=argparse.SUPPRESS)
    decks.set_defaults(func=cmd_decks)
    protected = sub.add_parser(
        "protected", help="write the protected_files section once"
    )
    protected.add_argument("--init", action="store_true", required=True)
    protected.add_argument("--repo-root", default=str(REPO), help=argparse.SUPPRESS)
    protected.set_defaults(func=cmd_protected)
    launch = sub.add_parser("launch", help="check the checkout and write launch.json")
    launch.add_argument("--records-dir", required=True, help="outside the repository")
    launch.add_argument("--repo-root", default=str(REPO), help=argparse.SUPPRESS)
    launch.set_defaults(func=cmd_launch)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one subcommand; return its exit code."""
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
