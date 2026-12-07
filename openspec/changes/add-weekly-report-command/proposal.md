# Proposal: add-weekly-report-command

## Why

The Monday subgroup report is put together by hand each week, so its format, figure quality and
PR links vary. A `/weekly-report` command makes it one repeatable, traceable step for a
scientific audience.

## What Changes

- **New command** `.claude/commands/weekly-report.md` (`/weekly-report`). It drafts the report
  and builds a deck from it. It stops for the user's review and deck check, for the vault
  commit, and for filing an issue to port a figure into the repo.
- **New module** `src/mosquito_cfd/weekly_report.py`. It handles:
  - the window;
  - the PR filter;
  - linting the report and the figures, and the figure style (`report_style`);
  - the reused-figure policy;
  - metadata.
- **New module** `src/mosquito_cfd/weekly_report_deck.py`, which builds `report.pptx` from
  `report.md`.
- **CLI.** `scripts/weekly_report.py` fronts both modules.
- **The spec is normative** for every rule.
- **Output** (outside this repo). One committed folder per report in the user's vault. The
  location is passed with a required `--reports-dir`, and the maintainer's path appears only in
  the command file. How the deck reaches the meeting is in the spec (Port Issue Gate and No
  Google Writes).
- **Dev dependencies:** `python-pptx` (MIT, imported lazily) and `tzdata` (makes
  `America/Los_Angeles` available on every platform). The uv 0.8.11 lock diff adds
  `python-pptx`, `lxml` and `xlsxwriter`; `pillow` and `typing-extensions` are already locked.
  `markdown`, added earlier in PR 2, is removed again.
- **Test fixture:** the code points of STIX Two Text, generated from the stipub/stixfonts release
  files, whose tag and sha256 are recorded in the fixture.
- **CI:** the `test` job's checkout gets `fetch-depth: 0` with `filter: blob:none`, so the
  convention-fix pin runs in CI instead of always skipping. CI's unpinned uv and its missing lock
  check are tracked separately in #259. This change runs `uv lock --check` locally on each
  dependency commit.
- **New capability spec** `weekly-report-command`.

## Decisions made by the user

2026-12-04:

- **Window.** Since the last report, falling back to 7 days.
- **Sources.** Merged PRs (excluding doc and archive PRs), open and draft PRs and issues, vault
  commits, and cluster/GPU runs.
- **Output.** Committed in the vault, together with the scripts and metadata.
- **Figures.** Reuse first; otherwise generate from data with a saved script.
- **Commits and issues.** Claude commits in the vault, and files a port issue, only after the
  user's OK each time.
- **Scope.** Kept in full after review round 2, including the physics-specific figure checks.

2026-12-07, after presenting the first report at subgroup:

- **Output.** A PowerPoint deck (`.pptx`, not Google Slides) replaces the page pasted into the
  Google Doc.
- **Slides.** They are uncrowded: bullets appear one click at a time, every slide has speaker
  notes, and figures go on their own slides.
- **Folded into PR 2 (#257)** before it merges, in this same change.
- **Font.** STIX Two Text for the deck. Figures keep matplotlib's bundled STIXGeneral, the same
  design family. A missing glyph fails; it never renders as a box.
- **Engine.** python-pptx.
- **Slide text.** The report.md label text, verbatim, within word caps the lint enforces.
  Trimming never drops a scientific qualifier: an item that does not fit is split, or loses the
  number.
- **Definitions.** A `**Defined:**` label carries every error and metric definition. It goes to
  the notes only, not the slide.
- **CI.** The uv and lock gap is filed as #259, not fixed here.

## Assumption to confirm at approval

- A proposal-only PR counts as a doc PR and is not linked. Its decision can still appear through
  its issue. (Accepted with the proposal, 2026-12-04.)

## Revision of 2026-12-07: a deck instead of paste-ready HTML

PR 1 (#254) merged a spec whose output was `report.html`, pasted into the Google Doc, and PR 2
implemented it. The capability is still unarchived, so this revision edits the ADDED requirements
in PR 2's copy of the spec in place. A MODIFIED or REMOVED delta would have no base to target.

- **Replaced.** Paste-Ready HTML becomes Report Deck, plus four new requirements: Deck
  Animation, Deck Speaker Notes, Deck Determinism, and Deck Font and Checks. Paste Check Before
  Approval becomes Deck Check Before Approval.
- **Revised.** Report Content Rules, Report Lint, Figure Lint, Report Provenance Metadata, Report
  CLI, Report Folder Layout and Re-runs, Vault Commit Gate, CI-Enforced Command Structure, and
  Port Issue Gate and No Google Writes (renamed).

The reasons for the deck's design are in design.md D3 and D3a.

### Why a deck instead of paste-ready HTML?

The user presents by walking through figures. A paste into Google Docs was fragile for fonts and
images, and a long document is hard to present from.

### Why remove `render_html` instead of keeping it as a fallback?

Nothing would read it: the Google Doc now gets only the deck's link. A second output would keep
its golden file and 14 tests alive for no user. Removing it also removes `markdown`, which
`lint_report` used only to find image references; the strict grammar already confines images to
image lines. The HTML code stays in PR 2's history.

### Why python-pptx instead of pptxgenjs?

The user's vault convention is to create decks with pptxgenjs and edit them with python-pptx, and
it records no reason for that split. Neither library writes click animations, so the `p:timing`
XML is ours either way. python-pptx keeps the builder inside the tested Python package, with no
Node step at run time. The two python-pptx hazards recorded in the vault are both covered:

- a float coordinate, which PowerPoint refuses to open, is caught by `check_deck`;
- saving while the deck is open in PowerPoint fails through the atomic write, which leaves the
  old file unchanged.

### Why the STIX Two Text charmap instead of STIXGeneral as a stand-in?

STIXGeneral has no `₀`, and φ₀ is house notation. See design D3a.

## Changes made during implementation

### Why `Propose[ :]` instead of `Propose `?

The approved rule recognised a proposal title only by the prefix `Propose ` (with a space). The
spec's own regression table expects #241 to be a `proposal`, and its real title is "Propose: a
missing git.dirty is clean only for …", with a colon. This was found while capturing the PR
fixture. The rule now accepts `Propose` followed by a space or a colon; `Proposed fix` and
`Proposes x` are still not proposals (tested).

### Other implementation notes (no rule changed)

- **Additive helpers** in `weekly_report.py` used by the CLI: `date_folder_tracked`,
  `init_report_folder`, `vault_state`, `mosquito_state`.
- **`init`** prints the kept files as `kept`.
- **`classify`** also accepts a single `gh pr view` object.
- **`origin/main` lookup** uses `git rev-parse --verify -q origin/main^{commit}`. It resolves the
  same commit as `git rev-parse origin/main`, but fails cleanly when the ref is missing.
- **Superseded by the deck revision.** These were in PR 2 before 2026-12-07 and are removed:
  `write_report_html`, the `render` subcommand, the `*.html text eol=lf` line in
  `.gitattributes`, and the blank-line-between-labels note.

## Impact

- **Affected specs:** new `weekly-report-command`.
- **Affected code:**
  - `src/mosquito_cfd/weekly_report.py`, `src/mosquito_cfd/weekly_report_deck.py` and
    `scripts/weekly_report.py`;
  - `.claude/commands/weekly-report.md`;
  - tests under `tests/test_weekly_report*.py`, with fixtures under
    `tests/fixtures/weekly_report/`, including:
    - `good/deck.json`;
    - the STIX Two Text charmap and its `regenerate_charmap.py`;
  - `tests/_git_fakes.py`: a temporary-repo builder is added to the existing subprocess fakes,
    moved from `tests/test_git_dirty.py::_make_repo`;
  - `pyproject.toml` and `uv.lock`;
  - `.github/workflows/ci.yml` (test-job checkout only). As a result, the existing
    `test_fine_corpus_git_commit_names_a_capable_commit` now runs in CI instead of skipping, with
    one lazy blob fetch (design D9);
  - `openspec/project.md`: the pointer next to `/submit-cluster-sweep` names the deck and the
    deck module.
- **Docker images:** they pick up `python-pptx`, `lxml`, `xlsxwriter`, `tzdata` and the modules,
  because the dev group is synced by default. No build step changes. `deck` cannot run in the
  images, because STIX Two Text is not installed there; it runs on the user's machine.
- **The user's machine:** STIX Two Text is installed once, from the release named in the charmap
  fixture. Without it, `deck` exits nonzero and names the font.
- **Vault** (a separate repo): new `weekly-reports/<date>/` folders.
- **Unchanged:** the README lists no commands, and the repo has no `CHANGELOG.md`.
- **BREAKING:** none. The solver, corpora and surrogates are untouched.
