"""The synthetic cases of every defined fly check, and the rules that judge them.

Spec requirement (fly-data-loaders): "Checks are defined functions with synthetic pass, fail and
boundary cases". Each case is labelled:

- ``pass``: for a ``report`` check, its values are compared with a literal hand evaluation;
- ``fail:<condition>``: ``failed`` must contain the condition; for a ``report`` check,
  ``fail:<input>`` must raise ``ValueError`` naming the input;
- ``inside:<condition>`` and ``outside:<condition>`` for a numeric condition, each within a tenth
  of the tolerance of its edge: ``inside`` must not fail the condition and ``outside`` must; a
  condition with two bounds has ``inside:<condition>:<n>`` and ``outside:<condition>:<n>``.

Every value is made up. The family sections are added with their checks, from PR 2b on.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from mosquito_cfd.fly.checks import Checks, Definition


@dataclass(frozen=True)
class Case:
    """One synthetic case.

    Attributes:
        check: The check's id.
        label: ``pass``, ``fail:<name>``, ``inside:<condition>[:<n>]`` or
            ``outside:<condition>[:<n>]``.
        inputs: Builds the keyword arguments the check is called with.
        values: For a report's ``pass`` case, the values worked out by hand.
    """

    check: str
    label: str
    inputs: Callable[[], Mapping[str, object]]
    values: Mapping[str, object] | None = None


CASES: tuple[Case, ...] = ()


def _needed(definition: Definition) -> set[str]:
    """Return the labels a definition needs cases for."""
    labels = {"pass"}
    if definition.kind == "report":
        return labels | {f"fail:{name}" for name in definition.inputs}
    for condition in definition.conditions:
        labels.add(f"fail:{condition.name}")
        if not condition.numeric:
            continue
        if condition.bounds == 1:
            labels |= {f"inside:{condition.name}", f"outside:{condition.name}"}
        else:
            for bound in range(1, condition.bounds + 1):
                labels |= {
                    f"inside:{condition.name}:{bound}",
                    f"outside:{condition.name}:{bound}",
                }
    return labels


def _label_problem(definition: Definition, label: str) -> str | None:
    """Return why a label names nothing the definition has, or ``None``."""
    if label == "pass":
        return None
    kind, _, rest = label.partition(":")
    if kind == "fail":
        names = (
            definition.inputs
            if definition.kind == "report"
            else [c.name for c in definition.conditions]
        )
        return None if rest in names else f"{rest!r} is not a condition or input"
    if kind not in ("inside", "outside"):
        return f"{label!r} is not a case label"
    name, _, bound = rest.partition(":")
    conditions = {c.name: c for c in definition.conditions}
    condition = conditions.get(name)
    if condition is None:
        return f"{name!r} is not a condition"
    if not condition.numeric:
        return f"condition {name!r} has no numeric tolerance"
    if condition.bounds == 1:
        return None if bound == "" else f"condition {name!r} has one bound"
    if bound not in {str(n) for n in range(1, condition.bounds + 1)}:
        return f"condition {name!r} needs a bound from 1 to {condition.bounds}"
    return None


def coverage_problems(definitions: Checks, cases: Iterable[Case]) -> list[str]:
    """Report missing cases and cases that name something that does not exist.

    Args:
        definitions: The registry object of the checks.
        cases: The case table.
    """
    problems = []
    present: dict[str, set[str]] = {}
    for case in cases:
        if case.check not in definitions:
            problems.append(
                f"case {case.label!r} names no defined check {case.check!r}"
            )
            continue
        problem = _label_problem(definitions[case.check], case.label)
        if problem is not None:
            problems.append(f"{case.check}: case {case.label!r}: {problem}")
            continue
        present.setdefault(case.check, set()).add(case.label)
    for check_id in definitions:
        missing = _needed(definitions[check_id]) - present.get(check_id, set())
        problems.extend(f"{check_id}: no {label!r} case" for label in sorted(missing))
    return problems


def _same_values(got: Mapping[str, object], expected: Mapping[str, object]) -> bool:
    if set(got) != set(expected):
        return False
    for name, value in expected.items():
        other = got[name]
        if isinstance(value, float) or isinstance(other, float):
            if not (
                isinstance(other, (int, float))
                and math.isclose(other, value, rel_tol=1e-12, abs_tol=0.0)
            ):
                return False
        elif other != value:
            return False
    return True


def outcome_problem(definition: Definition, case: Case) -> str | None:
    """Run one case and return why its outcome differs from its label, or ``None``.

    Args:
        definition: The case's check.
        case: The case.
    """
    where = f"{definition.id}: case {case.label!r}"
    kind, _, rest = case.label.partition(":")
    if definition.kind == "report" and kind == "fail":
        try:
            definition.function(**case.inputs())
        except ValueError as error:
            if rest in str(error):
                return None
            return f"{where}: raised without naming {rest!r}: {error}"
        except Exception as error:  # noqa: BLE001 - any other error is the case's failure
            return f"{where}: raised {type(error).__name__}, not ValueError"
        return f"{where}: did not raise"
    outcome = definition.function(**case.inputs())
    name = rest.partition(":")[0]
    if definition.kind == "report":
        if outcome.result != "report":
            return f"{where}: result {outcome.result!r}, not 'report'"
        if case.values is None or not _same_values(outcome.values, case.values):
            return (
                f"{where}: values {dict(outcome.values)!r} differ from {case.values!r}"
            )
        return None
    if kind == "pass":
        if outcome.result != "pass" or outcome.failed:
            return f"{where}: result {outcome.result!r}, failed {outcome.failed!r}"
        return None
    if kind == "inside":
        if name in outcome.failed:
            return f"{where}: fails {name!r}"
        return None
    # fail and outside cases must fail the named condition itself.
    if outcome.result != "fail" or name not in outcome.failed:
        return f"{where}: result {outcome.result!r}, failed {outcome.failed!r}"
    return None
