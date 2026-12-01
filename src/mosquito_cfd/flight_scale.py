"""Real *Anopheles coluzzii* flight numbers and a like-for-like map of our dimensionless values.

Change ``add-anopheles-flight-numbers`` (#217). The page ``docs/mosquito-flight-scale.md`` is
rendered from this module by ``tests/_flight_scale_blocks.py``.

Two definitions are applied by the same functions to the simulation and to the mosquito:

- **Definition L** (this project's own; neither source defines it): the mean stroke speed at the
  radius of gyration ``U = 2 * Phi * f * r2`` (``Phi`` the *total* peak-to-peak stroke),
  ``Re_L = U * cbar / nu`` and the reduced frequency ``k = pi * f * cbar / U``.
- **Definition P**: the repo's :func:`~mosquito_cfd.force_surrogate.sweep.compute_reynolds`
  (peak speed at ``R/2``, half-amplitude input, no chord) multiplied by the maximum chord.

Constants are read at call time from module objects (never ``from ... import``) and are never
used as default argument values, so tests can perturb them (design D7).
"""

import math

from mosquito_cfd.force_surrogate import sweep

# U.S. Standard Atmosphere 1976 (NOAA-S/T 76-1562): eq (51) beta and Sutherland's S, p. 19
# (table 2 on p. 2 misprints S as 110 K); R* and P0, p. 3; M0, p. 9.
USSA_BETA = 1.458e-6  # kg / (s m K^1/2)
USSA_SUTHERLAND_S_K = 110.4  # K
USSA_R_STAR = 8.31432e3  # N m / (kmol K)
USSA_P0_PA = 1.013250e5  # Pa
USSA_M0 = 28.9644  # kg / kmol

_ABSOLUTE_ZERO_C = -273.15


def _kelvin(t_celsius: float) -> float:
    if not math.isfinite(t_celsius) or t_celsius <= _ABSOLUTE_ZERO_C:
        raise ValueError(
            f"temperature must be finite and above absolute zero (got {t_celsius} C)"
        )
    return t_celsius - _ABSOLUTE_ZERO_C


def _positive(name: str, value: float) -> float:
    if not (math.isfinite(value) and value > 0):
        raise ValueError(f"{name} must be finite and positive (got {value})")
    return value


def air_dynamic_viscosity_ussa1976(t_celsius: float) -> float:
    """Dynamic viscosity of air, USSA 1976 eq (51): ``mu = beta T^1.5 / (T + S)``.

    Args:
        t_celsius: Air temperature [deg C].

    Returns:
        Dynamic viscosity [Pa s].

    Raises:
        ValueError: If the temperature is not finite or not above absolute zero.
    """
    t = _kelvin(t_celsius)
    return USSA_BETA * t**1.5 / (t + USSA_SUTHERLAND_S_K)


def air_density_ussa1976(t_celsius: float) -> float:
    """Density of dry air at the standard sea-level pressure, USSA 1976 eq (42).

    ``rho = P0 * M0 / (R* * T)`` (``T_M = T`` below 80 km).

    Args:
        t_celsius: Air temperature [deg C].

    Returns:
        Density [kg / m^3].

    Raises:
        ValueError: If the temperature is not finite or not above absolute zero.
    """
    t = _kelvin(t_celsius)
    return USSA_P0_PA * USSA_M0 / (USSA_R_STAR * t)


def air_kinematic_viscosity_ussa1976(t_celsius: float) -> float:
    """Kinematic viscosity of air, USSA 1976 eq (52): ``nu = mu / rho``.

    Args:
        t_celsius: Air temperature [deg C].

    Returns:
        Kinematic viscosity [m^2 / s].

    Raises:
        ValueError: If the temperature is not finite or not above absolute zero.
    """
    return air_dynamic_viscosity_ussa1976(t_celsius) / air_density_ussa1976(t_celsius)


def mean_speed_at_r2(total_stroke_deg: float, frequency: float, r2: float) -> float:
    """Mean stroke speed at the radius of gyration, ``U = 2 * radians(Phi) * f * r2``.

    Holds for any stroke that is monotone within each half-stroke (for a sinusoid the peak
    speed is ``pi/2`` times this).

    Args:
        total_stroke_deg: Total (peak-to-peak) stroke amplitude ``Phi`` [deg]; ours is
            ``2 * phi0``.
        frequency: Wingbeat frequency (Hz, or f* in simulation units).
        r2: Radius of gyration (m, or chords).

    Returns:
        Mean stroke speed at ``r2`` (in the units of ``r2 * frequency``).

    Raises:
        ValueError: If any input is not finite and positive.
    """
    phi = math.radians(_positive("total_stroke_deg", total_stroke_deg))
    return 2.0 * phi * _positive("frequency", frequency) * _positive("r2", r2)


def reynolds_mean_chord_r2(
    total_stroke_deg: float, frequency: float, r2: float, mean_chord: float, nu: float
) -> float:
    """Definition L Reynolds number, ``Re_L = U * cbar / nu``.

    Args:
        total_stroke_deg: Total (peak-to-peak) stroke amplitude [deg].
        frequency: Wingbeat frequency (Hz, or f*).
        r2: Radius of gyration (m, or chords).
        mean_chord: Mean chord ``cbar = S / R`` (m, or chords).
        nu: Kinematic viscosity (m^2/s, or nu*).

    Returns:
        The dimensionless Reynolds number.

    Raises:
        ValueError: If any input is not finite and positive.
    """
    u = mean_speed_at_r2(total_stroke_deg, frequency, r2)
    return u * _positive("mean_chord", mean_chord) / _positive("nu", nu)


def reduced_frequency(total_stroke_deg: float, mean_chord: float, r2: float) -> float:
    """Definition L reduced frequency, ``k = pi * f * cbar / U = pi * cbar / (2 Phi r2)``.

    ``k`` is ``pi/2`` divided by the number of chords the wing travels at ``r2`` per
    half-stroke; it does not depend on frequency, viscosity or absolute size.

    Args:
        total_stroke_deg: Total (peak-to-peak) stroke amplitude [deg].
        mean_chord: Mean chord ``cbar`` (any length unit).
        r2: Radius of gyration (same unit as ``mean_chord``).

    Returns:
        The dimensionless reduced frequency.

    Raises:
        ValueError: If any input is not finite and positive.
    """
    phi = math.radians(_positive("total_stroke_deg", total_stroke_deg))
    return (
        math.pi
        * _positive("mean_chord", mean_chord)
        / (2.0 * phi * _positive("r2", r2))
    )


def reynolds_repo(
    total_stroke_deg: float,
    frequency: float,
    nu: float,
    length: float,
    max_chord: float,
) -> float:
    """Definition P: the repo's ``compute_reynolds`` evaluated on any wing, times its chord.

    ``compute_reynolds(Phi / 2, f, nu, r_mid=R/2) * c_max``. ``compute_reynolds`` takes the
    half-amplitude and no chord; it lets a NaN ``nu`` through, so inputs are checked here.

    Args:
        total_stroke_deg: Total (peak-to-peak) stroke amplitude [deg].
        frequency: Wingbeat frequency (Hz, or f*).
        nu: Kinematic viscosity (m^2/s, or nu*).
        length: Wing length ``R`` hinge to tip (m, or chords); the arm is ``R/2``.
        max_chord: Maximum chord ``c_max`` (same unit as ``length``).

    Returns:
        The dimensionless Reynolds number.

    Raises:
        ValueError: If any input is not finite and positive.
    """
    for name, value in (
        ("total_stroke_deg", total_stroke_deg),
        ("frequency", frequency),
        ("nu", nu),
        ("length", length),
        ("max_chord", max_chord),
    ):
        _positive(name, value)
    core = sweep.compute_reynolds(
        total_stroke_deg / 2.0, frequency, nu, r_mid=length / 2.0
    )
    return core * max_chord
