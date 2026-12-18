"""The Database S1 loader: Muijres et al. 2014's looming-response database (``muijres_2014_s1``).

The archive ``1248955s1.zip`` holds one MATLAB v5 file. The loader verifies the archive, takes
that one member through ``extract_members`` (or the session's extraction cache), opens it with
``describe.open_mat5`` and returns the fields the Database S1 loader requirement names, in the
unit the file holds them in.

The file carries no unit strings. A field that a passing Database S1 check lists on its Settles
line names that check as its basis; any other field names ``muijres_s1_file_units``, and integer
labels, frame numbers and flags take ``index``. MATLAB column vectors (``N x 1``) are returned as 1-d arrays and 1 x 1 settings as 0-d
arrays; every other array keeps its stored shape, and every array keeps its stored values.

For each sequence, the body fields (``pos`` and ``qbody``) and the six wing angles are each
returned over their valid (non-NaN) span, with the span's start index on the file's time grid.
Frame numbers are returned as stored, counted from 1 as MATLAB counts.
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

SOURCE_ID = "muijres_2014_s1"
ARCHIVE = "1248955s1.zip"
MEMBER = "FRUITFLY_LOOMINGRESPONSE_DATABASE.mat"

FILE_UNITS = "unresolved:muijres_s1_file_units"
INDEX = "index"

# The checks that settle a field's unit and reading (each lists the field on its Settles line).
SETTINGS_CHECK = "check:s1_settings_vs_print"
STEADY_FORCE_CHECK = "check:s1_robot_steady_force_weight"
TABLE_S1_CHECK = "check:s1_robot_kinematics_table_s1"
FREQUENCY_CHECK = "check:s1_robot_frequency"
WING_ANGLES_CHECK = "check:s1_fly_wing_angles"
BODY_PITCH_CHECK = "check:s1_body_pitch"

# The robot's force and torque components and, per group, the suffixes each is stored with.
_COMPONENTS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
_BY_PART = ("stroke", "deviation", "rotation")
_FORCE_SUFFIXES = (
    "all",
    "freq",
    *_BY_PART,
)
_ROLL_PITCH_SUFFIXES = ("all", *_BY_PART)


def _traces(suffixes: tuple[str, ...]) -> tuple[str, ...]:
    """Return every ``<component>_norm_<suffix>`` name with its Butterworth-filtered twin."""
    return tuple(
        f"{component}_norm_{suffix}{filtered}"
        for component in _COMPONENTS
        for suffix in suffixes
        for filtered in ("", "_butterfilt")
    )


def _frozen(cls: type) -> type:
    return dataclasses.dataclass(frozen=True)(cls)


def _record(
    name: str, fields: Mapping[str, tuple[str, str]], doc: str
) -> type[LoadedResult]:
    """Make a frozen record class of array fields, each with its (unit, basis)."""
    cls = dataclasses.make_dataclass(
        name,
        [(field, np.ndarray) for field in fields],
        bases=(LoadedResult,),
        frozen=True,
        namespace={
            "__doc__": doc,
            "__module__": __name__,
            "UNITS": MappingProxyType({f: unit for f, (unit, _) in fields.items()}),
            "BASIS": MappingProxyType({f: basis for f, (_, basis) in fields.items()}),
            "FILE_OF": MappingProxyType({}),
        },
    )
    return cls


def _robot_fields(
    angles: tuple[str, ...], angle_basis: str, time: str, level: str, suffixes
) -> dict[str, tuple[str, str]]:
    fields = {name: ("deg", angle_basis) for name in angles}
    fields[time] = ("s", FILE_UNITS)
    fields[level] = ("deg", FILE_UNITS) if level != "force_norm" else ("1", FILE_UNITS)
    fields.update({name: ("1", FILE_UNITS) for name in _traces(suffixes)})
    return fields


_FORCE_FIELDS = _robot_fields(
    _BY_PART, TABLE_S1_CHECK, "t_NOfreq", "force_norm", _FORCE_SUFFIXES
)
_FORCE_FIELDS["t_NOfreq"] = ("s", FREQUENCY_CHECK)
_FORCE_FIELDS["Fz_norm_all"] = ("1", STEADY_FORCE_CHECK)
_FORCE_FIELDS["t_INCfreq"] = ("s", FILE_UNITS)
S1ForceModulations = _record(
    "S1ForceModulations",
    _FORCE_FIELDS,
    "/robotForcesTorques/ForceModulations: the steady and linear-acceleration robot series.",
)
S1PitchModulations = _record(
    "S1PitchModulations",
    _robot_fields(_BY_PART, FILE_UNITS, "t", "pitch_accel_norm", _ROLL_PITCH_SUFFIXES),
    "/robotForcesTorques/PitchModulations: the pitch-acceleration robot series.",
)
S1RollModulations = _record(
    "S1RollModulations",
    _robot_fields(
        tuple(f"{part}_{side}" for part in _BY_PART for side in ("L", "R")),
        FILE_UNITS,
        "t",
        "roll_accel_norm",
        _ROLL_PITCH_SUFFIXES,
    ),
    "/robotForcesTorques/RollModulations: the roll-acceleration robot series.",
)
S1WingModel = _record(
    "S1WingModel",
    {
        **{
            f"{name}_{side}": ("mm", FILE_UNITS)
            for name in ("chords", "x_mod", "y_mod", "z_mod", "y_sect")
            for side in ("L", "R")
        },
        "length": ("mm", FILE_UNITS),
        "nr_sect": ("1", INDEX),
        "nr_timepoints": ("1", INDEX),
    },
    "/wing_model: the wing outline and section stations.",
)
S1Expansion = _record(
    "S1Expansion",
    {
        "HorPos": ("deg", FILE_UNITS),
        "VerPos": ("deg", FILE_UNITS),
        "maxangle": ("deg", FILE_UNITS),
        "speed": ("1", FILE_UNITS),
        "stepwise": ("1", INDEX),
        "poststim_OFF": ("1", INDEX),
    },
    "/settings_variables/expansion: the looming stimulus settings, one value per sequence.",
)


@_frozen
class S1Settings(LoadedResult):
    """/settings_variables, the expansion settings held as a record."""

    fps: np.ndarray
    strokeplane_angle: np.ndarray
    ARwing_fly: np.ndarray
    Lbody: np.ndarray
    Lwing: np.ndarray
    Mfly: np.ndarray
    cwing: np.ndarray
    g: np.ndarray
    seq: np.ndarray
    trigger_frame: np.ndarray
    frame_end: np.ndarray
    expansion: S1Expansion

    UNITS = MappingProxyType(
        {
            "fps": "fps",
            "strokeplane_angle": "deg",
            "ARwing_fly": "1",
            "Lbody": "m",
            "Lwing": "m",
            "Mfly": "kg",
            "cwing": "m",
            "g": "m/s^2",
            "seq": "1",
            "trigger_frame": "1",
            "frame_end": "1",
        }
    )
    BASIS = MappingProxyType(
        {
            "fps": SETTINGS_CHECK,
            **{
                name: FILE_UNITS
                for name in (
                    "strokeplane_angle",
                    "ARwing_fly",
                    "Lbody",
                    "Lwing",
                    "Mfly",
                    "cwing",
                    "g",
                )
            },
            "seq": INDEX,
            "trigger_frame": INDEX,
            "frame_end": INDEX,
        }
    )
    FILE_OF = MappingProxyType({})


_WING_ANGLES = tuple(f"{a}_{s}" for s in ("L", "R") for a in ("stroke", "dev", "pitch"))


@_frozen
class S1Sequence(LoadedResult):
    """One sequence: its ``seq`` row, and its body and wing fields over their valid spans."""

    seq: np.ndarray
    body_start: np.ndarray
    pos: np.ndarray
    qbody: np.ndarray
    wing_start: np.ndarray
    stroke_L: np.ndarray
    dev_L: np.ndarray
    pitch_L: np.ndarray
    stroke_R: np.ndarray
    dev_R: np.ndarray
    pitch_R: np.ndarray

    UNITS = MappingProxyType(
        {
            "seq": "1",
            "body_start": "1",
            "pos": "m",
            "qbody": "1",
            "wing_start": "1",
            **{name: "rad" for name in _WING_ANGLES},
        }
    )
    BASIS = MappingProxyType(
        {
            "seq": INDEX,
            "body_start": INDEX,
            "pos": FILE_UNITS,
            "qbody": BODY_PITCH_CHECK,
            "wing_start": INDEX,
            **{name: WING_ANGLES_CHECK for name in _WING_ANGLES},
        }
    )
    FILE_OF = MappingProxyType({})


@_frozen
class MuijresS1(LoadedResult):
    """The Database S1 loader's result."""

    settings: S1Settings
    t: np.ndarray
    sequences: Mapping[int, S1Sequence]
    wing_length_LnR: np.ndarray
    teta: np.ndarray
    force: S1ForceModulations
    roll: S1RollModulations
    pitch: S1PitchModulations
    wing_model: S1WingModel
    provenance: tuple

    UNITS = MappingProxyType({"t": "s", "wing_length_LnR": "mm", "teta": "deg"})
    BASIS = MappingProxyType(
        {"t": SETTINGS_CHECK, "wing_length_LnR": FILE_UNITS, "teta": FILE_UNITS}
    )
    FILE_OF = MappingProxyType({})


# ----------------------------------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------------------------------


def _field(variables: Mapping, path: str) -> np.ndarray:
    """Return the stored array at ``path`` (``/struct/.../name``), or raise naming it."""
    parts = path.strip("/").split("/")
    if parts[0] not in variables:
        raise ValueError(f"{MEMBER}: field {path} is missing")
    node = variables[parts[0]]
    for part in parts[1:]:
        names = getattr(getattr(node, "dtype", None), "names", None)
        if not names or part not in names or node.size != 1:
            raise ValueError(f"{MEMBER}: field {path} is missing")
        node = node.flat[0][part]
    if not isinstance(node, np.ndarray) or node.dtype.names or node.dtype == object:
        raise ValueError(f"{MEMBER}: field {path} is not a numeric array")
    return node


def _owned(array: np.ndarray) -> np.ndarray:
    """Return a read-only copy that owns its data."""
    copy = np.array(array, copy=True)
    copy.setflags(write=False)
    return copy


def _shaped(array: np.ndarray) -> np.ndarray:
    """Return a 1 x 1 array as 0-d and an N x 1 array as 1-d; any other shape as stored."""
    if array.shape == (1, 1):
        return array.reshape(())
    if array.ndim == 2 and array.shape[1] == 1:
        return array.reshape(array.shape[0])
    return array


def _value(variables: Mapping, path: str) -> np.ndarray:
    return _owned(_shaped(_field(variables, path)))


def _index(array: np.ndarray, name: str) -> np.ndarray:
    """Return ``array`` as int64, refusing a value that is not an integer."""
    if array.dtype.kind in "iu":
        return _owned(array.astype(np.int64))
    if array.dtype.kind != "f" or not np.all(np.isfinite(array)):
        raise ValueError(f"{name}: an index field holds a value that is not an integer")
    if not np.array_equal(array, np.round(array)):
        raise ValueError(f"{name}: an index field holds a value that is not an integer")
    return _owned(array.astype(np.int64))


def _index_value(variables: Mapping, path: str) -> np.ndarray:
    return _index(_shaped(_field(variables, path)), path)


def _span(valid: np.ndarray, what: str, label: str) -> tuple[int, int]:
    """Return the start and stop of the one run of valid samples, or raise naming the sequence."""
    found = np.flatnonzero(valid)
    if found.size == 0:
        raise ValueError(f"{label}: its {what} fields are all NaN")
    start, stop = int(found[0]), int(found[-1]) + 1
    if stop - start != found.size:
        raise ValueError(f"{label}: its valid {what} samples form more than one span")
    return start, stop


def _sequences(variables: Mapping) -> Mapping[int, S1Sequence]:
    seq = _index_value(variables, "/settings_variables/seq")
    pos = _field(variables, "/body_data/pos")
    qbody = _field(variables, "/body_data/qbody")
    wings = {name: _field(variables, f"/wing_data/{name}") for name in _WING_ANGLES}
    if not (seq.ndim == 2 and seq.shape[1] == 2 and seq.shape[0] > 0):
        raise ValueError(
            "/settings_variables/seq: its shape is not one row per sequence"
        )
    count = seq.shape[0]
    frames = pos.shape[0] if pos.ndim == 3 else -1
    time = _field(variables, "/body_data/t")
    teta = _field(variables, "/stimulus_data/teta")
    shapes = {
        "/body_data/t": (time.size == frames and max(time.shape) == frames),
        "/body_data/pos": (pos.ndim == 3 and pos.shape[1:] == (count, 3)),
        "/body_data/qbody": (qbody.shape == (frames, count, 4)),
        **{
            f"/wing_data/{name}": (array.shape == (frames, count))
            for name, array in wings.items()
        },
        "/stimulus_data/teta": (teta.shape == (frames, count)),
    }
    for path, fits in shapes.items():
        if not fits:
            raise ValueError(
                f"{path}: its shape does not fit the time grid and the {count} sequences"
            )
    held = {}
    for j in range(count):
        label = f"sequence {j} (seq {seq[j, 0]} {seq[j, 1]})"
        body_valid = ~np.isnan(pos[:, j, :]).any(axis=1) & ~np.isnan(
            qbody[:, j, :]
        ).any(axis=1)
        b0, b1 = _span(body_valid, "body", label)
        wing_valid = np.logical_and.reduce(
            [~np.isnan(array[:, j]) for array in wings.values()]
        )
        w0, w1 = _span(wing_valid, "wing", label)
        held[j] = S1Sequence(
            seq=_owned(seq[j]),
            body_start=_owned(np.array(b0, dtype=np.int64)),
            pos=_owned(pos[b0:b1, j, :]),
            qbody=_owned(qbody[b0:b1, j, :]),
            wing_start=_owned(np.array(w0, dtype=np.int64)),
            **{name: _owned(array[w0:w1, j]) for name, array in wings.items()},
        )
    return MappingProxyType(held)


def _record_of(
    cls: type[LoadedResult], variables: Mapping, prefix: str
) -> LoadedResult:
    values = {}
    for name in cls.array_fields():
        path = f"{prefix}/{name}"
        if cls.BASIS[name] == INDEX:
            values[name] = _index_value(variables, path)
        else:
            values[name] = _value(variables, path)
    return cls(**values)


def _settings(variables: Mapping) -> S1Settings:
    prefix = "/settings_variables"
    values = {}
    for name in S1Settings.array_fields():
        path = f"{prefix}/{name}"
        if S1Settings.BASIS[name] == INDEX:
            values[name] = _index_value(variables, path)
        else:
            values[name] = _value(variables, path)
    expansion = _record_of(S1Expansion, variables, f"{prefix}/expansion")
    return S1Settings(**values, expansion=expansion)


def _read(path: Path, provenance: tuple) -> MuijresS1:
    variables = describe.open_mat5(path)
    force = _record_of(
        S1ForceModulations, variables, "/robotForcesTorques/ForceModulations"
    )
    levels, traces = np.asarray(force.force_norm), np.asarray(force.Fz_norm_all)
    if not (levels.ndim == 1 and traces.ndim == 2 and levels.size == traces.shape[1]):
        raise ValueError(
            "/robotForcesTorques/ForceModulations/force_norm: its shape is not one "
            "level per force column"
        )
    return MuijresS1(
        settings=_settings(variables),
        t=_value(variables, "/body_data/t"),
        sequences=_sequences(variables),
        wing_length_LnR=_value(variables, "/wing_data/wing_length_LnR"),
        teta=_value(variables, "/stimulus_data/teta"),
        force=force,
        roll=_record_of(
            S1RollModulations, variables, "/robotForcesTorques/RollModulations"
        ),
        pitch=_record_of(
            S1PitchModulations, variables, "/robotForcesTorques/PitchModulations"
        ),
        wing_model=_record_of(S1WingModel, variables, "/wing_model"),
        provenance=provenance,
    )


def _member(archive: Path, cache: ExtractionCache | None, workdir: Path | None) -> Path:
    try:
        if cache is not None:
            return cache.member(archive, MEMBER)
        return identify.extract_members(archive, [MEMBER], workdir)[0]
    except KeyError:
        raise ValueError(f"{ARCHIVE}: member {MEMBER} is missing") from None


def load_muijres_s1(
    source_dir: Path | str | None = None,
    manifest: Mapping[str, sources.Source] | None = None,
    cache: ExtractionCache | None = None,
) -> MuijresS1:
    """Load Database S1 after verifying its archive.

    Args:
        source_dir: The directory holding the archive; ``paths.source_dir(SOURCE_ID)`` when
            omitted.
        manifest: The sources manifest; ``sources.load_sources()`` when omitted.
        cache: The session's extraction cache; without one the member is extracted into a
            temporary directory removed before returning.

    Raises:
        ValueError: When the archive fails verification, the member or a field is missing, a
            sequence's body fields are all NaN, or its valid body or wing samples form more than
            one span (naming the sequence), or an index field holds a non-integer.
    """
    source_dir = paths.source_dir(SOURCE_ID) if source_dir is None else Path(source_dir)
    manifest = sources.load_sources() if manifest is None else manifest
    source = manifest[SOURCE_ID]
    archive = sources.verify_file(source, ARCHIVE, source_dir)
    with tempfile.TemporaryDirectory(prefix="fly-s1-") as scratch:
        member = _member(archive, cache, None if cache is not None else Path(scratch))
        entry = {
            "source_id": SOURCE_ID,
            "file": ARCHIVE,
            "sha256": source.file(ARCHIVE).sha256,
            "member": MEMBER,
            "member_sha256": hashlib.sha256(member.read_bytes()).hexdigest(),
        }
        return _read(member, (MappingProxyType(entry),))


LOADER = load_muijres_s1
