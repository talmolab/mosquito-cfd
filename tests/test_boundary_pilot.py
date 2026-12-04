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


def test_the_deck_set():
    entries = _manifest()["decks"]
    runs = [e["run"] for e in entries]
    assert len(runs) == 22 and len(set(runs)) == 22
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
    return bp.build_pilot_files(REPO)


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
    ):
        assert _check_attr("text", path) == "unset"


def test_the_manifest_entries():
    """Manifest: sha256 equals the deck bytes, cells is the product of n_cell, margins at 1e-6."""
    for entry in _manifest()["decks"]:
        data = (PILOT_DIR / entry["path"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        assert entry["cells"] == math.prod(entry["n_cell"])
        assert entry["n_cell"] == list(bp.BOXES[entry["box"]].n_cell)
        for face, value in entry["margins_cells"].items():
            assert value == round(value, 6), (entry["run"], face)
        periodic = bp.BOXES[entry["box"]].is_periodic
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
