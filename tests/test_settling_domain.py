"""Domain-study pinning tests (OpenSpec change add-settling-domain-check, #204).

The domain study reuses ``settling.py`` and #192's settling-check files as they are. Their bytes
are pinned by every committed #192 run record, so they must not change.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mosquito_cfd.force_surrogate.dataset import IB_PARTICLE_COLUMNS

REPO = Path(__file__).resolve().parents[1]
RECORDS = REPO / "examples" / "settling_check" / "records"
PINNED_192 = (
    "src/mosquito_cfd/force_surrogate/settling.py",
    "examples/settling_check/PREREGISTRATION.md",
    "examples/settling_check/generate_decks.py",
)


def pinned_mismatches(read: Callable[[str], bytes]) -> list[str]:
    """Pinned #192 files whose bytes (from ``read``) differ from a committed record's hash."""
    records = sorted(RECORDS.glob("*.json"))
    assert records, "no committed #192 records found"
    out = []
    for path in records:
        hashes = json.loads(path.read_text(encoding="utf-8"))["file_sha256"]
        for rel in PINNED_192:
            got = hashlib.sha256(read(rel)).hexdigest()
            if hashes.get(rel) != got:
                out.append(
                    f"{path.name}: {rel} hashes {got[:12]}, recorded {str(hashes.get(rel))[:12]}"
                )
    return out


def test_pinned_192_files_match_every_record():
    assert pinned_mismatches(lambda rel: (REPO / rel).read_bytes()) == []


@pytest.mark.parametrize("changed", PINNED_192)
def test_a_changed_pinned_file_is_named(changed):
    def read(rel: str) -> bytes:
        data = (REPO / rel).read_bytes()
        return data + b"\n# edited\n" if rel == changed else data

    problems = pinned_mismatches(read)
    assert problems
    assert all(changed in p for p in problems)
    assert len(problems) == len(list(RECORDS.glob("*.json")))


# --------------------------------------------------------------------- constants and rule (2.1)

STUDY_PREREG = REPO / "examples" / "settling_check_domain" / "PREREGISTRATION.md"


def _write_block(tmp_path: Path, body: str, *, start: int = 1, end: int = 1) -> Path:
    text = (
        "# x\n"
        + "<!-- domain-constants:start -->\n" * start
        + "```\n"
        + body
        + "```\n"
        + "<!-- domain-constants:end -->\n" * end
    )
    path = tmp_path / "PREREGISTRATION.md"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def test_constants_block_parses_scalars_and_lists(tmp_path):
    from mosquito_cfd.force_surrogate import settling_domain as sd

    path = _write_block(tmp_path, "N_WINGBEATS = 12\nWAKE_DEPTHS = 0.9375, 1.9375\n")
    assert sd.read_study_constants(path) == {
        "N_WINGBEATS": 12.0,
        "WAKE_DEPTHS": (0.9375, 1.9375),
    }


@pytest.mark.parametrize(
    ("body", "start", "end", "match"),
    [
        ("N_WINGBEATS = 12\n", 0, 1, "exactly one"),
        ("N_WINGBEATS = 12\n", 2, 1, "exactly one"),
        ("N_WINGBEATS = 12\n", 1, 2, "exactly one"),
        ("N_WINGBEATS = 12\nN_WINGBEATS = 12\n", 1, 1, "twice"),
        ("N_WINGBEATS: 12\n", 1, 1, "not a NAME = value"),
        ("N_WINGBEATS = 12,\n", 1, 1, "not a NAME = value"),
    ],
)
def test_constants_block_rejects_malformed(tmp_path, body, start, end, match):
    from mosquito_cfd.force_surrogate import settling_domain as sd

    with pytest.raises(ValueError, match=match):
        sd.read_study_constants(_write_block(tmp_path, body, start=start, end=end))


def test_study_constants_match_the_preregistration():
    from mosquito_cfd.force_surrogate import settling_domain as sd

    assert sd.study_constants_mismatches(sd.read_study_constants(STUDY_PREREG)) == []


def test_a_changed_study_constant_is_named(monkeypatch):
    from mosquito_cfd.force_surrogate import settling_domain as sd

    monkeypatch.setattr(sd, "N_WINGBEATS", 10)
    problems = sd.study_constants_mismatches(sd.read_study_constants(STUDY_PREREG))
    assert len(problems) == 1 and "N_WINGBEATS" in problems[0]


def test_constants_mismatch_both_ways():
    from mosquito_cfd.force_surrogate import settling_domain as sd

    declared = sd.read_study_constants(STUDY_PREREG)
    missing = {k: v for k, v in declared.items() if k != "WAKE_FLAG_DEPTH"}
    assert any(
        "WAKE_FLAG_DEPTH" in p and "missing" in p
        for p in sd.study_constants_mismatches(missing)
    )
    extra = {**declared, "EXTRA_CONSTANT": 1.0}
    assert any("EXTRA_CONSTANT" in p for p in sd.study_constants_mismatches(extra))
    shifted = {**declared, "WAKE_DEPTHS": (*declared["WAKE_DEPTHS"][:-1], 17.5)}
    assert any("WAKE_DEPTHS" in p for p in sd.study_constants_mismatches(shifted))


def test_the_rule_table_matches_the_code():
    from mosquito_cfd.force_surrogate import settling_domain as sd

    table = sd.read_rule_table(STUDY_PREREG)
    assert len(table) == 6
    assert sd.rule_table_mismatches(table) == []


def test_swapped_rows_are_named(monkeypatch):
    from mosquito_cfd.force_surrogate import settling_domain as sd

    rows = list(sd.RULE_ROWS)
    rows[3], rows[4] = rows[4], rows[3]
    monkeypatch.setattr(sd, "RULE_ROWS", tuple(rows))
    problems = sd.rule_table_mismatches(sd.read_rule_table(STUDY_PREREG))
    joined = " ".join(problems)
    assert "row 4" in joined and "row 5" in joined


def test_rule_table_block_rejects_malformed(tmp_path):
    from mosquito_cfd.force_surrogate import settling_domain as sd

    path = tmp_path / "p.md"
    path.write_text(
        "<!-- domain-rule:start -->\n1 | x\n<!-- domain-rule:end -->\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(ValueError, match="row"):
        sd.read_rule_table(path)


def test_domain_tolerance_is_the_settling_tolerance():
    from mosquito_cfd.force_surrogate import settling
    from mosquito_cfd.force_surrogate import settling_domain as sd

    assert sd.DOMAIN_TOLERANCE is settling.SETTLED_TOLERANCE


@pytest.mark.parametrize("hinge_z", [4.0, 18.0])
def test_wake_depths_land_on_cell_centres(hinge_z):
    from mosquito_cfd.force_surrogate import settling_domain as sd

    assert sd.WAKE_FLAG_DEPTH in sd.WAKE_DEPTHS
    assert sd.WAKE_REF_DEPTH in sd.WAKE_DEPTHS
    for depth in (*sd.WAKE_DEPTHS, sd.WAKE_REF_DEPTH, sd.WAKE_FLAG_DEPTH):
        assert sd.is_cell_centre(hinge_z - depth), depth
    assert not sd.is_cell_centre(hinge_z - 0.5)


# --------------------------------------------------------------------- C5 (task 4.1)

C5_REFERENCE = REPO / "examples" / "settling_check" / "coarse"
C5_STOP = {
    "s35_f085_p30": 14.117647058823529,
    "s45_f100_p30": 12.0,
    "s55_f115_p30": 10.434782608695652,
}


def _reference_rows(config: str) -> pd.DataFrame:
    return pd.read_parquet(
        C5_REFERENCE / "dataset.parquet", filters=[("config_name", "==", config)]
    ).sort_values("time")


def _csv_from(rows: pd.DataFrame, path: Path, *, extra_steps: int = 50) -> Path:
    """A run CSV holding ``rows``' raw forces, then ``extra_steps`` further rows (beat 9 on)."""
    dt = 5e-4
    steps = [int(s) for s in np.rint(rows["time"].to_numpy() / dt)]
    forces = {c: list(rows[c].to_numpy()) for c in ("Fx", "Fy", "Fz", "Mx", "My", "Mz")}
    last = steps[-1]
    for k in range(1, extra_steps + 1):
        steps.append(last + k)
        for c in forces:
            forces[c].append(1.0)
    lines = [",".join(IB_PARTICLE_COLUMNS)]
    for i, step in enumerate(steps):
        cells = []
        for column in IB_PARTICLE_COLUMNS:
            if column == "iStep":
                cells.append(str(step + 1))
            elif column == "time":
                cells.append(repr(round(float(step) * dt, 10)))
            elif column in forces:
                cells.append(repr(float(forces[column][i])))
            else:
                cells.append("0")
        lines.append(",".join(cells))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


def _entry(config: str) -> dict:
    return {"config": config, "stop_time": C5_STOP[config]}


@pytest.mark.parametrize(
    ("config", "covered"),
    [("s35_f085_p30", 18823), ("s45_f100_p30", 16000), ("s55_f115_p30", 13913)],
)
def test_c5_covers_192s_steps_and_skips_the_clamped_row(tmp_path, config, covered):
    from mosquito_cfd.force_surrogate import settling_domain as sd

    rows = _reference_rows(config)
    if config == "s35_f085_p30":
        # #192's clamped final row (step 18,823) is not compared: break it, and C5 still passes.
        rows = rows.copy()
        rows.loc[rows.index[-1], "Fz"] = rows["Fz"].iloc[-1] * 2.0 + 1.0
    csv = _csv_from(rows, tmp_path / "IB_Particle_1.csv")
    result = sd.c5_control(csv, _entry(config), repo_root=REPO)
    assert result["passed"] is True, result["failures"]
    assert result["n_compared"] == covered
    assert result["reference"] == "examples/settling_check/coarse/dataset.parquet"


def test_c5_divergence_names_the_step_and_the_time(tmp_path):
    from mosquito_cfd.force_surrogate import settling_domain as sd

    rows = _reference_rows("s35_f085_p30").copy()
    i = int(np.flatnonzero(np.rint(rows["time"].to_numpy() / 5e-4) == 10000)[0])
    rows.loc[rows.index[i], "Fz"] = rows["Fz"].iloc[i] * (1 + 1e-3)
    csv = _csv_from(rows, tmp_path / "IB_Particle_1.csv")
    result = sd.c5_control(csv, _entry("s35_f085_p30"), repo_root=REPO)
    assert result["passed"] is False
    assert any(
        "step 10000" in f and "time 5" in f and "Fz" in f for f in result["failures"]
    )


def test_c5_missing_step_fails(tmp_path):
    from mosquito_cfd.force_surrogate import settling_domain as sd

    rows = _reference_rows("s45_f100_p30")
    rows = rows[np.rint(rows["time"].to_numpy() / 5e-4) != 777]
    csv = _csv_from(rows, tmp_path / "IB_Particle_1.csv")
    result = sd.c5_control(csv, _entry("s45_f100_p30"), repo_root=REPO)
    assert result["passed"] is False
    assert any("missing step 777" in f for f in result["failures"])
