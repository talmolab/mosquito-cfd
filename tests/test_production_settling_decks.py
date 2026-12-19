"""Decks and manifest of the production-box settling study.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirement "Study decks differ from their base only in declared
keys":
- "Only declared keys differ", "f* comes from the base deck", "An undeclared key is refused", the
  gate and the manifest (task 2.1);
- "Regeneration is byte-identical and LF", "Decks are in their directory", "decks never
  recomputes protected hashes", and ``protected --init`` refusing a CRLF file (task 2.2);
- "Decks match the pilot's runs except in declared output keys" (task 2.3).
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from mosquito_cfd.benchmarks import boundary_pilot as bp
from mosquito_cfd.benchmarks import production_settling as ps

REPO_ROOT = Path(__file__).resolve().parents[1]
STUDY = REPO_ROOT / "examples/production_settling"
MANIFEST = STUDY / "study_manifest.json"
SCRIPT = REPO_ROOT / "scripts/production_settling.py"

DECLARED = {
    "geometry.prob_lo",
    "geometry.prob_hi",
    "geometry.is_periodic",
    "amr.n_cell",
    "ns.lo_bc",
    "ns.hi_bc",
    "max_step",
    "stop_time",
    "amr.plot_int",
    "amr.plot_per",
    "amr.derive_plot_vars",
    "amr.check_int",
    "amrex.the_arena_init_size",
}
#: max_step per kinematics, from the spec.
MAX_STEP = {"s35_f085_p30": 41412, "s45_f100_p30": 35200, "s55_f115_p30": 30609}
#: The 11 committed decks, by directory (the probe reuses P_s55's deck).
EXPECTED_DECKS = {
    "decks": {"P_s35", "P_s45", "P_s55", "C3_s55"},
    "reference": {"R_s35", "R_s45", "R_s55", "R2_s35", "R2_s45", "R2_s55", "R3_s55"},
}
#: The 16 protected paths of the spec, written out (requirement "Files the study reads are
#: unchanged").
PROTECTED_16 = (
    "docker/build-args.env",
    "examples/boundary_pilot/decks/inputs.3d.CONFIRM_s55",
    "examples/boundary_pilot/decks/inputs.3d.R2_s55",
    "examples/boundary_pilot/decks/inputs.3d.R3_s55",
    "examples/boundary_pilot/decks/inputs.3d.R_s55",
    "examples/boundary_pilot/records/CONFIRM_s55.json",
    "examples/boundary_pilot/records/R2_s55.json",
    "examples/boundary_pilot/records/R3_s55.json",
    "examples/boundary_pilot/records/R_s55.json",
    "examples/prelim_sweep/inputs/inputs.3d.s35_f085_p30",
    "examples/prelim_sweep/inputs/inputs.3d.s45_f100_p30",
    "examples/prelim_sweep/inputs/inputs.3d.s55_f115_p30",
    "examples/settling_check/settling_report.json",
    "src/mosquito_cfd/benchmarks/boundary_pilot.py",
    "src/mosquito_cfd/benchmarks/boundary_pilot_report.py",
    "src/mosquito_cfd/force_surrogate/settling.py",
)


def _cli():
    spec = importlib.util.spec_from_file_location("production_settling_cli", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _keys(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.split("\n"):
        key, sep, value = line.split("#", 1)[0].partition("=")
        if sep:
            out[key.strip()] = " ".join(value.split())
    return out


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _entry(run: str) -> dict:
    return next(d for d in _manifest()["decks"] if d["run"] == run)


def _row(run: str) -> ps.RunRow:
    return next(r for r in ps.RUN_TABLE if r.run == run)


def _tree(tmp_path: Path) -> Path:
    """A stand-in repository with the files ``decks`` and ``protected`` read."""
    root = tmp_path / "repo"
    for rel in (*PROTECTED_16, bp.WING_VERTEX):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / rel, root / rel)
    shutil.copytree(STUDY, root / ps.STUDY_DIR)
    return root


# --------------------------------------------------------------------------- 2.1


def test_the_eleven_decks_are_committed_where_the_spec_puts_them():
    for directory, runs in EXPECTED_DECKS.items():
        found = {
            p.name.removeprefix("inputs.3d.") for p in (STUDY / directory).iterdir()
        }
        assert found == runs, directory
    assert {d["run"] for d in _manifest()["decks"]} == set().union(
        *EXPECTED_DECKS.values()
    )


def test_only_declared_keys_differ():
    for entry in _manifest()["decks"]:
        row = _row(entry["run"])
        deck = (STUDY / entry["path"]).read_text(encoding="utf-8")
        base = (REPO_ROOT / row.base_deck).read_text(encoding="utf-8")
        ours, theirs = _keys(deck), _keys(base)
        differing = {k for k in set(ours) | set(theirs) if ours.get(k) != theirs.get(k)}
        allowed = DECLARED | ({"amr.max_grid_size"} if row.role == "noise" else set())
        assert differing <= allowed, (row.run, differing - allowed)
        f_star = float(theirs["particle_inputs.kinematics_frequency"])
        assert ours["max_step"] == str(MAX_STEP[row.kinematics]), row.run
        assert float(ours["stop_time"]) == 16 / f_star
        assert float(ours["amr.plot_per"]) == 1 / (row.frames * f_star)
        assert ours["amr.plot_int"] == "-1" and ours["amr.check_int"] == "-1"
        assert ours["amr.derive_plot_vars"] == "avg_pressure"
        arena = "34359738368" if row.run == "R3_s55" else "12884901888"
        assert ours["amrex.the_arena_init_size"] == arena, row.run
        if row.role == "noise":
            assert ours["amr.max_grid_size"] == "16"
        else:
            assert ours["amr.max_grid_size"] == theirs["amr.max_grid_size"]


def test_manifest_sha256_equals_the_deck_and_base_bytes():
    for entry in _manifest()["decks"]:
        row = _row(entry["run"])
        assert entry["sha256"] == ps.sha256_bytes((STUDY / entry["path"]).read_bytes())
        assert entry["base_deck"] == row.base_deck
        assert entry["base_sha256"] == ps.sha256_bytes(
            (REPO_ROOT / row.base_deck).read_bytes()
        )


def test_manifest_holds_steps_stop_time_frames_and_the_gate_margins():
    markers = bp.rest_markers(repo_root=REPO_ROOT)
    for entry in _manifest()["decks"]:
        row = _row(entry["run"])
        kin = ps.study_kinematics(row, repo_root=REPO_ROOT)
        assert entry["max_step"] == MAX_STEP[row.kinematics]
        assert entry["stop_time"] == 16 / kin.f_star
        assert entry["frames"] == row.frames
        assert entry["role"] == row.role and entry["box"] == row.box
        assert entry["host"] == row.host
        margins = bp.gate(ps.box_of(row), bp.posed_extent(markers, kin))
        assert entry["margins_cells"] == margins
        assert min(margins.values()) >= bp.GATE_CELLS


def test_the_probe_uses_the_production_deck_of_its_kinematics():
    probe = next(r for r in ps.RUN_TABLE if r.role == "probe")
    assert ps.deck_path(probe, ps.RUN_TABLE) == "decks/inputs.3d.P_s55"
    assert probe.run not in {d["run"] for d in _manifest()["decks"]}


def test_f_star_comes_from_the_base_deck(tmp_path):
    row = _row("P_s55")
    base = (REPO_ROOT / row.base_deck).read_text(encoding="utf-8")
    base = base.replace(
        "particle_inputs.kinematics_frequency = 1.15",
        "particle_inputs.kinematics_frequency = 0.9",
    )
    assert ps.read_f_star(base) == 0.9
    deck = ps.render_run_deck(row, base, base_sha256="0" * 64)
    assert float(_keys(deck)["stop_time"]) == 16 / 0.9
    assert _keys(deck)["stop_time"] == repr(16 / 0.9)


@pytest.mark.parametrize(
    "key", ["ns.cfl", "particle_inputs.radius", "amr.max_grid_size"]
)
def test_an_undeclared_key_is_refused(key):
    base = (REPO_ROOT / _row("P_s55").base_deck).read_text(encoding="utf-8")
    with pytest.raises(ps.UndeclaredKeyError, match=key.replace(".", r"\.")):
        ps.render_study_deck(base, {key: "1"}, header="h", noise=False)


def test_the_noise_run_may_set_max_grid_size_only():
    base = (REPO_ROOT / _row("P_s55").base_deck).read_text(encoding="utf-8")
    deck = ps.render_study_deck(
        base, {"amr.max_grid_size": "16"}, header="h", noise=True
    )
    assert _keys(deck)["amr.max_grid_size"] == "16"
    with pytest.raises(ps.UndeclaredKeyError, match=r"ns\.cfl"):
        ps.render_study_deck(base, {"ns.cfl": "1"}, header="h", noise=True)


# --------------------------------------------------------------------------- 2.2


def test_decks_check_passes_on_the_committed_files_and_nothing_has_cr(capsys):
    assert _cli().main(["decks", "--check", "--repo-root", str(REPO_ROOT)]) == 0
    files = [p for p in STUDY.rglob("*") if p.is_file()]
    binary = _binary_files(files)
    text_files = [p for p in files if p not in binary]
    # The decks, manifest and pre-registration are text, so the scan is never empty.
    assert STUDY / "PREREGISTRATION.md" in text_files
    assert [p for p in text_files if b"\r" in p.read_bytes()] == []


def _binary_files(files: list[Path]) -> set[Path]:
    """The files ``.gitattributes`` marks binary (``text`` unset), e.g. the parquet and PNGs of
    PR 2, whose bytes may hold 0x0D legitimately."""
    rels = [p.relative_to(REPO_ROOT).as_posix() for p in files]
    out = subprocess.run(
        ["git", "check-attr", "-z", "text", "--", *rels],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    # -z: NUL-separated path, attribute, value triples; paths are never quoted.
    fields = out.split("\0")[:-1]
    assert len(fields) == 3 * len(rels), out
    triples = zip(fields[0::3], fields[1::3], fields[2::3], strict=True)
    return {REPO_ROOT / path for path, _attr, value in triples if value == "unset"}


def test_the_cr_scan_skips_only_binary_files():
    """A parquet or PNG under the study folder is binary; a JSON or a deck is not."""
    names = [
        "production_coefficients.parquet",
        "figure.png",
        "production_report.json",
        "decks/inputs.3d.P_s55",
    ]
    binary = _binary_files([STUDY / n for n in names])
    assert binary == {STUDY / names[0], STUDY / names[1]}


def test_regeneration_is_byte_identical():
    files = ps.build_study_files(REPO_ROOT, ps.RUN_TABLE)
    for rel, data in files.items():
        assert (STUDY / rel).read_bytes() == data, rel
        assert b"\r" not in data


def _check(root: Path) -> int:
    return _cli().main(["decks", "--check", "--repo-root", str(root)])


def test_decks_check_fails_on_a_changed_byte(tmp_path, capsys):
    root = _tree(tmp_path)
    deck = root / ps.STUDY_DIR / "reference/inputs.3d.R_s45"
    data = bytearray(deck.read_bytes())
    data[-2] = ord("9") if data[-2] != ord("9") else ord("8")
    deck.write_bytes(bytes(data))
    assert _check(root) != 0
    assert "reference/inputs.3d.R_s45" in capsys.readouterr().err


def test_decks_check_fails_on_a_missing_deck(tmp_path, capsys):
    root = _tree(tmp_path)
    (root / ps.STUDY_DIR / "decks/inputs.3d.P_s45").unlink()
    assert _check(root) != 0
    assert "decks/inputs.3d.P_s45" in capsys.readouterr().err


@pytest.mark.parametrize("rel", ["decks/notes.txt", "reference/inputs.3d.R4_s55"])
def test_decks_check_fails_on_an_extra_file(tmp_path, capsys, rel):
    root = _tree(tmp_path)
    (root / ps.STUDY_DIR / rel).write_bytes(b"x\n")
    assert _check(root) != 0
    assert rel in capsys.readouterr().err


def _move(root: Path, src: str, dst: str) -> None:
    target = root / ps.STUDY_DIR / dst
    target.parent.mkdir(parents=True, exist_ok=True)
    (root / ps.STUDY_DIR / src).rename(target)


@pytest.mark.parametrize(
    ("src", "dst"),
    [
        ("decks/inputs.3d.P_s55", "reference/inputs.3d.P_s55"),
        ("reference/inputs.3d.R_s55", "decks/inputs.3d.R_s55"),
        ("decks/inputs.3d.P_s55", "reference/sub/inputs.3d.P_s55"),
        ("reference/inputs.3d.R_s55", "reference/sub/inputs.3d.R_s55"),
    ],
)
def test_a_deck_outside_its_directory_is_refused(tmp_path, capsys, src, dst):
    root = _tree(tmp_path)
    _move(root, src, dst)
    assert _check(root) != 0
    err = capsys.readouterr().err
    assert dst in err
    problems = ps.placement_problems(root / ps.STUDY_DIR, ps.RUN_TABLE)
    assert any(dst in p for p in problems), problems


def test_an_extra_deck_under_reference_is_refused_by_placement(tmp_path):
    root = _tree(tmp_path)
    shutil.copyfile(
        root / ps.STUDY_DIR / "decks/inputs.3d.P_s35",
        root / ps.STUDY_DIR / "reference/inputs.3d.P_s35",
    )
    problems = ps.placement_problems(root / ps.STUDY_DIR, ps.RUN_TABLE)
    assert any("reference/inputs.3d.P_s35" in p and "production" in p for p in problems)


def test_placement_of_the_committed_decks_is_clean():
    assert ps.placement_problems(STUDY, ps.RUN_TABLE) == []


def test_decks_never_recomputes_protected_hashes(tmp_path):
    root = _tree(tmp_path)
    rel = "examples/prelim_sweep/inputs/inputs.3d.s35_f085_p30"
    manifest_path = root / ps.STUDY_DIR / ps.MANIFEST_NAME
    old = json.loads(manifest_path.read_text(encoding="utf-8"))["protected_files"][rel]
    base = root / rel
    base.write_bytes(base.read_bytes() + b"# a changed base deck\n")
    assert _cli().main(["decks", "--repo-root", str(root)]) == 0
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["protected_files"][rel] == old
    problems = ps.protected_problems(root, manifest, "[]\n", ps.RUN_TABLE)
    assert any(rel in p for p in problems), problems


def test_protected_init_refuses_a_manifest_that_holds_the_section(tmp_path, capsys):
    root = _tree(tmp_path)
    assert _cli().main(["protected", "--init", "--repo-root", str(root)]) != 0
    assert "protected_files" in capsys.readouterr().err
    with pytest.raises(ps.ProtectedFilesError, match="protected_files"):
        ps.init_protected(root, _manifest(), ps.RUN_TABLE)


def _strip_protected(root: Path) -> Path:
    path = root / ps.STUDY_DIR / ps.MANIFEST_NAME
    manifest = json.loads(path.read_text(encoding="utf-8"))
    del manifest["protected_files"]
    path.write_bytes(ps.manifest_bytes(manifest))
    return path


def test_protected_init_writes_the_section_once(tmp_path):
    root = _tree(tmp_path)
    path = _strip_protected(root)
    assert _cli().main(["protected", "--init", "--repo-root", str(root)]) == 0
    assert path.read_bytes() == MANIFEST.read_bytes()


def test_protected_init_refuses_a_crlf_file(tmp_path, capsys):
    root = _tree(tmp_path)
    _strip_protected(root)
    rel = "docker/build-args.env"
    (root / rel).write_bytes((root / rel).read_bytes().replace(b"\n", b"\r\n"))
    assert _cli().main(["protected", "--init", "--repo-root", str(root)]) != 0
    assert rel in capsys.readouterr().err
    manifest = json.loads(
        (root / ps.STUDY_DIR / ps.MANIFEST_NAME).read_text(encoding="utf-8")
    )
    with pytest.raises(ps.ProtectedFilesError, match=rel):
        ps.init_protected(root, manifest, ps.RUN_TABLE)


# --------------------------------------------------------------------------- 2.3

PILOT_DECKS = REPO_ROOT / "examples/boundary_pilot/decks"
OUTPUT_KEYS = {"max_step", "stop_time", "amr.plot_per", "amr.derive_plot_vars"}


def test_decks_match_the_pilot_runs_except_in_declared_output_keys():
    compared = set()
    for entry in _manifest()["decks"]:
        row = _row(entry["run"])
        if row.c5_reference is None:
            continue
        ours = _keys((STUDY / entry["path"]).read_text(encoding="utf-8"))
        pilot = _keys(
            (PILOT_DECKS / f"inputs.3d.{row.c5_reference}").read_text(encoding="utf-8")
        )
        differing = {k for k in set(ours) | set(pilot) if ours.get(k) != pilot.get(k)}
        assert differing <= OUTPUT_KEYS, (row.run, differing - OUTPUT_KEYS)
        compared.add((row.run, row.c5_reference))
    assert compared == {
        ("P_s55", "CONFIRM_s55"),
        ("R_s55", "R_s55"),
        ("R2_s55", "R2_s55"),
        ("R3_s55", "R3_s55"),
    }


def test_check_names_a_carriage_return_even_when_bytes_match(tmp_path):
    # A regeneration that itself wrote CRLF would match CRLF files on disk; the check still
    # names them.
    study = tmp_path / "study"
    (study / "decks").mkdir(parents=True)
    files = {"study_manifest.json": b"{}\r\n"}
    (study / "study_manifest.json").write_bytes(files["study_manifest.json"])
    problems = ps.check_study_files(files, study, ps.RUN_TABLE)
    assert "study_manifest.json: contains a carriage return" in problems


# --------------------------------------------------------------------------- PR 1a review


def test_f_star_0_9_sets_plot_per_and_max_step_too():
    row = _row("P_s55")
    base = (REPO_ROOT / row.base_deck).read_text(encoding="utf-8")
    base = base.replace(
        "particle_inputs.kinematics_frequency = 1.15",
        "particle_inputs.kinematics_frequency = 0.9",
    )
    keys = _keys(ps.render_run_deck(row, base, base_sha256="0" * 64))
    assert keys["amr.plot_per"] == repr(1 / (20 * 0.9))
    assert keys["max_step"] == "39112"  # ceil(1.1 * 16 / 0.9 / 5e-4)


def test_decks_reads_f_star_from_the_base_deck_for_deck_and_manifest(tmp_path):
    root = _tree(tmp_path)
    base = root / _row("P_s55").base_deck
    base.write_bytes(
        base.read_bytes().replace(
            b"particle_inputs.kinematics_frequency = 1.15",
            b"particle_inputs.kinematics_frequency = 0.9",
        )
    )
    assert _cli().main(["decks", "--repo-root", str(root)]) == 0
    study = root / ps.STUDY_DIR
    manifest = json.loads((study / ps.MANIFEST_NAME).read_text(encoding="utf-8"))
    entry = next(d for d in manifest["decks"] if d["run"] == "P_s55")
    keys = _keys((study / "decks/inputs.3d.P_s55").read_text(encoding="utf-8"))
    assert entry["stop_time"] == 16 / 0.9
    assert keys["stop_time"] == repr(16 / 0.9)
    assert entry["max_step"] == 39112
    assert keys["max_step"] == "39112"


def test_an_extra_deck_under_reference_fails_decks_check(tmp_path, capsys):
    root = _tree(tmp_path)
    shutil.copyfile(
        root / ps.STUDY_DIR / "decks/inputs.3d.P_s35",
        root / ps.STUDY_DIR / "reference/inputs.3d.P_s35",
    )
    assert _check(root) != 0
    assert "reference/inputs.3d.P_s35" in capsys.readouterr().err


def test_decks_removes_a_stale_deck_and_names_it(tmp_path, capsys):
    root = _tree(tmp_path)
    stale = root / ps.STUDY_DIR / "reference/inputs.3d.R4_s55"
    stale.write_bytes(b"x\n")
    assert _cli().main(["decks", "--repo-root", str(root)]) == 0
    assert not stale.exists()
    assert "removed reference/inputs.3d.R4_s55" in capsys.readouterr().out
    assert _check(root) == 0


@pytest.mark.parametrize(
    "rel", ["decks/notes.txt", "reference/sub/README.md", "decks/old.inputs.3d.notes"]
)
def test_decks_refuses_to_delete_a_file_that_is_not_a_deck(tmp_path, capsys, rel):
    root = _tree(tmp_path)
    study = root / ps.STUDY_DIR
    (study / rel).parent.mkdir(parents=True, exist_ok=True)
    (study / rel).write_bytes(b"notes\n")
    before = {p: p.read_bytes() for p in study.rglob("*") if p.is_file()}
    assert _cli().main(["decks", "--repo-root", str(root)]) != 0
    err = capsys.readouterr().err
    assert err.startswith("refused:") and rel in err
    assert {p: p.read_bytes() for p in study.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("command", [["decks"], ["decks", "--check"]])
@pytest.mark.parametrize(
    ("text", "match"),
    [(b"[]\n", "not a JSON object"), (b"{\n", "not JSON")],
)
def test_a_manifest_that_is_not_a_json_object_is_refused(
    tmp_path, capsys, command, text, match
):
    root = _tree(tmp_path)
    (root / ps.STUDY_DIR / ps.MANIFEST_NAME).write_bytes(text)
    assert _cli().main([*command, "--repo-root", str(root)]) != 0
    err = capsys.readouterr().err
    assert err.startswith("refused:") and match in err


def test_an_os_error_while_writing_is_refused_not_a_traceback(tmp_path, capsys):
    root = _tree(tmp_path)
    deck = root / ps.STUDY_DIR / "decks/inputs.3d.P_s35"
    deck.unlink()
    deck.mkdir()
    assert _cli().main(["decks", "--repo-root", str(root)]) != 0
    assert capsys.readouterr().err.startswith("refused:")


def test_protected_init_refuses_a_missing_protected_file(tmp_path, capsys):
    root = _tree(tmp_path)
    _strip_protected(root)
    rel = "examples/settling_check/settling_report.json"
    (root / rel).unlink()
    assert _cli().main(["protected", "--init", "--repo-root", str(root)]) != 0
    assert f"{rel}: missing" in capsys.readouterr().err


# --------------------------------------------------------------------------- fix re-review


def test_the_noise_key_message_names_the_noise_run_only_for_that_key():
    base = (REPO_ROOT / _row("P_s55").base_deck).read_text(encoding="utf-8")
    with pytest.raises(ps.UndeclaredKeyError, match="only the noise run sets it"):
        ps.render_study_deck(base, {"amr.max_grid_size": "16"}, header="h", noise=False)
    with pytest.raises(ps.UndeclaredKeyError) as refused:
        ps.render_study_deck(base, {"ns.cfl": "1"}, header="h", noise=False)
    assert "noise" not in str(refused.value)


@pytest.mark.parametrize("command", [["decks", "--check"], ["protected", "--init"]])
def test_a_manifest_that_is_not_utf8_is_refused_by_name(tmp_path, capsys, command):
    root = _tree(tmp_path)
    (root / ps.STUDY_DIR / ps.MANIFEST_NAME).write_bytes(b"\xff{}\n")
    assert _cli().main([*command, "--repo-root", str(root)]) != 0
    err = capsys.readouterr().err
    assert err.startswith("refused:") and f"{ps.MANIFEST_NAME}: not UTF-8" in err


def test_an_os_error_in_protected_init_is_refused_not_a_traceback(
    tmp_path, capsys, monkeypatch
):
    root = _tree(tmp_path)
    _strip_protected(root)

    def fail(self, data):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_bytes", fail)
    assert _cli().main(["protected", "--init", "--repo-root", str(root)]) != 0
    err = capsys.readouterr().err
    assert err.startswith("refused:") and "disk full" in err
