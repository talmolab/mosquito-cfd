"""Post-run acceptance gate for a force-surrogate corpus (design.md D6).

Runs **after** ``generate_run_metadata.py`` and **before** ``extract_forces.py``, so a
defective run (#92's CFL truncation, #94's duplicate rows) can never reach a committed
``dataset.parquet``. Recomputes its row-count and physical-invariant checks directly from the raw
force CSVs via :func:`mosquito_cfd.force_surrogate.dataset.build_dataset` -- the same code path
that will build the real dataset -- rather than trusting every value the metadata it is gating
already claims (a metadata-generation bug cannot certify its own corpus).

The only value taken on trust from ``run_metadata_<config>.json`` is
``interior_dt_below_nominal``, which cannot be recomputed offline without the run's ``run.log``
(not committed); everything else here is independently derived from the manifest and the raw
CSVs. The same file's ``deck_sha256`` is used as a *reference*, not trusted: ``build_dataset``
checks each committed deck against it, so a deck edited after its run fails the gate.
"""

from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from mosquito_cfd._manifest import load_manifest_configs
from mosquito_cfd.force_surrogate.corpus_guards import (
    SYMMETRY_RATIO_TOLERANCE,
    settled_beat_symmetry_ratios,
)
from mosquito_cfd.force_surrogate.dataset import ConfigExtractionError, build_dataset
from mosquito_cfd.force_surrogate.sidecar import load_json_clear_error


@dataclass(frozen=True)
class GateResult:
    """The acceptance gate's verdict."""

    passed: bool
    failures: tuple[str, ...] = field(default_factory=tuple)


def run_acceptance_gate(
    *,
    manifest_path: Path | str,
    csv_paths: dict[str, Path],
    run_metadata_paths: dict[str, Path],
    provenance_path: Path | str,
) -> GateResult:
    """Gate a corpus before its `dataset.parquet` is built.

    Args:
        manifest_path: Path to the corpus's `sweep_manifest.json`.
        csv_paths: Mapping of config name to its raw force CSV (mirrors `build_dataset`'s own
            interface -- the gate reuses the real extractor, not a reimplementation).
        run_metadata_paths: Mapping of config name to its `run_metadata_<config>.json`.
        provenance_path: Path to the corpus's `sweep_provenance.json`.

    Returns:
        A :class:`GateResult`. `passed` is `False` if any configuration is CFL-limited, has a
        row count disagreeing with the manifest, has non-monotonic time, fails the normalized
        symmetry check, or if no completed (non-partial) CC-F1 result is recorded when the
        corpus is field-capture-enabled. An extraction rejection of a config's own inputs
        (:class:`~mosquito_cfd.force_surrogate.dataset.ConfigExtractionError`) is returned as
        a single failure, since no other check can run without the frame.

    Raises:
        ValueError: Naming the path, if the manifest or the provenance file is not valid UTF-8,
            not valid JSON or not a JSON object (a malformed manifest config list too, through
            ``load_manifest_configs``), or if a run_metadata file is not valid JSON (malformed,
            nested beyond the recursion limit, or an integer beyond Python's digit limit;
            raised by ``build_dataset``). A run_metadata file that is not UTF-8 or not a JSON
            object is a ``ConfigExtractionError``, returned as a failure, not raised. Errors
            opening a path are not wrapped.
    """
    manifest_path = Path(manifest_path)
    configs = load_manifest_configs(manifest_path)
    failures: list[str] = []

    try:
        df, dropped, _ = build_dataset(
            manifest_path,
            csv_paths,
            allow_missing=True,
            run_metadata_paths=run_metadata_paths,
        )
    except ConfigExtractionError as exc:
        # The extractor rejected a config's own inputs (causes: ConfigExtractionError's
        # docstring). Nothing downstream can be evaluated without the frame, so report it as
        # the gate's verdict instead of converting an enumerating gate into a traceback.
        # Malformed-file errors (plain ValueError) still propagate, as they always have.
        # Stopping at the first such config rather than enumerating them all is #119.
        return GateResult(passed=False, failures=(f"dataset extraction failed: {exc}",))
    for name in dropped:
        failures.append(f"{name}: no force CSV found (dropped from the corpus)")

    counts = df["config_name"].value_counts()
    for config in configs:
        name = config["name"]
        if name in dropped:
            continue
        actual_rows = int(counts.get(name, 0))
        if actual_rows != config["max_step"]:
            failures.append(
                f"{name}: recomputed row count {actual_rows} != manifest max_step "
                f"{config['max_step']}"
            )

        metadata_path = run_metadata_paths.get(name)
        if metadata_path is None or not Path(metadata_path).exists():
            failures.append(f"{name}: no run_metadata file found")
            continue
        # build_dataset already parsed this file (deck-hash reconciliation) and rejected any
        # content failure, so this read's object check is defence in depth only.
        run_metadata = load_json_clear_error(
            Path(metadata_path), label="run_metadata file"
        )
        if run_metadata.get("interior_dt_below_nominal"):
            realized = run_metadata.get("realized_dt", {})
            failures.append(
                f"{name}: interior_dt_below_nominal=True (CFL-limited; observed min dt "
                f"{realized.get('min', 'unknown')})"
            )

    for name, group in df.groupby("config_name"):
        times = group.sort_index()["time"].to_numpy()
        if len(times) > 1 and not (times[1:] > times[:-1]).all():
            failures.append(f"{name}: time is not strictly increasing")

    ratios = settled_beat_symmetry_ratios(df)
    for config in configs:
        name = config["name"]
        if name in dropped:
            continue
        if name not in ratios:
            failures.append(
                f"{name}: no settled-beat (wingbeat >= 1) rows found; cannot evaluate the "
                "symmetry invariant -- likely severely truncated"
            )
            continue
        ratio = ratios[name]
        if ratio > SYMMETRY_RATIO_TOLERANCE:
            failures.append(
                f"{name}: normalized symmetry ratio {ratio:.4f} exceeds tolerance "
                f"{SYMMETRY_RATIO_TOLERANCE} (likely truncated)"
            )

    provenance_path = Path(provenance_path)
    provenance = (
        load_json_clear_error(provenance_path, label="sweep provenance")
        if provenance_path.exists()
        else {}
    )
    cluster_run = provenance.get("cluster_run", {})
    # `sweep.py` writes a `field_capture` dict whenever `plot_int != -1 OR init_iter is not
    # None` -- including when only `init_iter` is set and `plot_int` is left at its -1 default,
    # in which case no plotfiles are ever produced (per the dict's own recorded rationale). A
    # bare truthiness check on the dict would then require a CC-F1 result that corpus can never
    # have; check the field that actually indicates plotfile output.
    is_field_capture = (provenance.get("field_capture") or {}).get("plot_int", -1) > 0
    if is_field_capture:
        cc_f1 = cluster_run.get("cc_f1")
        if cc_f1 is None:
            failures.append(
                "field-capture corpus has no recorded CC-F1 result in "
                "sweep_provenance.cluster_run.cc_f1 (required check has no recorded outcome)"
            )
        elif cc_f1.get("partial"):
            failures.append(
                "sweep_provenance.cluster_run.cc_f1 is a partial mid-sweep result; it does not "
                "satisfy the post-run acceptance gate"
            )
        elif cc_f1.get("verdict") != "pass":
            failures.append(
                f"sweep_provenance.cluster_run.cc_f1 did not pass (verdict={cc_f1.get('verdict')!r})"
            )

    return GateResult(passed=not failures, failures=tuple(failures))


def record_check_result(
    provenance_path: Path | str, check_name: str, **fields: object
) -> None:
    """Persist a mandatory pre-flight/mid-sweep check's outcome into `sweep_provenance.json`'s `cluster_run` block.

    An unrecorded check is indistinguishable from one that was never run (design D6); this is
    the single write path every such check should use.

    Args:
        provenance_path: Path to the corpus's `sweep_provenance.json`.
        check_name: The check's name (e.g. `"cc_f1"`), used as the key under `cluster_run`.
        **fields: The check's result fields (e.g. `plotfile`, `x_velocity_min`,
            `x_velocity_max`, `verdict`, `partial`).
    """
    provenance_path = Path(provenance_path)
    provenance = (
        load_json_clear_error(provenance_path, label="sweep provenance")
        if provenance_path.exists()
        else {}
    )
    cluster_run = provenance.setdefault("cluster_run", {})
    cluster_run[check_name] = fields
    payload = (
        json.dumps(provenance, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    provenance_path.parent.mkdir(parents=True, exist_ok=True)
    # Stage beside the destination so replacement stays on the same filesystem.
    staged = provenance_path.with_name(f".{uuid4().hex}.tmp")
    handle = staged.open("xb")
    try:
        with handle:
            if provenance_path.exists():
                staged.chmod(stat.S_IMODE(provenance_path.stat().st_mode))
            handle.write(payload)
        os.replace(staged, provenance_path)
    finally:
        staged.unlink(missing_ok=True)
