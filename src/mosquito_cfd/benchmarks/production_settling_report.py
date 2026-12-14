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
from mosquito_cfd.force_surrogate.settling import FORCE_COLUMNS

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

    The "changed code" rule: equal values pass; otherwise the chain from the entry whose old
    sha256 is ``start`` must run to the last entry for ``path``, which must give ``end``.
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
        if deviation_error and reason in ("changed code", "mixed pins"):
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
            path = root / workflow_path(row)
            committed = _sha256(path.read_bytes()) if path.is_file() else None
            if rec["orchestration"]["workflow_sha256"] != committed:
                note(name, "workflow", f"its workflow file is not {workflow_path(row)}")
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


def pins_problems(
    repo_root: Path | str,
    *,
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
    A deviation file the checks refuse (fields or layout), and an entry for a path that is not
    pinned, are problems.

    Args:
        repo_root: The tree.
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
    for entry in entries:
        if entry["path"] not in pinned:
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
        *pins_problems(root, source=source),
        *ps.protected_problems(root, manifest, protected_text, table),
    ]
