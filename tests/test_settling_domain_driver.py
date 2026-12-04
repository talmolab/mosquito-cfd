"""Domain report driver, figure and decision block (add-settling-domain-check 8.1, 8.3, 8.5)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from _domain_tree import build, copy

from mosquito_cfd.force_surrogate import settling_domain_figure as fig
from mosquito_cfd.force_surrogate.settling import TARGETS

REPO = Path(__file__).resolve().parents[1]
STUDY = REPO / "examples" / "settling_check_domain"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def recorder():
    return _load("record_domain_run")


@pytest.fixture(scope="module")
def driver():
    return _load("check_domain_settling")


def _dataset(n_beats: int, ratio: float) -> pd.DataFrame:
    time = np.arange(round(n_beats / 5e-4)) * 5e-4
    phase = np.mod(time, 1.0)
    wingbeat = np.floor(time + 1e-9).astype(np.int64)
    data = {
        "config_name": "cfg",
        "time": time,
        "phase": phase,
        "wingbeat": wingbeat,
        "frequency_fstar": 1.0,
    }
    base = np.sin(2 * np.pi * phase) + 0.3 * np.cos(4 * np.pi * phase)
    for target in TARGETS:
        data[target] = base + 0.05 * ratio ** (wingbeat + 1) * (
            np.cos(2 * np.pi * phase) + 0.5
        )
    return pd.DataFrame(data)


@pytest.fixture(scope="module")
def study_template(tmp_path_factory, recorder):
    """A complete synthetic study: every record and the probe, datasets for both domains."""
    t = build(tmp_path_factory.mktemp("driver_template"))
    recorder._iamrex_label = lambda image: "f93dc794"
    built = {}
    for name in ("current_cfg", "large_cfg", "current_c1_cfg", "probe_large_cfg"):
        built[name], _ = recorder.build_record(
            name=name,
            run_dir=t["runs"] / name,
            repo_root=t["repo"],
            probe=name.startswith("probe"),
        )
    for name, record in built.items():
        folder = t["study"] / ("probes" if name.startswith("probe") else "records")
        folder.mkdir(exist_ok=True)
        (folder / f"{name}.json").write_text(json.dumps(record), encoding="utf-8")
    for grid, name, ratio in (
        ("current", "current_cfg", 0.2),
        ("large", "large_cfg", 0.3),
    ):
        _dataset(12, ratio).to_parquet(
            t["study"] / grid / "dataset.parquet", index=False
        )
        csv_sha = built[name]["force_csv_sha256"]
        (t["study"] / grid / "run_metadata.json").write_text(
            json.dumps({"extraction_inputs": {"csv_sha256": {"cfg": csv_sha}}}),
            encoding="utf-8",
        )
    return t


@pytest.fixture
def s(study_template, tmp_path):
    return copy(study_template, tmp_path / "study")


def _wake(record: dict, flagged: bool = False) -> dict:
    """A carried wake section tied to ``record``: its steps and Header hashes."""
    headers = record["field_output"]["plotfile_header_sha256"]
    frames = [
        {
            "step": int(step),
            "time": int(step) * 5e-4,
            "header_sha256": sha,
            "q_foot": {},
            "q_plane": {},
        }
        for step, sha in sorted(headers.items(), key=lambda kv: int(kv[0]))
    ]
    return {
        "frames": frames,
        "arrivals": {"q_foot": {}, "q_plane": {}},
        "flagged": flagged,
    }


def _fields(s) -> dict:
    """Carried field sections for the synthetic study, tied to its records (its runs are not
    in the real domain pairs, so there is no near-wing section to carry)."""
    records = {
        name: json.loads(
            (s["study"] / "records" / f"{name}.json").read_text(encoding="utf-8")
        )
        for name in ("current_cfg", "large_cfg")
    }
    return {
        "wake_front": {name: _wake(record) for name, record in records.items()},
        "near_wing": {},
    }


def _main(driver, s, *extra):
    return driver.main(
        [
            "--study-dir",
            str(s["study"]),
            "--repo-root",
            str(s["repo"]),
            "--git-commit",
            "d" * 40,
            *extra,
        ]
    )


def _write_committed(s, fields):
    (s["study"] / "domain_report.json").write_text(
        json.dumps({"reported": fields}), encoding="utf-8"
    )


# ----------------------------------------------------------------- the driver (8.1)


def test_report_labels_settling_as_192s_and_carries_fields_byte_for_byte(driver, s):
    fields = _fields(s)
    _write_committed(s, fields)
    _main(driver, s)
    raw = (s["study"] / "domain_report.json").read_bytes()
    assert b"\r" not in raw and b"Infinity" not in raw and b"NaN" not in raw
    report = json.loads(raw)
    assert report["settling"]["label"] == "#192's constants, pre-registration and rule"
    assert report["settling"]["decision_label"] == "#192's rule applied to these runs"
    assert (
        report["settling"]["preregistration_sha256"]
        != report["study_preregistration_sha256"]
    )
    assert report["study_constants"]["N_WINGBEATS"] == 12.0
    assert report["reported"]["part_of_outcome"] is False
    assert report["reported"]["wake_front"] == fields["wake_front"]
    assert report["reported"]["near_wing"] == fields["near_wing"]
    assert report["precedence"] == []


@pytest.mark.parametrize("where", ["hash", "no_frames", "no_section"])
def test_a_missing_or_malformed_carried_hash_fails(driver, s, where, capsys):
    fields = _fields(s)
    if where == "hash":
        fields["wake_front"]["large_cfg"]["frames"][0]["header_sha256"] = "xyz"
    elif where == "no_frames":
        fields["wake_front"]["large_cfg"]["frames"] = []
    else:
        del fields["wake_front"]["current_cfg"]
    _write_committed(s, fields)
    before = (s["study"] / "domain_report.json").read_bytes()
    assert _main(driver, s) == 1
    want = {
        "hash": "not a SHA-256",
        "no_frames": "no frames",
        "no_section": "no frames",
    }[where]
    assert want in capsys.readouterr().out
    assert (s["study"] / "domain_report.json").read_bytes() == before


def test_a_missing_record_exits_non_zero_and_writes_nothing(driver, s, capsys):
    (s["study"] / "records" / "large_cfg.json").unlink()
    assert _main(driver, s) == 1
    assert "records/large_cfg.json is missing" in capsys.readouterr().out
    assert not (s["study"] / "domain_report.json").exists()


def test_an_invalid_probe_exits_non_zero_and_writes_nothing(driver, s, capsys):
    path = s["study"] / "probes" / "probe_large_cfg.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["field_output"]["plotfiles"] -= 1
    path.write_text(json.dumps(record), encoding="utf-8")
    assert _main(driver, s) == 1
    assert "probes/probe_large_cfg.json" in capsys.readouterr().out
    assert not (s["study"] / "domain_report.json").exists()


def test_a_stop_outcome_on_a_complete_report_still_writes_it(driver, s):
    _write_committed(s, _fields(s))
    # The synthetic study has one configuration, not the three the rule needs: row 1 stops.
    code = _main(driver, s)
    report = json.loads((s["study"] / "domain_report.json").read_text(encoding="utf-8"))
    assert report["outcome"]["action"] == "stop" and report["outcome"]["row"] == 1
    assert report["status"] == "complete" and code == 0


def test_a_failed_control_reports_and_exits_non_zero(driver, s):
    _write_committed(s, _fields(s))
    path = s["study"] / "records" / "current_cfg.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["controls"]["C5"]["passed"] = False
    path.write_text(json.dumps(record), encoding="utf-8")
    assert _main(driver, s) == 1
    report = json.loads((s["study"] / "domain_report.json").read_text(encoding="utf-8"))
    assert report["status"] == "control_failed"
    assert report["outcome"]["action"] == "stop"


# ----------------------------------------------------------------- the figure (8.3)


def _report_for_figure(driver, s):
    _write_committed(s, _fields(s))
    _main(driver, s)
    return json.loads((s["study"] / "domain_report.json").read_text(encoding="utf-8"))


def test_figure_sidecars_hash_the_figure_and_every_input(driver, s):
    _report_for_figure(driver, s)
    payload = fig.write_domain_figure(s["study"], s["study"], git_commit="e" * 40)
    png = (s["study"] / "domain_figure.png").read_bytes()
    assert payload["figure_sha256"] == hashlib.sha256(png).hexdigest()
    inputs = payload["inputs_sha256"]
    assert set(inputs) == {
        "domain_report.json",
        "current/dataset.parquet",
        "large/dataset.parquet",
    }
    for rel, sha in inputs.items():
        assert sha == hashlib.sha256((s["study"] / rel).read_bytes()).hexdigest()
    assert set(payload["runs"]) == {"current_cfg", "large_cfg"}


def test_a_report_that_disagrees_with_the_data_stops_the_figure(driver, s):
    report = _report_for_figure(driver, s)
    report["settling"]["runs"]["current_cfg"]["targets"]["CF_z"]["steps"]["9"] *= 1.5
    (s["study"] / "domain_report.json").write_text(json.dumps(report), encoding="utf-8")
    script = _load("make_domain_figure")
    assert script.main(["--study-dir", str(s["study"])]) == 1
    assert not (s["study"] / "domain_figure.png").exists()
    assert not (s["study"] / "domain_figure_metrics.json").exists()


# ----------------------------------------------------------------- the decision block (8.5)


def _outcome_report(**overrides):
    outcome = {
        "action": "keep_two_beat_corpora",
        "n": None,
        "headline_verdict": "not_shown",
        "run": "current_s35_f085_p30",
        "confinement_biased": [],
    }
    outcome.update(overrides)
    return {"outcome": outcome}


def _decision(**fields):
    base = {
        "action": "keep_two_beat_corpora",
        "n": "none",
        "s55_verdict": "not_shown",
        "deciding_run": "current_s35_f085_p30",
        "confinement_biased": "none",
    }
    base.update(fields)
    body = "\n".join(f"{k}: {v}" for k, v in base.items())
    return f"# Decision\n\n<!-- domain-decision:start -->\n```\n{body}\n```\n<!-- domain-decision:end -->\n"


def test_an_agreeing_decision_block_passes():
    assert fig.decision_problems(_decision(), _outcome_report()) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("action", "regenerate_current_domain_needs_cost_approval"),
        ("n", "10"),
        ("s55_verdict", "domain_effect"),
        ("deciding_run", "large_s35_f085_p30"),
        ("confinement_biased", "s55_f115_p30"),
    ],
)
def test_a_disagreeing_decision_block_names_the_field(field, value):
    problems = fig.decision_problems(_decision(**{field: value}), _outcome_report())
    assert len(problems) == 1 and problems[0].startswith(f"{field}:")


def test_the_committed_decision_agrees_with_the_report():
    decision = STUDY / "DECISION.md"
    if not decision.exists():
        pytest.skip("no DECISION.md yet (written in the results PR)")
    report = json.loads((STUDY / "domain_report.json").read_text(encoding="utf-8"))
    assert fig.decision_problems(decision.read_text(encoding="utf-8"), report) == []


def test_a_regenerate_decision_must_state_the_fine_grid_confirmation():
    report = _outcome_report(action="regenerate_large_domain_needs_cost_approval", n=10)
    text = _decision(action="regenerate_large_domain_needs_cost_approval", n="10")
    assert any("fine-grid" in p for p in fig.decision_problems(text, report))
    text += "\nFine-grid confirmation: N is confirmed on the fine grid first.\n"
    assert fig.decision_problems(text, report) == []


def test_a_flagged_wake_must_be_stated_beside_its_run():
    report = {
        **_outcome_report(),
        "wake_flags": {"large_s55_f115_p30": True, "large_s35_f085_p30": False},
    }
    problems = fig.decision_problems(_decision(), report)
    assert problems == [
        "DECISION.md does not state the wake flag of large_s55_f115_p30"
    ]
    text = (
        _decision()
        + "\nWake flag: large_s55_f115_p30's front reached 13.94 before beat 12.\n"
    )
    assert fig.decision_problems(text, report) == []


def test_a_fence_with_a_language_tag_is_read():
    text = _decision().replace("```\naction", "```text\naction")
    assert fig.decision_problems(text, _outcome_report()) == []


def test_precedence_is_checked_before_any_plotfile_is_read(
    driver, s, capsys, monkeypatch
):
    (s["study"] / "records" / "large_cfg.json").unlink()
    monkeypatch.setattr(
        driver,
        "compute_field_sections",
        lambda *a, **k: pytest.fail("read plotfiles before checking precedence"),
    )
    assert _main(driver, s, "--field-root", str(s["root"] / "nowhere")) == 1
    assert "records/large_cfg.json is missing" in capsys.readouterr().out
    assert not (s["study"] / "domain_report.json").exists()


def test_a_stale_carried_section_fails(driver, s, capsys):
    fields = _fields(s)
    fields["wake_front"]["large_cfg"]["frames"][3]["header_sha256"] = "e" * 64
    _write_committed(s, fields)
    assert _main(driver, s) == 1
    assert "differs from the record's" in capsys.readouterr().out


def test_a_carried_section_with_other_steps_fails(driver, s, capsys):
    fields = _fields(s)
    fields["wake_front"]["current_cfg"]["frames"].pop()
    _write_committed(s, fields)
    assert _main(driver, s) == 1
    assert "not the plotfile steps its record lists" in capsys.readouterr().out


def test_decision_checks_are_not_fooled_by_negation_or_prefixes():
    report = {
        **_outcome_report(action="regenerate_large_domain_needs_cost_approval", n=10),
        "wake_flags": {"large_s5": True},
    }
    text = _decision(action="regenerate_large_domain_needs_cost_approval", n="10")
    text += "\nNo fine grid check is needed.\nThere is no wake flag on large_s55_f115_p30.\n"
    problems = fig.decision_problems(text, report)
    assert any("fine-grid" in p for p in problems)
    assert any("wake flag of large_s5" in p for p in problems)


def test_the_domain_figure_records_a_dirty_tree(driver, s):
    _write_committed(s, _fields(s))
    _main(driver, s)
    fig.write_domain_figure(s["study"], s["study"], git_commit="e" * 40, git_dirty=True)
    meta = json.loads(
        (s["study"] / "domain_figure_run_metadata.json").read_text(encoding="utf-8")
    )
    assert meta["git_commit"] == "e" * 40 and meta["git_dirty"] is True
