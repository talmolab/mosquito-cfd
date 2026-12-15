"""The mosquito reference pilot's gated rules: run table, half-stroke peaks and the outcome.

OpenSpec change ``add-mosquito-reference-point`` (advances #201, #237, #79), capability
``mosquito-reference-pilot``: requirements "Pilot run matrix" (task 3.2) and "The resolution
outcome is decided by a pre-registered rule" (task 3.4). Every expected value is written out here,
not recomputed by the module.
"""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import _mref_fixtures as fx
import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.benchmarks import mosquito_reference as mr

REPO_ROOT = Path(__file__).resolve().parents[1]
MREF = mr.KINEMATICS[0]
VAL = mr.KINEMATICS[1]
N1, N2 = "1.5/normal", "2.0/normal"
C1, C2 = "1.5/chord", "2.0/chord"
PAIRS = (N1, C1, N2, C2)

# --------------------------------------------------------------------------- the run table is data

K3 = mr.KinematicsPoint("k3", 40.0, 1.2, 30.0, 0.05)
SYNTHETIC_KINEMATICS = (*mr.KINEMATICS, K3)
SYNTHETIC_RUNS = (
    *mr.RUN_TABLE,
    mr.RunRow("K3_XC", "k3", 0.25, 7.0, "a5000"),
    mr.RunRow("K3_C", "k3", 0.125, 7.0, "a5000"),
    mr.RunRow("K3_M", "k3", 0.0625, 7.0, "a5000"),
    mr.RunRow("K3_F", "k3", 0.03125, 2.5, "a40"),
)


def test_a_synthetic_table_gives_decks_and_triples(tmp_path):
    """Scenario: The run table is data (a third kinematics at f* = 1.2 and a fourth grid)."""
    files = mr.build_pilot_files(
        REPO_ROOT,
        runs=SYNTHETIC_RUNS,
        probes=mr.PROBE_TABLE,
        kinematics=SYNTHETIC_KINEMATICS,
    )
    decks = {
        k.rsplit(".", 1)[-1]: v.decode() for k, v in files.items() if "decks/" in k
    }
    assert {"K3_XC", "K3_C", "K3_M", "K3_F"} <= set(decks)
    assert "max_step = 30800" in decks["K3_C"].split("\n")
    assert "max_step = 11000" in decks["K3_F"].split("\n")
    assert "particle_inputs.kinematics_frequency = 1.2" in decks["K3_F"].split("\n")
    assert "amr.n_cell = 32 48 32" in decks["K3_XC"].split("\n")
    triple = mr.grid_triple(SYNTHETIC_RUNS, "k3")
    assert [r.name for r in triple] == ["K3_C", "K3_M", "K3_F"]
    # The grader takes the table too: k3's pairs use its three finest grids.
    mapping = fx.mapping({}, runs=SYNTHETIC_RUNS)
    mapping["runs"]["K3_XC"] = {"admissible": True, "reasons": [], "peaks": {}}
    pairs = mr.pair_results(
        mapping, mr.GRADED_CENTRES, runs=SYNTHETIC_RUNS, kinematics=SYNTHETIC_KINEMATICS
    )
    assert pairs[N1]["k3"]["runs"] == ["K3_C", "K3_M", "K3_F"]
    assert pairs[N1]["k3"]["steps_per_beat"] == 3333


def test_a_kinematics_with_two_grids_has_no_triple():
    runs = [r for r in mr.RUN_TABLE if r.name != "VAL_F"]
    with pytest.raises(mr.RunTableError, match="val: 2 grids"):
        mr.grid_triple(runs, "val")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        pytest.param(
            {
                "runs": (
                    *mr.RUN_TABLE,
                    mr.RunRow("s21_f100_p30", "mref", 0.125, 8.0, "a5000"),
                )
            },
            "s21_f100_p30: holds a corpus configuration name",
            id="corpus-name",
        ),
        pytest.param(
            {"runs": (*mr.RUN_TABLE, mr.RunRow("mref_c", "mref", 0.125, 8.0, "a5000"))},
            "name MREF_C appears 2 times",
            id="case-duplicate",
        ),
        pytest.param(
            {"runs": (*mr.RUN_TABLE, mr.RunRow("X", "nope", 0.125, 8.0, "a5000"))},
            "X: unknown kinematics nope",
            id="kinematics",
        ),
        pytest.param(
            {"runs": (*mr.RUN_TABLE, mr.RunRow("X", "mref", 0.3, 8.0, "a5000"))},
            "X: dx 0.3 does not divide",
            id="dx",
        ),
        pytest.param(
            {"runs": (*mr.RUN_TABLE, mr.RunRow("X", "mref", 0.0, 8.0, "a5000"))},
            "X: dx 0.0 does not divide",
            id="dx-zero",
        ),
        pytest.param(
            {"runs": (*mr.RUN_TABLE, mr.RunRow("X", "mref", 0.125, 8.0, "h100"))},
            "X: unknown host h100",
            id="host",
        ),
        pytest.param(
            {"runs": (*mr.RUN_TABLE, mr.RunRow("X", "mref", 0.125, math.nan, "a5000"))},
            "X: stop_time is not finite and positive",
            id="stop",
        ),
        pytest.param(
            {"probes": (*mr.PROBE_TABLE, mr.ProbeRow("P", "NOPE", 0.1, "a40", "x"))},
            "probe P: no run NOPE",
            id="probe-run",
        ),
        pytest.param(
            {"runs": (*mr.RUN_TABLE, mr.RunRow("a-b", "mref", 0.125, 8.0, "a5000"))},
            "name 'a-b': not letters, digits and _",
            id="name-chars",
        ),
        pytest.param(
            {"kinematics": (*mr.KINEMATICS, replace(K3, nu_star=0.0))},
            "kinematics k3: nu_star is not finite and positive",
            id="nu-star",
        ),
        pytest.param(
            {"kinematics": (*mr.KINEMATICS, mr.KINEMATICS[0])},
            "a kinematics name appears twice",
            id="kinematics-twice",
        ),
    ],
)
def test_a_bad_table_is_refused_naming_the_problem(change, message):
    tables = {
        "runs": mr.RUN_TABLE,
        "probes": mr.PROBE_TABLE,
        "kinematics": mr.KINEMATICS,
    }
    tables.update(change)
    problems = mr.run_table_problems(**tables)
    assert any(message in p for p in problems), problems
    with pytest.raises(mr.RunTableError, match="run table refused"):
        mr.build_pilot_files(REPO_ROOT, **tables)


def test_the_committed_tables_are_valid():
    assert mr.run_table_problems(mr.RUN_TABLE, mr.PROBE_TABLE, mr.KINEMATICS) == []


def test_corpus_names_are_found_in_paths_and_names():
    """Scenario: No corpus name under the pilot directory (on an injected list)."""
    committed = [
        "examples/mosquito_reference/PREREGISTRATION.md",
        "examples/mosquito_reference/decks/inputs.3d.MREF_C",
        "MREF_C",
        "VAL_F_PROBE",
    ]
    assert mr.corpus_name_problems(committed) == []
    bad = "examples/mosquito_reference/decks/inputs.3d.s21_f100_p30"
    assert mr.corpus_name_problems([*committed, bad]) == [
        f"{bad}: holds a corpus configuration name (s\\d+_f\\d+_p\\d+)"
    ]


@pytest.mark.parametrize(
    ("dx", "cells"),
    [(0.125, (64, 96, 64)), (0.0625, (128, 192, 128)), (0.03125, (256, 384, 256))],
)
def test_n_cell_known_answers(dx, cells):
    assert mr.n_cell(dx) == cells


@pytest.mark.parametrize("dx", [0.3, 0.0, -0.125, math.inf, math.nan, 9.0])
def test_n_cell_refuses_a_spacing_that_does_not_divide_the_box(dx):
    with pytest.raises(ValueError, match="does not divide"):
        mr.n_cell(dx)


# --------------------------------------------------------------------------- windows and peaks


def test_the_graded_windows_hold_the_registered_steps():
    """Scenario: Half-stroke windows and peaks (the window bounds)."""
    assert mr.steps_per_beat(1.0) == 4000
    # N rounds to the nearest step: 1 / (1.3 * 0.00025) = 3076.92..., so N = 3077, not 3076.
    assert mr.steps_per_beat(1.3) == 3077
    assert mr.half_stroke_window(1.5, 1.0) == (5000, 7000)
    assert mr.half_stroke_window(2.0, 1.0) == (7000, 9000)
    assert mr.half_stroke_window(0.5, 1.0) == (1000, 3000)
    assert mr.half_stroke_window(1.0, 1.0) == (3000, 5000)
    assert mr.edge_steps(1.0) == 80


def _frame_with(peaks: dict[int, float], component: str = "normal", hi: int = 9000):
    steps = np.arange(hi)
    values = np.zeros(hi)
    for n, v in peaks.items():
        values[n] = v
    other = np.zeros(hi)
    normal, chord = (values, other) if component == "normal" else (other, values)
    return fx.frame(steps, normal, chord)


def test_a_negative_peak_is_taken_with_the_sign_removed():
    peak = mr.half_stroke_peak(_frame_with({6000: -2.5, 6100: 1.0}), 1.5, "normal", 1.0)
    assert peak == {"value": 2.5, "step": 6000, "phase": 1.5, "interior": True}


def test_near_equal_peaks_are_each_found_in_their_own_window():
    for a, b in ((1.0, 1.001), (1.001, 1.0)):
        frame = _frame_with({6000: a, 8000: b}, component="chord")
        assert mr.half_stroke_peak(frame, 1.5, "chord", 1.0)["step"] == 6000
        assert mr.half_stroke_peak(frame, 2.0, "chord", 1.0)["step"] == 8000
        assert mr.half_stroke_peak(frame, 1.5, "chord", 1.0)["value"] == a
        assert mr.half_stroke_peak(frame, 2.0, "chord", 1.0)["value"] == b


@pytest.mark.parametrize(
    ("step", "interior"),
    [
        (5000 + 79, False),
        (5000 + 80, True),
        (6999 - 79, False),
        (6999 - 80, True),
        (5000, False),
        (6999, False),
    ],
)
def test_a_peak_must_keep_80_steps_from_each_edge(step, interior):
    peak = mr.half_stroke_peak(_frame_with({step: 3.0}), 1.5, "normal", 1.0)
    assert (peak["step"], peak["interior"]) == (step, interior)


def test_a_missing_step_is_named_with_its_window():
    frame = _frame_with({6100: 1.0})
    frame = frame[frame["n"] != 6000]
    with pytest.raises(
        mr.WindowError, match=r"τ = 1\.5 \(steps 5000 to 6999\).*step 6000"
    ):
        mr.half_stroke_peak(frame, 1.5, "normal", 1.0)


def test_a_repeated_step_in_a_window_is_named():
    frame = _frame_with({6100: 1.0})
    frame = pd.concat([frame, frame[frame["n"] == 5500]], ignore_index=True)
    with pytest.raises(mr.WindowError, match="repeated"):
        mr.half_stroke_peak(frame, 1.5, "normal", 1.0)


def test_init_iter_rows_are_dropped_before_the_reconstruction(tmp_path, monkeypatch):
    """The rows passed to reconstruct_wing_body_forces (seen by a spy) have unique steps."""
    rows = fx.lab_rows(MREF, 9000, fx.bump(1.5, 2.0), fx.bump(2.0, 1.0))
    csv = fx.write_csv(tmp_path / "IB_Particle_1.csv", fx.with_init_iter(rows, 3))
    seen = []
    real = mr.reconstruct_wing_body_forces

    def spy(path, **kwargs):
        seen.append(pd.read_csv(path)["iStep"].to_numpy())
        return real(path, **kwargs)

    monkeypatch.setattr(mr, "reconstruct_wing_body_forces", spy)
    frame = mr.body_frame(csv, MREF, name="MREF_F")
    assert len(seen) == 1
    assert len(seen[0]) == 9000 and len(np.unique(seen[0])) == 9000
    assert frame["n"].tolist() == list(range(9000))
    peak = mr.half_stroke_peak(frame, 1.5, "normal", 1.0)
    assert peak["step"] == 6000
    assert peak["value"] == pytest.approx(2.0, rel=1e-9)


def test_a_repeated_csv_step_other_than_zero_is_refused_naming_it(tmp_path):
    rows = fx.lab_rows(MREF, 6000, fx.bump(1.25, 1.0), fx.bump(1.25, 1.0))
    rows = pd.concat([rows.iloc[:5501], rows.iloc[[5500]], rows.iloc[5501:]])
    csv = fx.write_csv(tmp_path / "IB_Particle_1.csv", rows)
    with pytest.raises(ValueError, match=r"\[5500\]"):
        mr.body_frame(csv, MREF, name="MREF_F")


def test_the_frame_and_force_reference(tmp_path):
    """Scenario: Frame and force reference."""
    force = 7.0
    rows = fx.lab_rows(
        MREF, 400, lambda t: np.ones_like(t), lambda t: np.zeros_like(t), scale=force
    )
    csv = fx.write_csv(tmp_path / "IB_Particle_1.csv", rows)
    as_mref = mr.body_frame(csv, MREF, name="mref")
    assert np.allclose(np.abs(as_mref["normal"]), force / 18.595, rtol=1e-4, atol=0)
    assert np.all(np.abs(as_mref["chord"]) <= 1e-12 * force)
    as_val = mr.body_frame(csv, VAL, name="val")
    ratio = (force / 18.595) / np.abs(as_val["normal"].to_numpy())
    assert np.all(ratio > 5)
    assert fx.f_ref(VAL) == pytest.approx(200.27, rel=1e-4)


# --------------------------------------------------------------------------- admissibility


def _complete(stop_steps: int = 9000) -> pd.DataFrame:
    peaks = {n: 1.0 for n in (6000, 8000) if n < stop_steps}
    return _frame_with(peaks, hi=stop_steps)


def test_a_complete_run_is_admissible():
    entry = mr.run_entry(
        _complete(),
        kin=MREF,
        stop_time=2.25,
        dt_min_interior=0.00025,
        centres=mr.GRADED_CENTRES,
    )
    assert entry["admissible"] and entry["reasons"] == []
    assert set(entry["peaks"]) == set(PAIRS)


@pytest.mark.parametrize(
    ("frame", "dt", "reason"),
    [
        pytest.param(
            _complete(8999), 0.00025, "stopped before its stop_time 2.25", id="short"
        ),
        pytest.param(_complete(), 0.000125, "dt_min_interior 0.000125", id="dt"),
        pytest.param(_complete(), None, "dt_min_interior None", id="no-dt"),
        pytest.param(
            _complete().assign(
                normal=lambda f: f["normal"].where(f["n"] != 10, np.nan)
            ),
            0.00025,
            "a force value is not finite",
            id="nan",
        ),
        pytest.param(
            _complete()[lambda f: f["n"] != 6000],
            0.00025,
            "step 6000 missing",
            id="missing-step",
        ),
    ],
)
def test_an_inadmissible_run_names_its_reason(frame, dt, reason):
    entry = mr.run_entry(
        frame, kin=MREF, stop_time=2.25, dt_min_interior=dt, centres=mr.GRADED_CENTRES
    )
    assert not entry["admissible"]
    assert any(reason in r for r in entry["reasons"]), entry["reasons"]


def test_dt_matches_to_a_relative_tolerance():
    assert mr.dt_matches(0.00025)
    assert mr.dt_matches(0.00025 * (1 + 0.9e-9))
    assert not mr.dt_matches(0.00025 * (1 + 1.1e-9))
    assert not mr.dt_matches(math.nan)


ARENA_LOG = (
    "STEP = 10 DT = 0.00025\n"
    "amrex::Abort::0::Arena out of memory!!!\nBytes to allocate: 1 (0 MiB)\n"
)


@pytest.mark.parametrize(
    ("frame", "dt", "log", "reason"),
    [
        pytest.param(_complete(400), 0.00025, "ok\n", None, id="complete"),
        pytest.param(_complete(300), 0.00025, "ok\n", "stopped before", id="short"),
        pytest.param(_complete(400), 0.000125, "ok\n", "dt_min_interior", id="dt"),
        pytest.param(
            _complete(400).assign(chord=np.nan), 0.00025, "ok\n", "not finite", id="nan"
        ),
        pytest.param(
            _complete(400), 0.00025, ARENA_LOG, "arena allocation", id="arena"
        ),
        pytest.param(None, 0.00025, "ok\n", "no force CSV", id="no-csv"),
    ],
)
def test_probe_admissibility(frame, dt, log, reason):
    """Scenario: Probe admissibility."""
    problems = mr.probe_problems(frame, stop_time=0.1, dt_min_interior=dt, log_text=log)
    if reason is None:
        assert problems == []
    else:
        assert len(problems) == 1 and reason in problems[0], problems


@pytest.mark.parametrize("pattern", mr.ARENA_FAILURE_PATTERNS)
def test_every_arena_pattern_is_caught(pattern):
    problems = mr.probe_problems(
        _complete(400),
        stop_time=0.1,
        dt_min_interior=0.00025,
        log_text=f"x {pattern} y\n",
    )
    assert problems and "arena allocation" in problems[0]


# --------------------------------------------------------------------------- the outcome rule


def _p_triple(p_obs: float, fine: float = 1.2, d23: float = 0.1):
    """A monotone increasing triple whose observed order is ``p_obs``."""
    medium = fine - d23
    return (medium - d23 * 2**p_obs, medium, fine)


GCI_04 = (0.52, 0.904, 1.0)  # p = 2, gci_fine 0.04
GCI_01 = (0.88, 0.976, 1.0)  # p = 2, gci_fine 0.01
GCI_30 = (0.28, 0.76, 1.0)  # p = 1, gci_fine 0.30
GCI_20 = (0.52, 0.84, 1.0)  # p = 1, gci_fine 0.20
SMALL = (1.0, 1.1, 1.125)  # p = 2, gci_fine 0.0092593
LARGER = (1.0, 1.2, 1.25)  # p = 2, gci_fine 0.016667


def _outcome(mref=None, val=None, **kwargs):
    return mr.outcome(fx.mapping({"mref": mref or {}, "val": val or {}}, **kwargs))


def test_the_known_triples_have_their_gci():
    g = mr.wing_grid_convergence_3grid
    assert g(*SMALL)["gci_fine"] == pytest.approx(0.0092593, rel=1e-5)
    for triple, gci in ((GCI_04, 0.04), (GCI_01, 0.01), (GCI_30, 0.30), (GCI_20, 0.20)):
        assert g(*triple)["gci_fine"] == pytest.approx(gci, rel=1e-9)
    assert g(1.0, 1.5, 1.5625)["observed_order"] == 3.0


def test_mref_below_val_everywhere_is_as_resolved():
    out = _outcome({k: SMALL for k in PAIRS}, {k: LARGER for k in PAIRS})
    assert out["outcome"] == mr.AS_RESOLVED_AS_VAL
    assert out["reasons"] == []
    assert all(p == {"comparable": True, "passes": True} for p in out["pairs"].values())


def test_the_floor_lets_a_small_gci_pass():
    out = _outcome({k: GCI_04 for k in PAIRS}, {k: GCI_01 for k in PAIRS})
    assert out["outcome"] == mr.AS_RESOLVED_AS_VAL


def test_one_failing_pair_is_less_resolved_naming_only_it():
    out = _outcome({C2: GCI_30}, {C2: GCI_20})
    assert out["outcome"] == mr.LESS_RESOLVED_THAN_VAL
    assert len(out["reasons"]) == 1 and out["reasons"][0].startswith(f"{C2}: ")
    assert out["pairs"][C2] == {"comparable": True, "passes": False}


@pytest.mark.parametrize(
    ("mref", "val", "why"),
    [
        pytest.param(
            {N1: (1.0, 1.2, 1.1)}, {}, "mref: the triple is not strictly", id="mref-nm"
        ),
        pytest.param(
            {}, {C1: (1.0, 1.2, 1.1)}, "val: the triple is not strictly", id="val-nm"
        ),
        pytest.param({N2: (1.0, 1.1, 1.1)}, {}, "not strictly monotone", id="equal"),
        pytest.param(
            {N1: (1.0, 1.05, 1.15)}, {}, "outside [0.5, 3.0]", id="p-negative"
        ),
        pytest.param({N1: _p_triple(0.4)}, {}, "outside [0.5, 3.0]", id="p-0.4"),
        pytest.param({N1: _p_triple(3.5)}, {}, "outside [0.5, 3.0]", id="p-3.5"),
        pytest.param({N1: (1.0, 0.5, 0.0)}, {}, "the grader refused", id="floor"),
    ],
)
def test_a_pair_that_is_not_comparable_is_inconclusive(mref, val, why):
    out = _outcome(mref, val)
    assert out["outcome"] == mr.INCONCLUSIVE
    assert len(out["reasons"]) == 1 and why in out["reasons"][0], out["reasons"]


def test_p_obs_of_exactly_three_is_comparable():
    out = _outcome({N1: (1.0, 1.5, 1.5625)}, {N1: (1.0, 1.5, 1.5625)})
    assert out["outcome"] == mr.AS_RESOLVED_AS_VAL


@pytest.mark.parametrize(
    ("p_obs", "inside"),
    [(0.5, True), (0.4999, False), (3.0, True), (3.0001, False), (math.nan, False)],
)
def test_the_p_obs_band_includes_both_ends(p_obs, inside):
    assert mr.p_obs_in_band(p_obs) is inside


@pytest.mark.parametrize(("shift", "comparable"), [(240, False), (200, True)])
def test_a_phase_shift_above_005_of_a_beat_is_inconclusive(shift, comparable):
    steps = {"mref": {N1: (6000, 6000, 6000 + shift)}}
    out = _outcome(steps=steps)
    assert (out["outcome"] == mr.AS_RESOLVED_AS_VAL) is comparable
    if not comparable:
        assert "moves 0.06 of a beat" in out["reasons"][0]


def test_a_peak_that_is_not_interior_is_inconclusive():
    out = _outcome(interior={"val": {C2: (True, False, True)}})
    assert out["outcome"] == mr.INCONCLUSIVE
    assert "val: a peak is not interior" in out["reasons"][0]


def test_a_failing_and_a_non_comparable_pair_are_less_resolved():
    out = _outcome({C2: GCI_30, N1: (1.0, 1.2, 1.1)}, {C2: GCI_20})
    assert out["outcome"] == mr.LESS_RESOLVED_THAN_VAL
    assert [r.split(":")[0] for r in out["reasons"]] == [C2]


def _fake_grader(gci: dict[tuple, float]):
    def grader(c, m, f, *, r):
        return {"observed_order": 2.0, "gci_fine": gci[(c, m, f)], "monotone": True}

    return grader


@pytest.mark.parametrize(
    ("g_mref", "g_val", "passes"),
    [
        (0.05, 0.01, True),  # equal to the floor
        (0.0500001, 0.01, False),
        (0.2, 0.2, True),  # equal to val's
        (0.2000001, 0.2, False),
    ],
)
def test_equality_at_the_threshold_passes(monkeypatch, g_mref, g_val, passes):
    """Scenario: Equality at the threshold passes."""
    monkeypatch.setattr(
        mr, "wing_grid_convergence_3grid", _fake_grader({SMALL: g_mref, LARGER: g_val})
    )
    out = _outcome({k: SMALL for k in PAIRS}, {k: LARGER for k in PAIRS})
    assert out["outcome"] == (
        mr.AS_RESOLVED_AS_VAL if passes else mr.LESS_RESOLVED_THAN_VAL
    )


def test_the_grader_is_called_as_registered(monkeypatch):
    calls = []
    real = mr.wing_grid_convergence_3grid

    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(mr, "wing_grid_convergence_3grid", spy)
    _outcome({N1: (2.0, 2.2, 2.25)}, {N1: (3.0, 3.3, 3.375)})
    assert len(calls) == 8
    assert calls[0] == ((2.0, 2.2, 2.25), {"r": 2.0})
    assert ((3.0, 3.3, 3.375), {"r": 2.0}) in calls


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        pytest.param(lambda m: m["runs"].pop("VAL_M"), "VAL_M: missing", id="missing"),
        pytest.param(
            lambda m: m["runs"]["MREF_F"].update(
                admissible=False, reasons=["it stopped before its stop_time 2.25"]
            ),
            "MREF_F: it stopped before its stop_time 2.25",
            id="short",
        ),
    ],
)
def test_a_missing_or_inadmissible_run_is_not_graded(monkeypatch, change, reason):
    calls = []
    monkeypatch.setattr(
        mr, "wing_grid_convergence_3grid", lambda *a, **k: calls.append(a)
    )
    mapping = fx.mapping({})
    change(mapping)
    out = mr.outcome(mapping)
    assert out == {"outcome": mr.NOT_GRADED, "reasons": [reason], "pairs": {}}
    assert calls == []  # no GCI is computed, so none is reported as an outcome


def test_the_outcome_names_every_outcome():
    assert set(mr.OUTCOMES) == {
        "AS_RESOLVED_AS_VAL",
        "LESS_RESOLVED_THAN_VAL",
        "INCONCLUSIVE",
        "NOT_GRADED",
    }


# --------------------------------------------------------------------------- review fixes


def test_the_launch_gate_probes_are_those_of_the_finest_runs():
    """The full runs start only if VAL_F_PROBE and MREF_F_PROBE are admissible."""
    assert mr.launch_gate_probes() == ("VAL_F_PROBE", "MREF_F_PROBE")
    coarse_only = (mr.ProbeRow("P", "VAL_C", 0.1, "a40", "x"),)
    assert mr.launch_gate_probes(probes=coarse_only) == ()


def test_the_threshold_is_the_control_gci_with_the_floor():
    assert mr.gci_threshold(0.01) == mr.GCI_FLOOR == 0.05
    assert mr.gci_threshold(0.05) == 0.05
    assert mr.gci_threshold(0.2) == 0.2


def test_a_time_that_does_not_give_its_istep_is_refused():
    rows = pd.DataFrame({"iStep": [0, 1, 2], "time": [0.0, 0.00025, 0.0005]})
    mr.check_step_index(rows)
    rows.loc[2, "iStep"] = 3
    with pytest.raises(ValueError, match="gives step 2, but its iStep is 3"):
        mr.check_step_index(rows)
    rows.loc[2, ["iStep", "time"]] = [2, float("nan")]  # left to the finite check
    mr.check_step_index(rows)
