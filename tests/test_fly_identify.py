"""Tests for ``mosquito_cfd.fly.identify`` (add-fly-data-inventory, group 3).

Spec requirements: "Files are identified by their content" and "Archives are extracted only when
every member is safe" (fly-data-inventory), and "Named archive members are extracted under the
safe-extraction rules" (fly-data-loaders). Every file is built in ``tmp_path`` from synthetic
bytes.
"""

from __future__ import annotations

import io
import lzma
import os
import pickle
import re
import stat
import struct
import warnings
import zipfile
import zlib
from pathlib import Path

import h5py
import numpy as np
import pytest
import scipy.io

from mosquito_cfd.fly import identify as ident
from mosquito_cfd.fly.identify import (
    UnsafeArchive,
    extract_members,
    identify,
    safe_extract,
)

HDF5_SIGNATURE = b"\x89HDF\r\n\x1a\n"


# ----------------------------------------------------------------------------------------------
# identify
# ----------------------------------------------------------------------------------------------


def _hdf5(path: Path, userblock: int = 0) -> Path:
    with h5py.File(path, "w", userblock_size=userblock) as handle:
        handle["x"] = np.arange(3.0)
    return path


def _mat73(path: Path) -> Path:
    _hdf5(path, userblock=512)
    header = b"MATLAB 7.3 MAT-file, synthetic".ljust(512, b" ")
    with open(path, "r+b") as handle:
        handle.write(header)
    return path


def _zip(path: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def _npy_bytes(array) -> bytes:
    buffer = io.BytesIO()
    np.save(buffer, array)
    return buffer.getvalue()


def test_file_kinds():
    assert ident.FILE_KINDS == (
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


def test_each_kind_is_identified_from_real_files(tmp_path):
    assert identify(_hdf5(tmp_path / "a")) == "hdf5"
    scipy.io.savemat(tmp_path / "b", {"x": np.arange(3.0)}, appendmat=False)
    assert identify(tmp_path / "b") == "mat5"
    assert identify(_mat73(tmp_path / "c")) == "mat73"
    assert identify(_zip(tmp_path / "d", {"readme.txt": b"hello"})) == "zip"
    np.save(tmp_path / "e.npy", np.arange(3.0))
    assert identify(tmp_path / "e.npy") == "npy"
    np.savez(tmp_path / "f.npz", a=np.arange(3.0), b=np.arange(2))
    assert identify(tmp_path / "f.npz") == "npz"
    for protocol in (2, 3, 4, 5):
        (tmp_path / f"g{protocol}").write_bytes(
            pickle.dumps({"a": 1}, protocol=protocol)
        )
        assert identify(tmp_path / f"g{protocol}") == "pickle"
    (tmp_path / "h").write_bytes(b"%PDF-1.7\n%synthetic\n")
    assert identify(tmp_path / "h") == "pdf"
    (tmp_path / "i").write_bytes(b"t,x\n0,1\n1,2\n")
    assert identify(tmp_path / "i") == "text"
    (tmp_path / "j").write_bytes(b"")
    assert identify(tmp_path / "j") == "unknown"
    (tmp_path / "k").write_bytes(b"\x00\x01\x02")
    assert identify(tmp_path / "k") == "unknown"


def test_extension_is_ignored(tmp_path):
    assert identify(_hdf5(tmp_path / "looks_like.mat")) == "hdf5"
    (tmp_path / "looks_like.h5").write_bytes(b"plain text\n")
    assert identify(tmp_path / "looks_like.h5") == "text"


def test_zip_that_is_not_wholly_npy_members_is_a_zip(tmp_path):
    assert identify(_zip(tmp_path / "empty", {})) == "zip"
    mixed = _zip(
        tmp_path / "mixed", {"a.npy": _npy_bytes(np.arange(2)), "readme.txt": b"x"}
    )
    assert identify(mixed) == "zip"
    assert (
        identify(_zip(tmp_path / "all", {"a.npy": _npy_bytes(np.arange(2))})) == "npz"
    )


def test_character_cut_at_the_read_boundary_is_still_text(tmp_path):
    (tmp_path / "cut").write_bytes(("a" * 4095 + "é" + "b" * 10).encode("utf-8"))
    assert identify(tmp_path / "cut") == "text"
    (tmp_path / "three").write_bytes(("a" * 4094 + "€" + "b" * 10).encode("utf-8"))
    assert identify(tmp_path / "three") == "text"


def test_a_character_cut_at_the_end_of_a_whole_file_is_not_text(tmp_path):
    # Exactly the read limit, so nothing follows: the cut character is an error.
    (tmp_path / "whole").write_bytes(b"a" * (ident._HEAD_BYTES - 1) + b"\xc3")
    (tmp_path / "longer").write_bytes(b"a" * (ident._HEAD_BYTES - 1) + b"\xc3\xa9")
    assert identify(tmp_path / "whole") == "unknown"
    assert identify(tmp_path / "longer") == "text"


@pytest.mark.parametrize(
    "content",
    [
        "a" * 10 + "é",  # complete
    ],
)
def test_short_utf8_is_text(tmp_path, content):
    (tmp_path / "t").write_bytes(content.encode("utf-8"))
    assert identify(tmp_path / "t") == "text"


@pytest.mark.parametrize(
    "data",
    [
        "héllo".encode("utf-16"),
        "héllo".encode("latin-1"),
        b"abc\x00def",
        b"a" * 10 + "é".encode()[:1],  # a short file that ends inside a character
        b"a" * 100
        + b"\xff"
        + b"a" * 5000,  # an invalid byte away from the read boundary
        b"MATLAB 4 is not a v5 header",
    ],
    ids=[
        "utf16",
        "latin1",
        "nul",
        "truncated-char",
        "invalid-byte",
        "matlab-prefix-text",
    ],
)
def test_other_bytes_are_unknown_or_text(tmp_path, data):
    (tmp_path / "f").write_bytes(data)
    expected = "text" if data.startswith(b"MATLAB 4") else "unknown"
    assert identify(tmp_path / "f") == expected


def test_early_pickle_protocols_are_not_called_pickles(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a pickle was loaded")

    monkeypatch.setattr(pickle, "load", refuse)
    monkeypatch.setattr(pickle, "loads", refuse)
    for protocol in (0, 1):
        data = pickle.dumps({"a": [1, 2.5, "x"]}, protocol=protocol)
        (tmp_path / f"p{protocol}").write_bytes(data)
        assert identify(tmp_path / f"p{protocol}") in ("text", "unknown")


def test_pickle_needs_a_protocol_byte_from_two_to_five(tmp_path):
    for second in (0, 1, 6, 255):
        (tmp_path / "p").write_bytes(bytes([0x80, second]) + b"rest")
        assert identify(tmp_path / "p") == "unknown"
    (tmp_path / "p").write_bytes(b"\x80")
    assert identify(tmp_path / "p") == "unknown"


def test_corrupt_file_does_not_raise(tmp_path):
    (tmp_path / "z").write_bytes(b"PK\x03\x04" + b"garbage" * 20)
    assert identify(tmp_path / "z") == "zip"
    (tmp_path / "e").write_bytes(b"PK\x05\x06" + b"\x00" * 3)
    assert identify(tmp_path / "e") == "zip"
    (tmp_path / "h").write_bytes(HDF5_SIGNATURE + b"garbage" * 20)
    assert identify(tmp_path / "h") == "hdf5"


def test_mat73_needs_both_signatures(tmp_path):
    (tmp_path / "m").write_bytes(b"MATLAB 7.3 MAT-file".ljust(512, b" ") + b"not hdf5")
    assert identify(tmp_path / "m") == "text"
    (tmp_path / "v5").write_bytes(
        b"MATLAB 5.0 MAT-file".ljust(512, b" ") + HDF5_SIGNATURE
    )
    assert identify(tmp_path / "v5") == "mat73"
    (tmp_path / "short").write_bytes(b"MATLAB 5.0 MAT-file")
    assert identify(tmp_path / "short") == "mat5"


# ----------------------------------------------------------------------------------------------
# safe_extract
# ----------------------------------------------------------------------------------------------


def _listing(directory: Path) -> list[str]:
    return sorted(p.relative_to(directory).as_posix() for p in directory.rglob("*"))


def _raw_member(archive: zipfile.ZipFile, name: str, data: bytes = b"x") -> None:
    """Write a member whose name is kept exactly, including backslashes on Windows."""
    info = zipfile.ZipInfo("placeholder")
    info.filename = name
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        archive.writestr(info, data)


def _archive(path: Path, names: list[str]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            _raw_member(archive, name, name.encode("utf-8"))
    return path


def test_safe_archive_extracts_in_order(tmp_path):
    archive_path = tmp_path / "a.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("z.txt", b"z")
        archive.writestr("sub/b.txt", b"b")
        archive.writestr("sub/", b"")
        archive.writestr("emptydir/", b"")
        archive.writestr("B.txt", b"B")
        archive.writestr("a.txt", b"a")
    dest = tmp_path / "out"
    files = safe_extract(archive_path, dest)
    assert files == [
        dest / "B.txt",
        dest / "a.txt",
        dest / "sub" / "b.txt",
        dest / "z.txt",
    ]
    assert (dest / "sub" / "b.txt").read_bytes() == b"b"
    assert (dest / "emptydir").is_dir()
    assert _listing(tmp_path) == sorted(
        [
            "a.zip",
            "out",
            "out/B.txt",
            "out/a.txt",
            "out/emptydir",
            "out/sub",
            "out/sub/b.txt",
        ]
        + ["out/z.txt"]
    )


def test_existing_empty_destination_is_used(tmp_path):
    archive_path = _archive(tmp_path / "a.zip", ["a.txt"])
    dest = tmp_path / "out"
    dest.mkdir()
    assert safe_extract(archive_path, dest) == [dest / "a.txt"]


UNSAFE_NAMES = [
    ("../evil.txt", "parent"),
    ("a/../../evil.txt", "parent"),
    ("/abs.txt", "absolute"),
    ("//server/share/x", "absolute"),
    ("a\\..\\..\\b.txt", "backslash"),
    ("a\\b.txt", "backslash"),
    ("C:/x.txt", "colon"),
    ("C:x.txt", "colon"),
    ("a.txt:stream", "colon"),
    ("CON", "reserved"),
    ("aux.txt", "reserved"),
    ("sub/Lpt1.tar.gz", "reserved"),
    ("con .txt", "reserved"),
    ("sub/NUL  ", "reserved"),
    ("a.", "trailing"),
    ("a ", "trailing"),
    ("sub./b.txt", "trailing"),
    ("", "empty"),
    ("a/./b", "empty"),
    ("a//b", "empty"),
    ("a<b.txt", "character"),
    ("a>b.txt", "character"),
    ('a"b.txt', "character"),
    ("a|b.txt", "character"),
    ("a?b.txt", "character"),
    ("sub/a*b.txt", "character"),
    ("a\nb.txt", "character"),
    ("a\x1fb.txt", "character"),
    ("a\x7fb.txt", "character"),
]


@pytest.mark.parametrize(("name", "reason"), UNSAFE_NAMES)
def test_each_unsafe_name_is_refused_with_its_reason(tmp_path, name, reason):
    work = tmp_path / "work"
    work.mkdir()
    archive_path = _archive(work / "a.zip", ["good.txt", name])
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=rf"\b{reason}\b"):
        safe_extract(archive_path, work / "out")
    assert _listing(tmp_path) == before


def test_nul_in_a_name_is_refused(tmp_path):
    archive_path = tmp_path / "a.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        _raw_member(archive, "good.txt")
        _raw_member(archive, "aXb.txt")
    data = archive_path.read_bytes()
    assert data.count(b"aXb.txt") == 2
    archive_path.write_bytes(data.replace(b"aXb.txt", b"a\x00b.txt"))
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=r"\bnul\b"):
        safe_extract(archive_path, tmp_path / "out")
    assert _listing(tmp_path) == before


def test_unsafe_archive_is_a_value_error():
    assert issubclass(UnsafeArchive, ValueError)


def _mode_archive(path: Path, mode: int) -> Path:
    info = zipfile.ZipInfo("link")
    info.create_system = 3
    info.external_attr = mode << 16
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(info, b"target")
    return path


def test_symlink_is_refused_and_an_ordinary_mode_is_not(tmp_path):
    before = _listing(tmp_path)
    linked = _mode_archive(tmp_path / "s.zip", stat.S_IFLNK | 0o777)
    with pytest.raises(UnsafeArchive, match=r"\bsymlink\b"):
        safe_extract(linked, tmp_path / "out")
    assert _listing(tmp_path) == before + ["s.zip"]
    plain = _mode_archive(tmp_path / "p.zip", 0o100644)
    assert safe_extract(plain, tmp_path / "out") == [tmp_path / "out" / "link"]


@pytest.mark.parametrize(
    ("names", "reason"),
    [
        (["A.txt", "a.txt"], "duplicate"),
        (["ß.txt", "SS.txt"], "duplicate"),
        (["\u00e9.txt", "e\u0301.txt"], "duplicate"),
        (["same.txt", "same.txt"], "duplicate"),
        (["d/x.txt", "D/x.txt"], "duplicate"),
        (["a", "a/b"], "clash"),
        (["a/b", "A"], "clash"),
    ],
    ids=[
        "case",
        "eszett",
        "nfc-nfd",
        "identical",
        "directory-case",
        "clash",
        "clash-case",
    ],
)
def test_names_that_collide_on_a_case_insensitive_disk_are_refused(
    tmp_path, names, reason
):
    archive_path = _archive(tmp_path / "a.zip", names)
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=rf"\b{reason}\b"):
        safe_extract(archive_path, tmp_path / "out")
    assert _listing(tmp_path) == before


def test_a_directory_and_its_children_do_not_clash(tmp_path):
    archive_path = tmp_path / "a.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("d/", b"")
        archive.writestr("d/x.txt", b"x")
        archive.writestr("d/e/y.txt", b"y")
    dest = tmp_path / "out"
    assert safe_extract(archive_path, dest) == [
        dest / "d" / "e" / "y.txt",
        dest / "d" / "x.txt",
    ]


def test_declared_sizes_over_the_cap_are_refused(tmp_path, monkeypatch):
    assert ident.MAX_EXTRACT_BYTES == 20 * 1024**3
    monkeypatch.setattr(ident, "MAX_EXTRACT_BYTES", 10)
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"123456", "b.txt": b"12345"})
    before = _listing(tmp_path)
    opened = []
    real_open = zipfile.ZipFile.open

    def spy(self, *args, **kwargs):
        opened.append(args)
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", spy)
    with pytest.raises(UnsafeArchive, match=r"\bsize\b"):
        safe_extract(archive_path, tmp_path / "out")
    assert opened == []
    assert _listing(tmp_path) == before


def test_sizes_at_the_cap_extract(tmp_path, monkeypatch):
    monkeypatch.setattr(ident, "MAX_EXTRACT_BYTES", 10)
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"12345", "b.txt": b"12345"})
    assert len(safe_extract(archive_path, tmp_path / "out")) == 2


def _patch_central(path: Path, name: bytes, offset: int, fmt: str, value: int) -> None:
    """Overwrite one field of the central-directory record of the member called ``name``."""
    data = bytearray(path.read_bytes())
    start = 0
    while True:
        start = data.index(b"PK\x01\x02", start)
        name_length = struct.unpack_from("<H", data, start + 28)[0]
        if bytes(data[start + 46 : start + 46 + name_length]) == name:
            break
        start += 4
    struct.pack_into(fmt, data, start + offset, value)
    path.write_bytes(bytes(data))


def test_bytes_written_are_counted_whatever_the_declared_sizes_say(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(ident, "MAX_EXTRACT_BYTES", 10)
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"x" * 64})
    _patch_central(archive_path, b"a.txt", 24, "<I", 4)  # declared uncompressed size
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=r"\b(size|corrupt)\b"):
        safe_extract(archive_path, tmp_path / "out")
    assert _listing(tmp_path) == before


def test_the_byte_counter_does_not_rely_on_declared_sizes(tmp_path, monkeypatch):
    monkeypatch.setattr(ident, "MAX_EXTRACT_BYTES", 10)
    monkeypatch.setattr(ident, "_declared_total", lambda members: 0)
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"123456", "b.txt": b"12345"})
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=r"\bsize\b"):
        safe_extract(archive_path, tmp_path / "out")
    assert _listing(tmp_path) == before


def test_encrypted_member_is_refused(tmp_path):
    archive_path = _zip(tmp_path / "a.zip", {"good.txt": b"x", "secret.txt": b"y"})
    _patch_central(
        archive_path, b"secret.txt", 8, "<H", 0x1
    )  # general-purpose flag bit 0
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=r"\bencrypted\b"):
        safe_extract(archive_path, tmp_path / "out")
    assert _listing(tmp_path) == before


def test_corrupt_member_part_way_through_leaves_nothing(tmp_path):
    archive_path = _zip(
        tmp_path / "a.zip", {"a.txt": b"first member", "b.txt": b"SECOND MEMBER"}
    )
    data = archive_path.read_bytes()
    assert data.count(b"SECOND MEMBER") == 1
    archive_path.write_bytes(data.replace(b"SECOND MEMBER", b"SECOND MEMBEX"))
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=r"\bcorrupt\b") as caught:
        safe_extract(archive_path, tmp_path / "out")
    assert isinstance(caught.value.__cause__, zipfile.BadZipFile)
    assert _listing(tmp_path) == before
    # The same with a destination that already exists and is empty: it stays, empty.
    (tmp_path / "out").mkdir()
    with pytest.raises(UnsafeArchive, match=r"\bcorrupt\b"):
        safe_extract(archive_path, tmp_path / "out")
    assert _listing(tmp_path) == before + ["out"]


def test_an_archive_whose_directory_cannot_be_read_is_refused(tmp_path):
    (tmp_path / "a.zip").write_bytes(b"PK\x03\x04" + b"not a zip at all" * 8)
    assert ident.identify(tmp_path / "a.zip") == "zip"
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=r"\bcorrupt\b"):
        safe_extract(tmp_path / "a.zip", tmp_path / "out")
    assert _listing(tmp_path) == before


def test_a_member_stored_with_an_unknown_method_is_refused(tmp_path):
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"plain"})
    _patch_central(archive_path, b"a.txt", 10, "<H", 99)  # compression method
    data = bytearray(archive_path.read_bytes())
    struct.pack_into("<H", data, data.index(b"PK\x03\x04") + 8, 99)
    archive_path.write_bytes(bytes(data))
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=r"\bcorrupt\b"):
        safe_extract(archive_path, tmp_path / "out")
    assert _listing(tmp_path) == before


@pytest.mark.parametrize(
    "error",
    [zlib.error("bad stream"), EOFError("cut short"), lzma.LZMAError("bad lzma")],
)
def test_a_member_whose_data_cannot_be_inflated_is_refused(
    tmp_path, monkeypatch, error
):
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"plain"})

    def fail(archive, members, target):
        (target / "partial.txt").write_bytes(b"x")
        raise error

    monkeypatch.setattr(ident, "_extract_into", fail)
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=r"\bcorrupt\b") as caught:
        safe_extract(archive_path, tmp_path / "out")
    assert caught.value.__cause__ is error
    assert _listing(tmp_path) == before


def test_more_members_than_the_cap_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(ident, "MAX_EXTRACT_MEMBERS", 3)
    three = _archive(tmp_path / "three.zip", ["sub/", "sub/a.txt", "b.txt"])
    four = _archive(tmp_path / "four.zip", ["sub/", "sub/a.txt", "b.txt", "c.txt"])
    assert len(safe_extract(three, tmp_path / "ok")) == 2
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match=r"\bcount\b"):
        safe_extract(four, tmp_path / "out")
    assert _listing(tmp_path) == before


def test_non_empty_destination_is_refused(tmp_path):
    archive_path = _archive(tmp_path / "a.zip", ["a.txt"])
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "keep.txt").write_bytes(b"keep")
    before = _listing(tmp_path)
    with pytest.raises(UnsafeArchive, match="not empty"):
        safe_extract(archive_path, dest)
    assert _listing(tmp_path) == before
    assert (dest / "keep.txt").read_bytes() == b"keep"


def test_destination_that_is_a_link_to_an_empty_directory_is_refused(tmp_path):
    archive_path = _archive(tmp_path / "a.zip", ["a.txt"])
    (tmp_path / "real").mkdir()
    try:
        os.symlink(tmp_path / "real", tmp_path / "out", target_is_directory=True)
    except OSError as error:
        pytest.skip(f"symlinks cannot be created here: {error}")
    with pytest.raises(UnsafeArchive, match="not empty"):
        safe_extract(archive_path, tmp_path / "out")
    assert _listing(tmp_path / "real") == []


def test_destination_that_is_a_file_is_refused(tmp_path):
    archive_path = _archive(tmp_path / "a.zip", ["a.txt"])
    dest = tmp_path / "out"
    dest.write_bytes(b"keep")
    with pytest.raises(UnsafeArchive, match="not empty"):
        safe_extract(archive_path, dest)
    assert dest.read_bytes() == b"keep"


def test_nested_archives_stay_packed(tmp_path):
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as archive:
        archive.writestr("deep.txt", b"deep")
    archive_path = _zip(tmp_path / "a.zip", {"inner.zip": inner.getvalue()})
    dest = tmp_path / "out"
    assert safe_extract(archive_path, dest) == [dest / "inner.zip"]
    assert _listing(dest) == ["inner.zip"]
    assert (dest / "inner.zip").read_bytes() == inner.getvalue()


def test_no_link_is_created_on_disk(tmp_path):
    plain = _mode_archive(tmp_path / "p.zip", 0o100644)
    safe_extract(plain, tmp_path / "out")
    assert not os.path.islink(tmp_path / "out" / "link")


@pytest.mark.parametrize(
    "method", [zipfile.ZIP_LZMA, zipfile.ZIP_BZIP2, zipfile.ZIP_DEFLATED]
)
def test_a_damaged_member_of_any_compression_is_a_corrupt_archive(tmp_path, method):
    path = tmp_path / "bundle.zip"
    payload = bytes(range(256)) * 400
    with zipfile.ZipFile(path, "w", method) as archive:
        archive.writestr("a.bin", payload)
    data = bytearray(path.read_bytes())
    for index in range(100, 400):
        data[index] ^= 0xFF
    path.write_bytes(bytes(data))
    with pytest.raises(UnsafeArchive, match="bundle.zip is corrupt"):
        safe_extract(path, tmp_path / "out")
    assert _listing(tmp_path) == ["bundle.zip"]


def test_a_failed_write_while_extracting_is_not_called_corruption(
    tmp_path, monkeypatch
):
    path = _zip(tmp_path / "bundle.zip", {"a.txt": b"text"})
    real_open = open

    def failing_open(file, mode="r", *args, **kwargs):
        if "x" in mode:
            raise PermissionError("disk refused")
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr("builtins.open", failing_open)
    with pytest.raises(PermissionError, match="disk refused"):
        safe_extract(path, tmp_path / "out")


@pytest.mark.parametrize(
    "name",
    [
        "a\u0085b.txt",
        "a\u009fb.txt",
        "a\u202eb.txt",
        "a\u2066b.txt",
        "a\u200fb.txt",
        "a\u061cb.txt",
        "a\u200eb.txt",
        "a\u2069b.txt",
        "a\u202ab.txt",
        "a\u007fb.txt",
    ],
)
def test_control_and_direction_characters_are_refused_in_names(name):
    assert ident.name_problem(name) == "character"


@pytest.mark.parametrize("name", ["café.mat", "日本.mat", "fig 1 – data.xlsx", "a b"])
def test_letters_and_punctuation_of_any_script_pass_in_names(name):
    assert ident.name_problem(name) is None


# ----------------------------------------------------------------------------------------------
# extract_members (fly-data-loaders: "Named archive members are extracted under the
# safe-extraction rules")
# ----------------------------------------------------------------------------------------------


def _dest_with_prior_content(tmp_path: Path) -> Path:
    dest = tmp_path / "dest"
    (dest / "prior").mkdir(parents=True)
    (dest / "prior" / "keep.txt").write_bytes(b"keep")
    return dest


def test_only_the_named_members_are_written(tmp_path):
    archive_path = _zip(
        tmp_path / "a.zip",
        {"a.txt": b"alpha", "sub/b.txt": b"beta", "c.txt": b"gamma"},
    )
    dest = tmp_path / "dest"
    dest.mkdir()
    written = extract_members(archive_path, ["sub/b.txt", "a.txt"], dest)
    assert written == [dest / "sub" / "b.txt", dest / "a.txt"]
    assert _listing(dest) == ["a.txt", "sub", "sub/b.txt"]
    assert (dest / "a.txt").read_bytes() == b"alpha"
    assert (dest / "sub" / "b.txt").read_bytes() == b"beta"


def test_a_missing_destination_is_created(tmp_path):
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"alpha"})
    dest = tmp_path / "dest"
    assert extract_members(archive_path, ["a.txt"], dest) == [dest / "a.txt"]
    assert _listing(dest) == ["a.txt"]


@pytest.mark.parametrize("name", ["b.txt", "B.TXT", "Data/a.mat", "data/A.MAT"])
def test_repeated_calls_fill_one_destination(tmp_path, name):
    first = _zip(
        tmp_path / "first.zip",
        {"Data/a.mat": b"a", "b.txt": b"b", "Data/c.mat": b"c"},
    )
    dest = tmp_path / "dest"
    dest.mkdir()
    extract_members(first, ["Data/a.mat", "b.txt"], dest)
    extract_members(first, ["Data/c.mat"], dest)
    assert _listing(dest) == ["Data", "Data/a.mat", "Data/c.mat", "b.txt"]
    clash = _zip(tmp_path / "clash.zip", {"fresh.txt": b"f", name: b"other"})
    before = _listing(tmp_path)
    with pytest.raises(FileExistsError, match=re.escape(name)):
        extract_members(clash, ["fresh.txt", name], dest)
    assert _listing(tmp_path) == before
    assert (dest / "b.txt").read_bytes() == b"b"
    assert (dest / "Data" / "a.mat").read_bytes() == b"a"


def _encrypted(path: Path) -> Path:
    _zip(path, {"good.txt": b"x", "secret.txt": b"y"})
    _patch_central(path, b"secret.txt", 8, "<H", 0x1)  # general-purpose flag bit 0
    return path


def _longer_than_declared(path: Path) -> Path:
    _zip(path, {"good.txt": b"g", "a.txt": b"x" * 64})
    _patch_central(path, b"a.txt", 24, "<I", 4)  # declared uncompressed size
    return path


def _damaged_second(path: Path) -> Path:
    _zip(path, {"a.txt": b"first member", "b.txt": b"SECOND MEMBER"})
    data = path.read_bytes()
    assert data.count(b"SECOND MEMBER") == 1
    path.write_bytes(data.replace(b"SECOND MEMBER", b"SECOND MEMBEX"))
    return path


def _empty(path: Path) -> Path:
    with zipfile.ZipFile(path, "w"):
        pass
    return path


def _corrupt(path: Path) -> Path:
    path.write_bytes(b"PK\x03\x04" + b"not a zip at all" * 8)
    return path


def _fail_second_replace(monkeypatch) -> None:
    real_replace = os.replace
    calls = []

    def replace(source, target, *args, **kwargs):
        calls.append(target)
        if len(calls) == 2:
            raise PermissionError("move refused")
        return real_replace(source, target, *args, **kwargs)

    monkeypatch.setattr(os, "replace", replace)


# (id, archive builder, named members, monkeypatch setup, exception, message pattern)
UNSAFE_EXTRACTIONS = [
    (
        "absolute",
        lambda p: _archive(p, ["good.txt", "/abs.txt"]),
        ["/abs.txt"],
        None,
        UnsafeArchive,
        r"\babsolute\b",
    ),
    (
        "parent",
        lambda p: _archive(p, ["good.txt", "a/../b.txt"]),
        ["a/../b.txt"],
        None,
        UnsafeArchive,
        r"\bparent\b",
    ),
    (
        "backslash",
        lambda p: _archive(p, ["good.txt", "a\\b.txt"]),
        ["a\\b.txt"],
        None,
        UnsafeArchive,
        r"\bbackslash\b",
    ),
    (
        "link",
        lambda p: _mode_archive(p, stat.S_IFLNK | 0o777),
        ["link"],
        None,
        UnsafeArchive,
        r"\bsymlink\b",
    ),
    ("encrypted", _encrypted, ["secret.txt"], None, UnsafeArchive, r"\bencrypted\b"),
    (
        "declared-size",
        lambda p: _zip(p, {"a.txt": b"123456", "b.txt": b"12345"}),
        ["a.txt"],
        lambda mp: mp.setattr(ident, "MAX_EXTRACT_BYTES", 10),
        UnsafeArchive,
        r"\bsize\b",
    ),
    (
        "more-bytes-than-declared",
        _longer_than_declared,
        ["good.txt", "a.txt"],
        None,
        UnsafeArchive,
        r"\b(declares|corrupt)\b",
    ),
    (
        "unnamed-member-unsafe",
        lambda p: _archive(p, ["good.txt", "../evil.txt"]),
        ["good.txt"],
        None,
        UnsafeArchive,
        r"\bparent\b",
    ),
    (
        "member-limit",
        lambda p: _archive(p, ["a.txt", "b.txt", "c.txt", "d.txt"]),
        ["a.txt"],
        lambda mp: mp.setattr(ident, "MAX_EXTRACT_MEMBERS", 3),
        UnsafeArchive,
        r"\bcount\b",
    ),
    (
        "missing-name",
        lambda p: _zip(p, {"a.txt": b"a"}),
        ["a.txt", "absent.txt"],
        None,
        KeyError,
        r"absent\.txt",
    ),
    ("corrupt", _corrupt, ["a.txt"], None, UnsafeArchive, r"\bcorrupt\b"),
    ("empty", _empty, ["a.txt"], None, UnsafeArchive, r"\bempty\b"),
    (
        "damaged-second-member",
        _damaged_second,
        ["a.txt", "b.txt"],
        None,
        UnsafeArchive,
        r"\bcorrupt\b",
    ),
    (
        "failed-second-move",
        lambda p: _zip(p, {"a.txt": b"a", "sub/b.txt": b"b", "c.txt": b"c"}),
        ["a.txt", "sub/b.txt", "c.txt"],
        _fail_second_replace,
        OSError,
        r"move refused",
    ),
]


@pytest.mark.parametrize(
    ("builder", "names", "setup", "error", "pattern"),
    [case[1:] for case in UNSAFE_EXTRACTIONS],
    ids=[case[0] for case in UNSAFE_EXTRACTIONS],
)
def test_any_unsafe_member_leaves_the_destination_as_it_was(
    tmp_path, monkeypatch, builder, names, setup, error, pattern
):
    archive_path = builder(tmp_path / "a.zip")
    dest = _dest_with_prior_content(tmp_path)
    before = _listing(tmp_path)
    if setup is not None:
        setup(monkeypatch)
    with pytest.raises(error, match=pattern):
        extract_members(archive_path, names, dest)
    assert _listing(tmp_path) == before
    assert (dest / "prior" / "keep.txt").read_bytes() == b"keep"


def test_a_failed_move_removes_a_destination_the_call_created(tmp_path, monkeypatch):
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"a", "b.txt": b"b"})
    before = _listing(tmp_path)
    _fail_second_replace(monkeypatch)
    with pytest.raises(OSError, match="move refused"):
        extract_members(archive_path, ["a.txt", "b.txt"], tmp_path / "dest")
    assert _listing(tmp_path) == before


def test_a_member_holding_more_bytes_than_it_declares_is_refused(tmp_path, monkeypatch):
    # zipfile itself stops at the declared size; the extractor's own cap must not rely on it.
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"1234"})
    dest = _dest_with_prior_content(tmp_path)
    before = _listing(tmp_path)
    real_open = zipfile.ZipFile.open

    def longer(self, name, *args, **kwargs):
        with real_open(self, name, *args, **kwargs) as handle:
            data = handle.read()
        return io.BytesIO(data + b"extra")

    monkeypatch.setattr(zipfile.ZipFile, "open", longer)
    with pytest.raises(UnsafeArchive, match=r"a\.txt.*\bdeclares\b"):
        extract_members(archive_path, ["a.txt"], dest)
    assert _listing(tmp_path) == before


def test_a_directory_member_cannot_be_named(tmp_path):
    archive_path = _zip(tmp_path / "a.zip", {"sub/": b"", "sub/a.txt": b"a"})
    before = _listing(tmp_path)
    with pytest.raises(ValueError, match=r"sub/.*\bdirectory\b"):
        extract_members(archive_path, ["sub/"], tmp_path / "dest")
    assert _listing(tmp_path) == before


def test_members_given_as_one_string_are_refused(tmp_path):
    archive_path = _zip(tmp_path / "a.zip", {"a": b"a"})
    with pytest.raises(TypeError, match="member names"):
        extract_members(archive_path, "a", tmp_path / "dest")


def test_a_destination_that_is_a_file_is_refused(tmp_path):
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"a"})
    (tmp_path / "dest").write_bytes(b"keep")
    with pytest.raises(UnsafeArchive, match="not a directory"):
        extract_members(archive_path, ["a.txt"], tmp_path / "dest")
    assert (tmp_path / "dest").read_bytes() == b"keep"


def test_a_destination_that_is_a_link_is_refused(tmp_path):
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"a"})
    (tmp_path / "real").mkdir()
    try:
        os.symlink(tmp_path / "real", tmp_path / "dest", target_is_directory=True)
    except OSError as error:
        pytest.skip(f"symlinks cannot be created here: {error}")
    with pytest.raises(UnsafeArchive, match="not a directory"):
        extract_members(archive_path, ["a.txt"], tmp_path / "dest")
    assert _listing(tmp_path / "real") == []


def _link_directory(link: Path, target: Path) -> None:
    """Make ``link`` a directory link to ``target`` (a junction where symlinks are refused)."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))


def test_a_link_inside_the_destination_is_never_written_through(tmp_path):
    archive_path = _zip(tmp_path / "a.zip", {"sub/x.txt": b"x", "y.txt": b"y"})
    dest = tmp_path / "dest"
    dest.mkdir()
    (tmp_path / "outside").mkdir()
    _link_directory(dest / "sub", tmp_path / "outside")
    with pytest.raises(
        UnsafeArchive, match=r"'sub/x.txt' is unsafe: .*sub is not a directory"
    ):
        extract_members(archive_path, ["y.txt", "sub/x.txt"], dest)
    assert _listing(tmp_path / "outside") == []
    assert sorted(p.name for p in dest.iterdir()) == ["sub"]


def test_a_file_where_a_member_needs_a_directory_is_refused(tmp_path):
    archive_path = _zip(tmp_path / "a.zip", {"sub/x.txt": b"x"})
    dest = tmp_path / "dest"
    dest.mkdir()
    (dest / "sub").write_bytes(b"file")
    with pytest.raises(UnsafeArchive, match="sub is not a directory"):
        extract_members(archive_path, ["sub/x.txt"], dest)
    assert (dest / "sub").read_bytes() == b"file"
    assert _listing(dest) == ["sub"]


def test_a_failed_rollback_is_named_on_the_error(tmp_path, monkeypatch):
    archive_path = _zip(tmp_path / "a.zip", {"a.txt": b"a", "b.txt": b"b"})
    dest = tmp_path / "dest"
    dest.mkdir()
    real_replace = os.replace
    moves = []

    def second_move_fails(source, target):
        moves.append(target)
        if len(moves) == 2:
            raise OSError("the disk is full")
        real_replace(source, target)

    def unlink_fails(self, missing_ok=False):
        raise OSError("in use")

    monkeypatch.setattr(ident.os, "replace", second_move_fails)
    monkeypatch.setattr(Path, "unlink", unlink_fails)
    with pytest.raises(OSError, match="the disk is full") as caught:
        extract_members(archive_path, ["a.txt", "b.txt"], dest)
    assert caught.value.__notes__ == [f"left behind: {dest / 'a.txt'}"]
