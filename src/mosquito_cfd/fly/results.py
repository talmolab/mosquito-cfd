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
from collections.abc import Mapping
from types import MappingProxyType
from typing import ClassVar

import numpy as np


class LoadedResult:
    """The mixin every loader result and keyed record is built on."""

    UNITS: ClassVar[Mapping[str, str]] = MappingProxyType({})
    BASIS: ClassVar[Mapping[str, str]] = MappingProxyType({})

    @classmethod
    def array_fields(cls) -> tuple[str, ...]:
        """Return the names of the dataclass fields annotated ``numpy.ndarray``, in order.

        Raises:
            TypeError: When the class is not a dataclass.
        """
        if not dataclasses.is_dataclass(cls):
            raise TypeError(f"{cls.__qualname__} is not a dataclass")
        hints = typing.get_type_hints(cls)
        return tuple(
            field.name
            for field in dataclasses.fields(cls)
            if hints.get(field.name) is np.ndarray
        )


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
