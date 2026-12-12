"""The mosquito reference pilot's pins, launch and run records (task 3.6).

OpenSpec change ``add-mosquito-reference-point`` (advances #201, #237, #79), requirement "Pilot
runs carry provenance and pins". Git is never called: ``runner`` and ``is_ancestor`` are
injected, and the pilot directory is generated into a temporary folder.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

import _mref_fixtures as fx
import pytest

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks import mosquito_reference as mr
from mosquito_cfd.benchmarks import mosquito_reference_report as rep

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMIT = "c0ffee" + "0" * 34
GRADER = "mosquito_cfd.benchmarks.wing_convergence:wing_grid_convergence_3grid"
# The record fields the spec names ("Pilot runs carry provenance and pins").
SPEC_FIELDS = (
    "name",
    "kind",
    "kinematics",
    "dx",
    "deck_path",
    "deck_sha256",
    "image_digest",
    "iamrex_label",
    "command",
    "gpu_model",
    "host",
    "wall_time_s",
    "steps",
    "seconds_per_step",
    "dt_min",
    "dt_min_interior",
    "force_csv_sha256",
    "run_log_sha256",
    "start_commit",
    "launched_at",
    "recorded_at",
    "python_minor",
    "gated_sha256",
    "dependency_sha256",
)

# --------------------------------------------------------------------------- the closure check

BP_PINS = [
    *(("functions", k) for k in bp.PINNED_FUNCTIONS),
    *(("classes", k) for k in bp.PINNED_CLASSES),
    *(("constants", k) for k in bp.PINNED_CONSTANTS),
]


def _bp_pins(drop: tuple[str, str] | None = None) -> dict[str, list[str]]:
    pins = {
        "functions": list(bp.PINNED_FUNCTIONS),
        "classes": list(bp.PINNED_CLASSES),
        "constants": list(bp.PINNED_CONSTANTS),
    }
    if drop is not None:
        pins[drop[0]].remove(drop[1])
    return pins


def test_closure_matches_the_boundary_pilots_on_its_committed_pins():
    """Scenario: The closure check matches the boundary pilot's (the committed pins)."""
    pins = _bp_pins()
    assert rep.closure_problems_for(bpr.GATED_MODULE, **pins) == bpr.closure_problems(
        **pins
    )


@pytest.mark.parametrize("drop", BP_PINS, ids=[k for _, k in BP_PINS])
def test_closure_matches_the_boundary_pilots_with_one_pin_removed(drop):
    """Scenario: The closure check matches the boundary pilot's (each single pin removed)."""
    pins = _bp_pins(drop)
    assert rep.closure_problems_for(bpr.GATED_MODULE, **pins) == bpr.closure_problems(
        **pins
    )


def test_the_closure_of_this_modules_pins_is_empty():
    assert (
        rep.closure_problems_for(
            rep.GATED_MODULE,
            mr.PINNED_FUNCTIONS,
            mr.PINNED_CLASSES,
            mr.PINNED_CONSTANTS,
        )
        == []
    )


def test_removing_the_grader_from_this_modules_pins_names_it():
    functions = [f for f in mr.PINNED_FUNCTIONS if f != GRADER]
    assert len(functions) == len(mr.PINNED_FUNCTIONS) - 1
    problems = rep.closure_problems_for(
        rep.GATED_MODULE, functions, mr.PINNED_CLASSES, mr.PINNED_CONSTANTS
    )
    assert problems == [
        f"function {GRADER} is used by {rep.GATED_MODULE} but not pinned"
    ]


def test_the_closure_rejects_a_function_pinned_as_a_constant():
    """A function key listed with the constants does not cover the function."""
    functions = [f for f in mr.PINNED_FUNCTIONS if f != GRADER]
    problems = rep.closure_problems_for(
        rep.GATED_MODULE,
        functions,
        mr.PINNED_CLASSES,
        [*mr.PINNED_CONSTANTS, GRADER],
    )
    assert problems == [
        f"function {GRADER} is used by {rep.GATED_MODULE} but not pinned"
    ]


FAKE_GATED = "mosquito_cfd._mref_closure_fake_gated"
FAKE_DEP = "mosquito_cfd._mref_closure_fake_dep"
FAKE_SOURCES = {
    FAKE_DEP: "LIMIT = 3\n\n\nclass Box:\n    def size(self):\n        return LIMIT\n",
    FAKE_GATED: f"from {FAKE_DEP} import Box\n\n\ndef f():\n    return Box()\n",
}


def test_the_closure_follows_the_body_of_a_pinned_class(monkeypatch):
    """A constant used only inside a pinned class is still part of the closure.

    No committed pin is reachable only through a class, so two throwaway modules stand in.
    """
    for name in (FAKE_DEP, FAKE_GATED):
        module = types.ModuleType(name)
        exec(compile(FAKE_SOURCES[name], name, "exec"), module.__dict__)
        monkeypatch.setitem(sys.modules, name, module)
    real = bpr.module_source
    monkeypatch.setattr(
        bpr,
        "module_source",
        lambda m: FAKE_SOURCES[m] if m in FAKE_SOURCES else real(m),
    )
    box, limit = f"{FAKE_DEP}:Box", f"{FAKE_DEP}:LIMIT"
    assert rep.closure_problems_for(FAKE_GATED, [], [], []) == [
        f"class {box} is used by {FAKE_GATED} but not pinned"
    ]
    assert rep.closure_problems_for(FAKE_GATED, [], [box], []) == [
        f"constant {limit} is used by {FAKE_DEP} but not pinned"
    ]
    assert rep.closure_problems_for(FAKE_GATED, [], [box], [limit]) == []


def test_the_gated_files_are_the_preregistration_and_the_module():
    assert mr.GATED_FILES == (
        "examples/mosquito_reference/PREREGISTRATION.md",
        "src/mosquito_cfd/benchmarks/mosquito_reference.py",
    )
    assert set(rep.gated_hashes(REPO_ROOT)) == set(mr.GATED_FILES)


# --------------------------------------------------------------------------- fixtures


@pytest.fixture(scope="module")
def pilot(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("pilot") / "mosquito_reference"
    mr.write_pilot_files(mr.build_pilot_files(REPO_ROOT), folder)
    return folder


def _runner(*, porcelain: bytes = b"", fetch: int = 0, head: str = COMMIT):
    calls = []

    def run(argv, **kwargs):
        calls.append(list(argv))
        if argv[:2] == ["git", "fetch"]:
            return subprocess.CompletedProcess(argv, fetch, b"", b"")
        if argv[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(argv, 0, head.encode() + b"\n", b"")
        if argv[:2] == ["git", "status"]:
            return subprocess.CompletedProcess(argv, 0, porcelain, b"")
        if argv[:2] == ["git", "ls-files"]:
            return subprocess.CompletedProcess(argv, 0, b"H examples/x\n", b"")
        raise AssertionError(f"unexpected git call {argv}")

    run.calls = calls
    return run


def _launch(pilot, run_dir, name="VAL_C_PROBE", **kwargs):
    runner = kwargs.pop("runner", _runner())
    is_ancestor = kwargs.pop("is_ancestor", lambda a, b: True)
    return rep.launch(
        REPO_ROOT,
        run_dir,
        name,
        runner=runner,
        is_ancestor=is_ancestor,
        pilot_dir=pilot,
        now="2026-12-11T00:00:00+00:00",
        **kwargs,
    )


def _finish_run(run_dir: Path, name: str, n_steps: int, *, last_dt="0.00025") -> None:
    kin = mr.KINEMATICS[1] if name.startswith("VAL") else mr.KINEMATICS[0]
    rows = fx.with_init_iter(fx.cos_rows(kin, n_steps, 1.0, 0.5), 3)
    fx.write_csv(run_dir / "IB_Particle_1.csv", rows)
    lines = []
    for n in range(1, n_steps + 1):
        dt = last_dt if n == n_steps else "0.00025"
        lines += [
            f"STEP = {n} TIME = {n * 0.00025} DT = {dt}",
            "max(abs(u/v/w))  = 1 2 3",
        ]
    (run_dir / "run.log").write_text(
        "\n".join([*lines, "Run time = 40.0"]) + "\n", encoding="utf-8"
    )
    (run_dir / "command.txt").write_text(f"amr3d inputs.3d.{name}\n", encoding="utf-8")


def _record(pilot, run_dir, **kwargs) -> dict:
    return rep.build_record(
        run_dir=run_dir,
        repo_root=REPO_ROOT,
        pilot_dir=pilot,
        gpu_model=kwargs.pop("gpu_model", "NVIDIA A40"),
        host=kwargs.pop("host", "cluster"),
        image_digest=kwargs.pop("image_digest", mr.IMAGE.rpartition("@")[2]),
        recorded_at="2026-12-11T01:00:00+00:00",
        **kwargs,
    )


@pytest.fixture(scope="module")
def probe_record(pilot, tmp_path_factory) -> dict:
    run_dir = tmp_path_factory.mktemp("runs") / "VAL_C_PROBE"
    _launch(pilot, run_dir)
    _finish_run(run_dir, "VAL_C_PROBE", 400)
    return _record(pilot, run_dir)


def _refusals(pilot, records, **kwargs) -> dict[str, list[str]]:
    return rep.record_refusals(
        records,
        repo_root=REPO_ROOT,
        manifest=rep.load_manifest(pilot),
        is_ancestor=kwargs.pop("is_ancestor", lambda a, b: True),
        current=kwargs.pop("current", rep.current_pins(REPO_ROOT)),
        **kwargs,
    )


# --------------------------------------------------------------------------- launch


def test_launch_accepts_a_safe_start(pilot, tmp_path):
    """Scenario: Launch refuses an unsafe start and accepts a safe one (the safe start)."""
    run_dir = tmp_path / "MREF_F"
    state = _launch(pilot, run_dir, "MREF_F")
    written = json.loads((run_dir / "launch.json").read_text(encoding="utf-8"))
    assert written == state
    assert written["start_commit"] == COMMIT
    assert written["name"] == "MREF_F" and written["kind"] == "run"
    assert (run_dir / "inputs.3d.MREF_F").read_bytes() == (
        pilot / "decks" / "inputs.3d.MREF_F"
    ).read_bytes()
    assert (run_dir / "wing.vertex").read_bytes() == (
        REPO_ROOT / "examples" / "flapping_wing" / "wing.vertex"
    ).read_bytes()


@pytest.mark.parametrize(
    ("kwargs", "where", "reason"),
    [
        pytest.param(
            {"runner": _runner(porcelain=b" M src/x.py\n")},
            "out",
            "the tree is dirty",
            id="dirty",
        ),
        pytest.param(
            {"is_ancestor": lambda a, b: False},
            "out",
            "is not on origin/main",
            id="off-main",
        ),
        pytest.param({}, "inside", "is inside the checkout", id="inside"),
        pytest.param(
            {"runner": _runner(fetch=1)},
            "out",
            "git fetch origin main failed",
            id="fetch",
        ),
    ],
)
def test_launch_refuses_an_unsafe_start(pilot, tmp_path, kwargs, where, reason):
    """Scenario: Launch refuses an unsafe start and accepts a safe one (the refusals)."""
    run_dir = (
        tmp_path / "MREF_F"
        if where == "out"
        else REPO_ROOT / ".mref_launch_test" / "MREF_F"
    )
    stray = REPO_ROOT / ".mref_launch_test"
    assert not stray.exists()
    try:
        with pytest.raises(rep.LaunchRefused, match=reason):
            _launch(pilot, run_dir, "MREF_F", **kwargs)
        assert not run_dir.exists()
        assert not stray.exists()
    finally:
        # A broken refusal must not leave a run directory in the checkout.
        shutil.rmtree(stray, ignore_errors=True)


def test_launch_refuses_an_unknown_name_and_a_second_launch(pilot, tmp_path):
    with pytest.raises(rep.LaunchRefused, match="NOPE is not a deck"):
        _launch(pilot, tmp_path / "x", "NOPE")
    _launch(pilot, tmp_path / "y", "VAL_C")
    with pytest.raises(rep.LaunchRefused, match="launched already"):
        _launch(pilot, tmp_path / "y", "VAL_C")


# --------------------------------------------------------------------------- records


def test_a_probe_record(probe_record):
    """A probe has its own record kind."""
    rec = probe_record
    assert set(SPEC_FIELDS) <= set(rep.RECORD_FIELDS)
    assert rep.record_field_problems(rec) == []
    assert rec["name"] == "VAL_C_PROBE" and rec["kind"] == "probe"
    assert rec["kinematics"] == "val" and rec["dx"] == 0.125
    assert rec["deck_path"] == "decks/inputs.3d.VAL_C_PROBE"
    assert rec["steps"] == 400
    assert rec["dt_min_interior"] == 0.00025
    assert rec["wall_time_s"] == 40.0 and rec["seconds_per_step"] == 0.1
    assert rec["start_commit"] == COMMIT
    assert rec["python_minor"] == f"{sys.version_info.major}.{sys.version_info.minor}"
    assert rec["gated_sha256"] == rep.gated_hashes(REPO_ROOT)
    assert rec["dependency_sha256"] == rep.dependency_hashes()
    assert set(rec["dependency_sha256"]) == {
        *mr.PINNED_FUNCTIONS,
        *mr.PINNED_CLASSES,
        *mr.PINNED_CONSTANTS,
    }
    assert rec["arena_failures"] == []


def test_the_fixture_record_is_accepted(pilot, probe_record):
    assert _refusals(pilot, {"VAL_C_PROBE": probe_record}) == {"VAL_C_PROBE": []}


def test_a_run_record_and_the_clamped_final_step(pilot, tmp_path):
    run_dir = tmp_path / "VAL_C"
    _launch(pilot, run_dir, "VAL_C")
    _finish_run(run_dir, "VAL_C", 500, last_dt="0.0002499999990")
    rec = _record(pilot, run_dir, gpu_model="NVIDIA RTX A5000", host="gh-04")
    assert rec["kind"] == "run"
    assert rec["dt_min"] == 0.0002499999990 and rec["dt_min_interior"] == 0.00025
    assert _refusals(pilot, {"VAL_C": rec}) == {"VAL_C": []}


def test_an_arena_failure_is_recorded(pilot, tmp_path):
    run_dir = tmp_path / "VAL_F_PROBE"
    _launch(pilot, run_dir, "VAL_F_PROBE")
    _finish_run(run_dir, "VAL_F_PROBE", 10)
    with (run_dir / "run.log").open("a", encoding="utf-8") as fh:
        fh.write("amrex::Abort::0::Out of memory, see message above !!!\n")
    rec = _record(pilot, run_dir)
    assert rec["arena_failures"] == [
        "amrex::Abort::0::Out of memory, see message above !!!"
    ]


def _wing_convergence_changed(module: str) -> str:
    text = bpr.module_source(module)
    if module == "mosquito_cfd.benchmarks.wing_convergence":
        start = text.index("def wing_grid_convergence_3grid(")
        at = text.index("r > 1.0)", start)
        text = text[:at] + "r > 1.01)" + text[at + len("r > 1.0)") :]
    return text


def test_a_changed_pinned_definition_is_detected(pilot, probe_record):
    """Scenario: A changed pinned definition is detected."""
    current = rep.current_pins(REPO_ROOT, source=_wing_convergence_changed)
    old = probe_record["dependency_sha256"][GRADER]
    new = current["dependency_sha256"][GRADER]
    assert old != new
    refused = _refusals(pilot, {"VAL_C_PROBE": probe_record}, current=current)
    assert len(refused["VAL_C_PROBE"]) == 1
    assert GRADER in refused["VAL_C_PROBE"][0]
    assert refused["VAL_C_PROBE"][0].startswith("field dependency_sha256: ")
    entry = {
        "item": GRADER,
        "old_sha256": old,
        "new_sha256": new,
        "reason": "r",
        "pr": "#1",
    }
    deviations = rep.parse_deviations([entry])
    accepted = _refusals(
        pilot, {"VAL_C_PROBE": probe_record}, current=current, deviations=deviations
    )
    assert accepted == {"VAL_C_PROBE": []}


@pytest.mark.parametrize("field", list(rep.RECORD_FIELDS))
def test_each_missing_field_is_named(pilot, probe_record, field):
    rec = {k: v for k, v in probe_record.items() if k != field}
    assert _refusals(pilot, {"VAL_C_PROBE": rec}) == {
        "VAL_C_PROBE": [f"field {field} is missing"]
    }


@pytest.mark.parametrize(
    ("change", "named"),
    [
        pytest.param(
            {"deck_sha256": "0" * 64}, "field deck_sha256 matches no deck", id="deck"
        ),
        pytest.param(
            {"gated_sha256": "edit"},
            "field gated_sha256: examples/mosquito_reference/PREREGISTRATION.md changed",
            id="gated",
        ),
        pytest.param(
            {"python_minor": "3.99"}, "field python_minor 3.99 differs", id="minor"
        ),
        pytest.param(
            {"gpu_model": "NVIDIA RTX A5000"}, "field gpu_model", id="device-model"
        ),
        pytest.param(
            {"image_digest": "sha256:" + "1" * 64}, "field image_digest", id="image"
        ),
        pytest.param({"iamrex_label": "0" * 40}, "field iamrex_label", id="label"),
        pytest.param({"steps": 1.5}, "field steps has type float", id="type"),
        pytest.param({"dt_min": float("nan")}, "field dt_min is not finite", id="nan"),
        pytest.param({"kind": "full"}, "field kind 'full' is not one of", id="kind"),
        pytest.param(
            {"name": "VAL_C"}, "field name 'VAL_C' is not the file's name", id="name"
        ),
    ],
)
def test_each_refusal_names_its_cause(pilot, probe_record, change, named):
    """Scenario: Each refusal names its cause."""
    rec = dict(probe_record)
    for key, value in change.items():
        if value == "edit":
            value = {**rec[key], mr.GATED_FILES[0]: "0" * 64}
        rec[key] = value
    refused = _refusals(pilot, {"VAL_C_PROBE": rec})["VAL_C_PROBE"]
    assert any(p.startswith(named) for p in refused), refused


def test_a_start_commit_off_main_is_refused(pilot, probe_record):
    refused = _refusals(
        pilot, {"VAL_C_PROBE": probe_record}, is_ancestor=lambda a, b: False
    )
    assert refused == {"VAL_C_PROBE": ["field start_commit is not on origin/main"]}


@pytest.mark.parametrize("field", rep.DEVIATION_FIELDS)
def test_a_malformed_deviation_names_the_entry(field):
    entry = {
        "item": "x",
        "old_sha256": "a",
        "new_sha256": "b",
        "reason": "r",
        "pr": "#1",
    }
    ok = dict(entry, item="y")
    assert rep.parse_deviations([ok, entry]) == [ok, entry]
    del entry[field]
    with pytest.raises(ValueError, match=rf"entry 1 .* has no {field}"):
        rep.parse_deviations([ok, entry])
    entry[field] = "  "
    with pytest.raises(ValueError, match=rf"entry 1 .* has no {field}"):
        rep.parse_deviations([ok, entry])


def test_a_deviations_file_that_is_not_a_list_is_an_error(tmp_path):
    assert rep.load_deviations(tmp_path / "absent.json") == []
    (tmp_path / "d.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="not a list"):
        rep.load_deviations(tmp_path / "d.json")
