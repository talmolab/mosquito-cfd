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
import pandas as pd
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


def _on_cluster(name: str) -> bool:
    host = {r.name: r.host for r in mr.RUN_TABLE} | {
        p.name: p.host for p in mr.PROBE_TABLE
    }
    return host[name] == rep.CLUSTER_HOST_CLASS


def _metadata(run_dir: Path, name: str, **changes) -> dict:
    """A run_metadata.json as run_one_config writes it on the cluster."""
    meta = {
        "docker_image": mr.IMAGE,
        "hardware": {"gpus": [{"model": "NVIDIA A40", "memory_mb": 46068}]},
        "config": name,
        "deck_sha256": rep._sha256_file(run_dir / f"inputs.3d.{name}"),
        "command": ["mpirun", "-np", "1", "amr3d", f"inputs.3d.{name}"],
        "status": "completed",
        "orchestration": {"workflow_uid": "uid-1", "pod": "pod-1", "retry": "0"},
    }
    meta.update(changes)
    return meta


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
    if _on_cluster(name):
        bpr.write_json(run_dir / "run_metadata.json", _metadata(run_dir, name))
    else:
        (run_dir / "command.txt").write_text(
            f"amr3d inputs.3d.{name}\n", encoding="utf-8"
        )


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
def gate(pilot, tmp_path_factory) -> tuple[Path, Path]:
    """Records and raw CSVs of the two gate probes, both admissible."""
    base = tmp_path_factory.mktemp("gate")
    records, raw = base / "records", base / "raw"
    records.mkdir()
    for name, steps in (("VAL_F_PROBE", 4000), ("MREF_F_PROBE", 400)):
        run_dir = base / "runs" / name
        _launch(pilot, run_dir, name)
        _finish_run(run_dir, name, steps)
        rep.write_record(records / f"{name}.json", _record(pilot, run_dir))
        (raw / name).mkdir(parents=True)
        shutil.copyfile(run_dir / "IB_Particle_1.csv", raw / name / "IB_Particle_1.csv")
    return records, raw


def _gate_copy(gate, tmp_path) -> tuple[Path, Path]:
    records, raw = tmp_path / "records", tmp_path / "raw"
    shutil.copytree(gate[0], records)
    shutil.copytree(gate[1], raw)
    return records, raw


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


def test_launch_accepts_a_safe_start(pilot, gate, tmp_path):
    """Scenario: Launch refuses an unsafe start and accepts a safe one (the safe start)."""
    run_dir = tmp_path / "MREF_F"
    state = _launch(pilot, run_dir, "MREF_F", records_dir=gate[0], raw_dir=gate[1])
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
    _launch(pilot, tmp_path / "y", "VAL_C_PROBE")
    with pytest.raises(rep.LaunchRefused, match="launched already"):
        _launch(pilot, tmp_path / "y", "VAL_C_PROBE")


def test_launch_refuses_a_run_directory_that_is_not_empty(pilot, tmp_path):
    run_dir = tmp_path / "VAL_C_PROBE"
    run_dir.mkdir()
    (run_dir / "IB_Particle_1.csv").write_text("stale\n", encoding="utf-8")
    with pytest.raises(rep.LaunchRefused, match="is not empty"):
        _launch(pilot, run_dir, "VAL_C_PROBE")
    assert sorted(p.name for p in run_dir.iterdir()) == ["IB_Particle_1.csv"]


def test_launch_refuses_a_deck_edited_after_the_manifest(pilot, tmp_path):
    edited = tmp_path / "pilot"
    shutil.copytree(pilot, edited)
    deck = edited / "decks" / "inputs.3d.VAL_C_PROBE"
    deck.write_bytes(deck.read_bytes() + b"# edited\n")
    with pytest.raises(rep.LaunchRefused, match="differs from its manifest sha256"):
        rep.launch(
            REPO_ROOT,
            tmp_path / "run",
            "VAL_C_PROBE",
            runner=_runner(),
            is_ancestor=lambda a, b: True,
            pilot_dir=edited,
        )
    assert not (tmp_path / "run").exists()


def test_a_full_run_needs_the_gate_probes(pilot, tmp_path):
    with pytest.raises(rep.LaunchRefused, match="VAL_F_PROBE, MREF_F_PROBE"):
        _launch(pilot, tmp_path / "VAL_C", "VAL_C")
    assert not (tmp_path / "VAL_C").exists()


def _without(records: Path, name: str) -> None:
    (records / f"{name}.json").unlink()


def _with_status(records: Path, name: str, status: str) -> None:
    path = records / f"{name}.json"
    rec = json.loads(path.read_text(encoding="utf-8"))
    rec["run_metadata"]["status"] = status
    rep.write_record(path, rec)


def _with_arena_failure(records: Path, name: str) -> None:
    path = records / f"{name}.json"
    rec = json.loads(path.read_text(encoding="utf-8"))
    rec["arena_failures"] = ["amrex::Abort::0::Out of memory, see message above !!!"]
    rep.write_record(path, rec)


@pytest.mark.parametrize(
    ("spoil", "reason"),
    [
        pytest.param(
            lambda records, raw: _without(records, "MREF_F_PROBE"),
            "MREF_F_PROBE: missing",
            id="absent",
        ),
        pytest.param(
            lambda records, raw: _with_arena_failure(records, "VAL_F_PROBE"),
            "VAL_F_PROBE: the log shows an arena allocation failure",
            id="arena",
        ),
        pytest.param(
            lambda records, raw: (
                raw / "VAL_F_PROBE" / "IB_Particle_1.csv"
            ).write_bytes((raw / "MREF_F_PROBE" / "IB_Particle_1.csv").read_bytes()),
            "VAL_F_PROBE: record refused: ",
            id="swapped-csv",
        ),
        pytest.param(
            lambda records, raw: (raw / "MREF_F_PROBE" / "IB_Particle_1.csv").unlink(),
            "MREF_F_PROBE: no force CSV",
            id="no-csv",
        ),
        pytest.param(
            lambda records, raw: _with_status(records, "VAL_F_PROBE", "failed"),
            "VAL_F_PROBE: record refused: field run_metadata: the run's status 'failed'",
            id="failed-status",
        ),
    ],
)
def test_a_full_run_is_refused_unless_both_gate_probes_are_admissible(
    pilot, gate, tmp_path, spoil, reason
):
    """Spec: the full runs SHALL start only if VAL_F_PROBE and MREF_F_PROBE are admissible."""
    records, raw = _gate_copy(gate, tmp_path)
    spoil(records, raw)
    run_dir = tmp_path / "VAL_C"
    with pytest.raises(
        rep.LaunchRefused, match="the gate probes are not admissible"
    ) as e:
        _launch(pilot, run_dir, "VAL_C", records_dir=records, raw_dir=raw)
    assert reason in str(e.value)
    assert not run_dir.exists()


def test_a_swapped_raw_csv_is_named(gate, tmp_path):
    records, raw = _gate_copy(gate, tmp_path)
    loaded = rep.load_records(records)
    csvs, problems = rep.raw_force_csvs(loaded, {}, raw)
    assert set(csvs) == {"VAL_F_PROBE", "MREF_F_PROBE"} and problems == {}
    swapped = raw / "VAL_F_PROBE" / "IB_Particle_1.csv"
    swapped.write_bytes((raw / "MREF_F_PROBE" / "IB_Particle_1.csv").read_bytes())
    csvs, problems = rep.raw_force_csvs(loaded, {}, raw)
    assert set(csvs) == {"MREF_F_PROBE"}
    assert problems == {
        "VAL_F_PROBE": [f"{swapped} differs from field force_csv_sha256"]
    }
    # A refused record's CSV is not read at all.
    csvs, problems = rep.raw_force_csvs(loaded, {"VAL_F_PROBE": ["x"]}, raw)
    assert set(csvs) == {"MREF_F_PROBE"} and problems == {}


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
    assert rec["wing_vertex_sha256"] == rep._sha256_file(REPO_ROOT / mr.WING_VERTEX)
    assert rec["run_metadata"] == {
        "deck_sha256": rec["deck_sha256"],
        "docker_image": mr.IMAGE,
        "status": "completed",
        "gpu_models": ["NVIDIA A40"],
    }
    assert rec["orchestration"] == {
        "workflow_uid": "uid-1",
        "pod": "pod-1",
        "retry": "0",
    }
    assert rec["command"] == ["mpirun", "-np", "1", "amr3d", "inputs.3d.VAL_C_PROBE"]


def test_the_fixture_record_is_accepted(pilot, probe_record):
    assert _refusals(pilot, {"VAL_C_PROBE": probe_record}) == {"VAL_C_PROBE": []}


def test_a_run_record_and_the_clamped_final_step(pilot, gate, tmp_path):
    run_dir = tmp_path / "VAL_C"
    _launch(pilot, run_dir, "VAL_C", records_dir=gate[0], raw_dir=gate[1])
    _finish_run(run_dir, "VAL_C", 500, last_dt="0.0002499999990")
    rec = _record(pilot, run_dir, gpu_model="NVIDIA RTX A5000", host="gh-04")
    assert rec["kind"] == "run"
    assert rec["dt_min"] == 0.0002499999990 and rec["dt_min_interior"] == 0.00025
    assert rec["run_metadata"] is None and rec["orchestration"] is None  # gh-04
    assert rec["command"] == "amr3d inputs.3d.VAL_C"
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


def _probe_dir(pilot, tmp_path, name="VAL_C_PROBE") -> Path:
    run_dir = tmp_path / name
    _launch(pilot, run_dir, name)
    _finish_run(run_dir, name, 400)
    return run_dir


def test_an_aborted_log_gives_null_timing_and_keeps_the_arena_failure(pilot, tmp_path):
    run_dir = _probe_dir(pilot, tmp_path)
    (run_dir / "run.log").write_text(
        "STEP = 1 TIME = 0.00025 DT = 0.00025\n"
        "amrex::Abort::0::Out of memory, see message above !!!\n",
        encoding="utf-8",
    )
    rec = _record(pilot, run_dir)
    assert rec["wall_time_s"] is None and rec["seconds_per_step"] is None
    assert rec["dt_min"] is None and rec["dt_min_interior"] is None
    assert rec["arena_failures"] == [
        "amrex::Abort::0::Out of memory, see message above !!!"
    ]
    assert rep.record_field_problems(rec) == []


def test_a_header_only_csv_is_recorded_with_no_steps(pilot, tmp_path):
    run_dir = _probe_dir(pilot, tmp_path)
    (run_dir / "IB_Particle_1.csv").write_text(
        "iStep,time,Fx,Fy,Fz\n", encoding="utf-8"
    )
    (run_dir / "run.log").write_text(
        "amrex::Abort::0::Out of memory, see message above !!!\n", encoding="utf-8"
    )
    rec = _record(pilot, run_dir)
    assert rec["steps"] == 0 and rec["seconds_per_step"] is None
    assert rec["arena_failures"] == [
        "amrex::Abort::0::Out of memory, see message above !!!"
    ]
    assert rep.record_field_problems(rec) == []


def test_a_command_with_a_blank_element_is_refused(pilot, tmp_path):
    run_dir = _probe_dir(pilot, tmp_path)
    meta = _metadata(run_dir, "VAL_C_PROBE", command=["amr3d", " "])
    bpr.write_json(run_dir / "run_metadata.json", meta)
    with pytest.raises(ValueError, match="the command is not a list of strings"):
        _record(pilot, run_dir)


def test_a_string_command_is_kept_whole(pilot, tmp_path):
    run_dir = _probe_dir(pilot, tmp_path)
    meta = _metadata(run_dir, "VAL_C_PROBE", command="mpirun amr3d inputs")
    bpr.write_json(run_dir / "run_metadata.json", meta)
    assert _record(pilot, run_dir)["command"] == "mpirun amr3d inputs"


@pytest.mark.parametrize(
    ("spoil", "message"),
    [
        pytest.param(
            lambda d: (d / "launch.json").unlink(),
            "launch.json is missing",
            id="launch",
        ),
        pytest.param(
            lambda d: bpr.write_json(d / "launch.json", {"kind": "probe"}),
            "launch.json has no name",
            id="no-name",
        ),
        pytest.param(
            lambda d: (d / "launch.json").write_text("{", encoding="utf-8"),
            "launch.json is not JSON",
            id="not-json",
        ),
        pytest.param(
            lambda d: (d / "run_metadata.json").unlink(),
            "neither command.txt nor run_metadata.json",
            id="no-command",
        ),
        pytest.param(
            lambda d: bpr.write_json(
                d / "run_metadata.json", _metadata(d, "VAL_C_PROBE", command=[1, 2])
            ),
            "the command is not a list of strings or a string",
            id="bad-command",
        ),
        pytest.param(
            lambda d: (d / "wing.vertex").unlink(),
            "wing.vertex is missing",
            id="no-vertex",
        ),
    ],
)
def test_a_malformed_run_directory_is_refused_by_name(pilot, tmp_path, spoil, message):
    run_dir = _probe_dir(pilot, tmp_path)
    spoil(run_dir)
    with pytest.raises(ValueError, match=message):
        _record(pilot, run_dir)


def test_the_geometry_the_solver_read_is_checked(pilot, tmp_path):
    """run_one_config stages its own wing.vertex; the record hashes what is there after."""
    run_dir = _probe_dir(pilot, tmp_path)
    (run_dir / "wing.vertex").write_text("stale geometry\n", encoding="utf-8")
    rec = _record(pilot, run_dir)
    assert _refusals(pilot, {"VAL_C_PROBE": rec}) == {
        "VAL_C_PROBE": ["field wing_vertex_sha256 is not the manifest's wing.vertex"]
    }


def _observed(**changes):
    def change(rec):
        return {**rec, "run_metadata": {**rec["run_metadata"], **changes}}

    return change


@pytest.mark.parametrize(
    ("change", "named"),
    [
        pytest.param(
            lambda rec: {**rec, "run_metadata": None},
            "field run_metadata is null; a cluster run's run_metadata.json is needed",
            id="cluster-no-metadata",
        ),
        pytest.param(
            _observed(deck_sha256="0" * 64),
            "field run_metadata: the solver's deck sha256 000000000000 is not deck_sha256",
            id="solver-deck",
        ),
        pytest.param(
            _observed(docker_image="ghcr.io/x@sha256:" + "1" * 64),
            "field run_metadata: the run's image",
            id="run-image",
        ),
        pytest.param(
            _observed(gpu_models=["NVIDIA RTX A4000"]),
            "field run_metadata: the run's GPUs",
            id="run-device",
        ),
        pytest.param(
            _observed(gpu_models=[]),
            "field run_metadata: the run's GPUs",
            id="run-device-none",
        ),
        pytest.param(
            _observed(gpu_models={"NVIDIA A40": 1}),
            "field run_metadata: the run's GPUs",
            id="run-device-mapping",
        ),
        pytest.param(
            _observed(gpu_models=[{"model": "NVIDIA A40"}]),
            "field run_metadata: the run's GPUs",
            id="run-device-not-a-name",
        ),
        pytest.param(
            _observed(gpu_models=[123, None]),
            "field run_metadata: the run's GPUs",
            id="run-device-not-text",
        ),
        pytest.param(
            _observed(docker_image=123),
            "field run_metadata: the run's image ''",
            id="run-image-not-text",
        ),
        pytest.param(
            _observed(status="failed"),
            "field run_metadata: the run's status 'failed' is not 'completed'",
            id="run-status",
        ),
        pytest.param(
            _observed(status=None),
            "field run_metadata: the run's status None is not 'completed'",
            id="run-status-none",
        ),
        pytest.param(
            lambda rec: {**rec, "gpu_model": "NVIDIA RTX A4000"},
            "field gpu_model 'NVIDIA RTX A4000'; expected an A40",
            id="device-substring",
        ),
        pytest.param(
            lambda rec: {**rec, "schema_version": 99},
            "field schema_version 99 is not 1",
            id="schema",
        ),
        pytest.param(
            lambda rec: {**rec, "kind": "run"},
            "field kind 'run'; its deck has 'probe'",
            id="kind-vs-deck",
        ),
        pytest.param(
            lambda rec: {**rec, "kinematics": "mref"},
            "field kinematics 'mref'; its deck has 'val'",
            id="kinematics-vs-deck",
        ),
        pytest.param(
            lambda rec: {**rec, "dx": 0.0625},
            "field dx 0.0625; its deck has 0.125",
            id="dx-vs-deck",
        ),
    ],
)
def test_each_provenance_refusal_names_its_cause(pilot, probe_record, change, named):
    refused = _refusals(pilot, {"VAL_C_PROBE": change(dict(probe_record))})
    assert named in refused["VAL_C_PROBE"] or any(
        p.startswith(named) for p in refused["VAL_C_PROBE"]
    ), refused


def test_a_gh04_record_carries_no_cluster_fields(pilot, gate, tmp_path):
    run_dir = tmp_path / "VAL_C"
    _launch(pilot, run_dir, "VAL_C", records_dir=gate[0], raw_dir=gate[1])
    _finish_run(run_dir, "VAL_C", 500)
    rec = _record(pilot, run_dir, gpu_model="NVIDIA RTX A5000", host="gh-04")
    assert _refusals(pilot, {"VAL_C": rec}) == {"VAL_C": []}
    changed = {
        **rec,
        "run_metadata": {"status": "failed"},
        "orchestration": {"pod": "p"},
    }
    assert _refusals(pilot, {"VAL_C": changed}) == {
        "VAL_C": [
            "field run_metadata is set; a gh-04 run has none",
            "field orchestration is set; a gh-04 run has none",
        ]
    }


def test_a_record_that_is_not_an_object_is_refused(pilot):
    assert _refusals(pilot, {"VAL_C_PROBE": 7}) == {
        "VAL_C_PROBE": ["the record is a int, not an object"]
    }


@pytest.mark.parametrize(
    ("hardware", "models"),
    [
        pytest.param([{"model": "NVIDIA A40"}], [], id="list"),
        pytest.param({"gpus": 3}, [], id="gpus-int"),
        pytest.param(
            {"gpus": [{"model": "NVIDIA A40"}, "x"]}, ["NVIDIA A40"], id="mixed"
        ),
    ],
)
def test_a_malformed_hardware_block_is_recorded_not_raised(
    pilot, tmp_path, hardware, models
):
    run_dir = _probe_dir(pilot, tmp_path)
    meta = _metadata(run_dir, "VAL_C_PROBE", hardware=hardware)
    bpr.write_json(run_dir / "run_metadata.json", meta)
    assert _record(pilot, run_dir)["run_metadata"]["gpu_models"] == models


@pytest.mark.parametrize(
    ("spoil", "message"),
    [
        pytest.param(
            lambda d: bpr.write_json(
                d / "launch.json",
                {
                    k: v
                    for k, v in json.loads(
                        (d / "launch.json").read_text("utf-8")
                    ).items()
                    if k != "start_commit"
                },
            ),
            "launch.json has no start_commit",
            id="no-start-commit",
        ),
        pytest.param(
            lambda d: (d / "IB_Particle_1.csv").write_text("", encoding="utf-8"),
            "IB_Particle_1.csv is not a CSV",
            id="empty-csv",
        ),
        pytest.param(
            lambda d: (d / "IB_Particle_1.csv").write_text(
                "time,Fx,Fy,Fz\n0,1,2,3\n", encoding="utf-8"
            ),
            "IB_Particle_1.csv has no column iStep",
            id="no-istep",
        ),
        pytest.param(
            lambda d: (d / "IB_Particle_1.csv").write_text(
                "iStep,time,Fx,Fy,Fz\nzero,0,1,2,3\n", encoding="utf-8"
            ),
            "IB_Particle_1.csv has a column iStep that is not numeric",
            id="text-istep",
        ),
        pytest.param(
            lambda d: (d / "IB_Particle_1.csv").write_text(
                "iStep,time,Fx,Fy,Fz\n0,0,True,2,3\n", encoding="utf-8"
            ),
            "IB_Particle_1.csv has a column Fx that is not numeric",
            id="bool-fx",
        ),
    ],
)
def test_a_malformed_launch_or_csv_is_refused_by_name(pilot, tmp_path, spoil, message):
    run_dir = _probe_dir(pilot, tmp_path)
    spoil(run_dir)
    with pytest.raises(ValueError, match=message):
        _record(pilot, run_dir)


def test_a_raw_csv_that_cannot_be_read_is_refused_not_raised(gate, tmp_path):
    records, raw = _gate_copy(gate, tmp_path)
    loaded = rep.load_records(records)
    for text, named in (
        ("", "is not a CSV"),
        ("a,b\n1,2\n", "has no column iStep"),
        ("iStep,time,Fx,Fy,Fz\n0,0,1,2,3\n1,0.00025,1,2,3,9,9\n", "is not a CSV"),
        (
            "iStep,time,Fx,Fy,Fz\nzero,0,1,2,3\n",
            "has a column iStep that is not numeric",
        ),
        ("iStep,time,Fx,Fy,Fz\n0,0,False,2,3\n", "has a column Fx that is not numeric"),
    ):
        csv = raw / "VAL_F_PROBE" / "IB_Particle_1.csv"
        csv.write_text(text, encoding="utf-8")
        recs = {**loaded, "VAL_F_PROBE": {**loaded["VAL_F_PROBE"]}}
        recs["VAL_F_PROBE"]["force_csv_sha256"] = rep._sha256_file(csv)
        csvs, problems = rep.raw_force_csvs(recs, {}, raw)
        assert set(csvs) == {"MREF_F_PROBE"}
        assert named in problems["VAL_F_PROBE"][0]


def test_a_header_only_raw_csv_is_read_not_refused(gate, tmp_path):
    records, raw = _gate_copy(gate, tmp_path)
    loaded = rep.load_records(records)
    csv = raw / "VAL_F_PROBE" / "IB_Particle_1.csv"
    csv.write_text("iStep,time,Fx,Fy,Fz\n", encoding="utf-8")
    recs = {**loaded, "VAL_F_PROBE": {**loaded["VAL_F_PROBE"]}}
    recs["VAL_F_PROBE"]["force_csv_sha256"] = rep._sha256_file(csv)
    csvs, problems = rep.raw_force_csvs(recs, {}, raw)
    assert set(csvs) == {"MREF_F_PROBE", "VAL_F_PROBE"} and not problems
    recs["VAL_F_PROBE"]["steps"] = 0
    table = rep.force_table(csvs)
    errors: dict[str, str] = {}
    frames = rep.run_frames(recs, table, refusals={}, errors=errors)
    assert "VAL_F_PROBE" not in frames
    assert errors["VAL_F_PROBE"] == "the force CSV has no rows"
    entry = rep.probe_admissibility(recs, frames, {}, errors=errors)["VAL_F_PROBE"]
    assert "the force CSV has no rows" in entry["reasons"]
    assert "no force CSV" not in entry["reasons"]


def test_a_full_runs_record_that_is_not_an_object_is_named_in_the_report():
    table = pd.DataFrame(columns=list(rep.TABLE_COLUMNS))
    why = ["the record is a list, not an object"]
    report = rep.build_report({"VAL_F": [1, 2]}, table, refusals={"VAL_F": why})
    assert report["runs"]["VAL_F"] == {
        "admissible": False,
        "reasons": ["record refused: the record is a list, not an object"],
    }
    unrefused = rep.build_report({"VAL_F": [1, 2]}, table, refusals={})
    assert unrefused["records"]["accepted"] == []


def test_the_device_check_matches_whole_words():
    assert rep.gpu_matches("A40", "NVIDIA A40")
    assert rep.gpu_matches("A40", "A40-48Q")
    assert not rep.gpu_matches("A40", "NVIDIA RTX A4000")
    assert not rep.gpu_matches("A40", "NVIDIA A400")
    assert rep.gpu_matches("A5000", "NVIDIA RTX A5000")


# --------------------------------------------------------------------------- the command line


def _cli():
    import importlib.util

    script = REPO_ROOT / "scripts" / "mosquito_reference.py"
    spec = importlib.util.spec_from_file_location("mosquito_reference_cli", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def on_main(monkeypatch):
    """Every start commit is on origin/main (the CLI cannot inject ``is_ancestor``)."""
    monkeypatch.setattr(bpr, "_git_is_ancestor", lambda root, runner: lambda a, b: True)


def test_record_writes_nothing_when_the_record_would_be_refused(
    pilot, tmp_path, capsys, on_main
):
    run_dir = _probe_dir(pilot, tmp_path)
    out = tmp_path / "records"
    argv = [
        "record",
        "--run-dir",
        str(run_dir),
        "--records-dir",
        str(out),
        "--host",
        "cluster",
        "--image-digest",
        mr.IMAGE.rpartition("@")[2],
        "--pilot-dir",
        str(pilot),
    ]
    cli = _cli()
    assert cli.main([*argv, "--gpu-model", "NVIDIA RTX A4000"]) == 1
    err = capsys.readouterr().err
    assert "refused: VAL_C_PROBE: field gpu_model" in err and "nothing written" in err
    assert not (out / "VAL_C_PROBE.json").exists()
    assert cli.main([*argv, "--gpu-model", "NVIDIA A40"]) == 0
    assert rep.load_records(out)["VAL_C_PROBE"]["gpu_model"] == "NVIDIA A40"
    assert cli.main([*argv, "--gpu-model", "NVIDIA A40"]) == 1
    assert "records are never overwritten" in capsys.readouterr().err


def test_record_refuses_a_run_directory_without_launch_json(pilot, tmp_path, capsys):
    argv = ["record", "--run-dir", str(tmp_path), "--records-dir", str(tmp_path / "o")]
    argv += ["--gpu-model", "A40", "--host", "h", "--image-digest", "x"]
    assert _cli().main([*argv, "--pilot-dir", str(pilot)]) == 1
    assert "refused: launch.json is missing" in capsys.readouterr().err


def test_report_without_a_table_or_raw_data_is_an_error(pilot, tmp_path, capsys):
    mine = tmp_path / "pilot"
    shutil.copytree(pilot, mine)
    argv = ["report", "--records-dir", str(tmp_path / "none"), "--pilot-dir", str(mine)]
    assert _cli().main(argv) == 1
    assert "mref_forces.csv is missing; give --raw-dir" in capsys.readouterr().err
    assert not (mine / rep.REPORT_NAME).exists()


def test_report_refuses_a_raw_csv_that_is_not_the_recorded_one(
    pilot, gate, tmp_path, capsys, on_main
):
    mine = tmp_path / "pilot"
    shutil.copytree(pilot, mine)
    records, raw = _gate_copy(gate, tmp_path)
    cli = _cli()
    argv = ["report", "--records-dir", str(records), "--raw-dir", str(raw)]
    argv += ["--pilot-dir", str(mine)]
    assert cli.main(argv) == 0
    report = json.loads((mine / rep.REPORT_NAME).read_text(encoding="utf-8"))
    assert report["probes"]["VAL_F_PROBE"]["admissible"]
    swapped = raw / "VAL_F_PROBE" / "IB_Particle_1.csv"
    swapped.write_bytes((raw / "MREF_F_PROBE" / "IB_Particle_1.csv").read_bytes())
    capsys.readouterr()
    assert cli.main(argv) == 1
    assert "differs from field force_csv_sha256" in capsys.readouterr().err
    report = json.loads((mine / rep.REPORT_NAME).read_text(encoding="utf-8"))
    assert not report["probes"]["VAL_F_PROBE"]["admissible"]
    assert set(report["table_sha256"]) == {"MREF_F_PROBE"}


def test_report_refuses_a_record_that_is_not_an_object(
    pilot, gate, tmp_path, capsys, on_main
):
    mine = tmp_path / "pilot"
    shutil.copytree(pilot, mine)
    records, raw = _gate_copy(gate, tmp_path)
    (records / "VAL_F_PROBE.json").write_text("[1, 2]\n", encoding="utf-8")
    argv = ["report", "--records-dir", str(records), "--raw-dir", str(raw)]
    assert _cli().main([*argv, "--pilot-dir", str(mine)]) == 1
    assert "not an object" in capsys.readouterr().err
    report = json.loads((mine / rep.REPORT_NAME).read_text(encoding="utf-8"))
    assert report["probes"]["VAL_F_PROBE"] == {
        "admissible": False,
        "reasons": ["record refused: the record is a list, not an object"],
    }
    assert report["records"]["refused"] == {
        "VAL_F_PROBE": ["the record is a list, not an object"]
    }


def test_report_refuses_a_table_that_is_not_the_pilots(pilot, tmp_path, capsys):
    mine = tmp_path / "pilot"
    shutil.copytree(pilot, mine)
    (mine / rep.TABLE_NAME).write_text("run,x\nA,1\n", encoding="utf-8")
    argv = ["report", "--records-dir", str(tmp_path / "none"), "--pilot-dir", str(mine)]
    assert _cli().main(argv) == 1
    assert (
        "are not ['run', 'iStep', 'time', 'Fx', 'Fy', 'Fz']" in capsys.readouterr().err
    )
    assert not (mine / rep.REPORT_NAME).exists()


def test_report_names_an_empty_table(pilot, tmp_path, capsys):
    mine = tmp_path / "pilot"
    shutil.copytree(pilot, mine)
    (mine / rep.TABLE_NAME).write_text("", encoding="utf-8")
    assert _cli().main(["report", "--pilot-dir", str(mine)]) == 1
    assert f"{rep.TABLE_NAME} is not a CSV" in capsys.readouterr().err
    assert not (mine / rep.REPORT_NAME).exists()


def test_launch_from_the_command_line_refuses_a_run_directory_inside(pilot, capsys):
    run_dir = REPO_ROOT / ".mref_cli_launch_test"
    try:
        argv = ["launch", "--run", "VAL_C_PROBE", "--run-dir", str(run_dir)]
        assert _cli().main([*argv, "--pilot-dir", str(pilot)]) == 1
        assert "is inside the checkout" in capsys.readouterr().err
        assert not run_dir.exists()
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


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
        pytest.param({"steps": True}, "field steps has type bool", id="bool"),
        pytest.param(
            {"arena_failures": [1]},
            "field arena_failures holds a value that is not a string",
            id="arena-not-text",
        ),
        pytest.param(
            {"command": [1, {"a": 2}]},
            "field command is not a non-empty list of non-blank strings",
            id="command-not-text",
        ),
        pytest.param(
            {"command": []}, "field command is not a non-empty", id="no-command"
        ),
        pytest.param({"command": "  "}, "field command is empty", id="blank-command"),
        pytest.param(
            {"command": ["amr3d", ""]},
            "field command is not a non-empty list of non-blank strings",
            id="blank-command-element",
        ),
        pytest.param(
            {"orchestration": {}}, "field orchestration is empty", id="no-orchestration"
        ),
        pytest.param(
            {"orchestration": None},
            "field orchestration is empty",
            id="null-orchestration",
        ),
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
