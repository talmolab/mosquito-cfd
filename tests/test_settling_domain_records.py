"""Domain-study records, controls and precedence (add-settling-domain-check tasks 4.1 and 5.1).

Everything runs on a synthetic repository-shaped tree (``tests/_domain_tree.py``), so CI needs
no CFD output. The settling module is used unchanged.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from _domain_tree import IMAGE, build, copy, git, write_log

from mosquito_cfd.force_surrogate import settling_domain as sd
from mosquito_cfd.force_surrogate.metadata_capture import parse_deck
from mosquito_cfd.force_surrogate.settling import (
    build_settling_report,
    validate_run_record,
)

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "record_domain_run.py"


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    return build(tmp_path_factory.mktemp("domain_template"))


@pytest.fixture
def t(template, tmp_path):
    return copy(template, tmp_path / "tree")


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("record_domain_run", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def _no_docker(script, monkeypatch):
    monkeypatch.setattr(script, "_iamrex_label", lambda image: "f93dc794")


def _entry(t, name):
    m = t["manifest"]
    return next(
        e for e in [*m["runs"], *m["controls"], *m["probes"]] if e["name"] == name
    )


def _build(script, t, name, *, probe=False):
    return script.build_record(
        name=name, run_dir=t["runs"] / name, repo_root=t["repo"], probe=probe
    )


def _run(script, t, name, *extra, capsys=None):
    code = script.main(
        [
            "record",
            "--name",
            name,
            "--run-dir",
            str(t["runs"] / name),
            "--repo-root",
            str(t["repo"]),
            *extra,
        ]
    )
    return code


# ----------------------------------------------------------------- field-output counts


@pytest.mark.parametrize(
    ("config", "plots", "first", "last"),
    [
        ("s35_f085_p30", 161, [0, 118, 236], [18706, 18824]),
        ("s45_f100_p30", 161, [0, 100, 200], [15901, 16000]),
        ("s55_f115_p30", 161, [0, 87, 174], [13827, 13913]),
    ],
)
def test_output_rule_reproduces_192s_coarse_steps(config, plots, first, last):
    deck = parse_deck(
        REPO / f"examples/settling_check/coarse/inputs/inputs.3d.{config}"
    )
    steps = sd.expected_outputs(deck)
    assert len(steps["plotfile_steps"]) == plots
    assert steps["plotfile_steps"][:3] == first and steps["plotfile_steps"][-2:] == last
    assert len(steps["checkpoint_steps"]) == 9
    # The accumulated time is just below 1.0 after 2,000 steps, so for s35 (1.0 is a multiple
    # of plot_per = 1/17) the write lands on step 2,001, as in #192's run (plt02001).
    if config == "s35_f085_p30":
        assert 2001 in steps["plotfile_steps"] and 2000 not in steps["plotfile_steps"]


def test_output_rule_for_192s_c1():
    deck = parse_deck(
        REPO / "examples/settling_check/coarse/controls/inputs.3d.c1_s55_f115_p30"
    )
    assert sd.expected_outputs(deck) == {
        "plotfile_steps": [400],
        "checkpoint_steps": [0, 400],
    }


@pytest.mark.parametrize("domain", ["current", "large"])
def test_twelve_beat_decks_imply_241_plotfiles_and_13_checkpoints(domain):
    for config in ("s35_f085_p30", "s45_f100_p30", "s55_f115_p30"):
        deck = parse_deck(
            REPO / f"examples/settling_check_domain/{domain}/inputs/inputs.3d.{config}"
        )
        steps = sd.expected_outputs(deck)
        assert len(steps["plotfile_steps"]) == 241, config
        assert len(steps["checkpoint_steps"]) == 13, config


def test_probe_deck_output_counts():
    deck = parse_deck(
        REPO / "examples/settling_check_domain/large/probe/inputs.3d.probe_s55_f115_p30"
    )
    steps = sd.expected_outputs(deck)
    assert steps["plotfile_steps"][0] == 0 and steps["plotfile_steps"][-1] == 400
    assert len(steps["plotfile_steps"]) == 1 + 400 * 5e-4 * 1.15 * 20 // 1 + 1
    assert steps["checkpoint_steps"] == [0, 400]


# ----------------------------------------------------------------- records (scenarios)


def test_current_record_carries_c3_c4_c5_and_study_hashes(script, t):
    record, entry = _build(script, t, "current_cfg")
    assert set(record["controls"]) == {"C3", "C4", "C5"}
    assert all(r["passed"] for r in record["controls"].values())
    assert record["controls"]["C5"]["n_compared"] == 16000
    for rel in sd.STUDY_GATED_FILES:
        assert (
            record["study_file_sha256"][rel]
            == hashlib.sha256((t["repo"] / rel).read_bytes()).hexdigest()
        )
    assert record["study_files_differing_from_commit"] == []
    assert record["field_output"]["plotfiles"] == 241
    assert record["field_output"]["checkpoints"] == 13
    assert record["field_output"]["avg_pressure_in_every_plotfile"] is True
    assert len(record["field_output"]["plotfile_header_sha256"]) == 241
    assert validate_run_record(record, entry) == []
    assert sd.validate_study_record(record, entry, study_dir=t["study"]) == []


def test_large_record_carries_a_corpus_difference_not_c3(script, t):
    record, entry = _build(script, t, "large_cfg")
    assert "C3" not in record["controls"] and set(record["controls"]) == {"C4"}
    assert "passed" not in record["corpus_difference"]
    assert record["corpus_difference"]["failures"]  # the forces differ from the corpus
    assert validate_run_record(record, entry) == []
    assert sd.validate_study_record(record, entry, study_dir=t["study"]) == []


def test_probe_record_through_the_unchanged_settling_code(script, t):
    code = _run(script, t, "probe_large_cfg", "--probe")
    assert code == 0
    record = json.loads(
        (t["runs"] / "probe_large_cfg" / "record.json").read_text(encoding="utf-8")
    )
    assert record["run"] == "probe_large_cfg"
    assert record["seconds_per_step"] == pytest.approx(1234.5 / 400)
    assert set(record["controls"]) == {"C4"}
    assert "corpus_difference" not in record


def test_c1_record_whose_plotfile_lacks_avg_pressure_validates(script, t):
    record, entry = _build(script, t, "current_c1_cfg")
    assert set(record["controls"]) == {"C1"} and record["controls"]["C1"]["passed"]
    assert record["field_output"]["avg_pressure_in_every_plotfile"] is False
    assert sd.validate_study_record(record, entry, study_dir=t["study"]) == []


def test_missing_avg_pressure_blocks_a_long_record(script, t, capsys):
    header = t["runs"] / "large_cfg" / "plt00100" / "Header"
    header.write_text(
        header.read_text(encoding="utf-8").replace("avg_pressure", "y_velocity"),
        encoding="utf-8",
    )
    assert _run(script, t, "large_cfg") == 1
    assert "avg_pressure" in capsys.readouterr().out
    assert not (t["runs"] / "large_cfg" / "record.json").exists()


@pytest.mark.parametrize("folder", ["plt24000", "chk24000"])
def test_one_output_short_blocks_the_record(script, t, capsys, folder):
    path = t["runs"] / "current_cfg" / folder
    assert path.is_dir()
    for child in path.iterdir():
        child.unlink()
    path.rmdir()
    assert _run(script, t, "current_cfg") == 1
    out = capsys.readouterr().out
    assert "field_output" in out and "the deck implies" in out
    assert not (t["runs"] / "current_cfg" / "record.json").exists()


def _fake_runner(t, *, change: str | None = None, absent: str | None = None):
    def run(argv, **kwargs):
        rel = argv[2].split(":", 1)[1]
        if rel == absent:
            return subprocess.CompletedProcess(
                argv, 128, b"", b"fatal: path not in commit"
            )
        data = (t["repo"] / rel).read_bytes()
        if rel == change:
            data += b"# changed at the launch commit\n"
        return subprocess.CompletedProcess(argv, 0, data, b"")

    return run


def test_study_file_differing_from_the_launch_commit_blocks_the_record(
    script, t, monkeypatch, capsys
):
    real = sd.study_provenance
    monkeypatch.setattr(
        script,
        "study_provenance",
        lambda repo, launch: real(
            repo, launch=launch, runner=_fake_runner(t, change=sd.SETTLING_DOMAIN_PY)
        ),
    )
    assert _run(script, t, "large_cfg") == 1
    out = capsys.readouterr().out
    assert "settling_domain.py" in out and "study hash" in out
    assert not (t["runs"] / "large_cfg" / "record.json").exists()


def test_study_file_absent_at_the_launch_commit_blocks_the_record(
    script, t, monkeypatch, capsys
):
    real = sd.study_provenance
    monkeypatch.setattr(
        script,
        "study_provenance",
        lambda repo, launch: real(
            repo, launch=launch, runner=_fake_runner(t, absent=sd.STUDY_PREREGISTRATION)
        ),
    )
    assert _run(script, t, "large_cfg") == 1
    assert (
        "examples/settling_check_domain/PREREGISTRATION.md" in capsys.readouterr().out
    )
    assert not (t["runs"] / "large_cfg" / "record.json").exists()


def test_study_provenance_with_real_git(t):
    launch = {"start_commit": t["commit"]}
    prov = sd.study_provenance(t["repo"], launch=launch)
    assert prov["study_files_differing_from_commit"] == []
    (t["repo"] / sd.STUDY_PREREGISTRATION).write_text("edited\n", encoding="utf-8")
    prov = sd.study_provenance(t["repo"], launch=launch)
    assert prov["study_files_differing_from_commit"] == [sd.STUDY_PREREGISTRATION]


# ----------------------------------------------------------------- the script's refusals


def _refused(script, t, capsys, name, *extra):
    before = sorted(p.name for p in (t["runs"] / name).iterdir())
    assert _run(script, t, name, *extra) == 1
    out = capsys.readouterr()
    assert out.out.startswith("record not written:") and out.out.count("\n") == 1
    assert "Traceback" not in out.out + out.err
    assert sorted(p.name for p in (t["runs"] / name).iterdir()) == before
    return out.out


def test_unknown_name_is_refused(script, t, capsys):
    (t["runs"] / "nope").mkdir()
    assert "nope" in _refused(script, t, capsys, "nope")


@pytest.mark.parametrize(
    "missing",
    ["IB_Particle_1.csv", "run.log", "inputs.3d.cfg", "launch.json", "hardware.json"],
)
def test_missing_file_is_refused(script, t, capsys, missing):
    (t["runs"] / "large_cfg" / missing).unlink()
    assert missing in _refused(script, t, capsys, "large_cfg")


def test_two_run_time_lines_are_refused(script, t, capsys):
    write_log(t["runs"] / "large_cfg" / "run.log", 24000, run_times=2)
    assert "run-time" in _refused(script, t, capsys, "large_cfg")


def test_docker_label_failure_is_refused(script, t, capsys, monkeypatch):
    def fail(image):
        raise script.RecordError(f"cannot read the label of {image}")

    monkeypatch.setattr(script, "_iamrex_label", fail)
    assert IMAGE in _refused(script, t, capsys, "large_cfg")


def test_probe_flag_must_match_the_name(script, t, capsys):
    assert "not a probe" in _refused(script, t, capsys, "large_cfg", "--probe")
    assert "--probe" in _refused(script, t, capsys, "probe_large_cfg")


def test_existing_record_is_not_overwritten(script, t, capsys):
    out = t["runs"] / "large_cfg" / "record.json"
    out.write_text("{}\n", encoding="utf-8")
    assert "overwrite" in _refused(script, t, capsys, "large_cfg")
    assert out.read_text(encoding="utf-8") == "{}\n"


def test_writes_only_record_json_lf_and_nan_free(script, t):
    before = {p.name for p in (t["runs"] / "current_cfg").iterdir()}
    assert _run(script, t, "current_cfg") == 0
    after = {p.name for p in (t["runs"] / "current_cfg").iterdir()}
    assert after - before == {"record.json"}
    data = (t["runs"] / "current_cfg" / "record.json").read_bytes()
    assert b"\r" not in data and b"NaN" not in data and b"Infinity" not in data
    assert git(t["repo"], "status", "--porcelain") == ""


def test_probe_manifest_view_is_outside_the_checkout(script, t, monkeypatch):
    seen = []
    real = script.build_run_record

    def spy(run_dir, **kwargs):
        seen.append(Path(kwargs["settling_dir"]).resolve())
        return real(run_dir, **kwargs)

    monkeypatch.setattr(script, "build_run_record", spy)
    _build(script, t, "probe_large_cfg", probe=True)
    assert len(seen) == 1 and not seen[0].is_relative_to(t["repo"].resolve())


# ----------------------------------------------------------------- validate_study_record


@pytest.fixture
def valid(script, t):
    return {
        name: _build(script, t, name, probe=name.startswith("probe"))
        for name in ("current_cfg", "large_cfg", "probe_large_cfg")
    }


def _problems(t, record, entry):
    return sd.validate_study_record(record, entry, study_dir=t["study"])


def test_missing_study_hash_is_named(t, valid):
    record, entry = valid["large_cfg"]
    del record["study_file_sha256"][sd.SETTLING_DOMAIN_PY]
    assert any(sd.SETTLING_DOMAIN_PY in p for p in _problems(t, record, entry))


@pytest.mark.parametrize("name", ["large_cfg", "probe_large_cfg"])
def test_c3_outside_current_is_named(t, valid, name):
    record, entry = valid[name]
    record["controls"]["C3"] = {"passed": True, "n_compared": 1, "failures": []}
    assert any("C3" in p for p in _problems(t, record, entry))


def test_c3_on_zonly_is_named(t, valid):
    record, entry = valid["large_cfg"]
    zonly = {**entry, "grid": "zonly"}
    record["controls"]["C3"] = {"passed": True}
    assert any("C3 on a zonly" in p for p in _problems(t, record, zonly))


def test_corpus_difference_with_passed_is_named(t, valid):
    record, entry = valid["large_cfg"]
    record["corpus_difference"]["passed"] = False
    assert any("passed" in p for p in _problems(t, record, entry))


def test_large_record_without_corpus_difference_is_named(t, valid):
    record, entry = valid["large_cfg"]
    del record["corpus_difference"]
    assert any("needs corpus_difference" in p for p in _problems(t, record, entry))


def test_probe_record_with_corpus_difference_is_named(t, valid):
    record, entry = valid["probe_large_cfg"]
    record["corpus_difference"] = {"n_compared": 1}
    assert any("corpus_difference on a probe" in p for p in _problems(t, record, entry))


# ----------------------------------------------------------------- C4/C5 and the report


def _write_records(t, script, names, *, edit=None, probes=()):
    """Build every record first (a record in the study folder dirties the checkout), then
    write them as the results PR would."""
    built = {name: _build(script, t, name)[0] for name in names}
    built_probes = {name: _build(script, t, name, probe=True)[0] for name in probes}
    for folder, group in (("records", built), ("probes", built_probes)):
        for name, record in group.items():
            if edit:
                edit(name, record)
            (t["study"] / folder).mkdir(exist_ok=True)
            (t["study"] / folder / f"{name}.json").write_text(
                json.dumps(record), encoding="utf-8"
            )


def test_missing_c5_makes_the_report_controls_incomplete(script, t):
    def drop_c5(name, record):
        if name == "current_cfg":
            del record["controls"]["C5"]

    _write_records(
        t, script, ["current_cfg", "large_cfg", "current_c1_cfg"], edit=drop_c5
    )
    report = build_settling_report(t["study"], repo_root=t["repo"], git_commit="x")
    assert report["status"] == "controls_incomplete"
    assert any("C5" in m for m in report["missing"])


def test_failing_c5_makes_the_report_control_failed(script, t):
    def fail_c5(name, record):
        if name == "current_cfg":
            record["controls"]["C5"]["passed"] = False

    _write_records(
        t, script, ["current_cfg", "large_cfg", "current_c1_cfg"], edit=fail_c5
    )
    report = build_settling_report(t["study"], repo_root=t["repo"], git_commit="x")
    assert report["status"] == "control_failed"
    assert report["failed"] == ["current_cfg: C5 did not pass"]


def test_slow_interior_step_fails_c4_and_the_report(script, t):
    write_log(t["runs"] / "large_cfg" / "run.log", 24000, slow_step=5000)
    record, _ = _build(script, t, "large_cfg")
    assert record["controls"]["C4"]["passed"] is False
    _write_records(t, script, ["current_cfg", "large_cfg", "current_c1_cfg"])
    report = build_settling_report(t["study"], repo_root=t["repo"], git_commit="x")
    assert report["status"] == "control_failed"
    assert report["failed"] == ["large_cfg: C4 did not pass"]


# ----------------------------------------------------------------- study precedence


def _commit_records(t, script, *, probes=True):
    _write_records(
        t,
        script,
        ["current_cfg", "large_cfg", "current_c1_cfg"],
        probes=["probe_large_cfg"] if probes else [],
    )


def _precedence(t, **kwargs):
    return sd.check_study_precedence(t["study"], repo_root=t["repo"], **kwargs)


def test_complete_study_passes_precedence(script, t):
    _commit_records(t, script)
    assert _precedence(t, require_complete=True) == []


def _edit_prereg(t):
    path = t["repo"] / sd.STUDY_PREREGISTRATION
    old = hashlib.sha256(path.read_bytes()).hexdigest()
    path.write_bytes(path.read_bytes() + b"edited\n")
    return old, hashlib.sha256(path.read_bytes()).hexdigest()


def _deviation(t, entry):
    (t["study"] / "deviations.json").write_text(json.dumps([entry]), encoding="utf-8")


def test_edited_study_file_fails_precedence(script, t):
    _commit_records(t, script)
    old, new = _edit_prereg(t)
    problems = _precedence(t)
    assert problems and all(sd.STUDY_PREREGISTRATION in p for p in problems)
    good = {
        "file": sd.STUDY_PREREGISTRATION,
        "old_sha256": old,
        "new_sha256": new,
        "reason": "typo",
        "pr": "#1",
    }
    _deviation(t, good)
    assert _precedence(t) == []
    for field, value in [
        ("reason", " "),
        ("pr", ""),
        ("old_sha256", "0" * 64),
        ("new_sha256", "0" * 64),
    ]:
        _deviation(t, {**good, field: value})
        assert _precedence(t), field
    bad = dict(good)
    del bad["pr"]
    _deviation(t, bad)
    assert _precedence(t)


def test_deviations_must_be_a_list(script, t):
    _commit_records(t, script)
    (t["study"] / "deviations.json").write_text("{}", encoding="utf-8")
    assert any("JSON list" in p for p in _precedence(t))


def test_malformed_record_json_is_named(script, t):
    _commit_records(t, script)
    (t["study"] / "records" / "large_cfg.json").write_text(
        "{not json", encoding="utf-8"
    )
    assert any("records/large_cfg.json" in p and "JSON" in p for p in _precedence(t))


@pytest.mark.parametrize(
    "trigger", ["require_complete", "domain_report.json", "DECISION.md"]
)
def test_stray_missing_and_probe_records_are_named(script, t, trigger):
    _commit_records(t, script, probes=False)
    (t["study"] / "records" / "large_cfg.json").unlink()
    (t["study"] / "records" / "stray_cfg.json").write_text(
        (t["study"] / "records" / "current_cfg.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    kwargs = {}
    if trigger == "require_complete":
        kwargs["require_complete"] = True
    else:
        (t["study"] / trigger).write_text("{}\n", encoding="utf-8")
    problems = _precedence(t, **kwargs)
    assert "records/large_cfg.json is missing" in problems
    assert "records/stray_cfg.json is not declared in the manifest" in problems
    assert "probes/probe_large_cfg.json is missing" in problems


def test_without_a_trigger_set_equality_is_not_checked(script, t):
    _commit_records(t, script, probes=False)
    assert _precedence(t) == []


def test_precedence_reads_no_git_history(script, t, tmp_path):
    _commit_records(t, script)
    plain = tmp_path / "plain"
    import shutil

    shutil.copytree(t["repo"], plain, ignore=shutil.ignore_patterns(".git"))
    assert not (plain / ".git").exists()
    assert (
        sd.check_study_precedence(
            plain / sd.STUDY_DIR, repo_root=plain, require_complete=True
        )
        == []
    )
