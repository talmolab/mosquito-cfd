"""Launch, records, pins and (PR 1d) the report of the production-box settling study.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirements "Study launch" and "Study records and pins". This
module is **not gated**: it holds the plumbing around the gated rules of
:mod:`mosquito_cfd.benchmarks.production_settling`, whose pin tuples it hashes into every record.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import importlib
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path

from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks.boundary_pilot_report import LaunchRefused as LaunchRefused
from mosquito_cfd.benchmarks.boundary_pilot_report import Runner, SourceProvider
from mosquito_cfd.benchmarks.boundary_pilot_report import module_source as module_source
from mosquito_cfd.benchmarks.boundary_pilot_report import references as references

GATED_MODULE = "mosquito_cfd.benchmarks.production_settling"

# --------------------------------------------------------------------------- pins
# Spec requirement "Study records and pins": the pin tuples live in the gated module; the
# hashing and the walk are the pilot's (``boundary_pilot_report``, a protected file).


def _plain(value: object) -> object:
    """``value`` with every dataclass instance replaced by its class name and fields.

    ``boundary_pilot_report.canonical_json`` has no form for a dataclass, and the study pins
    ``boundary_pilot.BOXES`` and ``DEFAULT_THRESHOLDS``, which hold them.
    """
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            "dataclass": type(value).__qualname__,
            "fields": {
                f.name: _plain(getattr(value, f.name))
                for f in dataclasses.fields(value)
            },
        }
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, tuple | list):
        return [_plain(v) for v in value]
    return value


def constant_hash(key: str) -> str:
    """The SHA-256 of a pinned constant: canonical JSON of its imported value.

    Raises:
        TypeError: For a value with no canonical form.
    """
    module, name = bpr._split_key(key)
    value = getattr(importlib.import_module(module), name)
    text = bpr.canonical_json(_plain(value))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def dependency_hashes(*, source: SourceProvider = module_source) -> dict[str, str]:
    """``dependency_sha256`` of the gated module's pin tuples.

    One SHA-256 per pinned function and class (``ast.dump`` of its definition, read through
    ``source``, by ``boundary_pilot_report.dependency_hashes``) and per pinned constant
    (:func:`constant_hash`).
    """
    out = bpr.dependency_hashes(
        functions=ps.PINNED_FUNCTIONS,
        classes=ps.PINNED_CLASSES,
        constants=(),
        source=source,
    )
    out.update({key: constant_hash(key) for key in ps.PINNED_CONSTANTS})
    return dict(sorted(out.items()))


def gated_hashes(repo_root: Path | str) -> dict[str, str]:
    """``gated_sha256``: the SHA-256 of each of the gated module's ``GATED_FILES``."""
    root = Path(repo_root)
    return {
        rel: hashlib.sha256((root / rel).read_bytes()).hexdigest()
        for rel in ps.GATED_FILES
    }


def closure_problems(
    *,
    functions: Iterable[str] | None = None,
    classes: Iterable[str] | None = None,
    constants: Iterable[str] | None = None,
) -> list[str]:
    """What the pins miss: the study's pin-closure check.

    Every ``mosquito_cfd`` function, class or module constant that the gated module or a pinned
    function or class uses, and that is neither pinned nor defined in the gated module. The rule
    is ``boundary_pilot_report.closure_problems``', which walks the pilot's module only. The
    tuples default to the gated module's.
    """
    pinned = {
        "function": set(ps.PINNED_FUNCTIONS if functions is None else functions),
        "class": set(ps.PINNED_CLASSES if classes is None else classes),
        "constant": set(ps.PINNED_CONSTANTS if constants is None else constants),
    }
    roots: list[tuple[str, ast.AST]] = [
        (GATED_MODULE, ast.parse(module_source(GATED_MODULE)))
    ]
    for key in sorted(pinned["function"] | pinned["class"]):
        module, name = bpr._split_key(key)
        roots.append(
            (module, bpr._find_definition(ast.parse(module_source(module)), name))
        )
    problems: set[str] = set()
    for module, node in roots:
        for kind, key in references(module, node):
            if key.startswith(f"{GATED_MODULE}:"):
                continue
            if key not in pinned[kind]:
                problems.add(f"{kind} {key} is used by {module} but not pinned")
    return sorted(problems)


# --------------------------------------------------------------------------- launch
# Spec requirement "Study launch".


def launch(
    repo_root: Path | str, records_dir: Path | str, *, runner: Runner = subprocess.run
) -> dict:
    """Check the launch checkout and write ``<records_dir>/launch.json``.

    Refuses when ``git fetch origin main`` fails, the tree is dirty, HEAD is not an ancestor of
    ``origin/main``, or ``records_dir`` is inside the repository. Otherwise writes
    ``start_commit``, the porcelain status and ``launched_at``. The pilot's launch
    (``boundary_pilot_report.launch``, a protected file) does exactly this, so it is reused.

    Raises:
        LaunchRefused: Naming the reason; nothing is written.
    """
    return bpr.launch(repo_root, records_dir, runner=runner)
