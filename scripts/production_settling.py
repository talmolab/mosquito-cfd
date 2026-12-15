"""Command line of the production-box settling study (OpenSpec change add-production-box-settling).

Subcommands:
- ``decks``: write the study decks and ``study_manifest.json`` (``protected_files`` is copied
  from the committed manifest, never recomputed);
- ``decks --check``: exit non-zero when a regeneration differs from the committed files, or a deck
  is missing, extra or outside its directory;
- ``protected --init``: write the manifest's ``protected_files`` section once;
- ``launch --records-dir DIR``: check the launch checkout and write ``DIR/launch.json`` (``DIR``
  must be outside the repository);
- ``record --run RUN --run-dir RUN_DIR --records-dir DIR ...``: write ``DIR/<run>.json`` from the
  run directory (C5 runs here), after checking it with the records already in ``DIR``;
- ``pins``: exit non-zero when ``pins.json`` differs from the tree without a ``deviations.json``
  chain; ``pins --write`` rewrites it (before the freeze only);
- ``report [--raw-dir RAW]``: write ``production_report.json`` from ``records/`` and
  ``production_coefficients.parquet``. With ``--raw-dir`` (``RAW/<run>/IB_Particle_1.csv``) the
  table is built from the CSVs when it does not exist, and checked against them when it does;
- ``figure``: draw the figure from ``production_report.json``, with its sidecars;
- ``decision``: write ``DECISION.md`` from its template when it does not exist, otherwise
  rewrite only its generated block; ``decision --check`` exits non-zero when the block differs
  from the report or a required section is missing or empty.

The rules are the spec capability ``production-box-settling``; see
``examples/production_settling/README.md``.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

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


def _records_in(folder: Path) -> dict[str, dict]:
    """The records already written in ``folder`` (every ``<run>.json`` but ``launch*.json``).

    Raises:
        ValueError: Naming the file, if one is not JSON.
    """
    out = {}
    for path in sorted(folder.glob("*.json")):
        if path.name.startswith("launch"):
            continue
        try:
            out[path.stem] = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ValueError(f"{path.name} is not JSON ({exc})") from exc
    return out


def cmd_record(args: argparse.Namespace) -> int:
    """Write one run's record outside the repository, after checking it with the others."""
    root, folder = Path(args.repo_root), Path(args.records_dir)
    target = folder / f"{args.run}.json"
    if target.exists():
        print(
            f"refused: {target.name} exists; records are never overwritten",
            file=sys.stderr,
        )
        return 1
    launch_path = folder / "launch.json"
    if not launch_path.is_file():
        print(
            f"refused: no launch.json in {folder}; run `launch` first", file=sys.stderr
        )
        return 1
    try:
        launch = json.loads(launch_path.read_text(encoding="utf-8"))
        record = rep.build_record(
            run=args.run,
            run_dir=args.run_dir,
            launch=launch,
            repo_root=root,
            gpu_model=args.gpu_model,
            image_digest=args.image_digest,
            iamrex_label=args.iamrex_label,
            reference_csv=args.reference_csv,
            workflow_name=args.workflow_name,
        )
        refused = rep.record_problems(
            {**_records_in(folder), args.run: record},
            table=ps.RUN_TABLE,
            repo_root=root,
            is_ancestor=rep.git_is_ancestor(root),
        )
    except (ValueError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    if args.run in refused:
        for reason in refused[args.run]:
            print(f"refused: {reason}", file=sys.stderr)
        return 1
    for name, reasons in sorted(refused.items()):
        for reason in reasons:
            print(f"warning: {name}: {reason}", file=sys.stderr)
    rep.write_json(target, record)
    c5 = record["c5"]
    status = f"; C5 {c5['status']}" if c5 else ""
    print(f"wrote {target.name}{status}")
    return 0


def cmd_pins(args: argparse.Namespace) -> int:
    """Compare ``pins.json`` with the tree, or with ``--write`` rewrite it."""
    root = Path(args.repo_root)
    try:
        if args.write:
            document = rep.write_pins(root)
            print(
                f"wrote {rep.PINS}: {len(document['gated_sha256'])} gated files, "
                f"{len(document['dependency_sha256'])} pinned definitions "
                f"(Python {document['python_minor']})"
            )
            return 0
        problems = rep.pins_problems(root)
    except (ValueError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    for problem in problems:
        print(f"drift: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"{rep.PINS} matches the tree")
    return 0


def _study_dir(args: argparse.Namespace) -> Path:
    return (
        Path(args.study_dir) if args.study_dir else Path(args.repo_root) / ps.STUDY_DIR
    )


def _read_report(study_dir: Path) -> dict:
    """``production_report.json``.

    Raises:
        ValueError: If it is missing, not JSON, or not a report (an object with an outcome).
    """
    path = study_dir / rep.REPORT_FILE
    if not path.is_file():
        raise ValueError(f"no {rep.REPORT_FILE} in {study_dir}; run `report` first")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"{rep.REPORT_FILE} is not JSON ({exc})") from exc
    if not isinstance(report, dict) or not isinstance(report.get("outcome"), dict):
        raise ValueError(
            f"{rep.REPORT_FILE} is not a report (an object with an outcome)"
        )
    return report


def cmd_report(args: argparse.Namespace) -> int:
    """Write ``production_report.json`` (and, from raw CSVs, the coefficient table)."""
    root, study_dir = Path(args.repo_root), _study_dir(args)
    table_path = study_dir / rep.COEFFICIENTS_FILE
    raw = Path(args.raw_dir) if args.raw_dir else None
    try:
        if raw is not None and not raw.is_dir():
            raise ValueError(f"--raw-dir {raw} is not a directory")
        records = _records_in(study_dir / rep.RECORDS_DIR)
        built = False
        if raw is not None and not table_path.exists():
            table = rep.coefficient_table(
                raw, records, repo_root=root, table=ps.RUN_TABLE
            )
            # Written whole or not at all: a truncated table would never be rebuilt.
            partial = table_path.with_name(table_path.name + ".partial")
            table.to_parquet(partial, index=False)
            os.replace(partial, table_path)
            built = True
            print(f"wrote {table_path.name} ({len(table)} rows)")
        if not table_path.is_file():
            raise ValueError(
                f"no {rep.COEFFICIENTS_FILE} in {study_dir}; give --raw-dir to build it"
            )
        table = pd.read_parquet(table_path)
        # Refused here too, so that check_raw only reads a well-formed table.
        problems = rep.table_problems(table, ps.RUN_TABLE, records)
        if not problems and raw is not None and not built:
            # A table just built from the CSVs is not checked against them again.
            problems = rep.check_raw(
                table, records, raw, repo_root=root, table=ps.RUN_TABLE
            )
            checked = sorted(
                run
                for run in set(table["run"].astype(str))
                if (raw / run / rep.CSV_NAME).is_file()
            )
            print(
                f"checked {len(checked)} raw CSV{'' if len(checked) == 1 else 's'} "
                "against the table and the records"
            )
        if problems:
            for problem in problems:
                print(f"refused: {problem}", file=sys.stderr)
            return 1
        report = rep.build_report(
            table, records, repo_root=root, is_ancestor=rep.git_is_ancestor(root)
        )
    except (ValueError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    rep.write_json(study_dir / rep.REPORT_FILE, report)
    outcome = report["outcome"]
    print(f"wrote {rep.REPORT_FILE}: {outcome['outcome']} (N = {outcome['n']})")
    return 0


def cmd_figure(args: argparse.Namespace) -> int:
    """Draw the figure and its sidecars from ``production_report.json``."""
    study_dir = _study_dir(args)
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=args.repo_root, capture_output=True, text=True
    )
    commit = head.stdout.strip()
    if head.returncode != 0 or not commit:
        print(
            "refused: git rev-parse HEAD failed; the sidecar needs the commit",
            file=sys.stderr,
        )
        return 1
    try:
        report = _read_report(study_dir)
        paths = rep.write_figure(
            report,
            study_dir / rep.FIGURE_FILE,
            repo_root=args.repo_root,
            git_commit=commit,
        )
    except (ValueError, OSError, KeyError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print("wrote " + ", ".join(p.name for p in paths.values()))
    return 0


def cmd_decision(args: argparse.Namespace) -> int:
    """Write DECISION.md's template or its block; with ``--check``, compare it with the report."""
    study_dir = _study_dir(args)
    path = study_dir / rep.DECISION_FILE
    try:
        report = _read_report(study_dir)
        if args.check:
            if not path.is_file():
                raise ValueError(f"no {rep.DECISION_FILE} in {study_dir}")
            problems = rep.decision_problems(path.read_text(encoding="utf-8"), report)
            for problem in problems:
                print(f"{rep.DECISION_FILE}: {problem}", file=sys.stderr)
            if problems:
                return 1
            print(f"{rep.DECISION_FILE} matches the report and holds every statement")
            return 0
        result = rep.write_decision(path, report)
    except (ValueError, OSError, KeyError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(
        {
            "template": f"wrote the {rep.DECISION_FILE} template; write each section",
            "changed": f"rewrote the generated block of {rep.DECISION_FILE}",
            "unchanged": f"{rep.DECISION_FILE}'s generated block is unchanged",
        }[result]
    )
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
    record = sub.add_parser(
        "record", help="write one run's record (outside the repository)"
    )
    record.add_argument("--run", required=True, help="the run's name in the run table")
    record.add_argument("--run-dir", required=True, help="the run's output directory")
    record.add_argument("--records-dir", required=True, help="holds launch.json")
    record.add_argument("--gpu-model", required=True, help="nvidia-smi's model string")
    record.add_argument("--image-digest", required=True, help="sha256:<digest>")
    record.add_argument(
        "--iamrex-label",
        required=True,
        help="docker image inspect label com.mosquito-cfd.iamrex-commit",
    )
    record.add_argument("--reference-csv", default=None, help="the C5 reference CSV")
    record.add_argument("--workflow-name", default=None, help="Argo name (a40 run)")
    record.add_argument("--repo-root", default=str(REPO), help=argparse.SUPPRESS)
    record.set_defaults(func=cmd_record)
    pins = sub.add_parser("pins", help="compare (or --write) pins.json with the tree")
    pins.add_argument("--write", action="store_true", help="rewrite pins.json")
    pins.add_argument("--repo-root", default=str(REPO), help=argparse.SUPPRESS)
    pins.set_defaults(func=cmd_pins)
    report = sub.add_parser("report", help="write production_report.json")
    report.add_argument(
        "--raw-dir",
        default=None,
        help="RAW/<run>/IB_Particle_1.csv: build or check the table",
    )
    figure = sub.add_parser("figure", help="draw the figure and its sidecars")
    decision = sub.add_parser(
        "decision", help="write DECISION.md's template, or rewrite its generated block"
    )
    decision.add_argument(
        "--check", action="store_true", help="compare with the report, do not write"
    )
    for command, func in (
        (report, cmd_report),
        (figure, cmd_figure),
        (decision, cmd_decision),
    ):
        command.add_argument("--study-dir", default=None, help=argparse.SUPPRESS)
        command.add_argument("--repo-root", default=str(REPO), help=argparse.SUPPRESS)
        command.set_defaults(func=func)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one subcommand; return its exit code."""
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
