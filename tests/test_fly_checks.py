"""Tests for the fly checks framework (add-fly-data-loaders, group 3).

Spec requirements: "Checks are defined functions with synthetic pass, fail and boundary cases"
and the result-class rules of "Loaded arrays carry their unit, the basis for that unit, and their
provenance". Synthetic checks are recorded into their own registry objects, never
``checks.DEFINED``; synthetic result classes are defined here.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import importlib
import json
import os
import subprocess
import sys
import tempfile
import uuid
import zipfile
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType

import _fly_s1_synthetic as syn
import numpy as np
import numpy.typing as npt
import pytest
from _fly_check_cases import (
    CASES,
    Case,
    _same_value,
    coverage_problems,
    outcome_problem,
    registry_in_place,
)

from mosquito_cfd.fly import checks, registry, results, sources, units
from mosquito_cfd.fly.checks import Condition, Outcome, Settles, Value
from mosquito_cfd.fly.results import LoadedResult

# The family modules ``checks.discover`` must find. Each family's PR adds its module here.
EXPECTED_CHECK_MODULES: set[str] = {"checks_flybody", "checks_muijres_s1"}


# ----------------------------------------------------------------------------------------------
# Synthetic result classes
# ----------------------------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Sample(LoadedResult):
    UNITS = {"angle": "rad", "rate": "Hz"}
    BASIS = {"angle": "index", "rate": "index"}

    angle: np.ndarray
    rate: np.ndarray
    labels: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class UnitsListTheLabels(LoadedResult):
    # UNITS names a tuple field and leaves out an array field: array fields come from the
    # annotations, never from UNITS.
    UNITS = {"angle": "rad", "labels": "1"}
    BASIS = {"angle": "index"}

    angle: np.ndarray
    rate: np.ndarray
    labels: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class NotOnTheMixin:
    UNITS = {"angle": "rad"}

    angle: np.ndarray


def test_array_fields_are_the_fields_annotated_ndarray():
    sample = Sample(angle=np.array([0.5, -0.25]), rate=np.array(2.0), labels=("a", "b"))
    assert sample.rate.shape == ()
    assert Sample.array_fields() == ("angle", "rate")
    assert UnitsListTheLabels.array_fields() == ("angle", "rate")


@pytest.mark.parametrize(
    "annotation",
    [
        pytest.param("npt.NDArray[np.float64]", id="ndarray-alias"),
        pytest.param("np.ndarray | None", id="optional"),
        pytest.param("tuple[np.ndarray, ...]", id="tuple-of-arrays"),
        pytest.param("Mapping[str, np.ndarray]", id="mapping-of-arrays"),
    ],
)
def test_an_array_annotated_other_than_ndarray_is_refused(annotation):
    namespace = {"np": np, "npt": npt, "Mapping": Mapping}
    cls = dataclasses.make_dataclass(
        "Loose",
        [("angle", np.ndarray), ("rate", eval(annotation, namespace))],
        bases=(LoadedResult,),
        frozen=True,
    )
    with pytest.raises(TypeError, match=r"Loose\.rate is annotated"):
        cls.array_fields()


def test_fields_holding_no_array_are_not_array_fields():
    cls = dataclasses.make_dataclass(
        "Labelled",
        [("angle", np.ndarray), ("labels", tuple[str, ...]), ("count", int)],
        bases=(LoadedResult,),
        frozen=True,
    )
    assert cls.array_fields() == ("angle",)


def test_array_fields_need_a_dataclass():
    class Plain(LoadedResult):
        angle: np.ndarray

    with pytest.raises(TypeError, match="Plain is not a dataclass"):
        Plain.array_fields()


def test_is_result_class():
    assert results.is_result_class(Sample)
    assert not results.is_result_class(NotOnTheMixin)
    assert not results.is_result_class(LoadedResult)
    assert not results.is_result_class(Sample(np.zeros(1), np.zeros(()), ()))


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add("." * node.level + (node.module or ""))
            found |= {f"{node.module}.{alias.name}" for alias in node.names}
    return found


def test_results_imports_no_checks_or_loader_module():
    imported = _imports(Path(results.__file__))
    assert not [
        name
        for name in imported
        if name.rsplit(".", 1)[-1].startswith(("checks", "load_", "registered_checks"))
    ]


# ----------------------------------------------------------------------------------------------
# Definitions
# ----------------------------------------------------------------------------------------------

TEST = "tests/test_demo.py::test_demo_on_data"


def _define(into, check_id="demo_check", **changes):
    arguments = {
        "kind": "pass-fail",
        "role": "internal",
        "test": TEST,
        "conditions": [Condition("agree", "within 0.1", numeric=True)],
        "values": [Value("x", 1e-9), Value("unit_x", 0.0)],
        "settles": [],
        "into": into,
    }
    arguments.update(changes)

    @checks.check(check_id, **arguments)
    def demo(**_inputs):
        return Outcome("pass", {})

    return demo


def test_a_definition_is_recorded_in_its_registry_object_only():
    before = list(checks.DEFINED)
    own = checks.Checks()
    function = _define(
        own,
        settles=[
            Settles(Sample, "angle", unit="rad"),
            Settles(Sample, "rate", unit_value="unit_x", grades="unit"),
        ],
    )
    definition = own["demo_check"]
    assert definition.function is function
    assert definition.module == __name__
    assert (definition.kind, definition.role, definition.test) == (
        "pass-fail",
        "internal",
        TEST,
    )
    assert [s.field for s in definition.settles] == ["angle", "rate"]
    assert list(own) == ["demo_check"]
    assert list(checks.DEFINED) == before


def test_a_duplicate_id_is_refused_within_one_registry_object_only():
    own = checks.Checks()
    _define(own)
    with pytest.raises(ValueError, match="'demo_check' is already defined"):
        _define(own)
    other = checks.Checks()
    _define(other)
    assert list(other) == ["demo_check"]


@pytest.mark.parametrize(
    ("settles", "kind_role", "reason"),
    [
        (Settles(NotOnTheMixin, "angle", unit="rad"), None, "not a dataclass built on"),
        (Settles(Sample, "missing", unit="rad"), None, "no array field 'missing'"),
        (Settles(Sample, "labels", unit="1"), None, "no array field 'labels'"),
        (
            Settles(Sample, "angle", unit="rad", unit_value="unit_x"),
            None,
            "exactly one",
        ),
        (Settles(Sample, "angle"), None, "exactly one"),
        (Settles(Sample, "angle", unit="deg"), None, "not the class's UNITS entry"),
        (
            Settles(Sample, "angle", unit_value="unit_y"),
            None,
            "'unit_y' is not a value",
        ),
        (Settles(Sample, "angle", unit="rad", grades="sign"), None, "grades"),
        (
            Settles(Sample, "angle", unit="rad"),
            ("report", "report"),
            "a report check settles no field",
        ),
    ],
    ids=[
        "class not on the mixin",
        "missing field",
        "tuple field",
        "both unit and value name",
        "neither unit nor value name",
        "unit other than UNITS",
        "unrecorded value name",
        "unknown grade",
        "report check",
    ],
)
def test_bad_settled_fields_are_refused_when_the_check_is_defined(
    settles, kind_role, reason
):
    own = checks.Checks()
    changes = {"settles": [settles]}
    if kind_role is not None:
        changes.update(kind=kind_role[0], role=kind_role[1], conditions=[])
    with pytest.raises(ValueError) as caught:
        _define(own, **changes)
    message = str(caught.value)
    assert "'demo_check'" in message
    assert repr(settles.field) in message
    assert reason in message
    assert list(own) == []


def test_a_unit_is_compared_after_normalising():
    own = checks.Checks()
    _define(own, settles=[Settles(Sample, "rate", unit="hertz")])
    assert own["demo_check"].settles[0].unit == "hertz"


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"kind": "graded"}, "kind"),
        ({"role": "validation"}, "role"),
        ({"role": "report"}, "role report"),
        ({"kind": "report", "role": "internal", "conditions": []}, "role report"),
        ({"kind": "report", "role": "report"}, "no conditions"),
        ({"inputs": ["length"]}, "required inputs"),
        ({"test": "tests/test_demo.py"}, "node id"),
        ({"values": [Value("x", 1e-9), Value("x", 0.0)]}, "value name"),
        ({"values": [Value("x", -1.0)]}, "tolerance"),
        ({"values": [Value("x", float("nan"))]}, "tolerance"),
        ({"values": [Value("x", True)]}, "tolerance"),
        (
            {"conditions": [Condition("a", "1", True), Condition("a", "2", True)]},
            "condition name",
        ),
        ({"conditions": [Condition("a", "1", True, bounds=0)]}, "bound"),
        ({"conditions": []}, "at least one condition"),
        ({"values": [Value("x", 1e-9, exact=True)]}, "exact, so its tolerance is 0"),
    ],
)
def test_malformed_definitions_are_refused(changes, reason):
    own = checks.Checks()
    with pytest.raises(ValueError, match=reason):
        _define(own, **changes)


def test_discover_finds_exactly_the_expected_check_modules():
    found = checks.discover()
    assert set(found) == {f"mosquito_cfd.fly.{name}" for name in EXPECTED_CHECK_MODULES}
    assert {checks.DEFINED[i].module for i in checks.DEFINED} <= set(found)


# ----------------------------------------------------------------------------------------------
# The case table: coverage and the runner, on synthetic checks
# ----------------------------------------------------------------------------------------------

SYNTHETIC = checks.Checks()


@checks.check(
    "demo_agree",
    kind="pass-fail",
    role="internal",
    test=TEST,
    conditions=[
        Condition("agree", "within 0.1 of 1", numeric=True),
        Condition("band", "at least 2, and at most 5", numeric=True, bounds=2),
        Condition("count", "exactly three items", numeric=False),
    ],
    values=[Value("x", 1e-9), Value("n", 0.0)],
    into=SYNTHETIC,
)
def demo_agree(x, y, n):
    failed = []
    if abs(x - 1.0) > 0.1:
        failed.append("agree")
    if not 2.0 <= y <= 5.0:
        failed.append("band")
    if n != 3:
        failed.append("count")
    return Outcome("fail" if failed else "pass", {"x": x, "n": n}, tuple(failed))


@checks.check(
    "demo_report",
    kind="report",
    role="report",
    test=TEST,
    values=[Value("area", 1e-9)],
    inputs=["length"],
    into=SYNTHETIC,
)
def demo_report(length=None, width=1.0):
    if length is None:
        raise ValueError("the required input length is missing")
    return Outcome("report", {"area": length * width})


def _agree(x=1.0, y=3.0, n=3):
    return lambda: {"x": x, "y": y, "n": n}


GOOD_CASES = [
    Case("demo_agree", "pass", _agree()),
    Case("demo_agree", "fail:agree", _agree(x=2.0)),
    Case("demo_agree", "inside:agree", _agree(x=1.09)),
    Case("demo_agree", "outside:agree", _agree(x=1.11)),
    Case("demo_agree", "fail:band", _agree(y=9.0)),
    Case("demo_agree", "inside:band:1", _agree(y=2.01)),
    Case("demo_agree", "outside:band:1", _agree(y=1.99)),
    Case("demo_agree", "inside:band:2", _agree(y=4.99)),
    Case("demo_agree", "outside:band:2", _agree(y=5.01)),
    Case("demo_agree", "fail:count", _agree(n=2)),
    Case("demo_report", "pass", lambda: {"length": 2.0, "width": 3.0}, {"area": 6.0}),
    Case("demo_report", "fail:length", lambda: {"width": 3.0}),
]


def test_a_complete_case_table_has_no_problems():
    assert coverage_problems(SYNTHETIC, GOOD_CASES) == []
    assert [outcome_problem(SYNTHETIC[c.check], c) for c in GOOD_CASES] == [None] * len(
        GOOD_CASES
    )


@pytest.mark.parametrize(
    ("check_id", "label"),
    [
        ("demo_agree", "pass"),
        ("demo_agree", "fail:count"),
        ("demo_agree", "inside:agree"),
        ("demo_agree", "outside:agree"),
        ("demo_agree", "inside:band:2"),
        ("demo_agree", "outside:band:1"),
        ("demo_report", "pass"),
        ("demo_report", "fail:length"),
    ],
)
def test_a_missing_case_is_reported(check_id, label):
    cases = [c for c in GOOD_CASES if (c.check, c.label) != (check_id, label)]
    assert coverage_problems(SYNTHETIC, cases) == [f"{check_id}: no {label!r} case"]


def test_a_condition_without_a_numeric_tolerance_needs_no_boundary_cases():
    labels = {c.label for c in GOOD_CASES if c.check == "demo_agree"}
    assert not {label for label in labels if label.endswith(":count")} - {"fail:count"}
    assert coverage_problems(SYNTHETIC, GOOD_CASES) == []


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        (Case("demo_nosuch", "pass", _agree()), "no defined check"),
        (Case("demo_agree", "fail:nosuch", _agree()), "not a condition or input"),
        (Case("demo_report", "fail:width", _agree()), "not a condition or input"),
        (Case("demo_agree", "inside:count", _agree()), "no numeric tolerance"),
        (Case("demo_agree", "inside:band", _agree()), "needs a bound"),
        (Case("demo_agree", "outside:band:3", _agree()), "needs a bound"),
        (Case("demo_agree", "inside:agree:1", _agree()), "has one bound"),
        (Case("demo_agree", "inside:nosuch", _agree()), "not a condition"),
        (Case("demo_agree", "edge:agree", _agree()), "not a case label"),
    ],
)
def test_a_case_naming_nothing_is_reported(case, reason):
    problems = coverage_problems(SYNTHETIC, [*GOOD_CASES, case])
    assert len(problems) == 1
    assert reason in problems[0]


@pytest.mark.parametrize(
    "case",
    [
        Case("demo_agree", "pass", _agree(x=2.0)),
        Case("demo_agree", "fail:agree", _agree(n=2)),
        Case("demo_agree", "inside:agree", _agree(x=1.2)),
        Case("demo_agree", "outside:agree", _agree(x=1.0, n=2)),
        Case("demo_agree", "outside:band:2", _agree(y=4.0, n=2)),
        Case(
            "demo_report", "pass", lambda: {"length": 2.0, "width": 3.0}, {"area": 7.0}
        ),
        Case("demo_report", "pass", lambda: {"length": 2.0, "width": 3.0}, None),
        Case("demo_report", "fail:length", lambda: {"length": 2.0}),
        Case("demo_report", "fail:length", lambda: {"length": "two"}),
    ],
    ids=[
        "pass that fails",
        "fail on another condition",
        "inside that fails",
        "outside failing only another condition",
        "outside bound failing only another condition",
        "report values differ",
        "report pass without values",
        "input case that does not raise",
        "input case raising another error",
    ],
)
def test_a_case_whose_outcome_differs_from_its_label_is_reported(case):
    assert outcome_problem(SYNTHETIC[case.check], case) is not None


LISTED = checks.Checks()
LISTED_NAME = "muijres_2014_animal_roll_inertia_normalised"


@checks.check(
    "demo_listed",
    kind="report",
    role="report",
    test=TEST,
    values=[Value("series", 1e-9), Value("read", 1e-9)],
    into=LISTED,
)
def demo_listed(scale=1.0):
    read = checks.registry_value(LISTED_NAME)
    return Outcome("report", {"series": [scale / 3, 2.0], "read": read})


@pytest.mark.parametrize(
    ("scale", "expected", "problem"),
    [
        pytest.param(1.0, [1 / 3, 2.0], False, id="same"),
        pytest.param(1.0 + 1e-14, [1 / 3, 2.0], False, id="within-1e-12"),
        pytest.param(1.0 + 1e-9, [1 / 3, 2.0], True, id="member-differs"),
        pytest.param(1.0, [1 / 3], True, id="shorter"),
        pytest.param(1.0, 1 / 3, True, id="not-a-list"),
    ],
)
def test_a_list_value_is_compared_member_by_member(scale, expected, problem):
    value = registry.SOURCED[LISTED_NAME].value
    case = Case(
        "demo_listed",
        "pass",
        lambda: {"scale": scale},
        {"series": expected, "read": float(value)},
    )
    assert (outcome_problem(LISTED["demo_listed"], case) is not None) is problem


@pytest.mark.parametrize(
    ("recorded", "hand"),
    [
        pytest.param("a", ["a"], id="sequence-for-a-list"),
        pytest.param(["a"], "a", id="list-for-a-sequence"),
        pytest.param("1.0", 1.0, id="text-for-a-float"),
        pytest.param(Fraction(1), 1.0, id="fraction-for-a-float"),
    ],
)
def test_a_value_of_another_kind_is_never_the_same(recorded, hand):
    assert _same_value(recorded, hand) is False


def test_a_case_s_registry_is_read_while_it_runs_and_restored_after():
    saved = registry.SOURCED
    case = Case(
        "demo_listed",
        "pass",
        lambda: {},
        {"series": [1 / 3, 2.0], "read": 4.5},
        sourced=lambda: syn.sourced(**{LISTED_NAME: {"value": 4.5, "quote": "4.5"}}),
    )
    assert outcome_problem(LISTED["demo_listed"], case) is None
    assert registry.SOURCED is saved
    # Restored when the check raises, too.
    with pytest.raises(ZeroDivisionError), registry_in_place({}):
        1 / 0
    assert registry.SOURCED is saved


# ----------------------------------------------------------------------------------------------
# The real case table
# ----------------------------------------------------------------------------------------------


def test_every_defined_check_has_its_cases():
    checks.discover()
    assert coverage_problems(checks.DEFINED, CASES) == []


@pytest.mark.parametrize("case", CASES, ids=[f"{c.check}-{c.label}" for c in CASES])
def test_each_case_does_what_its_label_says(case):
    checks.discover()
    assert outcome_problem(checks.DEFINED[case.check], case) is None


# ----------------------------------------------------------------------------------------------
# The loaded session and the import closure (spec: "Tests that read downloaded data skip visibly
# and share one extraction per session")
# ----------------------------------------------------------------------------------------------

# Each import form, at top level and inside a function, reaching load_a and registered_checks.
IMPORT_FORMS = {
    "import_dotted": "import {pkg}.load_a\nimport {pkg}.registered_checks\n",
    "from_package": "from {pkg} import load_a, registered_checks\n",
    "from_dot": "from . import load_a, registered_checks\n",
    "from_dot_module": (
        "from .load_a import LOADER\nfrom .registered_checks import REGISTERED\n"
    ),
}


def _inside_function(source: str) -> str:
    body = "".join(f"    {line}\n" for line in source.splitlines())
    return f"def later():\n{body}    return None\n"


@pytest.fixture
def synthetic_package(tmp_path, monkeypatch):
    """A package of two loaders, a registered list and checks-like modules, by unique name."""
    name = f"fly_synthetic_{uuid.uuid4().hex}"
    root = tmp_path / "packages"
    package = root / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    for loader in ("load_a", "load_b"):
        (package / f"{loader}.py").write_text(
            f"SOURCE_ID = 'source_{loader[-1]}'\n\n\n"
            "def load(source_dir=None, manifest=None, cache=None):\n"
            f"    return ({loader!r}, source_dir, cache)\n\n\nLOADER = load\n",
            encoding="utf-8",
        )
    (package / "registered_checks.py").write_text("REGISTERED = ()\n", encoding="utf-8")
    (package / "helper.py").write_text("from . import load_a\n", encoding="utf-8")
    (package / "via_helper.py").write_text("from . import helper\n", encoding="utf-8")
    (package / "clean.py").write_text(
        "import json\nfrom . import helper_free\n", encoding="utf-8"
    )
    (package / "helper_free.py").write_text("X = 1\n", encoding="utf-8")
    for form, source in IMPORT_FORMS.items():
        text = source.format(pkg=name)
        (package / f"top_{form}.py").write_text(text, encoding="utf-8")
        (package / f"inner_{form}.py").write_text(
            _inside_function(text), encoding="utf-8"
        )
    monkeypatch.syspath_prepend(str(root))
    yield name
    for module in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
        del sys.modules[module]


def test_loaded_session_loads_each_loader_once_keyed_by_module_name(
    tmp_path, synthetic_package
):
    with checks.loaded_session(tmp_path, package=synthetic_package) as session:
        assert session.loaders == ("load_a", "load_b")
        first = session["load_a"]
        assert first == ("load_a", tmp_path / "source_a", session.cache)
        assert session["load_a"] is first
        assert session["load_b"][:2] == ("load_b", tmp_path / "source_b")
        assert session.root == tmp_path
        with pytest.raises(KeyError):
            session["registered_checks"]


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        pytest.param("X = 1\n", "load_c has no LOADER", id="no-loader"),
        pytest.param("LOADER = 'load'\n", "load_c has no LOADER", id="loader-text"),
        pytest.param("LOADER = print\n", "load_c has no SOURCE_ID", id="no-source"),
        pytest.param(
            "LOADER = print\nSOURCE_ID = '../up'\n", "must fully match", id="bad-source"
        ),
    ],
)
def test_loaded_session_reports_a_malformed_loader_module(
    tmp_path, synthetic_package, source, reason
):
    package = Path(importlib.import_module(synthetic_package).__path__[0])
    (package / "load_c.py").write_text(source, encoding="utf-8")
    with checks.loaded_session(tmp_path, package=synthetic_package) as session:
        with pytest.raises(ValueError, match=reason):
            session["load_c"]


def _member_archive(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("a.bin", b"a")
    return path


def test_the_session_closes_its_cache_on_a_normal_exit(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temp"))
    (tmp_path / "temp").mkdir()
    archive = _member_archive(tmp_path / "a.zip")
    with checks.loaded_session(tmp_path) as session:
        extracted = session.cache.member(archive, "a.bin")
        assert extracted.read_bytes() == b"a"
        directory = session.cache.directory
    assert not directory.exists()
    assert list((tmp_path / "temp").iterdir()) == []


def test_the_session_closes_its_cache_when_the_block_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temp"))
    (tmp_path / "temp").mkdir()
    archive = _member_archive(tmp_path / "a.zip")
    with pytest.raises(RuntimeError, match="stop"):
        with checks.loaded_session(tmp_path) as session:
            session.cache.member(archive, "a.bin")
            directory = session.cache.directory
            raise RuntimeError("stop")
    assert not directory.exists()
    assert list((tmp_path / "temp").iterdir()) == []


@pytest.mark.parametrize("placement", ["top", "inner"])
@pytest.mark.parametrize("form", sorted(IMPORT_FORMS))
def test_closure_problems_names_what_each_import_form_reaches(
    synthetic_package, form, placement
):
    module = f"{synthetic_package}.{placement}_{form}"
    assert checks.closure_problems(module, synthetic_package) == [
        f"{synthetic_package}.load_a",
        f"{synthetic_package}.registered_checks",
    ]


def test_closure_problems_follows_a_helper_and_passes_a_clean_module(
    synthetic_package,
):
    assert checks.closure_problems(
        f"{synthetic_package}.via_helper", synthetic_package
    ) == [f"{synthetic_package}.load_a"]
    assert (
        checks.closure_problems(f"{synthetic_package}.clean", synthetic_package) == []
    )
    assert checks.import_closure(f"{synthetic_package}.clean", synthetic_package) == (
        f"{synthetic_package}.clean",
        f"{synthetic_package}.helper_free",
    )


def test_closure_problems_walks_what_the_hash_walks(tmp_path, monkeypatch):
    name = f"fly_walk_{uuid.uuid4().hex}"
    root = tmp_path / "packages"
    inner = root / name / "inner"
    inner.mkdir(parents=True)
    (root / name / "__init__.py").write_text("", encoding="utf-8")
    (inner / "__init__.py").write_text("", encoding="utf-8")
    (inner / "checkslike.py").write_text(f"import {name}.bridge\n", encoding="utf-8")
    (root / name / "bridge.py").write_text(
        f"from {name}.inner import load_x\n", encoding="utf-8"
    )
    (inner / "load_x.py").write_text("LOADER = None\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(root))
    try:
        module = f"{name}.inner.checkslike"
        assert checks.closure_problems(module, f"{name}.inner") == [
            f"{name}.inner.load_x"
        ]
        assert f"{name}.inner.load_x" in checks.hashed_modules(module)
    finally:
        for loaded in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
            del sys.modules[loaded]


def test_the_checks_framework_reaches_no_loader_and_no_registered_list():
    assert checks.closure_problems("mosquito_cfd.fly.checks") == []


# ----------------------------------------------------------------------------------------------
# Results and main (3.1b): a synthetic family package, run through the test seam
# ----------------------------------------------------------------------------------------------

FAMILY_SOURCE = """\
from mosquito_cfd.fly import checks
from mosquito_cfd.fly.checks import Condition, Outcome, Value

DEMO = checks.Checks()
STATE = {{"result": "pass", "values": {{"v": 0.5, "w": 1, "x": 0.5}}, "failed": ()}}


def _read_entry():
    return checks.registry_value({entry!r})


@checks.check(
    "demo_fail",
    kind="pass-fail",
    role="internal",
    test="tests/test_demo.py::test_demo_fail_on_data",
    conditions=[Condition("close", "within 0.1", numeric=True)],
    values=[Value("gap", 1e-6)],
    into=DEMO,
)
def demo_fail(load_a):
    return Outcome("fail", {{"gap": 0.5}}, ("close",))


@checks.check(
    "demo_pass",
    kind="pass-fail",
    role="cross-source",
    test="tests/test_demo.py::test_demo_pass_on_data",
    conditions=[Condition("close", "within 0.1", numeric=True)],
    values=[
        Value("big", 0.0, exact=True),
        Value("count", 0.0),
        Value("label", 0.0),
        Value("series", 1e-6),
        Value("sum", 1e-6),
    ],
    into=DEMO,
)
def demo_pass(load_a, load_b):
    _read_entry()
    return Outcome(
        "pass",
        {{
            "big": 1e6,
            "count": 3,
            "label": "a",
            "series": [1 / 3, 2.0],
            "sum": 0.1 + 0.2,
        }},
    )


@checks.check(
    "demo_report",
    kind="report",
    role="report",
    test="tests/test_demo.py::test_demo_report_on_data",
    values=[Value("called", 0.0), Value("scaled", 0.0, exact=True)],
    into=DEMO,
)
def demo_report(load_a, load_b):
    called = demo_pass(load_a, load_b)
    return Outcome("report", {{"called": called.result, "scaled": 2.0}})


@checks.check(
    "demo_values",
    kind="pass-fail",
    role="internal",
    test="tests/test_demo.py::test_demo_pass_on_data",
    conditions=[Condition("close", "within 0.1", numeric=True)],
    values=[Value("v", 1e-6), Value("w", 0.0), Value("x", 0.0, exact=True)],
    into=DEMO,
)
def demo_values(load_a):
    return Outcome(STATE["result"], dict(STATE["values"]), tuple(STATE["failed"]))
"""

DEMO_TESTS = """\
def test_demo_fail_on_data(fly_loaded):
    pass


def test_demo_pass_on_data(fly_loaded):
    pass


def test_demo_report_on_data(fly_loaded):
    pass
"""

SENTINEL = b"sentinel bytes\n"


def _usable_entry() -> str:
    for name in sorted(registry.SOURCED):
        try:
            registry.value(name)
        except ValueError:
            continue
        return name
    raise AssertionError("no registry entry can be read as a plain number")


@dataclasses.dataclass(frozen=True)
class Provenanced:
    """A stand-in loaded result: only its provenance is read."""

    provenance: tuple


def _manifest_inputs() -> tuple[dict[str, str], dict[str, str]]:
    manifest = sources.load_sources()
    dataset = next(s for s in manifest.values() if s.kind == "dataset" and s.files)
    git = next(s for s in manifest.values() if s.kind == "git")
    listed = dataset.files[0]
    return (
        {"source_id": dataset.id, "file": listed.name, "sha256": listed.sha256},
        {"source_id": git.id, "path": "src/x.py", "commit": git.commit},
    )


@pytest.fixture
def family(tmp_path, monkeypatch):
    """A synthetic family module, its loaders, and a repository root holding its data tests."""
    name = f"fly_family_{uuid.uuid4().hex}"
    root = tmp_path / "packages"
    package = root / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    entry = _usable_entry()
    (package / "checks_demo.py").write_text(
        FAMILY_SOURCE.format(entry=entry), encoding="utf-8"
    )
    for loader in ("load_a", "load_b"):
        (package / f"{loader}.py").write_text(
            f"SOURCE_ID = 'source_{loader[-1]}'\n\n\n"
            "def load(source_dir=None, manifest=None, cache=None):\n"
            "    return None\n\n\nLOADER = load\n",
            encoding="utf-8",
        )
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_demo.py").write_text(DEMO_TESTS, encoding="utf-8")
    monkeypatch.syspath_prepend(str(root))
    module = importlib.import_module(f"{name}.checks_demo")
    file_input, git_input = _manifest_inputs()
    loaded_a = Provenanced((file_input,))
    loaded_b = Provenanced((git_input, file_input))
    loaders = {"load_a": lambda cache: loaded_a, "load_b": lambda cache: loaded_b}
    yield dataclasses.make_dataclass(
        "Family", ["module", "name", "entry", "repo", "loaders", "inputs", "package"]
    )(
        module,
        f"{name}.checks_demo",
        entry,
        repo,
        loaders,
        (file_input, git_input),
        package,
    )
    for loaded in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
        del sys.modules[loaded]


def _run(family, ids, out, loaders=None):
    given = [(family.module.DEMO[i], loaders or family.loaders) for i in ids]
    return checks.main(["--write", "--out", str(out)], checks=given)


def _records(path: Path) -> dict[str, dict]:
    return {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))["checks"]}


def test_a_passing_check_is_recorded_with_its_definition_code_inputs_and_reads(
    tmp_path, family
):
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_report", "demo_pass"], out) == 0
    data = out.read_bytes()
    assert b"\r" not in data
    parsed = json.loads(data.decode("utf-8"))
    assert data.decode("utf-8") == (
        json.dumps(parsed, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    )
    assert parsed["schema"] == 1
    assert [r["id"] for r in parsed["checks"]] == ["demo_pass", "demo_report"]
    record = parsed["checks"][0]
    assert record["kind"] == "pass-fail"
    assert record["role"] == "cross-source"
    assert record["conditions"] == {"close": "within 0.1"}
    assert record["test"] == "tests/test_demo.py::test_demo_pass_on_data"
    assert record["code_sha256"] == checks.code_sha256(
        family.name, ("load_a", "load_b")
    )
    assert record["result"] == "pass"
    assert record["failed"] == []
    assert record["values"] == {
        "big": 1e6,
        "count": 3,
        "label": "a",
        "series": [0.333333333333, 2.0],
        "sum": 0.3,
    }
    file_input, git_input = family.inputs
    assert record["inputs"] == sorted(
        [file_input, git_input], key=lambda item: json.dumps(item, sort_keys=True)
    )
    assert record["registry"] == {family.entry: registry.value(family.entry)}
    report = parsed["checks"][1]
    assert report["result"] == "report"
    assert report["values"] == {"called": "pass", "scaled": 2.0}
    assert report["registry"] == {family.entry: registry.value(family.entry)}


def test_a_failing_check_is_recorded_and_the_command_fails(tmp_path, family):
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_fail", "demo_pass"], out) != 0
    records = _records(out)
    assert records["demo_fail"]["result"] == "fail"
    assert records["demo_fail"]["failed"] == ["close"]
    assert records["demo_pass"]["result"] == "pass"


def test_a_rerun_writes_the_same_bytes(tmp_path, family):
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    assert _run(family, ["demo_pass", "demo_report"], first) == 0
    assert _run(family, ["demo_report", "demo_pass"], second) == 0
    assert first.read_bytes() == second.read_bytes()


def test_a_check_that_raises_writes_nothing_and_cleans_up(
    tmp_path, family, monkeypatch
):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    archive = _member_archive(tmp_path / "member.zip")
    seen = []

    def raising(cache):
        seen.append(cache.members(archive, ["a.bin"])[0])
        assert seen[0].exists()
        raise ValueError("the loader cannot read its file")

    out = tmp_path / "checks.json"
    out.write_bytes(SENTINEL)
    given = [
        (family.module.DEMO["demo_pass"], family.loaders),
        (family.module.DEMO["demo_fail"], {"load_a": raising}),
    ]
    assert checks.main(["--write", "--out", str(out)], checks=given) != 0
    assert out.read_bytes() == SENTINEL
    assert seen and not seen[0].exists()
    assert list(scratch.iterdir()) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "checks.json",
        "member.zip",
        "packages",
        "repo",
        "scratch",
    ]


def test_the_command_refuses_to_run_without_the_data_root(tmp_path):
    out = tmp_path / "checks.json"
    out.write_bytes(SENTINEL)
    committed = checks.RESULTS_PATH.read_bytes()
    environment = {k: v for k, v in os.environ.items() if k != "FLY_DATA_ROOT"}
    run = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "mosquito_cfd.fly.checks",
            "--write",
            "--out",
            str(out),
        ],
        env=environment,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode != 0
    assert "FLY_DATA_ROOT" in run.stderr
    assert out.read_bytes() == SENTINEL
    assert checks.RESULTS_PATH.read_bytes() == committed


def test_the_registered_path_writes_one_record_per_registered_check(
    tmp_path, fly_data_root
):
    # The registered checks read the data, so this test skips without it.
    out = tmp_path / "checks.json"
    code = checks.main(["--write", "--out", str(out)])
    registered = importlib.import_module(
        "mosquito_cfd.fly.registered_checks"
    ).REGISTERED
    records = json.loads(out.read_text(encoding="utf-8"))["checks"]
    assert [r["id"] for r in records] == sorted(registered)
    assert code == (1 if any(r["result"] == "fail" for r in records) else 0)


def test_the_command_needs_write(tmp_path, family):
    with pytest.raises(SystemExit):
        checks.main(["--out", str(tmp_path / "checks.json")], checks=[])


REFUSED_VALUES = [
    pytest.param({"v": float("nan"), "w": 1, "x": 0.5}, "value 'v' is nan", id="nan"),
    pytest.param(
        {"v": float("inf"), "w": 1, "x": 0.5}, "value 'v' is inf", id="infinity"
    ),
    pytest.param({"v": True, "w": 1, "x": 0.5}, "bool", id="bool"),
    pytest.param({"v": np.bool_(False), "w": 1, "x": 0.5}, "bool", id="numpy-bool"),
    pytest.param({"v": [0.5, True], "w": 1, "x": 0.5}, "bool", id="bool-in-list"),
    pytest.param(
        {"v": 0.5, "w": 0.25, "x": 0.5}, "zero tolerance", id="zero-tolerance"
    ),
    pytest.param(
        {"v": 0.5, "w": [1, 0.25], "x": 0.5}, "zero tolerance", id="zero-in-list"
    ),
    pytest.param(
        {"v": 0.5, "w": 1, "x": 0.5, "y": 1}, "does not declare", id="undeclared"
    ),
    pytest.param({"v": 0.5, "w": 1}, "did not record", id="missing"),
    pytest.param({"v": {"a": 1}, "w": 1, "x": 0.5}, "type dict", id="mapping"),
    pytest.param(
        {"v": 0.5, "w": np.timedelta64(5, "ns"), "x": 0.5},
        "timedelta64",
        id="timedelta",
    ),
    pytest.param({"v": [[0.5]], "w": 1, "x": 0.5}, "type list", id="nested-list"),
]


@pytest.mark.parametrize(("values", "message"), REFUSED_VALUES)
def test_values_are_refused_at_write_time(tmp_path, family, capsys, values, message):
    family.module.STATE["values"] = values
    out = tmp_path / "checks.json"
    out.write_bytes(SENTINEL)
    assert _run(family, ["demo_values"], out) != 0
    assert out.read_bytes() == SENTINEL
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"v": 0.5, "w": 1, "x": 0.5}, id="exact-float"),
        pytest.param({"v": np.float64(0.5), "w": np.int64(2), "x": 0.5}, id="numpy"),
        pytest.param({"v": "text", "w": [1, 2], "x": [0.5, "a"]}, id="text-and-lists"),
    ],
)
def test_accepted_values_are_written(tmp_path, family, values):
    family.module.STATE["values"] = values
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_values"], out) == 0
    recorded = _records(out)["demo_values"]["values"]
    assert recorded == json.loads(json.dumps({k: _plain(v) for k, v in values.items()}))


def _plain(value):
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return value.item() if isinstance(value, np.generic) else value


@pytest.mark.parametrize(
    ("result", "failed", "message"),
    [
        pytest.param("pass", ("close",), "names none", id="pass-naming-a-condition"),
        pytest.param("fail", (), "names the conditions", id="fail-naming-none"),
        pytest.param("fail", ("far",), "unknown conditions", id="unknown-condition"),
        pytest.param("report", (), "not one of", id="report-from-pass-fail"),
        pytest.param("fail", ("close", "close"), "twice", id="failed-twice"),
    ],
)
def test_outcomes_that_disagree_with_the_definition_are_refused(
    tmp_path, family, capsys, result, failed, message
):
    family.module.STATE.update(result=result, failed=failed)
    out = tmp_path / "checks.json"
    out.write_bytes(SENTINEL)
    assert _run(family, ["demo_values"], out) != 0
    assert out.read_bytes() == SENTINEL
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    ("provenance", "message"),
    [
        pytest.param((), "carries no provenance", id="none"),
        pytest.param(None, "carries no provenance", id="missing"),
        pytest.param("file-with-commit", "malformed provenance", id="file-with-commit"),
        pytest.param("blob-without-path", "malformed provenance", id="blob-no-path"),
        pytest.param("empty-sha256", "malformed provenance", id="empty-value"),
    ],
)
def test_provenance_is_refused_at_write_time(
    tmp_path, family, capsys, provenance, message
):
    file_input, git_input = family.inputs
    shapes = {
        "file-with-commit": ({**file_input, "commit": ""},),
        "blob-without-path": ({k: v for k, v in git_input.items() if k != "path"},),
        "empty-sha256": ({**file_input, "sha256": ""},),
    }
    if provenance is None:
        result = object()
    else:
        result = Provenanced(shapes.get(provenance, provenance))
    out = tmp_path / "checks.json"
    out.write_bytes(SENTINEL)
    given = [(family.module.DEMO["demo_fail"], {"load_a": lambda cache: result})]
    assert checks.main(["--write", "--out", str(out)], checks=given) != 0
    assert out.read_bytes() == SENTINEL
    assert message in capsys.readouterr().err


def test_each_loader_runs_once_across_the_checks_given_it(tmp_path, family):
    calls = []

    def counted(name, loaded):
        def load(cache):
            calls.append(name)
            return loaded

        return load

    loaders = {
        "load_a": counted("load_a", family.loaders["load_a"](None)),
        "load_b": counted("load_b", family.loaders["load_b"](None)),
    }
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_pass", "demo_report", "demo_fail"], out, loaders) != 0
    assert sorted(calls) == ["load_a", "load_b"]


def test_a_check_whose_parameter_names_no_loader_module_writes_nothing(
    tmp_path, family, capsys
):
    (family.package / "load_b.py").unlink()
    importlib.invalidate_caches()
    out = tmp_path / "checks.json"
    out.write_bytes(SENTINEL)
    assert _run(family, ["demo_pass"], out) != 0
    assert out.read_bytes() == SENTINEL
    assert "loader 'load_b' is no module" in capsys.readouterr().err


def test_an_output_path_that_cannot_be_written_is_reported(tmp_path, family, capsys):
    out = tmp_path / "a-directory"
    out.mkdir()
    assert _run(family, ["demo_pass"], out) != 0
    assert "nothing written to" in capsys.readouterr().err
    assert out.is_dir() and list(out.iterdir()) == []
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".checks-")]


def test_a_check_id_given_twice_is_refused(tmp_path, family, capsys):
    out = tmp_path / "checks.json"
    out.write_bytes(SENTINEL)
    assert _run(family, ["demo_pass", "demo_pass"], out) != 0
    assert out.read_bytes() == SENTINEL
    assert "twice" in capsys.readouterr().err


def test_a_test_id_with_backslashes_is_refused():
    with pytest.raises(ValueError, match="node id"):
        _define(checks.Checks(), test="tests\\test_x.py::test_x_on_data")


# The results check


def _canonical(data) -> str:
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def _by_id(data, check_id):
    return next(r for r in data["checks"] if r["id"] == check_id)


def _file_input(data):
    return next(i for i in _by_id(data, "demo_pass")["inputs"] if "file" in i)


def _git_input(data):
    return next(i for i in _by_id(data, "demo_pass")["inputs"] if "commit" in i)


def _edit_test_file(repo, old, new):
    path = repo / "tests" / "test_demo.py"
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path.write_text(text.replace(old, new), encoding="utf-8")


RESULT_PROBLEMS = {
    "carriage-return": (
        lambda data, family: _canonical(data).replace("\n", "\r\n", 1),
        "carriage return",
    ),
    "indent": (
        lambda data, family: json.dumps(data, sort_keys=True, indent=4) + "\n",
        "canonical serialisation",
    ),
    "code": (
        lambda data, family: _by_id(data, "demo_pass").update(code_sha256="0" * 64),
        "code_sha256 differs",
    ),
    "condition-text": (
        lambda data, family: _by_id(data, "demo_pass")["conditions"].update(
            close="within 0.2"
        ),
        "conditions differs",
    ),
    "kind": (
        lambda data, family: _by_id(data, "demo_pass").update(kind="report"),
        "kind differs",
    ),
    "role": (
        lambda data, family: _by_id(data, "demo_pass").update(role="internal"),
        "role differs",
    ),
    "test-id": (
        lambda data, family: _by_id(data, "demo_pass").update(
            test="tests/test_demo.py::test_demo_fail_on_data"
        ),
        "test differs",
    ),
    "digits": (
        lambda data, family: _by_id(data, "demo_pass")["values"].update(
            sum=0.1234567890123456
        ),
        "12 significant digits",
    ),
    "nan": (
        lambda data, family: _by_id(data, "demo_pass")["values"].update(
            sum=float("nan")
        ),
        "not a finite number",
    ),
    "bool": (
        lambda data, family: _by_id(data, "demo_pass")["values"].update(count=True),
        "is a bool",
    ),
    "undeclared-value": (
        lambda data, family: _by_id(data, "demo_pass")["values"].update(extra=1),
        "not the declared values",
    ),
    "failed-on-a-pass": (
        lambda data, family: _by_id(data, "demo_pass").update(failed=["close"]),
        "result and failed",
    ),
    "windows-path": (
        lambda data, family: _file_input(data).update(file="Z:\\x"),
        "absolute path",
    ),
    "posix-path": (
        lambda data, family: _git_input(data).update(path="/x"),
        "absolute path",
    ),
    "git-commit": (
        lambda data, family: _git_input(data).update(commit="0" * 40),
        "is not the manifest's",
    ),
    "file-sha256": (
        lambda data, family: _file_input(data).update(sha256="0" * 64),
        "SHA-256 other than the manifest's",
    ),
    "unknown-source": (
        lambda data, family: _file_input(data).update(source_id="no_such_source"),
        "names no manifest source",
    ),
    "registry-value": (
        lambda data, family: _by_id(data, "demo_pass")["registry"].update(
            {family.entry: registry.value(family.entry) + 1}
        ),
        "was read as",
    ),
    "test-without-fixture": (
        lambda data, family: _edit_test_file(
            family.repo,
            "def test_demo_pass_on_data(fly_loaded):",
            "def test_demo_pass_on_data(other):",
        ),
        "does not take fly_loaded",
    ),
    "test-function-missing": (
        lambda data, family: _edit_test_file(
            family.repo, "def test_demo_pass_on_data(", "def test_renamed_on_data("
        ),
        "names no top-level function",
    ),
    "test-file-missing": (
        lambda data, family: (family.repo / "tests" / "test_demo.py").unlink(),
        "names no file",
    ),
    "missing-record": (
        lambda data, family: data["checks"].remove(_by_id(data, "demo_report")),
        "'demo_report' has no record",
    ),
    "unregistered-record": (
        lambda data, family: data["checks"].append(
            dict(_by_id(data, "demo_report"), id="demo_values")
        ),
        "'demo_values' has no registered check",
    ),
    "duplicate-id": (
        lambda data, family: data["checks"].append(dict(_by_id(data, "demo_report"))),
        "recorded twice",
    ),
    "unsorted": (
        lambda data, family: data["checks"].reverse(),
        "not sorted by id",
    ),
    "malformed-record": (
        lambda data, family: _by_id(data, "demo_pass").pop("inputs") and None,
        "malformed record",
    ),
    "loader-change": (
        lambda data, family: _append(family.package / "load_a.py", "# changed\n"),
        "code_sha256 differs",
    ),
    "schema-bool": (lambda data, family: data.update(schema=True), "schema 1"),
    "schema-float": (lambda data, family: data.update(schema=1.0), "schema 1"),
    "id-not-text": (
        lambda data, family: _by_id(data, "demo_report").update(id=["demo_report"]),
        "the id is not text",
    ),
    "not-json": (lambda data, family: "{\n", "not JSON"),
    "duplicate-key": (
        lambda data, family: _canonical(data).replace(
            '"schema": 1', '"schema": 1,\n  "schema": 1', 1
        ),
        "duplicate keys",
    ),
    "top-level-keys": (
        lambda data, family: data.update(extra=1),
        "not {schema, checks}",
    ),
    "undefined-id": (
        lambda data, family: data["checks"].append(
            dict(_by_id(data, "demo_report"), id="demo_zzz")
        ),
        "no check of that id is defined",
    ),
    "file-not-in-manifest": (
        lambda data, family: _file_input(data).update(file="nowhere.bin"),
        "is not in the manifest",
    ),
    "file-with-empty-commit": (
        lambda data, family: _file_input(data).update(commit=""),
        "malformed input",
    ),
    "blob-without-path": (
        lambda data, family: _git_input(data).pop("path") and None,
        "malformed input",
    ),
    "blob-of-a-dataset": (
        lambda data, family: _git_input(data).update(
            source_id=_file_input(data)["source_id"]
        ),
        "read as blobs",
    ),
    "file-of-a-git-source": (
        lambda data, family: _file_input(data).update(
            source_id=_git_input(data)["source_id"]
        ),
        "read as blobs",
    ),
    "member-path": (
        lambda data, family: _file_input(data).update(
            member="/abs.bin", member_sha256="0" * 64
        ),
        "absolute path",
    ),
    "inputs-not-a-list": (
        lambda data, family: _by_id(data, "demo_pass").update(inputs={}),
        "inputs is not a list",
    ),
    "registry-not-a-mapping": (
        lambda data, family: _by_id(data, "demo_pass").update(registry=[]),
        "registry is not a mapping",
    ),
    "registry-unreadable": (
        lambda data, family: _by_id(data, "demo_pass")["registry"].update(
            no_such_entry=1.0
        ),
        "cannot be read",
    ),
    "nested-list": (
        lambda data, family: _by_id(data, "demo_pass")["values"].update(series=[[1.0]]),
        "list inside a list",
    ),
    "test-outside-the-repository": (
        lambda data, family: _set_test(data, family, "../outside.py::test_x_on_data"),
        "names no file",
    ),
    "test-absolute": (
        lambda data, family: _set_test(data, family, "C:/x.py::test_x_on_data"),
        "names no file",
    ),
    "test-not-python": (
        lambda data, family: _set_test(data, family, "README.md::test_x_on_data"),
        "names no file",
    ),
    "test-unparsable": (
        lambda data, family: _append(
            family.repo / "tests" / "test_demo.py", "def broken(:\n"
        ),
        "cannot be parsed",
    ),
}


def _append(path: Path, text: str) -> None:
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _set_test(data, family, test):
    """Point a record's test outside the repository; a file there exists, so only the path
    rule can refuse it."""
    (family.repo.parent / "outside.py").write_text(
        "def test_x_on_data(fly_loaded):\n    pass\n", encoding="utf-8"
    )
    (family.repo / "README.md").write_text("# readme\n", encoding="utf-8")
    _by_id(data, "demo_pass").update(test=test)


@pytest.fixture
def recorded(tmp_path, family):
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_fail", "demo_pass", "demo_report"], out) != 0
    return out


def _problems(text, family):
    return checks.results_problems(
        text,
        registered=("demo_fail", "demo_pass", "demo_report"),
        definitions=family.module.DEMO,
        manifest=sources.load_sources(),
        repo_root=family.repo,
    )


def test_recorded_results_have_no_problems(recorded, family):
    assert _problems(recorded.read_text(encoding="utf-8"), family) == []


@pytest.mark.parametrize("problem", sorted(RESULT_PROBLEMS))
def test_the_results_check_reports_each_problem(recorded, family, problem):
    data = json.loads(recorded.read_text(encoding="utf-8"))
    change, message = RESULT_PROBLEMS[problem]
    text = change(data, family)
    if text is None:
        text = _canonical(data)
    problems = _problems(text, family)
    assert any(message in p for p in problems), problems


def test_a_parametrised_test_id_is_matched_on_its_function_name(family):
    good = "tests/test_demo.py::test_demo_pass_on_data[a-b]"
    bad = "tests/test_demo.py::test_missing_on_data[a-b]"
    assert checks._test_problems("r", good, family.repo) == []
    assert checks._test_problems("r", bad, family.repo) == [
        f"r: test {bad!r} names no top-level function"
    ]


def test_the_committed_results_have_no_problems():
    checks.discover()
    registered = importlib.import_module(
        "mosquito_cfd.fly.registered_checks"
    ).REGISTERED
    text = checks.RESULTS_PATH.read_bytes().decode("utf-8")
    assert (
        checks.results_problems(
            text,
            registered=registered,
            definitions=checks.DEFINED,
            manifest=sources.load_sources(),
        )
        == []
    )


# The data tests' rebuild


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        pytest.param({}, None, id="unchanged"),
        pytest.param({"sum": 0.3 + 0.9e-6}, None, id="within-absolute"),
        pytest.param({"big": 1e6 * (1 + 5e-10)}, None, id="within-relative"),
        pytest.param({"sum": 0.3 + 2e-6}, "'sum'", id="beyond"),
        pytest.param({"big": 1e6 * (1 + 2e-9)}, "'big'", id="beyond-relative"),
        pytest.param({"label": "b"}, "'label'", id="text"),
        pytest.param({"series": [0.333333333333]}, "'series'", id="list-length"),
        pytest.param({"count": 4}, "'count'", id="integer"),
    ],
)
def test_a_rebuild_compares_values_within_the_rule(tmp_path, family, change, problem):
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_pass"], out) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    _by_id(data, "demo_pass")["values"].update(change)
    out.write_text(_canonical(data), encoding="utf-8", newline="\n")
    session = {name: loader(cache=None) for name, loader in family.loaders.items()}
    problems = checks.rebuild_problems(
        "demo_pass", session, definitions=family.module.DEMO, results_path=out
    )
    if problem is None:
        assert problems == []
    else:
        assert len(problems) == 1 and problem in problems[0], problems


@pytest.mark.parametrize(
    ("change", "key"),
    [
        pytest.param(lambda record: record["inputs"].pop(), "inputs", id="inputs"),
        pytest.param(
            lambda record: record["registry"].clear(), "registry", id="registry"
        ),
        pytest.param(
            lambda record: record["values"].update(sum=None), "'sum'", id="value-null"
        ),
        pytest.param(
            lambda record: record["values"].update(count=True), "'count'", id="bool"
        ),
        pytest.param(
            lambda record: record.update(values=[]), "not a mapping", id="values-list"
        ),
    ],
)
def test_a_rebuild_reports_changed_inputs_reads_and_malformed_values(
    tmp_path, family, change, key
):
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_pass"], out) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    change(_by_id(data, "demo_pass"))
    out.write_text(_canonical(data), encoding="utf-8", newline="\n")
    session = {name: loader(cache=None) for name, loader in family.loaders.items()}
    problems = checks.rebuild_problems(
        "demo_pass", session, definitions=family.module.DEMO, results_path=out
    )
    assert len(problems) == 1 and key in problems[0], problems


def test_a_rebuild_reports_a_committed_bool_equal_to_the_number(tmp_path, family):
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_values"], out) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert _by_id(data, "demo_values")["values"]["w"] == 1
    _by_id(data, "demo_values")["values"].update(w=True)
    out.write_text(_canonical(data), encoding="utf-8", newline="\n")
    session = {name: loader(cache=None) for name, loader in family.loaders.items()}
    problems = checks.rebuild_problems(
        "demo_values", session, definitions=family.module.DEMO, results_path=out
    )
    assert len(problems) == 1 and "'w'" in problems[0], problems


def test_a_rebuild_reports_a_changed_result(tmp_path, family):
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_pass"], out) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    _by_id(data, "demo_pass").update(result="fail", failed=["close"])
    out.write_text(_canonical(data), encoding="utf-8", newline="\n")
    session = {name: loader(cache=None) for name, loader in family.loaders.items()}
    problems = checks.rebuild_problems(
        "demo_pass", session, definitions=family.module.DEMO, results_path=out
    )
    assert [p.split(":")[1].split()[0] for p in problems] == ["result", "failed"]


def test_a_rebuild_without_a_committed_record_says_so(tmp_path, family):
    out = tmp_path / "checks.json"
    assert _run(family, ["demo_report"], out) == 0
    problems = checks.rebuild_problems(
        "demo_pass", {}, definitions=family.module.DEMO, results_path=out
    )
    assert problems == ["demo_pass: no committed record"]


# code_sha256: what it hashes


HASH_FORMS = {
    "import_dotted": "import {pkg}.helper\n",
    "from_package": "from {pkg} import helper\n",
    "from_dot": "from . import helper\n",
    "from_dot_module": "from .helper import f\n",
}


@pytest.fixture
def hashed_package(tmp_path, monkeypatch):
    """A family reaching a helper by each import form, which reaches a second inside a function."""
    name = f"fly_hash_{uuid.uuid4().hex}"
    root = tmp_path / "packages"
    package = root / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "helper.py").write_text(
        "def f():\n    from . import deep\n\n    return deep.X\n", encoding="utf-8"
    )
    (package / "deep.py").write_text("X = 1\n", encoding="utf-8")
    (package / "mid.py").write_text("from . import helper\n", encoding="utf-8")
    (package / "fam_two_hops.py").write_text("from . import mid\n", encoding="utf-8")
    for form, source in HASH_FORMS.items():
        text = source.format(pkg=name)
        (package / f"fam_top_{form}.py").write_text(text, encoding="utf-8")
        (package / f"fam_inner_{form}.py").write_text(
            _inside_function(text), encoding="utf-8"
        )
    monkeypatch.syspath_prepend(str(root))
    yield name, package
    for module in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
        del sys.modules[module]


HASHED_FAMILIES = [
    *(
        f"fam_{placement}_{form}"
        for placement in ("top", "inner")
        for form in HASH_FORMS
    ),
    "fam_two_hops",
]


@pytest.mark.parametrize("family_module", HASHED_FAMILIES)
def test_a_helper_change_makes_a_record_stale(hashed_package, family_module):
    name, package = hashed_package
    module = f"{name}.{family_module}"
    before = checks.code_sha256(module)
    with open(package / "helper.py", "a", encoding="utf-8") as handle:
        handle.write("# changed\n")
    after_helper = checks.code_sha256(module)
    with open(package / "deep.py", "a", encoding="utf-8") as handle:
        handle.write("# changed\n")
    after_deep = checks.code_sha256(module)
    assert len({before, after_helper, after_deep}) == 3


def test_line_endings_do_not_change_the_digest(hashed_package):
    name, package = hashed_package
    module = f"{name}.fam_top_from_dot"
    (package / "deep.py").write_bytes(b"X = 1\nY = 2\n")
    with_lf = checks.code_sha256(module)
    (package / "deep.py").write_bytes(b"X = 1\r\nY = 2\r\n")
    assert checks.code_sha256(module) == with_lf


def test_moving_code_between_modules_changes_the_digest(hashed_package):
    # deep and the family module are neighbours in name order: without framing, moving a line
    # from the end of one to the start of the next leaves the joined bytes unchanged.
    name, package = hashed_package
    module = f"{name}.fam_top_from_dot"
    family = package / "fam_top_from_dot.py"
    (package / "deep.py").write_bytes(b"X = 1\nY = 2\n")
    family.write_bytes(b"from . import helper\n")
    assert checks.hashed_modules(module) == tuple(
        f"{name}.{m}" for m in ("deep", "fam_top_from_dot", "helper")
    )
    before = checks.code_sha256(module)
    (package / "deep.py").write_bytes(b"X = 1\n")
    family.write_bytes(b"Y = 2\nfrom . import helper\n")
    assert checks.code_sha256(module) != before


def test_the_digest_is_the_framed_sha256_of_the_hashed_sources(hashed_package):
    name, package = hashed_package
    module = f"{name}.fam_top_from_dot"
    expected = hashlib.sha256()
    for hashed in checks.hashed_modules(module):
        source = Path(importlib.util.find_spec(hashed).origin).read_bytes()
        data = source.replace(b"\r\n", b"\n")
        expected.update(hashed.encode() + b"\0" + str(len(data)).encode() + b"\0")
        expected.update(data)
    assert checks.code_sha256(module) == expected.hexdigest()


def test_a_check_hashes_the_loaders_it_reads(family):
    definition = family.module.DEMO["demo_pass"]
    assert checks.loaders_of(definition) == ("load_a", "load_b")
    hashed = checks.hashed_modules(family.name, checks.loaders_of(definition))
    package = family.name.rpartition(".")[0]
    assert {f"{package}.load_a", f"{package}.load_b"} <= set(hashed)
    before = checks.code_sha256(family.name, ("load_a",))
    _append(family.package / "load_a.py", "# changed\n")
    assert checks.code_sha256(family.name, ("load_a",)) != before
    with pytest.raises(ValueError, match="'load_z' is no module"):
        checks.hashed_modules(family.name, ("load_z",))
    # checks_demo is a module of the package, but no loader
    with pytest.raises(ValueError, match="'checks_demo' is no module"):
        checks.hashed_modules(family.name, ("checks_demo",))


def test_a_family_hashes_the_framework_but_no_loader_or_registered_list(family):
    hashed = checks.hashed_modules(family.name)
    assert family.name in hashed
    assert {
        "mosquito_cfd.fly.checks",
        "mosquito_cfd.fly.registry",
        "mosquito_cfd.fly.extraction",
        "mosquito_cfd.fly.results",
    } <= set(hashed)
    assert not [m for m in hashed if m.rpartition(".")[2].startswith("load_")]
    assert "mosquito_cfd.fly.registered_checks" not in hashed
    assert list(hashed) == sorted(hashed)


# Registry reads: every path records


def _cgs_entry() -> str:
    for name in sorted(registry.SOURCED):
        try:
            units.registry_cgs(name)
        except (ValueError, KeyError):
            continue
        return name
    raise AssertionError("no registry entry converts to CGS")


def test_every_registry_read_path_is_recorded():
    entry = _cgs_entry()
    with registry.recording_reads() as reads:
        units.registry_cgs(entry)
    assert reads == {entry: registry.value(entry)}
    with registry.recording_reads() as reads:
        checks.registry_value(entry)
        registry.value(entry)
    assert reads == {entry: registry.value(entry)}
    with registry.recording_reads() as outer:
        pass
    registry.value(entry)
    assert outer == {}


# ----------------------------------------------------------------------------------------------
# Git blobs a check reads: read under the session's root and listed among the record's inputs
# ----------------------------------------------------------------------------------------------


@pytest.fixture
def blob_root(tmp_path):
    """A data root holding a git source's clone, with the manifest that pins its commit."""
    from test_fly_registry import _git, _git_manifest, _git_version

    if _git_version() < (2, 45):
        pytest.skip("reading a clone needs git 2.45 or later")
    root = tmp_path / "root"
    repo = root / "demo_code"
    (repo / "a").mkdir(parents=True)
    (repo / "a" / "table.txt").write_bytes(b"1 2 3\n")
    _git(repo, "init", "-q")
    _git(repo, "add", "a/table.txt")
    _git(repo, "commit", "-q", "-m", "one")
    commit = _git(repo, "rev-parse", "HEAD")
    return root, _git_manifest(commit), commit


def test_a_blob_read_in_the_block_is_returned_and_recorded_once(blob_root):
    root, manifest, commit = blob_root
    with checks.recording_blobs(root, manifest) as read:
        assert checks.read_source_blob("demo_code", "a/table.txt") == b"1 2 3\n"
        assert checks.read_source_blob("demo_code", "a/table.txt") == b"1 2 3\n"
    assert read == [{"source_id": "demo_code", "path": "a/table.txt", "commit": commit}]


def test_a_blob_is_read_only_in_a_block_with_a_root(blob_root):
    root, manifest, _ = blob_root
    with pytest.raises(ValueError, match="demo_code:a/table.txt"):
        checks.read_source_blob("demo_code", "a/table.txt")
    with (
        checks.recording_blobs(None, manifest),
        pytest.raises(ValueError, match="recording_blobs"),
    ):
        checks.read_source_blob("demo_code", "a/table.txt")
    with checks.recording_blobs(root, manifest):
        pass
    with pytest.raises(ValueError, match="recording_blobs"):
        checks.read_source_blob("demo_code", "a/table.txt")


def test_a_blob_of_a_source_that_is_not_git_is_refused(blob_root):
    root, manifest, _ = blob_root
    with (
        checks.recording_blobs(root, manifest) as read,
        pytest.raises(ValueError, match="demo_paper is not a git source"),
    ):
        checks.read_source_blob("demo_paper", "main.pdf")
    assert read == []


def test_a_blob_that_cannot_be_read_is_named(blob_root):
    root, manifest, _ = blob_root
    with (
        checks.recording_blobs(root, manifest) as read,
        pytest.raises(ValueError, match="demo_code:a/missing.txt: cannot be read"),
    ):
        checks.read_source_blob("demo_code", "a/missing.txt")
    assert read == []


def test_a_record_lists_the_blobs_read_beside_the_loaded_files():
    blob = {"source_id": "demo_code", "path": "a/table.txt", "commit": "c" * 40}
    member = MappingProxyType(
        {
            "source_id": "demo_data",
            "file": "data.zip",
            "sha256": "0" * 64,
            "member": "m.h5",
            "member_sha256": "1" * 64,
        }
    )

    class Loaded:
        provenance = (member,)

    listed = checks._inputs("demo", {"load_demo": Loaded()}, [blob, dict(blob)])
    assert listed == sorted(
        [blob, dict(member)], key=lambda entry: json.dumps(entry, sort_keys=True)
    )


def test_a_record_built_on_a_session_lists_the_blob_its_check_read(
    blob_root, monkeypatch
):
    root, manifest, commit = blob_root
    monkeypatch.setattr(sources, "load_sources", lambda: manifest)
    monkeypatch.setattr(checks, "code_sha256", lambda module, loaders: "0" * 64)
    into = checks.Checks()

    @checks.check(
        "demo_blob",
        kind="pass-fail",
        role="internal",
        test="tests/test_fly_checks.py::test_demo",
        conditions=[Condition("read", "the blob is read", numeric=False)],
        values=[Value("size", 0.0, exact=True)],
        into=into,
    )
    def demo_blob(load_demo) -> Outcome:
        data = checks.read_source_blob("demo_code", "a/table.txt")
        return Outcome("pass", {"size": len(data)})

    member = MappingProxyType(
        {"source_id": "demo_data", "file": "data.zip", "sha256": "0" * 64}
    )

    class Session:
        def __init__(self, root):
            self.root = root

        def __getitem__(self, name):
            return type("Loaded", (), {"provenance": (member,)})()

    record = checks.build_record(into["demo_blob"], Session(root))
    assert {
        "source_id": "demo_code",
        "path": "a/table.txt",
        "commit": commit,
    } in record["inputs"]
    assert dict(member) in record["inputs"]
    with pytest.raises(ValueError, match="recording_blobs"):
        checks.build_record(into["demo_blob"], Session(None))
