"""Tests for the flybody loader, ``mosquito_cfd.fly.load_flybody`` (add-fly-data-loaders).

Spec requirement: "The flybody loader" (scenario "Malformed clip sets are refused"), with the
shared loader scenarios run through ``build`` in ``tests/test_fly_loaders.py``. Every number is
made up; the synthetic clip set copies the real one's layout (groups, dataset names, column
counts, stored dtypes), not its values. Its trajectory keys are not zero-padded, so that keys
sorted as text ("10" before "2") differ from keys in index order.
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import zipfile
from pathlib import Path

import h5py
import numpy as np
import pytest

from mosquito_cfd.fly import sources
from mosquito_cfd.fly.extraction import ExtractionCache

SOURCE_ID = "flybody_2025_figshare"
ARCHIVE = "datasets_flight-imitation.zip"
CLIPS = "flight-dataset_saccade-evasion_augmented.hdf5"
PATTERN = "wing_pattern_fmech.npy"
TYPES = (
    "evasion_original",
    "evasion_reflected",
    "saccade_original",
    "saccade_reflected",
)
PER_TYPE = 3  # clips per type: twelve in all, so the keys run past "9"
TIMESTEP = 0.00037  # seconds; made up


@dataclasses.dataclass
class ClipSet:
    """The synthetic clip set's contents, before they are written."""

    timestep: object
    trajectories: (
        dict  # key -> {"com_qpos": ..., "com_qvel": ..., "trajectory_type": ...}
    )
    type_indices: dict  # type -> array
    pattern: object


def clip_set() -> ClipSet:
    rng = np.random.default_rng(7)
    trajectories = {}
    type_indices = {}
    n = 0
    for kind in TYPES:
        members = []
        for _ in range(PER_TYPE):
            length = 5 + n
            trajectories[str(n)] = {
                "com_qpos": rng.normal(size=(length, 7)).astype(np.float32),
                "com_qvel": rng.normal(size=(length, 6)).astype(np.float32),
                "trajectory_type": kind,
            }
            members.append(n)
            n += 1
        type_indices[kind] = np.array(members, dtype=np.int64)
    pattern = rng.normal(size=(11, 3)).astype(np.float32)
    return ClipSet(np.float64(TIMESTEP), trajectories, type_indices, pattern)


def _hdf5_bytes(clips: ClipSet) -> bytes:
    buffer = io.BytesIO()
    with h5py.File(buffer, "w") as handle:
        if clips.timestep is not None:
            handle.create_dataset("timestep_seconds", data=clips.timestep)
        handle.create_dataset(
            "data_source_refs",
            data=["one", "two"],
            dtype=h5py.string_dtype(),
        )
        group = handle.create_group("trajectories")
        for key, fields in clips.trajectories.items():
            sub = group.create_group(key)
            for name, value in fields.items():
                if value is None:
                    continue
                if name == "trajectory_type" and isinstance(value, str):
                    sub.create_dataset(name, data=value, dtype=h5py.string_dtype())
                else:
                    sub.create_dataset(name, data=value)
        if clips.type_indices is not None:
            types = handle.create_group("trajectory_type_indices")
            for kind, indices in clips.type_indices.items():
                types.create_dataset(kind, data=indices)
    return buffer.getvalue()


def _npy_bytes(pattern) -> bytes:
    buffer = io.BytesIO()
    np.save(buffer, pattern, allow_pickle=True)
    return buffer.getvalue()


def _manifest(archive: Path):
    real = sources.load_sources()
    source = real[SOURCE_ID]
    data = archive.read_bytes()
    listed = dataclasses.replace(
        source.file(ARCHIVE), bytes=len(data), sha256=hashlib.sha256(data).hexdigest()
    )
    replaced = dataclasses.replace(source, files=(listed,))
    return sources.Manifest(
        {**{k: v for k, v in real.items() if k != SOURCE_ID}, SOURCE_ID: replaced},
        dict(real.not_obtained),
    )


def write(tmp_path: Path, clips: ClipSet, omit: str | None = None):
    """Write ``clips`` as the archive under ``tmp_path / SOURCE_ID``; return (dir, manifest)."""
    source_dir = tmp_path / SOURCE_ID
    source_dir.mkdir(parents=True)
    archive = source_dir / ARCHIVE
    with zipfile.ZipFile(archive, "w") as zipped:
        if omit != CLIPS:
            zipped.writestr(CLIPS, _hdf5_bytes(clips))
        if omit != PATTERN:
            zipped.writestr(PATTERN, _npy_bytes(clips.pattern))
        zipped.writestr("readme.txt", "made up")
    return source_dir, _manifest(archive)


def build(tmp_path: Path, omit: str | None):
    """The synthetic builder the shared loader tests use."""
    from test_fly_loaders import Built

    clips = clip_set()
    source_dir, manifest = write(tmp_path, clips, omit=omit)
    return Built(
        source_dir=source_dir,
        manifest=manifest,
        file=ARCHIVE,
        member=CLIPS,
        stored={
            "timestep_seconds": np.asarray(clips.timestep),
            "wing_pattern": clips.pattern,
        },
    )


def _load(tmp_path, clips=None, cache=None):
    from mosquito_cfd.fly.load_flybody import LOADER

    source_dir, manifest = write(tmp_path, clip_set() if clips is None else clips)
    return LOADER(source_dir=source_dir, manifest=manifest, cache=cache)


# ----------------------------------------------------------------------------------------------
# Values, order and records
# ----------------------------------------------------------------------------------------------


def test_the_loader_names_its_source():
    from mosquito_cfd.fly import load_flybody

    assert load_flybody.SOURCE_ID == SOURCE_ID
    assert load_flybody.LOADER is load_flybody.load_flybody_clips


def test_values_are_returned_as_stored(tmp_path):
    clips = clip_set()
    result = _load(tmp_path, clips)
    assert result.timestep_seconds.shape == ()
    assert result.timestep_seconds == clips.timestep
    np.testing.assert_array_equal(result.wing_pattern, clips.pattern)
    assert result.wing_pattern.dtype == clips.pattern.dtype
    for key, fields in clips.trajectories.items():
        clip = result.clips[int(key)]
        qpos, qvel = fields["com_qpos"], fields["com_qvel"]
        np.testing.assert_array_equal(clip.positions, qpos[:, :3])
        np.testing.assert_array_equal(clip.quaternions, qpos[:, 3:])
        np.testing.assert_array_equal(clip.linear_velocity, qvel[:, :3])
        np.testing.assert_array_equal(clip.angular_velocity, qvel[:, 3:])
        assert clip.positions.dtype == np.float32
        assert clip.trajectory_type == fields["trajectory_type"]
        assert type(clip.trajectory_type) is str
    for kind, indices in clips.type_indices.items():
        held = getattr(result.type_indices, kind)
        np.testing.assert_array_equal(held, indices)
        assert held.dtype == np.int64


def test_trajectories_are_returned_in_index_order(tmp_path):
    result = _load(tmp_path)
    assert list(result.clips) == list(range(len(TYPES) * PER_TYPE))


def test_a_type_index_stored_as_integral_floats_is_cast_to_int64(tmp_path):
    clips = clip_set()
    clips.type_indices["saccade_original"] = clips.type_indices[
        "saccade_original"
    ].astype(np.float64)
    result = _load(tmp_path, clips)
    assert result.type_indices.saccade_original.dtype == np.int64


def _zero_length(clips):
    clips.trajectories["4"]["com_qpos"] = np.zeros((0, 7), np.float32)
    clips.trajectories["4"]["com_qvel"] = np.zeros((0, 6), np.float32)


def _missing_trajectory(clips):
    clips.type_indices["evasion_reflected"] = np.array([3, 4, 5, 99], dtype=np.int64)


def _untyped(clips):
    clips.type_indices["saccade_reflected"] = np.array([9, 10], dtype=np.int64)


def _two_types(clips):
    clips.type_indices["saccade_reflected"] = np.array([9, 10, 11, 2], dtype=np.int64)


def _short_velocity(clips):
    clips.trajectories["6"]["com_qvel"] = clips.trajectories["6"]["com_qvel"][:-1]


def _six_position_columns(clips):
    clips.trajectories["6"]["com_qpos"] = clips.trajectories["6"]["com_qpos"][:, :6]


def _five_velocity_columns(clips):
    clips.trajectories["6"]["com_qvel"] = clips.trajectories["6"]["com_qvel"][:, :5]


def _not_a_key(clips):
    clips.trajectories["x1"] = clips.trajectories.pop("11")
    clips.type_indices["saccade_reflected"] = np.array([9, 10], dtype=np.int64)


def _non_ascii_key(clips):
    # An Arabic-Indic digit one, which int() reads as 1 although the key is not "1".
    clips.trajectories[chr(0x661) + "1"] = clips.trajectories.pop("11")


def _unknown_type(clips):
    clips.type_indices["walking"] = np.array([], dtype=np.int64)


def _fractional_index(clips):
    clips.type_indices["evasion_original"] = np.array([0.0, 1.5, 2.0])


def _non_text_type(clips):
    clips.trajectories["2"]["trajectory_type"] = np.int64(3)


@pytest.mark.parametrize(
    ("malform", "named"),
    [
        (_zero_length, "trajectory 4"),
        (_missing_trajectory, "trajectory 99"),
        (_untyped, "trajectory 11"),
        (_two_types, "trajectory 2"),
        (_short_velocity, "trajectory 6"),
        (_six_position_columns, "trajectory 6"),
        (_five_velocity_columns, "trajectory 6"),
        (_not_a_key, "x1: the key is not a trajectory number"),
        (_non_ascii_key, "the key is not a trajectory number"),
        (_unknown_type, "walking"),
        (_fractional_index, "evasion_original"),
        (_non_text_type, "trajectory 2"),
    ],
    ids=[
        "zero-length",
        "index-to-missing",
        "untyped",
        "two-types",
        "velocity-length",
        "position-columns",
        "velocity-columns",
        "key-not-an-integer",
        "key-not-ascii-digits",
        "unknown-type",
        "fractional-index",
        "type-not-text",
    ],
)
def test_malformed_clip_sets_are_refused_naming_the_clip_or_index(
    tmp_path, malform, named
):
    clips = clip_set()
    malform(clips)
    with pytest.raises(ValueError, match=named):
        _load(tmp_path, clips)


def _drop_timestep(clips):
    clips.timestep = None


def _drop_qpos(clips):
    clips.trajectories["3"]["com_qpos"] = None


def _drop_qvel(clips):
    clips.trajectories["3"]["com_qvel"] = None


def _drop_type(clips):
    clips.trajectories["3"]["trajectory_type"] = None


def _drop_indices(clips):
    clips.type_indices = None


@pytest.mark.parametrize(
    ("drop", "named"),
    [
        (_drop_timestep, "/timestep_seconds"),
        (_drop_qpos, "/trajectories/3/com_qpos"),
        (_drop_qvel, "/trajectories/3/com_qvel"),
        (_drop_type, "/trajectories/3/trajectory_type"),
        (_drop_indices, "/trajectory_type_indices"),
    ],
    ids=["timestep", "com_qpos", "com_qvel", "trajectory_type", "type-indices"],
)
def test_a_missing_field_is_named(tmp_path, drop, named):
    clips = clip_set()
    drop(clips)
    with pytest.raises(ValueError, match=named):
        _load(tmp_path, clips)


def test_a_missing_wing_pattern_member_is_named(tmp_path):
    from mosquito_cfd.fly.load_flybody import LOADER

    source_dir, manifest = write(tmp_path, clip_set(), omit=PATTERN)
    with pytest.raises(ValueError, match=PATTERN):
        LOADER(source_dir=source_dir, manifest=manifest)


def test_a_pickled_wing_pattern_is_refused_naming_it(tmp_path):
    clips = clip_set()
    clips.pattern = np.array([{"made": "up"}, None], dtype=object)
    with pytest.raises(ValueError, match=PATTERN):
        _load(tmp_path, clips)


def test_clips_and_their_arrays_are_read_only(tmp_path):
    result = _load(tmp_path)
    with pytest.raises(TypeError):
        result.clips[0] = result.clips[1]
    with pytest.raises(ValueError):
        result.clips[0].positions[0, 0] = 1.0
    with pytest.raises(ValueError):
        result.type_indices.evasion_original[0] = 5
    with pytest.raises(ValueError):
        result.wing_pattern[0, 0] = 1.0
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.clips[0].positions = None


def test_unit_of_refuses_the_unresolved_fields_and_returns_the_others():
    from mosquito_cfd.fly.load_flybody import (
        FlybodyClip,
        FlybodyClips,
        FlybodyTypeIndices,
    )

    for cls, field in (
        (FlybodyClip, "quaternions"),
        (FlybodyClip, "linear_velocity"),
        (FlybodyClip, "angular_velocity"),
        (FlybodyClips, "timestep_seconds"),
        (FlybodyClips, "wing_pattern"),
    ):
        with pytest.raises(ValueError, match="unresolved"):
            cls.unit_of(field)
    assert FlybodyClip.unit_of("positions") == (
        "cm",
        "statement:flybody_clip_position_unit",
    )
    assert FlybodyTypeIndices.unit_of("saccade_reflected") == ("1", "index")


def test_the_bases_and_units_are_the_ones_the_requirement_lists():
    from mosquito_cfd.fly import load_flybody as fb

    units = "unresolved:flybody_2025_file_units"
    assert dict(fb.FlybodyClip.BASIS) == {
        "positions": "statement:flybody_clip_position_unit",
        "quaternions": units,
        "linear_velocity": units,
        "angular_velocity": units,
    }
    assert dict(fb.FlybodyClip.UNITS) == {
        "positions": "cm",
        "quaternions": "1",
        "linear_velocity": "cm/s",
        "angular_velocity": "rad/s",
    }
    assert dict(fb.FlybodyClips.BASIS) == {
        "timestep_seconds": units,
        "wing_pattern": units,
    }
    assert dict(fb.FlybodyClips.UNITS) == {
        "timestep_seconds": "s",
        "wing_pattern": "rad",
    }
    assert dict(fb.FlybodyTypeIndices.BASIS) == {kind: "index" for kind in TYPES}
    assert dict(fb.FlybodyTypeIndices.UNITS) == {kind: "1" for kind in TYPES}


def test_the_provenance_names_the_archive_and_both_members_by_their_digests(tmp_path):
    from mosquito_cfd.fly.load_flybody import LOADER

    source_dir, manifest = write(tmp_path, clip_set())
    archive = source_dir / ARCHIVE
    with zipfile.ZipFile(archive) as zipped:
        held = {name: zipped.read(name) for name in (CLIPS, PATTERN)}
    result = LOADER(source_dir=source_dir, manifest=manifest)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert [dict(entry) for entry in result.provenance] == [
        {
            "source_id": SOURCE_ID,
            "file": ARCHIVE,
            "sha256": digest,
            "member": name,
            "member_sha256": hashlib.sha256(held[name]).hexdigest(),
        }
        for name in (CLIPS, PATTERN)
    ]


def test_each_member_is_extracted_into_the_cache_once(tmp_path):
    with ExtractionCache(tmp_path / "cache") as cache:
        _load(tmp_path / "a", cache=cache)
        for name in (CLIPS, PATTERN):
            assert len(list(cache.directory.rglob(name))) == 1
    assert not cache.directory.exists()


def test_without_a_cache_nothing_is_left_behind(tmp_path, monkeypatch):
    import tempfile

    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    _load(tmp_path / "a")
    assert list(scratch.iterdir()) == []


# ----------------------------------------------------------------------------------------------
# On the data (skipped without it)
# ----------------------------------------------------------------------------------------------


def test_the_clip_set_loads_with_every_trajectory_typed_once(fly_loaded):
    result = fly_loaded["load_flybody"]
    typed = sorted(int(n) for kind in TYPES for n in getattr(result.type_indices, kind))
    assert typed == list(result.clips)
