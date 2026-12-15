"""Identify downloaded files by their content and extract archives safely.

Downloaded files are untrusted. A file's kind is read from its leading bytes (and, for a zip, its
member names), never from its extension. An archive is extracted only when every member is safe,
into a temporary sibling directory that is renamed into place at the end.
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
