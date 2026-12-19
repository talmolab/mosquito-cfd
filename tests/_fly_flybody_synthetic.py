"""A synthetic flybody loader result, and fmech clones holding a synthetic ``yan_1.txt``.

Every number is made up. The clip set has two evasion and two saccade sets, each reflected set
built from its original by the reflection in the plane ``y = 0``; the wing pattern is the
``yan_1.txt`` columns reassigned, signed, converted to radians and offset. The arrays are
float64 so that a case can move one value by a set amount exactly.
"""

from __future__ import annotations

import atexit
import dataclasses
import functools
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import MappingProxyType

import numpy as np

from mosquito_cfd.fly import registry, sources
from mosquito_cfd.fly.load_flybody import (
    TYPES,
    FlybodyClip,
    FlybodyClips,
    FlybodyTypeIndices,
)

COUNTS = {"evasion": 3, "saccade": 2}
LENGTH = 6
ROWS = 40  # yan_1.txt rows
TIMESTEP_MS = 0.37  # milliseconds, as the registry prints the control time step
TIMESTEP = TIMESTEP_MS / 1000  # seconds, as the file stores it
ASSIGNMENT = (2, 0, 1)  # the yan_1.txt column each pattern column takes
SIGNS = (-1.0, 1.0, -1.0)
OFFSETS = (0.31, -0.12, 1.4)  # radians
YAN_PATH = "fmech/data/yan_1.txt"

POSITION_MAP = np.array([1.0, -1.0, 1.0])
QUATERNION_MAP = np.array([1.0, -1.0, 1.0, -1.0])
LINEAR_VELOCITY_MAP = np.array([1.0, -1.0, 1.0])
ANGULAR_VELOCITY_MAP = np.array([-1.0, 1.0, -1.0])


def _original(rng: np.random.Generator) -> dict[str, np.ndarray]:
    quaternions = rng.normal(size=(LENGTH, 4))
    quaternions /= np.linalg.norm(quaternions, axis=1, keepdims=True)
    return {
        "positions": rng.normal(size=(LENGTH, 3)),
        "quaternions": quaternions,
        "linear_velocity": rng.normal(size=(LENGTH, 3)),
        "angular_velocity": rng.normal(size=(LENGTH, 3)),
    }


def _reflected(original: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    return {
        "positions": original["positions"] * POSITION_MAP,
        "quaternions": original["quaternions"] * QUATERNION_MAP,
        "linear_velocity": original["linear_velocity"] * LINEAR_VELOCITY_MAP,
        "angular_velocity": original["angular_velocity"] * ANGULAR_VELOCITY_MAP,
    }


def clip_arrays() -> tuple[dict[int, dict], dict[str, list[int]]]:
    """Return each clip's arrays and type by number, and each type's numbers."""
    rng = np.random.default_rng(11)
    clips: dict[int, dict] = {}
    indices: dict[str, list[int]] = {kind: [] for kind in TYPES}
    number = 0
    for family, count in COUNTS.items():
        originals = [_original(rng) for _ in range(count)]
        for kind, arrays in (
            (f"{family}_original", originals),
            (f"{family}_reflected", [_reflected(o) for o in originals]),
        ):
            for held in arrays:
                clips[number] = {**held, "trajectory_type": kind}
                indices[kind].append(number)
                number += 1
    return clips, indices


def _owned(array) -> np.ndarray:
    copy = np.array(array, dtype=float, copy=True)
    copy.setflags(write=False)
    return copy


def result(
    clips: dict[int, dict] | None = None,
    indices: dict[str, list[int]] | None = None,
    timestep: float = TIMESTEP,
    pattern: np.ndarray | None = None,
) -> FlybodyClips:
    """Return a synthetic flybody result, from the defaults or the given parts."""
    if clips is None or indices is None:
        default_clips, default_indices = clip_arrays()
        clips = default_clips if clips is None else clips
        indices = default_indices if indices is None else indices
    held = {
        number: FlybodyClip(
            positions=_owned(arrays["positions"]),
            quaternions=_owned(arrays["quaternions"]),
            linear_velocity=_owned(arrays["linear_velocity"]),
            angular_velocity=_owned(arrays["angular_velocity"]),
            trajectory_type=arrays["trajectory_type"],
        )
        for number, arrays in sorted(clips.items())
    }
    type_indices = FlybodyTypeIndices(
        **{
            kind: _owned(np.array(indices[kind], dtype=np.int64)).astype(np.int64)
            for kind in TYPES
        }
    )
    provenance = (
        MappingProxyType(
            {
                "source_id": "flybody_2025_figshare",
                "file": "datasets_flight-imitation.zip",
                "sha256": "0" * 64,
                "member": "synthetic.hdf5",
                "member_sha256": "1" * 64,
            }
        ),
    )
    return FlybodyClips(
        timestep_seconds=_owned(np.float64(timestep)),
        clips=MappingProxyType(held),
        type_indices=type_indices,
        wing_pattern=_owned(pattern_from(yan()) if pattern is None else pattern),
        provenance=provenance,
    )


# ----------------------------------------------------------------------------------------------
# yan_1.txt and the wing pattern
# ----------------------------------------------------------------------------------------------


def yan(close: float | None = None) -> np.ndarray:
    """Return the synthetic yan_1.txt columns, in degrees.

    With ``close`` (radians), the second column is the first plus a constant plus a wiggle
    whose largest distance from its mean is ``close``, so the candidate that swaps the two
    leaves that residual.
    """
    phase = np.linspace(0, 2 * np.pi, ROWS, endpoint=False)
    columns = np.stack(
        [
            40 * np.sin(phase) + 7,
            15 * np.cos(2 * phase) - 3,
            25 * np.sin(phase + 0.6) + 50,
        ],
        axis=1,
    )
    if close is not None:
        wiggle = np.where(np.arange(ROWS) % 2 == 0, close, -close)
        columns[:, 1] = columns[:, 0] + 12 + np.degrees(wiggle)
    return np.round(columns, 9)


def yan_text(columns: np.ndarray, newline: str = "\n") -> bytes:
    """Return ``yan_1.txt`` as fmech writes it: three space-separated numbers a line."""
    lines = [" ".join(f"{v:.9f}" for v in row) for row in columns]
    return (newline.join(lines) + newline).encode("ascii")


def pattern_from(columns: np.ndarray) -> np.ndarray:
    """Return the wing pattern made from yan_1.txt columns by the synthetic transform."""
    parsed = np.array(
        [[float(f"{v:.9f}") for v in row] for row in columns], dtype=float
    )
    return np.radians(parsed[:, ASSIGNMENT]) * np.array(SIGNS) + np.array(OFFSETS)


# ----------------------------------------------------------------------------------------------
# fmech clones
# ----------------------------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


@functools.cache
def _scratch() -> Path:
    directory = Path(tempfile.mkdtemp(prefix="fly-fmech-"))
    atexit.register(shutil.rmtree, directory, ignore_errors=True)
    return directory


@functools.cache
def fmech_root(text: bytes) -> tuple[Path, sources.Manifest]:
    """Return a data root holding an fmech clone with ``yan_1.txt`` as ``text``, and the
    manifest pinning that clone's commit; built once for each text."""
    root = _scratch() / f"root{len(list(_scratch().iterdir()))}"
    repo = root / "fmech_code"
    path = repo / YAN_PATH
    path.parent.mkdir(parents=True)
    path.write_bytes(text)
    _git(repo, "init", "-q")
    _git(repo, "config", "core.autocrlf", "false")
    _git(repo, "add", YAN_PATH)
    _git(repo, "commit", "-q", "-m", "synthetic")
    commit = _git(repo, "rev-parse", "HEAD")
    real = sources.load_sources()
    pinned = dataclasses.replace(real["fmech_code"], commit=commit)
    manifest = sources.Manifest(
        {**{k: v for k, v in real.items() if k != "fmech_code"}, "fmech_code": pinned},
        dict(real.not_obtained),
    )
    return root, manifest


def sourced(**values: float) -> dict[str, registry.FlyValue]:
    """Return the registry with the clip total and control time step set to synthetic values.

    Keywords: ``total`` (a count) and ``timestep_ms`` (milliseconds); each defaults to the
    synthetic clip set's own.
    """
    total = values.get("total", sum(2 * count for count in COUNTS.values()))
    timestep_ms = values.get("timestep_ms", TIMESTEP_MS)
    held = dict(registry.SOURCED)
    held["flybody_flight_clips_total"] = dataclasses.replace(
        held["flybody_flight_clips_total"],
        value=total,
        quote=f"These datasets contained {total:g} individual flight trajectories",
    )
    held["flybody_control_timestep_paper"] = dataclasses.replace(
        held["flybody_control_timestep_paper"],
        value=timestep_ms,
        quote=f"a control time step of {timestep_ms:g} ms",
    )
    return held
