"""The findings check: the rules ``examples/fly_data/findings.json`` must meet.

Moved from ``tests/test_fly_findings.py`` in add-fly-data-loaders task 4.1, and extended in
task 4.3 with check evidence and the gate's three states (issue #280), so a loader change can be
checked against the findings from ``src/``. It reads only committed
records (the findings, the inventories, the registry, the statements, the check results and the
design's text) and imports neither h5py nor scipy.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path

from mosquito_cfd.fly import inventory as inv
from mosquito_cfd.fly import registry as reg
from mosquito_cfd.fly.paths import REPO_DATA_DIR

CHECK_RESULTS_PATH = REPO_DATA_DIR / "checks.json"

# The spec's list of finding ids, in its order.
REQUIRED_IDS: tuple[str, ...] = (
    "flybody_clips_have_wing_angles",
    "flybody_clip_species",
    "flybody_clip_scale",
    "flybody_clips_map_to_muijres_sequences",
    "flybody_wingbeat_pattern_source",
    "flybody_wingbeat_pattern_data_in_hand",
    "flybody_2025_file_units",
    "muijres_s1_body_kinematics",
    "muijres_s1_wing_kinematics",
    "muijres_s1_sequence_count",
    "muijres_s1_force_sets_exist",
    "muijres_s1_force_set_count",
    "muijres_s1_force_frame",
    "muijres_s1_force_unit",
    "muijres_s1_force_reference_point",
    "muijres_s1_force_inertial_and_gravity_subtraction",
    "muijres_s1_force_scaling",
    "muijres_s1_filtering_and_averaging",
    "muijres_s1_angle_definitions",
    "muijres_s1_wing_side",
    "muijres_s1_time_base",
    "muijres_s1_body_mass_per_sequence",
    "muijres_s1_file_units",
    "muijres_robot_wing_outline",
    "muijres_robot_wing_planform",
    "melis_robot_wing_planform",
    "melis_robot_scaling_disagreement",
    "melis_robot_scaling_in_data_files",
    "melis_robot_commanded_camber",
    "melis_robot_force_frame",
    "melis_robot_force_unit",
    "melis_robot_gravity_subtraction",
    "paired_wing_body_free_flight",
    "whitehead_2022_file_units",
    "van_veen_2019_available",
    "van_veen_2019_force_traces",
    "van_veen_2019_wing_motion",
    "van_veen_2019_file_units",
    "drosophila_body_inertia_source",
)
# The stage 0 gate. Four findings must be confirmed. The clip-mapping finding follows the record
# of the gate check: matched (the check passed), failed (it failed) or not yet run (no record).
# Each state has a fixed phrase that the finding's note, and the design's list item naming the
# finding, hold alone.
CONFIRMED_GATE_IDS: tuple[str, ...] = (
    "muijres_s1_force_sets_exist",
    "muijres_s1_force_scaling",
    "paired_wing_body_free_flight",
    "melis_robot_scaling_disagreement",
)
CLIP_FINDING = "flybody_clips_map_to_muijres_sequences"
GATE_CHECK = "flybody_evasion_match"
GATE_IDS: tuple[str, ...] = (*CONFIRMED_GATE_IDS, CLIP_FINDING)
MATCHED_PHRASE = "the saccade clips have no wing data in hand"
FAILED_PHRASE = "the design's fallback is taken"
NOT_RUN_PHRASE = "held open, not failed"
PHRASES: dict[str, str] = {
    "matched": MATCHED_PHRASE,
    "failed": FAILED_PHRASE,
    "not yet run": NOT_RUN_PHRASE,
}
STATUSES = ("confirmed", "refuted", "unresolved")
EVIDENCE_KINDS = ("inventory", "registry", "statement", "check")
INVENTORY_KEYS = frozenset({"source_id", "file", "member", "path"})
FINDING_KEYS = frozenset({"id", "question", "answer", "status", "note", "evidence"})


# ----------------------------------------------------------------------------------------------
# The check
# ----------------------------------------------------------------------------------------------


def id_problems(findings: Iterable[Mapping], required: Iterable[str]) -> list[str]:
    """Report each required id missing, each id repeated and each id not in the list."""
    required = tuple(required)
    counts = Counter(finding.get("id") for finding in findings)
    problems = [f"finding {name}: missing" for name in required if name not in counts]
    problems += [f"finding {name}: repeated" for name, n in counts.items() if n > 1]
    problems += [
        f"finding {name}: not in the required list"
        for name in counts
        if name not in required
    ]
    return problems


def _token(item: Mapping) -> str | None:
    """The text an answer must name in backticks for one evidence item."""
    kind = next(iter(item))
    if kind == "inventory":
        return item["inventory"].get("path")
    return item[kind]


def _inventory_problems(
    label: str, cited: object, inventories: Mapping[str, Mapping]
) -> list[str]:
    if not isinstance(cited, Mapping):
        return [f"{label}: inventory evidence is not an object"]
    unknown = sorted(set(cited) - INVENTORY_KEYS)
    if unknown:
        return [f"{label}: inventory evidence has unknown keys {unknown}"]
    missing = sorted(INVENTORY_KEYS - {"member"} - set(cited))
    if missing:
        return [f"{label}: inventory evidence lacks {missing}"]
    source_id, file, path = cited["source_id"], cited["file"], cited["path"]
    if source_id not in inventories:
        return [f"{label}: no committed inventory for {source_id!r}"]
    entry = inv.file_entry(inventories[source_id], file)
    if entry is None:
        return [f"{label}: {source_id} has no file {file!r}"]
    is_archive = "members" in entry
    if is_archive and "member" not in cited:
        return [f"{label}: {file} is an archive, so the evidence needs a member"]
    if not is_archive and "member" in cited:
        return [f"{label}: {file} is not an archive, so the evidence takes no member"]
    if path == "/":
        return [f"{label}: evidence names the root '/', not a field"]
    if not inv.has_field(inventories[source_id], file, path, cited.get("member")):
        return [f"{label}: {source_id} {file} has no field {path!r}"]
    return []


def _check_problems(
    where: str, check_id: object, results: Mapping[str, Mapping], decided: bool
) -> list[str]:
    record = results.get(check_id) if isinstance(check_id, str) else None
    if record is None:
        return [f"{where}: no committed check record {check_id!r}"]
    if decided and record.get("result") not in ("pass", "report"):
        return [f"{where}: {check_id} failed, so it cannot decide a finding"]
    return []


def finding_problems(
    finding: Mapping,
    inventories: Mapping[str, Mapping],
    sourced: Mapping[str, object],
    statements: Mapping[str, object],
    *,
    results: Mapping[str, Mapping],
) -> list[str]:
    """Report every breach of the findings rules in one finding.

    Args:
        finding: The finding.
        inventories: The committed inventories, by source id.
        sourced: The registry's entries, by name.
        statements: The registry's statements, by name.
        results: The committed check records, by id.
    """
    label = f"finding {finding.get('id')}"
    problems = []
    unknown = sorted(set(finding) - FINDING_KEYS)
    if unknown:
        problems.append(f"{label}: unknown keys {unknown}")
    status = finding.get("status")
    if status not in STATUSES:
        problems.append(f"{label}: status {status!r} is not one of {STATUSES}")
    for field in ("question", "answer"):
        text = finding.get(field)
        if not isinstance(text, str) or not text.strip():
            problems.append(f"{label}: empty {field}")
    note = finding.get("note")
    if not isinstance(note, str):
        problems.append(f"{label}: the note is not text")
    elif status == "unresolved" and not note.strip():
        problems.append(
            f"{label}: an unresolved finding needs a note saying what settles it"
        )
    evidence = finding.get("evidence")
    if not isinstance(evidence, list):
        return [*problems, f"{label}: evidence is not a list"]
    if status in ("confirmed", "refuted") and not evidence:
        problems.append(f"{label}: a {status} finding needs evidence")
    answer = finding.get("answer") if isinstance(finding.get("answer"), str) else ""
    decided = status in ("confirmed", "refuted")
    for index, item in enumerate(evidence):
        where = f"{label} evidence {index}"
        if not isinstance(item, Mapping) or len(item) != 1:
            problems.append(f"{where}: needs exactly one of {EVIDENCE_KINDS}")
            continue
        kind = next(iter(item))
        if kind not in EVIDENCE_KINDS:
            problems.append(f"{where}: unknown key {kind!r}")
            continue
        if kind == "inventory":
            found = _inventory_problems(where, item[kind], inventories)
        elif kind == "check":
            found = _check_problems(where, item[kind], results, decided)
        elif item[kind] not in (sourced if kind == "registry" else statements):
            found = [f"{where}: no {kind} entry {item[kind]!r}"]
        elif kind == "registry" and decided and sourced[item[kind]].value is None:
            found = [
                f"{where}: {item[kind]} has no value, so it cannot decide a finding"
            ]
        elif (
            kind == "statement"
            and decided
            and statements[item[kind]].reading == reg.NOT_STATED
        ):
            found = [
                f"{where}: {item[kind]} reads not stated, so it cannot decide a finding"
            ]
        else:
            found = []
        problems += found
        token = None if found else _token(item)
        if token is not None and f"`{token}`" not in answer:
            problems.append(f"{where}: the answer does not name `{token}` in backticks")
    return problems


def findings_problems(
    data: object,
    inventories: Mapping[str, Mapping],
    sourced: Mapping[str, object],
    statements: Mapping[str, object],
    *,
    results: Mapping[str, Mapping],
    required: Iterable[str] = REQUIRED_IDS,
) -> list[str]:
    """Report every breach of the findings rules in a findings file's content.

    Args:
        data: The findings file's parsed content.
        inventories: The committed inventories, by source id.
        sourced: The registry's entries, by name.
        statements: The registry's statements, by name.
        results: The committed check records, by id.
        required: The finding ids the file must hold, each once.
    """
    if not isinstance(data, Mapping) or set(data) != {"schema", "findings"}:
        return ["findings: the file must hold exactly 'schema' and 'findings'"]
    if type(data["schema"]) is not int or data["schema"] != 1:
        return [f"findings: schema {data['schema']!r} is not 1"]
    findings = data["findings"]
    if not isinstance(findings, list) or not all(
        isinstance(f, Mapping) for f in findings
    ):
        return ["findings: 'findings' must be a list of objects"]
    problems = id_problems(findings, required)
    for finding in findings:
        problems += finding_problems(
            finding, inventories, sourced, statements, results=results
        )
    return problems


def load_check_results(path: Path | str | None = None) -> dict[str, Mapping]:
    """Return the committed check records by id.

    Args:
        path: The results file; ``examples/fly_data/checks.json`` when omitted.

    Raises:
        ValueError: When the checks are not a list of records with text ids, or an id is
            recorded twice.
    """
    path = CHECK_RESULTS_PATH if path is None else Path(path)
    document = json.loads(path.read_text(encoding="utf-8"))
    records = document["checks"] if isinstance(document, dict) else None
    if not isinstance(records, list) or not all(
        isinstance(record, dict) and isinstance(record.get("id"), str)
        for record in records
    ):
        raise ValueError(f"{path}: the checks are not a list of records with text ids")
    by_id = {record["id"]: record for record in records}
    if len(by_id) != len(records):
        raise ValueError(f"{path}: a check id is recorded twice")
    return by_id


def gate_state(results: Mapping[str, Mapping]) -> str:
    """Return the clip-mapping gate's state from the gate check's committed record.

    Args:
        results: The committed check records, by id.

    Returns:
        ``matched`` when the record's result is ``pass``, ``failed`` when it is ``fail``, and
        ``not yet run`` when there is no record.

    Raises:
        ValueError: For a record with any other result.
    """
    record = results.get(GATE_CHECK)
    if record is None:
        return "not yet run"
    result = record.get("result")
    if result == "pass":
        return "matched"
    if result == "fail":
        return "failed"
    raise ValueError(
        f"gate check {GATE_CHECK!r} has result {result!r}, not pass or fail"
    )


def _flat(text: object) -> str:
    return " ".join(str(text).split())


def gate_problems(
    findings: Iterable[Mapping], design: str, results: Mapping[str, Mapping]
) -> list[str]:
    """Report what the gate findings and the design's gate section get wrong.

    The four confirmed gate findings must be ``confirmed``. The clip-mapping finding must have
    the status of the gate check's state, cite the check when it has a record, and hold its
    state's phrase alone in its note; the design's list item naming it holds the same phrase
    alone. The design's gate section, which ends at the next rule or heading, names all five.
    Phrases are matched with whitespace normalised, since they wrap across lines.

    Args:
        findings: The findings.
        design: The design's text.
        results: The committed check records, by id.
    """
    by_id = {finding.get("id"): finding for finding in findings}
    problems = []
    for name in CONFIRMED_GATE_IDS:
        status = by_id.get(name, {}).get("status")
        if status != "confirmed":
            problems.append(f"gate {name}: status {status!r}, not 'confirmed'")
    try:
        state = gate_state(results)
    except ValueError as error:
        return [*problems, f"gate {CLIP_FINDING}: {error}"]
    phrase = PHRASES[state]
    others = [other for other in PHRASES.values() if other != phrase]
    label = f"gate {CLIP_FINDING}"
    clip = by_id.get(CLIP_FINDING, {})
    wanted = "confirmed" if state == "matched" else "unresolved"
    if clip.get("status") != wanted:
        problems.append(
            f"{label}: status {clip.get('status')!r}, but the gate check is {state}, so it "
            f"must be {wanted!r}"
        )
    cites = {"check": GATE_CHECK} in list(clip.get("evidence") or [])
    if state != "not yet run" and not cites:
        problems.append(
            f"{label}: the gate check {GATE_CHECK!r} has a record, which the finding does "
            "not cite"
        )
    if state == "not yet run" and cites:
        problems.append(f"{label}: it cites the gate check, which has no record")
    note = _flat(clip.get("note", ""))
    if phrase not in note:
        problems.append(f"{label}: the note does not hold {phrase!r}")
    problems += [
        f"{label}: the note also holds {other!r}" for other in others if other in note
    ]
    parts = design.split("**Stage 0 is a gate", 1)
    gate = parts[1] if len(parts) == 2 else ""
    gate = re.split(r"\n- \*\*|\n#", gate, maxsplit=1)[0]
    problems += [
        f"gate {name}: the design's gate section does not name it"
        for name in GATE_IDS
        if f"`{name}`" not in gate
    ]
    items = [_flat(item) for item in re.split(r"\n\s*- ", gate)]
    naming = [item for item in items if f"`{CLIP_FINDING}`" in item]
    if not any(phrase in item for item in naming):
        problems.append(
            f"{label}: the design's list item naming it does not hold {phrase!r}"
        )
    problems += [
        f"{label}: the design's list item naming it also holds {other!r}"
        for other in others
        if any(other in item for item in naming)
    ]
    return problems
