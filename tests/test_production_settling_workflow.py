"""The committed Argo workflow of the study's R3 run.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirement "Cluster workflow for the R3 run", scenario "The
workflow's values" (task 2.5). PyYAML is not a dependency, so the file is read with a small line
parser of this test's own, which records the path of mapping keys above each key.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.force_surrogate.constants import DT

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_REL = "examples/production_settling/cluster/R3_s55.yaml"
WORKFLOW = REPO_ROOT / WORKFLOW_REL
ARGO_README = REPO_ROOT / "cluster/argo/README.md"

#: The expected values, written out here rather than computed.
STUDY_IMAGE = (
    "ghcr.io/talmolab/mosquito-cfd@sha256:"
    "bdfbc990f31b446b691126ca6453e816974d00ae5749f2f377d6d55a40f90271"
)
ACTIVE_DEADLINE_SECONDS = "216000"  # 60 h
MAX_DURATION = "60h"  # = the deadline: Argo ends a running attempt at maxDuration
PRIORITY_CLASS = "high"
GPU_LIMIT = "1"
R3_DECK = "reference/inputs.3d.R3_s55"
R3_STEPS = "27827"  # ceil(16 / 1.15 / 5e-4): the rows a complete run writes
WORKSPACE = "/hpi/hpi_dev/users/eberrigan/mosquito-cfd/examples/production_settling"
A40_ARENA = "34359738368"

SPEC = ("spec",)
RUN_TEMPLATE = ("spec", "templates", "[run-config]")

_LINE = re.compile(r"^(\s*)(-\s+)?([A-Za-z0-9_./-]+):\s*(.*?)\s*$")
_ITEM = re.compile(r"^(\s*)-\s+(.*?)\s*$")


def _unquote(value: str) -> str:
    value = value.split(" #", 1)[0].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _content_lines(text: str) -> list[str]:
    return [
        line
        for line in text.split("\n")
        if line.strip() and not line.lstrip().startswith("#")
    ]


def _indexed(lines: list[str]) -> list[tuple[int, tuple[str, ...], str, str]]:
    stack: list[tuple[int, str]] = []
    out: list[tuple[int, tuple[str, ...], str, str]] = []
    for i, line in enumerate(lines):
        match = _LINE.match(line)
        if not match:
            continue
        indent, dash, key, raw = match.groups()
        level = len(indent)
        value = _unquote(raw)
        if dash:
            while stack and stack[-1][0] >= level + 1:
                stack.pop()
            stack.append((level + 1, f"[{value}]" if key == "name" else "[]"))
            level += len(dash)
        else:
            while stack and stack[-1][0] >= level:
                stack.pop()
        out.append((i, tuple(label for _, label in stack), key, value))
        if not value or value.startswith("|"):
            stack.append((level, key))
    return out


def entries(text: str) -> list[tuple[tuple[str, ...], str, str]]:
    """Every ``key: value`` line as ``(path, key, value)``, in order.

    ``path`` is the chain of mapping keys above the key; a list item is ``[name]`` when its
    first key is ``name`` and ``[]`` otherwise. A key with no value (or a ``|`` block) opens a
    mapping. Comments and quotes are removed.
    """
    return [(p, k, v) for _, p, k, v in _indexed(_content_lines(text))]


def scalars(text: str) -> list[tuple[str, str]]:
    """Every ``key: value`` line with a value, in order."""
    return [(k, v) for _, k, v in entries(text) if v and not v.startswith(("|", "#"))]


def parameters(text: str) -> dict[str, str]:
    """The workflow's ``spec.arguments.parameters`` as ``{name: value}``."""
    out: dict[str, str] = {}
    name = None
    for path, key, value in entries(text):
        if path[:3] != ("spec", "arguments", "parameters"):
            continue
        if key == "name":
            name = value
        elif key == "value":
            assert name is not None and name not in out, f"parameter {name} repeated"
            out[name] = value
    return out


def values(text: str, key: str) -> list[str]:
    return [v for k, v in scalars(text) if k == key]


def paths(text: str, key: str) -> list[tuple[str, ...]]:
    """The path of every line setting ``key``."""
    return [p for p, k, _ in entries(text) if k == key]


def container_args(text: str) -> list[str]:
    """The run template container's ``args`` list items."""
    lines = _content_lines(text)
    found = [
        i
        for i, path, key, _ in _indexed(lines)
        if key == "args" and path == RUN_TEMPLATE + ("container",)
    ]
    assert len(found) == 1, "expected one args list in the run template's container"
    level = len(lines[found[0]]) - len(lines[found[0]].lstrip())
    out = []
    for line in lines[found[0] + 1 :]:
        match = _ITEM.match(line)
        if not match or len(match.group(1)) < level or _LINE.match(line):
            break
        out.append(_unquote(match.group(2)))
    return out


def _text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- the parser


def test_the_parser_reads_keys_values_and_parameters():
    text = (
        "spec:\n  activeDeadlineSeconds: 5  # a comment\n  # skipped: 1\n"
        '  arguments:\n    parameters:\n    - name: image\n      value: "x@sha256:1"\n'
        "  maxDuration: '2h'\n  podSpecPatch: |\n"
    )
    assert values(text, "activeDeadlineSeconds") == ["5"]
    assert values(text, "skipped") == []
    assert values(text, "maxDuration") == ["2h"]
    assert values(text, "podSpecPatch") == []
    assert parameters(text) == {"image": "x@sha256:1"}


def test_the_parser_tracks_where_each_key_sits():
    # Positive control: a key moved to the wrong template or level gets a different path.
    text = (
        "spec:\n  activeDeadlineSeconds: 1\n  templates:\n  - name: study\n"
        "    priorityClassName: low\n    dag:\n      tasks:\n      - name: run-one\n"
        "  - name: run-config\n    priorityClassName: high\n    container:\n"
        '      args:\n        - "--max-step"\n        - "7"\n      resources:\n'
        '        limits:\n          nvidia.com/gpu: "1"\n    retryStrategy:\n'
        '      backoff:\n        maxDuration: "3h"\n'
    )
    assert paths(text, "activeDeadlineSeconds") == [SPEC]
    assert paths(text, "priorityClassName") == [
        ("spec", "templates", "[study]"),
        RUN_TEMPLATE,
    ]
    assert paths(text, "nvidia.com/gpu") == [
        RUN_TEMPLATE + ("container", "resources", "limits")
    ]
    assert paths(text, "maxDuration") == [RUN_TEMPLATE + ("retryStrategy", "backoff")]
    assert container_args(text) == ["--max-step", "7"]


# --------------------------------------------------------------------------- the workflow


def test_it_is_a_workflow():
    assert values(_text(), "kind") == ["Workflow"]
    assert values(_text(), "apiVersion") == ["argoproj.io/v1alpha1"]


def test_the_image_is_the_study_image_by_digest():
    params = parameters(_text())
    assert params["image"] == STUDY_IMAGE
    assert params["docker-digest"] == STUDY_IMAGE
    assert ps.STUDY_IMAGE == STUDY_IMAGE
    assert values(_text(), "image") == ["{{workflow.parameters.image}}"]
    assert paths(_text(), "image") == [RUN_TEMPLATE + ("container",)]


def _arg(args: list[str], flag: str) -> str:
    assert args.count(flag) == 1, f"{flag} given {args.count(flag)} times"
    return args[args.index(flag) + 1]


def test_the_deck_is_the_r3_deck_with_the_32_gib_arena():
    params = parameters(_text())
    assert params["config-name"] == "R3_s55"
    assert params["input-file"] == R3_DECK
    assert params["max-step"] == R3_STEPS
    assert "workspace-hostpath" not in params
    assert values(_text(), "path") == [WORKSPACE]
    deck = (REPO_ROOT / ps.STUDY_DIR / R3_DECK).read_text(encoding="utf-8")
    assert f"amrex.the_arena_init_size = {A40_ARENA}" in deck.split("\n")


def test_the_container_runs_the_checked_parameters():
    args = container_args(_text())
    assert _arg(args, "--config-name") == "{{workflow.parameters.config-name}}"
    assert _arg(args, "--input-file") == "{{workflow.parameters.input-file}}"
    assert _arg(args, "--max-step") == "{{workflow.parameters.max-step}}"
    assert _arg(args, "--docker-digest") == "{{workflow.parameters.docker-digest}}"
    # Task 7.4 sets the timestamp at submit (-p timestamp=...).
    assert _arg(args, "--timestamp") == "{{workflow.parameters.timestamp}}"


def test_the_row_count_follows_the_deck_rule():
    row = next(r for r in ps.RUN_TABLE if r.run == "R3_s55")
    base = (REPO_ROOT / row.base_deck).read_text(encoding="utf-8")
    steps = math.ceil(round(ps.STUDY_BEATS / ps.read_f_star(base) / DT, 9))
    assert str(steps) == R3_STEPS


def test_priority_gpu_and_windows():
    text = _text()
    assert values(text, "priorityClassName") == [PRIORITY_CLASS]
    assert paths(text, "priorityClassName") == [RUN_TEMPLATE]
    assert values(text, "nvidia.com/gpu") == [GPU_LIMIT]
    assert paths(text, "nvidia.com/gpu") == [
        RUN_TEMPLATE + ("container", "resources", "limits")
    ]
    # Every Run:ai GPU of the lab is an A40 (user, 2026-12-11), so one GPU is an A40, as for the
    # pilot's R3; no node selector or affinity is set.
    assert "nodeSelector" not in text and "affinity" not in text
    assert values(text, "activeDeadlineSeconds") == [ACTIVE_DEADLINE_SECONDS]
    assert paths(text, "activeDeadlineSeconds") == [SPEC]
    assert values(text, "maxDuration") == [MAX_DURATION]
    assert paths(text, "maxDuration") == [RUN_TEMPLATE + ("retryStrategy", "backoff")]
    assert int(ACTIVE_DEADLINE_SECONDS) == ps.R3_WINDOW_HOURS * 3600
    assert MAX_DURATION == f"{ps.R3_RETRY_HOURS}h"
    # Argo applies maxDuration to the running attempt too (it ended R3's retry at 18 h), so a
    # retry window shorter than the deadline can kill a run that would have finished in time.
    assert ps.R3_RETRY_HOURS >= ps.R3_WINDOW_HOURS


def test_the_argo_readme_names_the_file():
    assert WORKFLOW_REL in ARGO_README.read_text(encoding="utf-8")
