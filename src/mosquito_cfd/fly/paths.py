"""Where fly data lives: the downloaded data root and the committed records.

Downloaded fly data is untrusted and never lives in a git work tree. It sits under the directory
named by the environment variable ``FLY_DATA_ROOT``, one subdirectory per source id. The committed
records (manifest, inventories, second reads, findings) sit under ``examples/fly_data`` of a
source checkout.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

DATA_ROOT_ENV = "FLY_DATA_ROOT"

# This module is three levels below the repository root (src/mosquito_cfd/fly/paths.py). Pure path
# arithmetic: nothing is read here, so the import works where the directory is absent (a wheel, a
# Docker image).
REPO_DATA_DIR = Path(__file__).parents[3] / "examples" / "fly_data"

SOURCE_ID_PATTERN = re.compile(r"[a-z0-9_]+")

WINDOWS_DEVICE_NAMES = frozenset(
    ["con", "prn", "aux", "nul"]
    + [f"com{n}" for n in range(1, 10)]
    + [f"lpt{n}" for n in range(1, 10)]
)


def require_records_dir(directory: Path) -> None:
    """Raise unless the directory that holds the committed fly records exists.

    Args:
        directory: The records directory: ``REPO_DATA_DIR``, or a stand-in for it.

    Raises:
        FileNotFoundError: Saying where the records live, when ``directory`` is absent.
    """
    if not directory.is_dir():
        raise FileNotFoundError(
            f"{directory} not found: the committed fly records live under "
            "examples/fly_data/ in a source checkout"
        )


def _git_entry_above(start: Path) -> Path | None:
    """Return the first ``.git`` entry at or above ``start``, or ``None``.

    A directory (a clone) and a file (a worktree) both count. Each ancestor is checked with
    ``os.lstat``; an error other than "not found" counts as an entry, so an unreadable ancestor
    is never passed silently.

    Args:
        start: An absolute directory path.
    """
    for directory in (start, *start.parents):
        candidate = directory / ".git"
        try:
            os.lstat(candidate)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, ValueError):
            return candidate
        return candidate
    return None


def data_root() -> Path | None:
    """Return the resolved fly data root, or ``None`` when ``FLY_DATA_ROOT`` is unset or empty.

    Raises:
        ValueError: When the value is whitespace only, is a relative path, is not an existing
            directory, or lies at or below a directory holding a ``.git`` entry, checked on the
            path as given and as resolved.
    """
    raw = os.environ.get(DATA_ROOT_ENV, "")
    if raw == "":
        return None
    if raw.strip() == "":
        raise ValueError(f"{DATA_ROOT_ENV} is whitespace only")
    given = Path(raw)
    if not given.is_absolute():
        raise ValueError(f"{DATA_ROOT_ENV} must be an absolute path, got {raw!r}")
    if not given.is_dir():
        raise ValueError(f"{DATA_ROOT_ENV} is not an existing directory: {raw!r}")
    resolved = Path(os.path.realpath(given))
    for start in (Path(os.path.abspath(given)), resolved):
        hit = _git_entry_above(start)
        if hit is not None:
            raise ValueError(
                f"{DATA_ROOT_ENV} is inside a git work tree ({hit} exists): "
                "downloaded data must live outside every repository"
            )
    return resolved


def check_source_id(source_id: str) -> str:
    """Return ``source_id`` when it is a plain name usable as a directory on every platform.

    Args:
        source_id: The id to check.

    Raises:
        ValueError: When the id does not fully match ``[a-z0-9_]+`` or is a Windows device name.
    """
    if not isinstance(source_id, str) or SOURCE_ID_PATTERN.fullmatch(source_id) is None:
        raise ValueError(f"source id {source_id!r} must fully match [a-z0-9_]+")
    if source_id in WINDOWS_DEVICE_NAMES:
        raise ValueError(f"source id {source_id!r} is a Windows device name")
    return source_id


def source_dir(source_id: str) -> Path:
    """Return the directory of one source under the data root.

    Args:
        source_id: The manifest id of the source.

    Raises:
        RuntimeError: When ``FLY_DATA_ROOT`` is unset or empty.
        ValueError: When the id is not a plain name, or the root is refused by ``data_root``.
    """
    root = data_root()
    if root is None:
        raise RuntimeError(
            f"{DATA_ROOT_ENV} is not set: it names where downloaded fly data lives"
        )
    return root / check_source_id(source_id)
