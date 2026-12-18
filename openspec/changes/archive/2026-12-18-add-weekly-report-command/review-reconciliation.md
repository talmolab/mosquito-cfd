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

## Round 6: the deck revision (2026-12-07)

This round reviewed the uncommitted revision that replaces the paste-ready HTML with a deck. Six
reviewers took part: 1 sonnet, 2 opus, 3 opus, 4 sonnet, 5 sonnet, 6 opus. Verdict: **BLOCKED**,
with 8 blocking findings, deduplicated below.

Locations are file:line in the revised change:
- S = `specs/weekly-report-command/spec.md`;
- T = `tasks.md`;
- P = `proposal.md`;
- D = `design.md`.

The user decided three questions raised by this round (2026-12-07):
- keep the 30/70 caps and add a never-drop rule;
- keep `**Defined:**` in the notes only;
- file the CI uv and lock gap as #259 rather than fix it here.

### BLOCKING

#### R6-B1: the `%` trigger cannot match `12%` (Spec B1, TDD B1, Physics B1)
- **Finding:** "The lookbehind sits in front of the whole alternation, so `%` is only matched when
  the preceding character is not alphanumeric." (Spec)
  - "I ran it: `12%`, `(12%)` and `50% less` return False. Only `12 %` matches." (Spec)
  - "Then run the trigger on the rendered text with autolink URLs removed, so `%20` in a link
    does not fire." (Physics)
- **Addressed:**
  - `%` and `×` now have their own branches, `\d\s?%` and `\d\s?×` (S:447).
  - The trigger runs on rendered text with every link and autolink URL removed (S:431–433).
  - Scenarios "Metric needs a definition" lists `12%` and `12 %` (S:558), and "Not a metric"
    lists `[x](https://a.org/b%20c)` (S:565).

#### R6-B2: `mm⁴` has no glyph in STIXGeneral (Physics B2)
- **Finding:** "`mm⁴` in `REPORT_UNITS` has no glyph in STIXGeneral … So the new Missing-glyph
  rule rejects a unit the Units rule requires."
- **Addressed:**
  - The `REPORT_UNITS` member is now `mm$^4$` (S:631).
  - The example label changes to match (S:842).
  - Scenario "Every unit draws" is the reviewer's "draws every `REPORT_UNITS` member inside
    `report_style()` with no glyph warning" (S:760).
  - Reason in D D3a; task in T 7.1.

#### R6-B3: STIX Two Text has no `≈` (Physics B3)
- **Finding:** "STIX Two Text has no `≈` (U+2248), so the scenario "STIX Two Text has the house
  notation" cannot pass." and "Add a lint hint: write "about", "at most" or "at least" instead
  of ≈, ≤ and ≥."
- **Addressed:**
  - `≈` is removed from the house-notation scenario (S, Deck Font and Checks).
  - Content rule: "write "about", "at most" or "at least"" (S:39), pinned as an anchor (S:73).
  - `build_deck`'s glyph error adds the same hint (S:1285–1287), with scenario "Unsupported math
    symbol gets a hint".
  - T 7.4 confirms that `≈` is absent from the generated fixture.

#### R6-B4: the CLI deck tests have no glyph source in CI (TDD B2, CI I4)
- **Finding:** "Deck written … with the STIX Two Text charmap fixture" cannot run through the
  CLI: `--glyph-font` takes font files, the fixture is JSON, and CI has no STIX Two Text."
  - "in 7.7, say these tests call `main()` in-process with `deck_font_glyphs` monkeypatched on
    the object the CLI actually references" (TDD)
  - "The failing `--glyph-font` case can use matplotlib's bundled `STIXGeneral.ttf`, which lacks
    `₀`, offline." (CI)
- **Addressed:**
  - Scenario "Deck written" runs `main()` in-process, with `deck_font_glyphs` monkeypatched "on
    the module object the CLI calls", and states that the subprocess smoke run does not include
    `deck` (S:1601–1607).
  - "Failed deck leaves no file" uses the bundled `STIXGeneral.ttf`.
  - `--glyph-font` files are read "with no family check" (S, Report CLI `deck` bullet).

#### R6-B5: the registration mutant is equivalent, and the rationale is wrong (TDD B3, Physics I3)
- **Finding:** "Because the bundled STIXGeneral is found without `addfont`, deleting
  `report_style()`'s registration changes nothing, so the 7.9 mutant … will survive." (TDD)
  - "The cause on this machine is a stale `<home>\.matplotlib\fontlist-v390.json` [path redacted]
    that holds no STIX entries at all … register all 17 bundled `STIX*.ttf`; turn
    `matplotlib.mathtext` "does not have a glyph" … log records … into problems." (Physics)
- **Reproduced:**
  - The default cache lists 341 fonts and no STIX; `findfont('STIXGeneral')` fails.
  - A fresh `MPLCONFIGDIR` lists 377 fonts and resolves STIXGeneral.
  - So both reviewers and the author were right, about different caches.
- **Addressed:**
  - `report_style()` registers every bundled `STIX*.ttf`, and the spec states the stale-cache
    reason (S:717–720).
  - Mathtext and font-manager log records are captured (S:698–704).
  - Scenario "Stale font cache" drops the STIX entries from `ttflist` first, so it kills the
    registration mutant (S:753).
  - `$\mathcal{L}$` and `\left(\frac{a}{b}\right)` are added to "Report style accepted".
  - D D3a is corrected.
  - The font rule checks the file name wherever the file is installed (S:690), so a system
    `fonts-stix` copy passes.

#### R6-B6: `tool_versions` is changed in the wrong commit (Git B1)
- **Finding:** "It makes the metadata `tool_versions` change in the wrong commit … make commit 8
  explicitly set the interim 5-key set. Do not leave it implicit."
- **Addressed:**
  - T:267: commit 8 sets "the interim five keys" and names the tests to update (the key set,
    the `_tool_versions` helper, `test_import_is_lazy`).
  - Commit 9c sets the ten keys (T 7.7).

#### R6-B7: `report.pptx` is introduced twice (Git B2)
- **Finding:** "move the `_DRAFT_FILES` change to commit 9, with the `deck` CLI that produces the
  file. In commit 8, keep `_DRAFT_FILES = ("report.md", "metadata.json")`." Also: "The plan
  does not say where that pptx comes from (a committed binary fixture, or `write_report_deck` in
  a helper). State it explicitly."
- **Addressed:**
  - T:265 uses exactly that tuple in commit 8, and 7.7 adds `report.pptx`.
  - T 7.7 states that the metadata test fixtures get "a `report.pptx` built by
    `write_report_deck` with the fixture charmap".

#### R6-B8: the command file goes stale across commits 8–9 (Git B3, CI S7)
- **Finding:** "Either (a) accept it and say so in the commit 8 body ("command file updated in
  the commit 10; do not use /weekly-report between these commits"), or (b) minimally patch the
  command's Step 6 in commit 9."
- **Addressed:** option (a), the reviewer's recommendation for a draft PR that is squash-merged.
  T:281–282 says the commit 8 body records that "the command file still names `render` until
  commit 10, so `/weekly-report` is not used between these commits".

### IMPORTANT

| ID | Finding (verbatim) | Where addressed |
|---|---|---|
| R6-I1 (Spec I1, TDD I12–I16) | "Behaviours tasks.md tests but the spec does not define … Fix: add a scenario for each, or drop the claim from tasks." | Added as scenarios. **Report Deck:** Figures follow their item in order; No Also line, no Also slide; Picture fit; Line endings and BOM; Inline Markdown (title link); Failed write keeps the old deck. **Deck Speaker Notes:** Optional blocks; Title notes; Sources without a URL; Figure details. **Deck Font and Checks:** Glyph intersection; Float coordinate detected; Missing glyph fails the build (titles, captions and Also; notes exempt). **Figure Lint:** Style restored. **Report Lint:** Image references; Word counting. **Report CLI:** Deck font not installed; lint, PermissionError and glyph cases in Failed deck leaves no file. **Provenance:** Tool versions, and `report.md` in Outputs hashed. |
| R6-I2 (Spec I2) | "Mutation targets in 7.9 that no spec scenario can kill." | Scenarios Glyph intersection (S:1359) and Zip members and core properties (every listed property); the notes scenarios above; Every bullet is click-animated, rewritten as a maximal deck (3/4/3). T 7.9 lists each target. |
| R6-I3 (Spec I3, Docs) | "Images are resolved as before" … "The spec must stand alone." | S:1109–1115 restates the rules: percent-decoded, inside the folder, PNG signature, one error type per failure. |
| R6-I4 (Spec I4) | "Report Deck is too big for one requirement." | Split into Report Deck (S:1051), Deck Animation (S:1180), Deck Speaker Notes (S:1205), Deck Determinism (S:1252), and Deck Font and Checks (S:1278). |
| R6-I5 (Spec I5) | "Unmeasurable layout claims … State the body and title shape extents … or admit it is checked only by the COM preview." | S, Report Deck "Layout" gives the title, body, figure area and caption boxes in inches, and "Text overflow cannot be measured without rendering. It is checked by the Deck Check preview, not in CI" (S:1106). |
| R6-I6 (Spec I6, TDD I19) | "Dangling reference in "Missing animation detected" … name the check" | `check_deck(path) -> list[str]` (S:1305). The scenario edits the `p:timing` XML, re-saves, and runs `check_deck` (S:1199). `write_report_deck` runs it before replacing the file. |
| R6-I7 (Spec I7) | "Mathtext fontset rule has no scenario." | Scenario "Mathtext set enforced" (S:765). |
| R6-I8 (Spec I8, Physics) | "Say that a `ValueError` from `findfont` is reported as a font problem, and retitle the scenario to "Unknown family is rejected"." | S:691, and scenario "Unknown family is rejected" ("raises nothing"). |
| R6-I9 (Spec I9) | "add the deck path and the deck-check confirmation to the commit-gate preconditions, and add an anchor for "until the user has confirmed the deck check"." | S:1744–1746 (Vault Commit Gate), and the "Commit waits for OK" scenario. Anchors "until the user has confirmed the deck check", "preview was skipped" and "scratch folder" (S:1877–1880). Scenario "Deleted deck-check anchor fails" (S:1936). |
| R6-I10 (Spec I10, TDD map) | "Add `report.pptx` in Step 8's expected set as an anchor." | S:1885. Scenario "Deleted deck-check anchor fails" covers its deletion. |
| R6-I11 (Spec I11, CI I6, TDD I8) | "take the window as an explicit argument (as in `build_metadata`), or state the dependency and require that the rerun uses the deck's window." / "copy `good/` to `tmp_path` with `GIT_CEILING_DIRECTORIES` set before building" | `build_deck(folder, spec, *, glyphs, window)` (S:1054). The CLI computes the window (S, `deck` bullet). The golden test builds from a copy with a fixed window (S:1323). Vault Commit Gate step 4 stops when the rerun's window differs: "rebuilt and checked again" (S:1760–1761), pinned as an anchor (S:1886). T 7.5: "no deck test runs git". |
| R6-I12 (Spec I12, Docs) | "Stale and misplaced task references." | T 5.2 marked superseded. T 4.2 notes `report.html` removed. D now cites task 7.6, not 7.8. The note at the top of section 7 says it runs before section 6. Commit 9 is split into 9a, 9b and 9c. |
| R6-I13 (Spec I13) | "Say that each of the two is independently optional, in that order." | S:411–413. Scenario "Definition present", "with or without an In plain terms line". |
| R6-I14 (TDD I4) | "Specify an **autouse fixture** that wraps each test body in `with wr.report_style():`." | T:227–230, with a marker for the three opt-out tests. |
| R6-I15 (TDD I5) | "Add to 7.9: re-run the task 3.1 and 4.2 mutation sets after 7.1 and 7.2." | T:235 and T:282–283. T 7.9's last bullet. |
| R6-I16 (TDD I6, Docs) | "`test_weekly_report_report.py` breaks in ways 7.2 and 7.6 do not list" | T 7.2 names each one: the `markdown` import and `_tool_versions`, `test_jargon_without_explanation`, the CLI render tests, the `render` entries in `test_never_calls_gh` and `test_no_traceback_on_errors`, the `report.html` unlinks, the renamed resolver test. T 7.1 covers the inline reproducibility `SCRIPT`. T 7.7 covers the `folder`, `metadata_setup` and `_report_folder` fixtures. |
| R6-I17 (TDD I7, CI S11) | "Instead, assert every `ZipInfo.date_time == (1980,1,1,0,0,0)` … Compare two builds made in **two subprocesses with different `PYTHONHASHSEED`**." | S, Deck Determinism scenarios (S:1266–1276). T 7.5: "there is no `sleep`". |
| R6-I18 (TDD I9) | "Add a test with `os.replace` monkeypatched to raise `PermissionError`." | Scenario "Failed write keeps the old deck", and the CLI "Failed deck leaves no file". T 6.2 reruns `deck` with the file open in PowerPoint. |
| R6-I19 (TDD I10) | "Add to 7.5, via COM: for each slide, `Slides(i).TimeLine.MainSequence.Count` equals the bullet count … confirm, in one interactive open, that PowerPoint shows no "repair" prompt." | T 7.6 (before committing 9b). Deck Check step 1 (S:1710–1712), pinned as anchor `MainSequence.Count`. |
| R6-I20 (TDD I11) | "Add a negative control: inject `x="1.5"` into a built slide and assert the checker flags it." | Scenario "Float coordinate detected" (Deck Font and Checks). |
| R6-I21 (TDD I17) | "Add: `init --overwrite-draft` deletes a draft's `report.pptx`, and keeps and prints a leftover `report.html`." | S, Folder Layout, scenario "Draft cleared with the flag" (S:1677). T 7.7. |
| R6-I22 (TDD I18) | "Some 7.1 tests are underspecified" | T 7.1 records `mathtext.fontset` inside a wrapped `Figure.savefig` for a figure built inside the style. Scenarios: "Style restored" (on an exception), "Unknown family is rejected" ("raises nothing"), and "Missing glyph fails" ("returns it again on a second call"). |
| R6-I23 (CI I1) | "set `zi.create_system = 0` and `zi.external_attr = 0o600 << 16` explicitly on every member" and "Optionally also record `lxml.etree.LIBXML_VERSION`" | S:1262–1264. `libxml2` is in `tool_versions` (S:1388). |
| R6-I24 (CI I2, I3) | "CI does not run the pinned uv 0.8.11." / "No CI job checks that `uv.lock` matches `pyproject.toml`." | User decision: filed as #259. P (CI bullet), D (Risks), T 1.1 note. T 7.2 and 7.3 run `uv lock --check` locally on each dependency commit. |
| R6-I25 (CI I5) | "name one install source (the same release tag as the fixture); have `deck` or the metadata record the installed files' sha256 or version" | The install source is the stipub/stixfonts release named in the fixture (S:1294–1296, P Impact). `tool_versions.deck_font` records the installed version (S:1389). The regeneration script checks sha256 before reading and runs under `-I`, and CI never runs it (S:1302–1304, T 7.4). |
| R6-I26 (Docs) | "Worked example in the command breaks the new caps" | T:370: rewrite to fit the caps, with a `**Defined:**` line. Scenario "Example without its definition fails" (S:90). |
| R6-I27 (Docs) | "Module docstring of `src/mosquito_cfd/weekly_report.py` lines 12 and 15" and "Docstring of `scripts/weekly_report.py`" | T 7.1, 7.2 and 7.7. |
| R6-I28 (Docs) | "Task 7.8 omits parts of the command that must change." | T 7.8 now lists Prerequisites, the grammar block without the blank-line note, Step 4 (`report_style()`, `$\phi_0$`, `mm$^4$`), and Steps 5–9. Anchors for Prerequisites, Step 4 and Step 5 (S:1887–1889). |
| R6-I29 (Docs) | "`openspec/project.md:490-492` will read half-true." | T:380, and P Impact. |
| R6-I30 (Docs) | "The charmap fixture's provenance is not documented where a reader would look." | Fixture schema in the spec (S:1295–1304). Provenance lives in the fixture JSON, not only in the PR (T 7.4). |
| R6-I31 (Docs, DRY) | "Proposal lines 77-89 (table of requirement changes) duplicates the spec." / "Charmap reasoning is stated twice." / "Design D3 repeats spec constants." | The P table is replaced by two lines naming the requirements. The P charmap section is one line that points to D D3a. D D3 gives reasons only. The P Output bullet points to the spec for the Drive hand-off. |
| R6-I32 (Physics I1) | "The hazard is silent dropping … Add a Content rule, pinned as an anchor" | User decision: keep the caps, with the never-drop rule (S:43–48), pinned "never drop the qualifier" (S:71). Not taken, by user decision: numbers not counting toward the caps, and a `**Defined:**` footnote on the slide. |
| R6-I33 (Physics I2) | "False negatives in the `**Defined:**` trigger that matter scientifically" | S:444–452: N?RMSE, nRMSE, MAE, MSE, MAPE, r², `Re`, ratios (`\d\s?×`), bias, deviation, uncertainty, correlation, relative difference or error. `error bars` is excluded. In plain terms is scanned. Not taken: one shared constant with the seeds regex `_METRIC` (reason in D D3). |
| R6-I34 (Physics I4) | "The acceptance figure `re_k.py` overstates the corpus … plot the 9 points" | T:446–447. |
| R6-I35 (Physics I5) | "The acceptance draft's item 2 omits the species … Reword it as "name the species measured; only *A. coluzzii* is the target", and pin it." | S:36–38, pinned "name the species measured" (S:72). T:449–451. |
| R6-I36 (Git 5) | "commit 9 is too big … Split it into three CI-green commits" | Commits 9a, 9b and 9c (T:285, 292, 331). |
| R6-I37 (Git 7, 8, 9, PR) | "put the spec revision in its own commit first" / squash body / "How to review" / "Push after each commit" | Commit 0 (T:210). Each commit body is factual (T 7.2). Per-commit push (T:207). The "How to review" section with 5ddd053 named as the last HTML version (T 6.5). |
| R6-I38 (Git 6) | "Make sure there is no test that needs the real font on Linux CI." | Every deck test uses the fixture charmap or a monkeypatched scan (T 7.5, S "Deck written"). T 6.3 records `fonts-stix` under WSL. |
| R6-I39 (Git 4) | "Check that no test regenerates `lift.png` and compares bytes." | No test compares a regenerated `lift.png` with the committed one. The reproducibility test compares two runs in one environment, and `spec.json` is regenerated in the same commit (T 7.1). |

### SUGGESTIONS taken
- **Content and wording.**
  - Gates wording in the proposal intro.
  - A one-line CLI bullet.
  - A dependency list that matches the lock experiment: `typing-extensions` is already locked.
  - "every pinned anchor", without the count.
  - The rationale sentences ("as before", "stranger's name") moved out of the spec.
  - "Port Issue Gate and No Google Writes" (renamed).
- **Scenarios added.**
  - The command-file guard against `report.html`, `render`, `markdown` and Google tool names
    (S:1902–1904), with scenario "Retired output or Google tool fails".
  - The notes privacy sentence (Deck Speaker Notes).
- **Tests, runs and checks.**
  - The `deck` lazy-import assertions for `lxml` and `matplotlib`.
  - Extreme-aspect pictures ("Picture fit").
  - A hand review of `good/deck.json`.
  - The rg check for `markdown`.
  - `validate.py` run inside the project env.
  - The PermissionError CLI case.
  - `simplefilter("always")`.
  - A `cmr10` test through `FontProperties(fname=…)`.

### SUGGESTIONS not taken
- **`*.pptx binary` in `.gitattributes`.** No `.pptx` is committed to this repo; the golden is
  `deck.json`.
- **A local superset check of the installed font against the fixture** (CI I5). The runtime
  glyph check against the installed files is authoritative, and `deck_font` records the version.
- **Splitting commit 8 into 8a and 8b** (Git S10). The revised `good/report.md` would break the
  golden HTML between them, so the reviewer's own note keeps the `report.md` revision with the
  removal. Commit 8 stays one commit with an explicit body.
- **A `--glyph-charmap` CLI option** (CI I4, option a). The in-process monkeypatch covers CI
  without adding a way to build a deck whose font is not installed.

## Round 7: re-review of the round-6 fixes (2026-12-07)

Six reviewers, the same lenses as round 6, checked each round-6 entry at its cited line and then
looked for problems the fixes introduced.

| Lens | Model | Verdict |
|---|---|---|
| 1 | sonnet | APPROVE with suggestions |
| 2 (TDD) | opus | NEEDS REVISION, 2 blocking |
| 3 (CI) | opus | APPROVE |
| 4 (docs) | sonnet | NEEDS REVISION (minor) |
| 5 (git) | sonnet | NEEDS REVISION, 1 blocking (the same as TDD B-2) |
| 6 (physics) | opus | NEEDS REVISION |

Combined verdict: **BLOCKED**, by two task-ordering bugs. Every round-6 citation the reviewers
checked was correct, give or take a line or two.

Round 6 quoted the user's home path verbatim from a reviewer, and that quote is now redacted. The
locations below use the same S, T, P and D legend as round 6.

### BLOCKING

#### R7-B1: commit 7 breaks the golden HTML (TDD B-1)
- **Finding:** "Commit 7 is red: regenerating `lift.png` breaks two golden-HTML tests …
  Add to 7.1: "Regenerate `good/report.html` with the command in `test_weekly_report_report.py`'s
  module docstring, in this same commit; commit 8 deletes it.""
- **Addressed:** T:236–237, verbatim in substance.

#### R7-B2: commit 8 fails the command's worked example (TDD B-2, Git N1)
- **Finding:** "Rewrite the #231 worked example in `.claude/commands/weekly-report.md` to fit
  the caps, with a `**Defined:**` line for Re_P, in this commit. The rest of the command revision
  stays in 7.8." Remove that bullet from 7.8.
- **Addressed:**
  - T:294–298 moves the rewrite into commit 8, for Re_P and k.
  - T:404 records that 7.8 no longer does it.
  - The commit 8 body lists the command steps still stale (T:305–310, Git N2), and commit 7's
    body says the same for Step 4 (T:240–242, Git N3).

### IMPORTANT

| ID | Finding (verbatim) | Where addressed |
|---|---|---|
| R7-I1 (TDD I-1, Physics N1) | "after monkeypatching `ttflist`, call `font_manager.fontManager._findfont_cached.cache_clear()`, and again at teardown" | S, scenario "Stale font cache"; T:220 |
| R7-I2 (TDD I-2) | "Add to "Missing glyph fails": "…also when the caller has installed `warnings.simplefilter("ignore")`."" and "`$x₀$ (–)` … produce that record only" | S, scenario "Missing glyph fails": the `simplefilter("ignore")` case, `$x₀$ (–)`, and naming `U+2080`. The font-manager record capture is dropped as redundant (S:711). T 7.9 names which case kills which mutant. |
| R7-I3 (TDD I-3) | "Add scenario "System copy accepted"" | S:770 |
| R7-I4 (TDD I-4) | "`findSystemFonts` returns only matplotlib's bundled `STIXGeneral.ttf` and a zero-byte `bad.ttf`, and `fontManager.ttflist` holds an entry named `STIX Two Text`" | S:1400–1403, verbatim in substance |
| R7-I5 (TDD I-5) | "Add a negative test and a mutant for each of: a missing `bldP`, empty notes, a non-`DECK_FONT` run, and a figure slide with two pictures." | S:1367 (scenario "Each check_deck rule detects"); T 7.9 |
| R7-I6 (TDD I-6) | "…300–437 except `_png`; remove `import base64`" | T:267–269 |
| R7-I7 (TDD I-7) | "run the determinism mutants under WSL (6.3 recipe) or record `create_system` as killed by Linux CI only" | T:464–467. 9c fixtures need a lintable `report.md`, and the test-side `_tool_versions` helper becomes the ten keys (T:375–377). |
| R7-I8 (TDD I-8) | "for each j, `MainSequence.Item(j).Timing.TriggerType` = 1 (`msoAnimTriggerOnPageClick`) and `.Paragraph` = j" | S:1752–1753 (Deck Check); T:350; anchor `TriggerType` (S, CI-Enforced Command Structure) |
| R7-I9 (Spec I-1, Physics N2) | "pin `about", "at most" or "at least` (the full triple), and pin `defined in the item's **Defined:** line`" | S:76–77 |
| R7-I10 (Spec I-2) | "drop vault `sources` from the notes ("vault entries are written as `vault @ <commit>` with no path")" | S:1239 (the SOURCES cell) and S:1244. Figure inputs are shown by file name. D D3 now matches. |
| R7-I11 (Spec I-3) | "Add a scenario: "an image line inside a fenced block: `report_image_refs` returns it not; `lint_report` returns a grammar problem."" | S:591 (scenario "Image line inside a fence"), moved out of the tasks-only list |
| R7-I12 (Spec I-4) | "Add a Conclusion example, for example `Conclusion: error stays below 5 %`" | S:565–567, plus the Why-not-scanned case |
| R7-I13 (Physics N3) | "use `…/v2%20c` or `…/error-log`, and assert that each fires when stripping is removed" | S:573–575 |
| R7-I14 (Physics N4) | "`uncertaint(?:y|ies)(?! unknown)`, plus a "Not a metric" scenario" | S:453; S:573 |
| R7-I15 (Physics N5) | "`(?:…)s?(?![A-Za-z0-9])` for the case-sensitive branch, and a scenario" | S:450; `RMSEs` added to "Metric needs a definition" |
| R7-I16 (Physics N6) | "`tests/fixtures/weekly_report/good/report.md` is scientifically false … T 7.2 should require correct, or plainly synthetic, content." | T:285–293 |
| R7-I17 (CI N1) | "state that these three cases (and the `deck` entry in "Never calls gh") run in-process with `deck_font_glyphs` monkeypatched to the fixture charmap. Each should also assert that stderr names its specific cause" | S:1625–1633; T:363–366 |
| R7-I18 (CI N2) | "sort the matched paths, and record the sorted distinct name-ID-5 strings. Also specify the record and decoding" | S:1424–1426; T:368 |
| R7-I19 (Docs I1, I2, I3, I8) | "Rationale and history still sit in the normative spec." / "A machine-specific path is in the normative spec, and a personal home path is in the reconciliation." | These spec sentences are removed: "deliberately broad", "the package is removed", the resolved-file rationale, the box sentence, the stale-cache path, the float-coordinate rationale and the Drive-connector sentence. D D3 and D3a are rewritten path-free, with reasons only and no quoted patterns; the definition-breadth reason moves to D D3a. The round-6 quote is redacted. |
| R7-I20 (Docs I4, Spec S-7) | "Rewrite: "…only when `python_pptx`, `lxml`, `libxml2` and `zlib` match."" | S:1428 |
| R7-I21 (Docs I5) | "Rewrite tasks.md:150-151: "(Revised by 7.5: the check imports both modules and asserts that `pptx`, `lxml` and `matplotlib` are not loaded …"" | T 4.4 note |
| R7-I22 (Docs I6) | "Rename the CLI one, for example "Deck exits when the font is not installed"" | S:1635; T:367 |
| R7-I23 (Docs I7, Spec S-4) | "`markdown` is matched as `import markdown`, `markdown>=` …" | S:1945–1947 pins the concrete patterns `report.html`, `weekly_report.py render`, `import markdown` and `markdown>=` |
| R7-I24 (Docs I9) | "Name them by content … Add `count_words` and `report_image_refs` to the module docstring's function list." | T:267–275, T:299–303 |
| R7-I25 (Git N2, N3) | "the command's Step 6 and Step 7 … and its Step 4 figure code are stale until commit 10" | T:240–242 (commit 7) and T:305–310 (commit 8) |

### SUGGESTIONS taken

- **Spec quality.**
  - S-2: `item_title` is the raw `###` text (S:1432).
  - S-3: the title box is 1.2 in, which holds two lines (S:1123).
  - S-5: slide kinds are defined (S:1340).
  - S-6: the step-4 window wording (S:1801).
  - S-8: the history sentences are removed.
  - S-9: `deck` checks the folder name (S:1553).
  - S-10: deck-check anchors are exempt from the negation rule (S:1909).
  - S-11: `₀` is required in `good/report.md`.
  - S-1: the raw-HTML ASCII rule is documented (S:457–458).
- **Physics.**
  - S1: `Re-ran` is no longer a trigger or glossary term.
  - S3: the glossary gains `R2`, `R^2` and `r²`.
  - S4: a min–max range counts as the worst case (S:22), and qualifiers apply "where it applies"
    (S:49).
  - S5 and S6: the T 6.1 wording.
  - S7: the hint lists `→ ≠ ∝ ∼` and `Reₚ` (S:40–42).
- **Docs.**
  - S1: "one item slide (plus one slide per figure)".
  - S3, S4, S5: tasks wording.
  - S6: the validate.py location.
  - S7: no personal name in D.
  - S9: the COM check confirms one on-click effect per bullet, not playback.
  - S11: D no longer restates the animation XML.
- **TDD.**
  - Registration skips paths already in `ttflist` (S:728), with scenario "Registration does not
    grow".
  - The marker is registered in `pyproject.toml`.
  - `mm$^4$` in the old frame test.
  - The cmr10 case asserts a font problem.
  - `U+2080` is asserted in the CLI glyph case.
  - The `<…/pull/240>` autolink is kept in `good/report.md`.
  - The percent-decoding deck mutant.
  - The extra 7.9 targets.
- **CI.**
  - N3: `libxml2` is written as a dotted string.

### SUGGESTIONS not taken

- **The trigger additions `percent`, `-fold`, `σ`, `std`, `residuals` and `Nx` (Physics S2).** The
  trigger is already broad, and a "Not a metric" row can extend it later.
- **Writing grid sizes as 256³ (Physics S8).** It is a style choice outside this revision.
- **Naming the requirement in every design section (Docs S8).** That is older text, outside this
  revision.
- **Reconciling `create_system` 0 with Unix mode bits (CI N4).** It is harmless and deterministic.

### Re-review

A narrow round-8 check of the round-7 edits follows before user approval.

## Round 8: narrow re-review of the round-7 fixes (2026-12-07)

One opus reviewer re-checked every round-7 entry at its cited line and tested the round-7 edits
by experiment.

- **Verdict: NEEDS REVISION.** No blocking findings.
- **Round 7's two blockers are verified fixed:** R7-B1 (T:236–237) and R7-B2 (T:294–297, T:404).
- **The remaining round-7 entries:** all verified except R7-I2 and R7-I13, which were partial.
  The fixes for those two introduced I-B and I-C below.

Confirmed by experiment:
- **Regexes.** Every regex example in the Report Lint scenarios holds.
- **Glossary change.** It breaks no existing test: with only `_GLOSSARY` patched, 209 passed.
- **The three registration scenarios can be implemented together.** Each kills its mutant:
  - "Stale font cache" kills the no-registration mutant;
  - "Registration does not grow" kills the no-skip mutant;
  - "System copy accepted" kills the reinstated bundled-folder check.
- **Glyph capture.**
  - `$x₀$ (–)` yields only a `matplotlib.mathtext` record.
  - A caller's `simplefilter("ignore")` does not hide the text warning, while the
    `"always"`-dropped mutant is killed.

### IMPORTANT

| ID | Finding (verbatim) | Where addressed |
|---|---|---|
| R8-I1 (I-A) | "The `(?![A-Za-z0-9-])` lookahead covers every branch, not just `Re` … So `R²-based`, `GCI-limited`, `RMSE-weighted`, `CFL-limited` and `R2-score` now fire neither the Defined trigger nor the glossary rule." | The hyphen exclusion now applies to `Re` only, in the trigger and in the glossary regex (S, Report Lint). `RMSE-based` and `GCI-limited` are added to "Metric needs a definition"; `RMSE-based` is added to "Reynolds subscript is a glossary term". |
| R8-I2 (I-B) | "Only an autolink, `<https://a.org/v2%20c>`, makes the URL-removal step matter … Reword the THEN to: "with URL removal disabled, the autolink returns one; with the trigger run on raw Markdown, the link returns one."" | S, scenario "Not a metric", verbatim in substance, with the autolink added. D D3 now says "in a link or an autolink". Re-checked: the autolink fires only with URL removal disabled, and the link only on raw Markdown. |
| R8-I3 (I-C) | "S:710-711 reads "from the `matplotlib.mathtext` and `matplotlib.mathtext` logger"." | S, Figure Lint: "captures log records from the `matplotlib.mathtext` logger". It also names the glyph as `U+XXXX`, because the warning gives a decimal code. |

### SUGGESTIONS taken

- **S1.** "System copy accepted" also requires that the labels resolve to the `tmp_path` copy.
- **S2.** The `error bars` exclusion becomes `errors?(?![ -]bars?\b)`, and `error-bar` is added to
  "Not a metric".
- **S3.** The `deck` entry in "Never calls gh" runs with `deck_font_glyphs` monkeypatched.
- **S4.** The duplicate "Definition breadth" bullet is removed from D D3a. D D3 keeps the reason.
- **S5.** The glossary rule runs on the Result's trigger text (rendered, URLs removed). T 7.2
  names this.
- **S6.** The broken reflows in Slide length and Vault Commit Gate step 4 are fixed.
- **S7.** "Each check_deck rule detects" adds a `bldP` with the wrong `spid`.

`openspec validate add-weekly-report-command --strict` passes. The revision now goes to the user
for approval.

## Round 9: the house-style revision (2026-12-08)

Six reviewers read the 2026-12-08 revision (deck built in the vault from a slide plan; mathtext
with Computer Modern; Calibri): 1 sonnet (spec), 2 opus (TDD), 3 opus (CI/build; launched
because python-pptx leaves the lock), 4 sonnet (docs), 5 sonnet (git), 6 opus (math; launched
because the revision changes rules guarding scientific content and the worked example). Each
read the files directly; the spec was too long to paste into a prompt.

- **Verdict: BLOCKED**, 7 blocking after deduplication. The user chose "fix all, re-review".
- **Verified:** every value in the worked example (Re_P 118.6, k 0.988, corpus 42.6–90.5 and
  0.383–0.602, the ratios, Definition L with Φ the total stroke in rad); the lock diff (only
  python-pptx depends on lxml and xlsxwriter); the cm missing-glyph log once cm and STIX are
  registered; Calibri covers every `REPORT_UNITS` glyph.
- **User decision in this round:** tick numbers in figures are Computer Modern, not Calibri.

### BLOCKING

| ID | Finding | Where addressed |
|---|---|---|
| R9-B1 | The commit plan is not green: 8a regenerates a figure the python-pptx golden hashes, and the autouse figure fixture meets "no Calibri" in CI; 8b's grammar breaks every test that runs the old builder through the lint; 8c leaves `pptx`/`lxml` imports in `_tool_versions` and the metadata fixtures (reviewers 2, 3, 5, 1). | T 8.1 regenerates the golden, rewrites the subprocess `SCRIPT` and the stix test, and adds autouse `hide_calibri` plus the stand-in. Lint and plan are one commit (8b), with the interim `_tool_versions`, placeholder `report.pptx` fixtures, migrated `_item` helpers, and `uv sync --frozen` before each test run. |
| R9-B2 | Latin-1 characters inside cm math draw as other glyphs with no warning: `$\alpha_0 = 45°$` draws "45γ" (reviewer 6). | S Content Rules (ASCII-only math, with hints), Math Lines `check_math` (non-ASCII problem with hints), Figure Lint (ASCII inside math); scenarios with `45°` and `x²`. |
| R9-B2b | A surrogate metric can sit on a slide with no seed count, and the slide is reused without its notes (reviewer 6). | S Content Rules (scope line carries seeds, baseline, GCI), Report Lint (seed rule on Key, Panel, Scope); scenario "Seed count on the slide". |
| R9-B3 | A link on a line with math is lost, because that line becomes an image (reviewer 1). | S Report Lint (a math line holds no link), Slide Plan (`runs` of an image line is alt text only); scenario in Math placement. |
| R9-B4 | Design claims were false: the 2026-11-24 equations used DejaVu math, not cm; tick numbers draw in Calibri under `use_mathtext`; a Calibri slide-text glyph check that no requirement contains (reviewers 4, 6, 2). | D D3 and P corrected; ticks become cm by `apply_report_ticks` (user's choice; verified that `\mathrm{}` draws cmr10 and cmsy10); D3a drops the glyph check and the notation rule covers `∝` and `∼`, which Calibri lacks. |
| R9-B5 | The PowerShell read-back would garble non-ASCII (OEM code page), flatten JSON (`-Depth 2`, unrolled arrays), exit 0 on COM errors, hang on dialogs, and `Quit()` the user's PowerPoint (reviewer 3). | S House Style Deck (check script: UTF-8 to a file, `-Depth 10`, `@(...)`, `ErrorActionPreference Stop`, exit 2 for no PowerPoint, closes only its own presentation), Report CLI (timeouts, named messages, leftover path). |
| R9-B6 | Several tests would pass on the maintainer's machine and fail in CI (Calibri and Node installed here); the stand-in was matplotlib's default font, so it could hide a missing font application (reviewer 2). | S Figure Lint "Test fonts" (autouse `hide_calibri`; stand-in DejaVu Serif; constants read at call time); CLI fakes fake `which` for `node` and `powershell`. |

### IMPORTANT (addressed)

- `slide_numbers` keeps sign and exponent, drops sub/superscripts and link text; known-answer
  table (S Report Lint).
- The `_`/`^` ban covers titles, Also parts and Next bullets; the `$` ban is parametrized over
  every location (S, T 8.2).
- Trigger normalisation of `\%`, `\times`, `^{2}`; "Metric on the slide needs a definition".
- Scope required when Key or Panel holds a number; Equation and Symbols are not traced (D and S
  now agree).
- Worked example: names *A. coluzzii*, labels the ranges, Symbols states `Φ = 2φ₀` total stroke
  in rad (T 8.3).
- Hand-added slides after the plan's are reported as extra, not failures (S House Style Deck).
- `make_deck.js` uses `__dirname`, a `/` relative path through `json.dumps`, absolute only across
  drives; scenario with a space and an apostrophe.
- `compare_deck`: malformed input returns a problem; one test per rule (table); CR, CRLF and
  U+000B; hyperlink order by shape; item without a figure.
- Metadata: `zlib` kept; helper `package_lock_sha256`; `node_modules` checked against the lock in
  the preflight; `deck_style` validated; unborn repo; run-copy cases; `/` keys.
- CLI: preflight before anything is rewritten; Node and PowerShell timeouts; `.pptx` temp name;
  one-line Node error; plan-only passes `--deck-style`.
- Plan carries `style` (`ROLE_STYLE`) so sizes and colours are not repeated in JS; the helper
  checks `schema_version`; date format pinned.
- Look: "modelled on" `make_subgroup.js`, deviations listed, full name on the title slide, bold
  key.
- Deck check: numbered yes/no questions in Slide Show, with what the check is not.
- `.gitattributes` of `* -text` in each report folder and the helper, so hashes hold under
  `core.autocrlf`.
- Impact lists the check script, `observed.json`, the removed functions and the per-report
  files; the project.md pointer wording matches the task.
- Docs: the label table and the notes layout in D defer to S; the 2026-12-07 decisions marked
  superseded; the 2026-12-07 revision history collapsed; section 7 marked superseded; commit
  "8-0" renamed.
- Tasks: the check script is drafted before the vault step that needs it; `observed.json`
  provenance and the recapture message; field-by-field review of the golden plan; 6.6 uses an
  import-only grep and confirms the Calibri test SKIPPED in CI; 6.1 exercises a run copy and the
  helper's own commit; mutation listed per commit.

### Not taken

- Splitting #257 or rebuilding the branch from `main` (reviewer 5, option C): it would lose the
  recorded test-first history. 6.5 asks reviewers to read the final tree instead.
- Splitting Report Lint into three requirements (reviewer 1, S-2): optional; it still validates.


## Round 10: narrow re-review of the round-9 fixes (2026-12-08)

Three reviewers: opus (commit and test plan), opus (math and numbers, by experiment), sonnet
(consistency and the CLI/PowerShell contract). Each confirmed every R9 entry is present.

- **Verdict: NEEDS REVISION**, 3 blocking, all fixed below. No question for the user.

### BLOCKING

| ID | Finding | Where addressed |
|---|---|---|
| R10-B1 | The DejaVu Serif stand-in does not resolve on the maintainer's machine: the stale shared font cache lists no `DejaVuSerif*`, so every stand-in test fails locally and passes in CI. | S Figure Lint "Test fonts": the stand-in registers the bundled `DejaVuSerif*.ttf`; subprocess figure scripts apply it too; scenario "Stand-in resolves on a stale cache"; T 8.1. |
| R10-B2 | The tick rule turns three existing figure tests red in 8a (`test_compliant_figure_has_no_problems`, `test_moment_normalized_by_m_ref_accepted`, `test_colorbar_label`). | T 8.1: the figure builders call `apply_report_ticks` before linting. |
| R10-B3 | `slide_numbers` lost the exponent of a bare `10^{-3}` and of `\cdot` forms, and turned `10^-3` into `103`. | S Report Lint: rewritten steps (powers of ten to e-notation, signed exponents as one unit, commands and braces stripped); known-answer rows for `$10^{-3}$`, `10^-3`, `$5\cdot10^{-4}$`, `\mathbf`, `{…}`, `\approx118.6`, `\frac`, autolinks. All rows were checked by running the steps as written (0 failures). |

### IMPORTANT (addressed)

- Numbers hidden behind `\mathbf{}`, `{}` or a command (`\approx118.6`) are now traced.
- `check_math` hints: `–` says to move the en dash outside the math (inside it reads as a
  minus); hints added for `−`, `≈`, `≤`, `≥` and Greek letters; the parse problem is the last
  non-empty line of matplotlib's message.
- Seed rule: one definition of seed metrics (R², r², `r^2`, (N)RMSE, MAE, MSE, MAPE, skill,
  case-insensitive) and of a seed count (N ≥ 5, or `(N seeds)`), used for slide lines and notes;
  trigger normalisation handles `\mathrm{R}`, `{R}`, `^{\,2}`, `$12$%`, `$12\,\%$` and excludes
  powers of ten.
- Tick rule: covers offset text; "numeric" is defined so powers of ten count; `apply_report_ticks`
  swaps the class of exact `ScalarFormatter`, `LogFormatterSciNotation` and `PercentFormatter`
  (state kept) and overrides `get_offset`; the scenario accepts any `cm*` file (the decimal point
  comes from `cmmi10`).
- Italic runs on math lines are limited to letters, `.` and spaces, drawn as `\mathit`.
- A panel budget: an item with an Equation has at most one Panel part.
- `compare_deck` returns `(problems, extra_slides)`; the CLI prints `extra_slides`.
- Calibri is in the preflight (also with `--plan-only`), so nothing is rewritten without it.
- The check script: JSON schema stated; the title is the shape named `claim`; the helper's shape
  order is stated; `GetTypeFromProgID` for exit 2; `Get-Process` before attaching; `Quit()` only
  when nothing else is open; absolute paths; creates `-Preview`; `Open(path, -1, 0, 0)`; parsed by
  `powershell.exe` 5.1.
- `.gitattributes` in the CLI `init` bullet, the helper file list, the command anchors and the
  draft scenario.
- Content rules tell the drafter that a number on the slide needs a scope line.
- Gate step 4 computes the helper state afresh.
- Footer numbering, the `report_rc()` and title-slide deviations, a stale step reference, the
  fakes' BOM variants, the leftover-path and other-drive test cases.
- Tasks: `good/spec.json` hashes and `item_title`s updated before the golden is regenerated; the
  python-pptx-era CLI tests named for deletion; `test_system_copy_accepted` deleted; the interim
  exit test replaced in 8d; metadata fixtures migrated in 8e; Week script tested in 8b; the check
  script and `observed.json` tests are characterization tests watched against broken copies;
  `npm install --ignore-scripts`; the 8.4 build goes through `deck --plan-only`; the 6.1 drafts are
  copied to a durable folder.

`openspec validate add-weekly-report-command --strict` passes. The revision goes to the user for
approval.


## Round 11: the definitions-slides revision (2026-12-09)

Five reviewers (sonnet spec quality, opus TDD, sonnet docs, sonnet git, opus math and physics);
CI/CD skipped (no repo CI, Docker, `pyproject.toml` or `uv.lock` change; `jszip` is a vault
helper dependency). The user approved fixing every blocking and important finding before
approval (2026-12-09).

- **Verdict: BLOCKED**, 7 blocking, all fixed below.

### BLOCKING

| ID | Finding | Where addressed |
|---|---|---|
| R11-B1 | `math_symbols` stripped whitespace and braces before reading commands, so `\Phi r_2` became `\Phir_2` and `\bar{c}` became `\barc`, contradicting its own table. | S Report Lint "Symbol atoms": tokens first, then rewrites, command classes and one canonical form; 24 known-answer rows. |
| R11-B2 | A symbol written as plain text (`φ₀`, `ν*`) on a slide escaped the check. | S Content rules "Every symbol is defined"; S Report Lint "Plain-text symbols", its problem and scenario. |
| R11-B3 | The definitions slide overflowed at the caps (6 × 20 words), and the #231 item needed 7 entries. | S Content rules and Report Lint: 8 entries of at most 14 words; S House Style Deck: 8 pt spacing, `TERMS_WIDTH_IN`, fit stated; T 8.4 negative check. |
| R11-B4 | The panel example called a measured *Culex* value φ₀, wrote φ₀ as text and lost the comparison. | S Content rules "Panel sentences": the two-sentence example against our smallest φ₀ of 35° (force-surrogate grid levels 35, 45, 55°); D "Why panel lines are sentences"; T 6.1. |
| R11-B5 | The pinned anchor "each click adds one line" does not occur in the question "Does each click add one line". | S CI-Enforced Command Structure and T 8.8: "each click add one line". |
| R11-B6 | The figure rule breaks about 70 existing lint tests that use figureless items; 8b2 could not be green. | T commit 8b1b: `_spec_for` helper and the named call sites; the `Symbols` migration listed in 8.3a. |
| R11-B7 | Task 6.1 still described one slide per item and had no checks for clicks, definitions, `no_figure` or #224. | T 6.1 second attempt and its record list. |

### IMPORTANT (addressed)

- Symbol collisions: `R^2` kept whole; units only after a number or another unit; `\text`,
  `\operatorname`, `\overline`, `\boldsymbol` normalised; `\mathsf`, `\mathcal`, `\mathbb` and
  any unknown command are problems; a head with no atom is a problem; coverage is per item.
- Equation and Terms join the trigger text and the seed scan; Terms text outside math is traced
  to the notes.
- Physics wording: the corpus is 27 configurations (21 training, 6 held out), not "27 training";
  Φ is the total stroke angle in radians inside k, equal to 2φ₀; φ₀ is quoted in degrees; Re_P
  names its speed (peak, at mid-span) and length (maximum chord).
- Figure search reuses Step 3's paginated file list (not `gh pr view --json files`, cut at 100),
  looks on `origin/main`, applies the reuse, provisional-PR and mosquito-claims rules to found
  figures and captions; the review gate lists every `no_figure` reason; deck-check question 8 on
  figure labels.
- Edge cases: builds without panel or Also, text-only Terms entries and the term image index;
  `EQUATION` and `NO FIGURE` notes conditions; malformed `builds` rows; effect type and duration
  read back and compared; `no_figure` type and duplicate checks; Terms parsing (first `: `
  outside a code span, empty entry); problem prefixes `terms:` and `figure:`.
- Commit plan: 8b1a (drop the panel budget) and 8b1b (figure rule) split out of 8b2; 8c waits
  for the user's OK of the helper; a PR comment lists the commits after 8-1; 8.2 and 8.3 marked
  as done under the 2026-12-08 grammar; 8.8 points at 8.3b.
- Stale pointers in proposal.md (superseded click builds and "a figure on most items") and the
  D3 heading date.

`openspec validate add-weekly-report-command --strict` passes. A narrow re-review follows.

## Round 12: narrow re-review of the round-11 fixes (2026-12-09)

Three reviewers: opus (symbol checker and physics, by experiment: a literal `math_symbols` from
the spec text, run on every known-answer row; 47 of 48 spans passed), opus (commit and test
plan against the real code and tests), sonnet (cross-file consistency; no blocking or
important findings, every R11 entry present).

- **Verdict: NEEDS REVISION**, 2 blocking, all fixed below. No question for the user.

### BLOCKING

| ID | Finding | Where addressed |
|---|---|---|
| R12-B1 | Letters inside `\frac` and `\sqrt` arguments were never atoms ("one ASCII letter outside every command argument"), so `\frac{F}{q S}` left q and S unchecked. | S "Symbol atoms" step 4: groups other than font, accent and subscript arguments are read again for atoms, recursively; rows for `\frac`, `\sqrt` and the `\frac` form of k. |
| R12-B2 | 8b1b was not green: `test_math_lines_get_an_image_path` inserts a figureless item and builds a plan; the two sites cited instead build no SPEC (they are `Symbols` sites). | T 8b1b: that test named; `_spec_for` replaces every `EMPTY_SPEC` call site; the two `Symbols` sites moved to 8.3a. |

### IMPORTANT (addressed)

- `$40\,\mu\mathrm{m}$` gave `\mu`: `\mu` between a number and a unit is now a unit prefix.
- Other superscripts (`x^n`, `A^T`) are powers whose contents are read for atoms; `R^2` stays
  whole only without a subscript (`r_2^2` gives `r_2`); the wing length squared is `(R)^2`.
- `\sin`, `\cos`, `\tan`, `\exp`, `\log`, `\ln`, `\max`, `\min`, `\nabla`, `\ldots`, `\cdots`,
  `\quad` are non-symbols, so the stroke law can be written; a bad accent argument is a problem;
  the dead `\bm` and `\textrm` rewrites are gone.
- The 8.3a `Symbols` migration list is complete (source and tests); 8.9 has 8b2-plan and 8f
  entries; the example plain-terms scenario asserts a glossary problem, not a non-empty list.
- D3's example and the 8b2 worked example define ν* when the scope line shows it.
- The definitions-slide fit is restated from rendered sizes (entries end near y = 5.1 in), and
  Math Lines refuses a term image that wraps.
- Φ reads "equal to 2φ₀ in radians"; citation years are not traced, code-span numbers are.
- Nits: a plan-scenario panel made a sentence; a wrapped paragraph reflowed; "Step 3's file
  list" written in the spec's prose; 6.1 writes φ₀ = 35° as math; staging by name and the
  not-usable note cover 8b1a to 8b2.


A re-run of the literal `math_symbols` on the revised text passed all 57 known-answer spans.
Its remaining points were also fixed: a font argument that is not letters (`\mathbf{F_x}`) is a
problem; rows for `\Delta\mathrm{Re}` and `10^{n}`; a superscript on a number follows the power
rule; the citation-year exemption is the pattern `et al\.,? \(?(\d{4})\)?` only; the
contradictory "centred at y = 1.3 in" is gone; and every Terms entry, text-only included, is
measured for wrapping in `write_math_images`.

`openspec validate add-weekly-report-command --strict` passes. The revision goes to the user for
approval.

## Round 13: PR review of section 8 and the helper (2026-12-14)

`/review-pr` on #257 at `d64259d`, with the vault helper `deck-style/` at `be04f03`: five
reviewers (code quality, testing, scientific rigour, build and infrastructure, behaviour).
Posted as pullrequestreview-6337890447. Every blocking item and most important items were
reproduced against `d64259d` before posting. The user chose (2026-12-14) to fix the blocking
and important items in this round, and to fix the identity strings forward, not by rewriting
the branch.

- **Verdict: REQUEST_CHANGES**, 4 blocking, 15 important.

### BLOCKING

| ID | Finding | Where addressed |
|---|---|---|
| R13-B1 | Inputs that pass the lint break the build: an empty Next bullet or Also part crashes the helper; a C0 control character gives a pptx that is not well formed. | 8.11b: lint problems for each; `## Next` with no bullets is a grammar problem. |
| R13-B2 | Math images are shrunk on the slide: one math span wider than its box cannot wrap, and the wrap width ignores the 0.04 in save pad. | 8.11c: wrap at the box less both pads; a line still wider than its box is refused. |
| R13-B3 | `slide_numbers` gaps: the claim is never traced; `1,101` splits; an en dash as a minus loses the sign; `.7` is dropped. | 8.11b: the claim is traced and triggers the Scope rule; digit groups join; such dashes before a digit are a problem; `.7` reads as `0.7`. |
| R13-B4 | A test listed personal identifiers in a public repo. | `968ce0a`: read at run time. |

### IMPORTANT

| ID | Finding | Where addressed |
|---|---|---|
| R13-I1 | `metadata` can certify a deck built from other text or tools. | 8.11g: `deck` writes a build stamp; `metadata` checks it. |
| R13-I2 | A `matplotlibrc` changes the math images. | 8.11c: render inside `rcParamsDefault`. |
| R13-I3 | `compare_deck` does not read the slide body. | 8.11f: the check script reads each named shape's text; the deck's media are hashed against the plan images. |
| R13-I4 | Preflight checks `image-size`, not `jszip`; any Node major passes. | 8.11e; helper `package.json` drops `image-size`. |
| R13-I5 | `_node_error` reports a stack frame for a `TypeError`. | 8.11e. |
| R13-I6 | `make_deck.js` pins the first helper path. | 8.11e: refused when it requires another helper. |
| R13-I7 | No way to add a one-off slide from `make_deck.js`. | 8.11d: helper `extraSlides` option. |
| R13-I8 | Layout constants duplicated across Python and the helper. | 8.11d: plan `layout` block; the helper refuses a plan whose layout differs from its own. |
| R13-I9 | An empty label counts as present. | 8.11b. |
| R13-I10 | A link in the claim, or with empty text, is lost. | 8.11b. |
| R13-I11 | A PowerPoint timeout leaves a hidden presentation; the advice risks the user's open decks. | 8.11e: message reworded. |
| R13-I12 | A refused `deck` leaves the plan and images out of step. | 8.11c: every check runs before anything is written; images render to a temporary folder and are swapped in. |
| R13-I13 | The helper's own temp file is left on a Node timeout. | 8.11e. |
| R13-I14 | `entrance` type check had no killing test. | 8.11f. |
| R13-I15 | Nothing runs the real helper, the check script or Calibri math. | 8.11h: opt-in end-to-end test; skip-if-absent Calibri test. |

### SUGGESTIONS: follow-ups

Not fixed in this change; recorded here for a follow-up issue. Items that round 14 found again
are listed under Round 14.

- One `resolve_text_font()` in place of four font checks; refuse `calibril.ttf`; record the
  versions of `calibrib.ttf` and `calibrii.ttf`.
- Stale comments: `Untitled=0` in the check script and the spec; the helper's `addBuilds`
  comment; the duplicate `f: 0.305` in the helper.
- Type hints on `meeting_date`, `_wrapped`, `_laid_out`, `_plan_lines` and the inner `line()`;
  a top-level `date` import; one copy each of `_PNG_MAGIC` and `_ISO_DATE`.
- Refuse `--preview DIR` inside the report folder.
- `_build_deck`: re-raise `KeyboardInterrupt` rather than turning it into a `CliError`.
- `_helper_dir`: use `_run_git` (timeout, UTF-8).
- `hide_calibri`: key on `request.path.name`.
- Trace numbers in Equation and Terms math, Also parts and Next bullets, or say in the spec that
  they are not traced; `$1.2^{2}$` traces as 1.2.
- Link URLs: require `https?://` with no spaces or `(`; a URL holding `)` is cut.
- One read-back capture of a URL with a `#fragment`.
- RECAPTURE: say to normalise `observed.json` to LF.

## Round 14: narrow re-review of the round-13 fixes (2026-12-15)

`/review-pr` on #257 at `5df3a80`, narrow: the fix commits 8.11a–h (`968ce0a`..`5df3a80`) and
the vault helper at `7b8ea60`. Five reviewers; each fix was re-checked by reproducing its
round-13 input against the fixed code, with the real helper under Node 22 and PowerPoint.
Posted as pullrequestreview-6357984701. The user chose (2026-12-15) to fix the blocking and
important items in this round and to record the suggestions as follow-ups.

- **Verdict: REQUEST_CHANGES**, 2 blocking, 6 important.
- Closed: R13-B2, B4, I2, I4, I5, I6, I7, I8, I11, I13, I14. Partly closed: R13-B1, B3, I1, I3,
  I9, I10, I12, I15 (carried on below).

### BLOCKING

| ID | Finding | Where addressed |
|---|---|---|
| R14-B1 | No CI since 2026-12-10: the branch conflicts with `main` in `openspec/project.md`, and GitHub runs no `pull_request` workflow on a conflicting PR. | 8.12a: merge `main`. |
| R14-B2 | Characters that are not legal XML pass the lint and give a pptx that is not well formed: U+FFFE / U+FFFF in `report.md`, and any control character in spec strings. | 8.12b: one XML-character check in the lint for report lines and spec strings, and again in `build_plan`. |

### IMPORTANT

| ID | Finding | Where addressed |
|---|---|---|
| R14-I1 | The deck check does not tie pictures to shapes; title, closing title, byline, footer and link text are unchecked; `fonts: []` fails open. | 8.12g (helper names the byline and footer shapes: vault commit). |
| R14-I2 | `build.json` stamps neither the spec nor the mosquito-cfd commit that built the deck. | 8.12f. |
| R14-I3 | The image swap in `write_math_images` is not atomic. | 8.12e. |
| R14-I4 | Helper: an `async` `extraSlides` loses its slides. | 8.12h (vault commit). |
| R14-I5 | `slide_numbers` still loses the sign: spaced or braced minus in math, more dash characters, a dash and space before a digit. | 8.12c. |
| R14-I6 | Text made only of invisible characters counts as present (labels, bullets, parts, link text). | 8.12d. |

### SUGGESTIONS: follow-ups

Not fixed in this change; recorded here for a follow-up issue.

- Lint (C1 controls are refused by 8.12b): join digit groups split by NBSP; refuse
  reference-style links; false positives on `Node 22.17.1`, ISO dates and `PR #231` in traced
  lines.
- Helper: `checkPlan` checks less than its comment says (`links` not an array, non-string
  `figure.file`, missing `report_date`); `Object.hasOwn` in place of `in`; pass `extraSlides` a
  context (plan, style, next page number); guard `runs[0]` in `bullets()`; `addBuilds` skips
  slides with no builds before reading them.
- Build: verify the helper path at run time rather than parsing `make_deck.js`;
  `_NODE_ERROR_LINE` requires `Error:` and drops the `Node.js vNN` trailer; enforce the timeout
  through a `.cmd` shim (kill the tree, or require `node.exe`); one source for package
  versions; tie `NODE_MAJOR` to the helper's `engines`; drop `NODE_OPTIONS`; the
  PowerPoint-timeout message names the leftover `.report-*.pptx` to delete.
- Stamp: `type(schema_version) is int`; refuse unknown keys; record a sha256 of
  `house_style.js`; one `schema_version` constant; derive `_TOOL_VERSION_KEYS`.
- Messages: print widths to 3 decimals.
- Spec: the CLI `deck` steps still name `write_plan` before the images; the `cmd_deck` comment
  "a refused deck writes nothing" holds only before Node runs.
- Tests (the `numbers:` prefix is asserted since 8.12c): `## Next ` with a trailing space; a span just over the inner panel width; a
  `1,1,101` known-answers row; a compare case changing only letter case; the entry name in the refused-deck test; the identifier
  guard scans decoded JSON strings.

## Round 15: narrow re-review of the round-14 fixes (2026-12-15)

`/review-pr` on #257 at `1bbebd9`, narrow: the fix commits 8.12a–h (`57df2b4`..`1bbebd9`) and
the vault helper at `0a3fc77`. Five reviewers; each fix was re-checked by reproducing its
round-14 input against the fixed code. Posted as pullrequestreview-6363117969. The user chose
(2026-12-16) to fix the blocking and important items in this round and to record the
suggestions as follow-ups.

- **Verdict: REQUEST_CHANGES**, 1 blocking, 6 important.
- Closed: R14-B1, B2, I1, I2 (but see R15-I5), I3, I4. Partly closed: R14-I5, I6 (carried on
  below).

### BLOCKING

| ID | Finding | Where addressed |
|---|---|---|
| R15-B1 | Outside math, `-` or U+2212 then a space before a digit (`C_L = − 1.2`) reads as unsigned, and the lint accepts a Key showing −1.2 against a Result stating 1.2. | 8.13a: the lint refuses a spaced minus before a digit outside math. |

### IMPORTANT

| ID | Finding | Where addressed |
|---|---|---|
| R15-I1 | In math, a subtraction after a spacing command (`$a\,-\,1.2$`), a prime or `\%` reads as a negative number; `$x \lt - 3$` loses the sign. | 8.13a. |
| R15-I2 | `has_visible` counts blank-looking characters: the Hangul fillers (U+115F, U+1160, U+3164, U+FFA0), the braille blank U+2800 and U+FFFC. | 8.13b. |
| R15-I3 | A deck with malformed XML gives a traceback (`ElementTree.ParseError` is a `SyntaxError`), not a `media:` problem. | 8.13c. |
| R15-I4 | When putting the old images back fails, the CLI message does not name the folder that holds them (the path was only an exception note). | 8.13d. |
| R15-I5 | `deck --repo` can stamp a checkout other than the one whose `mosquito_cfd` built the deck. | 8.13e: `deck` drops `--repo` and stamps the checkout of the imported package. |
| R15-I6 | Tests narrower than the fixed behaviour: the failed swap with old and new images sharing a name; sign rules the spec states without a test; combining marks. | 8.13a, b, d. |

### SUGGESTIONS: follow-ups

Not fixed in this change; recorded here for a follow-up issue.

- Provenance: a tree dirty at build and differently dirty at metadata passes (record a hash of
  the diff and untracked files); the report window in the title notes is not stamped.
- Messages: a pre-8.12f `build.json` gets only "spec_sha256 must be a sha256" (add "run deck
  again"); a lone surrogate in an unused spec key surfaces as a raw `UnicodeEncodeError` after
  `report.pptx` is replaced (check `non_xml_problems(spec)` in `cmd_deck`).
- `compare_media`: a linked picture or one with no `cNvPr`, even on a hand-added slide, gives a
  raw `KeyError(None)` / `AttributeError`; a blip-filled `p:sp` or slide background picture is
  not seen; media members are read whole.
- Check script: a byline with no `|` keeps the whole text in the temporary observed JSON; the
  header comment's wrapping.
- Swap: leftover `.deck-old-*` folders are not swept or reported; the docstring's claim about an
  open old image is wrong on Windows; images are swapped in before `save_plan` and the build.
- Code shape: `spec` reaches `write_build_stamp` by mutating the preflight dict;
  `_expected_pictures` repeats the shape-name lists of `_expected_slides`.
- Tests: an extra `mosquito_cfd` key and a 65-hex value in the stamp checks; a non-ASCII spec in
  the canonical-hash test; a KeyboardInterrupt mid-swap; `_remove_tree`'s chmod path on Linux.
- Signs: `3  – 4` (two spaces before an en dash) is flagged although it is a range.

## Round 16: narrow re-review of the round-15 fixes (2026-12-16)

`/review-pr` on #257 at `e8d7036`, narrow: the fix commits 8.13a–e (`c0e1315`..`e8d7036`). Five
reviewers; each fix was re-checked by reproducing its round-15 input against the fixed code, and
the two blocking findings were reproduced again through `lint_report`. Posted as
pullrequestreview-6379405197. The user chose (2026-12-16) to fix the blocking and important
items in this round and to record the suggestions as follow-ups.

- **Verdict: REQUEST_CHANGES**, 2 blocking, 5 important.
- Closed: R15-I2. Closed with a new defect: R15-I4 (see R16-I2). Partly closed: R15-B1, I1, I3,
  I5, I6 (carried on below).

### BLOCKING

| ID | Finding | Where addressed |
|---|---|---|
| R16-B1 | Outside math, a minus is still read as unsigned, with no problem, when the gap before its digit is a tab or another Unicode space (U+2002, U+2003, U+2007, U+205F, U+3000), an invisible format character (U+200B, U+200D, U+2060, U+00AD), or a span boundary (`−*1.2*`, `-$1.2$`); and after a math span ending in a sign when the gap is U+2009, U+202F or a tab. | 8.14a. |
| R16-B2 | In math, a unary sign before a bracket, group or command (`-(1.2)`, `-{1.2}`, `-\mathrm{1.2}`, `-\left(1.2\right)`) or before `~` loses its sign; `$C_L = \quad - 1.2$` reads as a subtraction because the `d` of `\quad` counts as an operand. | 8.14b. |

### IMPORTANT

| ID | Finding | Where addressed |
|---|---|---|
| R16-I1 | The build stamp can name code that did not run: a package installed non-editable into the gitignored in-repo `.venv` is stamped with the enclosing checkout's commit as clean, and the script's own checkout (`REPO_ROOT`, the deck-check script, `metadata`'s default `--repo`) can differ from the package's. | 8.14e. |
| R16-I2 | When deleting a new image fails during a failed swap, the error says the old images could not be put back and names an empty aside folder that is then kept; the new image is left in `deck/`. | 8.14c. |
| R16-I3 | A deck part with an unknown XML encoding (`LookupError`) or a corrupt compressed stream (`zlib.error`) escapes `compare_media`; the second prints a traceback. | 8.14d. |
| R16-I4 | `_OPERAND_END` is quadratic on runs of `{}` (3.7 s at 32k characters), and `_tighten_math_signs` re-searches every prefix. | 8.14b: the text before a sign is read right to left. Round 17 found two scans still quadratic (R17-I3), so 8.14b did not make the scan linear. |
| R16-I5 | Mutants that survive: `_MATH_ENDS_IN_SIGN` reverted; the interrupt note removed; only the first restore error in the message; `unlink` failures swallowed; `(?<!\d)` removed from `_SPACED_MINUS`; U+2009/U+202F dropped from the range lookbehind; `\leqslant`/`\geqslant` dropped; `from None` for `from exc`. The test of `_code_checkout` restates its code. | 8.14a, b, c, e. |

### SUGGESTIONS: follow-ups

Not fixed in this change; recorded here for a follow-up issue.

- `has_visible`: U+1D159 (musical null notehead) draws nothing but counts as visible.
- Math: `\rightarrow`, `\mapsto`, `\coloneqq` before `- 3` would read as a subtraction if the
  command allowlist ever admits them; `\hspace{…}` and `\mkern…` leave stray numbers.
- Prose: the spaced-minus message could suggest an em dash for prose; link text is refused
  although it is never read for numbers; `s55 - 12` reads unsigned because a digit comes first.
- Swap: wrapping in `OSError` drops `errno`; a second interrupt during the restore leaves the
  old images in the aside folder with no note.
- `compare_media`: the entity-expansion guard comes from expat, not the code (`defusedxml` or
  refuse a DOCTYPE); media members are read whole; the malformed-XML test asserts only `media:`.
- Docstrings: `_sign_problems` does not mention the spaced-minus rule; some new lines exceed 88
  characters.

## Round 17: narrow re-review of the round-16 fixes (2026-12-16)

`/review-pr` on #257 at `e8f14f8`, narrow: the fix commits 8.14a–e (`aca6b3c`..`e8f14f8`). Five
reviewers; each fix was re-checked by reproducing its round-16 input against the fixed code.
Posted as pullrequestreview-6382701185. The user chose (2026-12-16) one last fix round, 8.15:
the blocking finding and I1 are fixed by replacing the sign patterns with a refuse-by-default
rule, and I2 by checking that the scripts are tracked. The other findings and the suggestions
go to one follow-up issue, #285. There are no more `/review-pr` rounds on #257: 8.15 is
checked by re-running the round-17 reproductions and a mutation run.

- **Verdict: REQUEST_CHANGES**, 1 blocking, 5 important.
- Closed: R16-I2. Partly closed: R16-B1, B2 (with over-refusal, R17-I1), I1, I3, I4, I5
  (carried on below).

### BLOCKING

| ID | Finding | Where addressed |
|---|---|---|
| R17-B1 | More spellings show a minus that `slide_numbers` reads as unsigned, with no problem: `$C_L = {-}{1.2}$` and `$C_L = {-}(1.2)$` (the sign is unbraced only after the scan); `$C_L = \mathrm{-}\,1.2$` (the `m` of `\mathrm` counts as an operand); `$C_L = -$$1.2$` and `$C_L = -$ $1.2$` (adjacent math spans); `−$(1.2)$`, `−$\frac{1}{2}$`, `-${1.2}$` and `-$\mathrm{1.2}$` (a math span that opens with a group or command); and `−` then U+034F, U+FE0F or U+3164 then `1.2` (blank characters that are not Unicode Cf). | 8.15a: refuse by default. |

### IMPORTANT

| ID | Finding | Where addressed |
|---|---|---|
| R17-I1 | The refusal of a sign before a bracket, group or command rejects ordinary equations (`$\Delta G = -\ln 2$`, `$y = -\sin 30$`, `$-\sqrt{2}$`, `$\Delta = -(1.2 \pm 0.1)$`, `$10^{-(3)}$`), its advice cannot express −ln 2 or −√2, and it is uneven (`$-\log_{10} 2$` passes). | 8.15a: function commands are exempt; `\frac` stays refused with advice that fits. |
| R17-I2 | `_code_checkout` checks only the package files with `ls-files`; a copy of `scripts/weekly_report.py` in a gitignored folder of a clean checkout is accepted, and the deck-check script beside it is used unseen. | 8.15b. |
| R17-I3 | Two scans are still quadratic: `in_code` checks every code span for every match in `_sign_problems` (4.42 s at n = 8k), and `_binary_sign_at`'s `rfind("\\", 0, end)` has no lower bound in `_tighten_math_signs` (1.55 s at n = 40k). The 8.14b task, its commit message and the R16-I4 row call the scan linear. | Follow-up issue #285. 8.15a makes both scans linear while it rewrites this code, and the wording is corrected here and in tasks.md. |
| R17-I4 | `compare_media` lets a corrupt LZMA member (`LZMAError`), an unsupported compression method (`NotImplementedError`) and an encrypted member (`RuntimeError`) raise. | Follow-up issue #285. |
| R17-I5 | Surviving mutants: the `in_code` guard on `_SPACED_MINUS` and both of its bounds; the swap message keeping only `notes[0]`, dropping the deck folder, or reporting only the first stuck image; each bracket/command alternative; `_RELATION.fullmatch` as `.match`; the range exception and `.5` form of the sign-before-math rule. | Follow-up issue #285, for the mutants in code that 8.15a does not replace. |

### SUGGESTIONS: follow-ups

Not fixed in this change; recorded in the follow-up issue #285.

- Code spans: `_SIGN_AT_END` refuses a sign in a code span before a math span, but the spec says
  no problem starts inside a code span. Pick one rule.
- Invisible characters: the Cf refusal also catches emoji ZWJ sequences, soft hyphens and the
  RLM/LRM marks of right-to-left text; duplicate Cf characters give duplicate problems.
- Ranges: `from $0.8$-$1.2$` is refused, because the exception cannot see a digit in the
  previous math span.
- Changed readings to know about: `` x`1` `` and `*a*1` give no number; `2*3*4` reads `234`;
  `` `_`*1.2* `` reads `0.2`.
- The spacing characters are listed in `_SPACING` and `_SPACING_ENDS`, and whitespace is handled
  a third time in `_skip_spacing_back`: derive all three from one constant.
- `_binary_sign_at`'s `end == 0` branch is unreachable; `_GAP`'s newline exclusion relies on
  every caller passing one line.
- `_code_checkout`: the docstring omits `RuntimeError`; `script_root=REPO_ROOT` is bound at
  definition time; "installed copy?" misleads when one file is merely untracked; a script outside
  git and `metadata` without `--repo` on a refused checkout have no test.
- `compare_media`: `KeyError` is redundant beside `LookupError`; media members are read whole, so
  a very large member raises an uncaught `MemoryError`.
- Swap: an interrupt inside the unlink or restore loop leaves old images in the aside folder with
  no note.
- About 18 new comment and docstring lines exceed 88 characters; `slide_numbers`' docstring does
  not mention the step that drops italics and backticks.

## Implementation reconciliation (new-feature step 9)

After round 17 and fix round 8.15, `proposal.md`, `design.md`, `tasks.md` and the spec were read
against the code, the tests and the helper at `0a3fc77`, in five slices.

| Finding | Resolution |
|---|---|
| A dash that reads as a minus before a math span (`–$1.2$`) read `1.2` with no problem. | Fixed in `69ed630`: refused outside math when its gap holds more than spaces; each dash gives one problem. |
| A Terms meaning of only blank-looking characters (U+3164, U+2800) passed. | Fixed in `69ed630`: the meaning needs a visible word. |
| The command's open-PR and issue lists had no `--limit` (gh returns 30). | Fixed in `15d8297`: `--limit 1000` and a count check; the checker requires `--limit` on every Step 2 list call. |
| `init` checked tracking only when the folder was on disk. | Fixed in `15d8297`. |
| The maintainer-path finder skipped the `.ps1` script. | Fixed in `15d8297`: every file under `src/` and `scripts/` is read. |
| The commit-OK anchor was kept out of Step 7 only. | Fixed in `15d8297`: out of every section before Step 8. |
| Shared-axis label exemption without `label_outer`; image errors name the decoded reference; a deleted output is refused by the output read; `(N-seeds)`. | The code is kept; the spec follows it (`4a6d98f`). |
| Text the code had moved past: the deck step order, `init`'s `kept`, the vault gate's eight steps, the extra-heading rule, vault `dirty` scope, `deck_style` checks, the SOURCES format, the `make_deck.js` wrapper, the backslash rule, the odd-`$` scope, two design figures. | Updated in `cf87073`. |
| Named cases with no test: `$12$%`, `$R^{\,2}$`, `$C_L \approx -\,1.2$`, a 31-word Result, `cmmi10.ttf`, no missing-glyph problem for `°` in math, the refused deck naming the Terms entry. | Tests added in `69ed630` and `15d8297`. |
