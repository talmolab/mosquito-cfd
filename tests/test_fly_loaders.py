"""The shared loader tests, run over every discovered loader (add-fly-data-loaders).

Spec requirements: "Loaders read only verified files, through the guarded openers, executing
nothing" (scenarios "A file that fails verification is never opened" and "A missing archive
member is named") and "Loaded arrays carry their unit, the basis for that unit, and their
provenance" (scenario "Results are frozen, read-only, and in the file's unit").

Each loader's test file defines its synthetic builder; ``BUILDERS`` maps each loader module to
it. A builder takes ``tmp_path`` and ``omit`` (a member to leave out of an archive, or ``None``)
and returns a ``Built``.
"""

from __future__ import annotations

import ast
import dataclasses
import importlib
import importlib.util
import pkgutil
import re
import sys
import uuid
import zipfile
from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest
import test_fly_load_flybody
import test_fly_load_muijres_s1

from mosquito_cfd.fly import checks, describe, results, sources
from mosquito_cfd.fly.extraction import ExtractionCache
from mosquito_cfd.fly.results import LoadedResult, index_fields, nested_results


@dataclasses.dataclass(frozen=True)
class Built:
    """A synthetic source for one loader.

    Attributes:
        source_dir: The directory holding the source's files.
        manifest: The manifest the loader is given.
        file: The file whose SHA-256 the verification test breaks.
        member: For an archive loader, a member it needs; ``None`` otherwise.
        stored: For each top-level array field, the values as stored, unscaled.
    """

    source_dir: Path
    manifest: object
    file: str
    member: str | None
    stored: Mapping[str, np.ndarray]


# The loader modules, as "mosquito_cfd.fly.load_x", each mapped to its synthetic builder. Each
# loader's (a) commit adds its entry here.
BUILDERS: dict[str, Callable[..., Built]] = {
    "mosquito_cfd.fly.load_flybody": test_fly_load_flybody.build,
    "mosquito_cfd.fly.load_muijres_s1": test_fly_load_muijres_s1.build,
}
# The loaders that read an archive, which also get the warm-cache and missing-member tests.
ARCHIVE_LOADERS: set[str] = {
    "mosquito_cfd.fly.load_flybody",
    "mosquito_cfd.fly.load_muijres_s1",
}
# The loader modules discovery must find; not parametrised, so it runs with no loader.
EXPECTED_LOADERS: set[str] = {
    "mosquito_cfd.fly.load_flybody",
    "mosquito_cfd.fly.load_muijres_s1",
}


def loader_problems(
    package: str = "mosquito_cfd.fly", manifest: Mapping[str, object] | None = None
) -> list[str]:
    """Return every ``load_*`` module of ``package`` without a callable ``LOADER``, or whose
    ``SOURCE_ID`` names no source of the manifest.

    Args:
        package: The package whose ``load_*`` modules are checked.
        manifest: The sources manifest; ``sources.load_sources()`` when omitted.
    """
    manifest = sources.load_sources() if manifest is None else manifest
    found = importlib.import_module(package)
    problems = []
    for info in pkgutil.iter_modules(found.__path__):
        if not info.name.startswith("load_"):
            continue
        module = importlib.import_module(f"{package}.{info.name}")
        if not callable(getattr(module, "LOADER", None)):
            problems.append(f"{module.__name__} has no LOADER")
        if getattr(module, "SOURCE_ID", None) not in manifest:
            problems.append(f"{module.__name__} has no SOURCE_ID of the manifest")
    return problems


def discovered_loaders(package: str = "mosquito_cfd.fly") -> set[str]:
    found = importlib.import_module(package)
    return {
        f"{package}.{info.name}"
        for info in pkgutil.iter_modules(found.__path__)
        if info.name.startswith("load_")
    }


def test_the_discovered_loaders_are_the_expected_ones():
    assert discovered_loaders() == EXPECTED_LOADERS
    assert loader_problems() == []
    # every loader gets the shared tests: a builder each, and the archive tests where it reads one
    assert set(BUILDERS) == EXPECTED_LOADERS
    assert set(ARCHIVE_LOADERS) <= set(BUILDERS)


@pytest.fixture
def loader_package(tmp_path, monkeypatch):
    name = f"fly_loaders_{uuid.uuid4().hex}"
    package = tmp_path / "packages" / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    source = next(iter(sources.load_sources()))
    (package / "load_good.py").write_text(
        "def load(source_dir=None, manifest=None, cache=None):\n    return None\n\n\n"
        f"LOADER = load\nSOURCE_ID = {source!r}\n",
        encoding="utf-8",
    )
    (package / "load_bare.py").write_text(f"SOURCE_ID = {source!r}\n", encoding="utf-8")
    (package / "load_text.py").write_text(
        f"LOADER = 'load'\nSOURCE_ID = {source!r}\n", encoding="utf-8"
    )
    (package / "load_nosource.py").write_text("LOADER = print\n", encoding="utf-8")
    (package / "load_unlisted.py").write_text(
        "LOADER = print\nSOURCE_ID = 'no_such_source'\n", encoding="utf-8"
    )
    (package / "helper.py").write_text("X = 1\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path / "packages"))
    yield name
    for module in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
        del sys.modules[module]


def test_a_loader_module_without_loader_is_reported(loader_package):
    assert loader_problems(loader_package) == [
        f"{loader_package}.load_bare has no LOADER",
        f"{loader_package}.load_nosource has no SOURCE_ID of the manifest",
        f"{loader_package}.load_text has no LOADER",
        f"{loader_package}.load_unlisted has no SOURCE_ID of the manifest",
    ]
    assert discovered_loaders(loader_package) == {
        f"{loader_package}.{name}"
        for name in (
            "load_bare",
            "load_good",
            "load_nosource",
            "load_text",
            "load_unlisted",
        )
    }


# ----------------------------------------------------------------------------------------------
# The int64 rule for index fields
# ----------------------------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Frames(LoadedResult):
    frame: np.ndarray
    angle: np.ndarray
    UNITS = MappingProxyType({"frame": "1", "angle": "rad"})
    BASIS = MappingProxyType({"frame": "index", "angle": "unresolved:f_open"})


@dataclasses.dataclass(frozen=True)
class Session(LoadedResult):
    label: np.ndarray
    sequences: Mapping[str, Frames]
    clips: tuple[Frames, ...]
    UNITS = MappingProxyType({"label": "1"})
    BASIS = MappingProxyType({"label": "index"})


def _frames(dtype) -> Frames:
    return Frames(frame=np.arange(3, dtype=dtype), angle=np.zeros(3))


def _session(label=np.int64, keyed=np.int64, clip=np.int64) -> Session:
    return Session(
        label=np.array(1, dtype=label),
        sequences=MappingProxyType({"a": _frames(np.int64), "b": _frames(keyed)}),
        clips=(_frames(np.int64), _frames(clip)),
    )


@pytest.mark.parametrize(
    ("built", "named"),
    [
        pytest.param(_session(), [], id="all-int64"),
        pytest.param(_session(label=np.float64), ["Session.label"], id="top-level"),
        pytest.param(_session(keyed=np.float64), ["Frames.frame"], id="keyed-record"),
        pytest.param(_session(clip=np.uint8), ["Frames.frame"], id="record-in-tuple"),
    ],
)
def test_non_int64_index_fields_names_the_field(built, named):
    assert results.non_int64_index_fields(built) == named


def test_nested_results_walks_keyed_records_and_tuples():
    built = _session()
    assert [type(item).__name__ for item in nested_results(built)] == [
        "Session",
        "Frames",
        "Frames",
        "Frames",
        "Frames",
    ]
    assert set(index_fields(built)) == {"Session.label", "Frames.frame"}


def test_unit_of_refuses_an_unresolved_basis():
    assert Frames.unit_of("frame") == ("1", "index")
    with pytest.raises(ValueError, match="unresolved:f_open"):
        Frames.unit_of("angle")
    with pytest.raises(ValueError, match="unresolved:f_open"):
        _frames(np.int64).unit_of("angle")
    with pytest.raises(KeyError, match="sequences"):
        Session.unit_of("sequences")


# ----------------------------------------------------------------------------------------------
# Over every discovered loader
# ----------------------------------------------------------------------------------------------


def _loader(module: str):
    return importlib.import_module(module).LOADER


def _break_sha256(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[-1] ^= 0xFF
    path.write_bytes(bytes(data))


@pytest.fixture
def opener_calls(monkeypatch):
    """A spy on every opener a loader may use, recording each call."""
    calls: list[str] = []

    def spy(owner, name):
        original = getattr(owner, name)

        def recorded(*args, **kwargs):
            calls.append(name)
            return original(*args, **kwargs)

        monkeypatch.setattr(owner, name, recorded)

    spy(describe, "open_mat5")
    spy(describe, "open_hdf5")
    spy(np, "load")
    spy(zipfile, "ZipFile")
    return calls


@pytest.mark.parametrize("module", sorted(BUILDERS))
def test_a_file_that_fails_verification_is_never_opened(tmp_path, module, opener_calls):
    built = BUILDERS[module](tmp_path, omit=None)
    _break_sha256(built.source_dir / built.file)
    opener_calls.clear()
    with pytest.raises(ValueError, match="sha256"):
        _loader(module)(source_dir=built.source_dir, manifest=built.manifest)
    assert opener_calls == []


@pytest.mark.parametrize("module", sorted(ARCHIVE_LOADERS))
def test_a_warm_cache_still_verifies_the_archive(tmp_path, module, opener_calls):
    built = BUILDERS[module](tmp_path, omit=None)
    with ExtractionCache(tmp_path / "cache") as cache:
        _loader(module)(
            source_dir=built.source_dir, manifest=built.manifest, cache=cache
        )
        _break_sha256(built.source_dir / built.file)
        opener_calls.clear()
        with pytest.raises(ValueError, match="sha256"):
            _loader(module)(
                source_dir=built.source_dir, manifest=built.manifest, cache=cache
            )
    assert opener_calls == []


@pytest.mark.parametrize("module", sorted(ARCHIVE_LOADERS))
def test_a_missing_archive_member_is_named(tmp_path, module):
    member = BUILDERS[module](tmp_path / "probe", omit=None).member
    built = BUILDERS[module](tmp_path / "built", omit=member)
    with pytest.raises(ValueError, match=re.escape(member)):
        _loader(module)(source_dir=built.source_dir, manifest=built.manifest)


@pytest.mark.parametrize("module", sorted(BUILDERS))
def test_results_are_frozen_read_only_and_in_the_files_unit(tmp_path, module):
    built = BUILDERS[module](tmp_path, omit=None)
    assert (built.member is not None) == (module in ARCHIVE_LOADERS)
    result = _loader(module)(source_dir=built.source_dir, manifest=built.manifest)
    assert frozen_problems(result) == []
    assert provenance_problems(result, built.manifest) == []
    assert results.non_int64_index_fields(result) == []
    for name, stored in built.stored.items():
        np.testing.assert_array_equal(getattr(result, name), stored)


def frozen_problems(result: LoadedResult) -> list[str]:
    """Return every way ``result`` or a record it holds can be changed, or leaks a unit."""
    problems = []
    for item in nested_results(result):
        cls = type(item)
        where = cls.__name__
        for field in dataclasses.fields(item):
            value = getattr(item, field.name)
            try:
                setattr(item, field.name, value)
            except dataclasses.FrozenInstanceError:
                pass
            else:
                problems.append(f"{where}.{field.name}: assignment did not raise")
            if isinstance(value, Mapping) and not isinstance(value, MappingProxyType):
                problems.append(
                    f"{where}.{field.name}: a keyed collection that is not read-only"
                )
            if isinstance(value, list):
                problems.append(f"{where}.{field.name}: a list, not a tuple")
        for name in cls.array_fields():
            array = getattr(item, name)
            if not isinstance(array, np.ndarray):
                problems.append(f"{where}.{name}: not an array")
            elif array.flags.writeable or not array.flags.owndata:
                problems.append(f"{where}.{name}: writeable or not owning its data")
            if cls.BASIS.get(name, "").startswith("unresolved:"):
                try:
                    cls.unit_of(name)
                except ValueError:
                    pass
                else:
                    problems.append(f"{where}.{name}: unit_of took an unresolved unit")
    return problems


def test_frozen_problems_reports_each_way_a_result_can_change():
    @dataclasses.dataclass
    class Loose(LoadedResult):
        angle: np.ndarray
        keyed: Mapping[str, int]
        items: list
        UNITS = MappingProxyType({"angle": "rad"})
        BASIS = MappingProxyType({"angle": "unresolved:f_open"})

    loose = Loose(angle=np.zeros(2), keyed={"a": 1}, items=[1])
    problems = frozen_problems(loose)
    assert any("Loose.angle: assignment did not raise" in p for p in problems)
    assert "Loose.keyed: a keyed collection that is not read-only" in problems
    assert "Loose.items: a list, not a tuple" in problems
    assert "Loose.angle: writeable or not owning its data" in problems


def test_frozen_problems_reports_a_field_that_is_not_an_array():
    frames = Frames(frame=(0, 1), angle=np.zeros(2))
    frames.angle.flags.writeable = False
    assert frozen_problems(frames) == ["Frames.frame: not an array"]


def test_frozen_problems_reports_unit_of_taking_an_unresolved_unit():
    @dataclasses.dataclass(frozen=True)
    class Lenient(Frames):
        @classmethod
        def unit_of(cls, field):
            return cls.UNITS[field], cls.BASIS[field]

    lenient = Lenient(frame=np.arange(2, dtype=np.int64), angle=np.zeros(2))
    for name in Lenient.array_fields():
        getattr(lenient, name).flags.writeable = False
    assert frozen_problems(lenient) == [
        "Lenient.angle: unit_of took an unresolved unit"
    ]


def test_frozen_problems_passes_a_frozen_result():
    frames = _frames(np.int64)
    for name in Frames.array_fields():
        getattr(frames, name).flags.writeable = False
    assert frozen_problems(frames) == []


def test_a_view_is_reported():
    base = np.arange(6, dtype=np.int64)
    view = base[:3]
    view.flags.writeable = False
    frames = Frames(frame=view, angle=np.zeros(3))
    frames.angle.flags.writeable = False
    assert frozen_problems(frames) == ["Frames.frame: writeable or not owning its data"]


def provenance_problems(
    result: LoadedResult, manifest: Mapping[str, object]
) -> list[str]:
    """Return how ``result``'s provenance differs from the manifest or misses a ``FILE_OF`` origin.

    Each entry is checked as the results check checks a record's inputs. Each ``FILE_OF`` origin
    of the result or a record it holds must be an input the result read, so a ``file:`` basis
    resolves to the file the values came from.
    """
    where = type(result).__name__
    entries = [
        dict(entry) if isinstance(entry, Mapping) else entry
        for entry in getattr(result, "provenance", ())
    ]
    if not entries:
        return [f"{where}: no provenance"]
    problems = [
        problem
        for entry in entries
        for problem in checks.input_problems(where, entry, manifest)
    ]
    read = {
        (entry.get("source_id"), entry.get("file"), entry.get("member"))
        for entry in entries
        if isinstance(entry, dict)
    }
    for cls in dict.fromkeys(type(item) for item in nested_results(result)):
        for field, origin in cls.FILE_OF.items():
            key = (origin.get("source_id"), origin.get("file"), origin.get("member"))
            if key not in read:
                problems.append(
                    f"{cls.__name__}.{field}: FILE_OF names {key!r}, which the result did not read"
                )
    return problems


def _listed_file() -> dict[str, str]:
    manifest = sources.load_sources()
    dataset = next(s for s in manifest.values() if s.kind == "dataset" and s.files)
    listed = dataset.files[0]
    return {"source_id": dataset.id, "file": listed.name, "sha256": listed.sha256}


@dataclasses.dataclass(frozen=True)
class Track(LoadedResult):
    angle: np.ndarray
    UNITS = MappingProxyType({"angle": "rad"})
    BASIS = MappingProxyType({"angle": "file:/angle"})
    FILE_OF = MappingProxyType({})


@dataclasses.dataclass(frozen=True)
class Read(LoadedResult):
    angle: np.ndarray
    tracks: tuple[Track, ...]
    provenance: tuple
    UNITS = MappingProxyType({"angle": "rad"})
    BASIS = MappingProxyType({"angle": "file:/angle"})
    FILE_OF = MappingProxyType({})


def _read(entries, file_of=None, track_of=None) -> Read:
    track_cls = type("Track", (Track,), {"FILE_OF": MappingProxyType(track_of or {})})
    read_cls = type("Read", (Read,), {"FILE_OF": MappingProxyType(file_of or {})})
    track = track_cls(angle=np.zeros(2))
    return read_cls(angle=np.zeros(2), tracks=(track,), provenance=tuple(entries))


def _origin(entry, **change) -> dict[str, str]:
    origin = {k: entry[k] for k in ("source_id", "file") if k in entry}
    origin.update(change)
    return {k: v for k, v in origin.items() if v is not None}


def test_provenance_matching_the_manifest_and_file_of_passes():
    entry = _listed_file()
    member_entry = {**entry, "member": "m/a.csv", "member_sha256": "0" * 64}
    built = _read(
        [entry, member_entry],
        file_of={"angle": _origin(entry)},
        track_of={"angle": _origin(entry, member="m/a.csv")},
    )
    assert provenance_problems(built, sources.load_sources()) == []


def test_provenance_of_a_member_read_alone_satisfies_its_file_of():
    entry = _listed_file()
    member_entry = {**entry, "member": "m/a.csv", "member_sha256": "0" * 64}
    built = _read([member_entry], file_of={"angle": _origin(entry, member="m/a.csv")})
    assert provenance_problems(built, sources.load_sources()) == []


def _cases():
    entry = _listed_file()
    other = {**entry, "sha256": "f" * 64}
    member_entry = {**entry, "member": "m/a.csv", "member_sha256": "0" * 64}
    return [
        pytest.param(_read([]), "Read: no provenance", id="none"),
        pytest.param(_read([other]), "SHA-256 other than the manifest's", id="sha256"),
        pytest.param(
            _read([entry], file_of={"angle": _origin(entry, file="other.h5")}),
            "Read.angle: FILE_OF names",
            id="file-of-another-file",
        ),
        pytest.param(
            _read([entry], file_of={"angle": _origin(entry, source_id="other_source")}),
            "Read.angle: FILE_OF names",
            id="file-of-another-source",
        ),
        pytest.param(
            _read([member_entry], file_of={"angle": _origin(entry, member="m/b.csv")}),
            "Read.angle: FILE_OF names",
            id="file-of-another-member",
        ),
        pytest.param(
            _read([member_entry], file_of={"angle": _origin(entry)}),
            "Read.angle: FILE_OF names",
            id="file-of-the-archive-not-the-member",
        ),
        pytest.param(
            _read([entry], track_of={"angle": _origin(entry, file="other.h5")}),
            "Track.angle: FILE_OF names",
            id="file-of-on-a-held-record",
        ),
    ]


@pytest.mark.parametrize(("built", "expected"), _cases())
def test_provenance_problems_reports_each_mismatch(built, expected):
    problems = provenance_problems(built, sources.load_sources())
    assert len(problems) == 1
    assert expected in problems[0]


# ----------------------------------------------------------------------------------------------
# Loaders open files only through the guarded openers (task 5.4, deferred from the PR 2a review)
# ----------------------------------------------------------------------------------------------

# Names whose from-import would let a call escape the attribute checks below.
_OPENER_NAMES = {
    "describe": {"open_mat5", "open_hdf5"},
    "scipy.io": {"loadmat"},
    "h5py": {"File"},
    "numpy": {"load"},
}


def _allows_pickle(call: ast.Call) -> bool:
    """Say whether ``call`` may load a pickle: no ``allow_pickle=False`` keyword."""
    return not any(
        keyword.arg == "allow_pickle"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is False
        for keyword in call.keywords
    )


def _within(module: str, package: str) -> bool:
    """Return whether ``module`` is ``package`` or one of its submodules."""
    return module == package or module.startswith(f"{package}.")


def _dotted(node: ast.expr) -> str:
    """Return ``a.b.c`` for an attribute chain on a name, or ``""`` for anything else."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return ""
    parts.append(node.id)
    return ".".join(reversed(parts))


def opener_problems(text: str, where: str) -> list[str]:
    """Return each way the module source ``text`` opens a file other than the guarded openers.

    Refused: a from-import of an opener (``open_mat5``, ``open_hdf5``, ``loadmat``, h5py's
    ``File``, numpy's ``load``); a ``loadmat`` call; an ``h5py.File`` call; and a numpy ``load``
    call without ``allow_pickle=False``. A call's owner is resolved through the imports from
    the first name of its dotted chain (``np.lib.npyio`` is within ``numpy``; ``from numpy.lib
    import npyio`` binds ``numpy.lib.npyio``), and a submodule counts as its package. The scan is static: an opener
    reached through ``getattr``, ``__import__``, a star import or a rebinding is not seen.
    """
    tree = ast.parse(text)
    # Every binding of a name, wherever it is made: a call counts if any of them is an opener's
    # package, so a later import of the same name in another scope cannot hide it.
    aliases: dict[str, set[str]] = {}
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                aliases.setdefault(name, set()).add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                name = alias.asname or alias.name
                aliases.setdefault(name, set()).add(f"{module}.{alias.name}")
            for key, names in _OPENER_NAMES.items():
                if _within(module, key) or module.endswith(f".{key}"):
                    for alias in node.names:
                        if alias.name in names:
                            problems.append(
                                f"{where}:{node.lineno}: from-import of {alias.name}"
                            )
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        attribute = node.func.attr
        modules = aliases.get(_dotted(node.func.value).partition(".")[0], set())
        if attribute == "loadmat":
            problems.append(f"{where}:{node.lineno}: a loadmat call")
        elif attribute == "File" and any(_within(m, "h5py") for m in modules):
            problems.append(f"{where}:{node.lineno}: an h5py.File call")
        elif (
            attribute == "load"
            and any(_within(m, "numpy") for m in modules)
            and _allows_pickle(node)
        ):
            problems.append(
                f"{where}:{node.lineno}: a numpy load without allow_pickle=False"
            )
    return problems


def test_every_loader_opens_files_only_through_the_guarded_openers():
    problems = []
    scanned = set()
    for name in sorted(discovered_loaders()):
        scanned.add(name)
        spec = importlib.util.find_spec(name)
        text = Path(spec.origin).read_text(encoding="utf-8")
        problems += opener_problems(text, name)
    assert scanned == EXPECTED_LOADERS
    assert problems == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "from mosquito_cfd.fly.describe import open_mat5\n",
            "from-import of open_mat5",
            id="from-import-open-mat5",
        ),
        pytest.param(
            "from .describe import open_hdf5 as opener\n",
            "from-import of open_hdf5",
            id="relative-from-import-open-hdf5",
        ),
        pytest.param(
            "from scipy.io import loadmat\n",
            "from-import of loadmat",
            id="from-import-loadmat",
        ),
        pytest.param(
            "from h5py import File\n", "from-import of File", id="from-import-file"
        ),
        pytest.param(
            "from numpy import load\n", "from-import of load", id="from-import-load"
        ),
        pytest.param(
            "import scipy.io\nscipy.io.loadmat('x.mat')\n",
            "a loadmat call",
            id="loadmat",
        ),
        pytest.param(
            "import scipy.io as sio\nsio.loadmat('x.mat')\n",
            "a loadmat call",
            id="sio-loadmat",
        ),
        pytest.param(
            "import h5py\nh5py.File('x.h5')\n", "an h5py.File call", id="h5py-file"
        ),
        pytest.param(
            "import h5py as h\nh.File('x.h5', 'r')\n",
            "an h5py.File call",
            id="aliased-file",
        ),
        pytest.param(
            "import numpy as np\nnp.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="np-load",
        ),
        pytest.param(
            "import numpy\nnumpy.load('x.npy', allow_pickle=True)\n",
            "a numpy load without allow_pickle=False",
            id="np-load-pickle-true",
        ),
        pytest.param(
            "import numpy.random\nnumpy.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="dotted-import-binds-the-package",
        ),
        pytest.param(
            "import numpy.lib.npyio as npyio\nnpyio.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="aliased-submodule-load",
        ),
        pytest.param(
            "import h5py._hl.files as files\nfiles.File('x.h5')\n",
            "an h5py.File call",
            id="aliased-submodule-file",
        ),
        pytest.param(
            "from numpy.lib.npyio import load\n",
            "from-import of load",
            id="from-submodule-import-load",
        ),
        pytest.param(
            "import numpy.lib.npyio\nnumpy.lib.npyio.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="dotted-owner-load",
        ),
        pytest.param(
            "import numpy as np\nnp.lib.npyio.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="aliased-dotted-owner-load",
        ),
        pytest.param(
            "import h5py._hl.files\nh5py._hl.files.File('x.h5')\n",
            "an h5py.File call",
            id="dotted-owner-file",
        ),
        pytest.param(
            "from numpy.lib import npyio\nnpyio.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="from-imported-submodule-load",
        ),
        pytest.param(
            "from h5py import _hl\n_hl.files.File('x.h5')\n",
            "an h5py.File call",
            id="from-imported-submodule-dotted-file",
        ),
        pytest.param(
            "from numpy import lib\nlib.npyio.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="from-imported-package-dotted-load",
        ),
        pytest.param(
            "import numpy as np\ndef helper():\n    from json import loads as np\n"
            "np.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="alias-shadowed-in-a-function",
        ),
        pytest.param(
            "import h5py\ndef g():\n    from mylib import h5py\nh5py.File('x.h5')\n",
            "an h5py.File call",
            id="package-shadowed-in-a-function",
        ),
        pytest.param(
            "import numpy as np\ndef f():\n    import json as np\nnp.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="alias-shadowed-by-an-import",
        ),
        pytest.param(
            "from numpy.lib import npyio as io\nio.load('x.npy')\n",
            "a numpy load without allow_pickle=False",
            id="from-imported-submodule-renamed-load",
        ),
    ],
)
def test_opener_problems_reports_each_way_round_the_openers(text, expected):
    problems = opener_problems(text, "m")
    assert len(problems) == 1
    assert expected in problems[0]


def test_opener_problems_passes_the_guarded_forms():
    text = (
        "import numpy as np\n"
        "from mosquito_cfd.fly import describe\n"
        "describe.open_mat5('x.mat')\n"
        "describe.open_hdf5('x.h5')\n"
        "np.load('x.npy', allow_pickle=False)\n"
        "json.load(handle)\n"
        "handles[0].load(stream)\n"
    )
    assert opener_problems(text, "m") == []


# ----------------------------------------------------------------------------------------------
# On the data
# ----------------------------------------------------------------------------------------------


def test_every_index_field_on_the_data_is_int64(fly_loaded):
    from test_fly_loader_basis import loader_modules, result_classes

    classes, _ = result_classes(loader_modules())
    expected = {
        f"{cls.__qualname__}.{field}"
        for cls in classes
        for field, basis in cls.BASIS.items()
        if basis == "index"
    }
    checked: dict[str, set[str]] = {}
    for module in sorted(discovered_loaders()):
        result = fly_loaded[module.rpartition(".")[2]]
        for name, dtypes in index_fields(result).items():
            checked.setdefault(name, set()).update(dtypes)
    assert sorted(n for n, d in checked.items() if d != {"int64"}) == []
    assert set(checked) == expected
