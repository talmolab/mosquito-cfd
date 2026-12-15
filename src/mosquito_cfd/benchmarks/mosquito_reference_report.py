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

    A run directory inside the checkout or not empty, a failed fetch, a dirty tree, HEAD off
    ``origin/main``, an unknown deck, a deck that differs from its manifest sha256, or a full
    run whose gate probes are not admissible.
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
    records_dir: Path | str | None = None,
    raw_dir: Path | str | None = None,
) -> dict:
    """Check the checkout, then prepare ``run_dir`` for the run or probe ``name``.

    Copies the deck and ``wing.vertex`` into ``run_dir`` and writes ``launch.json`` holding the
    start commit. ``is_ancestor(a, b)`` answers ``git merge-base --is-ancestor a b``. A full
    run (kind ``run``) also needs ``records_dir`` and ``raw_dir``: it starts only when every
    probe of :func:`mosquito_reference.launch_gate_probes` is admissible there
    (:func:`probe_gate_problems`).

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
    if run_dir.exists() and any(run_dir.iterdir()):
        raise LaunchRefused(f"{run_dir} is not empty; a run starts in a new directory")
    deck = pilot / entry["path"]
    if _sha256_file(deck) != entry["sha256"]:
        raise LaunchRefused(f"{entry['path']} differs from its manifest sha256")
    if entry["kind"] == "run":
        if records_dir is None or raw_dir is None:
            raise LaunchRefused(
                f"{name} is a full run: give the records and raw directories of the gate "
                f"probes {', '.join(mr.launch_gate_probes())}"
            )
        gate = probe_gate_problems(
            root,
            records_dir=records_dir,
            raw_dir=raw_dir,
            pilot_dir=pilot,
            runner=runner,
            is_ancestor=is_ancestor,
        )
        if gate:
            raise LaunchRefused(
                "the gate probes are not admissible: " + "; ".join(gate)
            )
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
# Each field's allowed JSON types, by name (see _has_type): "number" is an int or a float, and a
# null "number" is measured from run.log as null when the run diverged (NaN) or aborted before
# "Run time". Names, not Python types, so the pinned table hashes as JSON.
RECORD_FIELDS: dict[str, tuple[str, ...]] = {
    "schema_version": ("int",),
    "name": ("str",),
    "kind": ("str",),
    "kinematics": ("str",),
    "dx": ("number",),
    "deck_path": ("str",),
    "deck_sha256": ("str",),
    "image_digest": ("str",),
    "iamrex_label": ("str",),
    "command": ("list", "str"),
    "gpu_model": ("str",),
    "host": ("str",),
    "wall_time_s": ("number", "null"),
    "steps": ("int",),
    "seconds_per_step": ("number", "null"),
    "dt_min": ("number", "null"),
    "dt_min_interior": ("number", "null"),
    "arena_failures": ("list",),
    "wing_vertex_sha256": ("str",),
    # What run_one_config observed on the cluster (its run_metadata.json); null on gh-04.
    "run_metadata": ("dict", "null"),
    # The Argo provenance of run_metadata.json's ``orchestration``; null on gh-04.
    "orchestration": ("dict", "null"),
    "force_csv_sha256": ("str",),
    "run_log_sha256": ("str",),
    "start_commit": ("str",),
    "launched_at": ("str",),
    "recorded_at": ("str",),
    "python_minor": ("str",),
    "gated_sha256": ("dict",),
    "dependency_sha256": ("dict",),
}


def _has_type(value: object, name: str) -> bool:
    """Whether ``value`` is of the JSON type ``name`` (a bool is never a number)."""
    if isinstance(value, bool):
        return False
    if name == "int":
        return isinstance(value, int)
    if name == "number":
        return isinstance(value, int | float)
    if name == "str":
        return isinstance(value, str)
    if name == "list":
        return isinstance(value, list)
    if name == "dict":
        return isinstance(value, dict)
    if name == "null":
        return value is None
    raise ValueError(f"unknown record type {name!r}")


GPU_LABELS: dict[str, str] = {"a5000": "A5000", "a40": "A40"}
CLUSTER_HOST_CLASS = "a40"  # runs and probes on this host class run on the cluster


def gpu_matches(label: str, model: str) -> bool:
    """Whether ``model`` names the GPU ``label`` as a whole word ("A40" is not "A4000")."""
    return (
        re.search(rf"(?<![A-Za-z0-9]){re.escape(label)}(?![A-Za-z0-9])", model)
        is not None
    )


def _read_json(path: Path, what: str) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{what} is not JSON: {exc}") from exc


def _command(value: object, where: str) -> list[str] | str:
    if (
        isinstance(value, list)
        and value
        and all(isinstance(v, str) and v.strip() for v in value)
    ):
        return list(value)
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise ValueError(f"{where}: the command is not a list of strings or a string")


def _launch_field(state: Mapping, key: str) -> str:
    value = state.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"launch.json has no {key}")
    return value


def _observed(meta: Mapping) -> dict:
    """The fields of ``run_metadata.json`` that a record checks."""
    hardware = meta.get("hardware")
    gpus = hardware.get("gpus") if isinstance(hardware, Mapping) else None
    models = (
        [g.get("model") for g in gpus if isinstance(g, Mapping)]
        if isinstance(gpus, list)
        else []
    )
    return {
        "deck_sha256": meta.get("deck_sha256"),
        "docker_image": meta.get("docker_image"),
        "status": meta.get("status"),
        "gpu_models": models,
    }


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

    ``run_dir`` holds ``launch.json`` (written by :func:`launch`), the deck, ``wing.vertex``,
    ``IB_Particle_1.csv``, ``run.log``, and ``command.txt`` (gh-04) or the ``run_metadata.json``
    that ``run_one_config`` writes on the cluster. ``wing.vertex`` is hashed after the run, so
    the record holds the geometry the solver read (``run_one_config`` stages its own copy).
    A log that ``parse_run_log`` cannot read (a run that aborted at start) gives null timing
    and dt fields; its arena-failure lines are still kept.

    Raises:
        ValueError: On a missing or unreadable file, a ``launch.json`` without a name, a
            command that is neither a list of strings nor a string, or a name that is not a
            deck of the manifest.
    """
    root, run_dir = Path(repo_root), Path(run_dir)
    pilot = Path(pilot_dir) if pilot_dir else root / mr.PILOT_DIR
    launch_path = run_dir / "launch.json"
    if not launch_path.is_file():
        raise ValueError(f"launch.json is missing from {run_dir}; launch the run first")
    launch_state = _read_json(launch_path, "launch.json")
    name = launch_state.get("name") if isinstance(launch_state, Mapping) else None
    if not isinstance(name, str):
        raise ValueError("launch.json has no name")
    entry = manifest_entry(load_manifest(pilot), name=name)
    if entry is None:
        raise ValueError(f"{name} is not a deck of {mr.MANIFEST_NAME}")
    deck = run_dir / Path(entry["path"]).name
    csv, log = run_dir / "IB_Particle_1.csv", run_dir / "run.log"
    vertex = run_dir / Path(mr.WING_VERTEX).name
    for path in (deck, vertex, csv, log):
        if not path.is_file():
            raise ValueError(f"{path.name} is missing from {run_dir}")
    meta_path, command_path = run_dir / "run_metadata.json", run_dir / "command.txt"
    meta = None
    if meta_path.is_file():
        meta = _read_json(meta_path, "run_metadata.json")
        if not isinstance(meta, Mapping):
            raise ValueError("run_metadata.json is not an object")
        command = _command(meta.get("command"), "run_metadata.json")
    elif command_path.is_file():
        command = _command(command_path.read_text(encoding="utf-8"), "command.txt")
    else:
        raise ValueError(f"neither command.txt nor run_metadata.json is in {run_dir}")
    try:
        log_info = bpr.parse_run_log(log)
    except ValueError:
        log_info = {"wall_time_s": None, "dt_min": None, "dt_min_interior": None}
    try:
        raw = pd.read_csv(csv)
    except ValueError as exc:  # pandas' EmptyDataError and ParserError are ValueErrors
        raise ValueError(f"{csv.name} is not a CSV: {exc}") from exc
    problem = force_column_problem(raw)
    if problem:
        raise ValueError(f"{csv.name} {problem}")
    try:
        steps = len(deduplicate_init_iter_rows(raw, name=name, csv_path=csv))
    except ValueError:  # a repeated step: the report names it and refuses the run
        steps = len(raw)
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
        "wing_vertex_sha256": _sha256_file(vertex),
        "run_metadata": None if meta is None else _observed(meta),
        "orchestration": (
            dict(meta["orchestration"])
            if meta is not None and isinstance(meta.get("orchestration"), Mapping)
            else None
        ),
        "force_csv_sha256": _sha256_file(csv),
        "run_log_sha256": _sha256_file(log),
        "start_commit": _launch_field(launch_state, "start_commit"),
        "launched_at": _launch_field(launch_state, "launched_at"),
        "recorded_at": recorded_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "python_minor": f"{sys.version_info.major}.{sys.version_info.minor}",
        "gated_sha256": gated_hashes(root),
        "dependency_sha256": dependency_hashes(source=source),
    }


def record_field_problems(record: Mapping) -> list[str]:
    """Missing or mistyped fields (a bool is not a number; a number is finite)."""
    if not isinstance(record, dict):
        return [f"the record is a {type(record).__name__}, not an object"]
    out = []
    for field, types in RECORD_FIELDS.items():
        if field not in record:
            out.append(f"field {field} is missing")
            continue
        value = record[field]
        if not any(_has_type(value, t) for t in types):
            out.append(f"field {field} has type {type(value).__name__}")
        elif isinstance(value, float) and not math.isfinite(value):
            out.append(f"field {field} is not finite (write null)")
    if not out:
        command, failures = record["command"], record["arena_failures"]
        if isinstance(command, list) and not (
            command and all(isinstance(c, str) and c.strip() for c in command)
        ):
            out.append("field command is not a non-empty list of non-blank strings")
        elif isinstance(command, str) and not command.strip():
            out.append("field command is empty")
        if not all(isinstance(line, str) for line in failures):
            out.append("field arena_failures holds a value that is not a string")
    if not out and record["kind"] not in KINDS:
        out.append(f"field kind {record['kind']!r} is not one of {KINDS}")
    if not out and record["schema_version"] != RECORD_SCHEMA_VERSION:
        out.append(
            f"field schema_version {record['schema_version']!r} is not "
            f"{RECORD_SCHEMA_VERSION}"
        )
    return out


def observed_problems(
    rec: Mapping, *, cluster: bool, gpu: str, image_digest: str
) -> list[str]:
    """Why a record's ``run_metadata`` and ``orchestration`` are refused.

    A cluster record needs a ``run_metadata`` whose status is ``completed``, whose deck sha256 is
    the record's, whose image digest is the manifest's, and whose GPUs (a non-empty list of
    names) each name ``gpu`` as a whole word. A gh-04 record has neither field.
    """
    observed, orchestration = rec["run_metadata"], rec["orchestration"]
    if not cluster:
        return [
            f"field {field} is set; a gh-04 run has none"
            for field, value in (
                ("run_metadata", observed),
                ("orchestration", orchestration),
            )
            if value is not None
        ]
    if observed is None:
        return [
            "field run_metadata is null; a cluster run's run_metadata.json is needed"
        ]
    out = []
    if not orchestration:
        out.append(
            "field orchestration is empty; a cluster run's run_metadata.json records "
            "its orchestration"
        )
    if observed.get("status") != "completed":
        out.append(
            f"field run_metadata: the run's status {observed.get('status')!r} is not "
            "'completed'"
        )
    if observed.get("deck_sha256") != rec["deck_sha256"]:
        out.append(
            "field run_metadata: the solver's deck sha256 "
            f"{str(observed.get('deck_sha256'))[:12]} is not deck_sha256"
        )
    image = observed.get("docker_image")
    ran = image.rpartition("@")[2] if isinstance(image, str) else ""
    if ran != image_digest:
        out.append(
            f"field run_metadata: the run's image {ran[:19]!r} is not the manifest's "
            f"{image_digest[:19]}"
        )
    models = observed.get("gpu_models")
    if (
        not isinstance(models, list)
        or not models
        or not all(isinstance(m, str) and gpu_matches(gpu, m) for m in models)
    ):
        out.append(f"field run_metadata: the run's GPUs {models!r} are not all {gpu}")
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
    vertex_sha = (manifest.get("wing_vertex") or {}).get("sha256")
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
            if not gpu_matches(gpu, rec["gpu_model"]):
                problems.append(
                    f"field gpu_model {rec['gpu_model']!r}; expected an {gpu}"
                )
            problems += observed_problems(
                rec,
                cluster=entry["host_class"] == CLUSTER_HOST_CLASS,
                gpu=gpu,
                image_digest=image_digest,
            )
        if rec["wing_vertex_sha256"] != vertex_sha:
            problems.append(
                "field wing_vertex_sha256 is not the manifest's wing.vertex"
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
    """The reduced force table: each run's raw force rows, ``init_iter`` duplicates dropped.

    A run whose rows repeat a step other than 0 keeps every raw row, so the report refuses it
    by name from the table as from the raw CSV. No CSVs give an empty table.
    """
    frames = [pd.DataFrame(columns=list(TABLE_COLUMNS))]
    for name, path in csvs.items():
        raw = pd.read_csv(path)
        try:
            rows = deduplicate_init_iter_rows(raw, name=name, csv_path=path)
        except ValueError:
            rows = raw
        frames.append(rows[list(TABLE_COLUMNS[1:])].assign(run=name))
    table = pd.concat([f for f in frames if not f.empty] or frames, ignore_index=True)
    return table[list(TABLE_COLUMNS)]


def force_column_problem(raw: pd.DataFrame) -> str | None:
    """Why a raw force CSV's ``iStep``, ``time``, ``Fx``, ``Fy``, ``Fz`` are unusable, if so.

    A CSV with a header and no rows (a run that stopped before its first force row) is usable:
    its columns have no type to check, and the run has no steps.
    """
    for column in TABLE_COLUMNS[1:]:
        if column not in raw.columns:
            return f"has no column {column}"
        values = raw[column]
        if len(raw) and (
            not pd.api.types.is_numeric_dtype(values)
            or pd.api.types.is_bool_dtype(values)
        ):
            return f"has a column {column} that is not numeric"
    return None


def raw_force_csvs(
    records: Mapping[str, Mapping],
    refusals: Mapping[str, Sequence[str]],
    raw_dir: Path | str,
) -> tuple[dict[str, Path], dict[str, list[str]]]:
    """Each accepted record's ``RAW/<name>/IB_Particle_1.csv``, checked against its record.

    Returns:
        The CSVs whose sha256 is the record's ``force_csv_sha256``, and for every other CSV
        found, the refusal naming it (its rows are not used).
    """
    csvs: dict[str, Path] = {}
    problems: dict[str, list[str]] = {}
    for name, rec in records.items():
        if refusals.get(name):
            continue
        path = Path(raw_dir) / name / "IB_Particle_1.csv"
        if not path.is_file():
            continue
        if _sha256_file(path) != rec.get("force_csv_sha256"):
            problems[name] = [f"{path} differs from field force_csv_sha256"]
            continue
        try:
            raw = pd.read_csv(path)
        except ValueError as exc:  # pandas' EmptyDataError and ParserError
            problems[name] = [f"{path} is not a CSV: {exc}"]
            continue
        problem = force_column_problem(raw)
        if problem:
            problems[name] = [f"{path} {problem}"]
            continue
        csvs[name] = path
    return csvs, problems


def merge_refusals(*parts: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    """The refusals of every part, by name, in order."""
    out: dict[str, list[str]] = {}
    for part in parts:
        for name, problems in part.items():
            out.setdefault(name, []).extend(problems)
    return out


def write_table(path: Path | str, table: pd.DataFrame) -> None:
    """Write the table as CSV with LF line ends (floats round-trip exactly)."""
    text = table[list(TABLE_COLUMNS)].to_csv(index=False, lineterminator="\n")
    Path(path).write_bytes(text.encode("utf-8"))


def read_table(path: Path | str) -> pd.DataFrame:
    """The reduced force table written by :func:`write_table`, floats read back exactly.

    Raises:
        ValueError: When the file is not a CSV or its columns are not TABLE_COLUMNS.
    """
    try:
        table = pd.read_csv(path, float_precision="round_trip")
    except ValueError as exc:  # pandas' EmptyDataError and ParserError are ValueErrors
        raise ValueError(f"{Path(path).name} is not a CSV: {exc}") from exc
    if tuple(table.columns) != TABLE_COLUMNS:
        raise ValueError(
            f"{Path(path).name}: columns {list(table.columns)} are not {list(TABLE_COLUMNS)}"
        )
    return table


def _body(rows: pd.DataFrame, kin: mr.KinematicsPoint, name: str) -> pd.DataFrame:
    """The body frame of ``rows``; non-finite forces give non-finite coefficients.

    ``reconstruct_wing_body_forces`` refuses a non-finite force, so such rows are not passed to
    it: every coefficient is NaN, and the run is inadmissible ("a force value is not finite").
    """
    values = rows[list(TABLE_COLUMNS[2:])].to_numpy(dtype=float)
    if not np.all(np.isfinite(values)):
        time = rows["time"].to_numpy(dtype=float)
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

    A run whose rows cannot be reconstructed (a repeated step, say), or whose record has no
    steps (a force CSV with a header and no rows), has no frame; its message is put in
    ``errors`` when given.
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
            if errors is not None and records[name].get("steps") == 0:
                errors[name] = "the force CSV has no rows"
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
        if refusals.get(row.name):
            reason = "record refused: " + "; ".join(refusals[row.name])
            entries[row.name] = {"admissible": False, "reasons": [reason], "peaks": {}}
            continue
        if row.name not in records:
            continue
        if row.name not in frames:
            reasons = [errors.get(row.name, "no rows in the force table")]
            dt = records[row.name].get("dt_min_interior")
            if not mr.dt_matches(dt):
                reasons.append(
                    f"dt_min_interior {dt!r} is not ns.fixed_dt {mr.FIXED_DT!r}"
                )
            entries[row.name] = {"admissible": False, "reasons": reasons, "peaks": {}}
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
            "ratio": g_ref / mr.gci_threshold(g_ctrl) if math.isfinite(g_ctrl) else NAN,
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
        mean_abs[row.name] = {
            c: float(np.mean(np.abs(v))) if v.size else NAN for c, v in values.items()
        }
        rms_abs[row.name] = {
            c: float(np.sqrt(np.mean(v**2))) if v.size else NAN
            for c, v in values.items()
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


def _last_step(frame: pd.DataFrame) -> int | None:
    steps = frame["n"].to_numpy(dtype=float)
    steps = steps[np.isfinite(steps)]
    return int(steps.max()) if steps.size else None


def _late_centre(frame: pd.DataFrame, centre: float, f_star: float) -> float | None:
    last = _last_step(frame)
    if last is None:
        return None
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
        last = _last_step(frame)
        complete = 0 if last is None else (last + 1) // mr.steps_per_beat(f_star)
        tau = _tau(frame, f_star)
        beats = [
            _phased(frame, f_star, (tau >= b) & (tau < b + 1)) for b in range(complete)
        ]
        # beats[i] is beat i + 1 (τ in [i, i + 1)); every beat counts ("over the run's
        # beats"), so beat 2 is paired with beat 1, start-up included.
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
    window: dict = {c: {"gci_fine": NAN, "observed_order": NAN} for c in mr.COMPONENTS}
    error = None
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
            except ValueError as exc:
                result, error = None, str(exc)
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
        "window_error": error,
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


def hardware_probe(
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    probes: Sequence[mr.ProbeRow] = mr.PROBE_TABLE,
) -> mr.ProbeRow | None:
    """The probe on another host class than its run (``VAL_C_PROBE``: A40 against gh-04)."""
    by_run = {r.name: r for r in runs}
    hardware = [p for p in probes if p.host != by_run[p.run].host]
    return hardware[0] if hardware else None


def hardware_distance(
    frames: Mapping[str, pd.DataFrame],
    *,
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    probes: Sequence[mr.ProbeRow] = mr.PROBE_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
) -> dict:
    """D between the hardware probe and its run over t < HARDWARE_WINDOW_END.

    ``boundary_pilot.distance`` with those rows as the single frame and ``beat`` = 1, which
    drops phase < ``boundary_pilot.PHASE_START``.
    """
    p = hardware_probe(runs, probes)
    if p is None or p.name not in frames or p.run not in frames:
        return {c: NAN for c in mr.COMPONENTS}
    probe, run = p.name, p.run
    by_run = {r.name: r for r in runs}
    f_star = _kin(kinematics)[by_run[run].kinematics].f_star
    cut = [
        _phased(f, f_star, f["time"].to_numpy(dtype=float) < mr.HARDWARE_WINDOW_END)
        for f in (frames[probe], frames[run])
    ]
    return {c: bp.distance([cut[0]], [cut[1]], 1, c) for c in mr.COMPONENTS}


def select_runs(
    records: Mapping[str, Mapping],
    table: pd.DataFrame,
    *,
    refusals: Mapping[str, Sequence[str]],
    runs: Sequence[mr.RunRow] = mr.RUN_TABLE,
    probes: Sequence[mr.ProbeRow] = mr.PROBE_TABLE,
    kinematics: Sequence[mr.KinematicsPoint] = mr.KINEMATICS,
) -> tuple[dict[str, pd.DataFrame], dict[str, dict], dict[str, str]]:
    """From the records, their refusals and the force table to what the outcome rule reads.

    Returns:
        The body frames of every run and probe with an accepted record and rows, each run's
        entry of the outcome mapping (admissibility, reasons, peaks), and the reconstruction
        error of each run or probe whose rows gave no frame. Pinned, with what it calls.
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
    entries = _run_entries(records, frames, refusals, runs, kinematics, errors)
    return frames, entries, errors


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

    The graded pairs (computed once) are under ``_pairs``, the body frames under ``_frames``
    and the reconstruction errors under ``_errors``; :func:`build_report` takes them out before
    grading.
    """
    frames, entries, errors = select_runs(
        records,
        table,
        refusals=refusals,
        runs=runs,
        probes=probes,
        kinematics=kinematics,
    )
    mapping: dict = {
        "runs": entries,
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
        "hardware": hardware_distance(
            frames, runs=runs, probes=probes, kinematics=kinematics
        ),
    }
    mapping["_pairs"] = graded
    mapping["_frames"] = frames
    mapping["_errors"] = errors
    return mapping


def probe_admissibility(
    records: Mapping[str, Mapping],
    frames: Mapping[str, pd.DataFrame],
    refusals: Mapping[str, Sequence[str]],
    probes: Sequence[mr.ProbeRow] = mr.PROBE_TABLE,
    errors: Mapping[str, str] | None = None,
) -> dict:
    """Each probe's admissibility (a launch gate, never read by the outcome).

    ``errors`` holds the reconstruction error of a probe whose rows gave no frame.
    """
    out: dict = {}
    for p in probes:
        rec = records.get(p.name)
        if refusals.get(p.name):
            reasons = ["record refused: " + "; ".join(refusals[p.name])]
        elif rec is None:
            reasons = ["missing"]
        else:
            reasons = mr.probe_problems(
                frames.get(p.name),
                stop_time=p.stop_time,
                dt_min_interior=rec.get("dt_min_interior"),
                log_text="\n".join(rec.get("arena_failures", [])),
            )
            if errors and p.name in errors:  # its rows gave no frame: say why
                reasons = [
                    errors[p.name] if r == "no force CSV" else r for r in reasons
                ]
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
    """The pilot report: the outcome, the graded pairs, the probes and the diagnostics.

    Only records that are objects are read past the refusals; every record is listed.
    """
    listed = records
    records = {n: r for n, r in records.items() if isinstance(r, Mapping)}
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
    errors = mapping.pop("_errors")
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
            "accepted": sorted(
                n for n in listed if n in records and not refusals.get(n)
            ),
            "refused": {n: list(r) for n, r in sorted(refusals.items()) if r},
        },
        "runs": {
            n: {"admissible": e["admissible"], "reasons": e["reasons"]}
            for n, e in mapping["runs"].items()
        },
        "probes": probe_admissibility(records, frames, refusals, probes, errors),
        "table_sha256": table_hashes(table),
        "graded": graded_view,
        "diagnostics": mapping["diagnostics"],
    }


def table_hashes(table: pd.DataFrame) -> dict[str, str]:
    """SHA-256 of each run's rows of the force table, as :func:`write_table` writes them."""
    out = {}
    for name in sorted(table["run"].unique()):
        rows = table[table["run"] == name][list(TABLE_COLUMNS)]
        text = rows.to_csv(index=False, lineterminator="\n")
        out[str(name)] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return out


def load_records(folder: Path | str) -> dict[str, dict]:
    """Every ``*.json`` record in ``folder``, by file stem (an absent folder has none).

    Raises:
        ValueError: Naming a file that is not JSON.
    """
    return {p.stem: _read_json(p, p.name) for p in sorted(Path(folder).glob("*.json"))}


def probe_gate_problems(
    repo_root: Path | str,
    *,
    records_dir: Path | str,
    raw_dir: Path | str,
    pilot_dir: Path | str | None = None,
    runner: Runner = subprocess.run,
    is_ancestor: Callable[[str, str], bool] | None = None,
) -> list[str]:
    """Why the full runs may not start: each gate probe that is not admissible.

    The gate probes are :func:`mosquito_reference.launch_gate_probes`; each needs an accepted
    record in ``records_dir`` and its force CSV, matching the record, in ``raw_dir``.
    """
    root = Path(repo_root)
    pilot = Path(pilot_dir) if pilot_dir else root / mr.PILOT_DIR
    gate = mr.launch_gate_probes()
    records = {n: r for n, r in load_records(records_dir).items() if n in gate}
    refusals = record_refusals(
        records,
        repo_root=root,
        manifest=load_manifest(pilot),
        deviations=load_deviations(pilot / DEVIATIONS_NAME),
        current=current_pins(root),
        is_ancestor=is_ancestor,
        runner=runner,
    )
    csvs, raw_problems = raw_force_csvs(records, refusals, raw_dir)
    refusals = merge_refusals(refusals, raw_problems)
    errors: dict[str, str] = {}
    frames = run_frames(records, force_table(csvs), refusals=refusals, errors=errors)
    probes = [p for p in mr.PROBE_TABLE if p.name in gate]
    admissibility = probe_admissibility(records, frames, refusals, probes, errors)
    return [
        f"{name}: {'; '.join(a['reasons'])}"
        for name, a in admissibility.items()
        if not a["admissible"]
    ]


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


def write_record(path: Path | str, record: Mapping) -> None:
    """Write one run record through ``boundary_pilot_report.write_json``."""
    bpr.write_json(path, jsonable(record))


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
            mr.gci_threshold(g_ctrl) if isinstance(g_ctrl, int | float) else None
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
