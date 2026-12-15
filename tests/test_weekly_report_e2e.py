"""Opt-in end-to-end test of the deck build (House Style Deck, Report Provenance Metadata).

The other weekly-report tests replace Node, the vault helper and PowerPoint with fakes. This one
runs the real ones: ``weekly_report.py init``, then ``deck`` (the plan, the math images in
Calibri, ``make_deck.js`` with the vault helper under Node 22, the PowerPoint read-back by
``scripts/weekly_report_deck_check.ps1``, ``compare_deck`` and ``compare_media``), then
``metadata``, on the ``good/`` fixture in a scratch vault repository.

It runs only when ``WEEKLY_REPORT_DECK_STYLE`` names the vault's ``deck-style/`` folder with
its ``node_modules`` installed (``npm ci --ignore-scripts``), and is skipped unless Node 22,
Windows PowerShell, PowerPoint and Calibri are all present. PowerPoint starts and quits during
the check; close it first, since a deck open in it can block the read-back.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from _git_fakes import git, make_repo

from mosquito_cfd import weekly_report as wr

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "weekly_report.py"
GOOD = ROOT / "tests" / "fixtures" / "weekly_report" / "good"
DATE = "2026-12-07"
ENV = "WEEKLY_REPORT_DECK_STYLE"
TIMEOUT_S = 900


def _skip_unless_tools() -> Path:
    """The helper ``ENV`` names; skip when it is unset or a tool is missing.

    An ``ENV`` that is set but names no usable helper fails: the run was asked for.
    """
    given = os.environ.get(ENV)
    if not given:
        pytest.skip(f"set {ENV} to the vault's deck-style folder to run this test")
    helper = Path(given)
    assert (helper / "house_style.js").is_file(), f"{ENV}={given}: no house_style.js"
    assert (helper / "node_modules" / ".package-lock.json").is_file(), (
        f"{ENV}={given}: node_modules is not installed; run `npm ci --ignore-scripts`"
    )
    if sys.platform != "win32":
        pytest.skip("the deck check needs Windows PowerShell and PowerPoint")
    if shutil.which("powershell") is None:
        pytest.skip("powershell is not on PATH")
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    version = subprocess.run(
        [node, "--version"], capture_output=True, text=True, timeout=30
    ).stdout.strip()
    if not re.fullmatch(r"v22\.[0-9]+\.[0-9]+", version):
        pytest.skip(f"the deck helper needs Node 22, found {version or 'nothing'}")
    import winreg

    try:
        winreg.CloseKey(
            winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"PowerPoint.Application\CLSID")
        )
    except OSError:
        pytest.skip("PowerPoint is not installed")
    from matplotlib import font_manager

    try:
        font = font_manager.findfont(
            font_manager.FontProperties(family="Calibri"), fallback_to_default=False
        )
    except ValueError:
        pytest.skip("Calibri is not installed here")
    if not Path(font).name.lower().startswith("calibri"):
        pytest.skip(f"Calibri resolves to {Path(font).name}")
    return helper


def _head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").decode().strip()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.keep_calibri
def test_init_deck_metadata_end_to_end(tmp_path, monkeypatch):
    """init, deck and metadata with the real helper, Node, PowerPoint and Calibri."""
    source = _skip_unless_tools()
    profile = os.environ.get("USERPROFILE")
    vault = make_repo(
        tmp_path,
        monkeypatch,
        {"README.txt": b"vault\n", ".gitignore": b"node_modules/\n"},
        name="vault",
    )
    shutil.copytree(source, vault / "deck-style")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "deck-style")
    helper_commit = git(vault, "rev-parse", "HEAD").decode().strip()
    mosquito = make_repo(tmp_path, monkeypatch, {"x.py": b"x\n"}, name="mosquito")
    git(mosquito, "update-ref", "refs/remotes/origin/main", "HEAD")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    env = dict(os.environ)
    if profile is not None:
        # git stays isolated through HOME; PowerShell and PowerPoint get the real profile.
        env["USERPROFILE"] = profile

    def run(*argv: str) -> dict:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), *argv],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=TIMEOUT_S,
        )
        assert proc.returncode == 0, (argv[0], proc.stdout, proc.stderr)
        return json.loads(proc.stdout)

    reports = vault / "weekly-reports"
    reports.mkdir()
    run("init", "--reports-dir", str(reports), "--date", DATE)
    folder = reports / DATE
    assert (folder / "deck").is_dir() and (folder / ".gitattributes").is_file()
    shutil.copy(GOOD / "report.md", folder / "report.md")
    shutil.copy(GOOD / "spec.json", folder / "spec.json")
    shutil.copytree(GOOD / "figures", folder / "figures", dirs_exist_ok=True)
    shutil.copytree(GOOD / "scripts", folder / "scripts", dirs_exist_ok=True)

    preview = tmp_path / "preview"
    built = run(
        "deck",
        str(folder),
        str(folder / "spec.json"),
        "--preview",
        str(preview),
        "--repo",
        str(mosquito),
    )
    pptx = folder / "report.pptx"
    assert Path(built["deck"]) == pptx.resolve()
    assert built["extra_slides"] == []
    # The same plan as the committed golden one.
    assert json.loads((folder / "deck.json").read_text(encoding="utf-8")) == json.loads(
        (GOOD / "deck.json").read_text(encoding="utf-8")
    )
    slides = len(json.loads((GOOD / "observed.json").read_text(encoding="utf-8-sig")))
    with zipfile.ZipFile(pptx) as deck_zip:
        names = deck_zip.namelist()
    assert (
        len([n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)])
        == slides
    )
    assert len(list(preview.glob("*.png"))) == slides
    assert not [
        p.name for p in folder.iterdir() if p.name.startswith((".report-", ".deck-"))
    ]

    stamp = json.loads((folder / "build.json").read_text(encoding="utf-8"))
    plan = json.loads((folder / "deck.json").read_text(encoding="utf-8"))
    figures = {item["figure"]["file"] for item in plan["items"] if item.get("figure")}
    images = {p.relative_to(folder).as_posix() for p in (folder / "deck").glob("*.png")}
    assert figures and images
    assert set(stamp["files"]) == {
        "report.md",
        "deck.json",
        "make_deck.js",
        "report.pptx",
        *images,
        *figures,
    }
    assert stamp["files"]["report.pptx"] == _sha256(pptx)
    for rel, digest in stamp["files"].items():
        assert _sha256(folder / rel) == digest, rel
    assert re.fullmatch(r"v22\.[0-9]+\.[0-9]+", stamp["tool_versions"]["node"])
    for key in ("text_font", "pptxgenjs", "jszip"):
        assert stamp["tool_versions"][key] != "not installed", key
    assert stamp["deck_style"]["commit"] == helper_commit
    assert stamp["deck_style"]["dirty"] is False
    spec = json.loads((folder / "spec.json").read_text(encoding="utf-8"))
    assert stamp["spec_sha256"] == wr.spec_sha256(spec)
    assert stamp["mosquito_cfd"] == {"commit": _head(mosquito), "dirty": False}

    run("metadata", str(folder), str(folder / "spec.json"), "--repo", str(mosquito))
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    assert "report.pptx" in meta["outputs"]
    assert meta["tool_versions"] == stamp["tool_versions"]
    assert meta["deck_style"] == stamp["deck_style"]
    assert meta["repos"]["vault"]["commit"] == helper_commit
    assert meta["repos"]["mosquito_cfd"] == stamp["mosquito_cfd"]


@pytest.mark.keep_calibri
def test_async_extra_slides_are_kept(tmp_path):
    """An async ``extraSlides`` that awaits before adding its slide still adds it (R14-I4)."""
    helper = _skip_unless_tools()
    folder = tmp_path / "reports" / DATE
    shutil.copytree(GOOD, folder)
    subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "deck",
            str(folder),
            str(folder / "spec.json"),
            "--plan-only",
            "--deck-style",
            str(helper),
        ],
        check=True,
        capture_output=True,
        timeout=TIMEOUT_S,
    )
    script = folder / "make_deck.js"
    text = script.read_text(encoding="utf-8")
    hook = "extraSlides: (pres, blocks) => {},"
    assert text.count(hook) == 1
    script.write_text(
        text.replace(
            hook,
            "extraSlides: async (pres, blocks) => {\n"
            "        await new Promise((resolve) => setTimeout(resolve, 50));\n"
            '        blocks.contentSlide(pres, "A one-off slide");\n'
            "      },",
        ),
        encoding="utf-8",
    )
    out = folder / "out.pptx"
    env = dict(os.environ, NODE_PATH=str(helper / "node_modules"))
    subprocess.run(
        [shutil.which("node"), str(script), str(out)],
        cwd=folder,
        env=env,
        check=True,
        capture_output=True,
        timeout=TIMEOUT_S,
    )
    with zipfile.ZipFile(out) as deck_zip:
        slides = [
            n
            for n in deck_zip.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)
        ]
    planned = len(json.loads((GOOD / "observed.json").read_text(encoding="utf-8")))
    assert len(slides) == planned + 1
