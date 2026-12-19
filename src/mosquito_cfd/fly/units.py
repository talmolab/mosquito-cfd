"""The one place where the fly data's units are converted.

Loaders return values in the unit the file holds them in; every consumer converts through this
module. Each canonical unit of ``registry.UNIT_ALIASES`` has a factor to centimetre-gram-second
units, each a power of ten except the degree's. Dimensions are read from ``UNIT_ALIASES`` itself,
so an angular rate is never taken for a cyclic one: no factor turns ``Hz`` into ``rad/s`` or the
reverse, ``reduced_frequency`` reads the frequency's unit before converting it, and
``nondimensionalise`` refuses angles and bare rates. The module holds no default scale.
"""

from __future__ import annotations

import math
import numbers

import numpy as np

from mosquito_cfd.fly import registry as _registry

_DEGREE = math.pi / 180

# Each canonical unit -> (its CGS unit, the factor that converts a value into it).
FACTORS: dict[str, tuple[str, float]] = {
    "s": ("s", 10.0**0),
    "ms": ("s", 10.0**-3),
    "us": ("s", 10.0**-6),
    "Hz": ("Hz", 10.0**0),
    "kHz": ("Hz", 10.0**3),
    "s^-1": ("s^-1", 10.0**0),
    "fps": ("fps", 10.0**0),
    "rad/s": ("rad/s", 10.0**0),
    "deg/s": ("rad/s", _DEGREE),
    "deg": ("rad", _DEGREE),
    "rad": ("rad", 10.0**0),
    "m": ("cm", 10.0**2),
    "cm": ("cm", 10.0**0),
    "mm": ("cm", 10.0**-1),
    "um": ("cm", 10.0**-4),
    "kg": ("g", 10.0**3),
    "g": ("g", 10.0**0),
    "mg": ("g", 10.0**-3),
    "ug": ("g", 10.0**-6),
    "kg/m^3": ("g/cm^3", 10.0**-3),
    "g/cm^3": ("g/cm^3", 10.0**0),
    "Pa s": ("g/(cm s)", 10.0**1),
    "mPa s": ("g/(cm s)", 10.0**-2),
    "g/(cm s)": ("g/(cm s)", 10.0**0),
    "m^2/s": ("cm^2/s", 10.0**4),
    "cSt": ("cm^2/s", 10.0**-2),
    "m/s^2": ("cm/s^2", 10.0**2),
    "cm/s^2": ("cm/s^2", 10.0**0),
    "kg m^2": ("g cm^2", 10.0**7),
    "g cm^2": ("g cm^2", 10.0**0),
    "m/s": ("cm/s", 10.0**2),
    "cm/s": ("cm/s", 10.0**0),
    "mm/s": ("cm/s", 10.0**-1),
    "m^2": ("cm^2", 10.0**4),
    "cm^2": ("cm^2", 10.0**0),
    "mm^2": ("cm^2", 10.0**-2),
    "m^4": ("cm^4", 10.0**8),
    "mm^4": ("cm^4", 10.0**-4),
    "N": ("dyn", 10.0**5),
    "mN": ("dyn", 10.0**2),
    "uN": ("dyn", 10.0**-1),
    "dyn": ("dyn", 10.0**0),
    "N m": ("dyn cm", 10.0**7),
    "N mm": ("dyn cm", 10.0**4),
    "mN mm": ("dyn cm", 10.0**1),
    "dyn cm": ("dyn cm", 10.0**0),
    "%": ("", 10.0**-2),
}

# CGS units that are conversion targets but not themselves in the registry's table.
_CGS_ONLY_DIMENSIONS = {
    "cm^2/s": "length^2/time",
    "cm^4": "length^4",
    "": "dimensionless",
}

_BASES = ("length", "time", "mass")


def _canonical(unit: object) -> str:
    """Return the canonical spelling of a unit the registry's table holds, or raise."""
    if not isinstance(unit, str):
        raise ValueError(f"a unit must be text, not {unit!r}")
    known = _registry.UNIT_ALIASES.get(unit.strip())
    if known is None or known.canonical not in FACTORS:
        raise ValueError(f"unit {unit!r} is not supported")
    return known.canonical


def dimension(unit: str) -> str:
    """Return a unit's dimension as the registry's table gives it.

    The CGS targets that the table lacks (``cm^2/s``, ``cm^4`` and the empty unit of a plain
    fraction) are included.

    Args:
        unit: A spelling in ``registry.UNIT_ALIASES``, or a CGS target of this module.

    Raises:
        ValueError: For a unit neither holds.
    """
    if isinstance(unit, str) and unit in _CGS_ONLY_DIMENSIONS:
        return _CGS_ONLY_DIMENSIONS[unit]
    known = _registry.UNIT_ALIASES.get(unit.strip()) if isinstance(unit, str) else None
    if known is None:
        raise ValueError(f"unit {unit!r} is not supported")
    return known.dimension


def _scaled(value: object, factor: float) -> float | np.ndarray:
    if isinstance(value, np.ndarray):
        if value.dtype.kind not in "iuf":
            raise ValueError(f"an array of dtype {value.dtype} is not converted")
        return value.astype(np.float64) * factor
    if isinstance(
        value, (bool, np.bool_, np.timedelta64, np.datetime64)
    ) or not isinstance(value, numbers.Real):
        raise ValueError(f"{value!r} is not a real number")
    try:
        return float(value) * factor
    except OverflowError:
        raise ValueError("an int beyond the float range is not converted") from None


def to_cgs(value: float | np.ndarray, unit: str) -> tuple[float | np.ndarray, str]:
    """Convert a value or an array into centimetre-gram-second units.

    Degrees become radians and ``deg/s`` becomes ``rad/s``; ``kHz`` becomes ``Hz``; ``fps`` and
    ``s^-1`` keep their unit. No cyclic rate becomes angular, and no angular rate cyclic.

    Args:
        value: A real number or a numeric array, of any sign; an array is copied as float64.
        unit: Any spelling in ``registry.UNIT_ALIASES``.

    Returns:
        The converted value and its CGS unit.

    Raises:
        ValueError: For an unsupported unit, a bool, or anything that is not a real number or a
            numeric array.
    """
    cgs_unit, factor = FACTORS[_canonical(unit)]
    return _scaled(value, factor), cgs_unit


def registry_cgs(
    name: str, registry: dict[str, _registry.FlyValue] | None = None
) -> tuple[float, str]:
    """Return a registry entry's value in CGS units.

    The value is read through ``registry.value``, so every refusal there applies: no value, a
    qualifier other than ``=``, a value not in effect, an unresolved conflict. A list entry is one
    printed element, and converts as that element.

    Args:
        name: The entry's name.
        registry: The registry to read; ``registry.SOURCED`` when omitted.
    """
    sourced = _registry.SOURCED if registry is None else registry
    number = _registry.value(name, sourced)
    return to_cgs(number, sourced[name].unit)


def _positive_real(name: str, value: object) -> float:
    """Return ``value`` as a finite, positive float, as ``flight_scale`` validates it."""
    if isinstance(
        value, (bool, np.bool_, np.timedelta64, np.datetime64)
    ) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a finite positive number (got {value!r})")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(
            f"{name} must be finite and positive (got an int beyond the float range)"
        ) from None
    if not (math.isfinite(number) and number > 0):
        raise ValueError(f"{name} must be finite and positive (got {number})")
    return number


def _quantity(name: str, pair: object, wanted: str) -> float:
    """Return a ``(value, unit)`` pair in CGS, after checking the value and the dimension."""
    if not (isinstance(pair, tuple) and len(pair) == 2):
        raise ValueError(f"{name} must be a (value, unit) pair, not {pair!r}")
    value, unit = pair
    _positive_real(name, value)
    got = dimension(unit)
    if got != wanted:
        raise ValueError(f"{name} in {unit!r} has dimension {got}, not {wanted}")
    converted, _ = to_cgs(value, unit)
    return _positive_real(name, converted)


def reynolds_number(
    speed: tuple[float, str],
    length: tuple[float, str],
    kinematic_viscosity: tuple[float, str],
) -> float:
    """Return ``speed * length / kinematic_viscosity``, each converted to CGS first.

    Args:
        speed: ``(value, unit)`` of dimension ``length/time``.
        length: ``(value, unit)`` of dimension ``length``.
        kinematic_viscosity: ``(value, unit)`` of dimension ``length^2/time``.

    Raises:
        ValueError: For a value that is not finite and positive, a bool, or a unit of another
            dimension.
    """
    u = _quantity("speed", speed, "length/time")
    ell = _quantity("length", length, "length")
    nu = _quantity("kinematic viscosity", kinematic_viscosity, "length^2/time")
    return u * ell / nu


def reduced_frequency(
    frequency: tuple[float, str],
    length: tuple[float, str],
    speed: tuple[float, str],
) -> float:
    """Return ``k = pi * frequency * length / speed``, Definition L of ``flight_scale``.

    Definition L is this project's own; no literature source defines it, so it has no locator.
    It equals ``omega * length / (2 * speed)`` with ``omega = 2 * pi * frequency``, which is why
    the frequency must be in cycles per second. Under Definition L, ``length`` is the mean chord
    ``cbar = S / R`` (wing area over wing length) and ``speed`` is the mean stroke speed at the
    radius of gyration, ``U = 2 * stroke * f * r2``, with ``stroke`` the total peak-to-peak stroke
    angle in radians; another length or speed gives another quantity under the same name.

    Args:
        frequency: ``(value, unit)`` in ``Hz`` or ``kHz``: the unit is read before conversion,
            and an angular rate, ``s^-1`` or ``fps`` is refused.
        length: ``(value, unit)`` of dimension ``length``: the mean chord, for Definition L.
        speed: ``(value, unit)`` of dimension ``length/time``: ``U``, for Definition L.

    Raises:
        ValueError: For a frequency in any other unit, or a bad value or dimension.
    """
    if not (isinstance(frequency, tuple) and len(frequency) == 2):
        raise ValueError(f"frequency must be a (value, unit) pair, not {frequency!r}")
    if _canonical(frequency[1]) not in ("Hz", "kHz"):
        raise ValueError(
            f"frequency must be in Hz or kHz (cycles per second), not {frequency[1]!r}"
        )
    f = _quantity("frequency", frequency, "1/time")
    ell = _quantity("length", length, "length")
    u = _quantity("speed", speed, "length/time")
    return math.pi * f * ell / u


def _exponents(dim: str) -> dict[str, int]:
    """Split a dimension of the registry's table into powers of length, time and mass."""
    if dim == "dimensionless":
        return {}

    def refuse() -> ValueError:
        return ValueError(
            f"cannot split the dimension {dim!r} into length, time and mass"
        )

    numerator, _, denominator = dim.partition("/")
    if "/" in denominator or numerator.strip() == "":
        raise refuse()
    powers: dict[str, int] = {}
    for sign, part in ((1, numerator.strip()), (-1, denominator.strip())):
        if part.startswith("(") and part.endswith(")"):
            part = part[1:-1]
        if part == "" or (sign == 1 and part == "1" and denominator):
            continue
        for factor in part.split("*"):
            base, _, power = factor.strip().partition("^")
            if base not in _BASES or (power and not power.isdigit()):
                raise refuse()
            powers[base] = powers.get(base, 0) + sign * int(power or 1)
    return powers


def nondimensionalise(
    value: float | np.ndarray,
    unit: str,
    *,
    length: tuple[float, str],
    time: tuple[float, str],
    mass: tuple[float, str],
) -> float | np.ndarray:
    """Divide a value by the product of scales its unit's dimension gives.

    Args:
        value: A real number or a numeric array.
        unit: Its unit; the dimension holds no angle, is not ``1/time`` and splits into length,
            time and mass.
        length: The length scale, ``(value, unit)``.
        time: The time scale, ``(value, unit)``.
        mass: The mass scale, ``(value, unit)``.

    Raises:
        ValueError: For an angle, a bare rate (whose cycle convention would be lost), a
            dimension that does not split, or a scale that is not finite and positive or has
            the wrong dimension.
    """
    dim = dimension(unit)
    if "angle" in dim:
        raise ValueError(f"unit {unit!r} holds an angle ({dim}); angles are not scaled")
    if dim == "1/time":
        raise ValueError(
            f"unit {unit!r} is a rate ({dim}) whose cycle convention would be lost"
        )
    powers = _exponents(dim)
    scales = {
        "length": _quantity("length scale", length, "length"),
        "time": _quantity("time scale", time, "time"),
        "mass": _quantity("mass scale", mass, "mass"),
    }
    divisor = math.prod(scales[base] ** power for base, power in powers.items())
    converted, _ = to_cgs(value, unit)
    return converted / divisor
