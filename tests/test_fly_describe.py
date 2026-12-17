"""Tests for ``mosquito_cfd.fly.describe`` (add-fly-data-inventory, group 4).

Spec requirements: "Untrusted content is never executed or followed", "Files are described as
node trees" and the ``ImportError`` scenario of "Missing optional libraries fail loudly". Every
file is built in ``tmp_path`` from synthetic values; a missing h5py or scipy is a failure here,
never a skip.
"""

from __future__ import annotations

import hashlib
import io
import os
import pickle
import sys
import zipfile
from pathlib import Path

import h5py
import numpy as np
import pytest
import scipy.io
import scipy.sparse
from scipy.io.matlab import MatlabFunction

from mosquito_cfd.fly import describe as desc
from mosquito_cfd.fly.describe import describe_file


def _nodes(path: Path) -> dict[str, dict]:
    described = describe_file(path)
    paths = [node["path"] for node in described["nodes"]]
    assert paths == sorted(paths)
    assert len(set(paths)) == len(paths)
    return {node["path"]: node for node in described["nodes"]}


def _h5(path: Path, **datasets) -> Path:
    with h5py.File(path, "w") as handle:
        for name, value in datasets.items():
            handle[name] = value
    return path


def _mat73(path: Path, fill) -> Path:
    """Write an HDF5 body behind a 512-byte MATLAB v7.3 header; ``fill(handle)`` adds the data."""
    with h5py.File(path, "w", userblock_size=512) as handle:
        fill(handle)
    with open(path, "r+b") as handle:
        handle.write(b"MATLAB 7.3 MAT-file, synthetic".ljust(512, b" "))
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ----------------------------------------------------------------------------------------------
# Untrusted content is never executed or followed
# ----------------------------------------------------------------------------------------------


class _Marker:
    def __init__(self, target: str) -> None:
        self.target = target

    def __reduce__(self):
        return (open, (self.target, "w"))


def test_pickle_is_not_loaded(tmp_path):
    marker = tmp_path / "marker.txt"
    path = tmp_path / "p.pkl"
    path.write_bytes(pickle.dumps(_Marker(str(marker)), protocol=4))
    assert describe_file(path) == {"kind": "pickle", "nodes": []}
    assert not marker.exists()


def test_pdf_zip_and_unknown_files_are_not_opened(tmp_path):
    (tmp_path / "a").write_bytes(b"%PDF-1.7\n%synthetic\n")
    with zipfile.ZipFile(tmp_path / "b", "w") as archive:
        archive.writestr("readme.txt", b"x")
    (tmp_path / "c").write_bytes(b"\x00\x01\x02")
    assert describe_file(tmp_path / "a") == {"kind": "pdf", "nodes": []}
    assert describe_file(tmp_path / "b") == {"kind": "zip", "nodes": []}
    assert describe_file(tmp_path / "c") == {"kind": "unknown", "nodes": []}


def _npy_bytes(array, allow_pickle=False) -> bytes:
    buffer = io.BytesIO()
    np.save(buffer, array, allow_pickle=allow_pickle)
    return buffer.getvalue()


def _refuse_load(monkeypatch) -> None:
    def refuse(*args, **kwargs):
        raise AssertionError("np.load was called")

    monkeypatch.setattr(np, "load", refuse)


def test_npz_is_listed_not_loaded(tmp_path, monkeypatch):
    a = _npy_bytes(np.arange(3.0))
    b = _npy_bytes(np.array([{"x": 1}], dtype=object), allow_pickle=True)
    with zipfile.ZipFile(tmp_path / "f.npz", "w") as archive:
        archive.writestr("b.npy", b)
        archive.writestr("a.npy", a)
    _refuse_load(monkeypatch)
    assert describe_file(tmp_path / "f.npz") == {
        "kind": "npz",
        "nodes": [
            {"path": "/a.npy", "node": "member", "bytes": len(a)},
            {"path": "/b.npy", "node": "member", "bytes": len(b)},
        ],
    }


def test_object_dtype_npy_is_recorded_and_not_loaded(tmp_path, monkeypatch):
    path = tmp_path / "o.npy"
    path.write_bytes(
        _npy_bytes(np.array([{"x": 1}, None], dtype=object), allow_pickle=True)
    )
    _refuse_load(monkeypatch)
    monkeypatch.setattr(
        pickle, "load", lambda *a, **k: pytest.fail("pickle.load was called")
    )
    assert describe_file(path) == {
        "kind": "npy",
        "nodes": [{"path": "/", "node": "opaque"}],
    }


@pytest.mark.parametrize("target_exists", [True, False])
def test_external_link_is_recorded_even_when_its_target_exists(tmp_path, target_exists):
    if target_exists:
        _h5(tmp_path / "target.h5", x=np.arange(3.0))
    with h5py.File(tmp_path / "main.h5", "w") as handle:
        handle["ext"] = h5py.ExternalLink("target.h5", "/x")
    nodes = _nodes(tmp_path / "main.h5")
    assert nodes["/ext"] == {
        "path": "/ext",
        "node": "link",
        "link": "external:target.h5:/x",
    }
    assert sorted(nodes) == ["/", "/ext"]


def test_soft_link_is_recorded_and_not_copied(tmp_path):
    with h5py.File(tmp_path / "main.h5", "w") as handle:
        handle["g/x"] = np.arange(3.0)
        handle["s"] = h5py.SoftLink("/g/x")
        handle["dangling"] = h5py.SoftLink("/nowhere")
    nodes = _nodes(tmp_path / "main.h5")
    assert nodes["/s"] == {"path": "/s", "node": "link", "link": "soft:/g/x"}
    assert nodes["/dangling"] == {
        "path": "/dangling",
        "node": "link",
        "link": "soft:/nowhere",
    }
    assert nodes["/g/x"]["node"] == "dataset"


def test_hard_link_cycle_is_recorded_once(tmp_path):
    with h5py.File(tmp_path / "main.h5", "w") as handle:
        group = handle.create_group("g")
        group["back"] = handle["/"]
        group["self"] = group
    nodes = _nodes(tmp_path / "main.h5")
    assert nodes["/g/back"] == {"path": "/g/back", "node": "link", "link": "hard:/"}
    assert nodes["/g/self"] == {"path": "/g/self", "node": "link", "link": "hard:/g"}


def test_a_group_reached_by_two_names_is_described_once(tmp_path):
    levels = 40
    with h5py.File(tmp_path / "main.h5", "w") as handle:
        group = handle.create_group("top")
        for level in range(levels):
            child = group.create_group("a")
            group["b"] = child
            child.create_dataset("x", data=[float(level)])
            group = child
    nodes = _nodes(tmp_path / "main.h5")
    # One group, one dataset and one link per level; without the visited set this is 2**40.
    assert len(nodes) == 2 + 3 * levels
    assert nodes["/top/b"] == {"path": "/top/b", "node": "link", "link": "hard:/top/a"}
    assert nodes["/top/a/b"]["link"] == "hard:/top/a/a"
    assert nodes["/top/a/x"]["stats"]["max"] == "0"


@pytest.fixture
def read_spy(monkeypatch):
    calls = []
    real = desc._read_block

    def spy(dataset, selection):
        block = real(dataset, selection)
        calls.append((dataset.name, int(np.asarray(block).size)))
        return block

    monkeypatch.setattr(desc, "_read_block", spy)
    return calls


@pytest.mark.parametrize("raw_exists", [True, False])
def test_external_raw_storage_is_not_read(tmp_path, read_spy, raw_exists):
    values = np.arange(6, dtype="<f8")
    if raw_exists:
        (tmp_path / "raw.bin").write_bytes(values.tobytes())
    with h5py.File(tmp_path / "main.h5", "w") as handle:
        handle.create_dataset(
            "x", shape=(6,), dtype="<f8", external=[("raw.bin", 0, values.nbytes)]
        )
        handle["inside"] = np.arange(3.0)
    before = os.stat(tmp_path / "raw.bin").st_atime_ns if raw_exists else None
    nodes = _nodes(tmp_path / "main.h5")
    assert nodes["/x"] == {
        "path": "/x",
        "node": "dataset",
        "shape": [6],
        "dtype": "float64",
        "storage": "external",
    }
    assert [name for name, _ in read_spy] == ["/inside"]
    if raw_exists:
        assert os.stat(tmp_path / "raw.bin").st_atime_ns == before


def test_virtual_dataset_is_not_read(tmp_path, read_spy):
    _h5(tmp_path / "source.h5", data=np.arange(4.0))
    layout = h5py.VirtualLayout(shape=(4,), dtype="<f8")
    layout[:] = h5py.VirtualSource("source.h5", "data", shape=(4,))
    with h5py.File(tmp_path / "main.h5", "w") as handle:
        handle.create_virtual_dataset("v", layout)
    nodes = _nodes(tmp_path / "main.h5")
    assert nodes["/v"] == {
        "path": "/v",
        "node": "dataset",
        "shape": [4],
        "dtype": "float64",
        "storage": "virtual",
    }
    assert read_spy == []


def test_reference_chains_stop_at_the_depth_limit(tmp_path):
    assert desc.MAX_REF_DEPTH == 8

    def fill(handle):
        loop = handle.create_dataset("loop", shape=(1, 1), dtype=h5py.ref_dtype)
        loop[0, 0] = loop.ref
        handle.create_dataset("null", shape=(1, 1), dtype=h5py.ref_dtype)

    nodes = _nodes(_mat73(tmp_path / "m.mat", fill))
    suffix = "{0}"
    for depth in range(desc.MAX_REF_DEPTH):
        assert nodes["/loop" + suffix * depth]["node"] == "cell"
    deepest = "/loop" + suffix * desc.MAX_REF_DEPTH
    assert nodes[deepest] == {"path": deepest, "node": "opaque"}
    assert deepest + suffix not in nodes
    assert (
        sum(1 for path in nodes if path.startswith("/loop")) == desc.MAX_REF_DEPTH + 1
    )
    assert nodes["/null"]["node"] == "cell"
    assert nodes["/null{0}"] == {"path": "/null{0}", "node": "opaque"}


def test_reference_depth_follows_the_constant(tmp_path, monkeypatch):
    monkeypatch.setattr(desc, "MAX_REF_DEPTH", 2)

    def fill(handle):
        loop = handle.create_dataset("loop", shape=(1, 1), dtype=h5py.ref_dtype)
        loop[0, 0] = loop.ref

    nodes = _nodes(_mat73(tmp_path / "m.mat", fill))
    assert sorted(nodes) == ["/", "/loop", "/loop{0}", "/loop{0}{0}"]
    assert nodes["/loop{0}{0}"]["node"] == "opaque"


def _one_of_each_kind(tmp_path: Path) -> list[Path]:
    paths = [_h5(tmp_path / "a.h5", x=np.arange(3.0))]
    scipy.io.savemat(tmp_path / "b.mat", {"x": np.arange(3.0)})
    paths.append(tmp_path / "b.mat")
    paths.append(
        _mat73(
            tmp_path / "c.mat", lambda handle: handle.create_dataset("x", data=[1.0])
        )
    )
    with zipfile.ZipFile(tmp_path / "d.zip", "w") as archive:
        archive.writestr("readme.txt", b"x")
    paths.append(tmp_path / "d.zip")
    np.save(tmp_path / "e.npy", np.arange(3.0))
    paths.append(tmp_path / "e.npy")
    np.savez(tmp_path / "f.npz", a=np.arange(3.0))
    paths.append(tmp_path / "f.npz")
    for name, data in (
        ("g.pkl", pickle.dumps([1, 2], protocol=4)),
        ("h.pdf", b"%PDF-1.7\n"),
        ("i.csv", b"t,x\n0,1\n"),
        ("j.bin", b"\x00\x01\x02"),
    ):
        (tmp_path / name).write_bytes(data)
        paths.append(tmp_path / name)
    return paths


def test_describing_does_not_change_the_file(tmp_path):
    paths = _one_of_each_kind(tmp_path)
    kinds = []
    for path in paths:
        before = _sha(path)
        kinds.append(describe_file(path)["kind"])
        assert _sha(path) == before
    assert kinds == [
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
    ]


def test_hdf5_is_opened_read_only_with_locking_off(tmp_path, monkeypatch):
    path = _h5(tmp_path / "a.h5", x=np.arange(3.0))
    opened = []
    real = h5py.File

    def spy(*args, **kwargs):
        opened.append((args[1:], kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(h5py, "File", spy)
    describe_file(path)
    assert opened == [(("r",), {"locking": False})]


def test_hdf5_file_is_not_written_while_open(tmp_path):
    # A file opened for writing gets its modification time changed even when nothing is written.
    path = _h5(tmp_path / "a.h5", x=np.arange(3.0))
    os.utime(path, ns=(1_000_000_000, 1_000_000_000))
    before = (os.stat(path).st_mtime_ns, _sha(path))
    os.chmod(path, 0o444)
    try:
        assert _nodes(path)["/x"]["node"] == "dataset"
    finally:
        os.chmod(path, 0o644)
    assert (os.stat(path).st_mtime_ns, _sha(path)) == before


# ----------------------------------------------------------------------------------------------
# Missing optional libraries fail loudly
# ----------------------------------------------------------------------------------------------


def test_missing_library_names_the_install_command(tmp_path, monkeypatch):
    hdf5 = _h5(tmp_path / "a.h5", x=np.arange(3.0))
    mat73 = _mat73(
        tmp_path / "c.mat", lambda handle: handle.create_dataset("x", data=[1.0])
    )
    scipy.io.savemat(tmp_path / "b.mat", {"x": np.arange(3.0)})
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "h5py", None)
        for path in (hdf5, mat73):
            with pytest.raises(ImportError, match="uv sync --group fly"):
                describe_file(path)
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "scipy", None)
        patch.setitem(sys.modules, "scipy.io", None)
        with pytest.raises(ImportError, match="uv sync --group fly"):
            describe_file(tmp_path / "b.mat")
    assert describe_file(hdf5)["kind"] == "hdf5"
    assert describe_file(tmp_path / "b.mat")["kind"] == "mat5"


# ----------------------------------------------------------------------------------------------
# Files are described as node trees: HDF5
# ----------------------------------------------------------------------------------------------


def test_node_types():
    assert desc.NODE_TYPES == (
        "dataset",
        "group",
        "struct",
        "cell",
        "link",
        "opaque",
        "text",
        "member",
        "unreadable",
    )


def test_dataset_is_described_by_shape_type_attributes_and_statistics(tmp_path):
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        dataset = handle.create_dataset(
            "g/x", data=np.array([[1.0, 2.0], [3.0, np.nan]])
        )
        dataset.attrs["units"] = "furlong"
        dataset.attrs["scale"] = -2.5
    described = describe_file(tmp_path / "a.h5")
    assert described["kind"] == "hdf5"
    nodes = {node["path"]: node for node in described["nodes"]}
    assert nodes["/g/x"] == {
        "path": "/g/x",
        "node": "dataset",
        "shape": [2, 2],
        "dtype": "float64",
        "attrs": {"scale": "-2.5", "units": "furlong"},
        "stats": {"min": "1", "max": "3", "nan": 1, "inf": 0},
    }
    assert nodes["/g"] == {"path": "/g", "node": "group"}
    assert nodes["/"] == {"path": "/", "node": "group"}
    assert [node["path"] for node in described["nodes"]] == ["/", "/g", "/g/x"]


def test_no_finite_value_gives_none(tmp_path):
    path = _h5(
        tmp_path / "a.h5",
        all_nan=np.array([np.nan, np.nan]),
        empty=np.zeros((0, 3)),
        infinite=np.array([np.inf, -np.inf, np.inf]),
    )
    nodes = _nodes(path)
    assert nodes["/all_nan"]["stats"] == {
        "min": "none",
        "max": "none",
        "nan": 2,
        "inf": 0,
    }
    assert nodes["/empty"]["stats"] == {
        "min": "none",
        "max": "none",
        "nan": 0,
        "inf": 0,
    }
    assert nodes["/empty"]["shape"] == [0, 3]
    assert nodes["/infinite"]["stats"] == {
        "min": "none",
        "max": "none",
        "nan": 0,
        "inf": 3,
    }
    for node in nodes.values():
        assert "step_min" not in node


def test_integers_are_exact_and_floats_round_trip(tmp_path):
    big = 2**62 + 1
    top = 2**64 - 1
    path = _h5(
        tmp_path / "a.h5",
        i=np.array([big, 5], dtype=np.int64),
        u=np.array([top, 0], dtype=np.uint64),
        f=np.array([0.1]),
        small=np.array([0.1], dtype=np.float32),
    )
    nodes = _nodes(path)
    assert nodes["/i"]["stats"]["max"] == str(big)
    assert nodes["/i"]["stats"]["min"] == "5"
    assert nodes["/u"]["stats"]["max"] == str(top)
    assert nodes["/u"]["step_min"] == str(-top)
    assert nodes["/i"]["step_max"] == str(5 - big)
    assert float(nodes["/f"]["stats"]["max"]) == 0.1
    assert nodes["/f"]["stats"]["max"] == format(0.1, ".17g")
    assert nodes["/small"]["stats"]["max"] == format(float(np.float32(0.1)), ".17g")
    assert nodes["/i"]["stats"]["nan"] == 0


def test_data_without_real_numeric_statistics(tmp_path):
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        handle["b"] = np.array([True, False])
        handle["c"] = np.array([1 + 2j, 3 - 1j])
        handle.create_dataset("s", data=["alpha", "beta"], dtype=h5py.string_dtype())
        handle.create_dataset("fixed", data=np.array([b"ab", b"cd"]))
    nodes = _nodes(tmp_path / "a.h5")
    assert nodes["/b"] == {
        "path": "/b",
        "node": "dataset",
        "shape": [2],
        "dtype": "bool",
    }
    assert nodes["/c"] == {
        "path": "/c",
        "node": "dataset",
        "shape": [2],
        "dtype": "complex128",
    }
    assert nodes["/s"] == {
        "path": "/s",
        "node": "dataset",
        "shape": [2],
        "dtype": "object",
    }
    assert nodes["/fixed"] == {
        "path": "/fixed",
        "node": "dataset",
        "shape": [2],
        "dtype": "bytes",
    }


def test_dtype_names_ignore_byte_order(tmp_path):
    path = _h5(tmp_path / "a.h5", x=np.array([1.5, -2.5, 4.0], dtype=">f8"))
    node = _nodes(path)["/x"]
    assert node["dtype"] == "float64"
    assert node["stats"] == {"min": "-2.5", "max": "4", "nan": 0, "inf": 0}
    assert (node["step_min"], node["step_max"]) == ("-4", "6.5")


def test_scalar_and_null_datasets(tmp_path):
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        handle["scalar"] = -2.5
        handle.create_dataset("null", data=h5py.Empty("f8"))
    nodes = _nodes(tmp_path / "a.h5")
    assert nodes["/scalar"] == {
        "path": "/scalar",
        "node": "dataset",
        "shape": [],
        "dtype": "float64",
        "stats": {"min": "-2.5", "max": "-2.5", "nan": 0, "inf": 0},
    }
    assert nodes["/null"] == {
        "path": "/null",
        "node": "dataset",
        "shape": None,
        "dtype": "float64",
    }


def test_unusual_dtypes_are_recorded_as_opaque(tmp_path):
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        handle["compound"] = np.zeros(2, dtype=[("a", "<f8"), ("b", "<i4")])
        handle.create_dataset(
            "enum", data=[0, 1], dtype=h5py.enum_dtype({"off": 0, "on": 1}, "i1")
        )
        handle.create_dataset("array", shape=(2,), dtype=np.dtype(("<f4", (3,))))
        vlen = handle.create_dataset(
            "vlen", shape=(2,), dtype=h5py.vlen_dtype(np.dtype("<i4"))
        )
        vlen[0] = [1, 2, 3]
        target = handle.create_dataset("target", data=[1.0])
        refs = handle.create_dataset("ref", shape=(2,), dtype=h5py.ref_dtype)
        refs[0] = target.ref
        handle.create_dataset("region", shape=(1,), dtype=h5py.regionref_dtype)
    nodes = _nodes(tmp_path / "a.h5")
    expected = {
        "/compound": "compound(a:float64,b:int32)",
        "/enum": "enum(int8)",
        "/array": "array(float32,[3])",
        "/vlen": "vlen(int32)",
        "/ref": "reference",
        "/region": "region_reference",
    }
    for path, text in expected.items():
        shape = [1] if path == "/region" else [2]
        assert nodes[path] == {
            "path": path,
            "node": "opaque",
            "shape": shape,
            "dtype": text,
        }
    assert "/ref{0}" not in nodes


def test_unit_like_and_fill_attributes_keep_their_names(tmp_path):
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        for name in (
            "unit",
            "Units",
            "UNITS",
            "_FillValue",
            "missing_value",
            "fill_value",
        ):
            dataset = handle.create_dataset("d_" + name, data=[1.0])
            dataset.attrs[name] = "furlong" if "nit" in name.lower() else -9999
        other = handle.create_dataset("other", data=[1.0])
        other.attrs["array"] = np.array([1.0, 2.0])
        other.attrs["empty"] = h5py.Empty("f8")
        other.attrs.create("raw", np.bytes_(b"\xff\xfe"))
        other.attrs["single"] = np.float32(0.1)
        other.attrs["count"] = np.int64(2**62 + 1)
        other.attrs["flag"] = np.bool_(True)
        other.attrs.create("label", np.bytes_(b"caf\xc3\xa9"))
        handle.attrs["title"] = "root attribute"
        one = handle.create_dataset("one_element", data=[1.0])
        one.attrs["units"] = np.array(["furlong"], dtype=h5py.string_dtype())
        one.attrs["Units"] = np.array([b"furlong"])
        one.attrs["nested"] = np.array([[2.5]])
        one.attrs["empty_array"] = np.array([], dtype=np.float64)
        latin = handle.create_dataset("latin", data=[1.0])
        latin.attrs.create("units", b"\xb5m", dtype=h5py.string_dtype(encoding="utf-8"))
        latin.attrs.create("fixed", np.bytes_(b"30\xb0"))
        latin.attrs["kept"] = "ok"
    nodes = _nodes(tmp_path / "a.h5")
    assert nodes["/one_element"]["attrs"] == {
        "units": "furlong",
        "Units": "furlong",
        "nested": "2.5",
    }
    assert nodes["/latin"]["attrs"] == {"kept": "ok"}
    for node in nodes.values():
        for value in node.get("attrs", {}).values():
            value.encode("utf-8")
    assert nodes["/d_unit"]["attrs"] == {"unit": "furlong"}
    assert nodes["/d_Units"]["attrs"] == {"Units": "furlong"}
    assert nodes["/d_UNITS"]["attrs"] == {"UNITS": "furlong"}
    assert nodes["/d__FillValue"]["attrs"] == {"_FillValue": "-9999"}
    assert nodes["/d_missing_value"]["attrs"] == {"missing_value": "-9999"}
    assert nodes["/d_fill_value"]["attrs"] == {"fill_value": "-9999"}
    assert nodes["/other"]["attrs"] == {
        "single": format(float(np.float32(0.1)), ".17g"),
        "count": str(2**62 + 1),
        "flag": "True",
        "label": "café",
    }
    assert nodes["/"]["attrs"] == {"title": "root attribute"}


def test_time_vector_shows_its_step(tmp_path):
    path = _h5(
        tmp_path / "a.h5",
        t=np.array([0, 2, 4, 7]),
        gaps=np.array([0.0, np.nan, 1.0, np.inf, 4.0]),
        one=np.array([5.0]),
        matrix=np.arange(6.0).reshape(2, 3),
    )
    nodes = _nodes(path)
    assert (nodes["/t"]["step_min"], nodes["/t"]["step_max"]) == ("2", "3")
    assert (nodes["/gaps"]["step_min"], nodes["/gaps"]["step_max"]) == ("1", "3")
    assert "step_min" not in nodes["/one"]
    assert "step_min" not in nodes["/matrix"]


@pytest.mark.parametrize(
    ("dtype", "values", "steps"),
    [
        (np.int8, [-128, 127, -128], ("-255", "255")),
        (np.int16, [-30000, 30000, 0], ("-30000", "60000")),
        (np.int32, [-(2**31), 2**31 - 1], (str(2**32 - 1), str(2**32 - 1))),
        (np.uint8, [255, 0, 200], ("-255", "200")),
        (np.int64, [-(2**62), 2**62], (str(2**63), str(2**63))),
        (np.uint64, [2**64 - 1, 0], (str(-(2**64 - 1)), str(-(2**64 - 1)))),
    ],
)
def test_integer_steps_are_exact_across_the_whole_range_of_the_type(
    tmp_path, dtype, values, steps
):
    array = np.array(values, dtype=dtype)
    np.save(tmp_path / "x.npy", array)
    for path in (_h5(tmp_path / "a.h5", x=array), tmp_path / "x.npy"):
        node = describe_file(path)["nodes"][-1]
        assert (node["step_min"], node["step_max"]) == steps


@pytest.mark.parametrize("shape", [(4, 1), (1, 4), (1, 4, 1)])
def test_a_vector_stored_with_unit_axes_shows_its_step(tmp_path, shape):
    values = np.array([0.0, 2.0, 4.0, 7.0])
    scipy.io.savemat(tmp_path / "v5.mat", {"t": values.reshape(shape)})

    def fill(handle):
        dataset = handle.create_dataset("t", data=values.reshape(shape).T)
        dataset.attrs.create("MATLAB_class", np.bytes_(b"double"))

    np.save(tmp_path / "t.npy", values.reshape(shape))
    paths = [
        _h5(tmp_path / "a.h5", t=values.reshape(shape)),
        _mat73(tmp_path / "v73.mat", fill),
        tmp_path / "v5.mat",
        tmp_path / "t.npy",
    ]
    for path in paths:
        node = describe_file(path)["nodes"][-1]
        assert (node["step_min"], node["step_max"]) == ("2", "3"), path.name


def test_arrays_with_two_long_axes_or_one_element_have_no_step(tmp_path):
    path = _h5(
        tmp_path / "a.h5",
        matrix=np.arange(4.0).reshape(2, 2),
        cube=np.arange(8.0).reshape(2, 1, 4),
        single=np.ones((1, 1)),
        empty=np.ones((0, 1)),
    )
    for node in _nodes(path).values():
        assert "step_min" not in node and "step_max" not in node


@pytest.mark.parametrize("values", [[0.0, -0.0], [-0.0, 0.0], [-0.0, -0.0]])
def test_negative_zero_is_reported_as_zero_whatever_the_order(tmp_path, values):
    node = _nodes(_h5(tmp_path / "a.h5", x=np.array(values)))["/x"]
    assert node["stats"] == {"min": "0", "max": "0", "nan": 0, "inf": 0}
    assert (node["step_min"], node["step_max"]) == ("0", "0")


def test_statistics_are_the_same_in_chunks(tmp_path, monkeypatch, read_spy):
    assert desc.CHUNK_ELEMENTS == 2**22
    values = np.array([[3.0, -1.0, np.nan, 8.0, 2.0, np.inf, -7.5, 0.0, 4.0, 1.0]])
    vector = np.array([0.0, 2.0, 4.0, 7.0, 7.5, 9.0, 20.0])
    cube = np.arange(24.0).reshape(2, 3, 4)
    path = _h5(tmp_path / "a.h5", x=values, t=vector, cube=cube)
    unchunked = _nodes(path)
    assert [size for _, size in read_spy] == [24, 7, 10]
    read_spy.clear()
    monkeypatch.setattr(desc, "CHUNK_ELEMENTS", 3)
    chunked = _nodes(path)
    assert chunked == unchunked
    assert chunked["/x"]["stats"] == {"min": "-7.5", "max": "8", "nan": 1, "inf": 1}
    assert (chunked["/t"]["step_min"], chunked["/t"]["step_max"]) == ("0.5", "11")
    sizes = [size for _, size in read_spy]
    assert max(sizes) <= 3
    assert sum(size for name, size in read_spy if name == "/x") == 10
    assert sum(size for name, size in read_spy if name == "/cube") == 24


def test_names_keep_their_characters(tmp_path):
    path = _h5(tmp_path / "a.h5", **{"φ": np.arange(2.0)})
    assert "/φ" in _nodes(path)


def test_one_unreadable_child_does_not_hide_its_siblings(tmp_path, monkeypatch):
    path = _h5(tmp_path / "a.h5", a=np.arange(3.0), b=np.arange(3.0), c=np.arange(3.0))
    real = desc._Hdf5Walk.dataset

    def dataset(self, dataset, node_path, depth):
        if node_path == "/b":
            raise OSError("made-up read failure")
        return real(self, dataset, node_path, depth)

    monkeypatch.setattr(desc._Hdf5Walk, "dataset", dataset)
    nodes = _nodes(path)
    assert nodes["/b"] == {"path": "/b", "node": "unreadable", "error": "OSError"}
    assert nodes["/a"]["stats"]["max"] == "2" and nodes["/c"]["stats"]["max"] == "2"


def test_a_group_whose_members_cannot_be_listed_is_recorded(tmp_path, monkeypatch):
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        handle.create_group("bad").create_dataset("x", data=[1.0])
        handle.create_group("good").create_dataset("y", data=[2.0])
    real = h5py.Group.__iter__

    def names(self):
        if self.name == "/bad":
            raise RuntimeError("made-up listing failure")
        return real(self)

    monkeypatch.setattr(h5py.Group, "__iter__", names)
    described = describe_file(tmp_path / "a.h5")["nodes"]
    by_path = [(node["path"], node["node"]) for node in described]
    assert by_path == [
        ("/", "group"),
        ("/bad", "unreadable"),
        ("/good", "group"),
        ("/good/y", "dataset"),
    ]


def test_corrupt_hdf5_is_recorded_not_raised(tmp_path):
    path = _h5(tmp_path / "a.h5", x=np.arange(100.0))
    data = path.read_bytes()
    (tmp_path / "cut.h5").write_bytes(data[: len(data) // 3])
    described = describe_file(tmp_path / "cut.h5")
    assert described["kind"] == "hdf5"
    assert [node["node"] for node in described["nodes"]] == ["unreadable"]
    assert described["nodes"][0]["path"] == "/"
    assert described["nodes"][0]["error"] == "OSError"


# ----------------------------------------------------------------------------------------------
# MATLAB v7.3
# ----------------------------------------------------------------------------------------------


def test_matlab_shapes_are_in_matlab_order(tmp_path):
    array = np.arange(6.0).reshape(2, 3)
    scipy.io.savemat(tmp_path / "v5.mat", {"x": array})

    def fill(handle):
        dataset = handle.create_dataset("x", data=array.T)  # MATLAB stores column-major
        dataset.attrs.create("MATLAB_class", np.bytes_(b"double"))

    v5 = _nodes(tmp_path / "v5.mat")["/x"]
    v73 = _nodes(_mat73(tmp_path / "v73.mat", fill))["/x"]
    for node in (v5, v73):
        assert node["shape"] == [2, 3]
        assert node["shape_order"] == "matlab"
        assert node["dtype"] == "float64"
        assert node["stats"] == {"min": "0", "max": "5", "nan": 0, "inf": 0}
    assert describe_file(tmp_path / "v73.mat")["kind"] == "mat73"
    assert "shape_order" not in _nodes(_h5(tmp_path / "plain.h5", x=array))["/x"]


def test_matlab_v73_empty_char_and_logical_arrays(tmp_path):
    def fill(handle):
        empty = handle.create_dataset("empty", data=np.array([0, 3], dtype=np.uint64))
        empty.attrs.create("MATLAB_class", np.bytes_(b"double"))
        empty.attrs.create("MATLAB_empty", np.uint8(1))
        text = handle.create_dataset(
            "text", data=np.array([[104], [105]], dtype=np.uint16)
        )
        text.attrs.create("MATLAB_class", np.bytes_(b"char"))
        text.attrs.create("MATLAB_int_decode", np.int32(2))
        flag = handle.create_dataset("flag", data=np.array([[1, 0, 1]], dtype=np.uint8))
        flag.attrs.create("MATLAB_class", np.bytes_(b"logical"))
        flag.attrs.create("MATLAB_int_decode", np.int32(1))
        plain = handle.create_dataset(
            "plain", data=np.array([[1, 0, 1]], dtype=np.uint8)
        )
        plain.attrs.create("MATLAB_class", np.bytes_(b"uint8"))
        not_empty = handle.create_dataset(
            "not_empty", data=np.array([0, 3], dtype=np.uint64)
        )
        not_empty.attrs.create("MATLAB_class", np.bytes_(b"uint64"))
        not_empty.attrs.create("MATLAB_empty", np.uint8(0))

    nodes = _nodes(_mat73(tmp_path / "m.mat", fill))
    assert nodes["/empty"] == {
        "path": "/empty",
        "node": "dataset",
        "shape": [0, 3],
        "shape_order": "matlab",
        "dtype": "float64",
        "elements": 0,
        "attrs": {"MATLAB_class": "double", "MATLAB_empty": "1"},
    }
    assert nodes["/text"] == {
        "path": "/text",
        "node": "dataset",
        "shape": [1, 2],
        "shape_order": "matlab",
        "dtype": "uint16",
        "attrs": {"MATLAB_class": "char", "MATLAB_int_decode": "2"},
    }
    assert "stats" not in nodes["/flag"]
    assert nodes["/flag"]["dtype"] == "uint8"
    assert nodes["/plain"]["stats"] == {"min": "0", "max": "1", "nan": 0, "inf": 0}
    assert nodes["/not_empty"]["shape"] == [2]
    assert "elements" not in nodes["/not_empty"]
    assert nodes["/not_empty"]["stats"]["max"] == "3"


@pytest.mark.parametrize(
    "data",
    [
        np.zeros(desc.MAX_MATLAB_DIMS + 1, dtype=np.uint64),
        np.zeros((2, 2), dtype=np.uint64),
        np.array([0.0, 3.0]),
        np.array([-1, 3], dtype=np.int64),
    ],
)
def test_matlab_empty_on_data_that_cannot_be_dimensions_is_an_ordinary_dataset(
    tmp_path, monkeypatch, data
):
    def fill(handle):
        dataset = handle.create_dataset("x", data=data)
        dataset.attrs.create("MATLAB_class", np.bytes_(b"double"))
        dataset.attrs.create("MATLAB_empty", np.uint8(1))

    path = _mat73(tmp_path / "m.mat", fill)
    reads = []
    real = desc._read_block

    def spy(dataset, selection):
        reads.append(selection)
        return real(dataset, selection)

    monkeypatch.setattr(desc, "_read_block", spy)
    node = _nodes(path)["/x"]
    assert "elements" not in node
    assert node["shape"] == list(reversed(data.shape))
    assert node["stats"]["min"] == format(float(data.min()), ".17g").split(".")[0]
    assert reads, "the data is read in bounded blocks, not whole"


def test_matlab_empty_dimensions_are_read_through_the_block_reader(tmp_path, read_spy):
    def fill(handle):
        dataset = handle.create_dataset("e", data=np.array([0, 3], dtype=np.uint64))
        dataset.attrs.create("MATLAB_empty", np.uint8(1))

    assert _nodes(_mat73(tmp_path / "m.mat", fill))["/e"]["shape"] == [0, 3]
    assert read_spy == [("/e", 2)]


def test_matlab_v73_references_are_shown_as_cells(tmp_path):
    def fill(handle):
        refs = handle.create_group("#refs#")
        a = refs.create_dataset("a", data=np.arange(6.0).reshape(3, 2))
        a.attrs.create("MATLAB_class", np.bytes_(b"double"))
        b = refs.create_dataset("b", data=np.arange(4.0).reshape(1, 4))
        cell = handle.create_dataset("c", shape=(2, 1), dtype=h5py.ref_dtype)
        cell[0, 0] = a.ref
        cell[1, 0] = b.ref
        cell.attrs.create("MATLAB_class", np.bytes_(b"cell"))
        empty = handle.create_dataset("none", shape=(0, 0), dtype=h5py.ref_dtype)
        empty.attrs.create("MATLAB_class", np.bytes_(b"cell"))
        group = refs.create_group("s")
        group["field"] = np.arange(3.0).reshape(3, 1)
        one = handle.create_dataset("one", shape=(1, 1), dtype=h5py.ref_dtype)
        one[0, 0] = group.ref

    nodes = _nodes(_mat73(tmp_path / "m.mat", fill))
    assert not [path for path in nodes if path.startswith("/#refs#")]
    assert nodes["/c"] == {
        "path": "/c",
        "node": "cell",
        "shape": [1, 2],
        "shape_order": "matlab",
        "elements": 2,
        "sampled": True,
        "attrs": {"MATLAB_class": "cell"},
    }
    assert nodes["/c{0}"]["node"] == "dataset"
    assert nodes["/c{0}"]["shape"] == [2, 3]
    assert nodes["/c{0}"]["stats"]["max"] == "5"
    assert nodes["/none"]["elements"] == 0
    assert "/none{0}" not in nodes
    assert "elements" not in nodes["/one"]
    assert nodes["/one{0}"]["node"] == "group"
    assert nodes["/one{0}/field"]["shape"] == [1, 3]


def test_refs_group_is_hidden_only_in_matlab_files(tmp_path):
    with h5py.File(tmp_path / "plain.h5", "w") as handle:
        handle["#refs#/a"] = np.arange(2.0)
    assert "/#refs#/a" in _nodes(tmp_path / "plain.h5")


# ----------------------------------------------------------------------------------------------
# MATLAB v5
# ----------------------------------------------------------------------------------------------


def test_matlab_v5_variables(tmp_path, monkeypatch):
    cell = np.empty((1, 2), dtype=object)
    cell[0, 0] = np.arange(4.0).reshape(2, 2)
    cell[0, 1] = np.array([[9.0]])
    scipy.io.savemat(
        tmp_path / "m.mat",
        {
            "a": np.array([[1.0, 2.0, 3.0], [4.0, 5.0, np.nan]]),
            "s": {
                "force": np.arange(6.0).reshape(3, 2),
                "t": np.array([[0.0, 0.5, 1.5]]),
            },
            "c": cell,
            "label": "hello",
            "flag": np.array([[True, False]]),
            "z": np.array([[1 + 2j]]),
        },
    )
    real = scipy.io.loadmat

    def with_extras(*args, **kwargs):
        loaded = real(*args, **kwargs)
        loaded["handle"] = MatlabFunction(np.zeros((1, 1), dtype=object))
        loaded["__header_extra"] = np.arange(3.0)
        return loaded

    monkeypatch.setattr(scipy.io, "loadmat", with_extras)
    described = describe_file(tmp_path / "m.mat")
    assert described["kind"] == "mat5"
    nodes = {node["path"]: node for node in described["nodes"]}
    assert not [path for path in nodes if path.startswith("/__")]
    assert nodes["/a"] == {
        "path": "/a",
        "node": "dataset",
        "shape": [2, 3],
        "shape_order": "matlab",
        "dtype": "float64",
        "stats": {"min": "1", "max": "5", "nan": 1, "inf": 0},
    }
    assert nodes["/s"] == {
        "path": "/s",
        "node": "struct",
        "shape": [1, 1],
        "shape_order": "matlab",
    }
    assert nodes["/s/force"]["shape"] == [3, 2]
    assert nodes["/s/t"]["shape"] == [1, 3]
    assert nodes["/c"] == {
        "path": "/c",
        "node": "cell",
        "shape": [1, 2],
        "shape_order": "matlab",
        "elements": 2,
        "sampled": True,
    }
    assert nodes["/c{0}"]["shape"] == [2, 2]
    assert nodes["/c{0}"]["stats"]["max"] == "3"
    assert nodes["/handle"] == {"path": "/handle", "node": "opaque"}
    assert nodes["/label"] == {
        "path": "/label",
        "node": "dataset",
        "shape": [1, 5],
        "shape_order": "matlab",
        "dtype": "str",
    }
    assert nodes["/flag"]["dtype"] == "bool"
    assert "stats" not in nodes["/flag"]
    assert nodes["/z"] == {
        "path": "/z",
        "node": "dataset",
        "shape": [1, 1],
        "shape_order": "matlab",
        "dtype": "complex128",
    }
    assert sorted(nodes) == [
        "/a",
        "/c",
        "/c{0}",
        "/flag",
        "/handle",
        "/label",
        "/s",
        "/s/force",
        "/s/t",
        "/z",
    ]


def test_matlab_v5_dtype_is_the_matlab_class_not_the_storage_type(tmp_path):
    # MATLAB stores a double array of small integers as uint8. Build one by saving a uint8 array
    # uncompressed and changing its array class from uint8 (9) to double (6).
    scipy.io.savemat(
        tmp_path / "m.mat",
        {"x": np.array([[1, 2, 3]], dtype=np.uint8)},
        do_compression=False,
    )
    data = bytearray((tmp_path / "m.mat").read_bytes())
    assert data[144] == 9
    data[144] = 6
    (tmp_path / "m.mat").write_bytes(bytes(data))
    assert scipy.io.loadmat(tmp_path / "m.mat")["x"].dtype == np.uint8
    node = _nodes(tmp_path / "m.mat")["/x"]
    assert node["dtype"] == "float64"
    assert node["stats"] == {"min": "1", "max": "3", "nan": 0, "inf": 0}


def test_only_element_zero_of_a_struct_array_is_described(tmp_path):
    structs = np.zeros((1, 3), dtype=[("f", object), ("g", object)])
    for index, length in enumerate((2, 5, 7)):
        structs[0, index]["f"] = np.arange(float(length)).reshape(1, length)
        structs[0, index]["g"] = np.array([[float(index)]])
    scipy.io.savemat(tmp_path / "m.mat", {"s": structs})
    nodes = _nodes(tmp_path / "m.mat")
    assert nodes["/s"] == {
        "path": "/s",
        "node": "struct",
        "shape": [1, 3],
        "shape_order": "matlab",
        "elements": 3,
        "sampled": True,
    }
    assert nodes["/s/f"]["shape"] == [1, 2]
    assert nodes["/s/g"]["stats"]["max"] == "0"
    assert sorted(nodes) == ["/s", "/s/f", "/s/g"]


def test_empty_and_sparse_matlab_data(tmp_path):
    scipy.io.savemat(
        tmp_path / "m.mat",
        {
            "es": np.zeros((0, 0), dtype=[("f", object)]),
            "ec": np.empty((0, 0), dtype=object),
            "sp": scipy.sparse.csc_matrix(
                np.array([[0.0, 1.5], [0.0, 0.0], [2.5, 0.0]])
            ),
        },
    )
    nodes = _nodes(tmp_path / "m.mat")
    assert nodes["/es"]["elements"] == 0
    assert nodes["/ec"]["elements"] == 0
    assert {nodes["/es"]["node"], nodes["/ec"]["node"]} <= {"struct", "cell", "dataset"}
    assert nodes["/sp"] == {
        "path": "/sp",
        "node": "dataset",
        "shape": [3, 2],
        "shape_order": "matlab",
        "dtype": "float64",
        "sparse": True,
    }
    assert sorted(nodes) == ["/ec", "/es", "/sp"]


def test_truncated_matlab_v5_is_recorded_not_raised(tmp_path):
    scipy.io.savemat(tmp_path / "m.mat", {"x": np.arange(1000.0)})
    data = (tmp_path / "m.mat").read_bytes()
    (tmp_path / "cut.mat").write_bytes(data[:300])
    described = describe_file(tmp_path / "cut.mat")
    assert described["kind"] == "mat5"
    assert [node["node"] for node in described["nodes"]] == ["unreadable"]
    assert described["nodes"][0]["error"]


# ----------------------------------------------------------------------------------------------
# npy and text
# ----------------------------------------------------------------------------------------------


def test_numeric_npy(tmp_path, monkeypatch):
    np.save(tmp_path / "f.npy", np.asfortranarray(np.arange(6.0).reshape(2, 3) - 2.5))
    np.save(tmp_path / "s.npy", np.float64(-2.5))
    np.save(tmp_path / "v.npy", np.array([0, 2, 4, 7], dtype=">i4"))
    np.save(tmp_path / "e.npy", np.zeros((0, 3)))
    np.save(tmp_path / "t.npy", np.array(["ab", "cde"]))
    np.save(tmp_path / "r.npy", np.zeros(2, dtype=[("a", "<f8"), ("b", "<i4")]))
    _refuse_load(monkeypatch)
    assert describe_file(tmp_path / "f.npy") == {
        "kind": "npy",
        "nodes": [
            {
                "path": "/",
                "node": "dataset",
                "shape": [2, 3],
                "dtype": "float64",
                "stats": {"min": "-2.5", "max": "2.5", "nan": 0, "inf": 0},
            }
        ],
    }
    assert describe_file(tmp_path / "s.npy")["nodes"] == [
        {
            "path": "/",
            "node": "dataset",
            "shape": [],
            "dtype": "float64",
            "stats": {"min": "-2.5", "max": "-2.5", "nan": 0, "inf": 0},
        }
    ]
    vector = describe_file(tmp_path / "v.npy")["nodes"][0]
    assert vector["dtype"] == "int32"
    assert (vector["stats"]["max"], vector["step_min"], vector["step_max"]) == (
        "7",
        "2",
        "3",
    )
    assert describe_file(tmp_path / "e.npy")["nodes"][0]["stats"]["min"] == "none"
    assert describe_file(tmp_path / "t.npy")["nodes"] == [
        {"path": "/", "node": "dataset", "shape": [2], "dtype": "str"}
    ]
    assert describe_file(tmp_path / "r.npy")["nodes"][0]["node"] == "opaque"


def test_npy_statistics_are_read_in_chunks(tmp_path, monkeypatch):
    values = np.array([3.0, -1.0, np.nan, 8.0, 2.0, np.inf, -7.5])
    np.save(tmp_path / "x.npy", values)
    whole = describe_file(tmp_path / "x.npy")
    monkeypatch.setattr(desc, "CHUNK_ELEMENTS", 2)
    counts = []
    real = np.fromfile

    def spy(*args, **kwargs):
        counts.append(kwargs["count"])
        return real(*args, **kwargs)

    monkeypatch.setattr(np, "fromfile", spy)
    assert describe_file(tmp_path / "x.npy") == whole
    assert counts == [2, 2, 2, 1]


def test_text_file(tmp_path):
    first = "é" + "x" * 200
    content = "﻿" + first + "\r\nsecond\r\nthird"
    (tmp_path / "t.txt").write_bytes(content.encode("utf-8"))
    assert describe_file(tmp_path / "t.txt") == {
        "kind": "text",
        "nodes": [
            {
                "path": "/",
                "node": "text",
                "attrs": {"first_line": first[:200], "lines": "3"},
            }
        ],
    }
    (tmp_path / "u.txt").write_bytes(b"a,b\r\n1,2\r\n")
    assert describe_file(tmp_path / "u.txt")["nodes"][0]["attrs"] == {
        "first_line": "a,b",
        "lines": "2",
    }


def test_corrupt_npy_is_recorded_not_raised(tmp_path):
    np.save(tmp_path / "x.npy", np.arange(100.0))
    data = (tmp_path / "x.npy").read_bytes()
    (tmp_path / "cut.npy").write_bytes(data[:-80])
    assert describe_file(tmp_path / "cut.npy") == {
        "kind": "npy",
        "nodes": [{"path": "/", "node": "unreadable", "error": "ValueError"}],
    }
    (tmp_path / "header.npy").write_bytes(data[:20])
    nodes = describe_file(tmp_path / "header.npy")["nodes"]
    assert [node["node"] for node in nodes] == ["unreadable"]


@pytest.mark.parametrize(
    "shape",
    ["(4294967296, 4294967296)", "(-1,)", "(2, -3)", "(9223372036854775807, 3)"],
)
def test_npy_header_that_promises_impossible_data_is_unreadable(tmp_path, shape):
    header = "{'descr': '<f8', 'fortran_order': False, 'shape': " + shape + ", }"
    padded = header.ljust(117) + "\n"
    body = b"\x93NUMPY\x01\x00" + len(padded).to_bytes(2, "little") + padded.encode()
    (tmp_path / "x.npy").write_bytes(body + bytes(8))
    assert describe_file(tmp_path / "x.npy") == {
        "kind": "npy",
        "nodes": [{"path": "/", "node": "unreadable", "error": "ValueError"}],
    }


def test_a_sparse_matlab_v5_matrix_is_within_the_load_budget(tmp_path):
    sparse = scipy.sparse.csc_matrix(
        ([1.5, 2.5], ([0, 99_999], [0, 99_999])), shape=(100_000, 100_000)
    )
    scipy.io.savemat(tmp_path / "s.mat", {"S": sparse, "v": np.arange(3)})
    nodes = _nodes(tmp_path / "s.mat")
    assert sorted(nodes) == ["/S", "/v"]
    assert all(node["node"] != "unreadable" for node in nodes.values())


def test_the_matlab_v5_budget_counts_the_bytes_the_file_declares(tmp_path):
    variables = {"x": np.zeros(100_000, dtype=np.uint8), "y": np.zeros(24)}
    scipy.io.savemat(tmp_path / "plain.mat", variables, do_compression=False)
    scipy.io.savemat(tmp_path / "packed.mat", variables, do_compression=True)
    declared = (tmp_path / "plain.mat").stat().st_size - 128
    assert (tmp_path / "packed.mat").stat().st_size < declared // 10
    assert desc._mat5_declared_bytes(tmp_path / "plain.mat") == declared
    assert desc._mat5_declared_bytes(tmp_path / "packed.mat") == declared


def test_the_matlab_v5_budget_inflates_only_the_start_of_each_variable(
    tmp_path, monkeypatch
):
    scipy.io.savemat(
        tmp_path / "packed.mat",
        {"x": np.zeros(1_000_000, dtype=np.uint8)},
        do_compression=True,
    )
    import zlib

    inflated = []
    fed = []
    real = zlib.decompressobj

    class Spy:
        def __init__(self):
            self._real = real()

        @property
        def eof(self):
            return self._real.eof

        def decompress(self, data, max_length=0):
            out = self._real.decompress(data, max_length)
            inflated.append(len(out))
            fed.append(len(data))
            return out

    monkeypatch.setattr(zlib, "decompressobj", Spy)
    assert desc._mat5_declared_bytes(tmp_path / "packed.mat") > 1_000_000
    assert sum(inflated) == 8
    assert 0 < max(fed) <= 64 and sum(fed) < 1000


def test_matlab_v5_file_over_the_byte_budget_is_not_loaded(tmp_path, monkeypatch):
    scipy.io.savemat(
        tmp_path / "big.mat",
        {"x": np.zeros(1000, dtype=np.uint8), "y": np.zeros(24)},
        do_compression=True,
    )
    declared = desc._mat5_declared_bytes(tmp_path / "big.mat")
    calls = []
    for name in ("loadmat", "whosmat"):
        real = getattr(scipy.io, name)
        monkeypatch.setattr(
            scipy.io,
            name,
            lambda *a, _real=real, _name=name, **k: (
                calls.append(_name) or _real(*a, **k)
            ),
        )
    monkeypatch.setattr(desc, "MAX_MAT5_BYTES", declared - 1)
    assert describe_file(tmp_path / "big.mat") == {
        "kind": "mat5",
        "nodes": [{"path": "/", "node": "unreadable", "error": "TooLargeToLoad"}],
    }
    assert calls == []
    monkeypatch.setattr(desc, "MAX_MAT5_BYTES", declared)
    assert sorted(_nodes(tmp_path / "big.mat")) == ["/x", "/y"]
    assert calls == ["loadmat", "loadmat"]


def test_a_matlab_v5_file_cut_short_is_unreadable_not_raised(tmp_path):
    scipy.io.savemat(tmp_path / "m.mat", {"x": np.arange(100.0)})
    data = (tmp_path / "m.mat").read_bytes()
    for cut in (129, 135, 140, len(data) - 5):
        (tmp_path / "cut.mat").write_bytes(data[:cut])
        described = describe_file(tmp_path / "cut.mat")
        assert [node["node"] for node in described["nodes"]] == ["unreadable"], cut


def test_a_step_too_large_for_a_float_is_left_out(tmp_path, recwarn):
    from mosquito_cfd.fly import inventory

    np.save(tmp_path / "wide.npy", np.array([-1.7e308, 1.7e308, -1.7e308]))
    described = describe_file(tmp_path / "wide.npy")
    (node,) = described["nodes"]
    assert float(node["stats"]["min"]) == -1.7e308
    assert float(node["stats"]["max"]) == 1.7e308
    assert "step_min" not in node and "step_max" not in node
    assert inventory.node_problems(described["nodes"], "wide") == []
    assert [str(w.message) for w in recwarn.list] == []
    # One step that overflows hides the others too.
    np.save(tmp_path / "mixed.npy", np.array([-1.7e308, 1.7e308, 1.7e308, 1.0e308]))
    (node,) = describe_file(tmp_path / "mixed.npy")["nodes"]
    assert "step_min" not in node and "step_max" not in node
    np.save(tmp_path / "ok.npy", np.array([0.0, 1.0, 3.0]))
    (node,) = describe_file(tmp_path / "ok.npy")["nodes"]
    assert (node["step_min"], node["step_max"]) == ("1", "2")


def test_a_step_too_large_between_two_reads_is_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(desc, "CHUNK_ELEMENTS", 1)
    np.save(tmp_path / "wide.npy", np.array([-1.7e308, 1.7e308, -1.7e308]))
    (node,) = describe_file(tmp_path / "wide.npy")["nodes"]
    assert "step_min" not in node and "step_max" not in node


def test_a_group_cut_short_at_the_depth_limit_is_described_in_full_when_reached_sooner(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(desc, "MAX_REF_DEPTH", 2)

    def fill(handle):
        refs = handle.create_group("#refs#")
        struct = refs.create_group("s")
        leaf = refs.create_dataset("leaf", data=np.arange(3.0))
        inner = struct.create_dataset("c", shape=(1, 1), dtype=h5py.ref_dtype)
        inner[0, 0] = leaf.ref
        hop = refs.create_dataset("hop", shape=(1, 1), dtype=h5py.ref_dtype)
        hop[0, 0] = struct.ref
        deep = handle.create_dataset("aa_deep", shape=(1, 1), dtype=h5py.ref_dtype)
        deep[0, 0] = hop.ref
        shallow = handle.create_dataset(
            "zz_shallow", shape=(1, 1), dtype=h5py.ref_dtype
        )
        shallow[0, 0] = struct.ref

    nodes = _nodes(_mat73(tmp_path / "m.mat", fill))
    # Two references deep the struct's cell is at the limit and is not followed.
    assert nodes["/aa_deep{0}{0}"]["node"] == "group"
    assert nodes["/aa_deep{0}{0}/c"] == {"path": "/aa_deep{0}{0}/c", "node": "opaque"}
    # One reference deep the same struct is described in full, not linked to the cut copy.
    assert nodes["/zz_shallow{0}"]["node"] == "group"
    assert nodes["/zz_shallow{0}/c"]["node"] == "cell"
    assert nodes["/zz_shallow{0}/c{0}"]["node"] == "dataset"


def test_a_group_reached_again_no_sooner_is_a_link(tmp_path):
    def fill(handle):
        refs = handle.create_group("#refs#")
        struct = refs.create_group("s")
        struct.create_dataset("v", data=np.arange(3.0))
        for name in ("c1", "c2"):
            cell = handle.create_dataset(name, shape=(1, 1), dtype=h5py.ref_dtype)
            cell[0, 0] = struct.ref

    nodes = _nodes(_mat73(tmp_path / "m.mat", fill))
    assert nodes["/c1{0}"]["node"] == "group"
    assert nodes["/c2{0}"] == {"path": "/c2{0}", "node": "link", "link": "hard:/c1{0}"}


@pytest.mark.parametrize("seed", range(5))
def test_a_compressed_matlab_v5_variable_of_any_content_is_counted(tmp_path, seed):
    rng = np.random.default_rng(seed)
    variables = {"a": rng.random(20_000), "b": rng.integers(0, 9, 5000)}
    scipy.io.savemat(tmp_path / "plain.mat", variables, do_compression=False)
    scipy.io.savemat(tmp_path / "packed.mat", variables, do_compression=True)
    declared = (tmp_path / "plain.mat").stat().st_size - 128
    assert desc._mat5_declared_bytes(tmp_path / "packed.mat") == declared
    nodes = _nodes(tmp_path / "packed.mat")
    assert sorted(nodes) == ["/a", "/b"]
    assert nodes["/a"]["node"] == "dataset"


def test_the_tag_of_a_compressed_variable_is_found_however_far_into_the_stream(
    tmp_path, monkeypatch
):
    import struct
    import zlib

    scipy.io.savemat(tmp_path / "plain.mat", {"x": np.arange(50.0)})
    data = (tmp_path / "plain.mat").read_bytes()
    element = data[128:]
    # A zlib stream written by hand: 60 empty stored blocks (300 bytes that inflate to
    # nothing), then the element in one final stored block, then its checksum.
    assert len(element) < 65536
    stream = (
        b"\x78\x01"
        + b"\x00\x00\x00\xff\xff" * 60
        + b"\x01"
        + struct.pack("<HH", len(element), len(element) ^ 0xFFFF)
        + element
        + struct.pack(">I", zlib.adler32(element))
    )
    assert zlib.decompress(stream) == element
    assert len(zlib.decompressobj().decompress(stream[:64])) == 0
    packed = data[:128] + struct.pack("<II", 15, len(stream)) + stream
    (tmp_path / "slow.mat").write_bytes(packed)
    assert desc._mat5_declared_bytes(tmp_path / "slow.mat") == len(element)
    assert sorted(_nodes(tmp_path / "slow.mat")) == ["/x"]
    # A stream that never yields a tag is unreadable, and is read no further than it runs.
    empty = zlib.compress(b"abc")
    (tmp_path / "none.mat").write_bytes(
        data[:128] + struct.pack("<II", 15, len(empty)) + empty
    )
    assert [n["node"] for n in describe_file(tmp_path / "none.mat")["nodes"]] == [
        "unreadable"
    ]


# ----------------------------------------------------------------------------------------------
# Guarded openers (fly-data-loaders: "Loaders read only verified files, through the guarded
# openers, executing nothing")
# ----------------------------------------------------------------------------------------------


@pytest.fixture
def loadmat_calls(monkeypatch) -> list:
    calls = []
    real = scipy.io.loadmat

    def spy(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(scipy.io, "loadmat", spy)
    return calls


def test_open_mat5_loads_a_matlab_v5_file(tmp_path, loadmat_calls):
    scipy.io.savemat(tmp_path / "m.mat", {"x": np.arange(3.0)})
    variables = desc.open_mat5(tmp_path / "m.mat")
    np.testing.assert_array_equal(variables["x"], [[0.0, 1.0, 2.0]])
    assert len(loadmat_calls) == 1


def test_open_mat5_over_the_byte_budget_never_calls_loadmat(
    tmp_path, monkeypatch, loadmat_calls
):
    scipy.io.savemat(
        tmp_path / "big.mat", {"x": np.zeros(1000, dtype=np.uint8)}, do_compression=True
    )
    declared = desc._mat5_declared_bytes(tmp_path / "big.mat")
    monkeypatch.setattr(desc, "MAX_MAT5_BYTES", declared - 1)
    with pytest.raises(desc.TooLargeToLoad, match=r"big\.mat"):
        desc.open_mat5(tmp_path / "big.mat")
    assert loadmat_calls == []
    monkeypatch.setattr(desc, "MAX_MAT5_BYTES", declared)
    assert "x" in desc.open_mat5(tmp_path / "big.mat")
    assert len(loadmat_calls) == 1


def _hdf5_fill(handle) -> None:
    handle["x"] = np.arange(3.0)


@pytest.mark.parametrize("kind", ["mat73", "hdf5", "npy", "text"])
def test_open_mat5_refuses_any_other_kind(tmp_path, loadmat_calls, kind):
    path = tmp_path / "f.mat"
    if kind == "mat73":
        _mat73(path, _hdf5_fill)
    elif kind == "hdf5":
        _h5(path, x=np.arange(3.0))
    elif kind == "npy":
        path.write_bytes(_npy_bytes(np.arange(3.0)))
    else:
        path.write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match=rf"f\.mat.*\b{kind}\b.*open_hdf5"):
        desc.open_mat5(path)
    assert loadmat_calls == []


def test_open_hdf5_is_read_only_without_locking(tmp_path, monkeypatch):
    path = _h5(tmp_path / "a.h5", x=np.arange(3.0))
    opened = []
    real = h5py.File

    def spy(*args, **kwargs):
        opened.append((args[1:], kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(h5py, "File", spy)
    with desc.open_hdf5(path) as handle:
        np.testing.assert_array_equal(handle.read("/x"), [0.0, 1.0, 2.0])
        assert handle.raw.mode == "r"
        with pytest.raises((OSError, ValueError, KeyError)):
            handle.raw["y"] = np.arange(2.0)
    assert opened == [(("r",), {"locking": False})]
    assert not handle.raw


def test_open_hdf5_reads_a_matlab_v73_file(tmp_path):
    path = _mat73(tmp_path / "m.mat", _hdf5_fill)
    with desc.open_hdf5(path) as handle:
        assert handle.names("/") == ["x"]
        np.testing.assert_array_equal(handle.read("/x"), [0.0, 1.0, 2.0])


@pytest.mark.parametrize("kind", ["mat5", "npy", "text"])
def test_open_hdf5_refuses_any_other_kind(tmp_path, monkeypatch, kind):
    path = tmp_path / "f.h5"
    if kind == "mat5":
        scipy.io.savemat(path, {"x": np.arange(3.0)})
    elif kind == "npy":
        path.write_bytes(_npy_bytes(np.arange(3.0)))
    else:
        path.write_text("x = 1\n", encoding="utf-8")
    opened = []
    monkeypatch.setattr(h5py, "File", lambda *a, **k: opened.append(a))
    with pytest.raises(ValueError, match=rf"f\.h5.*\b{kind}\b"):
        desc.open_hdf5(path)
    assert opened == []


def _linked_file(tmp_path: Path) -> Path:
    _h5(tmp_path / "target.h5", x=np.arange(4.0))
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        handle["data/x"] = np.arange(3.0)
        handle["data/soft"] = h5py.SoftLink("/data/x")
        handle["data/external"] = h5py.ExternalLink("target.h5", "/x")
        handle["alias"] = h5py.SoftLink("/data")
        handle["hard"] = handle["data/x"]
        values = np.arange(6, dtype="<f8")
        (tmp_path / "raw.bin").write_bytes(values.tobytes())
        handle.create_dataset(
            "stored_outside",
            shape=(6,),
            dtype="<f8",
            external=[("raw.bin", 0, values.nbytes)],
        )
    layout = h5py.VirtualLayout(shape=(4,), dtype="<f8")
    layout[:] = h5py.VirtualSource("target.h5", "x", shape=(4,))
    with h5py.File(tmp_path / "a.h5", "a") as handle:
        handle.create_virtual_dataset("virtual", layout)
    return tmp_path / "a.h5"


@pytest.mark.parametrize(
    ("node_path", "reason"),
    [
        ("/data/soft", "link"),
        ("/data/external", "link"),
        ("/alias/x", "link"),
        ("/stored_outside", "external"),
        ("/virtual", "virtual"),
        ("/data/missing", "missing"),
        ("/data", "not a dataset"),
        ("/data/x/deeper", "not a group"),
    ],
)
def test_open_hdf5_refuses_links_and_storage_outside_the_file(
    tmp_path, monkeypatch, node_path, reason
):
    path = _linked_file(tmp_path)
    reads = []
    real_getitem = h5py.Dataset.__getitem__
    monkeypatch.setattr(
        h5py.Dataset,
        "__getitem__",
        lambda self, key: reads.append(self.name) or real_getitem(self, key),
    )
    with desc.open_hdf5(path) as handle:
        with pytest.raises(ValueError, match=rf"a\.h5.*{node_path}.*{reason}"):
            handle.read(node_path)
    assert reads == []


def test_open_hdf5_reads_a_hard_link_and_lists_names_without_following(tmp_path):
    path = _linked_file(tmp_path)
    with desc.open_hdf5(path) as handle:
        np.testing.assert_array_equal(handle.read("/hard"), [0.0, 1.0, 2.0])
        assert handle.names("/data") == ["external", "soft", "x"]
        with pytest.raises(ValueError, match=r"/alias.*link"):
            handle.names("/alias")


def test_open_hdf5_read_owns_its_data(tmp_path):
    path = _h5(tmp_path / "a.h5", x=np.arange(3.0))
    with desc.open_hdf5(path) as handle:
        first = handle.read("/x")
    assert first.flags.owndata
    first[0] = 7.0
    with desc.open_hdf5(path) as handle:
        assert handle.read("/x")[0] == 0.0


def test_open_hdf5_reads_a_scalar_dataset_as_a_zero_d_array(tmp_path):
    path = _h5(tmp_path / "a.h5", rate=np.float64(2.5))
    with desc.open_hdf5(path) as handle:
        value = handle.read("/rate")
    assert isinstance(value, np.ndarray)
    assert value.shape == ()
    assert value.flags.owndata
    assert value == 2.5


def test_open_hdf5_refuses_a_dataset_over_the_read_budget_before_reading(
    tmp_path, monkeypatch
):
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        handle.create_dataset(
            "huge", shape=(2**37,), dtype="<f8", chunks=(1024,), compression="gzip"
        )
        handle["small"] = np.arange(4, dtype="<f8")
    reads = []
    real_getitem = h5py.Dataset.__getitem__
    monkeypatch.setattr(
        h5py.Dataset,
        "__getitem__",
        lambda self, key: reads.append(self.name) or real_getitem(self, key),
    )
    with desc.open_hdf5(tmp_path / "a.h5") as handle:
        with pytest.raises(desc.TooLargeToLoad, match=r"a\.h5: /huge declares"):
            handle.read("/huge")
        monkeypatch.setattr(desc, "MAX_HDF5_READ_BYTES", 32)
        assert handle.read("/small").shape == (4,)
        monkeypatch.setattr(desc, "MAX_HDF5_READ_BYTES", 31)
        with pytest.raises(desc.TooLargeToLoad, match="/small declares 32 bytes"):
            handle.read("/small")
    assert reads == ["/small"]


def test_open_hdf5_refuses_object_references(tmp_path):
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        target = handle.create_dataset("x", data=np.arange(3.0))
        references = handle.create_dataset("refs", (1,), dtype=h5py.ref_dtype)
        references[0] = target.ref
    with desc.open_hdf5(tmp_path / "a.h5") as handle:
        with pytest.raises(ValueError, match=r"/refs.*object references"):
            handle.read("/refs")


@pytest.mark.parametrize("node_path", ["/g/./x", "/g/../g/x"])
def test_open_hdf5_refuses_a_relative_part(tmp_path, node_path):
    with h5py.File(tmp_path / "a.h5", "w") as handle:
        handle["g/x"] = np.arange(3.0)
    with desc.open_hdf5(tmp_path / "a.h5") as handle:
        with pytest.raises(ValueError, match=r"a\.h5.*relative part"):
            handle.read(node_path)


def test_open_hdf5_reads_each_dataset_with_one_copy(tmp_path, monkeypatch):
    path = _h5(tmp_path / "a.h5", x=np.arange(3.0))
    copies = []
    real_array = np.array
    monkeypatch.setattr(
        desc.np, "array", lambda *a, **k: copies.append(1) or real_array(*a, **k)
    )
    with desc.open_hdf5(path) as handle:
        value = handle.read("/x")
    assert copies == []
    assert value.flags.owndata


def test_open_hdf5_copies_what_the_reader_returns_as_a_view(tmp_path, monkeypatch):
    # h5py returns arrays that own their data; should a reader return a view, read still
    # returns an array that owns its data.
    path = _h5(tmp_path / "a.h5", x=np.arange(3.0))
    base = np.arange(6.0)
    monkeypatch.setattr(h5py.Dataset, "__getitem__", lambda self, key: base[:3])
    with desc.open_hdf5(path) as handle:
        value = handle.read("/x")
    assert value.flags.owndata and value.base is None
    value[0] = 9.0
    assert base[0] == 0.0
