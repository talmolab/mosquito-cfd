"""``get_git_info`` dirty semantics on real git repositories (fix-git-dirty-untracked, #187).

Every test builds its own repository under ``tmp_path`` with the developer's git configuration
and ``GIT_*`` environment removed (design D7), so neither a global excludes file, a signing
setup, nor a ``GIT_OPTIONAL_LOCKS``/``GIT_CONFIG_PARAMETERS`` variable can change the result.
The module is imported as ``mc``; helpers that do not exist yet are looked up inside the test, so
a missing name fails that test, not the collection of this file.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest
from _git_fakes import all_fail_run as _all_fail_run
from _git_fakes import git_subcommand, text_mode

from mosquito_cfd.benchmarks import metadata as mc

REPO_ROOT = Path(__file__).resolve().parents[1]
ERROR = {"error": "git not available or not a repository"}
WINDOWS = sys.platform == "win32"
posix_only = pytest.mark.skipif(
    WINDOWS, reason="file name not representable on Windows"
)


def _isolate_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Remove every GIT_* variable and point git's global/system config at nothing."""
    for key in list(os.environ):
        if key.upper().startswith("GIT_"):
            monkeypatch.delenv(key, raising=False)
    home = tmp_path / "_home"
    (home / ".config").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def _git(repo: Path, *args: str, check: bool = True) -> bytes:
    """Run git in ``repo`` and return its stdout bytes."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=False
    )
    if check and proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr!r}"
        )
    return proc.stdout


def _write(repo: Path, rel: str, data: bytes) -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _make_repo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    files: dict[str, bytes] | None = None,
    name: str = "repo",
) -> Path:
    """A committed repository on ``main`` holding ``files``, with isolated git config."""
    _isolate_env(monkeypatch, tmp_path)
    repo = tmp_path / name
    repo.mkdir(parents=True)
    # SHA-1 object ids are pinned: the golden diff_hash hashes index object ids, and git 3
    # is expected to default new repositories to SHA-256.
    _git(repo, "init", "-q", "-b", "main", "--object-format=sha1")
    for key, value in (
        ("user.name", "Test"),
        ("user.email", "test@example.invalid"),
        ("commit.gpgsign", "false"),
        ("core.hooksPath", ""),
        ("core.autocrlf", "false"),
    ):
        _git(repo, "config", key, value)
    for rel, data in (files or {"a.txt": b"a\n", "sub/b.txt": b"b\n"}).items():
        _write(repo, rel, data)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture")
    return repo


# ---------------------------------------------------------------------------
# Fixture guard
# ---------------------------------------------------------------------------


def test_fixture_repo_is_clean(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)

    for where in (repo, repo / "sub"):
        info = mc.get_git_info(where)
        assert "error" not in info, info
        assert info["dirty"] is False, (where, info)


# ---------------------------------------------------------------------------
# .gitignore covers tool output (task 1)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    ["wandb/run-1/files/x", "build/lib/x.py", "dist/x.whl", ".claude/worktrees/w/x"],
)
def test_repo_gitignore_covers_tool_output(path, tmp_path, monkeypatch):
    """The rule must live in the committed .gitignore, not in a local exclude file."""
    _isolate_env(monkeypatch, tmp_path)
    proc = subprocess.run(
        ["git", "check-ignore", "--no-index", "-v", path],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"{path} is not ignored: {proc.stderr}"
    assert proc.stdout.startswith(".gitignore:"), proc.stdout
    # `check-ignore -v` also reports a matching negated rule (`!pattern`), which un-ignores.
    source, _, pattern = proc.stdout.split("\t")[0].split(":", 2)
    assert not pattern.startswith("!"), proc.stdout


# ---------------------------------------------------------------------------
# An independent payload assembler (spec: "diff_hash is a versioned digest")
#
# Written from the spec text, not from metadata.py, so a test that compares the two hashes
# fails if either drifts from the rule.
# ---------------------------------------------------------------------------


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", "surrogateescape")


def _expected_marker(top: Path, rel: str) -> str:
    if WINDOWS:
        path: str | bytes = f"{top}/{rel}"
    else:
        path = os.fsencode(str(top)) + b"/" + rel.encode("utf-8", "surrogateescape")
    try:
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode):
            target = os.readlink(path)
            if isinstance(target, str):
                target = target.encode("utf-8", "surrogatepass")
            return "symlink:" + hashlib.sha256(target).hexdigest()
        if stat.S_ISDIR(st.st_mode):
            return "directory"
        if not stat.S_ISREG(st.st_mode):
            return "unreadable"
        with open(path, "rb") as fh:
            return "sha256:" + hashlib.sha256(fh.read()).hexdigest()
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return "unreadable"


def _expected_payload(top: Path) -> dict:
    status = _git(
        top,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--no-renames",
        "--ignore-submodules=none",
    )
    entries = [_decode(e) for e in status.split(b"\0") if e]
    index: dict[str, list[str]] = {}
    hidden: list[str] = []
    for record in _git(top, "ls-files", "-v", "-s", "-z").split(b"\0"):
        if not record:
            continue
        meta, raw_path = record.split(b"\t", 1)
        tag, mode, obj, stage = meta.split(b" ")
        rel = _decode(raw_path)
        index.setdefault(rel, []).append(
            f"{_decode(mode)} {_decode(obj)} {_decode(stage)}"
        )
        if tag.islower() or tag == b"S":
            hidden.append(rel)
    changed = {entry[3:].rstrip("/") for entry in entries} | set(hidden)
    return {
        "version": 2,
        "status": entries,
        "hidden": sorted(set(hidden)),
        "index": {rel: index.get(rel, []) for rel in changed},
        "worktree": {rel: _expected_marker(top, rel) for rel in changed},
    }


def _expected_hash(payload: dict) -> str:
    text = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:12]


def _info(where: Path | None = None) -> dict:
    info = mc.get_git_info(where)
    assert "error" not in info, info
    return info


def _dirty_hash(where: Path) -> str:
    info = _info(where)
    assert info["dirty"] is True, info
    assert len(info["diff_hash"]) == 12
    assert set(info["diff_hash"]) <= set("0123456789abcdef")
    return info["diff_hash"]


# ---------------------------------------------------------------------------
# Requirement: dirty semantics, independent of the call location
# ---------------------------------------------------------------------------


def test_clean_tree_is_clean(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    _git(repo, "remote", "add", "origin", "https://example.invalid/r.git")

    info = _info(repo)

    assert info["dirty"] is False
    assert "diff_hash" not in info
    assert info["branch"] == "main"
    assert info["commit"] == _decode(_git(repo, "rev-parse", "HEAD")).strip()
    assert len(info["commit"]) == 40
    assert info["repository"] == "https://example.invalid/r.git"


def test_detached_head_is_detached(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    _git(repo, "checkout", "-q", "--detach")

    info = _info(repo)

    assert info["branch"] == "detached"
    assert info["dirty"] is False


def test_untracked_file_is_dirty(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    _write(repo, "new.py", b"import os\n")

    _dirty_hash(repo)


def test_gitignored_output_is_clean(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch, {".gitignore": b"scratch/\n"})
    _write(repo, "scratch/out", b"output\n")

    info = _info(repo)

    assert info["dirty"] is False
    assert "diff_hash" not in info


def test_result_independent_of_call_location(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    _write(repo, "top.py", b"top\n")
    _write(repo, "sub/new.py", b"new\n")
    _write(repo, "a.txt", b"a edited\n")

    from_top = _info(repo)
    from_sub = _info(repo / "sub")
    monkeypatch.chdir(repo / "sub")
    from_cwd = _info()

    assert from_top["dirty"] is from_sub["dirty"] is from_cwd["dirty"] is True
    assert from_top["diff_hash"] == from_sub["diff_hash"] == from_cwd["diff_hash"]
    assert from_top["diff_hash"] == _expected_hash(_expected_payload(repo))

    (repo / "top.py").rename(repo / "top2.py")
    assert _dirty_hash(repo / "sub") != from_sub["diff_hash"]


@pytest.mark.parametrize("flag", ["--skip-worktree", "--assume-unchanged"])
def test_hidden_edits_are_dirty(flag, tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    _git(repo, "update-index", flag, "a.txt")
    _write(repo, "a.txt", b"first edit\n")
    assert _git(repo, "status", "--porcelain") == b"", "precondition: status hides it"

    first = _dirty_hash(repo)
    _write(repo, "a.txt", b"second, longer edit\n")
    second = _dirty_hash(repo)

    assert first != second
    assert second == _expected_hash(_expected_payload(repo))


# ---------------------------------------------------------------------------
# Requirement: diff_hash is a versioned digest of the working-tree state
# ---------------------------------------------------------------------------


def test_untracked_content_edit_changes_hash(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    _write(repo, "cfg.py", b"value = 1\n")
    before = _dirty_hash(repo)
    _write(repo, "cfg.py", b"value = 2\n")

    assert _dirty_hash(repo) != before


def test_status_only_states_stay_distinct(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)

    hashes = []
    for staged in (b"X\n", b"Y\n"):
        _write(repo, "a.txt", staged)
        _git(repo, "add", "a.txt")
        _write(repo, "a.txt", b"a\n")  # the working copy is back to HEAD's content
        assert b"MM a.txt" in _git(repo, "status", "--porcelain")
        assert _git(repo, "diff", "HEAD") == b"", "precondition: git diff HEAD is empty"
        hashes.append(_dirty_hash(repo))

    assert hashes[0] != hashes[1]


def test_unmerged_path_records_every_stage(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch, {"c.txt": b"base\n"})
    _git(repo, "checkout", "-q", "-b", "other")
    _write(repo, "c.txt", b"other\n")
    _git(repo, "commit", "-q", "-am", "other")
    _git(repo, "checkout", "-q", "main")
    _write(repo, "c.txt", b"main\n")
    _git(repo, "commit", "-q", "-am", "main")
    _git(repo, "merge", "-q", "other", check=False)

    payload = _expected_payload(repo)

    assert "UU c.txt" in payload["status"]
    assert [entry.split()[-1] for entry in payload["index"]["c.txt"]] == ["1", "2", "3"]
    assert _dirty_hash(repo) == _expected_hash(payload)


def test_worktree_markers(tmp_path, monkeypatch):
    marker = mc._worktree_marker
    regular = _write(tmp_path, "plain.txt", b"plain bytes\n")
    assert (
        marker(str(regular)) == "sha256:" + hashlib.sha256(b"plain bytes\n").hexdigest()
    )

    big = bytearray(b"\0" * (1024 * 1024 + 10))
    large = _write(tmp_path, "large.bin", bytes(big))
    first = marker(str(large))
    big[-1] = 1  # a change after the first MiB
    large.write_bytes(bytes(big))
    assert marker(str(large)) == "sha256:" + hashlib.sha256(bytes(big)).hexdigest()
    assert marker(str(large)) != first

    (tmp_path / "nest" / ".git").mkdir(parents=True)
    assert marker(str(tmp_path / "nest")) == "directory"
    assert marker(str(tmp_path / "absent.txt")) == "missing"

    try:
        os.symlink("plain.txt", tmp_path / "link")
    except (OSError, NotImplementedError):
        pass  # Windows without the symlink privilege
    else:
        assert marker(str(tmp_path / "link")) == (
            "symlink:" + hashlib.sha256(b"plain.txt").hexdigest()
        )

    # A path under a regular file: FileNotFoundError on Windows, NotADirectoryError on POSIX.
    # Both mean "nothing is there", so both are ``missing`` on every platform.
    assert marker(str(regular) + "/child.txt") == "missing"
    # An embedded NUL makes os.lstat raise ValueError, not OSError.
    assert marker(str(tmp_path / "nul\0name")) == "unreadable"

    def _denied(*args, **kwargs):
        raise PermissionError("simulated")

    with monkeypatch.context() as patch:
        patch.setattr(mc, "open", _denied, raising=False)
        assert marker(str(regular)) == "unreadable"


@pytest.mark.skipif(
    WINDOWS or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="chmod 000 does not deny reads on Windows or to root",
)
def test_unreadable_file_does_not_fail_collection(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    secret = _write(repo, "secret.txt", b"secret\n")
    secret.chmod(0)
    try:
        assert mc._worktree_marker(str(secret)) == "unreadable"
        _dirty_hash(repo)
    finally:
        secret.chmod(0o644)


def test_nested_repo_does_not_fail_collection(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    _write(repo, "plain.py", b"x = 1\n")
    nest = repo / "nest"
    nest.mkdir()
    _git(nest, "init", "-q")
    _write(nest, "inner.txt", b"inner\n")

    payload = _expected_payload(repo)

    assert "?? nest/" in payload["status"]
    assert payload["worktree"]["nest"] == "directory"
    assert payload["index"]["nest"] == []
    assert _dirty_hash(repo) == _expected_hash(payload)


def test_unusual_path_names(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    _write(repo, "sp ace é.txt", b"x\n")
    names = ["sp ace é.txt"]
    if not WINDOWS:
        for raw in (b"new\nline.txt", b"c\rr.txt", b"bad\xff.txt"):
            with open(os.fsencode(str(repo)) + b"/" + raw, "wb") as fh:
                fh.write(b"x\n")
            names.append(raw.decode("utf-8", "surrogateescape"))

    payload = _expected_payload(repo)

    for name in names:
        assert payload["status"].count(f"?? {name}") == 1, name
        assert payload["worktree"][name].startswith("sha256:"), name
    assert _dirty_hash(repo) == _expected_hash(payload)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFOs on this platform")
def test_special_file_marker_is_unreadable(tmp_path):
    """Spec: anything that is not a file, symlink or directory is ``unreadable``."""
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)

    assert mc._worktree_marker(str(fifo)) == "unreadable"


@posix_only
def test_cr_and_lf_names_hash_differently(tmp_path, monkeypatch):
    hashes = []
    for i, raw in enumerate((b"c\rr", b"c\nr")):
        repo = _make_repo(tmp_path / str(i), monkeypatch)
        with open(os.fsencode(str(repo)) + b"/" + raw, "wb") as fh:
            fh.write(b"same\n")
        hashes.append(_dirty_hash(repo))

    assert hashes[0] != hashes[1]


def test_non_utf8_index_path_does_not_break_collection(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    blob = _decode(
        subprocess.run(
            ["git", "-C", str(repo), "hash-object", "-w", "--stdin"],
            input=b"x\n",
            capture_output=True,
            check=True,
        ).stdout
    ).strip()
    subprocess.run(
        ["git", "-C", str(repo), "update-index", "-z", "--index-info"],
        input=f"100644 {blob}\t".encode() + b"bad\xff.txt\0",
        capture_output=True,
        check=True,
    )
    _git(repo, "commit", "-q", "-m", "non-UTF-8 path")

    info = mc.get_git_info(repo)

    assert "error" not in info, info
    assert len(info["commit"]) == 40
    assert info["dirty"] is True  # the path is in the index but not in the working tree
    assert len(info["diff_hash"]) == 12


@posix_only
def test_repo_under_non_utf8_directory(tmp_path, monkeypatch):
    parent = os.fsencode(str(tmp_path)) + b"/d\xfe"
    os.mkdir(parent)
    repo = _make_repo(Path(os.fsdecode(parent)), monkeypatch)
    _write(repo, "new.py", b"x\n")

    _dirty_hash(repo)


def test_overridden_settings_do_not_change_hash(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch, {"r.txt": b"rename me\n", "a.txt": b"a\n"})
    _git(repo, "mv", "r.txt", "r2.txt")
    _write(repo, "newdir/u.txt", b"untracked\n")
    sm = repo / "sm"
    sm.mkdir()
    _git(
        sm, "init", "-q", "-b", "main", "--object-format=sha1"
    )  # gitlink ids are SHA-1
    _git(sm, "config", "user.name", "Test")
    _git(sm, "config", "user.email", "test@example.invalid")
    _git(sm, "config", "commit.gpgsign", "false")
    _write(sm, "inner.txt", b"inner\n")
    _git(sm, "add", "inner.txt")
    _git(sm, "commit", "-q", "-m", "inner")
    sha = _decode(_git(sm, "rev-parse", "HEAD")).strip()
    _git(repo, "update-index", "--add", "--cacheinfo", f"160000,{sha},sm")
    _write(sm, "inner.txt", b"inner, dirty\n")

    plain_status = _git(repo, "status", "--porcelain")
    before = _dirty_hash(repo)
    for key, value in (
        ("status.renames", "false"),
        ("diff.renames", "copies"),
        ("status.showUntrackedFiles", "no"),
        ("diff.ignoreSubmodules", "all"),
    ):
        _git(repo, "config", key, value)

    assert _git(repo, "status", "--porcelain") != plain_status, "the settings must bite"
    assert _dirty_hash(repo) == before


GOLDEN_DIFF_HASH = (
    "14f99f403759"  # confirmed on Windows (Git 2.46) and Linux (Git 2.34)
)


def _golden_repo(tmp_path, monkeypatch) -> Path:
    repo = _make_repo(
        tmp_path,
        monkeypatch,
        {
            "a.txt": b"alpha\n",
            "bin.dat": bytes(range(256)),
            "r.txt": b"rename me\n",
            "d.txt": b"delete me\n",
            "h.txt": b"hidden\n",
            "m.txt": b"m\n",
        },
    )
    _write(repo, "a.txt", b"alpha edited\n")
    _write(repo, "bin.dat", bytes(reversed(range(256))))
    _git(repo, "mv", "r.txt", "r2.txt")
    (repo / "d.txt").unlink()
    _write(repo, "n.txt", b"new\n")
    _git(repo, "add", "n.txt")
    _write(repo, "m.txt", b"X\n")
    _git(repo, "add", "m.txt")
    _write(repo, "m.txt", b"m\n")
    _git(repo, "update-index", "--assume-unchanged", "h.txt")
    _write(repo, "h.txt", b"hidden edited\n")
    _write(repo, "ünï.txt", b"u\n")
    nest = repo / "nest"
    nest.mkdir()
    _git(nest, "init", "-q")
    _write(nest, "inner.txt", b"inner\n")
    return repo


def test_diff_hash_golden(tmp_path, monkeypatch):
    repo = _golden_repo(tmp_path, monkeypatch)

    payload = _expected_payload(repo)
    actual = _dirty_hash(repo)

    assert actual == _expected_hash(payload)
    assert actual == GOLDEN_DIFF_HASH


# ---------------------------------------------------------------------------
# Requirement: read-only, and fails whole on a git error
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("dirty", [False, True], ids=["clean", "dirty"])
def test_get_git_info_does_not_write_index(dirty, tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)
    old = time.time() - 1000
    os.utime(repo / "a.txt", (old, old))  # a stale stat cache, content unchanged
    if dirty:
        _write(repo, "sub/b.txt", b"edited\n")
    index = repo / ".git" / "index"
    before = (index.read_bytes(), index.stat().st_mtime_ns)

    info = _info(repo)

    assert info["dirty"] is dirty
    assert (index.read_bytes(), index.stat().st_mtime_ns) == before


_text_mode = text_mode
_subcommand = git_subcommand


def _scripted_run(status: bytes = b"", fail: list[str] | None = None, calls=None):
    """A ``subprocess.run`` fake for a repository at ``cwd``.

    ``fail`` names a command prefix that exits 128; like the real function, the fake raises
    ``CalledProcessError`` only when ``check`` is set, so dropping ``check=True`` is visible.
    """

    def run(argv, **kwargs):
        if calls is not None:
            calls.append((list(argv), kwargs.get("cwd"), _text_mode(kwargs)))
        args = _subcommand(argv)
        if fail is not None and args[: len(fail)] == fail:
            if kwargs.get("check"):
                raise subprocess.CalledProcessError(128, argv)
            out, code = b"", 128
        elif args[:2] == ["rev-parse", "--show-toplevel"]:
            out, code = os.fsencode(kwargs["cwd"]) + b"\n", 0
        elif args[:1] == ["rev-parse"]:
            out, code = b"c" * 40 + b"\n", 0
        elif args[:1] == ["symbolic-ref"]:
            out, code = b"main\n", 0
        elif args[:1] == ["status"]:
            out, code = status, 0
        elif args[:1] == ["ls-files"]:
            out, code = b"", 0
        elif args[:1] == ["remote"]:
            out, code = b"https://example.invalid/r.git\n", 0
        else:
            raise AssertionError(f"unexpected git call: {argv}")
        stdout = os.fsdecode(out) if _text_mode(kwargs) else out
        return subprocess.CompletedProcess(argv, code, stdout, b"")

    return run


@pytest.mark.parametrize(
    "fail", [["rev-parse", "--show-toplevel"], ["status"], ["ls-files"]], ids=str
)
def test_failing_git_command_fails_whole_collection(fail, tmp_path, monkeypatch):
    monkeypatch.delenv("MOSQUITO_CFD_COMMIT", raising=False)
    calls = []
    monkeypatch.setattr(mc.subprocess, "run", _scripted_run(fail=fail, calls=calls))

    result = mc.get_git_info(tmp_path)

    assert any(_subcommand(argv)[: len(fail)] == fail for argv, _, _ in calls)
    assert result == ERROR


def _warnings_naming_value_error(caplog) -> list[logging.LogRecord]:
    """Warnings on get_git_info's own logger that name a ValueError."""
    return [
        r
        for r in caplog.records
        if r.name == mc.__name__
        and r.levelno == logging.WARNING
        and "ValueError" in r.getMessage()
    ]


def test_nul_in_repo_path_is_reported_not_raised(monkeypatch, caplog):
    """The ValueError backstop: subprocess.run raises ValueError for an embedded NUL."""
    monkeypatch.delenv("MOSQUITO_CFD_COMMIT", raising=False)

    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        assert mc.get_git_info(Path("a\0b")) == ERROR

    assert _warnings_naming_value_error(caplog), caplog.text


def test_malformed_ls_files_record_is_reported_not_raised(
    tmp_path, monkeypatch, caplog
):
    """The ValueError backstop: a record without a tab fails parsing, not the caller."""
    monkeypatch.delenv("MOSQUITO_CFD_COMMIT", raising=False)
    clean = _scripted_run()

    def run(argv, **kwargs):
        if _subcommand(argv)[:1] == ["ls-files"]:
            return subprocess.CompletedProcess(argv, 0, b"H 100644 abc 0 nopath\0", b"")
        return clean(argv, **kwargs)

    monkeypatch.setattr(mc.subprocess, "run", run)

    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        assert mc.get_git_info(tmp_path) == ERROR

    # A parsing bug must not vanish silently into the fallback chain.
    assert _warnings_naming_value_error(caplog), caplog.text


def test_retry_value_error_is_reported_not_raised(tmp_path, monkeypatch, caplog):
    """The ValueError backstop on the WSL worktree retry logs too, not only the first attempt."""
    monkeypatch.delenv("MOSQUITO_CFD_COMMIT", raising=False)
    calls: list[dict[str, str] | None] = []

    def collect(cwd, env):
        calls.append(env)
        raise ValueError("retry" if env is not None else "first")

    monkeypatch.setattr(mc, "_collect_git_info", collect)
    monkeypatch.setattr(mc, "_worktree_retry_env", lambda _: {"GIT_DIR": "x"})

    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        assert mc.get_git_info(tmp_path) == ERROR

    assert len(calls) == 2 and calls[1] is not None
    messages = [r.getMessage() for r in _warnings_naming_value_error(caplog)]
    assert any("'retry'" in m for m in messages), caplog.text
    assert any("'first'" in m for m in messages), caplog.text


@pytest.mark.parametrize(
    "exists",
    [
        pytest.param(False, id="missing-dir-OSError"),
        pytest.param(True, id="non-repo-dir-CalledProcessError"),
    ],
)
def test_expected_git_failures_are_not_logged(exists, tmp_path, monkeypatch, caplog):
    """Expected failures (missing directory, not a repository) log nothing."""
    _isolate_env(monkeypatch, tmp_path)
    monkeypatch.delenv("MOSQUITO_CFD_COMMIT", raising=False)
    # Stop git's repository discovery at tmp_path, so an enclosing repo cannot be found.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    target = tmp_path / "not-a-repo"
    if exists:
        target.mkdir()

    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        assert mc.get_git_info(target) == ERROR

    assert not caplog.records, caplog.text


def test_missing_origin_does_not_fail_collection(tmp_path, monkeypatch):
    repo = _make_repo(tmp_path, monkeypatch)

    info = _info(repo)

    assert info["dirty"] is False
    assert info["branch"] == "main"
    assert len(info["commit"]) == 40
    assert "repository" not in info


@pytest.mark.parametrize("dirty", [False, True], ids=["clean", "dirty"])
def test_git_argv_exact(dirty, tmp_path, monkeypatch):
    _write(tmp_path, "new.py", b"x\n")
    calls = []
    status = b"?? new.py\0" if dirty else b""
    scripted = _scripted_run(status=status, calls=calls)
    env_passed = []

    def run(argv, **kwargs):
        env_passed.append("env" in kwargs)
        return scripted(argv, **kwargs)

    monkeypatch.setattr(mc.subprocess, "run", run)

    info = mc.get_git_info(tmp_path)

    # Spec: on the first attempt no command gets an env of its own; all inherit the caller's.
    assert env_passed == [False] * 6

    here = str(tmp_path)
    top = os.fsdecode(os.fsencode(here))
    assert [(argv, cwd) for argv, cwd, _ in calls] == [
        (["git", "rev-parse", "HEAD"], here),
        (["git", "symbolic-ref", "--short", "HEAD"], here),
        (["git", "rev-parse", "--show-toplevel"], here),
        (
            [
                "git",
                "--no-optional-locks",
                "status",
                "--porcelain=v1",
                "-z",
                "--untracked-files=all",
                "--no-renames",
                "--ignore-submodules=none",
            ],
            top,
        ),
        (["git", "--no-optional-locks", "ls-files", "-v", "-s", "-z"], top),
        (["git", "remote", "get-url", "origin"], top),
    ]
    assert [text for _, _, text in calls][2:5] == [False, False, False]
    assert info["dirty"] is dirty


# --- fix-provenance-missing-dirty (#234): the baked commit only when no repository is visible ---

_BAKED_SHA = "b" * 40
_BAKED_DICT = {"commit": _BAKED_SHA, "source": "docker-image-build-arg"}
_POSIX = pytest.mark.skipif(os.name == "nt", reason="POSIX-only filesystem behaviour")


@pytest.fixture
def baked_recorder(monkeypatch):
    """A valid baked commit, with ``_baked_commit_env`` replaced by a recorder.

    The recorder returns a valid SHA, so a gate that wrongly consults it returns the baked dict and
    the failure shows it. It never raises ``ValueError``, which the backstop would swallow.
    """
    monkeypatch.setenv("MOSQUITO_CFD_COMMIT", _BAKED_SHA)
    calls: list[bool] = []

    def recorder():
        calls.append(True)
        return _BAKED_SHA

    monkeypatch.setattr(mc, "_baked_commit_env", recorder)
    return calls


def _make_dir_link(link: Path, target: Path) -> None:
    """A directory symlink, or on Windows without the privilege, a directory junction."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            pytest.skip("cannot create a directory symlink here")
        import _winapi

        _winapi.CreateJunction(str(target), str(link))


# (a)-(d): an unexpected ValueError never yields the baked commit.


# Case (a) does not isolate the ValueError flag: a NUL also makes the .git check fail closed.
# Cases (b)-(d) carry the flag.
def test_value_error_nul_path_never_yields_baked_commit(
    no_repo_above, baked_recorder, caplog
):
    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        result = mc.get_git_info(no_repo_above / "a\0b")

    assert result == ERROR
    assert baked_recorder == []
    assert _warnings_naming_value_error(caplog), caplog.text


def test_value_error_malformed_ls_files_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch, caplog
):
    clean = _scripted_run()

    def run(argv, **kwargs):
        if _subcommand(argv)[:1] == ["ls-files"]:
            return subprocess.CompletedProcess(argv, 0, b"H 100644 abc 0 nopath\0", b"")
        return clean(argv, **kwargs)

    monkeypatch.setattr(mc.subprocess, "run", run)

    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        result = mc.get_git_info(no_repo_above)

    assert result == ERROR
    assert baked_recorder == []
    assert _warnings_naming_value_error(caplog), caplog.text


@pytest.mark.parametrize(
    ("direct", "retry"),
    [
        pytest.param(
            ValueError("direct"), subprocess.CalledProcessError(128, "git"), id="c"
        ),
        pytest.param(
            subprocess.CalledProcessError(128, "git"), ValueError("retry"), id="d"
        ),
    ],
)
def test_value_error_on_either_attempt_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch, caplog, direct, retry
):
    def collect(cwd, env):
        raise retry if env is not None else direct

    monkeypatch.setattr(mc, "_collect_git_info", collect)
    monkeypatch.setattr(mc, "_worktree_retry_env", lambda _: {"GIT_DIR": "x"})

    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        result = mc.get_git_info(no_repo_above)

    assert result == ERROR
    assert baked_recorder == []
    assert _warnings_naming_value_error(caplog), caplog.text


def test_value_error_then_successful_retry_returns_the_retry(
    no_repo_above, baked_recorder, monkeypatch
):
    retried = {"commit": "r" * 40, "branch": "main", "dirty": False}

    def collect(cwd, env):
        if env is None:
            raise ValueError("direct")
        return dict(retried)

    monkeypatch.setattr(mc, "_collect_git_info", collect)
    monkeypatch.setattr(mc, "_worktree_retry_env", lambda _: {"GIT_DIR": "x"})

    assert mc.get_git_info(no_repo_above) == retried


# (e)-(i2): a visible repository never yields the baked commit.


def test_visible_git_dir_after_partway_failure_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch
):
    # (e) rev-parse HEAD succeeds, then status fails: git ran on a real tree.
    (no_repo_above / ".git").mkdir()
    monkeypatch.setattr(mc.subprocess, "run", _scripted_run(fail=["status"]))

    assert mc.get_git_info(no_repo_above) == ERROR
    assert baked_recorder == []


def _git_file_parent(root: Path) -> Path:
    """``root/outer/.git`` is a non-Windows pointer file; returns ``root/outer/sub``."""
    outer = root / "outer"
    outer.mkdir()
    (outer / ".git").write_text("gitdir: /nonexistent\n", encoding="utf-8")
    sub = outer / "sub"
    sub.mkdir()
    return sub


def test_git_file_in_a_parent_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch
):
    # (f)
    sub = _git_file_parent(no_repo_above)
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)

    assert mc.get_git_info(sub) == ERROR
    assert baked_recorder == []


def test_relative_repo_path_under_a_git_file_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch
):
    # (f2) Path(".") has no parents until made absolute.
    sub = _git_file_parent(no_repo_above)
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)
    monkeypatch.chdir(sub)

    assert mc.get_git_info(Path(".")) == ERROR
    assert baked_recorder == []


def test_git_dir_env_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch
):
    # (g)
    monkeypatch.setenv("GIT_DIR", str(no_repo_above / "elsewhere.git"))
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)

    assert mc.get_git_info(no_repo_above) == ERROR
    assert baked_recorder == []


@pytest.mark.parametrize(
    "error", [PermissionError, ValueError], ids=lambda e: e.__name__
)
def test_an_unreadable_git_candidate_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch, error
):
    # (h) A check that cannot be completed fails closed.
    real = os.lstat
    raised: list[str] = []

    def lstat(path, *args, **kwargs):
        if os.path.basename(os.fspath(path)) == ".git":
            raised.append(os.fspath(path))
            raise error("cannot check")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)
    monkeypatch.setattr(mc.os, "lstat", lstat)

    assert mc.get_git_info(no_repo_above) == ERROR
    assert baked_recorder == []
    assert os.path.join(os.path.abspath(no_repo_above), ".git") in raised


@_POSIX
@pytest.mark.skipif(
    os.name != "nt" and os.geteuid() == 0, reason="root ignores directory permissions"
)
def test_a_locked_parent_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch
):
    # (h2) A real EACCES from lstat.
    locked = no_repo_above / "locked"
    child = locked / "child"
    child.mkdir(parents=True)
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)
    locked.chmod(0)
    try:
        result = mc.get_git_info(child)
    finally:
        locked.chmod(0o755)

    assert result == ERROR
    assert baked_recorder == []


@_POSIX
def test_a_dangling_git_symlink_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch
):
    # (h3) exists() is False for a dangling link; lstat() still sees the entry.
    os.symlink(no_repo_above / "nowhere", no_repo_above / ".git")
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)

    assert mc.get_git_info(no_repo_above) == ERROR
    assert baked_recorder == []


@_POSIX
def test_a_deleted_working_directory_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch
):
    # (h4) abspath/realpath of "." raise FileNotFoundError: that counts as visible, not absent.
    gone = no_repo_above / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)

    assert mc.get_git_info(Path(".")) == ERROR
    assert baked_recorder == []


def test_a_link_into_a_repository_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch
):
    # (i) Git discovers from the physical path: realpath finds the repository.
    (no_repo_above / "repo" / ".git").mkdir(parents=True)
    (no_repo_above / "repo" / "sub").mkdir()
    (no_repo_above / "elsewhere").mkdir()
    link = no_repo_above / "elsewhere" / "link"
    _make_dir_link(link, no_repo_above / "repo" / "sub")
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)

    assert mc.get_git_info(link) == ERROR
    assert baked_recorder == []


def test_a_link_inside_a_repository_never_yields_baked_commit(
    no_repo_above, baked_recorder, monkeypatch
):
    # (i2) abspath walks the logical parents too, so this over-detects and fails closed.
    (no_repo_above / "repo" / ".git").mkdir(parents=True)
    (no_repo_above / "plain").mkdir()
    link = no_repo_above / "repo" / "link"
    _make_dir_link(link, no_repo_above / "plain")
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)

    assert mc.get_git_info(link) == ERROR
    assert baked_recorder == []


# The baked commit is still used when no repository is visible (pins, except the identity test).


def _git_not_installed(argv, **kwargs):
    raise FileNotFoundError(2, "No such file or directory", "git")


def _sibling_layout(root: Path) -> Path:
    """``<root>/cfd/mosquito-cfd`` beside ``IAMReX/.git`` and above ``vendor/x/.git``."""
    (root / "cfd" / "IAMReX" / ".git").mkdir(parents=True)
    target = root / "cfd" / "mosquito-cfd"
    (target / "vendor" / "x" / ".git").mkdir(parents=True)
    return target


@pytest.mark.parametrize(
    ("case", "run"),
    [
        ("plain", _all_fail_run),
        ("git_not_installed", _git_not_installed),
        ("empty_git_dir", _all_fail_run),
        ("file_repo_path", _all_fail_run),
        ("siblings_and_children", _all_fail_run),
    ],
)
def test_the_baked_commit_is_still_used_when_no_repository_is_visible(
    no_repo_above, monkeypatch, case, run
):
    monkeypatch.setenv("MOSQUITO_CFD_COMMIT", _BAKED_SHA)
    monkeypatch.setattr(mc.subprocess, "run", run)
    repo_path = no_repo_above
    if case == "empty_git_dir":
        monkeypatch.setenv("GIT_DIR", "")
    elif case == "file_repo_path":
        repo_path = no_repo_above / "file.txt"
        repo_path.write_text("x", encoding="utf-8")
    elif case == "siblings_and_children":
        repo_path = _sibling_layout(no_repo_above)

    assert mc.get_git_info(repo_path) == _BAKED_DICT


def test_the_baked_source_is_the_provenance_constant(no_repo_above, monkeypatch):
    # The writer must return the reader's constant itself, not an equal literal. Looked up
    # inside the test, so a missing name fails this test alone.
    from mosquito_cfd import _provenance

    monkeypatch.setenv("MOSQUITO_CFD_COMMIT", _BAKED_SHA)
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)

    result = mc.get_git_info(no_repo_above)

    assert result == _BAKED_DICT
    assert result["source"] is _provenance.BAKED_COMMIT_SOURCE


def _gate_warnings(caplog) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == mc.__name__
        and r.levelno == logging.WARNING
        and "baked" in r.getMessage()
    ]


@pytest.mark.parametrize("case", ["git_dir_entry", "git_dir_env", "uncheckable"])
def test_a_refused_baked_commit_leaves_a_warning_naming_why(
    no_repo_above, monkeypatch, caplog, case
):
    monkeypatch.delenv("MOSQUITO_CFD_COMMIT", raising=False)
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)
    git = no_repo_above / ".git"
    if case == "git_dir_entry":
        git.mkdir()
        expected = [str(git)]
    elif case == "git_dir_env":
        monkeypatch.setenv("GIT_DIR", str(no_repo_above / "elsewhere.git"))
        expected = ["GIT_DIR"]
    else:
        real = os.lstat

        def lstat(path, *args, **kwargs):
            if os.path.basename(os.fspath(path)) == ".git":
                raise PermissionError(13, "denied", os.fspath(path))
            return real(path, *args, **kwargs)

        monkeypatch.setattr(mc.os, "lstat", lstat)
        expected = [str(git), "cannot be checked"]

    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        assert mc.get_git_info(no_repo_above) == ERROR

    warnings = _gate_warnings(caplog)
    assert len(warnings) == 1, caplog.text
    for text in expected:
        assert text in warnings[0], warnings[0]


@pytest.mark.parametrize("git_dir", [None, "elsewhere.git"])
def test_an_unresolvable_working_directory_leaves_a_warning(
    no_repo_above, monkeypatch, caplog, git_dir
):
    # repo_path=None (both production callers) with Path.cwd() failing, as for a deleted
    # working directory: the refusal still names why, with or without GIT_DIR.
    def cwd():
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setenv("MOSQUITO_CFD_COMMIT", _BAKED_SHA)
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)
    monkeypatch.setattr(mc.Path, "cwd", staticmethod(cwd))
    if git_dir is None:
        monkeypatch.delenv("GIT_DIR", raising=False)
    else:
        monkeypatch.setenv("GIT_DIR", str(no_repo_above / git_dir))

    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        assert mc.get_git_info() == ERROR

    warnings = _gate_warnings(caplog)
    assert len(warnings) == 1, caplog.text
    assert "calling directory" in warnings[0], warnings[0]
    assert "cannot be resolved" in warnings[0], warnings[0]


def test_no_repository_visible_logs_no_gate_warning(no_repo_above, monkeypatch, caplog):
    monkeypatch.delenv("MOSQUITO_CFD_COMMIT", raising=False)
    monkeypatch.setattr(mc.subprocess, "run", _all_fail_run)

    with caplog.at_level(logging.WARNING, logger=mc.__name__):
        assert mc.get_git_info(no_repo_above) == ERROR

    assert not caplog.records, caplog.text
