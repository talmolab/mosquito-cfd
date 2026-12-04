"""The coarse-grid domain study of settling (OpenSpec change ``add-settling-domain-check``, #204).

#192's settling check (:mod:`.settling`) found that coarse ``s55_f115_p30`` does not settle in
8 beats, in an 8x4x8 box whose lower wall is 4 units below the hinge. This study runs the three
configurations for 12 beats in that box (``current``), in a 16x8x24 box (``large``) and, for
``s55`` only, in an 8x4x24 box (``zonly``), and decides with a pre-registered rule whether to
regenerate the corpora and in which box.

This module is **gated**: every study run record pins its bytes, with the study's
``PREREGISTRATION.md`` and ``generate_decks.py``. It holds the study constants, the outcome rule
and its beat-12 domain difference, control C5, record building and validation, and study
precedence. Reported diagnostics live in the ungated :mod:`.settling_domain_report`.

:mod:`.settling` is reused unchanged: it is pinned by #192's records.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.force_surrogate.constants import DT
from mosquito_cfd.force_surrogate.metadata_capture import parse_deck
from mosquito_cfd.force_surrogate.settling import (
    MAX_NOISE,
    SETTLED_TOLERANCE,
    TARGETS,
    compare_force_csv,
    drop_clamped_rows,
)

# --------------------------------------------------------------------------- constants
# Pinned to the constants block of examples/settling_check_domain/PREREGISTRATION.md by a test.

N_WINGBEATS = 12  # beats per long run
FRAMES_PER_BEAT = 20  # time-triggered plotfiles per beat
C5_BEATS = 8  # beats compared with #192's runs (C5)
DOMAIN_DIFFERENCE_BEAT = 12  # the beat of the row-4 domain difference
# Wake-front depths below the hinge; each lands on a cell centre for a hinge at a whole number
# of cells. Only the depths inside a domain are used.
WAKE_DEPTHS = (0.9375, 1.9375, 2.9375, 3.4375, 5.9375, 9.9375, 13.9375, 17.4375)
# The depth whose last-beat mean flux is the reference.
WAKE_REF_DEPTH = 0.9375
# Arrival is the first frame whose flux reaches this fraction of the reference.
WAKE_ARRIVAL_FRACTION = 0.5
# A large run whose front reaches this depth before beat 12 is flagged.
WAKE_FLAG_DEPTH = 13.9375

STUDY_CONSTANT_NAMES = (
    "N_WINGBEATS",
    "FRAMES_PER_BEAT",
    "C5_BEATS",
    "DOMAIN_DIFFERENCE_BEAT",
    "WAKE_DEPTHS",
    "WAKE_REF_DEPTH",
    "WAKE_ARRIVAL_FRACTION",
    "WAKE_FLAG_DEPTH",
)

# The beat-12 domain-difference tolerance of rule row 4 is #192's, not a copy.
DOMAIN_TOLERANCE = SETTLED_TOLERANCE

DX = 0.125  # cell size on every axis, in every domain
CONFIGS = ("s35_f085_p30", "s45_f100_p30", "s55_f115_p30")
HEADLINE_CONFIG = "s55_f115_p30"

STUDY_DIR = "examples/settling_check_domain"
STUDY_PREREGISTRATION = f"{STUDY_DIR}/PREREGISTRATION.md"
SETTLING_DOMAIN_PY = "src/mosquito_cfd/force_surrogate/settling_domain.py"
# Files whose bytes every study record pins (repository-relative), in addition to #192's.
STUDY_GATED_FILES = (
    STUDY_PREREGISTRATION,
    f"{STUDY_DIR}/generate_decks.py",
    SETTLING_DOMAIN_PY,
)


def is_cell_centre(z: float, *, dx: float = DX) -> bool:
    """Whether ``z`` is a cell centre (``(k + 1/2) dx``) of a grid starting at 0."""
    k = z / dx - 0.5
    return abs(k - round(k)) < 1e-9


# --------------------------------------------------------------------------- rule rows


@dataclass(frozen=True)
class RuleRow:
    """One row of the pre-registered outcome table (the first matching row wins)."""

    number: int
    condition: str
    action: str


STOP = "stop"
KEEP = "keep_two_beat_corpora"
REGENERATE_CURRENT = "regenerate_current_domain_needs_cost_approval"
REGENERATE_LARGE = "regenerate_large_domain_needs_cost_approval"

RULE_ROWS = (
    RuleRow(1, "report_incomplete_or_precedence_failed", STOP),
    RuleRow(2, "deciding_run_noisy", STOP),
    RuleRow(3, "confinement_assisted", KEEP),
    RuleRow(4, "every_current_settles_within_domain_tolerance", REGENERATE_CURRENT),
    RuleRow(5, "every_large_settles", REGENERATE_LARGE),
    RuleRow(6, "otherwise", KEEP),
)

# --------------------------------------------------------------------------- blocks

_CONSTANTS_START = "<!-- domain-constants:start -->"
_CONSTANTS_END = "<!-- domain-constants:end -->"
_RULE_START = "<!-- domain-rule:start -->"
_RULE_END = "<!-- domain-rule:end -->"
_NUMBER = r"[0-9.eE+-]+"
_CONSTANT_LINE = re.compile(rf"^([A-Z0-9_]+)\s*=\s*({_NUMBER}(?:\s*,\s*{_NUMBER})*)$")


def _block(path: Path | str, start: str, end: str) -> list[str]:
    """The non-blank, non-fence lines between ``start`` and ``end`` (each exactly once)."""
    text = Path(path).read_text(encoding="utf-8")
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"{path}: expected exactly one {start} and one {end}")
    body = text.split(start, 1)[1].split(end, 1)[0]
    return [
        line.strip()
        for line in body.splitlines()
        if line.strip() and not line.strip().startswith("```")
    ]


def read_study_constants(path: Path | str) -> dict[str, float | tuple[float, ...]]:
    """Parse the study's constants block: ``NAME = value`` or ``NAME = v1, v2, ...`` per line.

    Raises:
        ValueError: If an anchor is missing or repeated, a line is not an assignment, or a name
            repeats.
    """
    values: dict[str, float | tuple[float, ...]] = {}
    for line in _block(path, _CONSTANTS_START, _CONSTANTS_END):
        match = _CONSTANT_LINE.match(line)
        if match is None:
            raise ValueError(
                f"{path}: not a NAME = value line in the constants block: {line!r}"
            )
        name, raw = match.group(1), match.group(2)
        if name in values:
            raise ValueError(f"{path}: {name} appears twice in the constants block")
        parts = [float(p) for p in raw.split(",")]
        values[name] = tuple(parts) if "," in raw else parts[0]
    return values


def study_constants() -> dict[str, float | tuple[float, ...]]:
    """This module's study constants, as the pre-registration's constants block holds them."""
    out: dict[str, float | tuple[float, ...]] = {}
    for name in STUDY_CONSTANT_NAMES:
        value = globals()[name]
        out[name] = (
            tuple(float(v) for v in value) if isinstance(value, tuple) else float(value)
        )
    return out


def study_constants_mismatches(declared: Mapping[str, object]) -> list[str]:
    """Differences between the pre-registered study constants and this module's."""
    current = study_constants()
    out = []
    for name, value in current.items():
        if name not in declared:
            out.append(f"{name}: missing from the preregistration")
        elif declared[name] != value:
            out.append(
                f"{name}: preregistered {declared[name]!r}, settling_domain.py {value!r}"
            )
    for name in sorted(set(declared) - set(current)):
        out.append(f"{name}: preregistered but not a study constant")
    return out


def read_rule_table(path: Path | str) -> list[RuleRow]:
    """Parse the outcome-table block: one ``number | condition | action`` row per line.

    Raises:
        ValueError: If an anchor is missing or repeated, or a row is malformed.
    """
    rows = []
    for line in _block(path, _RULE_START, _RULE_END):
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 3 or not parts[0].isdigit() or not all(parts):
            raise ValueError(
                f"{path}: not a 'number | condition | action' row: {line!r}"
            )
        rows.append(RuleRow(int(parts[0]), parts[1], parts[2]))
    return rows


def rule_table_mismatches(declared: list[RuleRow]) -> list[str]:
    """Rows where the pre-registered table and :data:`RULE_ROWS` differ, in order."""
    out = []
    for i in range(max(len(declared), len(RULE_ROWS))):
        want = declared[i] if i < len(declared) else None
        have = RULE_ROWS[i] if i < len(RULE_ROWS) else None
        if want != have:
            out.append(f"row {i + 1}: preregistered {want}, settling_domain.py {have}")
    return out


# --------------------------------------------------------------------------- C5

# #192's coarse 8-beat runs: C5's reference (not the 2-beat corpus, which is C3's).
C5_REFERENCE_DIR = "examples/settling_check/coarse"
_FAILED_AT_TIME = re.compile(r" differs at time ([0-9.eE+-]+):")


def _name_step(message: str, *, dt: float) -> str:
    """Add the step ``round(time / dt)`` to a ``compare_force_csv`` failure that names a time.

    ``compare_force_csv`` prints the time with ``:g`` (6 significant digits). Every time is a
    whole number of ``dt`` = 5e-4 below 100, so the step is recovered exactly.
    """
    match = _FAILED_AT_TIME.search(message)
    if match is None:
        return message
    time = float(match.group(1))
    return message.replace(
        match.group(0),
        f" differs at step {round(time / dt)} (time {match.group(1)}):",
        1,
    )


def c5_control(run_csv: Path | str, entry: Mapping, *, repo_root: Path | str) -> dict:
    """Control C5: a ``current`` long run's first steps reproduce #192's 8-beat run.

    The run's raw ``Fx..Mz`` are compared with ``settling.compare_force_csv`` (#192's tolerance)
    against #192's coarse dataset rows of the same configuration, over every #192 step left after
    #192's clamped final row is dropped (18,823, 16,000 or 13,913 steps).

    Args:
        run_csv: The run's ``IB_Particle_1.csv``.
        entry: The run's settling-manifest entry (``config`` and ``stop_time``).
        repo_root: The repository root.

    Returns:
        ``passed``, ``n_compared``, ``failures`` (each failure at a value names its step and its
        time) and the ``reference`` dataset path.

    Raises:
        ValueError: If #192's grid does not hold :data:`C5_BEATS` beats or lacks the config.
    """
    reference_dir = Path(repo_root) / C5_REFERENCE_DIR
    sweep = json.loads(
        (reference_dir / "sweep_manifest.json").read_text(encoding="utf-8")
    )
    if sweep.get("n_wingbeats") != C5_BEATS:
        raise ValueError(
            f"settling_domain: {C5_REFERENCE_DIR} holds {sweep.get('n_wingbeats')} beats, "
            f"C5 compares {C5_BEATS}"
        )
    config = next((c for c in sweep["configs"] if c["name"] == entry["config"]), None)
    if config is None:
        raise ValueError(
            f"settling_domain: {entry['config']!r} is not in {C5_REFERENCE_DIR}"
        )
    reference = pd.read_parquet(
        reference_dir / "dataset.parquet",
        filters=[("config_name", "==", entry["config"])],
    )
    result = compare_force_csv(
        run_csv,
        reference,
        config_name=entry["config"],
        dt=DT,
        run_stop_time=float(entry["stop_time"]),
        reference_stop_time=float(config["stop_time"]),
        declared_steps=None,
    )
    return {
        "passed": result.passed,
        "n_compared": result.n_compared,
        "failures": [_name_step(f, dt=DT) for f in result.failures],
        "reference": f"{C5_REFERENCE_DIR}/dataset.parquet",
    }


# --------------------------------------------------------------------------- field output

_EPS = 2.220446049250313e-16  # double machine epsilon


def _crossing_steps(
    n_steps: int, dt: float, stop_time: float, period: float
) -> list[int]:
    """Steps at which AMReX's time-triggered output fires (``amr.plot_per``/``check_per``).

    AMReX accumulates the time step by step (``cumtime``, the final step shortened to land on
    ``stop_time``) and writes when ``int(t / period)`` changes, with a ``10 eps |t|`` allowance
    for landing exactly on a multiple. Accumulating matters: after 2,000 steps of 5e-4 the time
    is just below 1.0, so the write lands on step 2,001. This reproduces #192's coarse plotfile
    and checkpoint steps exactly.
    """
    out = []
    t_prev = t = 0.0
    for n in range(1, n_steps + 1):
        step = dt if t + dt <= stop_time else stop_time - t
        t = t + step
        eps = _EPS * 10.0 * abs(t)
        old, new = int(t_prev / period), int(t / period)
        target = (old + 1) * period
        if old == new and abs(t - target) <= eps:
            new += 1
        if old != new and abs(t_prev - target) <= eps:
            old += 1
        if old != new:
            out.append(n)
        t_prev = t
    return out


def _output_steps(deck: Mapping[str, str], per_key: str, int_key: str) -> list[int]:
    n_steps = int(deck["max_step"])
    period = float(deck.get(per_key, "-1"))
    interval = int(deck.get(int_key, "-1"))
    steps: list[int] = []
    if period > 0 or interval > 0:
        steps.append(0)  # written at initialization
        if period > 0:
            dt, stop = float(deck["ns.fixed_dt"]), float(deck["stop_time"])
            steps += _crossing_steps(n_steps, dt, stop, period)
        else:
            steps += list(range(interval, n_steps + 1, interval))
    if not steps or steps[-1] != n_steps:
        steps.append(n_steps)  # the solver writes one at the end of the run
    return sorted(set(steps))


def expected_outputs(deck: Mapping[str, str]) -> dict[str, list[int]]:
    """The plotfile and checkpoint steps a deck implies.

    Returns ``plotfile_steps`` and ``checkpoint_steps``.
    """
    return {
        "plotfile_steps": _output_steps(deck, "amr.plot_per", "amr.plot_int"),
        "checkpoint_steps": _output_steps(deck, "amr.check_per", "amr.check_int"),
    }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _header_lists(header: Path, variable: str) -> bool:
    """Whether a plotfile ``Header`` lists ``variable`` among its variable names."""
    lines = header.read_text(encoding="utf-8", errors="replace").splitlines()
    try:
        n_vars = int(lines[1])
    except (IndexError, ValueError):
        return False
    return variable in [line.strip() for line in lines[2 : 2 + n_vars]]


_CHECKPOINT = re.compile(r"chk([0-9]+)")
CELL_H = "Level_0/Cell_H"  # per-FAB min/max of every field: identifies the data, not just the grid


def scan_checkpoints(run_dir: Path | str) -> dict[int, Path]:
    """Step -> checkpoint directory for every ``chk<digits>`` directory (no ``.old``/``.temp``).

    Raises:
        ValueError: If two directories parse to the same step.
    """
    found: dict[int, Path] = {}
    for path in sorted(Path(run_dir).iterdir()):
        match = _CHECKPOINT.fullmatch(path.name)
        if match is None or not path.is_dir():
            continue
        step = int(match.group(1))
        if step in found:
            raise ValueError(f"{found[step].name} and {path.name} are both step {step}")
        found[step] = path
    return found


def field_output(run_dir: Path | str) -> dict:
    """A run's plotfile and checkpoint steps, with each plotfile's ``Header`` and ``Cell_H`` hash.

    Plotfiles are found with ``field_surrogate.corpus.scan_plotfiles``, the repository's one
    definition of which plotfiles a directory holds; checkpoints with :func:`scan_checkpoints`.

    Returns ``plotfiles`` and ``checkpoints`` (counts), ``plotfile_steps`` and
    ``checkpoint_steps``, ``avg_pressure_in_every_plotfile``, and ``plotfile_header_sha256`` and
    ``plotfile_cell_h_sha256`` (``{step: sha}``, string keys; a missing file is left out).
    """
    from mosquito_cfd.field_surrogate.corpus import scan_plotfiles

    run_dir = Path(run_dir)
    plots = dict(sorted(scan_plotfiles(run_dir).items()))
    checks = scan_checkpoints(run_dir)
    headers: dict[str, str] = {}
    cells: dict[str, str] = {}
    every = bool(plots)
    for step, plot in plots.items():
        header = plot / "Header"
        if (plot / CELL_H).is_file():
            cells[str(step)] = _sha256(plot / CELL_H)
        if not header.is_file():
            every = False
            continue
        headers[str(step)] = _sha256(header)
        every = every and _header_lists(header, "avg_pressure")
    return {
        "plotfiles": len(plots),
        "checkpoints": len(checks),
        "plotfile_steps": list(plots),
        "checkpoint_steps": sorted(checks),
        "avg_pressure_in_every_plotfile": every,
        "plotfile_header_sha256": headers,
        "plotfile_cell_h_sha256": cells,
    }


# --------------------------------------------------------------------------- provenance

Runner = Callable[..., "subprocess.CompletedProcess"]


def study_provenance(
    repo_root: Path | str, *, launch: Mapping, runner: Runner = subprocess.run
) -> dict:
    """Each study gated file's SHA-256 at the launch commit, and the files that differ from it.

    ``settling.git_provenance`` attests #192's files; this adds the study's own
    (:data:`STUDY_GATED_FILES`), read with ``git show <start>:<file>``. A file absent at the
    launch commit gets ``None``.
    """
    repo_root = Path(repo_root)
    start = str(launch.get("start_commit", ""))
    hashes: dict[str, str | None] = {}
    differing: list[str] = []
    for rel in STUDY_GATED_FILES:
        shown = runner(
            ["git", "show", f"{start}:{rel}"], cwd=repo_root, capture_output=True
        )
        committed = (
            hashlib.sha256(shown.stdout).hexdigest() if shown.returncode == 0 else None
        )
        hashes[rel] = committed
        path = repo_root / rel
        if committed is None or not path.is_file() or _sha256(path) != committed:
            differing.append(rel)
    return {"study_file_sha256": hashes, "study_files_differing_from_commit": differing}


# --------------------------------------------------------------------------- records

CORPUS_DIFFERENCE = "corpus_difference"


def record_kind(entry: Mapping) -> str:
    """``C1``, ``probe``, or the domain of a long run (``current``, ``large``, ``zonly``)."""
    if entry.get("kind") in ("C1", "probe"):
        return str(entry["kind"])
    return str(entry["grid"])


def adjust_record(record: dict, entry: Mapping) -> dict:
    """Relabel ``build_run_record``'s corpus comparison where it cannot be a control.

    ``large`` and ``zonly`` runs: the result labelled ``C3`` moves to ``corpus_difference``,
    without ``passed`` (a different domain is expected to differ). The probe: it is removed
    (400 steps cannot cover the corpus's steps). Other records are returned unchanged.
    """
    kind = record_kind(entry)
    controls = dict(record.get("controls") or {})
    if kind in ("large", "zonly", "probe") and "C3" in controls:
        comparison = controls.pop("C3")
        if kind != "probe":
            record[CORPUS_DIFFERENCE] = {
                k: v for k, v in comparison.items() if k != "passed"
            }
    record["controls"] = controls
    return record


def validate_study_record(
    record: Mapping, entry: Mapping, *, study_dir: Path | str
) -> list[str]:
    """Study-specific problems with a record (empty when valid).

    ``settling.validate_run_record`` checks the rest. This requires the study hashes, the
    working tree equal to them, ``C3`` only on ``current`` long runs, ``corpus_difference``
    (without ``passed``) on ``large``/``zonly`` runs and on nothing else, and ``field_output``
    meeting the expectation of the committed deck.
    """
    problems: list[str] = []
    kind = record_kind(entry)
    hashes = record.get("study_file_sha256")
    for rel in STUDY_GATED_FILES:
        value = hashes.get(rel) if isinstance(hashes, Mapping) else None
        if not re.fullmatch(r"[0-9a-f]{64}", str(value or "")):
            problems.append(
                f"study_file_sha256 lacks {rel} (absent at the launch commit?)"
            )
    differing = record.get("study_files_differing_from_commit")
    if not isinstance(differing, list):
        problems.append("study_files_differing_from_commit is missing")
    else:
        problems.extend(
            f"{rel} differs from the launch commit (study hash)" for rel in differing
        )
    controls = record.get("controls") or {}
    if "C3" in controls and kind != "current":
        problems.append(f"C3 on a {kind} record: the corpus is not a control there")
    if kind in ("large", "zonly"):
        diff = record.get(CORPUS_DIFFERENCE)
        if not isinstance(diff, Mapping):
            problems.append(f"a {kind} record needs {CORPUS_DIFFERENCE}")
        elif "passed" in diff:
            problems.append(f"{CORPUS_DIFFERENCE} must not carry passed")
    elif CORPUS_DIFFERENCE in record:
        problems.append(f"{CORPUS_DIFFERENCE} on a {kind} record")
    problems.extend(
        _field_output_problems(record.get("field_output"), entry, kind, study_dir)
    )
    return problems


def _field_output_problems(
    output: object, entry: Mapping, kind: str, study_dir: Path | str
) -> list[str]:
    if not isinstance(output, Mapping):
        return ["field_output is missing"]
    expected = expected_outputs(parse_deck(Path(study_dir) / entry["deck"]))
    problems = []
    for key, steps_key in (
        ("plotfiles", "plotfile_steps"),
        ("checkpoints", "checkpoint_steps"),
    ):
        want = expected[steps_key]
        have = output.get(steps_key)
        if output.get(key) != len(want):
            problems.append(
                f"field_output.{key} is {output.get(key)}, the deck implies {len(want)}"
            )
        if have != want:
            have_set = set(have) if isinstance(have, list) else set()
            missing = sorted(set(want) - have_set)[:3]
            extra = sorted(have_set - set(want))[:3]
            problems.append(
                f"field_output.{steps_key} differ from the deck's: missing {missing}, "
                f"unexpected {extra}"
            )
    if kind != "C1" and output.get("avg_pressure_in_every_plotfile") is not True:
        problems.append("field_output: a plotfile Header does not list avg_pressure")
    steps = {str(s) for s in expected["plotfile_steps"]}
    for key in ("plotfile_header_sha256", "plotfile_cell_h_sha256"):
        hashes = output.get(key)
        if not isinstance(hashes, Mapping) or set(hashes) != steps:
            problems.append(f"field_output.{key} does not hash every plotfile")
        elif not all(re.fullmatch(r"[0-9a-f]{64}", str(v)) for v in hashes.values()):
            problems.append(f"field_output.{key} holds a value that is not a SHA-256")
    return problems


# --------------------------------------------------------------------------- precedence


def _load_json(path: Path, failures: list[str], label: str) -> object | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        failures.append(f"{label}: cannot be read as JSON ({exc})")
        return None


def _deviation_ok(deviations: Sequence[object], file: str, old: str, new: str) -> bool:
    return any(
        isinstance(e, dict)
        and e.get("file") == file
        and e.get("old_sha256") == old
        and e.get("new_sha256") == new
        and str(e.get("reason", "")).strip()
        and str(e.get("pr", "")).strip()
        for e in deviations
    )


def check_study_precedence(
    study_dir: Path | str, *, repo_root: Path | str, require_complete: bool = False
) -> list[str]:
    """Check the study's records against its committed gated files and its manifest.

    - Every record in ``records/`` and ``probes/`` must carry the SHA-256 of each file in
      :data:`STUDY_GATED_FILES`, and the committed file must still hash to it, unless a study
      ``deviations.json`` entry (``file``, ``old_sha256``, ``new_sha256``, non-empty ``reason``
      and ``pr``) accounts for the difference.
    - With ``require_complete``, or once ``domain_report.json`` or ``DECISION.md`` exists, the
      records must equal the manifest's runs and controls, and ``probes/`` its probes.

    Reads no git history. Malformed JSON is a named failure, never raised.
    """
    study_dir = Path(study_dir)
    repo_root = Path(repo_root)
    failures: list[str] = []
    deviations: list = []
    path = study_dir / "deviations.json"
    if path.exists():
        loaded = _load_json(path, failures, "deviations.json")
        if isinstance(loaded, list):
            deviations = loaded
        elif loaded is not None:
            failures.append("deviations.json: must be a JSON list of entries")
    found: dict[str, set[str]] = {"records": set(), "probes": set()}
    for folder, names in found.items():
        for record_path in sorted((study_dir / folder).glob("*.json")):
            names.add(record_path.stem)
            label = f"{folder}/{record_path.name}"
            record = _load_json(record_path, failures, label)
            if record is None:
                continue
            hashes = (
                record.get("study_file_sha256") if isinstance(record, dict) else None
            )
            if not isinstance(hashes, dict):
                failures.append(f"{label}: not a record object with study_file_sha256")
                continue
            for rel in STUDY_GATED_FILES:
                recorded = hashes.get(rel)
                if not isinstance(recorded, str) or not re.fullmatch(
                    r"[0-9a-f]{64}", recorded
                ):
                    failures.append(f"{label}: no recorded study SHA-256 for {rel}")
                    continue
                if not (repo_root / rel).is_file():
                    failures.append(f"{label}: the gated file {rel} is missing")
                    continue
                current = _sha256(repo_root / rel)
                if current != recorded and not _deviation_ok(
                    deviations, rel, recorded, current
                ):
                    failures.append(
                        f"{label}: {rel} changed since the run (recorded "
                        f"{recorded[:12]}, now {current[:12]}) with no deviations.json "
                        "entry"
                    )
    decided = (study_dir / "domain_report.json").exists() or (
        study_dir / "DECISION.md"
    ).exists()
    if require_complete or decided:
        manifest = _load_json(
            study_dir / "settling_manifest.json", failures, "settling_manifest.json"
        )
        groups = ("runs", "controls", "probes")
        if not (study_dir / "settling_manifest.json").exists() or (
            not isinstance(manifest, dict)
            or not all(isinstance(manifest.get(g, []), list) for g in groups)
            or not manifest.get("runs")
            or not all(
                isinstance(e, dict) and isinstance(e.get("name"), str)
                for g in groups
                for e in manifest.get(g, [])
            )
        ):
            failures.append(
                "settling_manifest.json: not an object whose runs (non-empty), controls and "
                "probes are lists of entries with a name"
            )
            manifest = None
        if isinstance(manifest, dict):
            declared = {
                "records": {
                    str(e.get("name"))
                    for e in [*manifest.get("runs", []), *manifest.get("controls", [])]
                    if isinstance(e, Mapping)
                },
                "probes": {
                    str(e.get("name"))
                    for e in manifest.get("probes", [])
                    if isinstance(e, Mapping)
                },
            }
            for folder, names in declared.items():
                for name in sorted(names - found[folder]):
                    failures.append(f"{folder}/{name}.json is missing")
                for name in sorted(found[folder] - names):
                    failures.append(
                        f"{folder}/{name}.json is not declared in the manifest"
                    )
    return failures


# --------------------------------------------------------------------------- outcome rule

DECIDING_DOMAINS = ("current", "large")
ZONLY_RUN = f"zonly_{HEADLINE_CONFIG}"
ZONLY_READINGS = {
    "z_walls": "the z walls are implicated (the lower one, given the −z downwash)",
    "span_or_outflow": "the span period or the x outflow is implicated",
    "none": "no attribution: `s55` shows no domain effect",
}
FINE_GRID_CONFIRMATION = (
    "n is a coarse-grid N*: confirm N on the fine grid before any regeneration (#192 found "
    "coarse and fine differ: s45 settled at 7 coarse, 8 fine), and project the cost at n, "
    "n + 1 and n + 2 for the user's approval"
)


def _beat_rows(
    frame: pd.DataFrame, *, beat: int, stop_time: float, dt: float, name: str
) -> pd.DataFrame:
    kept = drop_clamped_rows(frame, stop_time=stop_time, dt=dt)
    rows = kept[kept["wingbeat"].to_numpy() == beat - 1].sort_values("phase")
    if rows.empty:
        raise ValueError(f"settling_domain: {name} has no beat {beat}")
    return rows


def domain_difference(
    large: pd.DataFrame,
    current: pd.DataFrame,
    *,
    beat: int,
    large_stop_time: float,
    current_stop_time: float,
    names: tuple[str, str],
    dt: float = DT,
) -> dict[str, float]:
    """The force difference between two domains at one beat, per target.

    ``d = RMS_i(w_A(τ_i) − L_cur(τ_i)) / P_cur``: ``L_cur`` is the current run's beat
    interpolated periodically and linearly in phase at the other run's samples, and ``P_cur``
    its peak. Clamped rows are dropped as in ``settling``. The current domain is the reference.

    Args:
        large: The other domain's rows (``time``, ``phase``, ``wingbeat``, ``CF_*``).
        current: The current domain's rows of the same configuration.
        beat: The 1-based beat compared.
        large_stop_time: ``large``'s deck ``stop_time``.
        current_stop_time: ``current``'s deck ``stop_time``.
        names: ``(large run, current run)``, for messages.
        dt: The timestep.

    Raises:
        ValueError: If either run lacks the beat (naming the run), or the current peak is 0.
    """
    a = _beat_rows(large, beat=beat, stop_time=large_stop_time, dt=dt, name=names[0])
    c = _beat_rows(
        current, beat=beat, stop_time=current_stop_time, dt=dt, name=names[1]
    )
    out = {}
    for target in TARGETS:
        reference = c[target].to_numpy(dtype=float)
        peak = float(np.max(np.abs(reference)))
        if peak == 0.0:
            raise ValueError(f"settling_domain: {names[1]} {target} has a zero peak")
        interp = np.interp(
            a["phase"].to_numpy(dtype=float),
            c["phase"].to_numpy(dtype=float),
            reference,
            period=1.0,
        )
        diff = a[target].to_numpy(dtype=float) - interp
        out[target] = float(np.sqrt(np.mean(diff**2)) / peak)
    return out


def _settles(run: Mapping) -> bool:
    return run.get("n_star") is not None


def _noise_ok(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value <= MAX_NOISE
    )


def _verdict(current: bool, large: bool) -> str:
    if current and large:
        return "needs_more_beats"
    if large:
        return "domain_effect"
    if current:
        return "confinement_assisted"
    return "not_shown"


def _within_tolerance(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value <= DOMAIN_TOLERANCE
    )


def decide_domain_outcome(
    report: Mapping,
    *,
    precedence: Sequence[str],
    d12: Mapping[str, Mapping[str, float]],
    d12_errors: Mapping[str, str] | None = None,
) -> dict:
    """Apply the pre-registered outcome rule (:data:`RULE_ROWS`); the first matching row wins.

    Args:
        report: ``settling.build_settling_report`` on the study directory: ``status`` and, per
            run, ``n_star``, ``max_noise`` and ``noise_target``.
        precedence: ``check_study_precedence``'s failures (empty when it passes).
        d12: ``domain_difference`` at beat 12 between ``large_c`` and ``current_c``, per
            configuration and target.
        d12_errors: Why a configuration's ``d12`` could not be computed, by configuration;
            it is given in the row-1 reason.

    Returns:
        ``action``, ``n``, ``row``, the deciding ``run`` and ``reason``, the per-configuration
        ``verdicts`` (``headline_verdict`` for ``s55``), ``confinement_biased``, the
        ``zonly_reading``, and ``fine_grid_confirmation`` for a regenerate action.
    """
    runs = report.get("runs") or {}
    out: dict = {
        "action": STOP,
        "n": None,
        "row": 1,
        "run": None,
        "reason": "",
        "verdicts": {},
        "headline_verdict": None,
        "confinement_biased": [],
        "zonly_reading": None,
        "fine_grid_confirmation": None,
    }

    def stop(row: int, reason: str, run: str | None = None) -> dict:
        out.update(action=STOP, row=row, reason=reason, run=run)
        return out

    # Row 1: an incomplete report, failed precedence, or a missing run or difference.
    if report.get("status") != "complete":
        return stop(1, f"report status is {report.get('status')!r}, not 'complete'")
    if precedence:
        return stop(1, "study precedence failed: " + "; ".join(precedence))
    needed = [f"{d}_{c}" for c in CONFIGS for d in DECIDING_DOMAINS] + [ZONLY_RUN]
    for name in needed:
        if not isinstance(runs.get(name), Mapping):
            return stop(1, f"{name} is missing from the report", name)
    for c in CONFIGS:
        for target in TARGETS:
            if target not in (d12.get(c) or {}):
                why = (d12_errors or {}).get(c)
                suffix = f": {why}" if why else ""
                return stop(1, f"d12 for {c} {target} is missing{suffix}")
    settles = {name: _settles(runs[name]) for name in needed}
    out["verdicts"] = {
        c: _verdict(settles[f"current_{c}"], settles[f"large_{c}"]) for c in CONFIGS
    }
    out["headline_verdict"] = out["verdicts"][HEADLINE_CONFIG]
    out["confinement_biased"] = [
        c for c in CONFIGS if not all(_within_tolerance(d12[c][t]) for t in TARGETS)
    ]
    if out["headline_verdict"] == "domain_effect":
        key = "z_walls" if settles[ZONLY_RUN] else "span_or_outflow"
    else:
        key = "none"
    out["zonly_reading"] = ZONLY_READINGS[key]

    # Row 2: noise in a deciding run (zonly is not a deciding run).
    for c in CONFIGS:
        for d in DECIDING_DOMAINS:
            name = f"{d}_{c}"
            noise = runs[name].get("max_noise")
            if not _noise_ok(noise):
                return stop(
                    2,
                    f"{name} max_noise {noise!r} (target {runs[name].get('noise_target')}) "
                    f"is above MAX_NOISE {MAX_NOISE:g} or not finite",
                    name,
                )

    # Row 3: confinement-assisted settling in any configuration.
    assisted = [c for c in CONFIGS if out["verdicts"][c] == "confinement_assisted"]
    if assisted:
        out.update(
            action=KEEP,
            row=3,
            run=f"current_{assisted[0]}",
            reason=(
                f"confinement-assisted: {', '.join(assisted)} settle(s) in the current domain "
                "but not in the large one"
            ),
        )
        return out

    def regenerate(row: int, action: str, domain: str, reason: str) -> dict:
        n_star = {c: runs[f"{domain}_{c}"]["n_star"] for c in CONFIGS}
        top = max(CONFIGS, key=lambda c: (n_star[c], CONFIGS.index(c)))
        out.update(
            action=action,
            row=row,
            n=int(n_star[top]),
            run=f"{domain}_{top}",
            reason=reason,
            fine_grid_confirmation=FINE_GRID_CONFIRMATION,
        )
        return out

    # Row 4: every current run settles to the large domain's state within the tolerance.
    if all(settles[f"current_{c}"] for c in CONFIGS) and not out["confinement_biased"]:
        return regenerate(
            4,
            REGENERATE_CURRENT,
            "current",
            "every current run settles, and every beat-12 domain difference is within "
            f"{DOMAIN_TOLERANCE:g}",
        )
    # Row 5: every large run settles.
    if all(settles[f"large_{c}"] for c in CONFIGS):
        return regenerate(5, REGENERATE_LARGE, "large", "every large run settles")
    # Row 6.
    out.update(
        action=KEEP,
        row=6,
        reason="neither domain settles in every configuration",
    )
    return out


# --------------------------------------------------------------------------- outcome inputs


def load_datasets(
    study_dir: Path | str, entries: Mapping[str, Mapping]
) -> dict[str, pd.DataFrame]:
    """Each run's rows of its domain's committed ``dataset.parquet`` (runs with none left out)."""
    out = {}
    for name, entry in entries.items():
        path = Path(study_dir) / entry["grid"] / "dataset.parquet"
        if path.exists():
            frame = pd.read_parquet(
                path, filters=[("config_name", "==", entry["config"])]
            )
            if not frame.empty:
                out[name] = frame
    return out


def domain_d12(
    datasets: Mapping[str, pd.DataFrame], entries: Mapping[str, Mapping]
) -> tuple[dict[str, dict[str, float]], dict[str, str]]:
    """``d12`` per configuration, and why it could not be computed where it could not.

    ``d12`` is :func:`domain_difference` of ``large_c`` against ``current_c`` (the reference)
    at :data:`DOMAIN_DIFFERENCE_BEAT`, with each run's own deck ``stop_time``.
    """
    d12: dict[str, dict[str, float]] = {}
    errors: dict[str, str] = {}
    for c in CONFIGS:
        large, current = f"large_{c}", f"current_{c}"
        missing = [n for n in (large, current) if n not in datasets]
        if missing:
            errors[c] = f"no dataset rows for {', '.join(missing)}"
            continue
        repeated = [
            n for n in (large, current) if datasets[n]["time"].duplicated().any()
        ]
        if repeated:
            # Two extractions of one run in a dataset would silently skew d12.
            errors[c] = f"repeated times in the dataset rows of {', '.join(repeated)}"
            continue
        try:
            d12[c] = domain_difference(
                datasets[large],
                datasets[current],
                beat=DOMAIN_DIFFERENCE_BEAT,
                large_stop_time=float(entries[large]["stop_time"]),
                current_stop_time=float(entries[current]["stop_time"]),
                names=(large, current),
            )
        except ValueError as exc:
            errors[c] = str(exc)
    return d12, errors


def compute_outcome(
    study_dir: Path | str, *, settling_report: Mapping, precedence: Sequence[str]
) -> dict:
    """The study's pre-registered outcome: ``d12`` from the committed datasets, then the rule.

    Gated with the rule, so what the decision reads (which datasets, which beat, which stop
    times, which run is the reference) cannot change without a deviation.

    Returns:
        :func:`decide_domain_outcome`'s result, with ``d12`` and ``d12_errors`` added.
    """
    manifest = json.loads(
        (Path(study_dir) / "settling_manifest.json").read_text(encoding="utf-8")
    )
    entries = {e["name"]: e for e in manifest["runs"]}
    d12, errors = domain_d12(load_datasets(study_dir, entries), entries)
    outcome = decide_domain_outcome(
        settling_report, precedence=precedence, d12=d12, d12_errors=errors
    )
    return {**outcome, "d12": d12, "d12_errors": errors}
