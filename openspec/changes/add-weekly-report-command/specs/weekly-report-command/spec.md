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
  - A claim over several configurations gives the worst case next to the mean. When the
    source gives only a range, the min–max range counts.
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
  species measured. The target species is *Anopheles coluzzii*; a value from another species
  (for example male *Culex quinquefasciatus* in Bomphrey et al. 2017) says so.
- **Notation.** τ for phase, φ₀, f*, α₀, ν*, λN for the penalty. Never φ for phase, never α for
  the penalty. The deck font has no `≈`, `≤`, `≥`, `→`, `≠`, `∝` or `∼`, and no subscript
  letters such as `ₚ`: write "about", "at most", "at least", "to", "differs from",
  "proportional to", and `Re_P`.
- **Slide length.** Each item becomes one item slide (plus one slide per figure), and its Why,
  Result and Conclusion appear on it verbatim. Each of these labels is at most 30 words, and
  the three together at most 70. An item title is at most 12 words, and a Next bullet at most
  15. The Also line has at most 4 parts, separated by `; `, of at most 20 words each. Cutting to
  these caps never drops a qualifier the Numbers rules require: the unit or `(–)` with its
  normalization, the baseline, the configurations, grid and split, the worst case, the seed
  count, and the GCI and convergence status, each where it applies, stay in the Result. If they
  do not fit, split the item (within the 5-item limit) or drop the number; never drop the
  qualifier. In plain terms and `**Defined:**` reach only the
  notes, so they never carry a qualifier.
- **Defined.** Every error or metric is defined in the item's `**Defined:**` line: what two things
  are compared, over what, divided by what, and how the result is summarised. When two numbers
  on nearby items are different measures, the line says so.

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
  - the notation list;
  - the slide-length rule (`30 words` and `70`);
  - the never-drop rule ("never drop the qualifier");
  - the species rule ("name the species measured");
  - the `≈` rule (`write "about", "at most", "at least"`);
  - the `**Defined:**` rule ("defined in the item's `**Defined:**` line").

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

#### Scenario: Example without its definition fails

- **WHEN** the same test removes the example's `**Defined:**` line
- **THEN** `lint_report` returns a definition problem (the worked example states Re_P, so it
  carries one)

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
   `**Why:**`, `**Result:**` and `**Conclusion:**`, in that order. They may be followed by
   `**In plain terms:**`, by `**Defined:**`, or by both in that order; each of the two is
   optional on its own. Each label occurs once per item, and no other `**…:**` label is
   allowed. A label's text is its single physical line. Besides the label
   lines, an item may contain only blank lines and image lines. An image line consists solely of
   one Markdown image, `![alt](path)` or `![alt](<path>)`; the path is percent-decoded. Any other
   non-blank line is a problem.
3. Optionally, one `**Also:**` line after the last item.
4. Last, a `## Next` heading followed by `- ` bullets.

**Rendered text and words.** The rendered text of a line is what the deck shows (Report Deck):
- a Markdown link `[text](url)` renders as its text, and an autolink `<https://…>` as its URL;
- the `*` of `*italic*` and the backticks of `` `code` `` are dropped.

`count_words(text) -> int` counts the whitespace-separated tokens of the rendered text, not
counting the `**Label:**` prefix. Every token counts, so `φ₀ = 19.5 deg` is 4 words.

**Image references.** `report_image_refs(report_md) -> list[str]` returns the path of every image
line, in order, as written and percent-decoded. `build_deck` uses the same function.

**Trigger text.** The `**Defined:**` trigger below is matched on the rendered text of Result,
Conclusion and In plain terms, with every link and autolink URL removed. So `%20` in a URL never
triggers it.

Items are named in problems by their `###` text. `lint_report` SHALL report each of these:

- any grammar violation (wrong title count, no items, missing `## Next`, a missing, duplicate,
  out-of-order or unknown label);
- more than 5 items;
- more than 3 Next bullets;
- a label, title, bullet or part over its Slide length cap (Report Content Rules), naming the item
  (or the bullet) and the count. Also parts are split at each `; ` outside a Markdown link or
  autolink, and an empty Also line is a problem;
- an item without a `**Defined:**` line whose trigger text contains an error, metric or
  definition-dependent quantity. This means any of:
  - case-sensitive
    `(?<![A-Za-z0-9])(?:(?:R²|R2|R\^2|r²|N?RMSE|nRMSE|MAE|MSE|MAPE|GCI)s?(?![A-Za-z0-9])|Re(?![A-Za-z0-9-]))`;
  - `\d\s?%` or `\d\s?×`;
  - case-insensitive
    `\b(?:skill|errors?(?![ -]bars?\b)|bias|deviations?|uncertaint(?:y|ies)(?! unknown)|correlations?|relative (?:difference|error))\b`;
- `![` anywhere except on an image line, and raw HTML: a match of
  `<(?:[A-Za-z][A-Za-z0-9-]*(?=[\s/>])|/|!)`. A match inside a code span, inside an image path in
  `<…>` on an image line, or opening an autolink `<http://…>` or `<https://…>` is not raw HTML.
  A `<` directly followed by ASCII letters and then whitespace, `/` or `>` reads as a tag, so
  `k<n and m` is written `k < n and m`;
- a figure referenced by more than one image line, comparing the resolved paths, so that
  `figures/a%20b.png`, `<figures/a b.png>` and `./figures/a b.png` are the same figure;
- a `references` URL that is not the target of a Markdown link inside the item whose `###` text
  equals its `item_title`;
- an `excluded_prs` PR, matched as `/pull/<n>` followed by a non-digit or the end of the text,
  anywhere in the report;
- a bare `http(s)://` URL that is neither a Markdown link target nor inside `<…>`;
- an item whose Result's trigger text (rendered, URLs removed) contains a glossary term, without
  an In plain terms line. Terms match case-sensitively on
  `(?<![A-Za-z0-9])(?:(R²|R2|R\^2|r²|GCI|CFL|RMSE)(?![A-Za-z0-9])|(Re)(?![A-Za-z0-9-]))`, so
  `Re_P` and `RMSE-based` match and `Re-ran` does not;
- a Result, Conclusion or In plain terms line containing `R²`, `R2`, `R^2`, `RMSE` or `skill`
  without `(?<!\w)(\d+)[- ]seeds?(?!\w)` on that line. A count N < 5 is accepted only inside
  parentheses, as `(N seed)` or `(N seeds)`;
- an image reference with no matching `figures[].file`, or a figure that is never referenced.
  Image references are collected from image lines only, by the same function `build_deck` uses
  (`report_image_refs`).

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

- **WHEN** a Result contains `Re_P = 120`, or `RMSE-based`, and the item has no In plain terms
  line
- **THEN** a glossary problem is returned

#### Scenario: Word caps

- **WHEN** a Result has 31 words, or Why + Result + Conclusion total 71 words, or an item title
  has 13 words, or a Next bullet has 16 words
- **THEN** a length problem naming the item (or the bullet) and the count is returned

#### Scenario: Word caps at the boundary

- **WHEN** a Result has exactly 30 words, the three labels total exactly 70 words, a title has 12
  words and a Next bullet has 15
- **THEN** no length problem is returned

#### Scenario: Link URLs are not words

- **WHEN** a Result of 30 rendered words also contains `[#231](https://github.com/x/y/pull/231)`
  in place of one of its words
- **THEN** no length problem is returned

#### Scenario: Also parts

- **WHEN** an Also line has 5 parts, a part of 21 words, or no text
- **THEN** a length problem is returned. A `; ` inside a link's text or an autolink does not split
  a part, and 4 parts of 20 words each pass

#### Scenario: Metric needs a definition

- **WHEN** a Result contains any of `RMSE`, `RMSEs`, `RMSE-based`, `GCI-limited`, `NRMSE`,
  `MAE`, `R²`, `GCI`, `Re_P`, `12%`, `12 %`, `1.31×`, `skill`, `error` or `relative difference`; or a Conclusion contains
  `error stays below 5 %`; or an In plain terms line contains `RMSE`; and the item has no
  `**Defined:**` line
- **THEN** a problem naming the item is returned. The same terms in the Why line only raise
  nothing (Why is not scanned)

#### Scenario: Not a metric

- **WHEN** a Result's only candidates are `error bars`, `error-bar`, `R2D2`, `Retrained`,
  `Re-ran`, `grid uncertainty unknown`, `[x](https://a.org/v2%20c)` and
  `<https://a.org/v2%20c>`
- **THEN** no definition problem is returned. With URL removal disabled, the autolink returns
  one; with the trigger run on raw Markdown, the link returns one (each URL holds `2%`)

#### Scenario: Definition present

- **WHEN** the same item has a `**Defined:**` line, with or without an In plain terms line
- **THEN** no definition problem is returned; a `**Defined:**` line before `**In plain terms:**`
  is an order problem

#### Scenario: Stray image syntax and raw HTML

- **WHEN** a Result line contains `![](figures/a.png)`, or the report contains
  `<img src="figures/a.png">`, `<br>`, `<!-- note -->`, or `<figures/a.png>` outside an image line
- **THEN** a problem is returned. These are not problems: `![](<figures/a b.png>)` on an image
  line, `<https://example.org>`, `<br>` inside a code span, `k < n and m` and `φ₀<α₀`;
  `k<n and m` is a problem

#### Scenario: Image line inside a fence

- **WHEN** an item holds a fenced code block whose content is `![](figures/a.png)`
- **THEN** `report_image_refs` does not return that path, and `lint_report` returns a grammar
  problem naming the item

#### Scenario: Figure referenced twice

- **WHEN** two image lines reference `figures/a b.png` as `figures/a%20b.png` and
  `<figures/a b.png>`
- **THEN** a problem naming `figures/a b.png` is returned

#### Scenario: Image references

- **WHEN** `report_image_refs` reads image lines `![a](figures/a.png)`, `![](<figures/a b.png>)`
  and `![](figures/c%20d.png)`
- **THEN** it returns `["figures/a.png", "figures/a b.png", "figures/c d.png"]`

#### Scenario: Word counting

- **WHEN** `count_words` reads `φ₀ = 19.5 deg`, and then a text holding an italic species name,
  the word `uses` and a code span `ns.cfl`
- **THEN** it returns 4 for each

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
    `mm$^4$`, `m²/s`, `mg`, `N`, `mN`, `μN`, `N·m`, `Pa`, `°C`, `GPU-h`, `h`, `cells` and `steps`.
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
- **Font.**
  - Every visible, non-empty text artist SHALL resolve, through
    `matplotlib.font_manager.findfont(artist.get_fontproperties(), fallback_to_default=False)`,
    to a file whose name starts with `STIXGeneral`, wherever it is installed.
  - A `ValueError` from `findfont` (an unknown family) is caught and reported as a problem naming
    the family.
  - The problem names the text and the file it resolved to.
  - When any text contains mathtext (`$…$`), `rcParams["mathtext.fontset"]` SHALL be `stix` at
    draw time.
- **Missing glyphs.** While the figure is drawn, `lint_figure` records warnings with
  `simplefilter("always")` and captures log records from the `matplotlib.mathtext` logger. Each
  of these is a problem that names the glyph, as `U+XXXX`:
  - a warning matching `Glyph \d+ .* missing from font`;
  - a mathtext record matching `does not have a glyph`.

  For example, `cmr10` has no en dash, STIXGeneral has no `₀` (write `$\phi_0$`), and no
  bundled STIX font has `⁴` (write `$^4$`).

The figure style is `REPORT_RC`:

- `font.family` = `["STIXGeneral"]`, `mathtext.fontset` = `stix`;
- `axes.formatter.use_mathtext` = `True` (tick labels are drawn through mathtext, so the minus
  sign is U+2212 from STIX), and `axes.unicode_minus` = `False`;
- `font.size` = 10.

`report_style()` is a context manager:

1. It registers every bundled `fonts/ttf/STIX*.ttf` file (STIXGeneral, STIXNonUnicode and the
   STIXSize sets) whose path is not already in `fontManager.ttflist`, with
   `font_manager.fontManager.addfont`.
2. It enters `matplotlib.rc_context(REPORT_RC)`, and restores `rcParams` on exit, including on an
   exception.

A report script creates its figure inside `with report_style():`.

`save_report_figure(fig, path, caption)` SHALL behave as follows:

- It lints and saves inside `report_style()`, so mathtext is drawn with the STIX set even when it
  is called outside the block (the figure itself must have been built inside it).
- It raises a `ValueError` listing every lint problem, and any existing file at `path` stays
  byte-identical.
- It raises a `ValueError` for a non-`.png` suffix.
- It raises a `FileNotFoundError` when the parent directory is missing.
- On success it saves with the Agg canvas at `REPORT_DPI = 200`, with
  `metadata={"Software": None}` and without `bbox_inches`, and returns the caption.

#### Scenario: Default font rejected

- **WHEN** a figure is created outside `report_style()`, so its labels use DejaVu Sans
- **THEN** a font problem naming the label and `DejaVuSans.ttf` is returned

#### Scenario: Unknown family is rejected

- **WHEN** a label's family is set to `NoSuchFont`
- **THEN** `lint_figure` returns a font problem naming `NoSuchFont`, and raises nothing

#### Scenario: Report style accepted

- **WHEN** a figure built inside `report_style()` uses `$\phi_0$`, an en dash,
  `$\mathcal{L}$` and `$\left(\frac{a}{b}\right)$` in its labels
- **THEN** no font or glyph problem is returned

#### Scenario: Stale font cache

- **WHEN** `fontManager.ttflist` is monkeypatched to drop every STIX entry and
  `fontManager._findfont_cached.cache_clear()` is called (and again at teardown), and then a
  figure is built inside `report_style()` with `$\mathcal{L}$ (–)` as a label
- **THEN** every text resolves to a `STIXGeneral` file, and no glyph problem or DejaVu file is
  reported

#### Scenario: System copy accepted

- **WHEN** the bundled STIX entries are dropped as above, and a copy of `STIXGeneral.ttf` under
  `tmp_path` is registered with `addfont` before `report_style()` is entered
- **THEN** a figure built inside the style returns no font problem, and its labels resolve to
  the `tmp_path` copy

#### Scenario: Registration does not grow

- **WHEN** `report_style()` is entered twice
- **THEN** `len(fontManager.ttflist)` after the second entry equals its length after the first

#### Scenario: Every unit draws

- **WHEN** each `REPORT_UNITS` member is drawn as a y-label unit inside `report_style()`
- **THEN** no glyph problem is returned

#### Scenario: Mathtext set enforced

- **WHEN** a figure built inside `report_style()` has a mathtext label, and `lint_figure` runs
  with `mathtext.fontset` set to `cm`
- **THEN** a font problem naming `mathtext.fontset` is returned

#### Scenario: Missing glyph fails

- **WHEN** a label inside `report_style()` contains `φ₀` as Unicode text; or a mathtext label
  `$x₀$ (–)`, which matplotlib reports only through the `matplotlib.mathtext` log; or a label
  with `FontProperties(fname=<bundled cmr10.ttf>)` contains `–`
- **THEN** a missing-glyph problem naming the glyph (`U+2080`, or the en dash) is returned, also
  when the caller has set `warnings.simplefilter("ignore")`; `lint_figure` returns it again on
  a second call with the same figure; the cmr10 case also returns a font problem naming
  `cmr10.ttf`; and `save_report_figure` writes no file

#### Scenario: Style restored

- **WHEN** an exception is raised inside `with report_style():`
- **THEN** `rcParams` equal their values from before the block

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

- **WHEN** labels are `CFL (–)`, `c_max (chords)` and `Second moment of area (mm$^4$)`, and legend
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

### Requirement: Report Deck

The module `mosquito_cfd.weekly_report_deck` SHALL build the meeting deck from `report.md` with
`build_deck(folder, spec, *, glyphs, window) -> bytes`, using python-pptx (dev group, imported
lazily; a missing package raises an `ImportError` naming the `dev` group).

- `folder` holds `report.md` and `figures/`; `report.md` is read as `utf-8-sig`, and CRLF or CR
  line endings are normalised to LF.
- `spec` is the SPEC dict.
- `glyphs` is the set of code points the deck font has (Deck Font and Checks).
- `window` is a `ReportWindow`. The CLI passes `report_window(folder.resolve().parent,
  report_date)`, the same call `build_metadata` makes, so the builder itself never runs git.

`write_report_deck(folder, spec, *, glyphs, window) -> Path`:

1. writes the bytes to a temporary file in `folder`;
2. runs `check_deck` on it, and raises a `ValueError` listing the problems if there are any;
3. moves it to `folder/report.pptx` with `os.replace`.

On any failure, including a `PermissionError` from `os.replace` while the deck is open in
PowerPoint, the temporary file is removed and an existing `report.pptx` stays byte-unchanged.

**Before building.** `build_deck` runs `lint_report` and raises a `ValueError` listing every
problem when the list is non-empty.

**Slides, in order:**

1. **Title.** The report's `## ` text, and below it
   `Window: <start> to <end>, Pacific time, end day excluded`.
2. **For each item, in order:**
   - an **item slide**. Its title is the rendered `###` text. Its one body shape holds three
     bullet paragraphs, `Why: …`, `Result: …` and `Conclusion: …`. Each starts with its label in
     bold, followed by the label's rendered text verbatim;
   - then one **figure slide** per image line of the item, in the order of the image lines,
     wherever they sit in the item. Each holds the rendered `###` text as its title, the PNG as
     the slide's only picture, and `figures[].caption` in a caption box with no bullet.
3. **Also this week**, only when there is an `**Also:**` line. One bullet per Also part.
4. **Next.** One bullet per `## Next` bullet.

**Inline Markdown.** Only these forms are rendered:
- `[text](url)` and `<https://…>` become hyperlinked runs;
- `*text*` becomes an italic run;
- `` `code` `` becomes an upright run without the backticks.

Every other character is literal. For example, `_` never makes italics, so `Re_P` stays `Re_P`.

**Layout.**
- The slide is 13.333 in × 7.5 in (12192000 × 6858000 EMU).
- The title box sits at (0.5 in, 0.3 in), 12.33 in × 1.2 in, at 32 pt, which holds two lines
  (a 12-word title).
- The body box sits at (0.5 in, 1.6 in), 12.33 in × 5.4 in, with bullets at 24 pt.
- On figure slides, the picture keeps the PNG's aspect ratio (IHDR width and height). It is as
  large as fits the area at (0.5 in, 1.5 in), 12.33 in × 4.9 in, and centred in it. The caption
  box sits at (0.5 in, 6.5 in), 12.33 in × 0.6 in, at 16 pt.
- The window line is 16 pt.
- Every offset and extent is an integer EMU.
- Text overflow cannot be measured without rendering. It is checked by the Deck Check preview,
  not in CI.

**Images.** An image line's path resolves relative to `folder` after percent-decoding, and SHALL
name a file inside `folder` whose first bytes are the PNG signature. Each failure raises with a
message containing the reference as written:
- a remote URL, an absolute path, or a path escaping the folder raises a `ValueError`;
- a non-PNG raises a `ValueError`;
- a missing file raises a `FileNotFoundError`.

#### Scenario: Slide order

- **WHEN** `build_deck` runs on a copy of `good/`
- **THEN** the slide kinds are title, item, item, figure, also, next. The figure slide follows the
  item whose image line references it

#### Scenario: Figures follow their item in order

- **WHEN** an item has two image lines, the first placed before `**Why:**`, and another report
  has `figures: []`
- **THEN** the first deck has two figure slides after that item slide, in image-line order, and
  the second deck has no figure slide

#### Scenario: No Also line, no Also slide

- **WHEN** the report has no `**Also:**` line
- **THEN** the deck has no Also slide

#### Scenario: Figure slides hold one picture and no bullets

- **WHEN** a figure slide is read
- **THEN** it has exactly one picture, no bulleted paragraph, no `p:timing`, and caption text equal
  to `figures[].caption`

#### Scenario: Picture fit

- **WHEN** a figure slide is built from a 3000 × 500 px PNG, and another from a 500 × 3000 px PNG
- **THEN** each picture lies inside the figure area, its aspect ratio matches the PNG's within
  1 EMU per side, and it is centred within 1 EMU

#### Scenario: Line endings and BOM

- **WHEN** the same report is written with LF, with CRLF, and with a leading BOM
- **THEN** `describe_deck` of the three decks is equal

#### Scenario: Inline Markdown

- **WHEN** a Result contains `[#231](https://github.com/x/y/pull/231)`, `*Anopheles coluzzii*`,
  `` `ns.cfl` `` and `Re_P`, and an item title contains `([#242](https://github.com/x/y/pull/242))`
- **THEN** the slide has a run `#231` hyperlinked to its URL, an italic run `Anopheles coluzzii`,
  an upright run `ns.cfl`, the literal text `Re_P`, and a title run `#242` hyperlinked to its URL

#### Scenario: Lint failure blocks the build

- **WHEN** `report.md` has a Result of 31 words
- **THEN** `build_deck` raises a `ValueError` containing the lint problem

#### Scenario: Image references rejected

- **WHEN** an image line references a missing PNG, `../x.png`, an `https://` URL, or a PNG-named
  non-PNG
- **THEN** `build_deck` raises the matching error containing the reference

#### Scenario: Failed write keeps the old deck

- **WHEN** `write_report_deck` fails on a build error, a `check_deck` problem, or an `os.replace`
  monkeypatched to raise `PermissionError`
- **THEN** an existing `report.pptx` is byte-unchanged and no temporary file is left in `folder`

#### Scenario: python-pptx missing

- **WHEN** `sys.modules["pptx"]` is set to `None` via `monkeypatch.setitem`
- **THEN** `build_deck` raises an `ImportError` containing `dev`

### Requirement: Deck Animation

On item, Also and Next slides, every bullet paragraph SHALL appear on its own click, in order:

- The slide's `p:timing` main sequence holds one click-triggered entrance per paragraph:
  `nodeType="clickEffect"`, `presetClass="entr"`, `presetID="1"` (Appear).
- Each entrance targets `p:spTgt spid` = the body shape's id, and `p:txEl/p:pRg` with `st` and
  `end` = the paragraph index.
- A `p:bldLst` holds one `p:bldP` with that `spid` and `build="p"`.
- Title and figure slides have no `p:timing`.

Animation is checked by `check_deck` (Deck Font and Checks).

#### Scenario: Every bullet is click-animated

- **WHEN** a maximal deck is built: 5 items, an Also line with 4 parts and 3 Next bullets
- **THEN** every item slide has 3 click entrances, the Also slide 4 and the Next slide 3, each in
  paragraph order on its body shape, plus a matching `bldP build="p"`

#### Scenario: Missing animation detected

- **WHEN** one `p:par` is removed from a built slide's `p:timing` XML, the file is re-saved, and
  `check_deck` runs on it
- **THEN** `check_deck` returns a problem naming that slide and paragraph

### Requirement: Deck Speaker Notes

Every slide of the deck SHALL have non-empty notes, laid out as plain-text blocks. Each block is a
heading line followed by its lines, and blocks are separated by one blank line. Markdown is
rendered to plain text, and a link is written as `text (url)`.

| Slide | Blocks, in order |
|---|---|
| Title | `WHAT TO SAY` (the window sentence, then the item titles numbered); `EXCLUDED PRS` (one line per `excluded_prs` entry, `#<n> <title>: <reason>, <url>`, or `None.`) |
| Item | `WHAT TO SAY` (`1. Why: …`, `2. Result: …`, `3. Conclusion: …`); `IN PLAIN TERMS`, only when that label is present; `THE ERROR, DEFINED`, only when `**Defined:**` is present; `SOURCES` (one line per `references` entry whose `item_title` is this item: `<kind> <ref>: <url>`, or, without a URL, each `sources` entry as `mosquito-cfd <path> @ <commit>`, or `vault @ <commit>` with no path) |
| Figure | `WHAT TO SAY` (the caption); `DETAILS IF ASKED` (`file`, `origin`, `sha256`; for a generated figure `script` and each input by file name and `commit` or `sha256`; for a reused figure `source_path` at `source_commit`, and `provisional_pr` when set) |
| Also | `WHAT TO SAY` (the parts numbered); `SOURCES` (each link or autolink in the Also line as `text: url`) |
| Next | `WHAT TO SAY` (the bullets numbered) |

The notes name no vault path: vault entries give only their commit, and figure inputs only
their file name.

#### Scenario: Notes on every slide

- **WHEN** the `good/` deck is read
- **THEN** every slide's notes are non-empty, and every reference URL of an item appears in that
  item slide's notes

#### Scenario: Optional blocks

- **WHEN** one item has In plain terms and `**Defined:**`, and another has neither
- **THEN** the first item's notes have `IN PLAIN TERMS` and `THE ERROR, DEFINED`, in that order,
  and the second's have neither heading

#### Scenario: Title notes

- **WHEN** SPEC.json has two `excluded_prs`, and another has none
- **THEN** the first title slide's notes list both under `EXCLUDED PRS`, and the second's read
  `None.`

#### Scenario: Sources without a URL

- **WHEN** an item's reference is a `run` with no `url`
- **THEN** its `SOURCES` line names each `sources` entry's repo, path and commit

#### Scenario: Figure details

- **WHEN** the deck has a generated figure, a reused figure, and a reused figure with
  `provisional_pr` 260
- **THEN** each figure slide's `DETAILS IF ASKED` names, respectively, the script and its inputs;
  `source_path` and `source_commit`; and those plus `provisional_pr 260`

### Requirement: Deck Determinism

`build_deck` SHALL return bytes that depend only on its inputs (`report.md`, the figures, `spec`
and `window`) and on the python-pptx, lxml, libxml2 and zlib versions:

- The core properties are set as follows:
  - `title` is the `## ` text;
  - `author`, `last_modified_by`, `comments`, `subject`, `keywords` and `category` are empty;
  - `revision` is 1;
  - `created` and `modified` are `report_date` at 00:00 UTC.
- The package is re-zipped in python-pptx's member order. Every member is a `ZipInfo` with
  `date_time` (1980, 1, 1, 0, 0, 0), `compress_type` `ZIP_DEFLATED`, `create_system` 0 and
  `external_attr` `0o600 << 16`, so the bytes do not depend on the clock or the platform.

#### Scenario: Deterministic bytes

- **WHEN** `build_deck` runs on the same inputs in two subprocesses with different
  `PYTHONHASHSEED` values
- **THEN** the two results are byte-identical

#### Scenario: Zip members and core properties

- **WHEN** a built deck is opened with `zipfile` and python-pptx
- **THEN** every member has the `date_time`, `compress_type`, `create_system` and `external_attr`
  above, and every listed core property has its listed value

### Requirement: Deck Font and Checks

The deck SHALL name `DECK_FONT = "STIX Two Text"` as the `a:latin` typeface of every run on every
slide. Notes keep the template font, because only the presenter sees them.

- **Glyph check.** Every character of slide text, including titles, the window line, bullets,
  captions, and Also and Next text, SHALL be in `glyphs`. Notes are not checked. Otherwise
  `build_deck` raises a `ValueError` naming the character, its code point and the slide. For
  `≈`, `≤` and `≥`, which STIX Two Text lacks, the message adds "write about, at most or at
  least".
- **`deck_font_glyphs(paths=None) -> frozenset[int]`.**
  - With `paths`, it reads those files.
  - Without `paths`, it scans `matplotlib.font_manager.findSystemFonts()` (a live scan, not the
    font cache) for files whose `FT2Font(path).family_name` is `STIX Two Text`. A file FreeType
    cannot read is skipped.
  - It returns the intersection of the files' charmaps, so a character must be in every style.
  - It raises a `LookupError` naming `STIX Two Text` and its install source, the stipub/stixfonts
    GitHub release named in the charmap fixture, when no file is found.
- **The charmap fixture.** `tests/fixtures/weekly_report/stix_two_text_charmap.json` holds:
  - `release` (the stipub/stixfonts tag) and `source_url`;
  - `files`: each file's `name` and `sha256`;
  - `freetype`: the FreeType version that read them;
  - `codepoints`: the sorted, unique intersection.

  `regenerate_charmap.py` beside it checks each downloaded file's sha256 before reading it with
  FT2Font, then writes the JSON with sorted keys, LF line endings and a trailing newline. CI
  never runs it.
- **`check_deck(path) -> list[str]`.** It reads a deck and returns every problem:
  - a bullet paragraph without exactly one click entrance (Deck Animation);
  - a missing `bldP`;
  - a slide with empty notes;
  - a run whose `a:latin` is not `DECK_FONT`;
  - an `a:off` or `a:ext` attribute that is not a non-negative integer;
  - a figure slide that does not have exactly one picture and no bullet.

  The integer check reads the XML, not python-pptx's parsed values.
- **`describe_deck(path) -> dict`.** For each slide it returns:
  - `kind`: `title` for the first slide, `next` for the last, `figure` for a slide with a
    picture, `also` for a slide titled `Also this week`, and `item` otherwise;
  - `title`, the bullet texts and the notes;
  - the animated paragraph indices in click order;
  - the picture count and each picture's sha256;
  - the set of `a:latin` typefaces and the set of font sizes.

  The golden fixture `good/deck.json` holds `describe_deck` of the `good/` deck.

#### Scenario: Golden structure

- **WHEN** `describe_deck` reads the deck built from a copy of `good/`, with the fixture
  charmap and a fixed `window`
- **THEN** it equals the committed `good/deck.json`, and `check_deck` returns `[]`

#### Scenario: Font on every run

- **WHEN** the `good/` deck is read
- **THEN** every slide run's `a:latin` typeface is `STIX Two Text`, and the sizes used are 32, 24
  and 16 pt

#### Scenario: Float coordinate detected

- **WHEN** one `a:off` attribute in a built slide's XML is changed to `x="1.5"` and the file is
  re-saved
- **THEN** `check_deck` returns a problem naming that slide

#### Scenario: Each check_deck rule detects

- **WHEN** a built deck is altered, one change per copy: its `bldLst` removed; its `bldP` given
  a wrong `spid`; one slide's notes emptied; one run's `a:latin` set to `Calibri`; a second
  picture added to a figure slide
- **THEN** `check_deck` returns a problem naming the slide for each copy, and `[]` for the
  unaltered deck

#### Scenario: Missing glyph fails the build

- **WHEN** `glyphs` lacks `₀` and the character appears in a Result, in an item title, in a
  caption, or in an Also part
- **THEN** `build_deck` raises a `ValueError` naming `₀`, `U+2080` and the slide; the same
  character only in In plain terms (notes) raises nothing

#### Scenario: Unsupported math symbol gets a hint

- **WHEN** a Result contains `≈` and `glyphs` is the fixture charmap
- **THEN** the `ValueError` contains `U+2248` and `about`

#### Scenario: STIX Two Text has the house notation

- **WHEN** the committed charmap fixture is loaded
- **THEN** it contains τ, φ, ₀, α, ν, *, λ, N, R, ², –, ×, μ, · and °; and its keys, sort order
  and sha256 entries are as listed

#### Scenario: Glyph intersection

- **WHEN** `deck_font_glyphs(paths=[STIXGeneral.ttf, STIXGeneralBol.ttf])` runs on matplotlib's
  bundled files
- **THEN** it returns exactly the intersection of the two charmaps, which differs from their union

#### Scenario: Deck font not installed

- **WHEN** `findSystemFonts` is monkeypatched to return only matplotlib's bundled
  `STIXGeneral.ttf` and a zero-byte `bad.ttf`, while `fontManager.ttflist` holds an entry
  named `STIX Two Text`
- **THEN** `deck_font_glyphs` raises a `LookupError` naming `STIX Two Text`, and nothing else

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
- `tool_versions`: `python`, `matplotlib`, `freetype`, `pillow`, `python_pptx`, `lxml`,
  `libxml2` (`lxml.etree.LIBXML_VERSION` joined with `.`), `zlib` (`zlib.ZLIB_RUNTIME_VERSION`),
  `deck_font` and `platform`. `deck_font` is the sorted, distinct name-ID-5 version strings of
  the `STIX Two Text` files the scan finds, joined with `; `, read from the (3, 1, 0x409, 5)
  record as UTF-16BE, or else the (1, 0, 0, 5) record as Latin-1; or `not installed`.
- `outputs`: `{"report.md": {"sha256"}, "report.pptx": {"sha256"}}`, hashed from the files in
  the folder. A deck hash match is promised only when `python_pptx`, `lxml`, `libxml2` and
  `zlib` match.
- `references`: each has
  - `kind` (`merged_pr` | `open_pr` | `issue` | `vault_commit` | `run`);
  - `item_title`, equal to the raw text of a report `###` line after `### ` (links included);
    the title line counts as inside its item;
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
- a missing figure or script file, or a missing `report.md` or `report.pptx`;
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

#### Scenario: Outputs hashed

- **WHEN** `build_metadata` runs on a folder holding `report.md` and `report.pptx`
- **THEN** `outputs` holds each file's sha256. With `report.pptx` removed it raises a
  `ValueError` containing `report.pptx`, and with `report.md` removed one containing `report.md`

#### Scenario: Tool versions

- **WHEN** `build_metadata` runs with `findSystemFonts` monkeypatched to return no STIX Two Text
  file
- **THEN** `tool_versions` has exactly the keys listed above, and `deck_font` is `not installed`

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
- `deck FOLDER SPEC.json [--glyph-font PATH ...]` writes `FOLDER/report.pptx` with
  `write_report_deck`:
  - `FOLDER`'s name SHALL equal `report_date`, as for `metadata`;
  - `window` is `report_window(FOLDER.resolve().parent, report_date)`;
  - `glyphs` is `deck_font_glyphs()`, or `deck_font_glyphs(paths=…)` when `--glyph-font` is
    given. The given files are read as they are, with no family check, as an intersection;
  - it prints `{"deck": <absolute path>, "uri": <file:/// link>}`;
  - it exits nonzero, naming the cause, when the lint fails (listing the problems), the deck font
    is not installed (naming `STIX Two Text`), a glyph is missing, `check_deck` finds a problem,
    or the file cannot be replaced (for example while it is open in PowerPoint).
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
- A failing `deck` or `metadata` leaves no partial output file, and leaves any existing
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
- **WHEN** every subcommand runs; `deck` runs in-process with `deck_font_glyphs`
  monkeypatched to the fixture charmap, so it reaches the build
- **THEN** the sentinel file does not exist

#### Scenario: Failed deck leaves no file

- **WHEN** `main()` runs `deck` in-process, with `deck_font_glyphs` monkeypatched to return the
  fixture charmap, on a report that references a missing PNG, on a report with lint problems,
  or with `os.replace` monkeypatched to raise `PermissionError`; or without the monkeypatch,
  with `--glyph-font` set to matplotlib's bundled `STIXGeneral.ttf`, which lacks the `₀` that
  `good/report.md` uses
- **THEN** it exits nonzero with a one-line stderr message and no `Traceback` that names the
  cause: the PNG reference, the lint problems, `report.pptx`, or `U+2080`; and
  `FOLDER/report.pptx` is absent, or byte-unchanged if it already existed

#### Scenario: Deck exits when the font is not installed

- **WHEN** `deck` runs in-process with `deck_font_glyphs` monkeypatched to raise its
  `LookupError`
- **THEN** it exits nonzero with a message naming `STIX Two Text`

#### Scenario: Deck written

- **WHEN** `main()` runs `deck` in-process on a copy of `good/` under `tmp_path` (with
  `GIT_CEILING_DIRECTORIES` set), with `deck_font_glyphs` monkeypatched, on the module object
  the CLI calls, to return the fixture charmap. CI has no STIX Two Text, so the subprocess smoke
  run does not include `deck`
- **THEN** it exits 0, prints the path and a percent-encoded `file:///` link for a folder whose
  path has a space, and `check_deck` of the file returns `[]`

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

- **Contents:** `report.md`, `report.pptx`, `figures/`, `scripts/` (one script per generated
  figure) and `metadata.json`.
- **Write order:** `lint`, then `deck`, then `metadata`. This order is set by the command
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
  - That flag deletes only the draft's `report.md`, `report.pptx` and `metadata.json`, and the
    contents of `figures/` and `scripts/`, then recreates the empty directories.
  - It prints any other file it found there, for example a `report.html`, and leaves it
    unchanged.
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

- **GIVEN** an untracked `2026-12-07/` draft holding `metadata.json`, `report.pptx`,
  `figures/a.png`, an unlisted `notes.txt` and a leftover `report.html`
- **WHEN** `init --overwrite-draft` runs
- **THEN** `figures/` and `scripts/` are empty, `metadata.json` and `report.pptx` are gone, and
  `notes.txt` and `report.html` are byte-unchanged and named in the output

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

### Requirement: Deck Check Before Approval

The `/weekly-report` command SHALL check the deck in Step 7 (Review gate), before asking for
approval to commit:

1. **Preview, on Windows with PowerPoint.**
   - Open the deck through PowerPoint COM: `Presentations.Open(path, $true, $false, $false)`.
     A repair prompt, or a failure to open, is a problem.
   - For each slide, check that `Slides(i).TimeLine.MainSequence.Count` equals its bullet count,
     and that each effect j has `Timing.TriggerType` 1 (on click) and `Paragraph` j.
   - Export each slide with `Slides(i).Export(png, "PNG", 1920, 1080)` into a scratch folder,
     never the report folder.
   - Look at every image for text overflow, overlap and unreadable figures.
   - Fix any problem by revising `report.md` or the figure, then rerun Step 6.
   - Without PowerPoint, say that the preview was skipped.
2. **Ask the user to check the deck.**
   - Print the absolute path of `report.pptx` and its `file:///` link, built with
     `Path.resolve().as_uri()` so that spaces are percent-encoded.
   - Ask the user to open it, run Slide Show from the first slide, and confirm that:
     - each bullet appears on its own click;
     - every slide has speaker notes;
     - every figure is readable on its own slide;
     - the text shows in STIX Two Text, not a substitute font.

The command SHALL record the user's answer in its summary. If the check fails, the command revises
and rebuilds. It does not commit until the user has confirmed the deck check.

#### Scenario: Deck check comes before the commit OK

- **WHEN** the command file is read
- **THEN** Step 7 contains every deck-check anchor, and the "only after the user's explicit OK"
  commit anchor appears only in a later section

#### Scenario: Failed deck check is revised, not committed

- **WHEN** the user reports a bullet that does not animate, or a missing note
- **THEN** the command revises and reruns Step 6, and does not commit. This is runtime
  behaviour, covered only by the Step 7 text pin

### Requirement: Vault Commit Gate

The `/weekly-report` command SHALL commit the report only after the user's explicit OK on the
shown report and deck, given after the user has confirmed the deck check (Deck Check Before
Approval). Paths are absolute and each is passed as a separate quoted argument. The steps, in
order:

1. Resolve `<root>` with `git -C <reports_dir> rev-parse --show-toplevel`. If that fails, stop
   and report, committing nothing. Every later git command runs as `git -C <root>`.
2. Stop if `git diff --cached --quiet` fails, and do not unstage the user's work.
3. Show `git branch --show-current`. Stop on a detached HEAD. A branch other than `main` needs
   the user's OK for that branch.
4. Before any `git add`, compare `git rev-parse HEAD` with `repos.vault.commit`.
   - If they differ, rerun `metadata` with the same SPEC.json, and tell the user "metadata
     refreshed, HEAD was <old>".
   - `report.md`, `report.pptx` and the figures are never changed after the OK. Only
     `metadata.json` is regenerated.
   - If the rerun fails, stop and commit nothing.
   - If the rerun's `window` differs from the window in the `metadata.json` being replaced, stop
     and commit nothing. The deck shows the old window, so it must be rebuilt and checked again.
5. Run `git add -- <folder>`.
   - **Add failure.** If the add fails, unstage with `git rm -r --cached --quiet -- <folder>`
     (this works with an unborn HEAD), report, and stop.
   - **Expected set.** It is expressed relative to `<root>`: each entry is `<prefix><date>/`
     plus a folder-relative path, where `<prefix>` is
     `git -C <reports_dir> rev-parse --show-prefix`. The entries are:
     - `report.md`, `report.pptx` and `metadata.json`;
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
- **THEN** the command shows the report, its figures, the excluded-PR list and the deck's path
  and `file:///` link, and stops until the deck check is confirmed and the OK given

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

### Requirement: Port Issue Gate and No Google Writes

When a generated figure seems worth keeping in mosquito-cfd, the `/weekly-report` command SHALL
draft an issue. The draft names the vault script path, the `metadata.json` path and the figure,
and says the port follows the usual `/new-feature` TDD workflow. Its references use
`advances #N`, never a closing keyword. The command SHALL file the issue only after the user's
explicit OK.

The command SHALL NOT write to Google Docs or Google Drive. After the commit it tells the user to
drag `report.pptx` into their Drive talk folder and paste the deck's link into the subgroup
Google Doc.

#### Scenario: Port issue drafted, not filed

- **WHEN** a figure is proposed for porting
- **THEN** the issue body is shown, and `gh issue create` runs only after an explicit OK

#### Scenario: Deck handed to the user, not uploaded

- **WHEN** the vault commit succeeds
- **THEN** the command tells the user to drag `report.pptx` into Drive and paste its link, and
  calls no Google Docs or Drive tool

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
- `## Step 6: Lint, deck and metadata`;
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
  only when its sentence has no `not`, `never` or `don't` before the anchor. The never-rule,
  Google-Docs and deck-check anchors are exempt from this negation rule.

**Anchors:**

- the Report Content Rules anchors, in Content rules;
- the Report Sources question, in Step 0;
- `in_window`, `mergedAt`, `updatedAt`, `createdAt`, `closedAt` and `committer date`, in
  Step 2;
- `gh api --paginate`, in Step 3;
- the deck-check anchors, in Step 7:
  - `file:///`, `Slides(i).Export`, `MainSequence.Count`, `TriggerType`, "scratch folder",
    "preview was skipped";
  - "Slide Show", "each bullet appears on its own click", "speaker notes", "readable on its own
    slide", "STIX Two Text";
  - "until the user has confirmed the deck check".

  Because the commit-OK anchor is pinned in Step 8, section order puts the deck check before the
  commit OK;
- `scripts/weekly_report.py deck`, in Step 6;
- `report.pptx` in the expected set, and "deck check", in Step 8; and the step-4 window check
  ("rebuilt and checked again"), in Step 8;
- `STIX Two Text`, `python-pptx`, in Prerequisites;
- `report_style()`, in Step 4;
- `**Defined:**`, in Step 5;
- `advances #N`, in Step 9;
- `git reset --soft HEAD~1`, `git update-ref -d HEAD` and `git rm -r --cached`, in Step 8;
- the Figure Lint rule names, the open convention issues, and the `origin/main` requirement, in
  Step 4;
- each numbered git command of the Vault Commit Gate, in Step 8;
- "only after the user's explicit OK", in Steps 8 and 9;
- the never-rule sentence, in Step 8. It begins with `Never`, names `git add -A`, `git push`,
  `--amend` and `--no-verify`, and is written on one line in the command file, so the sentence
  splitter keeps it whole;
- "never write to Google Docs or Google Drive" and "drag `report.pptx`", in Step 9.

`git add -A`, `git push`, `--amend` and `--no-verify` SHALL appear nowhere outside the never-rule
sentence. Step 1 SHALL contain a `--reports-dir` example. The patterns `report.html`,
`weekly_report.py render`, `import markdown` and `markdown>=` SHALL appear nowhere in the
command file, and it SHALL name no Google Docs or Google Drive tool (an `mcp__` name containing
`Google`).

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

#### Scenario: Deleted deck-check anchor fails

- **WHEN** a synthetic document's Step 7 lacks "until the user has confirmed the deck check", or
  its Step 8 expected set lacks `report.pptx`
- **THEN** the checker raises an `AssertionError` naming that anchor

#### Scenario: Retired output or Google tool fails

- **WHEN** a synthetic document mentions `report.html`, runs `weekly_report.py render`, or names
  `mcp__claude_ai_Google_Drive__create_file`
- **THEN** the checker raises an `AssertionError`

### Requirement: Maintainer Path Stays Out of Code

The maintainer's reports path SHALL appear only in the command file's Step 1 example. A test
extracts the `--reports-dir` value from that example, then asserts the value appears in no file
under `src/` or `scripts/`.

#### Scenario: Path leak fails

- **WHEN** a file under `scripts/` contains the extracted path
- **THEN** the test fails, naming that file
