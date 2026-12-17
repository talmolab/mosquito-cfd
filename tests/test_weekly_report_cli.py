"""Report CLI and Report Folder Layout tests for ``scripts/weekly_report.py`` (add-weekly-report-command).

``main(argv)`` runs in-process (loaded with ``spec_from_file_location``, the scripts/ convention);
one subprocess smoke run checks the real entry point. Git runs on temporary repositories only:
the mosquito-cfd side is ``--repo`` for ``metadata`` and, for ``deck``, the code checkout
(``_code_checkout``, patched to a temporary repository); ``origin/main`` is made with
``update-ref``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest
from _git_fakes import git, make_repo, recording_run, write_file

from mosquito_cfd import weekly_report as wr
from mosquito_cfd import weekly_report_deck as deck_module

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "weekly_report.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "weekly_report"
DATE = "2026-12-07"


def _load():
    spec = importlib.util.spec_from_file_location("weekly_report_cli", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cli = _load()


def _run(argv, capsys):
    code = cli.main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def _json(out):
    return json.loads(out)


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """Isolated git config and a ceiling at tmp_path, so tmp folders are never in a repo."""
    make_repo(tmp_path, monkeypatch, name="_isolation")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    return tmp_path


# ---------------------------------------------------------------------------
# window / init
# ---------------------------------------------------------------------------


def test_required_reports_dir(capsys):
    """Scenario: Required reports dir."""
    with pytest.raises(SystemExit) as exc:
        cli.main(["window", "--date", DATE])
    assert exc.value.code != 0
    assert "--reports-dir" in capsys.readouterr().err


def test_window_prints_json(isolated, capsys):
    """``window`` prints start, end and start_source."""
    code, out, _ = _run(
        ["window", "--reports-dir", str(isolated / "reports"), "--date", DATE], capsys
    )
    assert code == 0
    assert _json(out) == {
        "start": "2026-11-30",
        "end": DATE,
        "start_source": "fallback_7d",
    }


def test_override_directory(isolated, capsys):
    """Scenario: Override directory."""
    reports = isolated / "reports"
    code, out, _ = _run(["init", "--reports-dir", str(reports), "--date", DATE], capsys)
    assert code == 0, out
    assert (reports / DATE / "figures").is_dir() and (
        reports / DATE / "scripts"
    ).is_dir()
    data = _json(out)
    assert data["start_source"] == "fallback_7d"
    assert Path(data["folder"]) == (reports / DATE).resolve()


@pytest.mark.parametrize("bad", ["2026-13-01", "2026-12-7", "20261207"])
def test_malformed_date(isolated, capsys, bad):
    """Scenario: Malformed date."""
    code, out, err = _run(
        ["window", "--reports-dir", str(isolated), "--date", bad], capsys
    )
    assert code != 0
    assert len(err.strip().splitlines()) == 1 and "Traceback" not in err
    assert bad in err


def _vault(
    tmp_path, monkeypatch, files=None, *, commit=True, layout="notes/weekly-reports/"
):
    repo = make_repo(
        tmp_path,
        monkeypatch,
        {"README.txt": b"vault\n", **(files or {})},
        name="vault",
        commit=commit,
    )
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    reports = repo / layout
    reports.mkdir(parents=True, exist_ok=True)
    return repo, reports


def _init(reports, capsys, *extra):
    return _run(["init", "--reports-dir", str(reports), "--date", DATE, *extra], capsys)


def _snapshot(folder: Path):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


@pytest.mark.parametrize("flag", [[], ["--overwrite-draft"]])
def test_committed_report_is_never_overwritten(tmp_path, monkeypatch, capsys, flag):
    """Scenario: Committed report is never overwritten."""
    repo, reports = _vault(
        tmp_path, monkeypatch, {f"notes/weekly-reports/{DATE}/report.md": b"done\n"}
    )
    before = _snapshot(reports / DATE)
    code, _, err = _init(reports, capsys, *flag)
    assert code != 0 and "tracked" in err
    assert _snapshot(reports / DATE) == before


def test_draft_refused_without_the_flag(tmp_path, monkeypatch, capsys):
    """Scenario: Draft refused without the flag."""
    _, reports = _vault(tmp_path, monkeypatch)
    write_file(reports, f"{DATE}/report.md", b"draft\n")
    before = _snapshot(reports / DATE)
    code, _, err = _init(reports, capsys)
    assert code != 0 and "--overwrite-draft" in err
    assert _snapshot(reports / DATE) == before


def test_draft_cleared_with_the_flag(tmp_path, monkeypatch, capsys):
    """Scenario: Draft cleared with the flag."""
    _, reports = _vault(tmp_path, monkeypatch)
    folder = reports / DATE
    write_file(folder, "metadata.json", b"{}\n")
    write_file(folder, "report.md", b"draft\n")
    write_file(folder, "report.pptx", b"PK draft deck")
    write_file(folder, "deck.json", b"{}\n")
    write_file(folder, "build.json", b"{}\n")
    write_file(folder, "deck/1-key.png", b"png")
    write_file(folder, "runs/a.json", b"{}\n")
    write_file(folder, "figures/a.png", b"png")
    write_file(folder, "scripts/a.py", b"print()\n")
    write_file(folder, "make_deck.js", b"// hand-edited\n")
    write_file(folder, "notes.txt", b"keep me\n")
    write_file(folder, "report.html", b"<p>old</p>\n")
    write_file(folder, ".gitattributes", b"* text=auto\n")
    code, out, _ = _init(reports, capsys, "--overwrite-draft")
    assert code == 0
    for gone in (
        "metadata.json",
        "report.md",
        "report.pptx",
        "deck.json",
        "build.json",
    ):
        assert not (folder / gone).exists(), gone
    for empty in ("figures", "scripts", "deck"):
        assert list((folder / empty).iterdir()) == [], empty
    assert [p for p in (folder / "runs").rglob("*") if p.is_file()] == []
    assert (folder / ".gitattributes").read_bytes() == b"* -text\n"
    assert (folder / "make_deck.js").read_bytes() == b"// hand-edited\n"
    assert (folder / "notes.txt").read_bytes() == b"keep me\n"
    assert (folder / "report.html").read_bytes() == b"<p>old</p>\n"
    kept = _json(out)["kept"]
    assert sorted(kept) == ["make_deck.js", "notes.txt", "report.html"]


def test_init_creates_deck_folder_and_gitattributes(isolated, capsys):
    """Report Folder Layout: init creates figures/, scripts/ and deck/ and .gitattributes."""
    reports = isolated / "reports"
    code, out, err = _init(reports, capsys)
    assert code == 0, err
    folder = reports / DATE
    for sub in ("figures", "scripts", "deck"):
        assert (folder / sub).is_dir() and list((folder / sub).iterdir()) == []
    assert (folder / ".gitattributes").read_bytes() == b"* -text\n"
    assert not (folder / "runs").exists()


def test_committed_folder_removed_from_the_index_is_still_tracked(
    tmp_path, monkeypatch, capsys
):
    """Scenario: Committed folder removed from the index is still tracked."""
    repo, reports = _vault(
        tmp_path, monkeypatch, {f"notes/weekly-reports/{DATE}/report.md": b"done\n"}
    )
    git(reports, "rm", "-q", "--cached", "-r", DATE)
    before = _snapshot(reports / DATE)
    code, _, _ = _init(reports, capsys, "--overwrite-draft")
    assert code != 0
    assert _snapshot(reports / DATE) == before


def test_committed_folder_deleted_from_disk_is_still_tracked(
    tmp_path, monkeypatch, capsys
):
    """A committed report folder deleted from the working tree is still in HEAD: refused, and
    not recreated as a draft."""
    _, reports = _vault(
        tmp_path, monkeypatch, {f"notes/weekly-reports/{DATE}/report.md": b"done\n"}
    )
    shutil.rmtree(reports / DATE)
    code, _, err = _init(reports, capsys)
    assert code != 0 and "tracked" in err, err
    assert not (reports / DATE).exists()


def test_draft_cleared_in_an_unborn_repo(tmp_path, monkeypatch, capsys):
    """Scenario: Draft cleared in an unborn repo."""
    _, reports = _vault(tmp_path, monkeypatch, commit=False)
    assert wr.repo_head_state(reports) == "unborn"
    write_file(reports, f"{DATE}/report.md", b"draft\n")
    code, _, err = _init(reports, capsys, "--overwrite-draft")
    assert code == 0, err
    assert not (reports / DATE / "report.md").exists()


def test_draft_outside_any_repo_is_untracked(isolated, capsys):
    """A draft folder outside any repository is untracked: the flag clears it."""
    reports = isolated / "plain-reports"
    write_file(reports, f"{DATE}/report.md", b"draft\n")
    assert wr.date_folder_tracked(reports, DATE) is False
    code, _, err = _init(reports, capsys, "--overwrite-draft")
    assert code == 0, err
    assert not (reports / DATE / "report.md").exists()


def test_staged_only_folder_is_tracked(tmp_path, monkeypatch, capsys):
    """Scenario: Staged-only folder is tracked."""
    repo, reports = _vault(tmp_path, monkeypatch)
    write_file(reports, f"{DATE}/report.md", b"draft\n")
    git(repo, "add", "-A")
    code, _, _ = _init(reports, capsys, "--overwrite-draft")
    assert code != 0


def test_init_git_runs_untranslated(tmp_path, monkeypatch, capsys):
    """Scenario: Git runs untranslated (init half)."""
    _, reports = _vault(tmp_path, monkeypatch)
    write_file(reports, f"{DATE}/report.md", b"draft\n")
    fake, calls = recording_run(subprocess.run)
    monkeypatch.setattr(wr.subprocess, "run", fake)
    _init(reports, capsys, "--overwrite-draft")
    assert calls
    for call in calls:
        assert call["env"]["LC_ALL"] == "C" and call["env"]["LANGUAGE"] == "C", call


# ---------------------------------------------------------------------------
# classify
# ---------------------------------------------------------------------------


def _rows():
    return json.loads((FIXTURES / "merged_prs.json").read_text(encoding="utf-8"))


def test_classify_from_file(capsys):
    """``classify`` splits the fixture PRs into included and excluded."""
    code, out, _ = _run(["classify", str(FIXTURES / "merged_prs.json")], capsys)
    assert code == 0
    data = _json(out)
    assert sorted(r["number"] for r in data["included"]) == [231, 232, 242, 246]
    assert {r["number"]: r["reason"] for r in data["excluded"]}[241] == "proposal"
    assert data["out_of_window"] == []
    assert set(data["included"][0]) == {"number", "title", "url"}


def test_classify_from_stdin(capsys, monkeypatch):
    """``classify -`` reads gh output from stdin as UTF-8."""
    import io

    raw = (FIXTURES / "merged_prs.json").read_bytes()
    monkeypatch.setattr(
        sys, "stdin", io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")
    )
    code, out, _ = _run(["classify", "-"], capsys)
    assert code == 0
    assert len(_json(out)["included"]) == 4


def test_classify_window_filter(capsys):
    """With both bounds, rows outside the Pacific window are listed as out_of_window."""
    code, out, _ = _run(
        [
            "classify",
            str(FIXTURES / "merged_prs.json"),
            "--start",
            "2026-12-03",
            "--end",
            "2026-12-05",
        ],
        capsys,
    )
    assert code == 0
    data = _json(out)
    inside = {r["number"] for r in data["included"]} | {
        r["number"] for r in data["excluded"]
    }
    for row in _rows():
        merged = row["mergedAt"]
        from datetime import date, datetime

        window = wr.ReportWindow(date(2026, 12, 3), date(2026, 12, 5), "given")
        expected_in = wr.in_window(datetime.fromisoformat(merged), window)
        assert (row["number"] in inside) == expected_in, row["number"]
        assert (row["number"] in data["out_of_window"]) == (not expected_in)


def test_one_window_bound(capsys):
    """Scenario: One window bound."""
    code, _, err = _run(
        ["classify", str(FIXTURES / "merged_prs.json"), "--start", DATE], capsys
    )
    assert code != 0 and "--end" in err


def test_malformed_gh_row(tmp_path, capsys):
    """Scenario: Malformed gh row."""
    row = {
        "number": 1,
        "title": "x",
        "url": "https://x.invalid/pull/1",
        "mergedAt": "2026-12-01T00:00:00Z",
    }
    path = tmp_path / "rows.json"
    path.write_text(json.dumps([row]), encoding="utf-8")
    code, _, err = _run(["classify", str(path)], capsys)
    assert code != 0
    assert len(err.strip().splitlines()) == 1 and "files" in err


def test_non_ascii_titles(tmp_path):
    """Scenario: Non-ASCII titles (real subprocess, so the Windows console encoding matters)."""
    row = {
        "number": 209,
        "title": "Name each frame and write ω_peak in F_ref",
        "url": "https://x.invalid/pull/209",
        "mergedAt": "2026-11-23T00:00:00Z",
        "files": [{"path": "src/x.py"}],
    }
    path = tmp_path / "rows.json"
    path.write_text(json.dumps([row], ensure_ascii=False), encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": ""}
    env.pop("PYTHONUTF8", None)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "classify", str(path)],
        capture_output=True,
        env=env,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    assert "ω_peak" in proc.stdout.decode("utf-8")


# ---------------------------------------------------------------------------
# lint
# ---------------------------------------------------------------------------


def _report_folder(tmp_path):
    folder = tmp_path / "reports" / DATE
    shutil.copytree(FIXTURES / "good", folder)
    return folder


def _write_deck(folder):
    """A placeholder report.pptx for the metadata tests (they only hash it)."""
    path = folder / "report.pptx"
    path.write_bytes(b"placeholder deck for the metadata tests\n")
    return path


def _helper(root: Path) -> Path:
    """An empty deck-style helper folder (plan-only runs never call Node)."""
    helper = root / "deck-style"
    helper.mkdir(parents=True, exist_ok=True)
    return helper


def _deck_argv(folder, *extra):
    return ["deck", str(folder), str(folder / "spec.json"), *extra]


def test_refused_deck_leaves_the_plan_and_images_unchanged(isolated, capsys, stand_in):
    """A deck refused at the image step writes nothing: deck.json and deck/*.png stay as they were.

    The lint passes, but a Terms entry is too long for one line of the definitions slide.
    """
    folder = isolated / DATE
    shutil.copytree(FIXTURES / "good", folder)
    helper = _helper(isolated)
    _plan_only(folder, helper, capsys)
    before = {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in [folder / "deck.json", *sorted((folder / "deck").glob("*.png"))]
    }
    report = folder / "report.md"
    text = report.read_text(encoding="utf-8")
    old = "**Terms:** "
    assert text.count(old) == 1
    long = "; wingtip: " + " ".join(["incomprehensibilities"] * 9)
    line_end = text.index("\n", text.index(old))
    report.write_bytes((text[:line_end] + long + text[line_end:]).encode("utf-8"))
    code, _, err = _run(
        _deck_argv(folder, "--plan-only", "--deck-style", str(helper)), capsys
    )
    assert code != 0 and "wraps" in err and "Terms entry" in err, err
    after = {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in [folder / "deck.json", *sorted((folder / "deck").glob("*.png"))]
    }
    assert after == before
    assert not [p.name for p in folder.iterdir() if p.name.startswith(".deck-")]


def test_plan_only_deck(isolated, capsys, stand_in):
    """Scenario: Plan-only deck (a path with a space; golden plan; images; make_deck.js)."""
    folder = isolated / "my reports" / DATE
    shutil.copytree(FIXTURES / "good", folder)
    (folder / "deck.json").unlink()
    helper = _helper(isolated)
    code, out, err = _run(
        _deck_argv(folder, "--plan-only", "--deck-style", str(helper)), capsys
    )
    assert code == 0, err
    assert _json(out) == {"plan": str((folder / "deck.json").resolve())}
    assert (folder / "deck.json").read_bytes() == (
        FIXTURES / "good" / "deck.json"
    ).read_bytes()
    plan = json.loads((folder / "deck.json").read_text(encoding="utf-8"))
    images = []
    for item in plan["items"]:
        definitions = item["definitions"] or {"equation": None, "terms": []}
        lines = [
            item["key"],
            *item["panel"],
            item["scope"],
            definitions["equation"],
            *definitions["terms"],
        ]
        images += [line["image"] for line in lines if line and line.get("image")]
    assert any("-term-" in image for image in images), images
    assert images and all((folder / image).is_file() for image in images)
    script = (folder / "make_deck.js").read_text(encoding="ascii")
    assert "house_style.js" in script and "buildWeeklyDeck" in script


# ---------------------------------------------------------------------------
# deck: the build through Node and the PowerPoint check (the deck fakes)
# ---------------------------------------------------------------------------

HELPER_VERSIONS = {"pptxgenjs": "4.0.1", "image-size": "1.1.1", "jszip": "3.10.2"}


def _fake_deck(folder: Path, change: str | None = None) -> bytes:
    """A zip like the helper's deck: one slide per plan slide, each picture a named shape.

    Each plan slide holds its plan pictures (``key``, ``panel-<k>``, ``figure``, ...), each
    embedding a copy of the plan file under ``ppt/media``. ``change`` names one plan file whose
    copy in the deck gets other bytes.
    """
    import io
    import zipfile

    p = "http://schemas.openxmlformats.org/presentationml/2006/main"
    a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pr = "http://schemas.openxmlformats.org/package/2006/relationships"
    plan = json.loads((folder / "deck.json").read_text(encoding="utf-8"))
    slides = deck_module._expected_pictures(plan)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        ids = "".join(
            f'<p:sldId id="{256 + k}" r:id="rId{k + 1}"/>' for k in range(len(slides))
        )
        archive.writestr(
            "ppt/presentation.xml",
            f'<p:presentation xmlns:p="{p}" xmlns:r="{r}"><p:sldIdLst>{ids}'
            "</p:sldIdLst></p:presentation>",
        )
        rels = "".join(
            f'<Relationship Id="rId{k + 1}" Target="slides/slide{k + 1}.xml"/>'
            for k in range(len(slides))
        )
        archive.writestr(
            "ppt/_rels/presentation.xml.rels",
            f'<Relationships xmlns="{pr}">{rels}</Relationships>',
        )
        media = 0
        for k, pictures in enumerate(slides, start=1):
            pics, links = [], []
            for index, (name, file) in enumerate(pictures.items(), start=1):
                media += 1
                data = (folder / file).read_bytes()
                if file == change:
                    data += b"stale"
                archive.writestr(f"ppt/media/image-{media}.png", data)
                links.append(
                    f'<Relationship Id="rId{index}" Target="../media/image-{media}.png"/>'
                )
                pics.append(
                    f'<p:pic><p:nvPicPr><p:cNvPr id="{index + 1}" name="{name}"/>'
                    f'</p:nvPicPr><p:blipFill><a:blip r:embed="rId{index}"/></p:blipFill>'
                    "</p:pic>"
                )
            archive.writestr(
                f"ppt/slides/slide{k}.xml",
                f'<p:sld xmlns:p="{p}" xmlns:a="{a}" xmlns:r="{r}"><p:cSld><p:spTree>'
                + "".join(pics)
                + "</p:spTree></p:cSld></p:sld>",
            )
            archive.writestr(
                f"ppt/slides/_rels/slide{k}.xml.rels",
                f'<Relationships xmlns="{pr}">{"".join(links)}</Relationships>',
            )
    return buffer.getvalue()


def _lock(versions: dict[str, str]) -> str:
    packages = {f"node_modules/{name}": {"version": v} for name, v in versions.items()}
    return json.dumps({"lockfileVersion": 3, "packages": packages})


def _built_helper(root: Path, installed: dict[str, str] | None = None) -> Path:
    """A committed deck-style helper (its own repo) whose node_modules agrees with
    package-lock.json (unless told), with each package's package.json."""
    helper = _helper(root)
    (helper / "package-lock.json").write_text(_lock(HELPER_VERSIONS), encoding="utf-8")
    (helper / "house_style.js").write_text("// the helper\n", encoding="utf-8")
    (helper / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
    modules = helper / "node_modules"
    modules.mkdir(exist_ok=True)
    (modules / ".package-lock.json").write_text(
        _lock(installed or HELPER_VERSIONS), encoding="utf-8"
    )
    for name, version in HELPER_VERSIONS.items():
        write_file(
            modules,
            f"{name}/package.json",
            json.dumps({"name": name, "version": version}).encode(),
        )
    git(helper, "init", "-q", "-b", "main")
    git(helper, "add", "-A")
    git(
        helper,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-q",
        "-m",
        "helper",
    )
    return helper


def _inside(path: Path, folder: Path) -> bool:
    return path.resolve().is_relative_to(folder.resolve())


class FakeTools:
    """The deck fakes: ``shutil.which`` and ``subprocess.run`` on the CLI module.

    ``node`` is one of: write, badmedia (the figure's copy in the deck differs), fail, silent,
    timeout. ``check`` is one of: good, nobom, exit1,
    exit2, nonjson, drop, extra, timeout. ``version`` is what ``node --version`` prints, or
    ``timeout``/``exit1``. A failing or timed-out Node leaves the helper's own temporary file
    (``<temp>.tmp-<pid>``) behind, as a killed helper would.
    """

    def __init__(self, folder: Path, helper: Path, node="write", check="good"):
        self.folder, self.helper = folder, helper
        self.node, self.check = node, check
        self.version = "v22.11.0"
        self.version_calls = 0
        self.deck_bytes: bytes | None = None
        self.missing: set[str] = set()
        self.calls: list[str] = []
        self.temp: Path | None = None
        self.out: Path | None = None
        self.preview: Path | None = None

    def which(self, name):
        return None if name in self.missing else f"/fake/bin/{name}"

    def run(self, args, **kw):
        assert isinstance(args, list), args
        assert not kw.get("shell"), kw
        program = Path(args[0]).stem.lower()
        if program == "node" and args[1:] == ["--version"]:
            return self._node_version(args, kw)
        if program == "node":
            return self._node(args, kw)
        if program == "powershell":
            return self._check(args, kw)
        pytest.fail(f"deck ran an unexpected program: {args}")

    def _node_version(self, args, kw):
        self.version_calls += 1
        assert kw.get("timeout") == 10 and kw.get("capture_output"), kw
        if self.version == "timeout":
            raise subprocess.TimeoutExpired(args, 10)
        if self.version == "exit1":
            # A version on stdout must not hide the nonzero exit.
            return subprocess.CompletedProcess(args, 1, "v22.11.0\n", "node: bad\n")
        return subprocess.CompletedProcess(args, 0, self.version + "\n", "")

    def _node(self, args, kw):
        self.calls.append("node")
        assert Path(kw["cwd"]).resolve() == self.folder.resolve()
        assert kw["env"]["NODE_PATH"] == str(self.helper / "node_modules")
        assert kw.get("timeout") == 120
        assert args[1] == "make_deck.js"
        temp = Path(args[2])
        assert temp.is_absolute() and temp.suffix == ".pptx"
        assert temp.parent.resolve() == self.folder.resolve()
        assert not temp.exists()
        self.temp = temp
        if self.node in ("timeout", "fail"):
            Path(f"{temp}.tmp-4242").write_bytes(b"PK half-written by the helper\n")
        if self.node == "timeout":
            raise subprocess.TimeoutExpired(args, 120)
        if self.node == "fail":
            stderr = (
                "/vault/deck-style/house_style.js:120\n"
                "    throw new Error(message);\n"
                "    ^\n\n"
                "Error: no shape named panel-3 for its builds\n"
                "    at withTiming (/vault/deck-style/house_style.js:120:11)\n"
                "    at async buildWeeklyDeck (/vault/deck-style/house_style.js:300:5)\n"
                "Node.js v22.11.0\n"
            )
            return subprocess.CompletedProcess(args, 1, "", stderr)
        if self.node in ("write", "badmedia"):
            change = "figures/lift.png" if self.node == "badmedia" else None
            self.deck_bytes = _fake_deck(self.folder, change)
            temp.write_bytes(self.deck_bytes)
        return subprocess.CompletedProcess(args, 0, "", "")

    def _check(self, args, kw):
        self.calls.append("powershell")
        assert kw.get("timeout") == 300
        assert args[1:6] == [
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(REPO_ROOT / "scripts" / "weekly_report_deck_check.ps1"),
        ]
        named = dict(zip(args[6::2], args[7::2], strict=True))
        deck_path, out, preview = (
            Path(named[k]) for k in ("-Deck", "-Out", "-Preview")
        )
        assert all(p.is_absolute() for p in (deck_path, out, preview))
        assert deck_path == self.temp and deck_path.read_bytes() == self.deck_bytes
        assert not _inside(out, self.folder) and not _inside(preview, self.folder)
        self.out, self.preview = out, preview
        if self.check == "timeout":
            raise subprocess.TimeoutExpired(args, 300)
        if self.check == "exit1":
            return subprocess.CompletedProcess(
                args, 1, "", "weekly_report_deck_check: cannot open the deck\n"
            )
        if self.check == "exit2":
            return subprocess.CompletedProcess(args, 2, "", "")
        text = (FIXTURES / "good" / "observed.json").read_text(encoding="utf-8")
        assert "φ₀" in text and "–" in text
        if self.check == "nonjson":
            text = "PowerPoint said hello"
        if self.check == "drop":
            slides = json.loads(text)
            del slides[-2]
            text = json.dumps(slides, ensure_ascii=False)
        if self.check == "extra":
            slides = json.loads(text)
            slides.append({**slides[-1], "index": len(slides) + 1, "title": "Backup"})
            text = json.dumps(slides, ensure_ascii=False)
        bom = b"" if self.check == "nobom" else b"\xef\xbb\xbf"
        out.write_bytes(bom + text.encode("utf-8"))
        return subprocess.CompletedProcess(args, 0, "", "")


def _install(tools, monkeypatch, run=None):
    """Swap the CLI module's own ``subprocess`` and ``shutil`` names, never the shared modules."""
    monkeypatch.setattr(
        cli,
        "subprocess",
        types.SimpleNamespace(
            run=run or tools.run,
            TimeoutExpired=subprocess.TimeoutExpired,
            CompletedProcess=subprocess.CompletedProcess,
        ),
    )
    if getattr(tools, "repo", None) is not None:
        monkeypatch.setattr(cli, "_code_checkout", lambda: tools.repo)
    monkeypatch.setattr(
        cli, "shutil", types.SimpleNamespace(which=tools.which, rmtree=shutil.rmtree)
    )


@pytest.fixture
def deck_fakes(isolated, monkeypatch, stand_in):
    """A good/ copy, a built helper and the deck fakes installed on the CLI module."""
    folder = _report_folder(isolated)
    helper = _built_helper(isolated)
    tools = FakeTools(folder, helper)
    tools.repo = _mosquito_repo(isolated, monkeypatch)
    _install(tools, monkeypatch)
    return tools


def _mosquito_repo(root, monkeypatch):
    """A stand-in mosquito-cfd checkout with ``origin/main``: the code checkout ``deck`` stamps."""
    repo = make_repo(root, monkeypatch, {"x.py": b"x\n"}, name="mosquito")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(root))
    return repo


def _build_argv(tools, *extra):
    return _deck_argv(
        tools.folder,
        "--deck-style",
        str(tools.helper),
        *extra,
    )


def _leftovers(tools) -> list[Path]:
    """Temporary decks in FOLDER (ours and the helper's), and the JSON if it outlived the run."""
    left = [
        p
        for p in tools.folder.iterdir()
        if p.name.startswith(".report-")
        or (p.suffix == ".pptx" and p.name != "report.pptx")
    ]
    if tools.out is not None and tools.out.exists():
        left.append(tools.out)
    return left


@pytest.mark.parametrize("preview", [False, True])
def test_deck_written(deck_fakes, capsys, preview, tmp_path):
    """Scenario: Deck written (default preview folder, and --preview DIR)."""
    tools = deck_fakes
    extra = []
    given = tmp_path / "preview here"
    if preview:
        extra = ["--preview", str(given)]
    code, out, err = _run(_build_argv(tools, *extra), capsys)
    assert code == 0, err
    report = tools.folder / "report.pptx"
    assert report.read_bytes() == tools.deck_bytes
    printed = _json(out)
    assert printed["deck"] == str(report.resolve())
    assert printed["uri"] == report.resolve().as_uri()
    assert printed["uri"].startswith("file:///") and " " not in printed["uri"]
    assert printed["extra_slides"] == []
    assert Path(printed["preview"]) == tools.preview
    if preview:
        assert tools.preview == given.resolve()
    else:
        assert not _inside(tools.preview, tools.folder)
    assert tools.calls == ["node", "powershell"]
    assert _leftovers(tools) == []
    _assert_build_stamp(tools)


def _assert_build_stamp(tools) -> None:
    """build.json records the built files and the deck-time tools and helper (R13-I1)."""
    stamp = json.loads((tools.folder / "build.json").read_text(encoding="utf-8"))
    files = stamp["files"]
    assert files["report.pptx"] == hashlib.sha256(tools.deck_bytes).hexdigest()
    for name in ("report.md", "deck.json", "make_deck.js", "figures/lift.png"):
        assert (
            files[name]
            == hashlib.sha256((tools.folder / name).read_bytes()).hexdigest()
        )
    assert stamp["tool_versions"]["node"] == tools.version
    assert stamp["tool_versions"]["pptxgenjs"] == HELPER_VERSIONS["pptxgenjs"]
    assert stamp["tool_versions"]["jszip"] == HELPER_VERSIONS["jszip"]
    assert stamp["tool_versions"]["text_font"] != "not installed"
    assert stamp["deck_style"] == wr.deck_style_state(tools.helper)
    assert stamp["deck_style"]["commit"] is not None
    spec = json.loads((tools.folder / "spec.json").read_text(encoding="utf-8"))
    assert stamp["spec_sha256"] == wr.spec_sha256(spec)
    head = git(tools.repo, "rev-parse", "HEAD").decode().strip()
    assert stamp["mosquito_cfd"] == {"commit": head, "dirty": False}


def test_deck_refuses_a_code_checkout_without_provenance(
    deck_fakes, tmp_path, monkeypatch, capsys
):
    """The code checkout must be a git checkout with origin/main: refused before writing."""
    plain = tmp_path / "not-a-repo"
    plain.mkdir()
    monkeypatch.setattr(cli, "_code_checkout", lambda: plain)
    before = sorted(p.name for p in deck_fakes.folder.iterdir())
    code, _, err = _run(_build_argv(deck_fakes), capsys)
    assert code != 0 and str(plain) in err, err
    assert sorted(p.name for p in deck_fakes.folder.iterdir()) == before
    assert deck_fakes.calls == []


def test_deck_takes_no_repo(deck_fakes, capsys):
    """``deck`` stamps the checkout whose code runs, so it takes no ``--repo`` to name another."""
    with pytest.raises(SystemExit) as caught:
        cli.main(_build_argv(deck_fakes, "--repo", str(deck_fakes.repo)))
    assert caught.value.code != 0
    assert "--repo" in capsys.readouterr().err
    assert deck_fakes.calls == []


PACKAGE_FILES = {
    f"src/mosquito_cfd/{name}": b"x = 1\n"
    for name in ("__init__.py", "weekly_report.py", "weekly_report_deck.py")
}
SCRIPT_FILES = {
    f"scripts/{name}": b"x = 1\n"
    for name in ("weekly_report.py", "weekly_report_deck_check.ps1")
}


def _code_repo(root, monkeypatch, name="mosquito", files=None):
    tracked = {**PACKAGE_FILES, **SCRIPT_FILES, **(files or {})}
    repo = make_repo(root, monkeypatch, tracked, name=name)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(root))
    return repo


def test_code_checkout_is_the_package_checkout(tmp_path, monkeypatch):
    """The stamped checkout is the top of the git checkout holding the imported package."""
    repo = _code_repo(tmp_path, monkeypatch)
    package = repo / "src" / "mosquito_cfd"
    assert cli._code_checkout(package, script_root=repo) == repo.resolve()


def test_code_checkout_of_this_run_is_this_repository():
    """Run from this repository with its editable install, the stamp names this checkout."""
    root = Path(cli.__file__).resolve().parents[1]
    assert cli._code_checkout() == root
    assert (root / "src" / "mosquito_cfd" / "weekly_report.py").is_file()


@pytest.mark.parametrize("ignored", [True, False])
def test_code_checkout_refuses_an_untracked_copy(tmp_path, monkeypatch, ignored):
    """A package copied into the checkout (a non-editable install into an in-repo venv) is not
    the commit's code, so the stamp would name code that did not run: refused."""
    files = {".gitignore": b"venv/\n"} if ignored else {}
    repo = _code_repo(tmp_path, monkeypatch, files=files)
    copy = repo / "venv" / "site-packages" / "mosquito_cfd"
    for name in ("__init__.py", "weekly_report.py", "weekly_report_deck.py"):
        write_file(copy, name, b"x = 2\n")
    with pytest.raises(cli.CliError, match="not tracked") as caught:
        cli._code_checkout(copy, script_root=repo)
    assert str(copy) in str(caught.value)


def test_code_checkout_refuses_a_partly_tracked_package(tmp_path, monkeypatch):
    """Every package file the build runs must be tracked, not only the first."""
    files = {**PACKAGE_FILES, **SCRIPT_FILES}
    del files["src/mosquito_cfd/weekly_report_deck.py"]
    repo = make_repo(tmp_path, monkeypatch, files, name="mosquito")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    package = repo / "src" / "mosquito_cfd"
    write_file(package, "weekly_report_deck.py", b"x = 2\n")
    with pytest.raises(cli.CliError, match="not tracked"):
        cli._code_checkout(package, script_root=repo)


def test_code_checkout_refuses_another_checkouts_script(tmp_path, monkeypatch):
    """The script (and the deck-check script beside it) must come from the stamped checkout."""
    repo = _code_repo(tmp_path, monkeypatch)
    other = _code_repo(tmp_path, monkeypatch, name="other")
    with pytest.raises(cli.CliError) as caught:
        cli._code_checkout(repo / "src" / "mosquito_cfd", script_root=other)
    message = str(caught.value)
    assert str(other.resolve()) in message and str(repo.resolve()) in message, message


def test_code_checkout_refuses_a_script_copy_in_an_ignored_folder(
    tmp_path, monkeypatch
):
    """A copy of the scripts in a gitignored folder of a clean checkout is not the commit's
    code (the deck-check script beside it would run unseen): refused, naming the copy."""
    repo = _code_repo(tmp_path, monkeypatch, files={".gitignore": b"scratch/\n"})
    copy = repo / "scratch"
    for name in ("weekly_report.py", "weekly_report_deck_check.ps1"):
        write_file(copy / "scripts", name, b"x = 2\n")
    with pytest.raises(cli.CliError, match="not tracked") as caught:
        cli._code_checkout(repo / "src" / "mosquito_cfd", script_root=copy)
    assert str(copy / "scripts") in str(caught.value)


@pytest.mark.parametrize("name", ["weekly_report.py", "weekly_report_deck_check.ps1"])
def test_code_checkout_refuses_an_untracked_script(tmp_path, monkeypatch, name):
    """Each of the two scripts must be tracked, not only the first."""
    files = {**PACKAGE_FILES, **SCRIPT_FILES}
    del files[f"scripts/{name}"]
    repo = make_repo(tmp_path, monkeypatch, files, name="mosquito")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    write_file(repo / "scripts", name, b"x = 2\n")
    with pytest.raises(cli.CliError, match="not tracked"):
        cli._code_checkout(repo / "src" / "mosquito_cfd", script_root=repo)


@pytest.mark.skipif(sys.platform != "win32", reason="a Windows long-path prefix")
def test_code_checkout_takes_a_long_path_prefix(tmp_path, monkeypatch):
    """A script run through a ``\\\\?\\`` path is still checked, by git, as the checkout's."""
    repo = _code_repo(tmp_path, monkeypatch)
    root = Path("\\\\?\\" + str(repo))
    assert (
        cli._code_checkout(repo / "src" / "mosquito_cfd", script_root=root)
        == repo.resolve()
    )


def test_code_checkout_refuses_a_package_outside_git(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    package = tmp_path / "plain" / "mosquito_cfd"
    write_file(package, "weekly_report.py", b"x = 1\n")
    with pytest.raises(cli.CliError, match="not in a git checkout"):
        cli._code_checkout(package, script_root=tmp_path)


def test_metadata_repo_defaults_to_the_code_checkout(
    metadata_setup, monkeypatch, capsys
):
    """``metadata`` without ``--repo`` reads the checkout ``deck`` stamped."""
    _, folder, mosquito = metadata_setup
    monkeypatch.setattr(cli, "_code_checkout", lambda: mosquito)
    code, _, err = _run(["metadata", str(folder), str(folder / "spec.json")], capsys)
    assert code == 0, err
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    head = git(mosquito, "rev-parse", "HEAD").decode().strip()
    assert meta["repos"]["mosquito_cfd"]["commit"] == head


def test_deck_written_with_a_hand_added_slide(deck_fakes, capsys):
    deck_fakes.check = "extra"
    code, out, err = _run(_build_argv(deck_fakes), capsys)
    assert code == 0, err
    assert _json(out)["extra_slides"] == [6]


def test_deck_written_reads_json_without_a_bom(deck_fakes, capsys):
    deck_fakes.check = "nobom"
    code, _, err = _run(_build_argv(deck_fakes), capsys)
    assert code == 0, err


def test_deck_written_in_a_folder_with_a_space(isolated, monkeypatch, stand_in, capsys):
    folder = isolated / "my reports" / DATE
    shutil.copytree(FIXTURES / "good", folder)
    tools = FakeTools(folder, _built_helper(isolated))
    tools.repo = _mosquito_repo(isolated, monkeypatch)
    _install(tools, monkeypatch)
    code, out, err = _run(_build_argv(tools), capsys)
    assert code == 0, err
    assert "%20" in _json(out)["uri"]


FAILED_DECK = [
    ("node fails", {"node": "fail"}, ["Error: no shape named panel-3 for its builds"]),
    ("node writes nothing", {"node": "silent"}, ["node", "no deck"]),
    ("node times out", {"node": "timeout"}, ["node", "timed out"]),
    ("check exits 1", {"check": "exit1"}, ["cannot open the deck"]),
    ("check exits 2", {"check": "exit2"}, ["PowerPoint is not available"]),
    (
        "check times out",
        {"check": "timeout"},
        ["PowerPoint did not respond", "save", "closes every open presentation"],
    ),
    ("check writes non-JSON", {"check": "nonjson"}, ["JSON"]),
    ("JSON drops a slide", {"check": "drop"}, ["slide"]),
    ("deck media differ", {"node": "badmedia"}, ["media", "figures/lift.png"]),
]


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize(
    ("setup", "words"),
    [(s, w) for _, s, w in FAILED_DECK],
    ids=[name for name, _, _ in FAILED_DECK],
)
def test_failed_deck_leaves_no_file(deck_fakes, capsys, setup, words, existing):
    """Scenario: Failed deck leaves no file (Node and check-script failures)."""
    tools = deck_fakes
    for key, value in setup.items():
        setattr(tools, key, value)
    report = tools.folder / "report.pptx"
    stamp = tools.folder / "build.json"
    if existing:
        report.write_bytes(b"PK last week's approved deck\n")
        stamp.write_bytes(b'{"last week": true}\n')
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0
    assert "Traceback" not in err and len(err.strip().splitlines()) == 1, err
    for word in words:
        assert word in err, (word, err)
    if existing:
        assert report.read_bytes() == b"PK last week's approved deck\n"
        assert stamp.read_bytes() == b'{"last week": true}\n'
    else:
        assert not report.exists() and not stamp.exists()
    assert _leftovers(tools) == []
    if tools.preview is not None:
        assert (
            not tools.preview.exists()
        )  # the default preview folder goes with the run


def test_failed_deck_keeps_a_given_preview_folder(deck_fakes, capsys, tmp_path):
    tools = deck_fakes
    tools.check = "drop"
    given = tmp_path / "keep me"
    given.mkdir()
    (given / "notes.txt").write_text("mine", encoding="utf-8")
    code, _, _ = _run(_build_argv(tools, "--preview", str(given)), capsys)
    assert code != 0
    assert (given / "notes.txt").read_text(encoding="utf-8") == "mine"


def test_node_error_line_falls_back_to_the_last_line(deck_fakes, capsys, monkeypatch):
    tools = deck_fakes

    def node_without_error_line(args, **kw):
        if Path(args[0]).stem.lower() == "node" and args[1] == "make_deck.js":
            return subprocess.CompletedProcess(
                args, 1, "", "first line\nsegfault, last\n\n"
            )
        return tools.run(args, **kw)

    _install(tools, monkeypatch, run=node_without_error_line)
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and "segfault, last" in err and "first line" not in err


def test_node_error_line_names_any_error_class(deck_fakes, capsys, monkeypatch):
    """A ``TypeError`` is named by its own line, not a stack frame (R13-I5)."""
    tools = deck_fakes
    stderr = (
        "/vault/deck-style/house_style.js:88\n"
        "    const w = item.panel.length;\n"
        "Errors were logged above\n"
        "TypeError: Cannot read properties of undefined (reading 'length')\n"
        "    at itemSlide (/vault/deck-style/house_style.js:88:30)\n"
        "    at new SyntaxError (/vault/deck-style/house_style.js:9:1)\n"
        "Node.js v22.11.0\n"
    )

    def node_type_error(args, **kw):
        if Path(args[0]).stem.lower() == "node" and args[1] == "make_deck.js":
            return subprocess.CompletedProcess(args, 1, "", stderr)
        return tools.run(args, **kw)

    _install(tools, monkeypatch, run=node_type_error)
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0
    assert "TypeError: Cannot read properties of undefined (reading 'length')" in err
    assert "Errors were logged" not in err and "Node.js" not in err


def test_failed_node_removes_the_helpers_temporary_file(deck_fakes, capsys):
    """A killed helper leaves ``<temp>.tmp-<pid>``; the CLI removes it (R13-I13)."""
    tools = deck_fakes
    tools.node = "timeout"
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and "timed out" in err
    assert tools.temp is not None
    assert not Path(f"{tools.temp}.tmp-4242").exists()
    assert _leftovers(tools) == []


def test_helper_temporary_file_that_cannot_be_removed_is_named(
    deck_fakes, capsys, monkeypatch
):
    tools = deck_fakes
    tools.node = "fail"
    real_remove = cli.os.remove

    def remove(path):
        if ".tmp-" in Path(path).name:
            raise PermissionError(13, "The process cannot access the file", str(path))
        return real_remove(path)

    monkeypatch.setattr(cli.os, "remove", remove)
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and len(err.strip().splitlines()) == 1
    assert "no shape named panel-3" in err
    assert f"{tools.temp}.tmp-4242" in err
    assert not tools.temp.exists()


def _other_helper_script(tools, root: Path) -> None:
    other = root / "old vault" / "deck-style"
    other.mkdir(parents=True)
    (tools.folder / "make_deck.js").write_text(
        cli_deck().week_script(tools.folder, other), encoding="ascii"
    )


def cli_deck():
    from mosquito_cfd import weekly_report_deck

    return weekly_report_deck


@pytest.mark.parametrize("plan_only", [False, True])
def test_week_script_for_another_helper_is_refused(
    deck_fakes, capsys, isolated, plan_only
):
    """make_deck.js that requires another helper's house_style.js is refused (R13-I6)."""
    tools = deck_fakes
    _other_helper_script(tools, isolated)
    script = (tools.folder / "make_deck.js").read_bytes()
    before = _snapshot_plan(tools.folder)
    extra = ["--plan-only"] if plan_only else []
    code, _, err = _run(_build_argv(tools, *extra), capsys)
    assert code != 0 and "Traceback" not in err and len(err.strip().splitlines()) == 1
    assert "make_deck.js" in err and "old vault" in err
    assert str(tools.helper / "house_style.js") in err
    assert _snapshot_plan(tools.folder) == before
    assert (tools.folder / "make_deck.js").read_bytes() == script
    assert tools.calls == []


def test_week_script_without_a_readable_require_is_refused(deck_fakes, capsys):
    tools = deck_fakes
    (tools.folder / "make_deck.js").write_text(
        'require("./somewhere/house_style.js");\n', encoding="ascii"
    )
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and "make_deck.js" in err and "require" in err
    assert tools.calls == []


def test_edited_week_script_for_this_helper_builds(deck_fakes, capsys):
    """A hand-edited make_deck.js that still requires the given helper builds."""
    tools = deck_fakes
    text = cli_deck().week_script(tools.folder, tools.helper)
    text = text.replace(
        "extraSlides: (pres, blocks) => {},",
        'extraSlides: (pres, blocks) => { blocks.contentSlide(pres, "Extra"); },',
    )
    (tools.folder / "make_deck.js").write_text(text, encoding="ascii")
    code, _, err = _run(_build_argv(tools), capsys)
    assert code == 0, err
    assert tools.calls == ["node", "powershell"]


@pytest.mark.parametrize("existing", [False, True])
def test_report_pptx_that_cannot_be_replaced(deck_fakes, capsys, monkeypatch, existing):
    """Scenario: Failed deck leaves no file (``report.pptx`` open in PowerPoint)."""
    tools = deck_fakes
    report = tools.folder / "report.pptx"
    if existing:
        report.write_bytes(b"PK open in PowerPoint\n")
    real_replace = cli.os.replace

    def replace(src, dst):
        if Path(dst).name == "report.pptx":
            raise PermissionError(13, "The process cannot access the file", str(dst))
        return real_replace(src, dst)

    monkeypatch.setattr(cli.os, "replace", replace)
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and "report.pptx" in err and "Traceback" not in err
    assert "open in PowerPoint" in err
    assert len(err.strip().splitlines()) == 1
    assert (
        report.read_bytes() == b"PK open in PowerPoint\n"
        if existing
        else not report.exists()
    )
    assert _leftovers(tools) == []


def test_leftover_temporary_deck_is_named(deck_fakes, capsys, monkeypatch):
    """Scenario: Failed deck leaves no file (PowerPoint still holds the temporary deck)."""
    tools = deck_fakes
    tools.check = "drop"
    real_remove = cli.os.remove

    def remove(path):
        if Path(path).suffix == ".pptx" and _inside(Path(path), tools.folder):
            raise PermissionError(13, "The process cannot access the file", str(path))
        return real_remove(path)

    monkeypatch.setattr(cli.os, "remove", remove)
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and "Traceback" not in err and len(err.strip().splitlines()) == 1
    assert "slide" in err
    assert tools.temp is not None and str(tools.temp) in err
    assert tools.temp.exists()
    assert not tools.out.exists()


def test_failed_plan_never_runs_the_tools(deck_fakes, capsys):
    """A lint failure stops before Node and PowerPoint."""
    tools = deck_fakes
    md = tools.folder / "report.md"
    text = md.read_text(encoding="utf-8")
    old = "**Conclusion:** The curve is synthetic"
    md.write_text(
        text.replace(old, "**Conclusion:** " + "word " * 31 + "The curve is synthetic"),
        encoding="utf-8",
        newline="\n",
    )
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and "words" in err and tools.calls == []
    assert not (tools.folder / "report.pptx").exists()


def test_failed_deck_missing_png_never_runs_the_tools(deck_fakes, capsys):
    tools = deck_fakes
    (tools.folder / "figures" / "lift.png").unlink()
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and "figures/lift.png" in err and tools.calls == []
    assert len(err.strip().splitlines()) == 1


def _snapshot_plan(folder: Path):
    deck_dir = folder / "deck"
    images = (
        {p.name: p.read_bytes() for p in deck_dir.iterdir()}
        if deck_dir.exists()
        else None
    )
    return (folder / "deck.json").read_bytes(), images


@pytest.mark.parametrize(
    ("case", "word"),
    [
        ("no node_modules", "node_modules"),
        ("other pptxgenjs", "npm ci"),
        ("other jszip", "npm ci"),
        ("no jszip", "npm ci"),
        ("no installed lock", "npm ci"),
        ("no node", "node"),
        ("no powershell", "powershell"),
        ("helper not in git", "git repository"),
        ("jszip package.json missing", "jszip is not installed"),
    ],
)
def test_deck_preflight_exits_when_a_tool_is_missing(deck_fakes, capsys, case, word):
    """Scenario: Deck exits when a tool is missing (helper, Node, PowerShell)."""
    tools = deck_fakes
    modules = tools.helper / "node_modules"
    if case == "no node_modules":
        shutil.rmtree(modules)
    elif case == "other pptxgenjs":
        (modules / ".package-lock.json").write_text(
            _lock({**HELPER_VERSIONS, "pptxgenjs": "3.12.0"}), encoding="utf-8"
        )
    elif case == "other jszip":
        (modules / ".package-lock.json").write_text(
            _lock({**HELPER_VERSIONS, "jszip": "3.10.1"}), encoding="utf-8"
        )
    elif case == "no jszip":
        installed = {k: v for k, v in HELPER_VERSIONS.items() if k != "jszip"}
        (modules / ".package-lock.json").write_text(_lock(installed), encoding="utf-8")
    elif case == "no installed lock":
        (modules / ".package-lock.json").unlink()
    elif case == "no node":
        tools.missing.add("node")
    elif case == "no powershell":
        tools.missing.add("powershell")
    elif case == "helper not in git":
        shutil.rmtree(tools.helper / ".git", onerror=_force_remove)
    elif case == "jszip package.json missing":
        (modules / "jszip" / "package.json").unlink()
    before = _snapshot_plan(tools.folder)
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and word in err, err
    assert "Traceback" not in err and len(err.strip().splitlines()) == 1
    assert _snapshot_plan(tools.folder) == before
    assert tools.calls == []
    assert not (tools.folder / "make_deck.js").exists()
    assert not (tools.folder / "build.json").exists()


def _force_remove(func, path, _exc):
    """rmtree on Windows: git objects are read-only."""
    os.chmod(path, 0o700)
    func(path)


def test_deck_preflight_ignores_packages_the_helper_does_not_load(deck_fakes, capsys):
    """Only pptxgenjs and jszip are compared: a stale image-size entry does not matter."""
    tools = deck_fakes
    (tools.helper / "node_modules" / ".package-lock.json").write_text(
        _lock({**HELPER_VERSIONS, "image-size": "2.0.0"}), encoding="utf-8"
    )
    code, _, err = _run(_build_argv(tools), capsys)
    assert code == 0, err


@pytest.mark.parametrize(
    "version",
    [
        "v20.18.0",
        "v23.0.0",
        "v220.1.0",
        "v2.2.0",
        "22.11.0",
        "v22.11.0-rc.1",
        "",
        "timeout",
        "exit1",
    ],
)
def test_deck_preflight_needs_node_22(deck_fakes, capsys, version):
    """The helper's engines field says Node 22.x; any other version is refused (R13-I4)."""
    tools = deck_fakes
    tools.version = version
    before = _snapshot_plan(tools.folder)
    code, _, err = _run(_build_argv(tools), capsys)
    assert code != 0 and "Node 22" in err, err
    assert "Traceback" not in err and len(err.strip().splitlines()) == 1
    if version in ("", "exit1"):
        assert "node --version failed" in err
    elif version == "timeout":
        assert "node --version timed out" in err
    else:
        assert version in err
    assert tools.version_calls == 1 and tools.calls == []
    assert _snapshot_plan(tools.folder) == before
    assert not (tools.folder / "make_deck.js").exists()


def test_deck_preflight_accepts_any_node_22(deck_fakes, capsys):
    tools = deck_fakes
    tools.version = "v22.0.0"
    code, _, err = _run(_build_argv(tools), capsys)
    assert code == 0, err
    assert tools.version_calls == 1


def test_plan_only_needs_no_node_or_powershell(deck_fakes, capsys):
    """``--plan-only`` skips the Node and PowerShell preflight."""
    tools = deck_fakes
    tools.missing |= {"node", "powershell"}
    shutil.rmtree(tools.helper / "node_modules")
    code, _, err = _run(_build_argv(tools, "--plan-only"), capsys)
    assert code == 0, err
    assert tools.calls == []
    assert not (tools.folder / "build.json").exists()  # only a build writes the stamp


def test_failed_plan_leaves_one_line(isolated, capsys, stand_in):
    """Scenario: Failed deck leaves no file (a missing PNG; lint problems)."""
    folder = _report_folder(isolated)
    helper = str(_helper(isolated))
    lift = folder / "figures" / "lift.png"
    lift.rename(folder / "figures" / "gone.png")
    code, _, err = _run(
        _deck_argv(folder, "--plan-only", "--deck-style", helper), capsys
    )
    assert code != 0 and "figures/lift.png" in err and "Traceback" not in err
    assert len(err.strip().splitlines()) == 1
    (folder / "figures" / "gone.png").rename(lift)

    md = folder / "report.md"
    original = md.read_text(encoding="utf-8")
    old = "**Conclusion:** The curve is synthetic"
    assert old in original
    md.write_text(
        original.replace(
            old, "**Conclusion:** " + "word " * 31 + "The curve is synthetic"
        ),
        encoding="utf-8",
        newline="\n",
    )
    code, _, err = _run(
        _deck_argv(folder, "--plan-only", "--deck-style", helper), capsys
    )
    assert code != 0 and "words" in err and len(err.strip().splitlines()) == 1


def test_deck_exits_when_a_tool_is_missing(isolated, capsys):
    """Scenario: Deck exits when a tool is missing (Calibri hidden; no helper folder)."""
    folder = _report_folder(isolated)
    before = (folder / "deck.json").read_bytes()
    code, _, err = _run(
        _deck_argv(folder, "--plan-only", "--deck-style", str(_helper(isolated))),
        capsys,
    )
    assert code != 0 and "Calibri" in err and "Traceback" not in err
    assert (folder / "deck.json").read_bytes() == before
    assert not (folder / "deck").exists()

    code, _, err = _run(_deck_argv(folder, "--plan-only"), capsys)
    assert code != 0 and "deck-style" in err  # outside any repo, no --deck-style
    code, _, err = _run(
        _deck_argv(folder, "--plan-only", "--deck-style", str(isolated / "nope")),
        capsys,
    )
    assert code != 0 and "deck-style" in err and "nope" in err


def test_deck_folder_name_must_match_report_date(isolated, capsys, stand_in):
    """``deck`` refuses a folder whose name is not report_date, as ``metadata`` does."""
    folder = isolated / "reports" / "2026-12-08"
    shutil.copytree(FIXTURES / "good", folder)
    (folder / "deck.json").unlink()
    code, _, err = _run(
        _deck_argv(folder, "--plan-only", "--deck-style", str(_helper(isolated))),
        capsys,
    )
    assert code != 0 and "2026-12-07" in err
    assert not (folder / "deck.json").exists()


def test_render_is_gone(isolated, capsys):
    """The HTML-era ``render`` subcommand no longer exists."""
    with pytest.raises(SystemExit) as exc:
        cli.main(["render", str(isolated)])
    assert exc.value.code != 0


def test_lint_clean(isolated, capsys):
    """``lint`` passes the golden report."""
    folder = _report_folder(isolated)
    code, out, _ = _run(["lint", str(folder), str(folder / "spec.json")], capsys)
    assert code == 0 and _json(out) == {"problems": []}


def test_lint_does_not_create_metadata(isolated, capsys):
    """Scenario: Lint does not create metadata."""
    folder = _report_folder(isolated)
    md = folder / "report.md"
    md.write_text(
        md.read_text(encoding="utf-8").replace("pull/240>", "pull/250>"),
        encoding="utf-8",
    )
    code, out, _ = _run(["lint", str(folder), str(folder / "spec.json")], capsys)
    assert code != 0
    assert any("PR 250" in p for p in _json(out)["problems"])
    assert not (folder / "metadata.json").exists()


# ---------------------------------------------------------------------------
# metadata
# ---------------------------------------------------------------------------


HELPER_FILES = {
    ".gitignore": b"node_modules/\n",
    "deck-style/house_style.js": b"// the vault deck helper\n",
    "deck-style/package-lock.json": b'{"lockfileVersion": 3, "packages": {}}\n',
    "deck-style/.gitattributes": b"* -text\n",
}


def _plan_only(folder, helper, capsys):
    code, _, err = _run(
        _deck_argv(folder, "--plan-only", "--deck-style", str(helper)), capsys
    )
    assert code == 0, err


@pytest.fixture
def metadata_setup(tmp_path, monkeypatch, capsys, stand_in):
    """A vault repo with a committed deck-style helper and a report folder whose plan, images
    and make_deck.js come from ``deck --plan-only``; a mosquito-cfd repo with origin/main."""
    vault, reports = _vault(tmp_path, monkeypatch, HELPER_FILES)
    folder = reports / DATE
    shutil.copytree(FIXTURES / "good", folder)
    _plan_only(folder, vault / "deck-style", capsys)
    _write_deck(folder)
    mosquito = make_repo(tmp_path, monkeypatch, {"x.py": b"x\n"}, name="mosquito")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    git(mosquito, "update-ref", "refs/remotes/origin/main", "HEAD")
    _stamp(folder, vault / "deck-style", mosquito)
    return vault, folder, mosquito


def _stamp_tools() -> dict[str, str]:
    """Deck-time tool versions as a build stamp records them."""
    return {
        **wr._tool_versions(),
        "text_font": "Version 6.30",
        "node": "v22.17.1",
        "pptxgenjs": "4.0.1",
        "jszip": "3.10.2",
    }


def _stamp(folder, helper, mosquito):
    """build.json as ``deck`` writes it after a build with ``helper`` and ``mosquito`` now."""
    wr.write_build_stamp(
        folder,
        tool_versions=_stamp_tools(),
        deck_style=wr.deck_style_state(helper),
        spec=json.loads((folder / "spec.json").read_text(encoding="utf-8")),
        mosquito_cfd=wr.mosquito_state(mosquito)[0],
    )


def test_metadata_refuses_a_commit_made_after_the_build(metadata_setup, capsys):
    """Scenario: Build stamp (mosquito-cfd committed between ``deck`` and ``metadata``)."""
    _, folder, mosquito = metadata_setup
    (mosquito / "y.py").write_bytes(b"y\n")
    git(mosquito, "add", "y.py")
    git(mosquito, "commit", "-q", "-m", "later")
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and "mosquito_cfd" in err and "build.json" in err, err
    assert not (folder / "metadata.json").exists()


def test_metadata_refuses_a_spec_edited_after_the_build(metadata_setup, capsys):
    """Scenario: Build stamp (a caption edited in spec.json after ``deck``)."""
    _, folder, mosquito = metadata_setup
    path = folder / "spec.json"
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec["figures"][0]["caption"] += " Edited."
    path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and "spec" in err and "build.json" in err, err
    assert not (folder / "metadata.json").exists()


def _metadata(folder, mosquito, capsys):
    return _run(
        ["metadata", str(folder), str(folder / "spec.json"), "--repo", str(mosquito)],
        capsys,
    )


def test_metadata_writes_file(metadata_setup, capsys):
    """``metadata`` computes both repos' state and writes metadata.json."""
    vault, folder, mosquito = metadata_setup
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code == 0, err
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    assert (
        meta["repos"]["mosquito_cfd"]["commit"]
        == git(mosquito, "rev-parse", "HEAD").decode().strip()
    )
    assert meta["repos"]["mosquito_cfd"]["dirty"] is False
    assert (
        meta["repos"]["vault"]["commit"]
        == git(vault, "rev-parse", "HEAD").decode().strip()
    )
    assert meta["deck_style"] == {
        "path": "deck-style",
        "commit": git(vault, "log", "-1", "--format=%H", "--", "deck-style")
        .decode()
        .strip(),
        "dirty": False,
        "package_lock_sha256": hashlib.sha256(
            HELPER_FILES["deck-style/package-lock.json"]
        ).hexdigest(),
    }
    plan = json.loads((folder / "deck.json").read_text(encoding="utf-8"))
    images = {
        line["image"]
        for item in plan["items"]
        for line in [
            item["key"],
            *item["panel"],
            item["scope"],
            *(
                [item["definitions"]["equation"], *item["definitions"]["terms"]]
                if item["definitions"]
                else []
            ),
        ]
        if line and line.get("image")
    }
    assert images and set(meta["outputs"]) == {
        "report.md",
        "deck.json",
        "make_deck.js",
        "report.pptx",
        *images,
    }
    assert meta["tool_versions"] == _stamp_tools()


def test_metadata_with_another_helper_is_refused(
    metadata_setup, capsys, tmp_path, monkeypatch
):
    """``metadata --deck-style DIR`` for a helper other than the build's is refused."""
    _, folder, mosquito = metadata_setup
    other = make_repo(
        tmp_path,
        monkeypatch,
        {"styles/deck-style/house_style.js": b"// another helper\n"},
        name="other-vault",
    )
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    helper = other / "styles" / "deck-style"
    code, _, err = _run(
        [
            "metadata",
            str(folder),
            str(folder / "spec.json"),
            "--repo",
            str(mosquito),
            "--deck-style",
            str(helper),
        ],
        capsys,
    )
    assert code != 0 and "deck_style" in err and "build.json" in err, err
    assert not (folder / "metadata.json").exists()
    _stamp(folder, helper, mosquito)  # a deck built with that helper
    code, _, err = _run(
        [
            "metadata",
            str(folder),
            str(folder / "spec.json"),
            "--repo",
            str(mosquito),
            "--deck-style",
            str(helper),
        ],
        capsys,
    )
    assert code == 0, err
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    assert meta["deck_style"]["path"] == "styles/deck-style"
    assert meta["deck_style"]["package_lock_sha256"] is None


def test_metadata_records_the_build_tools(metadata_setup, capsys):
    """``tool_versions`` come from build.json, not from what is installed now."""
    vault, folder, mosquito = metadata_setup
    assert not (vault / "deck-style" / "node_modules").exists()
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code == 0, err
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    assert meta["tool_versions"]["pptxgenjs"] == "4.0.1"
    assert meta["tool_versions"]["jszip"] == "3.10.2"
    assert meta["deck_style"]["dirty"] is False


def test_metadata_refuses_a_report_edited_after_the_build(metadata_setup, capsys):
    """Scenario: Build stamp (report.md edited after ``deck``)."""
    _, folder, mosquito = metadata_setup
    md = folder / "report.md"
    md.write_bytes(md.read_bytes() + b"\n")
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and "report.md" in err and "build.json" in err, err
    assert not (folder / "metadata.json").exists()


def test_metadata_without_a_helper_folder(metadata_setup, capsys):
    vault, folder, mosquito = metadata_setup
    shutil.rmtree(vault / "deck-style")
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and "deck-style" in err
    assert not (folder / "metadata.json").exists()


def test_vault_dirty_excludes_the_helper(metadata_setup, capsys):
    """Scenario: Helper state (a tracked edit in the helper only: vault clean, helper dirty)."""
    vault, folder, mosquito = metadata_setup
    write_file(vault, "deck-style/house_style.js", b"// edited, not committed\n")
    helper = vault / "deck-style"
    assert wr.vault_state(folder, helper)["dirty"] is False
    assert wr.vault_state(folder)["dirty"] is True
    assert wr.deck_style_state(helper)["dirty"] is True
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and "deck_style" in err  # the helper changed after the build
    _stamp(folder, helper, mosquito)  # a deck built with the edited helper
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code == 0, err
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    assert meta["repos"]["vault"]["dirty"] is False
    assert meta["deck_style"]["dirty"] is True


def test_metadata_needs_the_plan(metadata_setup, capsys):
    _, folder, mosquito = metadata_setup
    (folder / "make_deck.js").unlink()
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and "make_deck.js" in err
    assert not (folder / "metadata.json").exists()


def test_vault_dirty_ignores_the_report_and_untracked_files(metadata_setup, capsys):
    """Vault dirty counts tracked changes outside the report folder only."""
    vault, folder, mosquito = metadata_setup
    write_file(vault, "unrelated-untracked.md", b"note\n")
    assert wr.vault_state(folder)["dirty"] is False
    git(vault, "add", "--", str(folder))  # the report itself, staged, is not "dirty"
    assert wr.vault_state(folder)["dirty"] is False
    write_file(vault, "README.txt", b"changed\n")
    assert wr.vault_state(folder)["dirty"] is True


def test_failed_metadata_leaves_no_file(metadata_setup, capsys):
    """Scenario: Failed metadata leaves no file."""
    vault, folder, mosquito = metadata_setup
    spec = json.loads((folder / "spec.json").read_text(encoding="utf-8"))
    spec["figures"][0]["sha256"] = "0" * 64
    (folder / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    _stamp(folder, vault / "deck-style", mosquito)  # built from this spec
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and "sha256" in err
    assert not (folder / "metadata.json").exists()


def test_missing_origin_main(metadata_setup, capsys):
    """Scenario: Missing origin/main."""
    _, folder, mosquito = metadata_setup
    git(mosquito, "update-ref", "-d", "refs/remotes/origin/main")
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and "origin/main" in err and str(mosquito) in err


def test_folder_outside_any_repo(isolated, capsys):
    """A FOLDER outside any repo exits nonzero, naming the folder."""
    folder = _report_folder(isolated)
    mosquito = isolated / "_isolation"
    git(mosquito, "update-ref", "refs/remotes/origin/main", "HEAD")
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and str(folder) in err


def test_unborn_vault(tmp_path, monkeypatch, capsys, stand_in):
    """A vault with an unborn HEAD makes ``metadata`` exit nonzero, naming the vault."""
    vault, reports = _vault(tmp_path, monkeypatch, HELPER_FILES, commit=False)
    folder = reports / DATE
    shutil.copytree(FIXTURES / "good", folder)
    _plan_only(folder, vault / "deck-style", capsys)
    _write_deck(folder)
    mosquito = make_repo(tmp_path, monkeypatch, name="mosquito")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    git(mosquito, "update-ref", "refs/remotes/origin/main", "HEAD")
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and "unborn" in err and str(vault) in err


@pytest.mark.parametrize(
    "info",
    [
        {"error": "git not available or not a repository"},
        {"commit": "a" * 40, "source": "baked"},
        {"commit": "a" * 40, "dirty": "no"},
    ],
)
def test_bad_git_info_refused(metadata_setup, capsys, monkeypatch, info):
    """A get_git_info error, a baked commit without dirty, or a non-bool dirty is refused."""
    _, folder, mosquito = metadata_setup
    import mosquito_cfd.benchmarks.metadata as bm

    monkeypatch.setattr(bm, "get_git_info", lambda path=None: dict(info))
    code, _, err = _metadata(folder, mosquito, capsys)
    assert code != 0 and str(mosquito) in err
    assert not (folder / "metadata.json").exists()


# ---------------------------------------------------------------------------
# cross-cutting
# ---------------------------------------------------------------------------


def test_never_calls_gh(metadata_setup, capsys, monkeypatch, tmp_path, stand_in):
    """Scenario: Never calls gh (PATH shim plus a recording subprocess fake)."""
    vault, folder, mosquito = metadata_setup
    shim = tmp_path / "shim"
    shim.mkdir()
    sentinel = tmp_path / "gh-was-called"
    (shim / "gh").write_text(f"#!/bin/sh\ntouch '{sentinel}'\n", encoding="utf-8")
    (shim / "gh").chmod(0o755)
    (shim / "gh.cmd").write_text(
        f'@echo off\r\ntype nul > "{sentinel}"\r\n', encoding="utf-8"
    )
    monkeypatch.setenv("PATH", str(shim) + os.pathsep + os.environ["PATH"])
    fake, calls = recording_run(subprocess.run)
    monkeypatch.setattr(wr.subprocess, "run", fake)
    monkeypatch.setattr(cli.subprocess, "run", fake)

    reports = folder.parent
    runs = [
        ["window", "--reports-dir", str(reports), "--date", DATE],
        ["classify", str(FIXTURES / "merged_prs.json")],
        ["lint", str(folder), str(folder / "spec.json")],
        [
            "deck",
            str(folder),
            str(folder / "spec.json"),
            "--plan-only",
            "--deck-style",
            str(vault / "deck-style"),
        ],
        ["metadata", str(folder), str(folder / "spec.json"), "--repo", str(mosquito)],
        ["init", "--reports-dir", str(tmp_path / "fresh"), "--date", DATE],
    ]
    codes = [_run(argv, capsys)[0] for argv in runs]
    assert codes[3] == 0  # the deck reached the plan and the math images
    assert not sentinel.exists()
    assert all(Path(c["argv"][0]).stem.lower() != "gh" for c in calls), calls


def test_no_traceback_on_errors(isolated, capsys):
    """Errors are one line on stderr, never a traceback."""
    for argv in (
        ["lint", str(isolated / "nope"), str(isolated / "nope.json")],
        ["deck", str(isolated / "nope"), str(isolated / "nope.json")],
        ["classify", str(isolated / "nope.json")],
    ):
        code, _, err = _run(argv, capsys)
        assert code != 0
        assert "Traceback" not in err and len(err.strip().splitlines()) == 1, err


def test_subprocess_smoke(isolated):
    """The real entry point runs."""
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "window",
            "--reports-dir",
            str(isolated / "r"),
            "--date",
            DATE,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["start_source"] == "fallback_7d"


def test_spec_hash_helper_matches_fixture():
    """The golden spec's figure hash still matches its PNG (guards fixture drift)."""
    spec = json.loads((FIXTURES / "good" / "spec.json").read_text(encoding="utf-8"))
    png = FIXTURES / "good" / "figures" / "lift.png"
    assert spec["figures"][0]["sha256"] == hashlib.sha256(png.read_bytes()).hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", spec["figures"][0]["script_sha256"])
