"""Tests for the Database S1 loader, ``mosquito_cfd.fly.load_muijres_s1`` (add-fly-data-loaders).

Spec requirement: "The Database S1 loader" (scenario "Valid spans are found and malformed
sequences refused"), with the shared loader scenarios run through ``build`` in
``tests/test_fly_loaders.py``. Every number is made up; the synthetic database copies the real
one's layout (structs, field names, shapes up to their lengths, stored dtypes), not its values.
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import zipfile
from pathlib import Path

import numpy as np
import pytest

from mosquito_cfd.fly import checks, sources
from mosquito_cfd.fly.extraction import ExtractionCache

SOURCE_ID = "muijres_2014_s1"
ARCHIVE = "1248955s1.zip"
MEMBER = "FRUITFLY_LOOMINGRESPONSE_DATABASE.mat"

T = 40  # samples on the time grid
S = 3  # sequences
N = 12  # robot samples per wingbeat
NF = 15  # robot rows of the padded frequency series
FORCE_LEVELS = 3
ROLL_LEVELS = 3
PITCH_LEVELS = 5

COMPONENTS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
FORCE_SUFFIXES = ("all", "freq", "stroke", "deviation", "rotation")
ROLL_PITCH_SUFFIXES = ("all", "stroke", "deviation", "rotation")
WING_ANGLES = ("stroke_L", "dev_L", "pitch_L", "stroke_R", "dev_R", "pitch_R")


def _traces(suffixes):
    return [
        f"{c}_norm_{s}{f}"
        for c in COMPONENTS
        for s in suffixes
        for f in ("", "_butterfilt")
    ]


@dataclasses.dataclass
class Database:
    """The synthetic database's variables, before they are written."""

    variables: dict

    def get(self, path):
        node = self.variables
        for part in path.strip("/").split("/"):
            node = node[part]
        return node

    def set(self, path, value):
        parts = path.strip("/").split("/")
        node = self.variables
        for part in parts[:-1]:
            node = node[part]
        node[parts[-1]] = value

    def drop(self, path):
        parts = path.strip("/").split("/")
        node = self.variables
        for part in parts[:-1]:
            node = node[part]
        del node[parts[-1]]


def _column(values, dtype=np.float64):
    return np.asarray(values, dtype=dtype).reshape(-1, 1)


def database() -> Database:
    """Return a synthetic Database S1 in the real file's layout, with made-up values."""
    rng = np.random.default_rng(7)
    t = (np.arange(T) - T // 2) / 1000.0
    pos = rng.normal(size=(T, S, 3))
    qbody = rng.normal(size=(T, S, 4))
    wings = {name: rng.normal(size=(T, S)) for name in WING_ANGLES}
    # Sequence 0 is padded with NaN at both ends, the wing span starting before the body span;
    # sequences 1 and 2 are valid throughout.
    pos[:5, 0], pos[-4:, 0] = np.nan, np.nan
    qbody[:5, 0], qbody[-4:, 0] = np.nan, np.nan
    for array in wings.values():
        array[:3, 0], array[-6:, 0] = np.nan, np.nan

    def robot(angles, time, level, levels, suffixes, padded=()):
        group = {name: rng.normal(size=(N, levels)) for name in angles}
        group[time] = _column(np.arange(N) / 1000.0)
        group[level] = _column(np.linspace(0.5, 1.5, levels))
        for name in _traces(suffixes):
            rows = NF if any(f"_{p}" in name for p in padded) else N
            group[name] = rng.normal(size=(rows, levels))
        return group

    force = robot(
        ("stroke", "deviation", "rotation"),
        "t_NOfreq",
        "force_norm",
        FORCE_LEVELS,
        FORCE_SUFFIXES,
        padded=("all", "freq"),
    )
    force["t_INCfreq"] = rng.normal(size=(NF, FORCE_LEVELS))
    roll = robot(
        tuple(f"{a}_{s}" for a in ("stroke", "deviation", "rotation") for s in "LR"),
        "t",
        "roll_accel_norm",
        ROLL_LEVELS,
        ROLL_PITCH_SUFFIXES,
    )
    pitch = robot(
        ("stroke", "deviation", "rotation"),
        "t",
        "pitch_accel_norm",
        PITCH_LEVELS,
        ROLL_PITCH_SUFFIXES,
    )
    wing_model = {
        f"{name}_{side}": rng.normal(size=shape)
        for name, shape in (
            ("chords", (6, 1)),
            ("x_mod", (7, 2)),
            ("y_mod", (7, 2)),
            ("z_mod", (7, 2)),
            ("y_sect", (3, 6)),
        )
        for side in "LR"
    }
    wing_model.update(
        length=np.array([[3.25]]),
        nr_sect=np.array([[6]], dtype=np.uint8),
        nr_timepoints=np.array([[11.0]]),
    )
    return Database(
        {
            "settings_variables": {
                "fps": np.array([[1250]], dtype=np.uint16),
                "strokeplane_angle": np.array([[-12.5]]),
                "ARwing_fly": np.array([[2.75]]),
                "Lbody": np.array([[0.00225]]),
                "Lwing": np.array([[0.00275]]),
                "Mfly": np.array([[1.5e-6]]),
                "cwing": np.array([[0.001]]),
                "g": np.array([[9.75]]),
                # The index fields are stored as integer-valued floats and as uint8.
                "seq": np.array(
                    [[20200101, 1], [20200101, 2], [20200102, 1]], dtype=np.float64
                ),
                "trigger_frame": np.array([[21.0]]),
                "frame_end": np.array([[40.0]]),
                "expansion": {
                    "HorPos": _column([0, 180, 0]),
                    "VerPos": _column([88, 88, 4]),
                    "maxangle": _column([30, 60, 150]),
                    "speed": _column([15, 30, 45]),
                    "stepwise": _column([0, 1, 1], dtype=np.uint8),
                    "poststim_OFF": _column([0, 0, 1]),
                },
            },
            "body_data": {
                "t": _column(t),
                "pos": pos,
                "qbody": qbody,
                "vel": rng.normal(size=(T, S, 3)),
            },
            "wing_data": {
                **wings,
                "wing_length_LnR": _column([2.5, 2.75, 3.0]),
                "joint_pos_L": rng.normal(size=(3, S)),
                "joint_pos_R": rng.normal(size=(3, S)),
            },
            "stimulus_data": {"teta": rng.normal(size=(T, S))},
            "wing_model": wing_model,
            "robotForcesTorques": {
                "ForceModulations": force,
                "RollModulations": roll,
                "PitchModulations": pitch,
            },
        }
    )


def _mat_bytes(db: Database) -> bytes:
    import scipy.io

    buffer = io.BytesIO()
    scipy.io.savemat(buffer, db.variables, format="5", oned_as="column")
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


def write(tmp_path: Path, db: Database, member: str | None = MEMBER):
    """Write ``db`` as the archive under ``tmp_path / SOURCE_ID``; return (dir, manifest)."""
    source_dir = tmp_path / SOURCE_ID
    source_dir.mkdir(parents=True)
    archive = source_dir / ARCHIVE
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr(member or "other.mat", _mat_bytes(db))
    return source_dir, _manifest(archive)


def build(tmp_path: Path, omit: str | None):
    """The synthetic builder the shared loader tests use."""
    from test_fly_loaders import Built

    db = database()
    source_dir, manifest = write(
        tmp_path, db, member=None if omit == MEMBER else MEMBER
    )
    stored = {
        "t": db.get("/body_data/t").reshape(-1),
        "teta": db.get("/stimulus_data/teta"),
        "wing_length_LnR": db.get("/wing_data/wing_length_LnR").reshape(-1),
    }
    return Built(
        source_dir=source_dir,
        manifest=manifest,
        file=ARCHIVE,
        member=MEMBER,
        stored=stored,
    )


def _load(tmp_path, db=None, cache=None):
    from mosquito_cfd.fly.load_muijres_s1 import LOADER

    source_dir, manifest = write(tmp_path, database() if db is None else db)
    return LOADER(source_dir=source_dir, manifest=manifest, cache=cache)


# ----------------------------------------------------------------------------------------------
# Values, spans and records
# ----------------------------------------------------------------------------------------------


def test_the_loader_names_its_source():
    from mosquito_cfd.fly import load_muijres_s1

    assert load_muijres_s1.SOURCE_ID == SOURCE_ID
    assert load_muijres_s1.LOADER is load_muijres_s1.load_muijres_s1


def test_values_are_returned_as_stored(tmp_path):
    db = database()
    result = _load(tmp_path, db)
    settings = result.settings
    assert settings.fps.shape == () and settings.fps == 1250
    assert settings.strokeplane_angle == -12.5
    np.testing.assert_array_equal(result.t, db.get("/body_data/t").reshape(-1))
    for group, prefix in (
        (result.force, "ForceModulations"),
        (result.roll, "RollModulations"),
        (result.pitch, "PitchModulations"),
    ):
        stored = db.get(f"/robotForcesTorques/{prefix}")
        assert set(type(group).array_fields()) == set(stored)
        for name, array in stored.items():
            expected = array.reshape(-1) if array.shape[1:] == (1,) else array
            np.testing.assert_array_equal(getattr(group, name), expected)
    stored = db.get("/wing_model")
    assert set(type(result.wing_model).array_fields()) == set(stored)
    np.testing.assert_array_equal(result.wing_model.x_mod_L, stored["x_mod_L"])
    assert result.wing_model.length.shape == ()


def test_the_padded_robot_series_keep_their_trailing_rows(tmp_path):
    result = _load(tmp_path)
    assert result.force.Fz_norm_all.shape == (NF, FORCE_LEVELS)
    assert result.force.Fz_norm_stroke.shape == (N, FORCE_LEVELS)
    assert result.force.t_INCfreq.shape == (NF, FORCE_LEVELS)


def test_valid_spans_are_found_with_their_start_index(tmp_path):
    db = database()
    result = _load(tmp_path, db)
    assert isinstance(result.sequences[0].pos, np.ndarray)
    first = result.sequences[0]
    assert first.body_start == 5 and first.pos.shape == (T - 9, 3)
    np.testing.assert_array_equal(first.pos, db.get("/body_data/pos")[5 : T - 4, 0])
    # The quaternion is returned in the file's order.
    np.testing.assert_array_equal(first.qbody, db.get("/body_data/qbody")[5 : T - 4, 0])
    assert first.wing_start == 3 and first.stroke_L.shape == (T - 9,)
    for name in WING_ANGLES:
        np.testing.assert_array_equal(
            getattr(first, name), db.get(f"/wing_data/{name}")[3 : T - 6, 0]
        )
    np.testing.assert_array_equal(first.seq, [20200101, 1])
    second = result.sequences[1]
    assert second.body_start == 0 and second.pos.shape == (T, 3)
    assert sorted(result.sequences) == [0, 1, 2]


@pytest.mark.parametrize(
    ("what", "label"),
    [
        pytest.param("all-nan", "all NaN", id="all-nan"),
        pytest.param("two-spans", "more than one span", id="two-spans"),
        pytest.param("two-wing-spans", "more than one span", id="two-wing-spans"),
        pytest.param("all-nan-wing", "wing fields are all NaN", id="all-nan-wing"),
    ],
)
def test_malformed_sequences_are_refused_naming_them(tmp_path, what, label):
    db = database()
    if what == "all-nan":
        db.get("/body_data/pos")[:, 1] = np.nan
    elif what == "all-nan-wing":
        db.get("/wing_data/pitch_L")[:, 1] = np.nan
    elif what == "two-spans":
        db.get("/body_data/qbody")[10, 2] = np.nan
    else:
        db.get("/wing_data/dev_R")[12, 2] = np.nan
    sequence = 1 if what in ("all-nan", "all-nan-wing") else 2
    seq = db.get("/settings_variables/seq")[sequence]
    with pytest.raises(ValueError, match=label) as raised:
        _load(tmp_path, db)
    assert f"sequence {sequence} (seq {int(seq[0])} {int(seq[1])})" in str(raised.value)


@pytest.mark.parametrize(
    "path",
    [
        "/settings_variables/fps",
        "/settings_variables/expansion/speed",
        "/body_data/t",
        "/body_data/qbody",
        "/wing_data/pitch_R",
        "/wing_data/wing_length_LnR",
        "/stimulus_data/teta",
        "/wing_model/y_sect_L",
        "/robotForcesTorques/ForceModulations/Fz_norm_all",
        "/robotForcesTorques/ForceModulations/t_INCfreq",
        "/robotForcesTorques/RollModulations/rotation_R",
        "/robotForcesTorques/PitchModulations/My_norm_stroke_butterfilt",
    ],
)
def test_a_missing_field_is_named(tmp_path, path):
    db = database()
    db.drop(path)
    with pytest.raises(ValueError, match=f"field {path} is missing"):
        _load(tmp_path, db)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        pytest.param("/body_data/t", _column(np.arange(T - 3) / 1000.0), id="t-short"),
        pytest.param(
            "/stimulus_data/teta", np.zeros((T, S - 1)), id="teta-one-sequence-short"
        ),
        pytest.param("/stimulus_data/teta", np.zeros((T + 2, S)), id="teta-long"),
        pytest.param(
            "/settings_variables/seq",
            _column([20200101.0, 20200101, 20200102]),
            id="seq-1-d",
        ),
        pytest.param("/wing_data/stroke_L", np.zeros((T - 1, S)), id="wing-short"),
        pytest.param("/body_data/qbody", np.ones((T + 1, S, 4)), id="qbody-long"),
        pytest.param("/settings_variables/seq", np.zeros((0, 2)), id="seq-empty"),
        pytest.param(
            "/robotForcesTorques/ForceModulations/force_norm",
            np.ones((1, FORCE_LEVELS)),
            id="force-norm-2-d",
        ),
        pytest.param(
            "/robotForcesTorques/ForceModulations/force_norm",
            np.ones(9),
            id="force-norm-one-level-per-column",
        ),
    ],
)
def test_a_field_that_does_not_fit_the_time_grid_or_the_sequences_is_named(
    tmp_path, path, value
):
    db = database()
    db.set(path, value)
    with pytest.raises(ValueError, match=f"{path}: its shape"):
        _load(tmp_path, db)


def test_fields_the_loader_does_not_read_may_be_absent(tmp_path):
    db = database()
    db.drop("/body_data/vel")
    db.drop("/wing_data/joint_pos_L")
    assert _load(tmp_path, db).t.shape == (T,)


# ----------------------------------------------------------------------------------------------
# The index cast
# ----------------------------------------------------------------------------------------------


def test_index_fields_are_cast_to_int64(tmp_path):
    result = _load(tmp_path)
    settings = result.settings
    for array in (
        settings.seq,
        settings.trigger_frame,
        settings.frame_end,
        settings.expansion.stepwise,
        settings.expansion.poststim_OFF,
        result.wing_model.nr_sect,
        result.wing_model.nr_timepoints,
        result.sequences[0].seq,
        result.sequences[0].body_start,
        result.sequences[0].wing_start,
    ):
        assert array.dtype == np.int64
    # Frame numbers are returned as stored, with no shift between counts from 1 and from 0.
    assert settings.trigger_frame == 21 and settings.frame_end == 40
    np.testing.assert_array_equal(settings.expansion.stepwise, [0, 1, 1])


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        pytest.param(
            "/settings_variables/trigger_frame", np.array([[21.5]]), id="fraction"
        ),
        pytest.param("/settings_variables/frame_end", np.array([[np.nan]]), id="nan"),
        pytest.param("/wing_model/nr_timepoints", np.array([[np.inf]]), id="infinity"),
        pytest.param(
            "/settings_variables/expansion/poststim_OFF",
            _column([0, 0.25, 1]),
            id="fraction-in-a-column",
        ),
    ],
)
def test_an_index_value_that_is_not_an_integer_raises_naming_the_field(
    tmp_path, path, bad
):
    db = database()
    db.set(path, bad)
    with pytest.raises(ValueError, match=f"{path}: an index field holds a value"):
        _load(tmp_path, db)


# ----------------------------------------------------------------------------------------------
# Frozen records, units and the cache
# ----------------------------------------------------------------------------------------------


def test_sequences_and_their_arrays_are_read_only(tmp_path):
    result = _load(tmp_path)
    with pytest.raises(TypeError):
        result.sequences[0] = result.sequences[1]
    with pytest.raises(ValueError):
        result.sequences[0].stroke_L[0] = 1.0
    with pytest.raises(ValueError):
        result.force.Fz_norm_all[0, 0] = 1.0
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.sequences[0].pos = None


def test_unit_of_refuses_the_unresolved_fields_and_returns_the_others():
    from mosquito_cfd.fly.load_muijres_s1 import (
        S1ForceModulations,
        S1RollModulations,
        S1Sequence,
        S1Settings,
    )

    for cls, field in (
        (S1Sequence, "pos"),
        (S1Settings, "strokeplane_angle"),
        (S1ForceModulations, "Fx_norm_all"),
        (S1RollModulations, "stroke_L"),
    ):
        with pytest.raises(ValueError, match="unresolved"):
            cls.unit_of(field)
    assert S1Sequence.unit_of("body_start") == ("1", "index")
    assert S1Sequence.unit_of("stroke_L") == ("rad", "check:s1_fly_wing_angles")
    assert S1ForceModulations.unit_of("stroke") == (
        "deg",
        "check:s1_robot_kinematics_table_s1",
    )


def test_the_bases_are_the_ones_the_requirement_lists():
    from mosquito_cfd.fly import load_muijres_s1 as s1

    units = "unresolved:muijres_s1_file_units"
    # The fields the passing checks' Settles lines list, each with its check.
    settled = {
        s1.S1Settings: {"fps": "s1_settings_vs_print"},
        s1.MuijresS1: {"t": "s1_settings_vs_print"},
        s1.S1ForceModulations: {
            "Fz_norm_all": "s1_robot_steady_force_weight",
            "stroke": "s1_robot_kinematics_table_s1",
            "deviation": "s1_robot_kinematics_table_s1",
            "rotation": "s1_robot_kinematics_table_s1",
            "t_NOfreq": "s1_robot_frequency",
        },
        s1.S1Sequence: {
            "qbody": "s1_body_pitch",
            **{name: "s1_fly_wing_angles" for name in WING_ANGLES},
        },
        s1.S1RollModulations: {},
        s1.S1PitchModulations: {},
        s1.S1WingModel: {},
        s1.S1Expansion: {},
    }
    for cls, fields in settled.items():
        assert {
            f: b.removeprefix("check:")
            for f, b in cls.BASIS.items()
            if b.startswith("check:")
        } == fields
        assert {b for b in cls.BASIS.values() if b.startswith("unresolved:")} <= {units}
    assert {f for f, b in s1.S1Settings.BASIS.items() if b == "index"} == {
        "seq",
        "trigger_frame",
        "frame_end",
    }
    assert {f for f, b in s1.S1Expansion.BASIS.items() if b == "index"} == {
        "stepwise",
        "poststim_OFF",
    }
    assert {f for f, b in s1.S1WingModel.BASIS.items() if b == "index"} == {
        "nr_sect",
        "nr_timepoints",
    }
    assert s1.S1Settings.BASIS["strokeplane_angle"] == units
    assert s1.S1Sequence.BASIS["pos"] == units


def test_the_provenance_names_the_archive_and_the_member_by_their_digests(tmp_path):
    from mosquito_cfd.fly.load_muijres_s1 import LOADER

    source_dir, manifest = write(tmp_path, database())
    archive = source_dir / ARCHIVE
    with zipfile.ZipFile(archive) as zipped:
        member_bytes = zipped.read(MEMBER)
    result = LOADER(source_dir=source_dir, manifest=manifest)
    assert [dict(entry) for entry in result.provenance] == [
        {
            "source_id": SOURCE_ID,
            "file": ARCHIVE,
            "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "member": MEMBER,
            "member_sha256": hashlib.sha256(member_bytes).hexdigest(),
        }
    ]


def test_the_member_is_extracted_into_the_cache_once(tmp_path):
    with ExtractionCache(tmp_path / "cache") as cache:
        first = _load(tmp_path / "a", cache=cache)
        held = list(cache.directory.rglob(MEMBER))
        assert len(held) == 1
        assert first.provenance[0]["member"] == MEMBER
    assert not cache.directory.exists()


def test_without_a_cache_nothing_is_left_behind(tmp_path, monkeypatch):
    import tempfile

    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    _load(tmp_path / "a")
    assert list(scratch.iterdir()) == []


# ----------------------------------------------------------------------------------------------
# The data tests: each check's committed record rebuilt on the data (skipped without it)
# ----------------------------------------------------------------------------------------------


def test_s1_settings_vs_print_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_settings_vs_print", fly_loaded) == []


def test_s1_robot_steady_force_weight_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_robot_steady_force_weight", fly_loaded) == []


def test_s1_robot_kinematics_table_s1_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_robot_kinematics_table_s1", fly_loaded) == []


def test_s1_robot_frequency_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_robot_frequency", fly_loaded) == []


def test_s1_fly_wing_angles_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_fly_wing_angles", fly_loaded) == []


def test_s1_body_pitch_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_body_pitch", fly_loaded) == []


def test_s1_robot_constant_offset_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_robot_constant_offset", fly_loaded) == []


def test_s1_robot_torque_slopes_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_robot_torque_slopes", fly_loaded) == []


def test_s1_robot_reynolds_reproduction_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_robot_reynolds_reproduction", fly_loaded) == []


def test_s1_robot_operating_point_on_data(fly_loaded):
    assert checks.rebuild_problems("s1_robot_operating_point", fly_loaded) == []
