"""The flybody loader: the flight clips of the flybody datasets (``flybody_2025_figshare``).

The archive ``datasets_flight-imitation.zip`` holds the HDF5 clip set and the wing pattern
``wing_pattern_fmech.npy``. The loader verifies the archive, takes both members through
``extract_members`` (or the session's extraction cache), opens the clip set with
``describe.open_hdf5`` and the pattern with ``numpy.load`` without pickles, and returns the
fields the flybody loader requirement names, in the unit the files hold them in.

Each trajectory's ``com_qpos`` is returned as positions and a quaternion (stored order
``w, x, y, z``), and its ``com_qvel`` as linear and angular velocity. The positions' unit rests
on the code statement ``flybody_clip_position_unit``; every other field takes the units finding
``flybody_2025_file_units`` until a check settles it, and the type indices take ``index``.
Trajectories are returned in index order, keyed by their number.
"""

from __future__ import annotations

import dataclasses
import hashlib
import tempfile
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

import numpy as np

from mosquito_cfd.fly import describe, identify, paths, sources
from mosquito_cfd.fly.extraction import ExtractionCache
from mosquito_cfd.fly.results import LoadedResult

SOURCE_ID = "flybody_2025_figshare"
ARCHIVE = "datasets_flight-imitation.zip"
CLIPS = "flight-dataset_saccade-evasion_augmented.hdf5"
PATTERN = "wing_pattern_fmech.npy"

FILE_UNITS = "unresolved:flybody_2025_file_units"
POSITION_UNIT = "statement:flybody_clip_position_unit"
INDEX = "index"

TYPES = (
    "evasion_original",
    "evasion_reflected",
    "saccade_original",
    "saccade_reflected",
)


def _frozen(cls: type) -> type:
    return dataclasses.dataclass(frozen=True)(cls)


@_frozen
class FlybodyClip(LoadedResult):
    """One trajectory: its ``com_qpos`` and ``com_qvel`` split by part, and its type."""

    positions: np.ndarray
    quaternions: np.ndarray
    linear_velocity: np.ndarray
    angular_velocity: np.ndarray
    trajectory_type: str

    UNITS = MappingProxyType(
        {
            "positions": "cm",
            "quaternions": "1",
            "linear_velocity": "cm/s",
            "angular_velocity": "rad/s",
        }
    )
    BASIS = MappingProxyType(
        {
            "positions": POSITION_UNIT,
            "quaternions": FILE_UNITS,
            "linear_velocity": FILE_UNITS,
            "angular_velocity": FILE_UNITS,
        }
    )
    FILE_OF = MappingProxyType({})


@_frozen
class FlybodyTypeIndices(LoadedResult):
    """/trajectory_type_indices: the trajectory numbers of each type."""

    evasion_original: np.ndarray
    evasion_reflected: np.ndarray
    saccade_original: np.ndarray
    saccade_reflected: np.ndarray

    UNITS = MappingProxyType({kind: "1" for kind in TYPES})
    BASIS = MappingProxyType({kind: INDEX for kind in TYPES})
    FILE_OF = MappingProxyType({})


@_frozen
class FlybodyClips(LoadedResult):
    """The flybody loader's result."""

    timestep_seconds: np.ndarray
    clips: Mapping[int, FlybodyClip]
    type_indices: FlybodyTypeIndices
    wing_pattern: np.ndarray
    provenance: tuple

    UNITS = MappingProxyType({"timestep_seconds": "s", "wing_pattern": "rad"})
    BASIS = MappingProxyType(
        {"timestep_seconds": FILE_UNITS, "wing_pattern": FILE_UNITS}
    )
    FILE_OF = MappingProxyType({})


# ----------------------------------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------------------------------


def _owned(array: np.ndarray) -> np.ndarray:
    """Return a read-only copy that owns its data."""
    copy = np.array(array, copy=True)
    copy.setflags(write=False)
    return copy


def _index(array: np.ndarray, name: str) -> np.ndarray:
    """Return ``array`` as int64, refusing a value that is not an integer."""
    if array.dtype.kind in "iu":
        return _owned(array.astype(np.int64))
    if (
        array.dtype.kind != "f"
        or not np.all(np.isfinite(array))
        or not np.array_equal(array, np.round(array))
    ):
        raise ValueError(f"{name}: an index field holds a value that is not an integer")
    return _owned(array.astype(np.int64))


def _text(value, label: str) -> str:
    """Return a stored text scalar as ``str``, or raise naming the trajectory."""
    if isinstance(value, np.ndarray) and value.shape == ():
        value = value[()]
    if isinstance(value, bytes):
        return value.decode("utf-8")
    if isinstance(value, str):
        return value
    raise ValueError(f"{label}: its trajectory_type is not text")


def _keys(handle: describe.GuardedHdf5) -> list[tuple[int, str]]:
    """Return each trajectory's number and key, in index order, refusing a key that is not one."""
    held = []
    for key in handle.names("/trajectories"):
        if not (key.isascii() and key.isdigit()):
            raise ValueError(f"/trajectories/{key}: the key is not a trajectory number")
        held.append((int(key), key))
    return sorted(held)


def _clip(handle: describe.GuardedHdf5, number: int, key: str) -> FlybodyClip:
    label = f"trajectory {number}"
    qpos = handle.read(f"/trajectories/{key}/com_qpos")
    qvel = handle.read(f"/trajectories/{key}/com_qvel")
    kind = _text(handle.read(f"/trajectories/{key}/trajectory_type"), label)
    if qpos.ndim != 2 or qpos.shape[1] != 7:
        raise ValueError(f"{label}: com_qpos does not hold seven columns")
    if qvel.ndim != 2 or qvel.shape[1] != 6:
        raise ValueError(f"{label}: com_qvel does not hold six columns")
    if qpos.shape[0] == 0:
        raise ValueError(f"{label}: the clip has no samples")
    if qvel.shape[0] != qpos.shape[0]:
        raise ValueError(f"{label}: com_qpos and com_qvel differ in length")
    return FlybodyClip(
        positions=_owned(qpos[:, :3]),
        quaternions=_owned(qpos[:, 3:]),
        linear_velocity=_owned(qvel[:, :3]),
        angular_velocity=_owned(qvel[:, 3:]),
        trajectory_type=kind,
    )


def _type_indices(
    handle: describe.GuardedHdf5, numbers: list[int]
) -> FlybodyTypeIndices:
    prefix = "/trajectory_type_indices"
    stored = handle.names(prefix)
    unknown = sorted(set(stored) - set(TYPES))
    if unknown:
        raise ValueError(f"{prefix}: unknown trajectory types {', '.join(unknown)}")
    indices = {
        kind: _index(handle.read(f"{prefix}/{kind}").reshape(-1), f"{prefix}/{kind}")
        for kind in TYPES
    }
    held = set(numbers)
    typed: dict[int, str] = {}
    for kind, values in indices.items():
        for value in values.tolist():
            if value not in held:
                raise ValueError(
                    f"{prefix}/{kind}: names trajectory {value}, which is missing"
                )
            if value in typed:
                raise ValueError(
                    f"trajectory {value}: it is in two types, {typed[value]} and {kind}"
                )
            typed[value] = kind
    for number in numbers:
        if number not in typed:
            raise ValueError(f"trajectory {number}: it is in no type")
    return FlybodyTypeIndices(**indices)


def _clip_set(
    path: Path,
) -> tuple[np.ndarray, Mapping[int, FlybodyClip], FlybodyTypeIndices]:
    with describe.open_hdf5(path) as handle:
        timestep = _owned(handle.read("/timestep_seconds"))
        keys = _keys(handle)
        clips = {number: _clip(handle, number, key) for number, key in keys}
        type_indices = _type_indices(handle, [number for number, _ in keys])
    return timestep, MappingProxyType(clips), type_indices


def _pattern(path: Path) -> np.ndarray:
    try:
        return _owned(np.load(path, allow_pickle=False))
    except ValueError as error:
        raise ValueError(f"{PATTERN}: refused: {error}") from None


def _members(
    archive: Path, cache: ExtractionCache | None, workdir: Path | None
) -> list[Path]:
    held = []
    for name in (CLIPS, PATTERN):
        try:
            if cache is not None:
                held.append(cache.member(archive, name))
            else:
                held.append(identify.extract_members(archive, [name], workdir)[0])
        except KeyError:
            raise ValueError(f"{ARCHIVE}: member {name} is missing") from None
    return held


def load_flybody_clips(
    source_dir: Path | str | None = None,
    manifest: Mapping[str, sources.Source] | None = None,
    cache: ExtractionCache | None = None,
) -> FlybodyClips:
    """Load the flybody flight clips and wing pattern after verifying their archive.

    Args:
        source_dir: The directory holding the archive; ``paths.source_dir(SOURCE_ID)`` when
            omitted.
        manifest: The sources manifest; ``sources.load_sources()`` when omitted.
        cache: The session's extraction cache; without one the members are extracted into a
            temporary directory removed before returning.

    Raises:
        ValueError: When the archive fails verification; a member or a field is missing; a
            trajectory key is not a number; a clip has no samples, or its ``com_qpos`` and
            ``com_qvel`` do not hold seven and six columns of one length; a type index names a
            missing trajectory, a trajectory is in no type or in two, or a type is unknown; an
            index holds a non-integer; or the wing pattern holds pickled objects.
    """
    source_dir = paths.source_dir(SOURCE_ID) if source_dir is None else Path(source_dir)
    manifest = sources.load_sources() if manifest is None else manifest
    source = manifest[SOURCE_ID]
    archive = sources.verify_file(source, ARCHIVE, source_dir)
    with tempfile.TemporaryDirectory(prefix="fly-flybody-") as scratch:
        clips_path, pattern_path = _members(
            archive, cache, None if cache is not None else Path(scratch)
        )
        timestep, clips, type_indices = _clip_set(clips_path)
        wing_pattern = _pattern(pattern_path)
        provenance = tuple(
            MappingProxyType(
                {
                    "source_id": SOURCE_ID,
                    "file": ARCHIVE,
                    "sha256": source.file(ARCHIVE).sha256,
                    "member": member.name,
                    "member_sha256": hashlib.sha256(member.read_bytes()).hexdigest(),
                }
            )
            for member in (clips_path, pattern_path)
        )
    return FlybodyClips(
        timestep_seconds=timestep,
        clips=clips,
        type_indices=type_indices,
        wing_pattern=wing_pattern,
        provenance=provenance,
    )


LOADER = load_flybody_clips
