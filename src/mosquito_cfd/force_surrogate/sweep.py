"""Kinematic sweep generator for the force surrogate (Track B, PR2).

Produces a reproducible corpus of IAMReX input decks over the preliminary 3-parameter
kinematic grid (stroke half-amplitude x dimensionless frequency x pitch half-amplitude),
reusing a snapshot of the validated deck (``examples/prelim_sweep/base_inputs.3d.validation``)
as the base.
NB Tier T2a re-oriented the live ``examples/flapping_wing/inputs.3d.validation`` to the van Veen
convention; the corpus templates off a decoupled snapshot rather than the live deck so routine
convention edits don't force a corpus regeneration (CC-V6). That decoupling itself let a
geometry defect slip through once (the snapshot's hinge was correct only under the pre-refactor
convention, once wing.vertex moved to the new one) -- fixed by ``fix-force-surrogate-sweep-hinge``,
which corrected the hinge and regenerated the corpus as a documented, one-time exception; the
snapshot remains decoupled from the live deck's future edits. Pure and cluster-free: no RunAI,
GPU, or plotfiles (roadmap CC-2, CC-6).

Design decisions are documented in the OpenSpec change ``add-force-surrogate-sweep-config``
(``design.md`` D1-D9). Key points:

- **CC-7 (D1):** the dimensionless viscosity ``nu_star`` is held FIXED across one sweep, at the caller's value
  (default: the validated 0.115); Reynolds number therefore varies across the sweep as a
  deterministic function of stroke and frequency, and is recorded per config. Since
  ``add-mosquito-reference-point``, ``generate_sweep`` writes that ``nu_star`` into every deck as
  ``ns.vel_visc_coef``, so the manifest records the value the solver reads; at the default the
  committed base decks render byte-unchanged (they hold ``0.115``).
- **Reynolds arm (D2):** :func:`compute_reynolds` uses the midspan arm ``R_MID = 1.5``, NOT the
  force-normalization arm ``R_GYRATION`` (the van Veen radius of gyration) used by
  :func:`compute_force_reference`.
- **Run duration (D3):** each config is scaled to cover ``N_WINGBEATS`` whole wingbeats.
- **Force-only by default (D6), field-capture opt-in:** ``amr.plot_int`` defaults to -1 and
  ``ns.init_iter`` defaults to pass-through, so every existing caller is byte-for-byte unaffected;
  both are overridable via explicit ``plot_int``/``init_iter`` parameters for corpora that
  intentionally enable field-capture plotfile output (``add-fine-corpus-field-capture``). Only the
  swept/derived keys, these two optional overrides, the optional ``ns.cfl`` override and
  ``ns.vel_visc_coef`` (always written by ``generate_sweep``, unchanged at the default ν*) ever
  change.
- **Reproducibility (D5-D7):** ``generate_sweep`` writes a deterministic ``sweep_manifest.json``
  (byte-reproducible), a ``sweep_manifest.units.json``, and a separate ``sweep_provenance.json``
  (git/timestamp/base-hash, kept out of the manifest so the git SHA cannot defeat byte-identity).
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import numbers
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from mosquito_cfd.benchmarks.metadata import get_git_info, hash_file
from mosquito_cfd.force_surrogate.constants import (
    DT,
    HOLDOUT_SEED,
    N_HOLDOUT,
    N_WINGBEATS,
    PRELIM_GRID_FREQUENCY_FSTAR,
    PRELIM_GRID_PITCH_AMP_DEG,
    PRELIM_GRID_STROKE_AMP_DEG,
    R_MID,
    VALIDATED_NU_STAR,
)
from mosquito_cfd.force_surrogate.sidecar import write_units_sidecar

# The exact schema of a sweep config (matches tests/fixtures/micro_sweep.json).
_CONFIG_KEYS = frozenset({"stroke_amp_deg", "frequency_fstar", "pitch_amp_deg"})

# Units of the measured manifest columns (validated against UNITS_VOCABULARY on write).
_MANIFEST_UNITS = {
    "stroke_amp_deg": "deg",
    "pitch_amp_deg": "deg",
    "frequency_fstar": "dimensionless (f*)",
    "nu_star": "dimensionless",
    "reynolds": "dimensionless",
    "stop_time": "dimensionless",
}


def build_kinematic_grid(
    stroke_amp_deg: Sequence[float] = PRELIM_GRID_STROKE_AMP_DEG,
    frequency_fstar: Sequence[float] = PRELIM_GRID_FREQUENCY_FSTAR,
    pitch_amp_deg: Sequence[float] = PRELIM_GRID_PITCH_AMP_DEG,
) -> list[dict[str, float]]:
    """Build the kinematic sweep grid as a pure function of its level inputs.

    Configs are emitted in ``itertools.product(stroke, freq, pitch)`` C-order (stroke
    outermost, pitch innermost) so the order is canonical and reproducible.

    Args:
        stroke_amp_deg: Stroke half-amplitude levels [deg]. Defaults to the preliminary-grid levels.
        frequency_fstar: Dimensionless frequency levels (f*). Defaults to the preliminary-grid levels.
        pitch_amp_deg: Pitch half-amplitude levels [deg]. Defaults to the preliminary-grid levels.

    Returns:
        One dict per grid point with keys ``stroke_amp_deg``, ``frequency_fstar``,
        ``pitch_amp_deg`` (the schema of ``tests/fixtures/micro_sweep.json``).
    """
    return [
        {
            "stroke_amp_deg": float(stroke),
            "frequency_fstar": float(freq),
            "pitch_amp_deg": float(pitch),
        }
        for stroke, freq, pitch in itertools.product(
            stroke_amp_deg, frequency_fstar, pitch_amp_deg
        )
    ]


def compute_reynolds(
    stroke_amp_deg: float,
    frequency_fstar: float,
    nu_star: float,
    r_mid: float = R_MID,
) -> float:
    """Reynolds number from kinematics, using the midspan arm.

    ``Re = 2*pi * f* * radians(stroke_amp_deg) * r_mid / nu_star``. The midspan arm
    ``r_mid = R_MID = 1.5`` is the viscous-scaling arm — NOT the force-normalization arm
    ``R_GYRATION`` (constants.py warns against conflating them). Reproduces Re ~ 100 at the
    validated phi_0=70 deg, f*=1.0, nu*=0.115 point.

    Args:
        stroke_amp_deg: Stroke half-amplitude [deg].
        frequency_fstar: Dimensionless flap frequency (f*).
        nu_star: Dimensionless viscosity (``ns.vel_visc_coef``). Must be positive.
        r_mid: Midspan arm [dimensionless]. Defaults to :data:`R_MID`.

    Returns:
        The dimensionless Reynolds number.

    Raises:
        ValueError: If ``nu_star <= 0`` (degenerate/non-physical viscosity).
    """
    if nu_star <= 0:
        raise ValueError(
            f"nu_star must be positive to form a Reynolds number (got {nu_star})"
        )
    u_tip_mid = 2.0 * math.pi * frequency_fstar * math.radians(stroke_amp_deg) * r_mid
    return u_tip_mid / nu_star


def derive_run_duration(
    frequency_fstar: float,
    n_wingbeats: int = N_WINGBEATS,
    dt: float = DT,
) -> tuple[int, float]:
    """Run duration scaled to cover whole wingbeats at a fixed timestep.

    ``stop_time = n_wingbeats / f*``; ``max_step = round(stop_time / dt)``. ``dt`` is held at
    the validated value, so even low-frequency configs (where a fixed ``stop_time`` would cover
    less than one beat) capture whole periodic cycles.

    Args:
        frequency_fstar: Dimensionless flap frequency (f*). Must be positive.
        n_wingbeats: Number of complete wingbeats to cover. Defaults to :data:`N_WINGBEATS`.
        dt: Fixed timestep [dimensionless time]. Defaults to :data:`DT`.

    Returns:
        ``(max_step, stop_time)``.

    Raises:
        ValueError: If ``frequency_fstar <= 0``.
    """
    if frequency_fstar <= 0:
        raise ValueError(f"frequency_fstar must be positive (got {frequency_fstar})")
    stop_time = n_wingbeats / frequency_fstar
    max_step = round(stop_time / dt)
    return max_step, stop_time


def _is_corner(config: dict[str, float], extremes: dict[str, set[float]]) -> bool:
    """True if every parameter of ``config`` sits at an extreme level of the grid."""
    return all(config[key] in extremes[key] for key in _CONFIG_KEYS)


def select_holdout(
    configs: Sequence[dict[str, float]],
    n_holdout: int = N_HOLDOUT,
    seed: int = HOLDOUT_SEED,
) -> list[int]:
    """Select held-out config indices, seeded and drawn from grid non-corners (CC-4).

    A corner has all three parameters at an extreme level; held-out points are chosen only
    from non-corners so the eventual evidence figure measures interpolation, not extrapolation.
    The eligible indices are assembled into a **sorted** list before sampling (never a
    hash-ordered set), so the result is reproducible independent of ``PYTHONHASHSEED``.

    Args:
        configs: The sweep configs.
        n_holdout: Number of configs to hold out. Defaults to :data:`N_HOLDOUT`.
        seed: Seed for ``numpy.random.default_rng``. Defaults to :data:`HOLDOUT_SEED`.

    Returns:
        A sorted list of held-out indices (empty if ``n_holdout == 0``).

    Raises:
        ValueError: If ``n_holdout`` exceeds the number of non-corner eligible configs.
    """
    if n_holdout == 0:
        return []
    if not configs:
        raise ValueError("cannot select a holdout from an empty config list")
    extremes = {
        key: {min(values), max(values)}
        for key in _CONFIG_KEYS
        for values in ({c[key] for c in configs},)
    }
    eligible = sorted(
        i for i, config in enumerate(configs) if not _is_corner(config, extremes)
    )
    if n_holdout > len(eligible):
        raise ValueError(
            f"n_holdout={n_holdout} exceeds the {len(eligible)} non-corner eligible "
            "config(s); reduce n_holdout or widen the grid"
        )
    rng = np.random.default_rng(seed)
    chosen = rng.choice(eligible, size=n_holdout, replace=False)
    return sorted(int(i) for i in chosen)


def render_inputs(
    base_text: str,
    *,
    stroke_amp_deg: float,
    frequency_fstar: float,
    pitch_amp_deg: float,
    max_step: int,
    stop_time: float,
    plot_int: int = -1,
    init_iter: int | None = None,
    cfl: float | None = None,
    nu_star: float | None = None,
) -> str:
    """Rewrite the swept/derived keys (and any supplied overrides) of a deck, keeping the rest.

    Each targeted key is matched on its **full name** (not a prefix), so the prefix-sibling
    ``particle_inputs.kinematics_deviation_amp`` is left untouched. Comments, blank lines,
    ordering, alignment, and unrelated keys pass through unchanged. Output is LF-only with
    deterministic float formatting (shortest round-trippable ``str``) so regeneration is
    byte-identical across platforms.

    Args:
        base_text: The base inputs deck text.
        stroke_amp_deg: Stroke half-amplitude [deg].
        frequency_fstar: Dimensionless flap frequency (f*).
        pitch_amp_deg: Pitch half-amplitude [deg].
        max_step: Maximum step count.
        stop_time: Stop time [dimensionless].
        plot_int: Plotfile interval; defaults to -1 (force-only). Pass a positive interval to
            enable field-capture output.
        init_iter: Initial-iteration count for ``ns.init_iter``. Defaults to ``None``, meaning
            pass-through -- the base deck's own value is left untouched. Set to ``2`` for any
            field-capture deck (CC-F1): with ``init_iter=0``, IAMReX never persists the velocity
            field to the plotfile.
        cfl: Override for ``ns.cfl``. Defaults to ``None``, meaning pass-through -- the base
            deck's own value is left untouched, with exactly the same optional,
            pass-through-by-default semantics as ``init_iter``. Raise ``ns.cfl`` above the
            base deck's value when the validated fixed timestep would otherwise be CFL-limited
            at a finer grid resolution (issue #92): ``ns.fixed_dt`` is a ceiling, not an
            enforced value -- ``ns.cfl`` is an independent limiter that can reduce the realized
            timestep below it.
        nu_star: Override for ``ns.vel_visc_coef``, the dimensionless viscosity (the solver's
            dynamic viscosity, equal to ν* because the decks set ``ns.fluid_rho = 1``).
            Defaults to ``None``, meaning pass-through, with the same semantics as ``cfl``.
            Like the other overrides it is coerced with ``float()`` and not bounds-checked
            here; :func:`generate_sweep` validates it and always supplies it, so a generated
            deck holds the ν* its manifest records.

    Returns:
        The rewritten deck text (LF-terminated).

    Raises:
        ValueError: If any targeted key is absent from ``base_text`` (``ns.init_iter``,
            ``ns.cfl`` and ``ns.vel_visc_coef`` are only required when their respective
            override is not ``None``).
    """
    replacements = {
        "particle_inputs.kinematics_stroke_amp": str(float(stroke_amp_deg)),
        "particle_inputs.kinematics_frequency": str(float(frequency_fstar)),
        "particle_inputs.kinematics_pitch_amp": str(float(pitch_amp_deg)),
        "max_step": str(int(max_step)),
        "stop_time": str(float(stop_time)),
        "amr.plot_int": str(int(plot_int)),
    }
    if init_iter is not None:
        replacements["ns.init_iter"] = str(int(init_iter))
    if cfl is not None:
        replacements["ns.cfl"] = str(float(cfl))
    if nu_star is not None:
        replacements["ns.vel_visc_coef"] = str(float(nu_star))
    remaining = set(replacements)
    out_lines: list[str] = []
    for line in base_text.splitlines():
        # Match the full key left of '='. Only the value token is rewritten; the leading
        # whitespace and everything after the value (trailing spaces + any inline comment)
        # are preserved exactly, so alignment and comments survive byte-for-byte. A comment
        # line like "# nu = 0.1" has a non-key before '=' and is passed through unchanged.
        if "=" in line:
            before, after = line.split("=", 1)
            key = before.strip()
            if key in replacements:
                if key not in remaining:
                    raise ValueError(
                        f"base inputs has a duplicate targeted key: {key!r}"
                    )
                leading_ws = after[: len(after) - len(after.lstrip())]
                tail = after[len(leading_ws) :]
                token_end = 0
                while token_end < len(tail) and not tail[token_end].isspace():
                    token_end += 1
                rest = tail[
                    token_end:
                ]  # trailing whitespace + inline comment, verbatim
                out_lines.append(f"{before}={leading_ws}{replacements[key]}{rest}")
                remaining.discard(key)
                continue
        out_lines.append(line)
    if remaining:
        raise ValueError(
            "base inputs is missing targeted key(s): " + ", ".join(sorted(remaining))
        )
    return "\n".join(out_lines) + "\n"


def _check_deck_safety(deck_text: str, *, max_step: int, name: str) -> None:
    """Guard against two silent landmines that invalidate a sweep's sizing (design D1).

    ``ns.prescribed_vel != 0`` disables the CFL limiter entirely: it routes through a branch in
    IAMReX's diffused-IB advance (``NavierStokes.cpp``) that overrides ``predict_velocity``'s
    return with the unlimited ``dt``, so a deck with it set would silently ignore the ``ns.cfl``
    sizing this sweep depends on. ``ns.num_steps`` below ``max_step`` silently lowers the
    effective step cap regardless of what ``max_step`` itself says (``main.cpp``:
    ``max_step = min(max_step, num_steps + levelSteps(0))``). Neither key is present in any real
    deck today; this only fires if one is explicitly (and unsafely) set.

    Args:
        deck_text: The rendered deck text to check.
        max_step: The config's derived step cap.
        name: The config's name (for the error message).

    Raises:
        ValueError: If either landmine is present with an unsafe value.
    """
    kv: dict[str, str] = {}
    for raw in deck_text.splitlines():
        line = raw.split("#", 1)[0]
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key:
            kv[key] = value.strip()

    prescribed_vel = kv.get("ns.prescribed_vel")
    if prescribed_vel is not None and float(prescribed_vel) != 0:
        raise ValueError(
            f"config {name!r}: ns.prescribed_vel={prescribed_vel} disables the CFL limiter "
            "entirely (routes through NavierStokes.cpp's prescribed_vel branch, overriding "
            "predict_velocity's return), invalidating the ns.cfl sizing this sweep depends on"
        )
    # IAMReX's own default/disabled sentinel is num_steps=-1 (main.cpp: `num_steps = -1`), and
    # the override only applies `if (num_steps > 0)` -- a non-positive value never lowers the
    # step cap and is not the landmine this lint exists to catch.
    num_steps = kv.get("ns.num_steps")
    if (
        num_steps is not None
        and float(num_steps) > 0
        and int(float(num_steps)) < max_step
    ):
        raise ValueError(
            f"config {name!r}: ns.num_steps={num_steps} is below max_step={max_step}; it "
            "silently lowers the effective step cap regardless of max_step (main.cpp)"
        )


def _validate_configs(configs: Sequence[dict[str, float]]) -> None:
    """Validate a config list before any file is written (atomicity)."""
    if not configs:
        raise ValueError("config list is empty; nothing to generate")
    for i, config in enumerate(configs):
        if not isinstance(config, dict):
            raise ValueError(f"config {i} is not a mapping: {config!r}")
        keys = set(config)
        if keys != set(_CONFIG_KEYS):
            missing = sorted(_CONFIG_KEYS - keys)
            unknown = sorted(keys - _CONFIG_KEYS)
            raise ValueError(
                f"config {i} has invalid keys (missing={missing}, unknown={unknown}); "
                f"expected exactly {sorted(_CONFIG_KEYS)}"
            )


def _config_name(config: dict[str, float]) -> str:
    """Canonical, sort-stable name: ``s{phi}_f{f*x100:03d}_p{alpha}``."""
    return (
        f"s{int(config['stroke_amp_deg'])}"
        f"_f{round(config['frequency_fstar'] * 100):03d}"
        f"_p{int(config['pitch_amp_deg'])}"
    )


def _json_text(data: Any) -> str:
    """Serialise JSON deterministically: sorted keys, indent=2, trailing newline.

    Kept separate from the write so a value json cannot serialise raises before any file is
    touched, instead of leaving a file emptied mid-stream.
    """
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def _write_bytes(path: Path, data: bytes) -> None:
    """Write already-encoded bytes (UTF-8, LF), so nothing can fail mid-write but the disk."""
    with open(path, "wb") as handle:
        handle.write(data)


def _git_commit() -> str | None:
    """Return the current git commit SHA, or the error string / None if unavailable."""
    info = get_git_info()
    return info.get("commit", info.get("error"))


def iso8601_timestamp(value: str) -> str:
    """Validate ``value`` parses as ISO-8601; return it verbatim (never reformatted).

    Shared by every ``generate_sweep()``/``generate_full_corpus()`` CLI driver's ``--timestamp``
    argument (``type=iso8601_timestamp``) so a real regeneration must supply a fresh,
    caller-chosen value -- without this, an empty string or garbage value would still be silently
    accepted and baked into ``sweep_provenance.json`` unvalidated (fix-force-surrogate-sweep-hinge).

    Args:
        value: The raw ``--timestamp`` string from argparse.

    Returns:
        ``value`` unchanged.

    Raises:
        argparse.ArgumentTypeError: If ``value`` does not parse as ISO-8601.
    """
    try:
        datetime.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"{value!r} is not a valid ISO-8601 timestamp: {exc}"
        ) from exc
    return value


def generate_sweep(
    base_inputs_path: Path | str,
    output_dir: Path | str,
    *,
    timestamp: str,
    configs: Sequence[dict[str, float]] | None = None,
    n_wingbeats: int = N_WINGBEATS,
    nu_star: float = VALIDATED_NU_STAR,
    n_holdout: int = N_HOLDOUT,
    seed: int = HOLDOUT_SEED,
    dt: float = DT,
    r_mid: float = R_MID,
    plot_int: int = -1,
    init_iter: int | None = None,
    cfl: float | None = None,
) -> dict[str, Any]:
    """Generate the sweep corpus: one input deck per config plus manifest sidecars.

    Writes ``inputs/inputs.3d.<name>`` per config, a deterministic ``sweep_manifest.json``,
    a ``sweep_manifest.units.json``, and a separate ``sweep_provenance.json`` (git/timestamp/
    base-hash — kept out of the manifest so the non-reproducible git SHA cannot defeat the
    byte-identity guarantee; see design D5). Configs are validated before anything is written.

    Args:
        base_inputs_path: The validated base inputs deck to template.
        output_dir: Directory to write the corpus into (``inputs/`` is created under it).
        timestamp: Caller-supplied ISO-8601 timestamp recorded in the provenance sidecar
            (so artifacts are not stamped with runtime wall-clock; reproducible).
        configs: Configs to generate. Defaults to :func:`build_kinematic_grid`.
        n_wingbeats: Whole wingbeats each config covers. Defaults to :data:`N_WINGBEATS`.
        nu_star: Fixed dimensionless viscosity (CC-7), written into every deck as
            ``ns.vel_visc_coef`` (with ``ns.fluid_rho = 1`` in the base) and recorded in the
            manifest. Must be a real number (not ``bool``), finite and positive; it is coerced
            to ``float`` once, so the manifest records exactly the deck's value. Defaults to
            :data:`VALIDATED_NU_STAR`, at which the committed base decks render byte-unchanged
            (they hold ``0.115``).
        n_holdout: Number of held-out configs. Defaults to :data:`N_HOLDOUT`.
        seed: Holdout selection seed. Defaults to :data:`HOLDOUT_SEED`.
        dt: Fixed timestep. Defaults to :data:`DT`.
        r_mid: Midspan arm for Reynolds. Defaults to :data:`R_MID`.
        plot_int: Plotfile interval threaded to every config's deck and manifest record.
            Defaults to -1 (force-only); every existing caller that doesn't pass this is
            byte-for-byte unaffected.
        init_iter: ``ns.init_iter`` override threaded to every config's deck. Defaults to
            ``None`` (pass-through from the base deck, recorded in no manifest field). When
            supplied, also recorded per-config in the manifest.
        cfl: ``ns.cfl`` override threaded to every config's deck. Defaults to ``None``
            (pass-through, recorded in no manifest field), with exactly the same omit-not-null
            convention as ``init_iter``. When supplied, also recorded per-config in the manifest
            and as a ``timestep_policy`` block in ``sweep_provenance.json``.

    Returns:
        The manifest dict (also written to ``sweep_manifest.json``).

    Raises:
        TypeError: If ``nu_star`` is a ``bool`` or not a real number, or if a manifest or
            provenance value cannot be serialised as JSON.
        ValueError: If ``nu_star`` is not finite and positive (including an int beyond the
            float range), if ``nu_star`` or ``r_mid`` makes a Reynolds number non-finite, if
            a deck, manifest or provenance text cannot be encoded as UTF-8
            (``UnicodeEncodeError``), if ``configs`` is empty/malformed, if two configs map to the same
            file name (``_config_name`` is lossy — integer degrees, 0.01 frequency steps), if
            the base lacks a targeted key (``ns.vel_visc_coef`` always), or if a rendered deck
            fails the safety lint.

    All validation, including rendering every deck and serialising and encoding the manifest
    and provenance, runs before the output directory is created or pruned.
    """
    # Validate before touching output_dir: a bad value must leave a stale corpus intact and
    # create nothing. Coerce once so the decks, Reynolds and the manifest share one float.
    if isinstance(nu_star, bool) or not isinstance(nu_star, numbers.Real):
        raise TypeError(f"nu_star must be a real number (got {type(nu_star).__name__})")
    try:
        nu_star = float(nu_star)
    except OverflowError:
        sign = "-" if nu_star < 0 else ""
        raise ValueError(
            f"nu_star must be finite and positive (got {sign}{type(nu_star).__name__} "
            "beyond the float range)"
        ) from None
    if not math.isfinite(nu_star) or nu_star <= 0:
        raise ValueError(f"nu_star must be finite and positive (got {nu_star})")
    base_path = Path(base_inputs_path)
    base_text = base_path.read_text(encoding="utf-8")
    if configs is None:
        configs = build_kinematic_grid()
    _validate_configs(configs)
    holdout_idx = set(select_holdout(configs, n_holdout, seed))

    # Reject lossy-name collisions before writing anything: distinct configs that round to
    # the same file name would silently overwrite each other's deck.
    names = [_config_name(config) for config in configs]
    collisions = sorted(name for name, count in Counter(names).items() if count > 1)
    if collisions:
        raise ValueError(
            f"distinct configs map to the same input-file name {collisions}; "
            "_config_name uses integer degrees and 0.01 frequency steps, so non-whole-degree "
            "or finer-than-0.01 frequency values can collide and silently overwrite decks"
        )

    # Render, lint and size every deck in memory first, so a base missing a targeted key, a
    # deck-safety landmine or a non-finite Reynolds number raises before any prune or mkdir
    # (the manifest and provenance are serialised before it too, below).
    rendered: list[tuple[str, bytes, dict[str, Any]]] = []
    for index, config in enumerate(configs):
        max_step, stop_time = derive_run_duration(
            config["frequency_fstar"], n_wingbeats, dt
        )
        reynolds = compute_reynolds(
            config["stroke_amp_deg"], config["frequency_fstar"], nu_star, r_mid
        )
        name = names[index]
        if not math.isfinite(reynolds):
            raise ValueError(
                f"config {name!r}: reynolds is not finite ({reynolds}) at "
                f"nu_star={nu_star}, r_mid={r_mid}"
            )
        rel_path = f"inputs/inputs.3d.{name}"
        deck = render_inputs(
            base_text,
            stroke_amp_deg=config["stroke_amp_deg"],
            frequency_fstar=config["frequency_fstar"],
            pitch_amp_deg=config["pitch_amp_deg"],
            max_step=max_step,
            stop_time=stop_time,
            plot_int=plot_int,
            init_iter=init_iter,
            cfl=cfl,
            nu_star=nu_star,
        )
        _check_deck_safety(deck, max_step=max_step, name=name)
        record = {
            "index": index,
            "name": name,
            "input_file": rel_path,
            "stroke_amp_deg": config["stroke_amp_deg"],
            "frequency_fstar": config["frequency_fstar"],
            "pitch_amp_deg": config["pitch_amp_deg"],
            "nu_star": nu_star,
            "reynolds": reynolds,
            "max_step": max_step,
            "stop_time": stop_time,
            "plot_int": plot_int,
            "split": "holdout" if index in holdout_idx else "train",
        }
        if init_iter is not None:
            record["init_iter"] = init_iter
        if cfl is not None:
            record["cfl"] = cfl
        rendered.append((rel_path, deck.encode("utf-8"), record))

    config_records = [record for _, _, record in rendered]
    holdout_names = [r["name"] for r in config_records if r["split"] == "holdout"]
    manifest = {
        "schema_version": 1,
        "reynolds_policy": "nu_star_fixed",
        "nu_star": nu_star,
        "r_mid": r_mid,
        "dt": dt,
        "n_wingbeats": n_wingbeats,
        "grid": {
            "stroke_amp_deg": sorted({c["stroke_amp_deg"] for c in configs}),
            "frequency_fstar": sorted({c["frequency_fstar"] for c in configs}),
            "pitch_amp_deg": sorted({c["pitch_amp_deg"] for c in configs}),
        },
        "holdout": {
            "seed": seed,
            "n_holdout": n_holdout,
            "config_names": holdout_names,
        },
        "configs": config_records,
    }
    manifest_bytes = _json_text(manifest).encode("utf-8")

    # This dict is written verbatim below -- it has no knowledge of any hand-added top-level key
    # (e.g. a corpus's "supersession_history" list flagging stale prior cluster runs).
    # Regenerating a corpus that has one requires manually re-adding it to the fresh
    # sweep_provenance.json; nothing here preserves it automatically.
    provenance = {
        "tool": "mosquito_cfd.force_surrogate.sweep.generate_sweep",
        "generated_at": timestamp,
        "git_commit": _git_commit(),
        "base_inputs": {
            "path": base_path.as_posix(),
            "sha256": hash_file(base_path),
        },
    }
    if plot_int != -1 or init_iter is not None:
        if plot_int > 0:
            # AMReX's own writePlotNow() gates periodic plotfile writes on plot_int > 0 (not
            # merely "!= -1") -- 0 and negative values other than -1 do not enable output, even
            # though this module records/accepts them verbatim (unvalidated, by design).
            rationale = (
                "Field-capture output enabled for downstream Stage-2 (field-surrogate) "
                "work -- see docs/field_surrogate/roadmap.md CC-F1/CC-F3."
            )
        else:
            # plot_int is -1, 0, or some other non-positive value: no plotfile is actually
            # written by AMReX's own gate, regardless of what init_iter is set to -- don't claim
            # "output enabled" when it isn't.
            rationale = (
                "amr.plot_int does not enable periodic plotfile output (AMReX only writes "
                "plotfiles when plot_int > 0) -- no field-capture output is actually produced "
                "by this override; see docs/field_surrogate/roadmap.md CC-F1/CC-F3."
            )
        field_capture: dict[str, Any] = {
            "plot_int": plot_int,
            "rationale": rationale,
        }
        if init_iter is not None:
            field_capture["init_iter"] = init_iter
        provenance["field_capture"] = field_capture
    if cfl is not None:
        provenance["timestep_policy"] = {
            "cfl": cfl,
            "fixed_dt": dt,
            "rationale": (
                f"ns.cfl raised to {cfl} so the validated fixed timestep ({dt}) binds instead "
                "of being CFL-limited at this grid resolution -- ns.fixed_dt is a ceiling, not "
                "an enforced value; ns.cfl is an independent limiter that can reduce the "
                "realized timestep below it (issue #92)."
            ),
        }
    provenance_bytes = _json_text(provenance).encode("utf-8")

    # Every check, serialisation and UTF-8 encoding above runs before the first side effect.
    output_dir = Path(output_dir)
    inputs_dir = output_dir / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    # Prune any decks from a previous (larger) run so a shrunk config set leaves no orphans
    # that the manifest doesn't list (the manifest is rewritten fully below).
    for stale_deck in inputs_dir.glob("inputs.3d.*"):
        stale_deck.unlink()
    for rel_path, deck_bytes, _ in rendered:
        _write_bytes(output_dir / rel_path, deck_bytes)
    _write_bytes(output_dir / "sweep_manifest.json", manifest_bytes)
    write_units_sidecar(output_dir / "sweep_manifest.units.json", _MANIFEST_UNITS)
    _write_bytes(output_dir / "sweep_provenance.json", provenance_bytes)
    return manifest
