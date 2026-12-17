"""Identify downloaded files by their content and extract archives safely.

Downloaded files are untrusted. A file's kind is read from its leading bytes (and, for a zip, its
member names), never from its extension. An archive is extracted only when every member is safe,
into a temporary sibling directory that is renamed into place at the end. ``extract_members``
extracts only the members a loader names, under the same member rules, into a directory that
repeated calls fill.
"""

from __future__ import annotations

import codecs
import lzma
import os
import shutil
import stat
import tempfile
import unicodedata
import zipfile
import zlib
from collections.abc import Iterable
from pathlib import Path

from mosquito_cfd.fly.paths import WINDOWS_DEVICE_NAMES

FILE_KINDS = (
    "hdf5",
    "mat5",
    "mat73",
    "zip",
    "npy",
    "npz",
    "pickle",
    "pdf",
    "text",
    "unknown",
)

MAX_EXTRACT_BYTES = 20 * 1024**3
MAX_EXTRACT_MEMBERS = 100_000

# Characters a member name may not hold on any operating system: the ones Windows refuses in a
# file name, control characters (C0, DEL and C1), and the marks that change the direction
# text is shown in, which can make one name look like another.
_FORBIDDEN_NAME_CHARACTERS = frozenset('<>"|?*') | {
    chr(n)
    for n in (
        *range(0x20),
        *range(0x7F, 0xA0),
        0x061C,
        0x200E,
        0x200F,
        *range(0x202A, 0x202F),
        *range(0x2066, 0x206A),
    )
}
# What reading a damaged or unsupported archive raises, besides ``OSError``.
_CORRUPT_ARCHIVE_ERRORS = (
    zipfile.BadZipFile,
    zlib.error,
    lzma.LZMAError,
    EOFError,
    NotImplementedError,
)

_HDF5_SIGNATURE = b"\x89HDF\r\n\x1a\n"
_HEAD_BYTES = 4096
_COPY_BYTES = 1024 * 1024


class UnsafeArchive(ValueError):
    """An archive that is refused; the message names the reason."""


def _is_text(head: bytes, complete: bool) -> bool:
    if not head or b"\x00" in head:
        return False
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        # When the read stopped at its limit, a character cut by the limit is allowed.
        decoder.decode(head, final=complete)
    except UnicodeDecodeError:
        return False
    return True


def _zip_kind(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
    except Exception:  # an unreadable directory still makes the file a zip
        return "zip"
    if names and all(name.endswith(".npy") for name in names):
        return "npz"
    return "zip"


def identify(path: Path | str) -> str:
    """Return the kind of a file, one of ``FILE_KINDS``, from its content.

    The extension is never read, and a corrupt or truncated file does not raise.

    Args:
        path: The file to identify.
    """
    path = Path(path)
    with open(path, "rb") as handle:
        head = handle.read(_HEAD_BYTES)
        complete = len(head) < _HEAD_BYTES or handle.read(1) == b""
    if head[:8] == _HDF5_SIGNATURE:
        return "hdf5"
    if head[:6] == b"MATLAB" and head[512:520] == _HDF5_SIGNATURE:
        return "mat73"
    if head[:19] == b"MATLAB 5.0 MAT-file":
        return "mat5"
    if head[:4] in (b"PK\x03\x04", b"PK\x05\x06"):
        return _zip_kind(path)
    if head[:6] == b"\x93NUMPY":
        return "npy"
    if len(head) >= 2 and head[0] == 0x80 and 2 <= head[1] <= 5:
        return "pickle"
    if head[:5] == b"%PDF-":
        return "pdf"
    if _is_text(head, complete):
        return "text"
    return "unknown"


def name_problem(name: str) -> str | None:
    """Return the reason an archive member name is unsafe, or ``None``.

    The sources manifest applies the same rule to its file names.

    Args:
        name: The member name exactly as the archive stores it.
    """
    if "\x00" in name:
        return "nul"
    if "\\" in name:
        return "backslash"
    if name.startswith("/"):
        return "absolute"
    if ":" in name:
        return "colon"
    if not _FORBIDDEN_NAME_CHARACTERS.isdisjoint(name):
        return "character"
    stripped = name[:-1] if name.endswith("/") else name
    parts = stripped.split("/")
    if any(part in ("", ".") for part in parts):
        return "empty"
    if ".." in parts:
        return "parent"
    for part in parts:
        if part.split(".", 1)[0].rstrip(" ").casefold() in WINDOWS_DEVICE_NAMES:
            return "reserved"
        if part.endswith((".", " ")):
            return "trailing"
    return None


def fold_name(name: str) -> str:
    """Return the form in which two names collide on a case-insensitive, normalising disk.

    Args:
        name: A member name without a trailing slash.
    """
    nfc = unicodedata.normalize("NFC", name)
    return unicodedata.normalize("NFC", nfc.casefold())


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    return info.create_system == 3 and stat.S_ISLNK(info.external_attr >> 16)


def _declared_total(members: list[zipfile.ZipInfo]) -> int:
    return sum(info.file_size for info in members)


def _check_members(members: list[zipfile.ZipInfo]) -> None:
    """Raise ``UnsafeArchive`` unless every member is safe to extract.

    Args:
        members: The archive's members, in archive order.
    """
    if len(members) > MAX_EXTRACT_MEMBERS:
        raise UnsafeArchive(
            f"archive is unsafe: member count exceeds {MAX_EXTRACT_MEMBERS}"
        )
    files: set[str] = set()
    seen: set[str] = set()
    for info in members:
        name = info.orig_filename
        problem = name_problem(name)
        if problem is not None:
            raise UnsafeArchive(f"member {name!r} is unsafe: {problem}")
        if _is_symlink(info):
            raise UnsafeArchive(f"member {name!r} is unsafe: symlink")
        if info.flag_bits & 0x1:
            raise UnsafeArchive(f"member {name!r} is unsafe: encrypted")
        is_dir = name.endswith("/")
        key = fold_name(name[:-1] if is_dir else name)
        if key in seen:
            raise UnsafeArchive(
                f"member {name!r} is unsafe: duplicate of another member's name"
            )
        seen.add(key)
        if not is_dir:
            files.add(key)
    for key in seen:
        parts = key.split("/")
        for depth in range(1, len(parts)):
            if "/".join(parts[:depth]) in files:
                raise UnsafeArchive(
                    f"member {key!r} is unsafe: clash with a file member above it"
                )
    if _declared_total(members) > MAX_EXTRACT_BYTES:
        raise UnsafeArchive(
            f"archive is unsafe: declared size exceeds {MAX_EXTRACT_BYTES} bytes"
        )


def _extract_into(
    archive: zipfile.ZipFile, members: list[zipfile.ZipInfo], target: Path
) -> None:
    written = 0
    for info in members:
        name = info.orig_filename
        if name.endswith("/"):
            (target / name[:-1]).mkdir(parents=True, exist_ok=True)
            continue
        out_path = target / name
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info) as source, open(out_path, "xb") as out:
            while True:
                try:
                    chunk = source.read(_COPY_BYTES)
                except OSError as error:
                    # A damaged bzip2 stream is reported as an OSError by the reader; a
                    # failure to write is raised outside this clause and is left as it is.
                    raise zipfile.BadZipFile(str(error)) from error
                if not chunk:
                    break
                written += len(chunk)
                if written > MAX_EXTRACT_BYTES:
                    raise UnsafeArchive(
                        f"archive is unsafe: extracted size exceeds {MAX_EXTRACT_BYTES} bytes"
                    )
                out.write(chunk)


def _extract_checked(zip_path: Path, dest: Path) -> None:
    with zipfile.ZipFile(zip_path) as archive:
        members = archive.infolist()
        _check_members(members)
        temporary = Path(
            tempfile.mkdtemp(prefix=f".{dest.name}.extracting-", dir=dest.parent)
        )
        try:
            _extract_into(archive, members, temporary)
            if dest.is_dir():
                dest.rmdir()
            os.replace(temporary, dest)
        except BaseException:
            shutil.rmtree(temporary, ignore_errors=True)
            raise


def safe_extract(zip_path: Path | str, dest: Path | str) -> list[Path]:
    """Extract a zip archive into ``dest`` when every member is safe.

    Every member is checked before any is written. Members are written into a temporary
    directory beside ``dest``, counting the bytes as they are copied, and the directory is
    renamed to ``dest`` at the end; on any failure it is removed, so ``dest`` stays absent or
    empty. Archives nested inside the archive stay packed.

    Args:
        zip_path: The archive to extract.
        dest: The directory to create; it may exist only when empty.

    Returns:
        The extracted files, as paths under ``dest``, sorted by their POSIX path relative to it.

    Raises:
        UnsafeArchive: Naming the reason, when a member or the destination is refused, or
            when the archive is corrupt or stored in a way that cannot be read.
    """
    zip_path = Path(zip_path)
    dest = Path(dest)
    if os.path.lexists(dest) and (
        not dest.is_dir() or dest.is_symlink() or any(dest.iterdir())
    ):
        raise UnsafeArchive(f"destination {dest} is not empty")
    try:
        _extract_checked(zip_path, dest)
    except _CORRUPT_ARCHIVE_ERRORS as error:
        raise UnsafeArchive(
            f"archive {zip_path.name} is corrupt or cannot be read: {error}"
        ) from error
    files = [path for path in dest.rglob("*") if path.is_file()]
    return sorted(files, key=lambda path: path.relative_to(dest).as_posix())


def _lstat_mode(path: Path) -> int | None:
    """Return the mode of ``path`` without following a link, or ``None`` when it is absent.

    A Windows reparse point (a junction included) is reported as a link.
    """
    try:
        status = os.lstat(path)
    except FileNotFoundError:
        return None
    if getattr(status, "st_reparse_tag", 0):
        return stat.S_IFLNK
    return status.st_mode


def _folded_tree(dest: Path) -> dict[str, str]:
    """Map the folded form of every path under ``dest`` to its POSIX path; links not followed."""
    found: dict[str, str] = {}
    for root, directories, files in os.walk(dest, followlinks=False):
        base = Path(root).relative_to(dest)
        for name in (*directories, *files):
            relative = (base / name).as_posix()
            found[fold_name(relative)] = relative
    return found


def _copy_capped(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo, out_path: Path
) -> None:
    """Copy one member, refusing it as soon as it holds more bytes than it declares."""
    declared = info.file_size
    written = 0
    with archive.open(info) as source, open(out_path, "xb") as out:
        while True:
            try:
                chunk = source.read(min(_COPY_BYTES, declared - written + 1))
            except OSError as error:
                # As in ``_extract_into``: a damaged stream, not a failure to write.
                raise zipfile.BadZipFile(str(error)) from error
            if not chunk:
                break
            written += len(chunk)
            if written > declared:
                raise UnsafeArchive(
                    f"member {info.orig_filename!r} is unsafe: it holds more bytes than it "
                    f"declares ({declared})"
                )
            out.write(chunk)


def _missing_parents(dest: Path, name: str) -> list[Path]:
    """Return the directories between ``dest`` and member ``name`` that do not exist yet."""
    parts = name.split("/")
    return [
        dest.joinpath(*parts[:depth])
        for depth in range(1, len(parts))
        if _lstat_mode(dest.joinpath(*parts[:depth])) is None
    ]


def _parent_problem(dest: Path, name: str) -> str | None:
    """Say which existing directory between ``dest`` and member ``name`` is not a real one."""
    parts = name.split("/")
    for depth in range(1, len(parts)):
        parent = dest.joinpath(*parts[:depth])
        mode = _lstat_mode(parent)
        if mode is None:
            return None
        if not stat.S_ISDIR(mode):
            return f"{parent} is not a directory (a link included)"
    return None


def _extract_and_move(
    archive: zipfile.ZipFile,
    chosen: list[zipfile.ZipInfo],
    dest: Path,
    create_dest: bool,
) -> None:
    """Write ``chosen`` into a temporary directory under ``dest``, then move each into place.

    On any failure every directory created and every member moved by this call is removed
    again; whatever cannot be removed is named in a note on the error raised.
    """
    created: list[Path] = []
    moved: list[Path] = []
    temporary: Path | None = None
    try:
        if create_dest:
            dest.mkdir()
            created.append(dest)
        temporary = Path(tempfile.mkdtemp(prefix=".extracting-", dir=dest))
        for info in chosen:
            out_path = temporary / info.orig_filename
            out_path.parent.mkdir(parents=True, exist_ok=True)
            _copy_capped(archive, info, out_path)
        for info in chosen:
            for directory in _missing_parents(dest, info.orig_filename):
                directory.mkdir()
                created.append(directory)
            target = dest / info.orig_filename
            os.replace(temporary / info.orig_filename, target)
            moved.append(target)
        shutil.rmtree(temporary)
    except BaseException as error:
        leftovers = []
        for path in reversed(moved):
            try:
                path.unlink()
            except OSError:
                leftovers.append(path)
        if temporary is not None:
            shutil.rmtree(temporary, ignore_errors=True)
            if temporary.exists():
                leftovers.append(temporary)
        for directory in reversed(created):
            try:
                directory.rmdir()
            except OSError:
                leftovers.append(directory)
        if leftovers:
            error.add_note("left behind: " + ", ".join(str(path) for path in leftovers))
        raise


def extract_members(
    zip_path: Path | str, members: Iterable[str], dest: Path | str
) -> list[Path]:
    """Extract only the named members of a zip archive into ``dest``.

    Every member of the archive, named or not, is checked under the rules of ``safe_extract``
    before any is written. The named members are written into a new temporary directory under
    ``dest``, each read with its size capped at its declared size, and then moved into place one
    by one. On any failure ``dest`` is left as it was: no member this call moved in, no directory
    it created and no temporary directory remain.

    Args:
        zip_path: The archive to read.
        members: The member names, exactly as the archive stores them; directory entries cannot
            be named.
        dest: The directory to fill. It is created when absent (its parent must exist);
            repeated calls may fill it.

    Returns:
        The extracted files, as paths under ``dest``, in the order named.

    Raises:
        UnsafeArchive: When a member breaks a rule, the archive is corrupt or empty, a member
            holds more bytes than it declares, or ``dest`` or an existing directory between it
            and a named member is not a directory (a link included).
        KeyError: When a named member is not in the archive.
        FileExistsError: When a named member's path, compared case-insensitively, already
            exists under ``dest``.
        ValueError: When a named member is a directory entry.
        TypeError: When ``members`` is one string instead of a collection of names.
    """
    if isinstance(members, (str, bytes)):
        raise TypeError("members must be a collection of member names, not one string")
    names = list(dict.fromkeys(members))
    zip_path = Path(zip_path)
    dest = Path(dest)
    dest_mode = _lstat_mode(dest)
    if dest_mode is not None and not stat.S_ISDIR(dest_mode):
        raise UnsafeArchive(f"destination {dest} is not a directory")
    try:
        with zipfile.ZipFile(zip_path) as archive:
            infos = archive.infolist()
            if not infos:
                raise UnsafeArchive(f"archive {zip_path.name} is empty")
            _check_members(infos)
            by_name = {info.orig_filename: info for info in infos}
            chosen: list[zipfile.ZipInfo] = []
            for name in names:
                if name not in by_name:
                    raise KeyError(f"{name!r} is not a member of {zip_path.name}")
                if name.endswith("/"):
                    raise ValueError(
                        f"member {name!r} is a directory entry; name files only"
                    )
                chosen.append(by_name[name])
            existing = _folded_tree(dest) if dest_mode is not None else {}
            for name in names:
                problem = _parent_problem(dest, name)
                if problem is not None:
                    raise UnsafeArchive(f"member {name!r} is unsafe: {problem}")
                present = existing.get(fold_name(name))
                if present is not None:
                    raise FileExistsError(
                        f"member {name!r} already exists under {dest} as {present!r}"
                    )
            _extract_and_move(archive, chosen, dest, create_dest=dest_mode is None)
    except _CORRUPT_ARCHIVE_ERRORS as error:
        raise UnsafeArchive(
            f"archive {zip_path.name} is corrupt or cannot be read: {error}"
        ) from error
    return [dest / name for name in names]
