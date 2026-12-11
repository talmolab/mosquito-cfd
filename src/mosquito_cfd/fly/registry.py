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

import math
import re
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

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
        # Times, frequencies and rates.
        "physics_timestep": ("time", ("timestep", "time step", "physics_timestep")),
        "control_timestep": ("time", ("timestep", "time step", "control_timestep")),
        "simulation_timestep": ("time", ("timestep", "time step", "sim_dt")),
        "wingbeat_frequency": ("1/time", ("wingbeat frequency", "flapping frequency")),
        "robot_flapping_frequency": ("1/time", ("flapping frequency",)),
        "camera_frame_rate": ("1/time", ("frame rate", "frames")),
        # Angles.
        "tracking_orientation_error_median": ("angle", ("orientation error",)),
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
        "wingbeat_count": ("dimensionless", ("wingbeats",)),
        "legendre_coefficient_count": ("dimensionless", ("coefficients", "legendre")),
        "robot_run_count": ("dimensionless", ("runs", "experiments")),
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
        ("fps", "1/time", ("fps", "frames/s", "frames per second")),
        ("rad/s", "angle/time", ("rad/s", "rad s^-1", "rad s⁻¹")),
        ("deg", "angle", ("°", "deg", "degree", "degrees")),
        ("rad", "angle", ("rad", "radian", "radians")),
        ("m", "length", ("m", "metre", "metres", "meter", "meters")),
        ("cm", "length", ("cm",)),
        ("mm", "length", ("mm",)),
        ("um", "length", ("um", "µm", "μm")),
        ("kg", "mass", ("kg",)),
        ("g", "mass", ("g",)),
        ("mg", "mass", ("mg",)),
        ("ug", "mass", ("ug", "µg", "μg")),
        ("kg/m^3", "mass/length^3", ("kg/m^3", "kg/m³", "kg m^-3", "kg m⁻³")),
        ("g/cm^3", "mass/length^3", ("g/cm^3", "g/cm³", "g cm^-3", "g cm⁻³")),
        (
            "Pa s",
            "mass/(length*time)",
            ("Pa s", "Pa·s", "Pa*s", "kg/(m s)", "kg m^-1 s^-1"),
        ),
        ("mPa s", "mass/(length*time)", ("mPa s", "mPa·s", "cP")),
        ("m^2/s", "length^2/time", ("m^2/s", "m²/s", "m^2 s^-1", "m² s⁻¹")),
        ("cSt", "length^2/time", ("cSt", "mm^2/s", "mm²/s")),
        ("m/s^2", "length/time^2", ("m/s^2", "m/s²", "m s^-2", "m s⁻²")),
        ("kg m^2", "mass*length^2", ("kg m^2", "kg m²", "kg·m²", "kg*m^2")),
        ("g cm^2", "mass*length^2", ("g cm^2", "g cm²", "g·cm²", "g*cm^2")),
    ]
    return {
        spelling: Unit(canonical, dimension)
        for canonical, dimension, spellings in groups
        for spelling in spellings
    }


# Each spelling of a unit with its canonical spelling and dimension. Angular and cyclic units
# never share a canonical spelling. Tests that use made-up units patch this table.
UNIT_ALIASES: dict[str, Unit] = _unit_aliases()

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
_UNIT_GAPS = ("", " ", " ", " ")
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

    Directly means with nothing between, or with one space, no-break space or thin space.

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
    value_high: float | None = None
    qualifier: str = "="
    unit_basis: str = "printed"
    unit_source_id: str = ""
    unit_locator: str = ""
    unit_quote: str = ""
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

SOURCED: dict[str, FlyValue] = {}
FIELD_UNITS: dict[str, FieldUnit] = {}
SPECIES_OPTIONS = (
    "D. melanogaster",
    "D. hydei",
    "Drosophila, species not named",
    "fruit fly, genus not named",
    "another species",
    NOT_STATED,
)

_STATEMENTS = (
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
        source_id="melis_2024_preprint",
        file="2023.06.29.547116v3.full.pdf",
        question="Which species does the data of this deposit come from?",
        options=SPECIES_OPTIONS,
        reading="Drosophila, species not named",
        locator="page 8, last sentence before section Methods",
        quote=(
            "despite the fact that Drosophila is a crown taxon, the analysis of its "
            "wing hinge could provide general insight"
        ),
        note=(
            "Read from the bioRxiv preprint, since the Nature main text was not "
            "obtained; the deposit's README names no species. The preprint's Methods, "
            "section Flies (page 8), gives only the genotypes of the imaged flies "
            "(w[1118]; R22H05-Gal4 crossed with 20XUAS-IVS-GCaMP7f), which are "
            "D. melanogaster stock names but do not state the species. Page 1 names "
            "Drosophila melanogaster only for the confocal reconstruction of the hinge "
            "morphology, and page 7 names D. hydei only for earlier free-flight "
            "footage. The preprint has no data availability statement, so it does not "
            "name the deposit; the link is the title and authors."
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
)
STATEMENTS: dict[str, DocumentStatement] = {
    statement.name: statement for statement in _STATEMENTS
}
# A printed total -> the entries that are its printed parts.
TOTALS: dict[str, tuple[str, ...]] = {}
# A conflict group -> {"chosen": <member name>, "because": <finding id or entry name>}.
CONFLICT_RESOLUTIONS: dict[str, dict[str, str]] = {}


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

_VALUE_ANSWER_HELP = (
    f"Answer with exactly {NO_NUMBER!r}, or with a record holding: value_text (the number as "
    "printed; both bounds for a range), unit (as printed, empty when none is printed there), "
    f"qualifier (one of {', '.join(QUALIFIERS)}), convention (for an angle one of "
    f"{', '.join(ANGLE_CONVENTIONS)}; for a frequency or rate one of "
    f"{', '.join(FREQUENCY_CONVENTIONS)}; else empty), side (robot, animal or not applicable), "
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
        "For a value that is one member of a printed list, also give position (the 0-based "
        "position of the value within the list) and list_length (how many members the printed "
        "list has), and quote the whole list."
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
        "printed) and quote (the printed text, verbatim)."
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
        {"name": entry.name, "locator": entry.locator},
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
    for field in ("qualifier", "convention", "spread_kind", "n_of"):
        if answer[field] != getattr(entry, field):
            problems.append(f"{label}: the read's {field} differs")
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
        {"name": entry.name, "locator": entry.unit_locator},
    )
    answer = read["answer"]
    if not isinstance(answer, dict) or set(answer) != {"units_stated", "quote"}:
        return [
            *problems,
            f"{label}: its read must answer with exactly units_stated and quote",
        ]
    stated = answer["units_stated"]
    if not isinstance(stated, list) or any(
        not isinstance(unit, str) for unit in stated
    ):
        return [*problems, f"{label}: units_stated must be a list of text"]
    if not _quotes_agree(entry.unit_quote, answer["quote"]):
        problems.append(f"{label}: the read's quote does not agree with the unit quote")
    normalised = [normalise_unit(unit) for unit in stated]
    if entry.unit_basis == "implied by unit system":
        missing = [unit for unit in base_units(entry.unit) if unit not in normalised]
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

    Args:
        text: The text of the file.
        n: The 1-based line number.
        quote: The quote.
    """
    lines = text.splitlines()
    if not 1 <= n <= len(lines) or quote not in lines[n - 1]:
        return [f"line {n} does not contain the quote {quote!r}"]
    return []


def _show(repo: Path, commit: str, path: str) -> list[str] | None:
    done = subprocess.run(
        [
            "git",
            "--no-optional-locks",
            "-c",
            "core.fsmonitor=false",
            "show",
            "--no-textconv",
            f"{commit}:{path}",
        ],
        cwd=repo,
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", errors="replace").splitlines()


def code_quote_problems(
    repo: Path | str, commit: str, quotes: Iterable[tuple[str, str, str]]
) -> list[str]:
    """Report every quote that is not its line of a file at a commit of a clone.

    The file is read with ``git show <commit>:<path>``; nothing from the clone is run. A quote
    must equal its line stripped of surrounding whitespace or, when the stripped line is longer
    than the quote cap, be a contiguous part of it.

    Args:
        repo: The clone.
        commit: The commit to read.
        quotes: ``(label, locator, quote)`` for each quote, the locator as ``path:line``.
    """
    repo = Path(repo)
    problems = []
    files: dict[str, list[str] | None] = {}
    if not (repo / ".git").exists():
        return [f"{label}: no clone at {repo}" for label, _, _ in quotes]
    for label, locator, quote in quotes:
        match = _CODE_LOCATOR.fullmatch(locator)
        if match is None:
            problems.append(f"{label}: the locator {locator!r} is not path:line")
            continue
        path, number = match["path"], int(match["line"])
        if path not in files:
            files[path] = _show(repo, commit, path)
        lines = files[path]
        if lines is None:
            problems.append(f"{label}: cannot read {path} at {commit}")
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
