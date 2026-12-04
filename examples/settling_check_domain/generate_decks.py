r"""Generate the domain-study decks (OpenSpec change add-settling-domain-check, #204).

Every deck starts from the committed coarse corpus deck of its configuration
(``examples/prelim_sweep/inputs/``) and changes only a declared key set;
``settling.deck_key_mismatches`` and the static checks below run before anything is written.
What the runs are and why is in ``PREREGISTRATION.md``. This file's bytes are pinned by every
study run record, so change it only before the runs or with a ``deviations.json`` entry.

Writes (relative to this directory):

- ``<domain>/inputs/inputs.3d.<config>``: the 12-beat decks (``current``, ``large``, ``zonly``);
- ``current/controls/inputs.3d.c1_s55_f115_p30``: the C1 control deck (400 steps), byte for
  byte #192's coarse C1 deck;
- ``large/probe/inputs.3d.probe_s55_f115_p30``: the probe deck (``large_s55`` with 400 steps);
- ``<domain>/sweep_manifest.json``: the domain's configs in the sweep-manifest schema, so the
  existing ``scripts/extract_forces.py`` builds each domain's dataset unchanged;
- ``settling_manifest.json``: runs, controls, probes, deck hashes, declared keys, domains and
  the image, in #192's schema (``grid`` holds the domain label).

Usage, from the repository root::

    uv run python examples/settling_check_domain/generate_decks.py          # write
    uv run python examples/settling_check_domain/generate_decks.py --check  # compare only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from mosquito_cfd.benchmarks.wing_kinematics import rotation_matrix
from mosquito_cfd.force_surrogate.geometry_guard import assert_hinge_at_span_root
from mosquito_cfd.force_surrogate.metadata_capture import parse_deck
from mosquito_cfd.force_surrogate.settling import deck_key_mismatches
from mosquito_cfd.force_surrogate.settling_domain import (
    CONFIGS,
    DX,
    FRAMES_PER_BEAT,
    N_WINGBEATS,
)
from mosquito_cfd.force_surrogate.sweep import derive_run_duration
from mosquito_cfd.geometry.vertex_io import read_vertex_file

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SOURCE = "examples/prelim_sweep"
VERTEX = "examples/flapping_wing/wing.vertex"
IMAGE = (
    "ghcr.io/talmolab/mosquito-cfd@sha256:"
    "07625ce41bef8dae5983afddf5a3d09a3fb7706cb29292d19a479600967b24d3"
)
ARENA_BYTES = (
    12884901888  # 12 GiB, in bytes (#213): the A5000 cannot take AMReX's default
)
CHECKPOINTS_PER_BEAT = 1
C1_CONFIG = "s55_f115_p30"
C1_STEPS = 400
PROBE_CONFIG = "s55_f115_p30"
PROBE_STEPS = 400
LONG_KEYS = (
    "amr.check_int",
    "amr.check_per",
    "amr.derive_plot_vars",
    "amr.plot_per",
    "amrex.the_arena_init_size",
    "max_step",
    "stop_time",
)
C1_KEYS = ("amrex.the_arena_init_size", "max_step")
# #192's appended-keys comment, so the C1 deck stays byte-identical to #192's.
C1_COMMENT = (
    "# settling check (add-settled-beat-corpus): keys absent from the corpus deck"
)
COMMENT = "# settling domain check (add-settling-domain-check): keys absent from the corpus deck"

# Each domain: the geometry, and the deck values it sets beyond the long-run keys. The current
# domain is the corpus's own (centre (4, 2, 4), hinge (4, 0.5, 4)).
# The geometry of each domain: the one table the deck values and declared keys derive from. The
# current domain is the corpus's own (centre (4, 2, 4), hinge (4, 0.5, 4)); the centre is always
# the hinge plus CENTRE_FROM_HINGE.
DOMAINS: dict[str, dict] = {
    "current": {
        "prob_hi": (8.0, 4.0, 8.0),
        "n_cell": (64, 32, 64),
        "hinge": (4.0, 0.5, 4.0),
    },
    "large": {
        "prob_hi": (16.0, 8.0, 24.0),
        "n_cell": (128, 64, 192),
        "hinge": (8.0, 0.5, 18.0),
    },
    "zonly": {
        "prob_hi": (8.0, 4.0, 24.0),
        "n_cell": (64, 32, 192),
        "hinge": (4.0, 0.5, 18.0),
    },
}
CENTRE_FROM_HINGE = (0.0, 1.5, 0.0)


def _length(value: float) -> str:
    """A domain length as the corpus decks write it (``8.`` for 8)."""
    return f"{value:.0f}." if float(value).is_integer() else repr(float(value))


def declared_domain_keys(domain: str) -> tuple[str, ...]:
    """The geometry keys a domain's decks change: every key whose value differs from current."""
    d, base = DOMAINS[domain], DOMAINS["current"]
    keys = []
    if d["prob_hi"] != base["prob_hi"]:
        keys.append("geometry.prob_hi")
    if d["n_cell"] != base["n_cell"]:
        keys.append("amr.n_cell")
    for axis, (have, want) in zip(
        "xyz", zip(d["hinge"], base["hinge"], strict=True), strict=True
    ):
        if have != want:
            keys += [f"particle_inputs.{axis}", f"particle_inputs.hinge_{axis}"]
    return tuple(keys)


def domain_values(domain: str) -> dict[str, str]:
    """The deck values of a domain's geometry keys (:func:`declared_domain_keys`)."""
    d = DOMAINS[domain]
    centre = [h + o for h, o in zip(d["hinge"], CENTRE_FROM_HINGE, strict=True)]
    every = {
        "geometry.prob_hi": " ".join(_length(v) for v in d["prob_hi"]),
        "amr.n_cell": " ".join(str(n) for n in d["n_cell"]),
        **{
            f"particle_inputs.{a}": str(float(v))
            for a, v in zip("xyz", centre, strict=True)
        },
        **{
            f"particle_inputs.hinge_{a}": str(float(v))
            for a, v in zip("xyz", d["hinge"], strict=True)
        },
    }
    return {key: every[key] for key in declared_domain_keys(domain)}


def domain_keys(domain: str) -> tuple[str, ...]:
    """Every key a domain's long decks declare as changed."""
    return (*LONG_KEYS, *declared_domain_keys(domain))


RUNS = (
    *(("current", c) for c in CONFIGS),
    *(("large", c) for c in CONFIGS),
    ("zonly", "s55_f115_p30"),
)
# Keys that must equal the corpus deck's in every study deck (static check 7).
UNCHANGED_PHYSICS = (
    "geometry.prob_lo",
    "geometry.is_periodic",
    "ns.lo_bc",
    "ns.hi_bc",
    "ns.cfl",
    "ns.init_iter",
    "ns.fixed_dt",
    "ns.vel_visc_coef",
    "particle_inputs.radius",
    "particle_inputs.geometry_file",
    "particle_inputs.kinematics_frequency",
    "particle_inputs.kinematics_stroke_amp",
    "particle_inputs.kinematics_pitch_amp",
    "particle_inputs.kinematics_deviation_amp",
)


# --------------------------------------------------------------------------- deck text


def _num(value: float) -> str:
    """Shortest round-trippable float text, as ``sweep.render_inputs`` writes it."""
    return str(float(value))


def rewrite_deck(
    text: str, values: Mapping[str, str], *, comment: str = COMMENT
) -> str:
    """Set each key in ``values``: rewrite its value token in place, or append it if absent.

    Only the value token of an existing key is replaced; alignment and inline comments survive.
    Absent keys are appended, in sorted order, under ``comment``. (#192's ``rewrite_deck``,
    with the comment as a parameter: #192's generator is pinned and cannot be edited.)
    """
    remaining = dict(values)
    out: list[str] = []
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            before, after = line.split("=", 1)
            key = before.strip()
            if key in remaining:
                lead = after[: len(after) - len(after.lstrip())]
                tail = after[len(lead) :]
                end = 0
                while end < len(tail) and not tail[end].isspace():
                    end += 1
                # A multi-token value (prob_hi, n_cell) replaces every token before a comment.
                if " " in remaining[key]:
                    hash_at = tail.find("#")
                    end = len(tail) if hash_at < 0 else hash_at
                    while end > 0 and tail[end - 1].isspace():
                        end -= 1
                out.append(f"{before}={lead}{remaining.pop(key)}{tail[end:]}")
                continue
        out.append(line)
    if remaining:
        out.append("")
        out.append(comment)
        width = max(len(k) for k in remaining)
        for key in sorted(remaining):
            out.append(f"{key.ljust(width)} = {remaining[key]}")
    return "\n".join(out) + "\n"


def parse_deck_text(text: str) -> dict[str, str]:
    """``metadata_capture.parse_deck`` on deck text (through a temporary file)."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "deck"
        path.write_text(text, encoding="utf-8", newline="\n")
        return parse_deck(path)


def _floats(deck: Mapping[str, str], key: str) -> list[float]:
    return [float(v) for v in deck[key].split()]


def _point(deck: Mapping[str, str], prefix: str) -> np.ndarray:
    return np.array([float(deck[f"particle_inputs.{prefix}{a}"]) for a in "xyz"])


# --------------------------------------------------------------------------- static checks
# Each check is its own function with its own message, so one cannot mask another.

_AXES = "xyz"


def check_cell_size(deck: Mapping[str, str]) -> list[str]:
    """Check 1: the cell size is :data:`DX` on every axis, with ``prob_lo`` at 0."""
    lo = _floats(deck, "geometry.prob_lo")
    hi = _floats(deck, "geometry.prob_hi")
    n = _floats(deck, "amr.n_cell")
    out = []
    for i, axis in enumerate(_AXES):
        if lo[i] != 0.0:
            out.append(f"cell size: prob_lo on {axis} is {lo[i]:g}, not 0")
        dx = (hi[i] - lo[i]) / n[i]
        if not math.isclose(dx, DX, rel_tol=0, abs_tol=1e-12):
            out.append(f"cell size on {axis} is {dx:g}, not {DX:g}")
    return out


def _offsets(
    source: Mapping[str, str], deck: Mapping[str, str]
) -> tuple[np.ndarray, np.ndarray]:
    centre = _point(deck, "") - _point(source, "")
    hinge = _point(deck, "hinge_") - _point(source, "hinge_")
    return centre, hinge


def check_offsets_equal(
    source: Mapping[str, str], deck: Mapping[str, str]
) -> list[str]:
    """Check 2: the centre and the hinge move by the same offset from the corpus deck."""
    centre, hinge = _offsets(source, deck)
    if not np.array_equal(centre, hinge):
        return [
            f"unequal offsets: centre moved by {centre.tolist()}, hinge by {hinge.tolist()}"
        ]
    return []


def check_whole_cell_offsets(
    source: Mapping[str, str], deck: Mapping[str, str]
) -> list[str]:
    """Check 3: each offset is a whole number of cells."""
    out = []
    for label, offset in zip(("centre", "hinge"), _offsets(source, deck), strict=True):
        cells = offset / DX
        if not np.allclose(cells, np.round(cells), rtol=0, atol=1e-9):
            out.append(
                f"the {label} offset {offset.tolist()} is not a whole number of cells"
            )
    return out


def check_hinge_at_span_root(deck_text: str, *, repo: Path = REPO) -> list[str]:
    """Check 4: ``geometry_guard.assert_hinge_at_span_root`` passes."""
    try:
        assert_hinge_at_span_root(deck_text, repo / VERTEX)
    except (
        AssertionError,
        ValueError,
    ) as exc:  # the guard raises AssertionError on a bad arm
        return [f"hinge not at the span root: {exc}"]
    return []


def check_block_size(deck: Mapping[str, str]) -> list[str]:
    """Check 5: every ``amr.n_cell`` entry is a multiple of ``amr.max_grid_size``."""
    block = int(deck["amr.max_grid_size"])
    return [
        f"amr.n_cell on {axis} ({int(n)}) is not a multiple of amr.max_grid_size ({block})"
        for axis, n in zip(_AXES, _floats(deck, "amr.n_cell"), strict=True)
        if int(n) % block
    ]


def swept_margins(
    deck: Mapping[str, str], *, repo: Path = REPO, samples: int = 4001
) -> dict:
    """Smallest distance from the swept wing plus ``particle_inputs.radius`` to each x/z face.

    The ``wing.vertex`` markers (placed relative to the particle centre) are rotated by
    ``R = Rz(φ)Ry(α)`` about the hinge over one beat, sampled to include ``φ = ±φ_amp``.
    """
    markers = read_vertex_file(str(repo / VERTEX))
    centre, hinge = _point(deck, ""), _point(deck, "hinge_")
    body = markers + (centre - hinge)
    f = float(deck["particle_inputs.kinematics_frequency"])
    phi_amp = math.radians(float(deck["particle_inputs.kinematics_stroke_amp"]))
    alpha_amp = math.radians(float(deck["particle_inputs.kinematics_pitch_amp"]))
    lo = np.full(3, np.inf)
    hi = np.full(3, -np.inf)
    for t in np.linspace(0.0, 1.0 / f, samples):
        w = 2.0 * math.pi * f * t
        points = (
            hinge
            + body @ rotation_matrix(phi_amp * math.sin(w), alpha_amp * math.cos(w)).T
        )
        lo = np.minimum(lo, points.min(axis=0))
        hi = np.maximum(hi, points.max(axis=0))
    radius = float(deck["particle_inputs.radius"])
    box_lo = _floats(deck, "geometry.prob_lo")
    box_hi = _floats(deck, "geometry.prob_hi")
    return {
        "x_lo": float(lo[0] - radius - box_lo[0]),
        "x_hi": float(box_hi[0] - hi[0] - radius),
        "z_lo": float(lo[2] - radius - box_lo[2]),
        "z_hi": float(box_hi[2] - hi[2] - radius),
    }


def check_swept_extent(deck: Mapping[str, str], *, repo: Path = REPO) -> list[str]:
    """Check 6: on x and z only, the swept wing plus the radius stays inside the domain.

    The sweep uses ``R = Rz(φ)Ry(α)`` with no deviation, so a deck with a non-zero
    ``kinematics_deviation_amp`` fails rather than being checked against the wrong sweep.
    """
    deviation = float(deck.get("particle_inputs.kinematics_deviation_amp", "0"))
    if deviation != 0.0:
        return [
            f"the swept-extent check assumes no deviation; kinematics_deviation_amp is "
            f"{deviation:g}"
        ]
    return [
        f"the swept wing plus particle_inputs.radius leaves the domain at {face} "
        f"(margin {margin:.4f})"
        for face, margin in swept_margins(deck, repo=repo).items()
        if margin < 0.0
    ]


def check_unchanged_physics(
    source: Mapping[str, str], deck: Mapping[str, str]
) -> list[str]:
    """Check 7: boundary conditions, CFL, init_iter, dt, viscosity and kinematics unchanged."""
    return [
        f"{key} differs from the corpus deck: {source.get(key)!r} -> {deck.get(key)!r}"
        for key in UNCHANGED_PHYSICS
        if source.get(key) != deck.get(key)
    ]


def static_problems_by_check(source_text: str, deck_text: str) -> dict[str, list[str]]:
    """Every static check's problems, by check name."""
    source, deck = parse_deck_text(source_text), parse_deck_text(deck_text)
    return {
        "cell_size": check_cell_size(deck),
        "offsets_equal": check_offsets_equal(source, deck),
        "whole_cell_offsets": check_whole_cell_offsets(source, deck),
        "hinge_at_span_root": check_hinge_at_span_root(deck_text),
        "block_size": check_block_size(deck),
        "swept_extent": check_swept_extent(deck),
        "unchanged_physics": check_unchanged_physics(source, deck),
    }


def static_problems(source_text: str, deck_text: str) -> list[str]:
    """Every static check's problems, flattened."""
    return [
        p
        for problems in static_problems_by_check(source_text, deck_text).values()
        for p in problems
    ]


# --------------------------------------------------------------------------- build


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dump(payload: object) -> bytes:
    return (
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")


def _render(
    source_deck: Path,
    values: Mapping[str, str],
    declared: Sequence[str],
    *,
    comment: str = COMMENT,
    static: bool = True,
) -> bytes:
    source_text = source_deck.read_text(encoding="utf-8")
    text = rewrite_deck(source_text, values, comment=comment)
    problems = deck_key_mismatches(
        parse_deck_text(source_text), parse_deck_text(text), set(declared)
    )
    if static:
        problems += static_problems(source_text, text)
    if problems:
        raise ValueError(f"{source_deck}: " + "; ".join(problems))
    return text.encode("utf-8")


def _domain_block(domain: str) -> dict:
    d = DOMAINS[domain]
    base = DOMAINS["current"]["hinge"]
    offset = [round((h - b) / DX) for h, b in zip(d["hinge"], base, strict=True)]
    return {
        "prob_hi": list(d["prob_hi"]),
        "n_cell": list(d["n_cell"]),
        "hinge": list(d["hinge"]),
        "offset_cells": offset,
    }


def build(repo: Path = REPO) -> dict[str, bytes]:
    """Return ``{relative path: bytes}`` for every generated file (nothing is written).

    Raises:
        ValueError: If a deck differs from its corpus deck outside its declared keys, or fails a
            static check.
    """
    base = repo / SOURCE
    corpus = json.loads((base / "sweep_manifest.json").read_text(encoding="utf-8"))
    by_name = {c["name"]: c for c in corpus["configs"]}
    top = {k: v for k, v in corpus.items() if k not in ("configs", "holdout")}
    files: dict[str, bytes] = {}
    runs: list[dict] = []
    sweeps: dict[str, list[dict]] = {d: [] for d in DOMAINS}
    long_values: dict[str, dict[str, str]] = {}
    for domain, config in RUNS:
        entry = by_name[config]
        source_deck = base / entry["input_file"]
        f_star = float(entry["frequency_fstar"])
        max_step, stop_time = derive_run_duration(f_star, n_wingbeats=N_WINGBEATS)
        values = {
            "max_step": str(max_step),
            "stop_time": _num(stop_time),
            "amrex.the_arena_init_size": str(ARENA_BYTES),
            "amr.plot_per": _num(1.0 / (FRAMES_PER_BEAT * f_star)),
            "amr.check_int": "-1",
            "amr.check_per": _num(1.0 / (CHECKPOINTS_PER_BEAT * f_star)),
            "amr.derive_plot_vars": "avg_pressure",
            **domain_values(domain),
        }
        long_values[f"{domain}_{config}"] = values
        deck_rel = f"{domain}/inputs/inputs.3d.{config}"
        files[deck_rel] = _render(source_deck, values, domain_keys(domain))
        source_rel = source_deck.relative_to(repo).as_posix()
        runs.append(
            {
                "name": f"{domain}_{config}",
                "grid": domain,
                "config": config,
                "kind": "long",
                "deck": deck_rel,
                "deck_sha256": _sha(files[deck_rel]),
                "source_deck": source_rel,
                "source_deck_sha256": _sha(source_deck.read_bytes()),
                "declared_keys": sorted(domain_keys(domain)),
                "image": IMAGE,
                "n_wingbeats": N_WINGBEATS,
                "max_step": max_step,
                "stop_time": stop_time,
                "controls": ["C3", "C4", "C5"] if domain == "current" else ["C4"],
                "domain": _domain_block(domain),
            }
        )
        sweeps[domain].append(
            {
                **{k: v for k, v in entry.items() if k != "plot_int"},
                "input_file": f"inputs/inputs.3d.{config}",
                "max_step": max_step,
                "stop_time": stop_time,
                "plot_per": 1.0 / (FRAMES_PER_BEAT * f_star),
                "check_per": 1.0 / (CHECKPOINTS_PER_BEAT * f_star),
            }
        )

    c1_entry = by_name[C1_CONFIG]
    c1_source = base / c1_entry["input_file"]
    c1_rel = f"current/controls/inputs.3d.c1_{C1_CONFIG}"
    files[c1_rel] = _render(
        c1_source,
        {"max_step": str(C1_STEPS), "amrex.the_arena_init_size": str(ARENA_BYTES)},
        C1_KEYS,
        comment=C1_COMMENT,
        static=False,
    )
    controls = [
        {
            "name": f"current_c1_{C1_CONFIG}",
            "grid": "current",
            "config": C1_CONFIG,
            "kind": "C1",
            "deck": c1_rel,
            "deck_sha256": _sha(files[c1_rel]),
            "source_deck": c1_source.relative_to(repo).as_posix(),
            "source_deck_sha256": _sha(c1_source.read_bytes()),
            "declared_keys": sorted(C1_KEYS),
            "image": IMAGE,
            "max_step": C1_STEPS,
            "stop_time": float(c1_entry["stop_time"]),
            "reference": f"{SOURCE}/dataset.parquet",
            "domain": _domain_block("current"),
        }
    ]

    probe_source = base / by_name[PROBE_CONFIG]["input_file"]
    probe_rel = f"large/probe/inputs.3d.probe_{PROBE_CONFIG}"
    probe_values = {
        **long_values[f"large_{PROBE_CONFIG}"],
        "max_step": str(PROBE_STEPS),
    }
    files[probe_rel] = _render(probe_source, probe_values, domain_keys("large"))
    large_run = next(r for r in runs if r["name"] == f"large_{PROBE_CONFIG}")
    probes = [
        {
            **{k: v for k, v in large_run.items() if k not in ("n_wingbeats",)},
            "name": f"probe_large_{PROBE_CONFIG}",
            "kind": "probe",
            "deck": probe_rel,
            "deck_sha256": _sha(files[probe_rel]),
            "max_step": PROBE_STEPS,
            "controls": ["C4"],
        }
    ]

    for domain, configs in sweeps.items():
        files[f"{domain}/sweep_manifest.json"] = _dump(
            {**top, "n_wingbeats": N_WINGBEATS, "configs": configs}
        )
    files["settling_manifest.json"] = _dump(
        {
            "schema_version": 1,
            "change": "add-settling-domain-check",
            "preregistration": "examples/settling_check_domain/PREREGISTRATION.md",
            "n_wingbeats": N_WINGBEATS,
            "frames_per_beat": FRAMES_PER_BEAT,
            "checkpoints_per_beat": CHECKPOINTS_PER_BEAT,
            "images": {domain: IMAGE for domain in DOMAINS},
            "runs": runs,
            "controls": controls,
            "probes": probes,
        }
    )
    return files


def generate(repo: Path, out_dir: Path) -> dict[str, bytes]:
    """Build every file, then write them all under ``out_dir`` (nothing is written on error)."""
    files = build(repo)
    for rel, data in files.items():
        path = out_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return files


def find_orphans(root: Path, files: Mapping[str, bytes]) -> list[str]:
    """Files in the generated deck folders under ``root`` that ``build`` no longer produces."""
    return sorted(
        path.relative_to(root).as_posix()
        for domain in DOMAINS
        for folder in ("inputs", "controls", "probe")
        for path in (root / domain / folder).glob("*")
        if path.is_file() and path.relative_to(root).as_posix() not in files
    )


def check_tree(repo: Path, root: Path) -> list[str]:
    """Stale, missing and orphan files under ``root`` against a fresh build."""
    files = build(repo)
    stale = [
        f"stale or missing: {rel}"
        for rel, data in sorted(files.items())
        if not (root / rel).exists() or (root / rel).read_bytes() != data
    ]
    return stale + [
        f"not generated (orphan): {rel}" for rel in find_orphans(root, files)
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Write the decks, or with ``--check`` compare them with the committed files."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="compare only; write nothing"
    )
    args = parser.parse_args(argv)
    if not args.check:
        generate(REPO, HERE)
        return 0
    problems = check_tree(REPO, HERE)
    for line in problems:
        print(f"examples/settling_check_domain: {line}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
