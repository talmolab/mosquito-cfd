"""Metadata capture for reproducibility."""

import hashlib
import json
import logging
import os
import re
import socket
import stat
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mosquito_cfd._provenance import BAKED_COMMIT_SOURCE, is_full_commit_sha

_LOG = logging.getLogger(__name__)

_WINDOWS_GITDIR_RE = re.compile(r"^([A-Za-z]):[\\/](.*)$")

_UNKNOWN_COMMIT_SENTINEL = "unknown"  # must match docker/Dockerfile.fp64's ARG default

# git provenance (openspec/specs/run-metadata, fix-git-dirty-untracked). Each flag overrides a
# user setting that would otherwise change the output: status.showUntrackedFiles,
# status.renames/diff.renames, diff.ignoreSubmodules. --no-optional-locks keeps git from
# rewriting .git/index while it reports on it.
_STATUS_ARGV = [
    "git",
    "--no-optional-locks",
    "status",
    "--porcelain=v1",
    "-z",
    "--untracked-files=all",
    "--no-renames",
    "--ignore-submodules=none",
]
_LS_FILES_ARGV = ["git", "--no-optional-locks", "ls-files", "-v", "-s", "-z"]
_DIFF_HASH_VERSION = 2
_READ_CHUNK = 1024 * 1024


def _translate_windows_worktree_gitdir(gitdir_line: str) -> str | None:
    """Translate a Windows-style worktree ``gitdir:`` pointer line to its WSL mount path.

    A Git-for-Windows-created worktree's ``.git`` pointer file names its real gitdir with a
    drive-letter path (e.g. ``gitdir: C:/repos/mosquito-cfd/.git/worktrees/foo``), which a
    Linux ``git`` binary can't resolve as absolute. Returns ``None`` when the content isn't a
    Windows drive-letter path (e.g. it's already POSIX-style, or malformed).
    """
    content = gitdir_line.strip()
    if content.startswith("gitdir:"):
        content = content[len("gitdir:") :].strip()
    match = _WINDOWS_GITDIR_RE.match(content)
    if match is None:
        return None
    drive, rest = match.groups()
    # chr(92) is a backslash; a literal "\\" can't appear inside an f-string
    # expression on this project's target Python (3.11).
    return f"/mnt/{drive.lower()}/{rest.replace(chr(92), '/')}"


def _worktree_retry_env(repo_dir: Path) -> dict[str, str] | None:
    """Build the GIT_DIR/GIT_WORK_TREE override for a Windows-created worktree, if applicable.

    Returns ``None`` when ``repo_dir/.git`` isn't a worktree pointer file at all (missing, or a
    real gitdir directory), or when its content isn't a Windows drive-letter gitdir path.
    """
    git_pointer = repo_dir / ".git"
    try:
        # `Path.is_file()` swallows some OSErrors (ENOENT, ENOTDIR) internally but NOT
        # PermissionError/EACCES, so it must be inside this same try, not called before it.
        if not git_pointer.is_file():
            return None
        # errors="replace": a corrupted/non-UTF-8 pointer file must fail the
        # regex match below (returning None), not raise UnicodeDecodeError.
        content = git_pointer.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    translated = _translate_windows_worktree_gitdir(content)
    if translated is None:
        return None
    return {"GIT_DIR": translated, "GIT_WORK_TREE": str(repo_dir)}


def _decode_git(raw: bytes) -> str:
    """Decode git output the same way on every platform; never raises, and round-trips."""
    return raw.decode("utf-8", "surrogateescape")


def _parse_ls_files(raw: bytes) -> tuple[dict[str, list[str]], list[str]]:
    """Parse ``git ls-files -v -s -z``: index entries per path, and the hidden paths.

    A record is ``<tag> <mode> <object> <stage>``, a tab, then ``<path>``. A lower-case tag marks an
    assume-unchanged entry and ``S`` a skip-worktree one; both hide edits from ``git status``.

    Args:
        raw: The command's stdout bytes.

    Returns:
        ``(index, hidden)``: each path's ``"<mode> <object> <stage>"`` entries in ``ls-files``
        order (one per stage for an unmerged path), and the hidden paths.

    Raises:
        ValueError: A record that is not in that shape.
    """
    index: dict[str, list[str]] = {}
    hidden: list[str] = []
    for record in raw.split(b"\0"):
        if not record:
            continue
        meta, raw_path = record.split(b"\t", 1)
        tag, mode, obj, stage = (_decode_git(part) for part in meta.split(b" "))
        path = _decode_git(raw_path)
        index.setdefault(path, []).append(f"{mode} {obj} {stage}")
        if tag.islower() or tag == "S":
            hidden.append(path)
    return index, hidden


def _worktree_marker(path: str) -> str:
    """What the working tree holds at the absolute ``path``, for ``diff_hash``.

    Args:
        path: ``<top level>/<changed path>``, decoded from git with ``surrogateescape``. POSIX
            opens it as the exact bytes git printed; Windows as the ``str``.

    Returns:
        ``sha256:<hex>`` of a regular file's raw bytes (streamed in 1 MiB chunks),
        ``symlink:<hex>`` of a link's target (never followed), ``directory``, ``missing`` (nothing
        is there: ``FileNotFoundError`` or ``NotADirectoryError``), or ``unreadable`` (anything
        else, or any other ``OSError``/``ValueError``). Never raises.
    """
    target: str | bytes = (
        path if os.name == "nt" else path.encode("utf-8", "surrogateescape")
    )
    try:
        mode = os.lstat(target).st_mode
        if stat.S_ISLNK(mode):
            link = os.readlink(target)
            if isinstance(link, str):
                # Windows only: a str link target may hold lone UTF-16 surrogates, which only
                # surrogatepass can encode (surrogateescape is for git's undecodable bytes).
                link = link.encode("utf-8", "surrogatepass")
            return "symlink:" + hashlib.sha256(link).hexdigest()
        if stat.S_ISDIR(mode):
            return "directory"
        if not stat.S_ISREG(mode):
            return "unreadable"
        digest = hashlib.sha256()
        with open(target, "rb") as fh:
            for chunk in iter(lambda: fh.read(_READ_CHUNK), b""):
                digest.update(chunk)
        return "sha256:" + digest.hexdigest()
    except (FileNotFoundError, NotADirectoryError):
        # A path under a regular file is FileNotFoundError on Windows, NotADirectoryError on
        # POSIX; both mean nothing is there, so the marker is the same on every platform.
        return "missing"
    except (OSError, ValueError):
        return "unreadable"


def _collect_git_info(cwd: str, env: dict[str, str] | None) -> dict[str, Any]:
    """Run the git provenance commands once, against the given cwd/env.

    Raises ``subprocess.CalledProcessError`` or an ``OSError`` (e.g. ``FileNotFoundError`` if
    git isn't installed, ``NotADirectoryError`` for a bad ``cwd``) on failure — does not catch
    them, so the caller can decide whether to retry with a different ``env``. A failing
    ``rev-parse --show-toplevel``, ``status`` or ``ls-files`` fails the whole collection; there
    is never a partial result.
    """
    result: dict[str, Any] = {}
    run_kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "cwd": cwd,
    }
    if env is not None:
        run_kwargs["env"] = env

    # rev-parse --show-toplevel, status and ls-files are read as bytes: no text/encoding/errors
    # kwarg, any of which would switch subprocess to text mode (universal newlines turn a file
    # named "c\rr" into "c\nr").
    bytes_kwargs: dict[str, Any] = {"capture_output": True, "cwd": cwd}
    if env is not None:
        bytes_kwargs["env"] = env

    commit = subprocess.run(["git", "rev-parse", "HEAD"], check=True, **run_kwargs)
    result["commit"] = commit.stdout.strip()

    branch = subprocess.run(["git", "symbolic-ref", "--short", "HEAD"], **run_kwargs)
    result["branch"] = branch.stdout.strip() if branch.returncode == 0 else "detached"

    # Everything after this runs at the repository's top level, so neither git's paths nor the
    # files read below depend on the directory get_git_info was called from.
    toplevel = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], check=True, **bytes_kwargs
    )
    top = _decode_git(toplevel.stdout.removesuffix(b"\n"))
    run_kwargs["cwd"] = bytes_kwargs["cwd"] = top

    status = subprocess.run(_STATUS_ARGV, check=True, **bytes_kwargs)
    entries = [_decode_git(raw) for raw in status.stdout.split(b"\0") if raw]
    listed = subprocess.run(_LS_FILES_ARGV, check=True, **bytes_kwargs)
    index, hidden = _parse_ls_files(listed.stdout)

    result["dirty"] = bool(entries or hidden)
    if result["dirty"]:
        changed = {entry[3:].rstrip("/") for entry in entries} | set(hidden)
        payload = {
            "version": _DIFF_HASH_VERSION,
            "status": entries,
            "hidden": sorted(set(hidden)),
            "index": {path: index.get(path, []) for path in changed},
            "worktree": {path: _worktree_marker(f"{top}/{path}") for path in changed},
        }
        text = json.dumps(
            payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        encoded = text.encode("utf-8", "surrogateescape")
        result["diff_hash"] = hashlib.sha256(encoded).hexdigest()[:12]

    remote = subprocess.run(["git", "remote", "get-url", "origin"], **run_kwargs)
    if remote.returncode == 0:
        result["repository"] = remote.stdout.strip()

    return result


def _baked_commit_env() -> str | None:
    """Read the build-time-baked commit SHA from ``MOSQUITO_CFD_COMMIT``, if present and valid.

    The ``:fp64`` image's Dockerfile bakes the mosquito-cfd repo's own commit into this env var
    at build time (``ARG MOSQUITO_CFD_COMMIT``, defaulting to ``"unknown"`` for an
    unparameterized local build) precisely because the image's ``COPY`` list never includes
    ``.git``, so pod-side git queries can never succeed (issue #66). Returns ``None`` for
    ``"unknown"`` (a local dev build with no ``--build-arg`` supplied) so such builds don't
    silently claim a fake commit, and also for any value that isn't a full 40-character lowercase
    hex SHA -- e.g. a misconfigured build-arg (whitespace, a trailing newline, a truncated short
    SHA) -- using the same shared rule (:func:`mosquito_cfd._provenance.is_full_commit_sha`) that
    :func:`mosquito_cfd.force_surrogate.metadata_capture.resolve_git_info` applies to a
    human-supplied ``--git-commit`` override, so this fallback can't silently propagate an
    unverifiable value into a committed provenance file any more than that one can.
    """
    commit = os.environ.get("MOSQUITO_CFD_COMMIT")
    if commit == _UNKNOWN_COMMIT_SENTINEL or not is_full_commit_sha(commit):
        return None
    return commit


def _repository_visible_reason(repo_dir: Path | str) -> str | None:
    """Why a repository may be visible from ``repo_dir``, or ``None`` when none can be.

    A reason means the baked commit must not be used. It is given when ``GIT_DIR`` is set
    (non-empty), or when a ``.git`` entry (file, directory or symlink) exists in ``repo_dir`` or
    any parent. The walk covers ``os.path.realpath`` (the physical path git discovers from) and
    then ``os.path.abspath`` (the logical parents of a path reached through a link, which only
    over-detects). It fails closed (normative rule: ``openspec/specs/run-metadata``, baked-commit
    requirement):

    - any error while making the two paths, ``FileNotFoundError`` for a deleted working directory
      included, is a reason;
    - each candidate is checked with ``os.lstat``: ``FileNotFoundError`` or
      ``NotADirectoryError`` means absent, and any other ``OSError`` or a ``ValueError`` is a
      reason. ``os.path.lexists``/``exists`` are not used: they return ``False`` on every error.

    Not detected: a bare repository, or a git directory used as the working directory.
    """
    if os.environ.get("GIT_DIR"):
        return "GIT_DIR is set"
    try:
        real = Path(os.path.realpath(repo_dir))
        absolute = Path(os.path.abspath(repo_dir))
    except (OSError, ValueError) as exc:
        return f"the calling directory {repo_dir!r} cannot be resolved: {exc!r}"
    starts = [real] if real == absolute else [real, absolute]
    for start in starts:
        for directory in (start, *start.parents):
            candidate = directory / ".git"
            try:
                os.lstat(candidate)
            except (FileNotFoundError, NotADirectoryError):
                continue
            except (OSError, ValueError) as exc:
                return f"{candidate} cannot be checked: {exc!r}"
            return f"{candidate} exists"
    return None


def get_git_info(repo_path: Path | None = None) -> dict[str, Any]:
    """Get git repository information for provenance tracking.

    Args:
        repo_path: Path to git repository. If None, uses current directory.

    Returns:
        Dictionary with git commit, branch, dirty status, and diff hash -- or, when git failed,
        no repository is visible and a build-time-baked commit was supplied (see below), the
        reduced ``{"commit": ..., "source": BAKED_COMMIT_SOURCE}`` shape with no
        branch/dirty/diff_hash/repository keys, since none of those are knowable without an
        actual ``.git`` to inspect.

    ``dirty`` is true when ``git status`` lists anything, untracked non-ignored files included,
    or a tracked file is marked skip-worktree or assume-unchanged. Gitignored files never count.
    ``diff_hash`` (present only when dirty) is a ``version: 2`` digest of the status entries and
    of the index entries and working-tree bytes of every changed path, computed at the top level,
    so it does not depend on the directory this is called from. Limits:

    - which files count as changed or ignored still follows line-ending, file-mode, case,
      symlink and ``core.excludesFile`` settings, and git's stat cache, so a ``diff_hash`` is
      comparable only between checkouts with the same settings;
    - a submodule's or nested repository's contents and checked-out commit are not hashed;
    - a sparse checkout is always dirty (its excluded files are skip-worktree);
    - on a dirty tree the cost grows with the bytes of changed and untracked files: keep large
      outputs out of the checkout or gitignored.

    A record does not carry the hash version: any ``diff_hash`` recorded at a commit that
    contains this rule is version 2.

    Normative rule: ``openspec/specs/run-metadata`` (git provenance requirements).

    A Windows-created git worktree's ``.git`` pointer file names its real gitdir with a
    drive-letter path that a Linux ``git`` binary (e.g. invoked from WSL) can't resolve, causing
    every command to fail as if the repo didn't exist at all. If the first attempt fails, this
    retries once with GIT_DIR/GIT_WORK_TREE translated to their WSL ``/mnt/<drive>`` mount
    equivalents (only that convention is supported; other cross-platform mount schemes are not).

    If the direct query (and the retry, when attempted) fails, this checks for a
    ``MOSQUITO_CFD_COMMIT`` environment variable (baked into the ``:fp64`` image at build time,
    see :func:`_baked_commit_env`) before finally falling back to the existing honest error --
    this is how a pod-side container with no ``.git`` directory at all (issue #66) still yields
    git provenance. The baked commit is used only when no repository is visible
    (fix-provenance-missing-dirty, #234): no attempt raised ``ValueError``, and
    :func:`_repository_visible_reason` finds neither ``GIT_DIR`` set nor a ``.git`` at or above
    ``repo_path`` (the working directory when ``None``). Otherwise git ran on, or could have run
    on, a tree the baked commit may not describe: the result is the error dict, and a warning
    names the reason.

    Never raises: any OS-level failure (a missing/unreadable repo directory, a deleted cwd,
    permissions) is reported the same way as "not a repository", not propagated to the caller.
    """
    try:
        repo_dir = repo_path if repo_path is not None else Path.cwd()
    except OSError as exc:
        # The gate below is never reached, so name the refusal here (run-metadata delta).
        _LOG.warning(
            "baked commit not used, a repository may be visible: "
            "the calling directory cannot be resolved: %r",
            exc,
        )
        return {"error": "git not available or not a repository"}
    cwd = str(repo_dir)

    value_error = False
    try:
        return _collect_git_info(cwd, env=None)
    except (subprocess.CalledProcessError, OSError):
        pass
    except ValueError as exc:
        # Backstop: a git or OS failure is expected here, a ValueError is not (a parsing bug,
        # an embedded NUL). Keep the never-raises contract, but leave a trace in the run log; it
        # also blocks the baked commit, since it does not show that no tree was there.
        _LOG.warning("git provenance collection failed with %r", exc)
        value_error = True

    override = _worktree_retry_env(repo_dir)
    if override is not None:
        try:
            return _collect_git_info(cwd, env={**os.environ, **override})
        except (subprocess.CalledProcessError, OSError):
            pass
        except ValueError as exc:
            _LOG.warning("git provenance retry failed with %r", exc)
            value_error = True

    if not value_error:
        reason = _repository_visible_reason(repo_dir)
        if reason is None:
            baked_commit = _baked_commit_env()
            if baked_commit is not None:
                return {"commit": baked_commit, "source": BAKED_COMMIT_SOURCE}
        else:
            # Leave a trace: a record without a commit is otherwise refused later with no reason.
            _LOG.warning(
                "baked commit not used, a repository may be visible: %s", reason
            )

    return {"error": "git not available or not a repository"}


def get_hardware_info() -> dict[str, Any]:
    """Get hardware fingerprint for reproducibility.

    Returns:
        Dictionary with hostname, GPU model, CUDA version, etc.
    """
    result = {
        "hostname": socket.gethostname(),
    }

    # Try to get NVIDIA GPU info
    try:
        nvidia_smi = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        lines = nvidia_smi.stdout.strip().split("\n")
        gpus = []
        for line in lines:
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 3:
                gpus.append(
                    {
                        "model": parts[0],
                        "memory_mb": int(parts[1]),
                        "driver_version": parts[2],
                    }
                )
        result["gpus"] = gpus
        result["gpu_count"] = len(gpus)
    except (subprocess.CalledProcessError, FileNotFoundError):
        result["gpus"] = []
        result["gpu_count"] = 0

    # Try to get CUDA version
    try:
        nvcc = subprocess.run(
            ["nvcc", "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        for line in nvcc.stdout.split("\n"):
            if "release" in line.lower():
                result["cuda_version"] = line.strip()
                break
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass

    return result


def hash_file(path: Path) -> str:
    """Compute SHA256 hash of a file.

    Args:
        path: Path to file.

    Returns:
        SHA256 hash as hex string.
    """
    sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def capture_run_metadata(
    inputs_file: Path | None = None,
    output_dir: Path | None = None,
    docker_image: str | None = None,
    timing: dict[str, float] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Capture complete run metadata for reproducibility.

    Args:
        inputs_file: Path to input file (will compute hash).
        output_dir: Directory containing output files.
        docker_image: Docker image name with tag/digest.
        timing: Timing information dict (wall_time_s, timesteps, etc.).
        extra: Additional metadata to include.

    Returns:
        Complete metadata dictionary ready for JSON serialization.
    """
    metadata = {
        "run_id": str(uuid.uuid4()),
        "timestamp": datetime.now(UTC).isoformat(),
        "git": get_git_info(),
        "hardware": get_hardware_info(),
    }

    if docker_image:
        metadata["docker_image"] = docker_image

    if inputs_file and inputs_file.exists():
        metadata["inputs"] = {
            "file": str(inputs_file),
            "hash": hash_file(inputs_file),
        }

    if timing:
        metadata["timing"] = timing

    if output_dir and output_dir.exists():
        # List output files
        plot_files = sorted([f.name for f in output_dir.glob("plt*") if f.is_dir()])
        chk_files = sorted([f.name for f in output_dir.glob("chk*") if f.is_dir()])
        metadata["outputs"] = {
            "directory": str(output_dir),
            "plot_files": plot_files,
            "checkpoint_files": chk_files,
        }

    # `extra` is applied LAST so callers can deliberately override built-in top-level keys — e.g.
    # the force-surrogate runner overrides `hardware` with the compute node's GPU instead of this
    # local (driver-host) probe. Do NOT reorder this before the built-ins are set, or switch to
    # `{**extra, **metadata}`: that would silently let the local hardware win and reintroduce the
    # provenance bug fixed in `fix-force-surrogate-compute-hardware`.
    if extra:
        metadata.update(extra)

    return metadata


def save_metadata(metadata: dict[str, Any], output_path: Path) -> None:
    """Save metadata to JSON file.

    Args:
        metadata: Metadata dictionary.
        output_path: Path for JSON output file.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(metadata, f, indent=2, default=str)


def load_metadata(input_path: Path) -> dict[str, Any]:
    """Load metadata from JSON file.

    Args:
        input_path: Path to JSON metadata file.

    Returns:
        Metadata dictionary.
    """
    with open(input_path) as f:
        return json.load(f)
