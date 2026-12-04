"""Test-environment guard: is a ``.git`` entry visible at or above a directory?

Used by the ``no_repo_above`` fixture (``tests/conftest.py``) so the baked-commit tests of
``get_git_info`` cannot pass, or fail, because of where pytest put its temporary directory
(fix-provenance-missing-dirty, #234). Deliberately independent of the code under test
(``mosquito_cfd.benchmarks.metadata``): reusing its check would make the precondition circular.
"""

from __future__ import annotations

import os
from pathlib import Path


def repo_entry_above(path: Path | str) -> Path | None:
    """The first ``.git`` entry (file, directory or symlink) at or above ``path``, else ``None``.

    Walks both ``os.path.abspath`` and ``os.path.realpath`` of ``path`` and their parents, as the
    gate does, checking each candidate with ``os.lstat``. Any error other than "not found" or
    "not a directory" is reported as an entry, so an unreadable ancestor never passes silently.
    """
    starts = {Path(os.path.abspath(path)), Path(os.path.realpath(path))}
    for start in starts:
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
