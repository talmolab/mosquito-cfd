r"""Build, write, read and check the committed inventories of the fly data sources.

An inventory records what a source's downloaded files contain: names, shapes, types, stated
units and summary statistics, never array contents. It is built only from files that match the
manifest, and its text is canonical, so a rebuild from the same files gives the same bytes.

Regenerate with::

    uv run --frozen --group viz --group fly python -I -m mosquito_cfd.fly.inventory --all
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from mosquito_cfd.fly import paths, sources
from mosquito_cfd.fly.describe import NODE_TYPES, describe_file
from mosquito_cfd.fly.identify import (
    FILE_KINDS,
    UnsafeArchive,
    identify,
    safe_extract,
)
from mosquito_cfd.fly.paths import REPO_DATA_DIR
from mosquito_cfd.fly.sources import Source, parse_strict_json, verify_file

SCHEMA = 1
TOOL = "mosquito_cfd.fly.inventory/1"
INVENTORY_DIR = REPO_DATA_DIR / "inventory"
MAX_TRACKED_BYTES = 2_000_000
GROUP_MIN = 3
MAX_SLOT_VALUES = 32
# Full, ungrouped inventories are written here under the data root, never into the repository.
UNGROUPED_DIR_NAME = "_inventory_full"

UNIT_ATTRIBUTE_NAMES = ("unit", "units")
FLY_TRACKED_PREFIXES = ("examples/fly_data/", "docs/fly/")
FLY_TRACKED_SUFFIXES = (".json", ".md")
LOCAL_PATH_MARKERS = ("/home/", "/Users/", "/mnt/", "/hpi/")

_DRIVE_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]")
_INTEGER = re.compile(r"0|-?[1-9][0-9]*")
_DIGIT_RUN = re.compile(r"[0-9]+")
# A path component that names a cell's elements: the cell's name, then one {<k>} per level.
_CELL_ELEMENTS = re.compile(r"(?P<owner>.*?)(?P<elements>(?:\{[0-9]+\})+)")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_FILE_KEYS = {"name", "bytes", "sha256", "kind"}
_DESCRIBED_KEYS = {"kind", "nodes", "structure"}
_PAPER_FILE_KEYS = {"name", "bytes", "sha256", "kind"}


def unit_attributes(node: Mapping) -> dict[str, str]:
    """Return the unit-like attributes of a node (``units``, ``unit`` in any letter case).

    Args:
        node: A node of a file description.
    """
    attrs = node.get("attrs") or {}
    return {
        name: attrs[name]
        for name in sorted(attrs)
        if name.lower() in UNIT_ATTRIBUTE_NAMES
    }


def structure_signature(nodes: Iterable[Mapping]) -> str:
    """Return the structure signature of a described file or member.

    The SHA-256 of the sorted lines ``path|node|dtype|ndim|units``, so files that differ only in
    length share a signature and files that differ in a type or a stated unit do not.

    Args:
        nodes: The nodes of the file description.
    """
    lines = []
    for node in nodes:
        shape = node.get("shape", node.get("shape_min"))
        ndim = str(len(shape)) if isinstance(shape, list) else ""
        units = ",".join(
            f"{name}={value}" for name, value in unit_attributes(node).items()
        )
        lines.append(
            "|".join([node["path"], node["node"], node.get("dtype", ""), ndim, units])
        )
    return hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------------------------
# Grouping of repeated siblings
# ----------------------------------------------------------------------------------------------

# Fields left out of a node's key: lengths, statistics, steps and attribute values, which may
# differ between the nodes a grouped node stands for, and the fields grouping itself writes.
_UNKEYED = frozenset(
    {
        "path",
        "shape",
        "shape_min",
        "shape_max",
        "stats",
        "step_min",
        "step_max",
        "attrs",
        "repeat",
    }
)


class _Tree:
    """One node of a file description, with its children, while siblings are grouped."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.record: dict | None = None
        self.children: dict[str, _Tree] = {}
        # The names of every node this one stands for; one name until it is grouped.
        self.names: list[str] = [name]
        self.grouped = False
        self.key = ""


def _pattern(name: str) -> str | None:
    """Return the name with every run of ASCII digits replaced by ``<n>``, or ``None``."""
    if _DIGIT_RUN.search(name) is None:
        return None
    return _DIGIT_RUN.sub("<n>", name)


def _ndim(record: Mapping) -> int | None:
    shape = record.get("shape", record.get("shape_min"))
    return len(shape) if isinstance(shape, list) else None


def _node_key(tree: _Tree) -> str:
    """Return the key of a node whose children have their keys already.

    The key is a SHA-256 digest, so a parent's key text does not grow with its depth.
    """
    record = tree.record
    head = None
    if record is not None:
        head = {
            "fields": {k: v for k, v in sorted(record.items()) if k not in _UNKEYED},
            "ndim": _ndim(record),
            "units": sorted(unit_attributes(record).items()),
        }
    children = sorted([name, child.key] for name, child in tree.children.items())
    text = json.dumps([head, children], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _number(text: str) -> Decimal:
    return Decimal(text)


def _least(values: list[str]) -> str:
    return min(values, key=_number)


def _greatest(values: list[str]) -> str:
    return max(values, key=_number)


def _merge_records(records: list[dict | None]) -> dict | None:
    """Merge the records of nodes of one key into the record of the node standing for them."""
    if all(record is None for record in records):
        return None
    first = records[0]
    merged = {k: v for k, v in first.items() if k not in _UNKEYED}
    if "shape" in first or "shape_min" in first:
        lows = [r.get("shape_min", r.get("shape")) for r in records]
        highs = [r.get("shape_max", r.get("shape")) for r in records]
        if all(low is None for low in lows):
            merged["shape"] = None
        else:
            low = [min(axis) for axis in zip(*lows, strict=True)]
            high = [max(axis) for axis in zip(*highs, strict=True)]
            if low == high:
                merged["shape"] = low
            else:
                merged["shape_min"], merged["shape_max"] = low, high
    if all(isinstance(r.get("stats"), dict) for r in records):
        stats = [r["stats"] for r in records]
        lows = [s["min"] for s in stats if s["min"] != "none"]
        highs = [s["max"] for s in stats if s["max"] != "none"]
        merged["stats"] = {
            "min": _least(lows) if lows else "none",
            "max": _greatest(highs) if highs else "none",
            "nan": sum(s["nan"] for s in stats),
            "inf": sum(s["inf"] for s in stats),
        }
    if all("step_min" in r and "step_max" in r for r in records):
        merged["step_min"] = _least([r["step_min"] for r in records])
        merged["step_max"] = _greatest([r["step_max"] for r in records])
    attr_sets = [r.get("attrs") or {} for r in records]
    common = {
        k: v
        for k, v in sorted(attr_sets[0].items())
        if all(k in other and other[k] == v for other in attr_sets[1:])
    }
    if common:
        merged["attrs"] = common
    return merged


def _merge(trees: list[_Tree], name: str) -> _Tree:
    """Merge trees of one key into one tree called ``name``; their children match by name."""
    merged = _Tree(name)
    merged.record = _merge_records([tree.record for tree in trees])
    merged.names = [n for tree in trees for n in tree.names]
    merged.key = trees[0].key
    for child_name in sorted(trees[0].children):
        children = [tree.children[child_name] for tree in trees]
        merged.children[child_name] = _merge(children, child_name)
        merged.children[child_name].grouped = children[0].grouped
    return merged


def _slots(names: list[str]) -> list:
    columns = list(zip(*(_DIGIT_RUN.findall(name) for name in names), strict=True))
    slots: list = []
    for column in columns:
        distinct = sorted(set(column), key=lambda text: (int(text), text))
        if len(distinct) <= MAX_SLOT_VALUES:
            slots.append(distinct)
        else:
            slots.append(
                {"distinct": len(distinct), "min": distinct[0], "max": distinct[-1]}
            )
    return slots


def _group_children(tree: _Tree) -> None:
    for child in tree.children.values():
        _group_children(child)
    buckets: dict[tuple[str, str], list[str]] = {}
    for name in sorted(tree.children):
        pattern = _pattern(name)
        if pattern is not None:
            buckets.setdefault((pattern, tree.children[name].key), []).append(name)
    by_pattern: dict[str, list[tuple[str, list[str]]]] = {}
    for (pattern, key), names in sorted(buckets.items()):
        if len(names) >= GROUP_MIN:
            by_pattern.setdefault(pattern, []).append((key, names))
    for pattern, chosen in sorted(by_pattern.items()):
        # One bucket takes the pattern; several sharing it are numbered in the order of their
        # keys, so the same layouts get the same numbers under every parent.
        if len(chosen) == 1:
            targets = [pattern]
        else:
            targets = [f"{pattern}~{k}" for k in range(1, len(chosen) + 1)]
        if any(target in tree.children for target in targets):
            continue
        for target, (_, names) in zip(targets, chosen, strict=True):
            grouped = _merge([tree.children.pop(name) for name in names], target)
            grouped.grouped = True
            tree.children[target] = grouped
    tree.key = _node_key(tree)


def _emit(tree: _Tree, path: str, out: list[dict]) -> None:
    if tree.record is not None:
        record = dict(tree.record)
        record["path"] = path
        if tree.grouped:
            names = tree.names
            record["repeat"] = {
                "count": len(names),
                "first": min(names),
                "last": max(names),
                "slots": _slots(names),
            }
        out.append(record)
    for name in sorted(tree.children):
        if re.fullmatch(r"\{[0-9]+\}", name):
            child_path = path + name
        else:
            child_path = f"{path.rstrip('/')}/{name}"
        _emit(tree.children[name], child_path, out)


def _path_parts(path: object) -> list[str]:
    """Split a node path into tree names, each cell element ``{<k>}`` a child of its cell.

    Raises:
        ValueError: When the path is not absolute or has an empty component.
    """
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError(f"grouping needs absolute node paths, got path {path!r}")
    if path == "/":
        return []
    parts = []
    for part in path[1:].split("/"):
        match = _CELL_ELEMENTS.fullmatch(part)
        if part == "" or (match is not None and match["owner"] == ""):
            raise ValueError(f"grouping cannot place node path {path!r}")
        if match is None:
            parts.append(part)
        else:
            parts.append(match["owner"])
            parts += re.findall(r"\{[0-9]+\}", match["elements"])
    return parts


def group_repeats(nodes: Iterable[Mapping]) -> list[dict]:
    """Group numbered siblings of one layout into one node standing for all of them.

    Siblings whose names are equal once every run of ASCII digits is replaced by ``<n>``, and
    whose keys (every field but lengths, statistics, steps and attribute values, with their
    children's names and keys) are equal, become one node at the pattern path when there are at
    least ``GROUP_MIN`` of them. When several such buckets share a pattern, each takes the
    pattern followed by ``~1``, ``~2`` and so on, in the order of their keys. The grouped node
    records in ``repeat`` how many nodes it stands for and the numbers in their names, and
    merges their lengths, statistics, steps and attributes. Grouping works from the deepest nodes up, reads no data and leaves its input
    unchanged.

    Args:
        nodes: The nodes of a file description.

    Returns:
        The grouped nodes, sorted by path.
    """
    root = _Tree("")
    seen: set[str] = set()
    for node in nodes:
        parts = _path_parts(node["path"])
        if node["path"] in seen:
            raise ValueError(f"grouping found node path {node['path']!r} twice")
        seen.add(node["path"])
        tree = root
        for part in parts:
            tree = tree.children.setdefault(part, _Tree(part))
        tree.record = {k: v for k, v in node.items() if k != "path"}
        tree.record = json.loads(json.dumps(tree.record))
    _group_children(root)
    out: list[dict] = []
    _emit(root, "/", out)
    return sorted(out, key=lambda node: node["path"])


def _described(path: Path, grouped: bool = True) -> dict:
    described = describe_file(path)
    nodes = group_repeats(described["nodes"]) if grouped else described["nodes"]
    return {
        "kind": described["kind"],
        "nodes": nodes,
        "structure": structure_signature(nodes),
    }


def _check_directory(source: Source, source_dir: Path) -> None:
    """Refuse a source directory holding anything the manifest does not list.

    Args:
        source: The manifest source.
        source_dir: The directory holding its downloaded files.
    """
    listed = {entry.name for entry in source.files}
    with os.scandir(source_dir) as entries:
        found = sorted(entries, key=lambda entry: entry.name)
    for entry in found:
        if entry.name not in listed:
            raise ValueError(
                f"source {source.id!r}: {entry.name!r} is in the source directory "
                "but the manifest does not list it"
            )
        if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
            raise ValueError(
                f"source {source.id!r}: {entry.name!r} is not a regular file"
            )


def build_inventory(
    source: Source, source_dir: Path | str, scratch: Path | str, grouped: bool = True
) -> dict:
    """Build the inventory of one source from its downloaded files.

    Every file is verified against the manifest before any is described. Archives are extracted
    into new directories under ``scratch``, never beside the data.

    Args:
        source: The manifest source.
        source_dir: The directory holding its downloaded files (for a git source, its clone).
        scratch: A directory for extracted archives, outside the data.
        grouped: Whether repeated siblings are grouped (``group_repeats``); the committed
            inventories are grouped, the full ones written beside the data are not.

    Raises:
        FileNotFoundError: Naming the path, when a listed file is missing.
        ValueError: When a file does not match the manifest, or the directory of a dataset or
            paper source holds an entry the manifest does not list.
    """
    source_dir = Path(source_dir)
    inventory = {"schema": SCHEMA, "tool": TOOL, "source_id": source.id, "files": []}
    if source.kind == "git":
        return inventory
    if not source_dir.is_dir():
        raise FileNotFoundError(
            f"{source_dir} is missing: the directory of source {source.id!r}"
        )
    _check_directory(source, source_dir)
    verified = [
        (entry, verify_file(source, entry.name, source_dir))
        for entry in sorted(source.files, key=lambda entry: entry.name)
    ]
    for entry, path in verified:
        record = {"name": entry.name, "bytes": entry.bytes, "sha256": entry.sha256}
        if source.kind == "paper":
            record["kind"] = identify(path)
        elif identify(path) == "zip":
            record["kind"] = "zip"
            try:
                record["members"] = _members(path, Path(scratch), grouped)
            except UnsafeArchive as error:
                raise ValueError(f"file {entry.name!r}: {error}") from error
        else:
            record.update(_described(path, grouped))
        inventory["files"].append(record)
    return inventory


def _members(archive: Path, scratch: Path, grouped: bool) -> list[dict]:
    scratch.mkdir(parents=True, exist_ok=True)
    extracted = Path(tempfile.mkdtemp(prefix="extract-", dir=scratch))
    try:
        members = []
        for path in safe_extract(archive, extracted):
            members.append(
                {
                    "path": path.relative_to(extracted).as_posix(),
                    **_described(path, grouped),
                }
            )
        return sorted(members, key=lambda member: member["path"])
    finally:
        shutil.rmtree(extracted, ignore_errors=True)


def _commit(text: str, clone: Path | str) -> str:
    if _COMMIT.fullmatch(text) is None:
        raise ValueError(
            f"HEAD of the clone at {clone} does not resolve to a 40-character commit"
        )
    return text


def read_git_head(clone: Path | str) -> str:
    """Return the commit a clone's ``HEAD`` names, read from its files without running git.

    Args:
        clone: The clone's work tree.

    Raises:
        ValueError: When the directory is not a clone whose ``HEAD`` can be read.
    """
    git_dir = Path(clone) / ".git"
    if git_dir.is_file():
        # A linked work tree or a separate git directory: its refs live elsewhere.
        raise ValueError(
            f"the .git of the clone at {clone} is a file; an ordinary clone is needed"
        )
    if not git_dir.is_dir():
        raise ValueError(f"no clone at {clone}")
    try:
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    except OSError as error:
        raise ValueError(f"cannot read HEAD of the clone at {clone}") from error
    if not head.startswith("ref:"):
        return _commit(head, clone)
    ref = head[4:].strip()
    # A ref is followed only under refs/ of this clone, never out of it.
    if not ref.startswith("refs/") or ".." in ref.split("/") or "\\" in ref:
        raise ValueError(f"HEAD of the clone at {clone} names no ref under refs/")
    ref_path = git_dir / ref
    if ref_path.is_file():
        return _commit(ref_path.read_text(encoding="utf-8").strip(), clone)
    packed = git_dir / "packed-refs"
    if packed.is_file():
        for line in packed.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == ref:
                return _commit(parts[0], clone)
    raise ValueError(f"cannot resolve {ref} of the clone at {clone}")


def check_git_head(source: Source, source_dir: Path | str) -> list[str]:
    """Report a clone whose ``HEAD`` is not the manifest's commit.

    Args:
        source: A git source of the manifest.
        source_dir: The directory holding its clone.

    Returns:
        Nothing when the clone is at the manifest's commit, else one line naming the source.
    """
    try:
        head = read_git_head(source_dir)
    except ValueError as error:
        return [f"source {source.id!r}: {error}"]
    if head != source.commit:
        return [
            f"source {source.id!r}: clone HEAD is {head}, the manifest says {source.commit}"
        ]
    return []


def dumps(inventory: Mapping) -> str:
    """Return the canonical text of an inventory.

    Sorted keys, one-space indent, non-ASCII characters kept, LF line endings and one trailing
    newline.

    Args:
        inventory: The inventory.
    """
    return json.dumps(inventory, sort_keys=True, indent=1, ensure_ascii=False) + "\n"


def write_inventory(inventory: Mapping, directory: Path | str | None = None) -> Path:
    """Write an inventory as ``<source_id>.json``, as UTF-8 bytes with no newline translation.

    Args:
        inventory: The inventory.
        directory: Where to write it; the committed inventory directory when omitted.

    Returns:
        The path written.
    """
    directory = INVENTORY_DIR if directory is None else Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{paths.check_source_id(inventory['source_id'])}.json"
    path.write_bytes(dumps(inventory).encode("utf-8"))
    return path


def write_inventories(
    inventories: Iterable[Mapping], directory: Path | str | None = None
) -> list[Path]:
    """Write several inventories, every one of them or none.

    Each is written beside its place under a temporary name, and the files are renamed into
    place only when all were written; a failed write removes the temporary files. A rename
    that fails part-way leaves the earlier files renamed.

    Args:
        inventories: The inventories.
        directory: Where to write them; the committed inventory directory when omitted.

    Returns:
        The paths written, in the order given.
    """
    directory = INVENTORY_DIR if directory is None else Path(directory)
    encoded = [
        (
            directory / f"{paths.check_source_id(inventory['source_id'])}.json",
            dumps(inventory).encode("utf-8"),
        )
        for inventory in inventories
    ]
    names = [path.stem for path, _ in encoded]
    for name in names:
        if names.count(name) > 1:
            raise ValueError(f"source {name!r} is given twice")
    directory.mkdir(parents=True, exist_ok=True)
    temporary: list[Path] = []
    try:
        for path, data in encoded:
            temporary.append(path.with_name(path.name + ".tmp"))
            temporary[-1].write_bytes(data)
        for (path, _), written in zip(encoded, temporary, strict=True):
            os.replace(written, path)
    finally:
        for written in temporary:
            written.unlink(missing_ok=True)
    return [path for path, _ in encoded]


def load_inventory(source_id: str, directory: Path | str | None = None) -> dict:
    """Read the committed inventory of one source.

    Args:
        source_id: The source's id.
        directory: Where the inventories are; the committed inventory directory when omitted.

    Raises:
        FileNotFoundError: Naming the path, when there is no such inventory.
    """
    directory = INVENTORY_DIR if directory is None else Path(directory)
    path = directory / f"{paths.check_source_id(source_id)}.json"
    try:
        text = path.read_bytes().decode("utf-8")
    except FileNotFoundError as error:
        raise FileNotFoundError(
            f"{path} not found: the committed fly records live under examples/fly_data/ "
            "in a source checkout"
        ) from error
    return parse_strict_json(text, str(path))


def inventory_texts(directory: Path | str | None = None) -> dict[str, str]:
    """Return the text of every committed inventory by file stem; none when there is none yet.

    Args:
        directory: Where the inventories are; the committed inventory directory when omitted.

    Raises:
        FileNotFoundError: When the records directory that would hold ``directory`` is absent.
    """
    directory = INVENTORY_DIR if directory is None else Path(directory)
    if not directory.is_dir():
        paths.require_records_dir(directory.parent)
        return {}
    return {
        path.stem: path.read_bytes().decode("utf-8")
        for path in sorted(directory.glob("*.json"))
    }


def load_inventories(directory: Path | str | None = None) -> dict[str, dict]:
    """Return every committed inventory by source id; none when there is none yet.

    Args:
        directory: Where the inventories are; the committed inventory directory when omitted.

    Raises:
        FileNotFoundError: When the records directory that would hold ``directory`` is absent.
    """
    return {
        stem: parse_strict_json(text, f"inventory {stem}")
        for stem, text in inventory_texts(directory).items()
    }


def file_entry(inventory: Mapping, file: str) -> Mapping | None:
    """Return the entry of one file of an inventory, or ``None``.

    Args:
        inventory: The inventory.
        file: The file's name.
    """
    for entry in inventory.get("files", []):
        if entry.get("name") == file:
            return entry
    return None


def member_entry(entry: Mapping, member: str) -> Mapping | None:
    """Return one member of an archive's entry, or ``None``.

    Args:
        entry: The archive's file entry.
        member: The member's POSIX path relative to the archive root.
    """
    for candidate in entry.get("members", []):
        if candidate.get("path") == member:
            return candidate
    return None


def has_field(
    inventory: Mapping, file: str, path: str, member: str | None = None
) -> bool:
    """Say whether a node with this path exists in a file or, for an archive, in a member.

    A path in an archive needs ``member``; a ``member`` given for a file that is not an archive
    gives false.

    Args:
        inventory: The inventory.
        file: The file's name.
        path: The node path.
        member: The member's path, for a file that is an archive.
    """
    entry = file_entry(inventory, file)
    if entry is None:
        return False
    if "members" in entry:
        if member is None:
            return False
        entry = member_entry(entry, member)
        if entry is None:
            return False
    elif member is not None:
        return False
    return any(node.get("path") == path for node in entry.get("nodes", []))


# ----------------------------------------------------------------------------------------------
# Consistency checks, which need no data
# ----------------------------------------------------------------------------------------------


def _is_count(value: object) -> bool:
    return type(value) is int and value >= 0


def _is_number_text(value: object) -> bool:
    if not isinstance(value, str):
        return False
    if _INTEGER.fullmatch(value):
        return True
    try:
        number = float(value)
    except ValueError:
        return False
    # A statistic is finite, and a zero is written without a sign.
    if not math.isfinite(number) or value == "-0":
        return False
    return format(number, ".17g") == value


def _is_digits(value: object) -> bool:
    return isinstance(value, str) and _DIGIT_RUN.fullmatch(value) is not None


def _is_slot(slot: object) -> bool:
    if isinstance(slot, list):
        return 0 < len(slot) <= MAX_SLOT_VALUES and all(map(_is_digits, slot))
    return (
        isinstance(slot, dict)
        and set(slot) == {"distinct", "min", "max"}
        and type(slot["distinct"]) is int
        and slot["distinct"] > MAX_SLOT_VALUES
        and _is_digits(slot["min"])
        and _is_digits(slot["max"])
    )


def _grouped_problems(node: Mapping, label: str) -> list[str]:
    """Report a malformed ``repeat``, or ``shape_min`` and ``shape_max`` that do not go together.

    Args:
        node: A node of a file description.
        label: What the node is, for the messages.
    """
    problems = []
    if "repeat" in node:
        repeat = node["repeat"]
        if not (
            isinstance(repeat, dict)
            and set(repeat) == {"count", "first", "last", "slots"}
            and type(repeat["count"]) is int
            and repeat["count"] >= GROUP_MIN
            and isinstance(repeat["first"], str)
            and isinstance(repeat["last"], str)
            and repeat["first"] <= repeat["last"]
            and isinstance(repeat["slots"], list)
            and len(repeat["slots"]) > 0
            and all(map(_is_slot, repeat["slots"]))
        ):
            problems.append(f"{label}: repeat is malformed")
    if "shape_min" in node or "shape_max" in node:
        low, high = node.get("shape_min"), node.get("shape_max")
        if not (
            "shape" not in node
            and isinstance(low, list)
            and isinstance(high, list)
            and len(low) == len(high)
            and all(map(_is_count, low + high))
            and all(a <= b for a, b in zip(low, high, strict=True))
        ):
            problems.append(
                f"{label}: shape_min and shape_max must go together, without shape, "
                "as lists of non-negative integers of one length, each minimum at most "
                "its maximum"
            )
    return problems


def node_problems(nodes: object, where: str) -> list[str]:
    """Report every malformed node of a file description.

    Args:
        nodes: The node list.
        where: What the nodes belong to, for the messages.
    """
    if not isinstance(nodes, list):
        return [f"{where}: nodes is not a list"]
    problems = []
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("path"), str):
            problems.append(f"{where}: a node has no path")
            continue
        label = f"{where} node {node['path']}"
        if node.get("node") not in NODE_TYPES:
            problems.append(f"{label}: unknown node type {node.get('node')!r}")
        shape = node.get("shape")
        if shape is not None and not (
            isinstance(shape, list) and all(map(_is_count, shape))
        ):
            problems.append(
                f"{label}: shape {shape!r} is not a list of non-negative integers"
            )
        problems += _grouped_problems(node, label)
        if "stats" in node:
            stats = node["stats"]
            if not isinstance(stats, dict) or set(stats) != {
                "min",
                "max",
                "nan",
                "inf",
            }:
                problems.append(f"{label}: stats has the wrong keys")
            else:
                for key in ("min", "max"):
                    if stats[key] != "none" and not _is_number_text(stats[key]):
                        problems.append(
                            f"{label}: {key} {stats[key]!r} is not a formatted number"
                        )
                for key in ("nan", "inf"):
                    if not _is_count(stats[key]):
                        problems.append(
                            f"{label}: {key} count {stats[key]!r} is not an integer"
                        )
        for key in ("step_min", "step_max"):
            if key in node and not _is_number_text(node[key]):
                problems.append(
                    f"{label}: {key} {node[key]!r} is not a formatted number"
                )
        for key in ("elements", "bytes"):
            if key in node and not _is_count(node[key]):
                problems.append(
                    f"{label}: {key} {node[key]!r} is not a non-negative integer"
                )
        for key in ("dtype", "link"):
            if key in node and not isinstance(node[key], str):
                problems.append(f"{label}: {key} {node[key]!r} is not text")
        attrs = node.get("attrs", {})
        if not isinstance(attrs, dict) or not all(
            isinstance(value, str) for value in attrs.values()
        ):
            problems.append(f"{label}: attrs is not an object of text values")
    node_paths = [
        node["path"]
        for node in nodes
        if isinstance(node, dict) and isinstance(node.get("path"), str)
    ]
    if node_paths != sorted(node_paths):
        problems.append(f"{where}: nodes are not sorted by path")
    for path in sorted({p for p in node_paths if node_paths.count(p) > 1}):
        problems.append(f"{where}: path {path!r} is described twice")
    return problems


def _described_problems(entry: Mapping, where: str, keys: set[str]) -> list[str]:
    if set(entry) != keys | _DESCRIBED_KEYS:
        return [f"{where}: wrong keys, it carries {', '.join(sorted(entry))}"]
    if entry["kind"] not in FILE_KINDS:
        return [f"{where}: unknown kind {entry['kind']!r}"]
    problems = node_problems(entry.get("nodes"), where)
    if not problems and entry.get("structure") != structure_signature(entry["nodes"]):
        problems.append(f"{where}: the structure signature is stale")
    return problems


def _member_problems(entry: Mapping, label: str) -> list[str]:
    """Report every problem of an archive file's members.

    Args:
        entry: The archive's file entry.
        label: What the entry is, for the messages.
    """
    if set(entry) != _FILE_KEYS | {"members"} or entry["kind"] != "zip":
        return [f"{label}: wrong keys or kind for an archive"]
    members = entry["members"]
    if not isinstance(members, list):
        return [f"{label}: members is not a list"]
    if any(
        not isinstance(m, dict) or not isinstance(m.get("path"), str) for m in members
    ):
        return [f"{label}: a member is not an object with a path"]
    problems = []
    member_paths = [member["path"] for member in members]
    if member_paths != sorted(member_paths):
        problems.append(f"{label}: members are not sorted by path")
    for member in members:
        problems += _described_problems(
            member, f"{label} member {member['path']}", {"path"}
        )
    return problems


def inventory_problems(
    stem: str, text: str, manifest: Mapping[str, Source]
) -> list[str]:
    """Report every inconsistency of one committed inventory, without the data.

    Args:
        stem: The inventory's file name without ``.json``.
        text: The inventory file's text, with its line endings as committed.
        manifest: The sources manifest.
    """
    where = f"inventory {stem}"
    try:
        inventory = parse_strict_json(text, where)
    except ValueError as error:
        return [str(error)]
    if not isinstance(inventory, dict):
        return [f"{where}: not an object"]
    problems = []
    if text != dumps(inventory):
        problems.append(
            f"{where}: the file is not canonical (it differs from dumps of itself)"
        )
    if set(inventory) != {"schema", "tool", "source_id", "files"}:
        return [*problems, f"{where}: wrong top-level keys"]
    if type(inventory["schema"]) is not int or (
        inventory["schema"] != SCHEMA or inventory["tool"] != TOOL
    ):
        problems.append(f"{where}: schema or tool is not the current one")
    if inventory["source_id"] != stem:
        problems.append(
            f"{where}: source_id {inventory['source_id']!r} is not the file's name"
        )
    source = manifest.get(stem)
    files = inventory["files"]
    if not isinstance(files, list):
        return [*problems, f"{where}: files is not a list"]
    if source is None:
        return problems
    for entry in files:
        if not isinstance(entry, dict):
            problems.append(f"{where}: a file entry is not an object")
        elif type(entry.get("bytes")) is not int:
            problems.append(
                f"{where} file {entry.get('name')}: bytes is not an integer"
            )
    identities = [
        (entry.get("name"), entry.get("bytes"), entry.get("sha256"))
        for entry in files
        if isinstance(entry, dict)
    ]
    expected = sorted((entry.name, entry.bytes, entry.sha256) for entry in source.files)
    if source.kind == "git":
        expected = []
    if identities != expected or len(identities) != len(files):
        # Only an identity of a name, a size and a digest can be told apart by name.
        formed = {
            i
            for i in identities
            if isinstance(i[0], str) and type(i[1]) is int and isinstance(i[2], str)
        }
        named = sorted({i[0] for i in formed ^ set(expected)}) or [
            "(order)" if len(formed) == len(files) else "(malformed)"
        ]
        problems.append(
            f"{where}: files differ from the manifest's names, sizes or SHA-256: {', '.join(named)}"
        )
    for entry in files:
        if not isinstance(entry, dict):
            continue
        label = f"{where} file {entry.get('name')}"
        if source.kind == "paper":
            if set(entry) != _PAPER_FILE_KEYS:
                problems.append(
                    f"{label}: a paper file carries name, bytes, sha256 and kind only"
                )
            elif entry["kind"] not in FILE_KINDS:
                problems.append(f"{label}: unknown kind {entry['kind']!r}")
        elif "members" in entry:
            problems += _member_problems(entry, label)
        else:
            problems += _described_problems(entry, label, _FILE_KEYS - {"kind"})
    return problems


def consistency_problems(
    texts: Mapping[str, str], manifest: sources.Manifest, expected_ids: Iterable[str]
) -> list[str]:
    """Report every inconsistency between the committed inventories and the manifest.

    Args:
        texts: The text of each committed inventory by file stem.
        manifest: The sources manifest.
        expected_ids: Every source id the change expects, obtained or not.
    """
    problems = []
    for stem in sorted(set(texts) - set(manifest)):
        problems.append(f"inventory {stem}: extra, no manifest source has this id")
    for source_id in sorted(set(manifest) - set(texts)):
        problems.append(f"source {source_id}: missing its inventory")
    accounted = set(manifest) | set(manifest.not_obtained)
    expected = set(expected_ids)
    for source_id in sorted(expected - accounted):
        problems.append(
            f"expected source {source_id}: neither a manifest source nor in not_obtained"
        )
    for source_id in sorted(accounted - expected):
        problems.append(f"source {source_id}: in the manifest but not expected")
    for stem in sorted(texts):
        problems += inventory_problems(stem, texts[stem], manifest)
    return problems


def rebuild_problems(
    texts: Mapping[str, str],
    manifest: Mapping[str, Source],
    data_root: Path | str,
    scratch: Path | str,
) -> tuple[list[str], int]:
    """Rebuild every committed inventory from the downloaded files and compare the text.

    Args:
        texts: The text of each committed inventory by source id.
        manifest: The sources manifest.
        data_root: The directory holding one subdirectory per source id.
        scratch: A directory for extracted archives.

    Returns:
        The problems, and the number of inventories rebuilt.
    """
    problems = []
    rebuilt = 0
    for source_id in sorted(texts):
        source = manifest.get(source_id)
        if source is None:
            problems.append(f"inventory {source_id}: no manifest source has this id")
            continue
        source_dir = Path(data_root) / source_id
        if not source_dir.is_dir():
            problems.append(
                f"source {source_id}: its directory {source_dir} is missing"
            )
            continue
        try:
            text = dumps(build_inventory(source, source_dir, scratch))
        except (OSError, ValueError) as error:
            problems.append(f"source {source_id}: {error}")
            continue
        rebuilt += 1
        if text != texts[source_id]:
            problems.append(
                f"source {source_id}: the rebuilt inventory differs from the committed"
            )
    return problems, rebuilt


# ----------------------------------------------------------------------------------------------
# The tracked-files check
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TrackedFile:
    """One tracked file: its repository path in POSIX form, its size, and how to read it."""

    path: str
    size: int
    read: Callable[[], bytes]


def tracked_from_bytes(files: Mapping[str, bytes]) -> list[TrackedFile]:
    """Return a tracked-file list for explicit contents.

    Args:
        files: The bytes of each file by repository path.
    """
    return [
        TrackedFile(path, len(data), lambda data=data: data)
        for path, data in sorted(files.items())
    ]


def tracked_from_git(repo_root: Path | str) -> list[TrackedFile]:
    """Return the files ``git ls-files`` lists in a repository, read lazily from the work tree.

    Args:
        repo_root: The repository's root.
    """
    repo_root = Path(repo_root)
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=repo_root, capture_output=True, check=True
    ).stdout.decode("utf-8")
    tracked = []
    for name in sorted(filter(None, listed.split("\0"))):
        path = repo_root / name
        if not path.is_file():
            continue  # deleted in the work tree, or a submodule
        tracked.append(TrackedFile(name, path.stat().st_size, path.read_bytes))
    return tracked


def _strings(value: object) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def tracked_problems(
    tracked: Iterable[TrackedFile],
    manifest: Mapping[str, Source],
    data_root_value: str = "",
) -> list[str]:
    """Report anything downloaded, oversized or machine-local among the tracked files.

    Args:
        tracked: The tracked files.
        manifest: The sources manifest, whose files must not be committed anywhere.
        data_root_value: The value of ``FLY_DATA_ROOT`` when it is set, else empty.
    """
    by_size: dict[int, list[tuple[str, str, str]]] = {}
    for source in manifest.values():
        for entry in source.files:
            by_size.setdefault(entry.bytes, []).append(
                (entry.sha256, source.id, entry.name)
            )
    problems = []
    for item in tracked:
        in_fly = item.path.startswith(FLY_TRACKED_PREFIXES)
        if in_fly and not item.path.endswith(FLY_TRACKED_SUFFIXES):
            problems.append(
                f"{item.path}: only .json and .md files are tracked under the fly paths"
            )
        if in_fly and item.size > MAX_TRACKED_BYTES:
            problems.append(
                f"{item.path}: {item.size} bytes is over the cap of {MAX_TRACKED_BYTES}"
            )
        if item.size in by_size:
            digest = hashlib.sha256(item.read()).hexdigest()
            for sha256, source_id, name in by_size[item.size]:
                if digest == sha256:
                    problems.append(
                        f"{item.path}: a tracked copy of the downloaded file {source_id}/{name}"
                    )
        if item.path.startswith("examples/fly_data/") and item.path.endswith(".json"):
            problems += _local_path_problems(item, data_root_value)
    return problems


def _local_path_problems(item: TrackedFile, data_root_value: str) -> list[str]:
    try:
        document = json.loads(item.read().decode("utf-8"))
    except ValueError:
        return [f"{item.path}: not JSON"]
    problems = []
    for text in _strings(document):
        if _DRIVE_PATH.search(text) or any(
            marker in text for marker in LOCAL_PATH_MARKERS
        ):
            problems.append(f"{item.path}: a string holds a local path: {text[:60]!r}")
        elif data_root_value and data_root_value in text:
            problems.append(
                f"{item.path}: a string holds the value of {paths.DATA_ROOT_ENV}"
            )
    return problems


# ----------------------------------------------------------------------------------------------
# Command line
# ----------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """Write the inventory of the named sources, or of every source with ``--all``.

    Reads the data under ``FLY_DATA_ROOT`` and extracts archives into a temporary directory.
    With ``--ungrouped``, writes inventories that list every node, without grouping, under
    ``UNGROUPED_DIR_NAME`` in the data root instead of the committed inventory directory.

    Args:
        argv: The command-line arguments; ``sys.argv[1:]`` when omitted.

    Returns:
        0 when every inventory was written, 1 otherwise, with the problem named on stderr.
    """
    parser = argparse.ArgumentParser(
        prog="python -m mosquito_cfd.fly.inventory",
        description=main.__doc__.splitlines()[0],
    )
    parser.add_argument("source_ids", nargs="*", metavar="source_id")
    parser.add_argument(
        "--all", action="store_true", help="every source of the manifest"
    )
    parser.add_argument(
        "--ungrouped",
        action="store_true",
        help=f"list every node, without grouping, in {UNGROUPED_DIR_NAME}/ under the data root",
    )
    args = parser.parse_args(argv)
    if args.all == bool(args.source_ids):
        parser.error("give source ids, or --all")
    try:
        root = paths.data_root()
        if root is None:
            raise RuntimeError(
                f"{paths.DATA_ROOT_ENV} is not set: it names where the data lives"
            )
        manifest = sources.load_sources()
        chosen = list(manifest) if args.all else list(dict.fromkeys(args.source_ids))
        for source_id in chosen:
            if source_id not in manifest:
                raise KeyError(f"source id {source_id!r} is not in the manifest")
        for source_id in chosen:
            if not (root / source_id).is_dir():
                raise FileNotFoundError(
                    f"source directory {root / source_id} is missing"
                )
        with tempfile.TemporaryDirectory(prefix="fly-inventory-") as scratch:
            built = []
            for source_id in chosen:
                try:
                    if args.ungrouped:
                        inventory = build_inventory(
                            manifest[source_id],
                            root / source_id,
                            scratch,
                            grouped=False,
                        )
                    else:
                        inventory = build_inventory(
                            manifest[source_id], root / source_id, scratch
                        )
                    # Every inventory must be writable before any is written.
                    dumps(inventory).encode("utf-8")
                except (OSError, ValueError) as error:
                    raise ValueError(f"source {source_id!r}: {error}") from error
                built.append(inventory)
        written = write_inventories(
            built, root / UNGROUPED_DIR_NAME if args.ungrouped else None
        )
    except (RuntimeError, KeyError, OSError, ValueError) as error:
        message = error.args[0] if isinstance(error, KeyError) and error.args else error
        print(f"error: {message}", file=sys.stderr)
        return 1
    for path in written:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
