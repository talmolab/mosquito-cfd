"""The mosquito reference pilot's protected files, LF rule and cluster workflow (task 3.7).

OpenSpec change ``add-mosquito-reference-point`` (advances #201, #237, #79), requirement "The pilot
is isolated and frozen". The tests on the working tree run only while the change folder exists;
the injected-listing tests always run. The workflow is read with the line parser of #204's R3
workflow test (PyYAML is not a dependency).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from test_production_settling_workflow import (
    container_args,
    entries,
    parameters,
    paths,
    values,
)

from mosquito_cfd.benchmarks import mosquito_reference as mr
from mosquito_cfd.benchmarks import mosquito_reference_report as rep

REPO_ROOT = Path(__file__).resolve().parents[1]
PILOT = REPO_ROOT / "examples" / "mosquito_reference"
CHANGE = REPO_ROOT / "openspec" / "changes" / "add-mosquito-reference-point"
#: The spec's protected globs ("The pilot is isolated and frozen").
GLOBS = (
    "examples/flapping_wing/inputs.3d.validation",
    "examples/flapping_wing/wing.vertex",
    "examples/boundary_pilot/records/*.json",
    "examples/boundary_pilot/decks/*",
    "src/mosquito_cfd/force_surrogate/settling.py",
    "src/mosquito_cfd/benchmarks/boundary_pilot.py",
    "src/mosquito_cfd/benchmarks/boundary_pilot_report.py",
    "src/mosquito_cfd/benchmarks/wing_convergence.py",
)

active_only = pytest.mark.skipif(
    not CHANGE.is_dir(),
    reason="openspec/changes/add-mosquito-reference-point/ is archived: the protected files "
    "are no longer checked",
)


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout


def _listing() -> str:
    return _git("ls-files", "-s", "--", *(f":(glob){g}" for g in GLOBS))


def _protected() -> dict[str, str]:
    return json.loads((PILOT / rep.PROTECTED_NAME).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- protected files


@active_only
def test_the_protected_files_are_untouched():
    """Scenario: Protected files are untouched (the committed listing)."""
    listing = rep.parse_ls_files(_listing())
    assert len(listing) > 8  # every glob matched something
    assert rep.protected_problems(listing, _protected()) == []


BLOB = "examples/flapping_wing/wing.vertex"


def test_a_changed_blob_is_named():
    protected = _protected()
    listing = dict(protected)
    listing[BLOB] = "0" * 40
    assert rep.protected_problems(listing, protected) == [
        f"{BLOB}: blob 000000000000, protected.json has {protected[BLOB][:12]}"
    ]


def test_an_added_file_under_a_protected_glob_is_named():
    protected = _protected()
    listing = {**protected, "examples/boundary_pilot/decks/inputs.3d.NEW": "1" * 40}
    assert rep.protected_problems(listing, protected) == [
        "examples/boundary_pilot/decks/inputs.3d.NEW: tracked under a protected glob but not "
        "in protected.json"
    ]


def test_a_removed_key_is_named():
    protected = _protected()
    fewer = {k: v for k, v in protected.items() if k != BLOB}
    assert rep.protected_problems(protected, fewer) == [
        f"{BLOB}: tracked under a protected glob but not in protected.json"
    ]


def test_an_untracked_protected_file_is_named():
    protected = _protected()
    listing = {k: v for k, v in protected.items() if k != BLOB}
    assert rep.protected_problems(listing, protected) == [
        f"{BLOB}: in protected.json but not tracked"
    ]


def test_a_listing_line_that_is_not_ls_files_is_refused():
    good = "100644 " + "a" * 40 + " 0\texamples/x"
    assert rep.parse_ls_files(good + "\n") == {"examples/x": "a" * 40}
    with pytest.raises(ValueError, match="not a git ls-files -s line"):
        rep.parse_ls_files("100644 abc 0\texamples/x\n")


def test_the_protected_set_covers_each_glob():
    keys = set(_protected())
    for glob in GLOBS:
        stem = glob.split("*", 1)[0]
        assert any(k.startswith(stem) for k in keys), glob


def test_the_committed_deviations_file_is_empty():
    assert (PILOT / rep.DEVIATIONS_NAME).read_bytes() == b"[]\n"
    assert rep.load_deviations(PILOT / rep.DEVIATIONS_NAME) == []


# --------------------------------------------------------------------------- LF


def test_pilot_files_are_lf():
    """Scenario: Pilot files are LF."""
    out = _git(
        "check-attr",
        "eol",
        "--",
        "examples/mosquito_reference/LAUNCH",
        "examples/mosquito_reference/records/x.log",
    )
    assert out.splitlines() == [
        "examples/mosquito_reference/LAUNCH: eol: lf",
        "examples/mosquito_reference/records/x.log: eol: lf",
    ]


def test_no_tracked_pilot_file_holds_a_carriage_return():
    tracked = _git("ls-files", "--", "examples/mosquito_reference/").split()
    assert tracked, "nothing tracked under examples/mosquito_reference/"
    crlf = [p for p in tracked if b"\r" in (REPO_ROOT / p).read_bytes()]
    assert crlf == []


def test_no_pilot_path_holds_a_corpus_name():
    """Scenario: No corpus name under the pilot directory (the tracked paths)."""
    tracked = _git("ls-files", "--", "examples/mosquito_reference/").split()
    assert mr.corpus_name_problems(tracked) == []


# --------------------------------------------------------------------------- the cluster workflow

WORKFLOW_REL = "examples/mosquito_reference/cluster/fine_runs.yaml"
ARGO_README = REPO_ROOT / "cluster" / "argo" / "README.md"
IMAGE = (
    "ghcr.io/talmolab/mosquito-cfd@sha256:"
    "bdfbc990f31b446b691126ca6453e816974d00ae5749f2f377d6d55a40f90271"
)
RUN_TEMPLATE = ("spec", "templates", "[run-config]")
FINE = ("spec", "templates", "[fine]", "dag", "tasks")


def _text() -> str:
    return (REPO_ROOT / WORKFLOW_REL).read_text(encoding="utf-8")


def test_the_workflow_is_a_workflow_with_the_pilot_image():
    text = _text()
    assert values(text, "kind") == ["Workflow"]
    params = parameters(text)
    assert params["image"] == IMAGE == mr.IMAGE
    assert params["docker-digest"] == IMAGE
    assert values(text, "image") == ["{{workflow.parameters.image}}"]
    assert paths(text, "image") == [RUN_TEMPLATE + ("container",)]


def test_the_workflow_runs_the_two_fine_decks_in_parallel():
    text = _text()
    tasks = [(p, k, v) for p, k, v in entries(text) if p[: len(FINE)] == FINE]
    names = [v for p, k, v in tasks if k == "name" and len(p) == len(FINE) + 1]
    assert names == ["run-mref-f", "run-val-f"]
    assert [v for _, k, v in tasks if k == "dependencies"] == []  # parallel
    task_args = [v for p, k, v in tasks if k == "value"]
    assert task_args == [
        "MREF_F",
        "decks/inputs.3d.MREF_F",
        "VAL_F",
        "decks/inputs.3d.VAL_F",
    ]
    for deck in ("decks/inputs.3d.MREF_F", "decks/inputs.3d.VAL_F"):
        files = mr.build_pilot_files(REPO_ROOT)
        assert "amrex.the_arena_init_size = 34359738368" in files[deck].decode().split(
            "\n"
        )
    # The rows a complete run to t = 2.25 writes (run_one_config --max-step), not max_step.
    assert parameters(text)["max-step"] == "9000" == str(round(2.25 / mr.FIXED_DT))
    args = container_args(text)
    assert args[args.index("--input-file") + 1] == "{{inputs.parameters.input-file}}"
    assert args[args.index("--config-name") + 1] == "{{inputs.parameters.config-name}}"
    assert args[args.index("--max-step") + 1] == "{{workflow.parameters.max-step}}"
    assert values(text, "path") == [
        "/hpi/hpi_dev/users/eberrigan/mosquito-cfd/examples/mosquito_reference"
    ]


def test_the_workflow_is_non_preemptible_with_a_36_hour_window():
    text = _text()
    assert values(text, "priorityClassName") == ["high"]
    assert paths(text, "priorityClassName") == [RUN_TEMPLATE]
    assert values(text, "preemptible") == ["false"]
    assert values(text, "activeDeadlineSeconds") == [str(36 * 3600)]
    assert paths(text, "activeDeadlineSeconds") == [("spec",)]
    # Equal to the deadline: Argo's maxDuration also ends the RUNNING attempt (#204's R3,
    # 2026-12-16), so any shorter value would end a fine run before its deadline.
    assert values(text, "maxDuration") == ["36h"]
    assert paths(text, "maxDuration") == [RUN_TEMPLATE + ("retryStrategy", "backoff")]
    max_hours = values(text, "maxDuration")[0].removesuffix("h")
    assert int(max_hours) * 3600 == int(values(text, "activeDeadlineSeconds")[0])
    # The deadline is the only limit on a running attempt: no template or default timeout, in
    # any spelling (a quoted key or a JSON patch string hides it from `values`).
    assert values(text, "timeout") == []
    assert "timeout" not in text
    assert values(text, "limit") == ["5"]
    assert values(text, "nvidia.com/gpu") == ["1"]
    assert "nodeSelector" not in text and "affinity" not in text


def test_the_argo_readme_names_the_workflow():
    assert WORKFLOW_REL in ARGO_README.read_text(encoding="utf-8")
