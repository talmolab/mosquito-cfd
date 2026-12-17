"""Command-line helpers for the ``/weekly-report`` command (OpenSpec ``add-weekly-report-command``).

Subcommands (all print JSON on success; every error is one line on stderr and a nonzero exit):

    window   --reports-dir DIR --date YYYY-MM-DD
    init     --reports-dir DIR --date YYYY-MM-DD [--overwrite-draft]
    classify FILE|- [--start YYYY-MM-DD --end YYYY-MM-DD]
    lint     FOLDER SPEC.json
    deck     FOLDER SPEC.json [--deck-style DIR] [--preview DIR] [--plan-only]
    metadata FOLDER SPEC.json [--repo PATH] [--deck-style DIR]

``classify`` reads the JSON that ``gh pr list/view --json number,title,url,mergedAt,files``
prints; this script never runs ``gh`` or touches the network. There is no default reports
directory: the command passes ``--reports-dir`` explicitly.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from mosquito_cfd import weekly_report as wr

REPO_ROOT = Path(__file__).resolve().parents[1]
CHECK_SCRIPT = REPO_ROOT / "scripts" / "weekly_report_deck_check.ps1"
NODE_TIMEOUT_S = 120
NODE_VERSION_TIMEOUT_S = 10
CHECK_TIMEOUT_S = 300
# The packages the helper loads, whose installed version must equal package-lock.json's.
HELPER_PACKAGES = ("pptxgenjs", "jszip")
# The helper's package.json says "engines": {"node": "22.x"}.
NODE_MAJOR = 22
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# The line of Node's stderr that names the error: Error, TypeError, SyntaxError, ...
_NODE_ERROR_LINE = re.compile(r"[A-Za-z]*Error\b")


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


def _locked_versions(path: Path) -> dict[str, str]:
    """``{package: version}`` from an npm lock file's ``packages`` table."""
    try:
        packages = json.loads(path.read_text(encoding="utf-8")).get("packages", {})
    except (OSError, ValueError, AttributeError) as exc:
        raise CliError(f"cannot read {path}: {exc}") from exc
    return {
        key.removeprefix("node_modules/"): entry.get("version")
        for key, entry in packages.items()
        if key.startswith("node_modules/") and isinstance(entry, dict)
    }


def _node_major_ok(node: str) -> str:
    """Preflight: ``node --version`` is ``v22.x.y``, the helper's engines range; returns it."""
    wanted = f"Node {NODE_MAJOR}"
    try:
        proc = subprocess.run(
            [node, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=NODE_VERSION_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as exc:
        raise CliError(
            f"node --version timed out; the deck helper needs {wanted}"
        ) from exc
    version = (proc.stdout or "").strip()
    if proc.returncode != 0 or not version:
        raise CliError(f"node --version failed; the deck helper needs {wanted}")
    if not re.fullmatch(rf"v{NODE_MAJOR}\.[0-9]+\.[0-9]+", version):
        raise CliError(f"node {version} is on PATH but the deck helper needs {wanted}")
    return version


# The package files a build runs; each must be tracked by the stamped checkout.
PACKAGE_FILES = ("__init__.py", "weekly_report.py", "weekly_report_deck.py")
# The scripts a build runs, in ``script_root/scripts``; each must be tracked there too.
SCRIPT_FILES = ("weekly_report.py", "weekly_report_deck_check.ps1")


def _git_top(path: Path) -> Path | None:
    """The top folder of the git checkout holding ``path``, or None outside one."""
    proc = wr._run_git(path, "rev-parse", "--show-toplevel")
    top = proc.stdout.decode().strip() if proc.returncode == 0 else ""
    return Path(top).resolve() if top else None


def _code_checkout(package: Path | None = None, script_root: Path = REPO_ROOT) -> Path:
    """The git checkout whose ``mosquito_cfd`` package builds the plan: the checkout to stamp.

    Args:
        package: The imported package's folder (default: that of ``mosquito_cfd``).
        script_root: The checkout holding this script and the deck-check script.

    Raises:
        CliError: the package is not in a git checkout; its files are not all tracked there
            (a non-editable install copies them where git does not track them, so the
            checkout's commit would name code that did not run); or the checkout is not the
            one holding this script (whose scripts build and check the deck); or this script
            or the deck-check script is not tracked there (a copy in an ignored folder).
        RuntimeError: git could not be started.
    """
    package = Path(wr.__file__).resolve().parent if package is None else package
    top = _git_top(package)
    if top is None:
        raise CliError(
            f"the mosquito_cfd package at {package} is not in a git checkout, so the "
            "build cannot be stamped; install it editable from its checkout"
        )
    tracked = wr._run_git(package, "ls-files", "--error-unmatch", "--", *PACKAGE_FILES)
    if tracked.returncode != 0:
        raise CliError(
            f"the mosquito_cfd package at {package} is not tracked by the checkout {top} "
            "(an installed copy?), so the stamp would not name the code that runs; install "
            "it editable from its checkout"
        )
    script_top = _git_top(Path(script_root))
    if script_top != top:
        raise CliError(
            f"this script is in {script_top or script_root} but the mosquito_cfd it imports "
            f"is in {top}; run the script of the checkout whose package runs"
        )
    # git reads the names from the scripts folder itself, so a copy is checked as itself.
    scripts = Path(script_root) / "scripts"
    tracked = wr._run_git(scripts, "ls-files", "--error-unmatch", "--", *SCRIPT_FILES)
    if tracked.returncode != 0:
        raise CliError(
            f"a script in {scripts} is not tracked by the checkout {top} (a copy?), so "
            "the stamp would not name the code that runs; run the checkout's own scripts"
        )
    return top


def _build_preflight(helper: Path) -> tuple[str, str, dict[str, Any]]:
    """Node 22, PowerShell, the helper's installed packages and the build stamp's state.

    Returns both programs and ``{"tool_versions", "deck_style", "mosquito_cfd"}`` for
    ``build.json``, read now so that a machine that cannot record the build refuses before
    anything is written. ``mosquito_cfd`` is the commit and dirty state of the checkout whose
    ``mosquito_cfd`` package is running (``_code_checkout``), so the stamp names the code that
    made the plan and images.
    """
    mosquito, _ = wr.mosquito_state(_code_checkout())
    node = shutil.which("node")
    if node is None:
        raise CliError(
            f"node is not on PATH; install Node {NODE_MAJOR} to build the deck"
        )
    powershell = shutil.which("powershell")
    if powershell is None:
        raise CliError(
            "powershell (Windows PowerShell) is not on PATH; the deck check needs it"
        )
    node_version = _node_major_ok(node)
    fix = f"run `npm ci --ignore-scripts` in {helper}"
    installed_lock = helper / "node_modules" / ".package-lock.json"
    if not installed_lock.is_file():
        raise CliError(f"the deck-style helper's {installed_lock} is missing; {fix}")
    wanted = _locked_versions(helper / "package-lock.json")
    installed = _locked_versions(installed_lock)
    for name in HELPER_PACKAGES:
        if wanted.get(name) is None or installed.get(name) != wanted[name]:
            raise CliError(
                f"{name} {installed.get(name)} is installed but package-lock.json pins "
                f"{wanted.get(name)}; {fix}"
            )
    versions = wr._tool_versions(helper, node_version=node_version)
    for key in wr.DECK_TOOL_KEYS:
        if versions[key] == wr.NOT_INSTALLED:
            raise CliError(
                f"{key} is not installed, so the build cannot be recorded; {fix}"
            )
    stamp = {
        "tool_versions": versions,
        "deck_style": wr.deck_style_state(helper),
        "mosquito_cfd": mosquito,
    }
    return node, powershell, stamp


def _node_error(stderr: str) -> str:
    """The line of Node's stderr that names the error.

    The first line that starts with a word ending in ``Error`` (``Error``, ``TypeError``, ...),
    else the last line.
    """
    lines = [line.strip() for line in (stderr or "").splitlines() if line.strip()]
    for line in lines:
        if _NODE_ERROR_LINE.match(line):
            return line
    return lines[-1] if lines else "no error output"


def _run_node(node: str, folder: Path, helper: Path, temp: Path) -> None:
    env = {**os.environ, "NODE_PATH": str(helper / "node_modules")}
    try:
        proc = subprocess.run(
            [node, "make_deck.js", str(temp)],
            cwd=str(folder),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=NODE_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as exc:
        raise CliError(
            f"node make_deck.js timed out after {NODE_TIMEOUT_S} s building the deck"
        ) from exc
    if proc.returncode != 0:
        raise CliError(f"node make_deck.js failed: {_node_error(proc.stderr)}")
    if not temp.is_file():
        raise CliError(f"node make_deck.js exited 0 but wrote no deck at {temp}")


def _run_check(powershell: str, temp: Path, out: Path, preview: Path) -> Any:
    args = [
        powershell,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(CHECK_SCRIPT),
        "-Deck",
        str(temp),
        "-Out",
        str(out),
        "-Preview",
        str(preview),
    ]
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CHECK_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as exc:
        raise CliError(
            f"PowerPoint did not respond within {CHECK_TIMEOUT_S} s; close any PowerPoint "
            "dialog and run deck again. If PowerPoint stays stuck, save your work first: "
            "ending POWERPNT in Task Manager closes every open presentation"
        ) from exc
    if proc.returncode == 2:
        raise CliError("PowerPoint is not available")
    if proc.returncode != 0:
        lines = [line for line in (proc.stderr or "").splitlines() if line.strip()]
        detail = lines[-1].strip() if lines else f"exit {proc.returncode}"
        raise CliError(f"the deck check script failed: {detail}")
    try:
        return json.loads(out.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise CliError(f"the deck check script wrote no readable JSON: {exc}") from exc


def _remove_temp(path: Path) -> bool:
    """Remove a temporary deck; ``False`` when it is still there (PowerPoint holds it)."""
    try:
        os.remove(path)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def _remove_temps(temp: Path) -> list[Path]:
    """Remove ``temp`` and the helper's own ``<temp>.tmp-*``; return those still there."""
    paths = [temp, *sorted(temp.parent.glob(f"{temp.name}.tmp-*"))]
    return [path for path in paths if not _remove_temp(path)]


def _check_week_script(folder: Path, helper: Path, deck: Any) -> None:
    """Refuse a ``make_deck.js`` that does not take ``buildWeeklyDeck`` from this helper."""
    script = folder / "make_deck.js"
    if not script.exists():
        return
    try:
        text = script.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise CliError(f"cannot read {script}: {exc}") from exc
    wanted = (helper / "house_style.js").resolve()
    found = deck.week_script_helper(text, folder)
    if found is None:
        raise CliError(
            f"{script} has no require of buildWeeklyDeck from {wanted} that can be read; "
            "fix its require line, or delete it to have it written again"
        )
    if os.path.normcase(found) != os.path.normcase(wanted):
        raise CliError(
            f"{script} requires {found}, not {wanted}; fix its require line, or delete it "
            "to have it written again"
        )


def _build_deck(
    deck: Any,
    plan: dict[str, Any],
    folder: Path,
    helper: Path,
    tools: tuple[str, str, dict[str, Any]],
    preview_arg: Path | None,
) -> dict[str, Any]:
    """Steps 7 to 12: Node, the check, the comparison, the move, and the build stamp."""
    node, powershell, stamp = tools
    folder = folder.resolve()
    temp = folder / f".report-{uuid.uuid4().hex}.pptx"
    work = Path(tempfile.mkdtemp(prefix="weekly-report-check-"))
    preview = (
        preview_arg.resolve()
        if preview_arg is not None
        else Path(tempfile.mkdtemp(prefix="weekly-report-preview-"))
    )
    target = folder / "report.pptx"
    try:
        _run_node(node, folder, helper, temp)
        observed = _run_check(powershell, temp, work / "observed.json", preview)
        problems, extra = deck.compare_deck(plan, observed)
        problems += deck.compare_media(plan, folder, temp)
        if problems:
            raise CliError(
                f"the deck does not match its plan ({len(problems)} problem(s)): "
                + "; ".join(problems)
            )
        try:
            os.replace(temp, target)
        except OSError as exc:
            raise CliError(
                f"cannot replace {target} (is it open in PowerPoint?): {exc}"
            ) from exc
    except BaseException as exc:
        if preview_arg is None:
            shutil.rmtree(preview, ignore_errors=True)
        left = _remove_temps(temp)
        if left:
            raise CliError(
                f"{_one_line(exc)}; the temporary deck could not be removed and is left "
                f"at {', '.join(str(path) for path in left)}"
            ) from exc
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
    wr.write_build_stamp(folder, **stamp)
    return {
        "deck": str(target),
        "uri": target.as_uri(),
        "preview": str(preview),
        "extra_slides": extra,
    }


def cmd_deck(args: argparse.Namespace) -> int:
    """Write the plan, its math images and make_deck.js; then build and check the deck."""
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
    _check_week_script(folder, helper, deck)
    _text_font_ok()
    tools = None if args.plan_only else _build_preflight(helper)
    if tools is not None:
        tools[2]["spec"] = spec
    # Build and render everything before writing deck.json: a refused deck writes nothing.
    plan = json.loads(deck.plan_json(deck.build_plan(folder, spec, window=window)))
    deck.write_math_images(folder, plan)
    plan_path = deck.save_plan(folder, plan)
    deck.write_week_script(folder, helper)
    if tools is None:
        _emit({"plan": str(plan_path.resolve())})
        return 0
    _emit(_build_deck(deck, plan, folder, helper, tools, args.preview))
    return 0


def cmd_metadata(args: argparse.Namespace) -> int:
    """Validate SPEC.json and write metadata.json with both repos' state."""
    spec = _read_json(args.spec)
    folder = Path(args.folder)
    helper = _helper_dir(folder, args.deck_style)
    vault = wr.vault_state(folder, helper)
    deck_style = wr.deck_style_state(helper)
    repo = _code_checkout() if args.repo is None else args.repo
    mosquito, main_commit = wr.mosquito_state(repo)
    meta = wr.build_metadata(
        folder,
        spec,
        now=datetime.now(UTC),
        repos={"mosquito_cfd": mosquito, "vault": vault},
        main_commit=main_commit,
        deck_style=deck_style,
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
    p.add_argument(
        "--preview",
        type=Path,
        help="the folder for the slide PNGs (default: a new temporary folder)",
    )
    p.set_defaults(handler=cmd_deck)

    p = sub.add_parser("metadata")
    p.add_argument("folder")
    p.add_argument("spec")
    p.add_argument("--repo", type=Path, default=None)
    p.add_argument(
        "--deck-style",
        type=Path,
        help="the vault deck helper folder (default: deck-style/ at the folder's git root)",
    )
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
