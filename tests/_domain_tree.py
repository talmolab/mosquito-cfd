"""A synthetic repository-shaped tree for the domain-study record tests (#204).

One configuration ``cfg`` (f* = 1, dt = 5e-4) in a git repo whose HEAD is also ``origin/main``:
the corpus (2 beats), #192's coarse 8-beat reference (C5), the study manifest with a current and
a large 12-beat run, a C1 control and a probe, and run directories outside the repo holding a
CSV, a log, the deck, ``launch.json``, ``hardware.json``, plotfiles and checkpoints.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.force_surrogate.dataset import IB_PARTICLE_COLUMNS
from mosquito_cfd.force_surrogate.settling import GATED_FILES
from mosquito_cfd.force_surrogate.settling_domain import (
    STUDY_DIR,
    STUDY_GATED_FILES,
    expected_outputs,
)

DT = 5e-4
IMAGE = "ghcr.io/talmolab/mosquito-cfd@sha256:" + "a" * 64
FORCES = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
LONG_STEPS = 24000  # 12 beats at f* = 1
REF_8_STEPS = 16000  # #192's 8 beats
CORPUS_STEPS = 4000  # the 2-beat corpus


def forces(steps: np.ndarray, *, scale: float = 1.0) -> dict[str, np.ndarray]:
    t = steps * DT
    return {
        "Fx": scale * (-700.0 * np.sin(2 * np.pi * t) - 3.0),
        "Fy": scale * 312.0 * np.cos(2 * np.pi * t),
        "Fz": scale * (1234.5 * np.cos(2 * np.pi * t) + 0.25),
        "Mx": scale * 88.0 * np.sin(4 * np.pi * t),
        "My": scale * -50.0 * np.cos(2 * np.pi * t),
        "Mz": scale * 3.0e4 * np.sin(2 * np.pi * t + 0.3),
    }


def write_csv(path: Path, n_steps: int, *, scale: float = 1.0) -> None:
    steps = np.arange(n_steps)
    values = forces(steps, scale=scale)
    lines = [",".join(IB_PARTICLE_COLUMNS)]
    for i, step in enumerate(steps):
        cells = []
        for column in IB_PARTICLE_COLUMNS:
            if column == "iStep":
                cells.append(str(int(step)))
            elif column == "time":
                cells.append(f"{step * DT:g}")
            elif column in values:
                cells.append(f"{values[column][i]:g}")
            else:
                cells.append("0")
        lines.append(",".join(cells))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_log(
    path: Path, n_steps: int, *, slow_step: int | None = None, run_times: int = 1
) -> None:
    lines = []
    for step in range(1, n_steps + 1):
        dt = 2.5e-4 if step == slow_step else DT
        lines.append(f"STEP = {step} TIME = {step * DT:g} DT = {dt:g}")
    lines += ["Run time = 1234.5"] * run_times
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _reference(n_steps: int) -> pd.DataFrame:
    steps = np.arange(n_steps)
    return pd.DataFrame(
        {
            "config_name": "cfg",
            "time": [float(f"{s * DT:g}") for s in steps],
            **{k: [float(f"{v:g}") for v in vals] for k, vals in forces(steps).items()},
        }
    )


def long_deck(max_step: int, stop_time: float) -> str:
    return (
        f"max_step = {max_step}\nstop_time = {stop_time}\nns.fixed_dt = 0.0005\n"
        "amr.plot_int = -1\namr.plot_per = 0.05\namr.check_int = -1\namr.check_per = 1.0\n"
        "amr.derive_plot_vars = avg_pressure\n"
    )


C1_DECK = "max_step = 400\nstop_time = 2.0\nns.fixed_dt = 0.0005\namr.plot_int = -1\namr.check_int = 1000\n"

HEADER = "HyperCLaw-V1.1\n{n}\n{names}\n3\n0.0\n"


def write_outputs(run_dir: Path, deck_text: str, *, variables: tuple[str, ...]) -> None:
    deck = dict(
        line.split(" = ", 1) for line in deck_text.strip().splitlines() if " = " in line
    )
    steps = expected_outputs(deck)
    header = HEADER.format(n=len(variables), names="\n".join(variables))
    for step in steps["plotfile_steps"]:
        plot = run_dir / f"plt{step:05d}"
        plot.mkdir(parents=True)
        (plot / "Header").write_text(
            header + f"step {step}\n", encoding="utf-8", newline="\n"
        )
        # Level_0/Cell_H holds per-FAB min/max: make it differ per run and step.
        (plot / "Level_0").mkdir()
        (plot / "Level_0" / "Cell_H").write_bytes(f"{run_dir.name} {step}\n".encode())
    for step in steps["checkpoint_steps"]:
        (run_dir / f"chk{step:05d}").mkdir(parents=True)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def build(root: Path) -> dict:
    """Build the tree under ``root`` and return its paths, manifest and commit."""
    repo = root / "repo"
    study = repo / STUDY_DIR
    for rel in (*GATED_FILES, *STUDY_GATED_FILES):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(f"# {rel}\n".encode())
    corpus = repo / "examples" / "corpus"
    corpus.mkdir(parents=True)
    _reference(CORPUS_STEPS).to_parquet(corpus / "dataset.parquet", index=False)
    (corpus / "sweep_manifest.json").write_text(
        json.dumps(
            {"configs": [{"name": "cfg", "stop_time": 2.0, "frequency_fstar": 1.0}]}
        ),
        encoding="utf-8",
    )
    ref8 = repo / "examples" / "settling_check" / "coarse"
    ref8.mkdir(parents=True)
    _reference(REF_8_STEPS).to_parquet(ref8 / "dataset.parquet", index=False)
    (ref8 / "sweep_manifest.json").write_text(
        json.dumps({"n_wingbeats": 8, "configs": [{"name": "cfg", "stop_time": 8.0}]}),
        encoding="utf-8",
    )
    decks = {
        "current_cfg": ("current/inputs/inputs.3d.cfg", long_deck(LONG_STEPS, 12.0)),
        "large_cfg": ("large/inputs/inputs.3d.cfg", long_deck(LONG_STEPS, 12.0)),
        "current_c1_cfg": ("current/controls/inputs.3d.c1_cfg", C1_DECK),
        "probe_large_cfg": ("large/probe/inputs.3d.probe_cfg", long_deck(400, 12.0)),
    }
    common = {
        "config": "cfg",
        "image": IMAGE,
        "source_deck": "examples/corpus/inputs/inputs.3d.cfg",
    }
    entries = {
        "current_cfg": {
            "grid": "current",
            "kind": "long",
            "max_step": LONG_STEPS,
            "stop_time": 12.0,
            "n_wingbeats": 12,
            "controls": ["C3", "C4", "C5"],
        },
        "large_cfg": {
            "grid": "large",
            "kind": "long",
            "max_step": LONG_STEPS,
            "stop_time": 12.0,
            "n_wingbeats": 12,
            "controls": ["C4"],
        },
        "current_c1_cfg": {
            "grid": "current",
            "kind": "C1",
            "max_step": 400,
            "stop_time": 2.0,
        },
        "probe_large_cfg": {
            "grid": "large",
            "kind": "probe",
            "max_step": 400,
            "stop_time": 12.0,
            "controls": ["C4"],
        },
    }
    for name, (rel, text) in decks.items():
        (study / rel).parent.mkdir(parents=True, exist_ok=True)
        (study / rel).write_text(text, encoding="utf-8", newline="\n")
        entries[name].update(
            name=name,
            deck=rel,
            deck_sha256=hashlib.sha256(text.encode()).hexdigest(),
            **common,
        )
    manifest = {
        "n_wingbeats": 12,
        "frames_per_beat": 20,
        "runs": [entries["current_cfg"], entries["large_cfg"]],
        "controls": [entries["current_c1_cfg"]],
        "probes": [entries["probe_large_cfg"]],
    }
    (study / "settling_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    (repo / ".gitignore").write_bytes(b"__pycache__/\n")
    runs = root / "runs"
    spec = {
        "current_cfg": (LONG_STEPS, 1.0, ("x_velocity", "avg_pressure")),
        "large_cfg": (LONG_STEPS, 1.01, ("x_velocity", "avg_pressure")),
        "current_c1_cfg": (400, 1.0, ("x_velocity",)),
        "probe_large_cfg": (400, 1.01, ("x_velocity", "avg_pressure")),
    }
    for name, (n_steps, scale, variables) in spec.items():
        run_dir = runs / name
        write_csv(run_dir / "IB_Particle_1.csv", n_steps, scale=scale)
        write_log(run_dir / "run.log", n_steps)
        rel, text = decks[name]
        (run_dir / Path(rel).name).write_text(text, encoding="utf-8", newline="\n")
        (run_dir / "command.txt").write_text(
            f"docker run --gpus all {IMAGE} mpirun\n", encoding="utf-8"
        )
        (run_dir / "hardware.json").write_text(
            json.dumps({"gpu_model": "NVIDIA RTX A5000"}), encoding="utf-8"
        )
        write_outputs(run_dir, text, variables=variables)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "core.autocrlf", "false")
    git(repo, "add", "-A")
    git(repo, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "init")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    commit = git(repo, "rev-parse", "HEAD")
    for name in spec:
        (runs / name / "launch.json").write_text(
            json.dumps({"start_commit": commit, "git_status_porcelain": ""}),
            encoding="utf-8",
        )
    return {
        "root": root,
        "repo": repo,
        "study": study,
        "runs": runs,
        "manifest": manifest,
        "commit": commit,
    }


def copy(template: dict, root: Path) -> dict:
    """A copy of a built tree under ``root`` (git included), with paths rebased."""
    shutil.copytree(template["root"], root)
    return {
        **template,
        "root": root,
        "repo": root / "repo",
        "study": root / "repo" / STUDY_DIR,
        "runs": root / "runs",
    }
