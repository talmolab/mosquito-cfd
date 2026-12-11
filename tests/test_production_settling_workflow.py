"""The committed Argo workflow of the study's R3 run.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirement "Cluster workflow for the R3 run", scenario "The
workflow's values" (task 2.5). PyYAML is not a dependency, so the file is read with a small line
parser of this test's own.
"""

from __future__ import annotations

import re
from pathlib import Path

from mosquito_cfd.benchmarks import production_settling as ps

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
MAX_DURATION = "60h"
PRIORITY_CLASS = "high"
GPU_LIMIT = "1"
R3_DECK = "reference/inputs.3d.R3_s55"
R3_STEPS = "27827"  # ceil(16 / 1.15 / 5e-4): the rows a complete run writes
WORKSPACE = "/hpi/hpi_dev/users/eberrigan/mosquito-cfd/examples/production_settling"
A40_ARENA = "34359738368"

_LINE = re.compile(r"^(\s*)(-\s+)?([A-Za-z0-9_./-]+):\s*(.*?)\s*$")


def _unquote(value: str) -> str:
    value = value.split(" #", 1)[0].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def scalars(text: str) -> list[tuple[str, str]]:
    """Every ``key: value`` line with a value, in order (comments and quotes removed)."""
    out = []
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            continue
        match = _LINE.match(line)
        if match and match.group(4) and not match.group(4).startswith(("|", "#")):
            out.append((match.group(3), _unquote(match.group(4))))
    return out


def parameters(text: str) -> dict[str, str]:
    """``- name: n`` followed by ``value: v``, as ``{n: v}``; a repeated name keeps every value
    only if they agree (else the test fails)."""
    pairs = scalars(text)
    out: dict[str, str] = {}
    for (k1, v1), (k2, v2) in zip(pairs, pairs[1:]):
        if k1 == "name" and k2 == "value":
            assert out.get(v1, v2) == v2, f"parameter {v1} has two values"
            out[v1] = v2
    return out


def values(text: str, key: str) -> list[str]:
    return [v for k, v in scalars(text) if k == key]


def _text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def test_the_parser_reads_keys_values_and_parameters():
    text = (
        "spec:\n  activeDeadlineSeconds: 5  # a comment\n  # skipped: 1\n"
        "  - name: image\n    value: \"x@sha256:1\"\n  maxDuration: '2h'\n  podSpecPatch: |\n"
    )
    assert values(text, "activeDeadlineSeconds") == ["5"]
    assert values(text, "skipped") == []
    assert values(text, "maxDuration") == ["2h"]
    assert values(text, "podSpecPatch") == []
    assert parameters(text) == {"image": "x@sha256:1"}


def test_it_is_a_workflow():
    assert values(_text(), "kind") == ["Workflow"]
    assert values(_text(), "apiVersion") == ["argoproj.io/v1alpha1"]


def test_the_image_is_the_study_image_by_digest():
    params = parameters(_text())
    assert params["image"] == STUDY_IMAGE
    assert params["docker-digest"] == STUDY_IMAGE
    assert ps.STUDY_IMAGE == STUDY_IMAGE
    images = [v for k, v in scalars(_text()) if k == "image"]
    assert images and all(
        v in (STUDY_IMAGE, "{{workflow.parameters.image}}") for v in images
    )


def test_the_deck_is_the_r3_deck_with_the_32_gib_arena():
    params = parameters(_text())
    assert params["config-name"] == "R3_s55"
    assert params["input-file"] == R3_DECK
    assert params["max-step"] == R3_STEPS
    assert params["workspace-hostpath"] == WORKSPACE
    assert values(_text(), "path") == [WORKSPACE]
    deck = (REPO_ROOT / ps.STUDY_DIR / R3_DECK).read_text(encoding="utf-8")
    assert f"amrex.the_arena_init_size = {A40_ARENA}" in deck.split("\n")


def test_priority_gpu_and_windows():
    text = _text()
    assert values(text, "priorityClassName") == [PRIORITY_CLASS]
    assert values(text, "nvidia.com/gpu") == [GPU_LIMIT]
    # Every Run:ai GPU of the lab is an A40 (user, 2026-12-11), so one GPU is an A40, as for the
    # pilot's R3; no node selector or affinity is set.
    assert "nodeSelector" not in text and "affinity" not in text
    assert values(text, "activeDeadlineSeconds") == [ACTIVE_DEADLINE_SECONDS]
    assert values(text, "maxDuration") == [MAX_DURATION]
    assert int(ACTIVE_DEADLINE_SECONDS) == ps.R3_WINDOW_HOURS * 3600
    assert MAX_DURATION == f"{ps.R3_WINDOW_HOURS}h"


def test_the_argo_readme_names_the_file():
    assert WORKFLOW_REL in ARGO_README.read_text(encoding="utf-8")
