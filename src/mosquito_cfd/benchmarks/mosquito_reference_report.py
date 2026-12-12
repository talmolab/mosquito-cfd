"""Mosquito reference pilot: pins, launch, run records, report, decision block, protected files.

OpenSpec change ``add-mosquito-reference-point`` (advances #201, #237, #79), capability
``mosquito-reference-pilot``. This module is **not gated**: it holds the plumbing around the
gated rule in :mod:`mosquito_cfd.benchmarks.mosquito_reference` (spec requirements "Pilot runs
carry provenance and pins", "Reported diagnostics do not enter the outcome" and "The pilot is
isolated and frozen").

The pin machinery is the boundary pilot's (:mod:`boundary_pilot_report`), reused: its
``dependency_hashes``, ``references``, ``_find_definition``, ``module_source``, ``write_json``,
``parse_run_log`` and ``_deviation_ok``. Only the gated module and its pins differ.
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd import flight_scale as fs
from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks import mosquito_reference as mr
from mosquito_cfd.benchmarks.wing_convergence import (
    wing_grid_convergence_from_body_forces,
)
from mosquito_cfd.force_surrogate import settling
from mosquito_cfd.force_surrogate.dataset import deduplicate_init_iter_rows

GATED_MODULE = "mosquito_cfd.benchmarks.mosquito_reference"
SourceProvider = Callable[[str], str]
Runner = Callable[..., "subprocess.CompletedProcess"]
UPSTREAM = "origin/main"

# --------------------------------------------------------------------------- pins


def closure_problems_for(
    gated_module: str,
    functions: Iterable[str],
    classes: Iterable[str],
    constants: Iterable[str],
) -> list[str]:
    """What the pins of ``gated_module`` miss.

    Every ``mosquito_cfd`` function, class or constant that the gated module or a pinned
    definition uses, and that is neither pinned nor in the gated module. It is
    ``boundary_pilot_report.closure_problems`` with the gated module as an argument, built on the
    same ``references`` and ``_find_definition``.
    """
    functions, classes, constants = set(functions), set(classes), set(constants)
    pinned = {"function": functions, "class": classes, "constant": constants}
    roots: list[tuple[str, ast.AST]] = [
        (gated_module, ast.parse(bpr.module_source(gated_module)))
    ]
    for key in sorted(functions | classes):
        module, name = bpr._split_key(key)
        roots.append(
            (module, bpr._find_definition(ast.parse(bpr.module_source(module)), name))
        )
    problems: set[str] = set()
    for module, node in roots:
        for kind, key in bpr.references(module, node):
            if key.startswith(f"{gated_module}:"):
                continue
            if key not in pinned[kind]:
                problems.add(f"{kind} {key} is used by {module} but not pinned")
    return sorted(problems)


def dependency_hashes(*, source: SourceProvider = bpr.module_source) -> dict[str, str]:
    """``dependency_sha256`` with the gated module's own ``PINNED_*`` tuples."""
    return bpr.dependency_hashes(
        functions=mr.PINNED_FUNCTIONS,
        classes=mr.PINNED_CLASSES,
        constants=mr.PINNED_CONSTANTS,
        source=source,
    )


def gated_hashes(repo_root: Path | str) -> dict[str, str]:
    """``gated_sha256``: SHA-256 of ``PREREGISTRATION.md`` and ``mosquito_reference.py``."""
    root = Path(repo_root)
    return {
        rel: hashlib.sha256((root / rel).read_bytes()).hexdigest()
        for rel in mr.GATED_FILES
    }


def current_pins(
    repo_root: Path | str, *, source: SourceProvider = bpr.module_source
) -> dict:
    """The current tree's ``gated_sha256`` and ``dependency_sha256`` (the ``report`` CLI)."""
    return {
        "gated_sha256": gated_hashes(repo_root),
        "dependency_sha256": dependency_hashes(source=source),
    }


# --------------------------------------------------------------------------- deviations

DEVIATIONS_NAME = "deviations.json"
DEVIATION_FIELDS: tuple[str, ...] = ("item", "old_sha256", "new_sha256", "reason", "pr")


def parse_deviations(data: object) -> list[dict]:
    """``deviations.json``: a list of entries, each with every field of DEVIATION_FIELDS set.

    Raises:
        ValueError: Naming the entry (its index and ``item``) and the missing or empty field.
    """
    if not isinstance(data, list):
        raise ValueError(f"{DEVIATIONS_NAME}: not a list of entries")
    for i, entry in enumerate(data):
        if not isinstance(entry, Mapping):
            raise ValueError(f"{DEVIATIONS_NAME}: entry {i} is not an object")
        for field in DEVIATION_FIELDS:
            value = entry.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"{DEVIATIONS_NAME}: entry {i} ({entry.get('item')!r}) has no {field}"
                )
    return [dict(e) for e in data]


def load_deviations(path: Path | str) -> list[dict]:
    """The parsed ``deviations.json`` at ``path`` (an absent file has no entries)."""
    path = Path(path)
    if not path.is_file():
        return []
    return parse_deviations(json.loads(path.read_text(encoding="utf-8")))


# --------------------------------------------------------------------------- launch


class LaunchRefused(ValueError):
    """``launch`` refuses.

    A run directory inside the checkout, a failed fetch, a dirty tree, HEAD off
    ``origin/main``, an unknown deck, or a run directory already launched.
    """


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def load_manifest(pilot_dir: Path | str) -> dict:
    """The committed ``mref_manifest.json`` under ``pilot_dir``."""
    return json.loads((Path(pilot_dir) / mr.MANIFEST_NAME).read_text(encoding="utf-8"))


def manifest_entry(
    manifest: Mapping, *, name: str | None = None, sha256: str | None = None
) -> dict | None:
    """The manifest's deck entry with that name and/or sha256, or None."""
    for entry in manifest.get("decks", []):
        if (name is None or entry["name"] == name) and (
            sha256 is None or entry["sha256"] == sha256
        ):
            return entry
    return None


def _sha256_file(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def launch(
    repo_root: Path | str,
    run_dir: Path | str,
    name: str,
    *,
    runner: Runner = subprocess.run,
    is_ancestor: Callable[[str, str], bool] | None = None,
    pilot_dir: Path | str | None = None,
    now: str | None = None,
) -> dict:
    """Check the checkout, then prepare ``run_dir`` for the run or probe ``name``.

    Copies the deck and ``wing.vertex`` into ``run_dir`` and writes ``launch.json`` holding the
    start commit. ``is_ancestor(a, b)`` answers ``git merge-base --is-ancestor a b``.

    Raises:
        LaunchRefused: Naming the reason; nothing is written.
    """
    root, run_dir = Path(repo_root), Path(run_dir)
    pilot = Path(pilot_dir) if pilot_dir else root / mr.PILOT_DIR
    is_ancestor = is_ancestor or bpr._git_is_ancestor(root, runner)
    if _inside(run_dir, root):
        raise LaunchRefused(
            f"run directory {run_dir} is inside the checkout; runs are written outside it"
        )
    manifest = load_manifest(pilot)
    entry = manifest_entry(manifest, name=name)
    if entry is None:
        raise LaunchRefused(f"{name} is not a deck of {mr.MANIFEST_NAME}")
    fetched = runner(["git", "fetch", "origin", "main"], cwd=root, capture_output=True)
    if fetched.returncode != 0:
        raise LaunchRefused("git fetch origin main failed")
    try:
        state = settling.git_launch_state(root, runner=runner)
    except ValueError as exc:
        raise LaunchRefused(str(exc)) from exc
    dirty = settling._dirty_lines(state["git_status_porcelain"])
    if dirty:
        raise LaunchRefused(f"the tree is dirty: {dirty[0]!r}")
    head = state["start_commit"]
    if not is_ancestor(head, UPSTREAM):
        raise LaunchRefused(f"HEAD {head[:12]} is not on {UPSTREAM}")
    if (run_dir / "launch.json").exists():
        raise LaunchRefused(f"{run_dir} was launched already")
    deck = pilot / entry["path"]
    if _sha256_file(deck) != entry["sha256"]:
        raise LaunchRefused(f"{entry['path']} differs from its manifest sha256")
    vertex = root / mr.WING_VERTEX
    run_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(deck, run_dir / deck.name)
    shutil.copyfile(vertex, run_dir / vertex.name)
    state = {
        "schema_version": 1,
        "name": name,
        "kind": entry["kind"],
        "start_commit": head,
        "launched_at": now or datetime.now(UTC).isoformat(timespec="seconds"),
        "deck": entry["path"],
        "deck_sha256": entry["sha256"],
        "wing_vertex_sha256": _sha256_file(vertex),
        "image": manifest["image"],
    }
    bpr.write_json(run_dir / "launch.json", state)
    return state


# --------------------------------------------------------------------------- records

RECORD_SCHEMA_VERSION = 1
KINDS: tuple[str, ...] = ("run", "probe")
_NUMBER = (int, float)
# Measured from run.log; null when the run diverged (NaN) or aborted before "Run time".
_NUMBER_OR_NULL = (int, float, type(None))
RECORD_FIELDS: dict[str, tuple[type, ...]] = {
    "schema_version": (int,),
    "name": (str,),
    "kind": (str,),
    "kinematics": (str,),
    "dx": _NUMBER,
    "deck_path": (str,),
    "deck_sha256": (str,),
    "image_digest": (str,),
    "iamrex_label": (str,),
    "command": (list, str),
    "gpu_model": (str,),
    "host": (str,),
    "wall_time_s": _NUMBER_OR_NULL,
    "steps": (int,),
    "seconds_per_step": _NUMBER_OR_NULL,
    "dt_min": _NUMBER_OR_NULL,
    "dt_min_interior": _NUMBER_OR_NULL,
    "arena_failures": (list,),
    "force_csv_sha256": (str,),
    "run_log_sha256": (str,),
    "start_commit": (str,),
    "launched_at": (str,),
    "recorded_at": (str,),
    "python_minor": (str,),
    "gated_sha256": (dict,),
    "dependency_sha256": (dict,),
}
GPU_LABELS: dict[str, str] = {"a5000": "A5000", "a40": "A40"}


def arena_failures(log_text: str) -> list[str]:
    """The run-log lines holding AMReX's out-of-memory abort text."""
    return [
        line.strip()
        for line in log_text.splitlines()
        if any(p in line for p in mr.ARENA_FAILURE_PATTERNS)
    ]


def _finite_or_none(value: float | None) -> float | None:
    return float(value) if value is not None and math.isfinite(value) else None


def build_record(
    *,
    run_dir: Path | str,
    repo_root: Path | str,
    gpu_model: str,
    host: str,
    image_digest: str,
    pilot_dir: Path | str | None = None,
    iamrex_label: str | None = None,
    recorded_at: str | None = None,
    source: SourceProvider = bpr.module_source,
) -> dict:
    """One run or probe record, observed from its run directory and the current tree.

    ``run_dir`` holds ``launch.json`` (written by :func:`launch`), the deck,
    ``IB_Particle_1.csv``, ``run.log``, and ``command.txt`` or a ``run_metadata.json`` with a
    ``command``.

    Raises:
        ValueError: On a missing file, or a name that is not a deck of the manifest.
    """
    root, run_dir = Path(repo_root), Path(run_dir)
    pilot = Path(pilot_dir) if pilot_dir else root / mr.PILOT_DIR
    launch_state = json.loads((run_dir / "launch.json").read_text(encoding="utf-8"))
    name = launch_state["name"]
    entry = manifest_entry(load_manifest(pilot), name=name)
    if entry is None:
        raise ValueError(f"{name} is not a deck of {mr.MANIFEST_NAME}")
    deck = run_dir / Path(entry["path"]).name
    csv, log = run_dir / "IB_Particle_1.csv", run_dir / "run.log"
    for path in (deck, csv, log):
        if not path.is_file():
            raise ValueError(f"{path.name} is missing from {run_dir}")
    meta_path = run_dir / "run_metadata.json"
    if meta_path.is_file():
        command: list | str = list(
            json.loads(meta_path.read_text(encoding="utf-8"))["command"]
        )
    else:
        command = (run_dir / "command.txt").read_text(encoding="utf-8").strip()
    log_info = bpr.parse_run_log(log)
    rows = deduplicate_init_iter_rows(pd.read_csv(csv), name=name, csv_path=csv)
    steps = len(rows)
    wall = log_info["wall_time_s"]
    return {
        "schema_version": RECORD_SCHEMA_VERSION,
        "name": name,
        "kind": entry["kind"],
        "kinematics": entry["kinematics"],
        "dx": entry["dx"],
        "deck_path": entry["path"],
        "deck_sha256": _sha256_file(deck),
        "image_digest": image_digest,
        "iamrex_label": iamrex_label or bpr.build_args_iamrex(root),
        "command": command,
        "gpu_model": gpu_model,
        "host": host,
        "wall_time_s": wall,
        "steps": steps,
        "seconds_per_step": wall / steps if wall is not None and steps else None,
        "dt_min": _finite_or_none(log_info["dt_min"]),
        "dt_min_interior": _finite_or_none(log_info["dt_min_interior"]),
        "arena_failures": arena_failures(
            log.read_text(encoding="utf-8", errors="replace")
        ),
        "force_csv_sha256": _sha256_file(csv),
        "run_log_sha256": _sha256_file(log),
        "start_commit": str(launch_state["start_commit"]),
        "launched_at": str(launch_state["launched_at"]),
        "recorded_at": recorded_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "python_minor": f"{sys.version_info.major}.{sys.version_info.minor}",
        "gated_sha256": gated_hashes(root),
        "dependency_sha256": dependency_hashes(source=source),
    }


def record_field_problems(record: Mapping) -> list[str]:
    """Missing or mistyped fields (a bool is not a number; a number is finite)."""
    out = []
    for field, types in RECORD_FIELDS.items():
        if field not in record:
            out.append(f"field {field} is missing")
            continue
        value = record[field]
        if isinstance(value, bool) or not isinstance(value, types):
            out.append(f"field {field} has type {type(value).__name__}")
        elif isinstance(value, float) and not math.isfinite(value):
            out.append(f"field {field} is not finite (write null)")
    if not out and record["kind"] not in KINDS:
        out.append(f"field kind {record['kind']!r} is not one of {KINDS}")
    return out


def record_refusals(
    records: Mapping[str, Mapping],
    *,
    repo_root: Path | str,
    manifest: Mapping,
    deviations: Iterable = (),
    current: Mapping | None = None,
    python_minor: str | None = None,
    is_ancestor: Callable[[str, str], bool] | None = None,
    runner: Runner = subprocess.run,
) -> dict[str, list[str]]:
    """Every reason to refuse each record, by record name (an empty list: accepted).

    ``records`` maps each record file's stem to the record. ``current`` holds the current
    tree's ``gated_sha256`` and ``dependency_sha256``; a difference is accepted only with a
    matching ``deviations.json`` entry (item, old and new sha256, reason, PR).
    """
    root = Path(repo_root)
    python_minor = python_minor or f"{sys.version_info.major}.{sys.version_info.minor}"
    label = bpr.build_args_iamrex(root)
    is_ancestor = is_ancestor or bpr._git_is_ancestor(root, runner)
    image_digest = str(manifest.get("image", "")).rpartition("@")[2]
    out: dict[str, list[str]] = {}
    for stem, rec in records.items():
        problems = record_field_problems(rec)
        out[stem] = problems
        if problems:
            continue
        if rec["name"] != stem:
            problems.append(f"field name {rec['name']!r} is not the file's name")
        entry = manifest_entry(manifest, sha256=rec["deck_sha256"])
        if entry is None:
            problems.append("field deck_sha256 matches no deck of the manifest")
        else:
            for field, value in (
                ("name", entry["name"]),
                ("kind", entry["kind"]),
                ("kinematics", entry["kinematics"]),
                ("dx", entry["dx"]),
                ("deck_path", entry["path"]),
            ):
                if rec[field] != value:
                    problems.append(
                        f"field {field} {rec[field]!r}; its deck has {value!r}"
                    )
            gpu = GPU_LABELS[entry["host_class"]]
            if gpu not in rec["gpu_model"]:
                problems.append(
                    f"field gpu_model {rec['gpu_model']!r}; expected an {gpu}"
                )
        if rec["image_digest"] != image_digest:
            problems.append(f"field image_digest is not the manifest's {image_digest}")
        if rec["iamrex_label"] != label:
            problems.append("field iamrex_label differs from docker/build-args.env")
        if rec["python_minor"] != python_minor:
            problems.append(
                f"field python_minor {rec['python_minor']} differs from the running "
                f"python {python_minor} (ast.dump differs between minors)"
            )
        if not is_ancestor(rec["start_commit"], UPSTREAM):
            problems.append(f"field start_commit is not on {UPSTREAM}")
        if current is not None:
            for field in ("gated_sha256", "dependency_sha256"):
                recorded, now = rec[field], current[field]
                for item in sorted(set(recorded) | set(now)):
                    old, new = recorded.get(item), now.get(item)
                    if old != new and not bpr._deviation_ok(deviations, item, old, new):
                        problems.append(
                            f"field {field}: {item} changed ({str(old)[:12]} -> "
                            f"{str(new)[:12]}) with no {DEVIATIONS_NAME} entry"
                        )
    return out


# --------------------------------------------------------------------------- force table

TABLE_NAME = "mref_forces.csv"
TABLE_COLUMNS: tuple[str, ...] = ("run", "iStep", "time", "Fx", "Fy", "Fz")


def force_table(csvs: Mapping[str, Path | str]) -> pd.DataFrame:
    """The reduced force table: each run's raw force rows, ``init_iter`` duplicates dropped."""
    frames = []
    for name, path in csvs.items():
        rows = deduplicate_init_iter_rows(pd.read_csv(path), name=name, csv_path=path)
        frames.append(rows[list(TABLE_COLUMNS[1:])].assign(run=name))
    table = pd.concat(frames, ignore_index=True)
    return table[list(TABLE_COLUMNS)]


def write_table(path: Path | str, table: pd.DataFrame) -> None:
    """Write the table as CSV with LF line ends (floats round-trip exactly)."""
    text = table[list(TABLE_COLUMNS)].to_csv(index=False, lineterminator="\n")
    Path(path).write_bytes(text.encode("utf-8"))


def read_table(path: Path | str) -> pd.DataFrame:
    """The reduced force table written by :func:`write_table`, floats read back exactly."""
    return pd.read_csv(path, float_precision="round_trip")


def _body(rows: pd.DataFrame, kin: mr.KinematicsPoint, name: str) -> pd.DataFrame:
    """The body frame of ``rows``; non-finite forces give non-finite coefficients.

    ``reconstruct_wing_body_forces`` refuses a non-finite force, so such rows are not passed to
    it: every coefficient is NaN, and the run is inadmissible ("a force value is not finite").
    """
    values = rows[list(TABLE_COLUMNS[2:])].to_numpy(dtype=float)
    if not np.all(np.isfinite(values)):
        time = rows["time"].to_numpy(dtype=float)
        with np.errstate(invalid="ignore"):
            steps = np.rint(time / mr.FIXED_DT)
        nan = np.full(len(rows), np.nan)
        return pd.DataFrame({"n": steps, "time": time, "normal": nan, "chord": nan})
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"{name}.csv"
        rows[list(TABLE_COLUMNS[1:])].to_csv(path, index=False)
        return mr.body_frame(path, kin, name=name)


# --------------------------------------------------------------------------- the report

REPORT_SCHEMA_VERSION = 1
REPORT_NAME = "mref_report.json"
#: T3c's published GCI_fine (examples/flapping_wing/RESULTS.md, "Grid convergence (T3c)",
#: the CF_normal and CF_chord tables).
T3C_PUBLISHED_GCI: dict[str, float] = {"normal": 0.037, "chord": 0.276}
T3C_SOURCE = "examples/flapping_wing/RESULTS.md, Grid convergence (T3c)"
NAN = math.nan


def _kin(kinematics: Sequence[mr.KinematicsPoint]) -> dict[str, mr.KinematicsPoint]:
    return {k.name: k for k in kinematics}


def run_frames(
    records: Mapping[str, Mapping],
    table: pd.DataFrame,
    *,
    refusals: Mapping[str, Sequence[str]],
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    probes: Sequence[mr.ProbeRow] = mr.PROBE_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
    errors: dict[str, str] | None = None,
) -> dict[str, pd.DataFrame]:
    """The body-frame coefficients of every run and probe with an accepted record and rows.

    A run whose rows cannot be reconstructed (a repeated step, say) has no frame; its message
    is put in ``errors`` when given.
    """
    kin = _kin(kinematics)
    by_run = {r.name: r for r in runs}
    named = [
        *((r.name, r.kinematics) for r in runs),
        *((p.name, by_run[p.run].kinematics) for p in probes),
    ]
    out: dict[str, pd.DataFrame] = {}
    for name, k in named:
        if name not in records or refusals.get(name):
            continue
        rows = table[table["run"] == name]
        if rows.empty:
            continue
        try:
            out[name] = _body(rows, kin[k], name)
        except ValueError as exc:
            if errors is not None:
                errors[name] = str(exc)
    return out


def _run_entries(
    records: Mapping[str, Mapping],
    frames: Mapping[str, pd.DataFrame],
    refusals: Mapping[str, Sequence[str]],
    runs: Sequence[mr.RunRow],
    kinematics: Sequence[mr.KinematicsPoint],
    errors: Mapping[str, str],
) -> dict[str, dict]:
    kin = _kin(kinematics)
    entries: dict[str, dict] = {}
    for row in runs:
        if row.name not in records:
            continue
        if refusals.get(row.name):
            reason = "record refused: " + "; ".join(refusals[row.name])
            entries[row.name] = {"admissible": False, "reasons": [reason], "peaks": {}}
            continue
        if row.name not in frames:
            reason = errors.get(row.name, "no rows in the force table")
            entries[row.name] = {"admissible": False, "reasons": [reason], "peaks": {}}
            continue
        entries[row.name] = mr.run_entry(
            frames[row.name],
            kin=kin[row.kinematics],
            stop_time=row.stop_time,
            dt_min_interior=records[row.name].get("dt_min_interior"),
            centres=mr.GRADED_CENTRES,
        )
    return entries


def _peaks_at(
    frames: Mapping[str, pd.DataFrame],
    runs: Sequence[mr.RunRow],
    kinematics: Sequence[mr.KinematicsPoint],
    centres: Sequence[float],
) -> dict | None:
    """Peaks at ``centres`` of every run, as an outcome mapping; None if any window fails."""
    kin = _kin(kinematics)
    mapping: dict = {"runs": {}}
    for row in runs:
        if row.name not in frames:
            return None
        peaks = {}
        for c in centres:
            for comp in mr.COMPONENTS:
                try:
                    peaks[mr.peak_key(c, comp)] = mr.half_stroke_peak(
                        frames[row.name], c, comp, kin[row.kinematics].f_star
                    )
                except mr.WindowError:
                    return None
        mapping["runs"][row.name] = {"admissible": True, "reasons": [], "peaks": peaks}
    return mapping


def _grader_value(entry: Mapping, field: str) -> float:
    return (entry["grader"] or {}).get(field, NAN)


def _graded_view(pairs: Mapping) -> dict:
    view: dict = {}
    for key, per in pairs.items():
        view[key] = {
            k: {
                "runs": e["runs"],
                "peaks": e["peaks"],
                "steps": e["steps"],
                "phases": e["phases"],
                "interior": e["interior"],
                "p_obs": _grader_value(e, "observed_order"),
                "gci_fine": _grader_value(e, "gci_fine"),
                "grader_error": e["error"],
                "problems": e["problems"],
            }
            for k, e in per.items()
        }
    return view


def _pair_diagnostics(pairs: Mapping | None, keys: Sequence[str]) -> dict:
    out: dict = {}
    for key in keys:
        per = (pairs or {}).get(key, {})
        gci = {k: _grader_value(e, "gci_fine") for k, e in per.items()}
        g_ref = gci.get(mr.REFERENCE_KINEMATICS, NAN)
        g_ctrl = gci.get(mr.CONTROL_KINEMATICS, NAN)
        out[key] = {
            "gci_fine": gci,
            "ratio": g_ref / max(g_ctrl, mr.GCI_FLOOR)
            if math.isfinite(g_ctrl)
            else NAN,
            "p_obs": {k: _grader_value(e, "observed_order") for k, e in per.items()},
            "phases": {k: e["phases"] for k, e in per.items()},
        }
    return out


def _keys(centres: Sequence[float]) -> list[str]:
    return [mr.peak_key(c, comp) for c in centres for comp in mr.COMPONENTS]


def _tau(frame: pd.DataFrame, f_star: float) -> np.ndarray:
    return frame["time"].to_numpy(dtype=float) * f_star


def _phased(frame: pd.DataFrame, f_star: float, mask: np.ndarray) -> pd.DataFrame:
    rows = frame[mask].copy()
    rows["phase"] = np.mod(_tau(rows, f_star), 1.0)
    return rows


def window_diagnostics(
    frames: Mapping[str, pd.DataFrame],
    *,
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
) -> dict:
    """Mean and RMS |CF| over [1.25, 2.25) per run, and D between successive grids there.

    D is ``boundary_pilot.distance`` with the window's rows as beat 2's frame of each list, so
    no start-up rows are dropped; the coarser grid is the box and the finer the reference.
    """
    lo, hi = mr.DIAGNOSTIC_WINDOW
    kin = _kin(kinematics)
    windows: dict[str, pd.DataFrame] = {}
    mean_abs: dict = {}
    rms_abs: dict = {}
    for row in runs:
        frame = frames.get(row.name)
        if frame is None:
            continue
        f_star = kin[row.kinematics].f_star
        tau = _tau(frame, f_star)
        w = _phased(frame, f_star, (tau >= lo) & (tau < hi))
        windows[row.name] = w
        values = {c: np.asarray(w[c], dtype=float) for c in mr.COMPONENTS}
        mean_abs[row.name] = {c: float(np.mean(np.abs(v))) for c, v in values.items()}
        rms_abs[row.name] = {
            c: float(np.sqrt(np.mean(v**2))) for c, v in values.items()
        }
    distance: dict = {}
    for k in kin:
        triple = mr.grid_triple(runs, k)
        distance[k] = {}
        for a, b, label in ((0, 1, "coarse-medium"), (1, 2, "medium-fine")):
            box, ref = windows.get(triple[a].name), windows.get(triple[b].name)
            distance[k][label] = {
                c: (
                    bp.distance([box, box], [ref, ref], 2, c)
                    if box is not None and ref is not None
                    else NAN
                )
                for c in mr.COMPONENTS
            }
    return {
        "interval": [lo, hi],
        "mean_abs": mean_abs,
        "rms_abs": rms_abs,
        "distance": distance,
    }


def _late_centre(frame: pd.DataFrame, centre: float, f_star: float) -> float | None:
    last = int(np.nanmax(frame["n"].to_numpy(dtype=float)))
    late = None
    c = centre + 1
    while mr.half_stroke_window(c, f_star)[1] - 1 <= last:
        late = c
        c += 1
    return late


def late_half_strokes(
    frames: Mapping[str, pd.DataFrame],
    *,
    gci: Mapping[str, Mapping[str, float]],
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
) -> dict:
    """|peak(late) − peak(graded)| / peak(late) for the coarse and medium runs, per pair.

    The late half-stroke of the graded one at τ = c is the last complete one at c + k (k ≥ 1
    whole beats, so the same stroke direction); None ("n/a") when the run has none. ``gci`` is
    ``{pair key: {kinematics: gci_fine}}``; the value is flagged when it exceeds it.
    """
    kin = _kin(kinematics)
    na = {"late_centre": None, "value": None, "flagged": None}
    out: dict = {}
    for k in kin:
        f_star = kin[k].f_star
        for row in mr.grid_triple(runs, k)[:2]:
            frame = frames.get(row.name)
            if frame is None:
                continue
            out[row.name] = {}
            for centre in mr.GRADED_CENTRES:
                late = _late_centre(frame, centre, f_star)
                for comp in mr.COMPONENTS:
                    key = mr.peak_key(centre, comp)
                    if late is None:
                        out[row.name][key] = dict(na)
                        continue
                    try:
                        graded = mr.half_stroke_peak(frame, centre, comp, f_star)[
                            "value"
                        ]
                        later = mr.half_stroke_peak(frame, late, comp, f_star)["value"]
                    except mr.WindowError:
                        out[row.name][key] = {**na, "late_centre": late}
                        continue
                    value = abs(later - graded) / later if later else NAN
                    g = gci.get(key, {}).get(k, NAN)
                    flagged = (
                        bool(value > g)
                        if math.isfinite(g) and math.isfinite(value)
                        else None
                    )
                    out[row.name][key] = {
                        "late_centre": late,
                        "value": value,
                        "flagged": flagged,
                    }
    return out


def beat_to_beat(
    frames: Mapping[str, pd.DataFrame],
    *,
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
) -> dict:
    """D of each complete beat b ≥ 2 against beat b − 1, per run and component."""
    kin = _kin(kinematics)
    out: dict = {}
    for row in runs:
        frame = frames.get(row.name)
        if frame is None:
            continue
        f_star = kin[row.kinematics].f_star
        steps = frame["n"].to_numpy(dtype=float)
        complete = int((np.nanmax(steps) + 1) // mr.steps_per_beat(f_star))
        tau = _tau(frame, f_star)
        beats = [
            _phased(frame, f_star, (tau >= b) & (tau < b + 1)) for b in range(complete)
        ]
        out[row.name] = {
            c: [
                bp.distance([beats[b], beats[b]], [beats[b - 1], beats[b - 1]], 2, c)
                for b in range(1, complete)
            ]
            for c in mr.COMPONENTS
        }
    return out


def t3c_diagnostics(
    table: pd.DataFrame,
    beat1: Mapping,
    *,
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
) -> dict:
    """For ``val``: T3c's window values (series cut to t < 1/f*) and its τ = 0.5 half-stroke."""
    k = _kin(kinematics)[mr.CONTROL_KINEMATICS]
    triple = mr.grid_triple(runs, k.name)
    window = {c: {"gci_fine": NAN, "observed_order": NAN} for c in mr.COMPONENTS}
    if all((table["run"] == r.name).any() for r in triple):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for r in triple:
                rows = table[table["run"] == r.name]
                rows = rows[rows["time"].to_numpy(dtype=float) < 1.0 / k.f_star]
                path = Path(tmp) / f"{r.name}.csv"
                rows[list(TABLE_COLUMNS[1:])].to_csv(path, index=False)
                paths.append(path)
            try:
                result = wing_grid_convergence_from_body_forces(
                    *paths,
                    f_star=k.f_star,
                    phi_amp_deg=k.phi_amp_deg,
                    pitch_amp_deg=k.pitch_amp_deg,
                )
            except ValueError:
                result = None
        if result is not None:
            window = {
                c: {
                    "gci_fine": result[f"cf_{c}"]["gci_fine"],
                    "observed_order": result[f"cf_{c}"]["observed_order"],
                }
                for c in mr.COMPONENTS
            }
    half = {}
    for c in mr.COMPONENTS:
        pair = beat1.get(mr.peak_key(0.5, c), {})
        half[c] = {
            "gci_fine": pair.get("gci_fine", {}).get(k.name, NAN),
            "p_obs": pair.get("p_obs", {}).get(k.name, NAN),
        }
    return {
        "window": window,
        "half_stroke_0.5": half,
        "published_gci_fine": dict(T3C_PUBLISHED_GCI),
        "source": T3C_SOURCE,
    }


def layer_cells(
    *,
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
) -> dict:
    """The Stokes layer √(2ν*/(2πf*)) and the convective layer c̄/√Re_L, in cells per grid.

    c̄ and r2 are our wing's (``flight_scale.sim_planform``); Re_L is definition L
    (``flight_scale.reynolds_mean_chord_r2``) with the total stroke 2φ₀.
    """
    planform = fs.sim_planform()
    out: dict = {}
    for k in kinematics:
        dxs = [r.dx for r in mr.grid_triple(runs, k.name)]
        stokes = math.sqrt(2 * k.nu_star / (2 * math.pi * k.f_star))
        re_l = fs.reynolds_mean_chord_r2(
            2 * k.phi_amp_deg, k.f_star, planform.r2, planform.mean_chord, k.nu_star
        )
        convective = planform.mean_chord / math.sqrt(re_l)
        out[k.name] = {
            "dx": dxs,
            "stokes_cells": [stokes / dx for dx in dxs],
            "convective_cells": [convective / dx for dx in dxs],
        }
    return out


def hardware_distance(
    frames: Mapping[str, pd.DataFrame],
    *,
    probe: str = "VAL_C_PROBE",
    run: str = "VAL_C",
    f_star: float = 1.0,
) -> dict:
    """D between the A40 probe and the gh-04 run over t < HARDWARE_WINDOW_END.

    ``boundary_pilot.distance`` with those rows as the single frame and ``beat`` = 1, which
    drops phase < ``boundary_pilot.PHASE_START``.
    """
    if probe not in frames or run not in frames:
        return {c: NAN for c in mr.COMPONENTS}
    cut = [
        _phased(f, f_star, f["time"].to_numpy(dtype=float) < mr.HARDWARE_WINDOW_END)
        for f in (frames[probe], frames[run])
    ]
    return {c: bp.distance([cut[0]], [cut[1]], 1, c) for c in mr.COMPONENTS}


def outcome_mapping(
    records: Mapping[str, Mapping],
    table: pd.DataFrame,
    *,
    refusals: Mapping[str, Sequence[str]],
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    probes: Sequence[mr.ProbeRow] = mr.PROBE_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
) -> dict:
    """The outcome rule's one mapping: per run its admissibility and peaks, and the diagnostics.

    The graded pairs (computed once) are under ``_pairs`` and the body frames under
    ``_frames``; :func:`build_report` takes both out before grading.
    """
    errors: dict[str, str] = {}
    frames = run_frames(
        records,
        table,
        refusals=refusals,
        runs=runs,
        probes=probes,
        kinematics=kinematics,
        errors=errors,
    )
    mapping: dict = {
        "runs": _run_entries(records, frames, refusals, runs, kinematics, errors),
        "diagnostics": {},
    }
    graded = None
    if not mr.not_graded_reasons(mapping, runs):
        graded = mr.pair_results(
            mapping, mr.GRADED_CENTRES, runs=runs, kinematics=kinematics
        )
    beat1_map = _peaks_at(frames, runs, kinematics, mr.BEAT1_CENTRES)
    beat1 = (
        mr.pair_results(beat1_map, mr.BEAT1_CENTRES, runs=runs, kinematics=kinematics)
        if beat1_map is not None
        else None
    )
    pair_diag = _pair_diagnostics(graded, _keys(mr.GRADED_CENTRES))
    beat1_diag = _pair_diagnostics(beat1, _keys(mr.BEAT1_CENTRES))
    gci = {key: d["gci_fine"] for key, d in pair_diag.items()}
    names = [*(r.name for r in runs), *(p.name for p in probes)]
    mapping["diagnostics"] = {
        "pairs": pair_diag,
        "beat1_pairs": beat1_diag,
        "window": window_diagnostics(frames, runs=runs, kinematics=kinematics),
        "late": late_half_strokes(frames, gci=gci, runs=runs, kinematics=kinematics),
        "beat_to_beat": beat_to_beat(frames, runs=runs, kinematics=kinematics),
        "t3c": t3c_diagnostics(table, beat1_diag, runs=runs, kinematics=kinematics),
        "layers": layer_cells(runs=runs, kinematics=kinematics),
        "timing": {
            name: {
                "seconds_per_step": records[name].get("seconds_per_step"),
                "wall_time_s": records[name].get("wall_time_s"),
                "peak_gpu_memory": None,
            }
            for name in names
            if name in records
        },
        "hardware": hardware_distance(frames),
    }
    mapping["_pairs"] = graded
    mapping["_frames"] = frames
    return mapping


def probe_admissibility(
    records: Mapping[str, Mapping],
    frames: Mapping[str, pd.DataFrame],
    refusals: Mapping[str, Sequence[str]],
    probes: Sequence[mr.ProbeRow] = mr.PROBE_TABLE,
) -> dict:
    """Each probe's admissibility (a launch gate, never read by the outcome)."""
    out: dict = {}
    for p in probes:
        rec = records.get(p.name)
        if rec is None:
            out[p.name] = {"admissible": False, "reasons": ["missing"]}
            continue
        if refusals.get(p.name):
            reasons = ["record refused: " + "; ".join(refusals[p.name])]
        else:
            reasons = mr.probe_problems(
                frames.get(p.name),
                stop_time=p.stop_time,
                dt_min_interior=rec.get("dt_min_interior"),
                log_text="\n".join(rec.get("arena_failures", [])),
            )
        out[p.name] = {"admissible": not reasons, "reasons": reasons}
    return out


def build_report(
    records: Mapping[str, Mapping],
    table: pd.DataFrame,
    *,
    refusals: Mapping[str, Sequence[str]],
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    probes: Sequence[mr.ProbeRow] = mr.PROBE_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
) -> dict:
    """The pilot report: the outcome, the graded pairs, the probes and the diagnostics."""
    mapping = outcome_mapping(
        records,
        table,
        refusals=refusals,
        runs=runs,
        probes=probes,
        kinematics=kinematics,
    )
    graded = mapping.pop("_pairs")
    frames = mapping.pop("_frames")
    result = mr.outcome(mapping, runs=runs, kinematics=kinematics, pairs=graded)
    graded_view = (
        _graded_view(graded)
        if graded is not None and result["outcome"] != mr.NOT_GRADED
        else {}
    )
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "outcome": result,
        "records": {
            "accepted": sorted(n for n in records if not refusals.get(n)),
            "refused": {n: list(r) for n, r in sorted(refusals.items()) if r},
        },
        "runs": {
            n: {"admissible": e["admissible"], "reasons": e["reasons"]}
            for n, e in mapping["runs"].items()
        },
        "probes": probe_admissibility(records, frames, refusals, probes),
        "graded": graded_view,
        "diagnostics": mapping["diagnostics"],
    }


def jsonable(value: object) -> object:
    """``value`` with every non-finite float as None, tuples as lists, numpy as Python."""
    if isinstance(value, Mapping):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def write_report(path: Path | str, report: Mapping) -> None:
    """Write the report through ``boundary_pilot_report.write_json``, NaN written as null."""
    bpr.write_json(path, jsonable(report))


# --------------------------------------------------------------------------- decision block

DECISION_NAME = "DECISION.md"
DECISION_START = "<!-- mref-decision:start -->"
DECISION_END = "<!-- mref-decision:end -->"


def _fmt(value: object, digits: int = 4) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.{digits}g}"
    return str(value)


def decision_block(report: Mapping) -> str:
    """The generated block of ``DECISION.md``, from the written report (null renders "n/a")."""
    out = report["outcome"]
    lines = [f"**Outcome: `{out['outcome']}`**", ""]
    if out["reasons"]:
        lines += ["Reasons:", "", *(f"- {r}" for r in out["reasons"]), ""]
    lines += [
        "| pair | gci_fine (mref) | gci_fine (val) | threshold | p_obs (mref) "
        "| p_obs (val) | comparable | passes |",
        "|---|---|---|---|---|---|---|---|",
    ]
    graded = report.get("graded", {})
    for key in _keys(mr.GRADED_CENTRES):
        per = graded.get(key, {})
        ref = per.get(mr.REFERENCE_KINEMATICS, {})
        ctrl = per.get(mr.CONTROL_KINEMATICS, {})
        g_ctrl = ctrl.get("gci_fine")
        threshold = (
            max(g_ctrl, mr.GCI_FLOOR) if isinstance(g_ctrl, int | float) else None
        )
        verdict = out.get("pairs", {}).get(key, {})
        lines.append(
            f"| {key} | {_fmt(ref.get('gci_fine'))} | {_fmt(g_ctrl)} | {_fmt(threshold)} "
            f"| {_fmt(ref.get('p_obs'))} | {_fmt(ctrl.get('p_obs'))} "
            f"| {_fmt(verdict.get('comparable'))} | {_fmt(verdict.get('passes'))} |"
        )
    lines += ["", "| probe | admissible | reasons |", "|---|---|---|"]
    for name, p in report.get("probes", {}).items():
        reasons = "; ".join(p["reasons"]) or "-"
        lines.append(f"| `{name}` | {_fmt(p['admissible'])} | {reasons} |")
    refused = report.get("records", {}).get("refused", {})
    if refused:
        lines += ["", "Refused records:", ""]
        lines += [f"- `{n}`: {'; '.join(r)}" for n, r in refused.items()]
    return "\n".join(lines)


def _region_bounds(text: str) -> tuple[int, int]:
    if text.count(DECISION_START) != 1 or text.count(DECISION_END) != 1:
        raise ValueError(f"{DECISION_NAME}: each decision marker must appear once")
    start = text.index(DECISION_START) + len(DECISION_START)
    end = text.index(DECISION_END)
    if end < start:
        raise ValueError(f"{DECISION_NAME}: the end marker precedes the start marker")
    return start, end


def render_decision(text: str, report: Mapping) -> str:
    """``text`` with the generated block replaced by the report's rendering."""
    start, end = _region_bounds(text)
    return text[:start] + "\n" + decision_block(report) + "\n" + text[end:]


def decision_problems(path: Path | str, report: Mapping) -> list[str]:
    """Why ``DECISION.md``'s block differs from the report's rendering (empty when equal)."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        wanted = render_decision(text, report)
    except ValueError as exc:
        return [str(exc)]
    if wanted != text:
        return [f"{DECISION_NAME}: the decision block differs from {REPORT_NAME}"]
    return []


# --------------------------------------------------------------------------- protected files

PROTECTED_NAME = "protected.json"
_LS_FILES = re.compile(r"^[0-7]{6} ([0-9a-f]{40}) [0-3]\t(.+)$")


def parse_ls_files(text: str) -> dict[str, str]:
    """``git ls-files -s`` output as path → blob hash.

    Raises:
        ValueError: On a line that is not ``mode blob stage<TAB>path``.
    """
    out: dict[str, str] = {}
    for line in text.splitlines():
        if not line:
            continue
        m = _LS_FILES.match(line)
        if m is None:
            raise ValueError(f"not a git ls-files -s line: {line!r}")
        out[m.group(2)] = m.group(1)
    return out


def protected_problems(
    listing: Mapping[str, str], protected: Mapping[str, str]
) -> list[str]:
    """Each protected file whose blob changed, that is not listed, or that is not tracked."""
    out = []
    for path in sorted(set(listing) | set(protected)):
        if path not in protected:
            out.append(
                f"{path}: tracked under a protected glob but not in {PROTECTED_NAME}"
            )
        elif path not in listing:
            out.append(f"{path}: in {PROTECTED_NAME} but not tracked")
        elif listing[path] != protected[path]:
            out.append(
                f"{path}: blob {listing[path][:12]}, {PROTECTED_NAME} has "
                f"{protected[path][:12]}"
            )
    return out
