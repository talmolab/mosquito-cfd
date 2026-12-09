"""Command-line helpers for the ``/weekly-report`` command (OpenSpec ``add-weekly-report-command``).

Subcommands (all print JSON on success; every error is one line on stderr and a nonzero exit):

    window   --reports-dir DIR --date YYYY-MM-DD
    init     --reports-dir DIR --date YYYY-MM-DD [--overwrite-draft]
    classify FILE|- [--start YYYY-MM-DD --end YYYY-MM-DD]
    lint     FOLDER SPEC.json
    deck     FOLDER SPEC.json [--deck-style DIR] [--plan-only]
    metadata FOLDER SPEC.json [--repo PATH]

``classify`` reads the JSON that ``gh pr list/view --json number,title,url,mergedAt,files``
prints; this script never runs ``gh`` or touches the network. There is no default reports
directory: the command passes ``--reports-dir`` explicitly.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess  # noqa: F401  (patched by tests to prove no gh call is made)
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from mosquito_cfd import weekly_report as wr

REPO_ROOT = Path(__file__).resolve().parents[1]
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class CliError(Exception):
    """An expected failure: reported as one stderr line, never a traceback."""


def _iso_date(text: str | None) -> date | None:
    """Strict ``YYYY-MM-DD``; validated in the handler so errors stay one stderr line."""
    if text is None:
        return None
    if not _ISO_DATE.fullmatch(text):
        raise CliError(f"date {text!r} is not YYYY-MM-DD")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise CliError(f"date {text!r} is not a calendar date") from exc


def _emit(data: Any) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None and getattr(sys.stdout, "encoding", "").lower() != "utf-8":
        sys.stdout.flush()
        buffer.write(text.encode("utf-8"))
        buffer.flush()
    else:
        sys.stdout.write(text)


def _read_json(path_or_dash: str) -> Any:
    try:
        if path_or_dash == "-":
            raw = (
                sys.stdin.buffer.read()
                if hasattr(sys.stdin, "buffer")
                else sys.stdin.read()
            )
            text = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
        else:
            text = Path(path_or_dash).read_text(encoding="utf-8-sig")
        return json.loads(text)
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError(f"cannot read JSON from {path_or_dash}: {exc}") from exc


def _window_json(window: wr.ReportWindow) -> dict[str, str]:
    return {
        "start": window.start.isoformat(),
        "end": window.end.isoformat(),
        "start_source": window.start_source,
    }


def cmd_window(args: argparse.Namespace) -> int:
    """Print the report window as JSON."""
    _emit(_window_json(wr.report_window(args.reports_dir, args.date)))
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    """Create the report folder and print it with its window."""
    folder, window, kept = wr.init_report_folder(
        args.reports_dir, args.date, overwrite_draft=args.overwrite_draft
    )
    _emit({"folder": str(folder.resolve()), **_window_json(window), "kept": kept})
    return 0


def _row_files(row: dict[str, Any], index: int) -> list[str]:
    if "files" not in row:
        raise CliError(f"gh row {index} (#{row.get('number')}) lacks 'files'")
    files = row["files"]
    if not isinstance(files, list):
        raise CliError(f"gh row {index} (#{row.get('number')}) 'files' is not a list")
    return [f["path"] if isinstance(f, dict) else str(f) for f in files]


def cmd_classify(args: argparse.Namespace) -> int:
    """Split gh PR rows into included, excluded and out-of-window."""
    if (args.start is None) != (args.end is None):
        raise CliError("classify needs both --start and --end, or neither")
    window = (
        wr.ReportWindow(args.start, args.end, "given")
        if args.start is not None
        else None
    )
    data = _read_json(args.file)
    rows = data if isinstance(data, list) else [data]
    included, excluded, outside = [], [], []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise CliError(f"gh row {index} is not an object")
        for key in ("number", "title", "url", "mergedAt"):
            if key not in row:
                raise CliError(f"gh row {index} (#{row.get('number')}) lacks '{key}'")
        files = _row_files(row, index)
        if window is not None:
            merged = datetime.fromisoformat(row["mergedAt"].replace("Z", "+00:00"))
            if not wr.in_window(merged, window):
                outside.append(row["number"])
                continue
        decision, reason = wr.classify_pr(row["title"], files)
        entry = {"number": row["number"], "title": row["title"], "url": row["url"]}
        if decision == "include":
            included.append(entry)
        else:
            excluded.append({**entry, "reason": reason})
    _emit({"included": included, "excluded": excluded, "out_of_window": outside})
    return 0


def cmd_lint(args: argparse.Namespace) -> int:
    """Lint report.md against SPEC.json; never touches metadata.json."""
    spec = _read_json(args.spec)
    path = Path(args.folder) / "report.md"
    try:
        report = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise CliError(f"cannot read {path}: {exc}") from exc
    problems = wr.lint_report(report, spec)
    _emit({"problems": problems})
    if problems:
        print(f"weekly_report: lint found {len(problems)} problem(s)", file=sys.stderr)
        return 1
    return 0


def _helper_dir(folder: Path, given: Path | None) -> Path:
    """The vault deck helper: ``--deck-style``, or ``deck-style/`` at the folder's git root."""
    if given is not None:
        helper = given
    else:
        proc = subprocess.run(
            ["git", "-C", str(folder), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            env=wr._git_env(),
        )
        if proc.returncode != 0:
            raise CliError(
                f"no --deck-style given and {folder} is not in a git repo, so the "
                "deck-style helper folder cannot be found"
            )
        helper = Path(proc.stdout.strip()) / "deck-style"
    if not helper.is_dir():
        raise CliError(f"the deck-style helper folder is missing: {helper}")
    return helper.resolve()


def _text_font_ok() -> None:
    """Preflight: the slide text font resolves (the math images need it)."""
    from matplotlib import font_manager

    try:
        resolved = Path(
            font_manager.findfont(
                font_manager.FontProperties(family=wr.REPORT_TEXT_FONT),
                fallback_to_default=False,
            )
        )
    except ValueError as exc:
        raise CliError(
            f"the slide text font {wr.REPORT_TEXT_FONT} is not installed"
        ) from exc
    if not resolved.name.lower().startswith(wr.REPORT_TEXT_FONT_FILE):
        raise CliError(
            f"the slide text font {wr.REPORT_TEXT_FONT} resolves to {resolved.name}"
        )


def cmd_deck(args: argparse.Namespace) -> int:
    """Write the slide plan, its math images and make_deck.js (the deck build comes later)."""
    from mosquito_cfd import weekly_report_deck as deck

    spec = _read_json(args.spec)
    folder = Path(args.folder)
    report_date = spec.get("report_date") if isinstance(spec, dict) else None
    day = _iso_date(report_date if isinstance(report_date, str) else "")
    if folder.resolve().name != report_date:
        raise CliError(
            f"spec.report_date is {report_date} but the report folder is named "
            f"{folder.resolve().name}"
        )
    window = wr.report_window(folder.resolve().parent, day)
    helper = _helper_dir(folder, args.deck_style)
    _text_font_ok()
    if not args.plan_only:
        raise CliError(
            "the deck build (Node and the PowerPoint check) arrives in a later commit; "
            "run with --plan-only"
        )
    plan_path = deck.write_plan(folder, spec, window=window)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    deck.write_math_images(folder, plan)
    deck.write_week_script(folder, helper)
    _emit({"plan": str(plan_path.resolve())})
    return 0


def cmd_metadata(args: argparse.Namespace) -> int:
    """Validate SPEC.json and write metadata.json with both repos' state."""
    spec = _read_json(args.spec)
    folder = Path(args.folder)
    vault = wr.vault_state(folder)
    mosquito, main_commit = wr.mosquito_state(args.repo)
    meta = wr.build_metadata(
        folder,
        spec,
        now=datetime.now(UTC),
        repos={"mosquito_cfd": mosquito, "vault": vault},
        main_commit=main_commit,
    )
    _emit(
        {
            "metadata": str((folder / "metadata.json").resolve()),
            "window": meta["window"],
        }
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    """The argument parser for every subcommand."""
    parser = argparse.ArgumentParser(
        prog="weekly_report", description=__doc__.splitlines()[0]
    )
    sub = parser.add_subparsers(dest="command", required=True)

    for name, handler in (("window", cmd_window), ("init", cmd_init)):
        p = sub.add_parser(name)
        p.add_argument("--reports-dir", required=True, type=Path)
        p.add_argument("--date", required=True)
        if name == "init":
            p.add_argument("--overwrite-draft", action="store_true")
        p.set_defaults(handler=handler)

    p = sub.add_parser("classify")
    p.add_argument("file")
    p.add_argument("--start")
    p.add_argument("--end")
    p.set_defaults(handler=cmd_classify)

    p = sub.add_parser("lint")
    p.add_argument("folder")
    p.add_argument("spec")
    p.set_defaults(handler=cmd_lint)

    p = sub.add_parser("deck")
    p.add_argument("folder")
    p.add_argument("spec")
    p.add_argument(
        "--deck-style",
        type=Path,
        help="the vault deck helper folder (default: deck-style/ at the folder's git root)",
    )
    p.add_argument(
        "--plan-only",
        action="store_true",
        help="write deck.json, the math images and make_deck.js, and stop",
    )
    p.set_defaults(handler=cmd_deck)

    p = sub.add_parser("metadata")
    p.add_argument("folder")
    p.add_argument("spec")
    p.add_argument("--repo", type=Path, default=REPO_ROOT)
    p.set_defaults(handler=cmd_metadata)
    return parser


def _one_line(message: str) -> str:
    return " ".join(str(message).split())


def main(argv: list[str] | None = None) -> int:
    """Run one subcommand; return its exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        for key in ("date", "start", "end"):
            if hasattr(args, key):
                setattr(args, key, _iso_date(getattr(args, key)))
        return args.handler(args)
    except (
        CliError,
        ValueError,
        RuntimeError,
        OSError,
        TypeError,
        ImportError,
        LookupError,
    ) as exc:
        print(f"weekly_report: error: {_one_line(exc)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
