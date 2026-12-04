# Review reconciliation: add-weekly-report-command

Round-1 file:line citations refer to the round-1 revision. Round-3 text supersedes them. See the round-2 section for current locations.

## Round 1

Round 1 reviewers were subagents 1–6: 1 sonnet, 2 opus, 3 opus, 4 sonnet, 5 sonnet, 6 opus.
Verdict: **BLOCKED**. Each entry gives:

- the finding, quoted verbatim;
- where it is addressed, as file:line in this change.

## BLOCKING

### R1-B1: Archive rule contradiction (Spec Quality BLOCKING-1, TDD B1)
- **Finding:** "An archive-titled PR that touches a non-doc file … is both excluded (rule 1) and
  must be included." Also: "`45f2cf7` (#238) touches `tests/test_flight_scale.py`;
  `5c462fa` (#229) touches `tests/test_settling_results.py`."
- **Addressed:** The archive rule is now evaluated first and applies "whatever files it
  changes". The "SHALL be included, whatever its title" sentence is removed.
  - `specs/.../spec.md:87`, rule 1.
  - The scenario "Archive PR that also touches tests is excluded" uses the #238 file list.
  - Rationale in `design.md` D2.

### R1-B2: Regression table not a test (TDD B2)
- **Finding:** "Commit `tests/fixtures/weekly_report/merged_prs.json`, captured once with
  `gh pr view <n> --json number,title,files` … Each row carries a hand-written expected
  `(decision, reason)`. The test never calls `gh` or the network."
- **Addressed:**
  - `spec.md:144`: the scenario "Real PRs regression table" carries the reviewer's verdict
    table.
  - `tasks.md:47`: task 2.3 adds the capture-once fixture with hand-written verdicts.

### R1-B3: Error messages not asserted (TDD B3)
- **Finding:** "require `pytest.raises(..., match=re.escape(<named thing>))` for every one."
- **Addressed:**
  - `tasks.md:12`, "How to work": a global rule.
  - The spec scenarios now say "whose message contains …" (e.g. the Short SHA and Empty file
    list scenarios).

### R1-B4: Personal path in normative text and in CI (Docs BLOCKING 1, CI I2, Spec I-7, TDD I3)
- **Finding:** "make the spec path-agnostic … `reports_dir` is required (CLI `--reports-dir`)
  … Change the structure test to require 'a default/override path is stated', not the literal
  string." Also: "add a guard that the literal vault path does not appear in `src/`."
- **Addressed:**
  - `spec.md:520`: "`--reports-dir` is required. No default path appears in `src/` or
    `scripts/`."
  - The CI-Enforced Command Structure requirement: the test checks only that a `--reports-dir`
    example exists in Step 1, and a separate test enforces that the literal path is absent.
  - `tasks.md` 5.1 adds the literal-path-absent test.
  - The `D:\tmp\reports` scenario is replaced with `<tmp_path>`.

### R1-B5: Vault commit can sweep in staged work (Git B1)
- **Finding:** Use `git -C <reports_dir> rev-parse --show-toplevel` … `git diff --cached
  --quiet` … `git add -- "<path>"` … `git commit -m ... -- "<path>"` … verify
  `git show --name-only HEAD` … `git branch --show-current` … "Never push, never use
  `--amend`, and never use `--no-verify`."
- **Addressed:**
  - `spec.md:569-576`: each command is a numbered step, verbatim.
  - `spec.md:578` covers no push, amend or `--no-verify`.
  - The scenario "Staged user work blocks the commit".
  - The CI test pins each numbered git command in Step 8.

### R1-B6: Pre-existing or half-written date folder (Git B2, Spec I-8)
- **Finding:** "If the folder is tracked, refuse to overwrite … If the folder is an uncommitted
  draft, overwrite only after the user confirms … have `report_window` require
  `metadata.json`."
- **Addressed:**
  - `spec.md:9`: a previous report must contain `metadata.json`.
  - `spec.md:548`: `init` refuses a tracked folder, and a draft only with `--overwrite-draft`
    after the user confirms.
  - Scenarios "Committed report is never overwritten", "Draft overwrite needs the flag" and
    "Unfinished or invalid folders are ignored".

### R1-B7: Test-first commits make CI red (Git B3)
- **Finding:** "Write and run each failing test locally … then commit test and implementation
  together, so every pushed commit is green."
- **Addressed:** `tasks.md:9`, "Green commits". The red state is recorded in the PR 2
  description.

### R1-B8: "Unit" undefined in a nondimensional code base (Physics B-1)
- **Finding:** "`(–)` SHALL be used only for coefficients, ratios and normalized errors. A time
  axis SHALL NOT be solver time when the figure compares configurations of different f*."
  Also the scenario with "`Time (–)` … lint_figure reports the time axis as unscaled."
- **Addressed:**
  - `spec.md:264`: time labeled `(–)` is rejected as unscaled, and is to be shown in
    `(wingbeats)` = t·f* or as τ. The `(–)` scope is stated.
  - The scenario "Unscaled time rejected" at `spec.md:301`.
  - `chords`, `wingbeats`, `deg` and `rad` are in `REPORT_UNITS`.

### R1-B9: Unit check unfailable; dash variants (Physics B-2)
- **Finding:** "`lint_figure` SHALL take the unit as the **last** parenthesized group … accept
  it only if it is in `REPORT_UNITS` … `(-)`, `(−)` and `(—)` SHALL be rejected with a message
  telling the author to use `(–)`."
- **Addressed:**
  - `spec.md:261`: the `REPORT_UNITS` allowlist, matched exactly, with the reviewer's list plus
    `ms`, `Pa`, `h`, `cells` and `steps`.
  - Lookalike dashes are rejected with a hint, `spec.md:291`.
  - Scenarios: `CFD (true)` is rejected, `R² (cycle-mean) (–)` is accepted.

### R1-B10: Reused figure can predate a convention fix (Physics B-3)
- **Finding:** "A reused figure SHALL be taken from … `repos.mosquito_cfd.commit` (current main)
  … byte-identical … A figure … made by a module changed since by a convention-fix PR listed in
  `CONVENTION_FIXES` (#108, #109, #141, #181) SHALL be regenerated … open or draft PR … captioned
  'provisional (unmerged PR #N)'." Also: "a reused figure's `source_commit` must equal
  `repos.mosquito_cfd.commit`, or it raises `ValueError`."
- **Addressed:**
  - `spec.md:352-356`: `reused_figure_is_current`, with `CONVENTION_FIXES` = PRs #126, #147,
    #168 and #209, which close #108, #109, #141 and #181 (confirmed with
    `gh issue view --json closedByPullRequestsReferences`).
  - The byte-identity check.
  - The `Provisional (unmerged PR #N):` caption.
  - `build_metadata` raises on `source_commit` ≠ `repos.mosquito_cfd.commit` (scenario "Stale
    reused figure rejected").
- **Deviation, stated:** a figure is regenerated unless it was last changed after **every** fix
  commit. This is stricter than "made by a module changed since". The reasoning is in
  `design.md` D5.

## IMPORTANT

| ID | Finding (verbatim excerpt) | Where addressed |
|---|---|---|
| R1-I1 | Content Format scenarios untestable: "Add `lint_report(path)` (deterministic: item count <=5, …, no URL of an excluded PR, every included PR URL present)" (Spec I-1, TDD I1, Docs 3) | `spec.md:155` Report Lint, with all the listed rules plus the glossary and R²-seeds checks. `spec.md:210` states the prompt-contract limit honestly. `tasks.md` 4.2 and 6.1 |
| R1-I2 | "Spec/design mismatch in Figure Standard … 'Reused figure that fails is redrawn' … `label_check` scenario" (Spec I-2) | Reused Figure Policy requirement (visual check, redraw); `label_check` enum in Provenance |
| R1-I3 | "tasks test things the spec has no scenario for" (Spec I-3) | Spec scenarios added: width, size boundaries, 3-D, caption, CLI malformed input; tasks no longer claim a strict "one per scenario" for extras |
| R1-I4 | "window boundary inclusivity … State 'start exclusive, end inclusive' or similar" (Spec I-4); "[start 00:00, end 00:00) in America/Los_Angeles" (Physics I-7); "`in_window(merged_at_utc, window, tz)`" (TDD I8) | `spec.md:58` Window Membership, with the reviewer's interval and zone verbatim and the 23:00 PT and boundary scenarios |
| R1-I5 | Window edge cases: later folder, `2026-02-30`, `2026-1-5`, `.bak`, exactly 7 days, path is a file, `datetime` (TDD I9) | `spec.md` Report Window scenarios; `tasks.md` 2.1 |
| R1-I6 | "CI-structure requirement … Name the step headings in the spec" (Spec I-5); structural self-tests: deleted, moved, negated, missing heading (TDD I2) | CI-Enforced Command Structure names every heading and section bounds; synthetic self-tests in `tasks.md:137` |
| R1-I7 | Provenance scenario not assertable; `items` kinds enum only in design (Spec I-6); end-to-end reproducibility test (TDD I4) | Provenance requirement: enums in the spec; scenario rewritten as the reviewer's two-run sha256 test |
| R1-I8 | "CLI deliverable not specced" (Spec); CLI harness and error paths (TDD I8) | `spec.md:503` Report CLI; `tasks.md` 5.1 |
| R1-I9 | "Task 1.1 says the test 'fails before the lock update'. With uv's defaults it won't" … "`uv add --group dev \"markdown>=3.7\"`" (CI I1) | `tasks.md:27`. The `--locked` CI change is **deferred**: it is a CI-wide change outside this scope. Proposed as a follow-up issue, filed only with the user's OK; `uv lock --check` is run locally (`tasks.md:169`) |
| R1-I10 | "`savefig(..., metadata={\"Software\": None})` … record the platform … Record `markdown.__version__`" (CI I3); FreeType version, DPI (Physics I-4) | `spec.md:280-281`, `spec.md:440` `tool_versions`; reproducibility caveat at `spec.md:474` |
| R1-I11 | "Images pick up `markdown` … no build step changes" (CI I4) | `proposal.md:59` |
| R1-I12 | Force and moment axes: frame, sign and normalization (Physics I-1) | `spec.md:267-268` lint rule (`lab`/`wing`). Normalization and "about the hinge" in captions are a visual-check item in the Step 4 command checklist. The regex enforces frame only, because normalization text lives in the caption |
| R1-I13 | Statistics: "≥ 5 seeds … baseline … `(1 seed)` … GCI … smaller than that uncertainty SHALL NOT be called an effect" (Physics I-2) | `spec.md:224-227`; the `(1 seed)` mechanical check in Report Lint |
| R1-I14 | "Every number … from a linked PR, issue or a file recorded in `metadata.json` `items[].sources` (path plus commit) … worst case alongside the mean" (Physics I-3) | `spec.md:219-223`; `sources` required at `spec.md:442` |
| R1-I15 | "`save_report_figure` SHALL save at a fixed `REPORT_DPI`, and `render_html` SHALL set each `<img>` `width` … extend the minimum to all text" (Physics I-5) | `spec.md:273-274`, `spec.md:280`, `spec.md:392` |
| R1-I16 | "In plain terms … SHALL NOT make a claim stronger or wider than its Conclusion … *Anopheles coluzzii*" (Physics I-6) | `spec.md:229-233`; pinned as an anchor at `spec.md:242` |
| R1-I17 | DRY: spec normative, design rationale only; enums moved into spec (Docs 2) | `design.md` rewritten to rationale only ("The spec is the normative source"); proposal reduced to names |
| R1-I18 | Audience not concrete; seed glossary; worked example; notation source (Docs 4, Physics S-2) | `spec.md:213-235` Content Rules; worked example built from PR #246 (`tasks.md` 5.2); notation list inline |
| R1-I19 | Missed docs: project.md location, CHANGELOG, Prerequisites (Docs 5, 6) | `proposal.md:57`, `tasks.md:148`. CHANGELOG: the reviewer assumed it exists, but `ls CHANGELOG.md` shows none, so this is stated at `proposal.md:63`. Prerequisites in `tasks.md` 5.2 |
| R1-I20 | Task 2.3 mis-ordered (Git I3) | `tasks.md:121`, moved to 4.4 after the lazy imports exist |
| R1-I21 | Vault commit mechanics not in the spec (Git I4) | Vault Commit Gate requirement (R1-B5) |
| R1-I22 | PR strategy not stated (Git I5) | `tasks.md` "How to work": PR 1 proposal, PR 2 implementation, archive |
| R1-I23 | "Define dirty for the vault … Record 'HEAD at drafting time'" (Git I6, TDD I5) | `spec.md:437-439`; `design.md` D6 |
| R1-I24 | "the draft is left untracked on rejection and the command never deletes it" (Git I7) | `spec.md:578-579` |
| R1-I25 | Metadata validation gaps (TDD I5) | Provenance raise list; `tasks.md` 4.3; git state reuses `get_git_info` (`tasks.md` 5.1) |
| R1-I26 | Figure-lint edge cases: twinx, sharex/label_outer, colorbar long axis, axis off, empty, suptitle, `_child0`, fig.legend, scatter/bar, unit regex corners, 6.5/6.51, 9/8.9, caption, existing file unchanged (TDD I6) | Figure Lint rules and scenarios; `tasks.md` 3.1 |
| R1-I27 | render_html cases: spaces, relative to report.md, non-PNG, remote, raw HTML, code spans, repeats, `../`, bare URLs, charset, CRLF, alt file name, golden HTML (TDD I7) | Paste-Ready HTML requirement; bare URLs are rejected by Report Lint; `tasks.md` 4.1 |
| R1-I28 | Verification gaps: `uv lock --check`, CI's exact command, openspec validate, Windows CLI smoke, WSL run (TDD I10) | `tasks.md` 6.2–6.4 |

## SUGGESTIONS taken

- `ImportError` naming the group (CI S1, TDD S3): `spec.md:398`.
- BSD-3-Clause wording (CI S2).
- No `gh`/network in tests (CI S3).
- 100-file guard (CI S4, TDD S2): `spec.md:96`.
- Path forms in `classify_pr` (TDD S1): `spec.md:89`.
- Rollback (Git S1): `design.md`.
- Acceptance before merge (Git S2).
- Changelog and project.md edits in PR 2 (Git S3).
- CRLF (Git S4).
- Named mutants (Docs 8): `tasks.md` "How to work".

## SUGGESTIONS not taken

- The diverging colormap (Physics S-3) and log-scale labels (S-5) are left to the visual check;
  they are not separate lint rules.
- The `Purpose` section is added at archive time, as in the precedent specs.

## Round 2

Round 2 reviewers: 1 sonnet, 2 opus, 3 opus, 4 sonnet, 5 sonnet, 6 opus. Verdict: **BLOCKED**
(TDD B-1..B-3, Physics B-1). After round 2 the user chose to keep the full scope. Locations
below name the requirement (S §<Requirement>), which stays stable across edits
(S = `specs/weekly-report-command/spec.md`, T = `tasks.md`,
P = `proposal.md`, D = `design.md`).

### Corrections to the round-1 reconciliation

- **R1-I3** claimed that scenarios for 3-D, empty axes, axis-off, caption, title, suffix/parent
  were added. They had not been (Spec Quality round 2, item 1). They are now in S Figure Lint,
  as "3-D axes need a z-label", "Axis off and empty axes", "Caption rules", "Single-axes title",
  "Multi-axes title" and "Bad target path". The other listed rules now have scenarios too:
  "Datetime rejected", "Markdown missing", "Code stays text", the Item limits scenarios,
  "Missing label", "Non-bool dirty rejected", "Byte mismatch is not current", "Provisional
  caption enforced" and "Archive title with leading whitespace".
- **R1-I12** was CONTRADICTED (Physics round 2: "No such item exists anywhere in the change").
  Normalization and the hinge are now linted from the caption at S §Figure Lint ("the caption SHALL
  contain `F_ref` or `normalized by` … `about the hinge`"), with the scenario "Moment caption
  needs the hinge".

### BLOCKING

| ID | Finding (verbatim excerpt) | Where addressed |
|---|---|---|
| R2-B1 (TDD B-1) | "`lint FOLDER SPEC.json` runs `lint_report` on `FOLDER/report.md` with the `items`, `excluded_prs` and `figures` of SPEC.json. It never reads or writes `metadata.json`." | S §Report CLI, verbatim. Scenario "Lint does not create metadata". Write order lint → render → metadata in Folder Layout |
| R2-B2 (TDD B-2) | "one `## ` title line first; items `### <title>`; … `**Why:**`, `**Result:**`, `**Conclusion:**`, in that order … `## Next` with `- ` bullets, last … `(?<!\w)(R²\|GCI\|CFL\|RMSE\|Re)(?!\w)` … `/pull/<n>` followed by a non-digit or end" | S §Report Lint grammar. Glossary regex and PR match in the Report Lint list. Scenarios "Similar PR number is not a leak", "Glossary word boundaries", "Item limits at the boundary" |
| R2-B3 (TDD B-3) | "No `xfail` marker is used anywhere in this change." The ImportError test moves to 4.1 with `monkeypatch.setitem` | T:12 verbatim. S scenario "Markdown missing" (`monkeypatch.setitem`). Commit 1 checked with `uv lock --check` and a version print (T 1.2) |
| R2-B4 (Physics B-1) | "`\bC_?\{?[FM]\b\|\bC[FM]_\|\b[FM]_?\{?[xyz]\b\|\bforces?\b\|\bmoments?\b(?! of)\|\btorque\b` (case-insensitive, after stripping `$`, `\mathrm`, braces) SHALL contain `lab-frame`, `lab frame`, `wing-frame`, `wing frame`, `body-frame` or `body frame` as a whole phrase. `on wing`/`on the wing` does not name a frame." | S §Figure Lint, with the regex applied after stripping braces, so `\{?` is unnecessary. Scope covers labels, colorbar labels and legend entries (Physics I-2). The reviewer's four scenarios are added: "Sign wording is not a frame", "Non-force labels are not frame-checked", "Framed force accepted", "Legend entry is frame-checked" |

### IMPORTANT

| ID | Finding (excerpt) | Where addressed |
|---|---|---|
| Git N1 | A rejected draft with `metadata.json` shrinks the next window. "count only reports tracked in git (`git ls-files`)" | S §Report Window, scenarios "Rejected draft does not count" and "Not a git repo" **Superseded in round 3:** the window now uses committed reports (`ls-tree` of HEAD); see TDD I-2 and round 4. |
| Git N2 | `rev-parse` failure undefined; "tracked" undefined | S §Vault Commit Gate step 1 (stop and report); S Folder Layout: tracked = `ls-files -- <date>` non-empty, and no repo means untracked **Superseded in round 3/4:** tracked = index or HEAD (`ls-files` or unprefixed `ls-tree`); see round 4 B1. |
| Git N3 | A failed commit leaves the folder staged: "`git restore --staged -- <folder>`" | S §Vault Commit Gate |
| Git N4 | The step-5 check is one-sided: "Require that the set equals the folder's expected files" | S §Vault Commit Gate ("exactly these") |
| Git N5 | The recorded vault commit can go stale: "compare HEAD to the recorded value" | S §Vault Commit Gate (rerun `metadata` if different) |
| Git N6 / CI xfail nit | The task-1.1 xfail is not CI-safe | R2-B3 |
| Git N7 | What `--overwrite-draft` overwrites | S §Report Folder Layout and Re-runs (deletes the listed draft files, then recreates the directories). Scenario "Draft cleared with the flag" |
| Git N8 | The acceptance run conflicts with the PR plan: "run acceptance with a scratch `--reports-dir`" | T:143 (scratch repo; the first real report runs from main after merge) |
| Spec 1 | CLI rule contradicts the subcommand signatures | S Report CLI: "`window` and `init` require `--reports-dir` and `--date`" |
| Spec 2 | `lint` cannot run before `metadata.json` | R2-B1 |
| Spec 3 | `build_metadata` vs CLI on git state; SPEC fields undefined | S: `build_metadata(folder, spec, *, now, repos, main_commit)`. SPEC.json fields listed in Report CLI |
| Spec 4/5 | Header contradiction; grammar not enforced | R2-B2 |
| Spec 6 | Excluded-PR URL has no URL | `url` added to `excluded_prs` (S §Report Provenance Metadata); match rule in R2-B2 |
| Spec 7 | `items` is ambiguous | Renamed `references`, with `item_title` (S §Report Provenance Metadata) |
| Spec 8 | URL required for `vault_commit`/`run` | S: "`url`, required except for `vault_commit` and `run`" |
| Spec 9 | `sources` has no repo | S §Report Provenance Metadata `{repo, path, commit}` |
| Spec 10 | `figures.file` form | S: "relative to the report folder (e.g. `figures/a.png`)" |
| Spec 11 / Physics B-1 | Frame regex false positives and negatives | R2-B4 |
| Spec 12 / Physics I-3 | `Re` substring matching; weak seeds check: "`N seeds` with N ≥ 5, or `(n seed[s])` stating the actual n < 5" | S §Report Content Rules rule. Report Lint seeds rule and scenarios "Seed counts" / "Seed counts accepted". Metric list `R²`, `R2`, `R^2`, `RMSE`, `skill` on Result, Conclusion and In plain terms lines |
| Spec 13 / TDD I-2 | "Unscaled time" premise untestable: "WHEN an axis label is `Time (–)` or `t (–)`" | S §Figure Lint time-axis definition (Physics S-1 rule). Scenarios "Unscaled time rejected" and "Scaled time accepted" |
| Spec 14 | "Single-axes" undefined | S: colorbar and twin axes excluded from the count. Scenarios "Single-axes title" and "Multi-axes title" |
| Spec 15 | Unit must be last vs `Force (N) per wing` | S: "The label SHALL end with a parenthesized unit". Scenario "Unit must end the label" |
| Spec 16 / Physics S-2,S-3 | Ancestry semantics; renames | S §Reused Figure Policy (`--diff-filter=AM --no-follow`; "equals, or descends from"). Scenario "Figure changed by the fix commit itself is current"; T 3.2 rename test **Superseded in round 3:** `--find-object` replaced `--diff-filter=AM` (R3-B1). |
| Spec 17 | `init` outside a repo; what the flag does | Git N2 / N7 |
| Spec 18 | Collection steps not specified | S §Report Sources |
| Spec 19 / TDD I-7 | Negated-gate mechanism: "has no `not`, `never` or `don't` before the anchor … the never-rule sentence must begin with `Never`" | S §CI-Enforced Command Structure, verbatim. Scenarios "Negated gate fails" and "Push outside the never-rule fails" |
| Spec 20 | The 100-file rule is a dead end | Kept as fail-closed: a ≥100-file PR makes the user check it by hand. The command's Step 3 tells the user to run `gh api --paginate` on that PR and classify it manually. **Not** a `needs-manual` bucket: classifying a truncated list risks a wrong verdict, and such PRs are rare |
| Spec 21 / TDD S7 | Output schemas unspecified | S: `ReportWindow` NamedTuple; problems are `list[str]`; CLI JSON keys in Report CLI |
| Spec 22 / TDD I-5 | `render_html` details: extensions, rounding, PNG test | S §Paste-Ready HTML (`fenced_code` only; `round(px / dpi * 96)` integer; magic bytes; `ensure_ascii=False` for metadata) |
| Spec 23 / TDD I-3 | Provisional prefix not enforced; `label_check` vs `origin` | S Provenance failures: both. Scenario "Provisional caption enforced" |
| Spec 24 / Physics I-6 | Plain-terms species ambiguity; claims allowed elsewhere: "No line of an item says anything about real mosquito flight unless mapped like-for-like … A claim made at a matched Re SHALL state that the reduced frequency k is not matched." | S §Report Content Rules, verbatim in substance, applied to every line |
| Spec 25 / TDD I-4 | Worked-example test has no metadata | S scenarios "Worked example passes the lint" (the reviewer's wrapper verbatim) and "Example without its plain-terms line fails" |
| TDD I-1 / CI I-1 | CONVENTION_FIXES pin always skipped in CI. Option (a): "`fetch-depth: 0` / `filter: blob:none`". Plus `fixes=` parameter, fail-closed on a missing SHA, subject-line matching | P:28; T 1.4. S §Reused Figure Policy (`fixes=` parameter; missing SHA raises). Pin scenario uses `git log --format="%H %s"` with `\(#(126\|147\|168\|209)\)$` and skips only on a shallow clone |
| TDD I-6 | Hash test proves little: "tool_versions equal the running interpreter's … fresh subprocess with `MPLCONFIGDIR`" | S scenario "Generated figure is reproducible from the folder" |
| TDD I-8 / CI I-2 | Line endings: "`*.html text eol=lf` … the CRLF test writes `report.md` with `\r\n` into `tmp_path`" | P:30, T 1.3, T 4.1, S scenario "Line endings" |
| TDD I-9 | `metadata` git injection: "`metadata FOLDER SPEC.json [--repo PATH]` … A `get_git_info` result with `error` or without a bool `dirty` exits nonzero" | S Report CLI, verbatim; T 5.1. The B3 message holes are now in scenarios (`tzinfo`, `datetime.date`, "containing the reference") |
| CI I-3 | Pillow missing from `tool_versions` | S §Report Provenance Metadata |
| CI I-4 / TDD S1 | tzdata only transitive: "`uv add --group dev tzdata` … construct the ZoneInfo lazily" | P:26, T 1.2, S Window Membership ("built lazily"), T 4.4 |
| Physics I-4 | Reused figures mis-sized: "`width` = pixel width ÷ the PNG's `pHYs` dpi × 96. A PNG with no `pHYs` chunk raises" | S §Paste-Ready HTML; scenarios "Reused 150-dpi figure sized correctly" and "Rejected references" (no `pHYs`); `dpi` field on every figure |
| Physics I-5 | "current main" never checked: "`build_metadata` SHALL raise when … `repos.mosquito_cfd.commit` ≠ `git rev-parse main` (passed in as `main_commit`)" | S Provenance failures (`main_commit`); S §Reused Figure Policy (run from `origin/main` with a clean tree); scenario "Off-main reuse rejected". Uses `origin/main`, not local `main`, so a stale local branch cannot pass |
| Physics I-7 | Open convention issues: "list … (at minimum #202, #203, #207, #208) in Step 4 … redrawn or captioned with that issue number" | S §Reused Figure Policy; scenario "Open convention issues listed"; pinned anchor |
| Docs I1 | Wrong task cross-references | The spec no longer cites task numbers ("the acceptance run"); D cites task 6.1 |
| Docs I2 | Spec too heavy; design duplicates spec | Content Rules moved first. D rewritten to reasons only, each pointing to its requirement. Proposal's function list is now one bullet. The spec is still long (user decision: full scope) |
| Docs I3 | Vault path in change docs | T 6.1/6.2 use `<scratch root>` and "the command file's `--reports-dir` example"; D Context says "a separate git repo" with no path |

### SUGGESTIONS taken

- **Docs S2/S3:** Step 0 is defined in Report Sources, and SPEC.json is defined.
- **Docs S4:** this round-2 section.
- **Docs S5:** Impact uses test globs.
- **Git:** commit message `weekly-report: <date>`; absolute, quoted paths; rollback note on
  refused re-init; branch name for PR 2; `advances #N`.
- **CI S-1:** UTF-8 everywhere, and a non-ASCII title test.
- **CI S-2:** shared temp-repo helper following `_make_repo`.
- **CI S-4:** `monkeypatch.setitem`.
- **CI S-5:** uv version check (T 1.1).
- **TDD S2:** `draw_without_rendering`.
- **TDD S3:** golden-HTML regeneration note.
- **TDD S4:** the path test extracts the path from the command file (S Maintainer Path).
- **TDD S5:** boundary scenarios.
- **TDD S6:** `spec_from_file_location`, a no-gh patch test, and a no-Traceback check.
- **TDD Part 4:** `-rs`, `git ls-files` of the fixtures, WSL-native clone, mutation record, and
  a staged-work rehearsal.
- **Physics S-4:** units added (`mm²`, `mm⁴`, `mg`, `m²/s`, `°C`, `deg/s`, `rad/s`, `μN`, `mN`,
  `N·m`, `1/s`, `mm/s`); `°` dropped in favour of `deg`.
- **Physics S-5:** "grid uncertainty unknown" and convergence status.
- **Physics S-6:** worked example from #231; ν* in configuration names.
- **Spec:** "Port Issue Gate" renamed; never-amend and no-verify pinned; mosquito-cfd `dirty` rule
  in the spec; "baseline" limited to metrics and measured quantities; several multi-WHEN
  scenarios split.

### SUGGESTIONS not taken

- **DST scenario:** transitions are at 02:00, so no midnight boundary is affected.
- **A `needs-manual` bucket for ≥100-file PRs:** see Spec 20.
- **A `tz` parameter on `in_window`:** this substitutes for the TDD I8 round-1 wording
  `in_window(merged_at_utc, window, tz)`. The reason is in D8.

## Round 3

Round 3 reviewers: 1 sonnet, 2 opus, 3 opus, 4 sonnet, 5 sonnet, 6 opus. Verdict: **BLOCKED** on one finding (TDD B-1). The other five reviewers found no BLOCKING issues. Locations are given by requirement name (S §<Requirement>), design section, or task number.

### BLOCKING

| ID | Finding (verbatim excerpt) | Where addressed |
|---|---|---|
| R3-B1 (TDD B-1) | "Let `B = git -C <repo> rev-parse <commit>:<path>`. The commit that first introduced blob `B` is the last line of `git -C <repo> log --no-renames --format=%H --find-object=B <commit>`. It SHALL exist, and SHALL equal or descend from every commit in `fixes`." Also add the scenarios "Renamed old figure is not current" and "Reverted regeneration is not current". | S §Reused Figure Policy, bullet 1, verbatim. Both scenarios added. D5 rewritten to "content introduced at or after every fix". T 3.2 tests both cases, and the mutation list includes a path-based `--diff-filter=AM` mutant. **Reproduced independently** in a scratch repo: rename → False, regenerate → True, revert → False, figure changed by the fix commit itself → True. |

### IMPORTANT

| ID | Finding (excerpt) | Where addressed |
|---|---|---|
| TDD I-1 | `report_window` treats every git failure as "no repo": "Only a `rev-parse --show-toplevel` failure whose stderr contains `not a git repository` means no repo. Any other git failure … raises a `RuntimeError` naming `reports_dir`." | S §Report Window, verbatim in substance. Scenario "Other git failure raises" (git absent from `PATH`) |
| TDD I-2 / Spec S / Git 6 | "Tracked" means the index, but the text says committed: "`git -C <reports_dir> cat-file -e HEAD:<rel>/metadata.json` (rel from `rev-parse --show-prefix`); an unborn HEAD means none." | S §Report Window, verbatim. Scenarios "Staged but uncommitted report does not count" and "Reverted report does not count" |
| TDD I-3 | "A missing `origin/main` exits nonzero naming `origin/main` and the repo. CLI tests pass `--repo <temp repo>` and create the ref with `git update-ref`." | S §Report CLI rules, plus scenario "Missing origin/main"; T 5.1 |
| TDD I-4 / Spec 5 | Grammar for non-label lines: "besides the label lines, only blank lines and lines consisting solely of one Markdown image are allowed. A label's text is its single physical line." | S §Report Lint, grammar item 2, verbatim. Scenarios "Image line inside an item accepted" and "Wrapped label line rejected" |
| TDD I-5 / CI I-1 | `fetch-depth: 0` makes `test_full_corpus_deck` run in CI, with a lazy blob fetch | P Impact (ci.yml bullet), D9, T 6.4 (must be PASSED, with an explicit list of expected skips) |
| TDD §2 | Step 2 anchors must include each source's timestamp field; there is no scenario for "no partial output"; "deletes nothing else" was untested; the port-issue path is not exercised | S §Report Sources and §CI-Enforced Command Structure (`mergedAt` … `committer date`); S §Report CLI scenarios "Failed render leaves no file" and "Failed metadata leaves no file" (temp file then rename); S §Report Folder Layout and Re-runs, "Draft cleared with the flag" scenario with `notes.txt`; T 6.1 port-issue bullet |
| Git 1 / Spec 2 | Step 7 fails after the commit, with no recovery. Check the staged set before committing | S §Vault Commit Gate: step 5 checks the staged set with `git diff --cached --name-only -z` and restores on mismatch; step 7 prints the SHA and offers `git reset --soft HEAD~1` only with an explicit OK (pinned as a Step 8 anchor). Scenarios "Unexpected staged file blocks the commit" and "Wrong committed set is not auto-repaired" |
| Spec 1 (docs) | The D7 rollback claim is false | D7 rewritten: after a revert the folder is untracked and needs `--overwrite-draft` |
| Spec 3 / Git 4 | Rerunning step 4 after the OK | S §Vault Commit Gate step 4: same SPEC.json; only `metadata.json` changes; the user is told; a failed rerun stops the commit |
| Spec 4 | SPEC fields supplied vs computed; `dpi` unchecked; `tool_versions` test meaningless | S §Report Provenance Metadata, "Supplied versus computed"; `dpi` checked against `pHYs`; T 4.3 drops the missing-`tool_versions` test and adds a `dpi` mismatch test |
| Spec 6 | "Gate anchor" undefined; the negation rule collides with the never-rule; section and sentence splitting undefined | S §CI-Enforced Command Structure, "Anchor matching": gate anchors defined, never-rule and Google-Docs anchors exempt, sentences split on `.`/`;`/newline, sections split at line start outside fences, `’` normalized |
| Spec 7 | The Step 3 100-file instruction is not pinned | `gh api --paginate` is a Step 3 anchor. `advances #N` is a Step 9 anchor |
| Physics I-1 | Moment subset undefined; `CF_my` missed | S §Figure Lint: a separate moment pattern including `\bCF_m[xyz]\b`. Scenario "Moment caption needs the hinge" now includes `lab-frame CF_my (–)` |
| Physics I-2 / TDD S-9 / Spec S | Compute time treated as a time axis | S §Figure Lint, time exceptions (`wall`, `runtime`, `cost`, `per step`, unit `h`/`GPU-h`). Scenario "Compute cost is not a time axis" |
| Physics I-3 / TDD S-2 | Natural notations escape the pattern; false positives `my` and `cf.` | S §Figure Lint: strips every `\math[a-z]+` and `\text`; covers `CFz`, `C_F_z`, `F_normal`, `C_L`, `Cd`, lift/drag/thrust; symbol patterns are case-sensitive, so "my run" and "cf." do not match; the frame phrase is matched as `(?<![\w-])phrase(?![\w-])`. Scenarios "Other force notations are frame-checked", "Non-force labels are not frame-checked" (with `my run`, `cf. van Veen`) and "Frame phrase must be whole". All 26 scenario labels were checked against the exact patterns with a script; all pass. |
| Physics I-4 | `(?! of)` lets "Moment of lift" through | Changed to `(?! of (?:area|inertia))`. "Moment of lift about the hinge (N·m)" is in the frame-checked scenario |
| Docs I1 | Stale line citations | The round-2 table now cites requirement names; this section does the same |
| Docs I2 | `_git_fakes.py` already exists | P Impact and the T "Isolation" bullet now say the builder is added to the existing file, moved from `test_git_dirty.py` |
| Docs I3 | Unsourced "410 MiB" | Removed from D9 |

### SUGGESTIONS taken

- **Physics:**
  - S-1: the glossary uses `(?![A-Za-z0-9])`, so `Re_P` matches; a scenario covers it.
  - S-2: `N-seed` is accepted.
  - S-3: `t⋅f*` and `tU/c` count as scaled time.
  - S-4: handled by the `\text` stripping.
  - S-5: a caption containing `624.79` is rejected.
- **CI:**
  - S-1: the pin fails under `GITHUB_ACTIONS` when the clone is shallow.
  - S-2: `render` writes with `newline="\n"`.
  - S-3: T 1.2 states the lock-diff wording; T 6.4 runs CI's command, then `-rs`.
  - S-4 and round-2 CI S-3 (never commit a cross-OS PNG hash, do not assert empty subprocess stderr, set `MPLBACKEND`): now listed here.
- **TDD:**
  - S-1: `GIT_CEILING_DIRECTORIES`.
  - S-3: the `tzdata` test uses `reset_tzpath`.
  - S-4: a `gh` shim on `PATH`.
  - S-5: `folder.name` must equal `report_date`, and the folder is resolved.
  - S-6: `classify` with one bound exits nonzero.
  - S-7: input is read as `utf-8-sig`, and `’` is normalized.
  - S-8: `_make_repo` is moved.
  - S-10: lock-diff wording.
- **Git:**
  - 2: `-z` in the step 5 and step 7 checks.
  - 3: a failed restore is tolerated.
  - 5: a message naming the ignored files; `init` lists stray files.
  - 7: `script` is checked only when present.
  - Spec changes go into the PR 2 delta.
- **Docs:**
  - S4: Content rules open with an imperative line; the seeds rule is rewritten.
  - S5: the paste fallback is stated once, in D3.
- **Spec:**
  - the worked example is linted with a "SPEC", taken from the first fenced block;
  - `classify` shapes, including `out_of_window`;
  - the error "naming the folder";
  - `source_repo` is limited to `mosquito-cfd`;
  - the provisional-clause scope;
  - the write order is prompt-level;
  - earlier folders are ignored;
  - the frame phrase is matched case-insensitively;
  - a dimensional `Force (N)` no longer requires `F_ref`, which is required only for `(–)`.

### SUGGESTIONS not taken

- **Git:** a separate small PR for the CI and `.gitattributes` changes. They are two lines, and the history-pin test that needs them lands in the same PR, so splitting them out would leave that test unexercised in the PR that introduces it.
- **Docs S6:** a mutant table. The prose list is kept, and the killed and surviving mutants are recorded in the PR 2 description.
- **Docs S1/S2:** further trimming of D2/D4 and the proposal. The remaining overlap is one clause each, and the user chose full scope.

## Round 4

Round 4 reviewers: 1 sonnet, 2 opus, 3 opus, 4 sonnet, 5 sonnet, 6 opus. Verdict: **BLOCKED**
on one finding (TDD B-1), which the Git and Spec reviewers also raised independently as
IMPORTANT. Every round-3 finding was verified as addressed by its own reviewer.

### BLOCKING

| ID | Finding (verbatim excerpt) | Where addressed |
|---|---|---|
| R4-B1 (TDD B-1; Git 1; Spec 1) | "No scenario uses a reports_dir below the repo root, which is the production layout … change the HEAD check to `git -C <reports_dir> ls-tree -r --name-only HEAD -- <date>` (no prefix …)". Also requested: the scenarios "Reports dir below the repo root" and "Committed folder removed from the index is still tracked". | S §Report Folder Layout and Re-runs: the `ls-tree` has no prefix, and the rule says which pathspecs are relative to `reports_dir` and which to the repo root. S §Report Window: committed reports are found with one `ls-tree -r -z --name-only HEAD -- .` from `reports_dir`, so no prefix is needed. Both scenarios are added; the window scenarios are parametrized over the root and the subdirectory (T Isolation). **Reproduced independently:** from `notes/weekly-reports`, `ls-tree … -- .` lists `2026-11-30/metadata.json`; after `git rm --cached -r`, `ls-files` is empty and the unprefixed `ls-tree` still lists the folder; `rev-parse --show-prefix` prints `notes/weekly-reports/`. |

### IMPORTANT

| ID | Finding (excerpt) | Where addressed |
|---|---|---|
| TDD I-1 | Unborn HEAD has no scenario: "detected first with `git rev-parse --verify -q HEAD` (exit 1, no output) … A nonzero exit from either call raises the `RuntimeError`." | S §Report Window (two-call procedure, verbatim in substance); scenario "Unborn HEAD"; Folder Layout skips the HEAD check when HEAD is unborn; T Isolation adds a no-initial-commit option. Verified that `rev-parse --verify -q HEAD` exits 1 when HEAD is unborn. |
| TDD I-2 / Git 2 | The expected set is not root-relative: "each entry is `<prefix><date>/` followed by the folder-relative path … drop the trailing empty field" | S §Vault Commit Gate step 5, verbatim |
| TDD I-3 | The task 6.1 scratch repo has no commit | T 6.1: the scratch repo has one initial commit and a subdirectory reports dir. S §Report CLI: an unborn vault HEAD makes `metadata` exit nonzero, tested in T 5.1 |
| TDD I-4 | The "not a git repository" message depends on locale: "runs with `LC_ALL=C` and `LANGUAGE=C`" | S §Report Window (all git calls); scenario "Git runs untranslated" |
| Git 3 | `git restore --staged` fails when HEAD is unborn: "use `git rm -r --cached -- <folder>`" | S §Vault Commit Gate steps 5–6 use `git rm -r --cached --quiet -- <folder>`. Verified to exit 0 and unstage with an unborn HEAD. |
| Spec 2 | "deletes nothing at all" contradicts the `--overwrite-draft` flag | S §Report Folder Layout and Re-runs: "The command deletes files only by passing that flag after the user confirms, and never runs `rm` itself" |
| Physics I4-1 | Accent macros hide symbols: "remove … every LaTeX command name `\\[A-Za-z]+` (with any single following space)" | S §Figure Lint normalization, verbatim; `$\bar{C}_L$` and `$C_{\rm L}$` added to "Other force notations are frame-checked" |
| Physics I4-2 | Moments are normalized by `M_ref`: "the caption SHALL contain `normalized by` and, for a moment, `M_ref`; otherwise `F_ref`" | S §Figure Lint Normalization bullet, verbatim; scenario "Moment normalized by the wrong reference"; D4 note |
| Physics I4-3 | "Contains the word time" rejects `Time-averaged …`: "`(?i)\btime[- ](?:averaged|average|mean|step|fraction)\b`"; "prefer `wall[- ]?(?:clock|time)`" | S §Figure Lint time rules, verbatim, with `(?i)\btime\b`; `t*` is dropped from the trigger (S4-4); scenarios "Time-averaged quantity is not a time axis" and "Wall contact is still a time axis" |
| Docs I1 | Stale round-2 rows | Rows Git N1, Git N2 and Spec 16 now carry "Superseded in round 3" notes |
| Docs I2 | Citation typos | Fixed: the duplicated "Report Sources", the `(S §<Requirement>)` placeholder, and the full requirement names |

All Figure Lint, Report Lint and time-rule scenario expectations were re-run against the revised
patterns with a throwaway script (not kept): 0 failures. That includes the new accent, `M_ref`,
time-averaged and wall-contact cases.

### SUGGESTIONS taken

- **CI:**
  - S-A: `--first-parent` in the pin.
  - S-B: `MPLBACKEND=Agg` in the reproducibility scenario.
  - S-C: the docstring update in T 1.4.
  - S-D: skip when there is no `.git`, except under `GITHUB_ACTIONS`.
- **Git:**
  - 4: `git update-ref -d HEAD` for a commit with no parent.
  - 5: step 4 runs before any `git add`.
- **Spec:**
  - add failure moved into step 5;
  - "tracked" vs "committed" is stated as deliberate;
  - `os.replace`, with temp-file removal;
  - sentences split on `. ` / `; `;
  - the never-rule names `git add -A`.
- **TDD:**
  - S-1: step 7 is named as covered only by its text pin.
  - S-2: `monkeypatch.setenv` for `PATH`.
  - S-4: the relative-path bases are stated.
- **Physics:**
  - S4-3 and S4-5: notes in D4.
  - The micro sign is mapped to μ.

### SUGGESTIONS not taken

- **Physics S4-1 ("My run" is matched as `M_y`).** Excluding it would also drop `My` and `Fy` as
  symbols. It fails closed with a frame message, so it is left as is.
- **Physics S4-2 (more symbols such as `C_N`, `C_T`, `F_n`).** The repo uses none of them.
  Adding one later is a one-line change with a test.
- **TDD S-3 (`HEAD:./` form).** Superseded by the single `ls-tree -- .` listing, which needs no
  prefix at all.

## Round 5

Round 5 reviewers: 1 sonnet, 2 opus, 3 opus, 4 sonnet, 5 sonnet, 6 opus.

**Verdict: no BLOCKING findings from any reviewer.** Every round-4 finding was verified as
addressed by its own reviewer. The git-workflow reviewer ran the full Vault Commit Gate sequence
(steps 1–7) in a scratch repo with a nested `reports_dir` and paths containing spaces, and it
behaved exactly as written. The IMPORTANT findings below are fixed.

### IMPORTANT

| ID | Finding (excerpt) | Where addressed |
|---|---|---|
| Spec 1 / TDD I-1 | Detection order is inconsistent: outside a repo, `rev-parse --verify -q HEAD` exits 128, not 1, so "a nonzero exit … raises" contradicts the "Not a git repo" fallback. "define the order explicitly … Exit 128 with stderr containing `not a git repository` means no previous reports … Any other outcome raises." | S §Report Window now defines `repo_head_state(reports_dir)`: file → `ValueError`; missing → `no_repo`; `verify` exit 0 → `head`, exit 1 with empty stderr → `unborn`, exit 128 with `not a git repository` → `no_repo`; anything else → `RuntimeError`. The listing call raises on any nonzero exit. The stale `--show-toplevel` wording is removed. **Verified:** outside a repo, `verify` exits 128 with "not a git repository". In a repo whose HEAD tree object was deleted, `verify` exits 0 and `ls-tree` exits 128, which is the new "Listing failure raises" scenario. The TDD reviewer's three-call wording is replaced by this two-call procedure, because `verify` already distinguishes all three states. |
| Spec 2 / TDD I-2 | Folder Layout does not say how it detects unborn HEAD or a non-repo: "The tracked check first runs Report Window's calls … with the same `LC_ALL=C`/`LANGUAGE=C` environment and the same raise rules." | S §Report Folder Layout and Re-runs: `init` calls `repo_head_state` with the same environment (`no_repo` → untracked; `unborn` → index check only; a listing failure raises). Scenario "Draft cleared in an unborn repo" added. "Git runs untranslated" now covers `init` too. |
| TDD I-3 | `GIT_CEILING_DIRECTORIES=tmp_path` does not isolate when the folder passed in is `tmp_path` itself | T Isolation: the directory under test is always a strict subdirectory of `tmp_path`. The "Override directory" scenario now uses `<tmp_path>/reports` with the ceiling set |
| Physics I5-1 | Gluing tokens breaks `\b`: "match against the union of two normalizations (glued … spaced …) … Before both, map `\\[ ,;:!]` → space" | S §Figure Lint Frames, verbatim (two forms, matched as a union). Scenarios add `$U^2\cdot C_L$` and `$\frac{F_z}{F_{ref}}$` |
| CI 1 | T 3.2 omits `--first-parent` and the no-`.git` skip | T 3.2 now repeats the spec wording. It also detects the git directory with `git rev-parse --git-dir`, because `.git` is a file in a worktree (CI suggestion), and runs once from a worktree |

The patterns were re-verified with a scratch script over 32 labels (scenario labels, plus the
accent, `\cdot`, `\frac`, control-space, unit-backstop and `Moment arm` cases): 0 failures.
The script is not kept in the repo; the same cases become `lint_figure` tests in T 3.1.

### SUGGESTIONS taken

- **Physics:**
  - S5-1: unit backstop (`N`, `mN`, `μN`, `N·m`) for force and moment detection; `$|\mathbf{F}|$ (N)` and `$\tau_y$ (N·m)` added to the scenarios.
  - S5-2: control spaces mapped to spaces.
  - S5-3: `step(?:s|ping)?` and `resolved` added to the time exceptions.
  - S5-4: `Moment arm` excluded.
  - S5-5: the scenario now says `normalized by F_ref`; labels matching both force and moment need both references.
- **Spec:**
  - the undo is followed by `git rm -r --cached`;
  - the step 7 wording is unified as "only after the user's explicit OK";
  - `update-ref -d HEAD` and `git rm -r --cached` are Step 8 anchors;
  - a scenario covers `git add -A` outside the never-rule;
  - the never-rule stays on one line;
  - T 6.1 notes that step 7 is deliberately not exercised.
- **TDD:**
  - S-1: candidates must match fully; nested `metadata.json` cases added;
  - S-2: the recording-fake wording;
  - S-3: the branch sentence;
  - the "failed listing treated as empty" mutant.
- **CI:** "lazy blob fetch" in the pin failure message.
- **Git:** the undo now ends with the folder unstaged (via `git rm -r --cached`), so the report is a draft again.

### SUGGESTIONS not taken

- **Docs 1–4 (reconciliation wording polish):** the cited rows are historical and the
  supersession notes already point forward.
- **TDD note (`git -C <repo>/.git`):** `reports_dir` is never a `.git` directory in practice,
  and the command resolves it from the user's vault path.

## Narrow review (after user approval, before merging PR 1)

One opus reviewer looked only at text changed after round 5:
- repo-state detection;
- `init` reuse;
- Paste Check Before Approval;
- the Figure Lint normalization and unit backstop;
- the step 7 undo.

It verified the behaviour by experiment. **No BLOCKING findings.** It confirmed by experiment:
- the exit codes for each repo state;
- the subdirectory listing with spaces in the path;
- the step 7 undo leaving the folder untracked in both the index and HEAD;
- every Figure Lint scenario label.

| ID | Finding (excerpt) | Where addressed |
|---|---|---|
| I-1 | The "both references" rule rejects correctly captioned moments: every moment pattern is a subset of the force pattern. "`M_ref` when the label is a moment, otherwise `F_ref`." | S §Figure Lint, Normalization, verbatim. New scenario "Moment normalized by M_ref accepted". Supersedes the round-5 S5-5 "both references" clause. |
| I-2 | Paste check untestable as written: no order rule within a section; no literal fallback anchor; only three of the four steps pinned; scenarios not mapped in tasks | S §CI-Enforced Command Structure: the anchors `file:///`, `Ctrl+A`, `Ctrl+C`, "headings, PR links and every figure", "drag in each PNG from `figures/`", with section order to Step 8 carrying the ordering. The scenario's THEN is rewritten verbatim. T 5.2 adds the synthetic self-test and names what the text pin alone covers; T 6.1 records the paste answer. |

**Suggestions taken:**
- S-1: a broken branch ref is told apart from an unborn HEAD with `for-each-ref`, and raises. Scenario "Broken branch ref raises". Verified: unborn gives `for-each-ref` exit 0 with no stderr; a zero-byte ref gives `warning: ignoring broken ref`.
- S-2: before the undo, HEAD is checked against the printed SHA; a failed unstage is reported.
- S-3: the Frames bullet nesting is fixed.
- S-4: `[- ]arm` is excluded (verified: "moment-arm length (mm)" is not a force); the `µN` and `N⋅m` lookalike hints are added; dates use ASCII digits.
- S-5: the Windows `chmod` note is added.
- S-6: the link uses `Path.resolve().as_uri()`.

**Not taken:** having `window` raise on a missing `reports_dir`. A first run legitimately has no reports folder yet, and the command always passes the path from its Step 1 example. A typo would surface at `init`, which prints the folder it creates.
