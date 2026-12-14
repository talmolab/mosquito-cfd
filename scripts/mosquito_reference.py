r"""The mosquito reference pilot's command line (OpenSpec change add-mosquito-reference-point).

Advances #201, #237, #79.

``decks [--check]``
    Generate ``examples/mosquito_reference/decks/`` (six run decks and three probe decks) and
    ``mref_manifest.json`` from the module's run and probe tables. ``--check`` writes nothing
    and exits 1, naming each differing, missing or orphan file, on any drift from the committed
    files.

``launch --run NAME --run-dir DIR [--records-dir OUT --raw-dir RAW]``
    From a clean checkout of a commit on ``origin/main``: refuses (exit 1, nothing written) when
    DIR is inside the checkout or not empty, ``git fetch origin main`` fails, the tree is dirty,
    HEAD is not on ``origin/main``, or the deck differs from the manifest. A full run also needs
    ``--records-dir`` and ``--raw-dir`` holding the gate probes (``VAL_F_PROBE``,
    ``MREF_F_PROBE``) and is refused unless both are admissible. Otherwise copies the deck and
    ``wing.vertex`` into DIR and writes ``DIR/launch.json`` with the start commit.

``record --run-dir DIR --records-dir OUT --gpu-model M --host H --image-digest sha256:...``
    After a run or probe: writes ``OUT/<name>.json``. Refuses to overwrite a record, and writes
    nothing (exit 1, naming each field) when the record would be refused.

``report [--records-dir DIR] [--raw-dir RAW]``
    Refuses records (naming the record and field) whose pins differ from the current tree
    unless ``deviations.json`` lists the change; with ``--raw-dir``, writes the reduced force
    table ``mref_forces.csv`` from each ``RAW/<name>/IB_Particle_1.csv`` whose sha256 is its
    record's; writes ``mref_report.json``. Exits 1 when any record is refused.

``decision [--check]``
    Rewrites the generated block of ``DECISION.md`` from ``mref_report.json``. ``--check``
    writes nothing and exits 1 when the block differs.

Every CFD launch needs the user's go-ahead. Usage, from the repository root::

    uv run python scripts/mosquito_reference.py decks --check
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from mosquito_cfd.benchmarks import mosquito_reference as mr
from mosquito_cfd.benchmarks import mosquito_reference_report as rep

REPO = Path(__file__).resolve().parents[1]


def _pilot_dir(args: argparse.Namespace) -> Path:
    if getattr(args, "pilot_dir", None):
        return Path(args.pilot_dir)
    return Path(args.repo_root) / mr.PILOT_DIR


def cmd_decks(args: argparse.Namespace) -> int:
    """Generate the pilot files, or with ``--check`` compare them with the committed ones."""
    pilot_dir = _pilot_dir(args)
    try:
        files = mr.build_pilot_files(Path(args.repo_root))
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    if args.check:
        problems = mr.check_pilot_files(files, pilot_dir)
        for problem in problems:
            print(f"drift: {problem}", file=sys.stderr)
        if problems:
            print(
                "the pilot files differ from a regeneration; run "
                "`uv run python scripts/mosquito_reference.py decks` and review the diff",
                file=sys.stderr,
            )
            return 1
        print(f"{len(files)} pilot files match their regeneration")
        return 0
    try:
        removed = mr.write_pilot_files(files, pilot_dir)
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    for rel in removed:
        print(f"removed {rel}")
    print(f"wrote {len(files)} pilot files under {pilot_dir}")
    return 0


def cmd_launch(args: argparse.Namespace) -> int:
    """Check the checkout and prepare one run directory (writes ``launch.json``)."""
    try:
        state = rep.launch(
            args.repo_root,
            args.run_dir,
            args.run,
            pilot_dir=_pilot_dir(args),
            records_dir=args.records_dir,
            raw_dir=args.raw_dir,
        )
    except (ValueError, OSError) as exc:  # LaunchRefused is a ValueError
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(f"launch.json written for {state['name']} at {state['start_commit'][:12]}")
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    """Write one record; exit 1 when it exists already or would be refused."""
    root, pilot = Path(args.repo_root), _pilot_dir(args)
    out_dir = Path(args.records_dir)
    try:
        record = rep.build_record(
            run_dir=args.run_dir,
            repo_root=root,
            pilot_dir=pilot,
            gpu_model=args.gpu_model,
            host=args.host,
            image_digest=args.image_digest,
        )
        deviations = rep.load_deviations(pilot / rep.DEVIATIONS_NAME)
    except (ValueError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    path = out_dir / f"{record['name']}.json"
    if path.exists():
        print(f"refused: {path} exists; records are never overwritten", file=sys.stderr)
        return 1
    refusals = rep.record_refusals(
        {record["name"]: record},
        repo_root=root,
        manifest=rep.load_manifest(pilot),
        current=rep.current_pins(root),
        deviations=deviations,
    )[record["name"]]
    if refusals:
        for problem in refusals:
            print(f"refused: {record['name']}: {problem}", file=sys.stderr)
        print(f"nothing written; {path} would be refused", file=sys.stderr)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    rep.write_record(path, record)
    print(f"wrote {path}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    """Check the records, optionally rebuild the force table, and write the report."""
    root, pilot = Path(args.repo_root), _pilot_dir(args)
    records_dir = Path(args.records_dir) if args.records_dir else pilot / "records"
    table_path = pilot / rep.TABLE_NAME
    try:
        records = rep.load_records(records_dir)
        deviations = rep.load_deviations(pilot / rep.DEVIATIONS_NAME)
        if not args.raw_dir and not table_path.is_file():
            raise ValueError(f"{table_path} is missing; give --raw-dir to build it")
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    refusals = rep.record_refusals(
        records,
        repo_root=root,
        manifest=rep.load_manifest(pilot),
        deviations=deviations,
        current=rep.current_pins(root),
    )
    if args.raw_dir:
        csvs, raw_problems = rep.raw_force_csvs(records, refusals, args.raw_dir)
        refusals = rep.merge_refusals(refusals, raw_problems)
        rep.write_table(table_path, rep.force_table(csvs))
    for name, problems in refusals.items():
        for problem in problems:
            print(f"refused: {name}: {problem}", file=sys.stderr)
    try:
        table = rep.read_table(table_path)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    report = rep.build_report(records, table, refusals=refusals)
    rep.write_report(pilot / rep.REPORT_NAME, report)
    print(f"outcome: {report['outcome']['outcome']}")
    return 1 if any(refusals.values()) else 0


def cmd_decision(args: argparse.Namespace) -> int:
    """Render the decision block, or with ``--check`` compare it with the report."""
    pilot = _pilot_dir(args)
    path = pilot / rep.DECISION_NAME
    try:
        report = json.loads((pilot / rep.REPORT_NAME).read_text(encoding="utf-8"))
        if not path.is_file():
            raise ValueError(f"{path} is missing")
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.check:
        problems = rep.decision_problems(path, report)
        for problem in problems:
            print(f"drift: {problem}", file=sys.stderr)
        return 1 if problems else 0
    text = path.read_text(encoding="utf-8")
    try:
        new = rep.render_decision(text, report)
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    path.write_bytes(new.encode("utf-8"))
    print(f"wrote the decision block of {path}")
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
    decks.add_argument("--pilot-dir", default=None, help=argparse.SUPPRESS)
    decks.set_defaults(func=cmd_decks)

    launch = sub.add_parser(
        "launch", help="check the checkout and prepare a run directory"
    )
    launch.add_argument(
        "--run", required=True, help="a run or probe name, e.g. VAL_F_PROBE"
    )
    launch.add_argument("--run-dir", required=True, help="outside the checkout")
    launch.add_argument(
        "--records-dir", default=None, help="a full run: the gate probes' records"
    )
    launch.add_argument(
        "--raw-dir", default=None, help="a full run: RAW/<probe>/IB_Particle_1.csv"
    )
    launch.add_argument("--pilot-dir", default=None, help=argparse.SUPPRESS)
    launch.set_defaults(func=cmd_launch)

    record = sub.add_parser("record", help="write one run or probe record")
    record.add_argument("--run-dir", required=True)
    record.add_argument("--records-dir", required=True)
    record.add_argument("--gpu-model", required=True, help='e.g. "NVIDIA A40"')
    record.add_argument("--host", required=True, help="e.g. gh-04 or cluster")
    record.add_argument("--image-digest", required=True, help="sha256:<64 hex>")
    record.add_argument("--pilot-dir", default=None, help=argparse.SUPPRESS)
    record.set_defaults(func=cmd_record)

    report = sub.add_parser("report", help="write mref_report.json")
    report.add_argument("--records-dir", default=None)
    report.add_argument("--raw-dir", default=None)
    report.add_argument("--pilot-dir", default=None, help=argparse.SUPPRESS)
    report.set_defaults(func=cmd_report)

    decision = sub.add_parser("decision", help="render the block of DECISION.md")
    decision.add_argument(
        "--check", action="store_true", help="exit 1 when the block differs"
    )
    decision.add_argument("--pilot-dir", default=None, help=argparse.SUPPRESS)
    decision.set_defaults(func=cmd_decision)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one subcommand; return its exit code."""
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
