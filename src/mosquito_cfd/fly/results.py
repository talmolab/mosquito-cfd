"""The shared base of every loader's result: units, bases and array fields.

A loader returns a frozen dataclass built on ``LoadedResult``. Its array fields are the dataclass
fields annotated ``numpy.ndarray`` (a scalar setting is a 0-d array); text labels are tuples of
``str`` and are not array fields. Each class declares, for each array field, its unit in
``UNITS`` and how that unit and sign are known in ``BASIS``. This module imports no ``checks`` or
``load_*`` module, so a loader and a check family can both import it.
"""

from __future__ import annotations

import dataclasses
import typing
from collections.abc import Iterator, Mapping
from types import MappingProxyType
from typing import ClassVar

import numpy as np


class LoadedResult:
    """The mixin every loader result and keyed record is built on."""

    UNITS: ClassVar[Mapping[str, str]] = MappingProxyType({})
    BASIS: ClassVar[Mapping[str, str]] = MappingProxyType({})
    # For each field with a ``file:`` basis: the ``source_id``, ``file`` and, for an archive
    # member, ``member`` its provenance entry names, so the basis test resolves it without data.
    FILE_OF: ClassVar[Mapping[str, Mapping[str, str]]] = MappingProxyType({})

    @classmethod
    def array_fields(cls) -> tuple[str, ...]:
        """Return the names of the dataclass fields annotated ``numpy.ndarray``, in order.

        Raises:
            TypeError: When the class is not a dataclass, or a field's annotation holds
                ``numpy.ndarray`` without being exactly it (``NDArray[...]``, an optional or a
                container of arrays), so no array escapes its unit and basis.
        """
        if not dataclasses.is_dataclass(cls):
            raise TypeError(f"{cls.__qualname__} is not a dataclass")
        hints = typing.get_type_hints(cls)
        names = []
        for field in dataclasses.fields(cls):
            hint = hints.get(field.name)
            if hint is np.ndarray:
                names.append(field.name)
            elif _holds_ndarray(hint):
                raise TypeError(
                    f"{cls.__qualname__}.{field.name} is annotated {hint!r}: an array field "
                    "is annotated numpy.ndarray exactly"
                )
        return tuple(names)

    @classmethod
    def unit_of(cls, field: str) -> tuple[str, str]:
        """Return the unit of array field ``field`` and the basis for that unit.

        Raises:
            KeyError: When ``field`` is not an array field of the class.
            ValueError: When its basis is ``unresolved:``, so no code takes that unit as known.
        """
        if field not in cls.array_fields():
            raise KeyError(f"{cls.__qualname__} has no array field {field!r}")
        basis = cls.BASIS[field]
        if basis.startswith("unresolved:"):
            raise ValueError(
                f"{cls.__qualname__}.{field}: its unit {cls.UNITS[field]!r} rests on {basis}, "
                "which is not settled"
            )
        return cls.UNITS[field], basis


def is_result_class(candidate: object) -> bool:
    """Say whether ``candidate`` is a dataclass built on ``LoadedResult``.

    Args:
        candidate: Any object.
    """
    return (
        isinstance(candidate, type)
        and issubclass(candidate, LoadedResult)
        and dataclasses.is_dataclass(candidate)
    )


def _holds_ndarray(hint: object) -> bool:
    """Say whether a type annotation holds ``numpy.ndarray`` anywhere inside it."""
    if hint is np.ndarray or typing.get_origin(hint) is np.ndarray:
        return True
    return any(_holds_ndarray(argument) for argument in typing.get_args(hint))


def nested_results(result: LoadedResult) -> Iterator[LoadedResult]:
    """Yield ``result`` and every result record held in its fields, keyed or in a sequence.

    Args:
        result: A loaded result.
    """
    yield result
    for field in dataclasses.fields(result):
        yield from _held(getattr(result, field.name))


def _held(value: object) -> Iterator[LoadedResult]:
    if isinstance(value, LoadedResult):
        yield from nested_results(value)
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _held(item)
    elif isinstance(value, (tuple, list)):
        for item in value:
            yield from _held(item)


def index_fields(result: LoadedResult) -> dict[str, set[str]]:
    """Return the dtypes found in each ``index`` field of ``result`` and its records.

    Args:
        result: A loaded result.

    Returns:
        ``"Class.field"`` mapped to the dtype names its arrays hold, over every record.
    """
    found: dict[str, set[str]] = {}
    for item in nested_results(result):
        cls = type(item)
        for name in cls.array_fields():
            if cls.BASIS.get(name) == "index":
                array = getattr(item, name)
                dtype = (
                    array.dtype.name
                    if isinstance(array, np.ndarray)
                    else type(array).__name__
                )
                found.setdefault(f"{cls.__qualname__}.{name}", set()).add(dtype)
    return found


def non_int64_index_fields(result: LoadedResult) -> list[str]:
    """Return every ``index`` field, in ``result`` or a record it holds, not held as ``int64``.

    Args:
        result: A loaded result.

    Returns:
        The fields as ``"Class.field"``, sorted.
    """
    return sorted(
        name for name, dtypes in index_fields(result).items() if dtypes != {"int64"}
    )
