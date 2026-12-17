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

import importlib
import math
import pkgutil
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass

from mosquito_cfd.fly import registry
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
