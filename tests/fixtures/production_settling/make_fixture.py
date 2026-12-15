"""Committed generator of the production-box settling study's report fixture (task 6.1).

OpenSpec change ``add-production-box-settling`` (advances #204, #192), scenario "Report
regenerates and matches hand-computed values". It writes, in this folder:

- ``records/<run>.json``: one record per run of the run table, each built by
  ``production_settling_report.build_record`` from a synthetic run directory, then given the
  pins of ``examples/production_settling/pins.json`` (the freeze's anchor), so that a later
  ``deviations.json`` chain accepts them as it would accept a real record;
- ``production_coefficients.parquet``: the coefficient table, every run but the probe;
- ``production_report.json``: the report built from the two, with f* = ``F_STAR`` for every run.

Regenerate with ``uv run python tests/fixtures/production_settling/make_fixture.py`` and review
the diff. Text files are written with LF; the parquet is compared as parsed data.

**The waveform.** Every coefficient of every run is ``a_c (1 + g(b)) w(k) + o a_c``: ``a_c`` the
coefficient's amplitude, ``w`` a periodic piecewise parabola with peak exactly 1 at sample 50 of
the beat's 200 (``w = k (100 - k) / 2500``, negated on the second half), ``o`` the run's offset
for that coefficient and ``g(b) = DRIFT 0.5^b`` a drift shared by every run of one kinematics in
one coefficient (``b`` the 0-based beat). Only ``+ - * /`` are used, so the values are the same
on every platform. Two runs of one kinematics differ by a constant ``(o1 - o2) a_c``, so the
distance of one against the other is ``(o1 - o2) / (1 + g + o2)`` (the reference's peak): with
the reference's ``o`` and ``g`` zero, exactly the offset difference. 200 rows per beat need
f* = 10 (S42); at 100 the parabola's jitter floor would exceed ``MAX_NOISE``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks import production_settling as ps
from mosquito_cfd.benchmarks import production_settling_report as rep

FIXTURE = Path(__file__).resolve().parent
REPO = FIXTURE.parents[2]

F_STAR = 10.0
ROWS_PER_BEAT = 200
DT = 5e-4
HEAD = "2" * 40
IMAGE_DIGEST = ps.STUDY_IMAGE.split("@", 1)[1]
GPU = {"a5000": "NVIDIA RTX A5000", "a40": "NVIDIA A40"}
LAUNCHED_AT = "2026-12-19T00:00:00+00:00"
RECORDED_AT = "2026-12-20T00:00:00+00:00"
WORKFLOW_NAME = "production-settling-r3-s55-abcde"
FORCES = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
COEFFICIENTS = ps.bp.COEFFICIENTS

AMPLITUDE = {
    "CF_x": 1.0,
    "CF_y": 0.5,
    "CF_z": 2.0,
    "CF_mx": 1.0,
    "CF_my": 0.5,
    "CF_mz": 1.0,
}
DRIFT = 0.25


def _same(value: float) -> dict[str, float]:
    return dict.fromkeys(COEFFICIENTS, value)


#: Offsets (fractions of the amplitude) per run. ``R_*`` are 0. For s55, the kinematics with
#: the reference_3 run: d1 = R2's offset and d2 = R3's minus R2's give, per coefficient,
#: CF_x 0.003/0.001 (K 1.5, measured), CF_y 0.01/0.001 (rho 10, K floored to K_MIN) and CF_z
#: 0.001/0.0012 (not_monotone). C3 is P_s55 plus 0.0001.
OFFSETS: dict[str, dict[str, float]] = {
    "P_s35": _same(0.003),
    "P_s45": _same(0.001),
    "P_s55": {
        "CF_x": 0.005,
        "CF_y": 0.002,
        "CF_z": 0.004,
        "CF_mx": 0.002,
        "CF_my": 0.002,
        "CF_mz": 0.002,
    },
    "R2_s35": _same(0.002),
    "R2_s45": _same(0.004),
    "R2_s55": {
        "CF_x": 0.003,
        "CF_y": 0.01,
        "CF_z": 0.001,
        "CF_mx": 0.003,
        "CF_my": 0.003,
        "CF_mz": 0.003,
    },
    "R3_s55": {
        "CF_x": 0.004,
        "CF_y": 0.011,
        "CF_z": 0.0022,
        "CF_mx": 0.004,
        "CF_my": 0.004,
        "CF_mz": 0.004,
    },
}
OFFSETS["C3_s55"] = {c: v + 0.0001 for c, v in OFFSETS["P_s55"].items()}
#: The drifting coefficient of each kinematics (every run of it drifts the same way).
DRIFTING = {"s35_f085_p30": "CF_mz", "s55_f115_p30": "CF_my"}


def waveform(k: np.ndarray) -> np.ndarray:
    """The periodic parabola ``w``: 0 at samples 0 and 100, +1 at 50, -1 at 150."""
    k = np.asarray(k, dtype=np.int64)
    first = k * (100 - k) / 2500.0
    second = -((k - 100) * (200 - k)) / 2500.0
    return np.where(k < 100, first, second)


def run_frame(row: ps.RunRow) -> pd.DataFrame:
    """The coefficient rows of one run: 16 beats of 200 rows, ``run`` and the table columns."""
    n = np.arange(ps.STUDY_BEATS * ROWS_PER_BEAT, dtype=np.int64)
    k, beat = n % ROWS_PER_BEAT, n // ROWS_PER_BEAT
    frame = pd.DataFrame(
        {
            "run": row.run,
            "time": n * DT,
            "phase": k / ROWS_PER_BEAT,
            "wingbeat": beat,
        }
    )
    w = waveform(k)
    offsets = OFFSETS.get(row.run, {})
    for c in COEFFICIENTS:
        amplitude = AMPLITUDE[c]
        drift = (
            DRIFT * np.ldexp(1.0, -beat) if DRIFTING.get(row.kinematics) == c else 0.0
        )
        frame[c] = amplitude * (1.0 + drift) * w + offsets.get(c, 0.0) * amplitude
    return frame[list(rep.TABLE_COLUMNS)]


def coefficient_table(table=ps.RUN_TABLE) -> pd.DataFrame:
    """Every run of ``table`` but the probe."""
    return pd.concat(
        [run_frame(r) for r in table if r.role != ps.ROLE_PROBE], ignore_index=True
    )


def f_star(row: ps.RunRow) -> float:
    """The fixture's f* for every run (S42)."""
    return F_STAR


# ------------------------------------------------------------------ records


class FakeGit:
    """``subprocess.run`` for the git calls of ``build_record``'s provenance."""

    def __call__(self, argv, **kwargs):
        args = list(argv[1:])
        out, code = b"", 0
        if args[:2] == ["rev-parse", "HEAD"]:
            out = (HEAD + "\n").encode()
        elif args[:1] in (["rev-parse"], ["merge-base"], ["status"]) or args[:2] == [
            "ls-files",
            "-v",
        ]:
            pass
        elif args[:1] == ["show"]:
            path = REPO / args[1].split(":", 1)[1]
            out, code = (path.read_bytes(), 0) if path.exists() else (b"", 128)
        else:
            raise AssertionError(f"unexpected git call {args}")
        return subprocess.CompletedProcess(argv, code, out, b"")


def row_of(run: str) -> ps.RunRow:
    return next(r for r in ps.RUN_TABLE if r.run == run)


def real_f_star(row: ps.RunRow) -> float:
    return ps.read_f_star((REPO / row.base_deck).read_text(encoding="utf-8"))


def n_steps(beats: int, fs: float) -> int:
    return math.ceil(round(beats / fs / DT, 9))


def sha256(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def forces(steps: np.ndarray, fs: float) -> pd.DataFrame:
    """``iStep``, ``time``, the wing position and ``Fx..Mz`` (values near 2).

    Built with ``+ - * /`` only (``waveform``), so the CSV bytes, and the record's sha256 of
    them, are the same on every platform. The report reads the coefficient table, not these.
    """
    time = steps * DT
    data = {"iStep": steps, "time": time, "X": 4.0, "Y": 2.0, "Z": 4.0}
    for i, c in enumerate(FORCES):
        data[c] = 2.0 + 0.5 * waveform((steps + 7 * i) % ROWS_PER_BEAT)
    return pd.DataFrame(data)


def reference_csv(path: Path, fs: float) -> Path:
    """A pilot-like 4-beat CSV: a repeated t = 0 placeholder and a large clamped final row."""
    frame = forces(np.arange(n_steps(ps.C5_BEATS, fs)), fs)
    frame.loc[frame.index[-1], list(FORCES)] = 1e6
    placeholder = frame.iloc[[0]].copy()
    placeholder[list(FORCES)] = 0.0
    pd.concat([placeholder, frame]).to_csv(path, index=False, lineterminator="\n")
    return path


def deck_rel(row: ps.RunRow) -> str:
    return f"{ps.STUDY_DIR}/{ps.deck_path(row, ps.RUN_TABLE)}"


def write_run_log(path: Path, dts) -> None:
    """A ``run.log``: one ``STEP`` line per dt (TIME printed as the solver does), then wall time."""
    lines, time = [], 0.0
    for i, dt in enumerate(dts, start=1):
        time += dt
        lines.append(f"STEP = {i} TIME = {time!r} DT = {dt!r}")
        if i == 1:
            lines.append("max(abs(u/v/w))  = 10.5  1.25  3.0")
    lines.append("Run time = 123.5")
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def plotfile_steps(row: ps.RunRow) -> list[int]:
    fs = real_f_star(row)
    return [
        math.ceil(round(m / (row.frames * fs) / DT, 9))
        for m in range(ps.STUDY_BEATS * row.frames + 1)
    ]


def cluster_metadata(row: ps.RunRow) -> dict:
    return {
        "command": [
            "mpirun",
            "--allow-run-as-root",
            "-np",
            "1",
            "amr3d.ex",
            f"/workspace/{ps.deck_path(row, ps.RUN_TABLE)}",
        ],
        "deck_sha256": sha256(REPO / deck_rel(row)),
        "orchestration": {
            "workflow_uid": "uid-1",
            "pod": "pod-1",
            "node": "node36",
            "retry": "0",
        },
    }


def run_dir(base: Path, row: ps.RunRow, *, steps: int | None = None, dts=None) -> Path:
    """A run directory: deck copy, ``wing.vertex``, force CSV, ``run.log``, command, plotfiles."""
    out = base / row.run
    out.mkdir(parents=True)
    deck = REPO / deck_rel(row)
    (out / deck.name).write_bytes(deck.read_bytes())
    wing = ps.load_study_manifest(REPO)["wing_vertex"]["path"]
    (out / "wing.vertex").write_bytes((REPO / wing).read_bytes())
    fs = real_f_star(row)
    if steps is None:
        steps = n_steps(ps.STUDY_BEATS, fs) if row.c5_reference else 200
    forces(np.arange(steps), fs).to_csv(
        out / "IB_Particle_1.csv", index=False, lineterminator="\n"
    )
    write_run_log(out / "run.log", [DT] * steps if dts is None else dts)
    if row.host in rep.CLUSTER_HOSTS:
        (out / "run_metadata.json").write_bytes(
            json.dumps(cluster_metadata(row)).encode("utf-8")
        )
    else:
        tokens = " ".join(f"{k}={v}" for k, v in row.overrides)
        text = f"docker run image amr3d /workspace/{deck_rel(row)} {tokens}".strip()
        (out / "command.txt").write_bytes((text + "\n").encode("utf-8"))
    if row.role == ps.ROLE_PRODUCTION:
        for step in plotfile_steps(row):
            plt = out / f"plt{step:05d}"
            plt.mkdir()
            (plt / "Header").write_bytes(f"header {step}\n".encode())
    return out


def field_reader(path, **kwargs) -> dict:
    """A plotfile reader: velocity 1 everywhere, so every field change is 0."""
    v = np.ones((2, 2, 2))
    return {"u": v, "v": v, "w": v}


def launch_state() -> dict:
    return {
        "start_commit": HEAD,
        "git_status_porcelain": "",
        "launched_at": LAUNCHED_AT,
    }


def build(base: Path, run: str, *, directory: Path | None = None, **kw) -> dict:
    """``build_record`` of ``run`` from a synthetic run directory under ``base``."""
    row = row_of(run)
    directory = run_dir(base, row, **kw) if directory is None else directory
    reference = sha = None
    if row.c5_reference is not None:
        reference = reference_csv(base / f"{row.run}_reference.csv", real_f_star(row))
        sha = sha256(reference)
    return rep.build_record(
        run=run,
        run_dir=directory,
        launch=launch_state(),
        repo_root=REPO,
        gpu_model=GPU[row.host],
        image_digest=IMAGE_DIGEST,
        iamrex_label=bpr.build_args_iamrex(REPO),
        reference_csv=reference,
        reference_sha256=sha,
        workflow_name=WORKFLOW_NAME if row.host in rep.CLUSTER_HOSTS else None,
        field_reader=field_reader,
        runner=FakeGit(),
        recorded_at=RECORDED_AT,
    )


def anchored(record: Mapping) -> dict:
    """``record`` with the pins and Python minor of ``pins.json`` (the freeze's anchor)."""
    pins = json.loads((REPO / ps.STUDY_DIR / rep.PINS).read_text(encoding="utf-8"))
    out = copy.deepcopy(dict(record))
    for field in rep.PIN_FIELDS:
        out[field] = dict(pins[field])
    out["python_minor"] = pins["python_minor"]
    return out


def records() -> dict[str, dict]:
    """One anchored record per run of the run table."""
    with tempfile.TemporaryDirectory() as tmp:
        return {r.run: anchored(build(Path(tmp), r.run)) for r in ps.RUN_TABLE}


def build_fixture_report(table: pd.DataFrame, recs: Mapping[str, Mapping]) -> dict:
    """The report of the fixture: f* = ``F_STAR``, git ancestry stubbed (every commit is one)."""
    return rep.build_report(
        table,
        recs,
        repo_root=REPO,
        is_ancestor=lambda a, b: True,
        f_star=f_star,
    )


def write_fixture(out: Path = FIXTURE) -> None:
    """Write the records, the coefficient table and the report into ``out``."""
    recs = records()
    folder = out / rep.RECORDS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.json"):
        old.unlink()
    for run, rec in recs.items():
        rep.write_json(folder / f"{run}.json", rec)
    table = coefficient_table()
    table.to_parquet(out / rep.COEFFICIENTS_FILE, index=False)
    rep.write_json(out / rep.REPORT_FILE, build_fixture_report(table, recs))


if __name__ == "__main__":
    write_fixture(Path(sys.argv[1]) if len(sys.argv) > 1 else FIXTURE)
