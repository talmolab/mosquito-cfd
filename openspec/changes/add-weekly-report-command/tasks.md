# Tasks: add-weekly-report-command

## How to work

- **PRs.**
  - PR 1 is this proposal only. Title: "Propose a /weekly-report command, PR 1 of 2".
  - PR 2 is the implementation, on branch `add-weekly-report-command-impl`. Title: "PR 2 of 2".
  - An archive PR follows. All references use `advances #N`.
- **Test first.** For each task, write the tests, run them, and watch them fail for the stated
  reason. Record the command and the failure in the PR 2 description. Then implement.
- **Green commits.** Each pushed commit has its tests together with their implementation, so CI
  is green on every commit. No `xfail` marker is used anywhere in this change.
- **Error tests.** Each one asserts the message with
  `pytest.raises(..., match=re.escape(<named thing>))`.
- **Mutation.** After each module task, mutate the guard:
  - delete or invert each rule;
  - flip `<` and `<=`;
  - drop the prefix, `.md`, tracked-metadata, 100-file and `pHYs` checks;
  - delete a `CONVENTION_FIXES` entry;
  - swap `--find-object` for a path-based `--diff-filter=AM` lookup, which the rename and revert
    tests must kill;
  - treat a failed git listing call as an empty listing;
  - shift each lint limit by one.

  Confirm each mutant is killed, close any survivors, and record the killed and surviving list
  in the PR 2 description. Run with `PYTHONDONTWRITEBYTECODE=1`, restore from saved bytes, and
  never run concurrently with another test run.
- **Figures.** Use `matplotlib.use("Agg")` and a fixture that closes figures.
- **Isolation.** No test calls `gh`, the network or the real vault.
  - Temporary git repos use one shared helper. Move `tests/test_git_dirty.py::_make_repo` into
    the existing `tests/_git_fakes.py`, import it back, and update that module's docstring. The
    helper sets:
    - `_isolate_env`;
    - `init -b main --object-format=sha1`;
    - `commit.gpgsign=false`, `core.hooksPath=` and `core.autocrlf=false`.
  - Non-repo tests set `GIT_CEILING_DIRECTORIES` to `tmp_path` with `monkeypatch.setenv`. The
    directory passed to the code under test is always a strict subdirectory of `tmp_path`. This
    includes "Override directory" and the T 5.1 outside-a-repo test.
  - The helper gains two options:
    - **no initial commit**, for unborn-HEAD tests;
    - **a `reports_dir` subdirectory** (for example `notes/weekly-reports`). The window and
      folder tests are parametrized over the repo root and this subdirectory.
- **Spec changes during implementation.** Any change goes into PR 2's copy of the spec delta,
  because PR 1 is merged by then.

## 1. Dependencies and repo settings

Commit 1: `build(deps): add markdown and tzdata to the dev group`.

- [x] 1.1 Run `uv self update`, or match CI's uv version, and record the version. (Kept uv
  0.8.11: the lock diff was exactly the expected one; see the proposal's implementation notes.)
- [x] 1.2 Run `uv add --group dev "markdown>=3.7" tzdata`, without `--upgrade`. Check the lock
  diff:
  - it adds the `markdown` package;
  - it adds dev-group entries for both `markdown` and `tzdata`;
  - `tzdata` stays at the version already locked (2025.3).

  Check that `uv lock --check` passes. Check the
  installed version with `uv run python -c "import markdown; print(markdown.__version__)"`.
  Record both in the PR 2 description.
- [x] 1.3 Add `*.html text eol=lf` to `.gitattributes`.
- [x] 1.4 Add `fetch-depth: 0` and `filter: blob:none` to the `test` job's checkout in
  `.github/workflows/ci.yml`. Update the docstring of
  `test_fine_corpus_git_commit_names_a_capable_commit`, which cites CI's shallow checkout as
  its skip reason.

## 2. Window and PR filter

Commit 2: `feat(weekly-report): window and PR classification`.

- [x] 2.1 `report_window` and `ReportWindow`. Write one test per Report Window scenario, using
  the temporary-repo helper. The invalid-folder list is parametrized.
- [x] 2.2 `in_window`. Write one test per Window Membership scenario. Add a `tzdata` test: in a
  subprocess, call `zoneinfo.reset_tzpath(to=[])`, then load
  `ZoneInfo("America/Los_Angeles")`. This proves the declared `tzdata` package is enough on every
  platform.
- [x] 2.3 Capture `tests/fixtures/weekly_report/merged_prs.json` once, from
  `gh pr view <n> --json number,title,url,mergedAt,files` for PRs #229–#251. Hand-write the
  expected verdict on each row. Then write one test per PR Classification scenario, including
  the 99-file and 100-file boundaries.

## 3. Figures

Commit 3: `feat(weekly-report): figure lint and reuse policy`.

- [x] 3.1 `lint_figure` and `save_report_figure`. Write one test per Figure Lint scenario. Also
  test:
  - mathtext `(m/s)` as the final unit;
  - a whitespace-only label;
  - default `_child0` labels do not count as labeled series;
  - scatter and bar series count toward the legend rule;
  - colorbar tick labels and 3-D z tick labels are size-checked;
  - a figure on a non-Agg canvas is still linted;
  - a `pHYs` of 200 dpi and no `Software` chunk on a saved PNG, read with Pillow;
  - `REPORT_UNITS` equals the pinned list.
- [x] 3.2 `reused_figure_is_current(repo, path, commit, fixes=...)`. Write one test per Reused
  Figure Policy scenario, including the rename and revert cases, passing `fixes=` with
  temporary-repo SHAs. The pin test:
  - uses `git log --first-parent --format="%H %s"` on HEAD, with subject matching;
  - on a shallow repo, or with no git directory, skips, except under `GITHUB_ACTIONS`, where it
    fails. Detect the git directory with `git rev-parse --git-dir`, not `.git` as a directory,
    because in a worktree `.git` is a file;
  - fails on any other git failure;
  - runs once from a git worktree;
  - names "lazy blob fetch" in the failure message for a fetch error.

## 4. Report, HTML, metadata

Commit 4: `feat(weekly-report): lint_report, render_html, build_metadata`.

- [x] 4.1 `render_html`. Write one test per Paste-Ready HTML scenario. Build the CRLF input in
  the test, not from a committed file. The golden test's docstring gives the regeneration
  command, and its failure message prints `markdown.__version__`.
- [x] 4.2 `lint_report`. Write one test per Report Lint scenario. Also test:
  - a duplicate label;
  - an unknown label;
  - labels out of order;
  - a missing `## Next`;
  - a bare URL;
  - a reference URL that appears only in another item;
  - a figure that is never referenced;
  - an unknown image.

  Commit the fixtures `good/report.md`, `good/spec.json`, `good/figures/*.png` and
  `good/report.html`.
- [x] 4.3 `build_metadata`. Write one test per Provenance scenario. Also test:
  - a missing figure file, and a missing script file;
  - a `script_sha256` mismatch;
  - a short input commit;
  - a `dpi` that differs from the PNG's `pHYs`;
  - a `folder.name` that differs from `report_date`, and a relative `.` folder;
  - a reused figure with `source_repo` other than `mosquito-cfd`;
  - each enum out of range;
  - absolute and `../` paths;
  - a naive `now`;
  - `generated_at` ends in `Z`;
  - empty `sources`;
  - a `sources` entry without `repo`;
  - a `url` missing on a `merged_pr` (raises);
  - a `url` missing on a `run` (allowed);
  - a `label_check` that does not match `origin`;
  - a `provisional_pr` with a mismatched N.
- [x] 4.4 Lazy imports. In a subprocess run with `sys.executable -I`, import
  `mosquito_cfd.weekly_report` with `zoneinfo.ZoneInfo` patched to raise. Assert that the import
  succeeds and that `matplotlib`, `matplotlib.pyplot` and `markdown` are not in `sys.modules`.

## 5. CLI and command

Commit 5: `feat(weekly-report): CLI`. Commit 6: `feat(weekly-report): /weekly-report command`.

- [x] 5.1 `tests/test_weekly_report_cli.py`. Import the script with
  `importlib.util.spec_from_file_location`, call `main(argv)` in-process, and add one subprocess
  smoke run. Write one test per Report CLI and Folder Layout scenario. Also test:
  - `classify` from the fixture file and from stdin, with and without `--start`/`--end`;
  - `metadata` with `get_git_info` monkeypatched, `--repo <temp repo>` whose
    `refs/remotes/origin/main` is made with `git update-ref`, and a temporary vault repo. No CLI
    test reads the real checkout's refs;
  - "Never calls gh" through a `PATH` shim that writes a sentinel file;
  - a FOLDER outside any repo exits nonzero, naming it;
  - a vault with an unborn HEAD makes `metadata` exit nonzero, naming the vault;
  - a baked-commit result without `dirty` is refused;
  - vault `dirty` ignores untracked files outside the folder and counts tracked changes;
  - no stderr contains `Traceback`.
- [x] 5.2 `tests/test_weekly_report_command.py`.
  1. First, the synthetic-document self-tests: one per CI-Enforced Command Structure scenario.
  2. Then the real-file anchor test and the worked-example test (Report Content Rules).
  3. Then the maintainer-path test (Maintainer Path Stays Out of Code).
  4. Then write `.claude/commands/weekly-report.md`, with every heading. The worked example is
     built from PR #231. `## Content rules` opens with one imperative line, "You are drafting a
     report for CFD scientists. Follow every rule below.", and shows the item grammar through
     the worked example.

  The docstring states that the test pins the prompt text and cannot check runtime behavior. It
  names, as covered only by this text pin:
  - Vault Commit Gate step 7 ("Wrong committed set is not auto-repaired");
  - "Failed paste offers the fallback";
  - the recorded paste answer.

  "Paste check comes before the commit OK" gets a synthetic-document self-test: deleting the
  fallback anchor from Step 7 fails.
  Mutation: delete each anchor from the real file and confirm a failure.
- [x] 5.3 Add a pointer-only bullet for `/weekly-report` next to the `/submit-cluster-sweep`
  paragraph in `openspec/project.md`. Include it in commit 6.

## 6. Acceptance and verification (before merging PR 2)

- [ ] 6.1 Acceptance run against a scratch repo, not the real vault. The scratch repo has one
  initial commit. `--reports-dir` is a subdirectory of it (`<scratch root>/weekly-reports`), so
  the root-relative expected set is exercised. Figures are generated, or reused with `provisional_pr`, because the branch
  HEAD is not `origin/main`. Record each of these in the PR 2 description:
  - the command stopped before committing and before filing any issue;
  - `lint` passed;
  - the report has at most 5 items, every PR link, no excluded PRs, and jargon explained;
  - pasting `report.html` (Ctrl+A, Ctrl+C) into a scratch Google Doc carries images, links and
    headings at design size, as confirmed by the user in the Step 7 paste check, and the
    command's summary records that answer;
  - after the OK, `git -C <scratch root> show --name-only --format= HEAD` lists exactly the
    expected files, and nothing was pushed;
  - with a file staged in the scratch repo, the command stops at Vault Commit Gate step 2;
  - a stray file in the folder makes the command stop at step 5;
  - a port issue is drafted and shown, and `gh issue create` is not run without an OK. Decline
    it during the run;
  - step 7's difference path and undo are deliberately not exercised. They are covered only by
    the text pin (5.2);
  - no Google Doc was written by the command.

  If pasting drops the images, switch to the D3 fallback and update the spec before merging. The
  first real report runs from `main` after the merge.
- [x] 6.2 On Windows, run the CLI with the command file's `--reports-dir` example and
  `--date 2026-12-07`. Run `render` on a scratch folder whose path has spaces, and run `classify`
  on a non-ASCII title. Run the golden-HTML and metadata byte tests natively.
- [x] 6.3 (304 passed on CPython 3.11.14; run from the /mnt/c worktree with the history pin
  deselected, since Linux git cannot follow the Windows gitdir pointer; CI runs the pin.)
  Run the new test files under WSL with a separate uv venv, from a WSL-native clone, so
  that the history-pin test can run git.
- [x] 6.4 (Windows: 5064 passed, 48 skipped, 22 deselected. The weekly-report tests, the
  `CONVENTION_FIXES` pin and `test_fine_corpus_git_commit_names_a_capable_commit` all passed.
  The expected-skips list below was too narrow: the 48 skips are all pre-existing environment
  skips (no cluster plotfiles, no physicsnemo, no Windows symlink privilege, POSIX-only), none
  from this change.) Run CI's exact steps locally:
  - `uv lock --check`;
  - `uv sync --frozen --group viz`;
  - `uv run pytest -v -m "not gpu"` (CI's command), then the same with `-rs`. Expected skips:
    `posix_only` tests on Windows only, and nothing else. GPU tests are deselected. Confirm that
    the `CONVENTION_FIXES` pin and `test_fine_corpus_git_commit_names_a_capable_commit` PASSED,
    locally and in PR 2's CI log;
  - `uv run ruff check` and `uv run ruff format --check` on CI's path list;
  - `openspec validate add-weekly-report-command --strict`;
  - `git ls-files tests/fixtures/weekly_report`, to confirm every fixture is tracked.
- [ ] 6.5 Reconcile the implementation against this proposal (new-feature step 9), then run
  `/pre-merge-check`.
