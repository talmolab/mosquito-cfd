r"""The registry of sourced fly values, documented units and prose statements.

Every fly literature and code value has one home here, entered as its source prints it, in the
printed unit, with where it is printed (the locator) and what it means. Nothing here is derived
or converted. Each entry is re-read by a second reader who is not told the value; the reads are
committed under ``examples/fly_data/second_reads/`` and compared with the entries by the check
functions of this module, which take explicit inputs so tests can feed them bad ones.

Three checks are heuristics and fail nothing: they return items for a person to read (see
``disagreement_review`` and ``prompt_review``; the third, the restatement scan, lives with the
page renderer in ``tests/_fly_blocks.py``).
"""

from __future__ import annotations

import contextlib
import contextvars
import hashlib
import math
import os
import re
import signal
import subprocess
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from mosquito_cfd.fly import inventory as _inventory
from mosquito_cfd.fly import paths
from mosquito_cfd.fly.numbers import NumberToken, number_tokens, numbers_in
from mosquito_cfd.fly.paths import REPO_DATA_DIR, SOURCE_ID_PATTERN
from mosquito_cfd.fly.sources import Source, file_digest, parse_strict_json

SECOND_READS_DIR = REPO_DATA_DIR / "second_reads"
QUOTE_MAX = 240
NO_NUMBER = "no number printed there"
NOT_STATED = "not stated"


# ----------------------------------------------------------------------------------------------
# Controlled vocabularies
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Quantity:
    """What an entry measures.

    Attributes:
        dimension: The quantity's dimension, ``dimensionless`` for a dimensionless one.
        keywords: Words that name the quantity in prose, for the restatement scan.
    """

    dimension: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Unit:
    """One spelling of a unit.

    Attributes:
        canonical: The spelling all aliases of the unit share.
        dimension: The unit's dimension.
    """

    canonical: str
    dimension: str


def _quantities() -> dict[str, Quantity]:
    table = {
        # Lengths: each definition is its own quantity.
        "wing_length_hinge_to_tip": ("length", ("wing length",)),
        "wing_length_rotation_axis_to_tip": ("length", ("wing length",)),
        "wing_length_root_to_tip": ("length", ("wing length",)),
        "wing_length_definition_not_stated": ("length", ("wing length",)),
        "fluid_geom_size_x": ("length", ("fluid size", "size")),
        "fluid_geom_size_y": ("length", ("fluid size", "size")),
        "fluid_geom_size_z": ("length", ("fluid size", "size")),
        "tracking_position_error_median": ("length", ("position error",)),
        "wing_mean_chord": ("length", ("mean chord",)),
        "wing_thickness": ("length", ("thickness",)),
        # Times, frequencies and rates.
        "physics_timestep": ("time", ("timestep", "time step", "physics_timestep")),
        "control_timestep": ("time", ("timestep", "time step", "control_timestep")),
        "simulation_timestep": ("time", ("timestep", "time step", "sim_dt")),
        "wingbeat_frequency": ("1/time", ("wingbeat frequency", "flapping frequency")),
        "robot_flapping_frequency": ("1/time", ("flapping frequency",)),
        "camera_frame_rate": ("1/time", ("frame rate", "frames")),
        # Angles.
        "tracking_orientation_error_median": ("angle", ("orientation error",)),
        "body_pitch_angle": ("angle", ("body pitch", "pitch angle")),
        "stroke_amplitude": ("angle", ("stroke amplitude",)),
        "wingbeat_fourier_coefficient": ("angle", ("fourier coefficient",)),
        # Masses and inertia.
        "body_mass": ("mass", ("body mass", "mass")),
        "wing_inertial_mass": ("mass", ("wing mass", "mass")),
        "body_inertia_xx": ("mass*length^2", ("inertia",)),
        "body_inertia_yy": ("mass*length^2", ("inertia",)),
        "body_inertia_zz": ("mass*length^2", ("inertia",)),
        # Fluid properties: dynamic and kinematic viscosity are different quantities.
        "fluid_density": ("mass/length^3", ("density",)),
        "fluid_dynamic_viscosity": ("mass/(length*time)", ("viscosity",)),
        "fluid_kinematic_viscosity": ("length^2/time", ("viscosity",)),
        "gravitational_acceleration": ("length/time^2", ("gravity",)),
        # Dimensionless numbers, coefficients and counts.
        "reynolds_number_definition_not_stated": ("dimensionless", ("reynolds", "re")),
        "reynolds_number_mean_tip_speed_mean_chord": (
            "dimensionless",
            ("reynolds", "re"),
        ),
        "reynolds_number_tip_speed_wing_length": ("dimensionless", ("reynolds", "re")),
        "fluid_coefficient_blunt_drag": ("dimensionless", ("fluidcoef", "blunt drag")),
        "fluid_coefficient_slender_drag": (
            "dimensionless",
            ("fluidcoef", "slender drag"),
        ),
        "fluid_coefficient_angular_drag": (
            "dimensionless",
            ("fluidcoef", "angular drag"),
        ),
        "fluid_coefficient_kutta_lift": ("dimensionless", ("fluidcoef", "kutta lift")),
        "fluid_coefficient_magnus_lift": (
            "dimensionless",
            ("fluidcoef", "magnus lift"),
        ),
        "fluid_shape_selector": ("dimensionless", ("fluidshape",)),
        "flight_clip_count": ("dimensionless", ("clips", "trajectories")),
        "flight_sequence_count": ("dimensionless", ("sequences", "flights")),
        "wingbeat_count": ("dimensionless", ("wingbeats",)),
        "legendre_coefficient_count": ("dimensionless", ("coefficients", "legendre")),
        "robot_run_count": ("dimensionless", ("runs", "experiments")),
        "normalised_roll_moment_of_inertia": ("dimensionless", ("moment of inertia",)),
        "normalised_pitch_moment_of_inertia": ("dimensionless", ("moment of inertia",)),
        "robot_force_body_weight_percentage": (
            "dimensionless",
            ("body weight", "weight support"),
        ),
    }
    return {
        name: Quantity(dimension, keywords)
        for name, (dimension, keywords) in table.items()
    }


QUANTITIES: dict[str, Quantity] = _quantities()


def _unit_aliases() -> dict[str, Unit]:
    groups = [
        ("s", "time", ("s", "sec", "second", "seconds")),
        ("ms", "time", ("ms", "msec", "millisecond", "milliseconds")),
        ("us", "time", ("us", "µs", "μs", "microsecond", "microseconds")),
        ("Hz", "1/time", ("Hz", "hertz")),
        ("kHz", "1/time", ("kHz",)),
        ("s^-1", "1/time", ("s^-1", "s⁻¹", "1/s")),
        (
            "fps",
            "1/time",
            ("fps", "frames/s", "frames per second", "frames-per-second"),
        ),
        ("rad/s", "angle/time", ("rad/s", "rad s^-1", "rad s⁻¹")),
        ("deg", "angle", ("°", "deg", "degree", "degrees")),
        ("rad", "angle", ("rad", "radian", "radians")),
        ("m", "length", ("m", "metre", "metres", "meter", "meters")),
        (
            "cm",
            "length",
            ("cm", "centimeter", "centimeters", "centimetre", "centimetres"),
        ),
        ("mm", "length", ("mm",)),
        ("um", "length", ("um", "µm", "μm")),
        ("kg", "mass", ("kg",)),
        ("g", "mass", ("g",)),
        ("mg", "mass", ("mg",)),
        ("ug", "mass", ("ug", "µg", "μg")),
        (
            "kg/m^3",
            "mass/length^3",
            ("kg/m^3", "kg/m³", "kg m^-3", "kg m⁻³", "kgm⁻³", "kgm^-3"),
        ),
        ("g/cm^3", "mass/length^3", ("g/cm^3", "g/cm³", "g cm^-3", "g cm⁻³")),
        (
            "Pa s",
            "mass/(length*time)",
            ("Pa s", "Pa·s", "Pa*s", "kg/(m s)", "kg m^-1 s^-1"),
        ),
        ("mPa s", "mass/(length*time)", ("mPa s", "mPa·s", "cP")),
        ("g/(cm s)", "mass/(length*time)", ("g/(cm s)", "g cm^-1 s^-1", "poise")),
        (
            "m^2/s",
            "length^2/time",
            ("m^2/s", "m²/s", "m^2 s^-1", "m² s⁻¹", "m²s⁻¹", "m^2s^-1"),
        ),
        (
            "cSt",
            "length^2/time",
            ("cSt", "mm^2/s", "mm²/s", "10⁻⁶m²s⁻¹", "10^-6 m^2/s"),
        ),
        ("m/s^2", "length/time^2", ("m/s^2", "m/s²", "m s^-2", "m s⁻²")),
        ("cm/s^2", "length/time^2", ("cm/s^2", "cm/s²", "cm s^-2", "cm s⁻²")),
        ("kg m^2", "mass*length^2", ("kg m^2", "kg m²", "kg·m²", "kg*m^2")),
        ("g cm^2", "mass*length^2", ("g cm^2", "g cm²", "g·cm²", "g*cm^2")),
        ("m/s", "length/time", ("m/s",)),
        ("cm/s", "length/time", ("cm/s",)),
        ("mm/s", "length/time", ("mm/s",)),
        # For loader units only: a registry entry in deg/s is refused.
        ("deg/s", "angle/time", ("deg/s",)),
        ("m^2", "length^2", ("m^2",)),
        ("cm^2", "length^2", ("cm^2",)),
        ("mm^2", "length^2", ("mm^2",)),
        ("m^4", "length^4", ("m^4",)),
        ("mm^4", "length^4", ("mm^4",)),
        ("N", "mass*length/time^2", ("N",)),
        ("mN", "mass*length/time^2", ("mN",)),
        (
            "uN",
            "mass*length/time^2",
            ("uN", "\N{MICRO SIGN}N", "\N{GREEK SMALL LETTER MU}N"),
        ),
        ("dyn", "mass*length/time^2", ("dyn",)),
        ("N m", "mass*length^2/time^2", ("N m", "N\N{MIDDLE DOT}m")),
        ("N mm", "mass*length^2/time^2", ("N mm", "N\N{MIDDLE DOT}mm")),
        ("mN mm", "mass*length^2/time^2", ("mN mm", "mN\N{MIDDLE DOT}mm")),
        ("dyn cm", "mass*length^2/time^2", ("dyn cm", "dyn\N{MIDDLE DOT}cm")),
        ("%", "dimensionless", ("%", "percent")),
    ]
    return {
        spelling: Unit(canonical, dimension)
        for canonical, dimension, spellings in groups
        for spelling in spellings
    }


# Each spelling of a unit with its canonical spelling and dimension. Angular and cyclic units
# never share a canonical spelling. Tests that use made-up units patch this table.
UNIT_ALIASES: dict[str, Unit] = _unit_aliases()

# Units the loaders may return but no registry entry may use: the registry keeps its rule
# that a rate is in rad/s or a cyclic unit.
LOADER_ONLY_UNITS = frozenset({"deg/s"})

# A unit system named in a unit quote, by its name in capitals -> the base units it states.
# A `#unit` read of an entry whose basis is `implied by unit system` may name one of these in
# place of the base units themselves. Tests that use made-up units patch this table.
UNIT_SYSTEMS: dict[str, tuple[str, ...]] = {
    "CGS": ("cm", "g", "s"),
    "SI": ("m", "kg", "s"),
    "MKS": ("m", "kg", "s"),
}

QUALIFIERS = ("=", "≈", "<", "≤", ">", "≥", "range")
UNIT_BASES = ("printed", "implied by unit system", "documented elsewhere")
ANGLE_CONVENTIONS = (
    "peak-to-peak",
    "half-amplitude",
    "absolute",
    "error magnitude",
    "mean",
)
FREQUENCY_CONVENTIONS = ("cycles per second", "angular", "frames per second")
SUBJECTS = ("animal", "robot", "model", "simulation", "dataset")
SPECIES = ("D. hydei", "D. melanogaster", "mixed", "not applicable")
CONDITIONS = (
    "hovering",
    "steady free flight",
    "free flight, all",
    "manoeuvre",
    "tethered flight",
    "robot experiment",
    "simulation setting",
    "simulation result",
    "dataset description",
    "morphology",
    "assumption",
)
SIDES = ("robot", "animal", "not applicable")
KINDS = ("primary", "secondary")
EFFECTIVE = ("in effect", "overridden", "default only", "not applicable")
SPREAD_KINDS = ("sd", "sem", "ci95", "range", "iqr")
N_OF = ("animals", "sequences", "wingbeats", "runs", "clips")

# A locator that mentions a page, or is nothing but numbers, must also name something
# within the page.
# A page is mentioned by ``p``, ``pp``, ``pg`` or ``page(s)`` standing as a word of its own,
# then a number in digits, in roman numerals or with a letter before the digits (``S4``).
# ``p`` and ``pp`` need a dot or a space before the number, so ``P1`` and the ``p3d`` of a file
# path are not pages.
_PAGE_MENTION = re.compile(
    r"(?<![\w/.\\-])(?:pp?(?:\.\s*|\s+)|pg\.?\s*|pages?\s*)"
    r"(?:[a-z]?[0-9]|[ivxlcdm]+(?![a-z]))",
    re.IGNORECASE,
)
LOCATOR_TERMS = (
    "section",
    "sect",
    "sec",
    "\u00a7",
    "figure",
    "fig",
    "table",
    "tab",
    "equation",
    "eqn",
    "eq",
    "line",
    "sentence",
    "paragraph",
    "para",
    "caption",
    "legend",
    "footnote",
    "row",
    "column",
    "col",
    "cell",
)
# A term is a whole word, with an optional plural ``s``: ``Figs.`` and ``rows`` are terms,
# ``tableau`` and ``online`` are not.
_LOCATOR_TERM = re.compile(
    "\u00a7|(?<![a-z])(?:"
    + "|".join(re.escape(term) for term in LOCATOR_TERMS if term != "\u00a7")
    + ")s?(?![a-z])",
    re.IGNORECASE,
)
_CODE_LOCATOR = re.compile(r"(?P<path>.+):(?P<line>[0-9]+)")
_TEXT_LOCATOR = re.compile(r"line (?P<line>[0-9]+)")
# Nothing, one space, one no-break space, one thin space, or a hyphen ("0.05-ms steps").
_UNIT_GAPS = ("", " ", " ", " ", "-")
_BASE_UNIT_SPLIT = re.compile(r"[/*·\s^+\-−⁺⁻0-9⁰¹²³⁴⁵⁶⁷⁸⁹()]+")


def normalise_unit(unit: str) -> str:
    """Return the canonical spelling of a unit, or the unit itself when the table has no alias.

    Args:
        unit: A unit as printed.
    """
    known = UNIT_ALIASES.get(unit.strip())
    return known.canonical if known is not None else unit.strip()


def _comparable_dimension(dimension: str) -> str:
    """Return a dimension with an angle counted as dimensionless, for comparing dimensions only.

    Args:
        dimension: A dimension of the quantity or unit tables.
    """
    return {"angle": "dimensionless", "angle/time": "1/time"}.get(dimension, dimension)


def _unit_dimension(unit: str) -> str | None:
    known = UNIT_ALIASES.get(unit)
    return known.dimension if known is not None else None


def _is_angle_unit(unit: str) -> bool:
    return _unit_dimension(unit) == "angle"


def _is_rate_unit(unit: str) -> bool:
    return _unit_dimension(unit) in ("1/time", "angle/time")


def _is_whole_at(text: str, start: int, unit: str) -> bool:
    """Say whether ``unit`` stands at ``start`` as a whole unit.

    A unit is whole where it is not directly preceded by a letter and not directly followed by a
    letter or a digit.

    Args:
        text: The text.
        start: Where the unit would start.
        unit: The unit's spelling.
    """
    end = start + len(unit)
    if text[start:end] != unit:
        return False
    if start > 0 and text[start - 1].isalpha():
        return False
    return not (end < len(text) and (text[end].isalpha() or text[end].isdigit()))


def contains_whole_unit(text: str, unit: str) -> bool:
    """Say whether ``text`` holds ``unit`` as a whole unit anywhere.

    Args:
        text: The text to search.
        unit: The unit's spelling.
    """
    start = text.find(unit)
    while start != -1:
        if _is_whole_at(text, start, unit):
            return True
        start = text.find(unit, start + 1)
    return False


def unit_directly_after(text: str, position: int, spellings: Iterable[str]) -> bool:
    """Say whether one of ``spellings`` follows ``position`` directly, as a whole unit.

    Directly means with nothing between, or with one space, no-break space, thin space or hyphen.

    Args:
        text: The text.
        position: The end of a number token.
        spellings: The unit spellings to accept.
    """
    for gap in _UNIT_GAPS:
        start = position + len(gap)
        if text[position:start] != gap:
            continue
        if any(_is_whole_at(text, start, spelling) for spelling in spellings):
            return True
    return False


def value_with_unit_in(
    text: str,
    value: float,
    spellings: Iterable[str],
    spread: float | None = None,
    value_high: float | None = None,
) -> bool:
    """Say whether ``text`` prints ``value`` with its unit.

    The unit follows the value directly, or follows the spread or the upper bound in one of two
    forms: the value, ``±``, the spread, the unit; or the value, the upper bound, the unit.

    Args:
        text: The text.
        value: The value.
        spellings: The unit spellings to accept.
        spread: The entry's spread, when it has one.
        value_high: The entry's upper bound, when it is a range.
    """
    spellings = tuple(spellings)
    tokens = number_tokens(text)
    for index, token in enumerate(tokens):
        if token.value != value:
            continue
        if unit_directly_after(text, token.end, spellings):
            return True
        if index + 1 == len(tokens):
            continue
        following = tokens[index + 1]
        between = text[token.end : following.start].strip("   ")
        after = unit_directly_after(text, following.end, spellings)
        if (
            spread is not None
            and following.value == spread
            and between == "±"
            and after
        ):
            return True
        if value_high is not None and following.value == value_high and after:
            return True
    return False


# ----------------------------------------------------------------------------------------------
# Field checks shared by the three record types
# ----------------------------------------------------------------------------------------------


def _fail(record: str, name: object, message: str) -> None:
    raise ValueError(f"{record} {name!r}: {message}")


def _is_id(value: object) -> bool:
    return isinstance(value, str) and SOURCE_ID_PATTERN.fullmatch(value) is not None


def _is_number(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _locator_problem(locator: object) -> str | None:
    if not isinstance(locator, str) or locator.strip() == "":
        return "field 'locator' must not be empty"
    vague = _PAGE_MENTION.search(locator) or not any(map(str.isalpha, locator))
    if vague and not _LOCATOR_TERM.search(locator):
        return (
            "field 'locator' names only a page; with a page it must also name one of "
            f"{', '.join(LOCATOR_TERMS)}"
        )
    return None


def _convention_problem(unit: str, convention: object, required: bool) -> str | None:
    if not isinstance(convention, str):
        return "field 'convention' must be text"
    if _is_angle_unit(unit):
        allowed = ANGLE_CONVENTIONS
    elif _is_rate_unit(unit):
        allowed = FREQUENCY_CONVENTIONS
    else:
        if convention != "":
            return (
                f"field 'convention' must be empty for field 'unit' {unit!r}, "
                "which is neither an angle nor a frequency"
            )
        return None
    if convention == "" and not required:
        return None
    if convention not in allowed:
        return f"field 'convention' must be one of {allowed} for field 'unit' {unit!r}"
    return None


# ----------------------------------------------------------------------------------------------
# FlyValue
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FlyValue:
    """One number as a source prints it, with its locator and its meaning.

    Construction checks the form of the entry's own fields only; rules that need the manifest,
    an inventory or another entry are in ``registry_problems``.
    """

    name: str
    quantity: str
    value: float | None
    unit: str
    subject: str
    species: str
    condition: str
    source_id: str
    locator: str
    quote: str = ""
    file: str = ""
    member: str = ""
    value_high: float | None = None
    qualifier: str = "="
    unit_basis: str = "printed"
    unit_source_id: str = ""
    unit_locator: str = ""
    unit_quote: str = ""
    unit_file: str = ""
    unit_member: str = ""
    convention: str = ""
    retargeted: bool = False
    side: str = "not applicable"
    kind: str = "primary"
    effective: str = "not applicable"
    override_locator: str = ""
    element: int | None = None
    list_start: int | None = None
    of_length: int | None = None
    spread: float | None = None
    spread_kind: str = ""
    n: int | None = None
    n_of: str = ""
    conflict_group: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        """Check the form of every field."""

        def fail(message: str) -> None:
            _fail("FlyValue", self.name, message)

        if not _is_id(self.name):
            fail("field 'name' must fully match [a-z0-9_]+")
        if self.quantity not in QUANTITIES:
            fail(f"field 'quantity' {self.quantity!r} is not in QUANTITIES")
        if self.value is not None and not _is_number(self.value):
            fail("field 'value' must be a finite number (not a bool) or None")
        if self.qualifier not in QUALIFIERS:
            fail(f"field 'qualifier' must be one of {QUALIFIERS}")
        if self.value_high is not None and not _is_number(self.value_high):
            fail("field 'value_high' must be a finite number (not a bool) or None")
        if self.qualifier == "range":
            if (
                self.value is None
                or self.value_high is None
                or not self.value_high > self.value
            ):
                fail(
                    "field 'qualifier' range needs a 'value_high' greater than 'value'"
                )
        elif self.value_high is not None:
            fail(
                f"field 'value_high' is allowed only with 'qualifier' range, not {self.qualifier}"
            )
        self._check_unit(fail)
        self._check_subject(fail)
        if self.kind not in KINDS:
            fail(f"field 'kind' must be one of {KINDS}")
        if not isinstance(self.note, str):
            fail("field 'note' must be text")
        if self.kind == "secondary" and self.note.strip() == "":
            fail("field 'note' is required for 'kind' secondary")
        if self.value is None and self.note.strip() == "":
            fail("field 'note' is required when 'value' is None, saying why")
        if not _is_id(self.source_id):
            fail("field 'source_id' must fully match [a-z0-9_]+")
        problem = _locator_problem(self.locator)
        if problem:
            fail(problem)
        if not isinstance(self.file, str) or self.file.strip() == "":
            fail("field 'file' must not be empty")
        if not isinstance(self.member, str):
            fail("field 'member' must be text")
        if self.effective not in EFFECTIVE:
            fail(f"field 'effective' must be one of {EFFECTIVE}")
        if (self.effective == "overridden") != (self.override_locator.strip() != ""):
            fail(
                "field 'override_locator' is required exactly when 'effective' is overridden"
            )
        self._check_spread_and_n(fail)
        if self.conflict_group != "" and not _is_id(self.conflict_group):
            fail("field 'conflict_group' must be empty or fully match [a-z0-9_]+")
        self._check_quote(fail)

    def _check_unit(self, fail) -> None:
        if not isinstance(self.unit, str):
            fail("field 'unit' must be text")
        if self.unit_basis not in UNIT_BASES:
            fail(f"field 'unit_basis' must be one of {UNIT_BASES}")
        dimension = QUANTITIES[self.quantity].dimension
        if self.unit_basis != "printed":
            if not _is_id(self.unit_source_id):
                fail(
                    "field 'unit_source_id' must fully match [a-z0-9_]+ for this 'unit_basis'"
                )
            if self.unit_locator.strip() == "":
                fail(
                    "field 'unit_locator' is required when 'unit_basis' is not printed"
                )
            if self.unit_quote.strip() == "" or len(self.unit_quote) > QUOTE_MAX:
                fail(
                    "field 'unit_quote' is required when 'unit_basis' is not printed, "
                    f"at most {QUOTE_MAX} characters"
                )
            if not isinstance(self.unit_file, str) or self.unit_file.strip() == "":
                fail("field 'unit_file' is required when 'unit_basis' is not printed")
            if not isinstance(self.unit_member, str):
                fail("field 'unit_member' must be text")
        else:
            if self.unit_file != "":
                fail("field 'unit_file' must be empty when 'unit_basis' is printed")
            if self.unit_member != "":
                fail("field 'unit_member' must be empty when 'unit_basis' is printed")
        if self.unit == "":
            if self.unit_basis != "printed" or dimension != "dimensionless":
                fail(
                    "field 'unit' may be empty only with 'unit_basis' printed for a "
                    f"dimensionless 'quantity'; {self.quantity} has dimension {dimension}"
                )
        else:
            known = UNIT_ALIASES.get(self.unit)
            if known is None:
                fail(f"field 'unit' {self.unit!r} is not in UNIT_ALIASES")
            if known.canonical in LOADER_ONLY_UNITS:
                fail(
                    f"field 'unit' {self.unit!r} is for loader units only; a registry "
                    "rate is in rad/s or a cyclic unit"
                )
            if _comparable_dimension(known.dimension) != _comparable_dimension(
                dimension
            ):
                fail(
                    f"field 'unit' {self.unit!r} has dimension {known.dimension}, but field "
                    f"'quantity' {self.quantity} has dimension {dimension}"
                )
        problem = _convention_problem(self.unit, self.convention, required=True)
        if problem:
            fail(problem)

    def _check_subject(self, fail) -> None:
        if self.subject not in SUBJECTS:
            fail(f"field 'subject' must be one of {SUBJECTS}")
        if self.species not in SPECIES:
            fail(f"field 'species' must be one of {SPECIES}")
        if self.species == "not applicable" and self.subject in (
            "animal",
            "robot",
            "model",
        ):
            fail(
                f"field 'species' not applicable is refused for 'subject' {self.subject}"
            )
        if type(self.retargeted) is not bool:
            fail("field 'retargeted' must be a bool")
        if self.condition not in CONDITIONS:
            fail(f"field 'condition' must be one of {CONDITIONS}")
        if self.side not in SIDES:
            fail(f"field 'side' must be one of {SIDES}")
        if self.subject == "robot":
            if self.side == "not applicable":
                fail("field 'side' must be robot or animal for 'subject' robot")
        elif self.side != "not applicable":
            fail(f"field 'side' must be not applicable for 'subject' {self.subject}")

    def _check_spread_and_n(self, fail) -> None:
        if (self.spread is None) != (self.spread_kind == ""):
            fail("fields 'spread' and 'spread_kind' are set together or not at all")
        if self.spread is not None:
            if not _is_number(self.spread) or self.spread < 0:
                fail("field 'spread' must be a finite, non-negative number")
            if self.spread_kind not in SPREAD_KINDS:
                fail(f"field 'spread_kind' must be one of {SPREAD_KINDS}")
        if (self.n is None) != (self.n_of == ""):
            fail("fields 'n' and 'n_of' are set together or not at all")
        if self.n is not None:
            if type(self.n) is not int or self.n <= 0:
                fail("field 'n' must be a positive integer (not a bool)")
            if self.n_of not in N_OF:
                fail(f"field 'n_of' must be one of {N_OF}")

    def _check_quote(self, fail) -> None:
        if not isinstance(self.quote, str) or len(self.quote) > QUOTE_MAX:
            fail(f"field 'quote' must be text of at most {QUOTE_MAX} characters")
        window = (self.element, self.list_start, self.of_length)
        if any(part is not None for part in window) and any(
            part is None for part in window
        ):
            fail(
                "fields 'element', 'list_start' and 'of_length' are set together or not at all"
            )
        if self.value is None:
            return
        if self.quote.strip() == "":
            fail("field 'quote' is required when 'value' is not None")
        numbers = numbers_in(self.quote)
        if self.element is not None:
            if (
                any(type(part) is not int or part < 0 for part in window)
                or self.of_length < 2
            ):
                fail(
                    "fields 'element', 'list_start' and 'of_length' must be non-negative "
                    "integers, 'of_length' at least 2"
                )
            if not self.list_start <= self.element < self.list_start + self.of_length:
                fail("field 'element' must lie within 'list_start' and 'of_length'")
            if self.list_start + self.of_length > len(numbers):
                fail(
                    "fields 'list_start' and 'of_length' end past the last number of 'quote'"
                )
            if numbers[self.element] != self.value:
                fail("field 'quote' does not hold 'value' at 'element'")
            return
        if self.value not in numbers:
            fail("field 'quote' does not contain 'value' as a number")
        if self.value_high is not None and self.value_high not in numbers:
            fail("field 'quote' must contain both bounds, 'value' and 'value_high'")
        if self.unit_basis == "printed" and self.unit != "":
            if not value_with_unit_in(
                self.quote, self.value, (self.unit,), self.spread, self.value_high
            ):
                fail(
                    "field 'quote' does not print 'unit' as a whole unit directly after 'value' "
                    "(or after its spread or upper bound)"
                )


# ----------------------------------------------------------------------------------------------
# FieldUnit and DocumentStatement
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FieldUnit:
    """A unit or convention that a file does not state but its documentation does."""

    name: str
    data_source_id: str
    file: str
    path: str
    doc_source_id: str
    doc_file: str
    locator: str
    unit: str
    quote: str
    member: str = ""
    doc_member: str = ""
    convention: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        """Check the form of every field."""

        def fail(message: str) -> None:
            _fail("FieldUnit", self.name, message)

        if not _is_id(self.name):
            fail("field 'name' must fully match [a-z0-9_]+")
        for field in ("data_source_id", "doc_source_id"):
            if not _is_id(getattr(self, field)):
                fail(f"field {field!r} must fully match [a-z0-9_]+")
        for field in ("file", "path", "doc_file", "unit"):
            value = getattr(self, field)
            if not isinstance(value, str) or value.strip() == "":
                fail(f"field {field!r} must not be empty")
        for field in ("member", "doc_member", "note"):
            if not isinstance(getattr(self, field), str):
                fail(f"field {field!r} must be text")
        problem = _locator_problem(self.locator)
        if problem:
            fail(problem)
        problem = _convention_problem(self.unit, self.convention, required=False)
        if problem:
            fail(problem)
        if not isinstance(self.quote, str) or self.quote.strip() == "":
            fail("field 'quote' must not be empty")
        if len(self.quote) > QUOTE_MAX:
            fail(f"field 'quote' must be at most {QUOTE_MAX} characters")
        if not contains_whole_unit(self.quote, self.unit):
            fail("field 'quote' does not contain 'unit' as a whole unit")


@dataclass(frozen=True)
class DocumentStatement:
    """A fact a source states in prose, with no number as its payload."""

    name: str
    source_id: str
    file: str
    question: str
    options: tuple[str, ...]
    reading: str
    locator: str
    quote: str = ""
    member: str = ""
    kind: str = "primary"
    note: str = ""

    def __post_init__(self) -> None:
        """Check the form of every field."""

        def fail(message: str) -> None:
            _fail("DocumentStatement", self.name, message)

        if not _is_id(self.name):
            fail("field 'name' must fully match [a-z0-9_]+")
        if not _is_id(self.source_id):
            fail("field 'source_id' must fully match [a-z0-9_]+")
        if not isinstance(self.file, str) or self.file.strip() == "":
            fail("field 'file' must not be empty")
        if not isinstance(self.member, str):
            fail("field 'member' must be text")
        question = self.question
        if not isinstance(question, str) or question.strip() == "" or "\n" in question:
            fail("field 'question' must be one line saying what the statement answers")
        options = self.options
        if not isinstance(options, tuple) or len(options) < 2:
            fail("field 'options' must be a tuple of at least two answers")
        if any(
            not isinstance(option, str) or option.strip() == "" for option in options
        ):
            fail("field 'options' must hold non-empty text")
        if NOT_STATED not in options:
            fail(f"field 'options' must include {NOT_STATED!r}")
        if any(";" in option for option in options):
            # The prompt joins the options with "; ", where one with ";" would read as two.
            fail(
                "field 'options' must hold no ';', which separates the options in a prompt"
            )
        if any(numbers_in(option) for option in options):
            fail(
                "field 'options' must hold no number; a number a finding needs is a FlyValue"
            )
        if self.reading not in options:
            fail("field 'reading' must be one of 'options'")
        if not isinstance(self.quote, str):
            fail("field 'quote' must be text")
        if self.reading == NOT_STATED:
            if self.quote != "":
                fail(f"field 'quote' must be empty when 'reading' is {NOT_STATED!r}")
            if not isinstance(self.locator, str) or self.locator.strip() == "":
                fail("field 'locator' must name what was searched")
        else:
            problem = _locator_problem(self.locator)
            if problem:
                fail(problem)
            if self.quote.strip() == "" or len(self.quote) > QUOTE_MAX:
                fail(f"field 'quote' must not be empty, at most {QUOTE_MAX} characters")
        if self.kind not in KINDS:
            fail(f"field 'kind' must be one of {KINDS}")
        if not isinstance(self.note, str):
            fail("field 'note' must be text")
        if self.kind == "secondary" and self.note.strip() == "":
            fail("field 'note' is required for 'kind' secondary")


# ----------------------------------------------------------------------------------------------
# The registry. Empty in the tooling pull request; the data pull request fills it.
# ----------------------------------------------------------------------------------------------

_CGS = {
    "unit_basis": "implied by unit system",
    "unit_source_id": "vaxenburg_2025_paper",
    "unit_locator": "page 3, section 1.1, item 3",
    "unit_quote": "Model units were chosen to be CGS, for better numerical precision.",
    "unit_file": "41586_2025_9029_MOESM1_ESM.pdf",
}
_VNL_CM = {
    "unit_basis": "implied by unit system",
    "unit_source_id": "vnl_playground_model",
    "unit_locator": "vnl_playground/tasks/fruitfly/maintain_velocity.py:4",
    "unit_quote": "forward velocity. The fruitfly model is in centimeter scale (gravity=981 cm/s²),",
    "unit_file": "vnl_playground/tasks/fruitfly/maintain_velocity.py",
}
_MUJOCO_SECONDS = {
    "unit_basis": "documented elsewhere",
    "unit_source_id": "mujoco_code",
    "unit_locator": "doc/XMLreference.rst:312",
    "unit_quote": "Simulation time step in seconds. This is the single most important parameter "
    "affecting the speed-accuracy trade-off",
    "unit_file": "doc/XMLreference.rst",
}
_MELIS_SCALING = (
    "page 10, paragraph after eq. (11), sentence beginning 'By entering the values for a "
    "typical fly'"
)
_MUIJRES_ROBOT_SENTENCE = (
    "page 4, right column, paragraph beginning 'To determine which parameters of wing motion', "
    "sentence ending 'we played them through a dynamically scaled robot (25, 29)'"
)
_MUIJRES_NOT_PRINTED = (
    "Not printed in the article or the supplement: the article describes the robot only as 'a "
    "dynamically scaled robot (25, 29)' and refers to refs 25 (Elzinga, Dickson and Dickinson "
    "2012, J. R. Soc. Interface) and 29 (Dickson et al. 2010, J. Exp. Biol.) for it."
)
_VNL_OPTION_LINE = (
    '<option timestep="0.0001" gravity="0 0 -981" density="0.00128" viscosity="0.000185" '
    'cone="elliptic" noslip_iterations="3"/>'
)
_VNL_OPTION = (
    "The option of the fly file, which is the one in effect for the imitation task: "
    "imitation.py:112 builds the model from the fly file and the add_fly call (lines 107-111) "
    "is commented out, so the arena is not attached."
)
_VNL_CGS = (
    " Units: README.md:81 names the model as the one of Vaxenburg et al. 2025, whose "
    "supplement states CGS model units."
)
_MUIJRES_INERTIA_SENTENCE = (
    "page 5, middle column, paragraph beginning 'The stroke-averaged flight forces generated', "
    "sentence beginning 'The empirically derived radian-based'"
)
_MUIJRES_INERTIA_QUOTE = (
    "The empirically derived radian-based estimates (Iroll f²/mgl = 1.43 and Ipitch f²/mgl = "
    "2.06) are roughly twice the values expected from a simple rigid body model"
)
_MUIJRES_INERTIA_NOTE = (
    "Derived from the ratio of the robot's normalised torque to the flies' normalised angular "
    "acceleration, with the acceleration in radians."
)
_ELZINGA_FILE = "PMC3367806.pdf"
_ELZINGA_WING_SENTENCE = (
    "page 2, right column, section 2.1 Robotic fly apparatus, sentence beginning 'The robot "
    "consists of two isometrically scaled acrylic wings'"
)
_ELZINGA_WING_QUOTE = (
    "The robot consists of two isometrically scaled acrylic wings (length (R) = 230 mm, mean "
    "chord (c̄) = 65 mm and width = 2.3 mm)"
)
_ELZINGA_OIL_SENTENCE = (
    "page 2, right column, section 2.1 Robotic fly apparatus, first sentence"
)
_ELZINGA_OIL_QUOTE = (
    "(Cheveron Superla white oil; Chevron Texaco Corp. San Ramon CA, USA; density 880 kg m⁻³, "
    "kinematic viscosity 115 cSt at 25°C)"
)
_ELZINGA_RE_SENTENCE = (
    "page 4, left column, paragraph after equation 2.5, sentence beginning 'A flapping "
    "frequency of'"
)
_ELZINGA_RE_QUOTE = (
    "A flapping frequency of 0.167 Hz was used to yield a Re of 100, consistent with flapping "
    "flight in Drosophila [45]."
)
_ROBOT_PAPERS_NOTE = (
    "muijres_2014_paper cites this paper (its reference 25) and dickson_2010_paper (reference "
    "29) for its robot; Dickson et al. 2010 prints the same robot (page 3, left column) and "
    "frequency (page 4, left column). That the 2014 robot is this one is an assumption."
)
_INERTIA_NOTE = (
    "vaxenburg_2025_paper prints no body moment of inertia and cites no source for one: body "
    "moments of inertia were computed by MuJoCo from the mesh geometries and empirical masses, "
    "assuming uniform density per body part (supplement page 3, item 4; main text page 2). The "
    "values exist only after MuJoCo compiles the model."
)


_Entry = TypeVar("_Entry", FlyValue, DocumentStatement)


def by_name(entries: Iterable[_Entry]) -> dict[str, _Entry]:
    """Key entries by name, refusing a name entered twice.

    A dict built directly from the entry list keeps the last of two entries with one name, and
    every check that reads the dict then sees one entry; so a copy that differs only in its
    species or condition would replace the original unnoticed.

    Args:
        entries: The sourced values or the statements, in the order they are entered.

    Returns:
        The entries by name.

    Raises:
        ValueError: A name is entered more than once.
    """
    keyed: dict[str, _Entry] = {}
    for entry in entries:
        if entry.name in keyed:
            raise ValueError(f"{entry.name} is entered more than once")
        keyed[entry.name] = entry
    return keyed


def _flybody_fluidcoef(coef: str, index: int, number: float) -> FlyValue:
    return FlyValue(
        name=f"flybody_fluidcoef_{coef}_code",
        quantity=f"fluid_coefficient_{coef}",
        value=number,
        unit="",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="flybody_code",
        file="flybody/tasks/constants.py",
        locator="flybody/tasks/constants.py:28",
        quote="'fluidcoef': [1.0, 0.5, 1.5, 1.7, 1.0],",
        effective="in effect",
        element=index,
        list_start=0,
        of_length=5,
        note=(
            f"Position {index} of the list, read in MuJoCo's order (entry "
            f"mujoco_fluidcoef_default_{coef}_code). The Flying task passes this list to "
            "every wing geom whose name holds 'fluid' (flybody/tasks/base.py:322)."
        ),
    )


def _mujoco_fluidcoef(
    coef: str, index: int, number: float, engine_line: int, init_line: int
) -> FlyValue:
    return FlyValue(
        name=f"mujoco_fluidcoef_default_{coef}_code",
        quantity=f"fluid_coefficient_{coef}",
        value=number,
        unit="",
        subject="simulation",
        species="not applicable",
        condition="simulation setting",
        source_id="mujoco_code",
        file="doc/XMLreference.rst",
        locator="doc/XMLreference.rst:2895",
        quote=':at:`fluidcoef`: :at-val:`real(5), "0.5 0.25 1.5 1.0 1.0"`',
        effective="default only",
        element=index + 1,
        list_start=1,
        of_length=5,
        note=(
            f"Member {index} of the documented default list (the '5' of 'real(5)' comes "
            f"first in the quote). The engine reads position {index} as "
            f"{coef.replace('_', ' ')} at src/engine/engine_passive.c:{engine_line}, and the "
            f"compiled default sets it at src/user/user_init.c:{init_line}; the "
            "documentation's table names the same order (doc/XMLreference.rst:2910-2929). "
            "Used only for a geom with fluidshape ellipsoid."
        ),
    )


# The same line in both models' files.
_WING_FLUID_LINE = (
    '<geom name="wing_left_fluid" class="wing-fluid" size="0.0005 0.0551 0.114" '
    'pos="0.0263 -0.148 -0.0289" quat="-0.685 -0.634 0.265 -0.243"/>'
)


def _wing_fluid_size(prefix: str, axis: str, index: int, number: float) -> FlyValue:
    if prefix == "flybody":
        where = {
            "source_id": "flybody_code",
            "file": "flybody/fruitfly/assets/fruitfly.xml",
            "locator": "flybody/fruitfly/assets/fruitfly.xml:388",
            **_CGS,
        }
        note = (
            "The left wing's fluid geom (wing_left_fluid, class wing-fluid); the right wing's "
            "(line 399) prints the same size. MuJoCo reads an ellipsoid's size as its three "
            "semi-axes. The walker loads this file (flybody/fruitfly/fruitfly.py:21)."
        )
    else:
        where = {
            "source_id": "vnl_playground_model",
            "file": "vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml",
            "locator": "vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml:394",
            **_VNL_CM,
        }
        note = (
            "The left wing's fluid geom (wing_left_fluid); the right wing's (line 405) prints "
            "the same. Since fluidshape is not set (vnl_wing_fluidshape_code), the geom does "
            "not feed the ellipsoid fluid model."
        )
    return FlyValue(
        name=f"{prefix}_wing_fluid_size_{axis}_code",
        quantity=f"fluid_geom_size_{axis}",
        value=number,
        unit="cm",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        quote=_WING_FLUID_LINE,
        effective="in effect",
        element=index,
        list_start=0,
        of_length=3,
        note=note,
        **where,
    )


def _muijres_not_printed(
    name: str, quantity: str, unit: str, side: str, locator: str, note: str
) -> FlyValue:
    return FlyValue(
        name=name,
        quantity=quantity,
        value=None,
        unit=unit,
        convention="cycles per second" if unit == "Hz" else "",
        subject="robot",
        species="D. hydei",
        condition="robot experiment",
        side=side,
        source_id="muijres_2014_paper",
        file="science.1248955.pdf",
        locator=locator,
        note=note,
    )


# Table S1 of the Database S1 supplement, steady wingbeat kinematics: per angle, the panel of
# Fig. 4 whose axis prints the unit, the column of a_n (N from 0) and the column of b_n (N from
# 1), each read top to bottom as printed, the dash of b_0 included.
_TABLE_S1_STEADY = (
    (
        "stroke",
        "A",
        "3.9008 65.0445 3.5806 0.1319 0.7844",
        "- 4.2642 -2.9492 0.3639 0.2098",
    ),
    (
        "rotation",
        "B",
        "4.2936 1.8536 5.1852 -8.4569 3.9562 -3.0337 -2.8771 0.8649 0.0771",
        "- 59.6529 1.6095 9.8057 5.8064 -2.8749 0.6686 -0.6137 -1.0007",
    ),
    (
        "deviation",
        "C",
        "-6.173 6.5682 6.1335 -0.352 0.0447 0.5257 -0.3202 -0.2993 0.0221",
        "- 3.7788 0.8717 -0.6606 1.2816 0.3556 -0.2039 0.1891 0.0379",
    ),
)


def _table_s1_steady(angle: str, panel: str, column: str, order: int) -> FlyValue:
    """Return one steady Table S1 coefficient: ``column`` is ``a`` or ``b``, ``order`` is N."""
    a_list, b_list = next((a, b) for name, _, a, b in _TABLE_S1_STEADY if name == angle)
    quote = a_list if column == "a" else b_list
    printed = numbers_in(quote)
    element = order if column == "a" else order - 1
    return FlyValue(
        name=f"muijres_2014_table_s1_steady_{angle}_{column}{order}",
        quantity="wingbeat_fourier_coefficient",
        value=printed[element],
        unit="°",
        unit_basis="documented elsewhere",
        unit_source_id="muijres_2014_paper",
        unit_file="science.1248955.pdf",
        unit_locator=f"page 4, Fig. 4{panel}, vertical axis, the top tick label",
        unit_quote="30°" if panel == "C" else "90°",
        convention="absolute",
        subject="animal",
        species="D. hydei",
        condition="steady free flight",
        n=1603,
        n_of="wingbeats",
        source_id="muijres_2014_paper",
        file="Muijres_SM.pdf",
        # One locator for the table: a cell's column and row are in the reader's description,
        # and entries sharing a locator are not paired as disagreements on the review block.
        locator="page 11, Table S1, Steady wingbeat kinematics",
        quote=quote,
        element=element,
        list_start=0,
        of_length=len(printed),
        note=(
            "Table S1 prints no unit; Fig. 4A to C plot the same steady wingbeat (the "
            "supplement, page 4, cites both together) on axes in degrees. The series is eq. S1 "
            "(supplement page 4), with harmonic n at phase 2πnτ and τ = tf. The b column's list "
            "starts at N = 1: its N = 0 cell prints a dash."
        ),
    )


_FLUIDCOEF = (
    # name, position, flybody value, MuJoCo default, engine_passive.c line, user_init.c line
    ("blunt_drag", 0, 1.0, 0.5, 1423, 142),
    ("slender_drag", 1, 0.5, 0.25, 1424, 143),
    ("angular_drag", 2, 1.5, 1.5, 1425, 144),
    ("kutta_lift", 3, 1.7, 1.0, 1426, 145),
    ("magnus_lift", 4, 1.0, 1.0, 1427, 146),
)
_AXES = (("x", 0, 0.0005), ("y", 1, 0.0551), ("z", 2, 0.114))
_FLYBODY_TIMESTEPS = (
    "We simulated flight at 0.05-ms physics time steps and 0.2-ms control time steps"
)
_FLYBODY_ERRORS = "with a median position error of 0.25mm and a median orientation error of less than 5°"

_SOURCED = (
    # flybody: code and paper.
    *(_flybody_fluidcoef(c, i, fb) for c, i, fb, _, _, _ in _FLUIDCOEF),
    FlyValue(
        name="flybody_fluidshape_code",
        quantity="fluid_shape_selector",
        value=None,
        unit="",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="flybody_code",
        file="flybody/tasks/base.py",
        locator="flybody/tasks/base.py:321",
        quote="geom.fluidshape = 'ellipsoid'",
        effective="in effect",
        note=(
            "The line selects MuJoCo's ellipsoid fluid model by name for every wing geom "
            "whose name holds 'fluid'; it holds no number."
        ),
    ),
    *(_wing_fluid_size("flybody", a, i, n) for a, i, n in _AXES),
    FlyValue(
        name="flybody_wingbeat_frequency_paper",
        quantity="wingbeat_frequency",
        value=218,
        unit="Hz",
        convention="cycles per second",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        locator="page 11, Methods, paragraph WPG, second paragraph",
        quote="within a 10% range centred at 218Hz, the D. melanogaster average frequency",
        note=(
            "The wing-beat pattern generator's centre frequency, which the paper calls the D. "
            "melanogaster average frequency (its ref. 43); the policy may vary it within 10%."
        ),
    ),
    FlyValue(
        name="flybody_wingbeat_frequency_code",
        quantity="wingbeat_frequency",
        value=218,
        unit="Hz",
        unit_basis="documented elsewhere",
        unit_source_id="vaxenburg_2025_paper",
        unit_locator="page 21, Supplementary Table 21, row base_freq",
        unit_quote="base_freq 218 Hz",
        convention="cycles per second",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="flybody_code",
        file="flybody/tasks/constants.py",
        unit_file="41586_2025_9029_MOESM1_ESM.pdf",
        locator="flybody/tasks/constants.py:24",
        quote="'base_freq': 218.,",
        effective="in effect",
        note="The flight wing parameters' base frequency; the code prints no unit.",
    ),
    FlyValue(
        name="flybody_physics_timestep_paper",
        quantity="physics_timestep",
        value=0.05,
        unit="ms",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        locator="page 12, Methods, paragraph Reference flight data, last sentence",
        quote=_FLYBODY_TIMESTEPS,
    ),
    FlyValue(
        name="flybody_physics_timestep_code",
        quantity="physics_timestep",
        value=5e-05,
        unit="s",
        unit_basis="documented elsewhere",
        unit_source_id="vaxenburg_2025_paper",
        unit_locator="page 19, Supplementary Table 15, row physics_timestep",
        unit_quote="physics_timestep 5×10⁻⁵ s",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="flybody_code",
        file="flybody/tasks/constants.py",
        unit_file="41586_2025_9029_MOESM1_ESM.pdf",
        locator="flybody/tasks/constants.py:17",
        quote="_FLY_PHYSICS_TIMESTEP = 5e-5",
        effective="in effect",
        note="Passed as physics_timestep by the Flying task (flybody/tasks/base.py:300).",
    ),
    FlyValue(
        name="flybody_control_timestep_paper",
        quantity="control_timestep",
        value=0.2,
        unit="ms",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        locator="page 12, Methods, paragraph Reference flight data, last sentence",
        quote=_FLYBODY_TIMESTEPS,
    ),
    FlyValue(
        name="flybody_control_timestep_code",
        quantity="control_timestep",
        value=0.0002,
        unit="s",
        unit_basis="documented elsewhere",
        unit_source_id="vaxenburg_2025_paper",
        unit_locator="page 19, Supplementary Table 15, row control_timestep",
        unit_quote="control_timestep 2×10⁻⁴ s",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="flybody_code",
        file="flybody/tasks/constants.py",
        unit_file="41586_2025_9029_MOESM1_ESM.pdf",
        locator="flybody/tasks/constants.py:16",
        quote="_FLY_CONTROL_TIMESTEP = 2e-4",
        effective="in effect",
        note="Passed as control_timestep by the Flying task (flybody/tasks/base.py:301).",
    ),
    FlyValue(
        name="flybody_flight_clips_total",
        quantity="flight_clip_count",
        value=272,
        unit="",
        subject="dataset",
        species="D. hydei",
        condition="dataset description",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        locator="page 6, section Flight, first paragraph",
        quote="These datasets contained 272 individual flight trajectories",
        note=(
            "Methods (page 11, Reference flight data): 44 saccade and 92 evasion "
            "trajectories, doubled by mirroring."
        ),
    ),
    FlyValue(
        name="muijres_2015_flight_sequence_count",
        quantity="flight_sequence_count",
        value=44,
        unit="",
        subject="dataset",
        species="D. hydei",
        condition="dataset description",
        source_id="muijres_2015_paper",
        file="864.full.pdf",
        locator="page 2, left column, section Results, first sentence",
        quote="We tracked a total of 44 flight sequences",
        note=(
            "The saccade study the flybody flight clips cite (vaxenburg_2025_paper, "
            "reference 6); it names no data deposit (muijres_2015_data_deposit)."
        ),
    ),
    FlyValue(
        name="flybody_flight_clips_train",
        quantity="flight_clip_count",
        value=216,
        unit="",
        subject="dataset",
        species="D. hydei",
        condition="dataset description",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        locator="page 6, section Flight, first paragraph, last sentence",
        quote=(
            "A single controller network was trained to imitate all 216 trajectories from the "
            "training set"
        ),
    ),
    FlyValue(
        name="flybody_flight_clips_test",
        quantity="flight_clip_count",
        value=56,
        unit="",
        subject="dataset",
        species="D. hydei",
        condition="dataset description",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        locator="page 6, section Flight, fourth paragraph, last sentence",
        quote="on a test set of 56 CoM trajectories",
    ),
    FlyValue(
        name="flybody_flight_median_position_error",
        quantity="tracking_position_error_median",
        value=0.25,
        unit="mm",
        subject="model",
        species="D. melanogaster",
        condition="simulation result",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        locator="page 7, section Flight, first sentence of the page",
        quote=_FLYBODY_ERRORS,
        note="On the test set of 56 trajectories (page 6).",
    ),
    FlyValue(
        name="flybody_flight_median_orientation_error",
        quantity="tracking_orientation_error_median",
        value=5,
        qualifier="<",
        unit="°",
        convention="error magnitude",
        subject="model",
        species="D. melanogaster",
        condition="simulation result",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        locator="page 7, section Flight, first sentence of the page",
        quote=_FLYBODY_ERRORS,
        note="On the test set of 56 trajectories (page 6). Printed as an upper bound only.",
    ),
    FlyValue(
        name="flybody_body_mass_paper",
        quantity="body_mass",
        value=0.983,
        unit="mg",
        unit_basis="documented elsewhere",
        unit_source_id="vaxenburg_2025_paper",
        unit_locator="page 13, Supplementary Table 1, column header of the mass column",
        unit_quote="Mass (mg)",
        subject="animal",
        species="D. melanogaster",
        condition="morphology",
        source_id="vaxenburg_2025_paper",
        file="41586_2025_9029_MOESM1_ESM.pdf",
        unit_file="41586_2025_9029_MOESM1_ESM.pdf",
        locator="page 13, Supplementary Table 1, row fly total",
        quote="fly total 0.983",
        n=52,
        n_of="animals",
        note=(
            "Averaged over 52 female flies (the table caption; main text page 12, Methods: "
            "weighed in bulk in two batches of 22 and 30). The paper models D. melanogaster; "
            "the weighed flies' species is not restated there."
        ),
    ),
    *(
        FlyValue(
            name=f"drosophila_body_inertia_{axis}",
            quantity=f"body_inertia_{axis}",
            value=None,
            unit="g cm^2",
            subject="model",
            species="D. melanogaster",
            condition="morphology",
            source_id="vaxenburg_2025_paper",
            file="41586_2025_9029_MOESM1_ESM.pdf",
            locator="page 3, section 1.1, item 4",
            note=_INERTIA_NOTE,
        )
        for axis in ("xx", "yy", "zz")
    ),
    # MuJoCo: the documented defaults, which cite the order of the flybody list.
    *(_mujoco_fluidcoef(c, i, d, e, u) for c, i, _, d, e, u in _FLUIDCOEF),
    # Muijres 2014.
    FlyValue(
        name="muijres_2014_frame_rate",
        quantity="camera_frame_rate",
        value=7500,
        unit="frames-per-second",
        convention="frames per second",
        subject="animal",
        species="D. hydei",
        condition="free flight, all",
        source_id="muijres_2014_paper",
        file="Muijres_SM.pdf",
        locator=(
            "page 2, Materials and Methods, Experimental Setup, first paragraph, sentence "
            "beginning 'The video system consisted of three synchronized high-speed cameras'"
        ),
        quote="frame rate = 7,500 frames-per-second",
        note=(
            "The main article repeats it (science.1248955.pdf page 2: 'Using three high-speed "
            "cameras operating at 7500 frames per second')."
        ),
    ),
    *(
        _muijres_not_printed(
            name, quantity, unit, side, _MUIJRES_ROBOT_SENTENCE, _MUIJRES_NOT_PRINTED
        )
        for name, quantity, unit, side in (
            (
                "muijres_2014_robot_wing_length",
                "wing_length_definition_not_stated",
                "mm",
                "robot",
            ),
            (
                "muijres_2014_robot_flapping_frequency",
                "robot_flapping_frequency",
                "Hz",
                "robot",
            ),
            (
                "muijres_2014_robot_oil_kinematic_viscosity",
                "fluid_kinematic_viscosity",
                "m^2/s",
                "robot",
            ),
            ("muijres_2014_robot_oil_density", "fluid_density", "kg/m^3", "robot"),
            (
                "muijres_2014_animal_air_kinematic_viscosity",
                "fluid_kinematic_viscosity",
                "m^2/s",
                "animal",
            ),
            ("muijres_2014_animal_air_density", "fluid_density", "kg/m^3", "animal"),
            (
                "muijres_2014_reynolds_number",
                "reynolds_number_definition_not_stated",
                "",
                "robot",
            ),
        )
    ),
    _muijres_not_printed(
        "muijres_2014_animal_wing_length",
        "wing_length_definition_not_stated",
        "mm",
        "animal",
        "page 4, Fig. 4 legend, panels (G to I)",
        "Not printed: the legend defines the symbol only ('where l is mean wing length'). The "
        "supplement says wing length is scaled per sequence (page 3) and is in Database S1 "
        "(page 15), with no number.",
    ),
    FlyValue(
        name="muijres_2014_animal_wingbeat_frequency",
        quantity="wingbeat_frequency",
        value=188.7,
        unit="Hz",
        convention="cycles per second",
        subject="animal",
        species="D. hydei",
        condition="steady free flight",
        spread=0.5,
        spread_kind="sd",
        n=1603,
        n_of="wingbeats",
        source_id="muijres_2014_paper",
        file="Muijres_SM.pdf",
        locator="page 4, Analysis of wingbeat kinematics, third paragraph, first sentence",
        quote=(
            "The average body pitch angle and wingbeat frequency for the 1603 steady "
            "wingbeats were 47.6°±0.2° (mean±SD) and 188.7±0.5 Hz, respectively."
        ),
        note=(
            "A property of the animals, not stated as an input to the robot's scaling: "
            "neither document says which frequency the robot scaling used. The article "
            "repeats it (page 4)."
        ),
    ),
    FlyValue(
        name="muijres_2014_robot_steady_force_weight",
        quantity="robot_force_body_weight_percentage",
        value=102,
        unit="%",
        subject="robot",
        species="D. hydei",
        condition="robot experiment",
        side="robot",
        source_id="muijres_2014_paper",
        file="science.1248955.pdf",
        locator=(
            "page 4, right column, paragraph beginning 'To determine which parameters of wing "
            "motion', sentence beginning 'The averaged aerodynamic force'"
        ),
        quote=(
            "The averaged aerodynamic force closely matched (102%) the average body weight of "
            "the flies (Fig. 4G)."
        ),
        note=(
            "The robot replaying the steady wingbeat (Fig. 4G); the force is the averaged "
            "aerodynamic force, scaled to the fly and divided by the flies' average weight."
        ),
    ),
    FlyValue(
        name="muijres_2014_animal_body_pitch",
        quantity="body_pitch_angle",
        value=47.6,
        unit="°",
        convention="mean",
        subject="animal",
        species="D. hydei",
        condition="steady free flight",
        spread=0.2,
        spread_kind="sd",
        n=1603,
        n_of="wingbeats",
        source_id="muijres_2014_paper",
        file="Muijres_SM.pdf",
        locator="page 4, Analysis of wingbeat kinematics, third paragraph, first sentence",
        quote=(
            "The average body pitch angle and wingbeat frequency for the 1603 steady "
            "wingbeats were 47.6°±0.2° (mean±SD) and 188.7±0.5 Hz, respectively."
        ),
        note=(
            "The supplement defines the stroke plane's angle to the body axis as this average "
            "body pitch (page 4, second paragraph of the same section)."
        ),
    ),
    FlyValue(
        name="muijres_2014_animal_stroke_amplitude",
        quantity="stroke_amplitude",
        value=None,
        unit="°",
        convention="peak-to-peak",
        subject="animal",
        species="D. hydei",
        condition="steady free flight",
        source_id="muijres_2014_paper",
        file="science.1248955.pdf",
        locator=(
            "page 5, right column, first paragraph, sentence beginning 'Increases in stroke "
            "amplitude and frequency'"
        ),
        note=(
            "Not printed: the article names stroke amplitude without a number. The supplement "
            "prints the steady stroke only as Fourier coefficients (Table S1, page 11), and "
            "its Fig. S2 to S6 plot the amplitude with no number in the text."
        ),
    ),
    *(
        _table_s1_steady(angle, panel, column, order)
        for angle, panel, a_list, b_list in _TABLE_S1_STEADY
        for column, first, printed in (("a", 0, a_list), ("b", 1, b_list))
        for order in range(first, first + len(numbers_in(printed)))
    ),
    FlyValue(
        name="muijres_2014_animal_roll_inertia_normalised",
        quantity="normalised_roll_moment_of_inertia",
        value=1.43,
        unit="",
        subject="animal",
        species="D. hydei",
        condition="morphology",
        source_id="muijres_2014_paper",
        file="science.1248955.pdf",
        locator=_MUIJRES_INERTIA_SENTENCE,
        quote=_MUIJRES_INERTIA_QUOTE,
        note=_MUIJRES_INERTIA_NOTE,
    ),
    FlyValue(
        name="muijres_2014_animal_pitch_inertia_normalised",
        quantity="normalised_pitch_moment_of_inertia",
        value=2.06,
        unit="",
        subject="animal",
        species="D. hydei",
        condition="morphology",
        source_id="muijres_2014_paper",
        file="science.1248955.pdf",
        locator=_MUIJRES_INERTIA_SENTENCE,
        quote=_MUIJRES_INERTIA_QUOTE,
        note=_MUIJRES_INERTIA_NOTE,
    ),
    # The robot papers the Database S1 article cites (its references 25 and 29).
    FlyValue(
        name="elzinga_2012_robot_wing_length",
        quantity="wing_length_definition_not_stated",
        value=230,
        unit="mm",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="elzinga_2012_paper",
        file=_ELZINGA_FILE,
        locator=_ELZINGA_WING_SENTENCE,
        quote=_ELZINGA_WING_QUOTE,
        note=_ROBOT_PAPERS_NOTE,
    ),
    FlyValue(
        name="elzinga_2012_robot_mean_chord",
        quantity="wing_mean_chord",
        value=65,
        unit="mm",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="elzinga_2012_paper",
        file=_ELZINGA_FILE,
        locator=_ELZINGA_WING_SENTENCE,
        quote=_ELZINGA_WING_QUOTE,
        note=_ROBOT_PAPERS_NOTE,
    ),
    FlyValue(
        name="elzinga_2012_robot_wing_thickness",
        quantity="wing_thickness",
        value=2.3,
        unit="mm",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="elzinga_2012_paper",
        file=_ELZINGA_FILE,
        locator=_ELZINGA_WING_SENTENCE,
        quote=_ELZINGA_WING_QUOTE,
        note=(
            "The paper calls the acrylic sheet's thickness the wing's width. "
            + _ROBOT_PAPERS_NOTE
        ),
    ),
    FlyValue(
        name="elzinga_2012_robot_oil_density",
        quantity="fluid_density",
        value=880,
        unit="kg m⁻³",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="elzinga_2012_paper",
        file=_ELZINGA_FILE,
        locator=_ELZINGA_OIL_SENTENCE,
        quote=_ELZINGA_OIL_QUOTE,
        note=_ROBOT_PAPERS_NOTE,
    ),
    FlyValue(
        name="elzinga_2012_robot_oil_kinematic_viscosity",
        quantity="fluid_kinematic_viscosity",
        value=115,
        unit="cSt",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="elzinga_2012_paper",
        file=_ELZINGA_FILE,
        locator=_ELZINGA_OIL_SENTENCE,
        quote=_ELZINGA_OIL_QUOTE,
        note=_ROBOT_PAPERS_NOTE,
    ),
    FlyValue(
        name="elzinga_2012_robot_flapping_frequency",
        quantity="robot_flapping_frequency",
        value=0.167,
        unit="Hz",
        convention="cycles per second",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="elzinga_2012_paper",
        file=_ELZINGA_FILE,
        locator=_ELZINGA_RE_SENTENCE,
        quote=_ELZINGA_RE_QUOTE,
        note=_ROBOT_PAPERS_NOTE,
    ),
    FlyValue(
        name="elzinga_2012_robot_reynolds_number",
        quantity="reynolds_number_mean_tip_speed_mean_chord",
        value=100,
        unit="",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="elzinga_2012_paper",
        file=_ELZINGA_FILE,
        locator=_ELZINGA_RE_SENTENCE,
        quote=_ELZINGA_RE_QUOTE,
        note=(
            "Defined by equation 2.3 (page 3); elzinga_2012_reynolds_number_definition says "
            "which amplitude it uses. " + _ROBOT_PAPERS_NOTE
        ),
    ),
    FlyValue(
        name="elzinga_2012_robot_stroke_amplitude",
        quantity="stroke_amplitude",
        value=140,
        unit="°",
        convention="peak-to-peak",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="elzinga_2012_paper",
        file=_ELZINGA_FILE,
        locator=(
            "page 4, left column, section 2.2 Kinematics, sentence beginning 'Similarly, a value of'"
        ),
        quote=(
            "Similarly, a value of φ0 = 70° was used to give a peak-to-peak stroke amplitude of 140°"
        ),
        note=_ROBOT_PAPERS_NOTE,
    ),
    # Melis 2024: supplement and robofly code.
    FlyValue(
        name="melis_wingbeat_count",
        quantity="wingbeat_count",
        value=72219,
        unit="",
        subject="dataset",
        species="D. melanogaster",
        condition="dataset description",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=(
            "page 7, section Convolutional neural network predicting wing motion from muscle "
            "activity, sentence beginning 'After removing all outliers'"
        ),
        quote="After removing all outliers, the final dataset consisted of 72,219 wingbeats.",
        note=(
            "Tethered flies. The same paragraph splits it into validation and training sets; "
            "the reporting summary (page 2) prints the same count."
        ),
    ),
    FlyValue(
        name="melis_legendre_coefficients_per_wingbeat",
        quantity="legendre_coefficient_count",
        value=80,
        unit="",
        subject="dataset",
        species="D. melanogaster",
        condition="dataset description",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=(
            "page 6, section Encoding wing motion with Legendre polynomials, last paragraph, "
            "last sentence"
        ),
        quote=(
            "Thus, a we used a total of 80 Legendre coefficients to accurately describes the "
            "motion of a single wing during each wingbeat."
        ),
        note=(
            "For all four angles of one wing in one wingbeat; the preceding sentences split "
            "it by angle. Only the left wing was used (page 7). 'a we' and 'describes' are as "
            "printed."
        ),
    ),
    FlyValue(
        name="melis_robot_run_count",
        quantity="robot_run_count",
        value=84,
        unit="",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=(
            "page 12, section Dynamically-scaled flapping wing experiments, sentence "
            "beginning 'The workflow to obtain the control forces'"
        ),
        quote=(
            "The workflow to obtain the control forces and torques of muscle activity "
            "consisted of measuring the force and torque traces of 84 wing kinematic patterns "
            "on the robot"
        ),
        note=(
            "Counted as patterns: seven per steering muscle (same paragraph), each repeated "
            "for several wingbeats (page 10). The preprint's twelve patterns (page 5) are the "
            "maximum-activity pattern of each muscle, one of the seven, so the counts agree."
        ),
    ),
    FlyValue(
        name="melis_robot_wing_length_supplement",
        quantity="wing_length_definition_not_stated",
        value=310,
        unit="mm",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        conflict_group="melis_robot_wing_length",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=_MELIS_SCALING + ", the RoboFly parameters in parentheses",
        quote="the RoboFly parameters (Rrobo = 310mm, νrobo = 115 · 10⁻⁶m²s⁻¹ at 22°C)",
        note=(
            "R_robo is defined after eq. 10 only as 'the wing length of the robot'. Page 9 "
            "prints 'The robot had the wingtip radius of 31 cm', the same length in another "
            "unit."
        ),
    ),
    FlyValue(
        name="melis_robot_wing_length_code",
        quantity="wing_length_definition_not_stated",
        value=250.0,
        unit="mm",
        unit_basis="documented elsewhere",
        unit_source_id="melis_2024_paper",
        unit_locator=(
            _MELIS_SCALING + ", the robot wing length Rrobo in the RoboFly parameters"
        ),
        unit_quote="Rrobo = 310mm",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        conflict_group="melis_robot_wing_length",
        source_id="melis_2024_robofly_code",
        file="melis_etal_robofly/robofly_analysis.py",
        unit_file="41586_2024_7293_MOESM1_ESM.pdf",
        locator="melis_etal_robofly/robofly_analysis.py:25",
        quote="self.R_robo = 250.0",
        effective="in effect",
        note=(
            "The code prints no unit; the supplement prints the same symbol in mm. The code's "
            "other constants are consistent with mm (self.g = 9800.0, line 19). The value "
            "differs from the supplement's 310 mm."
        ),
    ),
    FlyValue(
        name="melis_reference_frequency_supplement",
        quantity="wingbeat_frequency",
        value=200,
        unit="Hz",
        convention="cycles per second",
        subject="robot",
        species="D. melanogaster",
        condition="assumption",
        side="animal",
        conflict_group="melis_reference_frequency",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=_MELIS_SCALING + ", the typical fly values in parentheses",
        quote="nfly = 200Hz) and the RoboFly parameters",
        note=(
            "n_fly is defined after eq. 10 as the fly's wingbeat frequency; a typical fly's "
            "value."
        ),
    ),
    FlyValue(
        name="melis_reference_frequency_code",
        quantity="wingbeat_frequency",
        value=180.0,
        unit="Hz",
        unit_basis="documented elsewhere",
        unit_source_id="melis_2024_paper",
        unit_locator=(
            _MELIS_SCALING
            + ", the fly wingbeat frequency nfly in the typical fly values"
        ),
        unit_quote="nfly = 200Hz",
        convention="cycles per second",
        subject="robot",
        species="D. melanogaster",
        condition="assumption",
        side="animal",
        conflict_group="melis_reference_frequency",
        source_id="melis_2024_robofly_code",
        file="melis_etal_robofly/robofly_analysis.py",
        unit_file="41586_2024_7293_MOESM1_ESM.pdf",
        locator="melis_etal_robofly/robofly_analysis.py:26",
        quote="self.n_fly = 180.0",
        effective="in effect",
        note=(
            "Used in the robot frequency at line 27. The code prints no unit; the supplement "
            "prints the same symbol in Hz with 200. Line 20 sets a separate self.f = 200.0."
        ),
    ),
    FlyValue(
        name="melis_robot_flapping_frequency_supplement",
        quantity="robot_flapping_frequency",
        value=0.11,
        unit="Hz",
        convention="cycles per second",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=_MELIS_SCALING + ", end of the sentence",
        quote="the required flapping frequency for the robot is 0.11Hz",
        note="The output of eq. 11; the supplement does not print the frequency actually run.",
    ),
    FlyValue(
        name="melis_robot_oil_viscosity_supplement",
        quantity="fluid_kinematic_viscosity",
        value=0.000115,
        unit="m²s⁻¹",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=_MELIS_SCALING + ", the RoboFly parameters in parentheses",
        quote="νrobo = 115 · 10⁻⁶m²s⁻¹ at 22°C",
        note=(
            "nu_robo is defined after eq. 10 as the kinematic viscosity of the mineral oil. "
            "Page 9 prints the same value."
        ),
    ),
    FlyValue(
        name="melis_robot_oil_viscosity_code",
        quantity="fluid_kinematic_viscosity",
        value=115,
        unit="cSt",
        unit_basis="documented elsewhere",
        unit_source_id="melis_2024_paper",
        unit_locator=(
            _MELIS_SCALING + ", the unit of the oil viscosity νrobo after its mantissa"
        ),
        unit_quote="νrobo = 115 · 10⁻⁶m²s⁻¹ at 22°C",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="melis_2024_robofly_code",
        file="melis_etal_robofly/robofly_analysis.py",
        unit_file="41586_2024_7293_MOESM1_ESM.pdf",
        locator="melis_etal_robofly/robofly_analysis.py:27",
        quote="self.n_robo = self.n_fly*(self.R_fly**2/self.R_robo**2)*(115/15.5)",
        effective="in effect",
        note=(
            "The numerator of the viscosity ratio robot/air in the Reynolds matching. The "
            "code prints no unit; the supplement prints the same 115 as 115 · 10⁻⁶ m²s⁻¹."
        ),
    ),
    FlyValue(
        name="melis_robot_oil_density",
        quantity="fluid_density",
        value=880,
        unit="kgm⁻³",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator="page 10, sentence after eq. (12) beginning 'with relevant density values of'",
        quote="ρrobo = 880kgm⁻³",
        note="Enters the force and torque scaling (eqs. 12, 13). Page 9 prints the same value.",
    ),
    FlyValue(
        name="melis_animal_wing_length",
        quantity="wing_length_definition_not_stated",
        value=2.7,
        unit="mm",
        subject="robot",
        species="D. melanogaster",
        condition="assumption",
        side="animal",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=_MELIS_SCALING + ", the typical fly values in parentheses",
        quote="By entering the values for a typical fly (Rfly = 2.7mm,",
        note=(
            "R_fly is defined after eq. 10 only as the fly's wing length. The code's line 24 "
            "sets the same 2.7 (self.R_fly = 2.7)."
        ),
    ),
    FlyValue(
        name="melis_animal_air_density",
        quantity="fluid_density",
        value=1.18,
        unit="kgm⁻³",
        subject="robot",
        species="D. melanogaster",
        condition="assumption",
        side="animal",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator="page 10, sentence after eq. (12) beginning 'with relevant density values of'",
        quote="ρair = 1.18kgm⁻³",
        note="Enters the force and torque scaling (eqs. 12, 13), not the Reynolds matching.",
    ),
    FlyValue(
        name="melis_animal_air_kinematic_viscosity",
        quantity="fluid_kinematic_viscosity",
        value=1.57e-05,
        unit="m²s⁻¹",
        subject="robot",
        species="D. melanogaster",
        condition="assumption",
        side="animal",
        conflict_group="melis_air_kinematic_viscosity",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=_MELIS_SCALING + ", the typical fly values in parentheses",
        quote="νair = 15.7 · 10⁻⁶m²s⁻¹ at 25°C",
        note="nu_air is defined after eq. 10 as the kinematic viscosity of air.",
    ),
    FlyValue(
        name="melis_animal_air_kinematic_viscosity_code",
        quantity="fluid_kinematic_viscosity",
        value=15.5,
        unit="cSt",
        unit_basis="documented elsewhere",
        unit_source_id="melis_2024_paper",
        unit_locator=(
            _MELIS_SCALING + ", the unit of the air viscosity νair after its mantissa"
        ),
        unit_quote="νair = 15.7 · 10⁻⁶m²s⁻¹ at 25°C",
        subject="robot",
        species="D. melanogaster",
        condition="assumption",
        side="animal",
        conflict_group="melis_air_kinematic_viscosity",
        source_id="melis_2024_robofly_code",
        file="melis_etal_robofly/robofly_analysis.py",
        unit_file="41586_2024_7293_MOESM1_ESM.pdf",
        locator="melis_etal_robofly/robofly_analysis.py:27",
        quote="self.n_robo = self.n_fly*(self.R_fly**2/self.R_robo**2)*(115/15.5)",
        effective="in effect",
        note=(
            "The denominator of the viscosity ratio robot/air in the Reynolds matching. The "
            "code prints no unit; the supplement prints this symbol as 15.7 · 10⁻⁶ m²s⁻¹, a "
            "different value."
        ),
    ),
    FlyValue(
        name="melis_reynolds_number",
        quantity="reynolds_number_definition_not_stated",
        value=None,
        unit="",
        subject="robot",
        species="D. melanogaster",
        condition="robot experiment",
        side="robot",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        locator=(
            "page 9, last paragraph, sentence beginning 'Dynamic scaling was ensured', and "
            "eq. (10)"
        ),
        note=(
            "No Reynolds number is printed. Eq. 10 matches frequency times wing length "
            "squared over kinematic viscosity between fly and robot; the supplement states no "
            "other definition."
        ),
    ),
    # vnl-playground: the options in effect for the imitation task.
    FlyValue(
        name="vnl_fly_model_timestep_code",
        quantity="physics_timestep",
        value=0.0001,
        unit="s",
        **_MUJOCO_SECONDS,
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vnl_playground_model",
        file="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml",
        locator="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml:4",
        quote=_VNL_OPTION_LINE,
        effective="overridden",
        override_locator="vnl_playground/tasks/fruitfly/base.py:148",
        note=(
            _VNL_OPTION
            + " After compiling, base.py:148 replaces the time step with the "
            "task's sim_dt (entry vnl_fly_imitation_sim_dt_code)."
        ),
    ),
    FlyValue(
        name="vnl_fly_imitation_sim_dt_code",
        quantity="simulation_timestep",
        value=0.0002,
        unit="s",
        **_MUJOCO_SECONDS,
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vnl_playground_model",
        file="vnl_playground/tasks/fruitfly/imitation.py",
        locator="vnl_playground/tasks/fruitfly/imitation.py:39",
        quote="sim_dt=0.0002,  # 5000 Hz physics",
        effective="in effect",
        note=(
            "Set as the model's option time step at base.py:148. No configuration file in the "
            "repository overrides it; a caller could pass config_overrides at run time."
        ),
    ),
    FlyValue(
        name="vnl_gravity_code",
        quantity="gravitational_acceleration",
        value=-981,
        unit="cm/s^2",
        **_CGS,
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vnl_playground_model",
        file="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml",
        locator="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml:4",
        quote=_VNL_OPTION_LINE,
        effective="in effect",
        element=3,
        list_start=1,
        of_length=3,
        note=(
            _VNL_OPTION
            + _VNL_CGS
            + " maintain_velocity.py:4 also prints 'gravity=981 cm/s²'."
        ),
    ),
    FlyValue(
        name="vnl_air_density_code",
        quantity="fluid_density",
        value=0.00128,
        unit="g/cm^3",
        **_CGS,
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vnl_playground_model",
        file="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml",
        locator="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml:4",
        quote=_VNL_OPTION_LINE,
        effective="in effect",
        note=_VNL_OPTION + _VNL_CGS,
    ),
    FlyValue(
        name="vnl_air_viscosity_code",
        quantity="fluid_dynamic_viscosity",
        value=0.000185,
        unit="g/(cm s)",
        **_CGS,
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vnl_playground_model",
        file="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml",
        locator="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml:4",
        quote=_VNL_OPTION_LINE,
        effective="in effect",
        note=(
            _VNL_OPTION
            + " Entered as dynamic viscosity: MuJoCo uses it in Stokes drag "
            "(doc/computation/fluid.rst:71), which takes a dynamic viscosity, though "
            "doc/computation/fluid.rst:169 calls it kinematic and doc/XMLreference.rst:366 "
            "says only 'Viscosity of the medium.'" + _VNL_CGS
        ),
    ),
    FlyValue(
        name="vnl_wing_inertial_mass_code",
        quantity="wing_inertial_mass",
        value=8e-06,
        unit="g",
        **_CGS,
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vnl_playground_model",
        file="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml",
        locator="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml:73",
        quote='<geom type="box" rgba="0 0 0 0" mass="8e-06"/>',
        effective="default only",
        note=(
            "Set in the default class wing-inertial (line 72). The wing inertial geoms (lines "
            "395, 406) use the class and do not set mass, so each wing takes this value."
            + _VNL_CGS
        ),
    ),
    FlyValue(
        name="vnl_wing_fluidshape_code",
        quantity="fluid_shape_selector",
        value=None,
        unit="",
        subject="model",
        species="D. melanogaster",
        condition="simulation setting",
        source_id="vnl_playground_model",
        file="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml",
        locator="vnl_playground/tasks/fruitfly/xmls/fruitfly_fast.xml:76",
        quote='<geom type="ellipsoid" group="3" mass="0"/>',
        effective="default only",
        note=(
            "The model as cloned does not set it: fluidshape appears nowhere in the fly file "
            "and no code in the repository sets it. MuJoCo's default is none (mujoco_code "
            "doc/XMLreference.rst:2888), so the ellipsoid fluid model is off for the wings."
        ),
    ),
    *(_wing_fluid_size("vnl", a, i, n) for a, i, n in _AXES),
)
SOURCED: dict[str, FlyValue] = by_name(_SOURCED)
FIELD_UNITS: dict[str, FieldUnit] = {}
SPECIES_OPTIONS = (
    "D. melanogaster",
    "D. hydei",
    "Drosophila, species not named",
    "fruit fly, genus not named",
    "another species",
    NOT_STATED,
)
# The same question is asked of the Melis supplement and of its code, so the two can be compared.
_SCALING_OPTIONS = (
    "Reynolds matching from the fly's wing length, wingbeat frequency and air viscosity and "
    "the robot's wing length and oil viscosity",
    "Reynolds matching from each recorded fly's own wing length and frequency",
    "a robot frequency chosen without reference to fly values",
    NOT_STATED,
)

_RE_AMPLITUDE_OPTIONS = (
    "the peak-to-peak stroke amplitude",
    "the half stroke amplitude",
    NOT_STATED,
)
_STATEMENTS = (
    DocumentStatement(
        name="elzinga_2012_reynolds_number_definition",
        source_id="elzinga_2012_paper",
        file=_ELZINGA_FILE,
        question=(
            "Which stroke amplitude does the paper's Reynolds number, equation 2.3, use?"
        ),
        options=_RE_AMPLITUDE_OPTIONS,
        reading="the peak-to-peak stroke amplitude",
        locator=(
            "page 4, left column, sentence beginning 'where R is the wing length', after "
            "equation 2.5"
        ),
        quote=(
            "where R is the wing length, Φ is the (peak-to-peak) stroke amplitude, f is the "
            "flapping frequency, c̄ is the mean wing chord, v is the kinematic viscosity"
        ),
        note="Equation 2.3 (page 3) is Re = 2RΦfc̄/v.",
    ),
    DocumentStatement(
        name="dickson_2010_reynolds_number_definition",
        source_id="dickson_2010_paper",
        file="Dickson2010p11194J_Exp_Biol.pdf",
        question=(
            "Which stroke amplitude does the paper's Reynolds number, equation 11, use?"
        ),
        options=_RE_AMPLITUDE_OPTIONS,
        reading="the peak-to-peak stroke amplitude",
        locator=(
            "page 4, left column, section Measurements of stroke-averaged yaw torque, sentence "
            "beginning 'where R is the wing length', after equation 12"
        ),
        quote=(
            "where R is the wing length, Φ is the (peak-to-peak) stroke amplitude, f is the "
            "flapping frequency"
        ),
        note="Equation 11 (the same page) is Re = 2RΦfc̄/ν.",
    ),
    DocumentStatement(
        name="muijres_2014_s1_species",
        source_id="muijres_2014_paper",
        file="Muijres_SM.pdf",
        question="Which species are the flies whose flights Database S1 holds?",
        options=SPECIES_OPTIONS,
        reading="D. hydei",
        locator="page 2, section Materials and Methods, Experimental Animals",
        quote=(
            "Experiments were performed on 1-5 day old Drosophila hydei (males and "
            "females), from a laboratory stock"
        ),
    ),
    DocumentStatement(
        name="melis_2024_caltechdata_species",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM2_ESM.pdf",
        question="Which species does the data of this deposit come from?",
        options=SPECIES_OPTIONS,
        reading="D. melanogaster",
        locator="page 4, section Animals and other research organisms, row Laboratory animals",
        quote=(
            "Genetically modified strains of 2-day-old female fruit flies, "
            "Drosophila melanogaster."
        ),
        note=(
            "Read from the Nature reporting summary, which is a printed image with no "
            "text layer, so the quote is read from the page image. The deposit's README "
            "names no species, and the supplementary information names only "
            "Drosophila, with D. hydei only for earlier published free-flight footage. "
            "The preprint's Methods give the genotypes of the imaged flies "
            "(w[1118]; R22H05-Gal4 crossed with 20XUAS-IVS-GCaMP7f), which agree. The "
            "reporting summary gives 2-day-old flies; the "
            "preprint gives 3-day-old flies."
        ),
    ),
    DocumentStatement(
        name="flybody_2025_figshare_species",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        question=(
            "Which species are the flies whose flights the flight-imitation data "
            "come from?"
        ),
        options=SPECIES_OPTIONS,
        reading="D. hydei",
        locator="page 6, section Flight, first paragraph",
        quote=(
            "using imitation learning on high-speed videography data of freely flying "
            "Drosophila hydei performing spontaneous saccades"
        ),
    ),
    DocumentStatement(
        name="van_veen_2019_species",
        source_id="van_veen_2019_paper",
        file="rsif.2019.0118.pdf",
        question="Which species is the fruit fly wing of the simulated wing set?",
        options=SPECIES_OPTIONS,
        reading="D. hydei",
        locator="page 3, section 2.1 Wing morphology",
        quote=(
            "we tested both the wing geometry of a fruit fly Drosophila hydei [8] and "
            "a malaria mosquito Anopheles coluzzii"
        ),
        note=(
            "The data are simulations of model wings, not recordings of animals. The "
            "same page, section 2.2 Kinematic design, sets the simulated stroke and "
            "pitch rates to span those of a fruit fly Drosophila hydei [15]. The "
            "supplementary methods (van_veen_2019) say only 'fruit fly'."
        ),
    ),
    DocumentStatement(
        name="whitehead_2022_species",
        source_id="whitehead_2022",
        file="WhiteheadEtAl_2022.zip",
        member="WhiteheadEtAl_2022_readme.txt",
        question="Which species does the data of this deposit come from?",
        options=SPECIES_OPTIONS,
        reading="Drosophila, species not named",
        locator="line 11",
        quote=(
            'Data for "Neuromuscular embodiment of feedback control elements in '
            'Drosophila flight"'
        ),
    ),
    DocumentStatement(
        name="maya_2023_species",
        source_id="maya_2023",
        file="jeb245853_article_and_supplement.pdf",
        question="Which species are the flies whose flights were recorded?",
        options=SPECIES_OPTIONS,
        reading="D. melanogaster",
        locator=(
            "page 2, section Materials and Methods, Experimental setup and camera "
            "configuration analysis, first sentence"
        ),
        quote=(
            "Fruit flies (Drosophila melanogaster Meigen 1831) were placed in a "
            "transparent chamber"
        ),
    ),
    DocumentStatement(
        name="flybody_clips_muijres_mapping",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        question="Does the paper say which recorded sequence each flight trajectory comes from?",
        options=(
            "each trajectory is matched to a named sequence or file",
            "only the source studies are named, not the sequence of each trajectory",
            "not stated",
        ),
        reading="only the source studies are named, not the sequence of each trajectory",
        locator="page 11, Methods, paragraph Reference flight data, fourth sentence",
        quote=(
            "We started with 44 trajectories of spontaneous turns (saccades)6 and 92 "
            "trajectories of evasion manoeuvres5 in response to visual looming stimuli."
        ),
    ),
    DocumentStatement(
        name="flybody_wpg_pattern_source",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        question=(
            "What does the paper say the baseline wing pattern of the wing-beat pattern "
            "generator follows?"
        ),
        options=(
            "a recorded wing pattern of hovering D. melanogaster",
            "a recorded wing pattern of D. hydei",
            "a synthetic or fitted pattern",
            "not stated",
        ),
        reading="a recorded wing pattern of hovering D. melanogaster",
        locator="page 11, Methods, paragraph WPG, first paragraph",
        quote=(
            "The baseline trajectory closely follows a previously recorded wing pattern of a "
            "hovering D. melanogaster13."
        ),
    ),
    DocumentStatement(
        name="flybody_clip_contents",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        question=(
            "What does the Methods paragraph on the reference flight data say each trajectory "
            "contains?"
        ),
        options=(
            "body position and orientation only",
            "body position, orientation and wing angles",
            "wing angles only",
            "not stated",
        ),
        reading="body position and orientation only",
        locator="page 11, Methods, paragraph Reference flight data, second sentence",
        quote=(
            "The trajectories contain a fly's Cartesian CoM position and body orientation "
            "represented as a quaternion."
        ),
        note=(
            "The Results (page 6, section Flight) say instead that the datasets 'captured the "
            "CoM and wing kinematics'; the committed inventory of flybody_2025_figshare "
            "settles what the files hold."
        ),
    ),
    DocumentStatement(
        name="flybody_clip_position_unit",
        source_id="flybody_code",
        file="flybody/fruitfly/fruitfly.py",
        question=(
            "What unit of length does the comment on the body's weight give the walker model?"
        ),
        options=("centimetres", "millimetres", "metres", "not stated"),
        reading="centimetres",
        locator="flybody/fruitfly/fruitfly.py:393",
        quote="# Save the weight of the body (in Dyne i.e. gram*cm/s^2).",
        note=(
            "No line states the clips' unit itself; it follows from the model's. The flight "
            "task sets the walker at a clip's com_qpos with no scale factor: "
            "flybody/tasks/trajectory_loaders.py:98 reads it and line 139 only moves its x and "
            "y start to zero; flybody/tasks/flight_imitation.py:92 turns it into the root "
            "position with com2root, whose offset is in model units, and line 131 passes that "
            "to set_pose. The gate check flybody_evasion_match tests the unit on the data."
        ),
    ),
    DocumentStatement(
        name="muijres_2014_s1_force_scaling",
        source_id="muijres_2014_paper",
        file="science.1248955.pdf",
        question=(
            "How are the forces and torques measured on the dynamically scaled robotic fly "
            "expressed?"
        ),
        options=(
            (
                "normalized by fly weight (forces, F/mg) and by fly weight times mean wing "
                "length (torques, T/mgl)"
            ),
            "converted with stated dynamic-scaling factors but left dimensional",
            "as dimensionless aerodynamic coefficients",
            "raw robot forces and torques",
            "not stated",
        ),
        reading=(
            "normalized by fly weight (forces, F/mg) and by fly weight times mean wing length "
            "(torques, T/mgl)"
        ),
        locator="page 4, Fig. 4 legend, panels (G to I)",
        quote=(
            "(G to I) Time series of normalized forces F/mg and torques T/mgl (where l is "
            "mean wing length), measured using dynamically scaled robotic fly"
        ),
        note=(
            "The supplement (page 15) says the Database S1 robot forces and torques 'were "
            "converted to fly scales (using dynamic scaling) and normalized'. Neither "
            "document prints m, l or the scaling factors."
        ),
    ),
    DocumentStatement(
        name="muijres_2014_s1_force_reference_point",
        source_id="muijres_2014_paper",
        file="Muijres_SM.pdf",
        question=(
            "About which point or axes are the robotic-fly forces and torques in Database S1 "
            "reported?"
        ),
        options=(
            "about the wing hinge (wing joint)",
            "about the body centre of mass, with that point stated",
            "about the three body axes, with the origin of those axes not stated",
            "about a stated point on the robot (e.g. the force-sensor centre)",
            "not stated",
        ),
        reading="about the three body axes, with the origin of those axes not stated",
        locator=(
            "page 15, Database S1 paragraph, sentence beginning 'The robotic fly data "
            "consisted of'"
        ),
        quote=(
            "forces and torques about the three body axes (as defined in Fig. 1C), for all "
            "data reported in Fig. 6"
        ),
        note=(
            "The article's Fig. 1 legend (page 2) defines the axes only through the body "
            "velocity and angular-velocity vectors; neither document states an origin."
        ),
    ),
    DocumentStatement(
        name="muijres_2014_s1_inertial_and_gravity_subtraction",
        source_id="muijres_2014_paper",
        file="science.1248955.pdf",
        question=(
            "Were the inertial and gravitational forces of the robot wing subtracted from the "
            "measured robot forces, and how?"
        ),
        options=(
            (
                "yes, subtracted using a measured run in air or without fluid or with a dummy "
                "wing"
            ),
            "yes, subtracted using a computed inertial and gravitational model",
            "no, the forces include wing inertia and gravity",
            "not stated",
        ),
        reading="not stated",
        locator=(
            "the article (pages 4 and 5, the robot passages) and the supplement, searched for "
            "inertia, gravity, subtraction, tare, offset and baseline"
        ),
        note="Robot methods are deferred to refs 25 and 29.",
    ),
    DocumentStatement(
        name="muijres_2014_s1_filtering_and_averaging",
        source_id="muijres_2014_paper",
        file="Muijres_SM.pdf",
        question=(
            "What filtering was applied to the robotic-fly force time series provided in "
            "Database S1?"
        ),
        options=(
            (
                "both unfiltered and Butterworth-filtered time series are provided, with filter "
                "order and cutoff not stated"
            ),
            "Butterworth-filtered only, with order and cutoff stated",
            "only stroke-averaged values are provided",
            "unfiltered only",
            "not stated",
        ),
        reading=(
            "both unfiltered and Butterworth-filtered time series are provided, with filter order "
            "and cutoff not stated"
        ),
        locator="page 15, Database S1 paragraph, last sentence",
        quote=(
            "The measured forces and torques were converted to fly scales (using dynamic "
            "scaling) and normalized; both the unfiltered and Butterworth filtered data are "
            "provided."
        ),
        note=(
            "The article states stroke averaging for its reported results (Fig. 4 legend, "
            "page 4; page 5), not for Database S1, and gives no number of averaged wingbeats."
        ),
    ),
    DocumentStatement(
        name="muijres_2014_s1_angle_definitions",
        source_id="muijres_2014_paper",
        file="Muijres_SM.pdf",
        question="How are the wing kinematic angles (stroke, deviation, rotation) defined?",
        options=(
            (
                "relative to a stroke plane through the two wing hinges set at a stated fixed "
                "angle to the longitudinal body axis (axis details in a figure)"
            ),
            "relative to the body reference frame without a stroke plane",
            "relative to the laboratory horizontal",
            "as Euler angles in a stated rotation order",
            "not stated",
        ),
        reading=(
            "relative to a stroke plane through the two wing hinges set at a stated fixed "
            "angle to the longitudinal body axis (axis details in a figure)"
        ),
        locator="page 3, Analysis of response dynamics, last paragraph, last sentence",
        quote=(
            "All kinematics angles were defined relative to the plane through the two wing "
            "hinges and set at an angle of 47.5° relative to the longitudinal body axis of "
            "the animal."
        ),
        note=(
            "The article's Fig. 1 legend (page 2) only names the angles; sign conventions and "
            "zero positions are in the drawing, not in text."
        ),
    ),
    DocumentStatement(
        name="muijres_2014_robot_planform_definition",
        source_id="muijres_2014_paper",
        file="science.1248955.pdf",
        question=(
            "How is the robot wing's outline (planform) defined, and does the source say "
            "where the outline data is?"
        ),
        options=(
            "a scaled outline of a D. hydei wing, with the outline data location stated",
            "a scaled outline of a D. hydei wing, with no outline data location stated",
            "a generic or idealized wing shape",
            (
                "the robot wing is not described, and the robot is referred to earlier work by "
                "citation only"
            ),
            "not stated",
        ),
        reading=(
            "the robot wing is not described, and the robot is referred to earlier work by "
            "citation only"
        ),
        locator=(
            "page 4, right column, paragraph beginning 'To determine which parameters of wing "
            "motion', sentence ending 'we played them through a dynamically scaled robot (25, "
            "29)'"
        ),
        quote=(
            "To estimate the aerodynamic forces and moments generated by these different "
            "patterns of wing motion, we played them through a dynamically scaled robot (25, "
            "29)."
        ),
        note=(
            "Refs 25 (Elzinga, Dickson and Dickinson 2012) and 29 (Dickson et al. 2010) must "
            "be read to learn the robot wing's outline."
        ),
    ),
    DocumentStatement(
        name="melis_2024_supplement_robot_scaling",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        question="What sets the robot's flapping frequency, and from which values?",
        options=_SCALING_OPTIONS,
        reading=_SCALING_OPTIONS[0],
        locator=(
            "page 10, paragraph after eq. (11), sentence beginning 'By entering the values "
            "for a typical fly'"
        ),
        quote=(
            "By entering the values for a typical fly (Rfly = 2.7mm, νair = 15.7 · 10⁻⁶m²s⁻¹ "
            "at 25°C, nfly = 200Hz) and the RoboFly parameters (Rrobo = 310mm, νrobo = 115 · "
            "10⁻⁶m²s⁻¹ at 22°C)"
        ),
        note=(
            "Eq. 10 matches n R² / ν between fly and robot; eq. 11 solves it for the robot "
            "frequency. The densities enter only the force and torque scaling (eqs. 12, 13)."
        ),
    ),
    DocumentStatement(
        name="melis_2024_code_robot_scaling",
        source_id="melis_2024_robofly_code",
        file="melis_etal_robofly/robofly_analysis.py",
        question="What sets the robot's flapping frequency, and from which values?",
        options=_SCALING_OPTIONS,
        reading=_SCALING_OPTIONS[0],
        locator="melis_etal_robofly/robofly_analysis.py:27",
        quote="self.n_robo = self.n_fly*(self.R_fly**2/self.R_robo**2)*(115/15.5)",
        note=(
            "The constants are set on lines 24 to 26 (self.R_fly, self.R_robo, self.n_fly); "
            "the viscosities appear only as the ratio on this line."
        ),
    ),
    DocumentStatement(
        name="melis_robot_planform_definition",
        source_id="melis_2024_paper",
        file="41586_2024_7293_MOESM1_ESM.pdf",
        question="How does the source define the outline (planform) of the robot wing?",
        options=(
            "a fly wing outline scaled up to the robot's size",
            "a generic geometric shape not taken from a fly wing",
            "not stated",
        ),
        reading="not stated",
        locator=(
            "page 9, section Dynamically-scaled flapping wing experiments, searched for the "
            "wing outline"
        ),
        note=(
            "The supplement describes four acrylic panels joined by three hinge lines. The "
            "preprint (melis_2024_preprint, page 5) says the hinge lines approximate veins L3, "
            "L4 and L5; it does not say where the outline comes from either."
        ),
    ),
    DocumentStatement(
        name="flybody_reference_wing_angles_use",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        question=(
            "What does the paper say the reference flight data's wing angles were used "
            "for?"
        ),
        options=(
            "only for evaluation, not for training",
            "as a training target",
            "both for training and for evaluation",
            NOT_STATED,
        ),
        reading="only for evaluation, not for training",
        locator=(
            "page 6, right column, paragraph beginning 'Our flight controller design "
            "was inspired', sentence beginning 'Training aimed to match'"
        ),
        quote=(
            "Training aimed to match the model's CoM trajectory and orientation to "
            "reference flight data; however, reference wing angles were used only for "
            "evaluation, not for training."
        ),
    ),
    DocumentStatement(
        name="flybody_wing_trajectory_comparison",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        question=(
            "How does the paper compare the model fly's wing trajectories with those "
            "of real flies?"
        ),
        options=(
            "qualitatively, without a direct quantitative comparison",
            "with a direct quantitative comparison",
            "it does not compare them",
            NOT_STATED,
        ),
        reading="qualitatively, without a direct quantitative comparison",
        locator=(
            "page 7, left column, paragraph beginning 'The model fly was trained to "
            "match the target CoM trajectories'"
        ),
        quote="we did not attempt a direct quantitative comparison.",
        note=(
            "The paragraph's third sentence says the model matched the CoM "
            "trajectories using qualitatively similar wing trajectories. The paragraph "
            "cites Fig. 2e and gives the reason: the two species' baseline wing-beat "
            "frequencies differ (218 Hz D. melanogaster, 192 Hz D. hydei)."
        ),
    ),
    DocumentStatement(
        name="muijres_2015_species",
        source_id="muijres_2015_paper",
        file="864.full.pdf",
        question="Which fly species were filmed in the experiments?",
        options=(
            "D. hydei",
            "D. melanogaster",
            "both D. hydei and D. melanogaster",
            NOT_STATED,
        ),
        reading="D. hydei",
        locator=(
            "page 9, Materials and Methods, Animals and experimental setup, first "
            "paragraph"
        ),
        quote=(
            "D. hydei, from a laboratory stock reared on a 14 h:10 h light:dark cycle."
        ),
    ),
    DocumentStatement(
        name="muijres_2015_methods_as_muijres_2014",
        source_id="muijres_2015_paper",
        file="864.full.pdf",
        question=(
            "How does the article relate its methods to those of Muijres et al. 2014 "
            "(the looming-evasion study)?"
        ),
        options=(
            "identical to those of that study",
            "modified from those of that study",
            "not related to that study",
            NOT_STATED,
        ),
        reading="identical to those of that study",
        locator=(
            "page 9, Materials and Methods, Animals and experimental setup, first "
            "paragraph, first sentence"
        ),
        quote=(
            "The methods used in this study were identical to those described in "
            "detail elsewhere (Muijres et al., 2014)"
        ),
    ),
    DocumentStatement(
        name="muijres_2015_data_deposit",
        source_id="muijres_2015_paper",
        file="864.full.pdf",
        question="Does the article name a public deposit of its flight data?",
        options=("a public deposit is named", NOT_STATED),
        reading=NOT_STATED,
        locator=(
            "pages 1 to 12, searched for a data availability statement or a named data "
            "deposit (the Acknowledgements, Competing interests, Funding and "
            "Supplementary material sections included)"
        ),
        note=(
            "The supplement (JEB114280.pdf) holds figures and the captions of six "
            "movies; the movies are separate files, not in hand. Neither the "
            "CaltechAUTHORS record nor the journal page lists a data file."
        ),
    ),
    DocumentStatement(
        name="dickson_2010_robot_wing_planform",
        source_id="dickson_2010_paper",
        file="Dickson2010p11194J_Exp_Biol.pdf",
        question=(
            "What is the outline (planform) of the robotic model's wings based on?"
        ),
        options=(
            "a D. melanogaster wing",
            "a D. hydei wing",
            "a generic geometric shape",
            NOT_STATED,
        ),
        reading="a D. melanogaster wing",
        locator=(
            "page 3, left column, paragraph beginning 'The wings were immersed in', "
            "sentence beginning 'The isometrically enlarged wings'"
        ),
        quote=(
            "The isometrically enlarged wings of the robotic model were based on the "
            "planform of a Drosophila melanogaster wing."
        ),
        note=(
            "muijres_2014_paper cites this paper (its reference 29) for its robot; the "
            "2014 flies are D. hydei."
        ),
    ),
    DocumentStatement(
        name="dickson_2010_robot_torque_sensor",
        source_id="dickson_2010_paper",
        file="Dickson2010p11194J_Exp_Biol.pdf",
        question="What does the robot's force or torque sensor measure?",
        options=(
            "the yaw torque only",
            "forces and torques about several axes",
            NOT_STATED,
        ),
        reading="the yaw torque only",
        locator=(
            "page 3, left column, paragraph beginning 'The wings were immersed in', "
            "sentence beginning 'A torque sensor'"
        ),
        quote=(
            "mounted on the base plate of the wing assembly measured the yaw torque "
            "produced by the rotating and flapping wings."
        ),
        note=(
            "So this set-up does not describe the force and torque sensor behind "
            "Database S1's three force and three torque components; the reference "
            "point and the inertial and gravity subtraction stay open."
        ),
    ),
    DocumentStatement(
        name="elzinga_2012_robot_torque_sensor",
        source_id="elzinga_2012_paper",
        file="PMC3367806.pdf",
        question="What does the robot's force or torque sensor measure?",
        options=(
            "the yaw torque only",
            "forces and torques about several axes",
            NOT_STATED,
        ),
        reading="the yaw torque only",
        locator=(
            "page 2, right column, section 2.1 Robotic fly apparatus, last sentence of "
            "the paragraph"
        ),
        quote=(
            "mounted axially between the shaft and base plate measured yaw torque in "
            "the body frame."
        ),
        note="muijres_2014_paper cites this paper (its reference 25) for its robot.",
    ),
    DocumentStatement(
        name="fmech_default_wing_kinematics_file",
        source_id="fmech_code",
        file="fmech/data/default_config.txt",
        question=(
            "Where does the default configuration take the baseline wing kinematics "
            "from?"
        ),
        options=(
            "a data file it names",
            "a formula or function that generates them",
            NOT_STATED,
        ),
        reading="a data file it names",
        locator="fmech/data/default_config.txt:45",
        quote="wing_kine_file = 'yan_1.txt'",
        note=(
            "The file is fmech/data/yan_1.txt, listed as package data in setup.py; "
            "fmech/sim_util.py reads its angles as degrees."
        ),
    ),
    DocumentStatement(
        name="fmech_wing_kinematics_origin",
        source_id="fmech_code",
        file="fmech/data/default_config.txt",
        question=(
            "Where does the repository say the wing kinematics in yan_1.txt were "
            "recorded (species and flight)?"
        ),
        options=(
            "hovering D. melanogaster",
            "free-flight saccades of D. melanogaster",
            "another recording",
            NOT_STATED,
        ),
        reading=NOT_STATED,
        locator=(
            "every file of the repository at the pinned commit, searched for where "
            "yan_1.txt was recorded"
        ),
        note=(
            "yan_1.txt is named only in setup.py and fmech/data/default_config.txt. "
            "fmech/sim_util.py reads its angles as degrees, converts them to radians "
            "and returns each row as the first, the third and the negated second "
            "column."
        ),
    ),
    DocumentStatement(
        name="dickson_2008_baseline_kinematics_source",
        source_id="dickson_2008_paper",
        file="Dickson2008p8677Aiaa_J.pdf",
        question=(
            "What does the paper say the baseline wing kinematics of its simulations "
            "are normally created from?"
        ),
        options=(
            "kinematics digitized from high-speed video of free-flying insects",
            "kinematics of tethered flight",
            "an artificial pattern",
            NOT_STATED,
        ),
        reading="kinematics digitized from high-speed video of free-flying insects",
        locator=(
            "page 8, left column, section 1. Baseline Wing Kinematics and Deformation "
            "Modes, first paragraph"
        ),
        quote=(
            "Normally, kinematics digitized from high-speed video sequences of free "
            "flying insects are used to create baseline wing kinematics for "
            "simulations [23]."
        ),
        note=(
            "Reference 23 is Fry, Sayaman and Dickinson 2003, Science 300, 495-498 "
            "(fry_2003_paper). Page 8 of the PDF is journal page 2157."
        ),
    ),
    DocumentStatement(
        name="fry_2003_recorded_flight",
        source_id="fry_2003_paper",
        file="science.1081944.pdf",
        question="What flight did the study film to record the wing kinematics?",
        options=(
            "free-flight saccades of D. melanogaster",
            "hovering flight of D. melanogaster",
            "tethered flight",
            NOT_STATED,
        ),
        reading="free-flight saccades of D. melanogaster",
        locator=(
            "page 2, middle column, paragraph beginning 'To study the aerodynamics of "
            "active flight maneuvers'"
        ),
        quote=(
            "we captured free-flight saccades of the fruit fly, Drosophila "
            "melanogaster, using infrared three-dimensional (3D) high-speed video"
        ),
        note=(
            "dickson_2008_paper cites this paper for baseline wing kinematics in "
            "general (dickson_2008_baseline_kinematics_source). For its hovering "
            "pattern, vaxenburg_2025_paper cites dickson_2008_paper and fry_2005_paper "
            "(flybody_wpg_results_citations), which filmed hovering and slow forward "
            "flight (fry_2005_recorded_flight). Which recording yan_1.txt holds is not "
            "stated (fmech_wing_kinematics_origin)."
        ),
    ),
    DocumentStatement(
        name="flybody_wpg_results_citations",
        source_id="vaxenburg_2025_paper",
        file="s41586-025-09029-4.pdf",
        question=(
            "How many references does the Results text cite for the hovering wing "
            "kinematics that the baseline wing-beat pattern is derived from?"
        ),
        options=("one reference", "more than one reference", NOT_STATED),
        reading="more than one reference",
        locator=(
            "page 6, right column, paragraph beginning 'Our flight controller design "
            "was inspired', sentence beginning 'The WPG produced a baseline'"
        ),
        quote=(
            "The WPG produced a baseline, mirror-symmetric wing-beat pattern (Methods) "
            "derived from hovering D. melanogaster wing kinematics13,43 (Fig. 2a)."
        ),
        note=(
            "Reference 13 is dickson_2008_paper and reference 43 is fry_2005_paper "
            "(The aerodynamics of hovering flight in Drosophila). The Methods cite "
            "reference 13 alone for the recorded pattern (flybody_wpg_pattern_source) "
            "and reference 43 for the wing-beat frequency."
        ),
    ),
    DocumentStatement(
        name="fry_2005_recorded_flight",
        source_id="fry_2005_paper",
        file="FRYjeb05.pdf",
        question="What flight did the study film to record the wing kinematics?",
        options=(
            "free-flight saccades of D. melanogaster",
            "hovering and slow forward free flight of D. melanogaster",
            "tethered flight only",
            NOT_STATED,
        ),
        reading="hovering and slow forward free flight of D. melanogaster",
        locator="page 1, Summary, first sentence",
        quote=(
            "we captured the continuous wing and body kinematics of free-flying fruit "
            "flies, Drosophila melanogaster, during hovering and slow forward flight."
        ),
    ),
)
STATEMENTS: dict[str, DocumentStatement] = by_name(_STATEMENTS)
# A printed total -> the entries that are its printed parts.
TOTALS: dict[str, tuple[str, ...]] = {
    "flybody_flight_clips_total": (
        "flybody_flight_clips_train",
        "flybody_flight_clips_test",
    ),
}
# A conflict group -> {"chosen": <member name>, "because": <finding id or entry name>}.
CONFLICT_RESOLUTIONS: dict[str, dict[str, str]] = {}


_READS: contextvars.ContextVar[dict[str, float] | None] = contextvars.ContextVar(
    "fly_registry_reads", default=None
)


@contextlib.contextmanager
def recording_reads() -> Iterator[dict[str, float]]:
    """Record, by name, every value ``value`` returns inside the block.

    A check's record holds the reads made while it runs, by any path: ``value`` itself,
    ``checks.registry_value`` or ``units.registry_cgs``.

    Yields:
        The reads, filled as they are made.
    """
    reads: dict[str, float] = {}
    token = _READS.set(reads)
    try:
        yield reads
    finally:
        _READS.reset(token)


def value(
    name: str,
    sourced: Mapping[str, FlyValue] | None = None,
    resolutions: Mapping[str, Mapping[str, str]] | None = None,
) -> float:
    """Return the value of a registry entry that may be used as a plain number.

    Args:
        name: The entry's name.
        sourced: The registry to read; ``SOURCED`` when omitted.
        resolutions: The conflict resolutions; ``CONFLICT_RESOLUTIONS`` when omitted.

    Raises:
        KeyError: For an unknown name.
        ValueError: When the value is ``None``, the qualifier is not ``=``, the entry is not the
            value in effect, or it belongs to a conflict group that is unresolved or resolved in
            favour of another member.
    """
    sourced = SOURCED if sourced is None else sourced
    resolutions = CONFLICT_RESOLUTIONS if resolutions is None else resolutions
    entry = sourced[name]
    if entry.value is None:
        raise ValueError(f"{name}: the source does not print a value ({entry.note})")
    if entry.qualifier != "=":
        raise ValueError(
            f"{name}: the value is qualified by {entry.qualifier!r}, not exact"
        )
    if entry.effective not in ("in effect", "not applicable"):
        raise ValueError(
            f"{name}: the value is {entry.effective}, not the one in effect"
        )
    if entry.conflict_group != "":
        resolution = resolutions.get(entry.conflict_group)
        if resolution is None:
            raise ValueError(
                f"{name}: conflict group {entry.conflict_group!r} has no resolution"
            )
        if resolution.get("chosen") != name:
            raise ValueError(
                f"{name}: conflict group {entry.conflict_group!r} is resolved in favour of "
                f"{resolution.get('chosen')!r}"
            )
    reads = _READS.get()
    if reads is not None:
        reads[name] = entry.value
    return entry.value


# ----------------------------------------------------------------------------------------------
# The registry check: every rule that needs more than one record
# ----------------------------------------------------------------------------------------------


def _printed_token(entry: FlyValue) -> NumberToken | None:
    tokens = number_tokens(entry.quote)
    if entry.element is not None:
        return tokens[entry.element] if entry.element < len(tokens) else None
    return next((token for token in tokens if token.value == entry.value), None)


def _half_unit(entry: FlyValue) -> float:
    token = _printed_token(entry)
    return 0.5 * 10.0 ** -(token.decimals if token is not None else 0)


def _is_archive(inventories: Mapping[str, Mapping], source_id: str, file: str) -> bool:
    entry = _inventory.file_entry(inventories.get(source_id, {}), file)
    return entry is not None and "members" in entry


def _document_kind(
    inventories: Mapping[str, Mapping], source_id: str, file: str, member: str
) -> str | None:
    entry = _inventory.file_entry(inventories.get(source_id, {}), file)
    if entry is not None and member:
        entry = _inventory.member_entry(entry, member)
    return None if entry is None else entry.get("kind")


def _document_problems(
    label: str,
    manifest: Mapping[str, Source],
    inventories: Mapping[str, Mapping],
    source_id: str,
    file: str,
    member: str,
    locator: str,
    *,
    cites_a_line: bool,
    field: str,
) -> list[str]:
    """Report a cited document that does not exist, or a locator of the wrong form for it.

    Args:
        label: The entry, for the messages.
        manifest: The sources manifest.
        inventories: The inventories by source id.
        source_id: The source of the document.
        file: The document's file, or its repository path for a git source.
        member: The member, when the file is an archive.
        locator: The entry's locator.
        cites_a_line: False for a statement read as not stated, whose locator names what was
            searched.
        field: The name of the entry's file field, for the messages.
    """
    source = manifest.get(source_id)
    if source is None:
        return [f"{label}: source {source_id!r} is not a manifest source"]
    if source.kind == "git":
        if member:
            # A git source is read file by file at a commit: it holds no archives.
            return [
                f"{label}: a member is given but {field} {file!r} is not an archive"
            ]
        if not cites_a_line:
            return []
        match = _CODE_LOCATOR.fullmatch(locator)
        if match is None:
            return [
                f"{label}: a locator in a git source must be path:line, got {locator!r}"
            ]
        if match["path"] != file:
            return [
                f"{label}: the locator's path {match['path']!r} is not its {field} {file!r}"
            ]
        return []
    if file not in {entry.name for entry in source.files}:
        return [f"{label}: {field} {file!r} is not a file of source {source_id!r}"]
    problems = []
    archive = _is_archive(inventories, source_id, file)
    if member and not archive:
        problems.append(
            f"{label}: a member is given but {field} {file!r} is not an archive"
        )
    elif archive and not member and cites_a_line:
        problems.append(
            f"{label}: {field} {file!r} is an archive, so a member is needed"
        )
    elif member and _document_kind(inventories, source_id, file, member) is None:
        problems.append(f"{label}: {member!r} is not a member of {file!r}")
    elif (
        cites_a_line and _document_kind(inventories, source_id, file, member) == "text"
    ):
        if _TEXT_LOCATOR.fullmatch(locator) is None:
            problems.append(
                f"{label}: a locator in a text file must be 'line <n>', got {locator!r}"
            )
    return problems


def _value_document_problems(
    label: str,
    entry: FlyValue,
    manifest: Mapping[str, Source],
    inventories: Mapping[str, Mapping],
) -> list[str]:
    """Report a value's file, or its unit's file, that is not where its locator points.

    A source missing from the manifest, or a git locator of the wrong form, is reported by
    ``_sourced_problems`` and not again here.
    """
    cited = [(label, entry.source_id, entry.file, entry.member, entry.locator, "file")]
    if entry.unit_basis != "printed":
        cited.append(
            (
                f"{label}#unit",
                entry.unit_source_id,
                entry.unit_file,
                entry.unit_member,
                entry.unit_locator,
                "unit_file",
            )
        )
    problems = []
    for where, source_id, file, member, locator, field in cited:
        source = manifest.get(source_id)
        if source is None or (
            source.kind == "git" and _CODE_LOCATOR.fullmatch(locator) is None
        ):
            continue
        problems += _document_problems(
            where,
            manifest,
            inventories,
            source_id,
            file,
            member,
            locator,
            cites_a_line=True,
            field=field,
        )
    return problems


def _sourced_problems(
    sourced: Mapping[str, FlyValue],
    manifest: Mapping[str, Source],
    known_names: set[str],
    finding_ids: set[str],
    totals: Mapping[str, Iterable[str]],
    resolutions: Mapping[str, Mapping[str, str]],
) -> list[str]:
    problems = []
    groups: dict[str, list[FlyValue]] = {}
    for key, entry in sourced.items():
        label = f"entry {key}"
        if key != entry.name:
            problems.append(f"{label}: its key differs from its name {entry.name!r}")
        source = manifest.get(entry.source_id)
        if source is None:
            problems.append(
                f"{label}: source_id {entry.source_id!r} is not a manifest source"
            )
        elif source.kind == "git":
            if entry.effective == "not applicable":
                problems.append(
                    f"{label}: effective is not applicable for a git source"
                )
            if _CODE_LOCATOR.fullmatch(entry.locator) is None:
                problems.append(f"{label}: a locator in a git source must be path:line")
        elif entry.effective != "not applicable":
            problems.append(
                f"{label}: effective must be not applicable for a source that is not git"
            )
        if entry.unit_basis != "printed":
            unit_source = manifest.get(entry.unit_source_id)
            if unit_source is None:
                problems.append(
                    f"{label}: unit_source_id {entry.unit_source_id!r} is not a manifest source"
                )
            elif unit_source.kind == "git" and not _CODE_LOCATOR.fullmatch(
                entry.unit_locator
            ):
                problems.append(
                    f"{label}: a unit locator in a git source must be path:line"
                )
        if entry.conflict_group:
            groups.setdefault(entry.conflict_group, []).append(entry)
    for group, members in sorted(groups.items()):
        if len(members) < 2:
            problems.append(f"conflict group {group}: fewer than two members")
        elif (
            len({(m.value, m.value_high, normalise_unit(m.unit)) for m in members}) == 1
        ):
            problems.append(
                f"conflict group {group}: its members all have equal values and units"
            )
    for total, parts in sorted(totals.items()):
        names = [total, *parts]
        missing = [
            name for name in names if name not in sourced or sourced[name].value is None
        ]
        if missing:
            problems.append(f"total {total}: no value for {', '.join(missing)}")
            continue
        part_sum = math.fsum(sourced[name].value for name in parts)
        tolerance = math.fsum(_half_unit(sourced[name]) for name in names)
        if abs(sourced[total].value - part_sum) > tolerance * (1 + 1e-9):
            problems.append(f"total {total}: its printed parts do not sum to it")
    for group, resolution in sorted(resolutions.items()):
        members = {member.name for member in groups.get(group, [])}
        if not members:
            problems.append(f"conflict resolution {group}: no such conflict group")
            continue
        if resolution.get("chosen") not in members:
            problems.append(
                f"conflict resolution {group}: chosen is not a member of the group"
            )
        because = resolution.get("because")
        if because not in finding_ids and because not in known_names:
            problems.append(
                f"conflict resolution {group}: because names neither a finding nor an entry"
            )
    return problems


def registry_problems(
    sourced: Mapping[str, FlyValue],
    field_units: Mapping[str, FieldUnit],
    statements: Mapping[str, DocumentStatement],
    manifest: Mapping[str, Source],
    inventories: Mapping[str, Mapping],
    findings: Iterable[Mapping],
    totals: Mapping[str, Iterable[str]] | None = None,
    resolutions: Mapping[str, Mapping[str, str]] | None = None,
) -> list[str]:
    """Report every breach of the rules that need more than one record.

    Args:
        sourced: The registry of values.
        field_units: The documented units.
        statements: The prose statements.
        manifest: The sources manifest.
        inventories: The committed inventories by source id.
        findings: The findings, each with an ``id``.
        totals: Maps a printed total to its printed parts; none when omitted.
        resolutions: The conflict resolutions; none when omitted.
    """
    totals = {} if totals is None else totals
    resolutions = {} if resolutions is None else resolutions
    finding_ids = {finding.get("id") for finding in findings}
    problems = []
    names = [*sourced, *field_units, *statements]
    for name in sorted({name for name in names if names.count(name) > 1}):
        problems.append(
            f"name {name}: used in more than one of SOURCED, FIELD_UNITS, STATEMENTS"
        )
    problems += _sourced_problems(
        sourced, manifest, set(names), finding_ids, totals, resolutions
    )
    for key, entry in sourced.items():
        problems += _value_document_problems(
            f"entry {key}", entry, manifest, inventories
        )
    for key, unit in field_units.items():
        label = f"field unit {key}"
        if key != unit.name:
            problems.append(f"{label}: its key differs from its name {unit.name!r}")
        if unit.data_source_id not in manifest:
            problems.append(
                f"{label}: data_source_id {unit.data_source_id!r} is not a manifest source"
            )
        elif not _inventory.has_field(
            inventories.get(unit.data_source_id, {}),
            unit.file,
            unit.path,
            unit.member or None,
        ):
            problems.append(
                f"{label}: the inventory holds no field {unit.path!r} there"
            )
        problems += _document_problems(
            label,
            manifest,
            inventories,
            unit.doc_source_id,
            unit.doc_file,
            unit.doc_member,
            unit.locator,
            cites_a_line=True,
            field="doc_file",
        )
    for key, statement in statements.items():
        label = f"statement {key}"
        if key != statement.name:
            problems.append(
                f"{label}: its key differs from its name {statement.name!r}"
            )
        problems += _document_problems(
            label,
            manifest,
            inventories,
            statement.source_id,
            statement.file,
            statement.member,
            statement.locator,
            cites_a_line=statement.reading != NOT_STATED,
            field="file",
        )
    for source in manifest.values():
        if source.kind != "dataset":
            continue
        species = statements.get(f"{source.id}_species")
        if species is None or "species" not in species.question.lower():
            problems.append(
                f"source {source.id}: no statement {source.id}_species asks which species "
                "its data comes from"
            )
    return problems


# ----------------------------------------------------------------------------------------------
# Second reads
# ----------------------------------------------------------------------------------------------

VALUE_PROMPT_KEYS = ("name", "description", "file", "locator")
UNIT_PROMPT_KEYS = ("name", "file", "locator")
FIELD_UNIT_PROMPT_KEYS = ("name", "description", "file", "member", "locator")
STATEMENT_PROMPT_KEYS = ("name", "question", "options", "file", "member", "locator")
VALUE_ANSWER_KEYS = (
    "value_text",
    "unit",
    "qualifier",
    "convention",
    "side",
    "spread",
    "spread_kind",
    "n",
    "n_of",
    "quote",
)
LIST_ANSWER_KEYS = ("position", "list_length")
UNIT_ANSWER_KEYS = ("units_stated", "convention", "quote")

_VALUE_ANSWER_HELP = (
    f"Answer with exactly {NO_NUMBER!r}, or with a record holding: value_text (the number as "
    "printed; both bounds for a range), unit (as printed directly after the number; empty when "
    "no unit is printed directly after the number, even if a column header, a comment or "
    f"another page gives one), qualifier (one of {', '.join(QUALIFIERS)}), convention (when "
    f"an angle unit is printed directly after the number, one of "
    f"{', '.join(ANGLE_CONVENTIONS)}; when a frequency or rate unit is, one of "
    f"{', '.join(FREQUENCY_CONVENTIONS)}; otherwise empty), side (robot, animal or not "
    "applicable), "
    f"spread and spread_kind (one of {', '.join(SPREAD_KINDS)}; null and empty when none), "
    f"n and n_of (one of {', '.join(N_OF)}; null and empty when none), and quote (the printed "
    "text, verbatim)."
)


def render_value_prompt(prompt: Mapping) -> str:
    """Return the text given to the second reader of a value.

    The reader is given the entry name, a one-line description of what to look for, the source
    file and the locator, and nothing else of the entry.

    Args:
        prompt: The recorded prompt, with the keys of ``VALUE_PROMPT_KEYS``.
    """
    return (
        f"Entry: {prompt['name']}\n"
        f"Look for: {prompt['description']}\n"
        f"File: {prompt['file']}\n"
        f"Where: {prompt['locator']}\n"
        "Read the number printed there. Do not compute, convert or round.\n"
        f"{_VALUE_ANSWER_HELP}\n"
        "A printed list is several numbers of one attribute printed together, such as "
        'size="1 2 3" or [1, 2, 3]; a sentence or parenthesis that names several different '
        "quantities, each with its own symbol, is not a list. For a value that is one member of "
        "a printed list, also give position (the 0-based position of the value within the list) "
        "and list_length (how many members the printed list has), and quote the whole list; "
        "for any other value give neither."
    )


def render_unit_prompt(prompt: Mapping) -> str:
    """Return the text given to the second reader of a unit stated away from its value.

    Args:
        prompt: The recorded prompt, with the keys of ``UNIT_PROMPT_KEYS``.
    """
    return (
        f"Entry: {prompt['name']}\n"
        f"File: {prompt['file']}\n"
        f"Where: {prompt['locator']}\n"
        "Read which units or unit system are stated there.\n"
        "Answer with a record holding units_stated (a list of the units printed there, each as "
        "printed, a power-of-ten factor printed with a unit included), convention (for an "
        f"angle unit one of {', '.join(ANGLE_CONVENTIONS)}; for a frequency or rate unit one of "
        f"{', '.join(FREQUENCY_CONVENTIONS)}; else empty) and quote (the printed text, verbatim)."
    )


def render_field_unit_prompt(prompt: Mapping) -> str:
    """Return the text given to the second reader of a documented unit.

    Args:
        prompt: The recorded prompt, with the keys of ``FIELD_UNIT_PROMPT_KEYS``.
    """
    member = f" (member {prompt['member']})" if prompt["member"] else ""
    return (
        f"Entry: {prompt['name']}\n"
        f"Field: {prompt['description']}\n"
        f"File: {prompt['file']}{member}\n"
        f"Where: {prompt['locator']}\n"
        "Read the unit the documentation states there for this field.\n"
        "Answer with a record holding unit (as printed), convention (for an angle one of "
        f"{', '.join(ANGLE_CONVENTIONS)}; for a frequency or rate one of "
        f"{', '.join(FREQUENCY_CONVENTIONS)}; else empty) and quote (the printed text, verbatim)."
    )


def render_statement_prompt(prompt: Mapping) -> str:
    """Return the text given to the second reader of a prose statement.

    Args:
        prompt: The recorded prompt, with the keys of ``STATEMENT_PROMPT_KEYS``.
    """
    member = f" (member {prompt['member']})" if prompt["member"] else ""
    options = "; ".join(prompt["options"])
    return (
        f"Entry: {prompt['name']}\n"
        f"Question: {prompt['question']}\n"
        f"Options: {options}\n"
        f"File: {prompt['file']}{member}\n"
        f"Where: {prompt['locator']}\n"
        "Answer with a record holding reading (one of the options, exactly) and quote (the "
        f"printed text that says so, verbatim; empty when the reading is {NOT_STATED!r})."
    )


def parse_second_reads(text: str, stem: str) -> dict[str, dict]:
    """Parse the text of one second-reads file and return its reads by key.

    Args:
        text: The file's JSON text.
        stem: The file's name without ``.json``, which is the source id the reads are filed under.

    Raises:
        ValueError: When the file is not of the recorded form.
    """
    where = f"second reads {stem}"
    document = parse_strict_json(text, where)
    if not isinstance(document, dict) or set(document) != {
        "schema",
        "source_id",
        "reads",
    }:
        raise ValueError(f"{where}: the keys must be schema, source_id and reads")
    if type(document["schema"]) is not int or document["schema"] != 1:
        raise ValueError(f"{where}: field 'schema' must be 1")
    if document["source_id"] != stem:
        raise ValueError(f"{where}: field 'source_id' must be the file's name")
    reads = document["reads"]
    if not isinstance(reads, dict):
        raise ValueError(f"{where}: field 'reads' must be an object")
    for key, read in reads.items():
        if not isinstance(read, dict) or set(read) != {"prompt", "answer"}:
            raise ValueError(
                f"{where}: read {key!r} must hold exactly prompt and answer"
            )
        if not isinstance(read["prompt"], dict):
            raise ValueError(f"{where}: the prompt of read {key!r} must be an object")
    return reads


def load_second_reads(
    directory: Path | str | None = None,
) -> dict[str, dict[str, dict]]:
    """Read every committed second-reads file; none when there is none yet.

    Args:
        directory: Where the files are; ``examples/fly_data/second_reads`` when omitted.

    Raises:
        FileNotFoundError: When the records directory that would hold ``directory`` is absent.

    Returns:
        The reads of each file by key, by the source id the file is named after.
    """
    directory = SECOND_READS_DIR if directory is None else Path(directory)
    if not directory.is_dir():
        paths.require_records_dir(directory.parent)
        return {}
    return {
        path.stem: parse_second_reads(path.read_bytes().decode("utf-8"), path.stem)
        for path in sorted(directory.glob("*.json"))
    }


def _words(text: str) -> list[str]:
    """Return the words of a text with line-break hyphenation and whitespace normalised.

    Args:
        text: The text.
    """
    joined = re.sub(r"[-‐­]\s*\n\s*", "", text).replace("­", "")
    return joined.split()


def shares_word_run(first: str, second: str, length: int) -> bool:
    """Say whether two texts share a run of ``length`` consecutive words.

    Args:
        first: One text.
        second: The other text.
        length: The length of the run, in words.
    """
    one, two = _words(first), _words(second)
    runs = {tuple(one[i : i + length]) for i in range(len(one) - length + 1)}
    return any(tuple(two[i : i + length]) in runs for i in range(len(two) - length + 1))


def _quotes_agree(entry_quote: str, read_quote: object) -> bool:
    if not isinstance(read_quote, str):
        return False
    if len(_words(entry_quote)) < 8:
        return _words(entry_quote) == _words(read_quote)
    return shares_word_run(entry_quote, read_quote, 8)


def _contains_run(numbers: list[float], run: list[float]) -> bool:
    return any(
        numbers[i : i + len(run)] == run for i in range(len(numbers) - len(run) + 1)
    )


def base_units(unit: str) -> list[str]:
    """Return the base units of a unit, each normalised by the alias table.

    The parts left when the unit is split on ``/``, ``*``, ``·``, spaces, ``^``, signs and digits.

    Args:
        unit: The unit.
    """
    return [normalise_unit(part) for part in _BASE_UNIT_SPLIT.split(unit) if part]


def _same_number(first: object, second: object) -> bool:
    if first is None or second is None:
        return first is None and second is None
    if isinstance(first, bool) or isinstance(second, bool):
        return False
    return isinstance(second, (int, float)) and first == second


def _same_count(first: object, second: object) -> bool:
    """Say whether a read gives the same count: an integer, never a float or a bool."""
    if first is None or second is None:
        return first is None and second is None
    return type(second) is int and first == second


def _prompt_problems(
    label: str, prompt: Mapping, keys: tuple[str, ...], expected: Mapping
):
    problems = []
    if set(prompt) != set(keys):
        problems.append(f"{label}: its prompt must hold exactly {', '.join(keys)}")
        return problems
    for key, wanted in expected.items():
        if prompt[key] != wanted:
            problems.append(f"{label}: its prompt's {key} is not the entry's")
    return problems


def _value_read_problems(entry: FlyValue, read: Mapping) -> list[str]:
    label = f"entry {entry.name}"
    problems = _prompt_problems(
        label,
        read["prompt"],
        VALUE_PROMPT_KEYS,
        {"name": entry.name, "file": entry.file, "locator": entry.locator},
    )
    answer = read["answer"]
    if entry.value is None:
        if answer != NO_NUMBER:
            problems.append(f"{label}: the entry has no value but the read reports one")
        return problems
    keys = VALUE_ANSWER_KEYS + (LIST_ANSWER_KEYS if entry.element is not None else ())
    if not isinstance(answer, dict) or set(answer) != set(keys):
        problems.append(f"{label}: its read must answer with exactly {', '.join(keys)}")
        return problems
    wanted = (
        [entry.value] if entry.value_high is None else [entry.value, entry.value_high]
    )
    value_text = answer["value_text"]
    if not isinstance(value_text, str) or numbers_in(value_text) != wanted:
        problems.append(
            f"{label}: the read's value_text does not hold exactly the value"
        )
    read_unit = answer["unit"] if isinstance(answer["unit"], str) else None
    if entry.unit_basis == "printed":
        if read_unit is None or normalise_unit(read_unit) != normalise_unit(entry.unit):
            problems.append(f"{label}: the read's unit differs")
    elif read_unit != "":
        problems.append(
            f"{label}: the read gives a unit but the entry's unit is not printed"
        )
    for field in ("qualifier", "spread_kind", "n_of"):
        if answer[field] != getattr(entry, field):
            problems.append(f"{label}: the read's {field} differs")
    # A convention is read where the unit is printed: here when the unit stands with the
    # value, else in the unit read, so a value read without its unit gives none.
    if answer["convention"] != (
        entry.convention if entry.unit_basis == "printed" else ""
    ):
        problems.append(f"{label}: the read's convention differs")
    if not _same_number(entry.spread, answer["spread"]):
        problems.append(f"{label}: the read's spread differs")
    if not _same_count(entry.n, answer["n"]):
        problems.append(f"{label}: the read's n differs")
    if entry.subject == "robot" and answer["side"] != entry.side:
        problems.append(f"{label}: the read's side differs")
    read_quote = answer["quote"] if isinstance(answer["quote"], str) else ""
    if entry.element is not None:
        window = slice(entry.list_start, entry.list_start + entry.of_length)
        if not _contains_run(numbers_in(read_quote), numbers_in(entry.quote)[window]):
            problems.append(
                f"{label}: the read's quote does not hold the entry's printed list"
            )
        if not _same_count(entry.element - entry.list_start, answer["position"]):
            problems.append(f"{label}: the read's position differs")
        if not _same_count(entry.of_length, answer["list_length"]):
            problems.append(f"{label}: the read's list_length differs")
    elif entry.value not in numbers_in(read_quote):
        problems.append(f"{label}: the read's quote does not contain the value")
    return problems


def _unit_read_problems(entry: FlyValue, read: Mapping) -> list[str]:
    label = f"entry {entry.name}#unit"
    problems = _prompt_problems(
        label,
        read["prompt"],
        UNIT_PROMPT_KEYS,
        {"name": entry.name, "file": entry.unit_file, "locator": entry.unit_locator},
    )
    answer = read["answer"]
    if not isinstance(answer, dict) or set(answer) != set(UNIT_ANSWER_KEYS):
        return [
            *problems,
            f"{label}: its read must answer with exactly {', '.join(UNIT_ANSWER_KEYS)}",
        ]
    if answer["convention"] != entry.convention:
        problems.append(f"{label}: the read's convention differs")
    stated = answer["units_stated"]
    if not isinstance(stated, list) or any(
        not isinstance(unit, str) for unit in stated
    ):
        return [*problems, f"{label}: units_stated must be a list of text"]
    if not _quotes_agree(entry.unit_quote, answer["quote"]):
        problems.append(f"{label}: the read's quote does not agree with the unit quote")
    normalised = [normalise_unit(unit) for unit in stated]
    if entry.unit_basis == "implied by unit system":
        named = [
            base
            for unit in stated
            for base in UNIT_SYSTEMS.get(unit.strip().upper(), ())
        ]
        missing = [
            unit
            for unit in base_units(entry.unit)
            if unit not in normalised and unit not in named
        ]
        if missing:
            problems.append(
                f"{label}: the read does not state the base unit {missing[0]}"
            )
    elif normalised != [normalise_unit(entry.unit)]:
        problems.append(f"{label}: the read does not state exactly the entry's unit")
    return problems


def _field_unit_read_problems(unit: FieldUnit, read: Mapping) -> list[str]:
    label = f"field unit {unit.name}"
    problems = _prompt_problems(
        label,
        read["prompt"],
        FIELD_UNIT_PROMPT_KEYS,
        {
            "name": unit.name,
            "file": unit.doc_file,
            "member": unit.doc_member,
            "locator": unit.locator,
        },
    )
    answer = read["answer"]
    if not isinstance(answer, dict) or set(answer) != {"unit", "convention", "quote"}:
        return [
            *problems,
            f"{label}: its read must answer with exactly unit, convention, quote",
        ]
    read_unit = answer["unit"]
    if not isinstance(read_unit, str) or normalise_unit(read_unit) != normalise_unit(
        unit.unit
    ):
        problems.append(f"{label}: the read's unit differs")
    if answer["convention"] != unit.convention:
        problems.append(f"{label}: the read's convention differs")
    if not _quotes_agree(unit.quote, answer["quote"]):
        problems.append(f"{label}: the read's quote does not agree with the entry's")
    return problems


def _statement_read_problems(statement: DocumentStatement, read: Mapping) -> list[str]:
    label = f"statement {statement.name}"
    problems = _prompt_problems(
        label,
        read["prompt"],
        STATEMENT_PROMPT_KEYS,
        {
            "name": statement.name,
            "question": statement.question,
            "options": list(statement.options),
            "file": statement.file,
            "member": statement.member,
            "locator": statement.locator,
        },
    )
    answer = read["answer"]
    if not isinstance(answer, dict) or set(answer) != {"reading", "quote"}:
        return [
            *problems,
            f"{label}: its read must answer with exactly reading and quote",
        ]
    if answer["reading"] != statement.reading:
        problems.append(f"{label}: the read's reading differs")
    if statement.reading != NOT_STATED and not _quotes_agree(
        statement.quote, answer["quote"]
    ):
        problems.append(f"{label}: the read's quote does not agree with the entry's")
    return problems


def second_read_problems(
    sourced: Mapping[str, FlyValue],
    field_units: Mapping[str, FieldUnit],
    statements: Mapping[str, DocumentStatement],
    reads: Mapping[str, Mapping[str, Mapping]],
) -> list[str]:
    """Compare every entry with its recorded second read.

    Args:
        sourced: The registry of values.
        field_units: The documented units.
        statements: The prose statements.
        reads: The reads of each second-reads file by key, by the source id the file is named
            after.

    Returns:
        One line per entry with no read, read with no entry, or field read differently.
    """
    problems = []
    used: set[tuple[str, str]] = set()

    def find(source_id: str, key: str, label: str) -> Mapping | None:
        read = reads.get(source_id, {}).get(key)
        if read is None:
            problems.append(
                f"{label}: no recorded second read {key!r} under {source_id}"
            )
            return None
        used.add((source_id, key))
        return read

    for name, entry in sourced.items():
        read = find(entry.source_id, name, f"entry {name}")
        if read is not None:
            problems.extend(_value_read_problems(entry, read))
        if entry.unit_basis != "printed":
            read = find(entry.unit_source_id, f"{name}#unit", f"entry {name}")
            if read is not None:
                problems.extend(_unit_read_problems(entry, read))
    for name, unit in field_units.items():
        read = find(unit.doc_source_id, name, f"field unit {name}")
        if read is not None:
            problems.extend(_field_unit_read_problems(unit, read))
    for name, statement in statements.items():
        read = find(statement.source_id, name, f"statement {name}")
        if read is not None:
            problems.extend(_statement_read_problems(statement, read))
    for source_id in sorted(reads):
        for key in sorted(reads[source_id]):
            if (source_id, key) not in used:
                problems.append(
                    f"read {key!r} under {source_id}: no entry has this read"
                )
    return problems


# ----------------------------------------------------------------------------------------------
# Quotes checked against files, where the data is present
# ----------------------------------------------------------------------------------------------


def quote_at_line(text: str, n: int, quote: str) -> list[str]:
    """Report a quote that is not contained in line ``n`` of ``text``.

    Lines are numbered as ``str.splitlines`` splits them, so a form feed, a lone carriage return
    or a line separator also ends a line. This is for downloaded text read as a document; code
    in a clone is numbered as git numbers it (see ``code_quote_problems``).

    Args:
        text: The text of the file.
        n: The 1-based line number.
        quote: The quote.
    """
    lines = text.splitlines()
    if not 1 <= n <= len(lines) or quote not in lines[n - 1]:
        return [f"line {n} does not contain the quote {quote!r}"]
    return []


class ReadError(ValueError):
    """A file of a clone could not be read at a commit, with the reason."""


# Variables that would point git at another repository or object store than the clone's.
_GIT_LOCATION_VARIABLES = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_INDEX_FILE",
    "GIT_NAMESPACE",
)
# Seconds one object read may take; an object store on an unreachable share would otherwise
# hang the check.
GIT_READ_TIMEOUT = 60
# The program run for a read, with any arguments before git's own; tests stand another in.
_GIT_COMMAND: tuple[str, ...] = ("git",)
# The oldest git that knows every option a read passes (--no-lazy-fetch came in 2.45).
_READING_GIT = "git 2.45 or later"
# Seconds to wait for a killed read's output pipes to close.
_KILL_WAIT = 5
# The file-type bits of a tree entry's mode, and the kinds read through.
_MODE_KIND = 0o170000
_TREE = 0o040000
_REGULAR_FILE = 0o100000
# A commit object's first line: the tree it records.
_COMMIT_TREE_LINE = re.compile(rb"tree [0-9a-f]{40}")


def _run_git(
    command: list[str], repo: Path, environment: dict[str, str], what: str
) -> tuple[int, bytes, bytes]:
    """Run one git read and return its exit status, output and error output.

    When the time is up the whole process tree is killed: on Windows the git on the PATH can
    be a launcher whose child holds the output pipes, and killing the launcher alone would
    leave the read waiting on them.

    Raises:
        ReadError: When git cannot be run or does not finish in time.
    """
    windows = os.name == "nt"
    try:
        process = subprocess.Popen(
            command,
            cwd=repo,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=not windows,
        )
    except OSError as error:
        raise ReadError(f"cannot run git: {error}") from None
    try:
        stdout, stderr = process.communicate(timeout=GIT_READ_TIMEOUT)
    except subprocess.TimeoutExpired:
        if windows:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                capture_output=True,
                check=False,
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
        try:
            process.communicate(timeout=_KILL_WAIT)
        except subprocess.TimeoutExpired:
            pass
        raise ReadError(
            f"git did not finish reading the {what} in {GIT_READ_TIMEOUT} s"
        ) from None
    return process.returncode, stdout, stderr


def _object(repo: Path, kind: str, oid: str) -> bytes:
    """Return the data of one object, checked against its name.

    Raises:
        ReadError: When git cannot read it, or its data does not hash to its name.
    """
    # The repository is named outright (--git-dir): a clone whose .git is not a repository is
    # reported rather than read from a repository in a folder above it, and git checks the
    # ownership only of a repository it finds itself, so a clone on a lab share, which belongs
    # to another account, is read rather than refused as of "dubious ownership". Reading it
    # trusts its configuration, refs and objects, which another account can write:
    # - fetching a missing object would run the transport or upload-pack command a promisor
    #   remote names (a general protocol.allow does not stop it: the clone's protocol.<name>.allow
    #   wins), so lazy fetch is off;
    # - a replace ref would make the pinned commit show other content, so replace refs are off;
    # - git does not check an object's hash when it reads one, so other content could be put
    #   under an object's name (in the object file, or in a store named in alternates): each
    #   object is read on its own, from the pinned commit down to the file, and hashed here;
    # - fsmonitor, which names a command, is off.
    # The first two are options to git itself: a git older than 2.45 does not know
    # --no-lazy-fetch and refuses every read, reported as its "unknown option" line and the
    # version a read needs, rather than the last line of its usage text. Variables that
    # name another repository (set by a git hook, for one) are dropped, so the clone is read.
    environment = {
        name: value
        for name, value in os.environ.items()
        if name not in _GIT_LOCATION_VARIABLES
    }
    command = [
        *_GIT_COMMAND,
        f"--git-dir={(Path(repo) / '.git').resolve().as_posix()}",
        "--no-lazy-fetch",
        "--no-replace-objects",
        "--no-optional-locks",
        "-c",
        "core.fsmonitor=false",
        "cat-file",
        kind,
        oid,
    ]
    returncode, stdout, stderr = _run_git(command, repo, environment, f"{kind} {oid}")
    if returncode != 0:
        lines = stderr.decode("utf-8", errors="replace").strip().splitlines()
        # Git's warnings come first; its error is the last fatal line.
        fatal = [line for line in lines if line.startswith("fatal: ")]
        unknown = [line for line in lines if line.startswith("unknown option: ")]
        if fatal:
            reason = fatal[-1]
        elif unknown:
            reason = f"{unknown[0]} (reading a clone needs {_READING_GIT})"
        else:
            reason = lines[-1] if lines else ""
        raise ReadError(reason or f"git exited with {returncode}")
    data = stdout
    if hashlib.sha1(f"{kind} {len(data)}\0".encode() + data).hexdigest() != oid:
        raise ReadError(f"the {kind} {oid} does not match its name")
    return data


def _tree_entries(data: bytes) -> dict[str, tuple[int, str]]:
    """Map each name in a tree object to its kind and object name.

    The kind is the mode's file-type bits, read as git reads them: octal digits, so a
    zero-padded mode is the same kind. Git looks a name up on the assumption that the tree
    follows its rules: names in git's order (a tree's name compared as if it ended in "/"), none
    empty, "." or "..". A tree that breaks one could be read differently by git and here, so it
    is refused. An empty name sorts before every other, so the order check refuses it.

    Raises:
        ReadError: When the tree is malformed, names one entry twice, has a name git does not
            allow, or is out of git's order.
    """
    entries = {}
    previous = b""
    at = 0
    while at < len(data):
        space = data.find(b" ", at)
        nul = data.find(b"\0", space + 1) if space >= 0 else -1
        if space < 0 or nul < 0 or nul + 21 > len(data):
            raise ReadError("a tree on the path is malformed")
        mode, raw = data[at:space], data[space + 1 : nul]
        if not mode or any(digit not in b"01234567" for digit in mode):
            raise ReadError("a tree on the path is malformed")
        kind = int(mode, 8) & _MODE_KIND
        name = raw.decode("utf-8", errors="surrogateescape")
        if name in entries:
            raise ReadError(f"a tree on the path names {name!r} twice")
        if raw in (b".", b".."):
            raise ReadError(f"a tree on the path has the name {name!r}")
        key = raw + b"/" if kind == _TREE else raw
        if key <= previous:
            raise ReadError(f"a tree on the path is out of order at {name!r}")
        previous = key
        entries[name] = (kind, data[nul + 1 : nul + 21].hex())
        at = nul + 21
    return entries


def read_blob(repo: Path | str, commit: str, path: str) -> bytes:
    """Return the bytes of a file at a commit of a clone, each object on the way checked.

    The commit, every tree on the path and the blob are read one object at a time with
    ``git cat-file``, each checked against its name. Lazy fetch, replace refs, optional locks and
    fsmonitor are off, and nothing from the clone is run. It needs git 2.45 or later; an older
    git refuses every read, and the reason names the option it does not know.

    Args:
        repo: The clone.
        commit: The commit to read, as the manifest pins it.
        path: The file's path in the commit, with forward slashes.

    Raises:
        ReadError: When the file cannot be read, with the reason.
    """
    # A commit object, checked against its name, starts with "tree <name>".
    head = _object(repo, "commit", commit).split(b"\n", 1)[0]
    if _COMMIT_TREE_LINE.fullmatch(head) is None:
        raise ReadError(f"the commit {commit} names no tree")
    oid = head[5:].decode("ascii")
    parts = path.split("/")
    for index, part in enumerate(parts):
        entry = _tree_entries(_object(repo, "tree", oid)).get(part)
        last = index == len(parts) - 1
        wanted = _REGULAR_FILE if last else _TREE
        if entry is None or entry[0] != wanted:
            raise ReadError(f"{path} is not a file at {commit}")
        oid = entry[1]
    return _object(repo, "blob", oid)


def _show(repo: Path, commit: str, path: str) -> list[str]:
    """Return the lines of a file at a commit, each object on the way checked by its hash.

    Raises:
        ReadError: When the file cannot be read, with the reason.
    """
    # Lines as git numbers them: only a newline ends one (str.splitlines would also split at a
    # form feed, a lone carriage return or a line separator).
    text = read_blob(repo, commit, path).decode("utf-8", errors="replace")
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def code_quote_problems(
    repo: Path | str, commit: str, quotes: Iterable[tuple[str, str, str]]
) -> list[str]:
    """Report every quote that is not its line of a file at a commit of a clone.

    The file is read object by object with ``git cat-file``, from the commit through its trees,
    each object checked against its name; nothing from the clone is run. A quote
    must equal its line stripped of surrounding whitespace or, when the stripped line is longer
    than the quote cap, be a contiguous part of it.

    Args:
        repo: The clone.
        commit: The commit to read.
        quotes: ``(label, locator, quote)`` for each quote, the locator as ``path:line``.
    """
    repo = Path(repo)
    problems = []
    files: dict[str, list[str] | str] = {}
    if not (repo / ".git").exists():
        return [f"{label}: no clone at {repo}" for label, _, _ in quotes]
    for label, locator, quote in quotes:
        match = _CODE_LOCATOR.fullmatch(locator)
        if match is None:
            problems.append(f"{label}: the locator {locator!r} is not path:line")
            continue
        path, number = match["path"], int(match["line"])
        if path not in files:
            try:
                files[path] = _show(repo, commit, path)
            except ReadError as error:
                files[path] = str(error)
        lines = files[path]
        if isinstance(lines, str):
            problems.append(f"{label}: cannot read {path} at {commit}: {lines}")
        elif not 1 <= number <= len(lines):
            problems.append(f"{label}: {path} has no line {number}")
        else:
            line = lines[number - 1].strip()
            fits = (
                quote == line
                if len(line) <= QUOTE_MAX
                else (quote != "" and quote in line)
            )
            if not fits:
                problems.append(f"{label}: the quote is not line {number} of {path}")
    return problems


def git_quotes(
    sourced: Mapping[str, FlyValue],
    field_units: Mapping[str, FieldUnit],
    statements: Mapping[str, DocumentStatement],
    manifest: Mapping[str, Source],
) -> dict[str, list[tuple[str, str, str]]]:
    """Collect every non-empty quote and unit quote from a git source, by source id.

    A statement read as not stated has no quote and is left out.

    Args:
        sourced: The registry of values.
        field_units: The documented units.
        statements: The prose statements.
        manifest: The sources manifest.

    Returns:
        ``(label, locator, quote)`` triples for ``code_quote_problems``, by git source id.
    """

    def is_git(source_id: str) -> bool:
        return source_id in manifest and manifest[source_id].kind == "git"

    quotes: dict[str, list[tuple[str, str, str]]] = {}
    for name, entry in sourced.items():
        if is_git(entry.source_id) and entry.quote:
            quotes.setdefault(entry.source_id, []).append(
                (f"entry {name}", entry.locator, entry.quote)
            )
        if (
            entry.unit_basis != "printed"
            and is_git(entry.unit_source_id)
            and entry.unit_quote
        ):
            quotes.setdefault(entry.unit_source_id, []).append(
                (f"entry {name}#unit", entry.unit_locator, entry.unit_quote)
            )
    for name, unit in field_units.items():
        if is_git(unit.doc_source_id):
            quotes.setdefault(unit.doc_source_id, []).append(
                (f"field unit {name}", unit.locator, unit.quote)
            )
    for name, statement in statements.items():
        if is_git(statement.source_id) and statement.reading != NOT_STATED:
            quotes.setdefault(statement.source_id, []).append(
                (f"statement {name}", statement.locator, statement.quote)
            )
    return quotes


def committed_code_quote_problems(
    sourced: Mapping[str, FlyValue],
    field_units: Mapping[str, FieldUnit],
    statements: Mapping[str, DocumentStatement],
    manifest: Mapping[str, Source],
    data_root: Path | str,
) -> list[str]:
    """Apply the code-quote check to every quote from a git source, in the clones under a root.

    Args:
        sourced: The registry of values.
        field_units: The documented units.
        statements: The prose statements.
        manifest: The sources manifest.
        data_root: The directory holding one clone per git source id.
    """
    problems = []
    for source_id, quotes in sorted(
        git_quotes(sourced, field_units, statements, manifest).items()
    ):
        clone = Path(data_root) / source_id
        if not (clone / ".git").exists():
            problems.append(f"source {source_id}: no clone at {clone}")
            continue
        problems += code_quote_problems(clone, manifest[source_id].commit, quotes)
    return problems


def text_quotes(
    field_units: Mapping[str, FieldUnit],
    statements: Mapping[str, DocumentStatement],
    inventories: Mapping[str, Mapping],
) -> list[tuple[str, str, str, str, int, str]]:
    """Collect every quote cited at a line of a text file or text member.

    Args:
        field_units: The documented units.
        statements: The prose statements.
        inventories: The committed inventories by source id.

    Returns:
        ``(label, source_id, file, member, line, quote)`` for each documented unit and each
        statement with a reading other than not stated whose file or member is text.
    """
    cited = [
        (
            f"field unit {name}",
            u.doc_source_id,
            u.doc_file,
            u.doc_member,
            u.locator,
            u.quote,
        )
        for name, u in field_units.items()
    ] + [
        (f"statement {name}", s.source_id, s.file, s.member, s.locator, s.quote)
        for name, s in statements.items()
        if s.reading != NOT_STATED
    ]
    quotes = []
    for label, source_id, file, member, locator, quote in cited:
        match = _TEXT_LOCATOR.fullmatch(locator)
        if match and _document_kind(inventories, source_id, file, member) == "text":
            quotes.append((label, source_id, file, member, int(match["line"]), quote))
    return quotes


def _verify_against_inventory(
    inventories: Mapping[str, Mapping], source_id: str, file: str, path: Path
) -> None:
    """Raise unless a downloaded file has the size and SHA-256 its inventory records.

    The size is compared first, so a file of the wrong size is never read.

    Args:
        inventories: The committed inventories by source id.
        source_id: The source the file belongs to.
        file: The file's name in the inventory.
        path: The downloaded file.

    Raises:
        OSError: When the file cannot be read.
        ValueError: Mentioning ``bytes`` or ``sha256``, when the file does not match or the
            inventory records no identity for it.
    """
    inventory = inventories.get(source_id)
    records = inventory.get("files") if isinstance(inventory, Mapping) else None
    record = next(
        (
            r
            for r in (records if isinstance(records, list) else [])
            if isinstance(r, Mapping) and r.get("name") == file
        ),
        {},
    )
    if type(record.get("bytes")) is not int or not isinstance(
        record.get("sha256"), str
    ):
        raise ValueError("the inventory records no sha256 and bytes for the file")
    size = path.stat().st_size
    if size != record["bytes"]:
        raise ValueError(f"{size} bytes, the inventory says {record['bytes']} bytes")
    if file_digest(path, "sha256") != record["sha256"]:
        raise ValueError("its sha256 is not the inventory's")


def committed_text_quote_problems(
    field_units: Mapping[str, FieldUnit],
    statements: Mapping[str, DocumentStatement],
    inventories: Mapping[str, Mapping],
    data_root: Path | str,
    scratch: Path | str,
) -> list[str]:
    """Apply ``quote_at_line`` to every quote cited at a line of a downloaded text file.

    A file is read, or extracted, only when it has the size and SHA-256 its committed inventory
    records. A member is read from its archive extracted into ``scratch``.

    Args:
        field_units: The documented units.
        statements: The prose statements.
        inventories: The committed inventories by source id.
        data_root: The directory holding one subdirectory per source id.
        scratch: A directory for extracted archives.
    """
    from mosquito_cfd.fly.identify import safe_extract

    problems = []
    extracted: dict[tuple[str, str], Path] = {}
    for label, source_id, file, member, line, quote in text_quotes(
        field_units, statements, inventories
    ):
        path = Path(data_root) / source_id / file
        try:
            _verify_against_inventory(inventories, source_id, file, path)
            if member:
                if (source_id, file) not in extracted:
                    Path(scratch).mkdir(parents=True, exist_ok=True)
                    dest = Path(scratch) / f"quotes-{len(extracted)}"
                    safe_extract(path, dest)
                    extracted[(source_id, file)] = dest
                path = extracted[(source_id, file)] / member
            text = path.read_bytes().decode("utf-8", errors="replace")
        except (OSError, ValueError) as error:
            problems.append(f"{label}: cannot read {source_id}/{file}: {error}")
            continue
        problems += [
            f"{label}: {problem}" for problem in quote_at_line(text, line, quote)
        ]
    return problems


# ----------------------------------------------------------------------------------------------
# Heuristic checks: items for a person to read. They raise nothing and fail nothing.
# ----------------------------------------------------------------------------------------------

_LIST_GAP = re.compile(
    r"[\s,;/|()\[\]'\"‘’“”:.\-]*(?:(?:or|and)\b)?[\s,;/|()\[\]'\"‘’“”:.\-]*",
    re.IGNORECASE,
)


def disagreement_review(sourced: Mapping[str, FlyValue]) -> list[dict]:
    """List pairs of entries that may disagree without sharing a conflict group.

    Args:
        sourced: The registry of values.

    Returns:
        One item ``{"names": (first, second), "units_differ": bool}`` per unordered pair, the
        names sorted and the items sorted.
    """

    def comparable(entry: FlyValue) -> bool:
        return (
            entry.value is not None
            and entry.qualifier == "="
            and entry.kind == "primary"
            and entry.effective in ("in effect", "not applicable")
        )

    entries = sorted(
        (e for e in sourced.values() if comparable(e)), key=lambda e: e.name
    )
    items = []
    for index, first in enumerate(entries):
        for second in entries[index + 1 :]:
            same_subject = all(
                getattr(first, field) == getattr(second, field)
                for field in ("quantity", "subject", "side", "species", "condition")
            )
            same_place = (first.source_id, first.locator) == (
                second.source_id,
                second.locator,
            )
            grouped = (
                first.conflict_group != ""
                and first.conflict_group == second.conflict_group
            )
            if not same_subject or same_place or grouped:
                continue
            units_differ = normalise_unit(first.unit) != normalise_unit(second.unit)
            if units_differ or first.value != second.value:
                items.append(
                    {"names": (first.name, second.name), "units_differ": units_differ}
                )
    return items


def _has_word_run(text: str, quote: str, length: int = 5) -> bool:
    return shares_word_run(text.lower(), quote.lower(), length)


def _has_phrase(text: str, phrase: str) -> bool:
    """Say whether ``text`` holds ``phrase`` whole, whatever the letter case.

    Args:
        text: The text to search.
        phrase: A word, a phrase or a symbol.
    """
    pattern = re.escape(phrase.lower())
    if phrase[:1].isalnum():
        pattern = r"(?<![0-9a-z])" + pattern
    if phrase[-1:].isalnum():
        pattern = pattern + r"(?![0-9a-z])"
    return re.search(pattern, text.lower()) is not None


def _phrase_spans(text: str, phrase: str) -> list[tuple[int, int]]:
    pattern = r"(?<![0-9a-z])" + re.escape(phrase.lower()) + r"(?![0-9a-z])"
    return [match.span() for match in re.finditer(pattern, text.lower())]


def _reading_outside_options(text: str, reading: str, options: Iterable[str]) -> bool:
    """Say whether ``text`` holds the reading anywhere but inside a list of the options.

    An occurrence is inside a list when another option stands directly beside it, with only
    punctuation, spaces and ``or`` or ``and`` between.

    Args:
        text: A part of a statement prompt.
        reading: The statement's reading.
        options: The statement's options.
    """
    others = [
        span
        for option in options
        if option != reading
        for span in _phrase_spans(text, option)
    ]
    for start, end in _phrase_spans(text, reading):
        beside = any(
            (other_start >= end and _LIST_GAP.fullmatch(text[end:other_start]))
            or (other_end <= start and _LIST_GAP.fullmatch(text[other_end:start]))
            for other_start, other_end in others
        )
        if not beside:
            return True
    return False


def prompt_review(
    sourced: Mapping[str, FlyValue],
    statements: Mapping[str, DocumentStatement],
    reads: Mapping[str, Mapping[str, Mapping]],
) -> list[dict]:
    """List second-read prompts that may give the reader the answer.

    Args:
        sourced: The registry of values.
        statements: The prose statements.
        reads: The reads of each second-reads file by key, by source id.

    Returns:
        One item ``{"key", "part", "match"}`` for each distinct read key, part of the prompt and
        kind of match, sorted. An item never holds the matched text.
    """
    found: set[tuple[str, str, str]] = set()
    conventions = (*ANGLE_CONVENTIONS, *FREQUENCY_CONVENTIONS)
    qualifiers = tuple(q for q in QUALIFIERS if q != "=")
    for name, entry in sourced.items():
        prompt = reads.get(entry.source_id, {}).get(name, {}).get("prompt", {})
        description = prompt.get("description")
        if isinstance(description, str):
            if entry.value is not None and entry.value in numbers_in(description):
                found.add((name, "description", "value"))
            if entry.quote and _has_word_run(description, entry.quote):
                found.add((name, "description", "quote words"))
            if entry.unit and any(
                _is_whole_at(description.lower(), match.start(), entry.unit.lower())
                for match in re.finditer(
                    re.escape(entry.unit.lower()), description.lower()
                )
            ):
                found.add((name, "description", "unit"))
            if any(
                _has_phrase(description, word) for word in (*conventions, *qualifiers)
            ):
                found.add((name, "description", "convention or qualifier"))
        locator = prompt.get("locator")
        if isinstance(locator, str):
            if (
                entry.value is not None
                and entry.unit
                and value_with_unit_in(locator, entry.value, (entry.unit,))
            ):
                found.add((name, "locator", "value"))
            if entry.quote and _has_word_run(locator, entry.quote):
                found.add((name, "locator", "quote words"))
            own = [w for w in (entry.convention, entry.qualifier) if w not in ("", "=")]
            if any(_has_phrase(locator, word) for word in own):
                found.add((name, "locator", "convention or qualifier"))
    for name, statement in statements.items():
        prompt = reads.get(statement.source_id, {}).get(name, {}).get("prompt", {})
        for part in ("question", "locator"):
            text = prompt.get(part)
            if not isinstance(text, str):
                continue
            if _reading_outside_options(text, statement.reading, statement.options):
                found.add((name, part, "reading"))
            if statement.quote and _has_word_run(text, statement.quote):
                found.add((name, part, "quote words"))
    return [
        {"key": key, "part": part, "match": match} for key, part, match in sorted(found)
    ]
