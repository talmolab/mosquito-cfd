"""Tests for the pre-registered boundary pilot (OpenSpec change ``decide-boundary-model``).

Each test names the spec scenario it implements (capability ``flapping-wing-boundary-model``).
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path

import _spec_claims as sc
import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.benchmarks import boundary_pilot as bp

REPO = Path(__file__).resolve().parents[1]
PILOT_DIR = REPO / "examples" / "boundary_pilot"
PREREGISTRATION = PILOT_DIR / "PREREGISTRATION.md"
CAPABILITY = "flapping-wing-boundary-model"


# ------------------------------------------------------------------ Pre-registered constants


def _spec_constants_text() -> str:
    return sc.effective_block(CAPABILITY, "Pre-registered constants")


def test_constants_agree():
    """Scenario: Constants agree (all 14 names, equal values, in all three sources)."""
    spec = bp.parse_constants_table(_spec_constants_text())
    prereg = bp.read_constants_block(PREREGISTRATION.read_text(encoding="utf-8"))
    module = bp.preregistered_values()
    assert len(bp.PREREGISTERED_NAMES) == 14
    for source in (spec, prereg, module):
        assert sorted(source) == sorted(bp.PREREGISTERED_NAMES)
    assert bp.constants_mismatches(spec=spec, preregistration=prereg) == []


def test_the_constants_have_their_registered_values():
    assert bp.preregistered_values() == {
        "TAU_FORCE": 0.02,
        "TAU_MOMENT": 0.02,
        "TAU_VV_NORMAL": 0.05,
        "TAU_VV_CHORD": 0.10,
        "EPS_INFLATION": 3.0,
        "REFERENCE_FRACTION": 0.5,
        "PHASE_START": 0.05,
        "GATE_CELLS": 2,
        "N_BEATS": 4,
        "STEP_HEADROOM": 1.1,
        "R_MARGIN_RATIO": 1.5,
        "K_MIN": 1.42,
        "K_MAX": 6.0,
        "NOISE_GATE_FRACTION": 0.05,
    }


def _sources():
    return (
        bp.parse_constants_table(_spec_constants_text()),
        bp.read_constants_block(PREREGISTRATION.read_text(encoding="utf-8")),
    )


@pytest.mark.parametrize("which", ["spec", "preregistration", "module"])
def test_one_edited_value_is_a_mismatch(which, monkeypatch):
    """Scenario: Constants agree -- an edit in one place only fails."""
    spec, prereg = _sources()
    name = {"spec": "TAU_MOMENT", "preregistration": "K_MAX", "module": "GATE_CELLS"}[
        which
    ]
    if which == "spec":
        spec = {**spec, name: 0.05}
    elif which == "preregistration":
        prereg = {**prereg, name: 5.0}
    else:
        monkeypatch.setattr(bp, name, 3)
    problems = bp.constants_mismatches(spec=spec, preregistration=prereg)
    assert problems and all(p.startswith(f"{name}:") for p in problems)


@pytest.mark.parametrize("which", ["spec", "preregistration", "module"])
def test_a_missing_constant_is_a_mismatch(which, monkeypatch):
    """Scenario: Constants agree -- a constant missing from any one place fails."""
    spec, prereg = _sources()
    if which == "spec":
        spec.pop("PHASE_START")
    elif which == "preregistration":
        prereg.pop("PHASE_START")
    else:
        monkeypatch.setattr(
            bp,
            "PREREGISTERED_NAMES",
            tuple(n for n in bp.PREREGISTERED_NAMES if n != "PHASE_START"),
        )
    assert any("PHASE_START" in p for p in bp.constants_mismatches(spec, prereg))


def test_an_empty_parse_raises():
    """Scenario: Constants agree -- a parse that finds zero rows fails."""
    with pytest.raises(ValueError, match="no constant"):
        bp.parse_constants_table("| constant | value |\n|---|---|\n")
    with pytest.raises(ValueError, match="boundary-constants"):
        bp.read_constants_block("no block here")
    empty_block = f"{bp.CONSTANTS_BLOCK_START}\n```\n```\n{bp.CONSTANTS_BLOCK_END}\n"
    with pytest.raises(ValueError, match="no constant"):
        bp.read_constants_block(empty_block)


def test_the_parsers_refuse_a_repeated_or_malformed_constant():
    with pytest.raises(ValueError, match="twice"):
        bp.parse_constants_table("| `K_MAX` | 6.0 |\n| `K_MAX` | 6.0 |\n")
    block = f"{bp.CONSTANTS_BLOCK_START}\nK_MAX = 6.0\nK_MAX = 6.0\n{bp.CONSTANTS_BLOCK_END}"
    with pytest.raises(ValueError, match="twice"):
        bp.read_constants_block(block)
    block = f"{bp.CONSTANTS_BLOCK_START}\nK_MAX: 6.0\n{bp.CONSTANTS_BLOCK_END}"
    with pytest.raises(ValueError, match="NAME = value"):
        bp.read_constants_block(block)


# ------------------------------------------------------------------ Boundary pilot box set

S55_DECK = REPO / "examples" / "prelim_sweep" / "inputs" / "inputs.3d.s55_f115_p30"
VAL_DECK = REPO / "examples" / "flapping_wing" / "inputs.3d.validation"
MANIFEST = PILOT_DIR / "pilot_manifest.json"
DECKS_DIR = PILOT_DIR / "decks"
FACTOR_AXIS = {"Y_PER": 1, "Y_HALF": 1, "Z_WALL": 2, "Z_OUT": 2, "X_TIGHT": 0}
DOMAIN_KEYS = (
    "geometry.prob_lo",
    "geometry.prob_hi",
    "geometry.is_periodic",
    "amr.n_cell",
    "ns.lo_bc",
    "ns.hi_bc",
)


def test_the_ten_boxes_in_table_order():
    assert list(bp.BOXES) == [
        "R",
        "R2",
        "R3",
        "CUR_WALL",
        "CUR_OUT",
        "Y_PER",
        "Y_HALF",
        "Z_WALL",
        "Z_OUT",
        "X_TIGHT",
    ]
    assert bp.BOXES["R3"] == bp.Box(
        "R3",
        (-14, -12, -20),
        (22, 20, 20),
        (0, 0, 0),
        (2, 2, 2),
        (2, 2, 2),
        (288, 256, 320),
    )
    assert bp.BOXES["Y_HALF"].lo_bc == (2, 3, 2)
    assert bp.BOXES["CUR_WALL"].cells == 64 * 32 * 64


def test_box_geometry_is_consistent():
    """Scenario: Box geometry is consistent."""
    for box in bp.BOXES.values():
        for axis in range(3):
            lo, hi = box.prob_lo[axis], box.prob_hi[axis]
            assert (hi - lo) / box.n_cell[axis] == 0.125, (box.name, axis)
            assert float(lo).is_integer() and float(hi).is_integer(), box.name
            if box.is_periodic[axis]:
                assert box.lo_bc[axis] == box.hi_bc[axis] == 0, (box.name, axis)
            else:
                assert box.lo_bc[axis] in (2, 3, 4) and box.hi_bc[axis] in (2, 3, 4)
            assert lo < bp.HINGE[axis] < hi, (box.name, axis)
        assert bp.box_problems(box) == []


def test_box_problems_name_each_violation():
    bad = bp.Box(
        "BAD", (0, 0, 0), (8, 4, 8), (0, 1, 0), (2, 2, 0), (2, 0, 2), (64, 30, 64)
    )
    problems = bp.box_problems(bad)
    assert any("spacing" in p and "y" in p for p in problems)
    assert any("periodic" in p for p in problems)
    assert any("code 0" in p for p in problems)
    off = bp.Box(
        "OFF", (0.5, 0, 0), (8.5, 4, 8), (0, 1, 0), (2, 0, 2), (2, 0, 2), (64, 32, 64)
    )
    assert any("integer" in p for p in bp.box_problems(off))
    outside = bp.Box(
        "OUT", (5, 0, 0), (13, 4, 8), (0, 1, 0), (2, 0, 2), (2, 0, 2), (64, 32, 64)
    )
    assert any("hinge" in p for p in bp.box_problems(outside))


def test_factor_boxes_change_one_axis():
    """Scenario: Factor boxes change one axis."""
    r = bp.BOXES["R"]
    for name, axis in FACTOR_AXIS.items():
        box = bp.BOXES[name]
        differing = [i for i in range(3) if box.axis(i) != r.axis(i)]
        assert differing == [axis], name


def test_reference_margins():
    """Scenario: Reference margins (every face ratio at least 1.5)."""
    d = {name: bp.hinge_face_distances(bp.BOXES[name]) for name in ("R", "R2", "R3")}
    for small, big in (("R", "R2"), ("R2", "R3")):
        for face in bp.FACES:
            assert d[big][face] / d[small][face] >= bp.R_MARGIN_RATIO, (
                small,
                big,
                face,
            )
    assert min(d["R2"][f] / d["R"][f] for f in bp.FACES) == 1.5


def _domain(deck_map):
    return {k: [float(v) for v in deck_map[k].split()] for k in DOMAIN_KEYS}


def _parse(path):
    from mosquito_cfd.force_surrogate.metadata_capture import parse_deck

    return parse_deck(path)


def test_the_current_boxes_match_the_committed_decks():
    """Scenario: The current boxes match the committed decks."""
    for name, deck in (("CUR_WALL", S55_DECK), ("CUR_OUT", VAL_DECK)):
        assert _domain(bp.box_deck_values(bp.BOXES[name])) == _domain(_parse(deck))
        # The rendered strings are the base deck's own, so the current decks keep their bytes.
        assert {k: bp.box_deck_values(bp.BOXES[name])[k] for k in DOMAIN_KEYS} == {
            k: _parse(deck)[k] for k in DOMAIN_KEYS
        }


def test_the_hosts():
    assert bp.host_class("R3") == "a40"
    for name in bp.BOXES:
        if name != "R3":
            assert bp.host_class(name) == "a5000"


# ------------------------------------------------------------------ Boundary-proximity gate


@pytest.fixture(scope="module")
def kinematics():
    return {k: bp.read_kinematics(k, repo_root=REPO) for k in bp.KINEMATICS}


@pytest.fixture(scope="module")
def markers():
    return bp.rest_markers(repo_root=REPO)


@pytest.fixture(scope="module")
def extents(kinematics, markers):
    return {k: bp.posed_extent(markers, kin) for k, kin in kinematics.items()}


def test_kinematics_are_read_from_the_deck(kinematics):
    """Scenario: Posing matches hand-computed poses -- amplitudes and f* from the deck."""
    s55 = kinematics["s55"]
    assert (s55.stroke_deg, s55.f_star, s55.pitch_deg) == (55.0, 1.15, 30.0)
    val = kinematics["val"]
    assert (val.stroke_deg, val.f_star, val.pitch_deg) == (70.0, 1.0, 45.0)
    assert s55.hinge == val.hinge == bp.HINGE
    assert s55.base_deck == "examples/prelim_sweep/inputs/inputs.3d.s55_f115_p30"


def _tip(markers):
    y = markers[:, 1]
    candidates = np.flatnonzero(y == y.max())
    d = np.linalg.norm(markers[candidates] - np.array(bp.HINGE), axis=1)
    return markers[candidates[np.argmax(d)]]


@pytest.mark.parametrize("k", ["s55", "val"])
def test_posing_matches_hand_computed_poses(k, kinematics, markers):
    """Scenario: Posing matches hand-computed poses (rotation sense and pivot)."""
    kin = kinematics[k]
    tip = _tip(markers)
    hx, hy, hz = bp.HINGE
    dx, dy, dz = tip - np.array(bp.HINGE)
    phi0, alpha0 = np.radians(kin.stroke_deg), np.radians(kin.pitch_deg)
    for phase, phi in (
        (0.25, phi0),
        (0.75, -phi0),
    ):  # alpha = alpha0 cos(2 pi phase) = 0
        expected = (
            hx + np.cos(phi) * dx - np.sin(phi) * dy,
            hy + np.sin(phi) * dx + np.cos(phi) * dy,
            hz + dz,
        )
        got = bp.pose(tip[None, :], kin, phase)[0]
        np.testing.assert_allclose(got, expected, rtol=0, atol=1e-9)
    expected = (
        hx + np.cos(alpha0) * dx + np.sin(alpha0) * dz,
        hy + dy,
        hz - np.sin(alpha0) * dx + np.cos(alpha0) * dz,
    )
    got = bp.pose(tip[None, :], kin, 0.0)[0]
    np.testing.assert_allclose(got, expected, rtol=0, atol=1e-9)


def test_the_val_z_extent(extents):
    lo, hi = extents["val"]
    assert lo[2] == pytest.approx(4 - 0.335, abs=1e-3)
    assert hi[2] == pytest.approx(4 + 0.335, abs=1e-3)
    assert lo[1] == pytest.approx(0.341, abs=1e-3)


def test_the_gate_phases_include_the_reversals():
    phases = bp.gate_phases()
    assert len(phases) >= 2000
    for reversal in (0.0, 0.25, 0.5, 0.75):
        assert reversal in phases
    assert np.all(np.diff(phases) > 0) and phases[-1] < 1.0


def test_all_boxes_pass_with_recorded_margins(extents):
    """Scenario: All boxes pass with recorded margins."""
    for k, extent in extents.items():
        for box in bp.BOXES.values():
            margins = bp.gate(box, extent)
            assert all(m >= bp.GATE_CELLS for m in margins.values()), (box.name, k)
    assert 2.6 <= bp.gate(bp.BOXES["Y_HALF"], extents["val"])["y_lo"] <= 2.9
    assert 3.3 <= bp.gate(bp.BOXES["Y_HALF"], extents["s55"])["y_lo"] <= 3.6


def _synthetic(lo_y):
    return bp.Box(
        "SYN",
        (0, lo_y, 0),
        (8, lo_y + 8, 8),
        (0, 0, 0),
        (2, 2, 2),
        (2, 2, 2),
        (64, 64, 64),
    )


def test_gate_boundary_and_refusal(extents):
    """Scenario: Gate boundary and refusal."""
    box = _synthetic(0)
    exact = np.array([[4.0, 0.25, 4.0], [4.0, 4.0, 4.0]])  # 0.25 = 2 dx from y = 0
    assert bp.gate(box, exact)["y_lo"] == 2.0
    closer = exact - np.array([0.0, 1e-6, 0.0])
    with pytest.raises(bp.GateRefused, match="y_lo"):
        bp.gate(box, closer)
    with pytest.raises(bp.GateRefused) as refused:
        bp.gate(_synthetic(0.4), extents["val"])
    assert refused.value.face == "y_lo"
    assert refused.value.margin_cells == pytest.approx(-0.47, abs=0.01)


def test_the_gate_checks_every_non_periodic_face():
    box = _synthetic(0)
    centre = np.array([[4.0, 4.0, 4.0]])
    for axis, face in enumerate(bp.FACES):
        point = centre.copy()
        i = "xyz".index(face[0])
        point[0, i] = (
            0.2 if face.endswith("lo") else 8.0 - 0.2
        )  # box is [0, 8] on every axis
        with pytest.raises(bp.GateRefused) as refused:
            bp.gate(box, np.vstack([centre, point]))
        assert refused.value.face == face, axis


def test_periodic_faces_are_not_gated(extents):
    """Scenario: Periodic faces are not gated."""
    box = bp.Box(
        "SYNP",
        (-4, 0, -6),
        (12, 3.625, 10),
        (0, 1, 0),
        (2, 0, 2),
        (2, 0, 2),
        (128, 29, 128),
    )
    hi_y = extents["val"][1][1]
    assert (3.625 - hi_y) / 0.125 < 1.2
    margins = bp.gate(box, extents["val"])
    assert set(margins) == {"x_lo", "x_hi", "z_lo", "z_hi"}


# ------------------------------------------------------------------ Decks


def _manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _entry_box(entry):
    """The box a manifest entry runs (a confirmation deck runs its production box)."""
    if entry["kind"] == "confirm":
        return bp.production_box(dict(zip(bp.AXES, entry["confirms"])))
    return bp.BOXES[entry["box"]]


def test_the_deck_set():
    manifest = _manifest()
    entries = manifest["decks"]
    pilot = [e["run"] for e in entries if e["kind"] != "confirm"]
    assert len(pilot) == 22 and len(set(pilot)) == 22
    # Confirmation decks (task 7.4) exist only with a committed confirmation, one per kinematics.
    confirm = [e for e in entries if e["kind"] == "confirm"]
    if manifest.get("confirm"):
        assert [e["run"] for e in confirm] == [f"CONFIRM_{k}" for k in bp.KINEMATICS]
        assert all(e["confirms"] == manifest["confirm"] for e in confirm)
    else:
        assert confirm == []
    assert {e["run"] for e in entries if e["kind"] == "control"} == {
        "C3_s55",
        "C3_val",
    }
    assert sorted(p.name for p in DECKS_DIR.iterdir()) == sorted(
        Path(e["path"]).name for e in entries
    )


def test_only_declared_keys_differ():
    """Scenario: Only declared keys differ (with max_step, the arena and host_class)."""
    bases = {"s55": _parse(S55_DECK), "val": _parse(VAL_DECK)}
    for entry in _manifest()["decks"]:
        deck = _parse(PILOT_DIR / entry["path"])
        base = bases[entry["kinematics"]]
        differing = {k for k in set(deck) | set(base) if deck.get(k) != base.get(k)}
        allowed = set(bp.DECLARED_KEYS) | (
            {bp.C3_KEY} if entry["kind"] == "control" else set()
        )
        assert differing <= allowed, (entry["run"], differing - allowed)
        assert deck["max_step"] == {"s55": "7653", "val": "8800"}[entry["kinematics"]]
        r3 = entry["box"] == "R3"
        assert deck["amrex.the_arena_init_size"] == (
            "34359738368" if r3 else "12884901888"
        )
        assert entry["host_class"] == ("a40" if r3 else "a5000")


def test_the_run_settings():
    s55 = bp.run_settings(1.15, "a5000")
    assert s55["max_step"] == "7653" and float(s55["stop_time"]) == 4 / 1.15
    assert float(s55["amr.plot_per"]) == 0.5 / 1.15
    assert s55["amr.check_int"] == "-1" and s55["amr.plot_int"] == "-1"
    assert s55["amrex.the_arena_init_size"] == "12884901888"
    assert bp.run_settings(1.0, "a40")["max_step"] == "8800"
    assert bp.run_settings(1.0, "a40")["amrex.the_arena_init_size"] == "34359738368"
    assert bp.max_step_for(1.0) == 8800
    assert bp.max_step_for(1.15) == 7653
    # 1.1 * 3.2 / 5e-4 is 7040.000000000001 in floating point: rounded before the ceiling.
    assert bp.max_step_for(1.25) == 7040


def test_c3_differs_from_cur_wall_only_in_max_grid_size():
    """Scenario: C3 differs from CUR_WALL only in max_grid_size."""
    for k in ("s55", "val"):
        c3 = _parse(DECKS_DIR / f"inputs.3d.C3_{k}")
        cur = _parse(DECKS_DIR / f"inputs.3d.CUR_WALL_{k}")
        differing = {key for key in set(c3) | set(cur) if c3.get(key) != cur.get(key)}
        assert differing == {"amr.max_grid_size"}
        assert (c3["amr.max_grid_size"], cur["amr.max_grid_size"]) == ("16", "32")


@pytest.mark.parametrize(
    "key, value",
    [
        ("ns.cfl", "0.6"),
        ("particle_inputs.radius", "1.0"),
        ("amr.max_grid_size", "16"),
    ],
)
def test_an_undeclared_difference_is_refused(key, value):
    """Scenario: An undeclared difference is refused (naming the key)."""
    base = S55_DECK.read_text(encoding="utf-8")
    with pytest.raises(bp.UndeclaredKeyError, match=key):
        bp.render_deck(base, {key: value}, header="test")
    if key == "amr.max_grid_size":  # allowed only for C3
        text = bp.render_deck(base, {key: value}, header="test", c3=True)
        assert "amr.max_grid_size = 16" in text


def test_a_rendered_deck_keeps_every_base_key_in_order():
    base = S55_DECK.read_text(encoding="utf-8")
    text = bp.render_deck(base, {"max_step": "10"}, header="h")
    keys = [
        line.split("=")[0].strip()
        for line in text.splitlines()
        if "=" in line and not line.startswith("#")
    ]
    assert keys == list(_parse(S55_DECK))
    assert "\r" not in text and text.endswith("\n")
    assert "max_step = 10\n" in text


def _committed_files():
    return {
        p.relative_to(PILOT_DIR).as_posix(): p.read_bytes()
        for p in [MANIFEST, *sorted(DECKS_DIR.iterdir())]
    }


@pytest.fixture(scope="module")
def generated():
    """The pilot files as ``decks`` regenerates them, with any committed confirmation."""
    from mosquito_cfd.benchmarks import boundary_pilot_report as rep

    files = bp.build_pilot_files(REPO)
    choices = _manifest().get("confirm")
    return rep.add_confirmation_decks(files, REPO, choices) if choices else files


def test_regeneration_is_byte_identical_and_lf(tmp_path, generated):
    """Scenario: Regeneration is byte-identical and LF."""
    assert generated == _committed_files()
    for data in generated.values():
        assert b"\r" not in data
    assert bp.check_pilot_files(generated, PILOT_DIR) == []
    # A one-byte change to a copy makes --check fail.
    copy = tmp_path / "boundary_pilot"
    shutil.copytree(PILOT_DIR, copy)
    target = copy / "decks" / "inputs.3d.R_s55"
    data = bytearray(target.read_bytes())
    data[-2] = ord("9") if data[-2] != ord("9") else ord("8")
    target.write_bytes(bytes(data))
    problems = bp.check_pilot_files(generated, copy)
    assert problems and "inputs.3d.R_s55" in problems[0]
    (copy / "decks" / "inputs.3d.EXTRA").write_text("x\n")
    assert any("EXTRA" in p for p in bp.check_pilot_files(generated, copy))
    (copy / "pilot_manifest.json").unlink()
    assert any(
        "pilot_manifest.json" in p for p in bp.check_pilot_files(generated, copy)
    )


def _check_attr(name, path):
    out = subprocess.run(
        ["git", "check-attr", name, "--", path],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, out.stderr
    return out.stdout.strip().rsplit(": ", 1)[1]


def test_the_git_attributes_of_pilot_files():
    for path in (
        "examples/boundary_pilot/decks/inputs.3d.R_s55",
        "examples/boundary_pilot/pilot_manifest.json",
        "examples/boundary_pilot/README.md",
    ):
        assert _check_attr("eol", path) == "lf"
    for path in (
        "examples/boundary_pilot/pilot_coefficients.parquet",
        "examples/boundary_pilot/boundary_pilot_figure.png",
        "examples/boundary_pilot/boundary_pilot_slices.png",
    ):
        assert _check_attr("text", path) == "unset"


def test_every_hashed_input_is_lf_on_every_platform():
    """Every input the manifest hashes is pinned LF, so a Windows (autocrlf) checkout and a
    Linux checkout hash the same bytes (wing.vertex was text=auto: CRLF on Windows)."""
    manifest = _manifest()
    inputs = [
        manifest["wing_vertex"]["path"],
        manifest["c2_reference"]["path"],
        *(k["base_deck"] for k in manifest["kinematics"].values()),
        *manifest["protected_files"],
    ]
    for rel in inputs:
        assert _check_attr("eol", rel) == "lf", rel
        assert b"\r" not in (REPO / rel).read_bytes(), rel


def test_the_manifest_entries():
    """Manifest: sha256 equals the deck bytes, cells is the product of n_cell, margins at 1e-6."""
    for entry in _manifest()["decks"]:
        data = (PILOT_DIR / entry["path"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        assert entry["cells"] == math.prod(entry["n_cell"])
        assert entry["n_cell"] == list(_entry_box(entry).n_cell)
        for face, value in entry["margins_cells"].items():
            assert value == round(value, 6), (entry["run"], face)
        periodic = _entry_box(entry).is_periodic
        assert set(entry["margins_cells"]) == {
            f for f in bp.FACES if not periodic["xyz".index(f[0])]
        }


def test_pinned_files_are_untouched():
    """Scenario: Pinned files are untouched."""
    protected = _manifest()["protected_files"]
    for rel, sha in protected.items():
        assert hashlib.sha256((REPO / rel).read_bytes()).hexdigest() == sha, rel
    t2a = json.loads(
        (REPO / "examples/flapping_wing/run_metadata_t2a.json").read_text(
            encoding="utf-8"
        )
    )
    assert (
        protected["examples/flapping_wing/inputs.3d.validation"]
        == t2a["inputs"]["hash"]
    )
    tracked = (
        subprocess.run(
            ["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True
        )
        .stdout.decode()
        .split("\0")
    )
    for pattern in bp.PROTECTED_PATTERNS:
        assert any(bp.matches_pattern(p, pattern) for p in tracked), pattern
    assert set(protected) == {
        p
        for p in tracked
        for pattern in bp.PROTECTED_PATTERNS
        if bp.matches_pattern(p, pattern)
    }


def test_the_pattern_matcher():
    inputs = "examples/prelim_sweep/inputs/*"
    assert bp.matches_pattern("examples/prelim_sweep/inputs/inputs.3d.x", inputs)
    assert not bp.matches_pattern("examples/prelim_sweep/inputs/a/b", inputs)
    assert not bp.matches_pattern(
        "examples/flapping_wing/wing.vertex", "examples/flapping_wing/inputs.3d.*"
    )
    assert not bp.matches_pattern(
        "examples/flapping_wingXinputs.3d.a", "examples/flapping_wing/inputs.3d.*"
    )


def test_protected_files_need_a_match_for_every_pattern():
    def runner(argv, **kwargs):
        listed = b"examples/flapping_wing/inputs.3d.validation\0"
        return subprocess.CompletedProcess(argv, 0, listed, b"")

    with pytest.raises(ValueError, match="prelim_sweep"):
        bp.protected_files(REPO, runner=runner)


def test_protected_files_refuse_a_failed_listing():
    def runner(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 128, b"", b"fatal")

    with pytest.raises(ValueError, match="ls-files"):
        bp.protected_files(REPO, runner=runner)


def test_c2_reference_is_pinned_and_deduplicated():
    """Scenario: C2 reference is pinned and de-duplicated."""
    t2a = json.loads(
        (REPO / "examples/flapping_wing/run_metadata_t2a.json").read_text(
            encoding="utf-8"
        )
    )
    path, frame = bp.c2_reference(REPO)
    assert path == t2a["outputs"]["committed_forces"]
    pin = _manifest()["c2_reference"]
    assert pin["path"] == path
    assert pin["sha256"] == hashlib.sha256((REPO / path).read_bytes()).hexdigest()
    raw = pd.read_csv(REPO / path)
    assert (raw["iStep"] == 0).sum() == 3
    assert (frame["iStep"] == 0).sum() == 1 and len(frame) == len(raw) - 2


def test_c2_reference_refuses_a_changed_csv():
    manifest = _manifest()
    manifest["c2_reference"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="sha256"):
        bp.c2_reference(REPO, manifest=manifest)


# ------------------------------------------------------------------ Fallback


def test_fallback_box():
    """Scenario: Fallback box (all ten boxes)."""
    fb = {name: bp.fallback_box(box) for name, box in bp.BOXES.items()}
    for name in ("R", "R2", "R3"):
        box = fb[name]
        assert box.lo_bc[:2] == box.hi_bc[:2] == (4, 4)
        assert (box.lo_bc[2], box.hi_bc[2]) == (2, 2)
    assert (fb["Y_HALF"].lo_bc, fb["Y_HALF"].hi_bc) == ((4, 3, 2), (4, 4, 2))
    assert (fb["X_TIGHT"].lo_bc, fb["X_TIGHT"].hi_bc) == ((2, 4, 2), (2, 4, 2))
    assert fb["Y_PER"].is_periodic == (0, 1, 0)
    assert (fb["Y_PER"].lo_bc, fb["Y_PER"].hi_bc) == ((4, 0, 2), (4, 0, 2))
    assert (fb["Z_WALL"].lo_bc, fb["Z_WALL"].hi_bc) == ((4, 4, 4), (4, 4, 4))
    assert (fb["Z_OUT"].lo_bc, fb["Z_OUT"].hi_bc) == ((4, 4, 2), (4, 4, 2))
    assert fb["CUR_WALL"] == bp.BOXES["CUR_WALL"]
    assert fb["CUR_OUT"] == bp.BOXES["CUR_OUT"]
    for name, box in fb.items():
        original = bp.BOXES[name]
        assert (box.prob_lo, box.prob_hi, box.n_cell, box.is_periodic) == (
            original.prob_lo,
            original.prob_hi,
            original.n_cell,
            original.is_periodic,
        )


def test_fallback_keeps_a_periodic_axis_whatever_its_extent():
    wide = bp.Box(
        "WIDE",
        (-4, -4, -6),
        (12, 8, 10),
        (0, 1, 0),
        (2, 0, 2),
        (2, 0, 2),
        (128, 96, 128),
    )
    fb = bp.fallback_box(wide)
    assert fb.is_periodic == (0, 1, 0)
    assert (fb.lo_bc, fb.hi_bc) == ((4, 0, 2), (4, 0, 2))


def test_fallback_decks_are_listed_only_when_generated():
    files = bp.build_pilot_files(REPO, fallback=True)
    manifest = json.loads(files["pilot_manifest.json"])
    assert manifest["fallback"] is True
    names = {e["run"] for e in manifest["fallback_decks"]}
    assert "R_FB_s55" in names and "R3_FB_val" in names
    assert "CUR_WALL_FB_s55" not in names and "C3_FB_s55" not in names
    for entry in manifest["fallback_decks"]:
        assert entry["path"] in files
        deck = dict(bp._deck_items(files[entry["path"]].decode()))
        assert hashlib.sha256(files[entry["path"]]).hexdigest() == entry["sha256"]
        codes = deck["ns.lo_bc"].split() + deck["ns.hi_bc"].split()
        assert "4" in codes, entry["run"]
    assert _manifest()["fallback"] is False and _manifest()["fallback_decks"] == []


# ------------------------------------------------------------------ Coefficients and distance

CORPUS = REPO / "examples" / "prelim_sweep" / "dataset.parquet"
FORCES = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
PILOT_S55 = DECKS_DIR / "inputs.3d.CUR_WALL_s55"
PILOT_VAL = DECKS_DIR / "inputs.3d.CUR_OUT_val"


def _n_steps(stop_time: float) -> int:
    return math.ceil(round(stop_time / bp.DT, 9))


def _forces(time: np.ndarray, f_star: float, scale: float = 1.0) -> dict:
    w = 2 * np.pi * f_star * time
    return {
        "Fx": scale * (50 * np.sin(w) + 5),
        "Fy": scale * (20 * np.cos(w) + 3),
        "Fz": scale * (-300 * np.sin(w) ** 2 - 40),
        "Mx": scale * (-90 * np.cos(w) + 7),
        "My": scale * (30 * np.sin(2 * w) + 2),
        "Mz": scale * (120 * np.sin(w) - 9),
    }


def _write_csv(path, time, forces, *, init_rows=0):
    frame = pd.DataFrame(
        {
            "iStep": np.rint(np.asarray(time) / bp.DT).astype(np.int64),
            "time": time,
            "X": 4.0,
            "Y": 2.0,
            "Z": 4.0,
            **{c: np.asarray(forces[c], dtype=float) for c in FORCES},
        }
    )
    if init_rows:
        zero = frame.iloc[[0]].copy()
        zero[list(FORCES)] = 0.0
        frame = pd.concat([zero] * init_rows + [frame], ignore_index=True)
    frame.to_csv(path, index=False)
    return path


def _run_csv(path, f_star, *, n_beats=4, scale=1.0, init_rows=0, mutate=None):
    time = np.arange(_n_steps(n_beats / f_star)) * bp.DT
    forces = _forces(time, f_star, scale)
    if mutate is not None:
        mutate(time, forces)
    return _write_csv(path, time, forces, init_rows=init_rows)


def test_the_config_builder_reads_the_deck():
    config = bp.config_for_deck(S55_DECK, "s55_f115_p30")
    assert config["name"] == "s55_f115_p30"
    assert config["input_file"] == S55_DECK.name
    assert (
        config["frequency_fstar"],
        config["stroke_amp_deg"],
        config["pitch_amp_deg"],
    ) == (1.15, 55.0, 30.0)
    assert bp.config_for_deck(VAL_DECK, "v")["frequency_fstar"] == 1.0


def test_coefficient_parity_with_the_corpus(tmp_path):
    """Scenario: Coefficient parity with the corpus (bit for bit)."""
    rows = pd.read_parquet(
        CORPUS, filters=[("config_name", "==", "s55_f115_p30")]
    ).sort_values("time", kind="stable")
    csv = _write_csv(
        tmp_path / "IB_Particle_1.csv",
        rows["time"].to_numpy(),
        {c: rows[c].to_numpy() for c in FORCES},
    )
    frame = bp.coefficient_frame(csv, S55_DECK, name="s55_f115_p30")
    for column in ("time", "phase", "wingbeat", *bp.COEFFICIENTS):
        np.testing.assert_array_equal(
            frame[column].to_numpy(), rows[column].to_numpy(), err_msg=column
        )


def test_an_admissible_run(tmp_path):
    run = bp.run_coefficients(_run_csv(tmp_path / "a.csv", 1.15), PILOT_S55, name="a")
    assert run.admissible and run.reason is None
    assert len(run.beats) == bp.N_BEATS
    assert [int(b["wingbeat"].iloc[0]) for b in run.beats] == [0, 1, 2, 3]


def test_inadmissible_runs(tmp_path):
    """Scenario: Inadmissible runs."""

    def spike_last(time, forces):
        forces["Fz"][-1] = 1e6  # the clamped final step (dt = 2.6e-4)

    clamped = bp.run_coefficients(
        _run_csv(tmp_path / "c.csv", 1.15, mutate=spike_last), PILOT_S55, name="c"
    )
    assert clamped.admissible
    stop = 4 / 1.15
    assert stop - _n_steps(stop) * bp.DT + bp.DT == pytest.approx(2.6e-4, abs=1e-5)
    assert max(float(b["time"].max()) for b in clamped.beats) + bp.DT <= stop + 1e-9
    clean = bp.run_coefficients(_run_csv(tmp_path / "k.csv", 1.15), PILOT_S55, name="k")
    assert bp.distances(clamped.beats, clean.beats) == {
        key: 0.0 for key in bp.distances(clean.beats, clean.beats)
    }

    three = bp.run_coefficients(
        _run_csv(tmp_path / "3.csv", 1.15, n_beats=3), PILOT_S55, name="3"
    )
    assert not three.admissible and "3" in three.reason

    # Beat 2 loses its second half (incomplete) while beats 3 and 4 are complete.
    t = np.arange(_n_steps(stop)) * bp.DT
    keep = (t * 1.15 < 1.0) | (t * 1.15 >= 1.5)
    gap = _write_csv(
        tmp_path / "g.csv", t[keep], {c: v[keep] for c, v in _forces(t, 1.15).items()}
    )
    incomplete = bp.run_coefficients(gap, PILOT_S55, name="g")
    assert not incomplete.admissible and "beat 2" in incomplete.reason

    def one_nan(time, forces):
        forces["Fz"][1234] = np.nan

    nan = bp.run_coefficients(
        _run_csv(tmp_path / "n.csv", 1.15, mutate=one_nan), PILOT_S55, name="n"
    )
    assert not nan.admissible and "finite" in nan.reason


def _beats(fn, *, n=200, beats=4):
    """Synthetic beats on phase k / n (so 0.25 is a sample)."""
    phase = np.arange(n) / n
    out = []
    for b in range(1, beats + 1):
        frame = pd.DataFrame({"phase": phase, "wingbeat": b - 1})
        for c in bp.COEFFICIENTS:
            frame[c] = fn(b, c, phase)
        out.append(frame)
    return out


def _sine(b, c, phase):
    return np.sin(2 * np.pi * phase)


def test_identical_runs_have_zero_distance():
    """Scenario: Identical runs have zero distance."""
    r = _beats(_sine)
    d = bp.distances(r, r)
    assert set(d) == {(b, c) for b in bp.BEATS for c in bp.COEFFICIENTS}
    assert all(v == 0.0 for v in d.values())


def test_a_known_offset():
    """Scenario: A known offset (and the start-up drop applies to beat 1 only)."""
    r = _beats(_sine)
    box = _beats(lambda b, c, p: np.sin(2 * np.pi * p) + (0.01 if c == "CF_z" else 0))
    assert bp.distance(box, r, 2, "CF_z") == pytest.approx(0.01, abs=1e-9)
    early = _beats(lambda b, c, p: np.sin(2 * np.pi * p) + np.where(p < 0.05, 0.3, 0))
    assert bp.distance(early, r, 2, "CF_z") > 0
    assert bp.distance(early, r, 1, "CF_z") == 0.0


def test_beat_1_start_up_rows_are_excluded_before_the_peak():
    """Scenario: Beat-1 start-up rows are excluded before the peak."""

    def ref(b, c, p):
        return np.where(p < 0.05, 100.0, np.sin(2 * np.pi * p))

    def box(b, c, p):
        return ref(b, c, p) + np.where(p < 0.05, 10.0, 0.01)

    assert bp.distance(_beats(box), _beats(ref), 1, "CF_z") == pytest.approx(
        0.01, abs=1e-9
    )


def test_reference_start_up_rows_do_not_reach_the_interpolation():
    """Beat-1 start-up rows are dropped from both runs, not only the box's.

    The reference samples sit half a step from the box's, so the box's first kept sample
    would interpolate against the reference's last start-up sample (100) if it were kept.
    """
    n = 200
    ref = _beats(lambda b, c, p: np.where(p < 0.05, 100.0, 1.0), n=n)
    for beat in ref:
        beat["phase"] = beat["phase"] + 0.5 / n
    box = _beats(lambda b, c, p: np.where(p < 0.05, 7.0, 1.01), n=n)
    assert bp.distance(box, ref, 1, "CF_z") == pytest.approx(0.01, abs=1e-9)


def test_a_zero_peak():
    """Scenario: A zero peak gives +inf."""
    zero = _beats(lambda b, c, p: np.zeros_like(p))
    assert bp.distance(_beats(_sine), zero, 2, "CF_z") == math.inf
    nan = _beats(lambda b, c, p: np.full_like(p, np.nan))
    assert bp.distance(nan, _beats(_sine), 2, "CF_z") == math.inf


def test_the_r3_distance_uses_r_s_peak():
    """Scenario: The R3 distance uses R's peak."""
    r = _beats(_sine)
    r2 = _beats(lambda b, c, p: 2 * np.sin(2 * np.pi * p))
    r3 = _beats(lambda b, c, p: 2 * np.sin(2 * np.pi * p) + 0.01)
    assert bp.distance(r3, r2, 2, "CF_z", peak_beats=r) == pytest.approx(0.01, abs=1e-9)
    assert bp.distance(r3, r2, 2, "CF_z") == pytest.approx(0.005, abs=1e-9)
    assert bp.shift(2.01, 2.0, norm=1.0) == pytest.approx(0.01, abs=1e-12)
    assert bp.shift(2.01, 2.0) == pytest.approx(0.005, abs=1e-12)


def _rc(run, fn=_sine, admissible=True):
    if not admissible:
        return bp.RunCoefficients(run, False, "test")
    return bp.RunCoefficients(run, True, None, _beats(fn))


def _plus(offset, scale=1.0):
    return lambda b, c, p: scale * np.sin(2 * np.pi * p) + offset


def test_build_measurements_pairs_each_run_with_its_reference():
    """The R3 distance uses R's peak; C3 is measured against CUR_WALL; the rest against R."""
    runs = {}
    for k in bp.KINEMATICS:
        runs[f"R_{k}"] = _rc(f"R_{k}")
        runs[f"R2_{k}"] = _rc(f"R2_{k}", _plus(0.0, 2.0))
        runs[f"R3_{k}"] = _rc(f"R3_{k}", _plus(0.01, 2.0))
        runs[f"CUR_WALL_{k}"] = _rc(f"CUR_WALL_{k}", _plus(0.5))
        runs[f"C3_{k}"] = _rc(f"C3_{k}", _plus(0.503))
        runs[f"Y_PER_{k}"] = _rc(f"Y_PER_{k}", _plus(0.02))
    runs["Y_HALF_s55"] = _rc("Y_HALF_s55", admissible=False)
    peaks = {
        "R_val": {"normal": 1.0, "chord": 1.0},
        "R2_val": {"normal": 2.0, "chord": 2.0},
        "R3_val": {"normal": 2.01, "chord": 2.0},
        "CUR_WALL_val": {"normal": 4.0, "chord": 1.0},
        "C3_val": {"normal": 4.04, "chord": 1.0},
        "Y_PER_val": {"normal": 1.1, "chord": 1.0},
    }
    m = bp.build_measurements(runs, peaks, c1_passed=True, c4_passed=False)
    assert (m.c1_passed, m.c4_passed, m.confirmation) == (True, False, None)
    assert m.admissible["Y_HALF_s55"] is False and "Y_HALF_s55" not in m.distances
    assert "R_s55" not in m.distances
    assert m.distances["R3_s55"][(2, "CF_z")] == pytest.approx(0.01, abs=1e-9)
    assert m.distances["R2_s55"][(2, "CF_z")] == pytest.approx(math.sqrt(0.5), abs=1e-9)
    assert m.distances["C3_val"][(3, "CF_x")] == pytest.approx(0.003 / 1.5, abs=1e-9)
    assert m.distances["Y_PER_s55"][(2, "CF_y")] == pytest.approx(0.02, abs=1e-9)
    assert m.shifts["R3_val"]["normal"] == pytest.approx(0.01, abs=1e-12)
    assert m.shifts["C3_val"]["normal"] == pytest.approx(0.01, abs=1e-12)
    assert m.shifts["Y_PER_val"]["normal"] == pytest.approx(0.1, abs=1e-12)
    assert "Y_PER_s55" not in m.shifts and "R_val" not in m.shifts


def test_build_measurements_with_an_unusable_reference_gives_inf():
    runs = {
        "R_s55": _rc("R_s55"),
        "CUR_WALL_s55": _rc("CUR_WALL_s55", admissible=False),
        "C3_s55": _rc("C3_s55"),
        "R2_s55": _rc("R2_s55", admissible=False),
        "R3_s55": _rc("R3_s55"),
    }
    m = bp.build_measurements(runs, {}, c1_passed=True, c4_passed=True)
    assert set(m.distances["C3_s55"].values()) == {math.inf}
    assert set(m.distances["R3_s55"].values()) == {math.inf}


def test_shift_of_a_zero_or_non_finite_peak():
    assert bp.shift(1.0, 0.0) == math.inf
    assert bp.shift(math.nan, 1.0) == math.inf
    assert bp.shift(1.0, 1.0, norm=math.inf) == math.inf


def test_the_van_veen_shift_uses_beat_1_only(tmp_path, kinematics):
    """Scenario: The van Veen shift uses beat 1 only."""
    from mosquito_cfd.benchmarks.flapping_wing import (
        body_frame_overall_match,
        reconstruct_wing_body_forces,
    )

    def louder_beat_3(time, forces):
        late = (time >= 2.0) & (time < 3.0)
        for c in FORCES:
            forces[c] = np.where(late, 5 * forces[c], forces[c])

    csv = _run_csv(tmp_path / "v.csv", 1.0, init_rows=2, mutate=louder_beat_3)
    peaks = bp.vv_peaks(csv, kinematics["val"])
    full = body_frame_overall_match(
        reconstruct_wing_body_forces(csv, f_star=1.0, phi_amp_deg=70, pitch_amp_deg=45)
    )
    assert full["peak_cf_chord"] > peaks["chord"]
    cut = pd.read_csv(csv)
    cut = cut[cut["time"] < 1.0]
    cut.to_csv(tmp_path / "cut.csv", index=False)
    one = body_frame_overall_match(
        reconstruct_wing_body_forces(
            tmp_path / "cut.csv", f_star=1.0, phi_amp_deg=70, pitch_amp_deg=45
        )
    )
    assert peaks == {"normal": one["peak_cf_normal"], "chord": one["peak_cf_chord"]}


# ------------------------------------------------------------------ Error of the reference


def _per_beat(value, beat1=None):
    out = {b: value for b in bp.BEATS}
    if beat1 is not None:
        out[1] = beat1
    return out


def _k(d1, d2, noise=0.0005, tau=0.02, **kw):
    return bp.inflation_factor(
        bp.pooled_value(_per_beat(d1) if not isinstance(d1, dict) else d1),
        bp.pooled_value(_per_beat(d2) if not isinstance(d2, dict) else d2),
        bp.pooled_value(_per_beat(noise)),
        tau,
        **kw,
    )


def test_measured_inflation_factor():
    """Scenario: Measured inflation factor."""
    assert _k(0.004, 0.002) == (2.0, "measured")
    assert bp.error_budget(0.004, 0.002, 0.0005, 2.0, "measured") == pytest.approx(
        0.0085, abs=1e-12
    )
    assert _k(0.004, 0.005) == (6.0, "not_monotone")
    assert bp.error_budget(0.004, 0.005, 0.0005, 6.0, "not_monotone") == pytest.approx(
        0.0245, abs=1e-12
    )
    assert _k(0.004, 0.004) == (6.0, "not_monotone")
    assert _k(0.004, 0.004 / 1.1) == (6.0, "slow_decay")
    assert _k(0.004, 0.001) == (1.42, "floored")
    assert bp.error_budget(0.004, 0.001, 0.0005, 1.42, "floored") == pytest.approx(
        0.00618, abs=1e-12
    )
    assert _k(0.004, 0.0009) == (3.0, "below_noise")
    assert bp.error_budget(0.004, 0.0009, 0.0005, 3.0, "below_noise") == pytest.approx(
        0.0125, abs=1e-12
    )
    assert _k(math.inf, 0.002) == (3.0, "non_finite")
    assert _k(0.004, 0.0) == (3.0, "non_finite")
    assert _k(0.004, 0.005, r3_admissible=False) == (3.0, "r3_inadmissible")
    assert _k(0.004, 0.005, r3_admissible=False, c4_passed=False) == (3.0, "c4_failed")
    assert _k(0.004, math.nan, r3_admissible=False) == (3.0, "r3_inadmissible")
    assert _k(0.0008, 0.0009) == (3.0, "below_noise")
    assert _k(0.004, 0.0009, noise=1e-7) == (3.0, "below_noise")  # absolute floor 0.001
    assert _k(0.004, 0.0015, noise=0.001) == (3.0, "below_noise")  # noise arm 0.002
    assert _k(0.004, 0.0021, noise=0.001)[1] == "measured"


def test_pooling_over_beats_2_to_4():
    d2 = {1: 1.0, 2: 0.001, 3: 0.002, 4: 0.003}
    rho = 0.004 / math.sqrt(14e-6 / 3)
    k, reason = _k(0.004, d2)
    assert reason == "measured"
    assert k == pytest.approx(rho / (rho - 1), abs=1e-4)
    assert k == pytest.approx(2.1742, abs=1e-4)


def test_a_trend_that_is_not_shrinking_takes_d1_plus_d2():
    k, reason = _k(0.0002, 0.003)
    assert (k, reason) == (6.0, "not_monotone")
    assert bp.error_budget(0.0002, 0.003, 0.0005, k, reason) == pytest.approx(
        0.0037, abs=1e-12
    )


def test_measured_k_for_the_van_veen_terms():
    """Scenario: Measured K for the van Veen terms."""
    k, reason = bp.inflation_factor(0.02, 0.01, 0.0005, 0.10)
    assert (k, reason) == (2.0, "measured")
    assert bp.error_budget(0.02, 0.01, 0.0005, k, reason) == pytest.approx(
        0.0405, abs=1e-12
    )
    assert bp.inflation_factor(0.02, 0.004, 0.0005, 0.10) == (3.0, "below_noise")
    k, reason = bp.inflation_factor(0.001, 0.006, 0.0005, 0.10)
    assert (k, reason) == (6.0, "not_monotone")
    assert bp.error_budget(0.001, 0.006, 0.0005, k, reason) == pytest.approx(
        0.0075, abs=1e-12
    )


def test_error_budget():
    """Scenario: Error budget (no usable trend: K = EPS_INFLATION)."""
    assert bp.error_budget(0.001, 0.0, 0.0005, 3.0, "non_finite") == pytest.approx(
        0.0035, abs=1e-12
    )


# ------------------------------------------------------------------ Verdicts


def _zero(value=0.0):
    return {(b, c): value for b in bp.BEATS for c in bp.COEFFICIENTS}


def _one(b, c, value, base=0.0):
    out = _zero(base)
    out[(b, c)] = value
    return out


def test_exact_boundaries():
    """Scenario: Exact boundaries (dyadic values)."""
    t = bp.Thresholds(force=0.5, moment=0.5, vv_normal=0.5, vv_chord=0.5)
    eps = _one(2, "CF_z", 0.25)
    got = [bp.verdict(_one(2, "CF_z", d), eps, thresholds=t) for d in (0.25, 0.5, 0.75)]
    assert got == ["doesnt_matter", "inconclusive", "inconclusive"]
    assert bp.verdict(_one(2, "CF_z", 0.875), eps, thresholds=t) == "matters"


def test_verdict_boundaries_at_the_real_threshold():
    """Scenario: Verdict boundaries at the real threshold."""
    eps = _one(3, "CF_x", 0.004)
    got = [
        bp.verdict(_one(3, "CF_x", d), eps) for d in (0.0159, 0.0161, 0.0239, 0.0241)
    ]
    assert got == ["doesnt_matter", "inconclusive", "inconclusive", "matters"]


def test_thresholds_map_to_coefficients():
    """Scenario: Thresholds map to coefficients."""
    t = bp.Thresholds(force=0.02, moment=0.05, vv_normal=0.05, vv_chord=0.10)
    assert bp.verdict(_one(2, "CF_my", 0.03), _zero(), thresholds=t) == "doesnt_matter"
    assert bp.verdict(_one(2, "CF_y", 0.03), _zero(), thresholds=t) == "matters"
    assert bp.verdict(_one(2, "CF_my", 0.03), _zero()) == "matters"
    assert bp.verdict(_one(2, "CF_y", 0.03), _zero()) == "matters"
    for c in bp.COEFFICIENTS:
        expected = 0.05 if c in bp.MOMENT_COEFFICIENTS else 0.02
        assert t.tau(c) == expected


def test_van_veen_shift_alone_decides():
    """Scenario: van Veen shift alone decides."""
    zero_vv = {"normal": 0.0, "chord": 0.0}
    assert (
        bp.verdict(
            _zero(), _zero(), shifts={"normal": 0, "chord": 0.12}, eps_vv=zero_vv
        )
        == "matters"
    )
    assert (
        bp.verdict(
            _zero(), _zero(), shifts={"normal": 0, "chord": 0.07}, eps_vv=zero_vv
        )
        == "doesnt_matter"
    )
    assert (
        bp.verdict(
            _zero(), _zero(), shifts={"normal": 0.07, "chord": 0}, eps_vv=zero_vv
        )
        == "matters"
    )


def test_non_finite_values_never_pass():
    """Scenario: Non-finite values and reported adequacy (verdict part)."""
    assert bp.verdict(_one(2, "CF_z", math.nan), _zero()) == "inconclusive"
    assert (
        bp.verdict(_one(2, "CF_z", 0.001), _one(2, "CF_z", math.nan)) == "inconclusive"
    )
    nan_vv = {"normal": math.nan, "chord": 0.0}
    assert (
        bp.verdict(_zero(), _zero(), shifts={"normal": 0, "chord": 0}, eps_vv=nan_vv)
        == "inconclusive"
    )


def test_pooled_verdicts():
    pooled = bp.pooled_verdict
    assert pooled(["matters", "doesnt_matter"]) == "matters"
    assert pooled(["doesnt_matter", "doesnt_matter"]) == "doesnt_matter"
    assert pooled(["inconclusive", "doesnt_matter"]) == "inconclusive"
    assert pooled(["inconclusive", "matters"]) == "matters"


def test_adequacy_is_reported_naming_each_failure():
    """Scenario: Non-finite values and reported adequacy (adequacy part)."""
    eps = {"s55": _one(2, "CF_z", 0.011), "val": _one(3, "CF_mx", math.nan)}
    eps_vv = {"normal": 0.0, "chord": 0.06}
    failures = bp.adequacy_failures(eps, eps_vv)
    assert ("s55", 2, "CF_z") in failures
    assert ("val", 3, "CF_mx") in failures
    assert ("val", "chord") in failures
    assert len(failures) == 3
    assert bp.adequacy_failures({"s55": _one(2, "CF_z", 0.01)}, {}) == []


def test_noise_flags():
    """Scenario: Flags (the D_noise part; dt_min is flagged by the report)."""
    flags = bp.noise_flags({"s55": _one(2, "CF_z", 0.003)})
    assert flags == [("s55", 2, "CF_z")]
    assert bp.noise_flags({"s55": _one(2, "CF_z", 0.001)}) == []
    t = bp.Thresholds(force=0.02, moment=0.05, vv_normal=0.05, vv_chord=0.10)
    assert bp.noise_flags({"s55": _one(2, "CF_mz", 0.004)}, thresholds=t) == []
    assert bp.noise_flags({"s55": _one(2, "CF_z", 0.004)}, thresholds=t) == [
        ("s55", 2, "CF_z")
    ]


# ------------------------------------------------------------------ Decision


def _measurements(**fields) -> bp.Measurements:
    """Every run admissible and every distance and shift zero."""
    runs = [f"{b}_{k}" for b in bp.BOXES for k in bp.KINEMATICS] + ["C3_s55", "C3_val"]
    m = bp.Measurements(
        c1_passed=True,
        c4_passed=True,
        admissible={run: True for run in runs},
        distances={run: _zero() for run in runs if not run.startswith("R_")},
        shifts={
            run: {"normal": 0.0, "chord": 0.0}
            for run in runs
            if run.endswith("_val") and not run.startswith("R_")
        },
    )
    for key, value in fields.items():
        setattr(m, key, value)
    return m


def _set(m, run, values):
    m.distances[run] = values
    return m


CHEAPEST = {"y": "periodic", "z": "outflow_current", "x": "current"}


def test_the_baseline_decides_the_cheapest_box():
    d = bp.decide(_measurements())
    assert d.outcome == "DECIDED"
    assert d.choices == CHEAPEST
    assert (d.box_name, d.tag) == ("CUR_OUT", "matched")


def _matters(m, *runs):
    for run in runs:
        _set(m, run, _one(2, "CF_z", 1.0))
    return m


def _inconclusive(m, *runs):
    for run in runs:
        _set(m, run, _one(2, "CF_z", math.nan))
    return m


def _row_c1_failed(m):
    m.c1_passed = False


def _row_both_stops(m):
    m.c1_passed = False
    m.admissible["R_s55"] = False


def _row(admissible=None, matters=(), inconclusive=()):
    def apply(m):
        for run in admissible or ():
            m.admissible[run] = False
        _matters(m, *matters)
        _inconclusive(m, *inconclusive)

    return apply


STOPS_AND_BRANCHES = [
    ("C1 failed", _row_c1_failed, "CONTROL_FAILED", None),
    ("R inadmissible", _row(admissible=["R_s55"]), "REFERENCE_INADMISSIBLE", None),
    ("R2 inadmissible", _row(admissible=["R2_val"]), "REFERENCE_INADMISSIBLE", None),
    ("both stops, C1 first", _row_both_stops, "CONTROL_FAILED", None),
    ("y half", _row(matters=["Y_PER_s55"]), "DECIDED", ("half_model", None, None)),
    (
        "y isolated",
        _row(matters=["Y_PER_val", "Y_HALF_s55"]),
        "DECIDED",
        ("isolated", None, None),
    ),
    ("z wall", _row(matters=["Z_OUT_s55"]), "DECIDED", (None, "wall_current", None)),
    (
        "z far",
        _row(matters=["Z_OUT_s55", "Z_WALL_val"]),
        "DECIDED",
        (None, "outflow_far", None),
    ),
    ("x far", _row(matters=["X_TIGHT_val"]), "DECIDED", (None, None, "far")),
    ("both z pass", _row(), "DECIDED", (None, "outflow_current", None)),
    (
        "inconclusive is matters",
        _row(inconclusive=["Y_PER_s55"]),
        "DECIDED",
        ("half_model", None, None),
    ),
    (
        "inadmissible factor box",
        _row(admissible=["Z_OUT_val"]),
        "DECIDED",
        (None, "wall_current", None),
    ),
    (
        "matters for s55 only is pooled as matters",
        _row(matters=["X_TIGHT_s55"]),
        "DECIDED",
        (None, None, "far"),
    ),
]


@pytest.mark.parametrize(
    "label, apply, outcome, choices",
    STOPS_AND_BRANCHES,
    ids=[r[0] for r in STOPS_AND_BRANCHES],
)
def test_every_stop_and_branch(label, apply, outcome, choices):
    """Scenario: Every stop and branch."""
    m = _measurements()
    apply(m)
    d = bp.decide(m)
    assert d.outcome == outcome
    if choices is None:
        assert d.choices is None
        return
    for axis, choice in zip(("y", "z", "x"), choices):
        assert d.choices[axis] == (choice or CHEAPEST[axis]), axis


def test_an_inadmissible_box_counts_as_matters():
    m = _measurements()
    m.admissible["Z_OUT_val"] = False
    del m.distances["Z_OUT_val"], m.shifts["Z_OUT_val"]
    d = bp.decide(m)
    assert d.assessment.verdicts["Z_OUT"] == {"s55": "doesnt_matter", "val": "matters"}
    assert d.assessment.pooled["Z_OUT"] == "matters"


def test_s55_matters_val_doesnt_is_pooled_as_matters():
    m = _matters(_measurements(), "Y_PER_s55")
    d = bp.decide(m)
    assert d.assessment.verdicts["Y_PER"] == {
        "s55": "matters",
        "val": "doesnt_matter",
    }
    assert d.assessment.pooled["Y_PER"] == "matters"


def test_a_failed_adequacy_still_decides():
    m = _measurements()
    for k in bp.KINEMATICS:
        _set(m, f"R2_{k}", _zero(0.01))  # eps* = 3 * 0.01 everywhere
    d = bp.decide(m)
    assert d.outcome == "DECIDED"
    assert d.assessment.adequacy_failures
    assert d.choices == {"y": "isolated", "z": "outflow_far", "x": "far"}
    assert (d.box_name, d.tag) == ("R", "matched")
    assert all(v == "inconclusive" for v in d.assessment.pooled.values())


def _defaulted(box, d_value):
    m = _measurements()
    for k in bp.KINEMATICS:
        _set(m, f"R2_{k}", _zero(0.002))  # eps* = 0.006 (K = 3, d2 = 0)
    _set(m, f"{box}_s55", _one(2, "CF_z", d_value))
    return bp.decide(m)


@pytest.mark.parametrize(
    "box, axis", [("Y_PER", "y"), ("Z_OUT", "z"), ("X_TIGHT", "x")]
)
def test_each_axis_defaulted_and_its_negative(box, axis):
    """Scenario: Every stop and branch -- defaulted toward a later option, and the negative."""
    d = _defaulted(box, 0.02)  # D + eps* > tau, D + D_noise = tau
    assert d.choices[axis] != CHEAPEST[axis]
    assert d.defaulted[axis] == {"defaulted": True, "by": ["force"]}
    d = _defaulted(box, 0.021)  # inconclusive, but D + D_noise > tau as well
    assert d.choices[axis] != CHEAPEST[axis]
    assert d.defaulted[axis] == {"defaulted": False, "by": []}
    other = next(a for a in ("y", "z", "x") if a != axis)
    assert d.defaulted[other] == {"defaulted": False, "by": []}


def test_defaults_by_moment_are_reported_apart_from_force():
    m = _measurements()
    for k in bp.KINEMATICS:
        _set(m, f"R2_{k}", _zero(0.002))
    _set(m, "Y_PER_s55", _one(2, "CF_my", 0.02))
    assert bp.decide(m).defaulted["y"] == {"defaulted": True, "by": ["moment"]}


def test_an_inadmissible_r3_decides_with_r3_inadmissible_everywhere():
    m = _measurements()
    m.admissible["R3_s55"] = False
    m.admissible["R3_val"] = False
    d = bp.decide(m)
    assert d.outcome == "DECIDED" and d.tag == "matched"
    reasons = {reason for k in d.assessment.K.values() for (_, reason) in k.values()}
    assert reasons == {"r3_inadmissible"}
    assert {reason for (_, reason) in d.assessment.K_vv.values()} == {"r3_inadmissible"}


def test_an_inadmissible_c3_makes_every_cheaper_option_inconclusive():
    m = _measurements()
    m.admissible["C3_s55"] = False
    m.admissible["C3_val"] = False
    del m.distances["C3_s55"], m.distances["C3_val"], m.shifts["C3_val"]
    d = bp.decide(m)
    assert d.outcome == "DECIDED"
    for box in ("Y_PER", "Y_HALF", "Z_WALL", "Z_OUT", "X_TIGHT", "CUR_WALL", "CUR_OUT"):
        assert d.assessment.pooled[box] == "inconclusive", box
    assert all(v == math.inf for k in d.assessment.noise.values() for v in k.values())
    assert d.assessment.noise_vv == {"normal": math.inf, "chord": math.inf}
    assert d.choices == {"y": "isolated", "z": "outflow_far", "x": "far"}


def test_c4_failure_sets_every_k_and_still_decides():
    """Scenario: C4 gates the use of R3 (decision part)."""
    m = _measurements(c4_passed=False)
    d = bp.decide(m)
    assert d.outcome == "DECIDED"
    pairs = [kr for k in d.assessment.K.values() for kr in k.values()]
    pairs += list(d.assessment.K_vv.values())
    assert set(pairs) == {(bp.EPS_INFLATION, "c4_failed")}


def test_a_measured_k_reaches_the_budget():
    m = _measurements()
    for k in bp.KINEMATICS:
        _set(m, f"R2_{k}", _zero(0.004))
        _set(m, f"R3_{k}", _zero(0.002))
        _set(m, f"C3_{k}", _zero(0.0005))
    d = bp.decide(m)
    assert d.assessment.K["s55"]["CF_z"] == (2.0, "measured")
    assert d.assessment.eps["s55"][(2, "CF_z")] == pytest.approx(0.0085, abs=1e-12)


def test_a_measured_k_reaches_the_van_veen_budget():
    """Scenario: Measured K for the van Veen terms, through the assessment."""
    m = _measurements()
    m.shifts["R2_val"] = {"normal": 0.0, "chord": 0.02}
    m.shifts["R3_val"] = {"normal": 0.0, "chord": 0.01}
    m.shifts["C3_val"] = {"normal": 0.0, "chord": 0.0005}
    a = bp.decide(m).assessment
    assert a.K_vv["chord"] == (2.0, "measured")
    assert a.eps_vv["chord"] == pytest.approx(0.0405, abs=1e-12)
    assert a.noise_vv["chord"] == 0.0005


Y_ROWS = {
    "periodic": ((0, 4), 1, (0, 0)),
    "half_model": ((0, 8), 0, (3, 2)),
    "isolated": ((-4, 8), 0, (2, 2)),
}
Z_ROWS = {
    "outflow_current": ((0, 8), (2, 2)),
    "wall_current": ((0, 8), (4, 4)),
    "outflow_far": ((-6, 10), (2, 2)),
}
X_ROWS = {"current": ((0, 8), (2, 2)), "far": ((-4, 12), (2, 2))}
MATCHED = {
    ("periodic", "wall_current", "current"): "CUR_WALL",
    ("periodic", "outflow_current", "current"): "CUR_OUT",
    ("isolated", "outflow_far", "far"): "R",
    ("periodic", "outflow_far", "far"): "Y_PER",
    ("half_model", "outflow_far", "far"): "Y_HALF",
    ("isolated", "wall_current", "far"): "Z_WALL",
    ("isolated", "outflow_current", "far"): "Z_OUT",
    ("isolated", "outflow_far", "current"): "X_TIGHT",
}


def test_all_18_production_boxes():
    """Scenario: All 18 production boxes."""
    matched = {}
    for y, (y_ext, y_per, y_bc) in Y_ROWS.items():
        for z, (z_ext, z_bc) in Z_ROWS.items():
            for x, (x_ext, x_bc) in X_ROWS.items():
                choices = {"y": y, "z": z, "x": x}
                box = bp.production_box(choices)
                assert (box.prob_lo, box.prob_hi) == (
                    (x_ext[0], y_ext[0], z_ext[0]),
                    (x_ext[1], y_ext[1], z_ext[1]),
                )
                assert box.is_periodic == (0, y_per, 0)
                assert box.lo_bc == (x_bc[0], y_bc[0], z_bc[0])
                assert box.hi_bc == (x_bc[1], y_bc[1], z_bc[1])
                assert bp.box_problems(box) == []
                name = bp.match_box(box)
                if name is not None:
                    matched[(y, z, x)] = name
    assert matched == MATCHED


def _confirmable():
    """Decided (periodic, wall_current, far): Y_PER and Z_WALL pass, Z_OUT and X_TIGHT matter."""
    return _matters(_measurements(), "Z_OUT_s55", "X_TIGHT_s55")


def test_confirmation_fails_or_is_declined():
    """Scenario: Confirmation fails or is declined."""
    decided = {"y": "periodic", "z": "wall_current", "x": "far"}
    declined = bp.decide(_confirmable())
    assert declined.choices == decided
    assert declined.confirmation_needed
    assert (declined.outcome, declined.tag, declined.box_name) == (
        "DECIDED",
        "fallback_to_confirmed",
        "Y_PER",
    )
    for value in (1.0, math.nan):
        m = _confirmable()
        m.confirmation = ("periodic", "wall_current", "far")
        for k in bp.KINEMATICS:
            m.admissible[f"CONFIRM_{k}"] = True
            m.distances[f"CONFIRM_{k}"] = _one(2, "CF_z", value)
        m.shifts["CONFIRM_val"] = {"normal": 0.0, "chord": 0.0}
        d = bp.decide(m)
        assert (d.outcome, d.tag, d.box_name) == (
            "DECIDED",
            "fallback_to_confirmed",
            "Y_PER",
        )
    m = _confirmable()
    m.confirmation = ("periodic", "wall_current", "far")
    for k in bp.KINEMATICS:
        m.admissible[f"CONFIRM_{k}"] = True
        m.distances[f"CONFIRM_{k}"] = _zero()
    m.shifts["CONFIRM_val"] = {"normal": 0.0, "chord": 0.0}
    d = bp.decide(m)
    assert (d.tag, d.box_name) == ("confirmed", None)
    assert d.box.geometry() == bp.production_box(decided).geometry()


def test_a_confirmation_of_other_choices_is_refused():
    m = _confirmable()
    m.confirmation = ("isolated", "wall_current", "current")
    with pytest.raises(ValueError, match="confirmation"):
        bp.decide(m)


def test_with_no_other_qualifying_box_the_fallback_is_r():
    pooled = {name: "matters" for name in bp.MATCHABLE}
    choices = {"y": "periodic", "z": "wall_current", "x": "far"}
    assert bp.confirmed_fallback(choices, pooled) == "R"


def test_the_fallback_tie_goes_to_the_box_table_order():
    m = _matters(
        _measurements(), "Y_PER_s55"
    )  # half_model; Z_OUT, Z_WALL, X_TIGHT pass
    d = bp.decide(m)
    assert d.choices == {"y": "half_model", "z": "outflow_current", "x": "current"}
    assert (d.tag, d.box_name) == ("fallback_to_confirmed", "Z_WALL")
    assert bp.BOXES["Z_WALL"].cells == bp.BOXES["X_TIGHT"].cells == 786432


def test_a_matched_box_that_does_not_pass_falls_back():
    m = _inconclusive(_matters(_measurements(), "Z_OUT_val"), "CUR_WALL_s55")
    d = bp.decide(m)
    assert d.choices == {"y": "periodic", "z": "wall_current", "x": "current"}
    assert (d.tag, d.box_name) == ("fallback_to_confirmed", "Y_PER")


def test_matching_under_the_fallback():
    """Scenario: Matching under the fallback."""
    choices = {"y": "isolated", "z": "outflow_far", "x": "far"}
    fb = bp.production_box(choices, fallback_mode=True)
    assert fb.geometry() == bp.fallback_box(bp.BOXES["R"]).geometry()
    assert bp.match_box(fb, fallback_mode=True) == "R"
    plain = bp.production_box(choices)
    assert bp.match_box(plain) == "R"
    assert plain.geometry() != bp.fallback_box(bp.BOXES["R"]).geometry()
    assert bp.match_box(plain, fallback_mode=True) is None
    m = _measurements()
    for name in ("Y_PER", "Y_HALF", "Z_WALL", "Z_OUT", "X_TIGHT"):
        _matters(m, f"{name}_s55")
    d = bp.decide(m, fallback_mode=True)
    assert (d.box_name, d.tag) == ("R", "matched")
    assert d.box.geometry() == bp.fallback_box(bp.BOXES["R"]).geometry()


# ------------------------------------------------------------------ Controls


def _c1_rows():
    return bp.c1_reference(REPO)


def _c1_csv(tmp_path, reference, *, n=None, mutate=None):
    n = _n_steps(4 / 1.15) if n is None else n
    time = np.arange(n) * bp.DT
    forces = {c: np.resize(reference[c].to_numpy(), n) for c in FORCES}
    if mutate is not None:
        mutate(forces)
    return _write_csv(tmp_path / "c1.csv", time, forces)


def test_c1_reference_is_the_corpus_prefix():
    ref = _c1_rows()
    assert len(ref) == 3478
    assert {"time", *FORCES} <= set(ref.columns)


def test_c1_over_the_corpus_prefix(tmp_path):
    """Scenario: C1 over the corpus prefix."""
    ref = _c1_rows()
    assert bp.c1(_c1_csv(tmp_path, ref), ref).passed
    i = int(np.argmax(np.abs(ref["Fz"].to_numpy())))
    unit = float(bp.print_unit(ref["Fz"].iloc[i]))

    def nudge(units):
        def apply(forces):
            forces["Fz"][i] += units * unit

        return apply

    assert not bp.c1(_c1_csv(tmp_path, ref, mutate=nudge(3)), ref).passed
    assert bp.c1(_c1_csv(tmp_path, ref, mutate=nudge(1.4)), ref).passed
    probe = _c1_csv(tmp_path, ref, n=400)
    result = bp.c1(probe, ref, probe=True)
    assert result.passed and result.n_compared == 400
    assert not bp.c1(probe, ref).passed


def test_c4_gates_the_use_of_r3():
    """Scenario: C4 gates the use of R3 (the control)."""
    phase = np.arange(400) * bp.DT * 1.15
    gh04 = pd.DataFrame({"time": phase / 1.15, "phase": phase})
    for c in bp.COEFFICIENTS:
        gh04[c] = np.sin(2 * np.pi * phase) + 0.2
    peak = float(np.max(np.abs(gh04.loc[gh04["phase"] >= bp.PHASE_START, "CF_z"])))
    a40 = gh04.copy()
    a40["CF_z"] = gh04["CF_z"] + 0.0003 * peak
    result = bp.c4(a40, gh04)
    assert not result.passed
    assert result.distances["CF_z"] == pytest.approx(0.0003, abs=1e-12)
    assert result.limits["CF_z"] == pytest.approx(0.0002, abs=1e-15)
    a40["CF_z"] = gh04["CF_z"] + 0.00019 * peak
    assert bp.c4(a40, gh04).passed
    # Start-up rows (phase < PHASE_START) are outside C4.
    a40 = gh04.copy()
    a40.loc[a40["phase"] < bp.PHASE_START, "CF_z"] += 5.0
    assert bp.c4(a40, gh04).passed


def test_c4_passes_at_exactly_its_limit():
    """D equal to 0.01 tau passes: 2**-10 exactly, with tau chosen so 0.01 tau is too."""
    tau = 0.09765625
    assert bp.C4_TAU_FRACTION * tau == 2**-10
    t = bp.Thresholds(force=tau, moment=tau)
    phase = np.array([0.1, 0.2, 0.3, 0.4])
    gh04 = pd.DataFrame({"phase": phase})
    for c in bp.COEFFICIENTS:
        gh04[c] = np.array([1.0, 0.0, 0.0, 0.0])
    a40 = gh04.copy()
    a40["CF_z"] = np.array([1.0, 2**-9, 0.0, 0.0])  # RMS 2**-10 over peak 1
    result = bp.c4(a40, gh04, thresholds=t)
    assert result.distances["CF_z"] == 2**-10 == result.limits["CF_z"]
    assert result.passed


def test_c4_passes_a_pair_the_bit_level_check_fails(tmp_path):
    """Scenario: C4 gates the use of R3 -- 3 units in the 6th figure."""
    t = np.arange(400) * bp.DT
    base = _forces(t, 1.15)
    shifted = {c: v + 3 * bp.print_unit(v) for c, v in base.items()}
    gh04_csv = _write_csv(tmp_path / "gh04.csv", t, base)
    a40_csv = _write_csv(tmp_path / "a40.csv", t, shifted)
    assert not bp.c4_bit_level(a40_csv, gh04_csv).passed
    gh04 = bp.coefficient_frame(gh04_csv, PILOT_S55, name="gh04")
    a40 = bp.coefficient_frame(a40_csv, PILOT_S55, name="a40")
    result = bp.c4(a40, gh04)
    assert result.passed
    assert max(result.distances.values()) < 0.0002 / 4  # well under the limit
    # ... so K is measured when R3's trend is usable.
    k, reason = bp.inflation_factor(0.004, 0.002, 0.0005, 0.02, c4_passed=result.passed)
    assert (k, reason) == (2.0, "measured")


# ------------------------------------------------------------------ Review follow-ups


def _spec_box_table() -> dict[str, tuple]:
    """The spec's box table, parsed (``| R | −4 −4 −6 | 12 8 10 | ...``)."""
    block = sc.effective_block(CAPABILITY, "Boundary pilot box set")
    rows = {}
    for line in block.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 7 or cells[0] in ("box", "---") or cells[0].startswith("-"):
            continue
        numbers = [
            tuple(int(v.replace("−", "-")) for v in cell.split()) for cell in cells[1:]
        ]
        rows[cells[0]] = tuple(numbers)
    return rows


def test_the_boxes_are_the_spec_table():
    """Every box, R2 included, equals its row of the spec's box table."""
    table = _spec_box_table()
    assert list(table) == list(bp.BOXES)
    for name, box in bp.BOXES.items():
        assert (
            box.prob_lo,
            box.prob_hi,
            box.is_periodic,
            box.lo_bc,
            box.hi_bc,
            box.n_cell,
        ) == table[name], name


def test_fallback_runs_keep_their_host_and_arena():
    assert bp.host_class("R3_FB") == "a40"
    assert bp.host_class("R_FB") == "a5000"
    files = bp.build_pilot_files(REPO, fallback=True)
    deck = dict(bp._deck_items(files["decks/inputs.3d.R3_FB_s55"].decode()))
    assert deck["amrex.the_arena_init_size"] == "34359738368"


def test_canonical_runs():
    assert bp.canonical_run("R_FB_s55") == "R_s55"
    assert bp.canonical_run("Y_HALF_FB_val") == "Y_HALF_val"
    assert bp.canonical_run("CUR_WALL_s55") == "CUR_WALL_s55"
    assert bp.canonical_run("CONFIRM_val") == "CONFIRM_val"


def test_a_non_finite_peak_gives_inf():
    r2 = _beats(lambda b, c, p: 2 * np.sin(2 * np.pi * p))
    r3 = _beats(lambda b, c, p: 2 * np.sin(2 * np.pi * p) + 0.01)
    for bad in (np.inf, np.nan):
        peak = _beats(lambda b, c, p, bad=bad: np.full_like(p, bad))
        assert bp.distance(r3, r2, 2, "CF_z", peak_beats=peak) == math.inf


def test_error_budget_van_veen_half():
    """Scenario: Error budget -- S_R2(chord) 0.001, no usable trend, S_noise 0.0005."""
    k, reason = bp.inflation_factor(0.001, 0.0, 0.0005, bp.TAU_VV_CHORD)
    assert (k, reason) == (3.0, "non_finite")
    assert bp.error_budget(0.001, 0.0, 0.0005, k, reason) == pytest.approx(
        0.0035, abs=1e-12
    )
