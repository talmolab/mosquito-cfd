"""Domain-study decks (add-settling-domain-check task 3.1, #204).

Every deck differs from its committed coarse corpus deck in exactly a declared key set, at
unchanged grid spacing; each static check is its own function, tested directly.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from mosquito_cfd.force_surrogate.sweep import derive_run_duration

REPO = Path(__file__).resolve().parents[1]
STUDY = REPO / "examples" / "settling_check_domain"
DRIVER = STUDY / "generate_decks.py"
COARSE_IMAGE = (
    "ghcr.io/talmolab/mosquito-cfd@sha256:"
    "07625ce41bef8dae5983afddf5a3d09a3fb7706cb29292d19a479600967b24d3"
)
LONG_KEYS = {
    "max_step",
    "stop_time",
    "amrex.the_arena_init_size",
    "amr.check_int",
    "amr.plot_per",
    "amr.check_per",
    "amr.derive_plot_vars",
}
LARGE_KEYS = LONG_KEYS | {
    "geometry.prob_hi",
    "amr.n_cell",
    "particle_inputs.x",
    "particle_inputs.z",
    "particle_inputs.hinge_x",
    "particle_inputs.hinge_z",
}
ZONLY_KEYS = LONG_KEYS | {
    "geometry.prob_hi",
    "amr.n_cell",
    "particle_inputs.z",
    "particle_inputs.hinge_z",
}
F_STAR = {"s35_f085_p30": 0.85, "s45_f100_p30": 1.0, "s55_f115_p30": 1.15}
RUNS = [
    *(f"current_{c}" for c in F_STAR),
    *(f"large_{c}" for c in F_STAR),
    "zonly_s55_f115_p30",
]


@pytest.fixture(scope="module")
def gd():
    spec = importlib.util.spec_from_file_location("domain_generate_decks", DRIVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def built(gd):
    return gd.build(REPO)


@pytest.fixture(scope="module")
def manifest(built):
    return json.loads(built["settling_manifest.json"])


def _entries(manifest) -> dict[str, dict]:
    return {
        e["name"]: e
        for e in [
            *manifest["runs"],
            *manifest["controls"],
            *manifest["probes"],
        ]
    }


def _parse(gd, text: str) -> dict[str, str]:
    return gd.parse_deck_text(text)


def _source(entry) -> str:
    return (REPO / entry["source_deck"]).read_text(encoding="utf-8")


def _deck(built, entry) -> str:
    return built[entry["deck"]].decode("utf-8")


def _set(gd, text: str, **values: str) -> str:
    return gd.rewrite_deck(text, {k.replace("__", "."): v for k, v in values.items()})


# ----------------------------------------------------------------- the decks and manifest


def test_runs_controls_and_probe_are_declared(manifest):
    assert [e["name"] for e in manifest["runs"]] == RUNS
    assert [e["name"] for e in manifest["controls"]] == ["current_c1_s55_f115_p30"]
    assert [e["name"] for e in manifest["probes"]] == ["probe_large_s55_f115_p30"]
    assert manifest["frames_per_beat"] == 20
    assert manifest["n_wingbeats"] == 12


def test_declared_controls_per_domain(manifest):
    for entry in manifest["runs"]:
        want = ["C3", "C4", "C5"] if entry["grid"] == "current" else ["C4"]
        assert entry["controls"] == want, entry["name"]
    probe = manifest["probes"][0]
    assert probe["controls"] == ["C4"] and probe["kind"] == "probe"
    assert manifest["controls"][0]["kind"] == "C1"


@pytest.mark.parametrize("name", RUNS)
def test_long_deck_key_values(gd, built, manifest, name):
    entry = _entries(manifest)[name]
    config = entry["config"]
    f_star = F_STAR[config]
    deck = _parse(gd, _deck(built, entry))
    max_step, stop_time = derive_run_duration(f_star, n_wingbeats=12)
    assert int(deck["max_step"]) == max_step == entry["max_step"]
    assert float(deck["stop_time"]) == stop_time == entry["stop_time"]
    assert float(deck["amr.plot_per"]) == 1.0 / (20 * f_star)
    assert float(deck["amr.check_per"]) == 1.0 / f_star
    assert deck["amr.check_int"] == "-1"
    assert deck["amr.derive_plot_vars"] == "avg_pressure"
    assert deck["amrex.the_arena_init_size"] == "12884901888"
    assert entry["n_wingbeats"] == 12
    assert entry["image"] == COARSE_IMAGE
    assert entry["source_deck"] == f"examples/prelim_sweep/inputs/inputs.3d.{config}"
    source = REPO / entry["source_deck"]
    assert (
        entry["source_deck_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    )
    assert entry["deck_sha256"] == hashlib.sha256(built[entry["deck"]]).hexdigest()
    keys = {"current": LONG_KEYS, "large": LARGE_KEYS, "zonly": ZONLY_KEYS}[
        entry["grid"]
    ]
    assert set(entry["declared_keys"]) == keys


def test_twelve_beat_step_counts(manifest):
    steps = {e["name"]: e["max_step"] for e in manifest["runs"]}
    assert steps["current_s35_f085_p30"] == 28235
    assert steps["current_s45_f100_p30"] == 24000
    assert steps["current_s55_f115_p30"] == 20870


def test_domain_blocks(manifest):
    entries = _entries(manifest)
    assert entries["large_s55_f115_p30"]["domain"] == {
        "prob_hi": [16.0, 8.0, 24.0],
        "n_cell": [128, 64, 192],
        "hinge": [8.0, 0.5, 18.0],
        "offset_cells": [32, 0, 112],
    }
    assert entries["zonly_s55_f115_p30"]["domain"]["offset_cells"] == [0, 0, 112]
    assert entries["current_s55_f115_p30"]["domain"]["offset_cells"] == [0, 0, 0]


def test_c1_deck_is_192s_byte_for_byte(built, manifest):
    entry = manifest["controls"][0]
    theirs = REPO / "examples/settling_check/coarse/controls/inputs.3d.c1_s55_f115_p30"
    assert built[entry["deck"]] == theirs.read_bytes()
    assert entry["max_step"] == 400


def test_probe_differs_from_large_s55_only_in_max_step(gd, built, manifest):
    entries = _entries(manifest)
    probe = _parse(gd, _deck(built, entries["probe_large_s55_f115_p30"]))
    large = _parse(gd, _deck(built, entries["large_s55_f115_p30"]))
    diff = {k for k in set(probe) | set(large) if probe.get(k) != large.get(k)}
    assert diff == {"max_step"}
    assert probe["max_step"] == "400"
    assert entries["probe_large_s55_f115_p30"]["max_step"] == 400


def test_every_generated_file_is_lf_only(built):
    for rel, data in built.items():
        assert b"\r" not in data, rel


def test_sweep_manifests_point_at_the_decks(built, manifest):
    for domain in ("current", "large", "zonly"):
        sweep = json.loads(built[f"{domain}/sweep_manifest.json"])
        assert sweep["n_wingbeats"] == 12
        names = [c["name"] for c in sweep["configs"]]
        want = [e["config"] for e in manifest["runs"] if e["grid"] == domain]
        assert names == want
        for config in sweep["configs"]:
            assert f"{domain}/{config['input_file']}" in built


# ----------------------------------------------------------------- static checks, directly


def test_committed_decks_pass_every_static_check(gd, built, manifest):
    for entry in [*manifest["runs"], *manifest["probes"]]:
        assert gd.static_problems(_source(entry), _deck(built, entry)) == [], entry[
            "name"
        ]


def test_undeclared_geometry_change_fails_and_writes_nothing(gd, tmp_path, monkeypatch):
    real = gd.domain_values

    def with_y(domain):
        values = real(domain)
        return {**values, "particle_inputs.y": "2.5"} if domain == "large" else values

    monkeypatch.setattr(gd, "domain_values", with_y)
    with pytest.raises(ValueError, match="particle_inputs.y"):
        gd.generate(REPO, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_hinge_moved_without_the_wing_fails_the_offset_check(gd, built, manifest):
    entry = _entries(manifest)["large_s55_f115_p30"]
    deck = _set(gd, _deck(built, entry), particle_inputs__z="4.0")
    problems = gd.check_offsets_equal(_parse(gd, _source(entry)), _parse(gd, deck))
    assert problems and "offset" in problems[0]


def test_half_cell_offset_fails_only_the_whole_cell_check(gd, built, manifest):
    entry = _entries(manifest)["large_s55_f115_p30"]
    deck = _set(
        gd,
        _deck(built, entry),
        particle_inputs__x="8.0625",
        particle_inputs__hinge_x="8.0625",
    )
    by_check = gd.static_problems_by_check(_source(entry), deck)
    failing = {name for name, problems in by_check.items() if problems}
    assert failing == {"whole_cell_offsets"}


def test_changed_grid_spacing_fails_naming_the_axis(gd, built, manifest):
    entry = _entries(manifest)["large_s55_f115_p30"]
    deck = _set(gd, _deck(built, entry), amr__n_cell="64 32 96")
    problems = gd.check_cell_size(_parse(gd, deck))
    assert problems
    assert any("x" in p and "0.25" in p for p in problems)


def test_block_size_mismatch_fails_only_that_check(gd, built, manifest):
    entry = _entries(manifest)["current_s55_f115_p30"]
    deck = _set(
        gd, _deck(built, entry), geometry__prob_hi="8. 4. 7.5", amr__n_cell="64 32 60"
    )
    by_check = gd.static_problems_by_check(_source(entry), deck)
    failing = {name for name, problems in by_check.items() if problems}
    assert failing == {"block_size"}


def test_swept_extent_known_answer(gd, built, manifest):
    entry = _entries(manifest)["current_s55_f115_p30"]
    margins = gd.swept_margins(_parse(gd, _deck(built, entry)))
    assert set(margins) == {"x_lo", "x_hi", "z_lo", "z_hi"}
    assert margins["x_hi"] == pytest.approx(0.028, abs=0.001)
    assert margins["x_lo"] == pytest.approx(0.028, abs=0.001)


def test_swept_extent_fails_when_the_wing_leaves_the_domain(gd, built, manifest):
    entry = _entries(manifest)["current_s55_f115_p30"]
    deck = _set(
        gd,
        _deck(built, entry),
        particle_inputs__x="3.9",
        particle_inputs__hinge_x="3.9",
    )
    problems = gd.check_swept_extent(_parse(gd, deck))
    assert problems and "x" in problems[0]


def test_hinge_not_at_span_root_fails(gd, built, manifest):
    entry = _entries(manifest)["large_s55_f115_p30"]
    deck = _set(gd, _deck(built, entry), particle_inputs__hinge_y="2.0")
    assert gd.check_hinge_at_span_root(deck)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("ns.cfl", "0.6"),
        ("ns.lo_bc", "2 0 2"),
        ("ns.fixed_dt", "0.00025"),
        ("ns.init_iter", "2"),
        ("ns.vel_visc_coef", "0.2"),
        ("particle_inputs.kinematics_pitch_amp", "45.0"),
    ],
)
def test_changed_physics_fails_the_unchanged_check(gd, built, manifest, key, value):
    entry = _entries(manifest)["large_s55_f115_p30"]
    deck = gd.rewrite_deck(_deck(built, entry), {key: value})
    problems = gd.check_unchanged_physics(_parse(gd, _source(entry)), _parse(gd, deck))
    assert problems and key in problems[0]


# ----------------------------------------------------------------- generate and --check


def test_regeneration_is_byte_identical(gd, tmp_path):
    gd.generate(REPO, tmp_path)
    produced = sorted(
        p.relative_to(tmp_path) for p in tmp_path.rglob("*") if p.is_file()
    )
    assert produced
    for rel in produced:
        assert (tmp_path / rel).read_bytes() == (STUDY / rel).read_bytes(), rel


def test_check_mode_passes_on_the_committed_tree():
    proc = subprocess.run(
        [sys.executable, str(DRIVER), "--check"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def _copy_tree(gd, tmp_path) -> Path:
    root = tmp_path / "study"
    gd.generate(REPO, root)
    return root


def test_check_flags_a_stale_deck(gd, tmp_path):
    root = _copy_tree(gd, tmp_path)
    deck = root / "large" / "inputs" / "inputs.3d.s55_f115_p30"
    deck.write_bytes(deck.read_bytes() + b"# edited\n")
    assert gd.check_tree(REPO, root) == [
        "stale or missing: large/inputs/inputs.3d.s55_f115_p30"
    ]


def test_check_flags_a_stale_manifest(gd, tmp_path):
    root = _copy_tree(gd, tmp_path)
    (root / "settling_manifest.json").write_text("{}\n", encoding="utf-8", newline="\n")
    (root / "zonly" / "sweep_manifest.json").unlink()
    assert gd.check_tree(REPO, root) == [
        "stale or missing: settling_manifest.json",
        "stale or missing: zonly/sweep_manifest.json",
    ]


def test_check_flags_an_orphan(gd, tmp_path):
    root = _copy_tree(gd, tmp_path)
    (root / "zonly" / "inputs" / "inputs.3d.s35_f085_p30").write_text(
        "x\n", encoding="utf-8"
    )
    (root / "large" / "probe" / "inputs.3d.old").write_text("x\n", encoding="utf-8")
    assert gd.check_tree(REPO, root) == [
        "not generated (orphan): large/probe/inputs.3d.old",
        "not generated (orphan): zonly/inputs/inputs.3d.s35_f085_p30",
    ]


def test_committed_manifest_matches_build(built):
    for rel in ("settling_manifest.json", "current/sweep_manifest.json"):
        assert (STUDY / rel).read_bytes() == built[rel]


def test_every_generated_file_is_tracked(built):
    proc = subprocess.run(
        ["git", "ls-files", "--", "examples/settling_check_domain"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    )
    tracked = {
        line.removeprefix("examples/settling_check_domain/")
        for line in proc.stdout.split()
    }
    missing = sorted(set(built) - tracked)
    assert missing == []


# ----------------------------------------------------------------- gitignore (task 3.3)


def _ignored(path: str) -> bool:
    proc = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", path], cwd=REPO, capture_output=True
    )
    # 0 = ignored, 1 = not ignored; anything else is a git error, never "not ignored".
    assert proc.returncode in (0, 1), proc.stderr
    return proc.returncode == 0


@pytest.mark.parametrize(
    "path",
    [
        "examples/settling_check_domain/runs/large_s55_f115_p30/IB_Particle_1.csv",
        "examples/settling_check_domain/large/runs/x/plt00000/Header",
    ],
)
def test_run_directories_are_ignored(path):
    assert _ignored(path)


@pytest.mark.parametrize(
    "path",
    [
        "examples/settling_check_domain/large/inputs/inputs.3d.s55_f115_p30",
        "examples/settling_check_domain/records/large_s55_f115_p30.json",
        "examples/settling_check_domain/probes/probe_large_s55_f115_p30.json",
        "examples/settling_check_domain/settling_manifest.json",
    ],
)
def test_committed_artifacts_are_not_ignored(path):
    assert not _ignored(path)


def test_swept_extent_refuses_a_deck_with_deviation(gd, built, manifest):
    entry = _entries(manifest)["current_s55_f115_p30"]
    deck = gd.rewrite_deck(
        _deck(built, entry), {"particle_inputs.kinematics_deviation_amp": "5.0"}
    )
    problems = gd.check_swept_extent(_parse(gd, deck))
    assert problems and "deviation" in problems[0]
