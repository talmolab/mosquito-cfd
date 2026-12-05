## ADDED Requirements

### Requirement: Report Content Rules

The `/weekly-report` command SHALL give the drafting model the rules below, in its
`## Content rules` section. These are a prompt contract. CI checks only that the command contains
them (CI-Enforced Command Structure). `lint_report` checks the mechanical subset (Report Lint).
The acceptance run checks the rest by hand.

- **Audience.** CFD-literate scientists outside this sub-project. Each item reads aloud in about
  20 seconds. Lead with what changed in the physics or the model, not the PR mechanics.
- **Names.**
  - Define every acronym on first use.
  - No internal code names (E1, T3c, arm A, s55_f115_p30) unless defined inline.
  - Name configurations by φ₀/f*/α₀, and by ν* when it varies.
- **Numbers.** These apply to every metric or measured quantity:
  - It has its unit, or `(–)` with its normalization, and the baseline it is compared with.
  - It comes from a linked PR, an issue, or a file in the item's `sources`. It is never
    recomputed in prose.
  - The text states what it holds for: configurations, grid, and training or held-out split.
  - A claim over several configurations gives the worst case next to the mean.
  - A surrogate metric (R², RMSE, skill) gives its baseline and its seed count. Write
    `N seeds` (or `N-seed`) when N ≥ 5. When n < 5, write the real n in parentheses:
    `(n seed)` or `(n seeds)`.
  - A CFD difference is stated next to that quantity's grid uncertainty (GCI) and its convergence
    status. If there is no GCI, say "grid uncertainty unknown". A difference smaller than the
    uncertainty is not called an effect.
  - A quoted timestep is the realized dt from run metadata, not `ns.fixed_dt`.
- **In plain terms.**
  - Required for every metric or term the audience may not know. It says what value would flip
    the conclusion.
  - It never claims more, or more widely, than the Conclusion.
- **Mosquito claims.** No line of an item says anything about real mosquito flight unless the
  values are mapped like-for-like through `docs/mosquito-flight-scale.md`. A claim made at a
  matched Re states that the reduced frequency k is not matched. Real-flight lines name the
  species as *Anopheles coluzzii*.
- **Notation.** τ for phase, φ₀, f*, α₀, ν*, λN for the penalty. Never φ for phase, never α for
  the penalty.

The section SHALL contain one worked example item built from PR #231, written in the Report Lint
grammar.

#### Scenario: Rules present in the command

- **WHEN** `tests/test_weekly_report_command.py` reads the `## Content rules` section
- **THEN** each of these anchors is found in it:
  - the 20-second rule;
  - the code-name ban;
  - the `N seeds` rule;
  - the GCI and "grid uncertainty unknown" rule;
  - the realized-dt rule;
  - the plain-terms flip test;
  - the overclaim ban;
  - the k-not-matched rule;
  - *Anopheles coluzzii*;
  - the notation list.

#### Scenario: Worked example passes the lint

- **GIVEN** the first fenced block inside `## Content rules`, which is the worked example
- **WHEN** it is wrapped as `## Example` + block + `## Next` + `- x`
- **AND** it is linted with a SPEC whose `references` are the block's link URLs (kind
  `merged_pr`, with `item_title` set to the block's `###` text) and whose `figures` and
  `excluded_prs` are empty
- **THEN** `lint_report` returns `[]`

#### Scenario: Example without its plain-terms line fails

- **WHEN** the same test removes the example's In plain terms line
- **THEN** `lint_report` returns a problem

### Requirement: Report Sources

The `/weekly-report` command SHALL collect only these sources, each filtered with `in_window`:

- **Merged PRs**, by `mergedAt`.
- **Open and draft PRs**, by `updatedAt`.
- **Issues**, opened or closed in the window, by `createdAt` or `closedAt`.
- **Vault commits** in the reports-dir repo, by committer date.
- **Runs.** Each run's `run_metadata.json` is either linked from a PR or issue in the window, or
  given by the user in Step 0, where the command asks: "Any cluster or GPU runs this week not
  recorded in a PR or issue? Give the run_metadata.json paths."

Every source becomes a `references` entry (see Report Provenance Metadata).

#### Scenario: Step 0 asks about unrecorded runs

- **WHEN** the command file is read
- **THEN** Step 0 contains that question

#### Scenario: Collection is window-filtered

- **WHEN** the command file is read
- **THEN** Step 2 names `in_window`, `mergedAt`, `updatedAt`, `createdAt`, `closedAt` and
  `committer date`

### Requirement: Report Window

The weekly-report module SHALL compute the window with `report_window(reports_dir, report_date)`.
It returns `ReportWindow(start: date, end: date, start_source: str)`, a `NamedTuple`.

- `report_date` SHALL be a `datetime.date`. A `datetime.datetime` raises a `TypeError` whose
  message contains `datetime.date`.
- The window ends at `report_date`.
- It starts at the newest **previous report**. A previous report is a subdirectory that meets all
  of these:
  - its name fully matches `YYYY-MM-DD`;
  - the name is a valid date strictly earlier than `report_date`;
  - its `metadata.json` is **committed** in the git repo that contains `reports_dir`.

  **Repo state** is decided by the module function `repo_head_state(reports_dir)`, in this order:
  1. If `reports_dir` is an existing regular file, it raises a `ValueError` naming the path. If
     `reports_dir` does not exist, the state is `no_repo`.
  2. It runs `git -C <reports_dir> rev-parse --verify -q HEAD`.
     - Exit 0: the state is `head`.
     - Exit 1 with empty stderr: the state is `unborn`, provided
       `git -C <reports_dir> for-each-ref` also exits 0 with empty stderr. A broken branch ref
       (for example a zero-byte `refs/heads/main` left by a sync conflict) gives the same exit
       1, but `for-each-ref` then warns `ignoring broken ref`, and that raises a
       `RuntimeError`.
     - Exit 128 with stderr containing `not a git repository`: the state is `no_repo`.
  3. Anything else, including git missing from `PATH`, raises a `RuntimeError` naming
     `reports_dir`.

  With `no_repo` or `unborn` there are no previous reports. With `head`, the committed reports
  are listed with one `git -C <reports_dir> ls-tree -r -z --name-only HEAD -- .`.
  - Its pathspec and output are relative to `reports_dir`, so `reports_dir` may sit anywhere
    below the repo root.
  - The candidates are the names that **fully** match
    `[0-9]{4}-[0-9]{2}-[0-9]{2}/metadata\.json` (ASCII digits only).
  - Previous reports are read from the currently checked-out HEAD. A report committed on another
    branch is not seen.
  - A nonzero exit raises a `RuntimeError` naming `reports_dir`. A missed week is never silently
    lost.

  Every git call runs with `LC_ALL=C` and `LANGUAGE=C`, so the stderr text above is not
  translated.
- With no previous report the window starts 7 days earlier and `start_source` is
  `fallback_7d`. Otherwise `start_source` is `previous_report`.

#### Scenario: Previous report exists

- **GIVEN** a temporary git repo with `2026-11-23/metadata.json` and `2026-11-30/metadata.json`
  committed
- **WHEN** `report_window(reports_dir, date(2026, 12, 7))` is called
- **THEN** it returns `ReportWindow(date(2026,11,30), date(2026,12,7), "previous_report")`

#### Scenario: Missed week is not lost

- **GIVEN** the newest earlier committed report is `2026-11-23`
- **WHEN** the window for `2026-12-07` is computed
- **THEN** it starts at `2026-11-23`

#### Scenario: Rejected draft does not count

- **GIVEN** `2026-11-30/metadata.json` exists but is untracked
- **WHEN** the window for `2026-12-07` is computed
- **THEN** `start_source` is `fallback_7d`

#### Scenario: Reports dir below the repo root

- **GIVEN** a temporary git repo with `notes/weekly-reports/2026-11-30/metadata.json` committed
- **WHEN** `report_window(<repo>/notes/weekly-reports, date(2026, 12, 7))` is called
- **THEN** `start_source` is `previous_report`. The "Rejected draft", "Staged but uncommitted"
  and "Reverted report" scenarios are also run in this layout, parametrized over the repo root
  and the subdirectory.

#### Scenario: Unborn HEAD

- **GIVEN** a repo with no commits and `2026-11-30/metadata.json` staged
- **WHEN** the window for `2026-12-07` is computed
- **THEN** `start_source` is `fallback_7d`

#### Scenario: Git runs untranslated

- **WHEN** `report_window` and `init` run with `subprocess.run` in `mosquito_cfd.weekly_report`
  replaced by a recording fake that delegates to the real one (a new helper in
  `tests/_git_fakes.py`)
- **THEN** every captured `env` has `LC_ALL=C` and `LANGUAGE=C`

#### Scenario: Staged but uncommitted report does not count

- **GIVEN** `2026-11-30/metadata.json` is staged but not committed
- **WHEN** the window for `2026-12-07` is computed
- **THEN** `start_source` is `fallback_7d`

#### Scenario: Reverted report does not count

- **GIVEN** a committed `2026-11-30/` folder that a later commit reverted
- **WHEN** the window for `2026-12-07` is computed
- **THEN** `start_source` is `fallback_7d`

#### Scenario: Not a git repo

- **GIVEN** `reports_dir` is a plain temporary directory holding `2026-11-30/metadata.json`,
  with `GIT_CEILING_DIRECTORIES` set to its parent
- **WHEN** the window for `2026-12-07` is computed
- **THEN** `start_source` is `fallback_7d`

#### Scenario: Broken branch ref raises

- **GIVEN** a repo whose `refs/heads/main` file is empty
- **WHEN** `report_window` runs
- **THEN** it raises a `RuntimeError` naming `reports_dir`, and does not return `fallback_7d`

#### Scenario: Listing failure raises

- **GIVEN** a repo whose HEAD tree object has been deleted from `.git/objects` (on Windows, the
  test first runs `os.chmod(path, stat.S_IWRITE)`, because git object files are read-only)
- **WHEN** `report_window` runs
- **THEN** it raises a `RuntimeError` naming `reports_dir`

#### Scenario: Other git failure raises

- **GIVEN** a git repo, and the process `PATH` (set with `monkeypatch.setenv`, because Windows
  looks the binary up on the parent's `PATH`) with no git binary on it
- **WHEN** `report_window` runs
- **THEN** it raises a `RuntimeError` whose message contains `reports_dir`'s path

#### Scenario: Invalid folders are ignored

- **GIVEN** a temporary git repo with committed `metadata.json` files under each of these:
  - `2026-12-07` (same day);
  - `2026-12-14` (later);
  - `2026-13-01`, `2026-02-30`, `2026-1-5`, `2026-11-30.bak`, `notes`;
  - `archive/2026-11-30` and `2026-11-30/old` (nested `metadata.json`);
- **AND** a committed regular file `2026-11-23`
- **WHEN** the window for `2026-12-07` is computed
- **THEN** `start_source` is `fallback_7d`

#### Scenario: Previous report exactly seven days back

- **GIVEN** a committed `2026-11-30/metadata.json`
- **WHEN** the window for `2026-12-07` is computed
- **THEN** `start_source` is `previous_report`, not `fallback_7d`

#### Scenario: Datetime rejected

- **WHEN** `report_window(reports_dir, datetime(2026, 12, 7))` is called
- **THEN** it raises a `TypeError` whose message contains `datetime.date`

#### Scenario: Reports path is a file

- **WHEN** `reports_dir` is an existing regular file
- **THEN** it raises a `ValueError` whose message contains the path

### Requirement: Window Membership

The weekly-report module SHALL decide membership with `in_window(timestamp, window)`.

- The window is the half-open interval [`window.start` 00:00, `window.end` 00:00) in
  `America/Los_Angeles`.
- The time zone is fixed and is built lazily inside the function.
- `timestamp` is an aware `datetime`. It is converted to that zone before comparing.
- A naive `datetime` raises a `ValueError` whose message contains `tzinfo`.

#### Scenario: Late-evening Pacific merge belongs to its Pacific day

- **WHEN** `in_window` gets `2026-11-30T07:00:00Z` (2026-11-29 23:00 Pacific) for the window
  `[2026-11-30, 2026-12-07)`
- **THEN** it returns `False`

#### Scenario: Start boundary is inclusive

- **WHEN** it gets 2026-11-30 00:00 Pacific
- **THEN** it returns `True`

#### Scenario: End boundary is exclusive

- **WHEN** it gets 2026-12-07 00:00 Pacific
- **THEN** it returns `False`

#### Scenario: Naive timestamp rejected

- **WHEN** it gets `datetime(2026, 12, 1, 12, 0)`
- **THEN** it raises a `ValueError` whose message contains `tzinfo`

### Requirement: PR Classification

The weekly-report module SHALL classify merged PRs with `classify_pr(title, files)`. It returns
`("include", None)` or `("exclude", reason)`. All matching is case-sensitive. The rules, in
order:

1. A title that, after stripping leading whitespace, starts with `chore(openspec): archive` is
   excluded with reason `archive`, **whatever files it changes**.
2. Otherwise each path is normalized: backslashes become `/` and a leading `./` is removed. A
   file is documentation when its path starts with `openspec/` or ends in `.md`. When every file
   is documentation, the reason is:
   - `proposal` when the stripped title starts with `Propose ` or `Propose:` (`Propose`
     followed by a space or a colon) or with `docs(openspec): propose`;
   - `docs-only` otherwise.
3. Any other PR is included.

An empty `files` list, or one with 100 or more entries, raises a `ValueError` whose message
contains the title. For a PR with 100 or more files, the command's Step 3 SHALL tell the user to
list its files with `gh api --paginate repos/{owner}/{repo}/pulls/<n>/files` and classify it by
hand. It SHALL NOT guess.

#### Scenario: Archive PR that also touches tests is excluded

- **WHEN** `classify_pr("chore(openspec): archive add-anopheles-flight-numbers",
  ["openspec/changes/archive/x/proposal.md", "tests/test_flight_scale.py"])` is called
- **THEN** it returns `("exclude", "archive")`

#### Scenario: Archive title with leading whitespace

- **WHEN** the title is `"  chore(openspec): archive x"` and the file is
  `openspec/specs/x/spec.md`
- **THEN** it returns `("exclude", "archive")`

#### Scenario: Docs-only PR excluded

- **WHEN** the title is `docs(future-work): add section 6` and the only file is
  `docs/future-work.md`
- **THEN** it returns `("exclude", "docs-only")`

#### Scenario: Proposal PR excluded

- **WHEN** the title is `Propose correcting the mosquito-anchor claims` and every file is under
  `openspec/changes/`
- **THEN** it returns `("exclude", "proposal")`

#### Scenario: Propose with a colon is a proposal

- **WHEN** the title is `Propose: a missing git.dirty is clean only for a commit baked into the
  image` and every file is under `openspec/changes/`
- **THEN** it returns `("exclude", "proposal")`. A title such as `Proposed fix` is not a
  proposal.

#### Scenario: Docs-titled PR with code is kept

- **WHEN** the title starts with `docs:` and the files include `scripts/make_figure.py`
- **THEN** it returns `("include", None)`

#### Scenario: Figure under docs is real work

- **WHEN** the files are `docs/figures/a.png` and `docs/a.md`
- **THEN** it returns `("include", None)`

#### Scenario: Directory prefix and case

- **WHEN** the only file is `docs-old/x.py`, `openspecs/x.yaml` or `README.MD`
- **THEN** it returns `("include", None)`

#### Scenario: Windows separators normalized

- **WHEN** the only file is `openspec\changes\x\tasks.yaml`
- **THEN** it returns `("exclude", "docs-only")`

#### Scenario: Empty file list rejected

- **WHEN** `files` is empty
- **THEN** it raises a `ValueError` whose message contains the title

#### Scenario: Truncated file list rejected

- **WHEN** `files` has 100 entries
- **THEN** it raises a `ValueError` whose message contains the title

#### Scenario: Ninety-nine files accepted

- **WHEN** `files` has 99 code files
- **THEN** it returns `("include", None)`

#### Scenario: Real PRs regression table

- **GIVEN** the committed fixture `tests/fixtures/weekly_report/merged_prs.json`, captured once
  from gh for PRs #229–#251, with a hand-written expected verdict per row
- **WHEN** every row is classified
- **THEN** the results are:
  - #251, #241, #239, #230 → `proposal`;
  - #243, #240 → `docs-only`;
  - #250, #249, #238, #236, #229 → `archive`;
  - #242, #246, #231, #232 → `include`.

### Requirement: Report Lint

The weekly-report module SHALL check a drafted report with `lint_report(report_md, spec)`.
`report_md` is the Markdown text (`str`; a leading BOM is ignored) and `spec` is the SPEC dict
(see Report CLI). It returns a `list[str]` of every problem; an empty list means the report
passed.

The grammar, in order:

1. Exactly one `## ` title line, first.
2. One or more items, each a `### <title>` heading. Within an item, lines start exactly with
   `**Why:**`, `**Result:**` and `**Conclusion:**`, in that order, optionally followed by
   `**In plain terms:**`. Each label occurs once per item, and no other `**…:**` label is
   allowed. A label's text is its single physical line. Besides the label lines, an item may
   contain only blank lines and lines consisting solely of one Markdown image. Any other
   non-blank line is a problem.
3. Optionally, one `**Also:**` line after the last item.
4. Last, a `## Next` heading followed by `- ` bullets.

Items are named in problems by their `###` text. `lint_report` SHALL report each of these:

- any grammar violation (wrong title count, no items, missing `## Next`, a missing, duplicate,
  out-of-order or unknown label);
- more than 5 items;
- more than 3 Next bullets;
- a `references` URL that is not the target of a Markdown link inside the item whose `###` text
  equals its `item_title`;
- an `excluded_prs` PR, matched as `/pull/<n>` followed by a non-digit or the end of the text,
  anywhere in the report;
- a bare `http(s)://` URL that is neither a Markdown link target nor inside `<…>`;
- an item whose Result contains a glossary term without an In plain terms line. Terms match
  case-sensitively on `(?<![A-Za-z0-9])(R²|GCI|CFL|RMSE|Re)(?![A-Za-z0-9])`, so `Re_P`
  matches;
- a Result, Conclusion or In plain terms line containing `R²`, `R2`, `R^2`, `RMSE` or `skill`
  without `(?<!\w)(\d+)[- ]seeds?(?!\w)` on that line. A count N < 5 is accepted only inside
  parentheses, as `(N seed)` or `(N seeds)`;
- an image reference with no matching `figures[].file`, or a figure that is never referenced.
  Image references are collected with the same resolver as `render_html`.

#### Scenario: Excluded PR leaked into the report

- **WHEN** `excluded_prs` lists PR 250 and the report contains `…/pull/250)`
- **THEN** a problem naming PR 250 is returned

#### Scenario: Similar PR number is not a leak

- **WHEN** `excluded_prs` lists PR 250 and the report links `…/pull/2501`
- **THEN** no problem is returned for PR 250

#### Scenario: Item limits

- **WHEN** the report has 6 items, or 4 Next bullets
- **THEN** a limit problem is returned

#### Scenario: Item limits at the boundary

- **WHEN** the report has exactly 5 items and 3 Next bullets
- **THEN** no limit problem is returned

#### Scenario: Image line inside an item accepted

- **WHEN** a line holding only `![](figures/a.png)` sits between Result and Conclusion
- **THEN** no grammar problem is returned

#### Scenario: Wrapped label line rejected

- **WHEN** a Result's text continues on the next physical line
- **THEN** a grammar problem naming that item is returned

#### Scenario: Missing label

- **WHEN** an item has no `**Conclusion:**` line
- **THEN** a problem naming that item is returned

#### Scenario: Jargon without explanation

- **WHEN** an item's Result contains `GCI` and the item has no In plain terms line
- **THEN** a problem naming that item is returned

#### Scenario: Glossary word boundaries

- **WHEN** a Result contains `Retrained` and `Result`
- **THEN** no glossary problem is returned

#### Scenario: Seed counts

- **WHEN** a Result reads `R² = 0.91` (no count), or `R² = 0.91 over 3 seeds`
- **THEN** a seeds problem is returned

#### Scenario: Seed counts accepted

- **WHEN** a Result reads `R² 0.88–0.93 over 5 seeds`, `5-seed R² range 0.88–0.93` or
  `R² = 0.91 (1 seed)`
- **THEN** no seeds problem is returned

#### Scenario: Reynolds subscript is a glossary term

- **WHEN** a Result contains `Re_P = 120` and the item has no In plain terms line
- **THEN** a glossary problem is returned

#### Scenario: Clean report passes

- **WHEN** `lint_report` runs on `tests/fixtures/weekly_report/good/report.md` with its
  `spec.json`
- **THEN** it returns `[]`

### Requirement: Figure Lint

The weekly-report module SHALL check figures with `lint_figure(fig, caption)`.

- It calls `fig.draw_without_rendering()` first, then reads text and visibility from the drawn
  artists.
- It returns a `list[str]` of every problem. Each problem names the axes by index and title.
- **Colorbar axes** (those carrying a `_colorbar`) and **twin axes** are excluded when counting
  the axes for the single-axes title rule.

The rules:

- **Axis labels.**
  - Every visible axes with data has a non-blank x-label and y-label, plus a z-label for 3-D
    axes.
  - An axis is exempt when it shares that axis with another axes carrying the label (`twinx`,
    `twiny`, or `sharex`/`sharey` with `label_outer`).
  - Axes with `axis("off")` are exempt.
  - A visible axes with no artists is reported as empty.
- **Colorbars.** The long-axis label is required.
- **Units.** The label SHALL end with a parenthesized unit (after stripping trailing whitespace).
  - The unit SHALL be an exact member of `REPORT_UNITS`: `–` (U+2013), `wingbeats`, `chords`,
    `deg`, `deg/s`, `rad`, `rad/s`, `%`, `s`, `ms`, `Hz`, `1/s`, `m/s`, `mm/s`, `mm`, `mm²`,
    `mm⁴`, `m²/s`, `mg`, `N`, `mN`, `μN`, `N·m`, `Pa`, `°C`, `GPU-h`, `h`, `cells` and `steps`.
  - `(-)`, `(−)` and `(—)` are rejected with the hint `use (–)`. Likewise, `(µN)` with the
    micro sign U+00B5 is rejected with `use μN (U+03BC)`, and `(N⋅m)` with U+22C5 is rejected
    with `use N·m`.
- **Time axes.** The quantity is the label text before the unit.
  - It is a time axis when it is exactly `t`, or matches `(?i)\btime\b`.
  - Exceptions:
    - it contains `t/T`, `t·f*`, `t⋅f*` or `tU/c` (already scaled);
    - it describes a time-averaged, time-resolved or time-fraction quantity, matching
      `(?i)\btime[- ](?:averaged|average|mean|resolved|step(?:s|ping)?|fraction)\b`;
    - it is a compute cost, matching `(?i)wall[- ]?(?:clock|time)|\bruntime\b|\bcost\b|per[- ]step`,
      or its unit is `h` or `GPU-h`.
  - A time axis with unit `(–)` is rejected as unscaled.
  - A time axis with `(s)` or `(ms)` is rejected unless the caption contains `flight-scale`.
- **Frames.** Each label is normalized two ways, and every pattern below is matched against
  both forms. A label matches when either form matches.
  - Both forms first remove `$`, map the LaTeX spacing commands `\\[ ,;:!]` to a space, and map
    the micro sign U+00B5 to U+03BC.
  - **Glued form:** remove every command name `\\[A-Za-z]+` together with one following space,
    and remove `{` and `}`.
  - **Spaced form:** replace every command name, and every `{` and `}`, with a space.

  A label matches the force pattern when any of these holds:
  - its unit is `N`, `mN`, `μN` or `N·m`. This unit backstop catches notations the symbols below
    miss;
  - the case-sensitive symbol pattern
    `\bC_?[FMLD]_?[xyz]?\b|\bC[FM]_|\bCd\b|\b[FM]_?(?:[xyz]|normal|chord)\b`;
  - the case-insensitive word pattern
    `\b(?:lift|drag|thrust|forces?|torque)\b|\bmoments?\b(?! of (?:area|inertia)|[- ]arm)`.

  It is a **moment** when the unit is `N·m`, or when either of these matches:
  - the case-sensitive `\bC_?M(?:_?[xyz])?\b|\bCM_|\bCF_m[xyz]\b|\bM_?[xyz]\b`;
  - the case-insensitive `\b(?:moments?(?! of (?:area|inertia)|[- ]arm)|torque)\b`.

  The checks on a matching label:

  - **Frame phrase.** Every matching axis label, colorbar label or legend entry (the texts of
    drawn axes and figure `Legend`s) SHALL contain a frame phrase. The phrases are `lab-frame`,
    `lab frame`, `wing-frame`, `wing frame`, `body-frame` and `body frame`. Each is matched
    case-insensitively as `(?<![\w-])<phrase>(?![\w-])`.
  - **Sign wording.** `on wing` and `on the wing` name a sign, not a frame.
  - **Normalization.** When a matching label has unit `(–)`, the caption SHALL contain
    `normalized by` and the reference it uses: `M_ref` when the label is a moment, otherwise
    `F_ref`. Moment coefficients are normalized by `M_ref` (`compute_moment_reference`).
  - **Moment reference.** When a moment matches, the caption SHALL contain `about the hinge`.
  - **Old normalization.** A caption containing `624.79`, the superseded tip-speed F_ref, is
    rejected.
- **Legend.** An axes with two or more artists whose labels do not start with `_` (lines,
  collections, patches, containers) has an axes legend, or the figure has a figure legend.
- **Title.** A non-blank `suptitle`. For a figure with one counted axes, the axes title suffices.
- **Size.**
  - Width ≤ 6.5 in.
  - Every visible, non-empty text artist (tick labels including colorbar and z ticks, axis
    labels, legend text, titles, annotations) ≥ 9 pt.
  - Both bounds are inclusive.
- **Caption.** Non-blank, a single line, at most 200 characters.

`save_report_figure(fig, path, caption)` SHALL behave as follows:

- It raises a `ValueError` listing every lint problem, and any existing file at `path` stays
  byte-identical.
- It raises a `ValueError` for a non-`.png` suffix.
- It raises a `FileNotFoundError` when the parent directory is missing.
- On success it saves with the Agg canvas at `REPORT_DPI = 200`, with
  `metadata={"Software": None}` and without `bbox_inches`, and returns the caption.

#### Scenario: Unitless and unknown-unit labels rejected

- **WHEN** a y-label is `Force`, `CFD (true)`, `()` or `[N]`
- **THEN** a unit problem naming that label is reported

#### Scenario: Unit must end the label

- **WHEN** a y-label is `Force (N) per wing`
- **THEN** a unit problem is reported

#### Scenario: Lookalike dash rejected with hint

- **WHEN** a y-label is `lab-frame C_F,z on wing (-)`
- **THEN** the problem text contains `use (–)`

#### Scenario: Note before the unit accepted

- **WHEN** a y-label is `R² (cycle-mean) (–)`
- **THEN** no unit problem is reported

#### Scenario: Unscaled time rejected

- **WHEN** an x-label is `Time (–)`, `t (–)` or `Solver time (–)`
- **THEN** an unscaled-time problem is reported

#### Scenario: Scaled time accepted

- **WHEN** an x-label is `Time (wingbeats)`, `Time t/T (–)` or `τ (–)`
- **THEN** no time problem is reported

#### Scenario: Compute cost is not a time axis

- **WHEN** an x-label is `per-step wall time (s)`
- **THEN** no time problem is reported

#### Scenario: Time-averaged quantity is not a time axis

- **WHEN** a y-label is `Time-averaged lab-frame C_L (–)`
- **THEN** no time problem is reported

#### Scenario: Wall contact is still a time axis

- **WHEN** an x-label is `Time to wall contact (–)`
- **THEN** an unscaled-time problem is reported

#### Scenario: Sign wording is not a frame

- **WHEN** a y-label is `C_F,z on wing (–)` or `$C_{F,z}$ (–)`
- **THEN** a missing-frame problem is reported

#### Scenario: Other force notations are frame-checked

- **WHEN** a y-label is `$C_{F_z}$ (–)`, `CFz (–)`, `$\mathbf{F}_z$ (N)`, `C_L (–)`,
  `$\bar{C}_L$ (–)`, `$C_{\rm L}$ (–)`, `$U^2\cdot C_L$ (–)`, `$\frac{F_z}{F_{ref}}$ (–)`,
  `lift (–)`, `Moment of lift about the hinge (N·m)`, `$|\mathbf{F}|$ (N)` or `$\tau_y$ (N·m)`
- **THEN** a missing-frame problem is reported

#### Scenario: Non-force labels are not frame-checked

- **WHEN** labels are `CFL (–)`, `c_max (chords)` and `Second moment of area (mm⁴)`, and legend
  entries are `my run` and `cf. van Veen`
- **THEN** no frame problem is reported

#### Scenario: Frame phrase must be whole

- **WHEN** a legend entry is `lab framework force`
- **THEN** a missing-frame problem is reported

#### Scenario: Moment normalized by M_ref accepted

- **WHEN** a label is `lab-frame C_M,y (–)` and the caption reads "… normalized by M_ref, about
  the hinge"
- **THEN** no normalization or caption problem is reported

#### Scenario: Moment normalized by the wrong reference

- **WHEN** a label is `lab-frame CF_my (–)` and the caption reads "… normalized by F_ref, about
  the hinge"
- **THEN** a normalization problem naming `M_ref` is reported

#### Scenario: Old normalization rejected

- **WHEN** a caption contains `F_ref = 624.79`
- **THEN** a caption problem is reported

#### Scenario: Framed force accepted

- **WHEN** a y-label is `wing-frame C_F,normal on wing (–)` and the caption contains
  `normalized by F_ref`
- **THEN** no frame or normalization problem is reported

#### Scenario: Legend entry is frame-checked

- **WHEN** a legend entry is `CF_x (chord / streamwise)`
- **THEN** a missing-frame problem is reported

#### Scenario: Moment caption needs the hinge

- **WHEN** a label is `lab-frame C_M,y (–)` or `lab-frame CF_my (–)`, and the caption lacks
  `about the hinge`
- **THEN** a caption problem is reported

#### Scenario: Legend required for several series

- **WHEN** an axes has two labeled lines and no legend
- **THEN** a missing-legend problem is reported

#### Scenario: Legend not required

- **WHEN** an axes has one labeled line, or the figure has a `fig.legend`
- **THEN** no legend problem is reported

#### Scenario: Twin and shared axes

- **WHEN** a `twinx` axes has a y-label and no x-label, or a `sharex` column uses `label_outer`
- **THEN** no x-label problem is reported, and the twin's y-label is checked

#### Scenario: 3-D axes need a z-label

- **WHEN** a 3-D axes has no z-label
- **THEN** a z-label problem is reported

#### Scenario: Axis off and empty axes

- **WHEN** one axes uses `axis("off")` and another visible axes has no artists
- **THEN** only the second is reported, as empty

#### Scenario: Colorbar label

- **WHEN** a vertical or horizontal colorbar has no label
- **THEN** it is reported as unlabeled

#### Scenario: Single-axes title

- **WHEN** a figure has one axes (plus a colorbar) with an axes title and no `suptitle`
- **THEN** no title problem is reported

#### Scenario: Multi-axes title

- **WHEN** a figure has two counted axes and no `suptitle`
- **THEN** a title problem is reported

#### Scenario: Size within bounds

- **WHEN** the figure is exactly 6.5 in wide and its smallest text is exactly 9 pt
- **THEN** no size problem is reported

#### Scenario: Size out of bounds

- **WHEN** it is 6.51 in wide, or `ax.tick_params(labelsize=8)` was set, or a legend entry is
  8.9 pt
- **THEN** a size problem is reported, without the caller drawing the figure

#### Scenario: Caption rules

- **WHEN** the caption is blank, has two lines, or has 201 characters
- **THEN** a caption problem is reported

#### Scenario: All problems at once

- **WHEN** a figure has a missing x-label and a missing title
- **THEN** both problems are returned in one call

#### Scenario: Failed save leaves the old file

- **GIVEN** a file at `path`
- **WHEN** `save_report_figure` fails the lint
- **THEN** it raises a `ValueError`, and the file's bytes are unchanged

#### Scenario: Bad target path

- **WHEN** `path` ends in `.jpg`, or its parent directory is missing
- **THEN** it raises a `ValueError` or a `FileNotFoundError`, respectively

#### Scenario: Compliant figure saved

- **WHEN** a compliant figure and caption are passed
- **THEN** the PNG is written with a `pHYs` chunk of 200 dpi and no `Software` text chunk, and
  the caption is returned

### Requirement: Reused Figure Policy

The `/weekly-report` command SHALL run from a mosquito-cfd checkout whose HEAD equals
`origin/main` after `git fetch origin`, with a clean tree. A reused figure is taken at that
commit.

`reused_figure_is_current(repo, path, commit, fixes=CONVENTION_FIXES)` SHALL return `True` only
when all of the following hold:

- Let `B = git -C <repo> rev-parse <commit>:<path>`. The commit that **first introduced blob
  `B`** exists. It is the last line of
  `git -C <repo> log --no-renames --format=%H --find-object=<B> <commit>`.
- That commit equals, or descends from (`git merge-base --is-ancestor`), every commit in `fixes`.
  This judges the content itself, so a rename (`git mv`) or a revert to pre-fix bytes cannot
  make an old figure look current.
- The bytes at `<commit>:<path>` equal the local file.

A commit in `fixes` that is absent from the repo raises a `ValueError` naming it; the function
never silently returns `True`.

`CONVENTION_FIXES` holds the merge commits of PRs #126 (fixes #108), #147 (#109), #168 (#141)
and #209 (#181). Earlier convention fixes are covered because they are ancestors of these.

Other rules:

- A figure that fails is regenerated from data.
- A figure from an open or draft PR is allowed only with `provisional_pr` set and a caption
  starting `Provisional (unmerged PR #N):`.
- Every reused figure is checked visually against the Figure Lint rules, including frame and
  normalization, and is redrawn if it fails.
- Step 4 lists the open convention-defect issues: at least #202, #203, #207 and #208, read with
  `gh issue view`. A reused or regenerated figure that an open issue names is redrawn, or its
  caption cites that issue.

#### Scenario: Figure older than a fix is not current

- **GIVEN** a temporary repo where `fig.png` was last changed before a commit passed in `fixes`
- **WHEN** `reused_figure_is_current` runs
- **THEN** it returns `False`

#### Scenario: Figure changed by the fix commit itself is current

- **GIVEN** `fig.png` was last changed by the fix commit itself, and is byte-identical
- **WHEN** `reused_figure_is_current` runs
- **THEN** it returns `True`

#### Scenario: Renamed old figure is not current

- **GIVEN** `old.png` is added, then a fix commit lands, then `git mv old.png fig.png` is
  committed
- **WHEN** `reused_figure_is_current` runs on `fig.png`
- **THEN** it returns `False`

#### Scenario: Reverted regeneration is not current

- **GIVEN** `fig.png` is added, a fix commit lands, `fig.png` is regenerated, and the
  regeneration is reverted
- **WHEN** `reused_figure_is_current` runs
- **THEN** it returns `False`

#### Scenario: Byte mismatch is not current

- **GIVEN** the local file differs from `<commit>:<path>`
- **WHEN** `reused_figure_is_current` runs
- **THEN** it returns `False`

#### Scenario: Missing fix commit fails closed

- **GIVEN** `fixes` contains a SHA that is not in the repo
- **WHEN** `reused_figure_is_current` runs
- **THEN** it raises a `ValueError` whose message contains that SHA

#### Scenario: Convention-fix list is pinned

- **WHEN** the test reads `git log --first-parent --format="%H %s"` of this repo and matches the
  subjects with `\(#(126|147|168|209)\)$`. `--first-parent` keeps a PR branch's own commits
  out on a `pull_request` merge commit.
- **THEN** the matched SHAs equal `CONVENTION_FIXES`, which has 4 unique 40-hex entries
- **AND** on a shallow repo, or a tree with no `.git`, the test skips. The exception is when
  `GITHUB_ACTIONS` is `true`: then it fails, with a message naming the `fetch-depth: 0`
  requirement. A shallow repo is one where `git rev-parse --is-shallow-repository` prints
  `true`.

#### Scenario: Open convention issues listed

- **WHEN** the command file is read
- **THEN** Step 4 names #202, #203, #207 and #208

### Requirement: Paste-Ready HTML

The weekly-report module SHALL render `report.md` with `render_html(report_md_path)`, using
`markdown` with the `fenced_code` extension only.

- **Determinism.** The output is deterministic for a fixed `markdown` version, with no
  timestamp. CRLF input gives the same bytes as LF. The output starts with
  `<meta charset="utf-8">`.
- **Embedding.** Every Markdown image (including the `<…>` and `%20` forms) and every raw-HTML
  `<img>` SHALL be embedded as `data:image/png;base64,…`, when its path resolves, relative to
  the folder holding `report.md`, to a file inside that folder.
- **Image attributes.**
  - `width` = `round(px / dpi * 96)` as an integer. `px` is the IHDR width; `dpi` is
    `round(pixels_per_metre × 0.0254)` from the `pHYs` chunk.
  - `alt` = the file name.
- **Failures.** Each raises with a message containing the reference as written:
  - not PNG by magic bytes → `ValueError`;
  - no `pHYs` chunk → `ValueError`;
  - remote URL → `ValueError`;
  - escaping the folder → `ValueError`;
  - missing file → `FileNotFoundError`.
- Image syntax inside code spans or fenced code blocks stays text.
- A missing `markdown` package raises an `ImportError` naming the `dev` dependency group.

#### Scenario: Images embedded

- **GIVEN** `report.md` references `figures/a b.png` through `<…>`
- **WHEN** `render_html` runs from another working directory
- **THEN** the HTML has `src="data:image/png;base64,` plus the file's base64, `alt="a b.png"`,
  and no local `src`

#### Scenario: Raw img embedded

- **WHEN** `report.md` contains `<img src="figures/a.png">`
- **THEN** it is embedded

#### Scenario: Width from pHYs

- **WHEN** a 1301-px-wide PNG has a `pHYs` of 200 dpi
- **THEN** the output has `width="624"`

#### Scenario: Reused 150-dpi figure sized correctly

- **WHEN** a 975-px-wide PNG has a `pHYs` of 150 dpi
- **THEN** the output has `width="624"`

#### Scenario: Missing image

- **WHEN** a referenced PNG is missing
- **THEN** it raises a `FileNotFoundError` containing the reference

#### Scenario: Rejected references

- **WHEN** the reference is a `.jpg` file, a PNG-named non-PNG, an `https://` URL, `../x.png`,
  or a PNG without `pHYs`
- **THEN** it raises a `ValueError` containing the reference

#### Scenario: Code stays text

- **WHEN** `![](x.png)` appears in a code span or a fenced code block
- **THEN** it is not embedded and nothing is raised

#### Scenario: Golden output

- **WHEN** `render_html` runs on `tests/fixtures/weekly_report/good/`
- **THEN** its bytes equal the committed `good/report.html`

#### Scenario: Line endings

- **WHEN** the same report is written with LF and with CRLF at test time
- **THEN** the two outputs are byte-identical

#### Scenario: Non-ASCII survives

- **WHEN** `report.md` contains `–`, `R²` and `ν*`
- **THEN** they appear unchanged in the UTF-8 output

#### Scenario: Markdown missing

- **WHEN** `sys.modules["markdown"]` is set to `None` via `monkeypatch.setitem`
- **THEN** `render_html` raises an `ImportError` containing `dev`

### Requirement: Report Provenance Metadata

Each report folder SHALL contain `metadata.json`, written by
`build_metadata(folder, spec, *, now, repos, main_commit)`.

**Output format:** JSON with sorted keys, 2-space indent, `ensure_ascii=False`, UTF-8, LF line
endings and a trailing newline. It contains:

- `schema_version`: `1`; `report_date`; and `window` (`start`, `end`, `start_source`). The
  window is computed with `report_window(folder.resolve().parent, report_date)`. `folder.name`
  SHALL equal `report_date`.
- `generated_at`: `now` in UTC ISO-8601, ending `Z`. `now` must be aware.
- `repos.mosquito_cfd` and `repos.vault`, taken from `repos`. Each has a 40-hex `commit` and a
  `bool` `dirty`.
  - mosquito-cfd `dirty` follows `get_git_info`, which counts untracked files (#187).
  - vault `dirty` counts tracked changes outside the report folder only.
  - The vault `commit` is HEAD when the metadata was written.
- `tool_versions`: `python`, `matplotlib`, `freetype`, `pillow`, `markdown`, `platform`.
- `references`: each has
  - `kind` (`merged_pr` | `open_pr` | `issue` | `vault_commit` | `run`);
  - `item_title`, matching a report `###` text;
  - `ref`;
  - `url`, required except for `vault_commit` and `run`;
  - `sources`, a non-empty list of `{repo: "mosquito-cfd" | "vault", path, commit}` entries with
    full commits.
- `excluded_prs`: each has `number`, `title`, `url`, and `reason` (`archive` | `docs-only` |
  `proposal`).
- `figures`: each has
  - `file`, relative to the report folder (e.g. `figures/a.png`);
  - `sha256`, `caption` and `dpi`;
  - `origin` (`reused` | `generated`);
  - `label_check`: `visual` for reused figures, `automated` for generated ones.

  A reused figure also has `source_repo` (only `mosquito-cfd`), `source_path` and a full
  `source_commit`, plus an optional `provisional_pr`. A generated figure also has `script`
  (under `scripts/`), `script_sha256`, and `inputs`, each a path plus a full `commit` or a
  `sha256`.
- **Supplied versus computed.** SPEC supplies every `figures` field. `sha256`, `script_sha256`
  and `dpi` are checked against the files. `tool_versions`, `generated_at`, `window` and `repos`
  are computed.

**Failures.** `build_metadata` SHALL raise a `ValueError` naming the field and the figure or
reference, and fill in no default, for each of:

- a missing field, or a value outside its enum;
- a short SHA, or a non-`bool` `dirty`;
- a naive `now`;
- a blank caption;
- an absolute or escaping `file` or `script` path;
- a missing figure or script file;
- a `sha256` or `script_sha256` mismatch, or a `dpi` that differs from the PNG's `pHYs` dpi;
- a `folder.name` that differs from `report_date`;
- an input with neither `commit` nor `sha256`;
- a `label_check` that does not match `origin`;
- a reused figure **without** `provisional_pr` for which either `source_commit` ≠
  `repos.mosquito_cfd.commit` or `repos.mosquito_cfd.commit` ≠ `main_commit`. Both checks apply
  only to such figures;
- a figure whose `provisional_pr` = N has a caption that does not start
  `Provisional (unmerged PR #N):`.

#### Scenario: Generated figure is reproducible from the folder

- **GIVEN** a tiny script in `tmp/scripts/` that reads a CSV and calls `save_report_figure`
- **WHEN** it is run with `sys.executable`, `build_metadata` is called, and the script is run
  again into a second folder, in a fresh subprocess with `MPLCONFIGDIR` set to a temporary
  directory and `MPLBACKEND=Agg`
- **THEN** the second PNG's sha256 equals the recorded one, and the recorded `tool_versions`
  equal the running interpreter's. A matching hash is promised only when `tool_versions` match.

#### Scenario: Short SHA rejected

- **WHEN** `repos.vault.commit` is `9005f62`
- **THEN** it raises a `ValueError` containing `repos.vault.commit`

#### Scenario: Non-bool dirty rejected

- **WHEN** `repos.vault.dirty` is `"false"` or `0`
- **THEN** it raises a `ValueError` containing `repos.vault.dirty`

#### Scenario: Caption-less figure rejected

- **WHEN** a figure caption is blank
- **THEN** it raises a `ValueError` containing the figure file

#### Scenario: Unhashed input rejected

- **WHEN** a generated figure's input has neither `commit` nor `sha256`
- **THEN** it raises a `ValueError` containing the figure file and the input path

#### Scenario: Off-main reuse rejected

- **WHEN** a reused figure has no `provisional_pr` and `repos.mosquito_cfd.commit` ≠
  `main_commit`
- **THEN** it raises a `ValueError` naming the figure

#### Scenario: Provisional caption enforced

- **WHEN** `provisional_pr` is 260 and the caption does not start
  `Provisional (unmerged PR #260):`
- **THEN** it raises a `ValueError` naming the figure

#### Scenario: Deterministic output

- **WHEN** it runs twice with the same inputs and `now`
- **THEN** both files are byte-identical

### Requirement: Report CLI

`scripts/weekly_report.py` SHALL expose `main(argv)`. It reads and writes UTF-8 explicitly on
every platform, never calls `gh` or the network, and exits nonzero on any error with a one-line
stderr message and no traceback.

**Subcommands:**

- `window --reports-dir DIR --date YYYY-MM-DD` prints `{"start", "end", "start_source"}`.
- `init --reports-dir DIR --date YYYY-MM-DD [--overwrite-draft]` creates
  `DIR/<date>/figures/` and `DIR/<date>/scripts/`. It prints `{"folder", "start", "end",
  "start_source"}`.
- `classify FILE|- [--start D --end D]` reads `gh … --json number,title,url,mergedAt,files`
  output.
  - It prints `{"included": [{number, title, url}], "excluded": [{number, title, url, reason}],
    "out_of_window": [number]}`.
  - With both bounds it filters with `in_window` on `mergedAt`. With exactly one bound it exits
    nonzero.
- `lint FOLDER SPEC.json` runs `lint_report` on `FOLDER/report.md`, read as `utf-8-sig`. It
  never reads or writes `metadata.json`.
- `render FOLDER` writes `FOLDER/report.html` as UTF-8 with `newline="\n"`.
- `metadata FOLDER SPEC.json [--repo PATH]` writes `FOLDER/metadata.json`:
  - the mosquito-cfd state comes from `get_git_info(PATH)`, where `PATH` defaults to the repo
    containing `scripts/`;
  - `main_commit` comes from `git -C PATH rev-parse origin/main`;
  - the vault state comes from `git -C FOLDER rev-parse --show-toplevel` and
    `git status --porcelain --untracked-files=no`, with the folder excluded.

**Rules:**

- `window` and `init` require `--reports-dir` and `--date`.
- `--date` is strict ISO `YYYY-MM-DD`.
- No default reports path appears in `src/` or `scripts/`.
- `SPEC.json` holds `report_date`, `references`, `excluded_prs` and `figures`. Everything else is
  computed.
- Each of these exits nonzero:
  - a `get_git_info` result with `error`, or without a `bool` `dirty` (the message names the
    repo);
  - a missing `origin/main` (the message names `origin/main` and the repo);
  - a FOLDER outside any git repo (the message names the folder);
  - a vault repo whose HEAD is unborn (the message names the vault).
- A failing `render` or `metadata` leaves no partial output file, and leaves any existing
  output file byte-unchanged. Each output is written to a temporary file in the same folder and
  moved into place with `os.replace`. On failure the temporary file is removed.

#### Scenario: Required reports dir

- **WHEN** `window --date 2026-12-07` is run without `--reports-dir`
- **THEN** it exits nonzero with a usage message

#### Scenario: Override directory

- **GIVEN** `GIT_CEILING_DIRECTORIES` is set to `tmp_path`
- **WHEN** `init --reports-dir <tmp_path>/reports --date 2026-12-07` is run
- **THEN** `<tmp_path>/reports/2026-12-07/figures/` exists and the printed window is
  `fallback_7d`

#### Scenario: Malformed date

- **WHEN** `--date 2026-13-01` or `--date 2026-12-7` is given
- **THEN** it exits nonzero with a one-line stderr message and no `Traceback`

#### Scenario: Malformed gh row

- **WHEN** a gh row lacks `files`
- **THEN** `classify` exits nonzero with a one-line stderr message

#### Scenario: Non-ASCII titles

- **WHEN** `classify` reads a row titled with `ω_peak`
- **THEN** it prints the title unchanged and exits 0

#### Scenario: Lint does not create metadata

- **WHEN** `lint` runs with a SPEC.json whose excluded PR appears in `report.md`
- **THEN** it exits nonzero, and `FOLDER/metadata.json` does not exist

#### Scenario: Never calls gh

- **GIVEN** a `PATH` that starts with a directory holding a `gh` shim (`gh.cmd` on Windows),
  which writes a sentinel file when run
- **WHEN** every subcommand runs
- **THEN** the sentinel file does not exist

#### Scenario: Failed render leaves no file

- **WHEN** `render` runs on a report that references a missing PNG
- **THEN** it exits nonzero, and `FOLDER/report.html` is absent, or byte-unchanged if it
  already existed

#### Scenario: Failed metadata leaves no file

- **WHEN** `metadata` runs with a figure `sha256` mismatch
- **THEN** it exits nonzero, and `FOLDER/metadata.json` is absent

#### Scenario: Missing origin/main

- **WHEN** `metadata` runs with `--repo` pointing at a temporary repo without
  `refs/remotes/origin/main`
- **THEN** it exits nonzero with a message containing `origin/main`

#### Scenario: One window bound

- **WHEN** `classify` gets `--start` without `--end`
- **THEN** it exits nonzero

### Requirement: Report Folder Layout and Re-runs

Each report SHALL be written to `<reports_dir>/<YYYY-MM-DD>/`, named for the meeting day.

- **Contents:** `report.md`, `report.html`, `figures/`, `scripts/` (one script per generated
  figure) and `metadata.json`.
- **Write order:** `lint`, then `render`, then `metadata`. This order is set by the command
  (prompt-level). The CLI does not enforce it. `metadata.json` is written last, after the lint
  passes.
- **Earlier folders.** Report folders without a committed `metadata.json` (including any made
  before this command existed) are ignored, so the first run falls back to 7 days.
- **A tracked folder.** A folder counts as tracked when either of these is non-empty:
  - `git -C <reports_dir> ls-files -- <date>` (the index);
  - `git -C <reports_dir> ls-tree -r --name-only HEAD -- <date>` (HEAD), skipped when HEAD is
    unborn.

  `init` first calls `repo_head_state` (see Report Window), with the same environment:
  - `no_repo` means untracked, and neither listing runs;
  - `unborn` runs only the index check;
  - a nonzero exit from either listing raises a `RuntimeError`, and `init` exits nonzero.

  Both pathspecs are relative to `reports_dir`, so neither takes the `rev-parse --show-prefix`
  prefix. The Vault Commit Gate's lists are the exception: they are relative to the repo root.

  "Tracked" (index or HEAD) is deliberately wider than Report Window's "committed" (HEAD only).
  The window counts only finished reports, while `init` must refuse anything git knows about.

  A folder outside any repo is untracked. A reverted report is in neither the index nor HEAD,
  so it counts as a draft. `init` SHALL refuse, exiting nonzero, when the date folder is
  tracked.
- **An untracked folder (a draft).** `init` refuses unless `--overwrite-draft` is given.
  - That flag deletes only the draft's `report.md`, `report.html` and `metadata.json`, and the
    contents of `figures/` and `scripts/`, then recreates the empty directories.
  - It prints any other file it found there and leaves it unchanged.
  - The command passes the flag only after the user confirms.
- `init --overwrite-draft` deletes nothing else. The command deletes files only by passing that
  flag after the user confirms, and never runs `rm` itself.

#### Scenario: Committed report is never overwritten

- **GIVEN** `2026-12-07/` is tracked in a temporary git repo
- **WHEN** `init` runs for that date, with or without `--overwrite-draft`
- **THEN** it exits nonzero and changes no file

#### Scenario: Draft refused without the flag

- **GIVEN** an untracked `2026-12-07/` draft
- **WHEN** `init` runs without `--overwrite-draft`
- **THEN** it exits nonzero and changes no file

#### Scenario: Draft cleared with the flag

- **GIVEN** an untracked `2026-12-07/` draft holding `metadata.json`, `figures/a.png` and an
  unlisted `notes.txt`
- **WHEN** `init --overwrite-draft` runs
- **THEN** `figures/` and `scripts/` are empty, `metadata.json` is gone, and `notes.txt` is
  byte-unchanged and named in the output

#### Scenario: Committed folder removed from the index is still tracked

- **GIVEN** `reports_dir` is a subdirectory of the repo root, and the committed `2026-12-07/`
  was removed with `git rm --cached -r`
- **WHEN** `init --overwrite-draft` runs
- **THEN** it exits nonzero and changes no file

#### Scenario: Draft cleared in an unborn repo

- **GIVEN** a repo with no commits and an untracked `2026-12-07/` draft
- **WHEN** `init --overwrite-draft` runs
- **THEN** it exits 0 and clears the draft

#### Scenario: Staged-only folder is tracked

- **GIVEN** `2026-12-07/report.md` is staged but not committed
- **WHEN** `init` runs for that date
- **THEN** it exits nonzero

### Requirement: Paste Check Before Approval

In Step 7 (Review gate), the `/weekly-report` command SHALL ask the user to check the paste
before asking for approval to commit:

1. Open `report.html` in a browser. The command prints its absolute path, together with a
   `file:///` link built with `Path.resolve().as_uri()`, so spaces are percent-encoded.
2. Press Ctrl+A, then Ctrl+C.
3. Paste into the subgroup Google Doc, or a scratch doc.
4. Confirm that the headings, PR links and every figure arrived, at a readable size.

The command SHALL record the user's answer in its summary. If the paste fails, the command
offers the fallback: paste the text, then drag in each PNG from `figures/`, named by its `alt`
text. It does not commit until the user has either confirmed the paste or chosen the fallback.

#### Scenario: Paste check comes before the commit OK

- **WHEN** the command file is read
- **THEN** Step 7 contains every paste-check anchor, and the "only after the user's explicit
  OK" commit anchor appears only in a later section

#### Scenario: Failed paste offers the fallback

- **WHEN** the user reports that the images did not arrive
- **THEN** the command gives the drag-in-each-PNG fallback, with the file names, and does not
  commit until the user has chosen it. This is runtime behaviour, covered only by the Step 7
  text pin.

### Requirement: Vault Commit Gate

The `/weekly-report` command SHALL commit the report only after the user's explicit OK on the
shown report. Paths are absolute and each is passed as a separate quoted argument. The steps, in
order:

1. Resolve `<root>` with `git -C <reports_dir> rev-parse --show-toplevel`. If that fails, stop
   and report, committing nothing. Every later git command runs as `git -C <root>`.
2. Stop if `git diff --cached --quiet` fails, and do not unstage the user's work.
3. Show `git branch --show-current`. Stop on a detached HEAD. A branch other than `main` needs
   the user's OK for that branch.
4. Before any `git add`, compare `git rev-parse HEAD` with `repos.vault.commit`.
   - If they differ, rerun `metadata` with the same SPEC.json, and tell the user "metadata
     refreshed, HEAD was <old>".
   - `report.md`, `report.html` and the figures are never changed after the OK. Only
     `metadata.json` is regenerated.
   - If the rerun fails, stop and commit nothing.
5. Run `git add -- <folder>`.
   - **Add failure.** If the add fails, unstage with `git rm -r --cached --quiet -- <folder>`
     (this works with an unborn HEAD), report, and stop.
   - **Expected set.** It is expressed relative to `<root>`: each entry is `<prefix><date>/`
     plus a folder-relative path, where `<prefix>` is
     `git -C <reports_dir> rev-parse --show-prefix`. The entries are:
     - `report.md`, `report.html` and `metadata.json`;
     - every `figures[].file`;
     - every `figures[].script` present in the metadata.
   - **Check.** `git diff --cached --name-only -z` (root-relative and NUL-terminated; drop the
     trailing empty field) SHALL list exactly the expected set.
   - **Difference.** On any difference, unstage the folder the same way, report the
     difference, and stop. A file missing from the list is reported as "ignored by the vault
     .gitignore" when `git check-ignore` matches it.
6. Run `git commit -m "weekly-report: <date>" -- <folder>`. If the commit fails:
   - unstage the folder the same way (a failure of that unstage is reported, not treated as a
     new stop condition);
   - report, and stop.
7. Check that `git show -z --name-only --format= HEAD` lists exactly the expected set. On any
   difference, do not reset or amend automatically. Print the commit SHA and offer an undo. The
   undo runs only after the user's explicit OK:
   - first, check that `git rev-parse HEAD` still equals the printed SHA, and stop if it does
     not;
   - `git reset --soft HEAD~1` normally;
   - `git update-ref -d HEAD` when the commit has no parent;
   - then `git rm -r --cached --quiet -- <folder>`, so the report is a draft again. A failure of
     this unstage is reported; the folder then stays staged, and the next run stops at step 2.

Never `git add -A`, `git push`, `--amend` or `--no-verify`. When the user rejects the report or asks for
revisions, the draft stays untracked, and the command does not delete it. These rules are
verified by CI text pins and by the acceptance run.

#### Scenario: Commit waits for OK

- **WHEN** the draft is complete
- **THEN** the command shows the report, its figures and the excluded-PR list, and stops

#### Scenario: Staged user work blocks the commit

- **WHEN** the vault index already holds staged changes
- **THEN** the command stops, reports them, and commits nothing

#### Scenario: Unexpected staged file blocks the commit

- **WHEN** `git add -- <folder>` stages a file outside the expected set
- **THEN** the command unstages the folder, reports the file, and commits nothing

#### Scenario: Wrong committed set is not auto-repaired

- **WHEN** step 7 finds a difference
- **THEN** the command prints the commit SHA and offers `git reset --soft HEAD~1` (or
  `git update-ref -d HEAD` for a parentless commit), then `git rm -r --cached`, running them only
  after an explicit OK

### Requirement: Port Issue Gate and Google Docs Prohibition

When a generated figure seems worth keeping in mosquito-cfd, the `/weekly-report` command SHALL
draft an issue. The draft names the vault script path, the `metadata.json` path and the figure,
and says the port follows the usual `/new-feature` TDD workflow. Its references use
`advances #N`, never a closing keyword. The command SHALL file the issue only after the user's
explicit OK. It SHALL NOT write to Google Docs.

#### Scenario: Port issue drafted, not filed

- **WHEN** a figure is proposed for porting
- **THEN** the issue body is shown, and `gh issue create` runs only after an explicit OK

### Requirement: CI-Enforced Command Structure

`tests/test_weekly_report_command.py` SHALL pin the text of `.claude/commands/weekly-report.md`.

**Section headings**, in order:

- `## Prerequisites`, `## Content rules`;
- `## Step 0: Confirm the meeting date and unrecorded runs`;
- `## Step 1: Window and folder`;
- `## Step 2: Collect`;
- `## Step 3: Classify PRs`;
- `## Step 4: Figures`;
- `## Step 5: Draft the report`;
- `## Step 6: Lint, render and metadata`;
- `## Step 7: Review gate`;
- `## Step 8: Vault commit gate`;
- `## Step 9: Port-issue gate`.

**Anchor matching.**
- **Sections.** A section runs from its heading to the next line that starts with `## `,
  ignoring lines inside fenced code blocks.
- **Matching.** Case-insensitive and whitespace-collapsed, after normalizing `’` to `'`.
- **Sentences** are split on `. `, `; ` (a dot or semicolon followed by whitespace) or a newline,
  so file names such as `report.md` stay whole. Sentence splitting is used only for gate anchors
  and the never-rule.
- **Gate anchors** are the "only after the user's explicit OK" sentences. A gate anchor matches
  only when its sentence has no `not`, `never` or `don't` before the anchor. The never-rule and
  Google-Docs anchors are exempt from this negation rule.

**Anchors:**

- the Report Content Rules anchors, in Content rules;
- the Report Sources question, in Step 0;
- `in_window`, `mergedAt`, `updatedAt`, `createdAt`, `closedAt` and `committer date`, in
  Step 2;
- `gh api --paginate`, in Step 3;
- the paste-check anchors `file:///`, `Ctrl+A`, `Ctrl+C`, "headings, PR links and every figure"
  and "drag in each PNG from `figures/`", in Step 7. Because the commit-OK anchor is pinned in
  Step 8, section order puts the paste check before the commit OK;
- `advances #N`, in Step 9;
- `git reset --soft HEAD~1`, `git update-ref -d HEAD` and `git rm -r --cached`, in Step 8;
- the Figure Lint rule names, the open convention issues, and the `origin/main` requirement, in
  Step 4;
- each numbered git command of the Vault Commit Gate, in Step 8;
- "only after the user's explicit OK", in Steps 8 and 9;
- the never-rule sentence, in Step 8. It begins with `Never`, names `git add -A`, `git push`,
  `--amend` and `--no-verify`, and is written on one line in the command file, so the sentence
  splitter keeps it whole;
- "never write to Google Docs", in Step 9.

`git add -A`, `git push`, `--amend` and `--no-verify` SHALL appear nowhere outside the never-rule
sentence. Step 1 SHALL contain a `--reports-dir` example.

#### Scenario: Deleted gate fails

- **WHEN** a synthetic document lacks the Step 8 OK sentence
- **THEN** the checker raises an `AssertionError` naming that anchor

#### Scenario: Moved gate fails

- **WHEN** the Step 8 OK sentence appears only in Step 7
- **THEN** the checker raises an `AssertionError` naming that anchor

#### Scenario: Negated gate fails

- **WHEN** Step 8 reads "Do not commit only after the user's explicit OK"
- **THEN** the checker raises an `AssertionError` naming that anchor

#### Scenario: Push outside the never-rule fails

- **WHEN** Step 8 says "`git push` the folder"
- **THEN** the checker raises an `AssertionError`

#### Scenario: Add-all outside the never-rule fails

- **WHEN** Step 5 says "run `git add -A`"
- **THEN** the checker raises an `AssertionError`

#### Scenario: Missing heading fails

- **WHEN** a synthetic document lacks `## Step 4: Figures`
- **THEN** the checker raises an `AssertionError` naming that heading, not a `KeyError`

### Requirement: Maintainer Path Stays Out of Code

The maintainer's reports path SHALL appear only in the command file's Step 1 example. A test
extracts the `--reports-dir` value from that example, then asserts the value appears in no file
under `src/` or `scripts/`.

#### Scenario: Path leak fails

- **WHEN** a file under `scripts/` contains the extracted path
- **THEN** the test fails, naming that file
