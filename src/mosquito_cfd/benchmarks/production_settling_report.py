"""Launch, records, pins and (PR 1d) the report of the production-box settling study.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirements "Study launch" and "Study records and pins". This
module is **not gated**: it holds the plumbing around the gated rules of
:mod:`mosquito_cfd.benchmarks.production_settling`, whose pin tuples it hashes into every record.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import importlib
import inspect
import io
import json
import math
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks.boundary_pilot_report import LaunchRefused as LaunchRefused
from mosquito_cfd.benchmarks.boundary_pilot_report import Runner, SourceProvider
from mosquito_cfd.benchmarks.boundary_pilot_report import module_source as module_source
from mosquito_cfd.benchmarks.boundary_pilot_report import references as references
from mosquito_cfd.force_surrogate import settling
from mosquito_cfd.force_surrogate.constants import CHORD, DT, R_GYRATION, SPAN
from mosquito_cfd.force_surrogate.dataset import deduplicate_init_iter_rows
from mosquito_cfd.force_surrogate.metadata_capture import read_dt_series_from_run_log
from mosquito_cfd.force_surrogate.normalization import compute_force_reference
from mosquito_cfd.force_surrogate.settling import FORCE_COLUMNS, RunVerdict

GATED_MODULE = "mosquito_cfd.benchmarks.production_settling"

# --------------------------------------------------------------------------- pins
# Spec requirement "Study records and pins": the pin tuples live in the gated module; the
# hashing and the walk are the pilot's (``boundary_pilot_report``, a protected file).


def _plain(value: object) -> object:
    """``value`` with every dataclass instance replaced by its class name and fields.

    ``boundary_pilot_report.canonical_json`` has no form for a dataclass, and the study pins
    ``boundary_pilot.BOXES`` and ``DEFAULT_THRESHOLDS``, which hold them.
    """
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            "dataclass": type(value).__qualname__,
            "fields": {
                f.name: _plain(getattr(value, f.name))
                for f in dataclasses.fields(value)
            },
        }
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, tuple | list):
        return [_plain(v) for v in value]
    return value


def constant_hash(key: str) -> str:
    """The SHA-256 of a pinned constant: canonical JSON of its imported value.

    Raises:
        TypeError: For a value with no canonical form.
    """
    module, name = bpr._split_key(key)
    value = getattr(importlib.import_module(module), name)
    text = bpr.canonical_json(_plain(value))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def dependency_hashes(*, source: SourceProvider = module_source) -> dict[str, str]:
    """``dependency_sha256`` of the gated module's pin tuples.

    One SHA-256 per pinned function and class (``ast.dump`` of its definition, read through
    ``source``, by ``boundary_pilot_report.dependency_hashes``) and per pinned constant
    (:func:`constant_hash`). Constants are always the imported values, whatever ``source``.

    Raises:
        ValueError: If a pinned definition is not found (renamed or removed).
    """
    try:
        out = bpr.dependency_hashes(
            functions=ps.PINNED_FUNCTIONS,
            classes=ps.PINNED_CLASSES,
            constants=(),
            source=source,
        )
        out.update({key: constant_hash(key) for key in ps.PINNED_CONSTANTS})
    except (KeyError, AttributeError) as exc:
        # A pinned definition was renamed or removed (S37): name it, do not raise a traceback.
        raise ValueError(
            f"a pinned definition is not found ({exc.args[0] if exc.args else exc}); "
            "after the freeze a rename needs deviations.json entries for the old name "
            "(new sha256 null) and the new one (old sha256 null)"
        ) from exc
    return dict(sorted(out.items()))


def gated_hashes(repo_root: Path | str) -> dict[str, str]:
    """``gated_sha256``: the SHA-256 of each of the gated module's ``GATED_FILES``."""
    root = Path(repo_root)
    return {
        rel: hashlib.sha256((root / rel).read_bytes()).hexdigest()
        for rel in ps.GATED_FILES
    }


def closure_problems(
    *,
    functions: Iterable[str] | None = None,
    classes: Iterable[str] | None = None,
    constants: Iterable[str] | None = None,
) -> list[str]:
    """What the pins miss: the study's pin-closure check.

    Every ``mosquito_cfd`` function, class or module constant that the gated module or a pinned
    function or class uses, and that is neither pinned nor defined in the gated module. The rule
    is ``boundary_pilot_report.closure_problems``', which walks the pilot's module only. The
    tuples default to the gated module's.
    """
    pinned = {
        "function": set(ps.PINNED_FUNCTIONS if functions is None else functions),
        "class": set(ps.PINNED_CLASSES if classes is None else classes),
        "constant": set(ps.PINNED_CONSTANTS if constants is None else constants),
    }
    trees: dict[str, ast.Module] = {}

    def tree(module: str) -> ast.Module:
        if module not in trees:
            trees[module] = ast.parse(module_source(module))
        return trees[module]

    roots: list[tuple[str, ast.AST]] = [(GATED_MODULE, tree(GATED_MODULE))]
    for key in sorted(pinned["function"] | pinned["class"]):
        module, name = bpr._split_key(key)
        roots.append((module, bpr._find_definition(tree(module), name)))
    problems: set[str] = set()
    for module, node in roots:
        for kind, key in references(module, node):
            if key.startswith(f"{GATED_MODULE}:"):
                continue
            if key not in pinned[kind]:
                problems.add(f"{kind} {key} is used by {module} but not pinned")
    return sorted(problems)


# --------------------------------------------------------------------------- launch
# Spec requirement "Study launch".


def launch(
    repo_root: Path | str, records_dir: Path | str, *, runner: Runner = subprocess.run
) -> dict:
    """Check the launch checkout and write ``<records_dir>/launch.json``.

    Refuses when ``git fetch origin main`` fails, the tree is dirty, HEAD is not an ancestor of
    ``origin/main``, or ``records_dir`` is inside the repository. Otherwise writes
    ``start_commit``, the porcelain status and ``launched_at``. The pilot's launch
    (``boundary_pilot_report.launch``, a protected file) does exactly this, so it is reused.

    Raises:
        LaunchRefused: Naming the reason; nothing is written.
    """
    return bpr.launch(repo_root, records_dir, runner=runner)


# --------------------------------------------------------------------------- records
# Spec requirement "Study records and pins". A record is written by ``record`` outside the
# repository during the runs and committed in PR 2 as ``records/<run>.json``.

RECORD_SCHEMA_VERSION = 1
CSV_NAME = "IB_Particle_1.csv"
RUN_LOG = "run.log"
RUN_METADATA = "run_metadata.json"
COMMAND_TXT = "command.txt"
WING_VERTEX = "wing.vertex"
RECORDS_DIR = "records"
DEVIATIONS = "deviations.json"
CLUSTER_DIR = "cluster"
#: Hosts whose runs are orchestrated by Argo (their records carry ``orchestration``).
CLUSTER_HOSTS: tuple[str, ...] = ("a40",)
#: The GPU each host's records must name (``nvidia-smi``'s model string).
GPU_MODELS: dict[str, re.Pattern[str]] = {
    "a5000": re.compile(r"\bRTX A5000\b"),
    "a40": re.compile(r"\bA40\b"),
}
#: The orchestration keys ``run_metadata.json`` gives (the workflow file's own are not).
ARGO_KEYS: tuple[str, ...] = ("workflow_uid", "pod", "node", "retry")
ORCHESTRATION_KEYS: tuple[str, ...] = ("workflow_name", *ARGO_KEYS, "workflow_sha256")
_NONE = type(None)
_NUMBER_OR_NULL = (int, float, _NONE)
RECORD_FIELDS: dict[str, tuple[type, ...]] = {
    "schema_version": (int,),
    "run": (str,),
    "role": (str,),
    "kinematics": (str,),
    "overrides": (list,),
    "deck_sha256": (str,),
    "wing_vertex_sha256": (str,),
    "image_digest": (str,),
    "iamrex_label": (str,),
    "command": (list, str),
    "gpu_model": (str,),
    "host": (str,),
    "launched_at": (str,),
    "recorded_at": (str,),
    "start_commit": (str,),
    "wall_time_s": _NUMBER_OR_NULL,
    "steps": (int,),
    "seconds_per_step": _NUMBER_OR_NULL,
    "dt_steps": (int,),
    "dt_observations": (dict, _NONE),
    "dt_problem": (str, _NONE),
    "u_abs_max": _NUMBER_OR_NULL,
    "force_csv_sha256": (str,),
    "run_log_sha256": (str,),
    "plotfile_header_sha256": (dict,),
    "orchestration": (dict, _NONE),
    "provenance": (dict,),
    "python_minor": (str,),
    "gated_sha256": (dict,),
    "dependency_sha256": (dict,),
    "c5": (dict, _NONE),
    "field_change": (dict, _NONE),
}
C5_FIELDS: dict[str, tuple[type, ...]] = {
    "status": (str,),
    "n_compared": (int,),
    "max_print_units": _NUMBER_OR_NULL,
    "max_tolerance_fraction": _NUMBER_OR_NULL,
    "exact": (bool, _NONE),
    "detail": (str,),
    "reference_sha256": (str,),
}
C5_STATUSES: tuple[str, ...] = (
    ps.C5_PASSED,
    ps.C5_FAILED,
    ps.C5_REFERENCE_MISSING,
    ps.C5_REFERENCE_REFUSED,
)
_PLOTFILE = re.compile(r"plt[0-9]+")
_SHA256_HEX = re.compile(r"[0-9a-f]{64}")
#: The CSV tokens read as NaN (``inf`` and ``-inf`` parse as floats without help).
_NAN_TOKENS: tuple[str, ...] = ("nan", "NaN", "-nan", "-NaN")
_CSV_COLUMNS: tuple[str, ...] = ("iStep", "time", *FORCE_COLUMNS)


class RecordRefused(ValueError):
    """``record`` cannot write a record for the run, or the loader refuses one (the reason)."""


def _row_of(table: Sequence[ps.RunRow], run: str) -> ps.RunRow | None:
    return next((r for r in table if r.run == run), None)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _finite_or_none(value: float | None) -> float | None:
    return float(value) if value is not None and math.isfinite(value) else None


def _typed(value: object, types: tuple[type, ...]) -> bool:
    """``isinstance`` where a bool is not a number and a float must be finite."""
    if isinstance(value, bool) and bool not in types:
        return False
    if not isinstance(value, types):
        return False
    return not (isinstance(value, float) and not math.isfinite(value))


def _expected_overrides(row: ps.RunRow) -> list[str]:
    return [f"{key}={value}" for key, value in row.overrides]


def record_field_problems(record: Mapping, table: Sequence[ps.RunRow]) -> list[str]:
    """Missing or mistyped fields of a record, including those its row requires.

    A bool is not a number, and a float must be finite (non-finite values are written as
    null). A run with a C5 reference needs the C5 block (``status``, ``n_compared``, the two
    maxima, ``exact``, ``detail``); a run on a cluster host needs the orchestration block; a
    ``production`` run needs ``field_change``; the others hold null there. Exactly one of
    ``dt_observations`` and ``dt_problem`` is null. The pins and the plotfile headers map to
    sha256s, the command and overrides hold strings, and a ``passed`` or ``failed`` C5 status
    agrees with its ``max_tolerance_fraction`` (at most 1 exactly when C5 passes).
    """
    if not isinstance(record, Mapping):
        return [f"the record is a JSON {type(record).__name__}, not an object"]
    out = []
    for name, types in RECORD_FIELDS.items():
        if name not in record:
            out.append(f"{name} is missing")
        elif not _typed(record[name], types):
            out.append(
                f"{name} has type {type(record[name]).__name__} or is not finite"
            )
    if out:
        return out
    for name in (*PIN_FIELDS, "plotfile_header_sha256"):
        bad = sorted(
            str(k)
            for k, v in record[name].items()
            if not (isinstance(v, str) and _SHA256_HEX.fullmatch(v))
        )
        if bad:
            out.append(f"{name}: {', '.join(bad)} not a sha256")
    for name in ("deck_sha256", "wing_vertex_sha256", "force_csv_sha256"):
        if not _SHA256_HEX.fullmatch(record[name]):
            out.append(f"{name} is not a sha256")
    command = record["command"]
    if isinstance(command, list) and not all(isinstance(c, str) for c in command):
        out.append("command is not a list of strings")
    if not all(isinstance(o, str) for o in record["overrides"]):
        out.append("overrides is not a list of strings")
    if record["schema_version"] != RECORD_SCHEMA_VERSION:
        out.append(
            f"schema_version {record['schema_version']} is not {RECORD_SCHEMA_VERSION}"
        )
    if (record["dt_observations"] is None) == (record["dt_problem"] is None):
        out.append("dt_observations and dt_problem: exactly one must be null")
    row = _row_of(table, record["run"])
    if row is None:
        return out  # the "unknown run" refusal
    c5 = record["c5"]
    if row.c5_reference is None:
        if c5 is not None:
            out.append("c5 is set on a run without a C5 reference")
    elif c5 is None:
        out.append("c5 is missing (the run has a C5 reference)")
    else:
        for name, types in C5_FIELDS.items():
            if name not in c5:
                out.append(f"c5.{name} is missing")
            elif not _typed(c5[name], types):
                out.append(f"c5.{name} has type {type(c5[name]).__name__}")
        status, fraction = c5.get("status"), c5.get("max_tolerance_fraction")
        if "status" in c5 and status not in C5_STATUSES:
            out.append(f"c5.status {status!r} is not one of {C5_STATUSES}")
        elif (
            status in (ps.C5_PASSED, ps.C5_FAILED)
            and _typed(fraction, _NUMBER_OR_NULL)
            and fraction is not None
            and (fraction <= 1) != (status == ps.C5_PASSED)
        ):
            out.append(
                f"c5.status {status} disagrees with max_tolerance_fraction {fraction}"
            )
    orchestration = record["orchestration"]
    if row.host in CLUSTER_HOSTS:
        if orchestration is None:
            out.append("orchestration is missing (a cluster run)")
        else:
            for key in ORCHESTRATION_KEYS:
                value = orchestration.get(key)
                if not isinstance(value, str) or not value:
                    out.append(f"orchestration.{key} is missing")
    elif orchestration is not None:
        out.append("orchestration is set on a run that is not on a cluster host")
    change = record["field_change"]
    if row.role == ps.ROLE_PRODUCTION:
        if not (
            isinstance(change, dict)
            and isinstance(change.get("beats"), dict)
            and isinstance(change.get("plotfile_header_sha256"), dict)
        ):
            out.append("field_change is missing (a production run)")
    elif change is not None:
        out.append("field_change is set on a run that is not a production run")
    return out


def _read_force_csv(run: str, data: bytes) -> pd.DataFrame:
    """The de-duplicated force rows of a run CSV's bytes.

    A ``nan`` or ``inf`` token is a number (a diverged run's data); a token that is not a
    number, a line with another number of fields than the header, or a missing final newline
    is a file cut short or garbled.

    Raises:
        RecordRefused: Naming the run and the file (never a directory), when the bytes do not
            parse as a force CSV: empty, garbled, cut short, no row, a missing column, a field
            that is not a number, or a repeated step.
    """
    try:
        text = data.decode("utf-8")
        if not text.endswith("\n"):
            raise ValueError("no final newline (a file cut short)")
        header, *lines = text[:-1].split("\n")
        if not lines:
            raise ValueError("no row")
        width = header.count(",")
        short = next(
            (i for i, line in enumerate(lines, start=2) if line.count(",") != width),
            None,
        )
        if short is not None:
            raise ValueError(
                f"line {short} has another number of fields than the header"
            )
        # Only nan and inf tokens are numbers that are not finite; an empty field, NA or null
        # is not a number (pandas would read them as NaN by default).
        frame = pd.read_csv(
            io.BytesIO(data), keep_default_na=False, na_values=_NAN_TOKENS
        )
        missing = [c for c in _CSV_COLUMNS if c not in frame.columns]
        if missing:
            raise ValueError(f"no column {', '.join(missing)}")
        text_columns = [
            c for c in frame.columns if not pd.api.types.is_numeric_dtype(frame[c])
        ]
        if text_columns:
            raise ValueError(f"column {', '.join(text_columns)} is not all numbers")
        if not frame[["iStep", "time"]].map(math.isfinite).all().all():
            raise ValueError("an iStep or time is not finite")
        return deduplicate_init_iter_rows(frame, name=run, csv_path=CSV_NAME)
    except MemoryError:
        raise
    except Exception as exc:  # any parse failure refuses the run (S24)
        raise RecordRefused(
            f"run {run}: {CSV_NAME} is not a readable force CSV "
            f"({type(exc).__name__}: {exc})"
        ) from exc


def _parse_run_log(run: str, data: bytes) -> dict:
    """Wall time, ``|u|max`` and the dt series of a ``run.log``'s bytes (each may be absent).

    The bytes are the ones the record hashes (S36): the dt series is read by the pinned
    ``read_dt_series_from_run_log`` from a private copy of them. The pilot's regular
    expressions are reused; its ``parse_run_log`` is not, since it refuses a short or NaN dt
    series, which a record keeps as ``dt_problem``.

    Raises:
        RecordRefused: If the log has more than one ``Run time`` line (a restarted run), or a
            ``Run time`` or ``|u|max`` value that is not a number.
    """
    text = data.decode("utf-8", errors="replace")
    wall = bpr._RUN_TIME.findall(text)
    if len(wall) > 1:
        raise RecordRefused(
            f"run {run}: {RUN_LOG}: {len(wall)} 'Run time' lines (a restarted run)"
        )
    try:
        speeds = [float(v) for line in bpr._U_MAX.findall(text) for v in line]
        seconds = float(wall[0]) if wall else None
    except ValueError as exc:
        raise RecordRefused(f"run {run}: {RUN_LOG}: {exc}") from exc
    top = max(speeds) if speeds and all(math.isfinite(s) for s in speeds) else None
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / RUN_LOG
        copy.write_bytes(data)
        series = list(read_dt_series_from_run_log(copy))
    return {
        "wall_time_s": _finite_or_none(seconds),
        "u_abs_max": top,
        "dt_series": series,
    }


def _plotfile_headers(run_dir: Path) -> dict[str, str]:
    """The SHA-256 of every plotfile's ``Header``, by plotfile name.

    Raises:
        RecordRefused: If a plotfile has no ``Header``, or an earlier attempt's plotfiles
            (``plt*.old.*``, renamed by AMReX on a restart) are still there.
    """
    old = sorted(p.name for p in run_dir.glob("plt*.old*"))
    if old:
        raise RecordRefused(
            f"an earlier attempt's plotfiles are in the run directory ({', '.join(old)}); "
            "delete them before the record"
        )
    out = {}
    for path in sorted(run_dir.iterdir()):
        if path.is_dir() and _PLOTFILE.fullmatch(path.name):
            header = path / "Header"
            if not header.is_file():
                raise RecordRefused(f"plotfile {path.name} has no Header")
            out[path.name] = _sha256(header.read_bytes())
    return out


def _c5_block(
    row: ps.RunRow,
    data: bytes,
    *,
    reference_csv: Path | str | None,
    reference_sha256: str | None,
    f_star: float,
    repo_root: Path,
) -> dict:
    """C5 on a private copy of exactly the run CSV bytes the record hashes (S24)."""
    if reference_csv is None:
        raise RecordRefused(
            f"run {row.run} has C5 reference {row.c5_reference}: give its reference CSV"
        )
    if reference_sha256 is None:
        pilot = repo_root / bp.PILOT_DIR / "records" / f"{row.c5_reference}.json"
        try:
            reference_sha256 = json.loads(pilot.read_text(encoding="utf-8"))[
                "force_csv_sha256"
            ]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise RecordRefused(
                f"run {row.run}: the pilot record {pilot.name} gives no force_csv_sha256 "
                f"({type(exc).__name__}: {exc})"
            ) from exc
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / CSV_NAME
        copy.write_bytes(data)
        try:
            result = ps.c5_control(
                row,
                copy,
                reference_csv,
                reference_sha256=reference_sha256,
                f_star=f_star,
            )
        except (IndexError, KeyError, ValueError) as exc:
            raise RecordRefused(
                f"run {row.run}: C5 could not compare with {row.c5_reference} "
                f"({type(exc).__name__}: {exc})"
            ) from exc
        if _sha256(copy.read_bytes()) != _sha256(data):
            raise RecordRefused(f"run {row.run}: the CSV C5 read changed while it ran")
    return {**dataclasses.asdict(result), "reference_sha256": reference_sha256}


def _command(
    run_dir: Path, *, cluster: bool
) -> tuple[list[str] | str, dict, str | None]:
    """The run's command, Argo provenance and recorded deck sha256.

    From ``run_metadata.json``, else ``command.txt`` (no deck sha256). A cluster run needs
    ``run_metadata.json`` with the sha256 of the deck it ran (S30, S41): ``run_one_config``
    hashes that deck, and writes null when its path did not exist.
    """
    meta_path = run_dir / RUN_METADATA
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise RecordRefused(f"{RUN_METADATA} is not JSON ({exc})") from exc
        if not isinstance(meta, dict):
            raise RecordRefused(f"{RUN_METADATA} is not a JSON object")
        deck_sha256 = meta.get("deck_sha256")
        if deck_sha256 is not None and not (
            isinstance(deck_sha256, str) and _SHA256_HEX.fullmatch(deck_sha256)
        ):
            raise RecordRefused(f"{RUN_METADATA}'s deck_sha256 is not a sha256")
        if cluster and deck_sha256 is None:
            raise RecordRefused(f"{RUN_METADATA} has no deck_sha256 (a cluster run)")
        command = meta.get("command")
        if not (isinstance(command, list) and all(isinstance(c, str) for c in command)):
            raise RecordRefused(f"{RUN_METADATA}'s command is not a list of strings")
        orchestration = meta.get("orchestration") or {}
        if not isinstance(orchestration, dict):
            raise RecordRefused(f"{RUN_METADATA}'s orchestration is not a JSON object")
        return list(command), dict(orchestration), deck_sha256
    if cluster:
        raise RecordRefused(
            f"{RUN_METADATA} is not in the run directory (a cluster run)"
        )
    path = run_dir / COMMAND_TXT
    if not path.is_file():
        raise RecordRefused(
            f"neither {RUN_METADATA} nor {COMMAND_TXT} is in the run directory"
        )
    return path.read_text(encoding="utf-8").strip(), {}, None


def workflow_path(row: ps.RunRow) -> str:
    """The committed Argo workflow file of a cluster run, relative to the repository."""
    return f"{ps.STUDY_DIR}/{CLUSTER_DIR}/{row.run}.yaml"


def build_record(
    *,
    run: str,
    run_dir: Path | str,
    launch: Mapping,
    repo_root: Path | str,
    gpu_model: str,
    image_digest: str,
    iamrex_label: str,
    table: Sequence[ps.RunRow] = ps.RUN_TABLE,
    reference_csv: Path | str | None = None,
    reference_sha256: str | None = None,
    workflow_name: str | None = None,
    field_reader: Callable[..., Mapping] | None = None,
    runner: Runner = subprocess.run,
    recorded_at: str | None = None,
) -> dict:
    """One run's record, observed from its run directory and the launch checkout.

    The imported ``mosquito_cfd`` must be the checkout's (S35). The run CSV is read once: its
    bytes are hashed, parsed (a run whose CSV does not parse is refused before C5, which would
    raise on it), and C5 runs on a private copy of the same bytes. The deck sha256 is the
    copy's in the run directory that the command names, or for a cluster run the one its
    ``run_metadata.json`` holds (S30, S41); ``wing.vertex`` is the run directory's (S33).
    The overrides are the command's tokens after the deck. ``run.log`` is read once too (S36)
    and gives the wall time, ``|u|max`` and the dt series; a series ``check_dt_series`` refuses
    gives null timing fields and its reason in ``dt_problem``, and the run still gets a record.

    Args:
        run: The run's name in ``table``.
        run_dir: Holds the force CSV, ``run.log``, and ``run_metadata.json`` (a cluster run)
            or ``command.txt``; plotfiles where the run wrote them.
        launch: ``launch.json``'s state.
        repo_root: The launch checkout.
        gpu_model: ``nvidia-smi``'s model string.
        image_digest: The image's ``sha256:`` digest.
        iamrex_label: The image's IAMReX label, from ``docker image inspect``.
        table: The run table.
        reference_csv: The pilot CSV of the run's C5 reference (required when it has one).
        reference_sha256: The pilot record's ``force_csv_sha256`` (default: read from the
            pilot record).
        workflow_name: The Argo workflow's name (required for a cluster run).
        field_reader: ``field_change_for_run``'s plotfile reader (tests inject one).
        runner: ``subprocess.run`` for git (injectable).
        recorded_at: ISO time (default: now).

    Raises:
        RecordRefused: Naming the reason: another checkout's import, a run not in the table,
            a launch state without its fields, a missing file (the CSV, ``run.log``, the deck
            copy, ``wing.vertex``), an unreadable run CSV or ``run.log``, an earlier attempt's
            plotfiles, run metadata that is malformed or names another deck, a missing C5
            reference or workflow name, or a C5 comparison that cannot run.
    """
    row = _row_of(table, run)
    if row is None:
        raise RecordRefused(f"run {run} is not in the run table")
    root, run_dir = Path(repo_root), Path(run_dir)
    problem = imported_checkout_problem(root)
    if problem:
        raise RecordRefused(problem)
    if not isinstance(launch, Mapping):
        raise RecordRefused("launch.json is not a JSON object; run `launch` again")
    for key in ("launched_at", "start_commit"):
        if not isinstance(launch.get(key), str) or not launch[key]:
            raise RecordRefused(f"launch.json has no {key}; run `launch` again")
    if not run_dir.is_dir():
        raise RecordRefused(f"run {run}: the run directory {run_dir.name} is missing")
    deck_rel = f"{ps.STUDY_DIR}/{ps.deck_path(row, table)}"
    cluster = row.host in CLUSTER_HOSTS
    files = {
        "wing": run_dir / WING_VERTEX,
        "csv": run_dir / CSV_NAME,
        "log": run_dir / RUN_LOG,
    }
    if not cluster:
        files["deck"] = run_dir / Path(deck_rel).name
    for path in files.values():
        if not path.is_file():
            raise RecordRefused(f"run {run}: {path.name} is missing")
    command, argo, recorded_deck = _command(run_dir, cluster=cluster)
    if cluster:
        deck_sha256 = recorded_deck
    else:
        deck_sha256 = _sha256(files["deck"].read_bytes())
        if recorded_deck not in (None, deck_sha256):
            raise RecordRefused(f"{RUN_METADATA} records another deck than the run's")
    wing_sha256 = _sha256(files["wing"].read_bytes())
    headers = _plotfile_headers(run_dir)
    data = files["csv"].read_bytes()
    rows = _read_force_csv(run, data)
    overrides = bpr.command_overrides(command, deck_rel)
    if overrides is None:
        raise RecordRefused(f"run {run}: the command does not run its deck {deck_rel}")
    log_data = files["log"].read_bytes()
    parsed = _parse_run_log(run, log_data)
    try:
        ps.check_dt_series(parsed["dt_series"])
        dt_problem = None
    except ValueError as exc:
        dt_problem = str(exc)
    orchestration = None
    if cluster:
        if not workflow_name:
            raise RecordRefused(f"run {run} runs on {row.host}: give its workflow name")
        workflow = root / workflow_path(row)
        orchestration = {
            "workflow_name": str(workflow_name),
            **{k: str(argo.get(k, "")) for k in ARGO_KEYS},
            "workflow_sha256": _sha256(workflow.read_bytes()),
        }
    f_star = ps.read_f_star((root / row.base_deck).read_text(encoding="utf-8"))
    c5 = None
    if row.c5_reference is not None:
        c5 = _c5_block(
            row,
            data,
            reference_csv=reference_csv,
            reference_sha256=reference_sha256,
            f_star=f_star,
            repo_root=root,
        )
    field_change = None
    if row.role == ps.ROLE_PRODUCTION:
        kinematics = ps.study_kinematics(row, repo_root=root)
        u_ref = compute_force_reference(
            f_star, kinematics.stroke_deg, R_GYRATION, SPAN, CHORD
        ).u_ref
        field_change = settling.field_change_for_run(
            run_dir,
            b_last=ps.STUDY_BEATS,
            frequency_fstar=f_star,
            dt=DT,
            u_ref=u_ref,
            frames_per_beat=row.frames,
            reader=field_reader,
        )
    wall, steps = parsed["wall_time_s"], len(rows)
    return {
        "schema_version": RECORD_SCHEMA_VERSION,
        "run": row.run,
        "role": row.role,
        "kinematics": row.kinematics,
        "overrides": overrides,
        "deck_sha256": deck_sha256,
        "wing_vertex_sha256": wing_sha256,
        "image_digest": image_digest,
        "iamrex_label": iamrex_label,
        "command": command,
        "gpu_model": gpu_model,
        "host": row.host,
        "launched_at": str(launch["launched_at"]),
        "recorded_at": recorded_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "start_commit": str(launch["start_commit"]),
        "wall_time_s": wall,
        "steps": steps,
        "seconds_per_step": wall / steps if wall is not None and steps else None,
        "dt_steps": len(parsed["dt_series"]),
        "dt_observations": None
        if dt_problem
        else ps.timing_fields(parsed["dt_series"]),
        "dt_problem": dt_problem,
        "u_abs_max": parsed["u_abs_max"],
        "force_csv_sha256": _sha256(data),
        "run_log_sha256": _sha256(log_data),
        "plotfile_header_sha256": headers,
        "orchestration": orchestration,
        "provenance": settling.git_provenance(root, launch=launch, runner=runner),
        "python_minor": running_python_minor(),
        **current_pins(root),
        "c5": c5,
        "field_change": field_change,
    }


def write_json(path: Path | str, obj: object) -> None:
    """Write JSON with LF line endings; a NaN or an infinity is refused."""
    bpr.write_json(path, obj)


# --------------------------------------------------------------------------- record checks


def imported_checkout_problem(repo_root: Path | str) -> str | None:
    """Why the imported ``mosquito_cfd`` is not ``repo_root``'s ``src``, or ``None`` (S35).

    The pins of the pinned definitions, C5 and the dt summary come from the imported modules,
    and ``gated_sha256`` from ``repo_root``: another checkout's environment would mix the two.
    """
    src = (Path(repo_root) / "src").resolve()
    modules = {GATED_MODULE, __name__} | {
        bpr._split_key(key)[0]
        for key in (*ps.PINNED_FUNCTIONS, *ps.PINNED_CLASSES, *ps.PINNED_CONSTANTS)
    }
    for module in sorted(modules):
        path = Path(inspect.getsourcefile(importlib.import_module(module))).resolve()
        if not path.is_relative_to(src):
            return (
                f"mosquito_cfd is imported from {path.parent}, not from {src}: "
                f"run with `uv run` in the checkout {Path(repo_root).resolve()}"
            )
    return None


def current_pins(
    repo_root: Path | str, *, source: SourceProvider = module_source
) -> dict[str, dict[str, str]]:
    """The tree's ``gated_sha256`` and ``dependency_sha256``.

    Raises:
        ValueError: With the module source (the default), if the imported ``mosquito_cfd`` is
            not ``repo_root``'s (:func:`imported_checkout_problem`); or if a pinned definition
            is not found.
    """
    if source is module_source:
        problem = imported_checkout_problem(repo_root)
        if problem:
            raise ValueError(problem)
    return {
        "gated_sha256": gated_hashes(repo_root),
        "dependency_sha256": dependency_hashes(source=source),
    }


PIN_FIELDS: tuple[str, ...] = ("gated_sha256", "dependency_sha256")


def chain_links(
    entries: Sequence[Mapping], path: str, start: str | None, end: str | None
) -> bool:
    """Whether ``start`` reaches ``end`` along the deviation chain of ``path`` (S22).

    Equal values are linked. Otherwise the chain is the part of ``path``'s entries that
    starts at the entry whose old sha256 is ``start``; each entry's old sha256 must be the
    previous entry's new one, and ``end`` must be a new sha256 along it. A null value is an
    item not pinned at that end (S31).
    """
    if start == end:
        return True
    chain = [e for e in entries if e["path"] == path]
    first = next((i for i, e in enumerate(chain) if e["old_sha256"] == start), None)
    if first is None:
        return False
    value = start
    for entry in chain[first:]:
        if entry["old_sha256"] != value:
            return False
        value = entry["new_sha256"]
        if value == end:
            return True
    return False


def chain_ends_at(
    entries: Sequence[Mapping], path: str, start: str | None, end: str | None
) -> bool:
    """Whether ``start``'s part of the chain of ``path`` ends exactly at ``end``.

    The "changed code" and "workflow" rule: equal values pass; otherwise the chain from the
    entry whose old sha256 is ``start`` must run to the last entry for ``path``, which must
    give ``end``.
    """
    if start == end:
        return True
    chain = [e for e in entries if e["path"] == path]
    return (
        bool(chain)
        and chain[-1]["new_sha256"] == end
        and chain_links(entries, path, start, end)
    )


def _pin_differences(
    a: Mapping, b: Mapping
) -> list[tuple[str, str | None, str | None]]:
    out = []
    for field in PIN_FIELDS:
        for item in sorted(set(a[field]) | set(b[field])):
            old, new = a[field].get(item), b[field].get(item)
            if old != new:
                out.append((item, old, new))
    return out


def _short(value: str | None) -> str:
    return "none" if value is None else value[:12]


def record_problems(
    records: Mapping[str, Mapping],
    *,
    table: Sequence[ps.RunRow],
    repo_root: Path | str,
    is_ancestor: Callable[[str, str], bool],
    manifest: Mapping | None = None,
    current: Mapping | None = None,
    deviations_text: str | None = None,
    python_minor: str | None = None,
) -> dict[str, list[str]]:
    """Every refused record and its reasons (an empty mapping when all are accepted).

    Records are keyed by file name (``<run>``). Each reason starts with its refusal: ``missing
    field``, ``name``, ``unknown run``, ``duplicate``, ``mixed pins``, ``changed code``,
    ``interpreter``, ``dirty tree``, ``provenance``, ``wrong deck``, ``geometry``,
    ``overrides``, ``image``, ``IAMReX``, ``GPU``, ``workflow`` or ``history``.

    Args:
        records: The records by file name.
        table: The run table.
        repo_root: The checkout (manifest, ``docker/build-args.env``, workflow files).
        is_ancestor: ``(a, b) -> bool``, whether commit ``a`` is an ancestor of ``b``
            (injected: CI clones shallow).
        manifest: ``study_manifest.json`` (default: the committed one).
        current: The current pins (default: :func:`current_pins`).
        deviations_text: ``deviations.json`` (default: the committed file). A file the checks
            refuse accepts no difference, and each such refusal names the problem.
        python_minor: The interpreter's ``major.minor`` (default: this one).
    """
    root = Path(repo_root)
    manifest = ps.load_study_manifest(root) if manifest is None else manifest
    current = current_pins(root) if current is None else current
    python_minor = python_minor or running_python_minor()
    wing_sha = manifest.get("wing_vertex", {}).get("sha256")
    deviation_error = None
    try:
        if deviations_text is None:
            deviations_text = (root / ps.STUDY_DIR / DEVIATIONS).read_text(
                encoding="utf-8"
            )
        entries = ps.parse_deviations(deviations_text, DEVIATIONS, nullable=True)
    except (OSError, ps.ProtectedFilesError) as exc:
        entries, deviation_error = [], str(exc)
    label = bpr.build_args_iamrex(root)
    image = ps.STUDY_IMAGE.split("@", 1)[1]
    deck_sha = {e["path"]: e["sha256"] for e in manifest.get("decks", [])}
    out: dict[str, list[str]] = {name: [] for name in records}
    valid: dict[str, Mapping] = {}

    def note(name: str, reason: str, text: str) -> None:
        if deviation_error and reason in ("changed code", "mixed pins", "workflow"):
            text += f" ({DEVIATIONS} refused: {deviation_error})"
        out[name].append(f"{reason}: {text}")

    for name, rec in records.items():
        problems = record_field_problems(rec, table)
        if problems:
            out[name] += [f"missing field: {p}" for p in problems]
            continue
        valid[name] = rec
        if name != rec["run"]:
            note(name, "name", f"the record of {rec['run']} is filed as {name}")
        row = _row_of(table, rec["run"])
        if row is None or (rec["role"], rec["kinematics"]) != (
            row.role,
            row.kinematics,
        ):
            note(name, "unknown run", f"{rec['run']} is not a run of the table")
            continue
        if rec["python_minor"] != python_minor:
            note(
                name,
                "interpreter",
                f"python_minor {rec['python_minor']} is not the interpreter's "
                f"{python_minor} (ast.dump can differ between minors)",
            )
        prov = rec["provenance"]
        if (
            prov.get("dirty_at_launch") is not False
            or prov.get("dirty_at_record") is not False
        ):
            note(name, "dirty tree", "the provenance is dirty (or unknown)")
        if (
            prov.get("start_commit") != rec["start_commit"]
            or prov.get("head_commit") != rec["start_commit"]
            or prov.get("ancestor_of_upstream") is not True
        ):
            note(
                name,
                "provenance",
                "HEAD is not the start commit, or not on origin/main",
            )
        deck = ps.deck_path(row, table)
        if rec["deck_sha256"] != deck_sha.get(deck):
            note(name, "wrong deck", f"its deck is not the manifest's {deck}")
        if rec["wing_vertex_sha256"] != wing_sha:
            note(name, "geometry", f"its {WING_VERTEX} is not the manifest's")
        expected = _expected_overrides(row)
        tail = bpr.command_overrides(rec["command"], deck)
        if rec["overrides"] != expected or tail != rec["overrides"]:
            note(
                name,
                "overrides",
                f"overrides {rec['overrides']}, command passes {tail}; "
                f"the row declares {expected}",
            )
        if rec["image_digest"] != image:
            note(name, "image", f"image {rec['image_digest']} is not the study image")
        if rec["iamrex_label"] != label:
            note(
                name,
                "IAMReX",
                f"label {_short(rec['iamrex_label'])} is not docker/build-args.env's "
                f"{_short(label)}",
            )
        pattern = GPU_MODELS.get(row.host)
        if (
            rec["host"] != row.host
            or pattern is None
            or not pattern.search(rec["gpu_model"])
        ):
            note(
                name,
                "GPU",
                f"{rec['gpu_model']!r} on host {rec['host']}; the row's host is {row.host}",
            )
        if row.host in CLUSTER_HOSTS:
            rel = workflow_path(row)
            committed = _workflow_sha256(root, rel)
            recorded = rec["orchestration"]["workflow_sha256"]
            if committed is None:
                note(name, "workflow", f"the committed workflow file {rel} is missing")
            elif recorded != committed:
                problem = workflow_chain_problem(entries, rel, committed)
                if problem or not chain_ends_at(entries, rel, recorded, committed):
                    note(
                        name,
                        "workflow",
                        f"its workflow file {_short(recorded)} is not the committed "
                        f"{rel} ({_short(committed)}), and "
                        + (
                            f"the {DEVIATIONS} chain for it {problem}"
                            if problem
                            else f"no {DEVIATIONS} chain leads from one to the other"
                        ),
                    )
        for item, old, new in _pin_differences(rec, current):
            if not chain_ends_at(entries, item, old, new):
                note(
                    name,
                    "changed code",
                    f"{item} {_short(old)} -> {_short(new)} with no {DEVIATIONS} chain",
                )
    by_run: dict[str, list[str]] = {}
    for name, rec in valid.items():
        by_run.setdefault(rec["run"], []).append(name)
    for run, names in by_run.items():
        if len(names) > 1:
            for name in names:
                note(
                    name, "duplicate", f"{len(names)} records of {run}: {sorted(names)}"
                )
    names = list(valid)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            for item, va, vb in _pin_differences(valid[a], valid[b]):
                if not (
                    chain_links(entries, item, va, vb)
                    or chain_links(entries, item, vb, va)
                ):
                    note(a, "mixed pins", f"{item} differs from {b}'s")
                    note(b, "mixed pins", f"{item} differs from {a}'s")
                    break
    if valid:
        earliest = min(
            valid.values(), key=lambda r: (r["launched_at"], r["recorded_at"], r["run"])
        )
        base = earliest["start_commit"]
        for name, rec in valid.items():
            if not is_ancestor(base, rec["start_commit"]):
                note(
                    name,
                    "history",
                    f"start_commit {_short(rec['start_commit'])} does not descend from "
                    f"the earliest record's {_short(base)}",
                )
    return {name: reasons for name, reasons in out.items() if reasons}


def git_is_ancestor(
    repo_root: Path | str, *, runner: Runner = subprocess.run
) -> Callable[[str, str], bool]:
    """``is_ancestor`` from ``git merge-base --is-ancestor`` in ``repo_root``."""
    return bpr._git_is_ancestor(Path(repo_root), runner)


# --------------------------------------------------------------------------- the loader
# Spec requirement "Pre-registered study outcome": the record loader builds each run's state.

Coefficients = Callable[[ps.RunRow, Mapping], pd.DataFrame]


def _check_timing(row: ps.RunRow, record: Mapping) -> None:
    if record["dt_observations"] is None:
        raise ValueError(record["dt_problem"])


def run_states(
    table: Sequence[ps.RunRow],
    records: Mapping[str, Mapping],
    refused: Mapping[str, Sequence[str]],
    *,
    repo_root: Path | str,
    coefficients: Coefficients,
    f_star: Callable[[ps.RunRow], float] | None = None,
    evaluate: ps.Evaluator = settling.evaluate_run,
) -> dict[str, ps.RunState]:
    """One :class:`production_settling.RunState` per run that has a record.

    A run with no record is left out (missing). A run whose record is refused (``refused``,
    from :func:`record_problems`), or that has more than one record, is inadmissible with the
    reasons, and its stored C5 status is not read. Otherwise :func:`production_settling.
    build_run` runs on the record: the timing check raises with ``dt_problem``, f* is read
    from the base deck, and the coefficients come from ``coefficients``. ``c5_status`` comes
    only from a record that loaded.
    """
    root = Path(repo_root)
    if f_star is None:

        def f_star(row: ps.RunRow) -> float:
            return ps.read_f_star((root / row.base_deck).read_text(encoding="utf-8"))

    by_run: dict[str, list[str]] = {}
    for name, rec in records.items():
        run = rec.get("run") if isinstance(rec, Mapping) else None
        # A record whose run is unreadable is grouped by its file name, keeping its reasons.
        by_run.setdefault(run if isinstance(run, str) else name, []).append(name)
    states: dict[str, ps.RunState] = {}
    for row in table:
        names = by_run.get(row.run, [])
        if not names:
            continue
        reasons = [r for n in names for r in refused.get(n, ())]
        if len(names) > 1 and not reasons:
            reasons = [f"duplicate: {len(names)} records of {row.run}"]

        def load(row: ps.RunRow, names=names, reasons=reasons) -> Mapping:
            if reasons:
                raise RecordRefused("; ".join(reasons))
            return records[names[0]]

        study = ps.build_run(
            row,
            load_record=load,
            check_timing=_check_timing,
            f_star=f_star,
            coefficients=coefficients,
            evaluate=evaluate,
        )
        c5 = study.record.get("c5") if study.record is not None else None
        states[row.run] = ps.RunState(study, c5["status"] if c5 else None)
    return states


def raw_coefficients(
    raw_dir: Path | str, *, repo_root: Path | str, table: Sequence[ps.RunRow]
) -> Coefficients:
    """Coefficients from ``<raw_dir>/<run>/IB_Particle_1.csv``, checked against the record.

    The CSV's bytes are hashed and must equal the record's ``force_csv_sha256``; the
    coefficients (``boundary_pilot.coefficient_frame`` with the run's deck) are computed from a
    private copy of the same bytes.
    """
    raw, root = Path(raw_dir), Path(repo_root)

    def coefficients(row: ps.RunRow, record: Mapping) -> pd.DataFrame:
        data = (raw / row.run / CSV_NAME).read_bytes()
        if _sha256(data) != record["force_csv_sha256"]:
            raise ValueError(f"{CSV_NAME}'s sha256 is not the record's")
        deck = root / ps.STUDY_DIR / ps.deck_path(row, table)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / CSV_NAME
            copy.write_bytes(data)
            return bp.coefficient_frame(copy, deck, name=row.run)

    return coefficients


# --------------------------------------------------------------------------- pins.json
# Spec requirement "Study records and pins": pins.json holds the tree's pins and the Python minor
# they were computed with; the pins test compares it with the tree while the change is active.
# After the freeze (PR 1c's merge) it does not change: a change to a pinned file or definition
# is recorded in deviations.json, as a chain anchored at the pins.json value.

PINS = "pins.json"
PIN_REMEDY = (
    "before the freeze, run `scripts/production_settling.py pins --write`; after it, add a "
    f"{DEVIATIONS} entry chained from the {PINS} value"
)


def running_python_minor() -> str:
    """The running interpreter's ``major.minor``."""
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def tree_source(repo_root: Path | str) -> SourceProvider:
    """A source provider reading ``src/<module path>.py`` under ``repo_root`` (a tree copy)."""
    root = Path(repo_root)

    def source(module: str) -> str:
        path = root / "src" / Path(*module.split(".")).with_suffix(".py")
        return path.read_text(encoding="utf-8")

    return source


def pins_document(
    repo_root: Path | str, *, source: SourceProvider = module_source
) -> dict:
    """``pins.json``'s content for the tree: its pins and the Python minor."""
    return {
        **current_pins(repo_root, source=source),
        "python_minor": running_python_minor(),
    }


def write_pins(
    repo_root: Path | str, *, source: SourceProvider = module_source
) -> dict:
    """Write ``pins.json`` (``pins --write``); return what was written."""
    document = pins_document(repo_root, source=source)
    write_json(Path(repo_root) / ps.STUDY_DIR / PINS, document)
    return document


def _workflow_sha256(root: Path, rel: str) -> str | None:
    path = root / rel
    return _sha256(path.read_bytes()) if path.is_file() else None


def workflow_chain_problem(
    entries: Sequence[Mapping], rel: str, committed: str | None
) -> str | None:
    """What is wrong with the ``deviations.json`` chain of workflow file ``rel``, or ``None``.

    ``None`` also when there is no entry for ``rel``. Otherwise the chain must have no null
    sha256, each entry's old sha256 must be the previous entry's new one, and the last new
    sha256 must be ``committed`` (the committed file's; ``None`` when it is missing, which no
    chain without a null can end at).
    """
    chain = [e for e in entries if e["path"] == rel]
    if not chain:
        return None
    if any(e["old_sha256"] is None or e["new_sha256"] is None for e in chain):
        return "has a null sha256"
    if any(a["new_sha256"] != b["old_sha256"] for a, b in zip(chain, chain[1:])):
        return "is not linked"
    if chain[-1]["new_sha256"] != committed:
        return f"does not end at the committed file ({_short(committed)})"
    return None


def workflow_chain_problems(
    root: Path, entries: Sequence[Mapping], table: Sequence[ps.RunRow]
) -> list[str]:
    """The ``deviations.json`` chains for the table's cluster workflow files that do not hold.

    A workflow file is not pinned. ``record`` hashes the launch checkout's committed file,
    which need not be the file submitted, so a change to the committed file after a record
    is a chain of entries for its path (the "workflow" refusal of :func:`record_problems`
    starts the chain at the record's value). See :func:`workflow_chain_problem`.
    """
    out = []
    for rel in sorted({workflow_path(r) for r in table if r.host in CLUSTER_HOSTS}):
        problem = workflow_chain_problem(entries, rel, _workflow_sha256(root, rel))
        if problem:
            out.append(f"{DEVIATIONS}: the chain for {rel} {problem}")
    return out


def pins_problems(
    repo_root: Path | str,
    *,
    table: Sequence[ps.RunRow] = ps.RUN_TABLE,
    pins: Mapping | None = None,
    current: Mapping | None = None,
    deviations_text: str | None = None,
    python_minor: str | None = None,
    source: SourceProvider = module_source,
) -> list[str]:
    """What differs between ``pins.json`` and the tree without a ``deviations.json`` chain.

    On another Python minor than ``pins.json``'s, only that is reported: ``dependency_hashes``
    hashes ``ast.dump``, which can change between minors. A difference is accepted only by a
    chain of entries for its path whose first old sha256 is the ``pins.json`` value (the
    anchor), each later old sha256 the previous new one, ending exactly at the tree's value.
    A deviation file the checks refuse (fields or layout), an entry for a path that is not
    pinned (other than a cluster run's workflow file), and a workflow-file chain that does not
    hold (:func:`workflow_chain_problems`) are problems.

    Args:
        repo_root: The tree.
        table: The run table, whose cluster runs' workflow files may have chains
            (:func:`workflow_chain_problems`).
        pins: ``pins.json`` (default: the committed file).
        current: The tree's pins (default: :func:`current_pins` with ``source``).
        deviations_text: ``deviations.json`` (default: the committed file).
        python_minor: The interpreter's ``major.minor`` (default: this one).
        source: The source provider for the pinned definitions.
    """
    root = Path(repo_root)
    study = root / ps.STUDY_DIR
    try:
        if pins is None:
            pins = json.loads((study / PINS).read_text(encoding="utf-8"))
        if deviations_text is None:
            deviations_text = (study / DEVIATIONS).read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return [f"{type(exc).__name__}: {exc}; {PIN_REMEDY}"]
    minor = python_minor or running_python_minor()
    if pins.get("python_minor") != minor:
        return [
            f"{PINS} was computed on Python {pins.get('python_minor')} and this is Python "
            f"{minor}: dependency_hashes hashes ast.dump, which can change between minors; "
            f"compare on Python {pins.get('python_minor')}"
        ]
    try:
        entries = ps.parse_deviations(deviations_text, DEVIATIONS, nullable=True)
        current = current_pins(root, source=source) if current is None else current
    except (
        ValueError
    ) as exc:  # ProtectedFilesError, another checkout, a missing definition
        return [str(exc)]
    out = []
    pinned: set[str] = set()
    for field in PIN_FIELDS:
        anchors, now = pins.get(field, {}), current[field]
        pinned |= set(anchors) | set(now)
        for item in sorted(set(anchors) | set(now)):
            old, new = anchors.get(item), now.get(item)
            if not ps.chain_accepts(entries, item, old, new):
                out.append(
                    f"{item}: {_short(old)} in {PINS}, {_short(new)} in the tree, and no "
                    f"{DEVIATIONS} chain leads from one to the other; {PIN_REMEDY}"
                )
    out += workflow_chain_problems(root, entries, table)
    allowed = pinned | {workflow_path(r) for r in table if r.host in CLUSTER_HOSTS}
    for entry in entries:
        if entry["path"] not in allowed:
            out.append(f"{DEVIATIONS}: {entry['path']} is not pinned")
    return out


def frozen_problems(
    repo_root: Path | str,
    *,
    table: Sequence[ps.RunRow] = ps.RUN_TABLE,
    source: SourceProvider = module_source,
) -> list[str]:
    """The pins check and the protected-files check of a tree, together.

    A change to a pinned definition in a protected file needs an entry in both deviation
    files: the pins check names ``deviations.json``, the protected-files check
    ``protected_deviations.json``. A change that alters no pinned definition needs only the
    latter. With ``tree_source`` the pinned functions and classes are the copy's, but the
    pinned constants are always the imported values, so a constant changed only in a copy is
    not seen.
    """
    root = Path(repo_root)
    protected_text = (root / ps.STUDY_DIR / ps.PROTECTED_DEVIATIONS).read_text(
        encoding="utf-8"
    )
    manifest = ps.load_study_manifest(root)
    return [
        *pins_problems(root, table=table, source=source),
        *ps.protected_problems(root, manifest, protected_text, table),
    ]


# --------------------------------------------------------------------------- coefficient table
# Spec requirement "Study report and data products are reproducible": the table holds every run
# but the probe; with raw CSVs present the writer checks them against the records and the table.

TABLE_COLUMNS: tuple[str, ...] = ("run", "time", "phase", "wingbeat", *bp.COEFFICIENTS)
COEFFICIENTS_FILE = "production_coefficients.parquet"
REPORT_FILE = "production_report.json"
FIGURE_FILE = "production_settling_figure.png"
DECISION_FILE = "DECISION.md"


def _table_rows(table: Sequence[ps.RunRow]) -> list[ps.RunRow]:
    """The rows whose coefficients the table holds: every row but the probe (C5 only)."""
    return [r for r in table if r.role != ps.ROLE_PROBE]


def _records_by_run(records: Mapping[str, Mapping]) -> dict[str, Mapping]:
    return {
        rec["run"]: rec
        for rec in records.values()
        if isinstance(rec, Mapping) and isinstance(rec.get("run"), str)
    }


def coefficient_table(
    raw_dir: Path | str,
    records: Mapping[str, Mapping],
    *,
    repo_root: Path | str,
    table: Sequence[ps.RunRow],
) -> pd.DataFrame:
    """``production_coefficients.parquet``: every row of each recorded run but the probe.

    Each run's coefficients are ``boundary_pilot.coefficient_frame`` of
    ``<raw_dir>/<run>/IB_Particle_1.csv`` with the run's deck, from the bytes whose sha256 is
    checked against the record (:func:`raw_coefficients`).

    Raises:
        ValueError: Naming the run, when a recorded run's CSV is missing, its sha256 is not the
            record's, or it does not parse; or when no run of the table has a record.
    """
    coefficients = raw_coefficients(raw_dir, repo_root=repo_root, table=table)
    by_run = _records_by_run(records)
    frames = []
    for row in _table_rows(table):
        rec = by_run.get(row.run)
        if rec is None:
            continue
        if not (Path(raw_dir) / row.run / CSV_NAME).is_file():
            raise ValueError(f"run {row.run}: {CSV_NAME} is not in the raw directory")
        try:
            frame = coefficients(row, rec)
        except (OSError, ValueError, KeyError) as exc:
            raise ValueError(f"run {row.run}: {type(exc).__name__}: {exc}") from exc
        frames.append(frame.assign(run=row.run)[list(TABLE_COLUMNS)])
    if not frames:
        raise ValueError("no run of the table has a record")
    return pd.concat(frames, ignore_index=True)


def table_problems(
    coefficients: pd.DataFrame,
    table: Sequence[ps.RunRow],
    records: Mapping[str, Mapping] | None = None,
) -> list[str]:
    """What is wrong with a coefficient table.

    Its columns, a run not in the run table, a row of the probe, and (given ``records``) a
    recorded run other than the probe with no rows (S48).
    """
    out = []
    columns = list(coefficients.columns)
    if columns != list(TABLE_COLUMNS):
        extra = [c for c in columns if c not in TABLE_COLUMNS]
        missing = [c for c in TABLE_COLUMNS if c not in columns]
        out.append(
            f"the columns are {columns}, not {list(TABLE_COLUMNS)} "
            f"(extra {extra}, missing {missing})"
        )
    if "run" not in coefficients.columns:
        return out
    rows = {r.run: r for r in table}
    for run in sorted(set(coefficients["run"].astype(str))):
        row = rows.get(run)
        if row is None:
            out.append(f"run {run} is not a run of the table")
        elif row.role == ps.ROLE_PROBE:
            out.append(f"the probe {run} has rows; the table holds no row of the probe")
    present = set(coefficients["run"].astype(str))
    for run, row in rows.items():
        recorded = run in _records_by_run(records or {})
        if recorded and row.role != ps.ROLE_PROBE and run not in present:
            out.append(f"run {run} has a record but no rows in the table")
    return out


def table_coefficients(coefficients: pd.DataFrame) -> Coefficients:
    """The loader's ``coefficients`` argument, reading each run's rows from the table."""
    groups = {
        str(run): frame.drop(columns="run").reset_index(drop=True)
        for run, frame in coefficients.groupby("run", sort=False)
    }

    def rows(row: ps.RunRow, record: Mapping) -> pd.DataFrame:
        frame = groups.get(row.run)
        if frame is None:
            raise ValueError(f"the coefficient table has no rows of {row.run}")
        return frame.copy()

    return rows


def check_raw(
    coefficients: pd.DataFrame,
    records: Mapping[str, Mapping],
    raw_dir: Path | str,
    *,
    repo_root: Path | str,
    table: Sequence[ps.RunRow],
) -> list[str]:
    """Check the table against the raw CSVs that are present (spec: "Raw data disagrees").

    For each table run whose ``<raw_dir>/<run>/IB_Particle_1.csv`` exists: its sha256 against
    its record (:func:`raw_coefficients` refuses a mismatch), then the table's rows against
    the CSV-derived coefficients, bit for bit (NaN equal to NaN). Each problem names the run,
    and the first differing row.
    """
    out: list[str] = []
    by_run = _records_by_run(records)
    rows = {r.run: r for r in table}
    coefficients_of = raw_coefficients(raw_dir, repo_root=repo_root, table=table)
    for run in sorted(set(coefficients["run"].astype(str))):
        csv = Path(raw_dir) / run / CSV_NAME
        if not csv.is_file():
            continue
        rec, row = by_run.get(run), rows.get(run)
        if rec is None or row is None:
            out.append(f"{run}: no record (or no table row) for this table run")
            continue
        try:
            derived = coefficients_of(row, rec).reset_index(drop=True)
        except (OSError, ValueError, KeyError) as exc:
            out.append(f"{run}: the raw CSV does not give coefficients ({exc})")
            continue
        held = coefficients[coefficients["run"] == run].reset_index(drop=True)
        if len(held) != len(derived):
            out.append(
                f"{run}: the table has {len(held)} rows, the CSV gives {len(derived)}"
            )
            continue
        for column in TABLE_COLUMNS[1:]:
            a = held[column].to_numpy(dtype=float)
            b = derived[column].to_numpy(dtype=float)
            bad = np.flatnonzero(~((a == b) | (np.isnan(a) & np.isnan(b))))
            if len(bad):
                out.append(
                    f"{run}: table row {int(bad[0])} ({column}) differs from the CSV"
                )
                break
    return out


# --------------------------------------------------------------------------- reported items
# Spec requirement "Study report and data products are reproducible", the reported items. Runs
# are selected by role and kinematics (``rows_of``), never by name.

NOT_NEEDED = "not_needed"
BOX = "box"
NOT_BOX = "not_box"
UNATTRIBUTED = "unattributed"
#: The correlation leaves out beat 2: the change from beat 1 carries the start-up transient
#: that every box shares.
FIRST_CHANGE_BEAT = 3
#: The pilot's label of a sensitivity cell (no fallback cells: ε* = K · d1 + D_noise).
SENSITIVITY_REASON = "sensitivity"
#: The prefix of #192's coarse run names in ``examples/settling_check/settling_report.json``.
ISSUE_192_GRID = "coarse"


def _beats_of(state: ps.RunState | None) -> tuple[pd.DataFrame, ...] | None:
    if state is None or not state.study.admissible:
        return None
    return state.study.beats


def _settled(state: ps.RunState | None) -> bool | None:
    """Settled, unsettled, or ``None`` for a run that is missing or inadmissible."""
    if _beats_of(state) is None or state.study.verdict is None:
        return None
    return ps.is_settled(state.study.verdict)


def _far_field_rows(table: Sequence[ps.RunRow]) -> dict[str, ps.RunRow | None] | None:
    """The production, reference and reference_3 rows of the reference_3 kinematics."""
    found = ps.rows_of(table, ps.ROLE_REFERENCE_3)
    if not found:
        return None
    k = found[0].kinematics

    def one(role: str) -> ps.RunRow | None:
        rows = ps.rows_of(table, role, k)
        return rows[0] if rows else None

    return {
        ps.ROLE_PRODUCTION: one(ps.ROLE_PRODUCTION),
        ps.ROLE_REFERENCE: one(ps.ROLE_REFERENCE),
        ps.ROLE_REFERENCE_3: found[0],
    }


def attribution(
    table: Sequence[ps.RunRow], states: Mapping[str, ps.RunState]
) -> dict | None:
    """The attribution of the reference_3 kinematics' drift, from its P, R and R3 runs.

    ``not_needed`` when P is settled; ``unattributed`` when P or R3 is missing or inadmissible
    (S43); ``box`` when R3 is settled; ``not_box`` when R and R3 are both unsettled;
    ``unattributed`` otherwise. ``None`` for a table without a reference_3 row.
    """
    rows = _far_field_rows(table)
    if rows is None:
        return None
    settled = {
        role: None if row is None else _settled(states.get(row.run))
        for role, row in rows.items()
    }
    p, r, r3 = (
        settled[ps.ROLE_PRODUCTION],
        settled[ps.ROLE_REFERENCE],
        settled[ps.ROLE_REFERENCE_3],
    )
    if p is True:
        label = NOT_NEEDED
    elif p is None or r3 is None:
        label = UNATTRIBUTED
    elif r3:
        label = BOX
    elif r is False:
        label = NOT_BOX
    else:
        label = UNATTRIBUTED
    return {
        "kinematics": rows[ps.ROLE_REFERENCE_3].kinematics,
        "label": label,
        "runs": {role: None if row is None else row.run for role, row in rows.items()},
    }


def _kept(beat: pd.DataFrame, coefficient: str) -> tuple[np.ndarray, np.ndarray]:
    """A beat's phases and values over its rows with phase ≥ ``PHASE_START``."""
    phase = beat["phase"].to_numpy(dtype=float)
    keep = phase >= bp.PHASE_START
    return phase[keep], beat[coefficient].to_numpy(dtype=float)[keep]


def _interpolate(at: np.ndarray, phase: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Linear, not periodic; beyond the first or last node the node's value (S46).

    Zeros when there is no node: no change can be read.
    """
    if phase.size == 0:
        return np.zeros_like(at)
    return np.interp(at, phase, values)


def _normalised_changes(
    beats: Sequence[pd.DataFrame], coefficient: str
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Per beat b from ``FIRST_CHANGE_BEAT``: its kept phases and Δ(b, c) over its RMS.

    At each row of beat b with phase ≥ ``PHASE_START``, Δ(b, c) is its value minus beat
    b − 1 interpolated there from beat b − 1's own rows with phase ≥ ``PHASE_START``
    (:func:`_interpolate`), so no row below ``PHASE_START`` enters (S46). A beat with zero RMS
    gives zeros.
    """
    out = []
    for b in range(FIRST_CHANGE_BEAT, len(beats) + 1):
        phase, values = _kept(beats[b - 1], coefficient)
        before_phase, before_values = _kept(beats[b - 2], coefficient)
        if before_phase.size == 0:
            before = values
        else:
            before = _interpolate(phase, before_phase, before_values)
        delta = values - before
        rms = float(np.sqrt(np.mean(delta**2))) if delta.size else 0.0
        out.append((phase, delta / rms if rms > 0 else np.zeros_like(delta)))
    return out


def change_correlation(
    production: Sequence[pd.DataFrame],
    reference_3: Sequence[pd.DataFrame],
    coefficient: str,
) -> float | None:
    """Pearson's r of the normalised beat-to-beat changes of P and R3 in one coefficient.

    Each run's Δ(b, c) for b = 3..``STUDY_BEATS`` (:func:`_normalised_changes`), concatenated;
    R3's Δ of each beat is interpolated at P's phases of the same beat, linear and not periodic
    (:func:`_interpolate`). ``None`` when either has zero variance.
    """
    x_parts, y_parts = [], []
    for (p_phase, p_change), (r_phase, r_change) in zip(
        _normalised_changes(production, coefficient),
        _normalised_changes(reference_3, coefficient),
        strict=True,
    ):
        x_parts.append(p_change)
        y_parts.append(_interpolate(p_phase, r_phase, r_change))
    if not x_parts:
        return None
    x, y = np.concatenate(x_parts), np.concatenate(y_parts)
    x, y = x - x.mean(), y - y.mean()
    sxx, syy = float(np.sum(x * x)), float(np.sum(y * y))
    if sxx == 0.0 or syy == 0.0:
        return None
    return float(np.sum(x * y) / math.sqrt(sxx * syy))


def correlations(
    table: Sequence[ps.RunRow], states: Mapping[str, ps.RunState]
) -> dict | None:
    """The correlation per coefficient for the reference_3 kinematics (``None``: no such row).

    Every value is ``None`` when P or R3 is missing or inadmissible.
    """
    rows = _far_field_rows(table)
    if rows is None:
        return None
    p_row = rows[ps.ROLE_PRODUCTION]
    p = None if p_row is None else _beats_of(states.get(p_row.run))
    r3 = _beats_of(states.get(rows[ps.ROLE_REFERENCE_3].run))
    return {
        "kinematics": rows[ps.ROLE_REFERENCE_3].kinematics,
        "values": {
            c: None if p is None or r3 is None else change_correlation(p, r3, c)
            for c in bp.COEFFICIENTS
        },
    }


def _distance_cells(
    run: Sequence[pd.DataFrame] | None, reference: Sequence[pd.DataFrame] | None
) -> dict[ps.Key, float]:
    """``boundary_pilot.distance`` per (b, c), peak from ``reference``; +inf when unusable."""
    if run is None or reference is None:
        return dict.fromkeys(ps.STUDY_KEYS, math.inf)
    run_beats, reference_beats = list(run), list(reference)
    return {
        (b, c): bp.distance(run_beats, reference_beats, b, c) for b, c in ps.STUDY_KEYS
    }


def far_field_distances(
    table: Sequence[ps.RunRow], states: Mapping[str, ps.RunState]
) -> dict | None:
    """``D(R, R3)`` and ``D(P, R3)`` per (b, c) for the reference_3 kinematics, R3's peak."""
    rows = _far_field_rows(table)
    if rows is None:
        return None

    def beats(role: str) -> Sequence[pd.DataFrame] | None:
        row = rows[role]
        return None if row is None else _beats_of(states.get(row.run))

    r3 = beats(ps.ROLE_REFERENCE_3)
    return {
        "kinematics": rows[ps.ROLE_REFERENCE_3].kinematics,
        "D_R_R3": _distance_cells(beats(ps.ROLE_REFERENCE), r3),
        "D_P_R3": _distance_cells(beats(ps.ROLE_PRODUCTION), r3),
    }


def reference_adequacy(
    cells: Mapping[ps.Key, ps.Cell],
    *,
    thresholds: bp.Thresholds = bp.DEFAULT_THRESHOLDS,
) -> dict:
    """R's adequacy: ε* ≤ ``REFERENCE_FRACTION`` · τ_c per (b, c), and the first failing beat.

    A non-finite ε* fails. ``first_failing_beat`` is ``None`` when every cell passes.
    """
    passes = {
        # A non-finite ε* fails: inf and NaN fail the comparison.
        key: bool(cells[key].epsilon <= bp.REFERENCE_FRACTION * thresholds.tau(key[1]))
        for key in ps.STUDY_KEYS
    }
    failing = [key[0] for key, ok in passes.items() if not ok]
    return {"passes": passes, "first_failing_beat": min(failing) if failing else None}


def _largest(values: Sequence[float]) -> float:
    """The largest value, or +inf when any is not finite (whatever the order) or none is given."""
    if not values or not all(math.isfinite(v) for v in values):
        return math.inf
    return max(values)


def sensitivity_verdicts(
    table: Sequence[ps.RunRow],
    distances: ps.Distances,
    n_star: int | None,
    *,
    thresholds: bp.Thresholds = bp.DEFAULT_THRESHOLDS,
) -> dict[float, dict[str, str | None]]:
    """For each K of ``SENSITIVITY_K``, the box verdict per production kinematics through N*.

    ε* = K · d1 + D_noise at every (b, c), with no fallback cells; +inf when d1 or D_noise is
    not finite. A kinematics without a reference_2 run takes the larger of the others' d1 (+inf
    if any is not finite). Every verdict is ``None`` when N* is null.
    """
    with_reference_2 = ps.kinematics_of(table, ps.ROLE_REFERENCE_2)
    out: dict[float, dict[str, str | None]] = {}
    for big_k in ps.SENSITIVITY_K:
        verdicts: dict[str, str | None] = {}
        for k in ps.kinematics_of(table, ps.ROLE_PRODUCTION):
            if n_star is None:
                verdicts[k] = None
                continue
            cells = {}
            for key in ps.STUDY_KEYS:
                if k in with_reference_2:
                    d1 = distances.d1[k][key]
                else:
                    d1 = _largest([distances.d1[o][key] for o in with_reference_2])
                noise = distances.d_noise[key]
                finite = math.isfinite(d1) and math.isfinite(noise)
                epsilon = float(big_k) * d1 + noise if finite else math.inf
                cells[key] = ps.Cell(float(big_k), SENSITIVITY_REASON, epsilon, None)
            verdicts[k] = ps.box_verdict(
                distances.d_p[k], cells, through=n_star, thresholds=thresholds
            )
        out[big_k] = verdicts
    return out


def last_holds_beat(
    d_p: Mapping[ps.Key, float],
    cells: Mapping[ps.Key, ps.Cell],
    *,
    thresholds: bp.Thresholds = bp.DEFAULT_THRESHOLDS,
) -> int:
    """The last beat B through which the box verdict is ``holds`` (0 when beat 1 fails it)."""
    last = 0
    for through in range(1, ps.STUDY_BEATS + 1):
        verdict = ps.box_verdict(d_p, cells, through=through, thresholds=thresholds)
        if verdict != ps.HOLDS:
            break
        last = through
    return last


def mean_cf_z(beats: Sequence[pd.DataFrame]) -> dict[int, float]:
    """Mean CF_z over every row of each beat (as #192's ``mean_cf_z``), by beat from 1."""
    return {
        b: float(beat["CF_z"].to_numpy(dtype=float).mean())
        for b, beat in enumerate(beats, start=1)
    }


def cut_verdict(run: str, frame: pd.DataFrame, f_star: float) -> RunVerdict:
    """The 8-beat cut: ``evaluate_run`` of the first ``SETTLING_CUT_BEATS`` beats only."""
    return ps.settle_verdict(run, frame, f_star=f_star, beats=ps.SETTLING_CUT_BEATS)


# --------------------------------------------------------------------------- the report

REPORT_SCHEMA_VERSION = 1
REPORT_KEYS: tuple[str, ...] = (
    "schema_version",
    "outcome",
    "thresholds",
    "runs",
    "refused_records",
    "inputs",
    "distances",
    "cells",
    "verdicts_all_beats",
    "last_holds_beat",
    "settling_cut",
    "attribution",
    "correlation",
    "far_field_distances",
    "adequacy",
    "sensitivity",
    "mean_cf_z",
    "field_change",
    "flags",
)
report_differences = bpr.report_differences


def _per_beat(values: Mapping[ps.Key, object], convert=_finite_or_none) -> dict:
    return {
        str(b): {c: convert(values[(b, c)]) for c in bp.COEFFICIENTS}
        for b in range(1, ps.STUDY_BEATS + 1)
    }


def _cell_json(cell: ps.Cell) -> dict:
    return {
        "K": None if cell.k is None else float(cell.k),
        "reason": cell.reason,
        "epsilon": _finite_or_none(cell.epsilon),
        "fallback": cell.fallback,
        "borrowed": bool(cell.borrowed),
    }


def decision_json(decision: settling.Decision | None) -> dict | None:
    """A ``Decision`` as JSON (``None`` stays ``None``)."""
    if decision is None:
        return None
    return {
        "action": decision.action,
        "n_star": None if decision.n_star is None else int(decision.n_star),
        "run": decision.run,
        "beat": None if decision.beat is None else int(decision.beat),
        "target": decision.target,
        "reason": decision.reason,
    }


def verdict_json(verdict: RunVerdict) -> dict:
    """A ``RunVerdict`` as JSON, with its own ``decide_beat_count`` action and reason."""
    decision = ps.settle_decision(verdict)
    return {
        "n_star": None if verdict.n_star is None else int(verdict.n_star),
        "contracting": bool(verdict.contracting),
        "max_noise": _finite_or_none(verdict.max_noise),
        "noise_target": verdict.noise_target,
        "passes": {str(int(n)): bool(ok) for n, ok in sorted(verdict.passes.items())},
        "binding_beat": None
        if verdict.binding_beat is None
        else int(verdict.binding_beat),
        "binding_target": verdict.binding_target,
        "action": decision.action,
        "reason": decision.reason,
    }


def _relative(text: str | None, root: Path) -> str | None:
    """``text`` with the checkout's absolute path removed (a reason can carry one)."""
    if text is None:
        return None
    spellings = set()
    for base in (
        str(root.resolve()),
        str(root),
        root.resolve().as_posix(),
        root.as_posix(),
    ):
        if base not in (".", ""):
            # An OSError's message is a repr: a Windows path has its backslashes doubled.
            spellings |= {base, base.replace("\\", "\\\\")}
    for spelling in sorted(spellings, key=len, reverse=True):
        for separator in ("/", "\\\\", "\\"):
            text = text.replace(spelling + separator, "")
        text = text.replace(spelling, ".")
    return text


def table_sha256(coefficients: pd.DataFrame) -> str:
    """The sha256 of a coefficient table's data (S47).

    Column by column in ``TABLE_COLUMNS`` order: the column name and a newline, then the run
    names joined by newlines (with a final newline, UTF-8) or the values as little-endian
    float64. Row order counts; the parquet's own metadata does not.
    """
    digest = hashlib.sha256()
    for column in TABLE_COLUMNS:
        digest.update(column.encode("utf-8") + b"\n")
        if column == "run":
            names = coefficients["run"].astype(str)
            digest.update(("\n".join(names) + "\n").encode("utf-8"))
        else:
            digest.update(coefficients[column].to_numpy(dtype="<f8").tobytes())
    return digest.hexdigest()


def _inputs(coefficients: pd.DataFrame, records: Mapping[str, Mapping]) -> dict:
    """Each record's sha256, each table run's CSV sha256 and rows, the table's sha256."""
    by_run = _records_by_run(records)
    counts = coefficients["run"].astype(str).value_counts()
    return {
        "records": {
            name: _sha256(bpr.canonical_json(record).encode("utf-8"))
            for name, record in sorted(records.items())
        },
        "runs": {
            run: {
                "force_csv_sha256": (by_run.get(run) or {}).get("force_csv_sha256"),
                "rows": int(counts[run]),
            }
            for run in sorted(counts.index)
        },
        "table_sha256": table_sha256(coefficients),
    }


def _settling_report(root: Path) -> Mapping:
    return json.loads((root / ps.SETTLING_REPORT).read_text(encoding="utf-8"))


def _guarded_verdict(
    compute: Callable[[], RunVerdict],
) -> tuple[dict | None, str | None]:
    """A verdict's JSON, or the reason it could not be computed."""
    try:
        return verdict_json(compute()), None
    except MemoryError:
        raise
    except Exception as exc:  # a reported item, never a crash of the report
        return None, f"{type(exc).__name__}: {exc}"


def build_report(
    coefficients: pd.DataFrame,
    records: Mapping[str, Mapping],
    *,
    repo_root: Path | str,
    is_ancestor: Callable[[str, str], bool],
    table: Sequence[ps.RunRow] = ps.RUN_TABLE,
    f_star: Callable[[ps.RunRow], float] | None = None,
    manifest: Mapping | None = None,
    current: Mapping | None = None,
    deviations_text: str | None = None,
    python_minor: str | None = None,
    settling_report: Mapping | None = None,
    thresholds: bp.Thresholds = bp.DEFAULT_THRESHOLDS,
) -> dict:
    """``production_report.json``, from the coefficient table and the records alone.

    The records are checked (:func:`record_problems`); a refused record makes its run
    inadmissible, with the reasons, and is listed under ``refused_records``. Each run's state
    comes from the record loader (:func:`run_states`) with its rows of the table, and the
    outcome from ``production_settling.outcome``. No raw CSV, plotfile or C5 reference is
    read: the C5 status is the one each record stores.

    Args:
        coefficients: The coefficient table (``TABLE_COLUMNS``; no row of the probe).
        records: The records, keyed by file name.
        repo_root: The checkout (manifest, base decks, workflow file, #192's report).
        is_ancestor: ``(a, b) -> bool`` for the "history" refusal (injected: CI clones
            shallow).
        table: The run table.
        f_star: Each run's f* (default: read from its base deck; the fixture gives 10, S42).
        manifest: As :func:`record_problems`.
        current: As :func:`record_problems`.
        deviations_text: As :func:`record_problems`.
        python_minor: As :func:`record_problems`.
        settling_report: #192's ``settling_report.json`` (default: the committed file).
        thresholds: τ per coefficient.

    Raises:
        RunTableError: If the run table is refused.
        ValueError: If the coefficient table has the wrong columns, a run not in the table,
            rows of the probe or no rows of a recorded run (:func:`table_problems`); or if
            #192's report has no run for a production or reference configuration (S48).
    """
    root = Path(repo_root)
    ps.validate_run_table(table)
    problems = table_problems(coefficients, table, records)
    if problems:
        raise ValueError("the coefficient table is refused: " + "; ".join(problems))
    refused = record_problems(
        records,
        table=table,
        repo_root=root,
        is_ancestor=is_ancestor,
        manifest=manifest,
        current=current,
        deviations_text=deviations_text,
        python_minor=python_minor,
    )
    rows_of_table = table_coefficients(coefficients)
    states = run_states(
        table,
        records,
        refused,
        repo_root=root,
        coefficients=rows_of_table,
        f_star=f_star,
    )
    result = ps.outcome(table, states, thresholds=thresholds)
    decision = result.decision
    n_star = (
        int(decision.n_star)
        if decision is not None and decision.action != ps.STOP
        else None
    )
    studies = {name: s.study for name, s in states.items()}
    distances = ps.study_distances(table, studies)
    cells = ps.error_cells(table, distances)
    production = ps.kinematics_of(table, ps.ROLE_PRODUCTION)
    coarse = (
        _settling_report(root) if settling_report is None else settling_report
    ).get("runs", {})
    for row in table:
        key = f"{ISSUE_192_GRID}_{row.kinematics}"
        if row.role in (ps.ROLE_PRODUCTION, ps.ROLE_REFERENCE) and key not in coarse:
            raise ValueError(
                f"#192's settling report has no run {key} for {row.run}: a missing "
                "configuration is not an unsettled one"
            )

    def frame_of(row: ps.RunRow) -> pd.DataFrame:
        return rows_of_table(row, {})

    runs: dict[str, dict] = {}
    for row in table:
        state = states.get(row.run)
        study = None if state is None else state.study
        record = None if study is None else study.record
        if study is None:
            presence, reason = "missing", ps.MISSING
        else:
            refused_here = record is None and str(study.reason).startswith("record:")
            presence = "refused" if refused_here else "present"
            reason = study.reason
        admissible = bool(study is not None and study.admissible)
        entry = {
            "role": row.role,
            "kinematics": row.kinematics,
            "settle_beats": row.settle_beats,
            "record": presence,
            "admissible": admissible,
            "reason": _relative(reason, root),
            "f_star": None if study is None else study.f_star,
            "c5": None
            if record is None or record.get("c5") is None
            else {k: v for k, v in record["c5"].items()},
            "dt_observations": None if record is None else record["dt_observations"],
            "dt_problem": None if record is None else record["dt_problem"],
            "settling": None,
            "settling_study_beats": None,
            "settling_study_beats_reason": None,
        }
        if admissible and row.role != ps.ROLE_PROBE and study.verdict is not None:
            entry["settling"] = verdict_json(study.verdict)
            if row.settle_beats < ps.STUDY_BEATS:
                verdict, failure = _guarded_verdict(
                    lambda row=row, study=study: ps.settle_verdict(
                        row.run,
                        frame_of(row),
                        f_star=study.f_star,
                        beats=ps.STUDY_BEATS,
                    )
                )
                entry["settling_study_beats"] = verdict
                entry["settling_study_beats_reason"] = _relative(failure, root)
        runs[row.run] = entry

    settling_cut = {}
    for row in table:
        if row.role not in (ps.ROLE_PRODUCTION, ps.ROLE_REFERENCE):
            continue
        study = studies.get(row.run)
        verdict, reason = None, runs[row.run]["reason"]
        if study is not None and study.admissible:
            verdict, reason = _guarded_verdict(
                lambda row=row, study=study: cut_verdict(
                    row.run, frame_of(row), study.f_star
                )
            )
        settling_cut[row.run] = {
            "settling": verdict,
            "reason": _relative(reason, root),
            "issue_192_n_star": coarse[f"{ISSUE_192_GRID}_{row.kinematics}"].get(
                "n_star"
            ),
        }

    verdicts_all = ps.box_verdicts(
        table, distances, cells, through=ps.STUDY_BEATS, thresholds=thresholds
    )
    far = far_field_distances(table, states)
    loaded = {
        row.run: studies[row.run].record
        for row in table
        if row.run in studies and studies[row.run].record is not None
    }
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "outcome": {
            "outcome": result.outcome,
            "n": result.n,
            "n_star": n_star,
            "decision": decision_json(decision),
            "verdicts": dict(result.verdicts),
            "n_star_run": dict(result.n_star_run),
            "far_field": {
                k: None
                if d is None
                else {"run": ps.far_field_row(table, k).run, **decision_json(d)}
                for k, d in result.far_field.items()
            },
        },
        "thresholds": {
            "tau_force": thresholds.force,
            "tau_moment": thresholds.moment,
            "reference_fraction": bp.REFERENCE_FRACTION,
            "phase_start": bp.PHASE_START,
            "k_min": bp.K_MIN,
            "k_max": bp.K_MAX,
            "k_floor_borrowed": ps.K_FLOOR_BORROWED,
            "sensitivity_k": list(ps.SENSITIVITY_K),
            "noise_flag_fraction": ps.NOISE_FLAG_FRACTION,
        },
        "runs": runs,
        "refused_records": {
            name: [_relative(r, root) for r in reasons]
            for name, reasons in sorted(refused.items())
        },
        "inputs": _inputs(coefficients, records),
        "distances": {
            "D_P": {k: _per_beat(v) for k, v in distances.d_p.items()},
            "d1": {k: _per_beat(v) for k, v in distances.d1.items()},
            "d2": _per_beat(distances.d2),
            "D_noise": _per_beat(distances.d_noise),
            "reference_3_kinematics": distances.reference_3_kinematics,
            "unusable": {
                run: _relative(reason, root)
                for run, reason in sorted(distances.unusable.items())
            },
        },
        "cells": {k: _per_beat(v, _cell_json) for k, v in cells.items()},
        "verdicts_all_beats": dict(verdicts_all),
        "last_holds_beat": {
            k: last_holds_beat(distances.d_p[k], cells[k], thresholds=thresholds)
            for k in production
        },
        "settling_cut": settling_cut,
        "attribution": attribution(table, states),
        "correlation": correlations(table, states),
        "far_field_distances": None
        if far is None
        else {
            "kinematics": far["kinematics"],
            "D_R_R3": _per_beat(far["D_R_R3"]),
            "D_P_R3": _per_beat(far["D_P_R3"]),
        },
        "adequacy": {
            k: {
                "first_failing_beat": a["first_failing_beat"],
                "passes": _per_beat(a["passes"], bool),
            }
            for k, a in (
                (k, reference_adequacy(v, thresholds=thresholds))
                for k, v in cells.items()
            )
        },
        "sensitivity": [
            {"K": float(big_k), "verdicts": verdicts}
            for big_k, verdicts in sensitivity_verdicts(
                table, distances, n_star, thresholds=thresholds
            ).items()
        ],
        "mean_cf_z": {
            row.run: {str(b): v for b, v in mean_cf_z(studies[row.run].beats).items()}
            for row in _table_rows(table)
            if row.run in studies and studies[row.run].admissible
        },
        "field_change": {
            row.run: loaded[row.run]["field_change"]
            for row in ps.rows_of(table, ps.ROLE_PRODUCTION)
            if row.run in loaded
        },
        "flags": {
            "dt": [
                run
                for run, record in loaded.items()
                if ps.dt_flag(record["dt_observations"])
            ],
            "noise": [
                {
                    "beat": b,
                    "coefficient": c,
                    "D_noise": _finite_or_none(distances.d_noise[(b, c)]),
                }
                for b, c in ps.noise_flags(distances.d_noise, thresholds=thresholds)
            ],
        },
    }


# --------------------------------------------------------------------------- figure
# Every figure is written with ``<stem>_metrics.json`` and ``<stem>_run_metadata.json`` (spec
# requirement "Study report and data products are reproducible").

FAR_FIELD_PANEL = "far field"
FIGURE_SIZE = (12, 4.5)  # inches
FIGURE_DPI = 120
#: D below this is drawn at it (the axis is logarithmic and D can be exactly 0).
LOG_FLOOR = 1e-6
_RENDERERS = (
    "src/mosquito_cfd/benchmarks/production_settling_report.py",
    "src/mosquito_cfd/benchmarks/production_settling.py",
)


def _worst(per_beat: Mapping[str, Mapping[str, float | None]]) -> list[float | None]:
    """Per beat, the largest value over the coefficients; ``None`` if any is null."""
    out = []
    for b in range(1, ps.STUDY_BEATS + 1):
        row = list(per_beat[str(b)].values())
        out.append(None if any(v is None for v in row) else max(row))
    return out


def figure_lines(report: Mapping) -> list[dict]:
    """The plotted lines.

    Per production kinematics: the worst ``D_P`` over the coefficients per beat, and the worst
    ``D_P + ε*``. For the reference_3 kinematics, a ``far field`` panel with the worst
    ``D(R, R3)`` and ``D(P, R3)``.
    """
    beats = list(range(1, ps.STUDY_BEATS + 1))
    lines = []
    for k, d_p in report["distances"]["D_P"].items():
        cells = report["cells"][k]
        bound = {
            str(b): {
                c: None
                if d_p[str(b)][c] is None or cells[str(b)][c]["epsilon"] is None
                else d_p[str(b)][c] + cells[str(b)][c]["epsilon"]
                for c in bp.COEFFICIENTS
            }
            for b in beats
        }
        lines.append(
            {"panel": k, "series": "D_P", "beats": beats, "values": _worst(d_p)}
        )
        lines.append(
            {"panel": k, "series": "D_P + eps", "beats": beats, "values": _worst(bound)}
        )
    far = report.get("far_field_distances")
    if far is not None:
        for series, key in (("D(R, R3)", "D_R_R3"), ("D(P, R3)", "D_P_R3")):
            lines.append(
                {
                    "panel": FAR_FIELD_PANEL,
                    "series": series,
                    "beats": beats,
                    "values": _worst(far[key]),
                }
            )
    return lines


def render_figure(report: Mapping):
    """Per production kinematics the worst D_P and D_P + ε* against τ; then the far field."""
    from matplotlib.figure import Figure

    lines = figure_lines(report)
    panels = list(dict.fromkeys(x["panel"] for x in lines))
    figure = Figure(figsize=FIGURE_SIZE, layout="constrained")
    axes = figure.subplots(1, len(panels), sharey=True, squeeze=False)[0]
    for ax, panel in zip(axes, panels, strict=True):
        for line in (x for x in lines if x["panel"] == panel):
            y = [np.nan if v is None else max(v, LOG_FLOOR) for v in line["values"]]
            ax.plot(line["beats"], y, marker="o", ms=3, label=line["series"])
        ax.axhline(report["thresholds"]["tau_force"], color="k", ls="--", lw=1)
        ax.set_yscale("log")
        ax.set_xlabel("beat")
        ax.set_title(f"{panel} (dashed: τ)", fontsize=9)
        ax.legend(fontsize=7, loc="upper right")
    axes[0].set_ylabel("worst over CF_x..CF_mz")
    figure.suptitle(
        f"Production box settling: {report['outcome']['outcome']}", fontsize=10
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
            "tau_force": report["thresholds"]["tau_force"],
            "tau_moment": report["thresholds"]["tau_moment"],
            "outcome": report["outcome"]["outcome"],
        },
    )
    write_json(
        meta_path,
        {
            "git_commit": git_commit,
            "report_sha256": _sha256(bpr.canonical_json(report).encode("utf-8")),
            "png_sha256": _sha256(out.read_bytes()),
            "renderer_sha256": {
                rel: _sha256((Path(repo_root) / rel).read_bytes()) for rel in _RENDERERS
            },
            "timestamp": timestamp or datetime.now(UTC).isoformat(timespec="seconds"),
        },
    )
    return {"png": out, "metrics": metrics_path, "run_metadata": meta_path}


# --------------------------------------------------------------------------- decision record
# Spec requirement "The study decision is recorded". DECISION.md holds a block generated from
# production_report.json between these markers, then one section per required statement.

DECISION_START = "<!-- production-decision:start -->"
DECISION_END = "<!-- production-decision:end -->"
DECISION_TITLE = "# Production-box settling: decision"


def decision_headings(table: Sequence[ps.RunRow]) -> tuple[tuple[str, str], ...]:
    """The required headings of DECISION.md, each with the prompt the template puts under it.

    Kinematics and run names come from ``table`` (by role), never from literals.
    """
    k3 = ps.rows_of(table, ps.ROLE_REFERENCE_3)[0].kinematics
    production = ps.kinematics_of(table, ps.ROLE_PRODUCTION)
    borrowers = [k for k in production if k != k3]

    def run(role: str, k: str) -> str:
        return ps.rows_of(table, role, k)[0].run

    roles = (ps.ROLE_PRODUCTION, ps.ROLE_REFERENCE, ps.ROLE_REFERENCE_3)
    far = "; ".join(f"{k}: {ps.far_field_row(table, k).run}" for k in borrowers)
    short = "; ".join(
        f"{r.run} is judged on its first {r.settle_beats} beats, so for N* of "
        f"{r.settle_beats} or more its check reduces to settling within {r.settle_beats} beats"
        for k in borrowers
        for r in ps.rows_of(table, ps.ROLE_REFERENCE_2, k)
        if r.settle_beats < ps.STUDY_BEATS
    )
    return (
        (
            f"Attribution of the {k3} drift",
            f"The attribution label, what {', '.join(run(r, k3) for r in roles)} show, and "
            "the correlation per coefficient.",
        ),
        (
            "The 8-beat comparison with #192",
            "Each run's 8-beat N* beside #192's coarse N*, and why they agree or differ.",
        ),
        (
            "R's adequacy and the K sensitivity",
            "The first beat where R's epsilon* exceeds REFERENCE_FRACTION times tau, and the "
            f"box verdicts for K = {', '.join(f'{x:g}' for x in ps.SENSITIVITY_K)}.",
        ),
        (
            f"K measured on {k3}, borrowed by {' and '.join(borrowers)}",
            f"K was measured on {k3} only; {' and '.join(borrowers)} borrow it with a floor "
            f"of {ps.K_FLOOR_BORROWED}, each with its own d1.",
        ),
        (
            f"What box_assisted can and cannot show for {' and '.join(borrowers)}",
            f"Their far-field runs ({far}) are not reference_3 runs"
            + (f"; {short}." if short else "."),
        ),
        (
            "Limits",
            f"Coarse grid; {len(production)} configurations at one nu*; one wing; fields "
            "reported only.",
        ),
        (
            "Effect on the regeneration change, #192 and #204",
            "What this decision changes for the corpus regeneration change, #192 and #204.",
        ),
    )


DECISION_HEADINGS = decision_headings(ps.RUN_TABLE)
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def _value(value: object) -> str:
    return "none" if value is None else str(value)


def decision_block(report: Mapping) -> str:
    """The generated part of DECISION.md, from ``production_report.json`` alone.

    It holds the outcome, N, the settling action, the box verdict and the last ``holds`` beat
    per kinematics, and ``N*_run`` per run.
    """
    outcome = report["outcome"]
    decision = outcome["decision"]
    lines = [
        DECISION_START,
        "```",
        f"outcome = {outcome['outcome']}",
        f"N = {_value(outcome['n'])}",
        f"settling action = {_value(None if decision is None else decision['action'])}",
    ]
    lines += [f"box verdict {k} = {_value(v)}" for k, v in outcome["verdicts"].items()]
    lines += [
        f"last holds beat {k} = {b}" for k, b in report["last_holds_beat"].items()
    ]
    lines += [f"N*_run {run} = {_value(n)}" for run, n in outcome["n_star_run"].items()]
    lines += ["```", DECISION_END]
    return "\n".join(lines) + "\n"


def _region_bounds(text: str) -> tuple[int, int]:
    """Start and end (after the end marker's newline) of the generated block.

    Raises:
        ValueError: Unless there is exactly one start and one end marker, in that order, and
            the end marker ends its line.
    """
    if text.count(DECISION_START) != 1 or text.count(DECISION_END) != 1:
        raise ValueError(
            "DECISION.md needs exactly one pair of production-decision markers"
        )
    start, end = text.index(DECISION_START), text.index(DECISION_END)
    if end < start:
        raise ValueError(
            "the production-decision end marker comes before the start marker"
        )
    after = end + len(DECISION_END)
    if text[after : after + 1] != "\n":
        raise ValueError("the production-decision end marker must end its line")
    return start, after + 1


def decision_region(text: str) -> str:
    """The text from ``DECISION_START`` through ``DECISION_END`` and its newline.

    Raises:
        ValueError: See ``_region_bounds``.
    """
    start, end = _region_bounds(text)
    return text[start:end]


def decision_template(report: Mapping) -> str:
    """A new DECISION.md: the title, the generated block, then each heading with its prompt."""
    parts = [DECISION_TITLE, "", decision_block(report).rstrip("\n")]
    for heading, prompt in DECISION_HEADINGS:
        parts += ["", f"## {heading}", "", f"<!-- {prompt} -->"]
    return "\n".join(parts) + "\n"


_FENCE = re.compile(r"^\s{0,3}(```|~~~)")
_HEADING_LINE = re.compile(r"^\s{0,3}#{1,6}(\s|$)")


def _section_problems(text: str) -> list[str]:
    """A required heading that is missing, or whose section holds no statement.

    The generated block is not a statement, so it is removed first, and lines inside fenced
    code blocks are never headings. A heading line may end in spaces. A section runs from its
    heading line to the next line starting ``## `` or ``# `` (or the end of the file). It holds
    no statement when nothing is left in it but whitespace, HTML comments (an unclosed
    ``<!--`` runs to the end of the section) and heading lines such as ``### TODO``.
    """
    try:
        start, end = _region_bounds(text)
    except ValueError:
        pass  # decision_problems reports the markers
    else:
        text = text[:start] + text[end:]
    lines = text.split("\n")
    outside, fenced = [], False
    for line in lines:
        if _FENCE.match(line):
            fenced = not fenced
            outside.append(False)
        else:
            outside.append(not fenced)
    out = []
    for heading, _ in DECISION_HEADINGS:
        found = [
            i
            for i, line in enumerate(lines)
            if outside[i] and line.rstrip() == f"## {heading}"
        ]
        if not found:
            out.append(f"the heading '## {heading}' is missing")
            continue
        body = []
        for i in range(found[0] + 1, len(lines)):
            if outside[i] and lines[i].startswith(("## ", "# ")):
                break
            body.append(lines[i])
        rest = _COMMENT.sub("", "\n".join(body)).split("<!--")[0]
        statement = [
            line
            for line in rest.split("\n")
            if line.strip() and not _HEADING_LINE.match(line)
        ]
        if not statement:
            out.append(f"the section '## {heading}' holds no statement")
    return out


def decision_problems(text: str, report: Mapping) -> list[str]:
    """Everything ``decision --check`` refuses in DECISION.md's ``text``, against ``report``.

    The block's markers; each line of the block that is not the report's (naming both); each
    required heading that is missing or whose section holds no statement (naming it).
    """
    out = []
    try:
        region = decision_region(text)
    except ValueError as exc:
        out.append(str(exc))
    else:
        want = decision_block(report).split("\n")
        got = region.split("\n")
        for line in got:
            if line not in want:
                out.append(f"the block's line `{line}` is not the report's")
        for line in want:
            if line not in got:
                out.append(f"the block lacks the report's line `{line}`")
        if not out and got != want:
            out.append("the block's lines are not in the report's order")
    return out + _section_problems(text)


def write_decision(path: Path | str, report: Mapping) -> str:
    """Write DECISION.md: the template when it does not exist, otherwise only the block.

    Returns:
        ``"template"``, ``"changed"`` or ``"unchanged"``.

    Raises:
        ValueError: If an existing file's markers are malformed.
    """
    path = Path(path)
    new = decision_block(report)
    if not path.exists():
        path.write_bytes(decision_template(report).encode("utf-8"))
        return "template"
    text = path.read_text(encoding="utf-8")
    start, end = _region_bounds(text)
    if text[start:end] == new:
        return "unchanged"
    updated = text[:start] + new + text[end:]
    path.write_bytes(updated.encode("utf-8"))
    return "changed"
