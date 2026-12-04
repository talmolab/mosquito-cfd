r"""Record a domain-study run (OpenSpec change add-settling-domain-check, #204).

``record --name NAME --run-dir DIR [--probe]``
    After the run, from the clean checkout it was launched from (``launch`` is
    ``scripts/record_settling_run.py launch``, reused unchanged). Derives the provenance from git
    (``settling.git_provenance`` for #192's files, ``settling_domain.study_provenance`` for the
    study's), builds the record with ``settling.build_run_record`` (unchanged), relabels the
    corpus comparison outside the current domain, adds C5 to ``current`` long runs, counts the
    field output, validates with ``settling.validate_run_record`` and
    ``settling_domain.validate_study_record``, and writes ``DIR/record.json``.

The probe (``--probe``, name ``probe_large_s55_f115_p30``) is recorded through a temporary
manifest view, outside the checkout, that lists only the probe as a run.

Records are written into the run directory, which must be outside the checkout or under a
git-ignored ``runs/`` folder (the same rule ``launch`` applies): a new untracked file in the
study folder would make the checkout dirty and refuse the next launch. Each record travels with its run
directory to ``Z:``; the results PR copies it to ``records/`` (or ``probes/``).

Any problem exits 1 with a one-line message, no traceback and no file written. An existing
``record.json`` is never overwritten.

Usage, from the repository root::

    uv run python scripts/record_settling_run.py launch --run-dir <DIR>
    # ... run the container, writing command.txt and hardware.json into <DIR> ...
    uv run python scripts/record_domain_run.py record --name large_s55_f115_p30 --run-dir <DIR>
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from mosquito_cfd.force_surrogate.settling import (
    build_run_record,
    git_provenance,
    validate_run_record,
)
from mosquito_cfd.force_surrogate.settling_domain import (
    STUDY_DIR,
    adjust_record,
    c5_control,
    field_output,
    record_kind,
    study_provenance,
    validate_study_record,
)

IAMREX_LABEL = "com.mosquito-cfd.iamrex-commit"


class RecordError(Exception):
    """A refusal: printed as one line, nothing written."""


def _iamrex_label_from_docker(image: str) -> str:
    """The image's IAMReX commit label, from ``docker image inspect``."""
    try:
        proc = subprocess.run(
            [
                "docker",
                "image",
                "inspect",
                image,
                "--format",
                '{{index .Config.Labels "' + IAMREX_LABEL + '"}}',
            ],
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        raise RecordError(f"cannot run docker image inspect ({exc})") from exc
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RecordError(
            f"cannot read {IAMREX_LABEL} of {image} with docker ({proc.stderr.strip()})"
        )
    return proc.stdout.strip()


# Looked up at call time, so tests can stand in for docker.
_iamrex_label = _iamrex_label_from_docker


def _entry(manifest: dict, name: str, *, probe: bool) -> dict:
    groups = {
        "run": manifest.get("runs", []) + manifest.get("controls", []),
        "probe": manifest.get("probes", []),
    }
    found = {
        kind: [e for e in entries if e["name"] == name]
        for kind, entries in groups.items()
    }
    if not found["run"] and not found["probe"]:
        raise RecordError(
            f"{name!r} is not a run, control or probe in the study manifest"
        )
    if probe and not found["probe"]:
        raise RecordError(
            f"--probe given, but {name!r} is a run or control, not a probe"
        )
    if not probe and found["probe"]:
        raise RecordError(f"{name!r} is a probe: pass --probe")
    return (found["probe"] if probe else found["run"])[0]


def _required(run_dir: Path, name: str) -> Path:
    path = run_dir / name
    if not path.is_file():
        raise RecordError(f"{name} is missing from {run_dir}")
    return path


def build_record(
    *, name: str, run_dir: Path, repo_root: Path, probe: bool
) -> tuple[dict, dict]:
    """Build and validate a study record; return it and its manifest entry.

    Raises:
        RecordError: On any problem (nothing is written).
    """
    study_dir = repo_root / STUDY_DIR
    manifest = json.loads(
        (study_dir / "settling_manifest.json").read_text(encoding="utf-8")
    )
    entry = _entry(manifest, name, probe=probe)
    for required in (
        "IB_Particle_1.csv",
        "run.log",
        "command.txt",
        Path(entry["deck"]).name,
    ):
        _required(run_dir, required)
    launch = json.loads(_required(run_dir, "launch.json").read_text(encoding="utf-8"))
    hardware = json.loads(
        _required(run_dir, "hardware.json").read_text(encoding="utf-8")
    )
    provenance = git_provenance(repo_root, launch=launch)
    study = study_provenance(repo_root, launch=launch)
    iamrex = _iamrex_label(entry["image"])
    try:
        if probe:
            # A manifest view outside the checkout, listing only the probe as a run, so the
            # unchanged build_run_record finds it.
            with tempfile.TemporaryDirectory() as view:
                (Path(view) / "settling_manifest.json").write_text(
                    json.dumps({"runs": [entry], "controls": []}),
                    encoding="utf-8",
                    newline="\n",
                )
                record = build_run_record(
                    run_dir,
                    name=name,
                    settling_dir=view,
                    repo_root=repo_root,
                    provenance=provenance,
                    iamrex_commit=iamrex,
                    hardware=hardware,
                )
        else:
            record = build_run_record(
                run_dir,
                name=name,
                settling_dir=study_dir,
                repo_root=repo_root,
                provenance=provenance,
                iamrex_commit=iamrex,
                hardware=hardware,
            )
    except ValueError as exc:
        raise RecordError(str(exc)) from exc
    record = adjust_record(record, entry)
    if record_kind(entry) == "current":
        record["controls"]["C5"] = c5_control(
            run_dir / "IB_Particle_1.csv", entry, repo_root=repo_root
        )
    record.update(study)
    record["field_output"] = field_output(run_dir)
    problems = validate_run_record(record, entry) + validate_study_record(
        record, entry, study_dir=study_dir
    )
    if problems:
        raise RecordError("; ".join(problems))
    return record, entry


def _ignored(repo_root: Path, path: Path) -> bool:
    """Whether git ignores ``path`` (inside ``repo_root``), as ``launch`` checks run dirs."""
    proc = subprocess.run(
        [
            "git",
            "check-ignore",
            "-q",
            "--no-index",
            path.relative_to(repo_root).as_posix(),
        ],
        cwd=repo_root,
        capture_output=True,
    )
    return proc.returncode == 0


def _record(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    run_dir = args.run_dir.resolve()
    out = run_dir / "record.json"
    try:
        if out.exists():
            raise RecordError(f"refusing to overwrite {out}")
        if run_dir.is_relative_to(repo_root) and not _ignored(repo_root, out):
            raise RecordError(
                f"{run_dir} is inside the checkout and not ignored by git; a record there "
                "would make the checkout dirty. Use a directory outside the checkout or "
                "under an ignored runs/ folder (as `launch` requires)"
            )
        record, _ = build_record(
            name=args.name, run_dir=run_dir, repo_root=repo_root, probe=args.probe
        )
        text = json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n"
    except (
        RecordError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        message = " ".join(str(exc).split())
        print(f"record not written: {message}")
        return 1
    out.write_text(text, encoding="utf-8", newline="\n")
    for control, result in record["controls"].items():
        print(f"{control}: {'passed' if result['passed'] else 'FAILED'}")
    print(f"wrote {out}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``record`` subcommand."""
    parser = argparse.ArgumentParser(description="Record a domain-study run.")
    sub = parser.add_subparsers(dest="command", required=True)
    record = sub.add_parser("record", help="write <run-dir>/record.json after the run")
    record.add_argument("--name", required=True)
    record.add_argument("--run-dir", required=True, type=Path)
    record.add_argument("--probe", action="store_true")
    record.add_argument("--repo-root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    return _record(args)


if __name__ == "__main__":
    sys.exit(main())
