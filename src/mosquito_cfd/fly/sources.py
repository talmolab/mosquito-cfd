"""The fly data sources manifest and the verification of downloaded files against it.

The committed manifest ``examples/fly_data/sources.json`` records, for every source, its
identity, its licence as the landing page states it, and the size and SHA-256 of each file.
Every downloaded file is checked against it before anything reads the file.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from mosquito_cfd.fly.identify import fold_name, name_problem
from mosquito_cfd.fly.paths import REPO_DATA_DIR, check_source_id

MANIFEST_PATH = REPO_DATA_DIR / "sources.json"
SCHEMA = 1
CHUNK_BYTES = 1024 * 1024

KINDS = ("dataset", "paper", "git")
LICENCE_NONE = "none stated"

_SOURCE_KEYS = (
    "id",
    "kind",
    "citation",
    "doi",
    "licence",
    "landing_url",
    "retrieved",
    "files",
    "commit",
    "note",
)
_FILE_KEYS = ("name", "bytes", "sha256", "publisher_checksum", "checksum_note", "url")
_NOT_OBTAINED_KEYS = ("id", "reason")
_TOP_KEYS = ("schema", "sources", "not_obtained")

_SHA256 = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SPDX = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+-]*")
_PUBLISHER = re.compile(r"md5:[0-9a-f]{32}|sha1:[0-9a-f]{40}|sha256:[0-9a-f]{64}")
PUBLISHER_ALGORITHMS = ("md5", "sha1", "sha256")


@dataclass(frozen=True)
class SourceFile:
    """One downloaded file of a source, as the manifest records it."""

    name: str
    bytes: int
    sha256: str
    publisher_checksum: str
    checksum_note: str
    url: str


@dataclass(frozen=True)
class Source:
    """One source of fly data: a dataset deposit, a paper or a git repository."""

    id: str
    kind: str
    citation: str
    doi: str
    licence: str
    landing_url: str
    retrieved: str
    files: tuple[SourceFile, ...]
    commit: str
    note: str

    def file(self, name: str) -> SourceFile:
        """Return the file called ``name``.

        Args:
            name: A file name the manifest lists for this source.

        Raises:
            KeyError: When the manifest lists no such file for this source.
        """
        for entry in self.files:
            if entry.name == name:
                return entry
        raise KeyError(f"source {self.id!r} lists no file named {name!r}")


class Manifest(Mapping):
    """The sources of the manifest by id, with the sources that could not be obtained.

    Attributes:
        not_obtained: Maps the id of each expected source that could not be downloaded to the
            reason.
    """

    def __init__(
        self, sources: dict[str, Source], not_obtained: dict[str, str]
    ) -> None:
        """Hold the given sources and not-obtained records.

        Args:
            sources: The sources by id.
            not_obtained: The reason by id for each source that could not be downloaded.
        """
        self._sources = dict(sources)
        self.not_obtained = dict(not_obtained)

    def __getitem__(self, source_id: str) -> Source:
        """Return the source with this id."""
        return self._sources[source_id]

    def __iter__(self) -> Iterator[str]:
        """Iterate over the source ids, in manifest order."""
        return iter(self._sources)

    def __len__(self) -> int:
        """Return the number of sources."""
        return len(self._sources)


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    seen: dict = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"duplicate key {key!r}")
        seen[key] = value
    return seen


def _reject_constant(text: str) -> float:
    raise ValueError(f"non-finite number {text}")


def parse_strict_json(text: str, where: str) -> object:
    """Parse JSON, refusing duplicate keys and non-finite numbers.

    ``mosquito_cfd._json_loader`` refuses neither, so the fly records use this parser.

    Args:
        text: The JSON text.
        where: What is being parsed, for the error message.

    Raises:
        ValueError: When the text is not JSON, repeats a key, or holds ``NaN`` or ``Infinity``.
    """
    try:
        return json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as error:
        raise ValueError(f"{where} is not JSON: {error}") from error
    except ValueError as error:
        raise ValueError(f"{where}: {error}") from error


def _keys(record: object, expected: tuple[str, ...], where: str) -> dict:
    if not isinstance(record, dict):
        raise ValueError(f"{where} must be an object")
    for key in record:
        if key not in expected:
            raise ValueError(f"{where}: unknown key {key!r}")
    for key in expected:
        if key not in record:
            raise ValueError(f"{where}: missing key {key!r}")
    return record


def _text(record: dict, key: str, where: str, *, empty_ok: bool = False) -> str:
    value = record[key]
    if not isinstance(value, str):
        raise ValueError(f"{where}: field {key!r} must be text")
    if not empty_ok and value.strip() == "":
        raise ValueError(f"{where}: field {key!r} must not be empty")
    return value


def _checked_id(value: object, where: str) -> str:
    """Return a source id that ``paths.check_source_id`` accepts.

    Args:
        value: The ``id`` field of a record.
        where: What the record is, for the message.

    Raises:
        ValueError: Naming the field, when the id is not a plain name on every platform.
    """
    try:
        return check_source_id(value)
    except ValueError as error:
        raise ValueError(f"{where}: field 'id': {error}") from error


def _parse_file(record: object, where: str) -> SourceFile:
    record = _keys(record, _FILE_KEYS, where)
    name = _text(record, "name", where)
    # One path component that is safe as an archive member name is a plain file name on
    # every platform.
    if "/" in name or name_problem(name) is not None:
        raise ValueError(
            f"{where}: field 'name' must be a plain file name, got {name!r}"
        )
    where = f"{where} {name!r}"
    size = record["bytes"]
    if type(size) is not int or size < 0:
        raise ValueError(
            f"{where}: field 'bytes' must be a non-negative integer, got {size!r}"
        )
    sha256 = _text(record, "sha256", where)
    if _SHA256.fullmatch(sha256) is None:
        raise ValueError(
            f"{where}: field 'sha256' must be 64 lowercase hexadecimal characters"
        )
    publisher = _text(record, "publisher_checksum", where, empty_ok=True)
    if publisher != "" and _PUBLISHER.fullmatch(publisher) is None:
        raise ValueError(
            f"{where}: field 'publisher_checksum' must be md5:<32 hex>, sha1:<40 hex>, "
            f"sha256:<64 hex> or empty, got {publisher!r}"
        )
    checksum_note = _text(record, "checksum_note", where, empty_ok=True)
    if publisher == "" and checksum_note.strip() == "":
        raise ValueError(
            f"{where}: field 'checksum_note' is required when 'publisher_checksum' is empty"
        )
    url = _text(record, "url", where)
    if not url.startswith(("http://", "https://")):
        raise ValueError(
            f"{where}: field 'url' must be an http or https URL, got {url!r}"
        )
    return SourceFile(
        name=name,
        bytes=size,
        sha256=sha256,
        publisher_checksum=publisher,
        checksum_note=checksum_note,
        url=url,
    )


def _parse_source(record: object, index: int) -> Source:
    where = f"'sources' entry {index}"
    record = _keys(record, _SOURCE_KEYS, where)
    source_id = _checked_id(record["id"], where)
    where = f"source {source_id!r}"
    kind = record["kind"]
    if kind not in KINDS:
        raise ValueError(f"{where}: field 'kind' must be one of {KINDS}, got {kind!r}")
    citation = _text(record, "citation", where)
    doi = _text(record, "doi", where, empty_ok=True)
    if doi.strip() == "" and kind != "git":
        raise ValueError(f"{where}: field 'doi' may be empty only for 'kind' git")
    licence = _text(record, "licence", where)
    if licence != LICENCE_NONE and _SPDX.fullmatch(licence) is None:
        raise ValueError(
            f"{where}: field 'licence' must be an SPDX id or {LICENCE_NONE!r}, got {licence!r}"
        )
    landing_url = _text(record, "landing_url", where)
    retrieved = _text(record, "retrieved", where)
    if _DATE.fullmatch(retrieved) is None:
        raise ValueError(
            f"{where}: field 'retrieved' must be YYYY-MM-DD, got {retrieved!r}"
        )
    try:
        datetime.date.fromisoformat(retrieved)
    except ValueError as error:
        raise ValueError(
            f"{where}: field 'retrieved' is not a date: {retrieved!r}"
        ) from error
    raw_files = record["files"]
    if not isinstance(raw_files, list):
        raise ValueError(f"{where}: field 'files' must be a list")
    if kind == "git" and raw_files:
        raise ValueError(f"{where}: field 'files' must be empty for 'kind' git")
    if kind != "git" and not raw_files:
        raise ValueError(
            f"{where}: field 'files' must list at least one file for 'kind' {kind}"
        )
    files = []
    names: set[str] = set()
    for position, raw in enumerate(raw_files):
        entry = _parse_file(raw, f"{where} file {position}")
        # Names that differ only by case or Unicode form collide on some disks.
        if fold_name(entry.name) in names:
            raise ValueError(f"{where}: duplicate file 'name' {entry.name!r}")
        names.add(fold_name(entry.name))
        files.append(entry)
    commit = _text(record, "commit", where, empty_ok=True)
    if kind == "git" and _COMMIT.fullmatch(commit) is None:
        raise ValueError(
            f"{where}: field 'commit' must be 40 lowercase hexadecimal characters for 'kind' git"
        )
    if kind != "git" and commit != "":
        raise ValueError(f"{where}: field 'commit' must be empty for 'kind' {kind}")
    note = _text(record, "note", where, empty_ok=True)
    return Source(
        id=source_id,
        kind=kind,
        citation=citation,
        doi=doi,
        licence=licence,
        landing_url=landing_url,
        retrieved=retrieved,
        files=tuple(files),
        commit=commit,
        note=note,
    )


def parse_sources(text: str, where: str = "the sources manifest") -> Manifest:
    """Parse and check the text of a sources manifest.

    Args:
        text: The manifest's JSON text.
        where: What is being parsed, for error messages.

    Raises:
        ValueError: Naming the problem, for any breach of the manifest's rules.
    """
    document = parse_strict_json(text, where)
    if not isinstance(document, dict):
        raise ValueError(f"{where}: the top level must be an object")
    document = _keys(document, _TOP_KEYS, where)
    schema = document["schema"]
    if type(schema) is not int or schema != SCHEMA:
        raise ValueError(f"{where}: field 'schema' must be {SCHEMA}, got {schema!r}")
    if not isinstance(document["sources"], list):
        raise ValueError(f"{where}: field 'sources' must be a list")
    if not isinstance(document["not_obtained"], list):
        raise ValueError(f"{where}: field 'not_obtained' must be a list")
    sources: dict[str, Source] = {}
    for index, raw in enumerate(document["sources"]):
        source = _parse_source(raw, index)
        if source.id in sources:
            raise ValueError(f"{where}: duplicate source 'id' {source.id!r}")
        sources[source.id] = source
    not_obtained: dict[str, str] = {}
    for index, raw in enumerate(document["not_obtained"]):
        entry_where = f"'not_obtained' entry {index}"
        record = _keys(raw, _NOT_OBTAINED_KEYS, entry_where)
        entry_id = _checked_id(record["id"], entry_where)
        reason = _text(record, "reason", f"'not_obtained' {entry_id!r}")
        if entry_id in not_obtained:
            raise ValueError(f"{where}: duplicate 'not_obtained' id {entry_id!r}")
        if entry_id in sources:
            raise ValueError(
                f"{where}: 'not_obtained' 'id' {entry_id!r} is also a source id"
            )
        not_obtained[entry_id] = reason
    return Manifest(sources, not_obtained)


def load_sources(path: Path | str | None = None) -> Manifest:
    """Read the sources manifest.

    Args:
        path: The manifest to read; the committed ``examples/fly_data/sources.json`` when omitted.

    Raises:
        FileNotFoundError: Naming the path, when the manifest is missing.
        ValueError: Naming the problem, when the manifest breaks a rule.
    """
    path = MANIFEST_PATH if path is None else Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise FileNotFoundError(
            f"{path} not found: the committed fly records live under examples/fly_data/ "
            "in a source checkout"
        ) from error
    return parse_sources(text, str(path))


def file_digest(path: Path | str, algorithm: str) -> str:
    """Return the hexadecimal digest of a file, read in bounded chunks.

    Args:
        path: The file to hash.
        algorithm: One of ``md5``, ``sha1`` and ``sha256``.

    Raises:
        ValueError: For any other algorithm.
    """
    if algorithm not in PUBLISHER_ALGORITHMS:
        raise ValueError(f"unsupported digest algorithm {algorithm!r}")
    digest = hashlib.new(algorithm)
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(CHUNK_BYTES)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_file(source: Source, name: str, source_dir: Path | str) -> Path:
    """Check one downloaded file against the manifest and return its path.

    The size is compared first, so a file of the wrong size is never read.

    Args:
        source: The manifest source the file belongs to.
        name: The file's name, as the manifest lists it.
        source_dir: The directory holding the source's downloaded files.

    Raises:
        KeyError: When the manifest lists no such file for the source.
        FileNotFoundError: Naming the path, when the file is missing.
        ValueError: Mentioning ``bytes`` for a size mismatch, ``sha256`` for a hash mismatch.
    """
    entry = source.file(name)
    path = Path(source_dir) / name
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing: source {source.id!r} lists it")
    size = path.stat().st_size
    if size != entry.bytes:
        raise ValueError(
            f"{path} has {size} bytes, the manifest says {entry.bytes} bytes"
        )
    digest = file_digest(path, "sha256")
    if digest != entry.sha256:
        raise ValueError(
            f"{path}: sha256 {digest} is not the manifest's {entry.sha256}"
        )
    return path


def publisher_checksum_problems(
    manifest: Mapping[str, Source], data_root: Path | str
) -> list[str]:
    """Recompute each file's publisher checksum with the publisher's algorithm.

    Args:
        manifest: The sources to check.
        data_root: The directory holding one subdirectory per source id.

    Returns:
        One line per file whose download is missing or whose recomputed checksum differs.
    """
    problems = []
    for source in manifest.values():
        for entry in source.files:
            if entry.publisher_checksum == "":
                continue
            algorithm, expected = entry.publisher_checksum.split(":", 1)
            path = Path(data_root) / source.id / entry.name
            if not path.is_file():
                problems.append(f"{source.id}/{entry.name}: download missing")
                continue
            found = file_digest(path, algorithm)
            if found != expected:
                problems.append(
                    f"{source.id}/{entry.name}: {algorithm} {found} is not the publisher's"
                )
    return problems
