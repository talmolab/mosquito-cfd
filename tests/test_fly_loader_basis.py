"""The basis test: every loader result field has a unit and a basis that resolves.

Spec requirement: "Loaded arrays carry their unit, the basis for that unit, and their provenance"
(add-fly-data-loaders), scenarios "The committed loaders' bases are complete and resolve" and
"Bad bases are reported". The bad bases are checked on synthetic tables here; the committed
loaders are discovered by the mixin.
"""

from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
import pkgutil
import types
from collections.abc import Iterable, Mapping
from types import MappingProxyType

import numpy as np
import pytest

from mosquito_cfd.fly import checks, inventory, registry
from mosquito_cfd.fly.checks import Condition, Definition, Settles, Value
from mosquito_cfd.fly.paths import REPO_DATA_DIR
from mosquito_cfd.fly.results import LoadedResult, is_result_class

# The result classes the committed loaders define, as "module.Class". Each loader's (a) commit
# adds its classes here.
EXPECTED_RESULT_CLASSES: set[str] = {
    "mosquito_cfd.fly.load_flybody.FlybodyClip",
    "mosquito_cfd.fly.load_flybody.FlybodyClips",
    "mosquito_cfd.fly.load_flybody.FlybodyTypeIndices",
    "mosquito_cfd.fly.load_muijres_s1.MuijresS1",
    "mosquito_cfd.fly.load_muijres_s1.S1Expansion",
    "mosquito_cfd.fly.load_muijres_s1.S1ForceModulations",
    "mosquito_cfd.fly.load_muijres_s1.S1PitchModulations",
    "mosquito_cfd.fly.load_muijres_s1.S1RollModulations",
    "mosquito_cfd.fly.load_muijres_s1.S1Sequence",
    "mosquito_cfd.fly.load_muijres_s1.S1Settings",
    "mosquito_cfd.fly.load_muijres_s1.S1WingModel",
}

PREFIXES = ("file", "field_unit", "statement", "check", "unresolved")


# ----------------------------------------------------------------------------------------------
# Discovery and the basis check
# ----------------------------------------------------------------------------------------------


def result_classes(modules: Iterable[types.ModuleType]) -> tuple[list[type], list[str]]:
    """Return the result classes the modules define, and every frozen dataclass not on the mixin.

    Args:
        modules: The ``load_*`` modules.
    """
    found: list[type] = []
    problems: list[str] = []
    for module in modules:
        for _, candidate in inspect.getmembers(module, inspect.isclass):
            if candidate.__module__ != module.__name__:
                continue
            if is_result_class(candidate):
                found.append(candidate)
            elif (
                dataclasses.is_dataclass(candidate)
                and candidate.__dataclass_params__.frozen
            ):
                problems.append(
                    f"{module.__name__}.{candidate.__qualname__} is a frozen dataclass not built "
                    "on LoadedResult"
                )
    return sorted(found, key=_name), problems


def _name(cls: type) -> str:
    return f"{cls.__module__}.{cls.__qualname__}"


def loader_modules(package: str = "mosquito_cfd.fly") -> list[types.ModuleType]:
    found = importlib.import_module(package)
    return [
        importlib.import_module(f"{package}.{info.name}")
        for info in pkgutil.iter_modules(found.__path__)
        if info.name.startswith("load_")
    ]


def _unit(unit: str) -> str:
    return registry.normalise_unit(unit)


def _file_problem(
    cls: type, field: str, path: str, inventories: Mapping[str, Mapping]
) -> str | None:
    origin = cls.FILE_OF.get(field)
    if origin is None:
        return "has a file: basis but no FILE_OF entry naming its file"
    entry = inventory.file_entry(
        inventories.get(origin.get("source_id"), {}), origin.get("file")
    )
    member = origin.get("member")
    if entry is not None and member:
        entry = inventory.member_entry(entry, member)
    nodes = [] if entry is None else entry.get("nodes", [])
    node = next((n for n in nodes if n.get("path") == path), None)
    if node is None:
        return f"names {path!r}, which the inventory of its file lacks"
    units = inventory.unit_attributes(node)
    if not units:
        return f"names {path!r}, whose node has no unit attribute"
    if any(_unit(str(stated)) != _unit(cls.UNITS[field]) for stated in units.values()):
        return f"names {path!r}, whose unit attribute differs from UNITS"
    return None


def _check_problem(
    cls: type,
    field: str,
    check_id: str,
    records: Mapping[str, Mapping],
    definitions: Mapping[str, Definition],
) -> str | None:
    record = records.get(check_id)
    if record is None:
        return f"names check {check_id!r}, which has no committed record"
    if record.get("result") != "pass":
        return f"names check {check_id!r}, whose committed result is {record.get('result')!r}"
    definition = definitions.get(check_id)
    if definition is None:
        return f"names check {check_id!r}, which is not defined"
    settled = [
        s for s in definition.settles if s.result_class is cls and s.field == field
    ]
    if not settled:
        return f"names check {check_id!r}, whose definition does not list it"
    wanted = _unit(cls.UNITS[field])
    for entry in settled:
        if entry.unit is not None:
            if _unit(entry.unit) != wanted:
                return f"names check {check_id!r}, which settles it in another unit"
        else:
            recorded = record.get("values", {}).get(entry.unit_value)
            if not isinstance(recorded, str):
                return (
                    f"names check {check_id!r}, whose record lacks the unit value "
                    f"{entry.unit_value!r}"
                )
            if _unit(recorded) != wanted:
                return (
                    f"names check {check_id!r}, whose record holds another unit string"
                )
    return None


def basis_problems(
    classes: Iterable[type],
    *,
    field_units: Mapping[str, object],
    statements: Mapping[str, object],
    findings: Mapping[str, str],
    records: Mapping[str, Mapping],
    definitions: Mapping[str, Definition],
    inventories: Mapping[str, Mapping],
) -> list[str]:
    """Return every unit or basis problem of the result classes, each naming its field.

    Args:
        classes: The result classes.
        field_units: The registry's ``FieldUnit`` entries by name.
        statements: The registry's statements by name.
        findings: Each finding's committed status, by id.
        records: The committed check records, by id.
        definitions: The check definitions, by id.
        inventories: The inventories, by source id.
    """
    problems: list[str] = []
    for cls in classes:
        fields = cls.array_fields()
        for table in ("UNITS", "BASIS"):
            declared = getattr(cls, table)
            problems += [
                f"{cls.__qualname__}.{field}: has no {table} entry"
                for field in fields
                if field not in declared
            ]
            problems += [
                f"{cls.__qualname__}.{key}: is a {table} key but not an array field"
                for key in declared
                if key not in fields
            ]
        for field in fields:
            if field not in cls.UNITS or field not in cls.BASIS:
                continue
            problem = _field_problem(
                cls,
                field,
                field_units=field_units,
                statements=statements,
                findings=findings,
                records=records,
                definitions=definitions,
                inventories=inventories,
            )
            if problem is not None:
                problems.append(f"{cls.__qualname__}.{field}: {problem}")
    return problems


def _field_problem(cls: type, field: str, **tables: Mapping) -> str | None:
    unit = cls.UNITS[field]
    basis = cls.BASIS[field]
    if unit != "1" and unit.strip() not in registry.UNIT_ALIASES:
        return f"unit {unit!r} is not one the registry accepts"
    if basis == "index":
        return (
            None if unit == "1" else f"has the index basis with unit {unit!r}, not '1'"
        )
    prefix, _, name = basis.partition(":")
    if prefix not in PREFIXES or name == "":
        return f"basis {basis!r} has an unknown prefix"
    if prefix == "file":
        return _file_problem(cls, field, name, tables["inventories"])
    if prefix == "field_unit":
        if name not in tables["field_units"]:
            return f"names FieldUnit {name!r}, which does not exist"
        return None
    if prefix == "statement":
        statement = tables["statements"].get(name)
        if statement is None:
            return f"names statement {name!r}, which does not exist"
        if statement.reading == registry.NOT_STATED:
            return f"names statement {name!r}, which is read as not stated"
        return None
    if prefix == "check":
        return _check_problem(
            cls, field, name, tables["records"], tables["definitions"]
        )
    status = tables["findings"].get(name)
    if status != "unresolved":
        return f"names finding {name!r}, whose status is {status!r}, not unresolved"
    return None


def committed_tables() -> dict[str, Mapping]:
    """The registry, findings, check records, definitions and inventories, as committed."""
    checks.discover()
    findings = json.loads((REPO_DATA_DIR / "findings.json").read_text(encoding="utf-8"))
    results = json.loads(checks.RESULTS_PATH.read_text(encoding="utf-8"))
    return {
        "field_units": registry.FIELD_UNITS,
        "statements": registry.STATEMENTS,
        "findings": {f["id"]: f["status"] for f in findings["findings"]},
        "records": {r["id"]: r for r in results["checks"]},
        "definitions": {
            check_id: checks.DEFINED[check_id] for check_id in checks.DEFINED
        },
        "inventories": inventory.load_inventories(),
    }


# ----------------------------------------------------------------------------------------------
# The committed loaders
# ----------------------------------------------------------------------------------------------


def test_the_discovered_result_classes_are_the_expected_ones():
    classes, problems = result_classes(loader_modules())
    assert problems == []
    assert {_name(cls) for cls in classes} == EXPECTED_RESULT_CLASSES


def test_the_committed_bases_are_complete_and_resolve():
    classes, _ = result_classes(loader_modules())
    assert basis_problems(classes, **committed_tables()) == []


# ----------------------------------------------------------------------------------------------
# Bad bases, on synthetic tables
# ----------------------------------------------------------------------------------------------


def _result_class(name, units, basis, file_of=None, fields=("angle",)):
    return dataclasses.make_dataclass(
        name,
        [(field, np.ndarray) for field in fields],
        bases=(LoadedResult,),
        frozen=True,
        namespace={
            "UNITS": MappingProxyType(units),
            "BASIS": MappingProxyType(basis),
            "FILE_OF": MappingProxyType(file_of or {}),
        },
    )


@dataclasses.dataclass(frozen=True)
class Graded(LoadedResult):
    angle: np.ndarray
    UNITS = MappingProxyType({"angle": "rad"})
    BASIS = MappingProxyType({"angle": "check:c_pass"})


@dataclasses.dataclass(frozen=True)
class Chosen(LoadedResult):
    angle: np.ndarray
    UNITS = MappingProxyType({"angle": "rad"})
    BASIS = MappingProxyType({"angle": "check:c_candidate"})


def _definition(check_id, settles, *, kind="pass-fail", role="convention", values=()):
    return Definition(
        id=check_id,
        kind=kind,
        role=role,
        conditions=(Condition("agree", "within 0.1", numeric=True),),
        values=tuple(values),
        settles=tuple(settles),
        inputs=(),
        test=f"tests/test_x.py::test_{check_id}_on_data",
        function=lambda: None,
    )


def _record(result, values=None):
    return {"result": result, "values": values or {}}


FILE_ORIGIN = {"source_id": "src", "file": "a.h5"}
MEMBER_ORIGIN = {"source_id": "src", "file": "c.zip", "member": "m.h5"}


def synthetic_tables(extra_definitions=()):
    definitions = {
        "c_pass": _definition("c_pass", [Settles(Graded, "angle", unit="rad")]),
        "c_candidate": _definition(
            "c_candidate",
            [Settles(Chosen, "angle", unit_value="unit_k")],
            values=[Value("unit_k", 0.0)],
        ),
        "c_fail": _definition("c_fail", []),
        "c_report": _definition("c_report", [], kind="report", role="report"),
        "c_other": _definition("c_other", [Settles(Graded, "angle", unit="rad")]),
    }
    definitions.update({d.id: d for d in extra_definitions})
    return {
        "field_units": {"fu_angle": object()},
        "statements": {
            "st_ok": types.SimpleNamespace(reading="radians"),
            "st_not_stated": types.SimpleNamespace(reading=registry.NOT_STATED),
        },
        "findings": {"f_open": "unresolved", "f_done": "confirmed"},
        "records": {
            "c_pass": _record("pass"),
            "c_candidate": _record("pass", {"unit_k": "rad"}),
            "c_fail": _record("fail"),
            "c_report": _record("report"),
            "c_other": _record("pass"),
        },
        "definitions": definitions,
        "inventories": {
            "src": {
                "files": [
                    {
                        "name": "a.h5",
                        "nodes": [
                            {"path": "/angle", "attrs": {"units": "rad"}},
                            {"path": "/bare", "attrs": {}},
                            {"path": "/degrees", "attrs": {"Units": "deg"}},
                        ],
                    },
                    {
                        "name": "b.h5",
                        "nodes": [{"path": "/elsewhere", "attrs": {"units": "rad"}}],
                    },
                    {
                        "name": "c.zip",
                        "members": [
                            {
                                "path": "m.h5",
                                "nodes": [{"path": "/inner", "attrs": {"unit": "rad"}}],
                            }
                        ],
                    },
                ]
            }
        },
    }


GOOD_BASES = [
    pytest.param("rad", "file:/angle", FILE_ORIGIN, id="file"),
    pytest.param("rad", "file:/inner", MEMBER_ORIGIN, id="file-member"),
    pytest.param("rad", "field_unit:fu_angle", None, id="field-unit"),
    pytest.param("rad", "statement:st_ok", None, id="statement"),
    pytest.param("rad", "unresolved:f_open", None, id="unresolved"),
    pytest.param("1", "index", None, id="index"),
]


@pytest.mark.parametrize(("unit", "basis", "file_of"), GOOD_BASES)
def test_good_bases_resolve(unit, basis, file_of):
    cls = _result_class(
        "Good",
        {"angle": unit},
        {"angle": basis},
        {"angle": file_of} if file_of else None,
    )
    assert basis_problems([cls], **synthetic_tables()) == []


def test_checked_bases_resolve():
    assert basis_problems([Graded, Chosen], **synthetic_tables()) == []


BAD_BASES = [
    pytest.param("rad", "guess:x", None, "unknown prefix", id="unknown-prefix"),
    pytest.param("rad", "check:", None, "unknown prefix", id="empty-name"),
    pytest.param("rad", "check:c_fail", None, "result is 'fail'", id="failed-check"),
    pytest.param(
        "rad", "check:c_report", None, "result is 'report'", id="report-check"
    ),
    pytest.param(
        "rad", "check:c_missing", None, "no committed record", id="missing-check"
    ),
    pytest.param(
        "rad", "check:c_other", None, "does not list it", id="check-not-listing"
    ),
    pytest.param("m", "index", None, "index basis", id="index-with-a-unit"),
    pytest.param(
        "rad", "field_unit:fu_missing", None, "FieldUnit", id="missing-field-unit"
    ),
    pytest.param(
        "rad", "statement:st_missing", None, "does not exist", id="missing-statement"
    ),
    pytest.param("rad", "statement:st_not_stated", None, "not stated", id="not-stated"),
    pytest.param("rad", "file:/missing", FILE_ORIGIN, "lacks", id="file-path-missing"),
    pytest.param(
        "rad", "file:/elsewhere", FILE_ORIGIN, "lacks", id="file-in-another-file"
    ),
    pytest.param(
        "rad", "file:/inner", FILE_ORIGIN, "lacks", id="member-path-in-the-archive"
    ),
    pytest.param(
        "rad", "file:/bare", FILE_ORIGIN, "no unit attribute", id="file-without-unit"
    ),
    pytest.param("rad", "file:/degrees", FILE_ORIGIN, "differs", id="file-other-unit"),
    pytest.param("rad", "file:/angle", None, "FILE_OF", id="file-without-origin"),
    pytest.param(
        "rad", "unresolved:f_done", None, "'confirmed'", id="confirmed-finding"
    ),
    pytest.param("rad", "unresolved:f_missing", None, "None", id="missing-finding"),
    pytest.param(
        "furlong", "unresolved:f_open", None, "not one the registry", id="bad-unit"
    ),
]


@pytest.mark.parametrize(("unit", "basis", "file_of", "message"), BAD_BASES)
def test_bad_bases_are_reported_naming_the_field(unit, basis, file_of, message):
    cls = _result_class(
        "Bad",
        {"angle": unit},
        {"angle": basis},
        {"angle": file_of} if file_of else None,
    )
    problems = basis_problems([cls], **synthetic_tables())
    assert len(problems) == 1, problems
    assert problems[0].startswith("Bad.angle: ") and message in problems[0], problems


def test_a_check_settling_the_field_in_another_unit_is_reported():
    other = _definition("c_pass", [Settles(Graded, "angle", unit="deg")])
    problems = basis_problems([Graded], **synthetic_tables([other]))
    assert problems == [
        "Graded.angle: names check 'c_pass', which settles it in another unit"
    ]


@pytest.mark.parametrize(
    ("values", "message"),
    [
        pytest.param({"unit_k": "deg"}, "another unit string", id="other-unit-string"),
        pytest.param({}, "lacks the unit value", id="value-missing"),
    ],
)
def test_a_candidate_check_is_read_from_its_record(values, message):
    tables = synthetic_tables()
    tables["records"]["c_candidate"] = _record("pass", values)
    problems = basis_problems([Chosen], **tables)
    assert len(problems) == 1 and message in problems[0], problems


def test_missing_and_extra_table_entries_are_reported():
    cls = _result_class(
        "Partial",
        {"angle": "rad", "extra": "rad"},
        {"rate": "unresolved:f_open"},
        fields=("angle", "rate"),
    )
    problems = basis_problems([cls], **synthetic_tables())
    assert problems == [
        "Partial.rate: has no UNITS entry",
        "Partial.extra: is a UNITS key but not an array field",
        "Partial.angle: has no BASIS entry",
    ]


def test_a_frozen_dataclass_off_the_mixin_is_reported():
    module = types.ModuleType("load_synthetic")

    @dataclasses.dataclass(frozen=True)
    class Off:
        angle: np.ndarray

    @dataclasses.dataclass
    class Mutable:
        angle: np.ndarray

    Good = _result_class("Good", {"angle": "1"}, {"angle": "index"})
    for cls in (Off, Mutable, Good):
        cls.__module__ = module.__name__
        setattr(module, cls.__name__, cls)
    module.Imported = Graded
    classes, problems = result_classes([module])
    assert classes == [Good]
    assert problems == [
        "load_synthetic.test_a_frozen_dataclass_off_the_mixin_is_reported.<locals>.Off is a "
        "frozen dataclass not built on LoadedResult"
    ]
