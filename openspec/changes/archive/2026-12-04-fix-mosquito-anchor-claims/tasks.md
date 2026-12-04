# Tasks

Section P is PR 1 of 2 (this change directory). Sections 0–7 are PR 2 of 2, on branch
`fix-mosquito-anchor-claims-impl` in its own worktree (design D7). Section 8 is the archive pull
request. Section 9 is follow-up drafts.

Rules for every commit and push:
- TDD: write or change the tests first and see them fail locally for the stated reason. Tests and
  implementation are then committed together, so every commit is green. The red output goes in
  the PR description.
- Stage by explicit path; never `git add -A` or `git add .`. Check `git status --short` for stray
  untracked files before each commit. New files are `git add`-ed before the guard runs, because
  it scans tracked files only.
- No commit message, PR title or PR body puts a GitHub closing keyword (close, closes, closed,
  fix, fixes, fixed, resolve, resolves, resolved) directly before an issue reference, even
  negated. Subjects end "(advances #N)". The change id and the `fix(...)` commit type are allowed
  where no issue reference follows. Before each push,
  `git log origin/main..HEAD --format=%B | grep -nEi '\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\b[: ]*(#|[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#|https?://github\.com/[^ ]+/issues/)'`
  prints nothing; the same check is run on the PR body. It also covers a reference written as
  `owner/repo#N` or as an issue URL.
- Each commit ends with the Co-Authored-By trailer. The squash message is GitHub's default.
- Work in worktrees under `.claude/worktrees/`; never check out a branch in the main checkout.
- Tests run from Git Bash: `uv sync --frozen --group viz`, then
  `uv run --frozen pytest -m "not gpu"`.
- Push only with the maintainer's approval, and by name: `git push -u origin <branch>`. Before
  each push: `git fetch origin`, merge `origin/main` in (never rebase), then
  `git merge-base --is-ancestor origin/main HEAD`.
- After review, each fix is its own commit with its own focused re-review.
- Write test files and scripts that hold regular expressions with the file tools, not a shell
  heredoc: on this machine a heredoc drops one backslash of a doubled pair, which silently
  disabled a pattern twice during review. Every scan gets a positive control per pattern.

## P. PR 1 of 2: the proposal (branch `fix-mosquito-anchor-claims`)

- [x] P.1 `git status --short` shows only `?? openspec/changes/fix-mosquito-anchor-claims/`.
- [x] P.2 `openspec validate fix-mosquito-anchor-claims --strict` and
  `openspec validate --strict --specs`.
- [x] P.3 `uv run --frozen pytest tests/test_live_spec_claims.py tests/test_flight_scale.py
  tests/test_flight_scale_blocks.py tests/test_force_surrogate_sweep.py
  tests/test_convention_frames_and_omega.py tests/test_settling_preregistration.py -q`, then the
  full suite once. This shows CI is green with the deltas active while the code still carries
  the old names.
- [x] P.4 `git add openspec/changes/fix-mosquito-anchor-claims/`; one proposal commit,
  `docs(openspec): propose fix-mosquito-anchor-claims (advances #201, #237, #79)`;
  `git diff --stat origin/main...HEAD` shows seven files. Review fixes follow as their own
  commits, in the same seven files.
- [x] P.5 The pre-push steps of the rules above; stop for approval;
  `git push -u origin fix-mosquito-anchor-claims`. PR title: "Propose correcting the
  mosquito-anchor claims (#201, #237, #79), PR 1 of 2". Opened as #239.
- [x] P.6 Draft, for approval, a note for #204: the guard will scan its new files, and
  `examples/settling_check/DECISION.md` must keep the paragraph that says "total stroke" (its
  flight-scale link is already required by `test_linking_doc_points_to_the_page_without_restating`).
  Posted on #204 after approval.
- [x] P.7 After PR 1 merges (design D7): `git fetch origin`; confirm the branch's tree equals
  main's (`git diff --quiet origin/main fix-mosquito-anchor-claims`); `git worktree remove` the
  PR 1 worktree; `git branch -D fix-mosquito-anchor-claims`; then create the worktree
  `.claude/worktrees/fix-mosquito-anchor-claims-impl` on a new branch
  `fix-mosquito-anchor-claims-impl` from `origin/main`, and `uv sync --frozen --group viz` in it.

## 0. Red first (local only, nothing committed)

Both guard files stay untracked in the worktree's `tests/` until commits 2 and 7 stage them.
Until commit 7, run the suite with `--ignore=tests/test_grid_anchor_tree.py`.

- [x] 0.1 Write the tests of `tests/test_grid_anchor_claims.py` (design D4) with no helper
  defined. Run the file. Expected: NameError on the helpers. This is the red output for
  commit 2.
- [x] 0.2 Add the helpers and rules to that file and write `tests/test_grid_anchor_tree.py`. Run
  the tree file. Expected failures: the tree scan, on the 18 files listed in the design's Risks
  section, and the positive anchors, because the corrected wording is not written yet (the
  roadmap home, the `constants.py` comment, `openspec/project.md`, both corpus READMEs). The
  specification scan passes, because the change is active and the effective text is already
  clean. If a file outside the proposal's Impact list fails, add it to the proposal before
  fixing it. This is the red output for commit 7.

## 1. Rename the constants (commit 1)

- [x] 1.1 Tests first. In `tests/test_force_surrogate_sweep.py`, `tests/test_flight_scale.py` and
  `tests/test_flight_scale_blocks.py` change every use to `PRELIM_GRID_*`, including
  `MODULE_DRIFTS` and the `monkeypatch.setattr` strings in `test_pitch_levels_reach_the_comparison`
  and `test_configuration_count_follows_the_grid`. Add literal value pins of the three tuples to
  `test_force_surrogate_sweep.py`. No old name is written in these files. Run. Expected:
  collection errors (ImportError in the sweep tests; AttributeError at the parametrize in the
  blocks tests).
- [x] 1.2 Rename in `force_surrogate/constants.py`, `sweep.py` and `flight_scale.py`
  (`_corpus_grid`, `comparison`, its docstring including the `constants.…_*` mention,
  `MODULE_INPUTS`). Values untouched.
- [x] 1.3 Run the sweep, full-corpus and flight-scale tests. Expected: green, including both
  byte-identity regeneration tests, the drift-table test and the AST tests.
- [x] 1.4 Run `uv run python tests/_flight_scale_blocks.py`; `git diff --exit-code
  docs/mosquito-flight-scale.md docs/future-work.md` must pass.

## 2. Guard helpers, rules and their tests (commit 2)

- [x] 2.1 The tests of design D4, "Tests in `test_grid_anchor_claims.py`", except the
  (file, stale, required) table and the deliberately-untouched deck test, which go in with the
  commits that make them true (3.x). Seen red in 0.1, before the helpers existed (NameError).
- [x] 2.2 `in_scope`, `units`, the seven rule functions, `scan`, `scan_specs` and the empty
  allowlist, with the patterns of the design D4 rule table. Expected: green. Run
  `ruff format --check` on the file.

## 3. Correct the wording

Follow design D3. In each commit, add the sentences it writes to the guard's must-pass list, and
its rows to the (file, stale, required) table. After each file, rerun the tests listed for it.

- [x] 3.1 (commit 3) `force_surrogate/constants.py`: the comment above the three constants
  (project's own choices; half-amplitudes φ₀ and α₀; f\* dimensionless; a link to
  `docs/mosquito-flight-scale.md`). The species word becomes "preliminary grid", with nothing
  added, in: `sweep.py` (module and `build_kinematic_grid` docstrings);
  `force_surrogate/__init__.py`; `examples/prelim_sweep_fine/generate_full_corpus.py`;
  `cluster/argo/scripts/submit_workflow.sh`; docstrings in `tests/test_full_corpus_deck.py`,
  `tests/test_submit_workflow_smoke_guards.py`, `tests/test_force_surrogate_sweep.py`.
  Tests that read `submit_workflow.sh`: `test_submit_workflow_smoke_guards.py`,
  `test_argo_workflows*.py`.
- [x] 3.2 (commit 4) `docs/force_surrogate/roadmap.md`:
  - "Sweep design": the home (design D3): lead, table with a Basis column, "What was measured",
    "Why f\* has no value in hertz";
  - remove the three "within pre-APEX" clauses and the `cfd-approach.md` citation;
  - provenance note: it becomes "The validated demo run uses φ₀ = 70° (140° peak-to-peak), a
    generic large-amplitude case, not a mosquito value." The stale anchor, the parenthetical that
    RESULTS.md attributes the 70° to van Veen, and the sentence proposing a RESULTS.md
    clarification all go;
  - Reynolds-policy note: delete the clause "biological fidelity (Re co-varies with kinematics)";
  - "Verified source numbers": delete the three Bomphrey rows and the banner above them; drop
    Bomphrey from the `Citations:` line; retitle the section "Validated-baseline provenance (this
    repo's values)";
  - notation: φ₀ and α₀ in the Reynolds-policy note, the baseline row and the PR table row.
  Tests that read this file: `test_flight_scale_blocks.py` (the flight-scale link must be
  present, now in the home; no derived decimal on a line naming *Anopheles*, *coluzzii*, reduced
  frequency or Re_L, so keep the f\* levels off such lines); `test_t4_stale_claims.py` (keep
  "`CF_chord`" and "0.923"; no "explain", "resolv" or "settle" in a sentence or row with
  "chord"); `test_no_false_diffused_ib_claim.py` (keep "2.4 min"; no "still applies");
  `test_coordinate_convention_sign.py` (keep the sign-convention link).
- [x] 3.3 (commit 4) `examples/prelim_sweep/README.md`: lines 3 and 25–36 (the sentence and link;
  no hertz equivalents; "These levels are the project's own choices" in place of the sentence
  that anchored the sweep on a species); φ₀ and α₀ at lines 17, 41–42 and 75–76.
  `examples/prelim_sweep_fine/README.md`: lines 5 and 16. Tests that read them:
  `test_linking_doc_points_to_the_page_without_restating`;
  `test_force_surrogate_evidence_figure.py` (the coarse README must not contain "2.4");
  `test_no_false_diffused_ib_claim.py`; `test_coordinate_convention_sign.py`;
  `test_readme_comparison_docs.py`; `test_committed_surrogate_provenance.py`;
  `test_force_surrogate_scale_invariance.py`; and for the fine README `test_t4_stale_claims.py`,
  `test_surrogate_bench_readme.py`, `test_committed_comparison_figures.py`,
  `test_force_surrogate_architecture.py`.
- [x] 3.4 (commit 4) `docs/field_surrogate/roadmap.md:241` (species word only; keep the
  sign-convention link, `test_coordinate_convention_sign.py`). `docs/future-work.md` §1: the two
  edits of design D3, with ν\* introduced as the deck's dimensionless viscosity and no decimal
  number (`test_future_work_section_1_prose_has_no_derived_number`,
  `test_future_work_section_1_is_answered`, `test_t4_stale_claims.py`).
- [x] 3.5 (commit 5) `examples/heaving_ellipsoid/RESULTS.md`: delete the Bomphrey reference;
  reword the van Veen reference to the added-mass fractions used in "T2b re-validation"; reword
  the aspect-ratio row. `examples/heaving_ellipsoid/README.md`: delete both references and the
  `## References` heading they leave empty; reword the aspect-ratio row. `benchmarks/METHODS.md`:
  line 90 likewise; delete the Bomphrey reference at line 290.
  `docs/coordinate-convention.md:8-10`: the sentence of design D3; keep the title, the
  "Bomphrey … fig 1a" citation and "decompose_wing_force"; write no bare ω. Add the test that
  `inputs.3d.heaving_ellipsoid` keeps its comment. Tests that read them:
  `test_heaving_ellipsoid.py`, `test_methods_pin_consistent.py`, `test_kinematics_attribution.py`,
  `test_convention_frames_and_omega.py`, `test_coordinate_convention_sign.py`,
  `test_new_convention_deck_and_docs.py`, `test_t4_stale_claims.py`.
- [x] 3.6 (commit 6) `openspec/project.md` lines 5, 13 and 56 and `README.md:10` (design D3,
  "Project statements"). Leave `project.md:39` as it is. Tests: `test_kinematics_attribution.py`;
  `test_coordinate_convention_sign.py` (it sweeps the root `README.md`).

## 4. Tree guard, anchors and known-answer tests (commit 7)

- [x] 4.1 Stage `tests/test_grid_anchor_tree.py`, drafted in 0.2. Expected: green.
- [x] 4.2 Add `test_time_unit_relation_matches_the_matched_point` to `tests/test_flight_scale.py`
  (design D4). Sensitivity step: assert the equality with the mosquito's maximum chord as the
  length; see it fail (about 661 against 579); correct it. Keep f\* names more than 60 characters
  away from any number in hertz in the test's text.
- [x] 4.3 Run `tests/test_live_spec_claims.py` and `tests/test_settling_preregistration.py`.
  Expected: green.

## 5. Changelog (commit 8)

- [x] 5.1 `docs/CHANGELOG.md`, under `[Unreleased]`, each bullet ending
  "(`fix-mosquito-anchor-claims`, advances #201, #237, #79)":
  - **Changed**, `**BREAKING (internal):**` the rename, old and new names, values unchanged, no
    alias, not re-exported by the package; no corpus, deck or manifest changes;
  - **Fixed**: the grid is no longer described as *Aedes aegypti*-anchored or as bracketing
    Bomphrey's 39°; the f\*-to-Hz equivalents and the "pre-APEX" ranges are removed; the roadmap
    section "Verified source numbers" is renamed; the corrected files as a nested list;
  - **Added**: one bullet for the guard.
  `test_t4_stale_claims.py` reads this file.

## 6. Verify (before the first push of PR 2; all of it again after review fixes)

- [x] 6.1 Mutation-test the guard, one mutant at a time. Save the original bytes, mutate, run
  with `PYTHONDONTWRITEBYTECODE=1`, restore from the saved bytes in a `finally`; no other pytest
  in the tree meanwhile. List the mutants and results in the PR description.
  - Reintroduce a stale phrase into a scanned file, one per rule (seven), spread over a Markdown
    file, a Python comment, a shell comment and an ADDED or MODIFIED block of a spec delta;
    delete "total stroke" from the DECISION.md paragraph. Expected: the named rule fails in the
    tree or specification scan.
  - Put "Re ≈ 150" into the body of "Reference Kinematic Parameters" in the `arbitrary-geometry`
    delta. Expected: the Reynolds known-answer test fails.
  - Weaken the guard; expected: a named test in `test_grid_anchor_claims.py` fails for each:
    case-insensitivity dropped; species word boundary dropped; the identifier rule limited to
    the prefix followed by a letter; bare "total" accepted; the Celsius exclusion made
    case-insensitive; whole-file units; single-line units; table rows not split; indented table
    rows not split; list items not split; block-quote markers not stripped; a `#`-only line not
    treated as blank; the degree-character mapping removed; NFKC removed; each degree-unit
    alternative dropped; the 39 token boundary removed; the spread before the degree unit not
    accepted; the label accepted only with hyphens; the `±39` branch removed; the
    half-amplitude connector list widened to any three tokens; the half-amplitude tail refusing
    a sentence-ending full stop; that tail refusing ".0"; the enclosure rule's "Bomphrey" branch
    removed; that branch made case-sensitive; each anchor alternative dropped; the anchor
    phrases accepted only with a hyphen; the 609/825 boundaries removed; that branch made
    case-sensitive; the 717-with-f\* branch removed; the f\*-with-hertz rule removed; that rule
    applied per line; its window widened to 200 characters; the Reynolds helper accepting any
    digit; the allowlist
    matched by phrase only; the identifier excused by the allowlist; own-file exclusion by
    basename; `openspec/changes/` exclusion narrowed to `archive/`; the specification scan
    reading raw live files; the preamble dropped; only the first capability scanned; the
    coverage assertion removed; the file set emptied; a top-level directory added to the
    exclusions; `in_scope` applied after reading.
- [x] 6.2 Archive check, at the final head. In a throwaway detached worktree,
  `.claude/worktrees/archive-check-fix-mosquito-anchor-claims`: `uv sync --frozen --group viz`,
  `openspec archive fix-mosquito-anchor-claims --yes`, then run both guard files,
  `tests/test_live_spec_claims.py` and `openspec validate --strict --specs`. Expected: green.
  Remove it with `git worktree remove --force`. Repeat after commit 9.
- [x] 6.3 Every commit green. In one throwaway detached worktree, synced once, check out each
  commit of `origin/main..HEAD` in turn. Full suite at commit 1 and at the head. At commits 2–8:
  `tests/test_grid_anchor_claims.py`, `tests/test_live_spec_claims.py`,
  `tests/test_flight_scale_blocks.py`, `tests/test_force_surrogate_sweep.py`, and every test
  file that names a file the commit touches. For commits 4, 5 and 6,
  `git diff --stat <c>^ <c> -- '*.py' ':!tests/test_grid_anchor_claims.py'` is empty: their only
  Python change is the must-pass list and the (file, stale, required) table. For commit 8,
  `git diff --stat <c>^ <c> -- '*.py'` is empty.
- [x] 6.4 Lint as CI runs it:
  `uv run ruff check src/ tests/ scripts/ examples/prelim_sweep/ examples/prelim_sweep_fine_pilot/ examples/prelim_sweep_fine/ examples/settling_check/`;
  the same paths with `uv run ruff format --check`;
  `openspec validate fix-mosquito-anchor-claims --strict`.
- [x] 6.5 Untouched files: `git diff --exit-code origin/main...HEAD -- src/mosquito_cfd/force_surrogate/settling.py examples/settling_check/ examples/heaving_ellipsoid/inputs.3d.heaving_ellipsoid`;
  and `git diff --stat origin/main...HEAD` shows nothing under `examples/prelim_sweep/inputs/` or
  `examples/prelim_sweep_fine/inputs/`, no `sweep_manifest.json`, no run record, and nothing under
  `openspec/changes/archive/` or `openspec/changes/add-apex-benchmarking/`.
- [x] 6.6 Recount: `git grep -il aedes -- . ':!openspec/changes'` lists `docs/CHANGELOG.md`,
  `tests/test_grid_anchor_claims.py`, `openspec/specs/force-surrogate/spec.md` and
  `openspec/specs/mosquito-flight-scale/spec.md`. The last two clear at archive (6.2 shows it).

## 7. Record (commit 9, the last before the push)

- [x] 7.1 Reconcile the implementation with `proposal.md`, `design.md`, the deltas and this file;
  update them if anything deviated, with the reason. Tick the tasks.

## Implementation record (PR 2)

What differed from the plan above, and why:

- **Ten commits, not nine.** Mutation testing (6.1) left one mutant alive, "frequency rule
  applied per line": the only two-line test string also held Bomphrey's frequency, which
  another branch catches. A test string with a different value was added, and an allowlist
  case in which the entry is itself the old prefix. They are their own commit, after the
  changelog; all 68 mutants are then killed.
- **Step 0.2 saw 43 hits in 15 files, not 59 in 18.** It ran after commit 1, which had already
  removed the identifier hits in `flight_scale.py`, `test_flight_scale.py` and
  `test_flight_scale_blocks.py`. The 15 files are the other 15 of the 18.
- **Patterns.** `39.0`, the spread before the degree sign, the space in the anchor phrases and
  the 717-with-f\* branch are as design D4 gives them. A scan unit has its leading and trailing
  newlines removed, so a unit at the end of a file equals the same unit elsewhere.
- **The coverage check reports a section's heading line as well as its text**, since neither is
  in a requirement block or before the first one.
- **`README.md` has its own positive anchors** in the tree file (the species and
  "quasi-steady"), beside `openspec/project.md`'s.
- **6.2** ran at `85f67dc`, before this record commit, which changes only this file.
- **6.3** ran the listed test files, `ruff check` and `ruff format --check` at each of the nine
  commits, and the full suite at commit 1 (4330 passed) and at commit 8 (4502 passed).

## PR review of #242 and its fixes

`/review-pr` (five reviewers) posted a REQUEST_CHANGES verdict as a comment: one blocking
sentence and eleven important findings, none in the rename or the values. Each fix is its own
commit:

| Finding | Commit | Change |
|---|---|---|
| B1: "No frequency was an input to the grid" was unsupported | `205a550` | narrowed to what the decks show |
| D1: Fig. 1c and 1d both said to show one individual's 44° | `f452814` | what each panel shows; the delta bullet likewise |
| D2: amplitudes not labelled as half-amplitudes | `85ac18d` | comments and docstrings |
| G1: the rule tests and the scans used separate loops | `c00b061` | one loop; every must-fire sentence through `scan()` |
| G9: an environment-dependent test | `f5c2fd7` | `GIT_CEILING_DIRECTORIES`, hook variables cleared |
| G6: cubic backtracking in the half-amplitude rule | `6b85216` | equivalent linear pattern and a timing test |
| G4: anchor phrases wrapped over a line break | `97629a8` | **pattern amended** (D4): any whitespace or a hyphen; "reanchor" |
| G5: `frequency_fstar` and `VALIDATED_F_STAR` invisible | `06c13ea` | **pattern amended** (D4): f\* names after an underscore |
| G7: hertz tokens matched random base64 | `8f22f95` | **pattern amended** (D4): number not after a letter; Hz standing alone |
| G3: rule alternatives without a test | `5920c7b` | one string each |
| G2: required statements of the home deletable | `4a24a61` | an anchor per statement; the section ends at `##` or `###` |
| G8: the scan set and the spec scan not pinned | `ed7091f` | literal copy of the exclusions; at least 15 capabilities |
| suggestions: allowlist joining words; a directory entry raising | `b8a964e` | replace with a space; report as a violation |
| suggestions: wording | `3bcfcfd` | six documents |
| suggestion: the 660.67 known answer | `5f17b7e` | pinned |

### Why the D4 patterns changed

The approved patterns missed text a person would plausibly write (G4, G5) and fired on data the
repository will hold (G7). None of the three changes fires on a tracked file. G6 replaces the
half-amplitude pattern with an equivalent one; design D4's pattern block shows it.

### Mutation testing of the fixes

Twenty-seven new mutants (rule alternatives, the amended patterns, the scan path, the
exclusions, the two robustness fixes) and eight document deletions. All were killed except
"the optional plus-minus after a half-amplitude name dropped", which is equivalent: the rule's
first branch already catches a plus-minus before 39. The re-review below found further
survivors this set did not include.

### Re-review of the fix commits

Three reviewers re-reviewed the fix commits one by one, by reproduction. The document fixes,
G1, G6, G9, the robustness fixes and the record were found correct. Their findings, each fixed
in its own commit:

| Finding | Commit | Change |
|---|---|---|
| G4: "re-" wrapped at a line end still slipped through; "re-?" fired inside words | `bd71c8f` | the verb needs a word start; a line break may follow its hyphen |
| G5: `t_f_start` and similar names near a value in hertz fired | `fbe57cf` | the f\* names may not be followed by a letter |
| G7: `FREQ_825_HZ` stopped firing | `45dc092` | the number's lookbehind excludes letters, digits and the dot, not the underscore |
| design.md's 43° reading; METHODS link text; `scan()` docstring | `d895fd8` | wording |
| G3: windows pinned only to ranges; "was"; the dot after the number | `fe5281c` | strings at each window's limit and one beyond |
| G2: six required statements still deletable; the constants check read the whole file | `541fe97` | anchors for six; the comment block directly above the constants |
| G8: a skip inside `scan()` or `scan_specs()` passed | `27f5b3e` | both record what they scanned; the tree tests compare it (catches skipped paths, not blanked text) |

A second re-review of these seven commits found the three pattern commits correct and listed
further survivors, each fixed in its own commit:

| Finding | Commit | Change |
|---|---|---|
| an indented continuation after "re-", the rules' letter case, an f\* name before an underscore untested; the delta's f\* wording | `12c0383` | three must-fire and one must-pass string; the delta states both boundaries |
| four more required statements of the home deletable | `fdaca3d` | an anchor each |
| blanking a file's text or one capability's effective text inside the scans passed | `5bcf279` | a stale phrase planted at every in-scope path and in every capability must be reported |

The twelve survivors that re-review listed were reproduced and are now killed.

A third re-review, of those three commits, found `fdaca3d` correct and the other two partial.
Each finding was fixed in its own commit:

| Finding | Commit | Change |
|---|---|---|
| dropping the letter case from five patterns, or from single alternatives, passed | `2b08894` | an upper- or mixed-case must-fire string for each; must-pass strings for an upper-case label and f\*-name look-alike |
| a bounded whitespace run after "re-" passed | `86b35c8` | a tab and an eight-space continuation |
| a scan that read only the start of a file, or only the first requirements, a prefix or no scenarios of a spec, passed; the spec plant test counted a coverage complaint as a report | `e1a73f7` | the phrase is appended to a copy of every real file and to a last scenario in every real live spec; exactly one report each |
| the delta's rule prose did not match the patterns' boundaries or letter case | `3d81a75` | the prose states each; `do_reanchor()` and `825x Hz` fire, `x_f*` and `2fstar` do not |
| the table labels "Stroke half-amplitude φ₀" and "Pitch half-amplitude α₀" deletable | `fde73bd` | an anchor each |

27 of this round's 28 mutants fail. The 28th, blanking text that holds a carriage return, is
equivalent: `Path.read_text` translates every line ending, so the text never holds one. The
plus-minus mutant remains the other known equivalent. Accepted, and stated in D4: a constant name such as `FREQUENCY_FSTAR` within
60 characters of an unrelated value in hertz fires; the anchor phrases fire on "not
biologically anchored"; a phrase wrapped inside a comment block (`# ` on the next line) is not
caught.

### Suggestions not taken in this PR

- Reporting text around the match instead of a unit's first 200 characters, the deck test's
  handling of non-0/1 flags and repeated keys, `reynolds_values` misses (lower-case
  "reynolds", abbreviations), and splitting units at Markdown headings and in comment blocks:
  each is a guard change beyond what review found wrong, kept for a follow-up.
- `kinematics_stroke_amp = 39.0` firing: a new rule, a design amendment; in the follow-up draft
  (9.1) with the other items outside this PR (a stale `RESULTS.md` line citation in the roadmap,
  "~2.4 min each", the APEX sentence in `README.md`, a local path in the heaving README).
- Pinning the Sweep design section's level values, the ν\*/Re provenance sentence and the
  φ₀ ≈ 19.5° conversion against the constants: not statements the delta requires; in the
  follow-up draft (9.1).

## 8. Archive (its own pull request, after PR 2 merges)

- [x] 8.1 Remove the implementation worktree first (`git worktree remove`; the PR 1 worktree
  went in P.7), then `/cleanup-merged`: archive the change, confirm both guard files and the
  spec tests are green on the result, and compare trees before deleting the merged branch with
  `git branch -D`. (2026-12-04: the branch head `941a21d` and the squash commit `9005f62` have
  the same tree.)

## 9. Follow-ups (drafted for the maintainer's approval, not filed)

- [ ] 9.1 Draft an issue for the claims left in place, with files and lines:
  - `openspec/changes/add-apex-benchmarking`: 39° used as a half-amplitude, which doubles the
    tip speed and with it the steps per wingbeat and the CFL-based GPU-hour estimates; its
    "viscous limit" comparison; a 3.0 mm wing length attributed to Bomphrey, whose text prints
    none; *Aedes aegypti*;
  - `examples/heaving_ellipsoid/inputs.3d.heaving_ellipsoid`: line 10, "matching mosquito wing
    AR=3", and line 5, "for APEX proposal benchmarking" (hash-pinned);
  - `examples/flapping_wing/inputs.3d.production`: "Physically realistic"; "Re = 100
    (tip-velocity based)", which uses the mid-span peak speed and is 115 by that arithmetic; a
    header whose reference scales imply a viscosity that is not air's;
  - "van Veen / Bomphrey" as the name of the axis convention, where Bomphrey supplies only the
    angle names: `examples/flapping_wing/RESULTS.md:14`, `figures/README.md:7`, three deck
    headers, `geometry/cli.py:59`, `geometry/parametric_planform.py:44`, the convention page's
    title (several are pinned by tests or hashes);
  - Reynolds numbers quoted without a definition, such as "Re≈100 at the 70° point" in the
    roadmap and `constants.py`;
  - the dimensional values in two `arbitrary-geometry` scenarios (a hinge in metres, a time step
    in seconds);
  - "for the APEX proposal" lines, and `.claude/commands/review-pr.md:239`.
- [x] 9.2 With PR 2's push: draft comments for #201, #237 and #79 saying what this change covers
  and what stays open (#79's real wing outline). (Approved and posted 2026-12-04.)
- [ ] 9.3 Draft the scope of the second change for the maintainer to confirm before its own
  `/new-feature`.
