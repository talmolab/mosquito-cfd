"""Boundary pilot launch, run records, pins, coefficient table, report, figures and decision.

OpenSpec change ``decide-boundary-model`` (advances #247, #248). This module is **not gated**: it
holds the plumbing around the gated decision logic in :mod:`mosquito_cfd.benchmarks.boundary_pilot`
(see the spec requirements "Pilot launch, records, pins and provenance", "Pilot report and data
products are reproducible from the repository" and "The boundary decision is recorded"). The
report-only slice figure and the generated block of ``DECISION.md`` are here too.

**Pins.** A run record stores ``dependency_sha256``: one SHA-256 per entry of the gated module's
``PINNED_FUNCTIONS``, ``PINNED_CLASSES`` (``ast.dump`` of the definition, so comments and
formatting do not count) and ``PINNED_CONSTANTS`` (canonical JSON of the value). Source text is
read through an injectable provider, so tests never edit repository files.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import importlib
import inspect
import json
import math
import re
import shlex
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.force_surrogate import settling
from mosquito_cfd.force_surrogate.dataset import deduplicate_init_iter_rows
from mosquito_cfd.force_surrogate.metadata_capture import read_dt_series_from_run_log

GATED_MODULE = "mosquito_cfd.benchmarks.boundary_pilot"
SourceProvider = Callable[[str], str]


# --------------------------------------------------------------------------- pins


def module_source(module_name: str) -> str:
    """The source text of an importable module (the default source provider)."""
    path = inspect.getsourcefile(importlib.import_module(module_name))
    if path is None:
        raise ValueError(f"no source file for {module_name}")
    return Path(path).read_text(encoding="utf-8")


def _split_key(key: str) -> tuple[str, str]:
    module, _, name = key.partition(":")
    if not module or not name:
        raise ValueError(f"pin {key!r} is not 'module:name'")
    return module, name


def _find_definition(tree: ast.Module, qualname: str) -> ast.AST:
    """The ``def`` or ``class`` of ``qualname`` (``Class.method`` allowed) in ``tree``."""
    body: list[ast.stmt] = tree.body
    node: ast.AST | None = None
    for part in qualname.split("."):
        node = next(
            (
                n
                for n in body
                if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
                and n.name == part
            ),
            None,
        )
        if node is None:
            raise KeyError(f"{qualname} is not defined")
        body = getattr(node, "body", [])
    assert node is not None
    return node


def canonical_json(value: object) -> str:
    """Canonical JSON of a pinned constant (an ndarray via ``tolist()``, a pattern by its text).

    Raises:
        TypeError: For a value with no canonical form.
    """

    def convert(v: object) -> object:
        if isinstance(v, np.ndarray):
            return {"ndarray": v.tolist(), "dtype": str(v.dtype)}
        if isinstance(v, np.generic):
            return v.item()
        if isinstance(v, re.Pattern):
            return {"pattern": v.pattern, "flags": int(v.flags)}
        if isinstance(v, tuple | list):
            return [convert(x) for x in v]
        if isinstance(v, frozenset | set):
            return sorted((convert(x) for x in v), key=repr)
        if isinstance(v, Mapping):
            return {str(k): convert(x) for k, x in v.items()}
        if v is None or isinstance(v, bool | int | float | str):
            return v
        raise TypeError(f"no canonical JSON for a pinned constant of type {type(v)}")

    return json.dumps(convert(value), sort_keys=True, separators=(",", ":"))


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def dependency_hashes(
    *,
    functions: Iterable[str] | None = None,
    classes: Iterable[str] | None = None,
    constants: Iterable[str] | None = None,
    source: SourceProvider = module_source,
) -> dict[str, str]:
    """``dependency_sha256``: one SHA-256 per pinned function, class and constant.

    Functions and classes hash ``ast.dump`` of their definition (default
    ``include_attributes=False``); constants hash :func:`canonical_json` of the imported value.
    Defaults to the gated module's ``PINNED_*`` tuples.
    """
    functions = bp.PINNED_FUNCTIONS if functions is None else functions
    classes = bp.PINNED_CLASSES if classes is None else classes
    constants = bp.PINNED_CONSTANTS if constants is None else constants
    trees: dict[str, ast.Module] = {}

    def tree(module: str) -> ast.Module:
        if module not in trees:
            trees[module] = ast.parse(source(module))
        return trees[module]

    out: dict[str, str] = {}
    for key in [*functions, *classes]:
        module, name = _split_key(key)
        out[key] = _sha256_text(ast.dump(_find_definition(tree(module), name)))
    for key in constants:
        module, name = _split_key(key)
        value = getattr(importlib.import_module(module), name)
        out[key] = _sha256_text(canonical_json(value))
    return dict(sorted(out.items()))


def _defining_module(
    module: str, name: str, seen: frozenset = frozenset()
) -> str | None:
    """Where ``name`` (as seen from ``module``) is assigned, as ``module:name``.

    Follows ``from x import name`` within ``mosquito_cfd``; None outside the package.
    """
    if not module.startswith("mosquito_cfd") or (module, name) in seen:
        return None
    seen = seen | {(module, name)}
    tree = ast.parse(module_source(module))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == name for t in node.targets
        ):
            return f"{module}:{name}"
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
        ):
            return f"{module}:{name}"
        if isinstance(node, ast.ImportFrom) and node.module:
            source_module = node.module
            if node.level:
                base = module.rsplit(".", node.level)[0]
                source_module = f"{base}.{node.module}"
            for alias in node.names:
                if (alias.asname or alias.name) == name:
                    return _defining_module(source_module, alias.name, seen)
    return None


def _locals(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for n in ast.walk(node):
        if isinstance(n, ast.arg):
            names.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store | ast.Del):
            names.add(n.id)
    return names


def _classify(obj: object, module: str, name: str) -> tuple[str, str] | None:
    if inspect.ismodule(obj):
        return None
    if inspect.isfunction(obj) or inspect.isclass(obj):
        owner = getattr(obj, "__module__", "") or ""
        if not owner.startswith("mosquito_cfd"):
            return None
        kind = "class" if inspect.isclass(obj) else "function"
        return kind, f"{owner}:{obj.__qualname__}"
    if callable(obj) and not isinstance(obj, re.Pattern):
        return None
    key = _defining_module(module, name)
    return ("constant", key) if key else None


def references(module: str, node: ast.AST) -> set[tuple[str, str]]:
    """Every ``mosquito_cfd`` function, class and module constant ``node`` uses.

    Names resolve through the module's globals (locals and parameters excepted); an attribute
    of an imported ``mosquito_cfd`` module resolves through that module.
    """
    namespace = vars(importlib.import_module(module))
    local = _locals(node)
    found: set[tuple[str, str]] = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            if n.id in local or n.id not in namespace:
                continue
            hit = _classify(namespace[n.id], module, n.id)
        elif (
            isinstance(n, ast.Attribute)
            and isinstance(n.value, ast.Name)
            and n.value.id in namespace
            and inspect.ismodule(namespace[n.value.id])
            and namespace[n.value.id].__name__.startswith("mosquito_cfd")
        ):
            target = namespace[n.value.id]
            if not hasattr(target, n.attr):
                continue
            hit = _classify(getattr(target, n.attr), target.__name__, n.attr)
        else:
            continue
        if hit is not None:
            found.add(hit)
    return found


def closure_problems(
    *,
    functions: Iterable[str] | None = None,
    classes: Iterable[str] | None = None,
    constants: Iterable[str] | None = None,
) -> list[str]:
    """What the pins miss.

    Every ``mosquito_cfd`` function, class or constant that the gated module or a pinned
    definition uses, and that is neither pinned nor in the gated module.
    """
    functions = set(bp.PINNED_FUNCTIONS if functions is None else functions)
    classes = set(bp.PINNED_CLASSES if classes is None else classes)
    constants = set(bp.PINNED_CONSTANTS if constants is None else constants)
    pinned = {"function": functions, "class": classes, "constant": constants}
    roots: list[tuple[str, ast.AST]] = [
        (GATED_MODULE, ast.parse(module_source(GATED_MODULE)))
    ]
    for key in sorted(functions | classes):
        module, name = _split_key(key)
        roots.append((module, _find_definition(ast.parse(module_source(module)), name)))
    problems: set[str] = set()
    for module, node in roots:
        for kind, key in references(module, node):
            if key.startswith(f"{GATED_MODULE}:"):
                continue
            if key not in pinned[kind]:
                problems.add(f"{kind} {key} is used by {module} but not pinned")
    return sorted(problems)


def gated_hashes(repo_root: Path | str) -> dict[str, str]:
    """``gated_sha256``: SHA-256 of ``PREREGISTRATION.md`` and ``boundary_pilot.py``."""
    root = Path(repo_root)
    return {
        rel: hashlib.sha256((root / rel).read_bytes()).hexdigest()
        for rel in bp.GATED_FILES
    }


def _finite_or_none(value: float) -> float | None:
    return float(value) if value is not None and math.isfinite(value) else None


def write_json(path: Path | str, obj: object) -> None:
    """Write JSON with LF line endings (no NaN or infinity allowed)."""
    text = json.dumps(obj, indent=2, allow_nan=False) + "\n"
    Path(path).write_bytes(text.encode("utf-8"))


def build_args_iamrex(repo_root: Path | str) -> str:
    """``IAMREX_COMMIT`` from ``docker/build-args.env`` (the image's IAMReX label)."""
    text = (Path(repo_root) / "docker" / "build-args.env").read_text(encoding="utf-8")
    found = re.findall(r"^IAMREX_COMMIT=([0-9a-f]{40})\s*$", text, re.MULTILINE)
    if len(found) != 1:
        raise ValueError("docker/build-args.env must set IAMREX_COMMIT exactly once")
    return found[0]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------------- launch

UPSTREAM = "origin/main"
Runner = Callable[..., "subprocess.CompletedProcess"]


class LaunchRefused(ValueError):
    """``launch`` refuses.

    A failed fetch, a dirty tree, HEAD off ``origin/main``, or a records directory inside the
    repository.
    """


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def launch(
    repo_root: Path | str, records_dir: Path | str, *, runner: Runner = subprocess.run
) -> dict:
    """Check the launch checkout and write ``<records_dir>/launch.json``.

    Raises:
        LaunchRefused: naming the reason; nothing is written.
    """
    root, records = Path(repo_root), Path(records_dir)
    if _inside(records, root):
        raise LaunchRefused(
            f"records directory {records} is inside the repository; records are written "
            "outside the checkout and copied into the results branch"
        )
    fetched = runner(["git", "fetch", "origin", "main"], cwd=root, capture_output=True)
    if fetched.returncode != 0:
        raise LaunchRefused("git fetch origin main failed")
    state = settling.git_launch_state(root, runner=runner)
    state["launched_at"] = datetime.now(UTC).isoformat(timespec="microseconds")
    dirty = settling._dirty_lines(state["git_status_porcelain"])
    if dirty:
        raise LaunchRefused(f"the tree is dirty: {dirty[0]!r}")
    ancestor = runner(
        ["git", "merge-base", "--is-ancestor", "HEAD", UPSTREAM],
        cwd=root,
        capture_output=True,
    )
    if ancestor.returncode != 0:
        raise LaunchRefused(f"HEAD is not an ancestor of {UPSTREAM}")
    current = records / "launch.json"
    if current.exists():
        # A relaunch (after a fast-forward pull) must descend from the previous launch, or its
        # records would be refused by `report` only after the runs.
        previous = json.loads(current.read_text(encoding="utf-8"))["start_commit"]
        descends = runner(
            ["git", "merge-base", "--is-ancestor", previous, "HEAD"],
            cwd=root,
            capture_output=True,
        )
        if descends.returncode != 0:
            raise LaunchRefused(
                f"HEAD does not descend from the previous launch's start commit "
                f"{previous[:12]}"
            )
    records.mkdir(parents=True, exist_ok=True)
    if current.exists():
        # A relaunch after a fast-forward pull: keep every earlier launch state.
        n = 1
        while (records / f"launch_{n}.json").exists():
            n += 1
        current.rename(records / f"launch_{n}.json")
    write_json(current, state)
    return state


# --------------------------------------------------------------------------- records

RECORD_SCHEMA_VERSION = 1
KINDS = ("probe", "full", "control", "c4_probe", "confirm")
TABLE_KINDS = bp.TABLE_KINDS
PROBE_OVERRIDES = [f"max_step={bp.PROBE_STEPS}"]
_NUMBER = (int, float)
# Measured from run.log; null when the run diverged (NaN) or aborted (no "Run time" line), so
# that such a run still gets a record (and is then inadmissible).
_NUMBER_OR_NULL = (int, float, type(None))
_NULLABLE = (
    "wall_time_s",
    "seconds_per_step",
    "dt_min",
    "dt_min_interior",
    "u_abs_max",
)
RECORD_FIELDS: dict[str, tuple[type, ...]] = {
    "schema_version": (int,),
    "run": (str,),
    "box": (str,),
    "kinematics": (str,),
    "kind": (str,),
    "overrides": (list,),
    "confirms": (list, type(None)),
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
    "u_abs_max": _NUMBER_OR_NULL,
    "force_csv_sha256": (str,),
    "run_log_sha256": (str,),
    "start_commit": (str,),
    "launched_at": (str,),
    "recorded_at": (str,),
    "provenance": (dict,),
    "gated_sha256": (dict,),
    "dependency_sha256": (dict,),
    "python_minor": (str,),
    "orchestration": (dict,),
    "controls": (dict,),
    "vv_peaks": (dict, type(None)),
}
_RUN_TIME = re.compile(r"^Run time\s*=\s*([0-9.eE+-]+)", re.MULTILINE)
_U_MAX = re.compile(r"^max\(abs\(u/v/w\)\)\s*=\s*(\S+)\s+(\S+)\s+(\S+)", re.MULTILINE)


def parse_run_log(path: Path | str) -> dict:
    """Wall time, ``dt_min`` (all steps and interior steps) and ``|u|max`` from ``run.log``.

    The interior excludes the final step, which the solver clamps to land on ``stop_time``.
    ``|u|max`` is the largest component of every ``max(abs(u/v/w))`` line; a NaN anywhere
    makes it NaN (and a NaN ``DT`` makes ``dt_min`` NaN). ``wall_time_s`` is None when the
    run aborted before its ``Run time`` line.

    Raises:
        ValueError: If the log has more than one ``Run time`` line (a restarted run), fewer
            than 2 steps, or no ``max(abs(u/v/w))`` line.
    """
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    wall = _RUN_TIME.findall(text)
    if len(wall) > 1:
        raise ValueError(f"{path}: {len(wall)} 'Run time' lines (a restarted run)")
    dts = np.asarray(read_dt_series_from_run_log(path), dtype=float)
    if len(dts) < 2:
        raise ValueError(f"{path}: fewer than 2 STEP lines")
    speeds = np.asarray(
        [float(v) for line in _U_MAX.findall(text) for v in line], dtype=float
    )
    if not speeds.size:
        raise ValueError(f"{path}: no max(abs(u/v/w)) line")
    return {
        "wall_time_s": float(wall[0]) if wall else None,
        "steps_logged": int(len(dts)),
        "dt_min": float(np.min(dts)),
        "dt_min_interior": float(np.min(dts[:-1])),
        "u_abs_max": float(np.max(speeds)),
    }


def _deck_entries(manifest: Mapping) -> list[dict]:
    return [*manifest.get("decks", []), *manifest.get("fallback_decks", [])]


def deck_entry(manifest: Mapping, deck_sha256: str) -> dict | None:
    """The manifest entry (a pilot deck or a listed fallback deck) with this sha256."""
    return next(
        (e for e in _deck_entries(manifest) if e["sha256"] == deck_sha256), None
    )


# --------------------------------------------------------------------------- confirmation decks


def parse_confirmation(text: str) -> tuple[str, str, str]:
    """The ``y,z,x`` choices of ``decks --confirm`` as a tuple, in :data:`bp.AXES` order.

    Raises:
        ValueError: Unless there are exactly three comma-separated choices.
    """
    parts = [p.strip() for p in str(text).split(",")]
    if len(parts) != len(bp.AXES) or not all(parts):
        raise ValueError(
            f"a confirmation takes three choices, y,z,x (in that order); got {text!r}"
        )
    y, z, x = parts
    return y, z, x


def check_confirmation_choices(choices: object) -> tuple[str, str, str]:
    """``choices`` as a (y, z, x) tuple, each an option of its axis.

    Raises:
        ValueError: Unless ``choices`` is a list or tuple of three strings, each an option
            of its axis in :data:`bp.AXES` order.
    """
    if not isinstance(choices, list | tuple) or len(choices) != len(bp.AXES):
        raise ValueError(
            f"a confirmation needs three choices (y, z, x), not {choices!r}"
        )
    for axis, choice in zip(bp.AXES, choices, strict=True):
        if not isinstance(choice, str) or choice not in bp.AXIS_OPTIONS[axis]:
            raise ValueError(
                f"{choice!r} is not an option of axis {axis} "
                f"({', '.join(bp.AXIS_OPTIONS[axis])})"
            )
    y, z, x = choices
    return y, z, x


def add_confirmation_decks(
    files: Mapping[str, bytes], repo_root: Path | str, choices: Iterable[str]
) -> dict[str, bytes]:
    """``files`` plus one ``CONFIRM_<k>`` deck per kinematics, of the production box of ``choices``.

    Task 7.4 of decide-boundary-model: the confirmation runs the spec requires when the decided
    production box matches no box already run. The decks are rendered with the gated module's
    own functions (box values, run settings, gate, header and manifest entry), so the gated file
    is unchanged. The entries go into the manifest's ``decks`` list (the list the gated decision
    reads), with ``kind`` ``confirm`` and ``confirms`` the choices; the manifest's ``confirm``
    key records the choices, so that a later ``decks`` regenerates them.

    Raises:
        ValueError: If ``choices`` are not three options of their axes (y, z, x), if their
            production box equals a box already run (no confirmation is needed), or if
            ``files`` are fallback files (fallback-mode confirmation is not supported).
    """
    choices = check_confirmation_choices(tuple(choices))
    manifest = json.loads(files[bp.MANIFEST_NAME])
    if manifest.get("fallback"):
        # A fallback is triggered by R or R2 before any decision, so a fallback pilot that
        # also needs a confirmation has not happened; its R′ production box would need its own
        # deck rules. Refuse rather than guess.
        raise ValueError(
            "confirmation decks for a fallback (R′) pilot are not supported; "
            "it needs the user's decision first"
        )
    by_axis = dict(zip(bp.AXES, choices, strict=True))
    production = bp.production_box(by_axis)
    matched = bp.match_box(production)
    if matched is not None:
        raise ValueError(
            f"the production box of {choices} equals {matched}, a box already run; "
            "it needs no confirmation run"
        )
    box = dataclasses.replace(production, name=bp.CONFIRM)
    root = Path(repo_root)
    markers = bp.rest_markers(repo_root=root)
    out = dict(files)
    entries = []
    for k in bp.KINEMATICS:
        kin = bp.read_kinematics(k, repo_root=root)
        base_bytes = (root / kin.base_deck).read_bytes()
        run = f"{bp.CONFIRM}_{k}"
        margins = bp.gate(box, bp.posed_extent(markers, kin))
        text = bp.render_deck(
            base_bytes.decode("utf-8"),
            bp.deck_overrides(box, kin),
            header=bp._header(run, kin, bp._sha256_bytes(base_bytes)),
        )
        path, entry = bp._deck_entry(run, box, kin, "confirm", text, margins)
        entry["confirms"] = list(choices)
        out[path] = text.encode("utf-8")
        entries.append(entry)
    manifest["decks"] = [*manifest["decks"], *entries]
    manifest["confirm"] = list(choices)
    out[bp.MANIFEST_NAME] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    return dict(sorted(out.items()))


def _comparison(result) -> dict:
    return {
        "passed": bool(result.passed),
        "n_compared": int(result.n_compared),
        "failures": list(result.failures),
    }


def _controls(
    *, root: Path, kind: str, run: str, csv: Path, deck: Path, c4_reference_csv
) -> dict:
    controls: dict = {}
    if run == "CUR_WALL_s55" and kind in ("full", "probe"):
        controls["C1"] = _comparison(
            bp.c1(csv, bp.c1_reference(root), probe=kind == "probe")
        )
    if run == "CUR_OUT_val" and kind == "full":
        controls["C2"] = _comparison(bp.c2(csv, root))
    if kind == "c4_probe":
        if c4_reference_csv is None:
            raise ValueError(
                "a c4_probe record needs the gh-04 probe CSV (c4_reference_csv)"
            )
        result = bp.c4(
            bp.coefficient_frame(csv, deck, name="a40"),
            bp.coefficient_frame(c4_reference_csv, deck, name="gh04"),
        )
        controls["C4"] = {
            "passed": bool(result.passed),
            "distances": {c: _finite_or_none(v) for c, v in result.distances.items()},
            "limits": dict(result.limits),
            "bit_level": _comparison(bp.c4_bit_level(csv, c4_reference_csv)),
            # The gh-04 probe this was compared with: check_records ties it to that record.
            "reference_csv_sha256": _sha256_file(Path(c4_reference_csv)),
        }
    return controls


def build_record(
    *,
    run_dir: Path | str,
    deck: Path | str,
    run: str,
    kind: str,
    launch: Mapping,
    repo_root: Path | str,
    gpu_model: str,
    host: str,
    image_digest: str,
    overrides: Iterable[str] = (),
    iamrex_label: str | None = None,
    confirms: Iterable[str] | None = None,
    c4_reference_csv: Path | str | None = None,
    runner: Runner = subprocess.run,
    recorded_at: str | None = None,
) -> dict:
    """One run record, observed from the run directory and the launch checkout.

    ``run_dir`` holds ``IB_Particle_1.csv`` and ``run.log``, and either ``run_metadata.json``
    (a cluster run: its ``command`` and ``orchestration`` are taken) or ``command.txt``. The
    IAMReX label defaults to ``docker/build-args.env``'s.

    Raises:
        ValueError: On an unknown kind, a deck that is not a committed pilot deck, a missing
            file, or a ``run_metadata.json`` deck hash that differs from ``deck``.
    """
    if kind not in KINDS:
        raise ValueError(f"kind {kind!r} is not one of {KINDS}")
    if not launch.get("launched_at"):
        raise ValueError("launch.json has no launched_at; run `launch` again")
    root, run_dir, deck = Path(repo_root), Path(run_dir), Path(deck)
    manifest = bp.load_manifest(root)
    deck_sha = _sha256_file(deck)
    entry = deck_entry(manifest, deck_sha)
    if entry is None:
        raise ValueError(
            f"{deck} is not a committed pilot deck (sha256 {deck_sha[:12]})"
        )
    csv, log = run_dir / "IB_Particle_1.csv", run_dir / "run.log"
    for path in (csv, log):
        if not path.is_file():
            raise ValueError(f"{path.name} is missing from {run_dir}")
    meta_path = run_dir / "run_metadata.json"
    meta = (
        json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    )
    if meta.get("deck_sha256") not in (None, deck_sha):
        raise ValueError(f"run_metadata.json records another deck than {deck}")
    if "command" in meta:
        command: list | str = list(meta["command"])
    else:
        command = (run_dir / "command.txt").read_text(encoding="utf-8").strip()
    log_info = parse_run_log(log)
    rows = deduplicate_init_iter_rows(pd.read_csv(csv), name=run, csv_path=csv)
    steps = len(rows)
    provenance = settling.git_provenance(root, launch=launch, runner=runner)
    kinematics = bp.read_kinematics(entry["kinematics"], repo_root=root)
    vv, vv_error = None, None
    if entry["kinematics"] == "val" and kind in TABLE_KINDS:
        try:
            vv = bp.vv_peaks(csv, kinematics)
        except ValueError as exc:  # a non-finite force in beat 1: S is then +inf
            vv_error = str(exc)
    wall = log_info["wall_time_s"]
    record = {
        "schema_version": RECORD_SCHEMA_VERSION,
        "run": run,
        "box": entry["box"],
        "kinematics": entry["kinematics"],
        "kind": kind,
        "overrides": list(overrides),
        "confirms": None if confirms is None else list(confirms),
        "deck_sha256": deck_sha,
        "image_digest": image_digest,
        "iamrex_label": iamrex_label or build_args_iamrex(root),
        "command": command,
        "gpu_model": gpu_model,
        "host": host,
        "wall_time_s": wall,
        "steps": steps,
        "seconds_per_step": wall / steps if wall is not None and steps else None,
        "dt_min": _finite_or_none(log_info["dt_min"]),
        "dt_min_interior": _finite_or_none(log_info["dt_min_interior"]),
        "u_abs_max": _finite_or_none(log_info["u_abs_max"]),
        "force_csv_sha256": _sha256_file(csv),
        "run_log_sha256": _sha256_file(log),
        "start_commit": str(launch["start_commit"]),
        "launched_at": str(launch["launched_at"]),
        "recorded_at": recorded_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "provenance": provenance,
        "gated_sha256": gated_hashes(root),
        "dependency_sha256": dependency_hashes(),
        "python_minor": f"{sys.version_info.major}.{sys.version_info.minor}",
        "orchestration": dict(meta.get("orchestration") or {}),
        "controls": _controls(
            root=root,
            kind=kind,
            run=run,
            csv=csv,
            deck=deck,
            c4_reference_csv=c4_reference_csv,
        ),
        "vv_peaks": vv,
    }
    if vv_error is not None:
        record["vv_peaks_error"] = vv_error
    return record


def record_field_problems(record: Mapping) -> list[str]:
    """Missing or mistyped record fields (a bool is not a number; a number is finite)."""
    out = []
    for name, types in RECORD_FIELDS.items():
        if name not in record:
            out.append(f"field {name} is missing")
            continue
        value = record[name]
        if isinstance(value, bool) or not isinstance(value, types):
            out.append(f"field {name} has type {type(value).__name__}")
        elif isinstance(value, float) and not math.isfinite(value):
            out.append(f"field {name} is not finite (write null)")
    if not out and record["kind"] not in KINDS:
        out.append(f"kind {record['kind']!r} is not one of {KINDS}")
    return out


def table_runs(records: Mapping[str, Mapping]) -> dict[str, str]:
    """Run id → kind of every record that goes into the coefficient table (not probes)."""
    return {r["run"]: r["kind"] for r in records.values() if r["kind"] in TABLE_KINDS}


def _deviation_ok(deviations: Iterable, item: str, old: str, new: str) -> bool:
    for entry in deviations:
        if (
            isinstance(entry, Mapping)
            and entry.get("item") == item
            and entry.get("old_sha256") == old
            and entry.get("new_sha256") == new
            and str(entry.get("reason", "")).strip()
            and str(entry.get("pr", "")).strip()
        ):
            return True
    return False


def _git_is_ancestor(root: Path, runner: Runner) -> Callable[[str, str], bool]:
    def is_ancestor(a: str, b: str) -> bool:
        done = runner(
            ["git", "merge-base", "--is-ancestor", a, b], cwd=root, capture_output=True
        )
        return done.returncode == 0

    return is_ancestor


def check_records(
    records: Mapping[str, Mapping],
    *,
    repo_root: Path | str,
    manifest: Mapping | None = None,
    deviations: Iterable = (),
    current: Mapping | None = None,
    python_minor: str | None = None,
    is_ancestor: Callable[[str, str], bool] | None = None,
    runner: Runner = subprocess.run,
) -> list[str]:
    """Every reason to refuse a record (empty when all are accepted).

    ``current`` (the ``report`` CLI only) holds the current ``gated_sha256`` and
    ``dependency_sha256``; a difference from the records is accepted only with a matching
    ``deviations.json`` entry (item, old and new sha256, reason, PR). Tests compare records with
    each other, never with code recomputed on a newer main.
    """
    root = Path(repo_root)
    manifest = bp.load_manifest(root) if manifest is None else manifest
    python_minor = python_minor or f"{sys.version_info.major}.{sys.version_info.minor}"
    label = build_args_iamrex(root)
    is_ancestor = is_ancestor or _git_is_ancestor(root, runner)
    if not records:
        return ["no records"]
    out: list[str] = []
    valid: dict[str, Mapping] = {}
    entries: dict[str, Mapping] = {}
    for name, rec in records.items():
        field_problems = record_field_problems(rec)
        if field_problems:
            out += [f"{name}: {p}" for p in field_problems]
            continue
        valid[name] = rec
        expected_name = (
            rec["run"] if rec["kind"] in TABLE_KINDS else f"{rec['kind']}_{rec['run']}"
        )
        if name != expected_name:
            out.append(f"{name}: the record's name should be {expected_name}")
        entry = deck_entry(manifest, rec["deck_sha256"])
        if entry is None:
            out.append(f"{name}: its deck matches no committed pilot or fallback deck")
        else:
            entries[name] = entry
            out += [f"{name}: {p}" for p in _deck_problems(rec, entry)]
        expected_overrides = (
            PROBE_OVERRIDES if rec["kind"] in ("probe", "c4_probe") else []
        )
        if rec["overrides"] != expected_overrides:
            out.append(
                f"{name}: overrides {rec['overrides']} for a {rec['kind']} record"
            )
        if entry is not None:
            tail = command_overrides(rec["command"], entry["path"])
            if tail is None:
                out.append(f"{name}: the command does not run its deck {entry['path']}")
            elif tail != rec["overrides"]:
                out.append(
                    f"{name}: overrides {rec['overrides']} but the command passes {tail}"
                )
        prov = rec["provenance"]
        if (
            prov.get("dirty_at_launch") is not False
            or prov.get("dirty_at_record") is not False
        ):
            out.append(f"{name}: dirty provenance")
        if (
            prov.get("head_commit") != rec["start_commit"]
            or prov.get("start_commit") != rec["start_commit"]
        ):
            out.append(f"{name}: provenance HEAD is not the start commit")
        if prov.get("ancestor_of_upstream") is not True:
            out.append(f"{name}: the start commit is not on {UPSTREAM}")
        if rec["iamrex_label"] != label:
            out.append(
                f"{name}: IAMReX label {rec['iamrex_label'][:12]} differs from "
                f"docker/build-args.env {label[:12]}"
            )
        if rec["python_minor"] != python_minor:
            out.append(
                f"{name}: python_minor {rec['python_minor']} differs from the running "
                f"python {python_minor} (ast.dump differs between minors)"
            )
    if not valid:
        return out
    for field in ("gated_sha256", "dependency_sha256", "python_minor"):
        values = {json.dumps(r[field], sort_keys=True) for r in valid.values()}
        if len(values) > 1:
            out.append(f"records disagree on {field}")
    out += _set_problems(valid, entries)
    # The first record is the first launched (records may be built in any order); its
    # start commit is the pilot base, which every record's start commit must descend from.
    first = min(
        valid.values(), key=lambda r: (r["launched_at"], r["recorded_at"], r["run"])
    )
    base = first["start_commit"]
    for name, rec in valid.items():
        if not is_ancestor(base, rec["start_commit"]):
            out.append(
                f"{name}: start_commit {rec['start_commit'][:12]} does not descend from the "
                f"first record's {base[:12]}"
            )
    if current is not None:
        for field in ("gated_sha256", "dependency_sha256"):
            recorded, now = first[field], current[field]
            for item in sorted(set(recorded) | set(now)):
                old, new = recorded.get(item), now.get(item)
                if old != new and not _deviation_ok(deviations, item, old, new):
                    out.append(
                        f"{item} changed since the runs ({str(old)[:12]} -> {str(new)[:12]}) "
                        "with no deviations.json entry"
                    )
    return out


def check_new_record(
    name: str, record: Mapping, existing: Mapping[str, Mapping], **kwargs
) -> list[str]:
    """``check_records`` of the records already written plus a new one (the ``record`` CLI).

    Set-level rules (C4's reference, duplicates, confirms) need the other records.

    Raises:
        ValueError: If a record of that name exists (records are evidence).
    """
    if name in existing:
        raise ValueError(f"a record named {name} exists; records are never overwritten")
    return check_records({**existing, name: record}, **kwargs)


def command_overrides(command: list | str, deck_path: str) -> list[str] | None:
    """The solver tokens after the deck in a run's command, or None if it runs another deck.

    The deck is the last token whose file name is the deck's (``inputs.3d.<run>``): a
    container command can name it earlier too, in a single-file mount. A ``key=value``
    token is a solver override even when its value ends in the deck's name.
    """
    tokens = list(command) if isinstance(command, list) else shlex.split(command)
    deck_name = Path(deck_path).name
    for i in range(len(tokens) - 1, -1, -1):
        token = str(tokens[i])
        if "=" in token:
            continue
        if token.replace("\\", "/").rsplit("/", 1)[-1] == deck_name:
            return [str(t) for t in tokens[i + 1 :]]
    return None


def _deck_problems(rec: Mapping, entry: Mapping) -> list[str]:
    """A record against its manifest deck: run, kind and hardware."""
    out = []
    kind = rec["kind"]
    if kind == "confirm":
        confirms = rec["confirms"]
        if not entry.get("confirms") or list(entry["confirms"]) != list(confirms or []):
            out.append(
                f"its deck is not a confirmation deck for {confirms} (generate one first)"
            )
        if rec["run"] != f"CONFIRM_{entry['kinematics']}":
            out.append(f"a confirm record of {entry['kinematics']} is CONFIRM_<k>")
    elif entry["run"] != rec["run"]:
        out.append(f"run {rec['run']} but the deck is {entry['run']}")
    allowed = {
        "full": ("full", "probe", "c4_probe"),
        "control": ("control", "probe"),
        "confirm": ("confirm", "probe"),
    }.get(entry["kind"], ())
    if kind not in allowed:
        out.append(f"kind {kind} on a {entry['kind']} deck")
    if kind == "c4_probe" and entry["run"] != "CUR_WALL_s55":
        out.append("a c4_probe runs the CUR_WALL_s55 deck")
    expected = "A40" if kind == "c4_probe" or entry["host_class"] == "a40" else "A5000"
    if expected not in rec["gpu_model"]:
        out.append(f"gpu_model {rec['gpu_model']!r}; expected an {expected}")
    return out


def _set_problems(
    valid: Mapping[str, Mapping], entries: Mapping[str, Mapping]
) -> list[str]:
    """Problems of the record set as a whole: duplicates, C4's reference, confirms.

    Duplicates are keyed on the run id as recorded, so a plain run and its fallback run (a
    fallback pilot keeps the plain one as evidence) are not duplicates.
    """
    out = []
    seen: dict[tuple[str, str], str] = {}
    for name, rec in valid.items():
        key = (rec["run"], rec["kind"])
        if key in seen:
            out.append(
                f"duplicate records for {key[1]} run {key[0]}: {seen[key]}, {name}"
            )
        seen.setdefault(key, name)
    probes = {
        r["force_csv_sha256"]
        for r in valid.values()
        if r["kind"] == "probe"
        and r["run"] == "CUR_WALL_s55"
        and "A5000" in r["gpu_model"]
    }
    for name, rec in valid.items():
        if rec["kind"] != "c4_probe":
            continue
        reference = (rec["controls"].get("C4") or {}).get("reference_csv_sha256")
        if not probes:
            out.append(f"{name}: C4 has no gh-04 probe record of CUR_WALL_s55")
        elif reference not in probes:
            out.append(f"{name}: C4's reference CSV is not the gh-04 probe's CSV")
    table = {
        n: r for n, r in valid.items() if r["kind"] in TABLE_KINDS and n in entries
    }
    confirms = {
        tuple(r["confirms"] or ()) for r in table.values() if r["kind"] == "confirm"
    }
    if len(confirms) > 1:
        out.append(f"the confirm records disagree: {sorted(confirms)}")
    return out


def confirmation_problems(records: Mapping[str, Mapping]) -> list[str]:
    """A confirmation is recorded for every kinematics, or for none (a report-time rule).

    The decision counts a missing ``CONFIRM_<k>`` as "matters", so a forgotten record would
    read as a failed confirmation. A failed run is recorded too (inadmissible), so every
    kinematics of a confirmation has a record. Not part of :func:`check_records`, which also
    checks each new record while the others are still running.
    """
    recorded = {r["run"] for r in records.values() if r.get("kind") == "confirm"}
    if not recorded:
        return []
    return [
        f"CONFIRM_{k}: no record, but {', '.join(sorted(recorded))} is recorded; "
        "a confirmation has a record per kinematics (a failed run is recorded too)"
        for k in bp.KINEMATICS
        if f"CONFIRM_{k}" not in recorded
    ]


def current_pins(
    repo_root: Path | str, *, source: SourceProvider = module_source
) -> dict:
    """The current code's ``gated_sha256`` and ``dependency_sha256`` (the ``report`` CLI)."""
    return {
        "gated_sha256": gated_hashes(repo_root),
        "dependency_sha256": dependency_hashes(source=source),
    }


# --------------------------------------------------------------------------- table

TABLE_COLUMNS: tuple[str, ...] = ("run", "time", "phase", "wingbeat", *bp.COEFFICIENTS)


def _record_by_run(records: Mapping[str, Mapping]) -> dict[str, Mapping]:
    return {r["run"]: r for r in records.values() if r["kind"] in TABLE_KINDS}


def coefficient_table(
    csvs: Mapping[str, Path | str],
    records: Mapping[str, Mapping],
    *,
    repo_root: Path | str,
) -> pd.DataFrame:
    """``pilot_coefficients.parquet``: every row of each full, control and confirmation run."""
    root = Path(repo_root)
    manifest = bp.load_manifest(root)
    by_run = _record_by_run(records)
    frames = []
    for run, csv in csvs.items():
        rec = by_run[run]
        entry = deck_entry(manifest, rec["deck_sha256"])
        deck = root / bp.PILOT_DIR / entry["path"]
        frame = bp.coefficient_frame(csv, deck, name=run)
        frame = frame.assign(run=run)
        frames.append(frame[list(TABLE_COLUMNS)])
    return pd.concat(frames, ignore_index=True)


def check_raw(
    table: pd.DataFrame,
    records: Mapping[str, Mapping],
    raw_dir: Path | str,
    *,
    repo_root: Path | str,
) -> list[str]:
    """Check the table against the raw CSVs that are present.

    Each ``<raw_dir>/<run>/IB_Particle_1.csv``'s sha256 against its record, the table against
    the CSV-derived coefficients (bit for bit), and the values only the record holds (the
    van Veen peaks, C1 and C2) against their recomputation from the CSV.
    """
    out: list[str] = []
    root = Path(repo_root)
    by_run = _record_by_run(records)
    manifest = bp.load_manifest(root)
    for run in sorted(set(table["run"])):
        csv = Path(raw_dir) / run / "IB_Particle_1.csv"
        if not csv.is_file():
            continue
        rec = by_run.get(run)
        if rec is None:
            out.append(f"{run}: no record for this table run")
            continue
        if _sha256_file(csv) != rec["force_csv_sha256"]:
            out.append(f"{run}: the raw CSV's sha256 is not the record's")
            continue
        entry = deck_entry(manifest, rec["deck_sha256"])
        deck = root / bp.PILOT_DIR / entry["path"]
        recomputed = _controls(
            root=root,
            kind=rec["kind"],
            run=run,
            csv=csv,
            deck=deck,
            c4_reference_csv=None,
        )
        for name, result in recomputed.items():
            if (rec["controls"].get(name) or {}).get("passed") != result["passed"]:
                out.append(f"{run}: the recorded {name} result differs from the CSV's")
        if rec["vv_peaks"] is not None:
            kin = bp.read_kinematics(entry["kinematics"], repo_root=root)
            if bp.vv_peaks(csv, kin) != rec["vv_peaks"]:
                out.append(f"{run}: the recorded vv_peaks differ from the CSV's")
        derived = coefficient_table({run: csv}, records, repo_root=repo_root)
        rows = table[table["run"] == run].reset_index(drop=True)
        if len(rows) != len(derived):
            out.append(
                f"{run}: the table has {len(rows)} rows, the CSV gives {len(derived)}"
            )
            continue
        for column in TABLE_COLUMNS[1:]:
            a = rows[column].to_numpy(dtype=float)
            b = derived[column].to_numpy(dtype=float)
            bad = np.flatnonzero(~((a == b) | (np.isnan(a) & np.isnan(b))))
            if len(bad):
                out.append(
                    f"{run}: table row {int(bad[0])} ({column}) differs from the CSV"
                )
                break
    return out


# --------------------------------------------------------------------------- report

REPORT_SCHEMA_VERSION = 1
REPORT_KEYS: tuple[str, ...] = (
    "schema_version",
    "outcome",
    "choices",
    "tag",
    "box",
    "production_box",
    "confirmation_needed",
    "fallback_mode",
    "ignored_records",
    "defaulted",
    "thresholds",
    "runs",
    "controls",
    "reference",
    "eps",
    "eps_vv",
    "boxes",
    "adequacy",
    "flags",
    "y_half_minus_r",
    "statements",
)


class RecordsRefused(ValueError):
    """The report refuses one or more records (see :func:`check_records`)."""

    def __init__(self, problems: list[str]):
        """Keep every problem, one per line in the message."""
        self.problems = problems
        super().__init__("refused records:\n" + "\n".join(problems))


def _per_beat(values: Mapping[tuple[int, str], float]) -> dict:
    return {
        str(b): {c: _finite_or_none(values[(b, c)]) for c in bp.COEFFICIENTS}
        for b in bp.BEATS
    }


def _peaks(beats: list[pd.DataFrame]) -> dict[tuple[int, str], float]:
    out = {}
    for b in bp.BEATS:
        rows = bp.beat_rows(beats[b - 1], b)
        for c in bp.COEFFICIENTS:
            out[(b, c)] = float(np.max(np.abs(rows[c].to_numpy(dtype=float))))
    return out


def _box_section(m, a, box, k, peaks) -> dict:
    run = f"{box}_{k}"
    section: dict = {"verdict": a.verdicts[box][k], "admissible": run in m.distances}
    if run not in m.distances:
        return section
    d = m.distances[run]
    worst = max(
        d, key=lambda key: (d[key] if math.isfinite(d[key]) else math.inf, -key[0])
    )
    section.update(
        {
            "D": _per_beat(d),
            "abs_rms": _per_beat(
                {key: d[key] * peaks[key] if peaks else math.nan for key in d}
            ),
            "beat2": {c: _finite_or_none(d[(2, c)]) for c in bp.COEFFICIENTS},
            "worst": {
                "beat": worst[0],
                "coefficient": worst[1],
                "D": _finite_or_none(d[worst]),
            },
            "S": (
                {q: _finite_or_none(v) for q, v in m.shifts[run].items()}
                if run in m.shifts
                else None
            ),
        }
    )
    return section


def _intervals(m, a, run, k) -> dict:
    if run not in m.distances:
        return {}
    d = m.distances[run]
    return {
        str(b): {
            c: [
                _finite_or_none(d[(b, c)] - a.eps[k][(b, c)]),
                _finite_or_none(d[(b, c)] + a.eps[k][(b, c)]),
            ]
            for c in bp.COEFFICIENTS
        }
        for b in bp.BEATS
    }


def build_report(
    table: pd.DataFrame,
    records: Mapping[str, Mapping],
    *,
    repo_root: Path | str,
    manifest: Mapping | None = None,
    is_ancestor: Callable[[str, str], bool] | None = None,
    python_minor: str | None = None,
) -> dict:
    """``pilot_report.json`` from the coefficient table and the records.

    Raises:
        RecordsRefused: If any record is refused (current-code pins are checked by the CLI).
    """
    root = Path(repo_root)
    manifest = bp.load_manifest(root) if manifest is None else manifest
    problems = check_records(
        records,
        repo_root=root,
        manifest=manifest,
        is_ancestor=is_ancestor,
        python_minor=python_minor,
    )
    if not problems:  # on records whose fields are already checked
        problems = confirmation_problems(records)
    if problems:
        raise RecordsRefused(problems)
    by_run = {
        bp.canonical_run(run): rec for run, rec in _record_by_run(records).items()
    }
    inputs = bp.pilot_inputs(records, table, manifest)
    m, coefficients, fallback_mode = (
        inputs.measurements,
        inputs.coefficients,
        inputs.fallback_mode,
    )
    c1, c2, c4 = inputs.controls["C1"], inputs.controls["C2"], inputs.controls["C4"]
    confirms = m.confirmation
    if confirms is not None:
        # Confirm records must confirm the decided, unmatched production box. `decide` checks
        # this only for an unmatched box (and raises); for a matched one it ignores them. The
        # decision without them has the same choices (CONFIRM never enters the factor boxes).
        plain = bp.decide(
            dataclasses.replace(m, confirmation=None), fallback_mode=fallback_mode
        )
        if plain.outcome == "DECIDED":
            decided = tuple(plain.choices[x] for x in bp.AXES)
            if tuple(confirms) != decided or plain.tag == "matched":
                raise RecordsRefused(
                    [
                        f"the confirm records confirm {list(confirms)}, but the decision is "
                        f"{list(decided)}"
                        + (
                            f", matched to {plain.box_name} (no confirmation needed)"
                            if plain.tag == "matched"
                            else ""
                        )
                    ]
                )
    d = bp.decide(m, fallback_mode=fallback_mode)
    a = d.assessment or bp.assess(m)
    r_peaks = {
        k: _peaks(coefficients[f"R_{k}"].beats)
        for k in bp.KINEMATICS
        if f"R_{k}" in coefficients and coefficients[f"R_{k}"].admissible
    }
    boxes = [*bp.FACTOR_BOXES, *bp.CURRENT_BOXES] + ([bp.CONFIRM] if confirms else [])
    reference: dict = {}
    for k in bp.KINEMATICS:
        d1 = m.distances.get(f"R2_{k}")
        d2 = m.distances.get(f"R3_{k}")
        noise = a.noise[k]
        reference[k] = {}
        for c in bp.COEFFICIENTS:
            p1 = bp.pooled_value({b: d1[(b, c)] for b in bp.BEATS}) if d1 else math.nan
            p2 = bp.pooled_value({b: d2[(b, c)] for b in bp.BEATS}) if d2 else math.nan
            kk, reason = a.K[k][c]
            reference[k][c] = {
                "d1_pooled": _finite_or_none(p1),
                "d2_pooled": _finite_or_none(p2),
                "noise_pooled": _finite_or_none(
                    bp.pooled_value({b: noise[(b, c)] for b in bp.BEATS})
                ),
                "rho": _finite_or_none(p1 / p2) if p2 else None,
                "K": kk,
                "reason": reason,
            }
        reference[k]["d1"] = _per_beat(d1) if d1 else None
        reference[k]["d2"] = _per_beat(d2) if d2 else None
    s1, s2 = m.shifts.get("R2_val", {}), m.shifts.get("R3_val", {})
    reference["vv"] = {
        q: {
            "d1": _finite_or_none(s1.get(q, math.nan)),
            "d2": _finite_or_none(s2.get(q, math.nan)),
            "noise": _finite_or_none(a.noise_vv[q]),
            "rho": (
                _finite_or_none(s1[q] / s2[q])
                if q in s1 and q in s2 and s2[q]
                else None
            ),
            "K": a.K_vv[q][0],
            "reason": a.K_vv[q][1],
        }
        for q in bp.VV_TERMS
    }
    box_report = {
        box: {
            **{k: _box_section(m, a, box, k, r_peaks.get(k)) for k in bp.KINEMATICS},
            "pooled": a.pooled[box],
            "noise_only_pooled": a.noise_only_pooled[box],
            "default_groups": a.default_groups[box],
        }
        for box in boxes
    }
    dt_flags = [
        {"run": rec["run"], "dt_min_interior": rec["dt_min_interior"]}
        for _, rec in sorted(by_run.items())
        # A null dt (a non-finite step) is flagged too. Exact comparison: the solver's dt is
        # 5e-4 on every interior step unless CFL shortens it.
        if rec["dt_min_interior"] is None or rec["dt_min_interior"] < bp.DT
    ]
    adequacy = [
        {"kinematics": f[0], "beat": f[1], "coefficient": f[2]}
        if len(f) == 3
        else {"kinematics": f[0], "term": f[1]}
        for f in a.adequacy_failures
    ]
    production = d.production_box
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "outcome": d.outcome,
        "choices": d.choices,
        "tag": d.tag,
        "box": d.box_name,
        "production_box": None
        if production is None
        else {
            "prob_lo": list(production.prob_lo),
            "prob_hi": list(production.prob_hi),
            "is_periodic": list(production.is_periodic),
            "lo_bc": list(production.lo_bc),
            "hi_bc": list(production.hi_bc),
            "n_cell": list(production.n_cell),
        },
        "confirmation_needed": d.confirmation_needed,
        "fallback_mode": fallback_mode,
        "ignored_records": inputs.ignored,
        "defaulted": d.defaulted,
        "thresholds": bp.preregistered_values(),
        "runs": {
            run: {
                "kind": by_run[run]["kind"],
                "admissible": rc.admissible,
                "reason": rc.reason,
            }
            for run, rc in sorted(coefficients.items())
        },
        "controls": {
            "C1": c1,
            "C2": c2,
            "C3": {
                "D_noise": {k: _per_beat(a.noise[k]) for k in bp.KINEMATICS},
                "S_noise": {q: _finite_or_none(v) for q, v in a.noise_vv.items()},
            },
            "C4": c4,
            # A missing C4 also sets every K reason to c4_failed; say which it was.
            "C4_status": "missing"
            if c4 is None
            else ("passed" if c4.get("passed") is True else "failed"),
        },
        "reference": reference,
        "eps": {k: _per_beat(a.eps[k]) for k in bp.KINEMATICS},
        "eps_vv": {q: _finite_or_none(v) for q, v in a.eps_vv.items()},
        "boxes": box_report,
        "adequacy": {"holds": not adequacy, "failures": adequacy},
        "flags": {
            "noise": [
                {"kinematics": f[0], "beat": f[1], "coefficient": f[2]}
                for f in a.noise_flags
            ],
            "dt": dt_flags,
        },
        "y_half_minus_r": {
            k: {
                key: box_report["Y_HALF"][k].get(key)
                for key in ("D", "abs_rms", "S", "verdict")
            }
            for k in bp.KINEMATICS
        },
        "statements": {
            "corpus": {
                "box": "CUR_WALL",
                "kinematics": "s55",
                "data": "examples/prelim_sweep and examples/prelim_sweep_fine",
                "verdict": a.verdicts["CUR_WALL"]["s55"],
                "intervals": _intervals(m, a, "CUR_WALL_s55", "s55"),
                "withheld": inputs.withheld["corpus"],
            },
            "validation": {
                "box": "CUR_OUT",
                "kinematics": "val",
                "data": "T2a, T4 and T3c",
                "verdict": a.verdicts["CUR_OUT"]["val"],
                "intervals": _intervals(m, a, "CUR_OUT_val", "val"),
                "shift_intervals": {
                    q: [
                        _finite_or_none(m.shifts["CUR_OUT_val"][q] - a.eps_vv[q]),
                        _finite_or_none(m.shifts["CUR_OUT_val"][q] + a.eps_vv[q]),
                    ]
                    for q in bp.VV_TERMS
                }
                if "CUR_OUT_val" in m.shifts
                else None,
                "withheld": inputs.withheld["validation"],
            },
        },
    }


def report_differences(
    got: object,
    want: object,
    path: str = "",
    *,
    rel: float = 1e-12,
    floor: float = 1e-15,
) -> list[str]:
    """Differences between two parsed reports; numbers within ``rel`` relative or ``floor``."""
    if isinstance(got, bool) or isinstance(want, bool):
        return [] if got is want else [f"{path}: {got!r} != {want!r}"]
    if isinstance(got, int | float) and isinstance(want, int | float):
        if abs(got - want) <= max(floor, rel * max(abs(got), abs(want))):
            return []
        return [f"{path}: {got!r} != {want!r}"]
    if isinstance(got, Mapping) and isinstance(want, Mapping):
        if set(got) != set(want):
            return [f"{path}: keys {sorted(set(got) ^ set(want))} differ"]
        return [
            p
            for key in got
            for p in report_differences(
                got[key], want[key], f"{path}/{key}", rel=rel, floor=floor
            )
        ]
    if isinstance(got, list) and isinstance(want, list):
        if len(got) != len(want):
            return [f"{path}: lengths {len(got)} != {len(want)}"]
        return [
            p
            for i, (x, y) in enumerate(zip(got, want, strict=True))
            for p in report_differences(x, y, f"{path}[{i}]", rel=rel, floor=floor)
        ]
    return [] if got == want else [f"{path}: {got!r} != {want!r}"]


# --------------------------------------------------------------------------- figure


FIGURE_SIZE = (11, 4.5)  # inches
FIGURE_DPI = 120
# D below this is drawn at it (the axis is logarithmic and D can be exactly 0).
LOG_FLOOR = 1e-6


def figure_lines(report: Mapping) -> list[dict]:
    """One line per box per kinematics: the worst D over the coefficients, per beat."""
    lines = []
    for box, section in report["boxes"].items():
        for k in bp.KINEMATICS:
            values = (section.get(k) or {}).get("D")
            worst = []
            for b in bp.BEATS:
                row = [] if values is None else [v for v in values[str(b)].values()]
                finite = [v for v in row if v is not None]
                worst.append(
                    max(finite) if finite and len(finite) == len(row) else None
                )
            lines.append(
                {"box": box, "kinematics": k, "beats": list(bp.BEATS), "worst_D": worst}
            )
    return lines


def render_figure(report: Mapping):
    """The pilot figure: per kinematics, each box's worst D per beat against τ."""
    from matplotlib.figure import Figure

    figure = Figure(figsize=FIGURE_SIZE, layout="constrained")
    axes = figure.subplots(1, len(bp.KINEMATICS), sharey=True)
    lines = figure_lines(report)
    for ax, k in zip(axes, bp.KINEMATICS, strict=True):
        for line in (x for x in lines if x["kinematics"] == k):
            y = [np.nan if v is None else max(v, LOG_FLOOR) for v in line["worst_D"]]
            ax.plot(line["beats"], y, marker="o", label=line["box"], gid="box")
        ax.axhline(bp.TAU_FORCE, color="k", ls="--", lw=1, gid="tau")
        ax.set_yscale("log")
        ax.set_xticks(list(bp.BEATS))
        ax.set_xlabel("beat")
        ax.set_title(f"{k}: worst D over CF_x..CF_mz (dashed: τ)")
    axes[0].set_ylabel("D against R (fraction of R's peak)")
    axes[-1].legend(fontsize=8, loc="upper right")
    figure.suptitle(
        f"Boundary pilot: {report['outcome']}"
        + (f", {report['choices']}" if report.get("choices") else ""),
        fontsize=10,
    )
    return figure


def write_figure(
    report: Mapping,
    out: Path | str,
    *,
    repo_root: Path | str,
    git_commit: str,
    timestamp: str | None = None,
) -> dict[str, Path]:
    """Write the figure with its ``<stem>_metrics.json`` and ``<stem>_run_metadata.json``."""
    out = Path(out)
    render_figure(report).savefig(out, dpi=FIGURE_DPI)
    metrics_path = out.with_name(f"{out.stem}_metrics.json")
    meta_path = out.with_name(f"{out.stem}_run_metadata.json")
    write_json(
        metrics_path,
        {
            "lines": figure_lines(report),
            "tau_force": bp.TAU_FORCE,
            "tau_moment": bp.TAU_MOMENT,
            "outcome": report["outcome"],
            "choices": report.get("choices"),
        },
    )
    write_json(
        meta_path,
        {
            "git_commit": git_commit,
            "report_sha256": _sha256_text(canonical_json(report)),
            "png_sha256": _sha256_file(out),
            "renderer_sha256": {
                rel: _sha256_file(Path(repo_root) / rel)
                for rel in (
                    "src/mosquito_cfd/benchmarks/boundary_pilot_report.py",
                    "src/mosquito_cfd/benchmarks/boundary_pilot.py",
                )
            },
            "timestamp": timestamp or datetime.now(UTC).isoformat(timespec="seconds"),
        },
    )
    return {"png": out, "metrics": metrics_path, "run_metadata": meta_path}


# --------------------------------------------------------------------------- slice figure
#
# Report-only (user, 2026-12-04): the y–z plane at the hinge for every full and confirmation run.
# It reads the runs' plotfiles, never changes pilot_report.json and never enters a verdict.

SLICE_KINDS = ("full", "confirm")
SLICE_FIELDS = ("v", "w")
# Every panel shows R's y–z extent, so the boxes are compared in one frame.
SLICE_WINDOW = (
    (bp.BOXES["R"].prob_lo[1], bp.BOXES["R"].prob_hi[1]),
    (bp.BOXES["R"].prob_lo[2], bp.BOXES["R"].prob_hi[2]),
)
# The last plotfile must be at the end of the last beat (t = N_BEATS / f*), within two steps.
SLICE_TIME_TOL = 1e-3
# The wing at phi = 0, drawn schematically: root to tip along y at the hinge height.
SLICE_WING_Y = (0.525, 3.475)
SLICE_PERCENTILE = 99.5
SLICE_PANEL = (2.3, 3.0)  # inches per panel
_PLOTFILE = re.compile(r"plt([0-9]+)")


class SliceRefused(ValueError):
    """The slice figure cannot be drawn from these plotfiles or slices."""


def _split_run(run: str) -> tuple[str, str]:
    box, _, k = run.rpartition("_")
    return box, k


def slice_runs(report: Mapping) -> list[str]:
    """The report's full and confirmation runs, by kinematics, then box order (C3 is a control).

    Raises:
        SliceRefused: If the report is in fallback mode, whose runs are ``<box>_FB_<k>`` in
            R′'s boxes; the slice figure does not draw them.
    """
    if report.get("fallback_mode"):
        raise SliceRefused(
            "the report is in fallback mode; the slice figure draws only the plain boxes"
        )
    order = [*bp.BOXES, bp.CONFIRM]
    kins = list(bp.KINEMATICS)

    def key(run: str) -> tuple[int, int, str]:
        box, k = _split_run(run)
        return (
            kins.index(k) if k in kins else len(kins),
            order.index(box) if box in order else len(order),
            run,
        )

    runs = report["runs"]
    if not runs or not all(
        isinstance(e, Mapping) and "kind" in e for e in runs.values()
    ):
        raise SliceRefused("the report's runs are empty or not run entries")
    return sorted((run for run, e in runs.items() if e["kind"] in SLICE_KINDS), key=key)


def run_box(run: str, report: Mapping) -> bp.Box:
    """The box ``run`` ran in: a pilot box, or the report's production box for ``CONFIRM_<k>``."""
    box, _ = _split_run(run)
    if box in bp.BOXES:
        return bp.BOXES[box]
    if box == bp.CONFIRM:
        p = report.get("production_box")
        fields = ("prob_lo", "prob_hi", "is_periodic", "lo_bc", "hi_bc", "n_cell")
        if (
            not isinstance(p, Mapping)
            or not all(_triple(p.get(f)) for f in fields)
            or not all(isinstance(n, int) and n > 0 for n in p["n_cell"])
            or not all(hi > lo for lo, hi in zip(p["prob_lo"], p["prob_hi"]))
        ):
            raise SliceRefused(f"{run}: the report has no complete production_box")
        return bp.Box(name=bp.CONFIRM, **{f: tuple(p[f]) for f in fields})
    raise SliceRefused(f"{run}: no box named {box!r}")


def _triple(value: object) -> bool:
    """Three finite numbers, as every per-axis field of a box is."""
    return (
        isinstance(value, (list, tuple))
        and len(value) == 3
        and all(
            isinstance(e, (int, float)) and not isinstance(e, bool) and math.isfinite(e)
            for e in value
        )
    )


def _centres(box: bp.Box, axis: int) -> np.ndarray:
    h = box.spacing(axis)
    return box.prob_lo[axis] + (np.arange(box.n_cell[axis]) + 0.5) * h


def omega_x(y, z, v, w, *, periodic_y: bool) -> np.ndarray:
    """Streamwise vorticity ω_x = ∂w/∂y − ∂v/∂z on a y–z plane; ``v``, ``w`` are ``(ny, nz)``.

    Central differences inside; in y, periodic across the seam for a y-periodic box, one-sided at
    the faces otherwise. z is never periodic in the pilot.
    """
    v, w = np.asarray(v, dtype=float), np.asarray(w, dtype=float)
    dy, dz = float(y[1] - y[0]), float(z[1] - z[0])
    if periodic_y:
        dwdy = (np.roll(w, -1, axis=0) - np.roll(w, 1, axis=0)) / (2 * dy)
    else:
        dwdy = np.gradient(w, dy, axis=0)
    return dwdy - np.gradient(v, dz, axis=1)


def find_plotfile(run: str, plot_dirs: Iterable[Path | str]) -> Path:
    """The last ``plt<step>`` under ``<dir>/<run>/``; exactly one plot directory may hold ``run``.

    Raises:
        SliceRefused: If no plot directory, or more than one, holds ``run``, it has no
            plotfile, or two plotfiles have the same step.
    """
    found: dict[Path, Path] = {}
    for d in plot_dirs:
        candidate = Path(d) / run
        if candidate.is_dir():
            found.setdefault(candidate.resolve(), candidate)
    found = list(found.values())
    if len(found) > 1:
        raise SliceRefused(
            f"{run}: found under two plot directories: "
            + ", ".join(p.as_posix() for p in found)
        )
    plots = (
        [p for p in found[0].iterdir() if p.is_dir() and _PLOTFILE.fullmatch(p.name)]
        if found
        else []
    )
    if not plots:
        raise SliceRefused(f"{run}: no plotfile under any plot directory")
    steps = [_plotfile_step(p) for p in plots]
    if len(set(steps)) != len(steps):
        raise SliceRefused(f"{run}: two plotfiles have the same step")
    return max(plots, key=_plotfile_step)


def _plotfile_step(path: Path) -> int:
    return int(_PLOTFILE.fullmatch(path.name).group(1))


def check_slice_time(run: str, time: float, f_star: float) -> None:
    """Refuse a plotfile that is not at the end of the last beat (phi = 0)."""
    target = bp.N_BEATS / f_star
    if not abs(time - target) <= SLICE_TIME_TOL:
        raise SliceRefused(
            f"{run}: the last plotfile is at t = {time}, not at the end of beat "
            f"{bp.N_BEATS} (t = {target})"
        )


def read_hinge_slice(
    run: str, plot_dirs: Iterable[Path | str], report: Mapping, *, repo_root: Path | str
) -> dict:
    """Read ``run``'s last plotfile and return its ω_x on the y–z plane at the hinge.

    The plane x = hinge_x is a cell face, so v and w are averaged over the two cells either side.
    The plotfile is named relative to its plot directory (``<run>/plt<step>``) and identified by
    the sha256 of its ``Header`` and of ``Level_0/Cell_H``, which holds every grid box's field
    minima and maxima: the ``Header`` alone is equal for boxes that differ only in BC codes.

    Raises:
        SliceRefused: If the plotfile is missing, not at the end of the last beat, not the
            two x cells either side of the hinge, not on the run's y–z grid, or its ω_x is not
            finite.
    """
    from mosquito_cfd.field_surrogate import snapshot

    path = find_plotfile(run, plot_dirs)
    box = run_box(run, report)
    _, k = _split_run(run)
    f_star = bp.read_kinematics(k, repo_root=repo_root).f_star
    half = box.spacing(0) / 2
    snap = snapshot.read_field_snapshot(
        path,
        lo=(bp.HINGE[0] - half, box.prob_lo[1], box.prob_lo[2]),
        hi=(bp.HINGE[0] + half, box.prob_hi[1], box.prob_hi[2]),
        fields=SLICE_FIELDS,
    )
    check_slice_time(run, float(snap.time), f_star)
    x = np.asarray(snap.x, dtype=float)
    h = box.spacing(0)
    straddle = np.array([bp.HINGE[0] - h / 2, bp.HINGE[0] + h / 2])
    if x.shape != (2,) or not np.allclose(x, straddle, rtol=0, atol=h / 4):
        raise SliceRefused(
            f"{run}: expected 2 x cells either side of the hinge, read {x.tolist()}"
        )
    y, z = np.asarray(snap.y, dtype=float), np.asarray(snap.z, dtype=float)
    for axis, got in ((1, y), (2, z)):
        want = _centres(box, axis)
        if got.shape != want.shape or not np.allclose(
            got, want, rtol=0, atol=box.spacing(axis) / 4
        ):
            raise SliceRefused(
                f"{run}: the plotfile's {'xyz'[axis]} grid ({got.size} cells) is not "
                f"the {box.name} box's ({want.size} cells from {box.prob_lo[axis]:g})"
            )
    v = np.asarray(snap.arrays["v"]).mean(axis=0)
    w = np.asarray(snap.arrays["w"]).mean(axis=0)
    omega = omega_x(y, z, v, w, periodic_y=bool(box.is_periodic[1]))
    if not np.all(np.isfinite(omega)):
        raise SliceRefused(f"{run}: ω_x at the hinge is not finite")
    cell_h = path / "Level_0" / "Cell_H"
    if not cell_h.is_file():
        raise SliceRefused(f"{run}: {path.name} has no Level_0/Cell_H")
    return {
        "y": y,
        "z": z,
        "omega_x": omega,
        "plotfile": f"{run}/{path.name}",
        "step": _plotfile_step(path),
        "time": float(snap.time),
        "header_sha256": _sha256_file(path / "Header"),
        "cell_header_sha256": _sha256_file(cell_h),
    }


def _check_slice_set(slices: Mapping[str, Mapping], report: Mapping) -> list[str]:
    runs = slice_runs(report)
    missing = [r for r in runs if r not in slices]
    extra = sorted(r for r in slices if r not in runs)
    problems = [f"{r}: no slice for a run in the report" for r in missing]
    problems += [
        f"{r}: a slice for a run that is not a full or confirmation run" for r in extra
    ]
    if problems:
        raise SliceRefused("; ".join(problems))
    return runs


def _color_limits(slices: Mapping[str, Mapping], runs: list[str]) -> dict[str, float]:
    """Per kinematics: the 99.5th percentile of |ω_x| in R's slice (all runs without R)."""
    out = {}
    for k in bp.KINEMATICS:
        ref = (
            [f"R_{k}"]
            if f"R_{k}" in slices
            else [r for r in runs if _split_run(r)[1] == k]
        )
        values = np.concatenate(
            [np.abs(slices[r]["omega_x"]).ravel() for r in ref] or [[0.0]]
        )
        values = values[np.isfinite(values)]
        lim = float(np.percentile(values, SLICE_PERCENTILE)) if values.size else 0.0
        out[k] = lim if lim > 0 else 1.0
    return out


# IAMReX ``ns.lo_bc``/``ns.hi_bc`` codes drawn in the slice figure.
OUTFLOW, SYMMETRY = 2, 3


def _face_style(periodic: int, code: int) -> dict:
    if periodic:
        return {"color": "0.25", "ls": ":", "lw": 1.0}
    # Symmetry and slip wall: heavy; outflow: thin.
    return {
        "color": "k",
        "ls": "-",
        "lw": 2.5 if code in (SYMMETRY, bp.SLIP_WALL) else 1.0,
    }


def render_slice_figure(slices: Mapping[str, Mapping], report: Mapping):
    """One ω_x panel per run: rows are kinematics, columns are boxes."""
    from matplotlib.figure import Figure

    runs = _check_slice_set(slices, report)
    boxes = list(dict.fromkeys(_split_run(r)[0] for r in runs))
    kins = [k for k in bp.KINEMATICS if any(_split_run(r)[1] == k for r in runs)]
    limits = _color_limits(slices, runs)
    figure = Figure(
        figsize=(SLICE_PANEL[0] * len(boxes) + 1, SLICE_PANEL[1] * len(kins) + 0.8),
        layout="constrained",
    )
    axes = figure.subplots(len(kins), len(boxes), squeeze=False)
    (ylo, yhi), (zlo, zhi) = SLICE_WINDOW
    mesh = {}
    for i, k in enumerate(kins):
        for j, name in enumerate(boxes):
            ax, run = axes[i, j], f"{name}_{k}"
            if run not in slices:
                ax.set_axis_off()
                continue
            s, box = slices[run], run_box(run, report)
            period = box.prob_hi[1] - box.prob_lo[1]
            shifts = (
                range(
                    math.floor((ylo - box.prob_hi[1]) / period) + 1,
                    math.ceil((yhi - box.prob_lo[1]) / period),
                )
                if box.is_periodic[1]
                else range(1)
            )
            for n in shifts:
                mesh[k] = ax.pcolormesh(
                    np.asarray(s["y"]) + n * period,
                    s["z"],
                    np.asarray(s["omega_x"]).T,
                    shading="nearest",
                    cmap="PuOr",
                    vmin=-limits[k],
                    vmax=limits[k],
                )
                style = "k-" if n == 0 else "k--"
                ax.plot(
                    [y + n * period for y in SLICE_WING_Y],
                    [bp.HINGE[2]] * 2,
                    style,
                    lw=2,
                )
            ax.plot(bp.HINGE[1], bp.HINGE[2], "ko", ms=3)
            if box.lo_bc[1] == SYMMETRY:
                # The half model's image wing, mirrored across its symmetry face.
                mirror = [2 * box.prob_lo[1] - y for y in SLICE_WING_Y]
                (line,) = ax.plot(mirror, [bp.HINGE[2]] * 2, "k--", lw=2)
                line.set_gid("mirror")
            for side, y in ((0, box.prob_lo[1]), (1, box.prob_hi[1])):
                code = (box.lo_bc, box.hi_bc)[side][1]
                ax.axvline(y, **_face_style(box.is_periodic[1], code)).set_gid("face")
            for side, z in ((0, box.prob_lo[2]), (1, box.prob_hi[2])):
                code = (box.lo_bc, box.hi_bc)[side][2]
                ax.axhline(z, **_face_style(box.is_periodic[2], code)).set_gid("face")
            ax.set_xlim(ylo, yhi)
            ax.set_ylim(zlo, zhi)
            ax.set_aspect("equal")
            ax.set_gid("slice")
            ax.set_label(run)
            ax.set_title(f"{name} {k}", fontsize=9)
            ax.tick_params(labelsize=7)
            if i == len(kins) - 1:
                ax.set_xlabel("y (span)", fontsize=8)
            if j == 0:
                ax.set_ylabel("z", fontsize=8)
        if k in mesh:
            bar = figure.colorbar(mesh[k], ax=list(axes[i]), shrink=0.8, pad=0.01)
            bar.set_label(f"ω_x ({k}, ±{limits[k]:.3g})", fontsize=8)
    figure.suptitle(
        f"ω_x on the y–z plane at the hinge (x = {bp.HINGE[0]:g}), end of beat {bp.N_BEATS} "
        "(φ = 0). Solid line: the wing; dashed: its periodic copies, or its mirror image across "
        "a symmetry face. Box faces: thin = outflow, heavy = slip wall or symmetry, dotted = "
        "periodic; faces outside the window (R2, R3) are not shown. Report-only.",
        fontsize=10,
    )
    return figure


def write_slice_figure(
    slices: Mapping[str, Mapping],
    report: Mapping,
    out: Path | str,
    *,
    repo_root: Path | str,
    git_commit: str,
    timestamp: str | None = None,
) -> dict[str, Path]:
    """Write the slice figure with its ``<stem>_metrics.json`` and ``<stem>_run_metadata.json``."""
    out = Path(out)
    figure = render_slice_figure(slices, report)
    runs = slice_runs(report)
    limits = _color_limits(slices, runs)
    figure.savefig(out, dpi=FIGURE_DPI)
    metrics_path = out.with_name(f"{out.stem}_metrics.json")
    meta_path = out.with_name(f"{out.stem}_run_metadata.json")
    per_run = {}
    for run in runs:
        s, box = slices[run], run_box(run, report)
        omega = np.asarray(s["omega_x"], dtype=float)
        per_run[run] = {
            "box": dataclasses.asdict(box),
            "step": s["step"],
            "time": s["time"],
            "header_sha256": s["header_sha256"],
            "cell_header_sha256": s["cell_header_sha256"],
            "omega_x_min": _finite_or_none(float(np.nanmin(omega))),
            "omega_x_max": _finite_or_none(float(np.nanmax(omega))),
        }
    write_json(
        metrics_path,
        {
            "field": "omega_x",
            "plane": {"x": bp.HINGE[0], "averaged_cells": 2},
            "beat_end": bp.N_BEATS,
            "window": {"y": list(SLICE_WINDOW[0]), "z": list(SLICE_WINDOW[1])},
            "color_limits": limits,
            "color_percentile": SLICE_PERCENTILE,
            "runs": per_run,
            "note": "report-only; not part of any verdict",
        },
    )
    write_json(
        meta_path,
        {
            "git_commit": git_commit,
            "report_sha256": _sha256_text(canonical_json(report)),
            # Relative to the --plot-dir that held each run.
            "plotfiles": {run: slices[run]["plotfile"] for run in runs},
            "png_sha256": _sha256_file(out),
            "renderer_sha256": {
                rel: _sha256_file(Path(repo_root) / rel)
                for rel in (
                    "src/mosquito_cfd/benchmarks/boundary_pilot_report.py",
                    "src/mosquito_cfd/benchmarks/boundary_pilot.py",
                    "src/mosquito_cfd/field_surrogate/snapshot.py",
                )
            },
            "timestamp": timestamp or datetime.now(UTC).isoformat(timespec="seconds"),
        },
    )
    return {"png": out, "metrics": metrics_path, "run_metadata": meta_path}


# --------------------------------------------------------------------------- decision record
#
# Spec requirement "The boundary decision is recorded". DECISION.md holds a block generated from
# pilot_report.json between these markers; a test checks it, so its numbers cannot drift.

DECISION_START = "<!-- boundary-decision:start -->"
DECISION_END = "<!-- boundary-decision:end -->"
# What each factor box changes, against R.
FACTOR_LABELS: dict[str, str] = {
    "Y_PER": "y periodic (period 4)",
    "Y_HALF": "y half model (symmetry plane at y = 0)",
    "Z_WALL": "z slip walls at the current faces",
    "Z_OUT": "z outflow at the current faces",
    "X_TIGHT": "x at the current faces",
    "CUR_WALL": "the current corpus box",
    "CUR_OUT": "the current validation-demo box",
    "CONFIRM": "the decided production box (confirmation)",
}


# Each option's description without BC codes or BC words, for documents that may not restate
# them (openspec/project.md). Distinct per axis, and none contains another.
CHOICE_PHRASES: dict[str, dict[str, str]] = {
    "y": {
        "periodic": "span periodic",
        "half_model": "span half model",
        "isolated": "span isolated (not periodic)",
    },
    "z": {
        "outflow_current": "z faces open at the current positions",
        "wall_current": "z faces walled at the current positions",
        "outflow_far": "z faces open and far",
    },
    "x": {"current": "x faces at the current positions", "far": "x faces far"},
}


def choice_phrase(choices: Mapping[str, str]) -> str:
    """The choices in words, y then z then x (see ``CHOICE_PHRASES``)."""
    return ", ".join(CHOICE_PHRASES[a][choices[a]] for a in ("y", "z", "x"))


def production_box_label(box: Mapping) -> str:
    """``x [lo, hi], y [lo, hi], z [lo, hi], nx × ny × nz cells at dx = h``."""
    extents = ", ".join(
        f"{a} [{box['prob_lo'][i]:g}, {box['prob_hi'][i]:g}]"
        for i, a in enumerate("xyz")
    )
    h = [(box["prob_hi"][i] - box["prob_lo"][i]) / box["n_cell"][i] for i in range(3)]
    cells = " × ".join(str(n) for n in box["n_cell"])
    if all(math.isclose(s, h[0], rel_tol=1e-9) for s in h):
        return f"{extents}, {cells} cells at dx = {h[0]:g}"
    return f"{extents}, {cells} cells at dx, dy, dz = " + ", ".join(f"{s:g}" for s in h)


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:.2f}%"


def _worst(section: Mapping) -> str:
    worst = section.get("worst")
    if not worst:
        return "n/a"
    return f"{_percent(worst['D'])} (beat {worst['beat']}, {worst['coefficient']})"


def _defaulted(entry: Mapping) -> str:
    if not entry["defaulted"]:
        return "not defaulted"
    return "defaulted " + " and ".join(f"by {g}" for g in entry["by"])


def _worst_of(values: Mapping) -> str:
    cells = [
        (v, int(b), c)
        for b, row in values.items()
        for c, v in row.items()
        if v is not None
    ]
    if not cells:
        return "n/a"
    v, b, c = max(cells)
    return f"{_percent(v)} (beat {b}, {c})"


def _bound(section: Mapping, eps: Mapping) -> str:
    """The worst D + ε* over beats and coefficients: the upper end of the measured interval."""
    values = section.get("D")
    if not values:
        return "n/a"
    cells = [
        (v + eps[b][c], int(b), c)
        for b, row in values.items()
        for c, v in row.items()
        if v is not None and eps[b][c] is not None
    ]
    if not cells:
        return "n/a"
    v, b, c = max(cells)
    return f"{_percent(v)} (beat {b}, {c})"


def _shift(s: Mapping | None) -> str:
    if not s:
        return "—"
    return f"{_percent(s['normal'])}, {_percent(s['chord'])}"


def decision_block(report: Mapping) -> str:
    """The generated part of DECISION.md, from ``pilot_report.json`` alone.

    Raises:
        ValueError: If the report's outcome is not ``DECIDED`` (nothing to record).
    """
    if report.get("outcome") != "DECIDED":
        raise ValueError(
            f"the report's outcome is {report.get('outcome')!r}; only a DECIDED report "
            "is recorded"
        )
    if not report.get("production_box"):
        raise ValueError("the DECIDED report has no production box")
    prod = report["production_box"]
    cells = math.prod(prod["n_cell"])
    corpus_cells = bp.BOXES["CUR_WALL"].cells
    lines = [
        DECISION_START,
        "```",
        f"outcome = {report['outcome']}",
        f"tag = {report['tag']}",
    ]
    lines += [
        f"{axis} = {choice} ({_defaulted(report['defaulted'][axis])})"
        for axis, choice in report["choices"].items()
    ]
    lines += [
        f"production box = {production_box_label(prod)}",
        f"in words = {choice_phrase(report['choices'])}",
        f"cells = {cells} ({cells / corpus_cells:g} × the current corpus box)",
        f"adequacy = {'holds' if report['adequacy']['holds'] else 'fails'}",
        "flags = "
        + (
            "none"
            if not any(report["flags"].values())
            else json.dumps(report["flags"], sort_keys=True)
        ),
        "```",
        "",
        "Per box, against R. D is the RMS over one beat of the box's coefficient minus R's, "
        "divided by R's peak in that beat; the table gives the worst over beats 1–4 and the six "
        "coefficients. The rule tests the bound D + ε\\*, where ε\\* is R's own error, against "
        f"{_percent(bp.TAU_FORCE)} for forces and {_percent(bp.TAU_MOMENT)} for moments. S is "
        "the shift of the beat-1 van Veen normal and chord peaks, as a fraction of R's peak (val "
        f"only; thresholds {_percent(bp.TAU_VV_NORMAL)} and {_percent(bp.TAU_VV_CHORD)}).",
        "",
        "| box | changes | kinematics | verdict | worst D | worst D + ε\\* | S (normal, chord) |",
        "|---|---|---|---|---|---|---|",
    ]
    for box, sec in report["boxes"].items():
        for k in bp.KINEMATICS:
            ks = sec.get(k) or {}
            lines.append(
                f"| `{box}` | {FACTOR_LABELS.get(box, box)} | {k} | {ks.get('verdict', 'n/a')} | "
                f"{_worst(ks)} | {_bound(ks, report['eps'][k])} | {_shift(ks.get('S'))} |"
            )
    lines += [
        "",
        "Pooled over both kinematics (inconclusive counts as matters). The last column names "
        "the coefficient groups whose values fail with ε\\* but pass on the noise alone; it "
        "decides whether a choice was defaulted.",
        "",
        "| box | pooled verdict | groups that fail only with ε\\* |",
        "|---|---|---|",
    ]
    lines += [
        f"| `{box}` | {sec['pooled']} | {', '.join(sec['default_groups']) or '—'} |"
        for box, sec in report["boxes"].items()
    ]
    lines += [
        "",
        "Inflation factor K of R's error, per coefficient, shared by every factor box "
        "(`measured` from R, R2 and R3; otherwise a fallback, with its reason):",
        "",
        "| kinematics | " + " | ".join(bp.COEFFICIENTS) + " |",
        "|---|" + "---|" * len(bp.COEFFICIENTS),
    ]
    for k in bp.KINEMATICS:
        ref = report["reference"][k]
        lines.append(
            f"| {k} | "
            + " | ".join(
                f"{ref[c]['K']:.3g} ({ref[c]['reason']})" for c in bp.COEFFICIENTS
            )
            + " |"
        )
    vv = report["reference"]["vv"]
    lines += [
        "",
        "van Veen terms: "
        + ", ".join(f"{q} K {vv[q]['K']:.3g} ({vv[q]['reason']})" for q in vv)
        + ".",
        "",
        "Y_HALF − R (the half model against the reference): "
        + "; ".join(
            f"{k} {sec.get('verdict', 'n/a')}, worst {_worst_of(sec['D'])}"
            for k, sec in report["y_half_minus_r"].items()
        )
        + ".",
        "",
        "Statements about existing data:",
        "",
    ]
    for st in report["statements"].values():
        lines.append(
            f"- `{st['box']}` ({st['kinematics']}), for {st['data']}: "
            + ("withheld" if st["withheld"] else st["verdict"])
            + "."
        )
    controls = report["controls"]
    lines += [
        "",
        "Controls: "
        + ", ".join(
            f"{name} {'passed' if controls[name].get('passed') else 'failed'}"
            for name in ("C1", "C2", "C4")
            if name in controls
        )
        + "; C3 measured the noise D_noise.",
        DECISION_END,
    ]
    return "\n".join(lines) + "\n"


def _region_bounds(text: str) -> tuple[int, int]:
    """Start and end (after the end marker's newline) of the generated block.

    Raises:
        ValueError: Unless there is exactly one start and one end marker, in that order, and
            the end marker ends its line.
    """
    if text.count(DECISION_START) != 1 or text.count(DECISION_END) != 1:
        raise ValueError(
            "DECISION.md needs exactly one pair of boundary-decision markers"
        )
    start, end = text.index(DECISION_START), text.index(DECISION_END)
    if end < start:
        raise ValueError(
            "the boundary-decision end marker comes before the start marker"
        )
    after = end + len(DECISION_END)
    if text[after : after + 1] != "\n":
        raise ValueError("the boundary-decision end marker must end its line")
    return start, after + 1


def decision_region(text: str) -> str:
    """The text from ``DECISION_START`` through ``DECISION_END`` and its newline.

    Raises:
        ValueError: See ``_region_bounds``.
    """
    start, end = _region_bounds(text)
    return text[start:end]


def write_decision_block(path: Path | str, report: Mapping) -> bool:
    """Replace the generated block of ``path``; return whether it changed.

    Raises:
        ValueError: If the markers are malformed or the report is not ``DECIDED``.
    """
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    start, end = _region_bounds(text)
    new = decision_block(report)
    if text[start:end] == new:
        return False
    updated = text[:start] + new + text[end:]
    path.write_bytes(updated.encode("utf-8"))
    if decision_region(updated) != new:  # pragma: no cover - a splice that went wrong
        raise RuntimeError(f"{path}: the generated block was not written")
    return True
