"""The findings check: the rules ``examples/fly_data/findings.json`` must meet.

Moved unchanged from ``tests/test_fly_findings.py`` (add-fly-data-loaders, task 4.1; issue #280),
so a loader change can be checked against the findings from ``src/``. It reads only committed
records (the findings, the inventories, the registry and the statements) and imports neither h5py
nor scipy.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping

from mosquito_cfd.fly import inventory as inv
from mosquito_cfd.fly import registry as reg

# The spec's list of finding ids, in its order.
REQUIRED_IDS: tuple[str, ...] = (
    "flybody_clips_have_wing_angles",
    "flybody_clip_species",
    "flybody_clip_scale",
    "flybody_clips_map_to_muijres_sequences",
    "flybody_wingbeat_pattern_source",
    "flybody_wingbeat_pattern_data_in_hand",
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
    "muijres_robot_wing_outline",
    "muijres_robot_wing_planform",
    "melis_robot_wing_planform",
    "melis_robot_scaling_disagreement",
    "melis_robot_scaling_in_data_files",
    "melis_robot_commanded_camber",
    "melis_robot_force_frame",
    "melis_robot_force_unit",
    "paired_wing_body_free_flight",
    "van_veen_2019_available",
    "van_veen_2019_force_traces",
    "drosophila_body_inertia_source",
)
# The stage 0 gate and the status the user accepted for each (2026-12-14). Changing a status here means
# the design's gate section and the handover change with it. The one unresolved gate finding was
# held open, not failed, by the user (2026-12-14): its note must say so.
GATE_STATUSES: dict[str, str] = {
    "muijres_s1_force_sets_exist": "confirmed",
    "muijres_s1_force_scaling": "confirmed",
    "paired_wing_body_free_flight": "confirmed",
    "flybody_clips_map_to_muijres_sequences": "unresolved",
    "melis_robot_scaling_disagreement": "confirmed",
}
GATE_IDS: tuple[str, ...] = tuple(GATE_STATUSES)
HELD_OPEN = "held open, not failed (user, 2026-12-14)"
STATUSES = ("confirmed", "refuted", "unresolved")
EVIDENCE_KINDS = ("inventory", "registry", "statement")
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


def finding_problems(
    finding: Mapping,
    inventories: Mapping[str, Mapping],
    sourced: Mapping[str, object],
    statements: Mapping[str, object],
) -> list[str]:
    """Report every breach of the findings rules in one finding."""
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
    required: Iterable[str] = REQUIRED_IDS,
) -> list[str]:
    """Report every breach of the findings rules in a findings file's content."""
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
        problems += finding_problems(finding, inventories, sourced, statements)
    return problems


def gate_problems(findings: Iterable[Mapping], design: str) -> list[str]:
    """Report what the gate section and the gate findings get wrong.

    That is a gate finding whose status is not the accepted one, an open one whose note does not
    say it is held open, and a gate finding the design's gate section does not name.
    """
    by_id = {finding.get("id"): finding for finding in findings}
    problems = []
    for name, status in GATE_STATUSES.items():
        finding = by_id.get(name, {})
        if finding.get("status") != status:
            problems.append(
                f"gate {name}: status {finding.get('status')!r}, not {status!r}"
            )
        elif status != "confirmed" and HELD_OPEN not in str(finding.get("note")):
            problems.append(f"gate {name}: the note does not say {HELD_OPEN!r}")
    parts = design.split("**Stage 0 is a gate", 1)
    gate = parts[1] if len(parts) == 2 else ""
    gate = re.split(r"\n- \*\*|\n#", gate, maxsplit=1)[0]
    problems += [
        f"gate {name}: the design's gate section does not name it"
        for name in GATE_STATUSES
        if f"`{name}`" not in gate
    ]
    # The held-open wording must sit in the list item that names the open finding.
    items = [" ".join(item.split()) for item in re.split(r"\n\s*- ", gate)]
    for name, status in GATE_STATUSES.items():
        if status == "confirmed":
            continue
        naming = [item for item in items if f"`{name}`" in item]
        if naming and not any("held open, not failed" in item for item in naming):
            problems.append(
                "gate: the design's gate section does not say it is held open"
            )
    return problems
