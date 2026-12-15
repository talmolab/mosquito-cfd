"""The mosquito reference pilot's decks, generated into temporary directories (task 3.3).

OpenSpec change ``add-mosquito-reference-point`` (advances #201, #237, #79), requirement "Pilot
decks are generated, checked, and use the decided box". Expected values are written here from
the spec's tables, not read from the module. The assertion on the committed decks against the
``## Boundary model`` table is in ``test_boundary_docs.py`` (task 3.8).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from test_boundary_docs import (
    _block_values,
    deck_keys,
    deck_rule_failures,
    is_flapping_wing_deck,
)

from mosquito_cfd.benchmarks import mosquito_reference as mr

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "mosquito_reference.py"
BASE = REPO_ROOT / "examples" / "flapping_wing" / "inputs.3d.validation"
PREFIX = "examples/mosquito_reference/"

# The spec's declared set: the eleven box keys and the twelve others.
DECLARED = {
    "geometry.prob_lo",
    "geometry.prob_hi",
    "geometry.is_periodic",
    "ns.lo_bc",
    "ns.hi_bc",
    "particle_inputs.x",
    "particle_inputs.y",
    "particle_inputs.z",
    "particle_inputs.hinge_x",
    "particle_inputs.hinge_y",
    "particle_inputs.hinge_z",
    "amr.n_cell",
    "ns.vel_visc_coef",
    "particle_inputs.kinematics_stroke_amp",
    "particle_inputs.kinematics_frequency",
    "particle_inputs.kinematics_pitch_amp",
    "ns.fixed_dt",
    "ns.cfl",
    "max_step",
    "stop_time",
    "amr.plot_int",
    "amr.check_int",
    "amrex.the_arena_init_size",
}
BOX = {
    "geometry.prob_lo": "0. -4. 0.",
    "geometry.prob_hi": "8. 8. 8.",
    "geometry.is_periodic": "0 0 0",
    "ns.lo_bc": "2 2 2",
    "ns.hi_bc": "2 2 2",
    "particle_inputs.x": "4.0",
    "particle_inputs.y": "2.0",
    "particle_inputs.z": "4.0",
    "particle_inputs.hinge_x": "4.0",
    "particle_inputs.hinge_y": "0.5",
    "particle_inputs.hinge_z": "4.0",
}
KIN = {
    "mref": {
        "ns.vel_visc_coef": "0.02774",
        "particle_inputs.kinematics_stroke_amp": "21.33",
        "particle_inputs.kinematics_frequency": "1.0",
        "particle_inputs.kinematics_pitch_amp": "30.0",
    },
    "val": {
        "ns.vel_visc_coef": "0.115",
        "particle_inputs.kinematics_stroke_amp": "70.0",
        "particle_inputs.kinematics_frequency": "1.0",
        "particle_inputs.kinematics_pitch_amp": "45.0",
    },
}
# name: (kinematics, amr.n_cell, stop_time, max_step, arena)
DECKS = {
    "MREF_C": ("mref", "64 96 64", "8.0", "35200", "12884901888"),
    "MREF_M": ("mref", "128 192 128", "8.0", "35200", "12884901888"),
    "MREF_F": ("mref", "256 384 256", "2.25", "9900", "34359738368"),
    "VAL_C": ("val", "64 96 64", "8.0", "35200", "12884901888"),
    "VAL_M": ("val", "128 192 128", "8.0", "35200", "12884901888"),
    "VAL_F": ("val", "256 384 256", "2.25", "9900", "34359738368"),
    "VAL_F_PROBE": ("val", "256 384 256", "1.0", "4400", "34359738368"),
    "MREF_F_PROBE": ("mref", "256 384 256", "0.1", "440", "34359738368"),
    "VAL_C_PROBE": ("val", "64 96 64", "0.1", "440", "12884901888"),
}
PROBE_OF = {"VAL_F_PROBE": "VAL_F", "MREF_F_PROBE": "MREF_F", "VAL_C_PROBE": "VAL_C"}


def _cli():
    spec = importlib.util.spec_from_file_location("mosquito_reference_cli", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _snapshot(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


@pytest.fixture(scope="module")
def generated(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("mref") / "pilot"
    assert _cli().main(["decks", "--pilot-dir", str(folder)]) == 0
    return folder


@pytest.fixture(scope="module")
def decks(generated) -> dict[str, str]:
    return {
        p.name.removeprefix("inputs.3d."): p.read_text(encoding="utf-8")
        for p in (generated / "decks").iterdir()
    }


def test_the_nine_decks_and_the_manifest_are_written(generated, decks):
    assert set(decks) == set(DECKS)
    assert sorted(_snapshot(generated)) == sorted(
        [f"decks/inputs.3d.{n}" for n in DECKS] + ["mref_manifest.json"]
    )
    for path in (generated / "decks").iterdir():
        assert b"\r" not in path.read_bytes()


@pytest.mark.parametrize("name", sorted(DECKS))
def test_each_deck_sets_exactly_the_declared_keys(decks, name):
    """Scenario: Each deck sets exactly the declared keys, at the tabled values (the keys)."""
    base = deck_keys(BASE.read_text(encoding="utf-8"))
    deck = deck_keys(decks[name])
    changed = {k for k, v in deck.items() if base.get(k) != v}
    assert changed <= DECLARED
    assert DECLARED <= set(deck)
    assert set(base) <= set(deck)  # nothing of the base is dropped


@pytest.mark.parametrize("name", sorted(DECKS))
def test_each_deck_holds_the_tabled_values(decks, name):
    """Scenario: Each deck sets exactly the declared keys, at the tabled values (the values)."""
    kin, cells, stop, max_step, arena = DECKS[name]
    deck = deck_keys(decks[name])
    expected = {
        **BOX,
        **KIN[kin],
        "amr.n_cell": cells,
        "stop_time": stop,
        "max_step": max_step,
        "amrex.the_arena_init_size": arena,
        "ns.fixed_dt": "0.00025",
        "ns.cfl": "0.6",
        "amr.plot_int": "-1",
        "amr.check_int": "-1",
    }
    assert {k: deck[k] for k in expected} == expected
    assert deck["particle_inputs.geometry_file"] == "wing.vertex"


@pytest.mark.parametrize("probe", sorted(PROBE_OF))
def test_a_probe_deck_differs_from_its_runs_only_in_length(decks, probe):
    """Scenario: A probe deck differs from its run's deck only in length."""
    a, b = deck_keys(decks[probe]), deck_keys(decks[PROBE_OF[probe]])
    assert set(a) == set(b)
    assert {k for k in a if a[k] != b[k]} == {"stop_time", "max_step"}


def test_an_undeclared_override_is_refused_and_nothing_is_written(tmp_path):
    """Scenario: An undeclared override is refused."""
    runs = (
        mr.RunRow(
            "MREF_C",
            "mref",
            0.125,
            8.0,
            "a5000",
            extra_overrides=(("amr.max_grid_size", "64"),),
        ),
        *mr.RUN_TABLE[1:],
    )
    with pytest.raises(mr.UndeclaredKeyError, match=r"amr\.max_grid_size"):
        files = mr.build_pilot_files(REPO_ROOT, runs=runs)
        mr.write_pilot_files(files, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_declared_extra_override_is_written(tmp_path):
    runs = (
        mr.RunRow("MREF_C", "mref", 0.125, 8.0, "a5000", (("amr.plot_int", "100"),)),
        *mr.RUN_TABLE[1:],
    )
    files = mr.build_pilot_files(REPO_ROOT, runs=runs)
    assert deck_keys(files["decks/inputs.3d.MREF_C"].decode())["amr.plot_int"] == "100"


@pytest.mark.parametrize("name", sorted(DECKS))
def test_each_deck_is_a_flapping_wing_deck(decks, name):
    assert is_flapping_wing_deck(f"{PREFIX}decks/inputs.3d.{name}", decks[name])


def test_the_decks_pass_the_decided_box_rule(decks):
    """Scenario: The decks pass the decided-box check (the checker's injectable form)."""
    paths = {f"{PREFIX}decks/inputs.3d.{n}": text for n, text in decks.items()}
    failures, _ = deck_rule_failures(
        sorted(paths), paths.__getitem__, _block_values(), listed={}, study=()
    )
    assert failures == []
    # Negative control: the same checker names a deck with one box key moved.
    bad = dict(paths)
    path = f"{PREFIX}decks/inputs.3d.VAL_M"
    bad[path] = bad[path].replace(
        "particle_inputs.hinge_y = 0.5", "particle_inputs.hinge_y = 0.6"
    )
    failures, _ = deck_rule_failures(
        sorted(bad), bad.__getitem__, _block_values(), listed={}, study=()
    )
    assert failures == [f"{path}: particle_inputs.hinge_y"]


def test_the_manifest_records_each_deck_and_the_inputs(generated, decks):
    manifest = json.loads(
        (generated / "mref_manifest.json").read_text(encoding="utf-8")
    )
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    assert manifest["base_deck"] == {
        "path": "examples/flapping_wing/inputs.3d.validation",
        "sha256": sha(BASE),
    }
    vertex = REPO_ROOT / "examples" / "flapping_wing" / "wing.vertex"
    assert manifest["wing_vertex"] == {
        "path": "examples/flapping_wing/wing.vertex",
        "sha256": sha(vertex),
    }
    assert manifest["image"] == (
        "ghcr.io/talmolab/mosquito-cfd@sha256:"
        "bdfbc990f31b446b691126ca6453e816974d00ae5749f2f377d6d55a40f90271"
    )
    entries = {d["name"]: d for d in manifest["decks"]}
    assert set(entries) == set(DECKS)
    for name, (kin, cells, stop, max_step, _) in DECKS.items():
        e = entries[name]
        assert e["sha256"] == sha(generated / e["path"])
        assert e["path"] == f"decks/inputs.3d.{name}"
        assert e["kind"] == ("probe" if name in PROBE_OF else "run")
        assert e["run"] == PROBE_OF.get(name, name)
        assert e["kinematics"] == kin
        assert e["nu_star"] == float(KIN[kin]["ns.vel_visc_coef"])
        assert " ".join(map(str, e["n_cell"])) == cells
        assert e["stop_time"] == float(stop) and e["max_step"] == int(max_step)
        assert e["host_class"] == ("a40" if name.endswith(("_F", "PROBE")) else "a5000")


def _stale(copy: Path, change: str) -> str:
    """Make one stale change to ``copy``; return the file the check must name."""
    deck = copy / "decks" / "inputs.3d.MREF_M"
    manifest = copy / "mref_manifest.json"
    if change == "digit":
        deck.write_bytes(deck.read_bytes().replace(b"35200", b"35201"))
        return "decks/inputs.3d.MREF_M: differs from the regenerated bytes"
    if change == "deleted":
        deck.unlink()
        return "decks/inputs.3d.MREF_M: missing"
    if change == "extra":
        (copy / "decks" / "inputs.3d.EXTRA").write_bytes(deck.read_bytes())
        return "decks/inputs.3d.EXTRA: not a generated deck"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if change == "deck-sha":
        data["decks"][0]["sha256"] = "0" * 64
    elif change == "base-sha":
        data["base_deck"]["sha256"] = "0" * 64
    elif change == "image":
        data["image"] = data["image"][:-1] + "0"
    manifest.write_bytes(mr.manifest_bytes(data))
    return "mref_manifest.json: differs from the regenerated bytes"


@pytest.mark.parametrize(
    "change", ["digit", "deleted", "extra", "deck-sha", "base-sha", "image"]
)
def test_a_stale_deck_is_caught_and_nothing_is_written(
    generated, tmp_path, capsys, change
):
    """Scenario: A stale deck is caught."""
    copy = tmp_path / "copy"
    shutil.copytree(generated, copy)
    expected = _stale(copy, change)
    before = _snapshot(copy)
    capsys.readouterr()
    assert _cli().main(["decks", "--check", "--pilot-dir", str(copy)]) == 1
    drift = [
        line.removeprefix("drift: ")
        for line in capsys.readouterr().err.splitlines()
        if line.startswith("drift: ")
    ]
    assert drift == [expected]
    assert _snapshot(copy) == before


def test_check_passes_on_a_fresh_generation(generated, capsys):
    before = _snapshot(generated)
    assert _cli().main(["decks", "--check", "--pilot-dir", str(generated)]) == 0
    assert _snapshot(generated) == before


def test_decks_removes_a_stale_deck_and_refuses_a_stranger(generated, tmp_path):
    copy = tmp_path / "copy"
    shutil.copytree(generated, copy)
    (copy / "decks" / "inputs.3d.OLD").write_text("x\n", encoding="utf-8")
    assert _cli().main(["decks", "--pilot-dir", str(copy)]) == 0
    assert _snapshot(copy) == _snapshot(generated)
    (copy / "decks" / "notes.txt").write_text("x\n", encoding="utf-8")
    before = _snapshot(copy)
    assert _cli().main(["decks", "--pilot-dir", str(copy)]) == 1
    assert _snapshot(copy) == before


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout


def test_decks_on_a_temporary_directory_changes_no_tracked_file(tmp_path):
    """Scenario: The committed decks match the generator (decks --pilot-dir writes nowhere else)."""
    before = (
        _git("status", "--porcelain", "--untracked-files=all"),
        _git("diff", "HEAD"),
    )
    assert _cli().main(["decks", "--pilot-dir", str(tmp_path / "p")]) == 0
    after = (
        _git("status", "--porcelain", "--untracked-files=all"),
        _git("diff", "HEAD"),
    )
    assert after == before


def test_the_committed_decks_match_the_generator(capsys):
    """Scenario: The committed decks match the generator (decks --check on the committed copy)."""
    committed = REPO_ROOT / "examples" / "mosquito_reference"
    before = _snapshot(committed)
    assert _cli().main(["decks", "--check"]) == 0
    assert _snapshot(committed) == before
    assert sorted(p for p in before if p.startswith("decks/")) == sorted(
        f"decks/inputs.3d.{n}" for n in DECKS
    )
