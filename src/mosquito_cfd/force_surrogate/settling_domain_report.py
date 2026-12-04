"""Reported diagnostics of the domain study (add-settling-domain-check, #204); not gated.

Everything here is reported beside the outcome, never part of it: every value the report driver
writes from this module sits under ``reported`` with ``"part_of_outcome": false``. The outcome
rule and its beat-12 domain difference are in the gated :mod:`.settling_domain`.

- :func:`wake_flux` / :func:`wake_flux_series`: the downward volume flux ``Σ min(w, 0)·dA``
  through horizontal layers below the hinge, over a hinge-relative footprint and over the full
  plane;
- :func:`wake_arrival` / :func:`wake_flagged`: when the wake front reaches each depth;
- :func:`force_differences`: the domain difference at beats 2 and 8;
- :func:`field_domain_difference` / :func:`pair_frames`: the near-wing velocity difference at
  matched frames;
- :func:`cost_projection`: projected fine-corpus GPU-hours and disk.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.field_surrogate.corpus import scan_plotfiles
from mosquito_cfd.force_surrogate.constants import CHORD, DT, R_GYRATION, SPAN
from mosquito_cfd.force_surrogate.normalization import compute_force_reference
from mosquito_cfd.force_surrogate.settling import (
    NEAR_WING_BOX,
    build_settling_report,
    frame_index,
    validate_run_record,
)
from mosquito_cfd.force_surrogate.settling_domain import (
    CELL_H,
    CONFIGS,
    DX,
    FRAMES_PER_BEAT,
    HEADLINE_CONFIG,
    N_WINGBEATS,
    STUDY_PREREGISTRATION,
    WAKE_ARRIVAL_FRACTION,
    WAKE_DEPTHS,
    WAKE_FLAG_DEPTH,
    WAKE_REF_DEPTH,
    ZONLY_RUN,
    check_study_precedence,
    compute_outcome,
    domain_difference,
    is_cell_centre,
    load_datasets,
    study_constants,
    validate_study_record,
)
from mosquito_cfd.force_surrogate.sweep import derive_run_duration

FOOTPRINT_HALF_WIDTH = 3.0  # x within this of the hinge
FOOTPRINT_Y = (0.0, 4.0)  # the current domain's span period
REPORTED_BEATS = (2, 8)

# --------------------------------------------------------------------------- wake front


def wake_flux(
    w: np.ndarray,
    x: np.ndarray,
    y: np.ndarray,
    z: np.ndarray,
    *,
    hinge: Sequence[float],
    depths: Sequence[float],
) -> dict[str, dict[float, float]]:
    """Downward flux ``Σ min(w, 0)·dA`` per depth below the hinge (``q_foot`` and ``q_plane``).

    ``q_foot`` sums over the hinge-relative footprint, x within :data:`FOOTPRINT_HALF_WIDTH` of
    the hinge and y in :data:`FOOTPRINT_Y`, the same area in every domain; ``q_plane`` over the
    whole horizontal plane. A depth whose layer is not a cell centre inside the domain is
    skipped.

    Args:
        w: Vertical velocity, shape ``(nx, ny, nz)``, at the cell centres ``x``, ``y``, ``z``.
        x: Cell-centre coordinates along x (``y`` and ``z`` likewise).
        y: See ``x``.
        z: See ``x``.
        hinge: The hinge ``(x, y, z)``.
        depths: Depths below the hinge.
    """
    w = np.asarray(w, dtype=float)
    x, y, z = (np.asarray(a, dtype=float) for a in (x, y, z))
    if w.shape != (len(x), len(y), len(z)):
        raise ValueError(f"w has shape {w.shape}, coordinates {len(x), len(y), len(z)}")
    area = float((x[1] - x[0]) * (y[1] - y[0]))
    foot = (np.abs(x - hinge[0]) <= FOOTPRINT_HALF_WIDTH)[:, None] & (
        (y >= FOOTPRINT_Y[0]) & (y < FOOTPRINT_Y[1])
    )[None, :]
    out: dict[str, dict[float, float]] = {"q_foot": {}, "q_plane": {}}
    for depth in depths:
        level = hinge[2] - depth
        k = np.flatnonzero(np.abs(z - level) < 1e-9)
        if len(k) != 1 or not is_cell_centre(level):
            continue
        layer = np.minimum(w[:, :, k[0]], 0.0)
        out["q_foot"][float(depth)] = float(layer[foot].sum() * area)
        out["q_plane"][float(depth)] = float(layer.sum() * area)
    return out


def _header_sha(plotfile: Path) -> str:
    return hashlib.sha256((Path(plotfile) / "Header").read_bytes()).hexdigest()


def wake_flux_series(
    plotfiles: Mapping[int, Path],
    *,
    hinge: Sequence[float],
    domain_hi: Sequence[float],
    depths: Sequence[float],
    reader: Callable | None = None,
) -> list[dict]:
    """:func:`wake_flux` over every plotfile, in step order, with each ``Header``'s SHA-256.

    Args:
        plotfiles: ``{step: plotfile directory}``.
        hinge: The run's hinge.
        domain_hi: The domain's ``prob_hi`` (``prob_lo`` is 0).
        depths: Depths below the hinge.
        reader: ``field_surrogate.snapshot.read_field_snapshot`` (injectable for tests).

    Returns:
        One ``{"step", "time", "header_sha256", "q_foot", "q_plane"}`` per frame; the depth keys
        are strings.
    """
    if reader is None:
        from mosquito_cfd.field_surrogate.snapshot import read_field_snapshot as reader
    frames = []
    for step, path in sorted(plotfiles.items()):
        snap = reader(path, lo=(0.0, 0.0, 0.0), hi=tuple(domain_hi), fields=("w",))
        flux = wake_flux(
            snap.arrays["w"], snap.x, snap.y, snap.z, hinge=hinge, depths=depths
        )
        frames.append(
            {
                "step": int(step),
                "time": float(snap.time),
                "header_sha256": _header_sha(path),
                **{
                    key: {repr(d): v for d, v in values.items()}
                    for key, values in flux.items()
                },
            }
        )
    return frames


def wake_arrival(
    times: Sequence[float],
    series: Mapping[float, Sequence[float]],
    *,
    frequency_fstar: float,
    ref_depth: float = WAKE_REF_DEPTH,
    fraction: float = WAKE_ARRIVAL_FRACTION,
) -> dict[float, dict | None]:
    """When the wake front reaches each depth.

    The reference is the mean ``|q(ref_depth)|`` over the last beat (frames later than the last
    time minus one period). Arrival at a depth is the first frame whose ``|q|`` reaches
    ``fraction`` times the reference, given as time and beat (``time · f*``), or ``None``.
    """
    t = np.asarray(times, dtype=float)
    last_beat = t > t[-1] - 1.0 / frequency_fstar + 1e-9
    reference = float(
        np.mean(np.abs(np.asarray(series[ref_depth], dtype=float))[last_beat])
    )
    out: dict[float, dict | None] = {}
    for depth, values in series.items():
        reached = np.abs(np.asarray(values, dtype=float)) >= fraction * reference
        if reached.any():
            i = int(np.argmax(reached))
            out[depth] = {"time": float(t[i]), "beat": float(t[i] * frequency_fstar)}
        else:
            out[depth] = None
    return out


def wake_flagged(
    arrivals: Mapping[str, Mapping[float, dict | None]],
    *,
    n_wingbeats: int,
    flag_depth: float = WAKE_FLAG_DEPTH,
) -> bool:
    """Whether either series (``q_foot`` or ``q_plane``) reaches ``flag_depth`` in time.

    "In time" is before the run's last beat ends (beat < ``n_wingbeats``).
    """
    for per_depth in arrivals.values():
        hit = per_depth.get(flag_depth)
        if hit is not None and hit["beat"] < n_wingbeats:
            return True
    return False


# --------------------------------------------------------------------------- forces


def force_differences(
    datasets: Mapping[str, pd.DataFrame],
    entries: Mapping[str, Mapping],
    *,
    beats: Sequence[int] = REPORTED_BEATS,
) -> dict[str, dict[str, dict[str, float]]]:
    """The domain difference at each reported beat for every pair against ``current``.

    Pairs: ``large_c``/``current_c`` for every configuration, and ``zonly_s55``/``current_s55``.
    A beat missing on either side is omitted.

    Args:
        datasets: Each run's dataset rows, by run name.
        entries: Each run's settling-manifest entry (``stop_time``), by run name.
        beats: The 1-based beats.

    Returns:
        ``{"<other>/<current>": {"<beat>": {target: d}}}``.
    """
    out: dict[str, dict[str, dict[str, float]]] = {}
    for other, current in domain_pairs():
        if other not in datasets or current not in datasets:
            continue
        per_beat: dict[str, dict[str, float]] = {}
        for beat in beats:
            try:
                per_beat[str(beat)] = domain_difference(
                    datasets[other],
                    datasets[current],
                    beat=beat,
                    large_stop_time=float(entries[other]["stop_time"]),
                    current_stop_time=float(entries[current]["stop_time"]),
                    names=(other, current),
                )
            except ValueError:
                continue
        out[f"{other}/{current}"] = per_beat
    return out


# --------------------------------------------------------------------------- fields


def field_domain_difference(
    u_other: np.ndarray, u_current: np.ndarray, *, u_ref: float
) -> dict[str, float]:
    """Median and 90th percentile of ``‖u_A − u_cur‖ / u_ref`` per cell.

    Raises:
        ValueError: On mismatched shapes or a last axis other than 3, a non-finite value, or a
            non-positive ``u_ref``.
    """
    a = np.asarray(u_other, dtype=float)
    b = np.asarray(u_current, dtype=float)
    if a.shape != b.shape or a.ndim < 1 or a.shape[-1] != 3:
        raise ValueError(
            f"field shapes {a.shape} and {b.shape} must match and end in 3"
        )
    if not (np.all(np.isfinite(a)) and np.all(np.isfinite(b))):
        raise ValueError("field contains a non-finite value")
    if not u_ref > 0:
        raise ValueError(f"u_ref must be positive (got {u_ref})")
    change = np.linalg.norm(a - b, axis=-1) / u_ref
    return {"median": float(np.median(change)), "p90": float(np.percentile(change, 90))}


def pair_frames(
    steps_other: Sequence[int],
    steps_current: Sequence[int],
    *,
    frequency_fstar: float,
    beats: Sequence[int],
    dt: float = DT,
    frames_per_beat: int = FRAMES_PER_BEAT,
) -> dict[tuple[int, int], tuple[int, int]]:
    """Pair two runs' plotfile steps by ``settling.frame_index`` over ``beats``.

    Raises:
        ValueError: If a frame of a requested beat has no plotfile in either run, naming the
            run side, the beat and the frame.
    """

    def index(steps: Sequence[int]) -> dict[tuple[int, int], int]:
        return {
            frame_index(
                s,
                dt=dt,
                frequency_fstar=frequency_fstar,
                frames_per_beat=frames_per_beat,
            ): s
            for s in steps
        }

    a, b = index(steps_other), index(steps_current)
    out = {}
    for beat in beats:
        for k in range(frames_per_beat):
            for label, side in (("other", a), ("current", b)):
                if (beat, k) not in side:
                    raise ValueError(
                        f"settling_domain_report: the {label} run has no plotfile for beat "
                        f"{beat} frame {k}"
                    )
            out[(beat, k)] = (a[(beat, k)], b[(beat, k)])
    return out


# --------------------------------------------------------------------------- cost

FINE_SECONDS_PER_STEP = (
    2.321  # the fine corpus's step-weighted A40 rate (#192 design Context)
)
CELL_RATIO = 12  # large / current cells
FINE_PLOTFILE_GB = 0.513  # #192 D7
FINE_CHECKPOINT_GB = 2.3  # #192 D7
AVG_PRESSURE_FACTOR = 9 / 8  # one more cell-centred field among eight
FINE_CORPUS_F_STAR = (0.85,) * 9 + (1.0,) * 9 + (1.15,) * 9  # 27 configurations
LARGE_FINE_MEMORY_NOTE = (
    "the fine large domain is 512x256x768 cells (about 100 M); whether it fits on one A40 is "
    "not established"
)


def _current_gpu_hours(n: int) -> float:
    return (
        sum(derive_run_duration(f, n_wingbeats=n)[0] for f in FINE_CORPUS_F_STAR)
        * FINE_SECONDS_PER_STEP
        / 3600.0
    )


def _current_disk_tb(n: int) -> float:
    configs = len(FINE_CORPUS_F_STAR)
    plots = configs * (FRAMES_PER_BEAT * n + 1) * FINE_PLOTFILE_GB * AVG_PRESSURE_FACTOR
    checks = configs * n * FINE_CHECKPOINT_GB
    return (plots + checks) / 1000.0


def cost_projection(n: int | None, *, k: float | None) -> dict:
    """Projected fine-corpus GPU-hours and disk at ``n``, ``n + 1`` and ``n + 2``.

    With ``n = None`` (no regenerate outcome) it projects at 8, 10 and 12. The current domain:
    ``Σ max_step · 2.321 s / 3600`` A40 GPU-h over the 27 configurations. The large domain gives
    two alternatives: times the measured coarse slowdown ``k`` (when measured), and times the
    cell ratio 12. Disk: #192's per-file sizes, plotfiles times 9/8 for ``avg_pressure``, and
    times 12 for the large domain.
    """
    beats = (8, 10, 12) if n is None else (n, n + 1, n + 2)
    rows = {}
    for b in beats:
        gpu = _current_gpu_hours(b)
        disk = _current_disk_tb(b)
        rows[str(b)] = {
            "current_gpu_hours": gpu,
            "large_gpu_hours_times_k": None if k is None else gpu * k,
            "large_gpu_hours_times_cell_ratio": gpu * CELL_RATIO,
            "current_disk_tb": disk,
            "large_disk_tb": disk * CELL_RATIO,
        }
    return {
        "beats": list(beats),
        "n": n,
        "k": k,
        "fine_seconds_per_step": FINE_SECONDS_PER_STEP,
        "cell_ratio": CELL_RATIO,
        "by_beats": rows,
        "memory_note": LARGE_FINE_MEMORY_NOTE,
    }


def measured_k(
    seconds_per_step: Mapping[str, float], entries: Mapping[str, Mapping]
) -> float | None:
    """``k = s_large / s_current``: the mean seconds per step of the long runs in each domain.

    Only long runs count (``kind == "long"``): C1 and the probe are 400 steps, where start-up
    cost inflates the rate.
    """

    def mean(domain: str) -> float | None:
        values = [
            v
            for name, v in seconds_per_step.items()
            if entries.get(name, {}).get("kind") == "long"
            and entries[name].get("grid") == domain
        ]
        return float(np.mean(values)) if values else None

    current, large = mean("current"), mean("large")
    if current is None or large is None:
        return None
    k = large / current
    return k if math.isfinite(k) else None


# --------------------------------------------------------------------------- report

REPORT_SCHEMA_VERSION = 1
NEAR_WING_BEATS = (2, 8, 12)
_SHA = re.compile(r"[0-9a-f]{64}")


class DomainReportError(ValueError):
    """The study cannot be reported (nothing is written)."""


def domain_pairs() -> list[tuple[str, str]]:
    """``(other, current)`` run pairs: ``large_c``/``current_c`` per config, and ``zonly_s55``."""
    pairs = [(f"large_{c}", f"current_{c}") for c in CONFIGS]
    pairs.append((ZONLY_RUN, f"current_{HEADLINE_CONFIG}"))
    return pairs


def _json_safe(value: object) -> object:
    """Replace non-finite floats with ``None`` (written as ``null``), recursively."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def _manifest(study_dir: Path) -> dict:
    return json.loads(
        (study_dir / "settling_manifest.json").read_text(encoding="utf-8")
    )


def _load_record(path: Path) -> dict:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DomainReportError(
            f"{path.parent.name}/{path.name}: cannot be read ({exc})"
        ) from exc
    if not isinstance(record, dict):
        raise DomainReportError(f"{path.parent.name}/{path.name}: not a JSON object")
    return record


def record_problems(study_dir: Path | str) -> list[str]:
    """Re-validate every committed record and probe record against the study's rules.

    Records are copied into ``records/`` and ``probes/`` by hand, so both validators run again
    at report time (#192's ``validate_run_record`` and ``validate_study_record``); the probe
    through the same manifest entry it was recorded against.
    """
    study_dir = Path(study_dir)
    manifest = _manifest(study_dir)
    problems = []
    groups = (
        ("records", [*manifest.get("runs", []), *manifest.get("controls", [])]),
        ("probes", manifest.get("probes", [])),
    )
    for folder, entries in groups:
        for entry in entries:
            path = study_dir / folder / f"{entry['name']}.json"
            if not path.exists():
                continue  # check_study_precedence names a missing record
            try:
                record = _load_record(path)
            except DomainReportError as exc:
                problems.append(str(exc))
                continue
            problems += [
                f"{folder}/{entry['name']}.json: {p}"
                for p in validate_run_record(record, entry)
                + validate_study_record(record, entry, study_dir=study_dir)
            ]
    return problems


def check_inputs(study_dir: Path | str, *, repo_root: Path | str) -> list[str]:
    """Study precedence (``require_complete=True``) and every record re-validated.

    The driver runs this before it reads any plotfile or writes anything.
    """
    precedence = check_study_precedence(
        study_dir, repo_root=repo_root, require_complete=True
    )
    # Record checks read the manifest; when precedence fails (a malformed manifest among the
    # reasons), its named failures are the message.
    return precedence or record_problems(study_dir)


def _sha_problems(values: object, where: str) -> list[str]:
    if not isinstance(values, Mapping) or not values:
        return [f"{where}: no plotfile hashes"]
    return [
        f"{where}[{k}]: not a SHA-256 ({v!r})"
        for k, v in values.items()
        if not (isinstance(v, str) and _SHA.fullmatch(v))
    ]


def _recorded_headers(record: Mapping | None) -> dict[str, str]:
    output = (record or {}).get("field_output") or {}
    headers = output.get("plotfile_header_sha256")
    return dict(headers) if isinstance(headers, Mapping) else {}


def field_section_problems(
    fields: Mapping, entries: Mapping[str, Mapping], records: Mapping[str, Mapping]
) -> list[str]:
    """Field-section problems; fails closed on anything missing or not tied to a record.

    Every long run needs a wake section whose frames are exactly its record's plotfile steps,
    each frame carrying the ``Header`` SHA-256 its record holds for that step, and a boolean
    flag. Every domain pair needs a near-wing section whose hashes on each side are hashes the
    side's record holds for the same steps. A stale or invented section therefore fails.
    """
    problems = []
    wake = fields.get("wake_front")
    near = fields.get("near_wing")
    if not isinstance(wake, Mapping) or not isinstance(near, Mapping):
        return ["reported.wake_front and reported.near_wing must both be present"]
    for name in sorted(set(wake) - set(entries)):
        problems.append(f"reported.wake_front.{name}: not a long run of the manifest")
    for name in entries:
        section = wake.get(name)
        frames = section.get("frames") if isinstance(section, Mapping) else None
        if not frames or not isinstance(frames, list):
            problems.append(f"reported.wake_front.{name}: no frames")
            continue
        recorded = _recorded_headers(records.get(name))
        steps = [str(f.get("step")) if isinstance(f, Mapping) else None for f in frames]
        if steps != sorted(recorded, key=int):
            problems.append(
                f"reported.wake_front.{name}: its frames are not the plotfile steps its "
                "record lists"
            )
        for i, frame in enumerate(frames):
            sha = frame.get("header_sha256") if isinstance(frame, Mapping) else None
            if not (isinstance(sha, str) and _SHA.fullmatch(sha)):
                problems.append(
                    f"reported.wake_front.{name}.frames[{i}]: not a SHA-256 ({sha!r})"
                )
            elif recorded.get(steps[i]) != sha:
                problems.append(
                    f"reported.wake_front.{name}.frames[{i}]: Header hash differs from the "
                    f"record's for step {steps[i]}"
                )
        if not isinstance(section.get("flagged"), bool):
            problems.append(f"reported.wake_front.{name}: flagged is not a boolean")
    for other, current in domain_pairs():
        if other not in entries or current not in entries:
            continue
        where = f"reported.near_wing.{other}/{current}"
        pair = near.get(f"{other}/{current}")
        if not isinstance(pair, Mapping):
            problems.append(f"{where}: missing")
            continue
        for side, run in (
            ("other_header_sha256", other),
            ("current_header_sha256", current),
        ):
            values = pair.get(side)
            found = _sha_problems(values, f"{where}.{side}")
            problems += found
            if found:
                continue
            recorded = _recorded_headers(records.get(run))
            for step, sha in values.items():
                if recorded.get(str(step)) != sha:
                    problems.append(
                        f"{where}.{side}[{step}]: not the Header hash {run}'s record holds"
                    )
    return problems


def build_domain_report(
    study_dir: Path | str,
    *,
    repo_root: Path | str,
    git_commit: str,
    fields: Mapping | None = None,
    committed: Mapping | None = None,
) -> dict:
    """Assemble ``domain_report.json``: #192's report on these runs, the outcome, the reported.

    Args:
        study_dir: ``examples/settling_check_domain``.
        repo_root: The repository root.
        git_commit: The commit the report is computed at.
        fields: Freshly computed field sections (``wake_front``, ``near_wing``), with
            ``--field-root``; otherwise they are carried from ``committed``.
        committed: The committed report, whose field sections are carried byte for byte.

    Raises:
        DomainReportError: On failed precedence or an invalid record (:func:`check_inputs`), or
            a field section that is missing or lacks a hash.
    """
    study_dir, repo_root = Path(study_dir), Path(repo_root)
    problems = check_inputs(study_dir, repo_root=repo_root)
    if problems:
        raise DomainReportError("; ".join(problems))
    manifest = _manifest(study_dir)
    entries = {e["name"]: e for e in manifest["runs"]}
    if fields is None:
        carried = (committed or {}).get("reported") or {}
        fields = {k: carried.get(k) for k in ("wake_front", "near_wing")}
    records = {
        path.stem: _load_record(path)
        for path in sorted((study_dir / "records").glob("*.json"))
    }
    problems = field_section_problems(fields, entries, records)
    if problems:
        raise DomainReportError("; ".join(problems))
    settling = build_settling_report(
        study_dir, repo_root=repo_root, git_commit=git_commit
    )
    outcome = compute_outcome(study_dir, settling_report=settling, precedence=[])
    datasets = load_datasets(study_dir, entries)
    flags = {
        name: bool(section["flagged"])
        for name, section in fields["wake_front"].items()
        if entries.get(name, {}).get("grid") in ("large", "zonly")
    }
    seconds = {
        name: float(r["seconds_per_step"])
        for name, r in records.items()
        if isinstance(r.get("seconds_per_step"), (int, float))
    }
    runs = settling.get("runs", {})
    return _json_safe(
        {
            "schema_version": REPORT_SCHEMA_VERSION,
            "git_commit": git_commit,
            "status": settling["status"],
            "settling": {
                **settling,
                "label": "#192's constants, pre-registration and rule",
                "decision_label": "#192's rule applied to these runs",
            },
            "study_preregistration_sha256": hashlib.sha256(
                (repo_root / STUDY_PREREGISTRATION).read_bytes()
            ).hexdigest(),
            "study_constants": study_constants(),
            "precedence": [],
            "outcome": outcome,
            "d12": outcome["d12"],
            "wake_flags": flags,
            "reported": {
                "part_of_outcome": False,
                "mean_cf_z": {n: r.get("mean_cf_z") for n, r in runs.items()},
                "mean_cf_z_drift": {
                    n: r.get("mean_cf_z_drift") for n, r in runs.items()
                },
                "force_differences": force_differences(datasets, entries),
                "seconds_per_step": seconds,
                "projection": cost_projection(
                    outcome.get("n"), k=measured_k(seconds, entries)
                ),
                "n_wingbeats": N_WINGBEATS,
                "wake_front": fields["wake_front"],
                "near_wing": fields["near_wing"],
            },
        }
    )


def _plotfiles(run_dir: Path) -> dict[int, Path]:
    plots = dict(sorted(scan_plotfiles(run_dir).items()))
    if not plots:
        raise DomainReportError(f"no plotfiles in {run_dir}")
    return plots


def _tie_to_record(
    name: str, plots: Mapping[int, Path], record: Mapping | None
) -> None:
    """Refuse plotfiles that are not the ones the run's record hashed (step set and hashes)."""
    if record is None:
        raise DomainReportError(
            f"{name}: no committed record to check its plotfiles against"
        )
    output = record.get("field_output") or {}
    for key, rel in (
        ("plotfile_header_sha256", "Header"),
        ("plotfile_cell_h_sha256", CELL_H),
    ):
        recorded = output.get(key) or {}
        if set(recorded) != {str(s) for s in plots}:
            raise DomainReportError(
                f"{name}: the plotfiles under --field-root are not the steps its record lists"
            )
        for step, path in plots.items():
            if (
                hashlib.sha256((path / rel).read_bytes()).hexdigest()
                != recorded[str(step)]
            ):
                raise DomainReportError(
                    f"{name}: plotfile step {step} {rel} differs from its record"
                )


def compute_field_sections(
    study_dir: Path | str, field_root: Path | str, *, reader: Callable | None = None
) -> dict:
    """The wake front of every long run and the near-wing difference of every domain pair.

    Reads ``<field_root>/<domain>/<config>/plt*`` (the raw runs on ``Z:``, read-only), after
    checking that each run's plotfiles are the ones its committed record hashed.
    """
    if reader is None:
        from mosquito_cfd.field_surrogate.snapshot import read_field_snapshot as reader
    study_dir, field_root = Path(study_dir), Path(field_root)
    manifest = _manifest(study_dir)
    entries = {e["name"]: e for e in manifest["runs"]}
    sweeps = {}
    for domain in sorted({e["grid"] for e in entries.values()}):
        sweep = json.loads(
            (study_dir / domain / "sweep_manifest.json").read_text(encoding="utf-8")
        )
        sweeps.update({(domain, c["name"]): c for c in sweep["configs"]})
    records = {
        path.stem: _load_record(path)
        for path in sorted((study_dir / "records").glob("*.json"))
    }
    plots = {}
    for name, entry in entries.items():
        plots[name] = _plotfiles(field_root / entry["grid"] / entry["config"])
        _tie_to_record(name, plots[name], records.get(name))
    wake = {}
    for name, entry in entries.items():
        f_star = float(sweeps[(entry["grid"], entry["config"])]["frequency_fstar"])
        frames = wake_flux_series(
            plots[name],
            hinge=entry["domain"]["hinge"],
            domain_hi=entry["domain"]["prob_hi"],
            depths=WAKE_DEPTHS,
            reader=reader,
        )
        times = [f["time"] for f in frames]
        arrivals = {}
        for key in ("q_foot", "q_plane"):
            depths = [float(d) for d in frames[0][key]]
            series = {d: [f[key][repr(d)] for f in frames] for d in depths}
            arrivals[key] = wake_arrival(times, series, frequency_fstar=f_star)
        wake[name] = {
            "frames": frames,
            "arrivals": {
                k: {repr(d): v for d, v in a.items()} for k, a in arrivals.items()
            },
            "flagged": wake_flagged(arrivals, n_wingbeats=N_WINGBEATS),
        }
    near = {}
    lo, hi = (np.asarray(v, dtype=float) for v in NEAR_WING_BOX)
    for other, current in domain_pairs():
        if other not in entries or current not in entries:
            continue
        config = sweeps[(entries[current]["grid"], entries[current]["config"])]
        f_star = float(config["frequency_fstar"])
        u_ref = compute_force_reference(
            f_star, float(config["stroke_amp_deg"]), R_GYRATION, SPAN, CHORD
        ).u_ref
        shift = np.asarray(entries[other]["domain"]["offset_cells"], dtype=float) * DX
        paired = pair_frames(
            list(plots[other]),
            list(plots[current]),
            frequency_fstar=f_star,
            beats=NEAR_WING_BEATS,
        )
        beats: dict[str, dict[str, list[float]]] = {}
        for (beat, _k), (step_o, step_c) in sorted(paired.items()):
            stats = field_domain_difference(
                _velocity(reader, plots[other][step_o], lo + shift, hi + shift),
                _velocity(reader, plots[current][step_c], lo, hi),
                u_ref=u_ref,
            )
            row = beats.setdefault(str(beat), {"median": [], "p90": []})
            row["median"].append(stats["median"])
            row["p90"].append(stats["p90"])
        near[f"{other}/{current}"] = {
            "beats": beats,
            "other_header_sha256": {
                str(s): _header_sha(plots[other][s]) for s, _ in sorted(paired.values())
            },
            "current_header_sha256": {
                str(s): _header_sha(plots[current][s])
                for _, s in sorted(paired.values())
            },
        }
    return {"wake_front": wake, "near_wing": near}


def _velocity(
    reader: Callable, path: Path, lo: np.ndarray, hi: np.ndarray
) -> np.ndarray:
    snap = reader(path, lo=tuple(lo), hi=tuple(hi), fields=("u", "v", "w"))
    return np.stack([snap.arrays[k] for k in ("u", "v", "w")], axis=-1)
