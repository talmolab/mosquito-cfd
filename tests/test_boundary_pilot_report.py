"""Tests for the boundary pilot's launch, records, pins, report and figure (ungated module).

OpenSpec change ``decide-boundary-model``; each test names the spec scenario it implements
(capability ``flapping-wing-boundary-model``, requirements "Pilot launch, records, pins and
provenance" and "Pilot report and data products are reproducible from the repository").
Git is always injected (``runner=``), because CI's checkout is shallow.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import _boundary_pilot_fixture as fx
import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import boundary_pilot_report as rep

REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "tests" / "fixtures" / "boundary_pilot"
DECKS = REPO / "examples" / "boundary_pilot" / "decks"
HEAD = "2" * 40


class FakeGit:
    """A ``subprocess.run`` fake for the git calls of launch, provenance and ancestry."""

    def __init__(self, *, fetch=0, porcelain="", ancestor=0, head=HEAD):
        self.fetch, self.porcelain, self.ancestor, self.head = (
            fetch,
            porcelain,
            ancestor,
            head,
        )
        self.calls: list[list[str]] = []

    def __call__(self, argv, **kwargs):
        args = list(argv[1:])
        self.calls.append(args)
        out, code = b"", 0
        if args[:1] == ["fetch"]:
            code = self.fetch
        elif args[:2] == ["rev-parse", "HEAD"]:
            out = (self.head + "\n").encode()
        elif args[:1] == ["rev-parse"]:
            code = 0
        elif args[:1] == ["status"]:
            out = self.porcelain.encode()
        elif args[:2] == ["ls-files", "-v"]:
            out = b""
        elif args[:2] == ["merge-base", "--is-ancestor"]:
            code = self.ancestor
        elif args[:1] == ["show"]:
            rel = args[1].split(":", 1)[1]
            path = REPO / rel
            out, code = (path.read_bytes(), 0) if path.exists() else (b"", 128)
        else:
            raise AssertionError(f"unexpected git call {args}")
        return subprocess.CompletedProcess(argv, code, out, b"")


# ------------------------------------------------------------------ Launch


def test_launch_refusals(tmp_path):
    """Scenario: Launch refusals."""
    records = tmp_path / "records"
    # A stand-in checkout, so that no refusal (or a mutant of one) writes into the repository.
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    cases = [
        (FakeGit(fetch=1), records, "fetch"),
        (FakeGit(porcelain=" M src/x.py\n"), records, "dirty"),
        (FakeGit(ancestor=1), records, "ancestor"),
        (FakeGit(), checkout / "examples" / "records", "inside the repository"),
    ]
    for runner, folder, reason in cases:
        with pytest.raises(rep.LaunchRefused, match=reason):
            rep.launch(checkout, folder, runner=runner)
        assert not (folder / "launch.json").exists()
    state = rep.launch(REPO, records, runner=FakeGit(porcelain=""))
    written = json.loads((records / "launch.json").read_text(encoding="utf-8"))
    assert written == state
    assert written["start_commit"] == HEAD
    assert written["git_status_porcelain"] == ""


def test_launch_fetches_before_checking_ancestry(tmp_path):
    runner = FakeGit()
    rep.launch(REPO, tmp_path / "records", runner=runner)
    order = [c[0] for c in runner.calls]
    assert order.index("fetch") < order.index("merge-base")
    assert ["merge-base", "--is-ancestor", "HEAD", "origin/main"] in runner.calls


def test_the_report_refuses_a_record_not_descending_from_the_first(tmp_path):
    """Scenario: Launch refusals -- the first start_commit rule."""
    recs = fx.records()
    later = dict(
        recs["Y_PER_s55"],
        start_commit="3" * 40,
        recorded_at="2026-12-11T00:00:00+00:00",
    )
    later["provenance"] = dict(
        later["provenance"], start_commit="3" * 40, head_commit="3" * 40
    )
    recs["Y_PER_s55"] = later

    def is_ancestor(a, b):
        return a == b  # 3... does not descend from 1...

    problems = rep.check_records(recs, repo_root=REPO, is_ancestor=is_ancestor)
    assert any("Y_PER_s55" in p and "first record" in p for p in problems)
    assert rep.check_records(recs, repo_root=REPO, is_ancestor=lambda a, b: True) == []


# ------------------------------------------------------------------ Records

RUN_LOG = """\
STEP = 1 TIME = 0.0005 DT = 0.0005
max(abs(u/v/w))  = 10.5  1.25  3.0
STEP = 2 TIME = 0.001 DT = 0.00049
max(abs(u/v/w))  = 12.75  2.0  4.5
STEP = 3 TIME = 0.0015 DT = 0.0005
max(abs(u/v/w))  = 11.0  1.0  2.0
STEP = 4 TIME = 0.00176 DT = 0.00026
Run time = 123.5
"""


def test_parse_run_log(tmp_path):
    path = tmp_path / "run.log"
    path.write_text(RUN_LOG, encoding="utf-8")
    parsed = rep.parse_run_log(path)
    assert parsed["wall_time_s"] == 123.5
    assert parsed["dt_min"] == 0.00026
    assert parsed["dt_min_interior"] == 0.00049
    assert parsed["u_abs_max"] == 12.75


def _run_dir(
    tmp_path,
    *,
    f_star=1.15,
    n_rows=None,
    metadata=None,
    command=True,
    deck="Y_PER_s55",
    tail="",
):
    run_dir = tmp_path / "run"
    run_dir.mkdir(parents=True)
    n = math.ceil(round(4 / f_star / bp.DT, 9)) if n_rows is None else n_rows
    t = np.arange(n) * bp.DT
    w = 2 * np.pi * f_star * t
    frame = pd.DataFrame(
        {
            "iStep": np.arange(n),
            "time": t,
            "X": 4.0,
            "Y": 2.0,
            "Z": 4.0,
            "Fx": 50 * np.sin(w) + 5,
            "Fy": 20 * np.cos(w),
            "Fz": -300 * np.sin(w) ** 2 - 40,
            "Mx": -90 * np.cos(w),
            "My": 30 * np.sin(2 * w),
            "Mz": 120 * np.sin(w),
        }
    )
    frame.to_csv(run_dir / "IB_Particle_1.csv", index=False)
    (run_dir / "run.log").write_text(RUN_LOG, encoding="utf-8")
    if command:
        (run_dir / "command.txt").write_text(
            f"docker run image amr3d /workspace/decks/inputs.3d.{deck} {tail}\n",
            encoding="utf-8",
        )
    if metadata is not None:
        (run_dir / "run_metadata.json").write_text(
            json.dumps(metadata), encoding="utf-8"
        )
    return run_dir


def _launch():
    return {
        "start_commit": HEAD,
        "git_status_porcelain": "",
        "launched_at": "2026-12-09T00:00:00+00:00",
    }


def _build(tmp_path, run="Y_PER_s55", kind="full", gpu="NVIDIA RTX A5000", **kw):
    deck_run = kw.pop("deck_run", run)
    run_dir = kw.pop("run_dir", None) or _run_dir(tmp_path)
    return rep.build_record(
        run_dir=run_dir,
        deck=DECKS / f"inputs.3d.{deck_run}",
        run=run,
        kind=kind,
        launch=kw.pop("launch", _launch()),
        repo_root=REPO,
        gpu_model=gpu,
        host=kw.pop("host", "gh-04"),
        image_digest="sha256:" + "c" * 64,
        runner=kw.pop("runner", FakeGit()),
        recorded_at="2026-12-10T00:00:00+00:00",
        **kw,
    )


def test_record_field_completeness(tmp_path):
    """Scenario: Record field completeness."""
    record = _build(tmp_path)
    assert rep.record_field_problems(record) == []
    assert set(rep.RECORD_FIELDS) <= set(record)
    assert record["dt_min"] == 0.00026 and record["u_abs_max"] == 12.75
    assert record["dt_min_interior"] == 0.00049
    assert (
        record["python_minor"] == f"{sys.version_info.major}.{sys.version_info.minor}"
    )
    assert record["gated_sha256"] == rep.gated_hashes(REPO)
    assert record["dependency_sha256"] == rep.dependency_hashes()
    assert (
        record["start_commit"] == HEAD
        and record["provenance"]["dirty_at_record"] is False
    )
    assert record["box"] == "Y_PER" and record["kinematics"] == "s55"
    assert (
        record["deck_sha256"]
        == hashlib.sha256((DECKS / "inputs.3d.Y_PER_s55").read_bytes()).hexdigest()
    )
    assert (
        record["command"]
        == "docker run image amr3d /workspace/decks/inputs.3d.Y_PER_s55"
    )
    assert record["iamrex_label"] == rep.build_args_iamrex(REPO)
    for field in ("wall_time_s", "steps"):
        bad = dict(record)
        del bad[field]
        assert any(field in p for p in rep.record_field_problems(bad))
    bad = dict(record, steps="many")
    assert any("steps" in p for p in rep.record_field_problems(bad))


def test_a_record_runs_its_controls(tmp_path):
    record = _build(tmp_path, run="CUR_WALL_s55")
    assert (
        record["controls"]["C1"]["passed"] is False
    )  # synthetic forces, not the corpus
    assert record["controls"]["C1"]["failures"]
    val = _build(
        tmp_path / "v", run="CUR_OUT_val", run_dir=_run_dir(tmp_path / "v", f_star=1.0)
    )
    assert set(val["controls"]) == {"C2"}
    assert set(val["vv_peaks"]) == {"normal", "chord"}
    assert _build(tmp_path / "y", run="Y_PER_s55")["vv_peaks"] is None


def test_record_refuses_a_deck_that_is_not_committed(tmp_path):
    other = tmp_path / "inputs.3d.other"
    other.write_text("max_step = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="committed pilot deck"):
        rep.build_record(
            run_dir=_run_dir(tmp_path),
            deck=other,
            run="R_s55",
            kind="full",
            launch=_launch(),
            repo_root=REPO,
            gpu_model="NVIDIA RTX A5000",
            host="gh-04",
            image_digest="sha256:" + "c" * 64,
            runner=FakeGit(),
        )


def _cluster_metadata(tokens=(), deck="R3_s55"):
    command = [
        "mpirun",
        "--allow-run-as-root",
        "-np",
        "1",
        "amr3d",
        f"/workspace/decks/inputs.3d.{deck}",
    ]
    return {
        "command": command + list(tokens),
        "deck_sha256": None,
        "orchestration": {
            "workflow_uid": "uid-1",
            "pod": "pod-1",
            "node": "a40-node",
            "retry": "1",
        },
    }


def test_a_cluster_run_record(tmp_path):
    """Scenario: A cluster-run record."""
    meta = _cluster_metadata()
    meta["deck_sha256"] = hashlib.sha256(
        (DECKS / "inputs.3d.R3_s55").read_bytes()
    ).hexdigest()
    run_dir = _run_dir(tmp_path, metadata=meta, command=False)
    record = _build(
        tmp_path, run="R3_s55", gpu="NVIDIA A40", host="cluster", run_dir=run_dir
    )
    assert record["start_commit"] == HEAD
    assert record["provenance"]["dirty_at_launch"] is False
    assert record["dependency_sha256"] and record["python_minor"]
    assert record["orchestration"] == meta["orchestration"]
    assert record["command"] == meta["command"]
    assert record["iamrex_label"] == rep.build_args_iamrex(REPO)
    assert (
        rep.check_records(
            {"R3_s55": record}, repo_root=REPO, is_ancestor=lambda a, b: True
        )
        == []
    )
    on_a5000 = dict(record, gpu_model="NVIDIA RTX A5000")
    assert any(
        "gpu" in p
        for p in rep.check_records(
            {"x": on_a5000}, repo_root=REPO, is_ancestor=lambda a, b: True
        )
    )
    dirty = _build(
        tmp_path / "d",
        run="R3_s55",
        gpu="NVIDIA A40",
        run_dir=_run_dir(tmp_path / "d", metadata=meta, command=False),
        runner=FakeGit(porcelain=" M src/x.py\n"),
    )
    assert any(
        "dirty" in p
        for p in rep.check_records(
            {"x": dirty}, repo_root=REPO, is_ancestor=lambda a, b: True
        )
    )


def test_cluster_solver_overrides_are_in_the_command(tmp_path):
    meta = _cluster_metadata(tokens=["max_step=400"])
    run_dir = _run_dir(tmp_path, metadata=meta, command=False)
    record = _build(
        tmp_path,
        run="R3_s55",
        kind="probe",
        gpu="NVIDIA A40",
        overrides=["max_step=400"],
        run_dir=run_dir,
    )
    assert record["command"][-1] == "max_step=400"
    assert record["overrides"] == ["max_step=400"]


def test_a_c4_probe_and_a_probe_on_the_a40(tmp_path):
    """Scenario: A cluster-run record -- the c4_probe kind."""
    probe_cmd = {"deck": "CUR_WALL_s55", "tail": "max_step=400"}
    run_dir = _run_dir(tmp_path, n_rows=400, **probe_cmd)
    gh04 = _run_dir(tmp_path / "gh04", n_rows=400, **probe_cmd)
    gh04_record = _build(
        tmp_path / "g",
        run="CUR_WALL_s55",
        kind="probe",
        overrides=["max_step=400"],
        run_dir=gh04,
    )
    c4 = _build(
        tmp_path,
        run="CUR_WALL_s55",
        kind="c4_probe",
        gpu="NVIDIA A40",
        overrides=["max_step=400"],
        run_dir=run_dir,
        c4_reference_csv=gh04 / "IB_Particle_1.csv",
    )
    assert c4["controls"]["C4"]["passed"] is True
    assert c4["controls"]["C4"]["bit_level"]["passed"] is True
    ok = lambda a, b: True  # noqa: E731
    both = {"probe_CUR_WALL_s55": gh04_record, "c4_probe_CUR_WALL_s55": c4}
    assert rep.check_records(both, repo_root=REPO, is_ancestor=ok) == []
    probe = dict(c4, kind="probe", controls={})
    problems = rep.check_records(
        {"probe_CUR_WALL_s55": probe}, repo_root=REPO, is_ancestor=ok
    )
    assert any("gpu" in p for p in problems)


def test_a_probe_record(tmp_path):
    """Scenario: A probe record (accepted, excluded from the table)."""
    recs = fx.records()
    probe = recs["probe_CUR_WALL_s55"]
    assert probe["overrides"] == ["max_step=400"]
    assert probe["deck_sha256"] == recs["CUR_WALL_s55"]["deck_sha256"]
    assert rep.check_records(recs, repo_root=REPO, is_ancestor=lambda a, b: True) == []
    assert "probe" not in set(rep.table_runs(recs).values())
    assert set(rep.table_runs(recs)) == set(fx.load_spec()["runs"])


# ------------------------------------------------------------------ Refusals and pins


def _refused(recs, **kw):
    kw.setdefault("is_ancestor", lambda a, b: True)
    return rep.check_records(recs, repo_root=REPO, **kw)


def _current(recs, **changes):
    first = next(iter(recs.values()))
    current = {
        "gated_sha256": dict(first["gated_sha256"]),
        "dependency_sha256": dict(first["dependency_sha256"]),
    }
    for field, items in changes.items():
        current[field].update(items)
    return current


DIST = "mosquito_cfd.force_surrogate.settling:_dist"
PREREG = "examples/boundary_pilot/PREREGISTRATION.md"


def test_refusals():
    """Scenario: Refusals."""
    recs = fx.records()
    assert _refused(recs) == []
    # A changed PREREGISTRATION.md hash (current-code check, CLI only).
    current = _current(recs, gated_sha256={PREREG: "f" * 64})
    assert any(PREREG in p for p in _refused(recs, current=current))
    # A changed _dist source, with no deviation, with a correct one, with wrong ones.
    current = _current(recs, dependency_sha256={DIST: "f" * 64})
    assert any(DIST in p for p in _refused(recs, current=current))
    entry = {
        "item": DIST,
        "old_sha256": "b" * 64,
        "new_sha256": "f" * 64,
        "reason": "fix",
        "pr": "#1",
    }
    assert _refused(recs, current=current, deviations=[entry]) == []
    for bad in ({"old_sha256": "0" * 64}, {"reason": ""}, {"pr": " "}):
        assert any(
            DIST in p
            for p in _refused(recs, current=current, deviations=[{**entry, **bad}])
        )
    # Mixed hashes across records.
    mixed = copy.deepcopy(recs)
    mixed["Y_PER_s55"]["dependency_sha256"][DIST] = "f" * 64
    assert any("disagree" in p for p in _refused(mixed))
    # Dirty provenance, a foreign deck, a wrong IAMReX label, another Python minor.
    for field, value, reason in (
        (
            "provenance",
            {**recs["R_s55"]["provenance"], "dirty_at_record": True},
            "dirty",
        ),
        ("deck_sha256", "0" * 64, "deck"),
        ("iamrex_label", "0" * 40, "IAMReX"),
    ):
        changed = copy.deepcopy(recs)
        changed["R_s55"][field] = value
        assert any(reason in p for p in _refused(changed)), reason
    assert any("python" in p for p in _refused(recs, python_minor="3.99"))


def test_more_refusals():
    """Scenario: Refusals -- a deck of another run, overrides, HEAD moved, off origin/main."""
    recs = fx.records()

    def refused_with(name, **changes):
        changed = copy.deepcopy(recs)
        changed[name].update(changes)
        return [p for p in _refused(changed) if p.startswith(f"{name}:")]

    other_deck = recs["R_val"]["deck_sha256"]
    assert any(
        "deck is R_val" in p for p in refused_with("R_s55", deck_sha256=other_deck)
    )
    assert any(
        "overrides" in p for p in refused_with("R_s55", overrides=["max_step=400"])
    )
    assert any(
        "overrides" in p for p in refused_with("probe_CUR_WALL_s55", overrides=[])
    )
    prov = recs["R_s55"]["provenance"]
    moved = {**prov, "head_commit": "9" * 40}
    assert any("HEAD" in p for p in refused_with("R_s55", provenance=moved))
    off = {**prov, "ancestor_of_upstream": False}
    assert any("origin/main" in p for p in refused_with("R_s55", provenance=off))


def test_an_unrelated_or_comment_only_edit_is_accepted():
    """Scenario: Refusals -- an unrelated settling.py edit and a comment inside _dist."""
    original = rep.module_source("mosquito_cfd.force_surrogate.settling")
    edits = {
        "unrelated": original.replace(
            "def jitter(", "def _new_helper():\n    return 1\n\n\ndef jitter(", 1
        ),
        "comment": original.replace(
            '    phase_c = c["phase"].to_numpy(dtype=float)\n',
            '    # a new comment\n    phase_c = c["phase"].to_numpy(dtype=float)\n',
            1,
        ),
        "changed": original.replace(
            "return float(np.sqrt(np.mean(diff**2)) / peak)",
            "return float(np.sqrt(np.mean(diff**2)) / peak / 2)",
            1,
        ),
    }
    baseline = rep.dependency_hashes()
    for label, text in edits.items():
        assert text != original, label

        def source(module, text=text):
            if module == "mosquito_cfd.force_surrogate.settling":
                return text
            return rep.module_source(module)

        hashes = rep.dependency_hashes(source=source)
        assert (hashes[DIST] == baseline[DIST]) is (label != "changed"), label


def test_pin_closure():
    """Scenario: Pin closure."""
    assert rep.closure_problems() == []
    without = [f for f in bp.PINNED_FUNCTIONS if not f.endswith(":force_on_wing")]
    problems = rep.closure_problems(functions=without)
    assert any("force_on_wing" in p for p in problems)
    without = [c for c in bp.PINNED_CONSTANTS if not c.endswith(":R_GYRATION")]
    assert any("R_GYRATION" in p for p in rep.closure_problems(constants=without))
    without = [c for c in bp.PINNED_CLASSES if not c.endswith(":ForceReference")]
    assert any("ForceReference" in p for p in rep.closure_problems(classes=without))


def test_dependency_hashes_cover_every_pin():
    hashes = rep.dependency_hashes()
    pins = {*bp.PINNED_FUNCTIONS, *bp.PINNED_CLASSES, *bp.PINNED_CONSTANTS}
    assert set(hashes) == pins
    assert all(len(v) == 64 for v in hashes.values())


def test_canonical_json():
    assert (
        rep.canonical_json(np.array([1.0, 2.0]))
        == '{"dtype":"float64","ndarray":[1.0,2.0]}'
    )
    assert rep.canonical_json((0.5, 1.5)) == "[0.5,1.5]"
    with pytest.raises(TypeError):
        rep.canonical_json(object())


# ------------------------------------------------------------------ Report


@pytest.fixture(scope="module")
def fixture_table():
    return fx.table()


@pytest.fixture(scope="module")
def fixture_records():
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((FIXTURE / "records").glob("*.json"))
    }


@pytest.fixture(scope="module")
def report(fixture_table, fixture_records):
    return rep.build_report(
        fixture_table, fixture_records, repo_root=REPO, is_ancestor=lambda a, b: True
    )


def test_the_committed_records_are_the_fixture_s():
    committed = {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((FIXTURE / "records").glob("*.json"))
    }
    assert committed == json.loads(json.dumps(fx.records()))


def test_report_regenerates(report, fixture_table):
    """Scenario: Report regenerates."""
    expected = json.loads((FIXTURE / "pilot_report.json").read_text(encoding="utf-8"))
    assert rep.report_differences(report, expected) == []
    assert set(rep.REPORT_KEYS) <= set(report)
    assert list(fixture_table.columns) == list(rep.TABLE_COLUMNS)


def test_report_differences_tolerance():
    a = {"x": 1.0, "y": [1e-16, "s"], "z": {"w": None}}
    assert (
        rep.report_differences(a, {"x": 1.0 + 1e-13, "y": [0.0, "s"], "z": {"w": None}})
        == []
    )
    assert rep.report_differences(
        a, {"x": 1.0 + 1e-11, "y": [0.0, "s"], "z": {"w": None}}
    )
    assert rep.report_differences(a, {"x": 1.0, "y": [0.0, "t"], "z": {"w": None}})
    assert rep.report_differences(a, {"x": 1.0, "y": [0.0, "s"], "z": {}})


def test_the_fixture_report_reads_as_designed(report):
    assert report["outcome"] == "DECIDED"
    assert report["choices"] == {"y": "half_model", "z": "wall_current", "x": "current"}
    assert (report["tag"], report["box"]) == ("fallback_to_confirmed", "Z_WALL")
    assert report["defaulted"]["z"] == {"defaulted": True, "by": ["force"]}
    k = report["reference"]["s55"]["CF_z"]
    assert (k["K"], k["reason"]) == (pytest.approx(2.0), "measured")
    assert k["rho"] == pytest.approx(2.0)
    assert report["boxes"]["Y_PER"]["s55"]["verdict"] == "matters"
    assert report["boxes"]["Z_OUT"]["s55"]["verdict"] == "inconclusive"
    worst = report["boxes"]["Y_PER"]["s55"]["worst"]
    assert (worst["beat"], worst["coefficient"]) in {(b, "CF_z") for b in bp.BEATS}
    assert report["boxes"]["Y_PER"]["s55"]["beat2"]["CF_z"] == pytest.approx(
        0.03, abs=1e-6
    )
    assert report["boxes"]["Y_PER"]["s55"]["abs_rms"]["2"]["CF_z"] == pytest.approx(
        0.06, abs=1e-6
    )
    assert report["y_half_minus_r"]["s55"]["D"]["2"]["CF_my"] == pytest.approx(
        0.005, abs=1e-6
    )
    assert report["statements"]["corpus"]["box"] == "CUR_WALL"
    assert report["statements"]["corpus"]["kinematics"] == "s55"
    assert report["statements"]["validation"]["withheld"] is False
    assert report["controls"]["C4"]["passed"] is True


def test_c2_failure_withholds_the_validation_statement_only(
    fixture_table, fixture_records, report
):
    """Scenario: C2 failure withholds the validation statement only."""
    recs = copy.deepcopy(fixture_records)
    recs["CUR_OUT_val"]["controls"]["C2"]["passed"] = False
    failed = rep.build_report(
        fixture_table, recs, repo_root=REPO, is_ancestor=lambda a, b: True
    )
    assert failed["outcome"] == "DECIDED"
    assert failed["choices"] == report["choices"]
    assert failed["statements"]["validation"]["withheld"] is True
    assert failed["statements"]["corpus"]["withheld"] is False


def test_flags(fixture_table, fixture_records, report):
    """Scenario: Flags (dt_min from run.log; D_noise above 0.1 tau)."""
    assert {"run": "Y_PER_s55", "dt_min_interior": 0.00049} in report["flags"]["dt"]
    assert all(
        f["run"] != "X_TIGHT_val" for f in report["flags"]["dt"]
    )  # clamped step only
    assert report["flags"]["noise"] == []
    spec = fx.load_spec()
    noisy = copy.deepcopy(spec)
    for c in bp.COEFFICIENTS:
        noisy["runs"]["C3_s55"]["offset"][c] = 0.01 + 0.003
    flagged = rep.build_report(
        fx.table(noisy), fixture_records, repo_root=REPO, is_ancestor=lambda a, b: True
    )
    assert {"kinematics": "s55", "beat": 2, "coefficient": "CF_z"} in flagged["flags"][
        "noise"
    ]


def test_c1_failure_stops_through_the_report(fixture_table, fixture_records):
    """Scenario: C1 failure stops the pilot."""
    recs = copy.deepcopy(fixture_records)
    recs["CUR_WALL_s55"]["controls"]["C1"]["passed"] = False
    stopped = rep.build_report(
        fixture_table, recs, repo_root=REPO, is_ancestor=lambda a, b: True
    )
    assert stopped["outcome"] == "CONTROL_FAILED" and stopped["choices"] is None


def test_the_report_refuses_bad_records(fixture_table, fixture_records):
    recs = copy.deepcopy(fixture_records)
    recs["R_s55"]["iamrex_label"] = "0" * 40
    with pytest.raises(rep.RecordsRefused, match="IAMReX"):
        rep.build_report(
            fixture_table, recs, repo_root=REPO, is_ancestor=lambda a, b: True
        )


def test_table_and_raw_csvs_disagree(tmp_path, fixture_records):
    """Scenario: Table and raw CSVs disagree."""
    raw_root = tmp_path / "raw"
    run_dir = _run_dir(raw_root / "src")
    (raw_root / "Y_PER_s55").mkdir(parents=True)
    csv = raw_root / "Y_PER_s55" / "IB_Particle_1.csv"
    csv.write_bytes((run_dir / "IB_Particle_1.csv").read_bytes())
    sha = hashlib.sha256(csv.read_bytes()).hexdigest()
    recs = {"Y_PER_s55": dict(fixture_records["Y_PER_s55"], force_csv_sha256=sha)}
    table = rep.coefficient_table({"Y_PER_s55": csv}, recs, repo_root=REPO)
    assert list(table.columns) == list(rep.TABLE_COLUMNS)
    assert rep.check_raw(table, recs, raw_root, repo_root=REPO) == []
    edited = table.copy()
    edited.loc[edited.index[17], "CF_my"] += 1e-9
    problems = rep.check_raw(edited, recs, raw_root, repo_root=REPO)
    assert problems and "Y_PER_s55" in problems[0] and "row 17" in problems[0]
    bad = {"Y_PER_s55": dict(recs["Y_PER_s55"], force_csv_sha256="0" * 64)}
    assert any(
        "sha256" in p for p in rep.check_raw(table, bad, raw_root, repo_root=REPO)
    )


# ------------------------------------------------------------------ CLI


def _cli():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_boundary_pilot_cli", REPO / "scripts" / "boundary_pilot.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_report_cli_checks_the_current_code(tmp_path, fixture_table, capsys):
    """The report CLI compares pins with the current code; the fixture's are placeholders."""
    table = tmp_path / "table.parquet"
    fixture_table.to_parquet(table, index=False)
    out = tmp_path / "report.json"
    code = _cli().main(
        [
            "report",
            "--records-dir",
            str(FIXTURE / "records"),
            "--table",
            str(table),
            "--out",
            str(out),
        ]
    )
    assert code == 1 and not out.exists()
    err = capsys.readouterr().err
    assert PREREG in err and DIST in err and "deviations.json" in err


def test_the_record_cli_checks_a_c4_probe_with_the_records_written(
    tmp_path, monkeypatch
):
    """`record --kind c4_probe` succeeds once the gh-04 probe record is in the folder.

    Only the record's construction (git, the run directory) is stubbed; the CLI's own checks
    and writing run as they do on gh-04.
    """
    cli = _cli()
    recs = fx.records()
    monkeypatch.setattr(
        cli.rep, "build_record", lambda **kw: recs["c4_probe_CUR_WALL_s55"]
    )
    records = tmp_path / "records_dir"
    (records / "records").mkdir(parents=True)
    (records / "launch.json").write_text("{}", encoding="utf-8")
    argv = [
        "record",
        "--records-dir",
        str(records),
        "--run",
        "CUR_WALL_s55",
        "--kind",
        "c4_probe",
        "--run-dir",
        str(tmp_path),
        "--deck",
        "x",
        "--gpu-model",
        "NVIDIA A40",
        "--host",
        "cluster",
        "--image-digest",
        fx.IMAGE,
    ]
    monkeypatch.setattr(cli.rep, "check_records", _python_311(cli.rep.check_records))
    assert cli.main(argv) == 1  # no gh-04 probe record yet
    rep.write_json(
        records / "records" / "probe_CUR_WALL_s55.json", recs["probe_CUR_WALL_s55"]
    )
    assert cli.main(argv) == 0
    written = json.loads(
        (records / "records" / "c4_probe_CUR_WALL_s55.json").read_text(encoding="utf-8")
    )
    assert written == json.loads(json.dumps(recs["c4_probe_CUR_WALL_s55"]))
    assert cli.main(argv) == 1  # never overwritten


def _python_311(check):
    """The fixture records say Python 3.11; pin that, whatever runs the test.

    The CLI must leave ancestry to the real git check (it passes no ``is_ancestor``); the
    fixture's start commits are fake, so the test supplies one after checking that.
    """

    def wrapped(*args, **kwargs):
        assert kwargs.get("is_ancestor") is None, "record must check real ancestry"
        kwargs["python_minor"] = "3.11"
        kwargs["is_ancestor"] = lambda a, b: True
        return check(*args, **kwargs)

    return wrapped


def test_the_launch_cli_refuses_records_inside_the_repository(tmp_path, capsys):
    inside = (
        tmp_path / "examples" / "records"
    )  # a stand-in checkout: nothing reaches git
    code = _cli().main(
        ["--repo-root", str(tmp_path), "launch", "--records-dir", str(inside)]
    )
    assert code == 1
    assert "inside the repository" in capsys.readouterr().err


# ------------------------------------------------------------------ Figure


def test_figure_sidecars(tmp_path, report):
    """Scenario: Figure sidecars."""
    out = tmp_path / "boundary_pilot_figure.png"
    paths = rep.write_figure(report, out, repo_root=REPO, git_commit="abc")
    assert out.exists()
    metrics = json.loads(paths["metrics"].read_text(encoding="utf-8"))
    meta = json.loads(paths["run_metadata"].read_text(encoding="utf-8"))
    assert paths["metrics"].name == "boundary_pilot_figure_metrics.json"
    assert paths["run_metadata"].name == "boundary_pilot_figure_run_metadata.json"
    n_boxes = len(report["boxes"])
    assert len(metrics["lines"]) == n_boxes * len(bp.KINEMATICS)
    assert {(m["box"], m["kinematics"]) for m in metrics["lines"]} == {
        (b, k) for b in report["boxes"] for k in bp.KINEMATICS
    }
    assert meta["png_sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    figure = rep.render_figure(report)
    lines = [
        line for ax in figure.axes for line in ax.get_lines() if line.get_gid() == "box"
    ]
    assert len(lines) == n_boxes * len(bp.KINEMATICS)


# ------------------------------------------------------------------ Slice figure


def _synthetic_slice(run: str, report) -> dict:
    """A hinge slice on the run's own box grid, with a smooth ω_x."""
    box = rep.run_box(run, report)
    dy, dz = box.spacing(1), box.spacing(2)
    y = np.arange(box.prob_lo[1] + dy / 2, box.prob_hi[1], dy)
    z = np.arange(box.prob_lo[2] + dz / 2, box.prob_hi[2], dz)
    omega = np.outer(np.sin(y), np.cos(z))
    return {
        "y": y,
        "z": z,
        "omega_x": omega,
        "plotfile": f"{run}/plt06957",
        "step": 6957,
        "time": 4 / 1.15,
        "header_sha256": hashlib.sha256(run.encode()).hexdigest(),
        "cell_header_sha256": hashlib.sha256(run.encode() + b"cells").hexdigest(),
    }


def _with_confirm(report):
    out = copy.deepcopy(report)
    for k in bp.KINEMATICS:
        out["runs"][f"CONFIRM_{k}"] = {
            "kind": "confirm",
            "admissible": True,
            "reason": None,
        }
    out["production_box"] = {
        "prob_lo": [0, -4, 0],
        "prob_hi": [8, 8, 8],
        "is_periodic": [0, 0, 0],
        "lo_bc": [2, 2, 2],
        "hi_bc": [2, 2, 2],
        "n_cell": [64, 96, 64],
    }
    return out


def test_slice_runs_are_the_full_and_confirmation_runs(report):
    runs = rep.slice_runs(_with_confirm(report))
    assert "C3_s55" not in runs and "c4_probe_CUR_WALL_s55" not in runs
    assert {"R_s55", "R3_val", "CUR_WALL_s55", "CONFIRM_s55", "CONFIRM_val"} <= set(
        runs
    )
    expected = {
        run
        for run, entry in _with_confirm(report)["runs"].items()
        if entry["kind"] in ("full", "confirm")
    }
    assert set(runs) == expected


def test_run_box_reads_the_pilot_box_and_the_production_box(report):
    rpt = _with_confirm(report)
    assert rep.run_box("Y_PER_val", rpt) == bp.BOXES["Y_PER"]
    confirm = rep.run_box("CONFIRM_s55", rpt)
    assert (confirm.prob_lo, confirm.prob_hi) == ((0, -4, 0), (8, 8, 8))
    assert confirm.is_periodic == (0, 0, 0) and confirm.n_cell == (64, 96, 64)


def test_per_box_slice_figure(tmp_path, report):
    """Scenario: Per-box slice figure."""
    rpt = _with_confirm(report)
    before = copy.deepcopy(rpt)
    slices = {run: _synthetic_slice(run, rpt) for run in rep.slice_runs(rpt)}
    out = tmp_path / "boundary_pilot_slices.png"
    paths = rep.write_slice_figure(
        slices, rpt, out, repo_root=REPO, git_commit="abc", timestamp="t"
    )
    assert rpt == before
    assert out.exists()
    assert paths["metrics"].name == "boundary_pilot_slices_metrics.json"
    assert paths["run_metadata"].name == "boundary_pilot_slices_run_metadata.json"
    metrics = json.loads(paths["metrics"].read_text(encoding="utf-8"))
    meta = json.loads(paths["run_metadata"].read_text(encoding="utf-8"))
    assert set(metrics["runs"]) == set(slices)
    for run, s in slices.items():
        m = metrics["runs"][run]
        assert (m["step"], m["time"], m["header_sha256"], m["cell_header_sha256"]) == (
            s["step"],
            s["time"],
            s["header_sha256"],
            s["cell_header_sha256"],
        )
        assert meta["plotfiles"][run] == s["plotfile"]
    assert set(meta["renderer_sha256"]) == {
        "src/mosquito_cfd/benchmarks/boundary_pilot_report.py",
        "src/mosquito_cfd/benchmarks/boundary_pilot.py",
        "src/mosquito_cfd/field_surrogate/snapshot.py",
    }
    assert meta["png_sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    assert meta["git_commit"] == "abc"
    figure = rep.render_slice_figure(slices, rpt)
    panels = [ax for ax in figure.axes if ax.get_gid() == "slice"]
    assert sorted(ax.get_label() for ax in panels) == sorted(slices)
    # Only the half model (a symmetry face) draws a mirror-image wing.
    mirrored = {
        ax.get_label()
        for ax in panels
        if any(line.get_gid() == "mirror" for line in ax.get_lines())
    }
    assert mirrored == {r for r in slices if r.startswith("Y_HALF_")}


def _panel(figure, run):
    (ax,) = [a for a in figure.axes if a.get_gid() == "slice" and a.get_label() == run]
    return ax


def test_slice_panels_share_the_window_draw_their_faces_and_tile_the_period(report):
    """Every panel shows R's y–z extent, its own faces, and a periodic box tiled."""
    from matplotlib.collections import QuadMesh

    rpt = _with_confirm(report)
    slices = {run: _synthetic_slice(run, rpt) for run in rep.slice_runs(rpt)}
    figure = rep.render_slice_figure(slices, rpt)
    (ylo, yhi), (zlo, zhi) = rep.SLICE_WINDOW
    for run in slices:
        ax = _panel(figure, run)
        assert ax.get_xlim() == (ylo, yhi) and ax.get_ylim() == (zlo, zhi), run
    # R's window is [-4, 8]; a period-4 box is drawn three times, a closed box once.
    for run, tiles in (
        ("CUR_WALL_s55", 3),
        ("Y_PER_val", 3),
        ("R_s55", 1),
        ("Z_OUT_val", 1),
    ):
        meshes = [c for c in _panel(figure, run).collections if isinstance(c, QuadMesh)]
        assert len(meshes) == tiles, run
    faces = [
        line
        for line in _panel(figure, "CUR_WALL_s55").get_lines()
        if line.get_gid() == "face"
    ]
    vertical = sorted(
        line.get_xdata()[0]
        for line in faces
        if line.get_xdata()[0] == line.get_xdata()[1]
    )
    horizontal = sorted(
        line.get_ydata()[0]
        for line in faces
        if line.get_ydata()[0] == line.get_ydata()[1]
    )
    assert (vertical, horizontal) == ([0, 4], [0, 8])
    assert [line.get_linestyle() for line in faces][:2] == [":", ":"]  # y periodic
    assert {line.get_linewidth() for line in faces[2:]} == {2.5}  # z slip walls


def test_read_hinge_slice_on_a_real_plotfile(tmp_path, report, monkeypatch):
    """The real AMReX reader returns the two cells either side of x = 4 on CUR_WALL's grid."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_make_lev_fixture", REPO / "tests" / "fixtures" / "make_lev_boxlib_fixture.py"
    )
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    box = bp.BOXES["CUR_WALL"]
    h = box.spacing(0)
    plt = tmp_path / "plots" / "CUR_WALL_s55" / "plt00004"
    # An x slab of 6 cells around the hinge on CUR_WALL's own y–z grid.
    gen.write_fixture(
        plt,
        shape=(6, box.n_cell[1], box.n_cell[2]),
        origin=(4.0 - 3 * h, 0.0, 0.0),
        dx=(h, box.spacing(1), box.spacing(2)),
        distinct_fields=True,
    )
    # The fixture's time is fixed; f* = N_BEATS / time puts it at the end of the last beat.
    kin = bp.read_kinematics("s55", repo_root=REPO)
    monkeypatch.setattr(
        rep.bp,
        "read_kinematics",
        lambda name, repo_root: type(kin)(
            **{**kin.__dict__, "f_star": bp.N_BEATS / gen.TIME}
        ),
    )
    s = rep.read_hinge_slice(
        "CUR_WALL_s55", [tmp_path / "plots"], report, repo_root=REPO
    )
    assert s["omega_x"].shape == (box.n_cell[1], box.n_cell[2])
    assert np.allclose(s["y"], (np.arange(box.n_cell[1]) + 0.5) * box.spacing(1))
    # The fixture's v = OMEGA x and w = 0.7 z: ω_x = ∂w/∂y − ∂v/∂z = 0 everywhere.
    assert np.allclose(s["omega_x"], 0.0, atol=1e-12)
    assert s["plotfile"] == "CUR_WALL_s55/plt00004" and s["time"] == gen.TIME


def test_a_slice_set_must_match_the_report(report):
    rpt = _with_confirm(report)
    slices = {run: _synthetic_slice(run, rpt) for run in rep.slice_runs(rpt)}
    missing = dict(slices)
    del missing["R_s55"]
    with pytest.raises(rep.SliceRefused, match="R_s55"):
        rep.render_slice_figure(missing, rpt)
    extra = dict(slices, C3_s55=slices["CUR_WALL_s55"])
    with pytest.raises(rep.SliceRefused, match="C3_s55"):
        rep.render_slice_figure(extra, rpt)


def test_a_periodic_slice_uses_a_periodic_y_derivative():
    n, length = 32, 4.0
    dy = length / n
    y = (np.arange(n) + 0.5) * dy
    z = np.array([0.5, 1.5, 2.5])
    k = 2 * np.pi / length
    w = np.repeat(np.sin(k * y)[:, None], z.size, axis=1)
    v = np.zeros_like(w)
    # Central differences of sin(k y) are exact up to the factor sin(k dy) / (k dy).
    exact = k * np.cos(k * y) * np.sin(k * dy) / (k * dy)
    periodic = rep.omega_x(y, z, v, w, periodic_y=True)
    assert np.allclose(periodic[:, 1], exact, rtol=0, atol=1e-12)
    plain = rep.omega_x(y, z, v, w, periodic_y=False)
    assert np.allclose(plain[1:-1, 1], exact[1:-1], rtol=0, atol=1e-12)
    assert abs(plain[0, 1] - exact[0]) > 1e-3
    # ω_x = dw/dy - dv/dz.
    v_lin = np.repeat(z[None, :], n, axis=0) * 2.0
    assert np.allclose(
        rep.omega_x(y, z, v_lin, np.zeros_like(v_lin), periodic_y=True), -2.0
    )


def _plot_tree(root: Path, run: str, steps=(0, 870, 6957)) -> Path:
    for s in steps:
        (root / run / f"plt{s:05d}" / "Level_0").mkdir(parents=True)
        (root / run / f"plt{s:05d}" / "Header").write_bytes(b"h\n")
        (root / run / f"plt{s:05d}" / "Level_0" / "Cell_H").write_bytes(b"c\n")
    (root / run / "chk06957").mkdir()
    return root


def test_find_plotfile_takes_the_last_plotfile(tmp_path):
    root = _plot_tree(tmp_path / "a", "R_s55")
    assert rep.find_plotfile("R_s55", [root]) == root / "R_s55" / "plt06957"
    # Past step 99999 the name grows a digit: the step number orders, not the name.
    wide = _plot_tree(tmp_path / "b", "R_val", steps=(99999, 100000))
    assert rep.find_plotfile("R_val", [wide]) == wide / "R_val" / "plt100000"
    # The same plot directory spelled twice is one directory (``x`` exists, so the second
    # spelling is a real path on POSIX too).
    (root / "x").mkdir()
    assert rep.find_plotfile("R_s55", [root, root / "x" / ".."]) == (
        root / "R_s55" / "plt06957"
    )
    # Only ASCII digits name a step.
    (root / "R_s55" / "plt\u0661\u0662\u0663\u0664\u0665\u0666").mkdir()
    assert rep.find_plotfile("R_s55", [root]) == root / "R_s55" / "plt06957"


def test_tied_plotfile_steps_are_refused(tmp_path):
    root = _plot_tree(tmp_path / "a", "R_s55")
    (root / "R_s55" / "plt6957").mkdir()
    with pytest.raises(rep.SliceRefused, match="R_s55.*same step"):
        rep.find_plotfile("R_s55", [root])


def test_slice_refusals(tmp_path):
    a = _plot_tree(tmp_path / "a", "R_s55")
    b = _plot_tree(tmp_path / "b", "R_s55")
    with pytest.raises(rep.SliceRefused, match="R2_s55.*no plotfile"):
        rep.find_plotfile("R2_s55", [a])
    with pytest.raises(rep.SliceRefused, match="R_s55.*two plot directories"):
        rep.find_plotfile("R_s55", [a, b])
    (tmp_path / "c" / "R_val").mkdir(parents=True)
    with pytest.raises(rep.SliceRefused, match="R_val.*no plotfile"):
        rep.find_plotfile("R_val", [tmp_path / "c"])
    f_star = 1.15
    rep.check_slice_time("R_s55", bp.N_BEATS / f_star, f_star)
    rep.check_slice_time(
        "R_s55", bp.N_BEATS / f_star + 0.99 * rep.SLICE_TIME_TOL, f_star
    )
    with pytest.raises(rep.SliceRefused, match="R_s55.*end of beat"):
        rep.check_slice_time("R_s55", (bp.N_BEATS - 0.5) / f_star, f_star)
    with pytest.raises(rep.SliceRefused, match="R_s55.*end of beat"):
        rep.check_slice_time(
            "R_s55", bp.N_BEATS / f_star + 1.01 * rep.SLICE_TIME_TOL, f_star
        )


class _Snap:
    def __init__(self, run_box, time, nx=2, x=None):
        dy, dz = run_box.spacing(1), run_box.spacing(2)
        self.x = np.array([3.9375, 4.0625])[:nx] if x is None else np.asarray(x)
        nx = len(self.x)
        self.y = np.arange(run_box.prob_lo[1] + dy / 2, run_box.prob_hi[1], dy)
        self.z = np.arange(run_box.prob_lo[2] + dz / 2, run_box.prob_hi[2], dz)
        shape = (nx, self.y.size, self.z.size)
        w = np.zeros(shape)
        for i, factor in enumerate((1.0, 3.0)[:nx]):
            w[i] = self.y[:, None] * factor  # the mean over two cells is 2 y: dw/dy = 2
        self.arrays = {"v": np.zeros(shape), "w": w}
        self.time = time


def test_read_hinge_slice(tmp_path, report, monkeypatch):
    root = _plot_tree(tmp_path / "a", "CUR_WALL_s55")
    box = bp.BOXES["CUR_WALL"]
    f_star = bp.read_kinematics("s55", repo_root=REPO).f_star
    calls = []

    def fake(path, *, lo, hi, fields):
        calls.append((Path(path), lo, hi, fields))
        return _Snap(box, bp.N_BEATS / f_star)

    monkeypatch.setattr(
        "mosquito_cfd.field_surrogate.snapshot.read_field_snapshot", fake
    )
    s = rep.read_hinge_slice("CUR_WALL_s55", [root], report, repo_root=REPO)
    path, lo, hi, fields = calls[0]
    assert path == root / "CUR_WALL_s55" / "plt06957"
    assert lo[0] < bp.HINGE[0] < hi[0] and hi[0] - lo[0] <= box.spacing(0)
    assert (lo[1], hi[1], lo[2], hi[2]) == (0, 4, 0, 8) and set(fields) == {"v", "w"}
    assert s["step"] == 6957 and s["omega_x"].shape == (32, 64)
    assert s["plotfile"] == "CUR_WALL_s55/plt06957"
    assert s["header_sha256"] == hashlib.sha256(b"h\n").hexdigest()
    assert s["cell_header_sha256"] == hashlib.sha256(b"c\n").hexdigest()
    assert np.allclose(s["omega_x"][1:-1], 2.0)
    # CUR_WALL is y-periodic: the seam cells difference across it (w = 2 y jumps there).
    y = np.arange(box.prob_lo[1] + box.spacing(1) / 2, box.prob_hi[1], box.spacing(1))
    seam = (2 * y[1] - 2 * y[-1]) / (2 * box.spacing(1))
    assert np.allclose(s["omega_x"][0], seam)

    def wrong_time(path, **kw):
        return _Snap(box, 1.0)

    monkeypatch.setattr(
        "mosquito_cfd.field_surrogate.snapshot.read_field_snapshot", wrong_time
    )
    with pytest.raises(rep.SliceRefused, match="CUR_WALL_s55.*end of beat"):
        rep.read_hinge_slice("CUR_WALL_s55", [root], report, repo_root=REPO)

    def one_cell(path, **kw):
        return _Snap(box, bp.N_BEATS / f_star, nx=1)

    monkeypatch.setattr(
        "mosquito_cfd.field_surrogate.snapshot.read_field_snapshot", one_cell
    )
    with pytest.raises(rep.SliceRefused, match="CUR_WALL_s55.*2 x cells"):
        rep.read_hinge_slice("CUR_WALL_s55", [root], report, repo_root=REPO)

    # Two cells beside the hinge, two cells a cell apart around it, and four cells centred on it.
    for x in ([4.0625, 4.1875], [3.8125, 4.1875], [3.8125, 3.9375, 4.0625, 4.1875]):
        monkeypatch.setattr(
            "mosquito_cfd.field_surrogate.snapshot.read_field_snapshot",
            lambda path, x=x, **kw: _Snap(box, bp.N_BEATS / f_star, x=x),
        )
        with pytest.raises(rep.SliceRefused, match="CUR_WALL_s55.*2 x cells"):
            rep.read_hinge_slice("CUR_WALL_s55", [root], report, repo_root=REPO)

    def nan_field(path, **kw):
        snap = _Snap(box, bp.N_BEATS / f_star)
        snap.arrays["w"] = np.full_like(snap.arrays["w"], np.nan)
        return snap

    monkeypatch.setattr(
        "mosquito_cfd.field_surrogate.snapshot.read_field_snapshot", nan_field
    )
    with pytest.raises(rep.SliceRefused, match="CUR_WALL_s55.*not finite"):
        rep.read_hinge_slice("CUR_WALL_s55", [root], report, repo_root=REPO)

    monkeypatch.setattr(
        "mosquito_cfd.field_surrogate.snapshot.read_field_snapshot", fake
    )
    (root / "CUR_WALL_s55" / "plt06957" / "Level_0" / "Cell_H").unlink()
    with pytest.raises(rep.SliceRefused, match="CUR_WALL_s55.*Cell_H"):
        rep.read_hinge_slice("CUR_WALL_s55", [root], report, repo_root=REPO)


def test_the_slice_figure_refuses_a_fallback_report(report):
    fallback = dict(report, fallback_mode=True)
    with pytest.raises(rep.SliceRefused, match="fallback mode"):
        rep.slice_runs(fallback)


def test_a_slice_on_another_box_grid_is_refused(tmp_path, report, monkeypatch):
    """A plotfile whose y–z cells are not the run's box (a wrong or truncated file) is refused."""
    root = _plot_tree(tmp_path / "a", "R_s55")
    f_star = bp.read_kinematics("s55", repo_root=REPO).f_star
    r = bp.BOXES["R"]
    # CUR_WALL differs in y and z, Z_WALL only in z, R cut to one y cell only in y, and R
    # shifted half a cell in y has R's cell count but not its cells.
    for other, change in (
        (bp.BOXES["CUR_WALL"], None),
        (bp.BOXES["Z_WALL"], None),
        (r, "one y cell"),
        (r, "half-cell shift"),
    ):
        snap = _Snap(other, bp.N_BEATS / f_star)
        if change == "one y cell":
            snap.y = snap.y[:1]  # no derivative to take
            snap.arrays = {k: a[:, :1] for k, a in snap.arrays.items()}
        elif change == "half-cell shift":
            snap.y = snap.y + r.spacing(1) / 2
        monkeypatch.setattr(
            "mosquito_cfd.field_surrogate.snapshot.read_field_snapshot",
            lambda path, snap=snap, **kw: snap,
        )
        with pytest.raises(rep.SliceRefused, match="R_s55.*grid"):
            rep.read_hinge_slice("R_s55", [root], report, repo_root=REPO)


def test_run_box_refuses_an_unknown_box(report):
    with pytest.raises(rep.SliceRefused, match="NOPE_s55.*no box named 'NOPE'"):
        rep.run_box("NOPE_s55", report)


def test_a_kinematics_without_a_run_leaves_its_panel_empty(report):
    """A box run for one kinematics only gets a blank panel for the other, not an error."""
    rpt = _with_confirm(report)
    slices = {run: _synthetic_slice(run, rpt) for run in rep.slice_runs(rpt)}
    del slices["CONFIRM_val"]
    rpt["runs"] = {r: e for r, e in rpt["runs"].items() if r != "CONFIRM_val"}
    figure = rep.render_slice_figure(slices, rpt)
    assert [a.get_label() for a in figure.axes if a.get_gid() == "slice"].count(
        "CONFIRM_val"
    ) == 0
    assert "CONFIRM_s55" in {
        a.get_label() for a in figure.axes if a.get_gid() == "slice"
    }
    assert len([a for a in figure.axes if not a.axison]) == 1  # the blank CONFIRM_val


def test_a_confirm_run_needs_the_production_box(report):
    rpt = _with_confirm(report)
    good = rpt["production_box"]
    for broken in (
        None,
        {"prob_lo": [0, -4, 0]},
        dict(good, prob_lo=[0, -4]),
        dict(good, n_cell="abc"),
        dict(good, is_periodic=None),
        dict(good, n_cell=["64", 96, 64]),
        dict(good, is_periodic=[True, 0, 0]),
        dict(good, prob_lo=[float("nan"), -4, 0]),
        dict(good, lo_bc=[float("nan"), 2, 2]),
        dict(good, n_cell=[64, 0, 64]),
        dict(good, n_cell=[64.5, 96, 64]),
        dict(good, prob_hi=good["prob_lo"]),
    ):
        changed = dict(rpt, production_box=broken)
        with pytest.raises(rep.SliceRefused, match="CONFIRM_s55.*production_box"):
            rep.run_box("CONFIRM_s55", changed)


def test_the_slice_cli_refuses_a_missing_report_cleanly(tmp_path, capsys):
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    code = _cli().main(
        ["slice", "--pilot-dir", str(pilot), "--plot-dir", str(tmp_path)]
    )
    err = capsys.readouterr().err
    assert code == 1 and err.startswith("refused:") and "Traceback" not in err
    # JSON that is not a report object, has no runs, or has a run that is not an entry.
    for text in ("[1, 2]", '{"runs": []}', '{"runs": {}}', '{"runs": {"R_s55": 1}}'):
        (pilot / "pilot_report.json").write_text(text, encoding="utf-8")
        code = _cli().main(
            ["slice", "--pilot-dir", str(pilot), "--plot-dir", str(tmp_path)]
        )
        err = capsys.readouterr().err
        assert code == 1 and err.startswith("refused:"), text


def test_the_slice_cli_refuses_a_missing_run(tmp_path, report, capsys):
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    rep.write_json(pilot / "pilot_report.json", report)
    code = _cli().main(
        [
            "slice",
            "--pilot-dir",
            str(pilot),
            "--plot-dir",
            str(tmp_path / "nothing"),
        ]
    )
    assert code == 1
    assert "R_s55" in capsys.readouterr().err
    assert not (pilot / "boundary_pilot_slices.png").exists()


# ------------------------------------------------------------------ Review follow-ups

OK = {"is_ancestor": lambda a, b: True, "python_minor": "3.11"}


def test_the_fallback_path_decides_end_to_end():
    """Records on the fallback (R′) decks, under their _FB run ids, reach DECIDED."""
    manifest, recs, tab = fx.fallback_case()
    assert "R_FB_s55" in recs and "R_s55" not in recs and "C3_s55" in recs
    assert rep.check_records(recs, repo_root=REPO, manifest=manifest, **OK) == []
    report = rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)
    assert report["outcome"] == "DECIDED" and report["fallback_mode"] is True
    assert report["choices"] == {"y": "half_model", "z": "wall_current", "x": "current"}
    assert (report["tag"], report["box"]) == ("fallback_to_confirmed", "Z_WALL")
    production = bp.fallback_box(bp.production_box(report["choices"]))
    assert report["production_box"]["lo_bc"] == list(production.lo_bc)
    assert report["reference"]["s55"]["CF_z"]["reason"] == "measured"


def test_plain_records_in_a_fallback_pilot_are_kept_and_ignored():
    """The failed plain runs that triggered R′, and the plain probes, stay as evidence.

    In fallback mode a plain record of a box that has a fallback deck is ignored by the
    decision and listed; a box with no fallback record counts as missing (matters).
    """
    manifest, recs, tab = fx.fallback_case()
    plain = fx.records()
    recs["R_s55"] = plain["R_s55"]  # the run whose failure triggered the fallback
    recs["probe_R_s55"] = fx.record("R_s55", "probe")
    recs["probe_R_FB_s55"] = {
        **fx.record("R_s55", "probe"),
        "run": "R_FB_s55",
        "deck_sha256": next(
            e["sha256"] for e in manifest["fallback_decks"] if e["run"] == "R_FB_s55"
        ),
        "command": fx.command("decks/inputs.3d.R_FB_s55", "probe"),
    }
    assert rep.check_records(recs, repo_root=REPO, manifest=manifest, **OK) == []
    inputs = bp.pilot_inputs(recs, tab, manifest)
    assert inputs.ignored == ["R_s55"]
    report = rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)
    assert report["outcome"] == "DECIDED" and report["ignored_records"] == ["R_s55"]
    del recs["Y_PER_FB_s55"]
    recs["Y_PER_s55"] = plain["Y_PER_s55"]
    report = rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)
    assert report["ignored_records"] == ["R_s55", "Y_PER_s55"]
    assert report["boxes"]["Y_PER"]["s55"]["admissible"] is False
    assert report["boxes"]["Y_PER"]["s55"]["verdict"] == "matters"


def test_a_c4_probe_is_checked_with_the_records_already_written():
    """``record`` checks a new record together with the records already in the folder."""
    recs = fx.records()
    c4 = recs.pop("c4_probe_CUR_WALL_s55")
    existing = {"probe_CUR_WALL_s55": recs["probe_CUR_WALL_s55"]}
    assert (
        rep.check_new_record(
            "c4_probe_CUR_WALL_s55", c4, existing, repo_root=REPO, **OK
        )
        == []
    )
    problems = rep.check_new_record(
        "c4_probe_CUR_WALL_s55", c4, {}, repo_root=REPO, **OK
    )
    assert any("no gh-04 probe record" in p for p in problems)
    # An existing record never hides a problem of the new one, and is not overwritten.
    with pytest.raises(ValueError, match="exists"):
        rep.check_new_record("probe_CUR_WALL_s55", c4, existing, repo_root=REPO, **OK)


def test_pilot_inputs_derive_the_decision_inputs(fixture_table, fixture_records):
    inputs = bp.pilot_inputs(fixture_records, fixture_table, bp.load_manifest(REPO))
    m = inputs.measurements
    assert (m.c1_passed, m.c4_passed, m.confirmation) == (True, True, None)
    assert inputs.fallback_mode is False
    assert inputs.withheld == {"corpus": False, "validation": False}
    assert inputs.controls["C4"]["passed"] is True


@pytest.mark.parametrize("change", ["fail", "delete"])
def test_c4_wiring_through_the_report(fixture_table, fixture_records, change):
    """Scenario: C4 gates the use of R3 -- read from the c4_probe record."""
    recs = copy.deepcopy(fixture_records)
    if change == "fail":
        recs["c4_probe_CUR_WALL_s55"]["controls"]["C4"]["passed"] = False
    else:
        del recs["c4_probe_CUR_WALL_s55"]
    report = rep.build_report(fixture_table, recs, repo_root=REPO, **OK)
    assert report["outcome"] == "DECIDED"
    reasons = {
        report["reference"][k][c]["reason"]
        for k in bp.KINEMATICS
        for c in bp.COEFFICIENTS
    }
    assert reasons == {"c4_failed"}
    assert (
        report["controls"]["C4_status"]
        == {"fail": "failed", "delete": "missing"}[change]
    )


def test_statements_are_withheld_without_a_measurement(fixture_table, fixture_records):
    recs = copy.deepcopy(fixture_records)
    recs["CUR_WALL_s55"]["controls"]["C1"]["passed"] = False
    report = rep.build_report(fixture_table, recs, repo_root=REPO, **OK)
    assert report["statements"]["corpus"]["withheld"] is True
    table = fixture_table[fixture_table["run"] != "CUR_OUT_val"]
    report = rep.build_report(table, fixture_records, repo_root=REPO, **OK)
    assert report["statements"]["validation"]["withheld"] is True
    assert report["statements"]["corpus"]["withheld"] is False
    table = fixture_table[
        fixture_table["run"] != "CUR_WALL_s55"
    ]  # C1 passed, run missing
    report = rep.build_report(table, fixture_records, repo_root=REPO, **OK)
    assert report["statements"]["corpus"]["withheld"] is True


def test_pilot_inputs_refuse_two_records_for_one_run(fixture_table, fixture_records):
    recs = dict(fixture_records)
    recs["R_s55_copy"] = dict(recs["R_s55"])
    with pytest.raises(ValueError, match="two records"):
        bp.pilot_inputs(recs, fixture_table, bp.load_manifest(REPO))


def test_a_non_finite_number_is_a_field_problem():
    record = fx.records()["R_s55"]
    for field in ("dt_min", "u_abs_max", "wall_time_s"):
        bad = dict(record, **{field: float("nan")})
        assert any(field in p and "finite" in p for p in rep.record_field_problems(bad))
        assert rep.record_field_problems(dict(record, **{field: None})) == []


def test_the_fixture_van_veen_numbers_by_hand(report):
    """Independent of the committed report: values worked out from fixture_runs.json."""
    assert report["boxes"]["Y_HALF"]["val"]["S"]["normal"] == pytest.approx(
        0.02, abs=1e-12
    )
    s_noise_n = (2.0202 - 2.02) / 2.02
    s_noise_c = (0.8101 - 0.81) / 0.81
    assert report["eps_vv"]["normal"] == pytest.approx(3 * 0.005 + s_noise_n, abs=1e-12)
    s_r2_c = (0.804 - 0.8) / 0.8
    assert report["eps_vv"]["chord"] == pytest.approx(3 * s_r2_c + s_noise_c, abs=1e-12)
    for q in bp.VV_TERMS:
        assert report["reference"]["vv"][q]["reason"] == "below_noise"
    lo, hi = report["statements"]["corpus"]["intervals"]["2"]["CF_z"]
    eps = report["eps"]["s55"]["2"]["CF_z"]
    assert (lo + hi) / 2 == pytest.approx(0.01, abs=1e-6)
    assert (hi - lo) / 2 == pytest.approx(eps, abs=1e-12)
    # K = 2 (measured), d1 = 0.003, D_noise = 0.0001 over CUR_WALL's peak (1.01 amplitudes).
    assert eps == pytest.approx(2 * 0.003 + 0.0001 / 1.01, abs=1e-6)


def _changed(name, **fields):
    recs = fx.records()
    recs[name] = {**recs[name], **fields}
    return [p for p in rep.check_records(recs, repo_root=REPO, **OK) if name in p]


def test_overrides_must_match_the_command():
    cmd = fx.command("decks/inputs.3d.R_s55", "full")
    assert any("command" in p for p in _changed("R_s55", command=[*cmd, "ns.cfl=0.9"]))
    probe_cmd = fx.command("decks/inputs.3d.CUR_WALL_s55", "full")
    assert any(
        "command" in p for p in _changed("probe_CUR_WALL_s55", command=probe_cmd)
    )
    wrong_deck = fx.command("decks/inputs.3d.R_val", "full")
    assert any("deck" in p for p in _changed("R_s55", command=wrong_deck))
    text = "docker run image amr3d /workspace/decks/inputs.3d.R_s55"
    assert _changed("R_s55", command=text) == []


def test_kinds_names_and_duplicates_are_checked():
    assert any("kind" in p for p in _changed("R_s55", kind="control"))
    recs = fx.records()
    recs["R_s55_again"] = dict(recs["R_s55"])
    problems = rep.check_records(recs, repo_root=REPO, **OK)
    assert any("R_s55_again" in p and "name" in p for p in problems)
    assert any("duplicate" in p for p in problems)
    assert rep.check_records({}, repo_root=REPO, **OK) == ["no records"]
    c4_on_r = fx.record(
        "R_s55", "c4_probe", controls=fx.records()["c4_probe_CUR_WALL_s55"]["controls"]
    )
    recs = fx.records()
    recs["c4_probe_R_s55"] = c4_on_r
    assert any("c4_probe" in p for p in rep.check_records(recs, repo_root=REPO, **OK))


def test_the_c4_reference_is_the_gh04_probe():
    recs = fx.records()
    c4 = copy.deepcopy(recs["c4_probe_CUR_WALL_s55"])
    c4["controls"]["C4"]["reference_csv_sha256"] = c4["force_csv_sha256"]  # itself
    recs["c4_probe_CUR_WALL_s55"] = c4
    assert any("C4" in p for p in rep.check_records(recs, repo_root=REPO, **OK))
    del recs["probe_CUR_WALL_s55"]
    problems = rep.check_records(recs, repo_root=REPO, **OK)
    assert any("no gh-04 probe record" in p for p in problems)


def test_confirm_records_need_a_confirmation_deck():
    recs = fx.records()
    confirm = fx.record(
        "CONFIRM_s55", "confirm", confirms=["half_model", "wall_current", "current"]
    )
    recs["CONFIRM_s55"] = confirm
    problems = rep.check_records(recs, repo_root=REPO, **OK)
    assert any("CONFIRM_s55" in p and "confirmation deck" in p for p in problems)


def test_pilot_inputs_refuse_ambiguous_records(fixture_table, fixture_records):
    manifest = bp.load_manifest(REPO)
    recs = copy.deepcopy(fixture_records)
    recs["c4_probe_again"] = dict(recs["c4_probe_CUR_WALL_s55"])
    with pytest.raises(ValueError, match="c4_probe"):
        bp.pilot_inputs(recs, fixture_table, manifest)
    recs = copy.deepcopy(fixture_records)
    recs["CONFIRM_s55"] = dict(
        recs["R_s55"],
        run="CONFIRM_s55",
        kind="confirm",
        confirms=["periodic", "outflow_far", "far"],
    )
    recs["CONFIRM_val"] = dict(
        recs["R_val"],
        run="CONFIRM_val",
        kind="confirm",
        confirms=["isolated", "outflow_far", "far"],
    )
    with pytest.raises(ValueError, match="confirm"):
        bp.pilot_inputs(recs, fixture_table, manifest)


def test_a_diverged_run_can_be_recorded(tmp_path):
    run_dir = _run_dir(tmp_path)
    (run_dir / "run.log").write_text(
        "STEP = 1 TIME = 0.0005 DT = 0.0005\n"
        "max(abs(u/v/w))  = 5.0  1.0  1.0\n"
        "STEP = 2 TIME = 0.001 DT = nan\n"
        "max(abs(u/v/w))  = nan  1.0  1.0\n",
        encoding="utf-8",
    )
    parsed = rep.parse_run_log(run_dir / "run.log")
    assert parsed["wall_time_s"] is None
    assert math.isnan(parsed["u_abs_max"])
    record = _build(tmp_path, run_dir=run_dir)
    assert record["wall_time_s"] is None and record["seconds_per_step"] is None
    assert record["u_abs_max"] is None
    assert rep.record_field_problems(record) == []
    rep.write_json(tmp_path / "r.json", record)  # valid JSON: no NaN


def test_parse_run_log_propagates_a_late_nan(tmp_path):
    path = tmp_path / "run.log"
    path.write_text(
        "STEP = 1 TIME = 0.0005 DT = 0.0005\nmax(abs(u/v/w))  = 5.0  1.0  1.0\n"
        "STEP = 2 TIME = 0.001 DT = 0.0005\nmax(abs(u/v/w))  = nan  1.0  1.0\n"
        "Run time = 1.0\n",
        encoding="utf-8",
    )
    assert math.isnan(rep.parse_run_log(path)["u_abs_max"])
    path.write_text(
        "STEP = 1 TIME = 0.0005 DT = 0.0005\nSTEP = 2 TIME = 0.001 DT = 0.0005\n"
        "Run time = 1.0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="u/v/w"):
        rep.parse_run_log(path)


def test_a_none_dt_is_flagged(fixture_table, fixture_records):
    recs = copy.deepcopy(fixture_records)
    recs["Z_WALL_s55"]["dt_min_interior"] = None
    report = rep.build_report(fixture_table, recs, repo_root=REPO, **OK)
    assert {"run": "Z_WALL_s55", "dt_min_interior": None} in report["flags"]["dt"]


def test_report_differences_keeps_its_tolerance_when_nested():
    a, b = {"x": {"y": [1.0]}}, {"x": {"y": [1.001]}}
    assert rep.report_differences(a, b)
    assert rep.report_differences(a, b, rel=1e-2) == []


def test_the_report_keys(report):
    assert set(report) == set(rep.REPORT_KEYS)


def test_check_raw_names_a_run_with_no_record(tmp_path, fixture_records):
    table = pd.DataFrame({c: [0.0] for c in rep.TABLE_COLUMNS}).assign(run="GHOST_s55")
    (tmp_path / "GHOST_s55").mkdir()
    (tmp_path / "GHOST_s55" / "IB_Particle_1.csv").write_text("x\n", encoding="utf-8")
    problems = rep.check_raw(table, fixture_records, tmp_path, repo_root=REPO)
    assert problems == ["GHOST_s55: no record for this table run"]


def test_the_cli_loads_records_from_the_records_folder(tmp_path):
    cli = _cli()
    (tmp_path / "records").mkdir()
    (tmp_path / "launch.json").write_text("{}", encoding="utf-8")
    (tmp_path / "records" / "R_s55.json").write_text(
        '{"run": "R_s55"}', encoding="utf-8"
    )
    assert cli._load_records(tmp_path) == {"R_s55": {"run": "R_s55"}}
    assert cli._load_records(tmp_path / "records") == {"R_s55": {"run": "R_s55"}}
    (tmp_path / "records" / "launch.json").write_text("{}", encoding="utf-8")
    assert cli._load_records(tmp_path / "records") == {"R_s55": {"run": "R_s55"}}


def test_decks_check_exits_non_zero_on_drift(tmp_path, capsys):
    """Scenario: Regeneration is byte-identical and LF -- the --check exit code."""
    import shutil

    copy_dir = tmp_path / "boundary_pilot"
    shutil.copytree(REPO / "examples" / "boundary_pilot", copy_dir)
    cli = _cli()
    assert cli.main(["decks", "--check", "--pilot-dir", str(copy_dir)]) == 0
    deck = copy_dir / "decks" / "inputs.3d.R_s55"
    deck.write_bytes(deck.read_bytes().replace(b"max_step = 7653", b"max_step = 7654"))
    assert cli.main(["decks", "--check", "--pilot-dir", str(copy_dir)]) == 1
    assert "inputs.3d.R_s55" in capsys.readouterr().err


def test_launch_keeps_the_previous_launch_state(tmp_path):
    records = tmp_path / "records"
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    rep.launch(checkout, records, runner=FakeGit(head="4" * 40))
    rep.launch(checkout, records, runner=FakeGit(head="5" * 40))
    state = json.loads((records / "launch.json").read_text())
    assert state["start_commit"] == "5" * 40 and state["launched_at"]
    kept = [
        json.loads(p.read_text())["start_commit"] for p in records.glob("launch_*.json")
    ]
    assert kept == ["4" * 40]
    # A removed backup never makes a later relaunch overwrite another.
    rep.launch(checkout, records, runner=FakeGit(head="6" * 40))
    next(p for p in records.glob("launch_*.json") if "4" * 12 in p.read_text()).unlink()
    rep.launch(checkout, records, runner=FakeGit(head="7" * 40))
    kept = sorted(
        json.loads(p.read_text())["start_commit"][0]
        for p in records.glob("launch_*.json")
    )
    assert kept == ["5", "6"]


def test_the_command_deck_is_its_last_mention():
    """A single-file mount names the deck too; the solver's argument is the last mention."""
    cmd = (
        "docker run -v /h/decks/inputs.3d.R_s55:/w/inputs.3d.R_s55 img "
        "amr3d /w/inputs.3d.R_s55 max_step=400"
    )
    assert rep.command_overrides(cmd, "decks/inputs.3d.R_s55") == ["max_step=400"]
    # A key=value token that ends in the deck's name is an override, not the deck.
    cmd = [
        "mpirun",
        "amr3d",
        "/work/decks/inputs.3d.R_s55",
        "max_step=10",
        "amr.restart=/ckpt/inputs.3d.R_s55",
    ]
    assert rep.command_overrides(cmd, "decks/inputs.3d.R_s55") == [
        "max_step=10",
        "amr.restart=/ckpt/inputs.3d.R_s55",
    ]


class _Relaunch(FakeGit):
    """HEAD is on origin/main but does not descend from ``refused_base``."""

    def __init__(self, head, refused_base):
        super().__init__(head=head)
        self.refused_base = refused_base

    def __call__(self, argv, **kwargs):
        args = list(argv[1:])
        if args[:2] == ["merge-base", "--is-ancestor"] and args[2] == self.refused_base:
            self.calls.append(args)
            return subprocess.CompletedProcess(argv, 1, b"", b"")
        return super().__call__(argv, **kwargs)


def test_a_relaunch_must_descend_from_the_previous_launch(tmp_path):
    records = tmp_path / "records"
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    rep.launch(checkout, records, runner=FakeGit(head="5" * 40))
    with pytest.raises(rep.LaunchRefused, match="previous launch"):
        rep.launch(checkout, records, runner=_Relaunch("0" * 40, "5" * 40))
    assert json.loads((records / "launch.json").read_text())["start_commit"] == "5" * 40
    rep.launch(checkout, records, runner=FakeGit(head="6" * 40))  # a fast-forward pull


def test_a_launch_state_without_launched_at_is_refused(tmp_path):
    with pytest.raises(ValueError, match="launched_at"):
        _build(tmp_path, launch={"start_commit": HEAD, "git_status_porcelain": ""})


def _from_commit(rec, commit, launched_at, recorded_at):
    return {
        **rec,
        "start_commit": commit,
        "launched_at": launched_at,
        "recorded_at": recorded_at,
        "provenance": {
            **rec["provenance"],
            "start_commit": commit,
            "head_commit": commit,
        },
    }


def test_a_record_from_before_the_first_launch_is_refused():
    """The base is the first launch's start commit, not any common ancestor (P < A)."""
    recs = fx.records()
    older = "0" * 40
    recs["R_s55"] = _from_commit(
        recs["R_s55"], older, "2026-12-11T00:00:00+00:00", "2026-12-11T01:00:00+00:00"
    )

    def is_ancestor(a, b):
        return a == b or a == older  # P is an ancestor of A

    problems = rep.check_records(
        recs, repo_root=REPO, is_ancestor=is_ancestor, python_minor="3.11"
    )
    assert any("R_s55" in p and "first record" in p for p in problems)


def test_the_first_record_is_the_first_launched_not_the_first_built():
    recs = fx.records()
    early = "0" * 40
    recs["R_s55"] = _from_commit(  # launched first, recorded last
        recs["R_s55"], early, "2026-12-01T00:00:00+00:00", "2026-12-11T00:00:00+00:00"
    )

    def is_ancestor(a, b):
        return a == b or a == early

    assert (
        rep.check_records(
            recs, repo_root=REPO, is_ancestor=is_ancestor, python_minor="3.11"
        )
        == []
    )


# ------------------------------------------------------------------ Confirmation decks (7.4)

# The fixture's decided choices; their production box matches no box already run.
FIXTURE_CHOICES = ("half_model", "wall_current", "current")
DECIDED_CHOICES = ("isolated", "outflow_current", "current")  # the pilot, 2026-12-08
PILOT_DECKS_REL = Path("examples") / "boundary_pilot" / "decks"
_PLAIN: dict[str, bytes] = {}


def _plain_files():
    """The generated pilot files without any confirmation (built once; never mutated)."""
    if not _PLAIN:
        _PLAIN.update(bp.build_pilot_files(REPO))
    return dict(_PLAIN)


def _confirm_files(choices=FIXTURE_CHOICES):
    files = rep.add_confirmation_decks(_plain_files(), REPO, choices)
    return files, json.loads(files[bp.MANIFEST_NAME])


def test_confirmation_decks_run_the_production_box():
    """Scenario: Confirmation decks -- one CONFIRM deck per kinematics, of the production box."""
    plain = _plain_files()
    files, manifest = _confirm_files()
    box = bp.production_box(dict(zip(bp.AXES, FIXTURE_CHOICES)))
    entries = [e for e in manifest["decks"] if e["kind"] == "confirm"]
    assert [e["run"] for e in entries] == ["CONFIRM_s55", "CONFIRM_val"]
    assert manifest["confirm"] == list(FIXTURE_CHOICES)
    for entry in entries:
        assert entry["confirms"] == list(FIXTURE_CHOICES)
        assert entry["box"] == bp.CONFIRM and entry["host_class"] == "a5000"
        assert entry["n_cell"] == list(box.n_cell) and entry["cells"] == box.cells
        data = files[entry["path"]]
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        deck = dict(bp._deck_items(data.decode()))
        for key, value in bp.box_deck_values(box).items():
            assert deck[key] == value, key
        kin = bp.read_kinematics(entry["kinematics"], repo_root=REPO)
        base = dict(bp._deck_items((REPO / kin.base_deck).read_text(encoding="utf-8")))
        differing = {k for k in set(deck) | set(base) if deck.get(k) != base.get(k)}
        assert differing <= set(bp.DECLARED_KEYS)
        assert deck["max_step"] == str(bp.max_step_for(kin.f_star))
        assert entry["max_step"] == bp.max_step_for(kin.f_star)
        assert set(entry["margins_cells"]) == set(bp.FACES)
    # Every other file and manifest entry is unchanged.
    plain_manifest = json.loads(plain[bp.MANIFEST_NAME])
    assert [e for e in manifest["decks"] if e["kind"] != "confirm"] == plain_manifest[
        "decks"
    ]
    assert {k: v for k, v in manifest.items() if k not in ("decks", "confirm")} == {
        k: v for k, v in plain_manifest.items() if k != "decks"
    }
    assert {k: v for k, v in files.items() if k != bp.MANIFEST_NAME} == {
        **{k: v for k, v in plain.items() if k != bp.MANIFEST_NAME},
        **{e["path"]: files[e["path"]] for e in entries},
    }


def test_the_decided_confirmation_decks():
    """The pilot's decision (2026-12-08): isolated y, outflow z, current x; 64 x 96 x 64."""
    _, manifest = _confirm_files(DECIDED_CHOICES)
    entry = next(e for e in manifest["decks"] if e["run"] == "CONFIRM_s55")
    assert entry["n_cell"] == [64, 96, 64]
    assert bp.match_box(bp.production_box(dict(zip(bp.AXES, DECIDED_CHOICES)))) is None


@pytest.mark.parametrize(
    ("choices", "match"),
    [
        (("isolated", "wall_current", "far"), "equals Z_WALL,"),  # a box already run
        (("isolated", "outflow_far", "far"), "equals R,"),
        (("current", "outflow_current", "current"), "not an option"),
        (("isolated", "outflow_current"), "three"),
        (("outflow_current", "isolated", "current"), "not an option"),
    ],
)
def test_confirmation_decks_are_refused(choices, match):
    with pytest.raises(ValueError, match=match):
        rep.add_confirmation_decks(_plain_files(), REPO, choices)


def test_confirmation_decks_are_refused_in_fallback_mode():
    with pytest.raises(ValueError, match="fallback"):
        rep.add_confirmation_decks(
            bp.build_pilot_files(REPO, fallback=True), REPO, FIXTURE_CHOICES
        )


def test_parse_confirmation_choices():
    assert rep.parse_confirmation("half_model,wall_current,current") == FIXTURE_CHOICES
    assert rep.parse_confirmation(" half_model , wall_current,current ") == (
        FIXTURE_CHOICES
    )
    for bad in ("half_model,wall_current", "", "a,b,c,d", "half_model,,current"):
        with pytest.raises(ValueError, match="three choices"):
            rep.parse_confirmation(bad)


def _confirm_case():
    """The fixture plus CONFIRM records on the confirmation decks, with R's waveforms."""
    _, manifest = _confirm_files()
    recs = fx.records()
    tab = fx.table()
    rows = []
    for k in bp.KINEMATICS:
        entry = next(e for e in manifest["decks"] if e["run"] == f"CONFIRM_{k}")
        recs[f"CONFIRM_{k}"] = {
            **fx.record(f"R_{k}", "full"),
            "run": f"CONFIRM_{k}",
            "box": bp.CONFIRM,
            "kind": "confirm",
            "confirms": list(FIXTURE_CHOICES),
            "deck_sha256": entry["sha256"],
            "command": fx.command(entry["path"], "confirm"),
            "gpu_model": "NVIDIA RTX A5000",
            "host": "gh-04",
        }
        rows.append(tab[tab["run"] == f"R_{k}"].assign(run=f"CONFIRM_{k}"))
    return manifest, recs, pd.concat([tab, *rows], ignore_index=True)


def test_confirm_records_on_the_confirmation_decks_are_accepted():
    manifest, recs, _ = _confirm_case()
    assert rep.check_records(recs, repo_root=REPO, manifest=manifest, **OK) == []
    other = copy.deepcopy(recs)
    other["CONFIRM_s55"]["confirms"] = list(DECIDED_CHOICES)
    problems = rep.check_records(other, repo_root=REPO, manifest=manifest, **OK)
    assert any("CONFIRM_s55" in p and "confirmation deck" in p for p in problems)
    # A confirmation deck runs only as the confirm record of its own kinematics.
    wrong = copy.deepcopy(recs)
    wrong["CONFIRM_val"]["deck_sha256"] = recs["CONFIRM_s55"]["deck_sha256"]
    wrong["CONFIRM_val"]["command"] = recs["CONFIRM_s55"]["command"]
    problems = rep.check_records(wrong, repo_root=REPO, manifest=manifest, **OK)
    assert any("CONFIRM_val" in p and "CONFIRM_<k>" in p for p in problems)


def test_the_confirmation_path_decides_end_to_end():
    """Confirm records that match R confirm the production box (tag ``confirmed``)."""
    manifest, recs, tab = _confirm_case()
    report = rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)
    assert report["outcome"] == "DECIDED"
    assert report["choices"] == dict(zip(bp.AXES, FIXTURE_CHOICES))
    assert report["tag"] == "confirmed" and report["confirmation_needed"] is True
    box = bp.production_box(report["choices"])
    for key in ("n_cell", "lo_bc", "hi_bc", "is_periodic"):
        assert report["production_box"][key] == list(getattr(box, key)), key
    for k in bp.KINEMATICS:
        assert report["boxes"][bp.CONFIRM][k]["verdict"] == "doesnt_matter", k
    assert report["boxes"][bp.CONFIRM]["pooled"] == "doesnt_matter"


def _pilot_copy_without_confirmation(tmp_path):
    """A copy of ``examples/boundary_pilot`` as it was before any confirmation."""
    import shutil

    copy_dir = tmp_path / "boundary_pilot"
    shutil.copytree(REPO / "examples" / "boundary_pilot", copy_dir)
    path = copy_dir / bp.MANIFEST_NAME
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest.pop("confirm", None)
    manifest["decks"] = [e for e in manifest["decks"] if e["kind"] != "confirm"]
    path.write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    for deck in (copy_dir / "decks").glob("inputs.3d.CONFIRM_*"):
        deck.unlink()
    return copy_dir


def _snapshot(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_the_decks_cli_confirmation_sequence(tmp_path, capsys):
    """Scenario: Confirmation decks -- from scratch, then ``decks``/``--check`` keep them."""
    copy_dir = _pilot_copy_without_confirmation(tmp_path)
    cli = _cli()
    args = ["decks", "--pilot-dir", str(copy_dir)]
    choices = ",".join(DECIDED_CHOICES)
    assert cli.main([*args, "--check"]) == 0  # the plain pilot regenerates
    assert cli.main([*args, "--check", "--confirm", choices]) == 1  # decks missing
    assert not (copy_dir / "decks" / "inputs.3d.CONFIRM_s55").exists()
    assert cli.main([*args, "--confirm", choices]) == 0
    # The same bytes as the committed confirmation.
    assert _snapshot(copy_dir / "decks") == _snapshot(REPO / PILOT_DECKS_REL)
    assert (copy_dir / bp.MANIFEST_NAME).read_bytes() == (
        REPO / "examples" / "boundary_pilot" / bp.MANIFEST_NAME
    ).read_bytes()
    assert cli.main([*args, "--check"]) == 0
    (copy_dir / "decks" / "inputs.3d.CONFIRM_val").unlink()
    assert cli.main([*args, "--check"]) == 1  # the confirmation decks are expected
    assert cli.main(args) == 0  # and plain `decks` regenerates them
    assert cli.main([*args, "--check"]) == 0
    capsys.readouterr()
    before = _snapshot(copy_dir)
    # A second, different confirmation is refused and changes nothing.
    assert cli.main([*args, "--confirm", ",".join(FIXTURE_CHOICES)]) == 1
    assert "already confirms" in capsys.readouterr().err
    # A mistyped choice is named as such, not as a second confirmation.
    assert cli.main([*args, "--confirm", "Isolated,outflow_current,current"]) == 1
    assert "not an option of axis y" in capsys.readouterr().err
    # An empty --confirm is refused, not read as "no confirmation".
    assert cli.main([*args, "--confirm", ""]) == 1
    assert "three choices" in capsys.readouterr().err
    assert _snapshot(copy_dir) == before
    assert cli.main([*args, "--confirm", choices]) == 0  # the same one is accepted
    assert _snapshot(copy_dir) == before


@pytest.mark.parametrize(
    "value",
    [
        "isolated,outflow_current,current",
        [],
        ["isolated", "current"],
        [1, 2, 3],
        # Three valid options as keys: a dict is not a list of choices.
        {"isolated": 1, "outflow_current": 2, "current": 3},
    ],
)
def test_the_decks_cli_refuses_a_malformed_committed_confirmation(
    tmp_path, capsys, value
):
    copy_dir = _pilot_copy_without_confirmation(tmp_path)
    path = copy_dir / bp.MANIFEST_NAME
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["confirm"] = value
    path.write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    before = _snapshot(copy_dir)
    assert _cli().main(["decks", "--pilot-dir", str(copy_dir)]) == 1
    assert "confirm" in capsys.readouterr().err
    assert _snapshot(copy_dir) == before


def test_a_confirm_record_on_the_committed_confirmation_decks(tmp_path):
    """``build_record`` on CONFIRM_<k>: box CONFIRM, confirms kept, accepted with the rest."""
    existing = fx.records()
    for k, f_star in (("s55", 1.15), ("val", 1.0)):
        run = f"CONFIRM_{k}"
        rec = _build(
            tmp_path / k,
            run=run,
            kind="confirm",
            confirms=list(DECIDED_CHOICES),
            run_dir=_run_dir(tmp_path / k, f_star=f_star, deck=run),
        )
        assert (rec["box"], rec["kind"], rec["confirms"]) == (
            bp.CONFIRM,
            "confirm",
            list(DECIDED_CHOICES),
        )
        assert (rec["vv_peaks"] is not None) == (k == "val")
        pins = {f: existing["R_s55"][f] for f in ("gated_sha256", "dependency_sha256")}
        rec = {
            **_from_commit(rec, fx.START, rec["launched_at"], rec["recorded_at"]),
            **pins,
            "image_digest": fx.IMAGE,
            "iamrex_label": fx.IAMREX,
            "python_minor": "3.11",
        }
        assert rep.check_new_record(run, rec, existing, repo_root=REPO, **OK) == []
        existing[run] = rec


def test_the_record_cli_strips_the_confirms(tmp_path, monkeypatch):
    """``record --confirms "a, b, c"`` passes the stripped choices, as ``decks --confirm``."""
    cli = _cli()
    seen = {}

    def fake_build(**kw):
        seen.update(kw)
        raise SystemExit(0)

    monkeypatch.setattr(cli.rep, "build_record", fake_build)
    records = tmp_path / "records_dir"
    records.mkdir()
    (records / "launch.json").write_text("{}", encoding="utf-8")
    argv = [
        "record",
        "--records-dir",
        str(records),
        "--run",
        "CONFIRM_s55",
        "--kind",
        "confirm",
        "--run-dir",
        str(tmp_path),
        "--deck",
        "x",
        "--gpu-model",
        "NVIDIA RTX A5000",
        "--host",
        "gh-04",
        "--image-digest",
        fx.IMAGE,
        "--confirms",
        " isolated, outflow_current ,current",
    ]
    with pytest.raises(SystemExit):
        cli.main(argv)
    assert seen["confirms"] == list(DECIDED_CHOICES)
    seen.clear()
    with pytest.raises(SystemExit):
        cli.main(argv[:-2])
    assert seen["confirms"] is None


def test_the_record_cli_refuses_malformed_confirms(tmp_path, capsys):
    records = tmp_path / "records_dir"
    records.mkdir()
    (records / "launch.json").write_text("{}", encoding="utf-8")
    code = _cli().main(
        [
            "record",
            "--records-dir",
            str(records),
            "--run",
            "CONFIRM_s55",
            "--kind",
            "confirm",
            "--run-dir",
            str(tmp_path),
            "--deck",
            "x",
            "--gpu-model",
            "NVIDIA RTX A5000",
            "--host",
            "gh-04",
            "--image-digest",
            fx.IMAGE,
            "--confirms",
            "isolated,,current",
        ]
    )
    assert code == 1 and "three choices" in capsys.readouterr().err


def test_a_failed_confirmation_falls_back_through_the_report():
    """CONFIRM waveforms that differ from R: the report falls back (fallback_to_confirmed)."""
    manifest, recs, tab = _confirm_case()
    rows = tab["run"] == "CONFIRM_s55"
    tab.loc[rows, "CF_z"] = tab.loc[rows, "CF_z"] * 1.5
    report = rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)
    assert (report["tag"], report["box"]) == ("fallback_to_confirmed", "Z_WALL")
    assert report["confirmation_needed"] is True
    assert report["boxes"][bp.CONFIRM]["s55"]["verdict"] == "matters"
    assert report["boxes"][bp.CONFIRM]["val"]["verdict"] == "doesnt_matter"


def test_a_half_recorded_confirmation_is_refused_by_the_report():
    """One CONFIRM record without the other is a missing record, not a failed confirmation."""
    manifest, recs, tab = _confirm_case()
    del recs["CONFIRM_val"]
    tab = tab[tab["run"] != "CONFIRM_val"]
    assert rep.check_records(recs, repo_root=REPO, manifest=manifest, **OK) == []
    with pytest.raises(rep.RecordsRefused, match="CONFIRM_val"):
        rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)


def test_a_confirmation_of_other_choices_is_refused_by_the_report():
    """Confirm records of choices other than the decided ones: a refusal, not a crash."""
    manifest, recs, tab = _confirm_case()
    for k in bp.KINEMATICS:
        recs[f"CONFIRM_{k}"]["confirms"] = list(DECIDED_CHOICES)
        entry = next(e for e in manifest["decks"] if e["run"] == f"CONFIRM_{k}")
        entry["confirms"] = list(DECIDED_CHOICES)
    with pytest.raises(rep.RecordsRefused, match="but the decision is"):
        rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)


def test_the_report_cli_prints_a_refusal_not_a_traceback(tmp_path, monkeypatch, capsys):
    cli = _cli()
    monkeypatch.setattr(cli.rep, "check_records", lambda *a, **k: [])
    monkeypatch.setattr(cli.pd, "read_parquet", lambda *a, **k: pd.DataFrame())

    def refuse(*a, **k):
        raise rep.RecordsRefused(["CONFIRM_val: no record"])

    monkeypatch.setattr(cli.rep, "build_report", refuse)
    records = tmp_path / "records"
    records.mkdir()
    out = tmp_path / "report.json"
    code = cli.main(
        ["report", "--records-dir", str(records), "--table", "t", "--out", str(out)]
    )
    assert code == 1 and not out.exists()
    assert "refused" in capsys.readouterr().err


# The manifest the pilot was launched with (de701e5, launch of 2026-12-07).
LAUNCH_MANIFEST_SHA256 = (
    "1e105aaa1d97a10e0c6d37f3e564a10f3f3041748f98f30ee9f9b8cf9c6f3eae"
)


def test_a_confirmation_of_undecided_choices_is_refused_when_the_box_is_matched():
    """Confirm records when the decided box matches a box already run: refused, not shown.

    The fixture's Y_HALF and X_TIGHT are made to matter, so the decision becomes the matched
    Z_WALL; confirm records of the fixture's former choices confirm nothing decided.
    """
    manifest, recs, tab = _confirm_case()
    rows = tab["run"].str.startswith(("Y_HALF_", "X_TIGHT_"))
    tab.loc[rows, "CF_z"] = tab.loc[rows, "CF_z"] * 1.5
    plain = {n: r for n, r in recs.items() if r["kind"] != "confirm"}
    plain_tab = tab[~tab["run"].str.startswith("CONFIRM_")]
    report = rep.build_report(plain_tab, plain, repo_root=REPO, manifest=manifest, **OK)
    assert (report["tag"], report["box"]) == ("matched", "Z_WALL")
    with pytest.raises(rep.RecordsRefused, match="matched to Z_WALL"):
        rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)
    # Even confirm records of exactly the decided choices: a matched box needs none. (Only a
    # hand-edited manifest has such decks; `decks --confirm` refuses a matched box.)
    decided = [report["choices"][x] for x in bp.AXES]
    for k in bp.KINEMATICS:
        recs[f"CONFIRM_{k}"]["confirms"] = decided
        entry = next(e for e in manifest["decks"] if e["run"] == f"CONFIRM_{k}")
        entry["confirms"] = decided
    assert rep.check_records(recs, repo_root=REPO, manifest=manifest, **OK) == []
    with pytest.raises(rep.RecordsRefused, match="no confirmation needed"):
        rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)


def test_a_c1_failure_with_confirm_records_still_stops():
    """A stop has no choices to compare a confirmation with; it is reported, not refused."""
    manifest, recs, tab = _confirm_case()
    recs["CUR_WALL_s55"]["controls"]["C1"]["passed"] = False
    report = rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)
    assert report["outcome"] == "CONTROL_FAILED" and report["choices"] is None


@pytest.mark.parametrize("bad_run", [None, ["CONFIRM_val"]])
def test_a_malformed_confirm_record_is_refused_not_raised(bad_run):
    manifest, recs, tab = _confirm_case()
    if bad_run is None:
        del recs["CONFIRM_val"]["run"]
    else:
        recs["CONFIRM_val"]["run"] = bad_run
    with pytest.raises(rep.RecordsRefused):
        rep.build_report(tab, recs, repo_root=REPO, manifest=manifest, **OK)


@pytest.mark.parametrize(
    ("value", "message"),
    [("", "three choices"), ("foo,bar,baz", "not an option of axis y")],
)
def test_the_record_cli_refuses_empty_or_invalid_confirms(
    tmp_path, capsys, value, message
):
    records = tmp_path / "records_dir"
    records.mkdir()
    (records / "launch.json").write_text("{}", encoding="utf-8")
    argv = [
        "record",
        "--records-dir",
        str(records),
        "--run",
        "CONFIRM_s55",
        "--kind",
        "confirm",
        "--run-dir",
        str(tmp_path),
        "--deck",
        "x",
        "--gpu-model",
        "NVIDIA RTX A5000",
        "--host",
        "gh-04",
        "--image-digest",
        fx.IMAGE,
        "--confirms",
        value,
    ]
    assert _cli().main(argv) == 1
    assert message in capsys.readouterr().err


def test_the_manifest_deviation_names_the_current_manifest():
    """The latest deviations.json entry for the manifest names the committed manifest's sha256.

    ``report`` enforces deviations only for gated and pinned items; this keeps the manifest's
    entry, a record of the post-launch change, from going stale.
    """
    pilot = REPO / "examples" / "boundary_pilot"
    path = pilot / "deviations.json"
    manifest_rel = f"examples/boundary_pilot/{bp.MANIFEST_NAME}"
    entries = (
        [
            e
            for e in json.loads(path.read_text(encoding="utf-8"))
            if e["item"] == manifest_rel
        ]
        if path.is_file()
        else []
    )
    current = hashlib.sha256((pilot / bp.MANIFEST_NAME).read_bytes()).hexdigest()
    if not entries:  # the manifest is unchanged since the first launch
        assert current == LAUNCH_MANIFEST_SHA256
        return
    assert entries[0]["old_sha256"] == LAUNCH_MANIFEST_SHA256
    assert entries[-1]["new_sha256"] == current
    assert all(str(e.get("reason", "")).strip() and e.get("pr") for e in entries)
    for older, newer in zip(entries, entries[1:], strict=False):
        assert newer["old_sha256"] == older["new_sha256"]


# ------------------------------------------------------------------ The committed pilot (PR 2)

PILOT = REPO / "examples" / "boundary_pilot"


def _committed_records() -> dict[str, dict]:
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((PILOT / "records").glob("*.json"))
        if not p.name.startswith("launch")
    }


@pytest.fixture(scope="module")
def committed_report():
    return json.loads((PILOT / "pilot_report.json").read_text(encoding="utf-8"))


def test_the_committed_records_are_accepted_by_the_current_code():
    """Every committed record passes check_records against the current pins and deviations."""
    deviations = json.loads((PILOT / "deviations.json").read_text(encoding="utf-8"))
    records = _committed_records()
    assert len(records) == 47
    assert {"launch.json", "launch_1.json"} <= {
        p.name for p in (PILOT / "records").glob("launch*.json")
    }
    problems = rep.check_records(
        records,
        repo_root=REPO,
        deviations=deviations,
        current=rep.current_pins(REPO),
        is_ancestor=lambda a, b: True,
    )
    assert problems == []


def test_the_committed_report_regenerates_from_the_committed_data(committed_report):
    """Scenario: Report regenerates, on the real pilot's table and records."""
    table = pd.read_parquet(PILOT / "pilot_coefficients.parquet")
    assert list(table.columns) == list(rep.TABLE_COLUMNS)
    rebuilt = rep.build_report(
        table, _committed_records(), repo_root=REPO, is_ancestor=lambda a, b: True
    )
    assert rep.report_differences(rebuilt, committed_report) == []
    assert set(rep.REPORT_KEYS) <= set(committed_report)


def test_the_committed_figures_match_the_committed_report(committed_report):
    digest = rep._sha256_text(rep.canonical_json(committed_report))
    metrics = json.loads(
        (PILOT / "boundary_pilot_figure_metrics.json").read_text(encoding="utf-8")
    )
    assert metrics["lines"] == rep.figure_lines(committed_report)
    assert (metrics["outcome"], metrics["choices"]) == (
        committed_report["outcome"],
        committed_report["choices"],
    )
    for stem in ("boundary_pilot_figure", "boundary_pilot_slices"):
        meta = json.loads(
            (PILOT / f"{stem}_run_metadata.json").read_text(encoding="utf-8")
        )
        assert meta["report_sha256"] == digest, stem
        png = (PILOT / f"{stem}.png").read_bytes()
        assert meta["png_sha256"] == hashlib.sha256(png).hexdigest(), stem
    slices = json.loads(
        (PILOT / "boundary_pilot_slices_metrics.json").read_text(encoding="utf-8")
    )
    assert list(slices["runs"]) == rep.slice_runs(committed_report)
    for run, entry in slices["runs"].items():
        assert entry["time"] == pytest.approx(
            bp.N_BEATS
            / bp.read_kinematics(run.rpartition("_")[2], repo_root=REPO).f_star,
            abs=rep.SLICE_TIME_TOL,
        ), run


@pytest.mark.parametrize("runs", [{}, {"R_s55": 1}, {"R_s55": {}}])
def test_slice_runs_refuses_empty_or_malformed_runs(runs):
    with pytest.raises(rep.SliceRefused, match="empty or not run entries"):
        rep.slice_runs({"runs": runs})
