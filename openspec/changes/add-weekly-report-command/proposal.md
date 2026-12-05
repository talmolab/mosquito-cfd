# Proposal: add-weekly-report-command

## Why

The Monday subgroup report is put together by hand each week, so its format, figure quality and
PR links vary. A `/weekly-report` command makes it one repeatable, traceable step for a
scientific audience.

## What Changes

- **New command** `.claude/commands/weekly-report.md` (`/weekly-report`). It drafts the report,
  shows it to the user, and stops at two gates: committing in the vault, and filing an issue to
  port a figure into the repo.
- **New module** `src/mosquito_cfd/weekly_report.py`, which handles:
  - the window;
  - the PR filter;
  - linting the report and the figures;
  - the reused-figure policy;
  - HTML with inline figures;
  - metadata.

  The CLI `scripts/weekly_report.py` fronts it. The spec is normative for every rule.
- **Output** (outside this repo). One committed folder per report in the user's vault. The
  location is passed with a required `--reports-dir`, and the maintainer's path appears only in
  the command file.
- **New dev dependencies:** `markdown>=3.7` (BSD-3-Clause, imported lazily) and `tzdata` (makes
  `America/Los_Angeles` available on every platform).
- **CI:** the `test` job's checkout gets `fetch-depth: 0` with `filter: blob:none`, so the
  convention-fix pin runs in CI instead of always skipping.
- **`.gitattributes`:** add `*.html text eol=lf`, so the golden HTML is byte-stable on Windows.
- **New capability spec** `weekly-report-command`.

## Decisions made by the user (2026-12-04)

- **Window.** Since the last report, falling back to 7 days.
- **Sources.** Merged PRs (excluding doc and archive PRs), open and draft PRs and issues, vault
  commits, and cluster/GPU runs.
- **Output.** Committed in the vault, together with the scripts and metadata. Pasted into the
  Google Doc from an HTML page with the figures inline.
- **Figures.** Reuse first; otherwise generate from data with a saved script.
- **Commits and issues.** Claude commits in the vault, and files a port issue, only after the
  user's OK each time.
- **Scope.** Kept in full after review round 2, including the physics-specific figure checks.

## Assumption to confirm at approval

- A proposal-only PR counts as a doc PR and is not linked. Its decision can still appear through
  its issue. (Accepted with the proposal, 2026-12-04.)

## Changes made during implementation

### Why `Propose[ :]` instead of `Propose `?

The approved rule recognised a proposal title only by the prefix `Propose ` (with a space), but
the spec's own regression table expects #241 to be a `proposal`, and its real title is
"Propose: a missing git.dirty is clean only for …" (a colon). Found while capturing the PR
fixture. The rule now accepts `Propose` followed by a space or a colon; `Proposed fix` and
`Proposes x` are still not proposals (tested).

## Impact

- **Affected specs:** new `weekly-report-command`.
- **Affected code:**
  - `src/mosquito_cfd/weekly_report.py` and `scripts/weekly_report.py`;
  - `.claude/commands/weekly-report.md`;
  - tests under `tests/test_weekly_report*.py`, with fixtures under
    `tests/fixtures/weekly_report/`;
  - `tests/_git_fakes.py`: a temporary-repo builder is added to the existing subprocess fakes,
    moved from `tests/test_git_dirty.py::_make_repo`;
  - `pyproject.toml` and `uv.lock`;
  - `.gitattributes`;
  - `.github/workflows/ci.yml` (test-job checkout only). As a result, the existing
    `test_fine_corpus_git_commit_names_a_capable_commit` now runs in CI instead of skipping,
    with one lazy blob fetch (design D9);
  - `openspec/project.md` (a pointer next to `/submit-cluster-sweep`).
- **Docker images:** they pick up `markdown`, `tzdata` and the module, because the dev group is
  synced by default. No build step changes.
- **Vault** (a separate repo): new `weekly-reports/<date>/` folders.
- **Unchanged:** the README lists no commands, and the repo has no `CHANGELOG.md`.
- **BREAKING:** none. The solver, corpora and surrogates are untouched.
