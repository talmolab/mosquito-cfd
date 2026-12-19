"""Tests for the production-box settling study's launch, records and pins (PR 1c).

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirements "Study launch" and "Study records and pins". Each test
names the scenario it implements. Git is always injected (``runner=`` or ``is_ancestor=``): CI
clones shallow, and no test calls git on this repository.
"""

from __future__ import annotations

import copy
import functools
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks import production_settling_report as rep
from mosquito_cfd.force_surrogate import settling

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "production_settling.py"
HEAD = "2" * 40


def _cli():
    spec = importlib.util.spec_from_file_location("production_settling_cli", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


# ------------------------------------------------------------------ launch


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
    state = rep.launch(checkout, records, runner=FakeGit())
    written = json.loads((records / "launch.json").read_text(encoding="utf-8"))
    assert written == state
    assert written["start_commit"] == HEAD
    assert written["git_status_porcelain"] == ""
    assert written["launched_at"]


def test_launch_fetches_before_checking_ancestry(tmp_path):
    runner = FakeGit()
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    rep.launch(checkout, tmp_path / "records", runner=runner)
    order = [c[0] for c in runner.calls]
    assert order.index("fetch") < order.index("merge-base")
    assert ["merge-base", "--is-ancestor", "HEAD", "origin/main"] in runner.calls


IDENTITY = ("-c", "user.name=Study Test", "-c", "user.email=study-test@example.invalid")


def _confined(root: Path):
    """``subprocess.run`` for git, refusing any call outside ``root``."""

    def run(argv, *, cwd, **kwargs):
        assert Path(cwd).resolve().is_relative_to(root.resolve()), cwd
        assert argv[0] == "git"
        return subprocess.run(argv, cwd=cwd, **kwargs)

    return run


def _git(run, cwd: Path, *args: str) -> str:
    done = run(["git", *IDENTITY, *args], cwd=cwd, capture_output=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.decode().strip()


def test_launch_in_a_temporary_repository(tmp_path):
    """Scenario: Launch refusals, on a real repository under a temporary directory.

    The test repository gets its own git identity, and every git call is confined to the
    temporary directory, so the real repository is never touched.
    """
    run = _confined(tmp_path)
    origin, checkout = tmp_path / "origin.git", tmp_path / "checkout"
    _git(run, tmp_path, "init", "--bare", "-b", "main", str(origin))
    _git(run, tmp_path, "clone", str(origin), str(checkout))
    (checkout / "README.md").write_text("study\n", encoding="utf-8")
    _git(run, checkout, "add", "README.md")
    _git(run, checkout, "commit", "-m", "first")
    _git(run, checkout, "push", "origin", "HEAD:main")
    records = tmp_path / "records"

    state = rep.launch(checkout, records, runner=run)
    assert state["start_commit"] == _git(run, checkout, "rev-parse", "HEAD")
    assert state["git_status_porcelain"] == ""

    (checkout / "stray.txt").write_text("x\n", encoding="utf-8")
    with pytest.raises(rep.LaunchRefused, match="dirty"):
        rep.launch(checkout, tmp_path / "records_dirty", runner=run)
    (checkout / "stray.txt").unlink()

    (checkout / "README.md").write_text("study, unpushed\n", encoding="utf-8")
    _git(run, checkout, "commit", "-am", "not on origin/main")
    with pytest.raises(rep.LaunchRefused, match="ancestor"):
        rep.launch(checkout, tmp_path / "records_ahead", runner=run)

    with pytest.raises(rep.LaunchRefused, match="inside the repository"):
        rep.launch(checkout, checkout / "records", runner=run)


def test_the_launch_cli_refuses_records_inside_the_repository(tmp_path, capsys):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    code = _cli().main(
        [
            "launch",
            "--repo-root",
            str(checkout),
            "--records-dir",
            str(checkout / "records"),
        ]
    )
    assert code == 1
    assert "inside the repository" in capsys.readouterr().err
    assert not (checkout / "records").exists()


# ------------------------------------------------------------------ records (task 5.2)

DT = 5e-4
FORCES = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
IMAGE_DIGEST = ps.STUDY_IMAGE.split("@", 1)[1]
GPU = {"a5000": "NVIDIA RTX A5000", "a40": "NVIDIA A40"}
RECORDED_AT = "2026-12-20T00:00:00+00:00"
WORKFLOW_NAME = "production-settling-r3-s55-abcde"


def _row(run):
    return next(r for r in ps.RUN_TABLE if r.run == run)


def _f_star(row):
    return ps.read_f_star((REPO / row.base_deck).read_text(encoding="utf-8"))


def _n_steps(beats, f_star):
    return math.ceil(round(beats / f_star / DT, 9))


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _forces(steps, f_star):
    """``iStep``, ``time``, the wing position and ``Fx..Mz`` (values near 2)."""
    time = steps * DT
    data = {"iStep": steps, "time": time, "X": 4.0, "Y": 2.0, "Z": 4.0}
    for i, c in enumerate(FORCES):
        data[c] = 2.0 + 0.5 * np.sin(2 * np.pi * f_star * time + i)
    return pd.DataFrame(data)


def _reference_csv(path, f_star):
    """A pilot-like 4-beat CSV: a repeated t = 0 placeholder and a large clamped final row."""
    frame = _forces(np.arange(_n_steps(ps.C5_BEATS, f_star)), f_star)
    frame.loc[frame.index[-1], list(FORCES)] = 1e6
    placeholder = frame.iloc[[0]].copy()
    placeholder[list(FORCES)] = 0.0
    pd.concat([placeholder, frame]).to_csv(path, index=False)
    return path


def _deck_rel(row):
    return f"{ps.STUDY_DIR}/{ps.deck_path(row, ps.RUN_TABLE)}"


def _write_run_log(path, dts):
    lines, time = [], 0.0
    for i, dt in enumerate(dts, start=1):
        time += dt
        lines.append(f"STEP = {i} TIME = {time!r} DT = {dt!r}")
        if i == 1:
            lines.append("max(abs(u/v/w))  = 10.5  1.25  3.0")
    lines.append("Run time = 123.5")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _plotfile_steps(row):
    f_star = _f_star(row)
    return [
        math.ceil(round(m / (row.frames * f_star) / DT, 9))
        for m in range(ps.STUDY_BEATS * row.frames + 1)
    ]


def _run_dir(
    base, row, *, steps=None, dts=None, tokens=(), metadata=None, plotfiles=None
):
    """A run directory: the force CSV, ``run.log``, the command and (optionally) plotfiles."""
    run_dir = base / row.run
    run_dir.mkdir(parents=True)
    deck = REPO / _deck_rel(row)
    (run_dir / deck.name).write_bytes(deck.read_bytes())
    wing = ps.load_study_manifest(REPO)["wing_vertex"]["path"]
    (run_dir / "wing.vertex").write_bytes((REPO / wing).read_bytes())
    f_star = _f_star(row)
    if steps is None:
        steps = _n_steps(ps.STUDY_BEATS, f_star) if row.c5_reference else 200
    _forces(np.arange(steps), f_star).to_csv(run_dir / "IB_Particle_1.csv", index=False)
    _write_run_log(run_dir / "run.log", [DT] * steps if dts is None else dts)
    if metadata is None:
        text = f"docker run image amr3d /workspace/{_deck_rel(row)} {' '.join(tokens)}"
        (run_dir / "command.txt").write_text(text.strip() + "\n", encoding="utf-8")
    else:
        (run_dir / "run_metadata.json").write_text(
            json.dumps(metadata), encoding="utf-8"
        )
    plotfiles = row.role == ps.ROLE_PRODUCTION if plotfiles is None else plotfiles
    if plotfiles:
        for step in _plotfile_steps(row):
            plt = run_dir / f"plt{step:05d}"
            plt.mkdir()
            (plt / "Header").write_text(f"header {step}\n", encoding="utf-8")
    return run_dir


def _reader(path, **kwargs):
    """A field reader: velocity 1 everywhere, so every field change is 0."""
    v = np.ones((2, 2, 2))
    return {"u": v, "v": v, "w": v}


def _cluster_metadata(row):
    return {
        "command": [
            "mpirun",
            "--allow-run-as-root",
            "-np",
            "1",
            "amr3d.ex",
            f"/workspace/{ps.deck_path(row, ps.RUN_TABLE)}",
        ],
        "deck_sha256": _sha(REPO / _deck_rel(row)),
        "orchestration": {
            "workflow_uid": "uid-1",
            "pod": "pod-1",
            "node": "node36",
            "retry": "0",
        },
    }


def _launch():
    return {
        "start_commit": HEAD,
        "git_status_porcelain": "",
        "launched_at": "2026-12-19T00:00:00+00:00",
    }


def _build(base, run, *, run_dir=None, **kw):
    row = _row(run)
    if run_dir is None:
        metadata = _cluster_metadata(row) if row.host == "a40" else None
        tokens = [f"{k}={v}" for k, v in row.overrides]
        run_dir = _run_dir(
            base, row, metadata=metadata, tokens=tokens, **kw.pop("dir", {})
        )
    reference = sha = None
    if row.c5_reference is not None:
        reference = _reference_csv(base / f"{row.run}_reference.csv", _f_star(row))
        sha = _sha(reference)
    return rep.build_record(
        run=run,
        run_dir=run_dir,
        launch=kw.pop("launch", _launch()),
        repo_root=REPO,
        gpu_model=kw.pop("gpu_model", GPU[row.host]),
        image_digest=IMAGE_DIGEST,
        iamrex_label=kw.pop("iamrex_label", bpr.build_args_iamrex(REPO)),
        reference_csv=kw.pop("reference_csv", reference),
        reference_sha256=kw.pop("reference_sha256", sha),
        workflow_name=WORKFLOW_NAME if row.host == "a40" else None,
        field_reader=_reader,
        runner=FakeGit(),
        recorded_at=RECORDED_AT,
        **kw,
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Records built by ``build_record``: a reference, a production and the a40 C5 run."""
    base = tmp_path_factory.mktemp("built")
    return {run: _build(base, run) for run in ("R_s35", "P_s35", "R3_s55")}


def _manifest_sha(row):
    manifest = ps.load_study_manifest(REPO)
    path = ps.deck_path(row, ps.RUN_TABLE)
    (entry,) = (e for e in manifest["decks"] if e["path"] == path)
    return entry["sha256"]


def test_a_record_holds_every_field(built):
    """Record field completeness: identity, image, execution, files, provenance, pins."""
    rec = built["P_s35"]
    assert rep.record_field_problems(rec, ps.RUN_TABLE) == []
    row = _row("P_s35")
    assert rec["schema_version"] == rep.RECORD_SCHEMA_VERSION
    assert (rec["run"], rec["role"], rec["kinematics"]) == (
        row.run,
        row.role,
        row.kinematics,
    )
    assert rec["overrides"] == []
    assert rec["deck_sha256"] == _manifest_sha(row) == _sha(REPO / _deck_rel(row))
    assert rec["image_digest"] == IMAGE_DIGEST
    assert rec["iamrex_label"] == bpr.build_args_iamrex(REPO)
    assert rec["command"].endswith(_deck_rel(row))
    assert (rec["gpu_model"], rec["host"]) == ("NVIDIA RTX A5000", "a5000")
    assert rec["launched_at"] == _launch()["launched_at"]
    assert rec["recorded_at"] == RECORDED_AT
    assert rec["wall_time_s"] == 123.5 and rec["steps"] == 200
    assert rec["seconds_per_step"] == pytest.approx(123.5 / 200)
    assert rec["dt_steps"] == 200 and rec["dt_problem"] is None
    assert rec["dt_observations"]["interior_dt_below_nominal"] is False
    assert rec["u_abs_max"] == 10.5
    assert len(rec["plotfile_header_sha256"]) == len(_plotfile_steps(row))
    assert rec["orchestration"] is None and rec["c5"] is None
    assert rec["provenance"]["dirty_at_record"] is False
    assert rec["start_commit"] == HEAD
    assert rec["python_minor"] == f"{sys.version_info.major}.{sys.version_info.minor}"
    assert rec["gated_sha256"] == rep.gated_hashes(REPO)
    assert rec["dependency_sha256"] == rep.dependency_hashes()
    change = rec["field_change"]
    assert sorted(change["beats"], key=int) == [
        str(b) for b in range(1, ps.STUDY_BEATS)
    ]
    assert change["beats"]["1"]["median"] == [0.0] * row.frames
    json.dumps(rec, allow_nan=False)


def test_the_file_hashes_are_of_the_run_directory(tmp_path):
    row = _row("R_s35")
    run_dir = _run_dir(tmp_path, row, plotfiles=True)
    rec = _build(tmp_path, "R_s35", run_dir=run_dir)
    assert rec["force_csv_sha256"] == _sha(run_dir / "IB_Particle_1.csv")
    assert rec["run_log_sha256"] == _sha(run_dir / "run.log")
    assert rec["plotfile_header_sha256"] == {
        p.name: _sha(p / "Header")
        for p in run_dir.iterdir()
        if p.name.startswith("plt")
    }
    assert rec["field_change"] is None  # only a production run has one


def test_a_c5_record_on_the_a40(built):
    """The C5 status and values, and the a40 orchestration block."""
    rec = built["R3_s55"]
    assert rep.record_field_problems(rec, ps.RUN_TABLE) == []
    c5 = rec["c5"]
    assert c5["status"] == ps.C5_PASSED
    assert c5["n_compared"] == _n_steps(ps.C5_BEATS, _f_star(_row("R3_s55"))) - 1
    assert c5["max_print_units"] == 0.0 and c5["max_tolerance_fraction"] == 0.0
    assert c5["exact"] is None
    assert "/" not in c5["detail"] and "\\" not in c5["detail"]
    assert rec["orchestration"] == {
        "workflow_name": WORKFLOW_NAME,
        "workflow_uid": "uid-1",
        "pod": "pod-1",
        "node": "node36",
        "retry": "0",
        "workflow_sha256": _sha(REPO / ps.STUDY_DIR / "cluster" / "R3_s55.yaml"),
    }
    assert rec["command"][-1].endswith("inputs.3d.R3_s55")
    assert (rec["gpu_model"], rec["host"]) == ("NVIDIA A40", "a40")


def test_the_probe_record(tmp_path):
    row = _row("probe_P_s55")
    rec = _build(tmp_path, row.run, dir={"steps": ps.PROBE_STEPS + 1})
    assert rec["overrides"] == [f"max_step={ps.PROBE_STEPS}"]
    assert rec["c5"]["status"] == ps.C5_PASSED
    assert rec["c5"]["n_compared"] == ps.PROBE_STEPS and rec["c5"]["exact"] is True
    assert rec["field_change"] is None
    assert rep.record_field_problems(rec, ps.RUN_TABLE) == []


@pytest.mark.parametrize(
    "csv_text",
    [None, "", "not a force csv\n\x00\x01\n", "iStep,time\n0,0.0\n"],
    ids=["missing", "empty", "garbled", "no-force-columns"],
)
def test_record_refuses_an_unreadable_run_csv_before_c5(
    tmp_path, monkeypatch, csv_text
):
    """S24: c5_control raises on such a CSV, so the record refuses the run first."""

    def c5_must_not_run(*args, **kwargs):
        raise AssertionError("C5 ran on an unreadable run CSV")

    monkeypatch.setattr(ps, "c5_control", c5_must_not_run)
    row = _row("P_s55")
    run_dir = _run_dir(tmp_path, row, steps=50, plotfiles=False)
    csv = run_dir / "IB_Particle_1.csv"
    if csv_text is None:
        csv.unlink()
    else:
        csv.write_bytes(csv_text.encode("latin-1"))
    with pytest.raises(rep.RecordRefused) as refused:
        _build(tmp_path, row.run, run_dir=run_dir)
    message = str(refused.value)
    assert row.run in message and "IB_Particle_1.csv" in message
    assert str(tmp_path) not in message


def test_c5_reads_the_bytes_the_record_hashed(tmp_path, monkeypatch):
    """S24: C5 judges and measures the bytes whose sha256 the record stores."""
    row = _row("R3_s55")
    run_dir = _run_dir(tmp_path, row, metadata=_cluster_metadata(row))
    original = run_dir / "IB_Particle_1.csv"
    before = _sha(original)
    seen = {}
    real = ps.c5_control

    def spy(row_, run_csv, *args, **kwargs):
        seen["path"] = Path(run_csv)
        seen["sha"] = _sha(run_csv)
        # The run directory changes while C5 runs: C5 must not see it.
        original.write_bytes(original.read_bytes() + b"9,9,9,9,9,9,9,9,9,9,9\n")
        result = real(row_, run_csv, *args, **kwargs)
        seen["sha_after"] = _sha(run_csv)
        return result

    monkeypatch.setattr(ps, "c5_control", spy)
    rec = _build(tmp_path, row.run, run_dir=run_dir)
    assert seen["path"] != original and seen["path"].name == original.name
    assert seen["sha"] == seen["sha_after"] == rec["force_csv_sha256"] == before
    assert rec["c5"]["status"] == ps.C5_PASSED


def test_a_run_with_a_failed_dt_series_still_gets_a_record(tmp_path):
    """Flags and failed runs: null timing fields, with the reason."""
    row = _row("R_s35")
    dts = [DT] * 100 + [math.nan] + [DT] * 99
    run_dir = _run_dir(tmp_path, row, dts=dts)
    rec = _build(tmp_path, row.run, run_dir=run_dir)
    assert rec["dt_observations"] is None
    assert "not finite" in rec["dt_problem"]
    assert rep.record_field_problems(rec, ps.RUN_TABLE) == []
    json.dumps(rec, allow_nan=False)


def test_record_refuses_left_over_plotfiles_of_an_earlier_attempt(tmp_path):
    row = _row("R_s35")
    run_dir = _run_dir(tmp_path, row)
    (run_dir / "plt00100.old.123456").mkdir()
    with pytest.raises(rep.RecordRefused, match=r"plt00100\.old\.123456"):
        _build(tmp_path, row.run, run_dir=run_dir)


def test_record_refuses_a_run_that_is_not_in_the_table(tmp_path):
    with pytest.raises(rep.RecordRefused, match="not in the run table"):
        rep.build_record(
            run="Q_s35",
            run_dir=tmp_path,
            launch=_launch(),
            repo_root=REPO,
            gpu_model=GPU["a5000"],
            image_digest=IMAGE_DIGEST,
            iamrex_label=bpr.build_args_iamrex(REPO),
            runner=FakeGit(),
        )


def test_a_cluster_record_takes_the_deck_sha256_of_its_run_metadata(tmp_path):
    """S41: the workflow hashes the deck it runs; no copy is in the run directory."""
    row = _row("R3_s55")
    run_dir = _run_dir(tmp_path / "a", row, metadata=_cluster_metadata(row))
    (run_dir / f"inputs.3d.{row.run}").unlink()
    rec = _build(tmp_path / "a", row.run, run_dir=run_dir)
    assert rec["deck_sha256"] == _manifest_sha(row)
    metadata = dict(_cluster_metadata(row), deck_sha256="0" * 64)
    run_dir = _run_dir(tmp_path / "b", row, metadata=metadata)
    rec = _build(tmp_path / "b", row.run, run_dir=run_dir)
    assert rec["deck_sha256"] == "0" * 64
    refused = _check({row.run: rec})
    assert any(p.startswith("wrong deck: ") for p in refused[row.run])


def test_record_refuses_a_c5_run_without_its_reference_path(tmp_path):
    with pytest.raises(rep.RecordRefused, match="reference"):
        _build(tmp_path, "R3_s55", reference_csv=None)


# ------------------------------------------------------------------ record refusals


def _pins(rec):
    return {
        "gated_sha256": dict(rec["gated_sha256"]),
        "dependency_sha256": dict(rec["dependency_sha256"]),
    }


@functools.cache
def _code_pins():
    """The pins of the code under test (each built record holds them)."""
    return rep.current_pins(REPO)


def _check(records, **kw):
    kw.setdefault("current", copy.deepcopy(_code_pins()))
    kw.setdefault("deviations_text", "[]\n")
    kw.setdefault("python_minor", f"{sys.version_info.major}.{sys.version_info.minor}")
    kw.setdefault("is_ancestor", lambda a, b: True)
    return rep.record_problems(records, table=ps.RUN_TABLE, repo_root=REPO, **kw)


def _base(built):
    return copy.deepcopy({run: built[run] for run in ("R_s35", "P_s35", "R3_s55")})


def test_the_built_records_are_accepted(built):
    assert _check(_base(built)) == {}


def _edit(run, **fields):
    def edit(records):
        records[run].update(fields)

    return edit


def _drop(run, field, sub=None):
    def edit(records):
        target = records[run] if sub is None else records[run][sub]
        del target[field]

    return edit


def _rename(old, new):
    def edit(records):
        records[new] = records.pop(old)

    return edit


def _duplicate(records):
    records["R_s35_copy"] = copy.deepcopy(records["R_s35"])


def _provenance(run, **fields):
    def edit(records):
        records[run]["provenance"].update(fields)

    return edit


def _orchestration(run, **fields):
    def edit(records):
        records[run]["orchestration"].update(fields)

    return edit


def _pin(run, field, key, value):
    def edit(records):
        records[run][field][key] = value

    return edit


def _unknown(records):
    records["Q_s35"] = dict(records["R_s35"], run="Q_s35")


PREREG = f"{ps.STUDY_DIR}/PREREGISTRATION.md"
DIST = "mosquito_cfd.force_surrogate.settling:_dist"
OTHER_DECK = _manifest_sha(_row("R_s45"))
PROBE_OVERRIDE = f"max_step={ps.PROBE_STEPS}"

REFUSALS = [
    ("missing field", "R_s35", _drop("R_s35", "gpu_model")),
    ("missing field", "R3_s55", _edit("R3_s55", c5=None)),
    ("missing field", "R3_s55", _edit("R3_s55", orchestration=None)),
    ("missing field", "R3_s55", _drop("R3_s55", "workflow_sha256", "orchestration")),
    ("missing field", "P_s35", _edit("P_s35", field_change=None)),
    ("missing field", "R_s35", _edit("R_s35", dt_problem="a dt is not finite")),
    ("missing field", "R3_s55", _drop("R3_s55", "status", "c5")),
    ("unknown run", "Q_s35", _unknown),
    ("unknown run", "R_s35", _edit("R_s35", role=ps.ROLE_NOISE)),
    ("unknown run", "R_s35", _edit("R_s35", kinematics="s45_f100_p30")),
    ("name", "R_s35_old", _rename("R_s35", "R_s35_old")),
    ("duplicate", "R_s35", _duplicate),
    ("interpreter", "R_s35", _edit("R_s35", python_minor="3.0")),
    ("dirty tree", "R_s35", _provenance("R_s35", dirty_at_record=True)),
    ("dirty tree", "R_s35", _provenance("R_s35", dirty_at_launch=True)),
    ("dirty tree", "R_s35", _provenance("R_s35", dirty_at_launch=None)),
    ("provenance", "R_s35", _provenance("R_s35", head_commit="3" * 40)),
    ("provenance", "R_s35", _provenance("R_s35", ancestor_of_upstream=False)),
    ("wrong deck", "R_s35", _edit("R_s35", deck_sha256=OTHER_DECK)),
    ("geometry", "R_s35", _edit("R_s35", wing_vertex_sha256="0" * 64)),
    ("overrides", "R_s35", _edit("R_s35", overrides=[PROBE_OVERRIDE])),
    ("overrides", "R_s35", _edit("R_s35", command="amr3d inputs.3d.R_s35 a=1")),
    ("image", "R_s35", _edit("R_s35", image_digest="sha256:" + "c" * 64)),
    ("IAMReX", "R_s35", _edit("R_s35", iamrex_label="0" * 40)),
    ("GPU", "R_s35", _edit("R_s35", gpu_model="NVIDIA A40")),
    ("GPU", "R3_s55", _edit("R3_s55", gpu_model="NVIDIA RTX A4000")),
    ("GPU", "R_s35", _edit("R_s35", host="a40")),
    ("workflow", "R3_s55", _orchestration("R3_s55", workflow_sha256="0" * 64)),
    ("changed code", "R_s35", _pin("R_s35", "gated_sha256", PREREG, "a" * 64)),
    ("mixed pins", "R_s35", _pin("R_s35", "dependency_sha256", DIST, "a" * 64)),
    ("mixed pins", "R3_s55", _pin("R_s35", "dependency_sha256", DIST, "a" * 64)),
]


@pytest.mark.parametrize(
    ("reason", "name", "edit"),
    REFUSALS,
    ids=[f"{reason}-{name}-{i}" for i, (reason, name, _) in enumerate(REFUSALS)],
)
def test_record_refusals(built, reason, name, edit):
    """Scenario: Record refusals -- one fixture per refusal, each refused with its reason."""
    records = _base(built)
    edit(records)
    refused = _check(records)
    assert name in refused, refused
    assert any(p.startswith(f"{reason}: ") for p in refused[name]), refused[name]


def test_a_duplicate_refuses_both_records(built):
    records = _base(built)
    _duplicate(records)
    refused = _check(records)
    assert any(p.startswith("duplicate: ") for p in refused["R_s35"])
    assert any(p.startswith("duplicate: ") for p in refused["R_s35_copy"])


def test_changed_code_against_the_current_pins(built):
    records = _base(built)
    current = _pins(records["R_s35"])
    current["dependency_sha256"][DIST] = "f" * 64
    refused = _check(records, current=current)
    assert set(refused) == set(records)
    assert all(any(p.startswith("changed code: ") for p in v) for v in refused.values())


def _entry(path, old, new, reason="a fix", pr=280):
    return {
        "path": path,
        "old_sha256": old,
        "new_sha256": new,
        "reason": reason,
        "pr": pr,
    }


def _deviations(*entries):
    return ps.format_deviations(sorted(entries, key=lambda e: e["path"]))


def _changed_dist(records, new="f" * 64):
    current = _pins(records["R_s35"])
    current["dependency_sha256"][DIST] = new
    return records["R_s35"]["dependency_sha256"][DIST], current


def test_a_changed_definition_with_a_correct_deviation_entry_is_accepted(built):
    """Scenario: Record refusals -- a changed ``settling._dist`` with a correct entry."""
    records = _base(built)
    old, current = _changed_dist(records)
    text = _deviations(_entry(DIST, old, "f" * 64))
    assert _check(records, current=current, deviations_text=text) == {}
    wrong_new = _deviations(_entry(DIST, old, "e" * 64))
    refused = _check(records, current=current, deviations_text=wrong_new)
    assert set(refused) == set(records)
    assert all(
        any(p.startswith(f"changed code: {DIST}") for p in v) for v in refused.values()
    )


@pytest.mark.parametrize(
    "fields",
    [{"reason": ""}, {"pr": None}, {"pr": 0}],
    ids=["no-reason", "no-pr", "pr-zero"],
)
def test_an_incomplete_deviation_entry_is_refused(built, fields):
    records = _base(built)
    old, current = _changed_dist(records)
    entry = {**_entry(DIST, old, "f" * 64), **fields}
    text = "[\n" + json.dumps(entry) + "\n]\n"
    refused = _check(records, current=current, deviations_text=text)
    assert set(refused) == set(records)
    assert all(
        any(
            p.startswith("changed code: ") and "(deviations.json refused: " in p
            for p in v
        )
        for v in refused.values()
    )


def test_a_broken_chain_is_refused(built):
    """The second entry's old sha256 is not the first entry's new one."""
    records = _base(built)
    old, current = _changed_dist(records)
    good = _deviations(_entry(DIST, old, "e" * 64), _entry(DIST, "e" * 64, "f" * 64))
    assert _check(records, current=current, deviations_text=good) == {}
    broken = _deviations(_entry(DIST, old, "e" * 64), _entry(DIST, "d" * 64, "f" * 64))
    refused = _check(records, current=current, deviations_text=broken)
    assert set(refused) == set(records)
    assert all(
        any(p.startswith(f"changed code: {DIST}") and "refused" not in p for p in v)
        for v in refused.values()
    )


def test_a_deviation_file_in_another_layout_is_refused(built):
    records = _base(built)
    old, current = _changed_dist(records)
    first, second = _entry(DIST, old, "e" * 64), _entry(DIST, "e" * 64, "f" * 64)
    one_line = "[" + json.dumps(first) + ", " + json.dumps(second) + "]\n"
    refused = _check(records, current=current, deviations_text=one_line)
    assert set(refused) == set(records)
    assert all(
        any("(deviations.json refused: " in p and "one entry per line" in p for p in v)
        for v in refused.values()
    )
    other = _entry(PREREG, "0" * 64, "1" * 64)
    unsorted = "[\n" + ",\n".join(json.dumps(e) for e in (first, second, other))
    refused = _check(records, current=current, deviations_text=unsorted + "\n]\n")
    assert set(refused) == set(records)
    assert all(
        any("(deviations.json refused: " in p and "sorted" in p for p in v)
        for v in refused.values()
    )


def test_mixed_pins_along_a_chain_are_accepted(built):
    """Two records whose pins differ along a correct chain are accepted together."""
    records = _base(built)
    new = records["R3_s55"]["dependency_sha256"][DIST]
    records["R_s35"]["dependency_sha256"][DIST] = "a" * 64
    text = _deviations(_entry(DIST, "a" * 64, new))
    assert _check(records, deviations_text=text) == {}
    refused = _check(records)
    assert any(p.startswith("mixed pins: ") for p in refused["R_s35"])
    assert any(p.startswith("mixed pins: ") for p in refused["R3_s55"])


def test_a_record_partway_along_a_chain(built):
    """S22: a record made after a first fix is accepted; a pin on no entry is refused."""
    records = _base(built)
    v0, v1, v2 = "a" * 64, "b" * 64, "c" * 64
    records["R_s35"]["dependency_sha256"][DIST] = v1  # recorded after the first fix
    records["P_s35"]["dependency_sha256"][DIST] = v0  # recorded before any fix
    records["R3_s55"]["dependency_sha256"][DIST] = v2  # recorded with the current code
    current = _pins(records["R3_s55"])
    text = _deviations(_entry(DIST, v0, v1), _entry(DIST, v1, v2))
    assert _check(records, current=current, deviations_text=text) == {}
    records["R_s35"]["dependency_sha256"][DIST] = "9" * 64
    refused = _check(records, current=current, deviations_text=text)
    assert any(p.startswith("changed code: ") for p in refused["R_s35"])


WORKFLOW_FILE = rep.workflow_path(_row("R3_s55"))


def test_a_workflow_file_changed_along_a_chain_is_accepted(built):
    """Record refusals, "workflow": a record that hashed an earlier workflow file is accepted
    only along a ``deviations.json`` chain for the file that ends at the committed file."""
    records = _base(built)
    committed = hashlib.sha256((REPO / WORKFLOW_FILE).read_bytes()).hexdigest()
    old, mid = "a" * 64, "b" * 64
    records["R3_s55"]["orchestration"]["workflow_sha256"] = old
    assert any(p.startswith("workflow: ") for p in _check(records)["R3_s55"])
    one = _deviations(_entry(WORKFLOW_FILE, old, committed))
    assert _check(records, deviations_text=one) == {}
    two = _deviations(
        _entry(WORKFLOW_FILE, old, mid), _entry(WORKFLOW_FILE, mid, committed)
    )
    assert _check(records, deviations_text=two) == {}
    for text in (
        _deviations(
            _entry(WORKFLOW_FILE, old, mid)
        ),  # does not reach the committed file
        # passes through the committed file but goes on: the chain must END there
        _deviations(
            _entry(WORKFLOW_FILE, old, committed), _entry(WORKFLOW_FILE, committed, mid)
        ),
        _deviations(_entry(WORKFLOW_FILE, "c" * 64, committed)),  # starts elsewhere
        _deviations(
            _entry(WORKFLOW_FILE, old, mid), _entry(WORKFLOW_FILE, "d" * 64, committed)
        ),
        _deviations(
            _entry("examples/production_settling/cluster/R_s35.yaml", old, committed)
        ),
    ):
        refused = _check(records, deviations_text=text)
        assert any(p.startswith("workflow: ") for p in refused["R3_s55"]), text


def test_the_workflow_refusal_holds_the_pins_check_s_chain_rules(built):
    """A record whose workflow hash differs from the committed file is refused when the
    chain breaks a pins-check rule: a null sha256 anywhere in it, or an entry before the
    record's that does not link to it. (A record that holds the committed hash skips the
    chain; the pins check alone covers that case.)"""
    records = _base(built)
    committed = hashlib.sha256((REPO / WORKFLOW_FILE).read_bytes()).hexdigest()
    old = "a" * 64
    records["R3_s55"]["orchestration"]["workflow_sha256"] = old
    for text in (
        _deviations(
            _entry(WORKFLOW_FILE, old, None), _entry(WORKFLOW_FILE, None, committed)
        ),
        _deviations(
            _entry(WORKFLOW_FILE, "9" * 64, "8" * 64),
            _entry(WORKFLOW_FILE, old, committed),
        ),
    ):
        refused = _check(records, deviations_text=text)
        assert any(p.startswith("workflow: ") for p in refused.get("R3_s55", [])), text


def test_a_missing_workflow_file_is_refused_whatever_the_chain(built, monkeypatch):
    """With the committed file gone, no chain accepts the record (not even one ending at null),
    and the reason says the file is missing."""
    records = _base(built)
    rec = records["R3_s55"]["orchestration"]["workflow_sha256"]
    monkeypatch.setattr(rep, "_workflow_sha256", lambda root, rel: None)
    text = _deviations(_entry(WORKFLOW_FILE, rec, None))
    refused = _check(records, deviations_text=text)
    reasons = [p for p in refused.get("R3_s55", []) if p.startswith("workflow: ")]
    assert reasons and "missing" in reasons[0], refused


def test_a_workflow_refusal_names_a_refused_deviation_file(built):
    records = _base(built)
    committed = hashlib.sha256((REPO / WORKFLOW_FILE).read_bytes()).hexdigest()
    records["R3_s55"]["orchestration"]["workflow_sha256"] = "a" * 64
    entry = _entry(WORKFLOW_FILE, "a" * 64, committed)
    one_line = "[" + json.dumps(entry) + "]\n"
    refused = _check(records, deviations_text=one_line)
    assert any(
        p.startswith("workflow: ") and "(deviations.json refused: " in p
        for p in refused["R3_s55"]
    ), refused


def _later(rec, commit):
    rec = copy.deepcopy(rec)
    rec["start_commit"] = commit
    rec["provenance"].update(start_commit=commit, head_commit=commit)
    rec["launched_at"] = "2026-12-21T00:00:00+00:00"
    return rec


def test_the_history_refusal_with_an_asymmetric_stub(built):
    """Scenario: Record refusals -- ``history``, with an ancestry stub that is not symmetric."""
    records = _base(built)
    later = "3" * 40
    records["R3_s55"] = _later(records["R3_s55"], later)
    descends = {(HEAD, HEAD), (HEAD, later), (later, later)}

    def is_ancestor(a, b):
        return (a, b) in descends

    assert _check(records, is_ancestor=is_ancestor) == {}
    # The earliest record is the first launched, not the first in the mapping.
    reordered = {"R3_s55": records["R3_s55"], **records}
    assert _check(reordered, is_ancestor=is_ancestor) == {}

    def swapped(a, b):
        return is_ancestor(b, a)

    refused = _check(records, is_ancestor=swapped)
    assert any(p.startswith("history: ") for p in refused["R3_s55"])
    assert "R_s35" not in refused


def test_no_records_refuses_nothing():
    assert (
        rep.record_problems(
            {},
            table=ps.RUN_TABLE,
            repo_root=REPO,
            current={"gated_sha256": {}, "dependency_sha256": {}},
            deviations_text="[]\n",
            python_minor="3.12",
            is_ancestor=lambda a, b: True,
        )
        == {}
    )


# ------------------------------------------------------------------ the loader


SCALE = {
    ps.ROLE_PRODUCTION: 1.0,
    ps.ROLE_REFERENCE: 1.0,
    ps.ROLE_REFERENCE_2: 1.0 + 0.003 * math.sqrt(2),
    ps.ROLE_REFERENCE_3: 1.0 + 0.004 * math.sqrt(2),
    ps.ROLE_NOISE: 1.0,
    ps.ROLE_PROBE: 1.0,
}


def _frame(scale):
    """16 beats at f* = 1; every coefficient is ``scale * sin``."""
    time = np.arange(round(ps.STUDY_BEATS / DT)) * DT
    phase = np.mod(time, 1.0)
    data = {"time": time, "phase": phase, "wingbeat": np.floor(time).astype(np.int64)}
    for c in ps.bp.COEFFICIENTS:
        data[c] = scale * np.sin(2 * np.pi * phase)
    return pd.DataFrame(data)


def _all_records(built):
    """One record per run of the table, each a copy of a record built by ``build_record``."""
    out = {}
    for row in ps.RUN_TABLE:
        if row.host == "a40":
            rec = copy.deepcopy(built["R3_s55"])
        elif row.role == ps.ROLE_PRODUCTION:
            rec = copy.deepcopy(built["P_s35"])
        else:
            rec = copy.deepcopy(built["R_s35"])
        rec.update(
            run=row.run,
            role=row.role,
            kinematics=row.kinematics,
            deck_sha256=_manifest_sha(row),
            overrides=[f"{k}={v}" for k, v in row.overrides],
        )
        if row.host == "a5000":
            rec["command"] = " ".join(
                ["docker run image amr3d", f"/workspace/{_deck_rel(row)}"]
                + rec["overrides"]
            )
        if row.c5_reference is not None and rec["c5"] is None:
            rec["c5"] = copy.deepcopy(built["R3_s55"]["c5"])
        if row.c5_reference is None:
            rec["c5"] = None
        if row.role != ps.ROLE_PRODUCTION:
            rec["field_change"] = None
        out[row.run] = rec
    return out


def _verdict(name, rows, **kwargs):
    return settling.RunVerdict(
        name, 6, True, 0.0, "CF_z", binding_beat=6, binding_target="CF_z"
    )


def _states(records, refused=None):
    return rep.run_states(
        ps.RUN_TABLE,
        records,
        _check(records) if refused is None else refused,
        repo_root=REPO,
        coefficients=lambda row, rec: _frame(SCALE[row.role]),
        f_star=lambda row: 1.0,
        evaluate=_verdict,
    )


def test_records_through_the_loader_into_the_outcome(built):
    """Field completeness end to end: built records, the loader, then 1b-ii's ``outcome``."""
    records = _all_records(built)
    assert _check(records) == {}
    states = _states(records)
    assert set(states) == {r.run for r in ps.RUN_TABLE}
    assert all(s.study.admissible for s in states.values())
    result = ps.outcome(ps.RUN_TABLE, states)
    assert (result.outcome, result.n) == (ps.SETTLED, 6)
    for row in ps.RUN_TABLE:
        expected = ps.C5_PASSED if row.c5_reference else None
        assert states[row.run].c5_status == expected


def test_the_outcome_reads_each_c5_status_from_its_record(built):
    records = _all_records(built)
    records["P_s55"]["c5"]["status"] = ps.C5_FAILED
    assert ps.outcome(ps.RUN_TABLE, _states(records)).outcome == ps.CONTROL_FAILED


def test_a_refused_record_has_no_c5_status(built):
    """A refused record that stores ``passed`` cannot pass C5."""
    records = _all_records(built)
    records["P_s55"]["provenance"]["dirty_at_record"] = True
    states = _states(records)
    state = states["P_s55"]
    assert state.c5_status is None and state.study.record is None
    assert not state.study.admissible
    assert state.study.reason.startswith("record: RecordRefused: dirty tree")
    assert ps.outcome(ps.RUN_TABLE, states).outcome == ps.CONTROL_FAILED


def test_a_missing_probe_record_fails_the_control(built):
    records = _all_records(built)
    del records["probe_P_s55"]
    states = _states(records)
    assert "probe_P_s55" not in states
    assert ps.outcome(ps.RUN_TABLE, states).outcome == ps.CONTROL_FAILED


def test_a_failed_dt_series_makes_the_run_inadmissible(built):
    records = _all_records(built)
    records["R_s35"].update(
        dt_observations=None, dt_problem="a dt is not finite (step 3)"
    )
    states = _states(records)
    reason = states["R_s35"].study.reason
    assert reason == "timing: ValueError: a dt is not finite (step 3)"
    assert ps.outcome(ps.RUN_TABLE, states).outcome == ps.INADMISSIBLE


def test_the_loader_refuses_a_mislabelled_record(built):
    """A record filed under one run but holding another is refused, not loaded."""
    records = _all_records(built)
    records["R_s35"], records["R_s45"] = records["R_s45"], records["R_s35"]
    states = _states(records)
    assert not states["R_s35"].study.admissible
    assert not states["R_s45"].study.admissible


def test_a_real_record_and_csv_are_admissible_with_the_default_coefficients(tmp_path):
    """S9: a real fixture record comes out admissible, so a loader bug cannot hide."""
    row = _row("R_s35")
    steps = _n_steps(ps.STUDY_BEATS, _f_star(row))
    run_dir = _run_dir(tmp_path / "raw", row, steps=steps)
    records = {row.run: _build(tmp_path, row.run, run_dir=run_dir)}
    coefficients = rep.raw_coefficients(
        tmp_path / "raw", repo_root=REPO, table=ps.RUN_TABLE
    )

    def states():
        return rep.run_states(
            ps.RUN_TABLE, records, {}, repo_root=REPO, coefficients=coefficients
        )

    study = states()[row.run].study
    assert study.admissible, study.reason
    assert set(states()) == {row.run}
    (run_dir / "IB_Particle_1.csv").write_bytes(b"iStep,time\n")
    study = states()[row.run].study
    assert study.reason.startswith("coefficients: ") and "sha256" in study.reason


def _record_cli(tmp_path, records):
    return _cli().main(
        [
            "record",
            "--run",
            "R_s35",
            "--run-dir",
            str(tmp_path / "run"),
            "--records-dir",
            str(records),
            "--gpu-model",
            GPU["a5000"],
            "--image-digest",
            IMAGE_DIGEST,
            "--iamrex-label",
            "0" * 40,
            "--repo-root",
            str(REPO),
        ]
    )


def test_the_record_cli_never_overwrites_a_record(tmp_path, capsys, monkeypatch):
    def no_build(**kwargs):
        raise AssertionError("built a record although one exists")

    monkeypatch.setattr(rep, "build_record", no_build)
    records = tmp_path / "records"
    records.mkdir()
    (records / "launch.json").write_text(json.dumps(_launch()), encoding="utf-8")
    (records / "R_s35.json").write_text("{}", encoding="utf-8")
    assert _record_cli(tmp_path, records) == 1
    assert "never overwritten" in capsys.readouterr().err
    assert (records / "R_s35.json").read_text(encoding="utf-8") == "{}"


def test_the_record_cli_needs_launch_json(tmp_path, capsys):
    records = tmp_path / "records"
    records.mkdir()
    assert _record_cli(tmp_path, records) == 1
    assert "launch.json" in capsys.readouterr().err
    assert list(records.iterdir()) == []


def test_the_record_cli_writes_nothing_for_a_refused_record(
    tmp_path, capsys, monkeypatch
):
    """The new record is checked with the others first; a refused one is not written."""
    records = tmp_path / "records"
    records.mkdir()
    (records / "launch.json").write_text(json.dumps(_launch()), encoding="utf-8")
    monkeypatch.setattr(rep, "build_record", lambda **kw: {"run": "R_s35"})
    monkeypatch.setattr(rep, "git_is_ancestor", lambda root, **kw: lambda a, b: True)
    assert _record_cli(tmp_path, records) == 1
    assert "missing field" in capsys.readouterr().err
    assert sorted(p.name for p in records.iterdir()) == ["launch.json"]


def test_overrides_the_command_passes_but_the_row_does_not_declare(built):
    """The command and the record agree, but the row declares no override."""
    records = _base(built)
    rec = records["R_s35"]
    rec["overrides"] = [f"max_step={ps.PROBE_STEPS}"]
    rec["command"] = f"{rec['command']} max_step={ps.PROBE_STEPS}"
    refused = _check(records)
    assert any(p.startswith("overrides: ") for p in refused["R_s35"])


def test_record_refuses_a_plotfile_without_its_header(tmp_path):
    row = _row("R_s35")
    run_dir = _run_dir(tmp_path, row, plotfiles=True)
    first = next(p for p in sorted(run_dir.iterdir()) if p.name.startswith("plt"))
    (first / "Header").unlink()
    with pytest.raises(rep.RecordRefused, match=f"{first.name} has no Header"):
        _build(tmp_path, row.run, run_dir=run_dir)


def test_a_chain_running_past_the_current_value_is_refused(built):
    """The record's chain must end exactly at the current value, not pass through it."""
    records = _base(built)
    old, current = _changed_dist(records, new="b" * 64)
    text = _deviations(_entry(DIST, old, "b" * 64), _entry(DIST, "b" * 64, "c" * 64))
    refused = _check(records, current=current, deviations_text=text)
    assert set(refused) == set(records)
    assert all(any(p.startswith("changed code: ") for p in v) for v in refused.values())


# ------------------------------------------------------------------ PR 1c review (S30-S40)

WING = ps.load_study_manifest(REPO)["wing_vertex"]
NEW_PIN = "mosquito_cfd.force_surrogate.settling:new_helper"


def _no_c5(monkeypatch):
    def c5_must_not_run(*args, **kwargs):
        raise AssertionError("C5 ran")

    monkeypatch.setattr(ps, "c5_control", c5_must_not_run)


def _non_numeric(text):
    lines = text.split("\n")
    fields = lines[2].split(",")
    fields[5] = "abc"
    lines[2] = ",".join(fields)
    return "\n".join(lines)


def _cut_short(text):
    """A line with fewer fields than the header, the file still ending in a newline."""
    lines = text.split("\n")
    lines[4] = ",".join(lines[4].split(",")[:-3])
    return "\n".join(lines)


def _nan_step(text):
    lines = text.split("\n")
    fields = lines[4].split(",")
    fields[0] = "nan"
    lines[4] = ",".join(fields)
    return "\n".join(lines)


def _empty_field(text):
    """An empty field: pandas reads it as NaN unless told otherwise (S41)."""
    lines = text.split("\n")
    fields = lines[4].split(",")
    fields[6] = ""
    lines[4] = ",".join(fields)
    return "\n".join(lines)


#: Each garbling and the reason the refusal names.
GARBLED = {
    "non-numeric": (_non_numeric, "not all numbers"),
    "cut-short": (_cut_short, "line 5 has another number of fields"),
    "no-final-newline": (lambda text: text.rstrip("\n"), "no final newline"),
    "header-only": (lambda text: text.split("\n", 1)[0] + "\n", "no row"),
    "empty-field": (_empty_field, "not all numbers"),
    "nan-step": (_nan_step, "iStep or time is not finite"),
}


@pytest.mark.parametrize("run", ["P_s55", "R_s35"])
@pytest.mark.parametrize("garble", sorted(GARBLED))
def test_record_refuses_a_garbled_run_csv_before_c5(tmp_path, monkeypatch, run, garble):
    """S34: a non-numeric field, a line cut short or no row is refused before C5."""
    _no_c5(monkeypatch)
    row = _row(run)
    run_dir = _run_dir(tmp_path, row, steps=50, plotfiles=False)
    csv = run_dir / "IB_Particle_1.csv"
    garbling, reason = GARBLED[garble]
    csv.write_bytes(garbling(csv.read_text(encoding="utf-8")).encode("utf-8"))
    with pytest.raises(rep.RecordRefused) as refused:
        _build(tmp_path, run, run_dir=run_dir)
    message = str(refused.value)
    assert run in message and "IB_Particle_1.csv" in message and reason in message
    assert str(tmp_path) not in message


def test_a_nan_force_is_a_number(tmp_path):
    """S34: a diverged run's ``nan`` is data, not a garbled file."""
    row = _row("R_s35")
    run_dir = _run_dir(tmp_path, row)
    csv = run_dir / "IB_Particle_1.csv"
    lines = csv.read_text(encoding="utf-8").split("\n")
    fields = lines[3].split(",")
    fields[5] = "nan"
    lines[3] = ",".join(fields)
    csv.write_text("\n".join(lines), encoding="utf-8")
    rec = _build(tmp_path, row.run, run_dir=run_dir)
    assert rec["force_csv_sha256"] == _sha(csv)


def test_the_record_hashes_the_deck_copy_the_command_names(tmp_path):
    """S30: the deck in the run directory, not the tree's, is hashed."""
    row = _row("R_s35")
    run_dir = _run_dir(tmp_path, row)
    deck = run_dir / f"inputs.3d.{row.run}"
    assert _build(tmp_path / "a", row.run, run_dir=run_dir)["deck_sha256"] == _sha(deck)
    deck.write_bytes(deck.read_bytes() + b"# a stale copy\n")
    rec = _build(tmp_path / "b", row.run, run_dir=run_dir)
    assert rec["deck_sha256"] == _sha(deck) != _manifest_sha(row)
    refused = _check({row.run: rec})
    assert any(p.startswith("wrong deck: ") for p in refused[row.run])


def test_record_refuses_a_run_directory_without_its_deck(tmp_path, monkeypatch):
    _no_c5(monkeypatch)
    row = _row("R_s55")
    run_dir = _run_dir(tmp_path, row, steps=50, plotfiles=False)
    (run_dir / f"inputs.3d.{row.run}").unlink()
    with pytest.raises(rep.RecordRefused, match=rf"inputs\.3d\.{row.run}"):
        _build(tmp_path, row.run, run_dir=run_dir)


@pytest.mark.parametrize(
    "value", [..., None, "", "0" * 63], ids=["absent", "null", "empty", "short"]
)
def test_record_refuses_cluster_metadata_without_the_deck_sha256(tmp_path, value):
    """S41: ``run_one_config`` writes null when the deck path did not exist."""
    row = _row("R3_s55")
    metadata = _cluster_metadata(row)
    if value is ...:
        del metadata["deck_sha256"]
    else:
        metadata["deck_sha256"] = value
    run_dir = _run_dir(tmp_path, row, metadata=metadata)
    with pytest.raises(rep.RecordRefused, match="deck_sha256"):
        _build(tmp_path, row.run, run_dir=run_dir)


def test_record_refuses_a_cluster_run_without_run_metadata(tmp_path):
    row = _row("R3_s55")
    run_dir = _run_dir(tmp_path, row)  # command.txt, as on gh-04
    with pytest.raises(rep.RecordRefused, match="run_metadata.json"):
        _build(tmp_path, row.run, run_dir=run_dir)


def test_the_record_hashes_the_run_directory_wing_vertex(tmp_path, built):
    """S33: the geometry the solver read is hashed and checked against the manifest."""
    assert built["P_s35"]["wing_vertex_sha256"] == WING["sha256"]
    row = _row("R_s35")
    run_dir = _run_dir(tmp_path, row)
    wing = run_dir / "wing.vertex"
    wing.write_bytes(wing.read_bytes() + b"0 0 0\n")
    rec = _build(tmp_path, row.run, run_dir=run_dir)
    assert rec["wing_vertex_sha256"] == _sha(wing)
    refused = _check({row.run: rec})
    assert any(p.startswith("geometry: ") for p in refused[row.run])


def test_record_refuses_a_run_directory_without_wing_vertex(tmp_path, monkeypatch):
    _no_c5(monkeypatch)
    row = _row("R_s55")
    run_dir = _run_dir(tmp_path, row, steps=50, plotfiles=False)
    (run_dir / "wing.vertex").unlink()
    with pytest.raises(rep.RecordRefused, match=r"wing\.vertex"):
        _build(tmp_path, row.run, run_dir=run_dir)


def test_the_imported_package_must_be_the_checkouts(tmp_path, monkeypatch):
    """S35: pins, C5 and the dt summary come from the checkout whose files are hashed."""
    assert rep.imported_checkout_problem(REPO) is None
    problem = rep.imported_checkout_problem(tmp_path)
    assert "mosquito_cfd" in problem and "src" in problem and "uv run" in problem
    with pytest.raises(ValueError, match="mosquito_cfd"):
        rep.current_pins(tmp_path)
    _no_c5(monkeypatch)
    row = _row("R_s55")
    run_dir = _run_dir(tmp_path / "runs", row, steps=50, plotfiles=False)
    with pytest.raises(rep.RecordRefused, match="mosquito_cfd"):
        rep.build_record(
            run=row.run,
            run_dir=run_dir,
            launch=_launch(),
            repo_root=tmp_path,
            gpu_model=GPU["a5000"],
            image_digest=IMAGE_DIGEST,
            iamrex_label=bpr.build_args_iamrex(REPO),
            reference_csv=tmp_path / "missing.csv",
            runner=FakeGit(),
        )


def test_run_log_is_read_once_and_parsed_from_the_hashed_bytes(tmp_path, monkeypatch):
    """S36: the dt series comes from the bytes whose sha256 the record stores."""
    row = _row("R_s35")
    run_dir = _run_dir(tmp_path, row)
    log = run_dir / "run.log"
    before = _sha(log)
    seen = {}
    real = rep.read_dt_series_from_run_log

    def spy(path):
        seen["path"], seen["sha"] = Path(path), _sha(path)
        log.write_bytes(log.read_bytes() + b"STEP = 999 TIME = 1.0 DT = 0.5\n")
        return real(path)

    monkeypatch.setattr(rep, "read_dt_series_from_run_log", spy)
    rec = _build(tmp_path, row.run, run_dir=run_dir)
    assert seen["path"] != log and seen["path"].name == "run.log"
    assert seen["sha"] == rec["run_log_sha256"] == before
    assert rec["dt_steps"] == 200


def _c5(run, **fields):
    def edit(records):
        records[run]["c5"].update(fields)

    return edit


def _not_a_record(records):
    records["R_s45"] = 5


MALFORMED = [
    _pin("R_s35", "dependency_sha256", DIST, 123),
    _pin("R_s35", "gated_sha256", PREREG, "not a sha256"),
    _edit("R_s35", plotfile_header_sha256={"plt00000": 5}),
    _edit("R_s35", command=["amr3d", 5]),
    _edit("R_s35", overrides=[5]),
    _edit("R_s35", wing_vertex_sha256=None),
    _drop("R3_s55", "reference_sha256", "c5"),
    _c5("R3_s55", max_tolerance_fraction=2.0),
    _c5("R3_s55", status=ps.C5_FAILED),
    _not_a_record,
]


@pytest.mark.parametrize("edit", MALFORMED, ids=range(len(MALFORMED)))
def test_a_malformed_record_is_refused_not_raised(built, edit):
    """S37, S38: a value of the wrong kind is a missing field, not a traceback."""
    records = _base(built)
    edit(records)
    refused = _check(records)
    assert len(refused) == 1, refused
    ((name, reasons),) = refused.items()
    assert any(p.startswith("missing field: ") for p in reasons), reasons


def test_geometry_is_a_record_refusal(built):
    records = _base(built)
    records["R_s35"]["wing_vertex_sha256"] = "0" * 64
    refused = _check(records)
    assert set(refused) == {"R_s35"}
    assert any(p.startswith("geometry: ") for p in refused["R_s35"])


def test_the_c5_block_names_its_reference(tmp_path):
    """S38: the record holds the reference CSV's sha256."""
    rec = _build(tmp_path, "R3_s55")
    assert rec["c5"]["reference_sha256"] == _sha(tmp_path / "R3_s55_reference.csv")


@pytest.mark.parametrize(
    ("change", "match"),
    [
        ({"launch": {"launched_at": "2026-12-19T00:00:00+00:00"}}, "start_commit"),
        ({"metadata": []}, "run_metadata.json"),
        ({"metadata": {"command": "amr3d inputs.3d.R3_s55"}}, "list of strings"),
    ],
    ids=["launch-without-start-commit", "metadata-list", "metadata-command-string"],
)
def test_bad_launch_or_metadata_is_refused(tmp_path, change, match):
    """S37: refused, naming the problem, instead of a traceback."""
    row = _row("R3_s55")
    metadata = change.get("metadata")
    if metadata is not None and isinstance(metadata, dict):
        metadata = {**_cluster_metadata(row), **metadata}
    run_dir = _run_dir(
        tmp_path,
        row,
        metadata=_cluster_metadata(row) if metadata is None else metadata,
    )
    kw = {"launch": change["launch"]} if "launch" in change else {}
    with pytest.raises(rep.RecordRefused, match=match):
        _build(tmp_path, row.run, run_dir=run_dir, **kw)


@pytest.mark.parametrize(
    ("tuple_name", "key"),
    [
        ("PINNED_FUNCTIONS", "mosquito_cfd.force_surrogate.settling:gone"),
        ("PINNED_CLASSES", "mosquito_cfd.force_surrogate.settling:Gone"),
        ("PINNED_CONSTANTS", "mosquito_cfd.force_surrogate.settling:GONE"),
    ],
)
def test_a_renamed_pinned_definition_is_named_not_raised(
    monkeypatch, capsys, tuple_name, key
):
    """S37: after the freeze a rename is the likeliest drift; ``pins`` names it."""
    monkeypatch.setattr(ps, tuple_name, (*getattr(ps, tuple_name), key))
    with pytest.raises(ValueError, match=key.rsplit(":", 1)[1]):
        rep.dependency_hashes()
    assert _cli().main(["pins", "--repo-root", str(REPO)]) == 1
    assert key.rsplit(":", 1)[1] in capsys.readouterr().err


def test_the_loader_keeps_the_reasons_of_a_record_without_a_run(built):
    """S39: a record whose ``run`` is unreadable is refused under its file name."""
    records = _all_records(built)
    records["R_s35"]["run"] = None
    states = _states(records)
    state = states["R_s35"]
    assert not state.study.admissible
    assert "missing field" in state.study.reason


def test_a_newly_pinned_definition_needs_a_null_old_entry(built):
    """S31: a definition pinned after the freeze is accepted with ``old_sha256`` null."""
    records = _base(built)
    current = copy.deepcopy(_code_pins())
    current["dependency_sha256"][NEW_PIN] = "f" * 64
    refused = _check(records, current=current)
    assert set(refused) == set(records)
    assert all(any(NEW_PIN in p for p in v) for v in refused.values())
    text = _deviations(_entry(NEW_PIN, None, "f" * 64))
    assert _check(records, current=current, deviations_text=text) == {}


def test_a_definition_no_longer_pinned_needs_a_null_new_entry(built):
    records = _base(built)
    current = copy.deepcopy(_code_pins())
    old = current["dependency_sha256"].pop(DIST)
    assert set(_check(records, current=current)) == set(records)
    text = _deviations(_entry(DIST, old, None))
    assert _check(records, current=current, deviations_text=text) == {}


def test_an_entry_with_both_sha256s_null_is_refused(built):
    records = _base(built)
    current = copy.deepcopy(_code_pins())
    current["dependency_sha256"][NEW_PIN] = "f" * 64
    text = _deviations(_entry(NEW_PIN, None, "f" * 64), _entry(DIST, None, None))
    refused = _check(records, current=current, deviations_text=text)
    assert set(refused) == set(records)
    assert all(
        any("(deviations.json refused: " in p and "both null" in p for p in v)
        for v in refused.values()
    )


def test_a_c5_comparison_that_cannot_run_is_refused(tmp_path):
    """S41: an extra row before step 0 makes ``compare_force_csv`` raise ValueError."""
    row = _row("R_s55")
    run_dir = _run_dir(tmp_path, row, plotfiles=False)
    csv = run_dir / "IB_Particle_1.csv"
    header, first, rest = csv.read_text(encoding="utf-8").split("\n", 2)
    extra = ",".join(["-1", repr(-DT), *first.split(",")[2:]])
    csv.write_text("\n".join([header, extra, first, rest]), encoding="utf-8")
    with pytest.raises(rep.RecordRefused, match="C5 could not compare"):
        _build(tmp_path, row.run, run_dir=run_dir)


def test_record_refuses_a5000_metadata_naming_another_deck(tmp_path):
    """S41: on a5000 the deck copy is hashed, and metadata naming another deck is refused."""
    row = _row("R_s35")
    command = ["amr3d", f"/workspace/{_deck_rel(row)}"]
    run_dir = _run_dir(
        tmp_path, row, metadata={"command": command, "deck_sha256": "0" * 64}
    )
    with pytest.raises(rep.RecordRefused, match="another deck"):
        _build(tmp_path, row.run, run_dir=run_dir)
