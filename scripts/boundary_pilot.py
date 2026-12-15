r"""The boundary pilot's command line (OpenSpec change decide-boundary-model; #247, #248).

``decks [--check] [--fallback] [--confirm Y,Z,X]``
    Generate ``examples/boundary_pilot/decks/`` (20 box decks and 2 C3 decks) and
    ``pilot_manifest.json``. Every box passes the boundary-proximity gate first. ``--check``
    writes nothing and exits 1 on any drift from the committed files. ``--fallback`` also
    generates the fallback (R′) decks; it needs the user's go-ahead and a ``deviations.json``
    entry. Once the committed manifest lists fallback decks, they stay generated.
    ``--confirm Y,Z,X`` also generates ``CONFIRM_<k>`` decks of the production box of those
    choices (refused when that box was already run); it too needs the user's go-ahead and a
    ``deviations.json`` entry. Once committed, the confirmation stays generated, and a
    different one is refused.

``launch --records-dir DIR``
    From a clean checkout of main, before any run: refuses (exit 1, nothing written) when
    ``git fetch origin main`` fails, the tree is dirty, HEAD is not on ``origin/main``, or DIR
    is inside the repository. Otherwise writes ``DIR/launch.json``.

``record --records-dir DIR --run RUN --kind KIND --run-dir RUNDIR --deck DECK ...``
    After a run: writes ``DIR/records/<name>.json`` (``<RUN>`` for full, control and confirm
    runs, ``<KIND>_<RUN>`` for probes). Refuses to overwrite a record.

``table --records-dir DIR --raw-dir RAW``
    Builds ``pilot_coefficients.parquet`` from ``RAW/<run>/IB_Particle_1.csv``.

``report [--records-dir DIR] [--raw-dir RAW]``
    Refuses records whose pins differ from the current code (unless ``deviations.json`` lists
    the change), checks raw CSVs when given, and writes ``pilot_report.json``.

``figure``
    Writes ``boundary_pilot_figure.png`` with its two sidecars.

``slice --plot-dir DIR [--plot-dir DIR ...]``
    Reads each full and confirmation run's last plotfile from ``DIR/<run>/plt<step>`` and writes
    ``boundary_pilot_slices.png`` (ω_x on the y–z plane at the hinge) with its two sidecars.
    Report-only: it never changes ``pilot_report.json``.

``decision [--check]``
    Rewrites the generated block of ``DECISION.md`` from ``pilot_report.json``. ``--check``
    writes nothing and exits 1 when the block differs.

Every CFD launch needs the user's go-ahead. Usage, from the repository root::

    uv run python scripts/boundary_pilot.py decks --check
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import boundary_pilot_report as rep

REPO = Path(__file__).resolve().parents[1]


def _committed_fallback(pilot_dir: Path) -> bool:
    path = pilot_dir / bp.MANIFEST_NAME
    if not path.is_file():
        return False
    return bool(json.loads(path.read_text(encoding="utf-8")).get("fallback"))


def _committed_confirm(pilot_dir: Path) -> tuple[str, str, str] | None:
    """The committed manifest's confirmation, or None when it has no ``confirm`` key.

    Raises:
        ValueError: If the key is present but not three valid choices (an empty list too:
            dropping a confirmation is a hand edit with a ``deviations.json`` entry).
    """
    path = pilot_dir / bp.MANIFEST_NAME
    if not path.is_file():
        return None
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if "confirm" not in manifest:
        return None
    try:
        return rep.check_confirmation_choices(manifest["confirm"])
    except ValueError as exc:
        raise ValueError(f"the committed manifest's confirm key: {exc}") from exc


def _pilot_dir(args: argparse.Namespace) -> Path:
    return Path(args.repo_root) / bp.PILOT_DIR


def _load_records(folder: Path) -> dict[str, dict]:
    """The records under ``folder``, skipping ``launch*.json``.

    That is its ``records/`` subfolder (a launch records directory, as ``record`` writes it),
    or the folder itself (``examples/boundary_pilot/records``).
    """
    folder = Path(folder)
    if (folder / "records").is_dir():
        folder = folder / "records"
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(folder.glob("*.json"))
        if not p.name.startswith("launch")
    }


def cmd_decks(args: argparse.Namespace) -> int:
    """Generate the pilot files, or with ``--check`` compare them with the committed ones."""
    root = Path(args.repo_root)
    pilot_dir = Path(args.pilot_dir) if args.pilot_dir else root / bp.PILOT_DIR
    try:
        committed = _committed_confirm(pilot_dir)
        confirm = committed
        if args.confirm is not None:
            confirm = rep.check_confirmation_choices(
                rep.parse_confirmation(args.confirm)
            )
            if committed is not None and confirm != committed:
                raise ValueError(
                    f"the committed manifest already confirms {list(committed)}; a pilot "
                    "has one confirmation"
                )
        fallback = args.fallback or _committed_fallback(pilot_dir)
        files = bp.build_pilot_files(root, fallback=fallback)
        if confirm is not None:
            files = rep.add_confirmation_decks(files, root, confirm)
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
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


def cmd_launch(args: argparse.Namespace) -> int:
    """Check the launch checkout and write ``launch.json``."""
    try:
        state = rep.launch(args.repo_root, args.records_dir)
    except rep.LaunchRefused as exc:
        print(f"launch refused: {exc}", file=sys.stderr)
        return 1
    print(f"launch.json written; start_commit {state['start_commit']}")
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    """Build, validate and write one run record."""
    records_dir = Path(args.records_dir)
    try:
        # Parsed and checked as `decks --confirm` parses its choices (spaces stripped).
        confirms = (
            list(rep.check_confirmation_choices(rep.parse_confirmation(args.confirms)))
            if args.confirms is not None
            else None
        )
    except ValueError as exc:
        print(f"refused: --confirms: {exc}", file=sys.stderr)
        return 1
    launch = json.loads((records_dir / "launch.json").read_text(encoding="utf-8"))
    record = rep.build_record(
        run_dir=args.run_dir,
        deck=args.deck,
        run=args.run,
        kind=args.kind,
        launch=launch,
        repo_root=args.repo_root,
        gpu_model=args.gpu_model,
        host=args.host,
        image_digest=args.image_digest,
        overrides=args.override,
        iamrex_label=args.iamrex_label,
        confirms=confirms,
        c4_reference_csv=args.c4_reference,
    )
    name = args.run if args.kind in rep.TABLE_KINDS else f"{args.kind}_{args.run}"
    out = records_dir / "records" / f"{name}.json"
    existing = _load_records(records_dir / "records") if out.parent.is_dir() else {}
    if out.exists() or name in existing:
        print(f"refused: {out} exists (records are evidence)", file=sys.stderr)
        return 1
    # Checked with the records already written (C4's reference, duplicates and confirms are
    # rules about the set) and with real git ancestry of the start commits.
    problems = rep.check_new_record(name, record, existing, repo_root=args.repo_root)
    if problems:
        print("refused:\n" + "\n".join(problems), file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    rep.write_json(out, record)
    print(f"wrote {out}")
    return 0


def cmd_table(args: argparse.Namespace) -> int:
    """Build the coefficient table from the raw CSVs."""
    records = _load_records(Path(args.records_dir or _pilot_dir(args) / "records"))
    raw = Path(args.raw_dir)
    csvs = {run: raw / run / "IB_Particle_1.csv" for run in rep.table_runs(records)}
    missing = [str(p) for p in csvs.values() if not p.is_file()]
    if missing:
        print("missing raw CSVs:\n" + "\n".join(missing), file=sys.stderr)
        return 1
    table = rep.coefficient_table(csvs, records, repo_root=args.repo_root)
    out = Path(args.out or _pilot_dir(args) / "pilot_coefficients.parquet")
    table.to_parquet(out, index=False)
    print(f"wrote {out} ({len(table)} rows)")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    """Check the records against the current code and write ``pilot_report.json``."""
    pilot_dir = _pilot_dir(args)
    records = _load_records(Path(args.records_dir or pilot_dir / "records"))
    deviations_path = pilot_dir / "deviations.json"
    deviations = (
        json.loads(deviations_path.read_text(encoding="utf-8"))
        if deviations_path.is_file()
        else []
    )
    problems = rep.check_records(
        records,
        repo_root=args.repo_root,
        deviations=deviations,
        current=rep.current_pins(args.repo_root),
    )
    table = pd.read_parquet(args.table or pilot_dir / "pilot_coefficients.parquet")
    if args.raw_dir:
        problems += rep.check_raw(
            table, records, args.raw_dir, repo_root=args.repo_root
        )
    if problems:
        print("refused:\n" + "\n".join(problems), file=sys.stderr)
        return 1
    try:
        report = rep.build_report(table, records, repo_root=args.repo_root)
    except rep.RecordsRefused as exc:
        print("refused:\n" + "\n".join(exc.problems), file=sys.stderr)
        return 1
    out = Path(args.out or pilot_dir / "pilot_report.json")
    rep.write_json(out, report)
    print(f"wrote {out}: {report['outcome']} {report['choices']}")
    return 0


def cmd_figure(args: argparse.Namespace) -> int:
    """Draw the pilot figure from ``pilot_report.json``."""
    pilot_dir = _pilot_dir(args)
    report = json.loads((pilot_dir / "pilot_report.json").read_text(encoding="utf-8"))
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=args.repo_root, capture_output=True, text=True
    )
    if head.returncode != 0 or not head.stdout.strip():
        print(
            "refused: git rev-parse HEAD failed; the sidecar needs the commit",
            file=sys.stderr,
        )
        return 1
    paths = rep.write_figure(
        report,
        pilot_dir / "boundary_pilot_figure.png",
        repo_root=args.repo_root,
        git_commit=head.stdout.strip(),
    )
    print("wrote " + ", ".join(str(p) for p in paths.values()))
    return 0


def _git_head(repo_root: str) -> str | None:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo_root, capture_output=True, text=True
    )
    return head.stdout.strip() if head.returncode == 0 and head.stdout.strip() else None


def _refusal(exc: Exception) -> str:
    """The message for a refusal; a KeyError names the missing report entry."""
    if isinstance(exc, KeyError):
        return f"the report has no {exc.args[0]!r} entry"
    return str(exc)


def _read_report(pilot_dir: Path) -> dict:
    path = pilot_dir / "pilot_report.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(report, dict) or not isinstance(report.get("runs"), dict):
        raise ValueError(f"{path} is not a pilot report (an object with a runs object)")
    return report


def cmd_slice(args: argparse.Namespace) -> int:
    """Draw the per-run hinge slice figure from the runs' plotfiles."""
    pilot_dir = Path(args.pilot_dir) if args.pilot_dir else _pilot_dir(args)
    commit = _git_head(args.repo_root)
    if commit is None:
        print(
            "refused: git rev-parse HEAD failed; the sidecar needs the commit",
            file=sys.stderr,
        )
        return 1
    run = None
    try:
        report = _read_report(pilot_dir)
        slices = {}
        for run in rep.slice_runs(report):
            slices[run] = rep.read_hinge_slice(
                run, args.plot_dir, report, repo_root=args.repo_root
            )
        run = None
        paths = rep.write_slice_figure(
            slices,
            report,
            pilot_dir / "boundary_pilot_slices.png",
            repo_root=args.repo_root,
            git_commit=commit,
        )
    except (ValueError, OSError, KeyError) as exc:
        message = _refusal(exc)
        where = "" if run is None or message.startswith(run) else f"{run}: "
        print(f"refused: {where}{message}", file=sys.stderr)
        return 1
    print("wrote " + ", ".join(str(p) for p in paths.values()))
    return 0


def cmd_decision(args: argparse.Namespace) -> int:
    """Rewrite (or check) the generated block of DECISION.md."""
    pilot_dir = Path(args.pilot_dir) if args.pilot_dir else _pilot_dir(args)
    path = pilot_dir / "DECISION.md"
    try:
        report = _read_report(pilot_dir)
        current = rep.decision_region(path.read_text(encoding="utf-8"))
        block = rep.decision_block(report)
        if args.check:
            if current != block:
                print(
                    f"{path}: the generated block differs from the report",
                    file=sys.stderr,
                )
                return 1
            print(f"{path}: the generated block matches the report")
            return 0
        changed = rep.write_decision_block(path, report)
    except (ValueError, OSError, KeyError) as exc:
        print(f"refused: {_refusal(exc)}", file=sys.stderr)
        return 1
    print(f"{'wrote' if changed else 'unchanged'} {path}")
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
    decks.add_argument(
        "--confirm",
        default=None,
        metavar="Y,Z,X",
        help="also generate the CONFIRM decks of these choices (after the user's go-ahead)",
    )
    decks.add_argument("--pilot-dir", default=None, help=argparse.SUPPRESS)
    decks.set_defaults(func=cmd_decks)

    launch = sub.add_parser("launch", help="check the checkout and write launch.json")
    launch.add_argument("--records-dir", required=True, help="outside the repository")
    launch.set_defaults(func=cmd_launch)

    record = sub.add_parser("record", help="write one run record")
    record.add_argument("--records-dir", required=True)
    record.add_argument("--run", required=True, help="e.g. R_s55, C3_val, CONFIRM_s55")
    record.add_argument("--kind", required=True, choices=rep.KINDS)
    record.add_argument("--run-dir", required=True)
    record.add_argument(
        "--deck", required=True, help="the committed pilot deck that ran"
    )
    record.add_argument("--gpu-model", required=True, help='e.g. "NVIDIA A40"')
    record.add_argument("--host", required=True, help="e.g. gh-04 or cluster")
    record.add_argument("--image-digest", required=True, help="sha256:<64 hex>")
    record.add_argument("--override", action="append", default=[], help="max_step=400")
    record.add_argument(
        "--iamrex-label", default=None, help="docker image inspect label"
    )
    record.add_argument(
        "--confirms", default=None, help="y,z,x choices of a confirm run"
    )
    record.add_argument(
        "--c4-reference", default=None, help="gh-04 probe CSV (c4_probe)"
    )
    record.set_defaults(func=cmd_record)

    table = sub.add_parser("table", help="build pilot_coefficients.parquet")
    table.add_argument("--records-dir", default=None)
    table.add_argument("--raw-dir", required=True)
    table.add_argument("--out", default=None)
    table.set_defaults(func=cmd_table)

    report = sub.add_parser("report", help="write pilot_report.json")
    report.add_argument("--records-dir", default=None)
    report.add_argument("--raw-dir", default=None)
    report.add_argument("--table", default=None)
    report.add_argument("--out", default=None)
    report.set_defaults(func=cmd_report)

    figure = sub.add_parser("figure", help="draw the figure and its sidecars")
    figure.set_defaults(func=cmd_figure)

    slices = sub.add_parser(
        "slice", help="draw the per-run hinge slice figure (report-only)"
    )
    slices.add_argument(
        "--plot-dir",
        action="append",
        required=True,
        help="a folder holding <run>/plt<step> (repeat for several)",
    )
    slices.add_argument("--pilot-dir", default=None, help=argparse.SUPPRESS)
    slices.set_defaults(func=cmd_slice)

    decision = sub.add_parser(
        "decision", help="rewrite the generated block of DECISION.md"
    )
    decision.add_argument(
        "--check",
        action="store_true",
        help="exit 1 when the block differs; write nothing",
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
