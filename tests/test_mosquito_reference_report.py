"""The mosquito reference pilot's report, diagnostics and decision block (tasks 3.4 and 3.5).

OpenSpec change ``add-mosquito-reference-point`` (advances #201, #237, #79): requirements "The
resolution outcome is decided by a pre-registered rule" (the report's side) and "Reported
diagnostics do not enter the outcome". Fixture runs are synthetic: each grid's coefficients are
``amp · cos(2π f* t)``, so the graded peaks are the amplitudes (``_mref_fixtures.TRIPLES``).
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import _mref_fixtures as fx
import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks import mosquito_reference as mr
from mosquito_cfd.benchmarks import mosquito_reference_report as rep

ALL = (*mr.RUN_TABLE, *mr.PROBE_TABLE)
NAMES = [r.name for r in ALL]
# The diagnostics of the requirement "Reported diagnostics do not enter the outcome", in its
# order: per pair; beat 1; mean/RMS and successive-grid D over [1.25, 2.25); late half-strokes
# and beat-to-beat D; the T3c window; layer cells; timing and memory; the hardware check.
DIAGNOSTIC_FIELDS = (
    "pairs",
    "beat1_pairs",
    "window",
    "late",
    "beat_to_beat",
    "t3c",
    "layers",
    "timing",
    "hardware",
)


def _records(**changes) -> dict[str, dict]:
    """Minimal accepted-shape records for the report (the report reads dt and timing)."""
    out = {}
    for name in NAMES:
        out[name] = {
            "name": name,
            "dt_min_interior": mr.FIXED_DT,
            "wall_time_s": 100.0,
            "seconds_per_step": 0.01,
            "arena_failures": [],
        }
    for name, fields in changes.items():
        out[name].update(fields)
    return out


@pytest.fixture(scope="module")
def table() -> pd.DataFrame:
    return fx.run_table_rows()


@pytest.fixture(scope="module")
def report(table) -> dict:
    return rep.build_report(_records(), table, refusals={})


def test_the_fixture_runs_are_as_resolved(report):
    assert report["outcome"]["outcome"] == mr.AS_RESOLVED_AS_VAL
    assert report["outcome"]["reasons"] == []
    graded = report["graded"]["1.5/normal"]
    assert graded["mref"]["runs"] == ["MREF_C", "MREF_M", "MREF_F"]
    assert graded["mref"]["peaks"] == pytest.approx([1.0, 1.1, 1.125], rel=1e-9)
    assert graded["val"]["peaks"] == pytest.approx([1.0, 1.2, 1.25], rel=1e-9)
    assert graded["mref"]["gci_fine"] == pytest.approx(0.0092593, rel=1e-5)
    assert graded["mref"]["steps"] == [6000, 6000, 6000]
    assert all(
        p == {"admissible": True, "reasons": []} for p in report["probes"].values()
    )


def test_the_grader_is_called_as_registered(table, monkeypatch):
    """Scenario: The grader is called as registered (16 calls)."""
    calls = []
    real = mr.wing_grid_convergence_3grid

    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(mr, "wing_grid_convergence_3grid", spy)
    rep.build_report(_records(), table, refusals={})
    assert len(calls) == 16
    assert all(kwargs == {"r": 2.0} for _, kwargs in calls)
    triples = sorted(tuple(round(v, 9) for v in args) for args, _ in calls)
    mref = (1.0, 1.1, 1.125)
    val = (1.0, 1.2, 1.25)
    chord = lambda t: tuple(round(0.5 * v, 9) for v in t)  # noqa: E731
    expected = sorted([mref] * 4 + [val] * 4 + [chord(mref)] * 4 + [chord(val)] * 4)
    assert triples == expected


@pytest.mark.parametrize(
    ("records", "cut", "reason"),
    [
        pytest.param(
            {},
            {"MREF_F": 8000},
            "MREF_F: it stopped before its stop_time 2.25; the half-stroke centred at "
            "τ = 2.0 (steps 7000 to 8999) does not hold every step: step 8000 missing",
            id="short",
        ),
        pytest.param(
            {}, {"VAL_F": "nan"}, "VAL_F: a force value is not finite", id="nan"
        ),
        pytest.param(
            {}, {"VAL_F": "inf"}, "VAL_F: a force value is not finite", id="inf"
        ),
        pytest.param(
            {},
            {"VAL_C": "nan-time"},
            "VAL_C: a force value is not finite",
            id="nan-time",
        ),
        pytest.param(
            {},
            {"MREF_M": "istep"},
            "MREF_M: the row at time 0.025 gives step 100, but its iStep is 101",
            id="istep",
        ),
        pytest.param(
            {"VAL_F": {"dt_min_interior": 0.000125}},
            {},
            "VAL_F: dt_min_interior 0.000125 is not ns.fixed_dt 0.00025",
            id="dt",
        ),
        pytest.param({"VAL_M": None}, {}, "VAL_M: missing", id="absent"),
        pytest.param(
            {"MREF_C": "refused"},
            {},
            "MREF_C: record refused: field steps is missing",
            id="refused",
        ),
    ],
)
def test_an_inadmissible_or_missing_run_blocks_grading(table, records, cut, reason):
    """Scenario: An inadmissible or missing run blocks grading.

    No GCI is reported as an outcome: the graded pairs are absent and their diagnostics NaN.
    (Beat-1 diagnostics may still be graded; they never enter the outcome.)
    """
    recs = _records(**{k: v for k, v in records.items() if isinstance(v, dict)})
    refusals = {}
    for name, v in records.items():
        if v is None:
            del recs[name]
        elif v == "refused":
            refusals[name] = ["field steps is missing"]
    rows = table
    for name, how in cut.items():
        mine = rows["run"] == name
        if how == "nan":
            rows = rows.copy()
            rows.loc[rows.index[mine][100], "Fx"] = np.nan
        elif how == "inf":
            rows = rows.copy()
            rows.loc[rows.index[mine][100], "Fz"] = np.inf
        elif how == "nan-time":
            rows = rows.copy()
            rows.loc[mine, "time"] = np.nan
        elif how == "istep":
            rows = rows.copy()
            shifted = rows.index[mine][100:]  # unique and increasing, so dedup keeps it
            rows.loc[shifted, "iStep"] += 1
        else:
            rows = rows[~mine | (rows["iStep"] < how)]
    out = rep.build_report(recs, rows, refusals=refusals)
    assert out["outcome"]["outcome"] == mr.NOT_GRADED
    assert out["outcome"]["pairs"] == {}
    [named] = out["outcome"]["reasons"]
    assert named.startswith(reason), named
    assert out["graded"] == {}
    for pair in out["diagnostics"]["pairs"].values():
        assert pair["gci_fine"] == {} and math.isnan(pair["ratio"])


def test_the_final_clamped_step_is_admissible(tmp_path):
    """Scenario: ...a set whose only short step is the final clamped step is admissible."""
    lines = []
    for n in range(1, 9001):
        dt = "0.0002499999990" if n == 9000 else "0.00025"
        lines += [
            f"STEP = {n} TIME = {n * 0.00025} DT = {dt}",
            "max(abs(u/v/w))  = 1.0 1.0 1.0",
        ]
    log = tmp_path / "run.log"
    log.write_text("\n".join(lines + ["Run time = 12.5"]) + "\n", encoding="utf-8")
    parsed = bpr.parse_run_log(log)
    assert parsed["dt_min"] == 0.0002499999990
    assert parsed["dt_min_interior"] == 0.00025
    frame = fx.frame(
        np.arange(9000), np.cos(np.arange(9000) * 2 * np.pi / 4000), np.zeros(9000)
    )
    entry = mr.run_entry(
        frame,
        kin=mr.KINEMATICS[0],
        stop_time=2.25,
        dt_min_interior=parsed["dt_min_interior"],
        centres=mr.GRADED_CENTRES,
    )
    assert entry["admissible"], entry["reasons"]


# --------------------------------------------------------------------------- diagnostics


def test_the_report_gives_every_diagnostic_of_the_spec(report):
    assert tuple(report["diagnostics"]) == DIAGNOSTIC_FIELDS


def _leaves(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _leaves(v, (*path, k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _leaves(v, (*path, i))
    else:
        yield path


def _set(obj, path, value):
    for key in path[:-1]:
        obj = obj[key]
    obj[path[-1]] = value


def test_the_outcome_ignores_the_diagnostics(table):
    """Scenario: The outcome ignores the diagnostics."""
    mapping = rep.outcome_mapping(_records(), table, refusals={})
    assert tuple(mapping["diagnostics"]) == DIAGNOSTIC_FIELDS
    expected = mr.outcome(mapping)
    assert expected["outcome"] == mr.AS_RESOLVED_AS_VAL
    leaves = list(_leaves(mapping["diagnostics"]))
    assert len(leaves) > 100
    for path in leaves:
        for value in (math.nan, 0, 1e9, -1):
            changed = copy.deepcopy(mapping)
            _set(changed["diagnostics"], path, value)
            assert mr.outcome(changed) == expected, path
    for field in DIAGNOSTIC_FIELDS:
        for value in (math.nan, 0, 1e9, -1):
            changed = copy.deepcopy(mapping)
            changed["diagnostics"][field] = value
            assert mr.outcome(changed) == expected, field


def test_the_pair_diagnostics(report):
    pair = report["diagnostics"]["pairs"]["2.0/chord"]
    assert pair["gci_fine"]["mref"] == pytest.approx(0.0092593, rel=1e-5)
    assert pair["gci_fine"]["val"] == pytest.approx(1.25 * 0.05 / 1.25 / 3, rel=1e-6)
    assert pair["ratio"] == pytest.approx(0.0092593 / 0.05, rel=1e-5)
    assert pair["p_obs"]["mref"] == pytest.approx(2.0, rel=1e-9)
    assert pair["phases"]["val"] == [2.0, 2.0, 2.0]
    beat1 = report["diagnostics"]["beat1_pairs"]
    assert set(beat1) == {"0.5/normal", "0.5/chord", "1.0/normal", "1.0/chord"}
    assert beat1["0.5/normal"]["phases"]["mref"] == [0.5, 0.5, 0.5]


def test_the_window_mean_rms_and_successive_grid_distance(report):
    window = report["diagnostics"]["window"]
    assert window["interval"] == [1.25, 2.25]
    # |cos| over a whole beat: mean 2/π, RMS 1/√2, times the amplitude.
    assert window["mean_abs"]["VAL_M"]["normal"] == pytest.approx(
        1.2 * 2 / math.pi, rel=1e-4
    )
    assert window["rms_abs"]["VAL_M"]["normal"] == pytest.approx(
        1.2 / math.sqrt(2), rel=1e-4
    )
    # Coarse (1.0) against medium (1.2): RMS of 0.2·cos over the medium's peak 1.2.
    d = window["distance"]["val"]["coarse-medium"]["normal"]
    assert d == pytest.approx(0.2 / math.sqrt(2) / 1.2, rel=1e-4)
    d = window["distance"]["mref"]["medium-fine"]["chord"]
    assert d == pytest.approx(0.025 / math.sqrt(2) / 1.125, rel=1e-4)


def test_window_distance_calls_distance_with_beat_2(table, monkeypatch):
    calls = []
    real = bp.distance

    def spy(box, ref, beat, coefficient, **kwargs):
        calls.append((beat, len(box), box[beat - 1]["phase"].min()))
        return real(box, ref, beat, coefficient, **kwargs)

    monkeypatch.setattr(rep.bp, "distance", spy)
    window = rep.window_diagnostics(rep.run_frames(_records(), table, refusals={}))
    assert window["distance"]["val"]["coarse-medium"]["normal"] > 0
    window_calls = [c for c in calls if c[0] == 2]
    assert window_calls and all(
        c[2] < 0.001 for c in window_calls
    )  # no start-up row dropped


def test_the_late_half_strokes_are_paired_by_direction(report):
    late = report["diagnostics"]["late"]
    assert set(late) == {"MREF_C", "MREF_M", "VAL_C", "VAL_M"}
    for run in late:
        assert late[run]["1.5/normal"]["late_centre"] == 7.5
        assert late[run]["2.0/chord"]["late_centre"] == 7.0
        assert late[run]["1.5/normal"]["value"] == pytest.approx(0.0, abs=1e-9)
        assert late[run]["1.5/normal"]["flagged"] is False


def test_a_run_too_short_has_no_late_half_stroke():
    runs = tuple(
        mr.RunRow(
            r.name,
            r.kinematics,
            r.dx,
            2.5 if r.name.endswith("_C") else r.stop_time,
            r.host,
        )
        for r in mr.RUN_TABLE
    )
    table = fx.run_table_rows(runs=runs, probes=())
    frames = rep.run_frames(_records(), table, refusals={}, runs=runs, probes=())
    late = rep.late_half_strokes(frames, gci={}, runs=runs)
    assert late["MREF_C"]["1.5/normal"] == {
        "late_centre": None,
        "value": None,
        "flagged": None,
    }
    assert late["MREF_C"]["2.0/normal"]["late_centre"] is None
    assert late["MREF_M"]["1.5/normal"]["late_centre"] == 7.5


def test_the_beat_to_beat_distance(report):
    b2b = report["diagnostics"]["beat_to_beat"]
    assert len(b2b["MREF_C"]["normal"]) == 7  # beats 2..8 against the one before
    assert len(b2b["VAL_F"]["chord"]) == 1  # 2.25 beats: beat 2 only
    assert max(b2b["MREF_C"]["normal"]) == pytest.approx(0.0, abs=1e-9)


def _drifting(table: pd.DataFrame, run: str, per_beat: float) -> pd.DataFrame:
    """``table`` with ``run``'s forces scaled by 1 + per_beat · (whole beats elapsed)."""
    rows = table.copy()
    mine = rows["run"] == run
    factor = 1.0 + per_beat * np.floor(rows.loc[mine, "time"].to_numpy(dtype=float))
    for column in ("Fx", "Fy", "Fz"):
        rows.loc[mine, column] = rows.loc[mine, column].to_numpy(dtype=float) * factor
    return rows


def test_beat_to_beat_compares_successive_beats(table):
    """A run whose amplitude grows each beat has a non-zero D for every pair of beats."""
    frames = rep.run_frames(_records(), _drifting(table, "VAL_C", 0.1), refusals={})
    b2b = rep.beat_to_beat(frames)
    assert len(b2b["VAL_C"]["normal"]) == 7
    assert min(b2b["VAL_C"]["normal"]) > 0.01
    assert max(b2b["VAL_M"]["normal"]) == pytest.approx(0.0, abs=1e-9)


def test_a_late_half_stroke_beyond_the_gci_is_flagged(table):
    frames = rep.run_frames(_records(), _drifting(table, "VAL_C", 0.1), refusals={})
    gci = {"1.5/normal": {"val": 0.01}, "2.0/normal": {"val": 10.0}}
    late = rep.late_half_strokes(frames, gci=gci)
    # Peak 1.1 (τ = 1.5) against 1.7 (τ = 7.5): |1.7 − 1.1| / 1.7 > 0.01.
    assert late["VAL_C"]["1.5/normal"]["value"] == pytest.approx(0.6 / 1.7, rel=1e-6)
    assert late["VAL_C"]["1.5/normal"]["flagged"] is True
    assert late["VAL_C"]["2.0/normal"]["flagged"] is False
    assert late["VAL_C"]["2.0/chord"]["flagged"] is None  # no GCI given for the pair


def test_the_t3c_window_names_a_grader_error(table, monkeypatch):
    def refuse(*args, **kwargs):
        raise ValueError("the triple is degenerate")

    monkeypatch.setattr(rep, "wing_grid_convergence_from_body_forces", refuse)
    t3c = rep.build_report(_records(), table, refusals={})["diagnostics"]["t3c"]
    assert t3c["window_error"] == "the triple is degenerate"
    assert math.isnan(t3c["window"]["normal"]["gci_fine"])


def test_the_t3c_window_truncates_before_the_grader(table, monkeypatch):
    seen = []

    def spy(coarse, medium, fine, **kwargs):
        seen.append(
            ([pd.read_csv(p)["time"].max() for p in (coarse, medium, fine)], kwargs)
        )
        return {
            c: {"gci_fine": 0.1, "observed_order": 1.0}
            for c in ("cf_normal", "cf_chord")
        }

    monkeypatch.setattr(rep, "wing_grid_convergence_from_body_forces", spy)
    out = rep.build_report(_records(), table, refusals={})
    assert len(seen) == 1
    times, kwargs = seen[0]
    assert all(t < 1.0 for t in times) and all(t > 0.99 for t in times)
    assert kwargs == {"f_star": 1.0, "phi_amp_deg": 70.0, "pitch_amp_deg": 45.0}
    t3c = out["diagnostics"]["t3c"]
    assert t3c["window"]["normal"]["gci_fine"] == 0.1
    assert t3c["window_error"] is None
    assert t3c["published_gci_fine"] == {"normal": 0.037, "chord": 0.276}
    # T3c's own half-stroke (τ = 0.5) graded by this pilot's rule.
    half = out["diagnostics"]["beat1_pairs"]["0.5/chord"]
    assert t3c["half_stroke_0.5"]["chord"] == {
        "gci_fine": half["gci_fine"]["val"],
        "p_obs": half["p_obs"]["val"],
    }


def test_the_layer_cells_known_answers():
    """Scenario: Layer cells known answers."""
    layers = rep.layer_cells()
    expected = {
        "mref": ([0.75, 1.50, 3.01], [0.75, 1.49, 2.99]),
        "val": ([1.53, 3.06, 6.12], [0.84, 1.68, 3.36]),
    }
    for k, (stokes, convective) in expected.items():
        assert layers[k]["dx"] == [0.125, 0.0625, 0.03125]
        assert layers[k]["stokes_cells"] == pytest.approx(stokes, abs=0.01)
        assert layers[k]["convective_cells"] == pytest.approx(convective, abs=0.01)


def test_the_timing(report):
    timing = report["diagnostics"]["timing"]
    assert set(timing) == set(NAMES)
    assert timing["VAL_F"] == {
        "seconds_per_step": 0.01,
        "wall_time_s": 100.0,
        "peak_gpu_memory": None,
    }


def test_the_hardware_check_uses_the_first_tenth_of_a_beat(table):
    frames = rep.run_frames(_records(), table, refusals={})
    assert rep.hardware_distance(frames) == {"normal": 0.0, "chord": 0.0}
    # A change at t < 0.05 (phase < PHASE_START) is dropped; one at t = 0.07 is not; one at
    # t ≥ 0.1 in VAL_C is outside the check.
    assert bp.PHASE_START == 0.05
    for step, run, counted in (
        (100, "VAL_C_PROBE", False),
        (280, "VAL_C_PROBE", True),
        (500, "VAL_C", False),
    ):
        changed = {k: v.copy() for k, v in frames.items()}
        f = changed[run]
        f.loc[f["n"] == step, "normal"] += 5.0
        d = rep.hardware_distance(changed)["normal"]
        assert (d > 0) is counted, (step, run)
    # With a probe as long as VAL_C, a change at t = 0.125 in both frames' overlap is still
    # outside the check (t < HARDWARE_WINDOW_END = 0.1), and one at t = 0.07 is inside.
    assert mr.HARDWARE_WINDOW_END == 0.1
    for step, counted in ((500, False), (280, True)):
        changed = {k: v.copy() for k, v in frames.items()}
        changed["VAL_C_PROBE"] = changed["VAL_C"].copy()
        f = changed["VAL_C_PROBE"]
        assert (f["n"] == step).any()
        f.loc[f["n"] == step, "normal"] += 5.0
        d = rep.hardware_distance(changed)["normal"]
        assert (d > 0) is counted, (step, "long probe")


# --------------------------------------------------------------------------- probes

OOM = "amrex::Abort::0::Out of memory, see message above !!!"


@pytest.mark.parametrize(
    ("records", "refusals", "probe", "reason"),
    [
        pytest.param(
            {"VAL_F_PROBE": {"arena_failures": [OOM]}},
            {},
            "VAL_F_PROBE",
            f"the log shows an arena allocation failure: {OOM!r}",
            id="arena",
        ),
        pytest.param(
            {"MREF_F_PROBE": None}, {}, "MREF_F_PROBE", "missing", id="absent"
        ),
        pytest.param(
            {},
            {"VAL_C_PROBE": ["field host is missing"]},
            "VAL_C_PROBE",
            "record refused: field host is missing",
            id="refused",
        ),
        pytest.param(
            {"MREF_F_PROBE": {"dt_min_interior": None}},
            {},
            "MREF_F_PROBE",
            "dt_min_interior None is not ns.fixed_dt 0.00025",
            id="dt",
        ),
    ],
)
def test_an_inadmissible_probe_is_named_and_the_outcome_ignores_it(
    table, records, refusals, probe, reason
):
    """Scenario: Probe admissibility (through the report, from the records)."""
    recs = _records(**{k: v for k, v in records.items() if isinstance(v, dict)})
    for name, v in records.items():
        if v is None:
            del recs[name]
    out = rep.build_report(recs, table, refusals=refusals)
    assert out["probes"][probe] == {"admissible": False, "reasons": [reason]}
    others = {n: p for n, p in out["probes"].items() if n != probe}
    assert all(p["admissible"] for p in others.values()), others
    assert out["outcome"]["outcome"] == mr.AS_RESOLVED_AS_VAL


def test_a_probe_whose_rows_repeat_a_step_names_the_step(table):
    mine = table[table["run"] == "MREF_F_PROBE"]
    rows = pd.concat([table, mine[mine["iStep"] == 200]]).sort_values(
        ["run", "iStep"], kind="stable"
    )
    out = rep.build_report(_records(), rows, refusals={})
    [reason] = out["probes"]["MREF_F_PROBE"]["reasons"]
    assert "[200]" in reason


def test_a_probe_with_no_frame_keeps_its_other_reasons(table):
    rows = table.copy()
    mine = rows.index[rows["run"] == "MREF_F_PROBE"][100:]
    rows.loc[mine, "iStep"] += 1
    recs = _records(MREF_F_PROBE={"dt_min_interior": 0.000227})
    reasons = rep.build_report(recs, rows, refusals={})["probes"]["MREF_F_PROBE"][
        "reasons"
    ]
    assert reasons == [
        "dt_min_interior 0.000227 is not ns.fixed_dt 0.00025",
        "the row at time 0.025 gives step 100, but its iStep is 101",
    ]


def test_a_run_with_no_frame_keeps_its_dt_reason(table):
    rows = table.copy()
    mine = rows.index[rows["run"] == "VAL_M"][100:]
    rows.loc[mine, "iStep"] += 1
    recs = _records(VAL_M={"dt_min_interior": None})
    out = rep.build_report(recs, rows, refusals={})
    assert out["runs"]["VAL_M"]["reasons"] == [
        "the row at time 0.025 gives step 100, but its iStep is 101",
        "dt_min_interior None is not ns.fixed_dt 0.00025",
    ]


def test_the_hardware_probe_is_found_from_the_tables():
    assert rep.hardware_probe().name == "VAL_C_PROBE"
    same_host = tuple(
        mr.ProbeRow(p.name, p.run, p.stop_time, "a5000", p.checks)
        if p.name == "VAL_C_PROBE"
        else p
        for p in mr.PROBE_TABLE
    )
    assert rep.hardware_probe(probes=same_host) is None
    assert all(
        math.isnan(v) for v in rep.hardware_distance({}, probes=same_host).values()
    )


# --------------------------------------------------------------------------- force table


def test_a_raw_csv_with_a_repeated_step_is_refused_by_name(table, tmp_path):
    """The raw path keeps a repeated step, so the report names it as from the table."""
    mine = table[table["run"] == "VAL_M"]
    repeated = pd.concat([mine, mine[mine["iStep"] == 5500]]).sort_values(
        "iStep", kind="stable"
    )
    path = fx.write_csv(
        tmp_path / "VAL_M" / "IB_Particle_1.csv", repeated.drop(columns="run")
    )
    rebuilt = rep.force_table({"VAL_M": path})
    assert len(rebuilt) == len(mine) + 1
    rows = pd.concat([table[table["run"] != "VAL_M"], rebuilt], ignore_index=True)
    out = rep.build_report(_records(), rows, refusals={})
    [reason] = out["outcome"]["reasons"]
    assert reason.startswith("VAL_M: ") and "[5500]" in reason


def test_no_csvs_give_an_empty_table():
    empty = rep.force_table({})
    assert list(empty.columns) == list(rep.TABLE_COLUMNS) and empty.empty


def test_the_report_holds_each_runs_table_hash(report, table, tmp_path):
    assert set(report["table_sha256"]) == set(NAMES)
    path = tmp_path / rep.TABLE_NAME
    rep.write_table(path, table[table["run"] == "VAL_C"])
    assert report["table_sha256"]["VAL_C"] == (
        __import__("hashlib").sha256(path.read_bytes()).hexdigest()
    )


# --------------------------------------------------------------------------- JSON and block


def test_a_nan_report_serialises_and_renders(report, tmp_path):
    """Scenario: A NaN report serialises and renders."""
    nan_report = copy.deepcopy(report)
    nan_report["outcome"] = {"outcome": mr.INCONCLUSIVE, "reasons": ["x"], "pairs": {}}
    nan_report["graded"]["1.5/normal"]["mref"]["gci_fine"] = math.nan
    nan_report["diagnostics"]["pairs"]["1.5/normal"]["gci_fine"]["mref"] = math.nan
    path = tmp_path / "mref_report.json"
    rep.write_report(path, nan_report)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["graded"]["1.5/normal"]["mref"]["gci_fine"] is None
    assert data["diagnostics"]["pairs"]["1.5/normal"]["gci_fine"]["mref"] is None
    block = rep.decision_block(data)
    row = next(line for line in block.splitlines() if line.startswith("| 1.5/normal |"))
    assert "n/a" in row
    assert "INCONCLUSIVE" in block


def test_the_block_names_the_outcome_and_no_hertz(report, tmp_path):
    path = tmp_path / "r.json"
    rep.write_report(path, report)
    block = rep.decision_block(json.loads(path.read_text(encoding="utf-8")))
    assert "AS_RESOLVED_AS_VAL" in block
    assert "Hz" not in block and "hertz" not in block.lower()
    assert block.count("| 1.5/normal |") == 1


def _cli():
    import importlib.util

    script = Path(__file__).resolve().parents[1] / "scripts" / "mosquito_reference.py"
    spec = importlib.util.spec_from_file_location("mosquito_reference_cli", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_decision_check_passes_then_fails_after_one_character(report, tmp_path, capsys):
    """Scenario: The decision block matches the report."""
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    rep.write_report(pilot / rep.REPORT_NAME, report)
    (pilot / rep.DECISION_NAME).write_text(
        f"# Decision\n\n{rep.DECISION_START}\n{rep.DECISION_END}\n", encoding="utf-8"
    )
    cli = _cli()
    assert cli.main(["decision", "--pilot-dir", str(pilot)]) == 0
    assert cli.main(["decision", "--check", "--pilot-dir", str(pilot)]) == 0
    text = (pilot / rep.DECISION_NAME).read_text(encoding="utf-8")
    i = text.index("AS_RESOLVED_AS_VAL")
    (pilot / rep.DECISION_NAME).write_text(
        text[:i] + "B" + text[i + 1 :], encoding="utf-8"
    )
    before = (pilot / rep.DECISION_NAME).read_bytes()
    capsys.readouterr()
    assert cli.main(["decision", "--check", "--pilot-dir", str(pilot)]) == 1
    assert rep.DECISION_NAME in capsys.readouterr().err
    assert (pilot / rep.DECISION_NAME).read_bytes() == before


def test_the_report_regenerates_from_the_written_table(table, tmp_path):
    """The report is rebuilt from the reduced CSV table alone (the results PR's CI check)."""
    path = tmp_path / rep.TABLE_NAME
    rep.write_table(path, table)
    again = rep.read_table(path)
    a = rep.build_report(_records(), table, refusals={})
    b = rep.build_report(_records(), again, refusals={})
    pa, pb = tmp_path / "a.json", tmp_path / "b.json"
    rep.write_report(pa, a)
    rep.write_report(pb, b)
    assert pa.read_bytes() == pb.read_bytes()


def test_a_repeated_step_in_the_table_makes_the_run_inadmissible(table):
    mine = table[table["run"] == "VAL_M"]
    repeated = mine[mine["iStep"] == 5500]
    rows = pd.concat([table, repeated]).sort_values(["run", "iStep"], kind="stable")
    out = rep.build_report(_records(), rows, refusals={})
    assert out["outcome"]["outcome"] == mr.NOT_GRADED
    [reason] = out["outcome"]["reasons"]
    assert reason.startswith("VAL_M: ") and "[5500]" in reason
