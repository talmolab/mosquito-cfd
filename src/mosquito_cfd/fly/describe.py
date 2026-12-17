"""Describe downloaded files as trees of nodes, without running or following anything in them.

A description holds names, shapes, types, stated attributes and summary statistics only. Pickle,
PDF, zip and unknown files are never opened; links, external storage and virtual datasets are
recorded, never followed; MATLAB v7.3 references are followed to a bounded depth. h5py and scipy
are imported when a describer needs them, not when this module is imported.
"""

from __future__ import annotations

import itertools
import math
import struct
import warnings
import zipfile
import zlib
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from mosquito_cfd.fly.identify import identify

CHUNK_ELEMENTS = 2**22
MAX_REF_DEPTH = 8
# A MATLAB v7.3 empty array stores its dimensions as data. More entries than this are not
# dimensions, so the dataset is described as ordinary data and never read whole.
MAX_MATLAB_DIMS = 32
# A MATLAB v5 file is loaded whole by scipy. The tag of each variable is read first, and a
# file whose variables declare more bytes than this, once inflated, is not loaded.
MAX_MAT5_BYTES = 2**31
# A dataset read through ``GuardedHdf5.read`` is held whole; one declaring more bytes than this
# is refused before it is read.
MAX_HDF5_READ_BYTES = 2**31
_MAT5_HEADER_BYTES = 128
_MAT5_COMPRESSED = 15
_MAT5_FEED_BYTES = 64


class TooLargeToLoad(ValueError):
    """A file that would have to be loaded whole declares more data than the budget allows."""


NODE_TYPES = (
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

_FIRST_LINE_CHARS = 200
_TEXT_CHUNK_BYTES = 1024 * 1024
_INSTALL_HINT = "it is in the fly dependency group: run `uv sync --group fly`"

# MATLAB class names of numeric arrays, as numpy dtype names (for arrays stored without data).
_MATLAB_CLASS_DTYPES = {
    "double": "float64",
    "single": "float32",
    "logical": "bool",
    **{
        f"{sign}int{bits}": f"{sign}int{bits}"
        for sign in ("", "u")
        for bits in (8, 16, 32, 64)
    },
}


def _import_h5py():
    try:
        import h5py
    except ImportError as error:
        raise ImportError(
            f"h5py is needed to describe HDF5 files; {_INSTALL_HINT}"
        ) from error
    return h5py


def _import_scipy_io():
    try:
        import scipy.io
        import scipy.io.matlab
        import scipy.sparse
    except ImportError as error:
        raise ImportError(
            f"scipy is needed to describe MATLAB v5 files; {_INSTALL_HINT}"
        ) from error
    import scipy

    return scipy


def _unreadable(path: str, error: BaseException) -> dict:
    return {"path": path, "node": "unreadable", "error": type(error).__name__}


def format_value(value: object) -> str:
    """Format a scalar as text: integers as exact decimals, floats with ``.17g``.

    Args:
        value: A Python or numpy bool, integer or float.
    """
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    return format(float(value), ".17g")


def _dtype_name(dtype: np.dtype) -> str:
    """Return the numpy dtype name without byte order or string length.

    Args:
        dtype: A numpy dtype.
    """
    if dtype.kind == "S":
        return "bytes"
    if dtype.kind == "U":
        return "str"
    return dtype.name


def _is_real_numeric(dtype: np.dtype) -> bool:
    return dtype.kind in "iuf" and dtype.names is None and dtype.subdtype is None


class _Stats:
    """Running statistics of a real numeric array fed in bounded chunks, in order."""

    def __init__(self, dtype: np.dtype, steps: bool) -> None:
        self._integer = dtype.kind in "iu"
        self._steps = steps
        self._step_overflow = False
        self._min = None
        self._max = None
        self._nan = 0
        self._inf = 0
        self._last = None
        self._step_min = None
        self._step_max = None

    def add(self, block: np.ndarray) -> None:
        flat = np.asarray(block).reshape(-1)
        if flat.size == 0:
            return
        if self._integer:
            finite = flat
        else:
            self._nan += int(np.count_nonzero(np.isnan(flat)))
            self._inf += int(np.count_nonzero(np.isinf(flat)))
            finite = flat[np.isfinite(flat)]
        if finite.size == 0:
            return
        low = self._scalar(finite.min())
        high = self._scalar(finite.max())
        self._min = low if self._min is None else min(self._min, low)
        self._max = high if self._max is None else max(self._max, high)
        if self._steps:
            self._add_steps(finite, low, high)

    def _scalar(self, value):
        # Adding zero turns a negative zero into zero, so the text does not depend on which of
        # two equal zeros a reduction happens to return.
        return int(value) if self._integer else float(value) + 0.0

    def _add_steps(self, finite: np.ndarray, low, high) -> None:
        if self._last is not None:
            self._note_step(self._scalar(finite[0]) - self._last)
        if finite.size > 1:
            if not self._integer:
                # Two finite values can lie further apart than a float can hold.
                with np.errstate(over="ignore"):
                    steps = np.diff(finite.astype(np.float64))
                self._note_step(float(steps.min()) + 0.0)
                self._note_step(float(steps.max()) + 0.0)
            elif finite.dtype.itemsize < 8:
                # Every narrower integer fits in int64, and so does every difference.
                steps = np.diff(finite.astype(np.int64))
                self._note_step(int(steps.min()))
                self._note_step(int(steps.max()))
            elif high - low < 2**62:
                # Shift by the least value so the differences are exact in int64. The shifted
                # values lie in [0, 2**62), so the subtraction cannot wrap in a 64-bit type.
                shifted = (finite - finite.dtype.type(low)).astype(np.int64)
                steps = np.diff(shifted)
                self._note_step(int(steps.min()))
                self._note_step(int(steps.max()))
            else:
                values = [int(v) for v in finite]
                for before, after in itertools.pairwise(values):
                    self._note_step(after - before)
        self._last = self._scalar(finite[-1])

    def _note_step(self, step) -> None:
        if not self._integer and not math.isfinite(step):
            self._step_overflow = True
            return
        self._step_min = step if self._step_min is None else min(self._step_min, step)
        self._step_max = step if self._step_max is None else max(self._step_max, step)

    def fields(self) -> dict:
        """Return the node fields: ``stats`` and, when steps were seen, the step range."""
        result: dict = {
            "stats": {
                "min": "none" if self._min is None else format_value(self._min),
                "max": "none" if self._max is None else format_value(self._max),
                "nan": self._nan,
                "inf": self._inf,
            }
        }
        # A step that overflowed has no number to print, so the step range is left out.
        if self._step_min is not None and not self._step_overflow:
            result["step_min"] = format_value(self._step_min)
            result["step_max"] = format_value(self._step_max)
        return result


def _wants_steps(shape: tuple[int, ...]) -> bool:
    """Return whether an array is a vector: one axis of two or more, every other axis one.

    Args:
        shape: The array's shape.
    """
    long_axes = [extent for extent in shape if extent != 1]
    return len(long_axes) == 1 and long_axes[0] >= 2


def _array_stats(array: np.ndarray) -> dict:
    """Return the statistics fields of an in-memory real numeric array, computed in chunks.

    Args:
        array: The array.
    """
    stats = _Stats(array.dtype, _wants_steps(array.shape))
    flat = array.reshape(-1)
    for start in range(0, flat.size, CHUNK_ELEMENTS):
        stats.add(flat[start : start + CHUNK_ELEMENTS])
    return stats.fields()


def _blocks(shape: tuple[int, ...]) -> Iterator[tuple[slice, ...]]:
    """Yield selections that cover ``shape`` in C order, each of at most ``CHUNK_ELEMENTS``.

    Args:
        shape: The dataset's shape, with at least one axis and no empty axis.
    """
    remaining = CHUNK_ELEMENTS
    sizes = [1] * len(shape)
    for axis in range(len(shape) - 1, -1, -1):
        sizes[axis] = max(1, min(shape[axis], remaining))
        remaining = remaining // shape[axis] if sizes[axis] == shape[axis] else 0
    ranges = [range(0, extent, size) for extent, size in zip(shape, sizes, strict=True)]
    for starts in itertools.product(*ranges):
        yield tuple(
            slice(start, min(start + size, extent))
            for start, size, extent in zip(starts, sizes, shape, strict=True)
        )


def _read_block(dataset, selection) -> np.ndarray:
    """Read one selection of an HDF5 dataset. Every statistics read goes through here.

    Args:
        dataset: An ``h5py.Dataset``.
        selection: A tuple of slices, or ``()`` for a scalar.
    """
    return np.asarray(dataset[selection])


def _dataset_stats(dataset) -> dict:
    shape = dataset.shape
    stats = _Stats(dataset.dtype, _wants_steps(shape))
    if shape == ():
        stats.add(_read_block(dataset, ()))
    elif all(extent > 0 for extent in shape):
        for selection in _blocks(shape):
            stats.add(_read_block(dataset, selection))
    return stats.fields()


# ----------------------------------------------------------------------------------------------
# HDF5 and MATLAB v7.3
# ----------------------------------------------------------------------------------------------


def _format_attr(h5py, value: object) -> str | None:
    """Return an attribute as text, or ``None`` when it is not a string or a real scalar.

    An array of exactly one element counts as its element.

    Args:
        h5py: The h5py module.
        value: The attribute as h5py returns it.
    """
    if isinstance(value, h5py.Empty):
        return None
    if isinstance(value, np.ndarray):
        if value.size != 1:
            return None
        value = value.reshape(-1)[0]
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return None
    if isinstance(value, str):
        try:
            # h5py returns a string that is not UTF-8 with surrogate escapes, which cannot be
            # written out again.
            value.encode("utf-8")
        except UnicodeEncodeError:
            return None
        return str(value)
    if isinstance(value, (bool, np.bool_, int, np.integer, float, np.floating)):
        return format_value(value)
    return None


def _attrs(h5py, obj) -> dict:
    result = {}
    for name in sorted(obj.attrs):
        try:
            text = _format_attr(h5py, obj.attrs[name])
        except Exception:
            continue
        if text is not None:
            result[name] = text
    return result


def _with_attrs(node: dict, attrs: dict) -> dict:
    if attrs:
        node["attrs"] = attrs
    return node


def _dtype_text(h5py, dtype: np.dtype) -> str | None:
    """Return a text for a dtype that is recorded as ``opaque``, or ``None`` for any other.

    Args:
        h5py: The h5py module.
        dtype: The dataset's dtype as h5py reports it.
    """
    reference = h5py.check_ref_dtype(dtype)
    if reference is not None:
        return "region_reference" if reference is h5py.RegionReference else "reference"
    if h5py.check_string_dtype(dtype) is not None:
        return None
    vlen = h5py.check_vlen_dtype(dtype)
    if vlen is not None:
        return f"vlen({_dtype_name(np.dtype(vlen))})"
    if h5py.check_enum_dtype(dtype) is not None:
        return f"enum({_dtype_name(dtype)})"
    if dtype.names is not None:
        fields = ",".join(
            f"{name}:{_dtype_text(h5py, dtype[name]) or _dtype_name(dtype[name])}"
            for name in dtype.names
        )
        return f"compound({fields})"
    if dtype.subdtype is not None:
        base, shape = dtype.subdtype
        return f"array({_dtype_text(h5py, base) or _dtype_name(base)},{list(shape)})"
    if dtype.kind in "iufbcSUO":
        return None
    return str(dtype)


def _storage(h5py, dataset) -> str | None:
    plist = dataset.id.get_create_plist()
    if plist.get_layout() == h5py.h5d.VIRTUAL:
        return "virtual"
    if plist.get_external_count() > 0:
        return "external"
    return None


class _Hdf5Walk:
    """One walk over an HDF5 or MATLAB v7.3 file, collecting nodes."""

    def __init__(self, h5py, handle, matlab: bool) -> None:
        self.h5py = h5py
        self.handle = handle
        self.matlab = matlab
        self.nodes: list[dict] = []
        # Each group already described, with the path it was described at. A group reached again
        # by another name is recorded as a link to that path, so a file whose groups share
        # children costs one visit per link, not one per route.
        self._described: dict = {}

    def _shape(self, node: dict, shape) -> dict:
        if shape is None:
            node["shape"] = None
        else:
            node["shape"] = [
                int(n) for n in (reversed(shape) if self.matlab else shape)
            ]
        if self.matlab:
            node["shape_order"] = "matlab"
        return node

    def group(self, group, path: str, depth: int) -> None:
        """Describe a group and everything beneath it.

        Args:
            group: The ``h5py.Group``.
            path: The node path of the group.
            depth: How many references were followed to reach the group.
        """
        self.nodes.append(
            _with_attrs({"path": path, "node": "group"}, _attrs(self.h5py, group))
        )
        self._described[group] = (path, depth)
        prefix = "" if path == "/" else path
        try:
            names = sorted(group)
        except Exception as error:
            # The unreadable node takes the group's place, so each path has one node.
            self.nodes[-1] = _unreadable(path, error)
            return
        for name in names:
            if self.matlab and path == "/" and name == "#refs#":
                continue
            child_path = f"{prefix}/{name}"
            try:
                self._child(group, name, child_path, depth)
            except Exception as error:
                self.nodes.append(_unreadable(child_path, error))

    def _child(self, group, name: str, path: str, depth: int) -> None:
        h5py = self.h5py
        link = group.get(name, getlink=True)
        if isinstance(link, h5py.SoftLink):
            self.nodes.append(
                {"path": path, "node": "link", "link": f"soft:{link.path}"}
            )
            return
        if isinstance(link, h5py.ExternalLink):
            self.nodes.append(
                {
                    "path": path,
                    "node": "link",
                    "link": f"external:{link.filename}:{link.path}",
                }
            )
            return
        self.object(group[name], path, depth)

    def object(self, obj, path: str, depth: int) -> None:
        """Describe a group or dataset reached by a hard link or a reference.

        Args:
            obj: The ``h5py.Group`` or ``h5py.Dataset``.
            path: The node path to describe it at.
            depth: How many references were followed to reach it.
        """
        h5py = self.h5py
        if isinstance(obj, h5py.Group):
            # A group described before is recorded as a link to that description, unless
            # this route followed fewer references: the earlier description may have been cut
            # short at the depth limit, so the group is described again from here.
            first = self._described.get(obj)
            if first is not None and first[1] <= depth:
                self.nodes.append(
                    {"path": path, "node": "link", "link": f"hard:{first[0]}"}
                )
                return
            self.group(obj, path, depth)
        elif isinstance(obj, h5py.Dataset):
            self.dataset(obj, path, depth)
        else:
            self.nodes.append({"path": path, "node": "opaque"})

    def dataset(self, dataset, path: str, depth: int) -> None:
        """Describe a dataset.

        Args:
            dataset: The ``h5py.Dataset``.
            path: The node path to describe it at.
            depth: How many references were followed to reach it.
        """
        h5py = self.h5py
        dtype = dataset.dtype
        attrs = _attrs(h5py, dataset)
        shape = dataset.shape
        if self.matlab and h5py.check_ref_dtype(dtype) is h5py.Reference:
            self._cell(dataset, path, attrs, depth)
            return
        dims = self._matlab_empty_dims(dataset) if self.matlab else None
        if dims is not None:
            self._matlab_empty_node(dataset, path, attrs, dims)
            return
        text = _dtype_text(h5py, dtype)
        if text is not None:
            node = self._shape({"path": path, "node": "opaque", "dtype": text}, shape)
            self.nodes.append(_with_attrs(node, attrs))
            return
        node = self._shape(
            {"path": path, "node": "dataset", "dtype": _dtype_name(dtype)}, shape
        )
        _with_attrs(node, attrs)
        storage = None if shape is None else _storage(h5py, dataset)
        if storage is not None:
            node["storage"] = storage
        elif (
            shape is not None
            and _is_real_numeric(dtype)
            and not self._matlab_no_stats(dataset)
        ):
            node.update(_dataset_stats(dataset))
        self.nodes.append(node)

    def _matlab_no_stats(self, dataset) -> bool:
        if not self.matlab:
            return False
        return _matlab_class(dataset) in ("char", "logical")

    def _matlab_empty_dims(self, dataset) -> list[int] | None:
        """Return the dimensions an empty MATLAB array stores as its data, or ``None``.

        Only a short one-dimensional array of non-negative integers is read as dimensions; a
        ``MATLAB_empty`` attribute on anything else is ignored.

        Args:
            dataset: The ``h5py.Dataset``.
        """
        shape = dataset.shape
        if shape is None or len(shape) != 1 or not 0 < shape[0] <= MAX_MATLAB_DIMS:
            return None
        if dataset.dtype.kind not in "iu" or not _matlab_empty(dataset):
            return None
        dims = [int(n) for n in _read_block(dataset, ()).reshape(-1)]
        return None if min(dims) < 0 else dims

    def _matlab_empty_node(
        self, dataset, path: str, attrs: dict, dims: list[int]
    ) -> None:
        matlab_class = _matlab_class(dataset)
        dtype = _MATLAB_CLASS_DTYPES.get(
            matlab_class, matlab_class or _dtype_name(dataset.dtype)
        )
        node = {
            "path": path,
            "node": "dataset",
            "dtype": dtype,
            "shape": dims,
            "shape_order": "matlab",
            "elements": 0,
        }
        self.nodes.append(_with_attrs(node, attrs))

    def _cell(self, dataset, path: str, attrs: dict, depth: int) -> None:
        if depth >= MAX_REF_DEPTH:
            self.nodes.append({"path": path, "node": "opaque"})
            return
        shape = dataset.shape
        node = self._shape({"path": path, "node": "cell"}, shape)
        _with_attrs(node, attrs)
        size = 0 if shape is None else int(np.prod(shape, dtype=np.int64))
        if size == 0:
            node["elements"] = 0
        elif size > 1:
            node["elements"] = size
            node["sampled"] = True
        self.nodes.append(node)
        if size == 0:
            return
        element_path = path + "{0}"
        try:
            reference = dataset[tuple(0 for _ in shape)]
            if not reference:
                self.nodes.append({"path": element_path, "node": "opaque"})
                return
            target = self.handle[reference]
        except Exception as error:
            self.nodes.append(_unreadable(element_path, error))
            return
        self.object(target, element_path, depth + 1)


def _matlab_class(dataset) -> str:
    try:
        value = dataset.attrs.get("MATLAB_class")
    except Exception:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value) if isinstance(value, str) else ""


def _matlab_empty(dataset) -> bool:
    try:
        value = dataset.attrs.get("MATLAB_empty")
    except Exception:
        return False
    if value is None or isinstance(value, (bytes, str)):
        return False
    try:
        return bool(np.asarray(value).reshape(-1)[0] != 0)
    except Exception:
        return False


class GuardedHdf5:
    """An HDF5 or MATLAB v7.3 file opened read-only, without file locking, by ``open_hdf5``.

    ``read`` and ``names`` follow hard links only: a soft or external link on the way to a node
    is refused, and so is a dataset stored outside the file (external raw storage or a virtual
    dataset). ``raw`` is the ``h5py.File`` itself, for the describer, which records links
    instead of following them; loaders read through ``read`` and ``names``.
    """

    def __init__(self, h5py, raw, path: Path) -> None:
        """Wrap an open file.

        Args:
            h5py: The h5py module.
            raw: The ``h5py.File``, opened read-only without locking.
            path: The file's path, named in every refusal.
        """
        self._h5py = h5py
        self.raw = raw
        self.path = path

    def __enter__(self) -> GuardedHdf5:
        """Return the open file."""
        return self

    def __exit__(self, *exc_info) -> None:
        """Close the file."""
        self.close()

    def close(self) -> None:
        """Close the file."""
        self.raw.close()

    def _refuse(self, node_path: str, reason: str) -> ValueError:
        return ValueError(f"{self.path.name}: {node_path} is refused: {reason}")

    def _node(self, node_path: str):
        """Return the group or dataset at ``node_path``, reached through hard links only."""
        h5py = self._h5py
        node = self.raw["/"]
        walked = ""
        for part in node_path.strip("/").split("/"):
            if not part:
                continue
            walked = f"{walked}/{part}"
            if part in (".", ".."):
                raise self._refuse(node_path, f"{walked} is a relative part")
            if not isinstance(node, h5py.Group):
                raise self._refuse(
                    node_path, f"{walked} is under a node that is not a group"
                )
            link = node.get(part, getlink=True)
            if link is None:
                raise self._refuse(node_path, f"{walked} is missing")
            if isinstance(link, (h5py.SoftLink, h5py.ExternalLink)):
                raise self._refuse(
                    node_path, f"{walked} is a link, which is not followed"
                )
            node = node[part]
        return node

    def names(self, node_path: str = "/") -> list[str]:
        """Return the sorted names of a group's children, without following any of them.

        Args:
            node_path: The group's path, reached through hard links only.

        Raises:
            ValueError: Naming the file and path, when the path is missing, crosses a link or
                is not a group.
        """
        node = self._node(node_path)
        if not isinstance(node, self._h5py.Group):
            raise self._refuse(node_path, "not a group")
        return sorted(node)

    def read(self, node_path: str) -> np.ndarray:
        """Return a dataset's values as an array that owns its data.

        Args:
            node_path: The dataset's path, reached through hard links only.

        Raises:
            ValueError: Naming the file and path, when the path is missing, crosses a link, has
                a ``.`` or ``..`` part, is not a dataset, is stored outside the file, holds no
                data or holds object references.
            TooLargeToLoad: When the dataset declares more than ``MAX_HDF5_READ_BYTES``.
        """
        h5py = self._h5py
        node = self._node(node_path)
        if not isinstance(node, h5py.Dataset):
            raise self._refuse(node_path, "not a dataset")
        storage = _storage(h5py, node)
        if storage is not None:
            raise self._refuse(
                node_path, f"its data is stored outside the file ({storage})"
            )
        if node.shape is None:
            raise self._refuse(node_path, "it holds no data")
        if h5py.check_dtype(ref=node.dtype) is not None:
            raise self._refuse(
                node_path, "it holds object references, which are not followed"
            )
        declared = node.size * node.dtype.itemsize
        if declared > MAX_HDF5_READ_BYTES:
            raise TooLargeToLoad(
                f"{self.path.name}: {node_path} declares {declared} bytes, over the "
                f"{MAX_HDF5_READ_BYTES} allowed"
            )
        data = node[()]
        if isinstance(data, np.ndarray) and data.flags.owndata and data.base is None:
            return data
        return np.array(data, copy=True)


def open_hdf5(path: Path | str) -> GuardedHdf5:
    """Open an HDF5 or MATLAB v7.3 file read-only, without file locking.

    Args:
        path: The file, already verified by the caller.

    Returns:
        A ``GuardedHdf5``, usable as a context manager.

    Raises:
        ValueError: Naming the file, when its content is not HDF5 or MATLAB v7.3.
        ImportError: Naming the install command, when h5py is missing.
    """
    path = Path(path)
    h5py = _import_h5py()
    kind = identify(path)
    if kind not in ("hdf5", "mat73"):
        raise ValueError(f"{path.name} is {kind}, not HDF5 or MATLAB v7.3")
    return GuardedHdf5(h5py, h5py.File(path, "r", locking=False), path)


def _describe_hdf5(path: Path, matlab: bool) -> list[dict]:
    h5py = _import_h5py()
    try:
        guarded = open_hdf5(path)
    except Exception as error:
        return [_unreadable("/", error)]
    with guarded:
        handle = guarded.raw
        walk = _Hdf5Walk(h5py, handle, matlab)
        try:
            walk.group(handle["/"], "/", 0)
        except Exception as error:
            return [_unreadable("/", error)]
        return walk.nodes


# ----------------------------------------------------------------------------------------------
# MATLAB v5
# ----------------------------------------------------------------------------------------------


def _mat5_shape(node: dict, value) -> dict:
    node["shape"] = [int(n) for n in value.shape]
    node["shape_order"] = "matlab"
    return node


def _mat5_dtype(value: np.ndarray, stored: object) -> str:
    """Return the dtype name of a MATLAB v5 array: its MATLAB class, complex when stored complex.

    Args:
        value: The array loaded in its MATLAB class dtype, which drops an imaginary part.
        stored: The same array loaded in the dtype it is stored with.
    """
    name = _dtype_name(value.dtype)
    if (
        isinstance(stored, np.ndarray)
        and stored.dtype.kind == "c"
        and value.dtype.kind != "c"
    ):
        if value.dtype.kind == "f":
            return np.result_type(value.dtype, np.complex64).name
        return f"complex({name})"
    return name


def _mat5_node(scipy, value, stored, path: str, nodes: list[dict]) -> None:
    """Describe one MATLAB v5 variable, field or cell element.

    Args:
        scipy: The scipy module, with ``scipy.io.matlab`` and ``scipy.sparse`` imported.
        value: The value as ``scipy.io.loadmat`` returns it in MATLAB class dtypes.
        stored: The same value loaded in the dtypes the file stores, or ``None``.
        path: The node path to describe it at.
        nodes: The list the nodes are appended to.
    """
    matlab = scipy.io.matlab
    if isinstance(
        value, (matlab.MatlabFunction, matlab.MatlabOpaque, matlab.MatlabObject)
    ):
        nodes.append({"path": path, "node": "opaque"})
        return
    if scipy.sparse.issparse(value):
        node = {
            "path": path,
            "node": "dataset",
            "dtype": _dtype_name(value.dtype),
            "sparse": True,
        }
        nodes.append(_mat5_shape(node, value))
        return
    if not isinstance(value, np.ndarray):
        nodes.append({"path": path, "node": "opaque"})
        return
    is_struct = value.dtype.names is not None
    if is_struct or value.dtype.kind == "O":
        node = _mat5_shape(
            {"path": path, "node": "struct" if is_struct else "cell"}, value
        )
        if value.size == 0:
            node["elements"] = 0
        elif value.size > 1:
            node["elements"] = int(value.size)
            node["sampled"] = True
        nodes.append(node)
        if value.size == 0:
            return
        first = value.reshape(-1)[0]
        same = isinstance(stored, np.ndarray) and stored.shape == value.shape
        first_stored = (
            stored.reshape(-1)[0] if same and stored.dtype == value.dtype else None
        )
        if is_struct:
            for name in sorted(value.dtype.names):
                field_stored = None if first_stored is None else first_stored[name]
                _mat5_node(scipy, first[name], field_stored, f"{path}/{name}", nodes)
        else:
            _mat5_node(scipy, first, first_stored, path + "{0}", nodes)
        return
    dtype = _mat5_dtype(value, stored)
    node = _mat5_shape({"path": path, "node": "dataset", "dtype": dtype}, value)
    if _is_real_numeric(value.dtype) and not dtype.startswith("complex"):
        node.update(_array_stats(value))
    nodes.append(node)


def _load_mat5(scipy, path: Path, mat_dtype: bool) -> dict:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return scipy.io.loadmat(
            str(path),
            appendmat=False,
            mat_dtype=mat_dtype,
            chars_as_strings=False,
            squeeze_me=False,
            struct_as_record=True,
        )


def _mat5_declared_bytes(path: Path) -> int:
    """Return the bytes a MATLAB v5 file declares for its variables once inflated.

    Only the 8-byte tag of each variable is read. A compressed variable has its stream fed to
    the inflater a little at a time until the first 8 bytes come out, which hold the tag of the
    variable inside; the rest is skipped. The
    count is what the file declares: a stream that inflates to more than its tag says is not
    detected here.

    Args:
        path: The file.

    Raises:
        ValueError: When the file ends inside a tag or a variable.
    """
    size = path.stat().st_size
    total = 0
    with open(path, "rb") as handle:
        header = handle.read(_MAT5_HEADER_BYTES)
        if len(header) < _MAT5_HEADER_BYTES:
            raise ValueError("the file ends inside its header")
        order = ">" if header[126:128] == b"MI" else "<"
        while tag := handle.read(8):
            if len(tag) < 8:
                raise ValueError("the file ends inside a tag")
            kind, count = struct.unpack(order + "II", tag)
            if handle.tell() + count > size:
                raise ValueError("the file ends inside a variable")
            if kind == _MAT5_COMPRESSED:
                # A deflate block may give nothing until its tables are read, so input is fed
                # in small pieces until the 8 bytes of the tag are out or the element ends.
                inflater = zlib.decompressobj()
                inner = b""
                left = count
                while len(inner) < 8 and left and not inflater.eof:
                    piece = handle.read(min(left, _MAT5_FEED_BYTES))
                    left -= len(piece)
                    inner += inflater.decompress(piece, 8 - len(inner))
                if len(inner) < 8:
                    raise ValueError("a compressed variable holds no tag")
                total += 8 + struct.unpack(order + "II", inner)[1]
                handle.seek(left, 1)
            else:
                total += 8 + count
                handle.seek(count, 1)
    return total


def open_mat5(path: Path | str, mat_dtype: bool = False) -> dict:
    """Load a MATLAB v5 file whole, after checking the bytes its variables declare.

    The size guard reads only each variable's tag, so ``scipy.io.loadmat`` is never called on a
    file that declares more than ``MAX_MAT5_BYTES`` once inflated.

    Args:
        path: The file, already verified by the caller.
        mat_dtype: Load arrays in their MATLAB class dtypes instead of their stored dtypes.

    Returns:
        The variables as ``scipy.io.loadmat`` returns them, with structs as records, nothing
        squeezed and characters kept as arrays.

    Raises:
        ValueError: Naming the file, when its content is not MATLAB v5 (a MATLAB v7.3 file is
            opened with ``open_hdf5``), or when it ends inside a tag or a variable.
        TooLargeToLoad: Naming the file, when it declares more than the budget.
        ImportError: Naming the install command, when scipy is missing.
    """
    path = Path(path)
    scipy = _import_scipy_io()
    kind = identify(path)
    if kind != "mat5":
        raise ValueError(
            f"{path.name} is {kind}, not MATLAB v5; HDF5 and MATLAB v7.3 files are opened "
            "with open_hdf5"
        )
    declared = _mat5_declared_bytes(path)
    if declared > MAX_MAT5_BYTES:
        raise TooLargeToLoad(
            f"{path.name} declares {declared} bytes, over the {MAX_MAT5_BYTES} allowed"
        )
    return _load_mat5(scipy, path, mat_dtype=mat_dtype)


def _describe_mat5(path: Path) -> list[dict]:
    scipy = _import_scipy_io()
    try:
        # MATLAB stores a double array of small integers as small integers. Loading in class
        # dtypes reports the array's MATLAB class, but drops an imaginary part, so the stored
        # dtypes are loaded as well to tell which arrays are complex.
        variables = open_mat5(path, mat_dtype=True)
        stored = open_mat5(path, mat_dtype=False)
    except Exception as error:
        return [_unreadable("/", error)]
    nodes: list[dict] = []
    for name in sorted(variables):
        if name.startswith("__"):
            continue
        try:
            _mat5_node(scipy, variables[name], stored.get(name), f"/{name}", nodes)
        except Exception as error:
            nodes.append(_unreadable(f"/{name}", error))
    return nodes


# ----------------------------------------------------------------------------------------------
# npy, npz and text
# ----------------------------------------------------------------------------------------------


def _read_npy_header(handle) -> tuple[tuple[int, ...], np.dtype]:
    npy = np.lib.format
    version = npy.read_magic(handle)
    if version == (1, 0):
        shape, _, dtype = npy.read_array_header_1_0(handle)
    elif version == (2, 0):
        shape, _, dtype = npy.read_array_header_2_0(handle)
    else:
        shape, _, dtype = npy._read_array_header(handle, version)
    return tuple(int(n) for n in shape), dtype


def _describe_npy(path: Path) -> list[dict]:
    try:
        with open(path, "rb") as handle:
            shape, dtype = _read_npy_header(handle)
            if dtype.hasobject:
                return [{"path": "/", "node": "opaque"}]
            if dtype.names is not None or dtype.subdtype is not None:
                return [
                    {
                        "path": "/",
                        "node": "opaque",
                        "dtype": str(dtype),
                        "shape": list(shape),
                    }
                ]
            node = {
                "path": "/",
                "node": "dataset",
                "dtype": _dtype_name(dtype),
                "shape": list(shape),
            }
            if any(extent < 0 for extent in shape):
                raise ValueError("the header gives a negative axis length")
            count = math.prod(shape)
            stats = (
                _Stats(dtype, _wants_steps(shape)) if _is_real_numeric(dtype) else None
            )
            remaining = count
            while remaining > 0:
                wanted = min(remaining, CHUNK_ELEMENTS)
                if stats is None:
                    got = len(handle.read(wanted * dtype.itemsize)) // max(
                        dtype.itemsize, 1
                    )
                else:
                    block = np.fromfile(handle, dtype=dtype, count=wanted)
                    stats.add(block)
                    got = block.size
                if got < wanted:
                    raise ValueError(
                        "the file holds less data than its header promises"
                    )
                remaining -= wanted
            if stats is not None:
                node.update(stats.fields())
            return [node]
    except Exception as error:
        return [_unreadable("/", error)]


def _describe_npz(path: Path) -> list[dict]:
    try:
        with zipfile.ZipFile(path) as archive:
            members = [
                (info.orig_filename, info.file_size) for info in archive.infolist()
            ]
    except Exception as error:
        return [_unreadable("/", error)]
    return [
        {"path": f"/{name}", "node": "member", "bytes": int(size)}
        for name, size in members
    ]


def _describe_text(path: Path) -> list[dict]:
    try:
        newlines = 0
        last = b""
        head = b""
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(_TEXT_CHUNK_BYTES)
                if not chunk:
                    break
                if b"\n" not in head and len(head) < 8 * _FIRST_LINE_CHARS:
                    head += chunk[: 8 * _FIRST_LINE_CHARS]
                newlines += chunk.count(b"\n")
                last = chunk[-1:]
    except Exception as error:
        return [_unreadable("/", error)]
    lines = newlines + (1 if last not in (b"", b"\n") else 0)
    first = head.split(b"\n", 1)[0].decode("utf-8", errors="replace")
    first = first.removeprefix("﻿").replace("\r", "")[:_FIRST_LINE_CHARS]
    return [
        {
            "path": "/",
            "node": "text",
            "attrs": {"first_line": first, "lines": str(lines)},
        }
    ]


def describe_file(path: Path | str) -> dict:
    """Describe one file as ``{"kind": ..., "nodes": [...]}``, with nodes sorted by path.

    Pickle, PDF, zip and unknown files are not opened and give no nodes. A corrupt or truncated
    file gives an ``unreadable`` node instead of an error.

    Args:
        path: The file to describe.

    Raises:
        ImportError: Naming the install command, when the file needs h5py or scipy and the
            library is missing.
    """
    path = Path(path)
    kind = identify(path)
    if kind == "hdf5":
        nodes = _describe_hdf5(path, matlab=False)
    elif kind == "mat73":
        nodes = _describe_hdf5(path, matlab=True)
    elif kind == "mat5":
        nodes = _describe_mat5(path)
    elif kind == "npy":
        nodes = _describe_npy(path)
    elif kind == "npz":
        nodes = _describe_npz(path)
    elif kind == "text":
        nodes = _describe_text(path)
    else:
        nodes = []
    return {"kind": kind, "nodes": sorted(nodes, key=lambda node: node["path"])}
