"""Tests for the production-box settling study's launch, records and pins (PR 1c).

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirements "Study launch" and "Study records and pins". Each test
names the scenario it implements. Git is always injected (``runner=`` or ``is_ancestor=``): CI
clones shallow, and no test calls git on this repository.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from mosquito_cfd.benchmarks import production_settling_report as rep

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "production_settling.py"
HEAD = "2" * 40


def _cli():
    spec = importlib.util.spec_from_file_location("production_settling_cli", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeGit:
    """A ``subprocess.run`` fake for the git calls of launch, provenance and ancestry."""

    def __init__(self, *, fetch=0, porcelain="", ancestor=0, head=HEAD):
        self.fetch, self.porcelain, self.ancestor, self.head = (
            fetch,
            porcelain,
            ancestor,
            head,
        )
        self.calls: list[list[str]] = []

    def __call__(self, argv, **kwargs):
        args = list(argv[1:])
        self.calls.append(args)
        out, code = b"", 0
        if args[:1] == ["fetch"]:
            code = self.fetch
        elif args[:2] == ["rev-parse", "HEAD"]:
            out = (self.head + "\n").encode()
        elif args[:1] == ["rev-parse"]:
            code = 0
        elif args[:1] == ["status"]:
            out = self.porcelain.encode()
        elif args[:2] == ["ls-files", "-v"]:
            out = b""
        elif args[:2] == ["merge-base", "--is-ancestor"]:
            code = self.ancestor
        elif args[:1] == ["show"]:
            rel = args[1].split(":", 1)[1]
            path = REPO / rel
            out, code = (path.read_bytes(), 0) if path.exists() else (b"", 128)
        else:
            raise AssertionError(f"unexpected git call {args}")
        return subprocess.CompletedProcess(argv, code, out, b"")


# ------------------------------------------------------------------ launch


def test_launch_refusals(tmp_path):
    """Scenario: Launch refusals."""
    records = tmp_path / "records"
    # A stand-in checkout, so that no refusal (or a mutant of one) writes into the repository.
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    cases = [
        (FakeGit(fetch=1), records, "fetch"),
        (FakeGit(porcelain=" M src/x.py\n"), records, "dirty"),
        (FakeGit(ancestor=1), records, "ancestor"),
        (FakeGit(), checkout / "examples" / "records", "inside the repository"),
    ]
    for runner, folder, reason in cases:
        with pytest.raises(rep.LaunchRefused, match=reason):
            rep.launch(checkout, folder, runner=runner)
        assert not (folder / "launch.json").exists()
    state = rep.launch(checkout, records, runner=FakeGit())
    written = json.loads((records / "launch.json").read_text(encoding="utf-8"))
    assert written == state
    assert written["start_commit"] == HEAD
    assert written["git_status_porcelain"] == ""
    assert written["launched_at"]


def test_launch_fetches_before_checking_ancestry(tmp_path):
    runner = FakeGit()
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    rep.launch(checkout, tmp_path / "records", runner=runner)
    order = [c[0] for c in runner.calls]
    assert order.index("fetch") < order.index("merge-base")
    assert ["merge-base", "--is-ancestor", "HEAD", "origin/main"] in runner.calls


IDENTITY = ("-c", "user.name=Study Test", "-c", "user.email=study-test@example.invalid")


def _confined(root: Path):
    """``subprocess.run`` for git, refusing any call outside ``root``."""

    def run(argv, *, cwd, **kwargs):
        assert Path(cwd).resolve().is_relative_to(root.resolve()), cwd
        assert argv[0] == "git"
        return subprocess.run(argv, cwd=cwd, **kwargs)

    return run


def _git(run, cwd: Path, *args: str) -> str:
    done = run(["git", *IDENTITY, *args], cwd=cwd, capture_output=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.decode().strip()


def test_launch_in_a_temporary_repository(tmp_path):
    """Scenario: Launch refusals, on a real repository under a temporary directory.

    The test repository gets its own git identity, and every git call is confined to the
    temporary directory, so the real repository is never touched.
    """
    run = _confined(tmp_path)
    origin, checkout = tmp_path / "origin.git", tmp_path / "checkout"
    _git(run, tmp_path, "init", "--bare", "-b", "main", str(origin))
    _git(run, tmp_path, "clone", str(origin), str(checkout))
    (checkout / "README.md").write_text("study\n", encoding="utf-8")
    _git(run, checkout, "add", "README.md")
    _git(run, checkout, "commit", "-m", "first")
    _git(run, checkout, "push", "origin", "HEAD:main")
    records = tmp_path / "records"

    state = rep.launch(checkout, records, runner=run)
    assert state["start_commit"] == _git(run, checkout, "rev-parse", "HEAD")
    assert state["git_status_porcelain"] == ""

    (checkout / "stray.txt").write_text("x\n", encoding="utf-8")
    with pytest.raises(rep.LaunchRefused, match="dirty"):
        rep.launch(checkout, tmp_path / "records_dirty", runner=run)
    (checkout / "stray.txt").unlink()

    (checkout / "README.md").write_text("study, unpushed\n", encoding="utf-8")
    _git(run, checkout, "commit", "-am", "not on origin/main")
    with pytest.raises(rep.LaunchRefused, match="ancestor"):
        rep.launch(checkout, tmp_path / "records_ahead", runner=run)

    with pytest.raises(rep.LaunchRefused, match="inside the repository"):
        rep.launch(checkout, checkout / "records", runner=run)


def test_the_launch_cli_refuses_records_inside_the_repository(tmp_path, capsys):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    code = _cli().main(
        [
            "launch",
            "--repo-root",
            str(checkout),
            "--records-dir",
            str(checkout / "records"),
        ]
    )
    assert code == 1
    assert "inside the repository" in capsys.readouterr().err
    assert not (checkout / "records").exists()
