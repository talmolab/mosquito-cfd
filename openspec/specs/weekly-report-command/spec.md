# weekly-report-command Specification

## Purpose
TBD - created by archiving change add-weekly-report-command. Update Purpose after archive.
## Requirements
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
- **Mosquito claims.** No line of an item, no figure and no caption says anything about real
  mosquito flight unless the values are mapped like-for-like through
  `docs/mosquito-flight-scale.md`. A claim made at a
  matched Re states that the reduced frequency k is not matched. Real-flight lines name the
  species measured. The target species is *Anopheles coluzzii*; a value from another species
  (for example male *Culex quinquefasciatus* in Bomphrey et al. 2017) says so.
- **Notation.** τ for phase, φ₀, f*, α₀, ν*, λN for the penalty. Never φ for phase, never α for
  the penalty. On a slide these are math (`$\phi_0$`, `$f^*$`); in the notes they are text.
  Calibri has no `∝` or `∼`: write "proportional to" and "about", or put them in math.
- **Math on slides.** Every variable, subscript or equation on a slide is written in `$…$`
  (for example `$\mathrm{Re}_P = 118.6$`), and a number that belongs to a symbol goes inside
  the math with it. Inside `$…$` only ASCII is allowed: write `^\circ` for °, `\pm` for ±, `^2`
  for ², `\mu` for μ, `\times` for ×, `\approx` for ≈, `\leq` for ≤, `-` for −, and `\phi`,
  `\nu`, `\alpha` and so on for Greek letters. Keep an en-dash range outside the math
  (`$\mathrm{Re}_P$ 42.6–90.5`), because `-` inside math is a minus sign. An item whose key or
  panel holds a number needs a scope line. A slide line never shows `_` or `^` as text. Titles use
  words, not symbols ("Reynolds number"), and hold no `$`. A line with math holds no link; put
  links in the title's link group. The notes labels (Why, Result, Conclusion, In plain terms,
  Defined) hold no `$` and write symbols as text, for example `Re_P`.
- **Every symbol is defined.** Every symbol on a slide is defined in the item's `**Terms:**` line,
  which becomes the item's definitions slide, shown just before the item slide. Each entry is
  the symbol in `$…$` followed by its meaning in words, with its unit where it has one
  (`$\phi_0$ stroke half-amplitude, quoted in degrees`), or a term and its meaning (`slip wall: the flow
  slides along the wall but not through it`). A symbol used inside a meaning is defined too. An
  equation goes on the definitions slide (`**Equation:**`), never on the item slide. A symbol
  used on several items is defined on each item's definitions slide, so a pair of slides can be
  copied into a lab-meeting deck on its own. A symbol is never written as plain text on a slide
  line: no Greek letter and no Unicode subscript or superscript outside `$…$`, so the check
  sees every symbol. The rule covers the slide's text lines; labels inside a figure are checked
  by Figure Lint and by eye at the deck check.
- **Item slide and definitions slide.** The item slide shows the claim title, its PR links, the
  figure, the key line, up to 2 panel sentences, and the scope line. The definitions slide shows
  the equation, if any, and the Terms entries. Everything else (Why, Result, Conclusion, In plain
  terms, Defined) goes in the notes. Every item has a figure: first look for an image the item's
  own PRs added or changed (from Step 3's file list, which it already fetched, paginated, not
  `gh pr view --json files`, which stops at 100 files), then for a repo figure on `origin/main`
  that its sources name, and only then generate one from data in hand. A found figure is a reused
  figure: the Reused Figure Policy, the provisional-PR rule and the mosquito-claims rule apply to
  it and to its caption, as they do to a generated one. An item may go without a figure only
  through a SPEC `no_figure` entry giving the reason; the review gate lists every such reason.
- **Panel sentences.** Each panel part is one full sentence that a CFD scientist outside this
  project can follow without the notes: it says what was measured, what it is compared with, and
  what that means. No shorthand. Not "half-amplitude about 19.5°, below our φ₀ grid", but the
  two sentences "Bomphrey et al. 2017 measured a 39° peak-to-peak stroke in male *Culex
  quinquefasciatus*." and "Halved, that is a half-amplitude of 19.5°, below our smallest stroke
  half-amplitude, `$\phi_0 = 35^\circ$`.", with φ₀ defined in Terms. φ₀ names our configuration
  parameter only, never a measured value from another species.
- **Items and Also.** A PR that reports a result (a measured number, or a figure of data) is an
  item, not an Also part. The Also line is for tooling, provenance, refactors and process. With
  more than 5 result PRs, merge related ones into one item, or ask the user which go to Also.
- **Click builds.** The slides reveal their lines one click at a time, in reading order, so the
  viewer sees one new line at a time. The drafter does not write builds; the plan sets them
  (Slide Plan).
- **Slide length.** The claim title is at most 12 words, the key line at most 10, each panel
  part 6 to 20 words, each Terms entry at most 14 words (at most 8 entries, one line each), the
  scope line at most 15, and a Next bullet at most 15. The Also line has at most 4 parts,
  separated by `; `, of at most 20 words each. Why, Result and Conclusion are each at most 30
  words, and the three together at most 70, so each item is said in about 20 seconds.
- **Numbers on the slide.** Every number in the key, panel and scope lines also appears, with
  the same sign, digits and exponent, in the Result or the Conclusion, where the Numbers rules
  bind it. The slide is copied into lab-meeting decks without its notes, so the scope line says
  what the slide's numbers hold for: the configurations, the grid and the split, and, where they
  apply, the seed count (`N seeds`), the baseline, and the GCI or "grid uncertainty unknown". A
  slide line about real flight names the species. Cutting to the caps never drops a qualifier
  the Numbers rules require: the unit or `(–)` with its normalization, the baseline, the
  configurations, grid and split, the worst case, the seed count, and the GCI and convergence
  status, each where it applies, stay in the Result. If they do not fit, split the item (within
  the 5-item limit) or drop the number; never drop the qualifier.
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
  - the math rule ("never shows `_` or `^` as text");
  - the figure rule ("Every item has a figure");
  - the definitions rule ("Every symbol on a slide is defined in the item's `**Terms:**` line");
  - the panel rule ("one full sentence that a CFD scientist outside this project can follow");
  - the Also rule ("The Also line is for tooling, provenance, refactors and process");
  - the slide-length rule (`30 words` and `70`);
  - the ASCII-math rule ("only ASCII is allowed");
  - the slide-number rule ("also appears, with the same sign, digits and exponent");
  - the slide-scope rule ("copied into lab-meeting decks without its notes");
  - the never-drop rule ("never drop the qualifier");
  - the species rule ("name the species measured");
  - the `**Defined:**` rule ("defined in the item's `**Defined:**` line").

#### Scenario: Worked example passes the lint

- **GIVEN** the first fenced block inside `## Content rules`, which is the worked example
- **WHEN** it is wrapped as `## Example` + block + `## Next` + `- x`
- **AND** it is linted with a SPEC whose `references` are the block's link URLs (kind
  `merged_pr`, with `item_title` set to the block's `###` text), whose `figures` and
  `excluded_prs` are empty, and whose `no_figure` names the block's item (the example has no
  image file to point at)
- **THEN** `lint_report` returns `[]`

#### Scenario: Example without its Terms line fails

- **WHEN** the same test removes the example's `**Terms:**` line
- **THEN** `lint_report` returns a terms problem (the example's key holds math)

#### Scenario: Example without its plain-terms line fails

- **WHEN** the same test removes the example's In plain terms line
- **THEN** `lint_report` returns a glossary problem naming the example's item (not merely a
  non-empty list, so a wrong `no_figure` in the test's SPEC cannot make it pass)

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
  recorded in a PR or issue? Give the run_metadata.json paths." A file that is not in either
  repo (for example on the cluster share or a lab machine) is copied into the report folder as
  `runs/<name>.json` and cited from there (Report Provenance Metadata).

Every `gh pr list` and `gh issue list` call passes `--limit` (`gh` returns 30 items without
it), and the command checks each count is below its limit, raising it and collecting again
when one reaches it.

Every source becomes a `references` entry (see Report Provenance Metadata).

#### Scenario: Step 0 asks about unrecorded runs

- **WHEN** the command file is read
- **THEN** Step 0 contains that question

#### Scenario: Collection is window-filtered

- **WHEN** the command file is read
- **THEN** Step 2 names `in_window`, `mergedAt`, `updatedAt`, `createdAt`, `closedAt` and
  `committer date`, and every `gh pr list` or `gh issue list` line there has `--limit`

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
2. One or more items, each a `### <title>` heading. The title is the claim, optionally followed
   by a **link group**: ` (` then one or more Markdown links separated by `, `, then `)` at the
   end of the line. The claim is the title without its link group.

   Within an item, label lines come in this order:
   - **slide labels:** `**Key:**` (required), `**Panel:**`, `**Scope:**`, `**Equation:**`,
     `**Terms:**` (each optional, except that `**Terms:**` is required when any slide label of
     the item holds a math span, and `**Equation:**` requires `**Terms:**`). Key, Panel and
     Scope are drawn on the item slide; Equation and Terms on its definitions slide;
   - **notes labels:** `**Why:**`, `**Result:**` and `**Conclusion:**` (required), then
     `**In plain terms:**` and `**Defined:**` (each optional).

   Each label occurs once per item, and no other `**…:**` label is allowed. A label's text is
   its single physical line. Besides the label lines, an item may contain only blank lines and at
   most one image line, anywhere in the item. An image line consists solely of one Markdown
   image, `![alt](path)` or `![alt](<path>)`; the path is percent-decoded. Any other non-blank
   line is a problem.
3. Optionally, one `**Also:**` line after the last item.
4. Last, a `## Next` heading followed by one or more `- ` bullets.

No line may hold a character a slide cannot hold: U+0000–U+0008, U+000B–U+001F, U+007F–U+009F
(DEL and the C1 controls, U+0085 among them), U+2028, U+2029, a lone surrogate, U+FFFE or
U+FFFF (a tab is allowed). XML 1.0 has no place for most of these, so they would make the
deck's XML not well formed; the rest (carriage return, DEL, C1 and the separators) are refused
by policy. The same rule applies to every string in the SPEC, keys included, because the
captions, reasons, excluded PRs and references reach the deck and its notes: each such
character is a `spec:` problem naming its path (`figures[0].caption`) and code point.

**Rendered text and words.** The rendered text of a line is what the slide plan carries (Slide
Plan):
- a Markdown link `[text](url)` renders as its text, and an autolink `<https://…>` as its URL;
- the `*` of `*italic*` and the backticks of `` `code` `` are dropped;
- a math span `$…$` stays as written, with its dollars.

`count_words(text) -> int` counts the whitespace-separated tokens of the rendered text, not
counting the `**Label:**` prefix. Every token that holds a visible character (a letter, digit,
symbol or punctuation mark: Unicode category L, N, S or P) counts, so `φ₀ = 19.5 deg` is 4
words and `$\mathrm{Re}_P = 118.6$` is 3, while a token made only of format characters (U+200B,
U+200D, U+200E, U+2060, U+FEFF, U+00AD, U+180E), spaces, combining marks or the blank-looking
letters and symbols (the Hangul fillers U+115F, U+1160, U+3164 and U+FFA0, the braille blank
U+2800 and U+FFFC) counts for nothing: such text draws nothing on a slide. A title is counted without its link group.

**Math spans.** A math span is the text between an unescaped `$` and the next unescaped `$` on
the same line (`\$` is a literal dollar). A slide label with an odd number of unescaped `$`
is a problem; titles and the notes labels refuse any `$` (below). The report's `## ` title is
not drawn on the deck (the deck shows the project title) and gets no math checks.

**Slide numbers.** `slide_numbers(text) -> list[str]` returns the numbers of the rendered text,
with sign and exponent, as normalised strings that are compared exactly. In order:

1. The `*` of italics and the backticks of code spans are dropped (outside math spans), so
   `−*1.2*` and `` −`1.2` `` read `-1.2`. U+2212 becomes `-`, `×` becomes `\times`, `·` becomes `\cdot`, `{,}` becomes `,`. Inside
   each math span, `{-}` and `{+}` (spaces allowed) become the bare sign, and a sign followed by
   spaces, `\,`, `\;`, `\:`, `\!`, `\ `, `\/`, `\>`, `~`, `\thinspace`, `\medspace`,
   `\thickspace`, `\enspace`, `\quad`, `\qquad` or `{}` and then a digit loses that gap, unless the text before the sign, with that
   same spacing at its end set aside, ends in a letter, digit, `.`, `)`, `]`, `}`, `|`, a prime
   `'`, a factorial `!` or `\%` (an operand, so the sign is a subtraction) that is not the end of a relation or
   operator command (`\approx`, `\sim`, `\le`, `\geq`, `\ne`, `\lt`, `\gt`, `\times`,
   `\cdot`, `\pm`, `\to` and the like), of a command that takes an argument (a font or
   accent command, `\text`, `\operatorname`, `\frac`, `\sqrt`, `\left`, `\right` or a
   function command) or of an opening delimiter (`\left|`, `\left.`, `\left\|`, `\lvert`,
   `\lVert`, `\langle`; a bare `|` counts as an operand); so `$C_L = - 1.2$`, `$C_L = {-}1.2$`,
   `$C_L = \mathrm{-}\,1.2$`, `$\left| - 1.2 \right|$`,
   `$C_L \approx -\,1.2$`, `$C_L = \quad - 1.2$` and `$x \lt - 3$` read `-1.2` and `-3`,
   while `$a - 1.2$`, `$a\,-\,1.2$`, `$a \quad - 1.2$` and `$k' - 1.2$` read `1.2`. Outside math a sign is kept only when it touches
   the digit; the lint refuses a spaced one (below). Then link
   text and autolinks are removed (so `[#231](url)` and `<https://…/pull/231>` give no number); `\,`, `\;`, `\!` and
   `\ ` become a space.
2. Powers of ten become e-notation, the exponent written without `+`, spaces or leading zeros:
   a number followed by `\times` or `\cdot` and `10^{n}` or `10^n` becomes `<number>e<n>`; a bare
   `10^{n}` or `10^n` becomes `1e<n>`; `e-04` and `E-04` become `e-4`. Here `n` is an optionally
   signed digit run, and `^-3` is one unit.
3. Every other subscript or superscript is removed: `_{…}`, `^{…}`, and `_` or `^` followed by an
   optionally signed digit run or by one letter.
4. Every LaTeX command name (`\[A-Za-z]+`), brace and `$` becomes a space, so `\mathbf{0.91}`,
   `{0.988}` and `\approx118.6` expose their numbers.
5. A digit group, 1–3 digits followed by one or more groups of `,`, U+2009 or U+202F and
   exactly 3 digits, not preceded by a digit, `.` or `,` and not followed by a digit or `,`, is
   joined into one number: `1,101` and `1 101` (thin space) become `1101`.
6. A number is `\d+(?:\.\d+)?(?:e-?\d+)?` or `\.\d+(?:e-?\d+)?` (written with a leading
   `0`, so `.7` gives `0.7`) not preceded by a letter, digit or `.`, with a leading
   `-` kept when the `-` is not preceded by a letter or digit (so `3-4` gives `3` and `4`, and
   `= -0.5` gives `-0.5`); a leading `+` is dropped.

Known answers:

| Text | `slide_numbers` |
|---|---|
| `$C_{F,z} = -0.5$`, `−0.5` | `["-0.5"]` |
| `+0.5` | `["0.5"]` |
| `$5\times10^{-4}$`, `$5 \times 10^{-4}$`, `$5\cdot10^{-4}$`, `5×10^-4`, `5e-4`, `5E-04` | `["5e-4"]` |
| `$10^{-3}$`, `10^-3`, `$\nu = 10^{-3}$` | `["1e-3"]` |
| `$\mathbf{0.91}$`, `$k = {0.91}$`, `$\mathrm{Re}_P \approx0.91$` | `["0.91"]` |
| `$\frac{1}{2}$` | `["1", "2"]` |
| `$r_2$`, `$r_{2}$`, `$x^2$`, `$x^{-2}$`, `$x_{1,2}$` | `[]` |
| `42.6–90.5` | `["42.6", "90.5"]` |
| `3-4 seeds` | `["3", "4"]` |
| `[#231](https://github.com/x/y/pull/231)`, `<https://github.com/x/y/pull/231>` | `[]` |
| `118.60` | `["118.60"]` (which does not match `118.6`) |
| `1,101`, `1 101` (U+2009), `$1{,}101$`, `1101` | `["1101"]` |
| `1,2`, `1, 101`, `1,1010` | `["1", "2"]`, `["1", "101"]`, `["1", "1010"]` |
| `.7`, `$C_L = .7$`; `−.5`, `-.5` | `["0.7"]`; `["-0.5"]` |
| `v1.2.3` | `[]` |
| `$C_L = - 1.2$`, `$C_L = {-}1.2$`, `$C_L = -\,1.2$`, `$C_L \approx - 1.2$`, `$(-\,1.2)$` | `["-1.2"]` |
| `$C_L = \quad - 1.2$`, `$C_L = -~1.2$`, `$C_L \geqslant - 1.2$`, `*−1.2*`, `−*1.2*`, `` −`1.2` `` | `["-1.2"]` |
| `$a - 1.2$`, `$2 - 1.2$` | `["1.2"]`, `["2", "1.2"]` |
| `$a \quad - 1.2$`, `$n! - 1.2$`, `$x. - 1.2$` | `["1.2"]` |

**Terms entries.** The Terms line is split into entries at each `; ` outside a math span or a
code span. An empty entry (for example from a trailing `; `) is a problem. An entry is either:
- a **symbol entry**: it starts with a math span, followed by at least one word; or
- a **term entry**: `<term>: <meaning>`, split at the first `: ` outside a code span. The term
  holds no `$` and no link, and the meaning holds at least one word.

The **head** of a symbol entry is the first atom (below) of its first math span; a symbol entry
whose first math span has no atom is a problem. The head of a term entry is the term,
lower-cased.

**Symbol atoms.** `math_symbols(span) -> list[str]` returns the symbols of one math span, in
order, each in one canonical form, so that the same symbol written two ways compares equal. It
reads the span in four steps.

1. **Tokens.** The span is read left to right into tokens:
   - a command: `\` and a run of ASCII letters, or `\` and one other character;
   - a group `{…}` (balanced);
   - `_`, `^` or `'`;
   - an ASCII letter;
   - a number (a digit run, with an optional `.` and digit run);
   - any other single character.

   Whitespace only separates tokens and is then dropped, so `\Phi r_2` is `\Phi`, `r`, `_`,
   `2`, and `\Phir` is one (unknown) command. `\,`, `\;`, `\!` and `\ ` are dropped.
2. **Rewrites.** Before atoms are read:
   - `\text{…}` and `\operatorname{…}` become `\mathrm{…}`;
   - `\boldsymbol{…}` becomes `\mathbf{…}`;
   - `\overline{…}` becomes `\bar{…}`;
   - `\left` and `\right` are dropped.
3. **Commands.** Every command after the rewrites is one of:
   - a **Greek or letter command**: `\alpha` … `\omega`, `\Gamma` … `\Omega`, `\varphi`,
     `\vartheta`, `\varepsilon`, `\ell`;
   - a **font command**: `\mathrm`, `\mathbf`, `\mathit`;
   - an **accent**: `\bar`, `\hat`, `\tilde`, `\dot`, `\ddot`, `\vec`;
   - a **non-symbol**, which is never an atom: `\pi`, `\times`, `\cdot`, `\approx`, `\sim`,
     `\propto`, `\leq`, `\geq`, `\neq`, `\pm`, `\mp`, `\frac`, `\sqrt`, `\circ`, `\prime`,
     `\infty`, `\partial`, `\nabla`, `\sum`, `\int`, `\to`, `\%`, `\sin`, `\cos`, `\tan`,
     `\exp`, `\log`, `\ln`, `\max`, `\min`, `\ldots`, `\cdots`, `\quad`.

   Any other command, including `\mathsf`, `\mathcal`, `\mathbb` and `\mathtt`, is a terms
   problem naming the item and the command. The check fails closed: an unknown command is never
   skipped.
4. **Atoms.** An atom is a **base** with an optional subscript and superscript, in either order:
   - **base**: a Greek or letter command; `\mathrm{L}`, `\mathbf{L}` or `\mathit{L}` with `L`
     one or more ASCII letters (any other font argument, such as `\mathbf{F_x}`, is a terms
     problem); an accent with its argument, which is one letter or one Greek
     command (any other accent argument, such as `\hat{\mathbf{u}}`, is a terms problem); or one
     ASCII letter. `\Delta` or `\delta` directly followed by a base is one base with it.
   - **groups**: a group that is the argument of a font command, of an accent or of a subscript
     is part of that base or subscript. Every other group (the arguments of `\frac` and
     `\sqrt`, a bare `{…}`, and a superscript that is a power, below) is read again for atoms,
     recursively, so `$\frac{F}{q S}$` gives `F`, `q` and `S`.
   - **subscript**: `_` and the next token. Inside it, `\mathrm{…}` and `\text{…}` wrappers
     around letters are removed, as are spaces. `_{P}` and `_P` are the same subscript.
   - **superscript**: `^*`, `^\prime` and `'` are kept. A superscript of a number, of `-` and a
     number, or of `\circ` is a power or a degree sign and is dropped (`x^2` gives `x`), except
     that `R^2` and `r^2` with no subscript stay whole: the fit score is its own symbol, not the
     square of `R` (wing length). A slide that needs the square of the wing length writes
     `(R)^2`, where the power follows `)` and belongs to no atom. Any other superscript (`x^n`,
     `A^T`, `x^{1/2}`) is a power: it is dropped from the atom and read again for atoms, so
     `x^n` gives `x` and `n`, and `r_2^2` gives `r_2`. A superscript on a number or on `)`
     follows the same rule: a number, `-` and a number, or `\circ` is dropped, anything else is
     read again (`10^{n}` gives `n`).
   - **unit**: a `\mathrm{U}` whose letters are one of `m`, `mm`, `cm`, `s`, `ms`, `Hz`, `kHz`,
     `rad`, `deg`, `N`, `mN`, `Pa`, `kg`, `g`, `K`, `W`, `J`, `min`, `h`, `d` is a unit, not an
     atom, only when it directly follows a number, `\mu` after a number, or another unit (with
     `\,`, `\cdot`, `/` or a power between them). A `\mu` directly after a number and directly
     before such a unit is a unit prefix, not an atom. So `$2\,\mathrm{N}$` and
     `$40\,\mu\mathrm{m}$` have no atom, and `$\mathrm{N}$` alone is the atom `\mathrm{N}`.

   **Canonical form.** The base as written after the rewrites, with an accent's argument in
   braces (`\bar{c}`) and `\Delta` and its base separated by one space (`\Delta t`); then a
   subscript as `_X` when it is one character and `_{X}` otherwise (`r_2`, `C_{F,z}`,
   `u_{\infty}`); then a superscript as `^*`, `'` or `^2`.

Known answers:

| Span | `math_symbols` |
|---|---|
| `$\mathrm{Re}_P = 118.6$`, `$\mathrm{Re}_{P}$`, `$\text{Re}_P$`, `$\operatorname{Re}_{\mathrm{P}}$` | `["\mathrm{Re}_P"]` |
| `$k = \pi \bar{c} / (2 \Phi r_2)$`, `$k=\pi\bar c/(2\Phi r_{2})$` | `["k", "\bar{c}", "\Phi", "r_2"]` |
| `$\overline{c}$` | `["\bar{c}"]` |
| `$\nu^* = 0.115$`, `$\nu^{*}$` | `["\nu^*"]` |
| `$\phi_0 = 45^\circ$`, `$\phi_{0}$`, `$\phi_0=35^{\circ}$` | `["\phi_0"]` |
| `$\varphi$` | `["\varphi"]` |
| `$R^2 = 0.91$`, `$R^{2}$` | `["R^2"]` |
| `$R = 3\,\mathrm{mm}$` | `["R"]` |
| `$x^2 + y^{-1}$` | `["x", "y"]` |
| `$C_{F,z} = -0.5$`, `$C_{F, z}$` | `["C_{F,z}"]` |
| `$C_{\mathrm{L}}$`, `$C_L$` | `["C_L"]` |
| `$u_\infty$`, `$u_{\infty}$` | `["u_{\infty}"]` |
| `$\Delta t = 5\times10^{-4}\,\mathrm{s}$` | `["\Delta t"]` |
| `$\Delta\phi$` | `["\Delta \phi"]` |
| `$f'$`, `$f^\prime$` | `["f'"]` |
| `$\mathbf{u}$`, `$\boldsymbol{u}$` | `["\mathbf{u}"]` |
| `$m_j \times g_k$` | `["m_j", "g_k"]` |
| `$\lambda N$` | `["\lambda", "N"]` |
| `$\ell$` | `["\ell"]` |
| `$N = 27$`, `$F = 2\,\mathrm{mN}$` | `["N"]`, `["F"]` |
| `$\mathrm{N}$`, `$\mathrm{g}$` | `["\mathrm{N}"]`, `["\mathrm{g}"]` |
| `$5\times10^{-4}$`, `$12\%$`, `$\mathbf{0.91}$`, `$\frac{1}{2}$`, `$\pi$` | `[]` |
| `$40\,\mu\mathrm{m}$`, `$200\,\mathrm{Hz}$`, `$3\,\mathrm{mm}^4$`, `$9.8\,\mathrm{m}\,\mathrm{s}^{-2}$` | `[]` |
| `$\frac{F}{q S}$`, `$\sqrt{q S}^{-1} F$` | `["F", "q", "S"]`, `["q", "S", "F"]` |
| `$k = \frac{\pi\bar{c}}{2\Phi r_2}$` | `["k", "\bar{c}", "\Phi", "r_2"]` |
| `$x^n$`, `$r_2^2$`, `$\rho U^2 (R)^2$` | `["x", "n"]`, `["r_2"]`, `["\rho", "U", "R"]` |
| `$\phi_0 \sin 2\pi\tau$`, `$c_{\max}$` | `["\phi_0", "\tau"]`, `["c_{\max}"]` |
| `$\Delta\mathrm{Re}$`, `$10^{n}$` | `["\Delta \mathrm{Re}"]`, `["n"]` |
| `$\mathsf{F}$`, `$\mathcal{L}$`, `$\foo$`, `$\hat{\mathbf{u}}$`, `$\mathbf{F_x}$` | a terms problem naming the command (or the accent or font command) |

**Symbol coverage.** Within each item, every atom of the Key, Panel, Scope and Equation math
spans, and every atom of the Terms entries other than each symbol entry's head, SHALL equal the
head of some symbol entry of the same item. A head defined twice in one item is a problem.
Coverage is per item: a head on another item's definitions slide does not count.

**Plain-text symbols.** A Greek letter (U+0370–U+03FF, U+1F00–U+1FFF, and the micro sign U+00B5)
or a Unicode subscript or superscript (U+00B2, U+00B3, U+00B9, U+2070–U+209F) outside every math
span and code span is a problem on a slide label line, in a title's claim, in an Also part and
in a Next bullet, naming the item (or the bullet) and the character, with the hint to write it
in `$…$`. The notes labels may hold them (`φ₀` in a Why line is fine).

**Image references.** `report_image_refs(report_md) -> list[str]` returns the path of every image
line, in order, as written and percent-decoded. `build_plan` uses the same function.

**Trigger text.** The `**Defined:**` trigger below is matched on the rendered text of Key,
Panel, Scope, Equation, Terms, Result, Conclusion and In plain terms, with every link and autolink URL removed,
and with math normalised, in order: `\mathrm{X}`, `\mathbf{X}` and `{X}` around a single letter
become `X`; `\,`, `\;`, `\!` and spaces inside `^{…}` are removed; `^{2}` becomes `^2`; `\%`
becomes `%`; `\times` becomes `×`, except in a power of ten (`\times 10^`); and `$` is removed.
So `%20` in a URL never triggers it, and `$12\%$`, `$12\,\%$`, `$12$%`, `1.31$\times$`,
`$R^{2}$`, `$\mathrm{R}^2$` and `$R^{\,2}$` do, while `$1.5\times10^{-5}$` alone does not.

**Seed metrics** are the matches of the case-insensitive
`(?<![A-Za-z0-9])(?:R²|R2|R\^2|r²|r\^2|N?RMSE|nRMSE|MAE|MSE|MAPE|skill)(?![A-Za-z0-9])` in the
normalised trigger text. A **seed count** is a match of `(?<!\w)(\d+)[- ]seeds?(?!\w)` with
N ≥ 5, or `(N seed)` or `(N seeds)` in parentheses for any N (a hyphen may stand for the space,
as in the bare form: `\((\d+)[- ]seeds?\)`).

Items are named in problems by their `###` text. `lint_report` SHALL report each of these:

- any grammar violation (wrong title count, no items, missing `## Next`, a `## Next` with no
  bullets, an empty Next bullet, a character a slide cannot hold (naming the line and the code
  point), a
  label with no words (named as empty), a title with no words in its claim (an empty claim), a
  link in a title's claim (it would be dropped from the slide; links go in the link group), a
  link with empty text anywhere (text with no visible character), a missing, duplicate,
  out-of-order or unknown label, `**Equation:**` without `**Terms:**`, a missing `**Terms:**`
  when a slide label holds math, a second image line in an item, a retired `**Symbols:**`
  label);
- **terms:** an empty Terms entry; a Terms entry that is neither a symbol entry nor a term
  entry; a symbol entry whose first math span has no atom; more than 8 entries; a link or
  autolink in the Terms line; an unknown command in a math span of a slide label line (Symbol
  atoms, step 3), naming the item and the command; an atom not covered (Symbol coverage), naming
  the item and the atom; a head defined twice in one item; a plain-text symbol (Plain-text
  symbols), naming the item (or the bullet) and the character. Problems in this group start with
  `terms:`;
- **figure:** an item without an image line that no SPEC `no_figure` entry names; a `no_figure`
  entry whose `item_title` matches no item, or matches an item that has an image line; a blank
  `reason`; two `no_figure` entries for one item. Problems in this group start with `figure:`,
  never with the word "math";
- more than 5 items;
- more than 3 Next bullets;
- a Panel with more than 2 parts, split at each `; ` outside a Markdown link, an autolink or a
  math span;
- a title, label, panel part, Terms entry, bullet or Also part over its Slide length cap
  (Report Content Rules), and a panel part under 6 words, naming the item (or the bullet) and the
  count. The Terms line as a whole has no cap; each entry has. Also parts are split at each `; `
  outside a Markdown link or autolink, and an empty Also line or Also part is a problem. In plain terms and
  `**Defined:**` have no cap;
- **math placement:**
  - a `$` in a title, in a Why, Result, Conclusion, In plain terms or Defined line, in an Also
    part or in a Next bullet;
  - an odd number of unescaped `$` on a slide label line;
  - a `_` or `^` outside every math span, link URL and code span on a slide label line, in a
    title's claim, in an Also part or in a Next bullet;
  - an Equation whose text is not exactly one math span;
  - a link or autolink on a slide label line that holds a math span (that line is drawn as an
    image, so the link could not be clicked);
  - an `*italic*` run on a slide label line that holds a math span, when the run holds anything
    but ASCII letters, `.` and spaces (it is drawn as `\mathit{…}`, where `'`, `-` and `#` would
    become a prime, a minus or a parse error);
- a math span that `check_math` (Math Lines) reports, naming the item and the span. This
  includes any non-ASCII character inside the span;
- a number from `slide_numbers` of the title's claim, Key, Panel or Scope, or of the Terms text
  outside its math spans, that is not in `slide_numbers` of the Result or the Conclusion, naming the item and the
  number. The math spans of Equation and Terms are not traced: their numbers are constants of a
  definition, such as the `2` of `2\Phi`. A citation year is not traced: four digits matching
  `et al\.,? \(?(\d{4})\)?`, as in `Bomphrey et al. 2017`, `et al., 2017` and
  `et al. (2017)`. A single-author citation is not exempt; its year goes in the Result too.
  A code span's numbers are traced (`` `ns.cfl: 0.6` `` gives `0.6`);
- an item whose claim (without its citation years), Key or Panel holds a number and that has no
  Scope;
- **signs:** outside code spans, in a claim, a label line, an Also part or a Next bullet, a
  dash that reads as a minus but that `slide_numbers` does not read as one: a U+2010, U+2011,
  U+2012, U+2013, U+FE63, U+FF0D, U+2796 or U+02D7 dash before a digit (or before `.` and a
  digit), with or without spaces between (here and below, a space is any space but a newline:
  U+0020, tab, U+00A0, U+2009, U+202F, U+2007, U+3000 and the like); or a U+2014 or
  U+FE58 dash directly before one (a spaced em dash is prose). A dash directly after a digit,
  or after a digit and one space, is a range (`42.6–90.5`, `42.6 – 90.5`).
  Also, refused by default, a `-` or U+2212 (and, in math, a `+`) that `slide_numbers` does
  not attach to the number after it, when a digit (or `.` and a digit) follows it with only
  non-content between: spaces (here a newline too), format characters, combining marks, the
  blank-looking characters, `*`, backticks, dollars (a math span's edge), braces, brackets,
  bars, and commands other than function commands. Outside math, the dashes above are
  refused the same way when their gap holds more than spaces (`falls to –$1.2$`); a U+2014 or
  U+FE58 dash with a space in its gap is prose (`the drift — $12$ seeds`). The text is read
  as `slide_numbers` reads
  it, with the italics and code markers of step 1 dropped. A sign is attached when it touches
  its digit, or when, inside one math span, only the math spacing of step 1 separates them
  (`{-}` and `{+}` count as the bare sign). Not refused:
  - in math, a sign after an operand as in step 1 (a subtraction: `$a - (1.2)$`,
    `$a -$ 1.2`);
  - outside math, a sign after a digit, or a digit and one space (a range:
    `42.6 - $90.5$`);
  - a sign before a function command: `\sin`, `\cos`, `\tan`, `\exp`, `\log`, `\ln`, `\max`,
    `\min` and `\sqrt` (`$-\ln 2$`, `$-\sqrt{2}$`, `$-\log_{10} 2$`), whose number is an
    argument, not a signed value. `\frac` is not one: `$-\frac{1}{2}$` is refused, and the
    message says to put the sign in the numerator, `$\frac{-1}{2}$`;
  - a sign inside a code span or a link or autolink URL.

  So `C_L = − 1.2`, `-$1.2$`, `$C_L = -$ $1.2$`, `$C_L = {-}{1.2}$`, `$-(1.2)$`,
  `$-\mathrm{1.2}$`, `−$\frac{1}{2}$`, `-$~1.2$` and a minus then U+034F and `1.2` are
  refused: each shows a minus that is not read. A minus sign touches its digit, and a
  subtraction goes inside one math span. The scan reads each character a bounded number of
  times, so its cost is linear in the length of the line. Problems in this group start with
  `numbers:`;
- a claim, label line, Also part or Next bullet holding a format character (Unicode category
  Cf: U+200B, U+00AD, U+2060, U+202E, U+FEFF and the like): it draws nothing, so it can hide
  the gap between a sign and its digit or reorder digits; a `grammar:` problem naming the
  place and the code point;
- an item whose Key, Panel, Scope, Equation or Terms holds a seed metric while none of Key,
  Panel and Scope holds a seed count. The item slide must state the seed count itself, because
  it is shown without its notes;
- an item without a `**Defined:**` line whose trigger text contains an error, metric or
  definition-dependent quantity. This means any of:
  - case-sensitive
    `(?<![A-Za-z0-9])(?:(?:R²|R2|R\^2|r²|N?RMSE|nRMSE|MAE|MSE|MAPE|GCI)s?(?![A-Za-z0-9])|Re(?![A-Za-z0-9-]))`;
  - `\d\s?%` or `\d\s?×`;
  - case-insensitive
    `\b(?:skill|errors?(?![ -]bars?\b)|bias|deviations?|uncertaint(?:y|ies)(?! unknown)|correlations?|relative (?:difference|error))\b`;
- `![` anywhere except on an image line, and raw HTML: a match of
  `<(?:[A-Za-z][A-Za-z0-9-]*(?=[\s/>])|/|!)`. A match inside a code span, inside an image path in
  `<…>` on an image line, inside a math span, or opening an autolink `<http://…>` or
  `<https://…>` is not raw HTML.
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
- a Result, Conclusion or In plain terms line holding a seed metric without a seed count on that
  line;
- an image reference with no matching `figures[].file`, or a figure that is never referenced.
  Image references are collected from image lines only, by the same function `build_plan` uses
  (`report_image_refs`).

#### Scenario: Excluded PR leaked into the report

- **WHEN** `excluded_prs` lists PR 250 and the report contains `…/pull/250)`
- **THEN** a problem naming PR 250 is returned

#### Scenario: Spec string a slide cannot hold

- **WHEN** a SPEC caption, `no_figure` reason, excluded-PR field, reference field, source path,
  `report_date` or key holds U+0007, U+001B, U+009F, U+FFFE or a lone surrogate
- **THEN** a `spec:` problem names the string's path and the code point; a tab, a newline and
  ordinary non-ASCII text such as `°` and `≈` give none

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

- **WHEN** a Result has 31 words, or Why + Result + Conclusion total 71 words, or a claim has 13
  words, or a Key has 11, a Panel part 21 or 5, a Terms entry 15, a Scope line 16, or a Next
  bullet 16
- **THEN** a length problem naming the item (or the bullet) and the count is returned

#### Scenario: Word caps at the boundary

- **WHEN** a Result has exactly 30 words, the three labels total exactly 70 words, a claim has 12
  words followed by a link group of three links, a Key has 10, the two Panel parts 20 and 6, each
  of eight Terms entries 14, the Scope line 15, and a Next bullet 15
- **THEN** no length problem is returned

#### Scenario: Title link group

- **WHEN** a title reads `Claim words ([#231](https://github.com/x/y/pull/231), [#242](https://github.com/x/y/pull/242))`,
  and another reads `Claim words [#231](https://github.com/x/y/pull/231)` (no parentheses)
- **THEN** the first title's claim is `Claim words` with two links; the second title's claim is
  the whole title, and the lint returns one problem: a link in its claim

#### Scenario: Claim numbers traced

- **WHEN** a title's claim reads `Lift peaks at 9.9` and neither the Result nor the Conclusion
  states 9.9, or the claim holds 9.9 and the item has no Scope
- **THEN** a `numbers:` problem naming the item's title and 9.9 is returned, or a problem that
  the item shows a number without a `**Scope:**` line; a citation year in the claim
  (`Bomphrey et al. 2017`) gives neither

#### Scenario: Dash read as a minus

- **WHEN** a Key reads `falls to –1.2` (U+2013), `falls to – 1.2`, `falls to ‑1.2` (U+2011),
  `falls to —1.2` (U+2014), `falls to $-$1.2`, `falls to $C_L = -$1.2`, `falls to - 1.2`,
  `falls to − 1.2` (U+2212 and a space), `falls to −` and a tab or U+3000 and `1.2`,
  `falls to − *1.2*`, `falls to -$1.2$`, `falls to $C_L = -\quad$1.2`,
  `falls to $C_L = -(1.2)$`, `falls to $C_L = -\mathrm{1.2}$`, `falls to $C_L = {-}{1.2}$`,
  `falls to $C_L = -$ $1.2$`, `falls to −$(1.2)$`, `falls to −$\frac{1}{2}$`,
  `falls to -$~1.2$`, `falls to -(1.2)`, `falls to −` and U+034F, U+FE0F or U+3164 and
  `1.2`, or `falls to –$1.2$`, `falls to – $1.2$`, `falls to —$1.2$` or
  `falls to –(1.2)`
- **THEN** a `numbers:` problem naming the item and the Key is returned, and for the fraction
  it says to put the sign in the numerator, `$\frac{-1}{2}$`; `42.6–90.5`,
  `42.6 – 90.5`, `42.6 - 90.5`, `42.6- 90.5`, `42.6-$90.5$`, `−1.2` (U+2212), `*−1.2*`,
  `` −`1.2` ``, `wait – then`, `wait - then`, `the drift — then 12 seeds`, `$C_L = -~1.2$`,
  `$C_L = {-} 1.2$`, `$a - (1.2)$`, `$a -$ 1.2`, `$\Delta G = -\ln 2$`, `$y = -\sin 30$`,
  `$-\sqrt{2}$`, `$-\log_{10} 2$`, `42.6–$90.5$`, `the drift — $12$ seeds` and a code span
  `` `sweep - 1` `` give none; each refused dash gives one problem; and
  `$C_L = \mathrm{-}\,1.2$` and `$\left| - 1.2 \right|$` read `-1.2`

#### Scenario: Invisible format character

- **WHEN** a Key reads `falls to −` U+200B `1.2`, or a claim, an Also part or a Next bullet
  holds U+200B, U+00AD, U+2060, U+200D, U+202E or U+FEFF
- **THEN** a `grammar:` problem naming the place, the code point and that the character is
  invisible is returned for each

#### Scenario: Empty parts that the deck cannot draw

- **WHEN** a label line has no words, a Next bullet is `- ` alone, `## Next` has no bullets, an
  Also part is empty (`a; ; b`), a line holds U+0007, a link has empty text (`[](url)`), a
  title has no claim, or any of these holds only invisible characters (U+200B, U+FEFF, U+00AD,
  the Hangul filler U+3164, the braille blank U+2800 and the like)
- **THEN** a problem naming the place is returned for each, so no such report reaches the deck
  helper

#### Scenario: Slide labels in order

- **WHEN** an item has no `**Key:**`; or `**Scope:**` before `**Panel:**`; or `**Terms:**`
  before `**Equation:**`; or `**Equation:**` without `**Terms:**`; or a Key with math and no
  `**Terms:**`; or a `**Symbols:**` line; or two image lines; or a Panel with 3 parts; or a Key
  holding `118.6` and no Scope
- **THEN** a problem naming the item is returned for each; a `; ` inside `$…$` does not split a
  Panel part

#### Scenario: Math placement

- **WHEN**, one location per case: a Key reads `Mosquito Re_P = 118.6`; a claim reads
  `Re_P lies beyond the corpus`; an Also part or a Next bullet holds `Re_P`; a title holds `$k$`;
  a Why, Result, Conclusion, In plain terms or Defined line, an Also part or a Next bullet
  holds `$k = 0.988$`; a Key has one `$`; an Equation reads `$k$ and $c$`; a Panel holds both
  `$k = 0.988$` and `[#231](https://github.com/x/y/pull/231)`
- **THEN** a math-placement problem naming the item (or the bullet) is returned for each. A Key
  `Mosquito $\mathrm{Re}_P = 118.6$`, a link URL holding `_`, a code span `` `ns.fixed_dt` `` in a
  Panel, `\$5` in a Panel, a Panel link on a line with no math, and `$x<y z$` in a Panel (not
  raw HTML) raise none

#### Scenario: Math that does not typeset

- **WHEN** a Panel holds `$\frac{a}{$`, an Equation holds `$x₀$`, or a Key holds
  `$\alpha_0 = 45°$`
- **THEN** a problem naming the item and the span is returned; the third names `U+00B0` and
  `^\circ`

#### Scenario: Slide numbers traced to the notes

- **WHEN** a Key reads `Mosquito $\mathrm{Re}_P = 118.6$, $k = 0.988$` and the Result states
  118.6 but not 0.988; or a Key shows `$C_{F,z} = -0.5$` and the Result states `+0.5`; or a Key
  shows `$5\times10^{-4}$` and the Result states `5e-3`; or a Key shows `118.6` and the Result
  states `118.60`
- **THEN** a problem naming the item and the number is returned for each; when the Conclusion
  states 0.988, the first case returns none. `slide_numbers` returns every row of the known-answer
  table

#### Scenario: Seed count on the slide

- **WHEN** a Key reads `Held-out $R^2 = 0.91$` and the Result states `R² = 0.91 over 5 seeds`,
  with no seed count on Key, Panel or Scope
- **THEN** a seeds problem naming the item is returned; with Scope `21 train, 6 held out,
  5 seeds`, no seeds problem is. A Key `Held-out $R^2 = 0.91$, 3 seeds` returns a seeds problem
  and with `(3 seeds)` none; Keys holding `$r^2 = 0.91$`, `$\mathrm{R}^2 = 0.91$`, `MAE 0.2`
  or `Skill 0.62` with no seed count each return one

#### Scenario: Symbol atoms

- **WHEN** `math_symbols` reads each span of the known-answer table
- **THEN** it returns the listed atoms, and for the last row `lint_report` returns a terms
  problem naming the command when the span is on a Key line

#### Scenario: Every symbol defined

- **WHEN** an item has Key `Mosquito $\mathrm{Re}_P = 118.6$, $k = 0.988$`, Equation
  `$k = \pi \bar{c} / (2 \Phi r_2)$`, and Terms
  `$\mathrm{Re}_{P}$ peak stroke speed at mid-span times maximum chord, over kinematic viscosity; $k$ reduced frequency; $\bar{c}$ mean chord; $\Phi$ total stroke angle, peak to peak, equal to $2\phi_0$ in radians; $r_2$ radius of gyration of the wing`
- **THEN** a terms problem naming the item and `\phi_0` is returned and no other; adding
  `; $\phi_0$ stroke half-amplitude, quoted in degrees` clears it. Removing the `$k$` entry
  returns a problem naming `k`; a second `$k$` entry returns a defined-twice problem. A second
  item whose Key holds `$k = 0.9$` and whose Terms lack `$k$` returns a problem naming that item
  and `k`, although the first item defines it. (In these last cases `\phi_0` is still reported
  too; the tests assert that the named problem is contained.)

#### Scenario: Terms entry forms

- **WHEN** a Terms line holds `slip wall: the flow slides along it but not through it`, and
  another holds `the flow slides along it`, `$k$`, `slip $k$: a term`, and an entry with a link
- **THEN** the first passes; each of the others returns a terms problem naming the item. A `; `
  inside a math span does not split an entry; a term entry `` `ns.cfl: 0.6`: the solver's CFL
  cap`` splits at the `: ` outside the code span; a trailing `; ` returns an empty-entry problem;
  an entry `$^\circ$ degrees` returns a no-atom problem; 9 entries return a count problem and 8
  pass

#### Scenario: Plain-text symbols

- **WHEN** a Key reads `Stroke φ₀ is 35 degrees`, a Panel holds `R² of 0.91`, a Scope holds
  `40 µm`, a claim holds `ν*`, or a Next bullet holds `φ₀`
- **THEN** a terms problem naming the item (or the bullet) and the character is returned for
  each; `$\phi_0$` on the Key, `φ₀` in a Why line, and `ν` inside a code span raise none

#### Scenario: Terms numbers traced

- **WHEN** a Terms entry reads `$N$ number of corpus configurations, 27 in all` and neither the
  Result nor the Conclusion states 27
- **THEN** a problem naming the item and `27` is returned; `$\Phi$ total stroke angle, equal to
  $2\phi_0$ in radians` raises none for its `2`, and `measured by Bomphrey et al. 2017` none for
  `2017`. A Terms entry `$R^2$ coefficient of determination` on an
  item with no seed count on Key, Panel or Scope returns a seeds problem

#### Scenario: Every item has a figure

- **WHEN** an item has no image line and SPEC has no `no_figure`; then SPEC's `no_figure` names
  it with reason `literature correction, nothing to plot`; then the reason is blank; then
  `no_figure` names an item that has an image line, or a title that matches no item
- **THEN** the first returns a figure problem naming the item; the second none; the third, fourth
  and fifth a figure problem naming the entry. Two `no_figure` entries for one item return a
  figure problem; every figure problem starts with `figure:` and holds no "math"

#### Scenario: Metric on the slide needs a definition

- **WHEN** a Key holds `Mosquito $\mathrm{Re}_P = 118.6$`, or a Panel holds `$12\%$`, `$12\,\%$`
  or `1.31$\times$ faster`, or a Scope holds `$R^{2}$` or `$\mathrm{R}^2$`, and the item has no
  `**Defined:**` line
- **THEN** a definition problem naming the item is returned for each; a Panel holding only
  `$\nu = 1.5\times10^{-5}$` returns none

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
    `twiny`, `sharex` or `sharey`, with or without `label_outer`): the label is on the figure,
    beside the axes that shares it.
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
    to a file whose name, lower-cased, starts with `REPORT_TEXT_FONT_FILE` (`calibri`), wherever
    it is installed. This accepts `calibri.ttf`, `calibrib.ttf`, `calibrii.ttf` and
    `calibriz.ttf`.
  - A `ValueError` from `findfont` (an unknown family) is caught and reported as a problem naming
    the family.
  - The problem names the text and the file it resolved to.
  - When any text contains mathtext (`$…$`), `rcParams["mathtext.fontset"]` SHALL be `cm` at
    draw time.
- **Tick numbers in Computer Modern** (the user's choice, 2026-12-08). The rule covers every
  visible tick label and every axis's visible offset text (`axis.offsetText`, for example
  `×10^{-5}` or `+1`). Such a text is **numeric** when, after removing `$`, every LaTeX command
  name, `{`, `}`, `^`, `%`, `×`, U+2212, `-`, `+`, `.` and spaces, what remains is non-empty and
  only digits (so `0.5`, `10^{-3}`, `2\times10^{-4}`, `−10^{2}`, `50%` and `+1` are numeric, and
  `lab`, `wing` and `beat 3` are not). A numeric text SHALL be a single math span with no
  `\mathdefault`; otherwise it is a problem naming the text, with the hint "write
  `$\mathrm{…}$`".

  matplotlib's own formatters write `$\mathdefault{…}$`, which draws in the text font, so
  `save_report_figure` first calls `apply_report_ticks(fig)`. On every axis (colorbar, twin and
  3-D z axes included), for the major and the minor formatter, it changes the class of a
  formatter whose exact type is `ScalarFormatter`, `LogFormatterSciNotation` or
  `PercentFormatter` to a subclass, keeping its state (power limits, offset, decimals). The
  subclass overrides `__call__` and `get_offset` to write `\mathrm{` in place of
  `\mathdefault{`, and wraps a `PercentFormatter` label as `$\mathrm{50\%}$`. Any other
  formatter that writes numbers (a `FuncFormatter`, `LogitFormatter`, `EngFormatter`) is left
  alone and fails the rule. Category labels and other words stay in the text font.
- **Missing glyphs.** While the figure is drawn, `lint_figure` records warnings with
  `simplefilter("always")` and captures log records from the `matplotlib.mathtext` logger. Each
  of these is a problem that names the glyph, as `U+XXXX`:
  - a warning matching `Glyph \d+ .* missing from font`;
  - a mathtext record matching `does not have a glyph`.

  For example, `cmr10` has no en dash as text, and the Computer Modern math set has no `₀`
  (write `$\phi_0$`).
- **No `_` or `^` as text.** A `_` or `^` outside every math span of a visible text is a
  problem naming the text: it would show as an underscore or caret, the look the user rejected
  (`Re_P`). Write the symbol in math (`$C_L$`, `mm$^4$`).
- **ASCII inside math.** A non-ASCII character inside a mathtext span is a problem naming it,
  with the same hints as `check_math` (Math Lines). Computer Modern's math fonts map some Latin-1
  characters to other glyphs without any warning: `$45°$` draws as "45γ", and `²`, `³`, `±` and
  `§` draw as other letters.

The figure style is built by `report_rc() -> dict` when `report_style()` is entered, so a test
that monkeypatches `REPORT_TEXT_FONT` changes it. It is modelled on the user's lab-meeting
figures (`prep_section4_assets.py`), with these deviations: 10 pt text instead of 13 (report
figures are at most 6.5 in wide), tick numbers in Computer Modern, and an explicit colour
cycle:

- `font.family` = `[REPORT_TEXT_FONT]` (`"Calibri"`), `mathtext.fontset` = `cm`;
- `axes.formatter.use_mathtext` = `True` (with `apply_report_ticks`, tick numbers are set in
  Computer Modern and the minus sign is U+2212 from `cmsy10`), and `axes.unicode_minus` =
  `False`;
- `font.size` = 10;
- the house look: white figure and axes background, top and right spines off, grid on below the
  data in `#E2E8F0` at 0.8 pt, axes edge `#64748B`, text and ticks `#1E293B`, no legend frame,
  bold left-aligned axes titles, and the colour cycle `#0E7490`, `#334155`, `#B45309`,
  `#C53030`, `#38BDF8`, `#7C2D12`.

`report_style()` is a context manager:

1. It registers every bundled `fonts/ttf/cm*.ttf` and `fonts/ttf/STIX*.ttf` file whose path is
   not already in `fontManager.ttflist`, with `font_manager.fontManager.addfont`, and clears
   `findfont`'s cache when it added any. A stale shared font cache on the maintainer's machine
   lists neither set, so without this the math would silently fall back to DejaVu Sans. (The
   STIX files are the `cm` set's fallback for symbols Computer Modern lacks.)
2. It enters `matplotlib.rc_context(report_rc())`, and restores `rcParams` on exit, including on
   an exception.

A report script creates its figure inside `with report_style():`. Calibri is not installed in CI
or in the Docker images; there a report figure fails the font rule, as intended.

**Test fonts.** Calibri is installed on the maintainer's machine and not in CI, so the tests
control it explicitly, and a test behaves the same in both places:
- an autouse `hide_calibri` fixture removes every `calibri*` entry from `fontManager.ttflist`
  and calls `fontManager._findfont_cached.cache_clear()` at setup and teardown, so Calibri
  never resolves in a test unless the test opts out;
- "the stand-in" monkeypatches `REPORT_TEXT_FONT` and `REPORT_TEXT_FONT_FILE` to `DejaVu Serif`
  and `dejavuserif`, a bundled font that is not matplotlib's default, so a figure or line that
  never applies the text font still fails. Because a stale shared font cache may not list the
  bundled `DejaVuSerif*.ttf` files (the maintainer's does not), the stand-in also registers any
  of them missing from `ttflist` and clears the `findfont` cache. Code reads both constants from
  the module at call time, never through `from … import`. A subprocess that draws a report
  figure in a test (the fixture's `lift.py`, the reproducibility `SCRIPT`) applies the same
  stand-in itself, since a monkeypatch does not reach it.

`save_report_figure(fig, path, caption)` SHALL behave as follows:

- It calls `apply_report_ticks(fig)`, then lints and saves inside `report_style()`, so mathtext
  is drawn with the `cm` set even when it is called outside the block (the figure itself must
  have been built inside it).
- It raises a `ValueError` listing every lint problem, and any existing file at `path` stays
  byte-identical.
- It raises a `ValueError` for a non-`.png` suffix.
- It raises a `FileNotFoundError` when the parent directory is missing.
- On success it saves with the Agg canvas at `REPORT_DPI = 200`, with
  `metadata={"Software": None}` and without `bbox_inches`, and returns the caption.

#### Scenario: Default font rejected

- **WHEN** a figure is created outside `report_style()`, so its labels use DejaVu Sans; once
  with the stand-in and once without
- **THEN** a font problem naming the label and `DejaVuSans.ttf` is returned both times

#### Scenario: Stand-in resolves on a stale cache

- **WHEN** `fontManager.ttflist` is filtered to drop every `DejaVuSerif*` entry and the stand-in
  is then applied
- **THEN** `findfont(FontProperties(family="DejaVu Serif"), fallback_to_default=False)` returns a
  bundled `DejaVuSerif` file

#### Scenario: Resolved file, not family name

- **WHEN** a `FontEntry` named `Calibri` whose file is the bundled `DejaVuSans.ttf` is inserted
  into `fontManager.ttflist` (cache cleared before and after), and a figure is built inside
  `report_style()` without the stand-in
- **THEN** a font problem naming `DejaVuSans.ttf` is returned

#### Scenario: Tick numbers in Computer Modern

- **WHEN**, with the stand-in, a figure with a linear y axis of decimal ticks with a `1e-5`
  offset, a log x axis with minor ticks, a percent axis and a colorbar is saved with
  `save_report_figure`; and other figures whose y axis uses a `FuncFormatter` returning `"0.5"`,
  a `FuncFormatter` returning `"$10^{-2}$"` (no `\mathrm`, but also no `\mathdefault`: accepted),
  or a `LogitFormatter`, are linted after `apply_report_ticks`
- **THEN** the first saves with every numeric tick label and offset text a math span without
  `\mathdefault`, its glyphs drawn only from `cm*` files (the `_get_font` spy; the decimal point
  comes from `cmmi10.ttf`), and the formatters keep their power limits; the `"0.5"` figure and
  the `LogitFormatter` figure return a tick problem with `$\mathrm{…}$`; the `$10^{-2}$` figure
  returns none; a categorical axis with labels `lab` and `wing` returns none

#### Scenario: Underscore or caret shown as text

- **WHEN** a label reads `lab-frame C_L (–)`, `Speed v_tip (m/s)` or `Area x^2 (mm)`; and
  others read `lab-frame $C_L$ (–)` and `Second moment (mm$^4$)`
- **THEN** each of the first three returns a problem naming the label and `'_' or '^'`; the
  last two return none

#### Scenario: Non-ASCII inside figure math

- **WHEN**, with the stand-in, a label reads `$\theta = 45°$ (deg)`
- **THEN** a problem naming `U+00B0` and `^\circ` is returned, although matplotlib reports no
  missing glyph

#### Scenario: Unknown family is rejected

- **WHEN** a label's family is set to `NoSuchFont`
- **THEN** `lint_figure` returns a font problem naming `NoSuchFont`, and raises nothing

#### Scenario: Report style accepted

- **WHEN**, with the stand-in, a figure built inside `report_style()` uses `$\phi_0$`, an en
  dash, `$\mathcal{L}$` and `$\left(\frac{a}{b}\right)$` in its labels
- **THEN** no font or glyph problem is returned

#### Scenario: Calibri accepted where installed

- **WHEN**, opting out of `hide_calibri`,
  `findfont(FontProperties(family="Calibri"), fallback_to_default=False)` succeeds (the
  maintainer's machine; skipped elsewhere), and a figure is built inside `report_style()`
  without the stand-in, with every `REPORT_UNITS` member drawn as a unit
- **THEN** no font or glyph problem is returned and every text resolves to a `calibri` file

#### Scenario: Stale font cache

- **WHEN**, with the stand-in, `fontManager.ttflist` is monkeypatched to drop every `cm*` and
  STIX entry and `fontManager._findfont_cached.cache_clear()` is called (and again at
  teardown), and then figures are built inside `report_style()` with `$\mathcal{L}$ (–)` and
  with `$\nexists$ (–)` as labels (Computer Modern lacks `\nexists`, so `cm` takes it from
  `STIXGeneral.ttf`)
- **THEN** a spy on `matplotlib._mathtext.TruetypeFonts._get_font` shows the math drawn from the
  bundled `cm*` files and `\nexists` from `STIXGeneral.ttf`, never DejaVu, and no glyph problem
  is reported. A mutant that registers only the `cm*` files fails this test

#### Scenario: Registration does not grow

- **WHEN** `report_style()` is entered twice
- **THEN** `len(fontManager.ttflist)` after the second entry equals its length after the first

#### Scenario: Every unit draws

- **WHEN**, with the stand-in, each `REPORT_UNITS` member is drawn as a y-label unit inside
  `report_style()`
- **THEN** no glyph problem is returned

#### Scenario: Mathtext set enforced

- **WHEN** a figure built inside `report_style()` has a mathtext label, and `lint_figure` runs
  with `mathtext.fontset` set to `stix`
- **THEN** a font problem naming `mathtext.fontset` is returned

#### Scenario: Missing glyph fails

- **WHEN**, with the stand-in, a mathtext label `$x₀$ (–)` is drawn inside `report_style()`,
  which matplotlib reports only through the `matplotlib.mathtext` log; or a label with
  `FontProperties(fname=<bundled cmr10.ttf>)` contains `–`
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

### Requirement: Slide Plan

The module `mosquito_cfd.weekly_report_deck` SHALL turn `report.md` into a slide plan with
`build_plan(folder, spec, *, window) -> dict`, and write it with
`write_plan(folder, spec, *, window) -> Path`.

- `folder` holds `report.md` and `figures/`; `report.md` is read as `utf-8-sig`, and CRLF or CR
  line endings are normalised to LF.
- `spec` is the SPEC dict.
- `window` is a `ReportWindow`. The CLI passes `report_window(folder.resolve().parent,
  report_date)`, the same call `build_metadata` makes, so the builder itself never runs git.

**Before building.** `build_plan` runs `lint_report` and raises a `ValueError` listing every
problem when the list is non-empty.

**The plan** is a dict with these keys:

- `schema_version`: `3`; `report_date`.
- `layout`: the values the helper must draw with, written from this module's constants when
  the plan is built: `math_dpi` (`MATH_DPI`, 300), `math_pad_in` (`MATH_PAD_IN`, 0.04),
  `panel_width_in` (2.95), `wide_width_in` (9.2), `terms_width_in` (8.8), `build_seconds`
  (`BUILD_SECONDS`, 0.3), `definitions_title` (`DEFINITIONS_TITLE`), `project_title`
  (`PROJECT_TITLE`, `Physics surrogates for flapping-wing CFD`, the title slide's title),
  `closing_title` (`CLOSING_TITLE`, `Also this week, and next`) and `text_font`
  (`DECK_FONT`, `Calibri`, which equals `REPORT_TEXT_FONT`). The helper refuses a plan whose
  `layout` differs from its own in any key, or holds a key it does not know, so the widths math
  is wrapped to are the widths it is drawn in.
- `style`: the role table of Math Lines (`ROLE_STYLE`), as `{role: {"pt", "color", "bold"}}`
  for `key`, `panel`, `scope`, `equation` and `term`, so the helper takes text sizes and
  colours from the plan rather than repeating them.
- `title_slide`: `{"date", "notes"}`, where `date` is the meeting day written `D Month YYYY`
  with English month names and no leading zero (`7 December 2026`), independent of locale.
- `items`, one per report item, in order. Each has:
  - `claim`: the title's claim, rendered;
  - `links`: the title's link group as `[{"text", "url"}]`, in order (empty without a group);
  - `key`: a line; `panel`: a list of 0 to 2 lines; `scope`: a line or `null`;
  - `figure`: `null`, or `{"file", "width_px", "height_px", "alt"}`, where `file` is the image
    line's resolved path relative to `folder`, the sizes come from the PNG's IHDR, and `alt` is
    the matching `figures[].caption`; and `no_figure`: the SPEC reason, or `null`;
  - `definitions`: `null` without a Terms line, else `{"equation": <line> | null, "terms":
    [<line>], "builds", "notes"}`, one line per Terms entry. The helper draws it as the slide
    just before the item slide;
  - `builds` and `notes` (Deck Speaker Notes).
- `closing`: `{"also": [<line>], "next": [<line>], "builds", "notes"}`, with one line per Also
  part and per Next bullet. `also` is empty without an Also line.

**Builds.** `builds` is the list of shape names that appear one per click, in click order; every
other shape on the slide is visible from the start. The names are the pptxgenjs `objectName`s
the helper gives those shapes:

| Slide | Visible from the start | `builds` |
|---|---|---|
| Item | claim, rule, link line, figure, scope, footer | `key`, then `panel-1`, `panel-2` (as many as there are panel lines) |
| Definitions | title, rule, link line, equation, footer | `term-1` … `term-<n>` |
| Closing | title, the `Also` and `Next` headings, footer | `also-1` … `also-<n>`, then `next-1` … `next-<m>` |

The title slide has no builds. An item without panel lines has `builds` `["key"]`; a closing
slide without an Also line builds only `next-1` … `next-<m>`. A Terms entry with no math is
still a build (`term-k`), drawn as text; its `image` is `null`. The `k` of `term-k`, of
`deck/<n>-term-<k>.png` and of the plan's `terms` list is the same 1-based entry index, so a
text-only entry leaves a gap in the image names, never a shift.

A **line** is `{"source", "runs", "image"}`:

- `source` is the rendered text, math spans included with their dollars;
- `runs` is the text as `[{"text", "url"?, "italic"?, "math"?}]`, from the inline subset
  below, with adjacent runs of the same kind merged (a math run keeps its dollars). For a line
  with an image, the helper uses `source` only as the picture's alt text,
  and Math Lines draws the image from `runs`, so an italic species name stays italic; such a
  line holds no link (Report Lint);
- `image` is `null` when the line has no math span. Otherwise it is the path, relative to
  `folder`, of the PNG that Math Lines renders for the whole line: `deck/<n>-<role>.png`, or
  `deck/<n>-panel-<k>.png` or `deck/<n>-term-<k>.png`, with `n` the 1-based item number,
  `role` one of `key`, `scope` and `equation`, and `k` the 1-based panel part or Terms entry.

**Inline Markdown.** Only these forms are recognised: `[text](url)` and `<https://…>` (a run with
`url`), `*text*` (an italic run), `` `code` `` (an upright run without the backticks) and `$…$`
(kept in `source`; a line holding one is drawn from its image). Every other character is literal.

**Images.** An image line's path resolves relative to `folder` after percent-decoding, and SHALL
name a file inside `folder` whose first bytes are the PNG signature. Each failure raises with a
message containing the reference, percent-decoded (`figures/a%20b.png` is named as
`figures/a b.png`):
- a remote URL, an absolute path, or a path escaping the folder raises a `ValueError`;
- a non-PNG raises a `ValueError`;
- a missing file raises a `FileNotFoundError`.

**Output.** `write_plan` writes `folder/deck.json` as JSON with sorted keys, 2-space indent,
`ensure_ascii=False`, UTF-8, LF line endings and a trailing newline, through a temporary file in
`folder` and `os.replace`. On any failure the temporary file is removed and an existing
`deck.json` stays byte-unchanged. The plan names no vault path and no person; the presenter's
name is in the vault helper.

#### Scenario: Golden plan

- **WHEN** `build_plan` runs on a copy of `good/` with a fixed `window`
- **THEN** the written `deck.json` is byte-identical to the committed
  `tests/fixtures/weekly_report/good/deck.json`

#### Scenario: Plan shape

- **WHEN** the `good/` plan is read
- **THEN** it has one entry in `items` per report item, in order; the item with an image line
  has a `figure` whose sizes equal the PNG's IHDR and whose `alt` is its caption; the `no_figure`
  item has `figure` `null` and its reason in `no_figure`; the item with a Terms line has
  `definitions` with one line per entry and its equation; the item without has `definitions`
  `null`; and `closing.also` has one line per Also part

#### Scenario: Builds

- **WHEN** the `good/` plan is read
- **THEN** the item with a key and two panel lines has `builds` `["key", "panel-1", "panel-2"]`;
  its definitions with three entries `["term-1", "term-2", "term-3"]`; and the closing slide
  with two Also parts and one Next bullet `["also-1", "also-2", "next-1"]`. With the panel
  removed the item's `builds` is `["key"]`; with the Also line removed the closing's is
  `["next-1"]`; and when the second Terms entry is a term entry with no math, its line has
  `image` `null`, `builds` is still `["term-1", "term-2", "term-3"]`, and the third entry's image
  is `deck/<n>-term-3.png`

#### Scenario: Title split

- **WHEN** a title reads `The corpus is not regenerated ([#226](https://github.com/x/y/pull/226))`
- **THEN** `claim` is `The corpus is not regenerated` and `links` is
  `[{"text": "#226", "url": "https://github.com/x/y/pull/226"}]`

#### Scenario: Math lines get an image path, text lines do not

- **WHEN** item 2 has Key `*A. coluzzii* $\mathrm{Re}_P = 118.6$`, Panel `Our corpus spans
  Reynolds numbers from 42.6 to 90.5 at one viscosity; This comparison uses the kinematics
  only and runs no CFD`, and Scope `27 configurations at $\nu^* = 0.115$`
- **THEN** `key.image` is `deck/2-key.png` and `key.runs` holds an italic run
  `A. coluzzii` and a math run `$\mathrm{Re}_P = 118.6$`, both panel lines have `image` `null`,
  and `scope.image` is `deck/2-scope.png`

#### Scenario: Plan holds no machine path or person

- **WHEN** the `good/` plan is built in a `tmp_path` folder
- **THEN** no string in `deck.json` contains `tmp_path`, a drive letter or the user's name,
  and none holds a backslash outside math (a string with `$`, or a definitions note starting
  a known command, keeps its LaTeX); `figure.file` uses `/`; `style` equals `ROLE_STYLE`; and `layout` holds the
  values above, read from the module constants when the plan is built

#### Scenario: Inline runs

- **WHEN** a Panel part holds `[#231](https://github.com/x/y/pull/231)`, `*Anopheles coluzzii*`
  and `` `ns.cfl` ``
- **THEN** its runs are a run `#231` with that `url`, an italic run `Anopheles coluzzii`, and an
  upright run `ns.cfl`

#### Scenario: Line endings and BOM

- **WHEN** the same report is written with LF, with CRLF, and with a leading BOM
- **THEN** the three plans are equal

#### Scenario: Lint failure blocks the plan

- **WHEN** `report.md` has a Result of 31 words
- **THEN** `build_plan` raises a `ValueError` containing the lint problem

#### Scenario: Plan string a slide cannot hold

- **WHEN** the lint is bypassed, and a report line or a SPEC caption holds U+0007 or U+FFFF
- **THEN** `build_plan` raises a `ValueError` naming the code point, as a last refusal, so a
  gap in the lint is an error and never a pptx that is not well formed

#### Scenario: Image references rejected

- **WHEN** an image line references a missing PNG, `../x.png`, an `https://` URL, or a PNG-named
  non-PNG
- **THEN** `build_plan` raises the matching error containing the reference

#### Scenario: Failed write keeps the old plan

- **WHEN** `write_plan` fails on a build error, or with `os.replace` monkeypatched to raise
  `PermissionError`
- **THEN** an existing `deck.json` is byte-unchanged and no temporary file is left in `folder`

### Requirement: Math Lines

Math SHALL be checked and rendered with matplotlib mathtext, using the `cm` set and the font
registration of `report_style()` (Figure Lint). `check_math` and `ROLE_STYLE` live in
`mosquito_cfd.weekly_report`, so the lint never imports the deck module; `render_math_line` and
`write_math_images` live in `mosquito_cfd.weekly_report_deck`.

- **`ROLE_STYLE`** is the one source of the slide roles' text style, carried into the plan
  (Slide Plan) for the helper: `key` 20 pt `#0E7490` bold; `panel` 14 pt `#1E293B`; `scope`
  11 pt `#64748B`; `equation` 24 pt `#1E293B`; `term` 16 pt `#1E293B`.
- **`check_math(span) -> list[str]`** checks one math span (with its dollars):
  - each non-ASCII character in the span is a problem naming it as `U+XXXX`, because Computer
    Modern draws some of them as other glyphs without any warning. The problem carries a hint
    for `°` (`^\circ`), `±` (`\pm`), `²` (`^2`), `³` (`^3`), `μ` (`\mu`), `×` (`\times`), `·`
    (`\cdot`), `≈` (`\approx`), `≤` (`\leq`), `≥` (`\geq`), `−` (`-`), `–` ("move the en dash
    outside the math"), and any Greek letter (`\<name>`, for example `\phi`);
  - it then draws the span on an Agg canvas with `mathtext.fontset` `cm` and returns a problem
    for a mathtext parse error (the last non-empty line of the `ValueError` text, which is the
    `…Exception:` line) and for each missing glyph, captured as in Figure Lint;
  - every problem is a single line. It needs no text font, so it runs in CI. `lint_report` calls
    it for every math span.
- **`render_math_line(line, path, *, role, max_width_in=WIDE_WIDTH_IN)`** renders a whole
  line, words and math together, to a transparent PNG. `line` is the label's Markdown text or
  its plan `runs`:
  - a line wider than `max_width_in` wraps between words (a math span, or a word touching one,
    is never split), so the helper never has to shrink it. It wraps at `max_width_in` less the
    save pad on both sides (`2 * MATH_PAD_IN`), so the saved PNG, pad included, is at most
    `max_width_in` wide. A line still wider than that after wrapping (one math span, or a word
    touching one, wider than the box) raises a `ValueError` naming the line, its width and the
    box, writing nothing: the drafter shortens or splits it. The missing-glyph check runs before
    the wrapping measures anything, because matplotlib reports a missing glyph only the first
    time a string is laid out;
  - words in `REPORT_TEXT_FONT` (read from `mosquito_cfd.weekly_report` at call time), bold
    when the role is bold; math in `cm`; an `*italic*` run outside math (ASCII letters, `.` and
    spaces only, per Report Lint) is drawn as `\mathit{…}` with its spaces kept as `\ `, so a
    species name on a math line is set in Computer Modern italic rather than Calibri italic;
  - size, colour and weight from `ROLE_STYLE`; an unknown role raises a `ValueError`;
  - laid out and saved from matplotlib's own defaults (`matplotlib.rcdefaults()` inside an
    `rc_context`), with only the font family and `mathtext.fontset` set on top, so a
    `matplotlibrc` or any other global rcParams change cannot change the image bytes;
  - 300 dpi, `bbox_inches="tight"`, `pad_inches=MATH_PAD_IN` (0.04), `metadata={"Software":
    None}`;
  - it raises a `ValueError`, writing nothing, when a missing glyph is reported or when the words
    do not resolve to a `REPORT_TEXT_FONT_FILE` file (the Figure Lint font rule). So on a
    machine without Calibri it refuses rather than falling back.
- **`write_math_images(folder, plan) -> list[Path]`** renders every line whose `image` is set,
  from its `runs`, into a new temporary folder `folder/.deck-<random>/`. Only when every line
  has rendered does it create `folder/deck/` if needed, move the `*.png` files directly in it,
  and nothing else, into a second temporary folder `folder/.deck-old-<random>/` (renames, so a
  read-only old image does not stop the swap), move the new images in, and then remove the old
  ones (so a removed line leaves no stale image). Any failure (a refusal, a missing glyph, a
  full disk part way through the moves) removes the new images, moves each old one back (one
  that cannot move does not stop the others), removes both temporary folders and leaves `deck/`
  as it was. If any old image cannot be put back, the `.deck-old-` folder is kept and the error
  raised is an `OSError` whose message holds the first error, each restore error and the
  folder's path, so the CLI's one-line error names it. A new image that cannot be removed, and
  that no old image of the same name replaced, is named in the message as left in `deck/`
  with its error; the `.deck-old-` folder is then kept only if an old image is in it. An
  interrupt keeps its type and carries that text as a note. A key or panel line
  wraps at `PANEL_WIDTH_IN` (2.95) beside a figure and at `WIDE_WIDTH_IN` (9.2) in an item
  without one; the scope line and the definitions slide's equation always wrap at
  `WIDE_WIDTH_IN`, and its term lines at `TERMS_WIDTH_IN` (8.8), the width of their box on the
  definitions slide. `write_math_images` measures every Terms entry, with or without math, by
  laying it out with the same renderer at `TERMS_WIDTH_IN` (a text-only entry is measured
  only, never written). An entry that would wrap to a second line raises a `ValueError` naming
  the item and the entry, writing nothing, because the definitions slide has room for one line
  per entry (House Style Deck); the drafter shortens the entry. Each PNG is written through a
  temporary file and `os.replace`; on failure the temporary file is removed.

`deck` builds the plan and runs `write_math_images` before it writes `deck.json`, so a refused
deck leaves `deck.json` and `deck/` as they were.

The helper places each image at its natural size (pixels / 300 in), so its text matches the
size of the text lines around it. An image wider than its box (more than one pixel over) makes
the helper throw; it never shrinks one.

#### Scenario: Math lines wrap to their box

- **WHEN** the line `Mosquito $\mathrm{Re}_P = 118.6$ and $k = 0.988$ against a corpus at
  $\nu^* = 0.115$` is rendered as `panel` at `PANEL_WIDTH_IN` and at `WIDE_WIDTH_IN`; and
  `write_math_images` runs on the `good/` plan with `render_math_line` recorded
- **THEN** the panel-width image is at most 2.95 in (plus padding) wide and more than 1.5 times
  as tall as the wide one; the first item's key wraps at `PANEL_WIDTH_IN`, its scope and
  equation at `WIDE_WIDTH_IN`, its term lines at `TERMS_WIDTH_IN`, and with the figure removed
  its key wraps at `WIDE_WIDTH_IN`

#### Scenario: Italic and math runs drawn from the plan

- **WHEN** the plan line for `*A. coluzzii* $k = 0.988$, more` is built and drawn
- **THEN** its runs are an italic run, a plain space, a math run and a plain run, and the drawn
  string is `$\mathit{A.\ coluzzii}$ $k = 0.988$, more`

#### Scenario: Math checks

- **WHEN** `check_math` reads `$\mathrm{Re}_P = 118.6$`, `$k = \pi \bar{c} / (2 \Phi r_2)$`,
  `$\nu^* = 0.115$` and `$\alpha_0 = 45^\circ$`; and then `$\frac{a}{$`, `$x₀$`,
  `$\alpha_0 = 45°$` and `$x²$`
- **THEN** it returns `[]` for each of the first four; a single-line parse problem for
  `$\frac{a}{$` containing `Exception`; a problem naming `U+2080` for `$x₀$`; a problem naming
  `U+00B0` and `^\circ`; and a problem naming `U+00B2` and `^2`. `$φ_0$` names `\phi`, and
  `$42.6–90.5$` says to move the en dash outside the math. No problem contains a newline, also
  when the caller has set `warnings.simplefilter("ignore")`

#### Scenario: Stale cache does not change the math font

- **WHEN** `fontManager.ttflist` is monkeypatched to drop every `cm*` and STIX entry (as in
  Figure Lint's Stale font cache), and `check_math` reads `$\mathrm{Re}_P$` and `$\nexists$`
- **THEN** it returns `[]` for both, and the same `_get_font` spy shows the glyphs drawn from the
  bundled `cm*` files and `STIXGeneral.ttf`

#### Scenario: Line rendered with the stand-in

- **WHEN**, with the Figure Lint stand-in, `render_math_line("Mosquito $\mathrm{Re}_P =
  118.6$", p, role="key")` runs, with `savefig` wrapped to record the drawn text artists
- **THEN** `p` is a PNG with an alpha channel whose corner pixels have alpha 0, no `Software`
  chunk, and a dpi of `pytest.approx(300, abs=0.01)`; its height is between 84 and 167 px (one
  and two 20 pt lines at 300 dpi); the words resolve to a `dejavuserif` bold file; and the
  fontset was `cm` during the draw

#### Scenario: Line rendered in Calibri where installed

- **WHEN**, opting out of `hide_calibri` and without the stand-in, Calibri resolves (the
  maintainer's machine; skipped elsewhere), and a line with words, math and `°` is rendered in
  every `ROLE_STYLE` role at `WIDE_WIDTH_IN`, then every image of the `good/` plan is written
- **THEN** each line's words are drawn in the Calibri family, in a Bold face exactly for a
  bold role, with the `cm` fontset; every image, pad included, is at most its box's width
  plus one pixel; and a long panel line is more than 1.5 times as tall at `PANEL_WIDTH_IN`
  as at `WIDE_WIDTH_IN`

#### Scenario: Role errors and missing word glyphs

- **WHEN** `render_math_line` runs with `role="title"`; or, with the stand-in set to `cmr10` and
  `cmr10`, on `a – b $x$`
- **THEN** it raises a `ValueError` naming the role, or naming `U+2013`, and writes nothing

#### Scenario: Refuses without the text font

- **WHEN** `render_math_line` runs without the stand-in, with `hide_calibri` in force
- **THEN** it raises a `ValueError` naming `Calibri`, and writes nothing

#### Scenario: Failed swap restores the old images

- **WHEN** `deck/` holds images, and the second move of a new image into `deck/` fails with a
  full disk
- **THEN** `write_math_images` raises, `deck/` holds exactly the old images with their old
  bytes, and no `.deck-` folder is left, also when old and new images share names; if moving
  an old image back fails too, the error's message names the `.deck-old-` folder, which holds
  that image, and the other old images are back in `deck/`; if deleting the first new image
  fails instead, the message names that image as not removed from `deck/` and says nothing of
  old images, every old image is back and no `.deck-` folder is left

#### Scenario: Stale images removed

- **WHEN** `folder/deck/` holds `9-key.png` and `notes.txt`, and `write_math_images` runs on a
  plan with one math line; and again with `deck/` missing; and again with `os.replace`
  raising for the PNG
- **THEN** `9-key.png` is gone, `notes.txt` is byte-unchanged, and the plan's PNG exists; the
  missing `deck/` is created; and the failing run leaves no temporary file or folder

#### Scenario: Math images fit their box

- **WHEN** `write_math_images` runs on the `good/` plan with a long panel line beside the figure
- **THEN** every PNG, pad included, is at most its box's width plus one pixel

#### Scenario: Math line wider than its box refused

- **WHEN** a key line beside a figure holds one math span wider than 2.95 in
- **THEN** `write_math_images` raises a `ValueError` naming the item and saying the line is
  wider than its box; `deck/` is unchanged and no temporary folder is left

#### Scenario: Global rcParams do not change math images

- **WHEN** a line is rendered, then rendered again with `mathtext.default` set to `regular` and
  `text.antialiased` to `False` in the global rcParams
- **THEN** the two PNGs are byte-identical

#### Scenario: Refused deck writes nothing

- **WHEN** `deck --plan-only` ran once, and the report then gains a Terms entry too long for one
  line (the lint passes), and `deck --plan-only` runs again; or `render_math_line` fails on the
  third line
- **THEN** the second run fails naming the entry, and `deck.json` and every `deck/*.png` are
  byte-unchanged, with no temporary folder left

### Requirement: Deck Speaker Notes

Every slide's notes in the plan SHALL be non-empty plain text, laid out as blocks. Each block is
a heading line followed by its lines, and blocks are separated by one blank line. Markdown is
rendered to plain text, and a link is written as `text (url)`.

| Slide | Blocks, in order |
|---|---|
| Title | `WHAT TO SAY` (`This covers <start> to <end>, Pacific time. Work on the meeting day itself goes in next week's report.`, then the claims numbered); `EXCLUDED PRS` (one line per `excluded_prs` entry, `#<n> <title>: <reason>, <url>`, or `None.`) |
| Item | `WHAT TO SAY` (`1. Why: …`, `2. Result: …`, `3. Conclusion: …`); `IN PLAIN TERMS`, only when that label is present; `THE ERROR, DEFINED`, only when `**Defined:**` is present; `NO FIGURE`, only with a `no_figure` reason (the reason); `DETAILS IF ASKED`, only when the item has a figure (the caption; `file`, `origin`, `sha256`; for a generated figure `script` and each input by file name and `commit` or `sha256`; for a reused figure `source_path` at `source_commit`, and `provisional_pr` when set); `SOURCES` (one line per `references` entry whose `item_title` is this item: `<kind> <ref>: <url>`, or, without a URL, `<kind> <ref>: ` then its `sources` entries joined with `; `, each as `mosquito-cfd <path> @ <commit>`, `vault @ <commit>` with no path, or `run copy <path> sha256 <sha256>, from <location>`; `None listed.` when no entry names the item) |
| Definitions | `WHAT TO SAY` (`Each click adds one term. Read each symbol and its meaning aloud.`); `TERMS` (each entry numbered, as its source with every `$` removed, so a symbol reads as its LaTeX source, for example `\phi_0 stroke half-amplitude, quoted in degrees`); `EQUATION`, only with an equation (its source without `$`) |
| Closing | `WHAT TO SAY` (`Also:` and the parts numbered, then `Next:` and the bullets numbered); `SOURCES` (each link or autolink in the Also line as `text: url`, or `None.`) |

The notes name no vault path: vault entries give only their commit, figure inputs only their
file name, and run copies their path inside the report folder.

#### Scenario: Notes on every slide

- **WHEN** the `good/` plan is read
- **THEN** the title, every item, every definitions slide and the closing slide have non-empty
  notes, and every reference URL of an item appears in that item's notes; the definitions notes
  list every Terms entry in order, and the `no_figure` item's notes have `NO FIGURE` with its
  reason

#### Scenario: Optional blocks

- **WHEN** one item has In plain terms, `**Defined:**` and a figure, and another has none of them
- **THEN** the first item's notes have `IN PLAIN TERMS`, `THE ERROR, DEFINED` and
  `DETAILS IF ASKED`, in that order, before `SOURCES`; the second's have none of those three,
  and have `NO FIGURE` with its reason between `WHAT TO SAY` and `SOURCES`. A definitions slide
  with an equation has `EQUATION` after `TERMS`; one without has no `EQUATION` block

#### Scenario: Title notes

- **WHEN** SPEC.json has two `excluded_prs`, and another has none
- **THEN** the first title slide's notes list both under `EXCLUDED PRS`, and the second's read
  `None.`; `title_slide` has no key other than `date` and `notes`, so no window text reaches
  the slide

#### Scenario: Sources without a URL

- **WHEN** an item's reference is a `run` with a run-copy source, and another a `vault_commit`
- **THEN** their `SOURCES` lines read `run <ref>: run copy runs/<name>.json sha256 <sha256>,
  from <location>` and `vault_commit <ref>: vault @ <commit>`

#### Scenario: Figure details

- **WHEN** the plan has a generated figure, a reused figure, and a reused figure with
  `provisional_pr` 260
- **THEN** each item's `DETAILS IF ASKED` names, respectively, the script and its inputs;
  `source_path` and `source_commit`; and those plus `provisional_pr 260`

### Requirement: House Style Deck

The deck SHALL be drawn by the vault helper from the plan, and checked against the plan through
PowerPoint. CI runs neither Node nor PowerPoint. `compare_deck` and its fixtures are CI-tested;
the helper is exercised by task 8.4, the acceptance run, every deck check and the opt-in
end-to-end test below.

**What is machine-checked.** `compare_deck` checks slide count, every slide's title, links and
link text, picture counts, notes, fonts, click builds, the text of every plan line drawn as
text, and the byline's date and each footer's page and date; `compare_media` checks that each
plan slide's pictures are exactly the plan's, each on its named shape, byte for byte. The
helper names the byline `byline`, each footer `footer`, the link line `links` and the figure
`figure`, besides the plan lines' names. The geometry, colours, sizes and spacing below are not machine-checked;
they are accepted by the user's visual check (Deck Check Before Approval).

**The helper** is the folder `<git -C FOLDER rev-parse --show-toplevel>/deck-style/`, or the
folder given with `deck --deck-style`. It holds `house_style.js`, `package.json` (exact versions
of `pptxgenjs` and `jszip`, and `"engines": {"node": "22.x"}`), `package-lock.json`,
`.gitattributes` (`* -text`) and `README.md`. `node_modules/` comes from `npm ci --ignore-scripts` and is not committed.
`house_style.js` exports `buildWeeklyDeck(planPath, outPath, options)`, `checkPlan`, `LAYOUT`
and the building blocks lab-meeting scripts can share: the title slide, the content slide
(title, accent rule, footer), the figure-and-panel layout, the link line and the scope line.
`buildWeeklyDeck` checks the plan before drawing anything (`checkPlan`): it throws a labelled
`Error` on a `schema_version` it does not know, a `layout` that differs from `LAYOUT`, and a
missing or mistyped `title_slide`, `style` role, `items` field or `closing` field.
`options.extraSlides(pres, blocks)`, when given, is called after the closing slide with the
building blocks, so a week's `make_deck.js` can add a one-off slide after the plan's; it may be
async, and the helper awaits it before writing the deck, so its slides are never lost. Text roles take their size, colour and weight from the
plan's `style`. The README states the API, the `npm ci` step, the schema version it reads, and
that a change to the helper is a vault commit recorded in every later report's metadata.

**Look**, modelled on the user's `subgroup-update-2026-11/make_subgroup.js`:

- 16:9, 10 × 5.625 in; every text run in Calibri; palette primary `#334155`, accent `#0E7490`,
  accent soft `#CCFBF1`, text `#1E293B`, muted `#64748B`, muted light `#CBD5E1`; white slides;
  no slide transitions.
- **Click builds.** Each shape a slide's `builds` names gets a Fade entrance effect of 0.3 s,
  triggered on click, in `builds` order, one shape per click; no other shape is animated.
  pptxgenjs has no animation API, so `buildWeeklyDeck` writes the deck to a buffer, opens it
  with `jszip`, and inserts a `<p:timing>` element into each slide's XML (after `p:clrMapOvr`
  and any `p:transition`, before `p:extLst`), finding each shape's `id` by its `name`. It throws
  when a named shape is missing or its name is not unique on the slide. The exported preview
  PNGs show every shape, as PowerPoint draws a slide in edit view.
- **Title slide** (as in `make_subgroup.js`): primary background;
  `Physics surrogates for flapping-wing CFD` (36 pt bold white), `Weekly update` (24 pt, accent
  soft), `Elizabeth Berrigan  |  Talmo Lab subgroup  |  <title_slide.date>` (14 pt, muted light).
  No window line.
- **Item slide:** the claim at (0.4, 0.22) in, 9.2 × 0.7 in, bold primary, bottom-aligned: 26 pt
  when it fits on one line, else 22 pt, and a claim too long for one line at 22 pt takes two
  lines in a box from y = 0.1 in, 0.82 in high, which still ends above the rule; the accent rule
  at (0.4, 0.95) in, 0.7 × 0.04 in; the link line to its right, 11 pt accent, each link a
  hyperlink; the figure fitted into (0.4, 1.15) in, 6.0 × 3.8 in, keeping its aspect ratio; the
  panel from (6.65, 1.45) in, 2.95 in wide: key, then panel lines, with 10 pt after each line,
  each line its own shape; the scope line at (0.4, 5.02) in, 9.2 × 0.28 in; the
  footer `<n>  |  E. Berrigan  |  Talmo Lab  |  <report_date>` at (0.4, 5.36) in, 8 pt muted,
  where `<n>` counts content slides from 1 (the title slide is unnumbered, as in
  `make_subgroup.js`).
  Without a figure, the panel starts at x = 0.4 in and is 9.2 in wide. A text line uses its
  role's style; an image line is placed at its natural size (Math Lines has already wrapped it
  to the panel width, pad included); one wider than its box throws.
- **Definitions slide**, just before its item slide: title `Terms and symbols`, placed and sized
  as an item claim; the accent rule; the item's link line; the equation, if any, at its natural
  size; then the Terms entries from x = 0.6 in, `TERMS_WIDTH_IN`
  (8.8 in) wide, starting 0.3 in below the equation (or at y = 1.35 in without one), 8 pt after
  each, each entry its own shape (a text line in the `term` style, or its image); the footer.
  The equation is centred horizontally, with its top at y = 1.3 in. At the caps, rendered as in
  Math Lines (equation about 0.43 in high, 0.54 in as a `\frac`; each one-line entry 0.27 to
  0.30 in; 8 entries with their spacing about 3.1 in), the entries end at about y = 5.1 in
  (5.2 in under a `\frac`), above the footer at 5.36 in. A wrapped entry would not fit, so Math
  Lines refuses any Terms entry that would wrap.
- **Closing slide:** title `Also this week, and next`; `Also` and `Next` as two headed lists at
  16 pt with 10 pt after each bullet, each bullet its own shape, links as hyperlinks. With no
  Also line, only `Next`.
- **Deviations from `make_subgroup.js`**, so a reader does not expect an exact copy: the title
  slide's second line reads `Weekly update` instead of `Progress update` (its positions are as
  in `make_subgroup.js`); the figure box is 3.8 in high instead of 4.05, to make room for the
  scope line; the panel flows line by line instead of fixed boxes; the link line, scope line,
  the definitions slide, the click builds and the closing slide are new.
- Notes: each slide's `notes` from the plan, verbatim.

**The week's script.** `deck` writes `folder/make_deck.js` only when it is missing. It is plain
ASCII, holds no absolute path when the helper is on the same drive as the folder, and reads:
`require(path.join(__dirname, <relative path to house_style.js>))` and
`buildWeeklyDeck(path.join(__dirname, "deck.json"), process.argv[2] || path.join(__dirname,
"report.pptx"), { extraSlides: (pres, blocks) => {} })`, with a comment showing how to add a
one-off slide in `extraSlides`. The call is wrapped in `Promise.resolve(...).catch(...)`,
which prints the error's stack and exits 1, so a failed build is a nonzero `node` exit. The relative path uses `/` and is written with `json.dumps`. When
`os.path.relpath` cannot express it (another drive), the absolute path is written instead, also
through `json.dumps`. The user may add one-off slides in `extraSlides`, which come after the
plan's slides; `deck` never overwrites the file.

**Shape order and names.** On an item slide the helper adds shapes in this order: claim (named
`claim` with pptxgenjs `objectName`), accent rule, link line, figure, key (`key`), panel lines
(`panel-<k>`), scope (`scope`), footer. On the definitions slide: title (`claim`), accent rule,
link line, equation (`equation`), the entries (`term-<k>`), footer. A line drawn as a math image
carries the same name as when it is drawn as text. On the closing slide: title (`claim`), the `Also`
heading, its bullets (`also-<k>`), the `Next` heading, its bullets (`next-<k>`), footer. So shape
order is reading order, the check script can find the title by name, and the builds can find
their shapes.

**The check script** `scripts/weekly_report_deck_check.ps1 -Deck <pptx> -Out <json> -Preview
<dir>` is ASCII-only and runs under Windows PowerShell 5.1. The CLI passes absolute paths.

- `$ErrorActionPreference = 'Stop'`; any error writes one line to stderr and exits 1. Before
  anything else, `[Type]::GetTypeFromProgID('PowerPoint.Application')` returning `$null` exits 2
  with `PowerPoint is not available`.
- Before creating the COM object it records whether `POWERPNT` was running
  (`Get-Process POWERPNT -ErrorAction SilentlyContinue`) and, once attached, the number of open
  presentations. It opens the deck with `Presentations.Open(path, -1, 0, 0)` (read-only,
  untitled, no window). In `finally` it closes only that presentation; it calls `Quit()` only
  when PowerPoint was not running before and no presentation is open after closing its own; it
  then checks that the open count equals the recorded one (a presentation the user opened in the
  meantime counts as kept) and never closes another presentation.
- The JSON written to `-Out` is a list with one object per slide:
  `{"index": <1-based>, "title": <text of the shape named claim, or "">, "hyperlinks": [<address>,
  ...], "pictures": <count>, "notes": <notes text>, "fonts": [<distinct font names of the slide's
  text runs, sorted>], "builds": [{"shape": <name>, "click": <bool>, "entrance": <bool>,
  "effect": <int>, "duration": <number>}, ...], "texts": [{"name": <name>, "text": <text>},
  ...]}`.
  Hyperlinks are listed by shape in z-order and, within a shape, in text order. `builds` lists
  the slide's `TimeLine.MainSequence` effects in order: the effect's shape name, whether its
  `Timing.TriggerType` is on-page-click (1), whether its `Exit` is false, its `EffectType`
  (`msoAnimEffectFade` is 10) and its `Timing.Duration` in seconds. `texts` lists, in z-order,
  each shape with a text frame whose name matches
  `^(key|scope|equation|links|(panel|term|also|next)-[0-9]+)$`, with its
  `TextFrame.TextRange.Text` (a picture has no text frame, so a line drawn as an image is not
  listed); and each shape named `byline` or `footer`, with only its page and date fields: its
  text is split at `|` and each field trimmed; the byline gives its last field, and the footer
  its first and last fields joined by ` | `. The other fields hold the presenter's name, which
  the read-back (committed as a fixture) must not hold. Every list is wrapped in `@(...)`.
- It writes the JSON with `ConvertTo-Json -Depth 10 -InputObject` and
  `[IO.File]::WriteAllText($Out, $json, [Text.UTF8Encoding]::new($false))`, so non-ASCII text
  survives; Python reads it as `utf-8-sig`, which accepts it with or without a BOM.
- It creates `-Preview` if needed, removes `slide-*.png` there, then exports each slide as
  `slide-<n>.png` at 1920 × 1080.

**`compare_deck(plan, observed) -> tuple[list[str], list[int]]`** (in
`mosquito_cfd.weekly_report_deck`, CI-tested) compares the plan with what PowerPoint read back,
and returns `(problems, extra_slides)`. `extra_slides` holds the 1-based numbers of the slides
after the closing slide, which are hand-added and not problems. A malformed `observed` (not a
list of slide objects, a missing key, or a scalar or `null` where a list belongs) returns one
problem naming the slide and the key, never raising. It returns a problem, naming the slide, for:

- fewer slides than the plan has: the title slide, then for each item its definitions slide
  (when `definitions` is set) and its item slide, then the closing slide;
- a title slide whose title is not `PROJECT_TITLE`, an item slide whose title text differs from
  `claim`, a definitions slide whose title is not `Terms and symbols`, or a closing slide whose
  title is not `CLOSING_TITLE`;
- an item slide whose hyperlinks differ from its `links` URLs followed by every `url` in its
  text lines' runs, in order; a definitions slide whose hyperlinks differ from its item's
  `links` URLs; or a closing slide whose hyperlinks differ from the `url`s in `also` and `next`,
  in order;
- an item slide whose picture count differs from one per figure plus one per line image, a
  definitions slide whose picture count differs from one per line image, or a title or closing
  slide with any picture, or with any hyperlink on the title slide;
- a slide whose `builds` shape names differ from the plan's `builds`, in order, or with an
  effect that is not on click, not an entrance, not a Fade (`effect` 10), or whose `duration`
  is not 0.3 s within 0.01 s. A `builds` row that is not an object, lacks one of its five keys,
  or holds a value of the wrong type is one problem naming the slide and `builds`;
- notes that differ from the plan's after CR, CRLF and U+000B are normalised to LF and trailing
  whitespace is stripped from each line;
- `fonts` other than exactly `["Calibri"]` on a plan slide (each has text, so an empty list is
  a problem too, not a pass);
- `texts` that differ from the plan's, in order: on an item slide `links` (when the item has
  links: their `text`s joined by three spaces), then its lines drawn as text (`image` `null`)
  `key`, `panel-<k>` and `scope`, then `footer`; on a definitions slide `links`, `equation` and
  `term-<k>`, then `footer`; on the closing slide `also-<k>` and `next-<k>`, then `footer`; on
  the title slide `byline` alone. The byline's text is `title_slide.date`; a footer's is
  `<page> | <report_date>`, where the page is the slide's number less one (the title slide has
  no footer). A different list of names
  (a missing, extra, repeated or reordered shape, or a text shape where the plan has an image) is
  one problem naming the slide, both name lists and "named text shapes"; otherwise each line
  whose text is not exactly the concatenation of its runs' `text` is a problem naming the slide
  and the shape. No line break is tolerated: a plan line is one paragraph. A `texts` row that is
  not an object with string `name` and `text` is one problem naming the slide and `texts`.

**`compare_media(plan, folder, deck_path) -> list[str]`** (same module, CI-tested) opens the
built deck as a zip and reads its slides in the order of `ppt/presentation.xml`'s slide list
(through `ppt/_rels/presentation.xml.rels`). For each slide it lists the pictures (`p:pic`):
each one's `p:cNvPr` name and the sha256 of the media file its `a:blip` `r:embed` names in the
slide's relationships. The plan's pictures per slide are: on an item slide `key`,
`panel-<k>` and `scope` for each line with an `image`, and `figure` for `figure.file`; on a
definitions slide `equation` and `term-<k>` for each line with an `image`; none on the title
and closing slides. On each plan slide, each of these is one problem starting `media: slide
<n>`: a picture name present twice; a picture whose name is not the plan's (a stray picture);
a plan picture that is missing; and a plan picture whose embedded bytes are not the plan file's
(read from `folder`), naming the shape, the file and its sha256 prefix. Slides after the plan's
(hand-added) are not checked. A deck that is not a readable zip is one problem naming `media`
and `zip`; a zip without the slide parts or relationships, with a part that is not well-formed
XML or declares an encoding Python does not know, or with compressed data that does not
decompress, is one problem starting `media:`.
The helper copies picture files into the deck unchanged, so a stale math image or figure, one
the helper resized, and two pictures drawn on each other's shapes are all caught here.

#### Scenario: Media match the plan files

- **WHEN** `compare_media` reads decks built in `tmp_path`, each slide holding named pictures,
  from a folder holding a distinct file at each `good/` plan image and figure path: with the
  plan's pictures on their slides (slide files numbered in reverse, so only the slide list gives
  the order); with one more slide holding a hand-added picture; with `key` and `panel-1`
  embedding each other's files; with `term-3` moved from the definitions slide to the item slide;
  with a stray picture on the title, item, no-figure or closing slide; with `key` twice; with
  only the first two slides; with `figures/lift.png` or `deck/1-term-3.png` changed by one byte;
  a file that is not a zip; and a zip with no slides
- **THEN** the first two give no problem; the swap names both shapes on slide 3; the move names
  `term-3` on slides 2 and 3; each stray picture, the repeated name and the missing slide's
  pictures are named with their slide; each changed file is exactly one problem naming it and
  its sha256 prefix; and the last two give one problem each starting `media:` (the first also
  naming `zip`)

#### Scenario: Plan and deck agree

- **WHEN** `compare_deck` reads the `good/` plan and the committed
  `tests/fixtures/weekly_report/good/observed.json`, captured from a deck built by the helper and
  read back through PowerPoint (its docstring names the helper commit, the pptxgenjs and
  PowerPoint versions, and the command that recaptures it)
- **THEN** it returns `([], [])`; on failure the assertion message says how
  to recapture

#### Scenario: Each compare rule detects

| Change to a copy of `observed.json` | Problem names |
|---|---|
| the last item slide removed | the slide count |
| an item title changed | that slide and `title` |
| an item hyperlink dropped; two item hyperlinks swapped | that slide and `hyperlinks` |
| a closing-slide hyperlink dropped | the closing slide and `hyperlinks` |
| the figure picture removed; a line-image picture removed | that slide and `pictures` |
| a note changed | that slide and `notes` |
| a run's font set to `STIX Two Text` | that slide and `STIX Two Text` |
| the definitions slide removed; its title changed | the slide count; that slide and `title` |
| a build removed; two builds swapped; a build's `click` false; a build's `entrance` false; a build's `effect` 2 (Fly); a build's `duration` 0.5 | that slide and `builds` |
| a `builds` row a string; a row without `click`; a row whose `duration` is `"0.3"` | that slide and `builds` |
| a build added on the title slide | the title slide and `builds` |
| `hyperlinks` a string; `fonts` `null`; `notes` missing | that slide and the key |
| `panel-2`'s text changed; `scope`'s text changed; `term-2`'s text changed; the no-figure item's `key` changed; `next-1` changed | that slide and the shape |
| `scope` dropped; the closing `texts` swapped; a `key` text added where the plan has an image; a named text shape repeated; a named text added on the title slide | that slide and `text` |
| `texts` missing; a string; a row without `text`; a row whose `name` is not a string | that slide and `texts` |

- **WHEN** `compare_deck` reads each changed copy
- **THEN** it returns the problem in the table, and raises nothing. The committed read-back
  lists `panel-2` and `scope` on the item slide, `term-2` on the definitions slide, `key` on the
  no-figure slide, `also-1`, `also-2` and `next-1` on the closing slide and nothing on the title
  slide, each with its plan line's text; a CR, CRLF or U+000B added to a line is a problem; and
  an equation drawn as text is expected as `equation` before the terms

#### Scenario: Tolerated differences

- **WHEN** `observed.json` has its notes rewritten with CRLF, with `\r`, with U+000B line breaks
  and with trailing spaces; and, in another copy, one extra slide after the closing slide
- **THEN** `compare_deck` returns no problems for either; the second copy's `extra_slides` is
  `[<n>]`, the number of the extra slide

#### Scenario: Item without a figure

- **WHEN** the plan's `no_figure` item has `figure` `null` and no math line
- **THEN** its expected picture count is 0, it has no definitions slide, and the
  `good/observed.json` slide for it has no picture

#### Scenario: Week script

- **WHEN** `deck --plan-only` writes `make_deck.js` for a folder and a `--deck-style` folder
  whose path holds a space and an apostrophe; and again when `make_deck.js` exists with
  hand-added lines
- **THEN** the first file is ASCII, requires the helper through `__dirname` with a `/` path that
  `json.loads` reads back, and holds no absolute path; the second is byte-unchanged. With
  `os.path.relpath` monkeypatched to raise `ValueError` (another drive), the file holds the
  helper's absolute path through `json.dumps`. `week_script_helper(text, folder)` reads either
  form back to the resolved `house_style.js`, also after the `extraSlides` body is edited, and
  gives `None` for no require, a bare relative path, a variable, a require that does not bind
  `buildWeeklyDeck`, two such requires, or an unterminated string

#### Scenario: Check script is plain Windows PowerShell

- **WHEN** `scripts/weekly_report_deck_check.ps1` is read
- **THEN** it is ASCII, contains `$ErrorActionPreference = 'Stop'`, `GetTypeFromProgID`,
  `-Depth 10`, `UTF8Encoding` and `MainSequence`; on Windows (skipped elsewhere) `powershell.exe` (5.1, not
  `pwsh`) parses it with `[System.Management.Automation.Language.Parser]::ParseFile` without
  errors, which rejects the 7-only `??`, `?.`, `&&`, `||` and ternary operators

#### Scenario: Opt-in end-to-end build

- **GIVEN** `WEEKLY_REPORT_DECK_STYLE` names the vault's `deck-style/` folder with its
  `node_modules` installed, and Node 22, Windows PowerShell, PowerPoint and Calibri are present
  (the test is skipped when the variable is unset or any of these is missing, and fails when
  the variable names a folder without `house_style.js` or `node_modules`)
- **WHEN** the helper is copied to `deck-style/` of a scratch vault repository and committed,
  and `weekly_report.py` runs `init`, then `deck` and `metadata` as subprocesses on a copy of
  `good/` (report, spec, figures, scripts) in the folder `init` made
- **THEN** each exits 0; `deck.json` equals `good/deck.json`; `report.pptx` has as many slides
  as `good/observed.json` and the preview as many PNGs; no `.report-*` or `.deck-*` is left;
  `build.json` lists exactly the outputs, the plan images and the plan figures, each with
  its current sha256, a `v22` Node, no deck tool `not installed`, and the scratch helper's
  commit, clean; `metadata.json` lists `report.pptx` and records the stamp's tool versions
  and helper state

### Requirement: Report Provenance Metadata

Each report folder SHALL contain `metadata.json`, written by
`build_metadata(folder, spec, *, now, repos, main_commit, deck_style)`, and `build.json`, the
build stamp `deck` writes.

**The build stamp.** After a build, once `report.pptx` is in place, `deck` calls
`write_build_stamp(folder, *, tool_versions, deck_style, spec, mosquito_cfd)`, which writes
`FOLDER/build.json` (sorted keys, 2-space indent, ASCII, LF, trailing newline, through a
temporary file and `os.replace`): `{"schema_version": 1, "files": {<path>: <sha256>},
"tool_versions": {...}, "deck_style": {...}, "spec_sha256": <sha256>, "mosquito_cfd":
{"commit", "dirty"}}`. `spec_sha256` is `spec_sha256(spec)`, the sha256 of the SPEC as
canonical JSON (sorted keys, separators `,` and `:`, `ensure_ascii=False`, UTF-8), so key order
and indentation do not change it. `mosquito_cfd` is the commit and dirty state of the
mosquito-cfd checkout whose `mosquito_cfd` package ran the build (the code checkout: the top
of the git checkout holding the imported module; `deck` takes no `--repo`), because its
`build_plan`, wrap widths and pinned matplotlib made the plan and the images. The code
checkout is refused unless `__init__.py`, `weekly_report.py` and `weekly_report_deck.py` of
the imported package are tracked by it (a non-editable install copies them where git does
not track them, so the commit would name code that did not run) and it is the checkout
holding the running script (whose scripts build and check the deck), with that script and
`scripts/weekly_report_deck_check.ps1` beside it both tracked by it (a copy of the scripts in a
gitignored folder of a clean checkout would run unseen). `files` holds `report.md`, `deck.json`, `make_deck.js`, `report.pptx`,
every plan `image` and every plan item's `figure.file`, keyed by their paths relative to the
folder with `/`. `tool_versions` and `deck_style` are the values the `deck` preflight read (see
Report CLI), so they describe the build, not a later run. `--plan-only` writes no stamp, and a
failed build leaves an existing one unchanged; since the plan is rewritten before the build, a
stamp left by an earlier build then no longer matches and `metadata` refuses it.

`build_metadata` reads `build.json` before anything else in the folder and raises a
`ValueError` naming `build.json` (and the file or key) when:

- it is missing ("run deck again"), not readable JSON, not an object, or its `schema_version`
  is not `1`;
- `files` is not an object of 64-hex values; a file it lists differs from the file now, or is
  gone; or a file listed above is not in it. Each of these names the file and says to run
  `deck` again. An output, plan image or figure that is gone is refused first, while the current
  files are read, with `outputs: <name> is missing from <folder>`, `outputs: plan image <path> is
  missing from <folder>` or `build stamp: figure <file> is missing`, naming the file;
- `tool_versions` does not have exactly the `tool_versions` keys below, each a non-empty
  string; or any of `text_font`, `node`, `pptxgenjs` and `jszip` is `not installed` (a deck
  exists, so the tools that built it were present);
- its `deck_style` fails the `deck_style` checks below, or differs from the `deck_style`
  argument (the helper's state now); this one names `deck_style` and `build.json`;
- `spec_sha256` is not 64 hex, or differs from `spec_sha256(spec)` (the SPEC was edited after
  the build, so the deck's notes may not show what `metadata` would record); or `mosquito_cfd`
  is not exactly a full `commit` and a bool `dirty`, or differs from `repos.mosquito_cfd` (the
  checkout moved on between `deck` and `metadata`). Each says to run `deck` again.

**Output format:** JSON with sorted keys, 2-space indent, `ensure_ascii=False`, UTF-8, LF line
endings and a trailing newline. It contains:

- `schema_version`: `1`; `report_date`; and `window` (`start`, `end`, `start_source`). The
  window is computed with `report_window(folder.resolve().parent, report_date)`. `folder.name`
  SHALL equal `report_date`.
- `generated_at`: `now` in UTC ISO-8601, ending `Z`. `now` must be aware.
- `repos.mosquito_cfd` and `repos.vault`, taken from `repos`. Each has a 40-hex `commit` and a
  `bool` `dirty`.
  - mosquito-cfd `dirty` follows `get_git_info`, which counts untracked files (#187).
  - vault `dirty` counts tracked changes outside the report folder and the deck-style helper
    folder only (the helper has its own `deck_style.dirty`).
  - The vault `commit` is HEAD when the metadata was written.
- `tool_versions`, copied from `build.json`: `python`, `matplotlib`, `freetype`, `pillow`, `zlib`
  (`zlib.ZLIB_RUNTIME_VERSION`, because PNG bytes depend on it), `platform`, `text_font`, `node`,
  `pptxgenjs` and `jszip`.
  - `text_font` is the name-ID-5 version string of the file `REPORT_TEXT_FONT` resolves to,
    read from the (3, 1, 0x409, 5) record as UTF-16BE, or else the (1, 0, 0, 5) record as
    Latin-1; or `not installed`.
  - `node` is `node --version`'s output (10 s timeout), or `not installed` when `node` is not on
    `PATH`, exits nonzero or times out.
  - `pptxgenjs` and `jszip` are each the `version` in the helper's
    `node_modules/<name>/package.json`, or `not installed`.
- `deck_style`, passed in as `build_metadata(..., deck_style=...)` (and equal to the stamp's)
  and computed by the CLI with
  `deck_style_state(helper_dir) -> dict`: the helper folder's `path` relative to its repo root,
  the full `commit` of the last commit that touched it (`git log -1 --format=%H -- <path>`),
  `dirty`, true when the folder has tracked changes or untracked files that are not ignored, and
  `package_lock_sha256`, the sha256 of its `package-lock.json` (or `null` when missing). `path`
  uses `/`. A helper with no commit, including in a repo whose HEAD is unborn, records `commit`
  `null` and `dirty` `true`; any other git failure raises a `RuntimeError`. `build_metadata`
  rejects a `deck_style` whose `path` is absolute or holds `\`, whose `commit` is neither
  `null` nor 40 hex, whose `dirty` is not a `bool`, whose `commit` is `null` while `dirty` is
  false, or whose `package_lock_sha256` is neither `null` nor 64 hex.
- `outputs`: the sha256 of `report.md`, `deck.json`, `make_deck.js`, `report.pptx`, and of every
  `image` path in the plan, keyed by their paths relative to the folder. `report.pptx` is not
  byte-reproducible (pptxgenjs stamps the build time); its hash identifies the file that was
  presented. A math image hash match is promised only when `tool_versions` match.
- `references`: each has
  - `kind` (`merged_pr` | `open_pr` | `issue` | `vault_commit` | `run`);
  - `item_title`, equal to the raw text of a report `###` line after `### ` (links included);
    the title line counts as inside its item;
  - `ref`;
  - `url`, required except for `vault_commit` and `run`;
  - `sources`, a non-empty list of entries. Each is either `{repo: "mosquito-cfd" | "vault",
    path, commit}` with a full commit, or, for a run whose metadata is in neither repo,
    `{repo: "run-copy", path, sha256, location}`: `path` is `runs/<name>.json` inside the
    report folder, `sha256` is that copy's hash, and `location` is where it was copied from, as
    text (for example `gh-04:/data/runs/x/run_metadata.json`).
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
- `no_figure` (optional; absent means none): each has `item_title` (as in `references`) and a
  non-blank `reason`, the user-visible reason the item has no figure.
- **Supplied versus computed.** SPEC supplies every `figures` field. `sha256`, `script_sha256`
  and `dpi` are checked against the files. `generated_at`, `window` and `repos` are computed;
  `tool_versions` come from the build stamp.

**Failures.** `build_metadata` SHALL raise a `ValueError` naming the field and the figure or
reference, and fill in no default, for each of:

- a missing field, or a value outside its enum;
- a `no_figure` that is not a list; an entry that is not an object, or whose `item_title` or
  `reason` is missing, not a string, or blank; two entries with the same `item_title`;
- a short SHA, or a non-`bool` `dirty`;
- a naive `now`;
- a blank caption;
- an absolute or escaping `file` or `script` path;
- a missing figure or script file, a missing `report.md`, `deck.json`, `make_deck.js` or
  `report.pptx`, or a missing plan `image`;
- a `run-copy` source whose `path` is not directly under `runs/`, whose file is missing, or
  whose `sha256` does not match the file;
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

- **WHEN** `build_metadata` runs on a folder holding `report.md`, `deck.json`, `make_deck.js`,
  `report.pptx` and the plan's two math images
- **THEN** `outputs` holds each file's sha256 under its folder-relative path. With any one of
  them removed it raises a `ValueError` containing that path

#### Scenario: Tool versions

- **WHEN** `_tool_versions(helper_dir)` runs with `hide_calibri`, `shutil.which("node")` faked
  to `None` and no helper `node_modules`; and again with the stand-in, a fake `node --version` printing
  `v22.17.1`, and fake `node_modules/pptxgenjs/package.json` and `node_modules/jszip/package.json`
  with versions `4.0.1` and `3.10.2`; and the `text_font` reader is given a fake name table with
  only the (1, 0, 0, 5) record
- **THEN** `tool_versions` has exactly the keys listed above; in the first run `text_font`,
  `node`, `pptxgenjs` and `jszip` are each `not installed`; in the second they are the
  stand-in's version string, `v22.17.1`, `4.0.1` and `3.10.2`; and the third reads the Latin-1
  record. An unreadable `package.json` for either package gives `not installed` for that one
  only

#### Scenario: Build stamp

- **WHEN** `write_build_stamp` runs on the test folder, and `build_metadata` then runs on it:
  unchanged; after one more byte is appended to each stamped file in turn (`report.md`,
  `deck.json`, `make_deck.js`, `report.pptx`, each plan image) or to a plan item's figure; with
  no `build.json`; with an empty, unparsable, list, `schema_version` 2 or file-less
  `build.json`; with one stamped file dropped from it, an extra one added, or a value that is not
  64 hex; with stamp `tool_versions` missing a key, holding an extra key, a non-string or an
  empty string; with each of `text_font`, `node`, `pptxgenjs` and `jszip` set to
  `not installed`; with a `deck_style` argument whose `commit` differs from the stamp's; with a
  SPEC whose first caption was edited after the stamp; with `repos.mosquito_cfd` at another
  commit, or dirty; and with a stamp `spec_sha256` that is not 64 hex or missing, or a stamp
  `mosquito_cfd` with a short commit, a non-bool `dirty` or missing
- **THEN** the stamp holds exactly `schema_version`, `files`, `tool_versions`, `deck_style`,
  `spec_sha256` and `mosquito_cfd`, sorted, with LF; `spec_sha256` does not change when the
  SPEC's keys are reordered; `files` maps each stamped path to its sha256; the unchanged run writes
  `metadata.json` whose `tool_versions` equal the stamp's (not this machine's), and every other
  run raises a `ValueError` naming `build.json` (and the changed file, which it also says to
  rebuild with `deck` again; the not-installed key; or `deck_style`), writing no `metadata.json`.
  Through the CLI: `metadata` refuses a `report.md` edited after the stamp, and a
  `--deck-style` helper other than the stamp's until a stamp for that helper is written; it
  records the stamp's tool versions although the helper has no `node_modules` then; and a
  helper edited after the build is refused until it is stamped again; a commit made in the
  mosquito-cfd repo after the stamp, and a caption edited in `spec.json`, are refused

#### Scenario: Helper state

- **WHEN** `deck_style_state` runs on a temporary repo whose helper folder is committed and
  clean; then has an edited tracked file; then has an untracked file; then has only an ignored
  `node_modules/`; then is untracked in a repo with commits
- **THEN** `dirty` is false, true, true, false and true, and `commit` is the last commit touching
  the folder in the first four cases and `null` in the last. In a repo with an unborn HEAD it
  returns `commit` `null` and `dirty` true without raising, and a corrupt `.git` raises a
  `RuntimeError`. With a tracked edit in the helper folder only, the vault's `dirty` (CLI) is
  false while the helper's is true

#### Scenario: Helper state validated

- **WHEN** `build_metadata` is given a `deck_style` with a short commit, with `dirty` `"false"`,
  or with `commit` `null` and `dirty` false
- **THEN** it raises a `ValueError` naming `deck_style`

#### Scenario: Run copy

- **WHEN** a `run` reference cites `{repo: "run-copy", path: "runs/a.json", sha256, location}`
  and the file matches; then the file is edited; then it is missing; then `path` is
  `../a.json`, `runs/sub/a.json`, `runs\a.json` or an absolute path
- **THEN** the first passes, and each of the others raises a `ValueError` naming the reference.
  On every platform the `outputs` keys use `/`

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
  `DIR/<date>/figures/`, `scripts/` and `deck/` and writes `.gitattributes` (Report Folder
  Layout). It prints `{"folder", "start", "end", "start_source", "kept"}`, where `kept`
  lists the files `--overwrite-draft` left in place (empty otherwise).
- `classify FILE|- [--start D --end D]` reads `gh … --json number,title,url,mergedAt,files`
  output.
  - It prints `{"included": [{number, title, url}], "excluded": [{number, title, url, reason}],
    "out_of_window": [number]}`.
  - With both bounds it filters with `in_window` on `mergedAt`. With exactly one bound it exits
    nonzero.
- `lint FOLDER SPEC.json` runs `lint_report` on `FOLDER/report.md`, read as `utf-8-sig`. It
  never reads or writes `metadata.json`.
- `deck FOLDER SPEC.json [--deck-style DIR] [--preview DIR] [--plan-only]` builds the deck, in
  this order, stopping at the first failure:
  1. `FOLDER`'s name SHALL equal `report_date`, as for `metadata`; `window` is
     `report_window(FOLDER.resolve().parent, report_date)`; the helper folder is resolved
     (`--deck-style DIR`, or else `<git -C FOLDER rev-parse --show-toplevel>/deck-style`) and
     must exist. When `FOLDER/make_deck.js` already exists, the `house_style.js` that
     `week_script_helper` reads from it SHALL be the helper folder's `house_style.js` (compared
     with `os.path.normcase` after `resolve()`); otherwise it is refused, naming both paths, or
     saying that no such require can be read, and telling the user to fix the require line or
     delete the file. This holds with `--plan-only` too, because the file is never rewritten;
  2. **preflight**, so nothing is rewritten on a machine that cannot finish: `REPORT_TEXT_FONT`
     resolves under the Figure Lint font rule (also with `--plan-only`, because the math images
     need it); and, without `--plan-only`, `shutil.which("node")` and
     `shutil.which("powershell")` are found; `node --version` (argument list, 10 s timeout)
     exits 0 and prints `v22.<minor>.<patch>`, the helper's `engines` range (otherwise it names
     the version and "Node 22"); the helper's `node_modules` exists; and the `pptxgenjs` and
     `jszip` versions in `node_modules/.package-lock.json` equal those in `package-lock.json`
     (otherwise "run `npm ci --ignore-scripts` in <helper>"). Other packages are not compared.
     It then reads the build stamp's state: `_tool_versions(helper, node_version=<the version
     node --version printed>)`, refusing with "<key> is not installed" when any of
     `text_font`, `node`, `pptxgenjs` and `jszip` is `not installed`; and
     `deck_style_state(helper)`, which refuses a helper outside a git repository; and
     the commit and dirty state of `mosquito_state(<the code checkout>)` (Build stamp), which
     refuses a checkout without git provenance or `origin/main`;
  3. `write_math_images` renders the plan's math lines, so a refused line leaves the old
     `deck.json` and images unchanged;
  4. `save_plan` writes `deck.json`;
  5. `make_deck.js` is written if missing (House Style Deck);
  6. with `--plan-only`, it stops here and prints `{"plan": <absolute path>}`;
  7. it runs `node make_deck.js <temp>` in `FOLDER` (argument list, no shell, 120 s timeout),
     with `NODE_PATH` set to the helper's `node_modules`. `<temp>` is a new name in `FOLDER`
     ending in `.pptx`, created only by Node (pptxgenjs appends `.pptx` to a name without it).
     A nonzero exit is reported as one line: the first stripped line of Node's stderr that
     matches `^[A-Za-z]*Error\b` (`Error`, `TypeError`, `SyntaxError`, ...), or else its last
     line. Node exiting 0 without writing `<temp>` is a failure;
  8. it runs `powershell -NoProfile -ExecutionPolicy Bypass -File
     scripts/weekly_report_deck_check.ps1 -Deck <temp> -Out <json> -Preview <dir>` (argument
     list, no shell, 300 s timeout, every path absolute). `<json>` is a temporary file outside
     `FOLDER`, and `<dir>` is `--preview DIR` or a new temporary folder outside `FOLDER`. Exit 2
     is reported as "PowerPoint is not available"; a timeout as "PowerPoint did not respond
     within 300 s", advising the user to close any PowerPoint dialog and run `deck` again, and to
     save their work before ending `POWERPNT` in Task Manager, because that closes every open
     presentation; any other nonzero exit with the script's stderr line. The JSON is read as
     `utf-8-sig`;
  9. it runs `compare_deck` on the JSON and `compare_media` on `<temp>`, fails on any problem
     from either, and keeps `extra_slides` for step 12;
  10. it moves the temporary file to `FOLDER/report.pptx` with `os.replace`;
  11. it writes `FOLDER/build.json` with `write_build_stamp`, the state the preflight read and
      the SPEC (Report Provenance Metadata);
  12. it prints `{"deck": <absolute path>, "uri": <file:/// link>, "preview": <folder>,
      "extra_slides": [...]}`.

  It exits nonzero, naming the cause, when the lint fails (listing the problems), `Calibri` does
  not resolve, a math line does not typeset, the helper folder is missing, a preflight check
  fails, Node or the check script fails, `compare_deck` or `compare_media` finds a problem, or
  the file cannot be
  replaced (for example while it is open in PowerPoint). The temporary deck, the helper's own
  `<temp>.tmp-*` file (left when Node is killed or fails mid-write) and the JSON are removed on
  every failure; when one of these files cannot be removed (for example while PowerPoint still
  holds the deck open), the message names every leftover path.
- `metadata FOLDER SPEC.json [--repo PATH] [--deck-style DIR]` writes `FOLDER/metadata.json`:
  - the mosquito-cfd state comes from `get_git_info(PATH)`, where `PATH` defaults to the code
    checkout (Build stamp), with its refusals, so it reads the checkout `deck` stamped;
  - `main_commit` comes from `git -C PATH rev-parse origin/main`;
  - the vault state comes from `git -C FOLDER rev-parse --show-toplevel` and
    `git status --porcelain --untracked-files=no`, with the folder and the helper folder
    excluded (the helper has its own `dirty`);
  - `deck_style` comes from `deck_style_state` on the same helper folder as `deck`; it must
    equal the state `build.json` recorded, so a helper committed, edited or swapped after the
    build is refused until `deck` runs again;
  - `tool_versions` come from `build.json`, so `node`, `pptxgenjs`, `jszip` and the font need
    not be installed when `metadata` runs.

**Rules:**

- `window` and `init` require `--reports-dir` and `--date`.
- `--date` is strict ISO `YYYY-MM-DD`.
- No default reports path appears in `src/` or `scripts/`.
- `SPEC.json` holds `report_date`, `references`, `excluded_prs`, `figures` and, optionally,
  `no_figure`. Everything else is computed.
- Each of these exits nonzero:
  - a `get_git_info` result with `error`, or without a `bool` `dirty` (the message names the
    repo);
  - a missing `origin/main` (the message names `origin/main` and the repo);
  - a FOLDER outside any git repo (the message names the folder);
  - a vault repo whose HEAD is unborn (the message names the vault).
- A failing `deck` or `metadata` leaves no partial output file. `report.pptx` and
  `metadata.json` are written to a temporary file in the same folder and moved into place with
  `os.replace`, so a failure leaves an existing one byte-unchanged and removes the temporary
  file. The math images and `deck.json` are replaced as soon as they build (steps 3 and 4), so
  after a later failure they describe the report as it now stands; they are regenerated on every
  run and hashed only by `metadata`.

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
- **WHEN** every subcommand runs; `deck` runs in-process with `--plan-only`, `--deck-style` and
  the Figure Lint stand-in, so it reaches the plan and the math images
- **THEN** the sentinel file does not exist

**The deck fakes.** In the scenarios below, "the fakes" replace `subprocess.run` and
`shutil.which` on the module the CLI calls. `which` returns a path for `node` and `powershell`
(CI's Linux runner has `node` but not `powershell`). The fake `run` fails the test for any
program other than `node` and `powershell`, and asserts that `args` is a list, `shell` is not
true, `cwd` is `FOLDER` for Node, `env["NODE_PATH"]` is the helper's `node_modules`, the
temporary deck is inside `FOLDER` and ends in `.pptx`, and the JSON and preview paths are
outside `FOLDER`. The fake check script writes `-Out` as UTF-8 with a BOM, with notes holding
`φ₀` and `–`, once with a BOM and once without. A fake `os.replace` raises only for a destination
named `report.pptx`. The helper
is a `tmp_path` folder with a `node_modules/.package-lock.json` and `package-lock.json` that
agree, unless a case says otherwise.

#### Scenario: Plan-only deck

- **WHEN** `main()` runs `deck --plan-only --deck-style <tmp>/deck-style` in-process on a copy
  of `good/` under a `tmp_path` whose path has a space (with `GIT_CEILING_DIRECTORIES` set and
  the stand-in), with `shutil.which` returning `None` for every program
- **THEN** it exits 0, `deck.json` equals the golden plan, every plan image exists, and
  `make_deck.js` exists and requires `house_style.js`

#### Scenario: Failed deck leaves no file

- **WHEN** `main()` runs `deck` in-process with the stand-in and the fakes, in each of these
  cases: the report references a missing PNG; the report has lint problems; Node exits 1 with a
  multi-line stack trace; Node exits 0 and writes nothing; Node times out; the check script
  exits 1; it exits 2; it writes non-JSON; its JSON drops a slide; the deck's copy of
  `figures/lift.png` has other bytes; `os.replace` raises
  `PermissionError` for `report.pptx`; with the JSON dropping a slide, removing the
  temporary deck raises `PermissionError` (PowerPoint still holds it); and, with Node failing,
  removing the helper's `<temp>.tmp-*` file raises `PermissionError`. The fake Node that fails
  or times out leaves a `<temp>.tmp-<pid>` file, as a killed helper does
- **THEN** it exits nonzero with a one-line stderr message and no `Traceback` that names the
  cause: the PNG reference, the lint problems, Node's `Error` line, the missing output, the
  timeout, the script's line, `PowerPoint is not available`, the JSON, the slide, `media` and
  `figures/lift.png`, or `report.pptx`; `FOLDER/report.pptx` and `FOLDER/build.json` are
  absent, or byte-unchanged if they already existed; and
  no `.report-*` file or JSON is left, except in the last two cases, whose messages also name
  the leftover file. A Node stderr whose error line is `TypeError: ...`, after a line starting
  `Errors` and before stack frames, is reported by its `TypeError` line

#### Scenario: Deck exits when a tool is missing

- **WHEN** `deck` runs in-process with `hide_calibri` and without the stand-in; or with the
  stand-in and fakes in which: the helper folder is missing; FOLDER is outside a repo and no
  `--deck-style` is given; the helper has no `node_modules`; its `node_modules` has a different
  `pptxgenjs` or `jszip` version from `package-lock.json`, or no `jszip`; `which("node")` is
  `None`; `node --version` prints `v20.18.0`, `v23.0.0`, `v220.1.0`, `v2.2.0`, `22.11.0` or
  nothing, exits 1, or times out; `which("powershell")` is `None`; or `make_deck.js` exists and
  requires another helper's `house_style.js` (also with `--plan-only`), or has no require that
  can be read; the helper is not in a git repository; or its `node_modules/jszip/package.json`
  is missing
- **THEN** it exits nonzero with a message naming `Calibri`, `deck-style`, `deck-style`,
  `node_modules`, `npm ci`, `node`, `Node 22`, `powershell`, `make_deck.js`, `git repository`
  or `jszip is not installed`; and in every case, the Calibri one included, `deck.json`, `deck/`
  and `make_deck.js` are unchanged, no `build.json` is written, and neither Node nor the check
  script ran. `--plan-only` writes no `build.json`. A stale `image-size` entry in
  `node_modules/.package-lock.json` does not stop the build; neither does a hand-edited
  `make_deck.js` that still requires the given helper

#### Scenario: Deck written

- **WHEN** `main()` runs `deck` in-process on a copy of `good/` with the stand-in and the fakes,
  Node writing a zip whose `ppt/media` holds the plan's math images and figure and the check
  script writing the committed `good/observed.json`; once with
  `--preview DIR`
- **THEN** it exits 0, `report.pptx` holds the fake Node's bytes, and it prints the path, a
  percent-encoded `file:///` link, the preview folder (a new folder outside `FOLDER` by default,
  `DIR` when given) and `extra_slides` `[]`. `build.json` records the sha256 of `report.pptx`
  (the fake Node's bytes), `report.md`, `deck.json`, `make_deck.js` and `figures/lift.png`;
  `tool_versions.node` is the version the fake `node --version` printed, `pptxgenjs` and
  `jszip` are the helper's installed versions, `text_font` is not `not installed`; and
  `deck_style` equals `deck_style_state(helper)` for the committed helper; `spec_sha256` is the
  SPEC's and `mosquito_cfd` is the code checkout's commit, clean (the tests point the code
  checkout at a temporary repository). A code checkout that is not a git repository is refused
  before anything is written or run, and `deck --repo` is a usage error. The code checkout is
  refused for a package copied into an ignored or untracked folder of a checkout, a package
  with one file untracked, a package outside git, and a script from another checkout (the
  message names both); `metadata` without `--repo` reads the code checkout. A real build runs only
  on the user's machine (task 8.4 and the acceptance run)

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

- **Contents:** `report.md`, `deck.json`, `deck/` (the math images), `make_deck.js`,
  `report.pptx`, `build.json` (the build stamp), `figures/`, `scripts/` (one script per generated figure), `runs/` (only when a
  run copy is cited), `.gitattributes` and `metadata.json`. `init` creates `figures/`,
  `scripts/` and `deck/`, and writes `.gitattributes` as `* -text` plus LF, so git stores every
  file's bytes as written and the hashes in `metadata.json` hold on any checkout, whatever
  `core.autocrlf` says. The helper folder carries the same `.gitattributes`.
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
  tracked, whether or not it is on disk: a committed report deleted from the working tree is
  still in HEAD and is not recreated as a draft.
- **An untracked folder (a draft).** `init` refuses unless `--overwrite-draft` is given.
  - That flag deletes only the draft's `report.md`, `report.pptx`, `deck.json`, `build.json`
    and `metadata.json`, and the contents of `figures/`, `scripts/`, `deck/` and `runs/`, then
    recreates the empty `figures/`, `scripts/` and `deck/` and rewrites `.gitattributes`.
  - It prints any other file it found there, for example a `report.html` or a hand-edited
    `make_deck.js`, and leaves it unchanged.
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
  `deck.json`, `build.json`, `deck/1-key.png`, `runs/a.json`, `figures/a.png`, `make_deck.js`, an unlisted
  `notes.txt` and a leftover `report.html`
- **WHEN** `init --overwrite-draft` runs
- **THEN** `figures/`, `scripts/` and `deck/` are empty, `runs/` has no files, `metadata.json`,
  `report.pptx`, `deck.json` and `build.json` are gone, `.gitattributes` holds exactly `* -text` and LF, and
  `make_deck.js`, `notes.txt` and `report.html` are byte-unchanged and named in the output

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

1. **Look at the preview.** `deck` has already compared the deck with the plan through
   PowerPoint and exported every slide (`slide-<n>.png`) into a scratch folder, never the report
   folder.
   - Look at every image for text overflow, overlap, crowding, a line set as `_` or `^` text, and
     an unreadable figure.
   - Fix any problem by revising `report.md`, the figure, or (for a one-off slide)
     `make_deck.js`, then rerun Step 6. A problem in the helper's layout is reported to the user
     as a helper change, which is a separate vault commit (Vault Commit Gate).
2. **Ask the user to check the deck.**
   - Print the absolute path of `report.pptx` and its `file:///` link, built with
     `Path.resolve().as_uri()` so that spaces are percent-encoded, and the preview folder.
   - Ask the user to open it, run Slide Show from slide 1 (F5), and answer each question with
     yes, or with the numbers of the slides that fail:
     1. Is every line readable, with room between lines?
     2. Do variables and equations look like LaTeX, with no underscores?
     3. Click each PR link: does it open the PR?
     4. Does every slide have speaker notes?
     5. Does each click add one line, in reading order, and is any slide still crowded?
     6. Can someone outside the project read each panel sentence and each definition without
        the notes?
     7. Paste one definitions slide and its item slide into a lab-meeting deck: do the title,
        rule, footer, fonts and clicks match without edits?
     8. Is every symbol in a figure's labels either defined on the definitions slide or
        explained in the caption?
   - List every SPEC `no_figure` entry with its reason, and ask whether each item really has
     nothing to show.
   - Say what the check is not: numbers, sources and links are checked by the lint and
     `compare_deck`, so the user is not asked to review content here.

The command SHALL record the user's answers in its summary. If the check fails, the command revises
and rebuilds. It does not commit until the user has confirmed the deck check.

#### Scenario: Deck check comes before the commit OK

- **WHEN** the command file is read
- **THEN** Step 7 contains every deck-check anchor, and the "only after the user's explicit OK"
  commit anchor appears only in a later section

#### Scenario: Failed deck check is revised, not committed

- **WHEN** the user reports a crowded slide, or a missing note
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
   - `report.md`, `report.pptx`, the plan, the math images and the figures are never changed
     after the OK. Only `metadata.json` is regenerated.
   - If the rerun fails, stop and commit nothing.
   - If the rerun's `window` differs from the window in the `metadata.json` being replaced, stop
     and commit nothing. The deck's notes state the old window, so it must be rebuilt and checked
     again.
5. Compute the helper's state afresh (`deck_style_state`, whether or not `metadata` was
     rerun), and compare it with `deck_style` in `metadata.json`. If it is dirty, has a null
     commit, or differs from the recorded state, stop and commit nothing: a helper change needs
     its own commit first (below), then the deck is rebuilt and checked again.
6. Run `git add -- <folder>`.
   - **Add failure.** If the add fails, unstage with `git rm -r --cached --quiet -- <folder>`
     (this works with an unborn HEAD), report, and stop.
   - **Expected set.** It is expressed relative to `<root>`: each entry is `<prefix><date>/`
     plus a folder-relative path, where `<prefix>` is
     `git -C <reports_dir> rev-parse --show-prefix`. The entries are:
     - `report.md`, `deck.json`, `make_deck.js`, `report.pptx`, `build.json`,
       `.gitattributes` and `metadata.json`;
     - every plan `image` (the `deck/*.png` files);
     - every `figures[].file`;
     - every `figures[].script` present in the metadata;
     - every `run-copy` source `path`.
   - **Check.** `git diff --cached --name-only -z` (root-relative and NUL-terminated; drop the
     trailing empty field) SHALL list exactly the expected set.
   - **Difference.** On any difference, unstage the folder the same way, report the
     difference, and stop. A file missing from the list is reported as "ignored by the vault
     .gitignore" when `git check-ignore` matches it.
7. Run `git commit -m "weekly-report: <date>" -- <folder>`. If the commit fails:
   - unstage the folder the same way (a failure of that unstage is reported, not treated as a
     new stop condition);
   - report, and stop.
8. Check that `git show -z --name-only --format= HEAD` lists exactly the expected set. On any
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

**The helper's own commit.** A change to the helper folder is committed only after the user's
explicit OK on its diff, as its own commit, never together with a report folder. It follows
steps 1 to 3, then `git add -- <helper folder>`, a check that `git diff --cached --name-only -z`
lists only paths inside the helper folder (and no `node_modules/` path), and
`git commit -m "deck-style: <one-line summary>" -- <helper folder>`. On any failure it unstages
with `git restore --staged -- <helper folder>`, which keeps already-tracked files tracked (or
`git rm -r --cached --quiet -- <helper folder>` when HEAD is unborn), reports, and stops.

#### Scenario: Commit waits for OK

- **WHEN** the draft is complete
- **THEN** the command shows the report, its figures, the excluded-PR list and the deck's path
  and `file:///` link, and stops until the deck check is confirmed and the OK given

#### Scenario: Uncommitted helper blocks the report commit

- **WHEN** the refreshed metadata records `deck_style.dirty` true or `deck_style.commit` null
- **THEN** the command stops before `git add`, commits nothing, and offers the helper's own
  commit; after that commit the deck is rebuilt and checked again. This is runtime behaviour,
  pinned by the Step 8 text and exercised in the acceptance run

#### Scenario: Staged user work blocks the commit

- **WHEN** the vault index already holds staged changes
- **THEN** the command stops, reports them, and commits nothing

#### Scenario: Unexpected staged file blocks the commit

- **WHEN** `git add -- <folder>` stages a file outside the expected set
- **THEN** the command unstages the folder, reports the file, and commits nothing

#### Scenario: Wrong committed set is not auto-repaired

- **WHEN** step 8 finds a difference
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

No other `## ` heading is allowed.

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
  Step 2, where every `gh pr list` or `gh issue list` line also has `--limit`;
- `gh api --paginate`, in Step 3;
- the deck-check anchors, in Step 7:
  - `file:///`, `slide-<n>.png`, "scratch folder", "crowding";
  - "Slide Show", "room between lines", "look like LaTeX", "open the PR", "speaker notes",
    "each click add one line", "outside the project", "lab-meeting deck", "figure's labels",
    "`no_figure` entry";
  - "until the user has confirmed the deck check".

  Because the commit-OK anchor is pinned in Step 8, section order puts the deck check before the
  commit OK;
- `scripts/weekly_report.py deck`, in Step 6;
- `report.pptx`, `deck.json`, `make_deck.js` and `.gitattributes` in the expected set, and
  "deck check", in
  Step 8; the step-4 window check ("rebuilt and checked again") and the helper check
  (`deck_style_state`), in Step 8; and the helper commit (`deck-style:`), in Step 8;
- `Calibri`, `node`, `PowerPoint` and `deck-style`, in Prerequisites;
- `report_style()`, "Step 3's file list" and `no_figure`, in Step 4 (the figure search order:
  the item's own PRs, from the paginated list Step 3 fetched, then repo figures on `origin/main`
  its sources name, then a generated figure);
- `**Defined:**`, `**Terms:**` and "result PRs", in Step 5;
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
`weekly_report.py render`, `import markdown`, `markdown>=`, `STIX`, `python-pptx` and
`**Symbols:**` SHALL appear nowhere in the command file, and it SHALL
name no Google Docs or Google Drive tool (an `mcp__` name containing `Google`).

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

- **WHEN** a synthetic document mentions `report.html` or `STIX Two Text`, runs
  `weekly_report.py render`, or names `mcp__claude_ai_Google_Drive__create_file`
- **THEN** the checker raises an `AssertionError`

### Requirement: Maintainer Path Stays Out of Code

The maintainer's reports path SHALL appear only in the command file's Step 1 example. A test
extracts the `--reports-dir` value from that example, then asserts the value appears in no file
under `src/` or `scripts/`.

#### Scenario: Path leak fails

- **WHEN** a file under `scripts/` contains the extracted path
- **THEN** the test fails, naming that file

