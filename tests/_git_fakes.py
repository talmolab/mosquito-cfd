"""Shared helpers for ``subprocess.run`` fakes of ``get_git_info``'s git calls.

``get_git_info`` (``mosquito_cfd.benchmarks.metadata``) reads ``rev-parse --show-toplevel``,
``status`` and ``ls-files`` as bytes and the other commands as text, and prefixes ``status`` and
``ls-files`` with ``--no-optional-locks`` (fix-git-dirty-untracked, design D7). Fakes in several
test files answer the same calls; these helpers keep them from drifting apart.
"""

from __future__ import annotations

import subprocess

TEXT_MODE_KWARGS = ("text", "universal_newlines", "encoding", "errors")


def text_mode(kwargs: dict) -> bool:
    """Whether ``subprocess.run`` would return ``str`` for these kwargs (any one switches it)."""
    return any(kwargs.get(key) for key in TEXT_MODE_KWARGS)


def all_fail_run(argv, **kwargs):
    """A ``subprocess.run`` fake for a host where every git command exits non-zero."""
    raise subprocess.CalledProcessError(128, argv)


def git_subcommand(argv: list[str]) -> list[str]:
    """``argv[1:]`` of a git call, without a leading ``--no-optional-locks``."""
    args = list(argv[1:])
    if args[:1] == ["--no-optional-locks"]:
        args = args[1:]
    return args
