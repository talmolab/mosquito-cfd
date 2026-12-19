"""Checks that confirm the fly loaders' conventions, and the framework that defines them.

Each check is a function in a ``checks_<family>`` module of this package, defined with the
``check`` decorator, which records its definition into a registry object (``DEFINED`` unless
another is given). A definition names the check's kind and role, its conditions with their
tolerances as text, the values it records with the absolute tolerance used when a result is
rebuilt, the loader fields it settles, the inputs a ``report`` check requires, and the node id of
its data test. ``discover`` imports every family module, so ``DEFINED`` never depends on what a
test happened to import.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import contextvars
import hashlib
import importlib
import importlib.util
import inspect
import json
import math
import numbers
import os
import pkgutil
import sys
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

import numpy as np

from mosquito_cfd.fly import registry, sources
from mosquito_cfd.fly.extraction import ExtractionCache
from mosquito_cfd.fly.paths import REPO_DATA_DIR, check_source_id, data_root
from mosquito_cfd.fly.results import is_result_class

KINDS = ("pass-fail", "report")
ROLES = ("convention", "cross-source", "internal", "report")
GRADES = ("unit and sign", "unit")
RESULTS = ("pass", "fail", "report")
LOADER_PREFIX = "load_"


@dataclass(frozen=True)
class Condition:
    """A named condition of a check.

    Attributes:
        name: The condition's name, as ``failed`` reports it.
        tolerance: The tolerance as the spec writes it.
        numeric: Whether the tolerance is a number (or a number of printed digits); a numeric
            condition needs ``inside`` and ``outside`` cases.
        bounds: How many numeric bounds the condition has (two for "at least 3 times, and at
            least 0.5"); each needs its own pair of cases.
    """

    name: str
    tolerance: str
    numeric: bool
    bounds: int = 1


@dataclass(frozen=True)
class Value:
    """A value a check records.

    Attributes:
        name: The value's name in the record.
        tolerance: The absolute tolerance used when the record is rebuilt on the data.
        exact: Whether a float with a zero tolerance is allowed (an exact relation).
    """

    name: str
    tolerance: float
    exact: bool = False


@dataclass(frozen=True)
class Settles:
    """A loader field a ``pass-fail`` check settles.

    Attributes:
        result_class: The loader's result class, built on ``LoadedResult``.
        field: An array field of that class.
        unit: The unit the check grades, when it is fixed.
        unit_value: For a candidate check that chooses the unit, the name of the recorded value
            holding the chosen unit as a unit string.
        grades: ``unit and sign``, or ``unit`` (the sign is then left open).
    """

    result_class: type
    field: str
    unit: str | None = None
    unit_value: str | None = None
    grades: str = "unit and sign"


@dataclass(frozen=True)
class Outcome:
    """What a check returns.

    Attributes:
        result: ``pass`` or ``fail`` for a ``pass-fail`` check, ``report`` for a report.
        values: The recorded values by name.
        failed: The names of the conditions that failed; empty on a pass and on a report.
    """

    result: str
    values: Mapping[str, object]
    failed: tuple[str, ...] = ()


@dataclass(frozen=True)
class Definition:
    """A check's definition, as the decorator records it."""

    id: str
    kind: str
    role: str
    conditions: tuple[Condition, ...]
    values: tuple[Value, ...]
    settles: tuple[Settles, ...]
    inputs: tuple[str, ...]
    test: str
    function: Callable[..., Outcome]

    @property
    def module(self) -> str:
        """The name of the module that defines the check."""
        return self.function.__module__


class Checks:
    """A registry object of check definitions, keyed by id."""

    def __init__(self) -> None:
        """Make an empty registry object."""
        self._by_id: dict[str, Definition] = {}

    def add(self, definition: Definition) -> None:
        """Record a definition.

        Raises:
            ValueError: When the id is already defined in this registry object.
        """
        if definition.id in self._by_id:
            raise ValueError(f"check {definition.id!r} is already defined")
        self._by_id[definition.id] = definition

    def __getitem__(self, check_id: str) -> Definition:
        """Return the definition of ``check_id``."""
        return self._by_id[check_id]

    def __contains__(self, check_id: object) -> bool:
        """Say whether ``check_id`` is defined."""
        return check_id in self._by_id

    def __iter__(self) -> Iterator[str]:
        """Iterate over the ids, sorted."""
        return iter(sorted(self._by_id))

    def __len__(self) -> int:
        """Return how many checks are defined."""
        return len(self._by_id)


DEFINED = Checks()


def _settles_problem(
    settled: Settles, values: tuple[Value, ...], kind: str
) -> str | None:
    """Return why a settled field is refused, or ``None``."""
    if kind == "report":
        return "a report check settles no field"
    cls = settled.result_class
    if not is_result_class(cls):
        return f"{cls!r} is not a dataclass built on LoadedResult"
    if settled.field not in cls.array_fields():
        return f"{cls.__qualname__} has no array field {settled.field!r}"
    if (settled.unit is None) == (settled.unit_value is None):
        return "give exactly one of a fixed unit and a recorded value naming the unit"
    if settled.grades not in GRADES:
        return f"grades must be one of {GRADES}"
    if settled.unit is not None:
        declared = cls.UNITS.get(settled.field)
        if declared is None or registry.normalise_unit(
            settled.unit
        ) != registry.normalise_unit(declared):
            return (
                f"the unit {settled.unit!r} is not the class's UNITS entry {declared!r}"
            )
    elif settled.unit_value not in {value.name for value in values}:
        return f"{settled.unit_value!r} is not a value the check records"
    return None


def loaders_of(definition: Definition) -> tuple[str, ...]:
    """Return the loader modules a check reads, by short name: its parameters, sorted.

    Run on the data, each parameter names a ``load_*`` module of the family's package;
    ``code_sha256`` refuses one that does not, so no record is written for it.
    """
    return tuple(sorted(inspect.signature(definition.function).parameters))


def _definition(
    check_id: str,
    kind: str,
    role: str,
    test: str,
    conditions: Iterable[Condition],
    values: Iterable[Value],
    settles: Iterable[Settles],
    inputs: Iterable[str],
    function: Callable[..., Outcome],
) -> Definition:
    """Return a validated definition, or raise naming the check (and the field)."""
    conditions = tuple(conditions)
    values = tuple(values)
    settles = tuple(settles)
    inputs = tuple(inputs)

    def refuse(reason: str) -> ValueError:
        return ValueError(f"check {check_id!r}: {reason}")

    if not isinstance(check_id, str) or not check_id:
        raise refuse("the id must be non-empty text")
    if kind not in KINDS:
        raise refuse(f"kind must be one of {KINDS}")
    if role not in ROLES:
        raise refuse(f"role must be one of {ROLES}")
    if (kind == "report") != (role == "report"):
        raise refuse("a report check, and only a report check, has the role report")
    if kind == "report" and conditions:
        raise refuse("a report check has no conditions")
    if kind == "pass-fail" and not conditions:
        raise refuse("a pass-fail check names at least one condition it can fail")
    if kind == "pass-fail" and inputs:
        raise refuse("only a report check names its required inputs")
    if not isinstance(test, str) or "::" not in test or "\\" in test:
        raise refuse("test must be the node id of its data test")
    for group, names in (
        ("condition", [c.name for c in conditions]),
        ("value", [v.name for v in values]),
        ("input", list(inputs)),
    ):
        if len(set(names)) != len(names):
            raise refuse(f"a {group} name is given twice")
    for condition in conditions:
        if not isinstance(condition.bounds, int) or condition.bounds < 1:
            raise refuse(f"condition {condition.name!r} must have at least one bound")
    for value in values:
        if (
            isinstance(value.tolerance, bool)
            or not isinstance(value.tolerance, (int, float))
            or not math.isfinite(value.tolerance)
            or value.tolerance < 0
        ):
            raise refuse(f"value {value.name!r} needs a finite non-negative tolerance")
        if value.exact and value.tolerance != 0:
            raise refuse(f"value {value.name!r} is exact, so its tolerance is 0")
    for settled in settles:
        problem = _settles_problem(settled, values, kind)
        if problem is not None:
            raise refuse(f"settled field {settled.field!r}: {problem}")
    return Definition(
        id=check_id,
        kind=kind,
        role=role,
        conditions=conditions,
        values=values,
        settles=settles,
        inputs=inputs,
        test=test,
        function=function,
    )


def check(
    check_id: str,
    *,
    kind: str,
    role: str,
    test: str,
    conditions: Iterable[Condition] = (),
    values: Iterable[Value] = (),
    settles: Iterable[Settles] = (),
    inputs: Iterable[str] = (),
    into: Checks | None = None,
) -> Callable[[Callable[..., Outcome]], Callable[..., Outcome]]:
    """Define a check: record its definition and return the function unchanged.

    Args:
        check_id: The check's id, ``<source short name>_<what is checked>``.
        kind: ``pass-fail`` or ``report``.
        role: ``convention``, ``cross-source``, ``internal`` or ``report``.
        test: The node id of its data test, with forward slashes.
        conditions: The named conditions (none for a report).
        values: The values it records.
        settles: The loader fields it settles (none for a report).
        inputs: For a report, the inputs it requires.
        into: The registry object to record into; ``DEFINED`` when omitted. Synthetic checks in
            tests always give their own.

    Raises:
        ValueError: Naming the check (and the field), for a malformed definition or an id
            already defined in ``into``.
    """

    def decorate(function: Callable[..., Outcome]) -> Callable[..., Outcome]:
        definition = _definition(
            check_id, kind, role, test, conditions, values, settles, inputs, function
        )
        (DEFINED if into is None else into).add(definition)
        return function

    return decorate


def discover(package: str = "mosquito_cfd.fly") -> tuple[str, ...]:
    """Import every ``checks_*`` module of ``package``, found with ``pkgutil``.

    Args:
        package: The package to search.

    Returns:
        The imported modules' names, sorted.
    """
    found = importlib.import_module(package)
    names = sorted(
        f"{package}.{info.name}"
        for info in pkgutil.iter_modules(found.__path__)
        if info.name.startswith("checks_")
    )
    for name in names:
        importlib.import_module(name)
    return tuple(names)


# ----------------------------------------------------------------------------------------------
# Static imports, and the loaded session
# ----------------------------------------------------------------------------------------------


def _is_package(name: str) -> bool:
    spec = importlib.util.find_spec(name)
    return spec is not None and spec.submodule_search_locations is not None


def _module_path(name: str) -> Path:
    spec = importlib.util.find_spec(name)
    if spec is None or spec.origin is None:
        raise ValueError(f"module {name!r} has no source file")
    return Path(spec.origin)


def _resolved(module: str | None, level: int, package: str) -> str:
    """Return the absolute module a ``from`` import names."""
    if level == 0:
        return module or ""
    parts = package.split(".")
    if level - 1 >= len(parts):
        raise ValueError(f"a relative import goes above the package {package!r}")
    base = ".".join(parts[: len(parts) - (level - 1)])
    return f"{base}.{module}" if module else base


def direct_imports(name: str) -> set[str]:
    """Return every module ``name`` imports, read statically from its source.

    Imports inside functions and classes count. Each form resolves to the submodule it names:
    ``import a.b``, ``from a import b``, ``from . import b`` and ``from .b import f``; a name
    imported from a package that is not a submodule resolves to the package.

    Args:
        name: The module's name.
    """
    path = _module_path(name)
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    tree = ast.parse(path.read_bytes(), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = _resolved(node.module, node.level, package)
            if _is_package(base):
                for alias in node.names:
                    candidate = f"{base}.{alias.name}"
                    is_module = importlib.util.find_spec(candidate) is not None
                    found.add(candidate if is_module else base)
            else:
                found.add(base)
    return found


def import_closure(name: str, package: str = "mosquito_cfd.fly") -> tuple[str, ...]:
    """Return ``name`` and every module of ``package`` it imports, directly or through another.

    The imports are found statically (``direct_imports``), repeated over each module found until
    no new one is found.

    Args:
        name: The module to start from.
        package: Only modules of this package (and the package itself) are followed.

    Returns:
        The module names, sorted.
    """
    return _closure(name, (package,))


def _walked(module: str, package: str) -> tuple[str, ...]:
    """Return the packages the hash walk from ``module`` follows: ``package`` and its own."""
    return (package, module.partition(".")[0])


def closure_problems(module: str, package: str = "mosquito_cfd.fly") -> list[str]:
    """Return every ``load_*`` module and ``registered_checks`` in ``module``'s import closure.

    A family module imports ``checks``, so a loader or the registered list reached from
    ``checks`` would enter every check's ``code_sha256``; ``checks`` finds both by name at run
    time instead. The walk is the one ``code_sha256`` uses: ``package`` and ``module``'s own
    top-level package.

    Args:
        module: The module whose closure is walked, by name.
        package: The package whose modules are the framework's.
    """
    return [
        found
        for found in _closure(module, _walked(module, package))
        if found != module
        and (
            found.rpartition(".")[2].startswith(LOADER_PREFIX)
            or found.rpartition(".")[2] == "registered_checks"
        )
    ]


class LoadedSession:
    """One extraction cache and one loaded result per loader, each loaded on first use."""

    def __init__(self, root: Path, package: str, cache: ExtractionCache) -> None:
        """Find the package's loaders.

        Args:
            root: The fly data root.
            package: The package whose ``load_*`` modules are the loaders.
            cache: The extraction cache every loader is given.
        """
        self.root = root
        self.package = package
        self.cache = cache
        found = importlib.import_module(package)
        self._modules = {
            info.name: importlib.import_module(f"{package}.{info.name}")
            for info in pkgutil.iter_modules(found.__path__)
            if info.name.startswith("load_")
        }
        self._results: dict[str, object] = {}

    @property
    def loaders(self) -> tuple[str, ...]:
        """The loader modules' names (``load_*``), sorted."""
        return tuple(sorted(self._modules))

    def __getitem__(self, name: str) -> object:
        """Return the result of loader module ``name``, loading it on first use.

        The loader is given its source's directory under the session's root,
        ``root / SOURCE_ID``, and the session's cache.

        Raises:
            KeyError: For a name that is not a loader module of the package.
            ValueError: For a loader module without a callable ``LOADER`` or a ``SOURCE_ID``
                that is a plain source id.
        """
        if name not in self._results:
            module = self._modules[name]
            loader = getattr(module, "LOADER", None)
            if not callable(loader):
                raise ValueError(f"loader module {module.__name__} has no LOADER")
            source_id = getattr(module, "SOURCE_ID", None)
            if not isinstance(source_id, str):
                raise ValueError(f"loader module {module.__name__} has no SOURCE_ID")
            self._results[name] = loader(
                source_dir=self.root / check_source_id(source_id), cache=self.cache
            )
        return self._results[name]


@contextlib.contextmanager
def loaded_session(
    root: Path | str, package: str = "mosquito_cfd.fly"
) -> Iterator[LoadedSession]:
    """Yield a ``LoadedSession`` and close its extraction cache on exit, raised or not.

    The loaders are found by importing every ``load_*`` module of ``package`` by name at run
    time, never by a static import, and each is called with its source's directory under
    ``root`` and the session's cache.

    Args:
        root: The fly data root.
        package: The package whose ``load_*`` modules are the loaders.
    """
    cache = ExtractionCache()
    try:
        yield LoadedSession(Path(root), package, cache)
    finally:
        cache.close()


# ----------------------------------------------------------------------------------------------
# Results: one record per registered check, written by ``main`` and checked everywhere
# ----------------------------------------------------------------------------------------------

SCHEMA = 1
RESULTS_PATH = REPO_DATA_DIR / "checks.json"
REPO_ROOT = REPO_DATA_DIR.parents[1]
FRAMEWORK_PACKAGE = "mosquito_cfd.fly"
RELATIVE_TOLERANCE = 1e-9
SESSION_FIXTURE = "fly_loaded"
RECORD_KEYS = frozenset(
    {
        "code_sha256",
        "conditions",
        "failed",
        "id",
        "inputs",
        "kind",
        "registry",
        "result",
        "role",
        "test",
        "values",
    }
)
# An input is a file, an archive member or a git blob, each with exactly these keys.
INPUT_FORMS = {
    "file": frozenset({"source_id", "file", "sha256"}),
    "member": frozenset({"source_id", "file", "member", "sha256", "member_sha256"}),
    "blob": frozenset({"source_id", "path", "commit"}),
}
INPUT_KEYS = frozenset().union(*INPUT_FORMS.values())
_PATH_KEYS = ("file", "member", "path")


def registry_value(
    name: str, sourced: Mapping[str, registry.FlyValue] | None = None
) -> float:
    """Return ``registry.value(name)``, which the record of the check being run records.

    Every read through ``registry.value`` while a check runs lands in its record's
    ``registry`` item (``registry.recording_reads``), including a read made by another check it
    calls or through ``units.registry_cgs``.

    Args:
        name: The entry's name.
        sourced: The registry to read; ``registry.SOURCED`` when omitted.
    """
    return registry.value(name, sourced)


def _closure(name: str, packages: tuple[str, ...]) -> tuple[str, ...]:
    def inside(module: str) -> bool:
        return any(module == p or module.startswith(p + ".") for p in packages)

    seen = {name}
    todo = [name]
    while todo:
        for module in direct_imports(todo.pop()):
            if inside(module) and module not in seen:
                seen.add(module)
                todo.append(module)
    return tuple(sorted(seen))


def hashed_modules(module: str, loaders: Iterable[str] = ()) -> tuple[str, ...]:
    """Return the modules whose source enters ``code_sha256(module, loaders)``, sorted by name.

    They are ``module``, each loader module named in ``loaders`` (a module of ``module``'s own
    package), and every module of ``mosquito_cfd.fly``, or of ``module``'s own top-level
    package, that one of them imports, directly or through another (``direct_imports``).

    Args:
        module: A family module, by name.
        loaders: The loader modules its check reads, by short name (``loaders_of``).

    Raises:
        ValueError: For a loader name that is no module of ``module``'s package.
    """
    package = module.rpartition(".")[0]
    found = set(_closure(module, _walked(module, FRAMEWORK_PACKAGE)))
    for loader in loaders:
        name = f"{package}.{loader}"
        if (
            not loader.startswith(LOADER_PREFIX)
            or importlib.util.find_spec(name) is None
        ):
            raise ValueError(f"{module}: loader {loader!r} is no module {name}")
        found |= set(_closure(name, _walked(name, FRAMEWORK_PACKAGE)))
    return tuple(sorted(found))


def code_sha256(module: str, loaders: Iterable[str] = ()) -> str:
    """Return the SHA-256 over the source of ``hashed_modules(module, loaders)``, LF endings.

    Each module's source enters as its name, a NUL, its length in bytes, a NUL and its bytes,
    so moving code from one module to the next changes the digest. A check's record holds
    ``code_sha256(definition.module, loaders_of(definition))``.

    Args:
        module: A family module, by name.
        loaders: The loader modules its check reads, by short name.
    """
    digest = hashlib.sha256()
    for name in hashed_modules(module, loaders):
        data = _module_path(name).read_bytes().replace(b"\r\n", b"\n")
        digest.update(f"{name}\0{len(data)}\0".encode())
        digest.update(data)
    return digest.hexdigest()


def _recorded(check_id: str, value: Value, raw: object) -> object:
    def one(item: object) -> object:
        where = f"{check_id}: value {value.name!r}"
        if isinstance(item, (bool, np.bool_)):
            raise ValueError(f"{where} is a bool, which is not recorded")
        if isinstance(item, (np.timedelta64, np.datetime64)):
            raise ValueError(
                f"{where} is a {type(item).__name__}, whose unit a number would drop"
            )
        if isinstance(item, str):
            return item
        if isinstance(item, numbers.Integral):
            return int(item)
        if isinstance(item, numbers.Real):
            number = float(item)
            if not math.isfinite(number):
                raise ValueError(f"{where} is {number}, which is not recorded")
            if value.tolerance == 0 and not value.exact:
                raise ValueError(
                    f"{where} is a float with a zero tolerance, which only an exact value has"
                )
            return float(f"{number:.12g}")
        raise ValueError(
            f"{where} has type {type(item).__name__}, not a number or text"
        )

    if isinstance(raw, (list, tuple)):
        return [one(item) for item in raw]
    return one(raw)


def _checked_outcome(definition: Definition, outcome: object) -> Outcome:
    where = f"check {definition.id!r}"
    if not isinstance(outcome, Outcome):
        raise TypeError(f"{where} returned {type(outcome).__name__}, not an Outcome")
    allowed = ("report",) if definition.kind == "report" else ("pass", "fail")
    if outcome.result not in allowed:
        raise ValueError(
            f"{where} returned result {outcome.result!r}, not one of {allowed}"
        )
    names = {condition.name for condition in definition.conditions}
    if len(set(outcome.failed)) != len(tuple(outcome.failed)):
        raise ValueError(f"{where} names a failed condition twice")
    unknown = sorted(set(outcome.failed) - names)
    if unknown:
        raise ValueError(f"{where} failed unknown conditions {unknown}")
    if (outcome.result == "fail") != bool(outcome.failed):
        raise ValueError(
            f"{where}: a fail names the conditions that failed, and a pass or report names none"
        )
    declared = {value.name for value in definition.values}
    extra = sorted(set(outcome.values) - declared)
    missing = sorted(declared - set(outcome.values))
    if extra:
        raise ValueError(
            f"{where} returned values its definition does not declare: {extra}"
        )
    if missing:
        raise ValueError(f"{where} did not record declared values: {missing}")
    return outcome


def input_form(entry: object) -> str | None:
    """Return which of ``INPUT_FORMS`` an input entry has, or ``None`` when it has none.

    An entry has a form when it is a mapping of text to non-empty text whose keys are exactly
    that form's keys.
    """
    if not isinstance(entry, Mapping) or not all(
        isinstance(k, str) and isinstance(v, str) and v for k, v in entry.items()
    ):
        return None
    return next(
        (form for form, keys in INPUT_FORMS.items() if set(entry) == keys), None
    )


_BLOBS: contextvars.ContextVar[
    tuple[Path | None, Mapping[str, sources.Source] | None, list[dict[str, str]]] | None
] = contextvars.ContextVar("fly_check_blobs", default=None)


@contextlib.contextmanager
def recording_blobs(
    root: Path | str | None, manifest: Mapping[str, sources.Source] | None = None
) -> Iterator[list[dict[str, str]]]:
    """Let a check inside the block read git blobs under ``root``, and record each one read.

    ``build_record`` runs each check inside this block with the session's root, so a blob a
    check reads is listed among its record's inputs, as a loaded file is.

    Args:
        root: The fly data root, holding each git source's clone at ``root / <source id>``;
            ``None`` lets no blob be read.
        manifest: The sources manifest; ``sources.load_sources()`` when omitted.

    Yields:
        The blobs read, each ``{source_id, path, commit}``, filled as they are read.
    """
    read: list[dict[str, str]] = []
    token = _BLOBS.set((None if root is None else Path(root), manifest, read))
    try:
        yield read
    finally:
        _BLOBS.reset(token)


def read_source_blob(source_id: str, path: str) -> bytes:
    """Return a file of a git source at its manifest commit, read with ``registry.read_blob``.

    The read is recorded by the enclosing ``recording_blobs`` block.

    Args:
        source_id: The manifest id of the git source.
        path: The file's path in the commit, with forward slashes.

    Raises:
        ValueError: Naming the source and path, when no ``recording_blobs`` block with a root
            is active, the source is not a git source of the manifest, or the file cannot be
            read.
    """
    where = f"{source_id}:{path}"
    active = _BLOBS.get()
    if active is None or active[0] is None:
        raise ValueError(
            f"{where}: a blob is read only inside recording_blobs, under a root"
        )
    root, manifest, read = active
    manifest = sources.load_sources() if manifest is None else manifest
    source = manifest.get(source_id)
    if source is None or source.kind != "git":
        raise ValueError(f"{where}: {source_id} is not a git source of the manifest")
    try:
        data = registry.read_blob(
            root / check_source_id(source_id), source.commit, path
        )
    except registry.ReadError as error:
        raise ValueError(f"{where}: cannot be read: {error}") from None
    entry = {"source_id": source_id, "path": path, "commit": source.commit}
    if entry not in read:
        read.append(entry)
    return data


def _inputs(
    check_id: str,
    arguments: Mapping[str, object],
    blobs: Iterable[Mapping[str, str]] = (),
) -> list[dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    for entry in blobs:
        item = dict(entry)
        found[json.dumps(item, sort_keys=True)] = item
    for name, argument in arguments.items():
        provenance = getattr(argument, "provenance", None)
        if not provenance:
            raise ValueError(f"{check_id}: the result of {name} carries no provenance")
        for entry in provenance:
            if input_form(entry) is None:
                raise ValueError(f"{check_id}: malformed provenance entry {entry!r}")
            item = dict(entry)
            found[json.dumps(item, sort_keys=True)] = item
    return [found[key] for key in sorted(found)]


def build_record(definition: Definition, session: object) -> dict[str, object]:
    """Run one check on loaded data and return its record.

    Each parameter of the check function names a loader module; its argument is
    ``session[name]``. The check runs inside ``recording_blobs`` with the session's ``root``
    (none for a session without one), so the git blobs it reads are among the record's inputs.

    Args:
        definition: The check's definition.
        session: A ``LoadedSession``, or any object giving a loaded result by loader name.

    Raises:
        ValueError: For an outcome or a value the record refuses.
    """
    parameters = inspect.signature(definition.function).parameters
    arguments = {name: session[name] for name in parameters}
    root = getattr(session, "root", None)
    with registry.recording_reads() as reads, recording_blobs(root) as blobs:
        outcome = definition.function(**arguments)
    outcome = _checked_outcome(definition, outcome)
    declared = {value.name: value for value in definition.values}
    return {
        "code_sha256": code_sha256(definition.module, loaders_of(definition)),
        "conditions": {c.name: c.tolerance for c in definition.conditions},
        "failed": sorted(outcome.failed),
        "id": definition.id,
        "inputs": _inputs(definition.id, arguments, blobs),
        "kind": definition.kind,
        "registry": {name: float(read) for name, read in sorted(reads.items())},
        "result": outcome.result,
        "role": definition.role,
        "test": definition.test,
        "values": {
            name: _recorded(definition.id, declared[name], raw)
            for name, raw in sorted(outcome.values.items())
        },
    }


def serialise(records: Iterable[Mapping[str, object]]) -> str:
    """Return the results file's text: ``{"schema": 1, "checks": [...]}`` sorted by id.

    Raises:
        ValueError: For a duplicate id, or a value JSON cannot hold exactly.
    """
    records = sorted(records, key=lambda record: str(record["id"]))
    ids = [record["id"] for record in records]
    if len(set(ids)) != len(ids):
        raise ValueError("a check id is recorded twice")
    data = {"checks": records, "schema": SCHEMA}
    return _canonical(data, allow_nan=False)


def _canonical(data: object, *, allow_nan: bool = True) -> str:
    return (
        json.dumps(
            data, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=allow_nan
        )
        + "\n"
    )


def write_results(text: str, path: Path | str) -> None:
    """Replace ``path`` with ``text`` in one step, through a temporary file beside it."""
    path = Path(path)
    handle, temporary = tempfile.mkstemp(
        prefix=".checks-", suffix=".json", dir=path.parent
    )
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(text.encode("utf-8"))
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


class _GivenLoaders:
    """The test seam's session: given loaders, each loaded once with one cache."""

    def __init__(
        self, loaders: Mapping[str, Callable[..., object]], cache: ExtractionCache
    ) -> None:
        """Hold the loaders and the cache they are given."""
        self._loaders = loaders
        self.cache = cache
        self._results: dict[str, object] = {}

    def __getitem__(self, name: str) -> object:
        """Return the result of loader ``name``, loading it on first use."""
        if name not in self._results:
            self._results[name] = self._loaders[name](cache=self.cache)
        return self._results[name]


def _records(
    given: Iterable[tuple[Definition, Mapping[str, Callable[..., object]]]] | None,
) -> list[dict[str, object]]:
    if given is None:
        root = data_root()
        if root is None:
            raise ValueError(
                "FLY_DATA_ROOT is not set: the checks run on the downloaded fly data"
            )
        registered = importlib.import_module(
            f"{FRAMEWORK_PACKAGE}.registered_checks"
        ).REGISTERED
        discover()
        definitions = [DEFINED[check_id] for check_id in registered]
        with loaded_session(root) as session:
            return [build_record(definition, session) for definition in definitions]
    cache = ExtractionCache()
    try:
        return [
            build_record(definition, session)
            for definition, session in _given_sessions(given, cache)
        ]
    finally:
        cache.close()


def _given_sessions(
    given: Iterable[tuple[Definition, Mapping[str, Callable[..., object]]]],
    cache: ExtractionCache,
) -> list[tuple[Definition, _GivenLoaders]]:
    """Pair each definition with a session, one per distinct mapping of loaders."""
    sessions: dict[int, _GivenLoaders] = {}
    paired = []
    for definition, loaders in given:
        session = sessions.setdefault(id(loaders), _GivenLoaders(loaders, cache))
        paired.append((definition, session))
    return paired


def main(
    argv: list[str] | None = None,
    checks: Iterable[tuple[Definition, Mapping[str, Callable[..., object]]]]
    | None = None,
) -> int:
    """Run the registered checks on the fly data and write their records.

    Args:
        argv: The command-line arguments: ``--write [--out PATH]``.
        checks: A test seam: ``(definition, loaders)`` pairs to run instead of the registered
            checks, without reading ``FLY_DATA_ROOT``; each loader is called with the cache.

    Returns:
        0 when every check ran and none failed; 1 when a check failed (its record is written)
        or raised (nothing is written).
    """
    parser = argparse.ArgumentParser(
        prog="python -I -m mosquito_cfd.fly.checks",
        description="Run the registered fly checks on the data and write their records.",
    )
    parser.add_argument("--write", action="store_true", help="write the results file")
    parser.add_argument(
        "--out", type=Path, default=RESULTS_PATH, help="the results file"
    )
    args = parser.parse_args(argv)
    if not args.write:
        parser.error("--write is required")
    try:
        records = _records(checks)
        text = serialise(records)
    except Exception as error:  # reported, and nothing is written
        print(f"fly checks: nothing written: {error}", file=sys.stderr)
        return 1
    try:
        write_results(text, args.out)
    except OSError as error:
        print(f"fly checks: nothing written to {args.out}: {error}", file=sys.stderr)
        return 1
    failing = [str(record["id"]) for record in records if record["result"] == "fail"]
    if failing:
        print(f"fly checks: failed: {', '.join(failing)}", file=sys.stderr)
        return 1
    return 0


# ----------------------------------------------------------------------------------------------
# The results check, which runs everywhere, and the data tests' rebuild
# ----------------------------------------------------------------------------------------------


def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError(f"duplicate keys in {keys}")
    return dict(pairs)


def _absolute(text: str) -> bool:
    return PureWindowsPath(text).anchor != "" or PurePosixPath(text).is_absolute()


def _value_problems(where: str, item: object, *, nested: bool = False) -> list[str]:
    if isinstance(item, list):
        if nested:
            return [f"{where} holds a list inside a list"]
        return [
            problem
            for one in item
            for problem in _value_problems(where, one, nested=True)
        ]
    if isinstance(item, bool):
        return [f"{where} is a bool"]
    if isinstance(item, (int, str)):
        return []
    if not isinstance(item, float):
        return [f"{where} has type {type(item).__name__}"]
    if not math.isfinite(item):
        return [f"{where} is {item}, not a finite number"]
    if float(f"{item:.12g}") != item:
        return [f"{where} is not rounded to 12 significant digits"]
    return []


def input_problems(
    where: str, entry: object, manifest: Mapping[str, sources.Source]
) -> list[str]:
    """Return how one input entry differs from the manifest.

    The entry must have one of ``INPUT_FORMS``: a blob for a ``git`` source, whose commit is
    the manifest's, and a file or member for any other, whose file the manifest lists with
    that SHA-256. No path may be absolute.

    Args:
        where: The prefix of each problem.
        entry: The input entry.
        manifest: The sources manifest by source id.
    """
    form = input_form(entry)
    if form is None:
        return [f"{where}: malformed input {entry!r}"]
    problems = [
        f"{where}: input {key} {entry[key]!r} is an absolute path"
        for key in _PATH_KEYS
        if key in entry and _absolute(entry[key])
    ]
    source = manifest.get(entry["source_id"])
    if source is None:
        return [*problems, f"{where}: input names no manifest source {entry!r}"]
    if (form == "blob") != (source.kind == "git"):
        return [
            *problems,
            f"{where}: a {form} input of {source.kind} source {source.id!r}; a git source is "
            "read as blobs and any other as files",
        ]
    if form == "blob":
        if entry["commit"] != source.commit:
            problems.append(
                f"{where}: input commit {entry['commit']!r} is not the manifest's"
            )
        return problems
    try:
        listed = source.file(entry["file"])
    except KeyError:
        problems.append(f"{where}: input file {entry['file']!r} is not in the manifest")
    else:
        if entry["sha256"] != listed.sha256:
            problems.append(
                f"{where}: input {entry['file']!r} has a SHA-256 other than the manifest's"
            )
    return problems


def _test_problems(where: str, test: str, repo_root: Path) -> list[str]:
    path, _, rest = test.partition("::")
    function = rest.partition("[")[0]
    nowhere = [f"{where}: test {test!r} names no file and top-level function"]
    if "\\" in test or "::" in function or _absolute(path) or not path.endswith(".py"):
        return nowhere
    root = repo_root.resolve()
    file = (root / path).resolve()
    if not file.is_relative_to(root) or not file.is_file():
        return nowhere
    try:
        tree = ast.parse(file.read_bytes(), filename=str(file))
    except (SyntaxError, ValueError) as error:
        return [f"{where}: test file {path!r} cannot be parsed: {error}"]
    for node in tree.body:
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == function
        ):
            arguments = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            if SESSION_FIXTURE not in {argument.arg for argument in arguments}:
                return [f"{where}: test {function} does not take {SESSION_FIXTURE}"]
            return []
    return [f"{where}: test {test!r} names no top-level function"]


def _record_problems(
    record: object,
    *,
    definitions: Mapping[str, Definition] | Checks,
    manifest: Mapping[str, object],
    sourced: Mapping[str, registry.FlyValue] | None,
    repo_root: Path,
    digests: dict[tuple[str, tuple[str, ...]], str],
) -> list[str]:
    if not isinstance(record, dict) or set(record) != RECORD_KEYS:
        return [f"malformed record {record!r:.120}"]
    check_id = record["id"]
    where = f"record {check_id!r}"
    if not isinstance(check_id, str):
        return [f"{where}: the id is not text"]
    if check_id not in definitions:
        return [f"{where}: no check of that id is defined"]
    definition = definitions[check_id]
    problems: list[str] = []
    expected = {
        "kind": definition.kind,
        "role": definition.role,
        "conditions": {c.name: c.tolerance for c in definition.conditions},
        "test": definition.test,
    }
    hashed = (definition.module, loaders_of(definition))
    if hashed not in digests:
        try:
            digests[hashed] = code_sha256(*hashed)
        except ValueError as error:
            digests[hashed] = f"cannot be computed: {error}"
    expected["code_sha256"] = digests[hashed]
    problems += [
        f"{where}: {key} differs from the current definition and code"
        for key, wanted in expected.items()
        if record[key] != wanted
    ]
    names = {c.name for c in definition.conditions}
    allowed = ("report",) if definition.kind == "report" else ("pass", "fail")
    failed = record["failed"]
    if (
        record["result"] not in allowed
        or not isinstance(failed, list)
        or not set(map(str, failed)) <= names
        or (record["result"] == "fail") != bool(failed)
    ):
        problems.append(f"{where}: result and failed do not agree with the definition")
    values = record["values"]
    if not isinstance(values, dict) or set(values) != {
        v.name for v in definition.values
    }:
        problems.append(f"{where}: values are not the declared values")
    else:
        for name, item in values.items():
            problems += _value_problems(f"{where}: value {name!r}", item)
    inputs = record["inputs"]
    if not isinstance(inputs, list):
        problems.append(f"{where}: inputs is not a list")
    else:
        for entry in inputs:
            problems += input_problems(where, entry, manifest)
    reads = record["registry"]
    if not isinstance(reads, dict):
        problems.append(f"{where}: registry is not a mapping")
    else:
        for name, recorded in reads.items():
            try:
                current = registry.value(name, sourced)
            except (KeyError, ValueError) as error:
                problems.append(
                    f"{where}: registry entry {name!r} cannot be read: {error}"
                )
                continue
            if recorded != current:
                problems.append(
                    f"{where}: registry entry {name!r} was read as {recorded!r}, "
                    f"the registry now gives {current!r}"
                )
    if isinstance(record["test"], str):
        problems += _test_problems(where, record["test"], repo_root)
    return problems


def results_problems(
    text: str,
    *,
    registered: Iterable[str],
    definitions: Mapping[str, Definition] | Checks,
    manifest: Mapping[str, object],
    sourced: Mapping[str, registry.FlyValue] | None = None,
    repo_root: Path | str = REPO_ROOT,
) -> list[str]:
    """Return every problem of a results file's text, without the data.

    Args:
        text: The results file's text.
        registered: The ids that must each have one record.
        definitions: The check definitions by id.
        manifest: The sources manifest by source id.
        sourced: The registry; ``registry.SOURCED`` when omitted.
        repo_root: The directory each record's ``test`` path is relative to.
    """
    problems: list[str] = []
    if "\r" in text:
        problems.append("the file holds a carriage return")
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicate_keys)
    except ValueError as error:
        return [*problems, f"the file is not JSON: {error}"]
    if _canonical(data) != text:
        problems.append("the file is not in its canonical serialisation")
    if not isinstance(data, dict) or set(data) != {"checks", "schema"}:
        return [*problems, "the file is not {schema, checks}"]
    if (
        type(data["schema"]) is not int
        or data["schema"] != SCHEMA
        or not isinstance(data["checks"], list)
    ):
        return [*problems, f"the file is not schema {SCHEMA} with a list of checks"]
    records = data["checks"]
    ids = [
        record.get("id")
        for record in records
        if isinstance(record, dict) and isinstance(record.get("id"), str)
    ]
    if len(set(ids)) != len(ids):
        problems.append("a check id is recorded twice")
    if ids != sorted(ids):
        problems.append("the records are not sorted by id")
    registered = set(registered)
    problems += [
        f"registered check {check_id!r} has no record"
        for check_id in sorted(registered - set(ids))
    ]
    problems += [
        f"record {check_id!r} has no registered check"
        for check_id in sorted(set(ids) - registered)
    ]
    digests: dict[tuple[str, tuple[str, ...]], str] = {}
    for record in records:
        problems += _record_problems(
            record,
            definitions=definitions,
            manifest=manifest,
            sourced=sourced,
            repo_root=Path(repo_root),
            digests=digests,
        )
    return problems


def _close(rebuilt: object, committed: object, tolerance: float) -> bool:
    numbers_only = (int, float)
    if isinstance(rebuilt, bool) or isinstance(committed, bool):
        return False
    if isinstance(rebuilt, list) or isinstance(committed, list):
        return (
            isinstance(rebuilt, list)
            and isinstance(committed, list)
            and len(rebuilt) == len(committed)
            and all(_close(a, b, tolerance) for a, b in zip(rebuilt, committed))
        )
    if isinstance(rebuilt, str) or isinstance(committed, str):
        return rebuilt == committed
    if not isinstance(rebuilt, numbers_only) or not isinstance(committed, numbers_only):
        return False
    scale = max(abs(rebuilt), abs(committed))
    return abs(rebuilt - committed) <= RELATIVE_TOLERANCE * scale + tolerance


def rebuild_problems(
    check_id: str,
    session: object,
    *,
    definitions: Mapping[str, Definition] | Checks | None = None,
    results_path: Path | str = RESULTS_PATH,
) -> list[str]:
    """Rebuild one check's record on the loaded data and compare it with the committed one.

    A ``result``, ``failed``, ``inputs`` or ``registry`` that differs is reported, and so is a
    value differing by more than ``1e-9 × max(|a|, |b|)`` plus the value's absolute tolerance.

    Args:
        check_id: The check to rebuild.
        session: The loaded data (the ``fly_loaded`` fixture).
        definitions: The check definitions; ``DEFINED`` after ``discover()`` when omitted.
        results_path: The committed results file.
    """
    if definitions is None:
        discover()
        definitions = DEFINED
    data = json.loads(Path(results_path).read_text(encoding="utf-8"))
    committed = next((r for r in data["checks"] if r.get("id") == check_id), None)
    if committed is None:
        return [f"{check_id}: no committed record"]
    definition = definitions[check_id]
    rebuilt = build_record(definition, session)
    problems = [
        f"{check_id}: {key} is {rebuilt[key]!r} on the data, committed {committed.get(key)!r}"
        for key in ("result", "failed", "inputs", "registry")
        if rebuilt[key] != committed.get(key)
    ]
    if not isinstance(committed.get("values"), dict):
        return [*problems, f"{check_id}: the committed values are not a mapping"]
    tolerances = {value.name: value.tolerance for value in definition.values}
    for name in sorted(set(rebuilt["values"]) | set(committed["values"])):
        if name not in rebuilt["values"] or name not in committed["values"]:
            problems.append(f"{check_id}: value {name!r} is not in both records")
        elif not _close(
            rebuilt["values"][name], committed["values"][name], tolerances[name]
        ):
            problems.append(
                f"{check_id}: value {name!r} is {rebuilt['values'][name]!r} on the data, "
                f"committed {committed['values'][name]!r}"
            )
    return problems


if __name__ == "__main__":
    # Run with ``-m``, this file is ``__main__``, while every family module imports
    # ``mosquito_cfd.fly.checks``: main runs from that module, so ``DEFINED`` is the one the
    # families fill.
    from mosquito_cfd.fly import checks as _checks

    raise SystemExit(_checks.main())
