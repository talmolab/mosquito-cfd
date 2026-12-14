"""Synthetic runs for the mosquito reference pilot's tests (add-mosquito-reference-point).

A synthetic force CSV is built from chosen body-frame coefficients: the on-wing force
``F_ref · (chord, 0, normal)`` in the wing frame is rotated into the lab frame by the kinematics
mirror's ``R(t)`` and negated (the CSV holds the force on the fluid), so
``reconstruct_wing_body_forces`` recovers the chosen series.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from mosquito_cfd.benchmarks import mosquito_reference as mr
from mosquito_cfd.benchmarks.wing_kinematics import euler_angles, rotation_matrix
from mosquito_cfd.force_surrogate.constants import CHORD, R_GYRATION, RHO, SPAN
from mosquito_cfd.force_surrogate.normalization import compute_force_reference

Series = Callable[[np.ndarray], np.ndarray]


def f_ref(kin: mr.KinematicsPoint) -> float:
    return compute_force_reference(
        kin.f_star, kin.phi_amp_deg, r_gyr=R_GYRATION, span=SPAN, chord=CHORD, rho=RHO
    ).f_ref


@lru_cache(maxsize=16)
def rotations(
    f_star: float, phi: float, pitch: float, n_steps: int, dt: float
) -> np.ndarray:
    return np.stack(
        [
            rotation_matrix(
                *euler_angles(
                    k * dt,
                    frequency=f_star,
                    stroke_amp_rad=math.radians(phi),
                    pitch_amp_rad=math.radians(pitch),
                    deviation_amp_rad=0.0,
                )
            )
            for k in range(n_steps)
        ]
    )


def lab_rows(
    kin: mr.KinematicsPoint,
    n_steps: int,
    normal: Series,
    chord: Series,
    *,
    dt: float = mr.FIXED_DT,
    scale: float | None = None,
) -> pd.DataFrame:
    """Rows ``iStep, time, Fx, Fy, Fz`` whose body-frame coefficients are ``normal``/``chord``.

    ``scale`` is the force the unit coefficient stands for (``F_ref`` of ``kin`` by default).
    """
    steps = np.arange(n_steps)
    t = steps * dt
    scale = f_ref(kin) if scale is None else scale
    body = np.column_stack([chord(t), np.zeros_like(t), normal(t)]) * scale
    rots = rotations(kin.f_star, kin.phi_amp_deg, kin.pitch_amp_deg, n_steps, dt)
    on_wing = np.einsum("nij,nj->ni", rots, body)
    on_fluid = -on_wing
    return pd.DataFrame(
        {
            "iStep": steps,
            "time": t,
            "Fx": on_fluid[:, 0],
            "Fy": on_fluid[:, 1],
            "Fz": on_fluid[:, 2],
        }
    )


def with_init_iter(rows: pd.DataFrame, extra: int = 2) -> pd.DataFrame:
    """``rows`` with ``extra`` more t = 0 rows first, the first all zero (``ns.init_iter``)."""
    first = rows.iloc[[0]]
    zero = first.copy()
    zero[["Fx", "Fy", "Fz"]] = 0.0
    return pd.concat([zero, *([first] * (extra - 1)), rows], ignore_index=True)


def write_csv(path: Path, rows: pd.DataFrame) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(path, index=False)
    return path


def bump(centre: float, height: float, width: float = 0.05) -> Series:
    """A Gaussian bump in τ (f* = 1 time) of ``height`` at ``centre``."""
    return lambda t: height * np.exp(-0.5 * ((t - centre) / width) ** 2)


def two_bumps(
    a: tuple[float, float], b: tuple[float, float], width: float = 0.05
) -> Series:
    return lambda t: bump(*a, width)(t) + bump(*b, width)(t)


def frame(steps: np.ndarray, normal: np.ndarray, chord: np.ndarray) -> pd.DataFrame:
    """A body-frame frame (``n``, ``time``, ``normal``, ``chord``) at FIXED_DT."""
    steps = np.asarray(steps, dtype=float)
    return pd.DataFrame(
        {
            "n": steps,
            "time": steps * mr.FIXED_DT,
            "normal": np.asarray(normal, dtype=float),
            "chord": np.asarray(chord, dtype=float),
        }
    )


def peak(value: float, step: int, *, interior: bool = True, n: int = 4000) -> dict:
    return {"value": value, "step": step, "phase": step / n, "interior": interior}


def mapping(
    triples: dict[str, dict[str, tuple[float, float, float]]],
    *,
    runs=mr.RUN_TABLE,
    steps: dict[str, dict[str, tuple[int, int, int]]] | None = None,
    interior: dict[str, dict[str, tuple[bool, bool, bool]]] | None = None,
    diagnostics: dict | None = None,
) -> dict:
    """An outcome mapping from peak triples ``{kinematics: {pair key: (c, m, f)}}``.

    Every run is admissible; a pair key absent from a kinematics gets (1.0, 1.1, 1.125). Peaks
    sit at the window centre unless ``steps`` says otherwise.
    """
    out: dict = {"runs": {}, "diagnostics": diagnostics or {}}
    keys = [mr.peak_key(c, comp) for c in mr.GRADED_CENTRES for comp in mr.COMPONENTS]
    for k in {r.kinematics for r in runs}:
        triple = mr.grid_triple(runs, k)
        for i, row in enumerate(triple):
            peaks = {}
            for key in keys:
                values = triples.get(k, {}).get(key, (1.0, 1.1, 1.125))
                centre = float(key.split("/")[0])
                step = (steps or {}).get(k, {}).get(key)
                where = step[i] if step else round(centre * 4000)
                flags = (interior or {}).get(k, {}).get(key, (True, True, True))
                peaks[key] = peak(values[i], where, interior=flags[i])
            out["runs"][row.name] = {
                "kinematics": k,
                "dx": row.dx,
                "admissible": True,
                "reasons": [],
                "peaks": peaks,
            }
    return out


# --------------------------------------------------------------------------- whole runs


def cos_rows(
    kin: mr.KinematicsPoint, n_steps: int, normal_amp: float, chord_amp: float
) -> pd.DataFrame:
    """Rows whose body-frame coefficients are ``amp · cos(2π f* t)``.

    |cos| peaks at every half-stroke centre (τ ≡ 0 and ½), so each graded peak is the amplitude,
    interior to its window.
    """

    def wave(amp: float) -> Series:
        return lambda t: amp * np.cos(2 * np.pi * kin.f_star * t)

    return lab_rows(kin, n_steps, wave(normal_amp), wave(chord_amp))


#: Peak triples (coarse, medium, fine) per kinematics: mref gci_fine 0.0093, val 0.0167.
TRIPLES = {"mref": (1.0, 1.1, 1.125), "val": (1.0, 1.2, 1.25)}
CHORD_SCALE = 0.5


def steps_for(stop_time: float) -> int:
    """The rows a run that reached ``stop_time`` writes: steps 0 to stop/dt − 1."""
    return round(stop_time / mr.FIXED_DT)


def run_table_rows(
    runs=mr.RUN_TABLE,
    probes=mr.PROBE_TABLE,
    kinematics=mr.KINEMATICS,
    triples: dict | None = None,
) -> pd.DataFrame:
    """A reduced force table (``run``, ``iStep``, ``time``, ``Fx``, ``Fy``, ``Fz``) of every run
    and probe, each grid of a kinematics scaled to its entry of ``triples``."""
    triples = TRIPLES if triples is None else triples
    kin = {k.name: k for k in kinematics}
    frames = []
    amp: dict[str, float] = {}
    for k in kin:
        for i, row in enumerate(mr.grid_triple(runs, k)):
            amp[row.name] = triples[k][i]
    for row in runs:
        a = amp.get(row.name, triples[row.kinematics][0])
        rows = cos_rows(
            kin[row.kinematics], steps_for(row.stop_time), a, CHORD_SCALE * a
        )
        frames.append(rows.assign(run=row.name))
    by_run = {r.name: r for r in runs}
    for probe in probes:
        row = by_run[probe.run]
        a = amp.get(row.name, 1.0)
        rows = cos_rows(
            kin[row.kinematics], steps_for(probe.stop_time), a, CHORD_SCALE * a
        )
        frames.append(rows.assign(run=probe.name))
    table = pd.concat(frames, ignore_index=True)
    return table[["run", "iStep", "time", "Fx", "Fy", "Fz"]]
