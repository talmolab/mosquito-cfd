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
- **New module** `src/mosquito_cfd/weekly_report_deck.py`, which turns `report.md` into a slide
  plan (`deck.json`) and renders the plan's math lines to PNGs.
- **Deck helper in the vault** (`deck-style/`, a separate repo, committed only after the user's
  OK). A pptxgenjs helper that builds a deck in the user's house style from a slide plan, and
  that lab-meeting scripts can also use. Each report folder gets a short `make_deck.js` that
  calls it.
- **CLI.** `scripts/weekly_report.py` fronts both modules. Its `deck` subcommand writes the plan,
  runs the vault helper with Node, and checks the result through PowerPoint.
- **The spec is normative** for every rule.
- **Output** (outside this repo). One committed folder per report in the user's vault. The
  location is passed with a required `--reports-dir`, and the maintainer's path appears only in
  the command file. How the deck reaches the meeting is in the spec (Port Issue Gate and No
  Google Writes).
- **Dev dependency:** `tzdata` (makes `America/Los_Angeles` available on every platform).
  `python-pptx`, added by the 2026-12-07 revision, and `markdown`, added earlier in PR 2, are
  removed again; the lock drops `python-pptx`, `lxml` and `xlsxwriter`.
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
  Google Doc, with speaker notes on every slide.
- **Folded into PR 2 (#257)** before it merges, in this same change.
- **Definitions.** A `**Defined:**` label carries every error and metric definition. It goes to
  the notes only, not the slide.
- **Never drop a qualifier.** An item that does not fit the caps is split, or loses the number.
- **CI.** The uv and lock gap is filed as #259, not fixed here.
- *Superseded on 2026-12-08:* the slide design (click builds, one slide per figure, verbatim
  bullets), the STIX Two Text font and the python-pptx engine. Click builds came back on
  2026-12-09, written by the vault helper (below).

2026-12-08, after the acceptance run's deck check failed (task 6.1):

- **Look.** The deck follows the user's own subgroup and lab-meeting style, so its slides can be
  copied into a lab-meeting deck as they are.
- **Fewer slides.** A short summary: clear, pedagogical where needed, with a figure on most
  items. *Revised 2026-12-09:* every item has a figure unless SPEC says why, and items with math
  get a definitions slide, so a week has more, emptier slides.
- **Math.** Variables, equations and numbers are rendered in a LaTeX style, never as `Re_P`.
  Tick numbers in figures are in Computer Modern too.
- **Spacing.** Bullets and lines get more space between them; nothing crowds the top of a slide.
- **Where the deck is built.** Deck building moves to the vault; this repo keeps the data side
  (window, PR filter, report lint, figures, provenance).
- **PR links stay on the slides**, as the Google Doc bullets had them.

## Assumption to confirm at approval

- A proposal-only PR counts as a doc PR and is not linked. Its decision can still appear through
  its issue. (Accepted with the proposal, 2026-12-04.)

## Revision of 2026-12-09: definitions slides, click builds, a figure on every item

The user looked at the house-style preview of the real 2026-12-07 report
(`weekly-reports-drafts/2026-12-07/house-style-preview/` in the vault) and asked for five
changes (2026-12-09):

1. Every equation and variable is defined explicitly. Lab meetings are prepared separately and
   can take definition slides along, and the slides must not be crowded, so the definitions go on
   a slide of their own, just before each item that needs one (`**Terms:**` replaces
   `**Symbols:**`; `**Equation:**` moves there).
2. Items without figures get figures. Two of the three figureless items had PRs that added
   figures. Every item now has a figure unless SPEC's `no_figure` states why.
3. Panel text must make sense to an outsider. Each panel part is one full sentence of 6 to 20
   words.
4. The surrogate comparison bench (#224) gets its own slide. A PR that reports a result is an
   item; the Also line is for tooling, provenance, refactors and process.
5. Animation wherever it guides the viewer, so a slide is not crowded with everything at once.
   This reverses the 2026-12-08 "no click animations" decision. Lines appear one click at a time,
   as the plan's `builds` order. The vault helper writes them, and the PowerPoint read-back
   checks them.

Spec changes: Report Content Rules, Report Lint (Terms, `math_symbols` and coverage, the figure
rule, caps), Slide Plan (schema version 2: `definitions`, `builds`, `no_figure`), Math Lines
(roles `equation` and `term`), Deck Speaker Notes (definitions notes, `NO FIGURE`), House Style
Deck (definitions slide, builds through `jszip`, `compare_deck` and the check script read
builds), Report Provenance Metadata and Report CLI (`no_figure` in SPEC), Deck Check Before
Approval (questions on clicks and outsiders), and CI-Enforced Command Structure (new anchors;
`MainSequence` is no longer forbidden in the command, `**Symbols:**` is). The reasons are in
design D3. Commits 8b1a, 8b1b and 8b2 implement the repo side before the helper (8.4); 8.4 to
8.10 change to match.

Review round 11 (2026-12-09, `review-reconciliation.md`) tightened this revision before
approval: the symbol checker reads LaTeX commands before anything else, fails closed on an
unknown command and refuses plain-text Greek letters on slides; the Terms cap is 8 entries of 14
words so the slide fits; the panel example no longer calls a *Culex* value φ₀; definitions,
equations and `no_figure` reasons go through the same number, seed and review-gate checks as the
rest; and the read-back checks that each build is a 0.3 s Fade.

## Revision of 2026-12-08: the house-style deck, built in the vault

The 2026-12-07 deck passed every automated check and failed the user's Slide Show check (task
6.1; the reasons are in design D3). This revision keeps the deck as the output and replaces how
it looks and where it is built. The capability is still unarchived, so the spec's ADDED
requirements are again edited in place; a MODIFIED or REMOVED delta would have no base to
target. Deck Animation, Deck Determinism and Deck Font and Checks are removed; Report Deck is
replaced by Slide Plan, Math Lines and House Style Deck; the rest is revised to match.

### Why build the deck in the vault instead of restyling the python-pptx builder?

The house style already exists as pptxgenjs code in the vault, and the user's lab-meeting decks
are built from it. A second implementation in python-pptx would drift from it, and slides copied
between the two would not match. The user chose the vault. What CI can test (content, links,
math, notes, the role styles) stays here, in the slide plan.

### Why matplotlib mathtext instead of real LaTeX?

It gives the LaTeX look with Computer Modern, it is the renderer the figures already use, and it
runs in CI. Real LaTeX (the Manim Docker image) stays available by hand for an equation mathtext
cannot set. MiKTeX on this machine is broken and is not used. See design D3.

### Why remove the python-pptx builder instead of keeping it as a fallback?

Nothing would read it, and its tests (animation XML, STIX charmap, byte determinism) would test a
look the user rejected. It stays in PR 2's history (last commit with it: `cddb63a`).

## Revision of 2026-12-07: a deck instead of paste-ready HTML

Replaced the paste-ready `report.html` with a deck, because the user presents by walking through
figures and a paste into Google Docs was fragile for fonts and images. `render_html`, its 14
tests and the `markdown` dependency were removed. Its slide design was superseded on 2026-12-08.
Last HTML version: `5ddd053`; last python-pptx version: `cddb63a`.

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
  - `scripts/weekly_report_deck_check.ps1` (new: the PowerPoint read-back);
  - removed from `weekly_report_deck.py`: the python-pptx builder (`build_deck`,
    `write_report_deck`, `check_deck`, `describe_deck`, `deck_font_glyphs`,
    `deck_font_version`);
  - tests under `tests/test_weekly_report*.py`, with fixtures under
    `tests/fixtures/weekly_report/`: `good/deck.json` (now the golden slide plan) and the new
    `good/observed.json` (a PowerPoint read-back of the helper's deck). The STIX Two Text charmap
    and its `regenerate_charmap.py` are removed;
  - `tests/_git_fakes.py`: a temporary-repo builder is added to the existing subprocess fakes,
    moved from `tests/test_git_dirty.py::_make_repo`;
  - `pyproject.toml` and `uv.lock`;
  - `.github/workflows/ci.yml` (test-job checkout only). As a result, the existing
    `test_fine_corpus_git_commit_names_a_capable_commit` now runs in CI instead of skipping, with
    one lazy blob fetch (design D9);
  - `openspec/project.md`: the pointer next to `/submit-cluster-sweep` says that
    `/weekly-report` writes a slide plan (`deck.json`) and that the vault helper `deck-style/`
    builds the deck.
- **Docker images:** they pick up `tzdata` and the modules, because the dev group is synced by
  default. No build step changes. The images carry no `scripts/`, Node, Calibri or PowerPoint, so
  the CLI and `deck` run only on the user's machine.
- **The user's machine:** Node (22 is installed), PowerPoint and Calibri, all already present.
  `deck` exits nonzero and names whichever is missing.
- **Vault** (a separate repo): new `weekly-reports/<date>/` folders, each with `report.md`,
  `deck.json`, `deck/*.png`, `make_deck.js`, `report.pptx`, `figures/`, `scripts/`, optional
  `runs/` and `metadata.json`; and `deck-style/` (the helper, its README, `package.json` and
  lock; `node_modules/` is already ignored there). Each of these folders holds a `.gitattributes`
  of `* -text`, so git keeps the bytes as written and the recorded hashes hold on any checkout,
  whatever `core.autocrlf` says.
- **Unchanged:** the README lists no commands, and the repo has no `CHANGELOG.md`.
- **BREAKING:** none. The solver, corpora and surrogates are untouched.
