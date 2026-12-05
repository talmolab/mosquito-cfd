"""Synthetic boundary-pilot fixture: a coefficient table, run records and the expected report.

The committed fixture lives in ``tests/fixtures/boundary_pilot/``:

- ``fixture_runs.json``: per-run waveform parameters. The table itself is built from it at test
  time, because a table with the real time step (about 170k rows) is several MB of parquet;
- ``records/*.json``: one record per run (written by :func:`write_fixture`);
- ``pilot_report.json``: the report regenerated from the two (written by :func:`write_fixture`).

Regenerate with ``uv run python tests/_boundary_pilot_fixture.py`` and review the diff.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.benchmarks import boundary_pilot as bp

REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "tests" / "fixtures" / "boundary_pilot"
START = "1" * 40
FAKE_SHA = {"gated": "a" * 64, "dependency": "b" * 64}
IAMREX = "f93dc794ed9d8b8ae58b3f5719f485ca7d79c8da"
IMAGE = "sha256:" + "c" * 64
PROBE_TOKENS = ("max_step=400",)


def load_spec() -> dict:
    return json.loads((FIXTURE / "fixture_runs.json").read_text(encoding="utf-8"))


def coefficient_frame(run: str, spec: dict) -> pd.DataFrame:
    """The synthetic coefficient rows of one run (the real time step, 4 beats + clamped row)."""
    k = run.rsplit("_", 1)[1]
    f_star = {"s55": 1.15, "val": 1.0}[k]
    n = math.ceil(round(bp.N_BEATS / f_star / bp.DT, 9))
    time = np.arange(n) * bp.DT
    cycles = time * f_star
    phase = np.mod(cycles, 1.0)
    frame = pd.DataFrame(
        {
            "run": run,
            "time": time,
            "phase": phase,
            "wingbeat": np.floor(cycles).astype(np.int64),
        }
    )
    params = spec["runs"][run]
    for j, c in enumerate(bp.COEFFICIENTS):
        amplitude = spec["amplitude"][c]
        frame[c] = (
            amplitude * np.sin(2 * np.pi * phase + j)
            + params.get("offset", {}).get(c, 0.0) * amplitude
            + params.get("beat_offset", {}).get(c, 0.0) * amplitude * frame["wingbeat"]
        )
    return frame


def table(spec: dict | None = None) -> pd.DataFrame:
    spec = load_spec() if spec is None else spec
    return pd.concat(
        [coefficient_frame(run, spec) for run in spec["runs"]], ignore_index=True
    )


def _deck(run: str) -> dict:
    manifest = bp.load_manifest(REPO)
    return next(e for e in manifest["decks"] if e["run"] == run)


def record(run: str, kind: str, spec: dict | None = None, **changes) -> dict:
    """A clean, consistent synthetic record of ``run``."""
    spec = load_spec() if spec is None else spec
    deck_run = run if kind != "confirm" else "R_" + run.rsplit("_", 1)[1]
    entry = _deck(deck_run)
    a40 = kind == "c4_probe" or entry["host_class"] == "a40"
    params = spec["runs"].get(run, {})
    rec = {
        "schema_version": 1,
        "run": run,
        "box": entry["box"],
        "kinematics": entry["kinematics"],
        "kind": kind,
        "overrides": list(PROBE_TOKENS) if kind in ("probe", "c4_probe") else [],
        "confirms": None,
        "deck_sha256": entry["sha256"],
        "image_digest": IMAGE,
        "iamrex_label": IAMREX,
        "command": command(entry["path"], kind),
        "gpu_model": "NVIDIA A40" if a40 else "NVIDIA RTX A5000",
        "host": "cluster" if a40 else "gh-04",
        "wall_time_s": 1000.0,
        "steps": entry["max_step"],
        "seconds_per_step": 1000.0 / entry["max_step"],
        "dt_min": params.get("dt_min", 0.0005),
        "dt_min_interior": params.get("dt_min_interior", 0.0005),
        "u_abs_max": 12.5,
        "force_csv_sha256": {"probe": "a" * 64, "c4_probe": "b" * 64}.get(
            kind, params.get("csv_sha256", "d" * 64)
        ),
        "run_log_sha256": "e" * 64,
        "start_commit": START,
        "launched_at": "2026-12-09T00:00:00+00:00",
        "recorded_at": "2026-12-10T00:00:00+00:00",
        "provenance": {
            "start_commit": START,
            "head_commit": START,
            "upstream_ref": "origin/main",
            "upstream_found": True,
            "ancestor_of_upstream": True,
            "dirty_at_launch": False,
            "dirty_at_record": False,
        },
        "gated_sha256": {rel: FAKE_SHA["gated"] for rel in bp.GATED_FILES},
        "dependency_sha256": {
            key: FAKE_SHA["dependency"]
            for key in (*bp.PINNED_FUNCTIONS, *bp.PINNED_CLASSES, *bp.PINNED_CONSTANTS)
        },
        "python_minor": "3.11",
        "orchestration": {},
        "controls": params.get("controls", {}),
        "vv_peaks": params.get("vv_peaks"),
    }
    rec.update(changes)
    return rec


def records(spec: dict | None = None) -> dict[str, dict]:
    spec = load_spec() if spec is None else spec
    out = {}
    for run, params in spec["runs"].items():
        kind = params.get("kind", "full")
        out[run] = record(run, kind, spec)
    out["probe_CUR_WALL_s55"] = record("CUR_WALL_s55", "probe", spec)
    c4 = json.loads(json.dumps(spec["c4_controls"]))
    c4["C4"]["reference_csv_sha256"] = out["probe_CUR_WALL_s55"]["force_csv_sha256"]
    out["c4_probe_CUR_WALL_s55"] = record("CUR_WALL_s55", "c4_probe", spec, controls=c4)
    return out


def command(deck_path: str, kind: str) -> list[str]:
    """The run's container command: the deck, then any solver overrides."""
    tokens = list(PROBE_TOKENS) if kind in ("probe", "c4_probe") else []
    return ["docker", "run", IMAGE, "amr3d", f"/workspace/{deck_path}", *tokens]


def fallback_case(spec: dict | None = None):
    """The fixture moved onto the fallback (R′) decks: ``(manifest, records, table)``.

    Every box that has a fallback deck is recorded under its ``<box>_FB_<k>`` run id with
    that deck; the waveforms are unchanged.
    """
    spec = load_spec() if spec is None else spec
    files = bp.build_pilot_files(REPO, fallback=True)
    manifest = json.loads(files["pilot_manifest.json"])
    recs = records(spec)
    tab = table(spec)
    for name, rec in list(recs.items()):
        if rec["kind"] not in ("full", "control", "confirm"):
            continue
        fb = next(
            (
                e
                for e in manifest["fallback_decks"]
                if e["box"] == rec["box"] and e["kinematics"] == rec["kinematics"]
            ),
            None,
        )
        if fb is None:
            continue
        del recs[name]
        recs[fb["run"]] = {
            **rec,
            "run": fb["run"],
            "deck_sha256": fb["sha256"],
            "command": command(fb["path"], rec["kind"]),
        }
        tab.loc[tab["run"] == rec["run"], "run"] = fb["run"]
    return manifest, recs, tab


def write_fixture() -> None:
    from mosquito_cfd.benchmarks import boundary_pilot_report as rep

    spec = load_spec()
    recs = records(spec)
    folder = FIXTURE / "records"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.json"):
        old.unlink()
    for name, rec in recs.items():
        rep.write_json(folder / f"{name}.json", rec)
    report = rep.build_report(
        table(spec), recs, repo_root=REPO, is_ancestor=lambda a, b: True
    )
    rep.write_json(FIXTURE / "pilot_report.json", report)


if __name__ == "__main__":
    write_fixture()
    sys.exit(0)
