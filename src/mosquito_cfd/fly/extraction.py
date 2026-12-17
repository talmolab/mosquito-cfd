"""One temporary directory of archive members, each extracted at most once.

Loaders verify an archive on every call, then ask the cache for the members they read. The cache
extracts only the members not yet held, through ``identify.extract_members``, into one temporary
directory (one subdirectory per archive), and ``close()`` removes the directory.
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterable
from pathlib import Path

from mosquito_cfd.fly import identify


class ExtractionCache:
    """Archive members extracted once per session into one temporary directory."""

    def __init__(self, root: Path | str | None = None) -> None:
        """Make the cache's temporary directory.

        Args:
            root: The directory to make the temporary directory in, or ``None`` for the
                system's temporary directory.
        """
        if root is not None:
            Path(root).mkdir(parents=True, exist_ok=True)
        self.directory = Path(
            tempfile.mkdtemp(
                prefix="fly-extraction-", dir=None if root is None else root
            )
        )
        self._archives: dict[Path, Path] = {}
        self._held: dict[tuple[Path, str], Path] = {}
        self._closed = False

    def __enter__(self) -> ExtractionCache:
        """Return the open cache."""
        return self

    def __exit__(self, *exc_info) -> None:
        """Close the cache, whether or not the block raised."""
        self.close()

    def members(self, archive: Path | str, names: Iterable[str]) -> list[Path]:
        """Return the extracted paths of members of ``archive``, extracting those not yet held.

        The caller verifies the archive first, on every call.

        Args:
            archive: The archive.
            names: Member names, exactly as the archive stores them.

        Returns:
            The paths, in the order named.

        Raises:
            ValueError: When the cache is closed.
            KeyError, FileExistsError, identify.UnsafeArchive: As ``extract_members`` raises;
                nothing is recorded then.
        """
        if self._closed:
            raise ValueError("the extraction cache is closed")
        if isinstance(names, (str, bytes)):
            raise TypeError(
                "names must be a collection of member names, not one string"
            )
        names = list(dict.fromkeys(names))
        key = Path(archive).resolve()
        dest = self._archives.get(key)
        if dest is None:
            dest = self.directory / f"archive-{len(self._archives)}"
            self._archives[key] = dest
        missing = [name for name in names if (key, name) not in self._held]
        if missing:
            extracted = identify.extract_members(key, missing, dest)
            self._held.update(
                ((key, name), path)
                for name, path in zip(missing, extracted, strict=True)
            )
        return [self._held[(key, name)] for name in names]

    def member(self, archive: Path | str, name: str) -> Path:
        """Return the extracted path of one member, extracting it if not yet held.

        Args:
            archive: The archive.
            name: The member name, exactly as the archive stores it.
        """
        return self.members(archive, [name])[0]

    def close(self) -> None:
        """Remove the temporary directory; a second call does nothing.

        Raises:
            OSError: When the directory cannot be removed, so a leftover is never silent.
        """
        if self._closed:
            return
        self._closed = True
        shutil.rmtree(self.directory)
