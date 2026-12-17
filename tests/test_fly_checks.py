"""Tests for the fly checks framework (add-fly-data-loaders, group 3).

Spec requirements: "Checks are defined functions with synthetic pass, fail and boundary cases"
and the result-class rules of "Loaded arrays carry their unit, the basis for that unit, and their
provenance". Synthetic checks are recorded into their own registry objects, never
``checks.DEFINED``; synthetic result classes are defined here.
"""

from __future__ import annotations

import ast
import dataclasses
import importlib
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path

import numpy as np
import pytest
from _fly_check_cases import CASES, Case, coverage_problems, outcome_problem

from mosquito_cfd.fly import checks, results
from mosquito_cfd.fly.checks import Condition, Outcome, Settles, Value
from mosquito_cfd.fly.results import LoadedResult

# The family modules ``checks.discover`` must find. Each family's PR adds its module here.
EXPECTED_CHECK_MODULES: set[str] = set()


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
            "def load(source_dir=None, manifest=None, cache=None):\n"
            f"    return ({loader!r}, cache)\n\n\nLOADER = load\n",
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
        assert first == ("load_a", session.cache)
        assert session["load_a"] is first
        assert session["load_b"][0] == "load_b"
        assert session.root == tmp_path
        with pytest.raises(KeyError):
            session["registered_checks"]


def test_loaded_session_reports_a_loader_module_without_loader(
    tmp_path, synthetic_package
):
    package = Path(importlib.import_module(synthetic_package).__path__[0])
    (package / "load_c.py").write_text("X = 1\n", encoding="utf-8")
    with checks.loaded_session(tmp_path, package=synthetic_package) as session:
        with pytest.raises(ValueError, match=r"load_c has no LOADER"):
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


def test_the_checks_framework_reaches_no_loader_and_no_registered_list():
    assert checks.closure_problems("mosquito_cfd.fly.checks") == []
