"""Tests for force_surrogate.acceptance_gate (TDD, design.md D6).

Cluster-free: builds a minimal 2-config synthetic corpus tree (manifest, decks, force CSVs,
per-config metadata, provenance) per test, precisely controlling one failure mode at a time.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pytest
from _json_payloads import FIVE, UNPARSEABLE_THREE

from mosquito_cfd.force_surrogate.acceptance_gate import (
    record_check_result,
    run_acceptance_gate,
)

# A minimal deck: only the keys extraction reads. The CSVs below write X,Y,Z = 0.
_DECK_TEXT = (
    "particle_inputs.x = 0.0\nparticle_inputs.y = 0.0\nparticle_inputs.z = 0.0\n"
    "particle_inputs.hinge_x = 0.0\nparticle_inputs.hinge_y = -1.5\n"
    "particle_inputs.hinge_z = 0.0\n"
)

_IB_HEADER = "iStep,time,X,Y,Z,Vx,Vy,Vz,Rx,Ry,Rz,Fx,Fy,Fz,Mx,My,Mz,Fcpx,Fcpy,Fcpz,Tcpx,Tcpy,Tcpz,SumUx,SumUy,SumUz,SumTx,SumTy,SumTz"


def _write_csv(
    path: Path,
    *,
    n_rows: int,
    cf_x_pattern: str,
    settled_fx_override: np.ndarray | None = None,
) -> None:
    """Write a force CSV whose Fx values give a controlled settled-beat (wingbeat>=1) CF_x
    pattern -- the pattern applies specifically to the wingbeat>=1 subset, not the whole series,
    since that is what the symmetry check actually measures.

    Config kinematics are fixed (stroke=35, f*=0.85, pitch=30) across all tests, so f_ref is
    constant and CF_x is proportional to Fx -- the settled-beat ratio |mean CF_x|/max|CF_x| is
    scale-invariant, so a target ratio can be built directly from raw Fx values (as
    ``settled_fx_override``) without knowing f_ref.
    """
    # "never_settles" uses a short time range so every row stays wingbeat=0 (t*0.85 < 1
    # throughout) -- the run never reaches a settled beat at all.
    span = 0.5 if cf_x_pattern == "never_settles" else 2.5
    times = [(i + 1) * (span / n_rows) for i in range(n_rows)]
    wingbeats = [int(t * 0.85) for t in times]
    settled_idx = [i for i, wb in enumerate(wingbeats) if wb >= 1]
    n_settled = len(settled_idx)
    if settled_fx_override is not None:
        assert len(settled_fx_override) == n_settled, (
            f"settled_fx_override has {len(settled_fx_override)} values but "
            f"n_rows={n_rows} produces {n_settled} settled-beat rows"
        )
        settled_fx = settled_fx_override
    elif cf_x_pattern == "symmetric":
        settled_fx = np.linspace(-100.0, 100.0, n_settled)  # symmetric around 0
    elif cf_x_pattern == "truncated":
        settled_fx = np.linspace(
            50.0, 100.0, n_settled
        )  # all positive -> large mean/peak
    elif cf_x_pattern == "never_settles":
        settled_fx = np.zeros(n_settled)  # n_settled == 0; no settled-beat data at all
    else:
        raise ValueError(cf_x_pattern)

    fx = np.zeros(n_rows)
    fx[settled_idx] = settled_fx
    lines = [_IB_HEADER]
    for i in range(n_rows):
        row = [0] * 29
        row[0] = i
        row[1] = times[i]
        row[11] = fx[i]
        lines.append(",".join(str(v) for v in row))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _make_corpus(
    tmp_path: Path,
    *,
    n_rows: int = 10,
    cf_x_pattern: str = "symmetric",
    settled_fx_override: np.ndarray | None = None,
    interior_dt_below_nominal: bool = False,
    field_capture: bool = False,
    field_capture_plot_int: int = 100,
    cc_f1: dict
    | None = "unset",  # "unset" sentinel distinguishes from an explicit None
) -> dict:
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()
    config_name = "s35_f085_p30"
    manifest = {
        "configs": [
            {
                "index": 0,
                "name": config_name,
                "stroke_amp_deg": 35.0,
                "frequency_fstar": 0.85,
                "pitch_amp_deg": 30.0,
                "reynolds": 42.0,
                "split": "train",
                "max_step": n_rows,
                "input_file": f"inputs/inputs.3d.{config_name}",
            }
        ]
    }
    manifest_path = corpus_dir / "sweep_manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    # The extractor reads the moment reference point from each config's deck.
    deck_path = corpus_dir / "inputs" / f"inputs.3d.{config_name}"
    deck_path.parent.mkdir()
    deck_path.write_text(_DECK_TEXT, encoding="utf-8")

    csv_path = corpus_dir / f"forces_{config_name}.csv"
    _write_csv(
        csv_path,
        n_rows=n_rows,
        cf_x_pattern=cf_x_pattern,
        settled_fx_override=settled_fx_override,
    )

    metadata_path = corpus_dir / f"run_metadata_{config_name}.json"
    metadata_path.write_text(
        json.dumps(
            {
                "interior_dt_below_nominal": interior_dt_below_nominal,
                "realized_dt": {"min": 3e-4 if interior_dt_below_nominal else 5e-4},
            }
        ),
        encoding="utf-8",
    )

    provenance: dict = {}
    if field_capture:
        provenance["field_capture"] = {
            "plot_int": field_capture_plot_int,
            "init_iter": 2,
        }
    if cc_f1 != "unset":
        provenance["cluster_run"] = {"cc_f1": cc_f1}
    provenance_path = corpus_dir / "sweep_provenance.json"
    provenance_path.write_text(json.dumps(provenance), encoding="utf-8")

    return {
        "manifest_path": manifest_path,
        "csv_paths": {config_name: csv_path},
        "run_metadata_paths": {config_name: metadata_path},
        "provenance_path": provenance_path,
        "config_name": config_name,
        "deck_path": deck_path,
    }


def test_healthy_corpus_passes(tmp_path):
    c = _make_corpus(tmp_path)
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert result.passed, result.failures


def test_cfl_limited_config_fails(tmp_path):
    c = _make_corpus(tmp_path, interior_dt_below_nominal=True)
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any("CFL-limited" in f for f in result.failures)
    # Scenario "A CFL-limited config fails the gate": it names the config and its minimum dt.
    (cfl,) = [f for f in result.failures if "CFL-limited" in f]
    assert c["config_name"] in cfl and "0.0003" in cfl


def test_cfl_limited_config_with_nonzero_in_tolerance_ratio_fails(tmp_path):
    """A CFL-limited config the symmetry check cannot see still fails, on the timestep check.

    Scenario "A sufficiently truncated config fails the normalized symmetry check", its And: a
    mild truncation can stay within the symmetry tolerance, so the observed-timestep check is the
    defence. The ratio is non-zero but in tolerance; rows equal max_step, so only the CFL check
    fires. (_make_corpus's default pattern has a ratio of ~0, too trivial to show this.)
    """
    from mosquito_cfd.force_surrogate.corpus_guards import SYMMETRY_RATIO_TOLERANCE

    settled_fx = np.linspace(-100.0, 100.0, 6) + 0.8
    # The settled-beat ratio is scale-invariant in Fx (see _write_csv), so compute it here.
    ratio = abs(settled_fx.mean()) / np.abs(settled_fx).max()
    assert 0 < ratio < SYMMETRY_RATIO_TOLERANCE  # non-vacuous precondition
    c = _make_corpus(
        tmp_path, settled_fx_override=settled_fx, interior_dt_below_nominal=True
    )
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert len(result.failures) == 1, result.failures
    (only,) = result.failures
    assert "CFL-limited" in only
    assert c["config_name"] in only and "0.0003" in only


def test_row_count_mismatch_fails(tmp_path):
    """Manifest claims max_step=10 but the CSV only has 8 rows -- recomputed, not trusted."""
    c = _make_corpus(tmp_path, n_rows=8)
    manifest = json.loads(c["manifest_path"].read_text(encoding="utf-8"))
    manifest["configs"][0]["max_step"] = 10
    c["manifest_path"].write_text(json.dumps(manifest), encoding="utf-8")

    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any("row count" in f for f in result.failures)


def test_ratio_just_under_tolerance_passes(tmp_path):
    """Boundary-value test (review round 1 on PR #97): SYMMETRY_RATIO_TOLERANCE=0.012 is a
    tight, load-bearing constant, but every prior test exercised only far-field healthy/
    truncated cases. n_rows=2 puts both rows in the settled beat; [1.0, -0.9762] gives ratio
    0.0119/1.0 = 0.0119, just under tolerance."""
    c = _make_corpus(tmp_path, n_rows=2, settled_fx_override=np.array([1.0, -0.9762]))
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert result.passed, result.failures


def test_ratio_just_over_tolerance_fails(tmp_path):
    """[1.0, -0.9758] gives ratio 0.0121/1.0 = 0.0121, just over tolerance."""
    c = _make_corpus(tmp_path, n_rows=2, settled_fx_override=np.array([1.0, -0.9758]))
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any("symmetry ratio" in f for f in result.failures)


def test_truncated_config_fails_the_symmetry_check(tmp_path):
    c = _make_corpus(tmp_path, cf_x_pattern="truncated")
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any("symmetry ratio" in f for f in result.failures)


def test_config_with_no_settled_beat_rows_fails_rather_than_being_silently_skipped(
    tmp_path,
):
    """The single worst truncation case (never reaches wingbeat>=1) must be flagged, not
    silently absent from the symmetry-ratio dict -- review round 1 on PR #97."""
    c = _make_corpus(tmp_path, cf_x_pattern="never_settles")
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any("no settled-beat" in f for f in result.failures)


def test_missing_cc_f1_result_fails_a_field_capture_corpus(tmp_path):
    c = _make_corpus(tmp_path, field_capture=True, cc_f1="unset")
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any("CC-F1" in f for f in result.failures)


def test_present_passing_cc_f1_result_does_not_fail_the_gate(tmp_path):
    c = _make_corpus(
        tmp_path,
        field_capture=True,
        cc_f1={
            "plotfile": "plt00100",
            "x_velocity_min": -2.3,
            "x_velocity_max": 10.3,
            "verdict": "pass",
        },
    )
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert result.passed, result.failures


def test_partial_mid_sweep_cc_f1_does_not_satisfy_the_gate(tmp_path):
    """A cluster_run record whose only evidence is a partial mid-sweep check does not satisfy
    the post-run gate."""
    c = _make_corpus(
        tmp_path,
        field_capture=True,
        cc_f1={"plotfile": "plt00100", "verdict": "pass", "partial": True},
    )
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any("partial" in f for f in result.failures)


def test_non_field_capture_corpus_does_not_require_cc_f1(tmp_path):
    c = _make_corpus(tmp_path, field_capture=False, cc_f1="unset")
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert result.passed, result.failures


def test_init_iter_only_field_capture_dict_does_not_require_cc_f1(tmp_path):
    """A `field_capture` dict is written whenever `plot_int != -1 OR init_iter is not None`
    (sweep.py), including the case where only `init_iter` is set and `plot_int` is left at -1
    (no plotfiles are ever produced). The gate must not require a CC-F1 result such a corpus can
    never have -- review round 1 on PR #97: `is_field_capture` tested dict truthiness, not
    whether the dict's own `plot_int` actually indicates plotfile output."""
    c = _make_corpus(
        tmp_path, field_capture=True, field_capture_plot_int=-1, cc_f1="unset"
    )
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert result.passed, result.failures


def test_null_field_capture_value_does_not_crash_the_gate(tmp_path):
    """`{"field_capture": null}` is valid JSON a hand-edit of `sweep_provenance.json` could
    easily produce (the key present, explicitly null, rather than absent). `dict.get(key,
    default)` only substitutes `default` when the key is ABSENT, so `.get("field_capture",
    {})` returns `None` here, and `.get("plot_int", -1)` on `None` raises `AttributeError` --
    review round 2 on PR #97, the exact 'trust untrusted hand-edited input' failure class this
    module otherwise defends against everywhere else."""
    c = _make_corpus(tmp_path, field_capture=False, cc_f1="unset")
    provenance = json.loads(c["provenance_path"].read_text(encoding="utf-8"))
    provenance["field_capture"] = None
    c["provenance_path"].write_text(json.dumps(provenance), encoding="utf-8")

    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert result.passed, result.failures


def test_gate_recomputes_row_count_rather_than_trusting_metadata(tmp_path):
    """The self-certification guard: even if run_metadata's own claims look fine, the gate's row
    count comes from re-reading the raw CSV, not from any metadata field."""
    c = _make_corpus(tmp_path, n_rows=8)
    manifest = json.loads(c["manifest_path"].read_text(encoding="utf-8"))
    manifest["configs"][0]["max_step"] = 10
    c["manifest_path"].write_text(json.dumps(manifest), encoding="utf-8")
    # Hand-edit the metadata to claim everything is fine -- the gate must not be fooled, because
    # it never reads a row count FROM the metadata at all.
    metadata = json.loads(
        c["run_metadata_paths"]["s35_f085_p30"].read_text(encoding="utf-8")
    )
    metadata["interior_dt_below_nominal"] = False
    metadata["timing"] = {"timesteps": 10}  # a lie
    c["run_metadata_paths"]["s35_f085_p30"].write_text(
        json.dumps(metadata), encoding="utf-8"
    )

    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any("row count" in f for f in result.failures)


def test_missing_run_metadata_file_fails(tmp_path):
    c = _make_corpus(tmp_path)
    c["run_metadata_paths"]["s35_f085_p30"].unlink()
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed


# ---------------------------------------------------------------------------
# Malformed JSON must raise a clear, file-identified error (review round 1 on PR #97) --
# not a raw, contextless json.JSONDecodeError with no indication of which of the (up to 29)
# files it choked on.
# ---------------------------------------------------------------------------


def test_malformed_manifest_json_raises_clear_file_identified_error(tmp_path):
    c = _make_corpus(tmp_path)
    c["manifest_path"].write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape(str(c["manifest_path"]))):
        run_acceptance_gate(
            manifest_path=c["manifest_path"],
            csv_paths=c["csv_paths"],
            run_metadata_paths=c["run_metadata_paths"],
            provenance_path=c["provenance_path"],
        )


def test_malformed_provenance_json_raises_clear_file_identified_error(tmp_path):
    c = _make_corpus(tmp_path)
    c["provenance_path"].write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape(str(c["provenance_path"]))):
        run_acceptance_gate(
            manifest_path=c["manifest_path"],
            csv_paths=c["csv_paths"],
            run_metadata_paths=c["run_metadata_paths"],
            provenance_path=c["provenance_path"],
        )


def test_malformed_run_metadata_json_raises_clear_file_identified_error(tmp_path):
    c = _make_corpus(tmp_path)
    metadata_path = c["run_metadata_paths"]["s35_f085_p30"]
    metadata_path.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape(str(metadata_path))):
        run_acceptance_gate(
            manifest_path=c["manifest_path"],
            csv_paths=c["csv_paths"],
            run_metadata_paths=c["run_metadata_paths"],
            provenance_path=c["provenance_path"],
        )


# harden-json-loader (#175): every content failure of every JSON file the gate reads is exactly a
# ValueError naming the path -- never RecursionError, a bare UnicodeDecodeError, an unlabelled
# digit-limit ValueError, or AttributeError/TypeError from a non-object top level.


def _gate_error(c: dict) -> BaseException:
    with pytest.raises(BaseException) as excinfo:
        run_acceptance_gate(
            manifest_path=c["manifest_path"],
            csv_paths=c["csv_paths"],
            run_metadata_paths=c["run_metadata_paths"],
            provenance_path=c["provenance_path"],
        )
    return excinfo.value


@pytest.mark.parametrize("case", list(FIVE))
def test_gate_rejects_unparseable_provenance(tmp_path, case):
    c = _make_corpus(tmp_path)
    c["provenance_path"].write_bytes(FIVE[case])
    err = _gate_error(c)
    assert type(err) is ValueError, repr(err)[:200]
    assert str(err).startswith(f"sweep provenance {c['provenance_path']} "), str(err)[
        :200
    ]


@pytest.mark.parametrize("case", ["deep_nesting", "int_digit_limit"])
def test_gate_rejects_unparseable_run_metadata(tmp_path, case):
    c = _make_corpus(tmp_path)
    metadata_path = c["run_metadata_paths"][c["config_name"]]
    metadata_path.write_bytes(FIVE[case])
    err = _gate_error(c)
    assert type(err) is ValueError, repr(err)[:200]
    assert str(err).startswith(
        f"run_metadata file {metadata_path} is not valid JSON: "
    ), str(err)[:200]


@pytest.mark.parametrize("case", list(FIVE))
def test_gate_manifest_errors_are_the_shared_readers(tmp_path, case):
    c = _make_corpus(tmp_path)
    path = c["manifest_path"]
    path.write_bytes(FIVE[case])
    err = _gate_error(c)
    assert type(err) is ValueError, repr(err)[:200]
    if case in UNPARSEABLE_THREE:
        assert str(err).startswith(f"sweep manifest {path} "), str(err)[:200]
    else:
        assert str(err) == (  # case is "list" or "int", the Python type name
            f"manifest {path} top level is a {case}, not an object; "
            "not a sweep manifest"
        )


@pytest.mark.parametrize(
    ("data", "expected"),
    [(b"\xff\xfe{", "is not UTF-8"), (b"[]", "is a JSON list, not an object")],
    ids=["non_utf8", "list"],
)
def test_gate_reports_extraction_errors_for_bad_run_metadata(tmp_path, data, expected):
    c = _make_corpus(tmp_path)
    c["run_metadata_paths"][c["config_name"]].write_bytes(data)
    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any(c["config_name"] in f and expected in f for f in result.failures), (
        result.failures
    )


# ---------------------------------------------------------------------------
# record_check_result
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("case", list(FIVE))
def test_record_check_result_rejects_unparseable_provenance(tmp_path, case):
    provenance_path = tmp_path / "sweep_provenance.json"
    provenance_path.write_bytes(FIVE[case])
    with pytest.raises(BaseException) as excinfo:
        record_check_result(provenance_path, "cc_f1", verdict="pass")
    err = excinfo.value
    assert type(err) is ValueError, repr(err)[:200]
    assert str(err).startswith(f"sweep provenance {provenance_path} "), str(err)[:200]
    assert provenance_path.read_bytes() == FIVE[case]


def test_record_check_result_creates_missing_parent_directory(tmp_path):
    """`record_check_result` gained a `provenance_path.parent.mkdir(parents=True,
    exist_ok=True)` in review round 1's fix commit (not called out in that commit's message) --
    pinning it explicitly here (review round 2 on PR #97). Without it, writing to a
    not-yet-created corpus directory raises `FileNotFoundError`."""
    provenance_path = tmp_path / "not_yet_created" / "sweep_provenance.json"
    assert not provenance_path.parent.exists()

    record_check_result(provenance_path, "cc_f1", verdict="pass")

    written = json.loads(provenance_path.read_text(encoding="utf-8"))
    assert written["cluster_run"]["cc_f1"]["verdict"] == "pass"


def test_record_check_result_persists_cc_f1(tmp_path):
    provenance_path = tmp_path / "sweep_provenance.json"
    provenance_path.write_text(
        json.dumps({"field_capture": {"plot_int": 100}}), encoding="utf-8"
    )

    record_check_result(
        provenance_path,
        "cc_f1",
        plotfile="plt00100",
        x_velocity_min=-2.3,
        x_velocity_max=10.3,
        verdict="pass",
    )

    written = json.loads(provenance_path.read_text(encoding="utf-8"))
    assert written["cluster_run"]["cc_f1"]["verdict"] == "pass"
    assert written["cluster_run"]["cc_f1"]["x_velocity_max"] == 10.3
    assert written["field_capture"]["plot_int"] == 100  # existing content preserved


def test_record_check_result_records_parallelism_and_deadline(tmp_path):
    provenance_path = tmp_path / "sweep_provenance.json"
    provenance_path.write_text("{}", encoding="utf-8")

    record_check_result(
        provenance_path, "orchestration", parallelism=3, active_deadline_seconds=98280
    )

    written = json.loads(provenance_path.read_text(encoding="utf-8"))
    assert written["cluster_run"]["orchestration"]["parallelism"] == 3
    assert written["cluster_run"]["orchestration"]["active_deadline_seconds"] == 98280


def test_record_check_result_accumulates_multiple_checks(tmp_path):
    provenance_path = tmp_path / "sweep_provenance.json"
    provenance_path.write_text("{}", encoding="utf-8")

    record_check_result(provenance_path, "cc_f1", verdict="pass")
    record_check_result(provenance_path, "orchestration", parallelism=3)

    written = json.loads(provenance_path.read_text(encoding="utf-8"))
    assert "cc_f1" in written["cluster_run"]
    assert "orchestration" in written["cluster_run"]


# ---------------------------------------------------------------------------
# Moment-reference extraction errors surface as gate failures, not tracebacks
# (fix-moment-reference-hinge task 13c)
# ---------------------------------------------------------------------------


def _rewrite_csv(csv_path: Path, transform) -> None:
    import pandas as pd

    df = pd.read_csv(csv_path)
    transform(df).to_csv(csv_path, index=False)


def _moved_origin(df):
    df["Y"] = df["Y"].astype(float)
    df.loc[df.index[-1], "Y"] = 1e-9
    return df


@pytest.mark.parametrize(
    ("breakage", "expected"),
    [
        ("missing_deck", "not found"),
        ("no_origin_columns", "'X'"),
        ("moving_origin", "not constant"),
    ],
)
def test_extraction_errors_become_gate_failures_not_tracebacks(
    tmp_path, breakage, expected
):
    """`run_acceptance_gate` returns `GateResult(passed=False, failures)` rather than raising
    when extraction rejects a config's deck or moment origin -- the gate enumerates, and the
    new extraction `ValueError`s would otherwise turn it into a traceback."""
    c = _make_corpus(tmp_path)
    csv_path = c["csv_paths"][c["config_name"]]
    if breakage == "missing_deck":
        c["deck_path"].unlink()
    elif breakage == "no_origin_columns":
        _rewrite_csv(csv_path, lambda df: df.drop(columns=["X", "Y", "Z"]))
    else:
        _rewrite_csv(csv_path, _moved_origin)

    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths=c["run_metadata_paths"],
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any(c["config_name"] in f and expected in f for f in result.failures), (
        result.failures
    )


def test_gate_reconciles_decks_against_its_own_run_metadata_paths(tmp_path):
    """The deck-hash check must read the metadata files the gate was given, not assume they
    sit beside the manifest. Otherwise metadata stored elsewhere silently leaves every deck
    "unverified" and an edited deck passes the gate."""
    c = _make_corpus(tmp_path)
    elsewhere = tmp_path / "metadata_elsewhere"
    elsewhere.mkdir()
    moved = elsewhere / c["run_metadata_paths"][c["config_name"]].name
    c["run_metadata_paths"][c["config_name"]].rename(moved)
    moved.write_text(
        json.dumps({"interior_dt_below_nominal": False, "deck_sha256": "0" * 64}),
        encoding="utf-8",
    )

    result = run_acceptance_gate(
        manifest_path=c["manifest_path"],
        csv_paths=c["csv_paths"],
        run_metadata_paths={c["config_name"]: moved},
        provenance_path=c["provenance_path"],
    )
    assert not result.passed
    assert any("deck_sha256" in f and c["config_name"] in f for f in result.failures)


@pytest.mark.parametrize(
    ("original", "verdict", "error"),
    [
        (b'{"a": "\\ud800"}', "pass", UnicodeEncodeError),
        (b'{"x": 1}', object(), TypeError),
    ],
)
def test_record_check_result_preserves_bytes_on_serialization_error(
    tmp_path, original, verdict, error
):
    path = tmp_path / "sweep_provenance.json"
    path.write_bytes(original)
    with pytest.raises(error):
        record_check_result(path, "cc_f1", verdict=verdict)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_record_check_result_preserves_format(tmp_path):
    path = tmp_path / "sweep_provenance.json"
    path.write_bytes(b'{"z": 1}')
    path.chmod(0o640)
    record_check_result(path, "cc_f1", verdict="réussi")
    assert path.stat().st_mode & 0o777 == 0o640
    assert (
        path.read_bytes()
        == (
            '{\n  "cluster_run": {\n    "cc_f1": {\n      "verdict": "réussi"\n    }\n  },\n'
            '  "z": 1\n}\n'
        ).encode()
    )


def test_record_check_result_cleans_up_on_replace_failure(tmp_path, monkeypatch):
    path = tmp_path / "sweep_provenance.json"
    original = b'{"cluster_run": {"earlier": {}}}'
    path.write_bytes(original)

    def fail_replace(src, dst):
        assert Path(src).parent == path.parent
        assert Path(dst) == path
        raise OSError("replace failed")

    monkeypatch.setattr("os.replace", fail_replace)
    with pytest.raises(OSError, match="replace failed"):
        record_check_result(path, "cc_f1", verdict="pass")
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]
