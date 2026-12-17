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

import ast
import contextlib
import importlib
import importlib.util
import math
import pkgutil
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from mosquito_cfd.fly import registry
from mosquito_cfd.fly.extraction import ExtractionCache
from mosquito_cfd.fly.results import is_result_class

KINDS = ("pass-fail", "report")
ROLES = ("convention", "cross-source", "internal", "report")
GRADES = ("unit and sign", "unit")
RESULTS = ("pass", "fail", "report")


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
    if kind == "pass-fail" and inputs:
        raise refuse("only a report check names its required inputs")
    if not isinstance(test, str) or "::" not in test:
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

    def inside(module: str) -> bool:
        return module == package or module.startswith(package + ".")

    seen = {name}
    todo = [name]
    while todo:
        for module in direct_imports(todo.pop()):
            if inside(module) and module not in seen:
                seen.add(module)
                todo.append(module)
    return tuple(sorted(seen))


def closure_problems(module: str, package: str = "mosquito_cfd.fly") -> list[str]:
    """Return every ``load_*`` module and ``registered_checks`` in ``module``'s import closure.

    A family module imports ``checks``, so a loader or the registered list reached from
    ``checks`` would enter every check's ``code_sha256``; ``checks`` finds both by name at run
    time instead.

    Args:
        module: The module whose closure is walked, by name.
        package: The package the walk stays in.
    """
    return [
        found
        for found in import_closure(module, package)
        if found != module
        and (
            found.rpartition(".")[2].startswith("load_")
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

        Raises:
            KeyError: For a name that is not a loader module of the package.
            ValueError: For a loader module without ``LOADER``.
        """
        if name not in self._results:
            module = self._modules[name]
            loader = getattr(module, "LOADER", None)
            if loader is None:
                raise ValueError(f"loader module {module.__name__} has no LOADER")
            self._results[name] = loader(cache=self.cache)
        return self._results[name]


@contextlib.contextmanager
def loaded_session(
    root: Path | str, package: str = "mosquito_cfd.fly"
) -> Iterator[LoadedSession]:
    """Yield a ``LoadedSession`` and close its extraction cache on exit, raised or not.

    The loaders are found by importing every ``load_*`` module of ``package`` by name at run
    time, never by a static import, and each is called with the session's cache.

    Args:
        root: The fly data root.
        package: The package whose ``load_*`` modules are the loaders.
    """
    cache = ExtractionCache()
    try:
        yield LoadedSession(Path(root), package, cache)
    finally:
        cache.close()
