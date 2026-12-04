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


def _run_dir(tmp_path, *, f_star=1.15, n_rows=None, metadata=None, command=True):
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
            "docker run image amr3d deck\n", encoding="utf-8"
        )
    if metadata is not None:
        (run_dir / "run_metadata.json").write_text(
            json.dumps(metadata), encoding="utf-8"
        )
    return run_dir


def _launch():
    return {"start_commit": HEAD, "git_status_porcelain": ""}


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
    assert record["command"] == "docker run image amr3d deck"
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


def _cluster_metadata(tokens=()):
    command = [
        "mpirun",
        "--allow-run-as-root",
        "-np",
        "1",
        "amr3d",
        "/workspace/decks/x",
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
    run_dir = _run_dir(tmp_path, n_rows=400)
    gh04 = _run_dir(tmp_path / "gh04", n_rows=400)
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
    assert rep.check_records({"c4": c4}, repo_root=REPO, is_ancestor=ok) == []
    probe = dict(c4, kind="probe")
    del probe["controls"]
    probe["controls"] = {}
    assert any(
        "gpu" in p
        for p in rep.check_records({"p": probe}, repo_root=REPO, is_ancestor=ok)
    )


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
    paths = rep.write_figure(report, out, git_commit="abc")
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
