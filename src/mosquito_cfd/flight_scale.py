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

import hashlib
import io
import math
import numbers
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from mosquito_cfd.force_surrogate import constants, sweep

_FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
VAN_VEEN_DB_PATH = _FIXTURES / "van_veen_2022" / "wing_geometry_DB.mat"
VAN_VEEN_DB_SHA256 = "2625e24c99526f503a763782f7e7ed0b0773959472c47f0e70341a7c32144766"
MUIJRES_S2_PATH = _FIXTURES / "muijres_2017" / "databaseS2_FourierSeries.mat"
MUIJRES_S2_SHA256 = "e0e09d060ab4662ac0e122a2e5ba5f26f6d54ab10e3e35b859d5eaaabfdbbdb4"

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


# ---------------------------------------------------------------------------
# Planforms
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Planform:
    """One wing's planform in a single unit system (SI for the mosquito, chords for ours).

    Attributes:
        length: Hinge-to-tip length ``R``.
        area: One-wing area ``S``.
        s_yy: Spanwise second moment of area ``S_yy = integral c y^2 dy``.
        mean_chord: Mean chord ``cbar`` (``S/R`` for the mosquito, ``S/SPAN`` for ours).
        max_chord: Maximum chord ``c_max``.
        stored_s_yy: The source's own stored ``S_yy`` where one exists (else ``None``).
    """

    length: float
    area: float
    s_yy: float
    mean_chord: float
    max_chord: float
    stored_s_yy: float | None = None

    @property
    def r2(self) -> float:
        """Radius of gyration ``sqrt(S_yy / S)``."""
        return math.sqrt(self.s_yy / self.area)

    @property
    def aspect_ratio(self) -> float:
        """Aspect ratio ``R^2 / S`` of one wing."""
        return self.length**2 / self.area


def _checked_bytes(path: Path, sha256: str) -> bytes:
    """The file's bytes, read once, after checking them against the pinned sha256."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(
            f"fixture not found: {path}. The .mat fixtures live under tests/fixtures/ and "
            "are read from a source checkout; an installed package does not include them."
        )
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha256:
        raise ValueError(f"sha256 mismatch for {path}: {digest} != pinned {sha256}")
    return data


def _loadmat(data: bytes) -> dict:
    """Parse ``.mat`` bytes; scipy is imported here so the module imports without it."""
    try:
        from scipy.io import loadmat
    except ImportError as err:
        raise ImportError(
            "reading the .mat fixtures needs scipy, which is in the viz dependency group: "
            "run `uv sync --group viz`"
        ) from err
    return loadmat(io.BytesIO(data), squeeze_me=True)


def van_veen_mosquito_wing(path: Path | None = None) -> Planform:
    """Van Veen et al. (2022)'s CFD mosquito wing, from the committed supplementary file.

    Integrates the stored chord profile with the trapezoid rule over **all** stored samples
    (the stored ``y`` starts 22 um inboard of the hinge). The paper describes the planform as
    "based on the wing morphology" of *A. coluzzii* (p. A3-14).

    Args:
        path: The ``wing_geometry_DB.mat`` file; defaults to the committed fixture.

    Returns:
        The planform in SI units.

    Raises:
        FileNotFoundError: If the file is missing (the fixture needs a source checkout).
        ValueError: If the file's sha256 differs from the pinned one.
        ImportError: If scipy (the ``viz`` dependency group) is not installed.
    """
    db = _loadmat(_checked_bytes(path or VAN_VEEN_DB_PATH, VAN_VEEN_DB_SHA256))
    i = [str(w) for w in db["wing"]].index("mosquito")
    y = np.asarray(db["y"][i], dtype=np.float64)
    chord = np.asarray(db["c"][i], dtype=np.float64)
    length = float(db["span"][i])
    area = float(np.trapezoid(chord, y))
    return Planform(
        length=length,
        area=area,
        s_yy=float(np.trapezoid(chord * y**2, y)),
        mean_chord=area / length,
        max_chord=float(db["chord_max"][i]),
        stored_s_yy=float(db["Syy"][i]),
    )


def sim_planform() -> Planform:
    """Our wing's nominal outline: an ellipse of length SPAN, maximum chord CHORD at mid-span.

    The root is at ``R_TIP - SPAN`` (the hinge, for the committed constants). ``S_yy`` is the
    closed form ``S * (y_c^2 + a^2/4)`` with ``a = SPAN/2`` and ``y_c = R_TIP - a``. The
    marker-based ``R_GYRATION`` used by ``F_ref`` is not this ``r2`` (design D1).

    Returns:
        The planform in chord units.
    """
    a = constants.SPAN / 2.0
    y_c = constants.R_TIP - a
    area = math.pi / 4.0 * constants.CHORD * constants.SPAN
    return Planform(
        length=constants.R_TIP,
        area=area,
        s_yy=area * (y_c**2 + a**2 / 4.0),
        mean_chord=area / constants.SPAN,
        max_chord=constants.CHORD,
    )


# ---------------------------------------------------------------------------
# Sourced values
# ---------------------------------------------------------------------------

SOURCE_ALLOWLIST = frozenset(
    {"van Veen 2022", "Muijres 2017", "Muijres 2017 supplement", "Dryad 1b312"}
)
TAGS = frozenset(
    {
        "hovering",
        "steady free flight",
        "take-off aerial phase",
        "CFD model",
        "estimated",
        "assumption",
    }
)


def _is_count(value: object, minimum: int) -> bool:
    """An integer (Python or numpy; not bool or timedelta64) of at least ``minimum``."""
    return (
        isinstance(value, numbers.Integral)
        and not isinstance(value, (bool, np.bool_, np.timedelta64))
        and value >= minimum
    )


@dataclass(frozen=True)
class SourcedValue:
    """One real *A. coluzzii* input with its provenance.

    Attributes:
        name: Registry key.
        value: The value, or ``None`` when no source prints it (``note`` then gives why).
        unit: Unit of ``value`` and ``sd``.
        sd: Standard deviation as printed, if any.
        n: Sample size as printed, if any.
        source: One of :data:`SOURCE_ALLOWLIST`.
        locator: Page, table or file field the value was read from.
        tag: One of :data:`TAGS` (a flight state, or CFD model, estimated or assumption).
        note: Caveat; required when ``value`` is ``None``.
    """

    name: str
    value: float | None
    unit: str
    sd: float | None
    n: int | None
    source: str
    locator: str
    tag: str
    note: str = ""

    def __post_init__(self) -> None:
        """Validate source, tag, value, note, sd and n."""
        if self.source not in SOURCE_ALLOWLIST:
            raise ValueError(f"source {self.source!r} is not in the allowlist")
        if self.tag not in TAGS:
            raise ValueError(f"tag {self.tag!r} is not an allowed tag")
        if self.value is None:
            if not self.note:
                raise ValueError(f"{self.name}: an unknown value needs a note")
        elif not math.isfinite(self.value):
            raise ValueError(f"{self.name}: value must be finite (got {self.value})")
        if self.sd is not None and (
            isinstance(self.sd, (bool, np.bool_, np.timedelta64))
            or not isinstance(self.sd, numbers.Real)
            or not (math.isfinite(self.sd) and self.sd >= 0.0)
        ):
            raise ValueError(
                f"{self.name}: sd must be finite and >= 0 (got {self.sd!r})"
            )
        if self.n is not None and not _is_count(self.n, minimum=1):
            raise ValueError(
                f"{self.name}: n must be a positive integer (got {self.n!r})"
            )


_VV_DB = (
    "supplementary wing_geometry_DB.mat, row mosquito (planform based on the wing "
    "morphology, p. A3-14)"
)

_ENTRIES = (
    SourcedValue(
        "frequency",
        579.0,
        "Hz",
        38.0,
        29,
        "Muijres 2017 supplement",
        "Table S3 (p. 4)",
        "take-off aerial phase",
        "unfed; the text quotes it for steady flight (p. 3758)",
    ),
    SourcedValue(
        "stroke_amplitude",
        42.0,
        "deg",
        5.0,
        29,
        "Muijres 2017 supplement",
        "Table S3 (p. 4)",
        "take-off aerial phase",
        "peak-to-peak, A_stroke = phi_max - phi_min (p. 3755)",
    ),
    SourcedValue(
        "pitch_amplitude",
        121.0,
        "deg",
        10.0,
        29,
        "Muijres 2017 supplement",
        "Table S3 (p. 4)",
        "take-off aerial phase",
        "peak-to-peak; Table S3 A_pitch, identified with A_rotation = eta_max - eta_min "
        "(p. 3755) by inference",
    ),
    SourcedValue(
        "frequency_steady",
        577.0,
        "Hz",
        41.0,
        264,
        "Muijres 2017",
        "p. 3759",
        "steady free flight",
        "264 steady wingbeats (body acceleration below 0.25 g, p. 3756)",
    ),
    SourcedValue(
        "frequency_van_veen",
        600.0,
        "Hz",
        None,
        None,
        "van Veen 2022",
        "p. A3-9",
        "hovering",
        "rounded citation of Muijres 2017",
    ),
    SourcedValue(
        "body_mass",
        1.23,
        "mg",
        0.08,
        31,
        "Muijres 2017",
        "p. 3758",
        "estimated",
        "unfed; estimated from body dimensions (p. 3753)",
    ),
    SourcedValue(
        "wing_length_measured",
        3.024727,
        "mm",
        0.129582,
        38,
        "Dryad 1b312",
        "database S1 AerialKinematics.wing_length, bloodfed == 0 (sha256 b3aa27aa)",
        "take-off aerial phase",
        "unfed; units inferred; n counts flight sequences, not animals",
    ),
    SourcedValue(
        "arena_temperature",
        28.5,
        "degC",
        1.08,
        None,
        "Muijres 2017",
        "p. 3753",
        "assumption",
        "flight air taken to be arena air",
    ),
    SourcedValue(
        "air_composition",
        None,
        "",
        None,
        None,
        "Muijres 2017",
        "p. 3753",
        "assumption",
        "dry air at 1 atm (USSA 1976 sea-level pressure); no pressure or humidity printed",
    ),
    SourcedValue(
        "wing_length_R",
        0.00303108125,
        "m",
        None,
        None,
        "van Veen 2022",
        _VV_DB,
        "CFD model",
        "span of approximately R = 3 mm (p. A3-13)",
    ),
    SourcedValue(
        "wing_area_S",
        2.364166259765557e-06,
        "m^2",
        None,
        None,
        "van Veen 2022",
        _VV_DB,
        "CFD model",
        "trapezoid over all stored samples",
    ),
    SourcedValue(
        "S_yy",
        6.766232958520051e-12,
        "m^4",
        None,
        None,
        "van Veen 2022",
        _VV_DB,
        "CFD model",
        "trapezoid over all stored samples",
    ),
    SourcedValue(
        "c_max",
        0.0009296875000000001,
        "m",
        None,
        None,
        "van Veen 2022",
        _VV_DB,
        "CFD model",
        "",
    ),
)

SOURCED: dict[str, SourcedValue] = {e.name: e for e in _ENTRIES}


# ---------------------------------------------------------------------------
# Dryad S2 mean steady wingbeat
# ---------------------------------------------------------------------------


def _fourier(coeffs: np.ndarray, tau: np.ndarray, order: str) -> np.ndarray:
    n_harm = (len(coeffs) - 1) // 2
    if order == "blocks":
        a, b = coeffs[1 : n_harm + 1], coeffs[n_harm + 1 :]
    elif order == "interleaved":
        a, b = coeffs[1::2], coeffs[2::2]
    else:
        raise ValueError(f"order must be blocks or interleaved (got {order!r})")
    harm = np.arange(1, n_harm + 1)[:, None]
    arg = 2.0 * np.pi * harm * tau[None, :]
    return coeffs[0] + (a[:, None] * np.cos(arg) + b[:, None] * np.sin(arg)).sum(0)


def mean_wingbeat_s2(
    path: Path | None = None, order: str = "blocks", n: int = 20_000
) -> dict[str, object]:
    """Evaluate Muijres et al. (2017)'s mean steady unfed wingbeat (Dryad database S2).

    Eqn 7: ``k(tau) = a0 + sum_n a_n cos(2 pi n tau) + b_n sin(2 pi n tau)`` with
    ``tau = f t`` (pp. 3756-3757). The file's coefficient order is ``[a0, a1..aN, b1..bN]``
    (``"blocks"``), verified against Fig. 4A-C; ``"interleaved"`` exists only to test that.

    Args:
        path: The S2 ``.mat`` file; defaults to the committed fixture.
        order: ``"blocks"`` or ``"interleaved"``.
        n: Samples per beat.

    Returns:
        ``tau`` and the ``stroke``, ``deviation`` and ``rotation`` series [deg] as arrays,
        and the steady ``frequency`` [Hz].

    Raises:
        FileNotFoundError: If the file is missing (the fixture needs a source checkout).
        ValueError: If the sha256 differs from the pinned one, ``order`` is unknown, or
            ``n`` is not an integer of at least 4.
        ImportError: If scipy (the ``viz`` dependency group) is not installed.
    """
    if not _is_count(n, minimum=4):
        raise ValueError(
            f"n must be an integer of at least 4 samples per beat (got {n!r})"
        )
    s2 = _loadmat(_checked_bytes(path or MUIJRES_S2_PATH, MUIJRES_S2_SHA256))
    tau = np.arange(n) / n
    out: dict[str, object] = {"tau": tau}
    for key in ("stroke", "deviation", "rotation"):
        coeffs = np.asarray(s2[f"{key}_steadyUnfed_fourier_coeffs"], dtype=np.float64)
        out[key] = _fourier(coeffs, tau, order)
    out["frequency"] = float(s2["frequency_steadyUnfed"])
    return out


# ---------------------------------------------------------------------------
# Computed results
# ---------------------------------------------------------------------------


def _value(registry: dict[str, SourcedValue], name: str) -> float:
    v = registry[name].value
    if v is None:
        raise ValueError(
            f"registry entry {name!r} has no value ({registry[name].note})"
        )
    return v


# Exact SI prefixes for the registry's length units (definitions, not model inputs).
_LENGTH_TO_M = {"m": 1.0, "mm": 1e-3}


def _length_m(registry: dict[str, SourcedValue], name: str) -> float:
    """A registry length in metres, converted by its ``unit`` field."""
    unit = registry[name].unit
    if unit not in _LENGTH_TO_M:
        raise ValueError(f"registry entry {name!r}: unit {unit!r} is not a length unit")
    return _value(registry, name) * _LENGTH_TO_M[unit]


def mosquito_planform(registry: dict[str, SourcedValue] | None = None) -> Planform:
    """The mosquito planform as held in the registry (SI units).

    Args:
        registry: Sourced values; ``None`` means :data:`SOURCED`, resolved at call time.

    Returns:
        The planform built from the registry's ``wing_length_R``, ``wing_area_S``, ``S_yy``
        and ``c_max`` rows (``cbar = S / R``).
    """
    reg = SOURCED if registry is None else registry
    length, area = _value(reg, "wing_length_R"), _value(reg, "wing_area_S")
    return Planform(
        length=length,
        area=area,
        s_yy=_value(reg, "S_yy"),
        mean_chord=area / length,
        max_chord=_value(reg, "c_max"),
    )


def _corpus_grid() -> list[dict[str, float]]:
    return sweep.build_kinematic_grid(
        constants.PRELIM_GRID_STROKE_AMP_DEG,
        constants.PRELIM_GRID_FREQUENCY_FSTAR,
        constants.PRELIM_GRID_PITCH_AMP_DEG,
    )


def _span(values: list[float]) -> tuple[float, float]:
    return (min(values), max(values))


def comparison(registry: dict[str, SourcedValue] | None = None) -> dict[str, dict]:
    """Definitions L and P evaluated on the mosquito, the corpus and the validation run.

    The mosquito uses Table S3's frequency and total stroke at the arena temperature (with
    20 C and 30 C alongside). The simulation uses the nominal outline and ``nu* =
    VALIDATED_NU_STAR``. Every number goes through :func:`reynolds_mean_chord_r2`,
    :func:`reduced_frequency` and :func:`reynolds_repo`.

    Args:
        registry: Sourced values; ``None`` means :data:`SOURCED`, resolved at call time.

    Returns:
        ``{"mosquito": ..., "corpus": ..., "validation": ...}``. The corpus ``re_l``, ``k``
        and ``re_p`` are ``(min, max)`` tuples over the grid; ``frequency``, ``stroke_pp``
        and ``pitch_pp`` are the grid levels in ``constants.PRELIM_GRID_*`` order; ``n_configs``
        is the number of grid configurations.
    """
    reg = SOURCED if registry is None else registry
    mos = mosquito_planform(reg)
    f, phi = _value(reg, "frequency"), _value(reg, "stroke_amplitude")
    t_arena = _value(reg, "arena_temperature")

    def mos_re_l(t: float) -> float:
        nu = air_kinematic_viscosity_ussa1976(t)
        return reynolds_mean_chord_r2(phi, f, mos.r2, mos.mean_chord, nu)

    nu_arena = air_kinematic_viscosity_ussa1976(t_arena)
    mosquito = {
        "frequency": f,
        "stroke_pp": phi,
        "pitch_pp": _value(reg, "pitch_amplitude"),
        "temperature": t_arena,
        "mean_chord": mos.mean_chord,
        "r2": mos.r2,
        "aspect_ratio": mos.aspect_ratio,
        "re_l": mos_re_l(t_arena),
        "re_l_20c": mos_re_l(20.0),
        "re_l_30c": mos_re_l(30.0),
        "k": reduced_frequency(phi, mos.mean_chord, mos.r2),
        "re_p": reynolds_repo(phi, f, nu_arena, mos.length, mos.max_chord),
    }

    sim = sim_planform()
    nu_star = constants.VALIDATED_NU_STAR
    grid = _corpus_grid()

    def sim_row(stroke_pp: float, f_star: float) -> dict[str, float]:
        return {
            "re_l": reynolds_mean_chord_r2(
                stroke_pp, f_star, sim.r2, sim.mean_chord, nu_star
            ),
            "k": reduced_frequency(stroke_pp, sim.mean_chord, sim.r2),
            "re_p": reynolds_repo(
                stroke_pp, f_star, nu_star, sim.length, sim.max_chord
            ),
        }

    rows = [sim_row(2.0 * g["stroke_amp_deg"], g["frequency_fstar"]) for g in grid]
    corpus = {key: _span([r[key] for r in rows]) for key in ("re_l", "k", "re_p")}
    corpus.update(
        n_configs=len(grid),
        frequency=tuple(constants.PRELIM_GRID_FREQUENCY_FSTAR),
        stroke_pp=tuple(2.0 * s for s in constants.PRELIM_GRID_STROKE_AMP_DEG),
        pitch_pp=tuple(2.0 * p for p in constants.PRELIM_GRID_PITCH_AMP_DEG),
        # pitch through horizontal: the chord is alpha0 from the stroke plane at mid-stroke
        midstroke_angle=tuple(constants.PRELIM_GRID_PITCH_AMP_DEG),
        mean_chord=sim.mean_chord,
        r2=sim.r2,
        aspect_ratio=sim.length**2 / sim.area,
        nu_star=nu_star,
    )
    stroke_val = 2.0 * constants.VALIDATED_PHI_AMP_DEG
    validation = sim_row(stroke_val, constants.VALIDATED_F_STAR)
    validation.update(
        frequency=constants.VALIDATED_F_STAR,
        stroke_pp=stroke_val,
        pitch_pp=2.0 * constants.VALIDATED_PITCH_AMP_DEG,
        midstroke_angle=constants.VALIDATED_PITCH_AMP_DEG,
    )
    # how many times the mosquito's value is the simulation's (corpus: smallest, largest)
    for key in ("k", "re_l", "re_p"):
        lo, hi = corpus[key]
        corpus[f"{key}_ratio"] = (mosquito[key] / hi, mosquito[key] / lo)
        validation[f"{key}_ratio"] = mosquito[key] / validation[key]
    return {"mosquito": mosquito, "corpus": corpus, "validation": validation}


def matched_point(registry: dict[str, SourcedValue] | None = None) -> dict[str, object]:
    """Our outline's stroke and viscosity that reproduce the mosquito's ``k`` and ``Re_L``.

    Solved at ``f* = VALIDATED_F_STAR``. Returns the comparisons the page's caveat is built
    from: the matched ``Re_P`` against the validated ``Re_P`` and the corpus range, and the
    matched ``nu*`` against ``VALIDATED_NU_STAR``. A reference point, not a recommendation.

    Args:
        registry: Sourced values; ``None`` means :data:`SOURCED`, resolved at call time.

    Returns:
        ``phi0_deg``, ``nu_star``, ``re_p`` and the comparison fields: ``mosquito_re_p``
        (the point matches ``k`` and ``Re_L``, not ``Re_P``), ``nu_vs_validated``
        (``"lower"`` or ``"higher"``) with ``nu_factor`` (how many times, at least 1),
        ``re_p_vs_validated`` (``"above"`` or ``"below"``) and ``re_p_outside_corpus``.
    """
    cmp_ = comparison(registry)
    mos, corpus, val = cmp_["mosquito"], cmp_["corpus"], cmp_["validation"]
    sim = sim_planform()
    f_star = constants.VALIDATED_F_STAR
    stroke_pp = math.degrees(math.pi * sim.mean_chord / (2.0 * mos["k"] * sim.r2))
    u = mean_speed_at_r2(stroke_pp, f_star, sim.r2)
    nu_star = u * sim.mean_chord / mos["re_l"]
    re_p = reynolds_repo(stroke_pp, f_star, nu_star, sim.length, sim.max_chord)
    lo, hi = corpus["re_p"]
    nu_val = constants.VALIDATED_NU_STAR
    lower = nu_star < nu_val
    return {
        "phi0_deg": stroke_pp / 2.0,
        "f_star": f_star,
        "nu_star": nu_star,
        "re_p": re_p,
        "mosquito_re_p": mos["re_p"],
        "validated_re_p": val["re_p"],
        "validated_nu_star": nu_val,
        "nu_vs_validated": "lower" if lower else "higher",
        "nu_factor": nu_val / nu_star if lower else nu_star / nu_val,
        "re_p_vs_validated": "above" if re_p > val["re_p"] else "below",
        "re_p_outside_corpus": not (lo <= re_p <= hi),
    }


def arena_kinematic_viscosity(registry: dict[str, SourcedValue] | None = None) -> float:
    """Kinematic viscosity of air at the registry's arena temperature (USSA 1976) [m^2/s].

    Args:
        registry: Sourced values; ``None`` means :data:`SOURCED`, resolved at call time.
    """
    reg = SOURCED if registry is None else registry
    return air_kinematic_viscosity_ussa1976(_value(reg, "arena_temperature"))


def deck_unit_length_m(
    registry: dict[str, SourcedValue] | None = None, match: str = "mean"
) -> float:
    """The physical length given to the deck's unit length (the nominal maximum chord).

    One stated choice, not a fact about the simulation: ``match="mean"`` makes our mean chord
    equal the mosquito's (the chord of Definition L); ``match="max"`` makes the maximum chords
    equal.

    Args:
        registry: Sourced values; ``None`` means :data:`SOURCED`, resolved at call time.
        match: ``"mean"`` or ``"max"``.

    Returns:
        The length [m] (SI).

    Raises:
        ValueError: If ``match`` is neither.
    """
    mos, sim = mosquito_planform(registry), sim_planform()
    if match == "mean":
        return mos.mean_chord / sim.mean_chord
    if match == "max":
        return mos.max_chord / sim.max_chord
    raise ValueError(f"match must be 'mean' or 'max' (got {match!r})")


def _positive_real(name: str, value: float) -> float:
    """``value`` as a finite, positive float.

    A bool, anything that is not a real number (a string, bytes, None, a complex, a
    Decimal, a numpy bool or a numpy array, 0-d included, none of which numbers.Real
    includes) and an int beyond the float range are refused.
    """
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a finite positive number (got {value!r})")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(
            f"{name} must be finite and positive (got an int beyond the float range)"
        ) from None
    return _positive(name, number)


def equivalent_frequency(
    f_star: float,
    nu_star: float,
    registry: dict[str, SourcedValue] | None = None,
    match: str = "mean",
) -> float:
    """The frequency in hertz that a deck frequency corresponds to, under one stated choice.

    The deck's time unit is ``l**2 * nu_star / nu``, so ``f = f_star * nu / (l**2 * nu_star)``,
    with ``l`` from :func:`deck_unit_length_m` and ``nu`` from :func:`arena_kinematic_viscosity`.
    Conditional on that ``l`` and fluid, not a property of the deck.

    Args:
        f_star: Deck frequency (wingbeats per time unit).
        nu_star: Deck dimensionless viscosity (``ns.vel_visc_coef`` with ``ns.fluid_rho = 1``).
        registry: Sourced values; ``None`` means :data:`SOURCED`, resolved at call time.
        match: The choice of ``l``, as in :func:`deck_unit_length_m`.

    Returns:
        The equivalent frequency [Hz].

    Raises:
        ValueError: If ``f_star`` or ``nu_star`` is a bool, not a real number (a string,
            bytes, None, a complex, a Decimal, a numpy bool or array), an int beyond the float
            range, or not finite and positive; if the result is not finite and positive
            (overflow or underflow); or if ``match`` is unknown.
    """
    f_star = _positive_real("f_star", f_star)
    nu_star = _positive_real("nu_star", nu_star)
    nu = arena_kinematic_viscosity(registry)
    length = deck_unit_length_m(registry, match)
    denominator = length**2 * nu_star
    hz = f_star * nu / denominator if denominator > 0 else math.inf
    if not (math.isfinite(hz) and hz > 0):
        raise ValueError(
            f"equivalent frequency is not finite and positive (f_star={f_star}, "
            f"nu_star={nu_star})"
        )
    return hz


def _reversal_stats(
    tau: np.ndarray, stroke: np.ndarray, deviation: np.ndarray, rotation: np.ndarray
) -> dict[str, object]:
    i_max, i_min = int(np.argmax(stroke)), int(np.argmin(stroke))
    return {
        "stroke_pp": float(np.ptp(stroke)),
        "rotation_pp": float(np.ptp(rotation)),
        "deviation_pp": float(np.ptp(deviation)),
        "rotation_at_reversals": (float(rotation[i_max]), float(rotation[i_min])),
        "reversal_tau": (float(tau[i_max]), float(tau[i_min])),
        "rotation_midpoint": float((rotation.max() + rotation.min()) / 2.0),
    }


def _rotation_at_midstroke(
    tau: np.ndarray, stroke: np.ndarray, rotation: np.ndarray
) -> tuple[float, float]:
    """Rotation where the periodic stroke crosses its midpoint: (downstroke, upstroke).

    The downstroke is the falling stroke angle, dorsal to ventral (Muijres et al. 2017,
    p. 3755). Linear interpolation between the samples either side of each crossing. A
    sample exactly at the midpoint counts as above it, so it yields one crossing, not two.
    For our flat-plate waveform the falling stroke is labelled the downstroke by the same
    rule; the label is a convention borrowed from Muijres, not anatomy.
    """
    d = stroke - (stroke.max() + stroke.min()) / 2.0
    above = d >= 0.0
    i = np.flatnonzero(above != np.roll(above, -1))
    if i.size != 2:
        raise ValueError(f"expected 2 mid-stroke crossings per beat, found {i.size}")
    j = (i + 1) % d.size
    w = d[i] / (d[i] - d[j])
    rot = rotation[i] + w * (rotation[j] - rotation[i])
    falling = d[j] < d[i]  # two crossings of a periodic signal: one falls, one rises
    return (float(rot[falling][0]), float(rot[~falling][0]))


def reversal_summary() -> dict[str, dict]:
    """Stroke-reversal facts for the measured mean wingbeat (S2) and our validation waveform.

    Ours: ``phi = phi0 sin(2 pi tau)``, pitch ``alpha = alpha0 cos(2 pi tau)``, no deviation,
    so the pitch passes its midpoint (horizontal) exactly at each reversal (#142). The S2
    rotation is in Muijres's stroke-plane frame, whose zero reference is not printed.

    The like-for-like pitch number is the chord's angle to the stroke plane at mid-stroke
    (``midstroke_angle_to_plane``, degrees, ``(downstroke, upstroke)``). Ours rotates through
    horizontal, so it is ``|alpha|`` there, i.e. ``alpha0``. For S2 it is
    ``90 - |eta - 90|`` at the two stroke-midpoint crossings, which holds only if
    ``eta = 90`` deg is perpendicular to the stroke plane (Muijres et al. 2014 convention,
    not printed in the 2017 paper).

    Returns:
        ``{"s2": ..., "ours": ...}`` with peak-to-peak stroke, rotation and deviation, the
        rotation at the two stroke reversals, the rotation midpoint ``(max + min) / 2``,
        ``rotation_at_midstroke`` and ``midstroke_angle_to_plane`` (degrees).
    """
    wb = mean_wingbeat_s2(n=20_000)
    tau = wb["tau"]
    s2 = _reversal_stats(tau, wb["stroke"], wb["deviation"], wb["rotation"])
    s2["frequency"] = wb["frequency"]
    s2["rotation_offset_at_reversals"] = tuple(
        a - s2["rotation_midpoint"] for a in s2["rotation_at_reversals"]
    )
    s2["perpendicular_offset_at_reversals"] = tuple(
        abs(a - 90.0) for a in s2["rotation_at_reversals"]
    )
    s2["fig4c_midpoint"] = s2["rotation_midpoint"] - 90.0  # Fig. 4C plots eta - 90
    eta = _rotation_at_midstroke(tau, wb["stroke"], wb["rotation"])
    s2["rotation_at_midstroke"] = eta
    s2["midstroke_angle_to_plane"] = tuple(90.0 - abs(e - 90.0) for e in eta)
    ours_tau = np.arange(4) / 4.0  # sin/cos extremes and zeros are exact here
    phi0, alpha0 = constants.VALIDATED_PHI_AMP_DEG, constants.VALIDATED_PITCH_AMP_DEG
    two_pi = 2.0 * np.pi * ours_tau
    stroke = phi0 * np.round(np.sin(two_pi), 15)
    rotation = alpha0 * np.round(np.cos(two_pi), 15)
    ours = _reversal_stats(ours_tau, stroke, np.zeros_like(stroke), rotation)
    # same rule as S2; ours pitches through horizontal, so the angle to the plane is |alpha|
    ours_eta = _rotation_at_midstroke(ours_tau, stroke, rotation)
    ours["rotation_at_midstroke"] = ours_eta
    ours["midstroke_angle_to_plane"] = tuple(abs(a) for a in ours_eta)
    return {"s2": s2, "ours": ours}


def notes(registry: dict[str, SourcedValue] | None = None) -> dict[str, float]:
    """Planform cross-checks rendered in the page's notes block (ratios, not percentages).

    Args:
        registry: Sourced values; ``None`` means :data:`SOURCED`, resolved at call time.

    Returns:
        ``r_gyration_ratio`` (marker-based R_GYRATION over the outline r2),
        ``measured_vs_model_length`` (Dryad S1 unfed wing length over the model R) and
        ``s_yy_vs_stored`` (profile S_yy over the file's stored S_yy).
    """
    reg = SOURCED if registry is None else registry
    stored = van_veen_mosquito_wing().stored_s_yy
    return {
        "r_gyration_ratio": constants.R_GYRATION / sim_planform().r2,
        "measured_vs_model_length": _length_m(reg, "wing_length_measured")
        / _length_m(reg, "wing_length_R"),
        "s_yy_vs_stored": _value(reg, "S_yy") / stored,
    }


# Every numeric constant the module and the block renderer read (design D7). Drift tests
# perturb each one; an AST test keeps this list complete and free of stale entries.
MODULE_INPUTS = (
    ("constants", "CHORD"),
    ("constants", "SPAN"),
    ("constants", "R_TIP"),
    ("constants", "R_GYRATION"),
    ("constants", "VALIDATED_NU_STAR"),
    ("constants", "VALIDATED_F_STAR"),
    ("constants", "VALIDATED_PHI_AMP_DEG"),
    ("constants", "VALIDATED_PITCH_AMP_DEG"),
    ("constants", "PRELIM_GRID_STROKE_AMP_DEG"),
    ("constants", "PRELIM_GRID_FREQUENCY_FSTAR"),
    ("constants", "PRELIM_GRID_PITCH_AMP_DEG"),
    ("constants", "MOSQUITO_REF_PHI_AMP_DEG"),
    ("constants", "MOSQUITO_REF_PITCH_AMP_DEG"),
    ("constants", "MOSQUITO_REF_F_STAR"),
    ("constants", "MOSQUITO_REF_NU_STAR"),
    ("flight_scale", "USSA_BETA"),
    ("flight_scale", "USSA_SUTHERLAND_S_K"),
    ("flight_scale", "USSA_R_STAR"),
    ("flight_scale", "USSA_P0_PA"),
    ("flight_scale", "USSA_M0"),
    ("flight_scale", "_ABSOLUTE_ZERO_C"),
)
