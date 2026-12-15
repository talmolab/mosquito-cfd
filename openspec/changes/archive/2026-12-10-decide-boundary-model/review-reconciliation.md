# Review reconciliation: decide-boundary-model

## Round 1 (2026-12-04)

**Verdict: BLOCKED.** Reviewers: 1 sonnet, 2 opus, 3 skipped (no CI, Docker, dependency or
packaging change), 4 sonnet, 5 sonnet, 6 opus.

Each finding below is quoted, followed by the fix and where the fix now appears.

### Blocking

**B1 (math 3).**
> "ε = D_R2 is not a bound on |R − ∞| … |R − ∞| = D_R2/(1 − r^−p): 3.0·ε for p = 1 … Use
> ε* = ε·r^p/(r^p − 1) with a conservative p = 1 (≈ 3ε), or add a third reference size."

Fix:
- `ε* = EPS_INFLATION · ε + D_noise`, with `EPS_INFLATION = r/(r − 1) = 3.0` (p = 1, r = 1.5).
- R2 is resized so that every face ratio is ≥ 1.5. y-hi was 1.27 and is now 1.53.
- The new constant `R_MARGIN_RATIO = 1.5` has its own scenario.

Where: design.md D4 "Error of R"; D1 R2 row and margins; spec "Error of the reference and
verdicts", "Pre-registered constants", scenario "R2 margins".

**B2 (math 4, TDD 3).**
> "`body_frame_overall_match` masks `time >= window_t0` with no upper bound … On a 4-beat run, `S_X`
> would therefore take peaks over beats 1–4."

Fix: beat 1 (t < 1/f\*) is cut to a temporary CSV before the unchanged functions run.

Where: design.md D3 "van Veen shift"; spec scenario "The van Veen shift uses beat 1 only"; task
3.1, mutation in 3.5.

**B3 (TDD 2).**
> "`compute_force_coefficients(fx, fy, fz, f_ref)` covers forces only … The real recipe is the
> private `dataset._extract_config` … Missing known-answer test: take the raw `Fx..Mz` of
> s55_f115_p30 … assert … equal the parquet columns bit-exactly."

Fix: coefficients come through `dataset._extract_config` with a one-row manifest. A parity oracle
against `dataset.parquet` is added.

Where: design.md D3 "Coefficients"; spec scenario "Coefficient parity with the corpus"; task 3.1.

**B4 (TDD 1, math 7).**
> "`run_metadata_t2a.json` records the **deck** hash … It does not record the CSV's hash. It names
> the CSV only by path (`outputs.committed_forces`)."

Fix: the C2 reference is resolved by `outputs.committed_forces`, its sha256 is pinned in the
manifest, and the reference is de-duplicated.

Where: design.md D6 C2; spec "Pilot controls and fallback" and scenario "C2 reference is pinned and
de-duplicated"; task 2.7.

**B5 (math 5, 6).**
> "D3 omits `settling.drop_clamped_rows` … `max_step = round(stop_time/5e-4)` assumes dt is never
> below the ceiling."

Fix:
- `drop_clamped_rows` is applied.
- `max_step = ceil(round(STEP_HEADROOM · stop_time / 5e-4, 9))` with `STEP_HEADROOM = 1.1`, so
  `stop_time` ends the run. A floating-point overshoot found while fixing this
  (`1.1 · 8000 = 8800.000000000002`) is handled by rounding first.
- `dt_min` below 5e-4 is reported and flagged.

Where: design.md D2 "Run settings", D3, D4 "Reported but not gated"; spec "Pilot decks …" (7,653 and
8,800 steps) and scenario "The clamped final row and an incomplete run".

**B6 (math 8).**
> "'Round-off only, many orders below τ' (D9) is unverified … Add a noise-floor control: the same
> box with a different `max_grid_size`."

Fix: control C3 is CUR_WALL × s55 with `max_grid_size = 16`. Its `D_noise` enters ε\*, and the
report flags it when it exceeds 0.1τ.

Where: design.md D2 "C3 control deck", D6 C3, D4; spec "Pilot controls and fallback", deck key
exception.

**B7 (math 9).**
> "By mass conservation, the entrainment inflow must enter through p = 0 'outflow' faces, so
> backflow is certain … A 400-step probe … cannot reveal backflow instability that arrives with the
> wake … Prefer a fallback with z-hi and z-lo open and slip lateral faces."

Fix:
- R and R2 now run in full before the factor boxes.
- R′ is redefined: the far x and y faces become slip walls and both z faces stay outflow.
- `fallback_box` is specified and tested.

Where: design.md D7 "Backflow …" and "Fallback R′"; spec scenario "Fallback box"; tasks 2.5 and 7.3.

**B8 (docs DRY).**
> "This contradicts the existing requirement 'Single canonical source per layer, cross-referenced
> (DRY)' … The delta's 'Every document that describes the corpus BCs SHALL state …' requires the
> opposite … Proposed shape: one canonical 'Boundary model' section in
> `docs/coordinate-convention.md` … Corpus READMEs and RESULTS get one line each."

Fix: one canonical section, with links from `RESULTS.md`, both READMEs, the roadmap and
`project.md`. The test checks the canonical strings plus the links.

Where: spec requirement "One canonical description of the flapping-wing boundaries" and its
scenario; coordinate-convention delta, paragraph "How the y-periodic boundary is described"; tasks
6.2 and 6.3.

**B9 (git 2).**
> "Any later edit to either file invalidates every record … Gate only the files that define the
> decision … Move report, figure and record plumbing to a separate module … Reused functions in
> `settling.py` are NOT gated."

Fix:
- `boundary_pilot_report.py` is not gated.
- `dependency_sha256` covers the five reused modules.
- `deviations.json` (file, old and new sha256, reason, PR) is required for any change.
- Runs launch from a clean checkout of main at PR 1a's merge commit.

Where: design.md D8; spec "Pilot run records, pins and provenance" and scenario "Refusals"; tasks
4.2 (`launch` refuses a non-main checkout) and 7.1.

**B10 (spec 1, docs 1c).**
> "The existing `tests/test_new_convention_deck_and_docs.py` has `test_deck_infinite_span_periodic`
> … Neither proposal.md Impact … nor tasks.md mentions it."

Fix: the test is renamed and listed in Impact.

Where: proposal.md Impact "Code, changed"; task 6.4.

### Important

**I1 (spec 2, docs 3, TDD).**
> "The new 'no infinite-span' scenario may fail on its own CHANGELOG entry … will match its own spec
> after archive … Add `infinite[\s\-–_]*span`."

Fix:
- The scan list now excludes `docs/CHANGELOG.md` and the guard test, and includes `tests/`.
- The spec text no longer contains the term.
- The regex is widened.
- The three decks are exempt by name, and a positive control checks they are exempt.

Where: the coordinate-convention delta scenario "The retired term is absent …".

**I2 (docs 1a).**
> "'infinite-span' survives in three committed decks the proposal never mentions"

Fix: the convergence decks are named as left unedited, with the reason.

Where: proposal.md "Left unedited, by design"; the coordinate-convention delta.

**I3 (math 1).**
> "'CF_y has a small peak' is contradicted … The smallest-peak coefficient is actually CF_my"

Fix: the paragraph is rewritten; absolute RMS is reported for every coefficient.

Where: design.md D3 "Rationale for the thresholds".

**I4 (math 2).**
> "'Normal 13%' is the wrong source … −11.7% coarse→medium and −14.5% coarse→fine"

Fix: these figures are now cited.

Where: design.md D3.

**I5 (math 10).**
> "Y_HALF's difference from R is real physics … Recommend recording Y_HALF's difference as an
> interaction measurement, not as a model error."

Fix: it is reported as an interaction measurement as well as a verdict. The rule itself is the
user's and is unchanged.

Where: proposal.md "Decision rule"; design.md D1 "Y_HALF mirror"; spec report and DECISION
requirements. **Flagged to the user.**

**I6 (math 11).**
> "τ_moment = 5% vs τ_force = 2% has no stated rationale … Justify it or equalise."

Fix: kept as the user chose, and the report gives the moment and force verdicts side by side.

Where: design.md D3. **Flagged to the user.**

**I7 (math 12, TDD).**
> "If every axis picks far, production = R, and the rule orders a pointless 'confirm R against R' …
> Treat any already-run box as confirmed by its own verdict."

Fix: an already-run box confirms itself, and all 18 combinations are tested.

Where: design.md D5; spec scenario "All 18 production boxes".

**I8 (math, #204 radius).**
> "#204's admissibility adds `particle_inputs.radius` 1.5 to the reach … This pilot's gate ignores
> the radius. Reconcile."

Fix: the gate also checks the particle sphere (centre ± radius). Every box passes, with Y_HALF at 4
cells.

Where: design.md D2 "Gate" item 3; spec "Boundary-proximity gate"; task 2.2 (a sphere-only refusal
test).

**I9 (TDD, CI).**
> "Deck line endings … gate margins … can differ in the last bit … numpy's SIMD pairwise sums can
> differ."

Fix:
- decks are written with LF, and `.gitattributes` gets `eol=lf`;
- margins are rounded to 1e-6;
- the report is compared as parsed JSON at 1e-12;
- the one-byte test mutates a temporary copy;
- tests inject `runner=`.

Where: spec scenarios "Regeneration is byte-identical and LF" and "Report regenerates"; tasks
preamble and 2.3.

**I10 (TDD).**
> "'Periodic faces are not gated' does not discriminate … Add a synthetic periodic box y ∈
> [0, 3.625]."

Fix: the scenario is rewritten as suggested.

**I11 (TDD).**
> "Probes are unspecified."

Fix: a probe runs the full deck with the `max_step=400` override, and probe records are accepted
but kept out of the table.

Where: design.md D2 "Probes"; spec scenario "A probe record".

**I12 (TDD, posing).**
> "The φ = 0, α = 0 control does not check the rotation sense or the pivot. Add a hand-computed
> pose."

Fix: hand-computed poses at ±φ₀ and at α₀, plus the val z extent of 4 ± 0.335.

Where: spec scenario "Posing matches hand-computed poses".

**I13 (spec 3–5).** Missing scenarios (`PRODUCTION_UNCONFIRMED`, the stops, `PHASE_START`, a zero
peak, dirty provenance, the IAMReX label, C1 over a prefix), assertions that could not be tested,
and requirements that should be split.

Fix:
- each missing case now has a scenario;
- constants are split into their own requirement, and the docs requirements are split between
  PR 1b and PR 2;
- the tolerance is written into the spec;
- the "known offset" scenario is split, with beat-1 exclusion in its own scenario;
- what happens to the spec after archive is stated in design.md D8.

**I14 (git 3).**
> "PR 1 is too big … PR 0 proposal only, PR 1a tooling, PR 1b docs … `docs/CHANGELOG.md` is the
> worst conflict magnet."

Fix: four pull requests (0, 1a, 1b, 2). The changelog goes in the last commit, after #242 and #243.

Where: proposal.md "Pull requests"; tasks.md.

**I15 (git 1).**
> "the constants-agree test … must read the live spec if the requirement is there, else the delta"

Fix: done.

Where: spec "Pre-registered constants"; task 1.1.

**I16 (docs 4, spec 7).** The Why section was too long, and the thresholds, rule and cost were
copied into proposal.md.

Fix: proposal.md is cut to a summary that points to the design.

### Suggestions not taken

- **"Add a third reference size"** (math 3). EPS_INFLATION with p = 1 is the conservative
  alternative the reviewer gave. A third size would cost another R2-sized pair of runs and push the
  box past the A5000's memory.
- **"Equalise the moment threshold"** (math 11). This is the user's call; see I6.

Leftover from the review: the math reviewer's `uv run` created a gitignored `.venv` in the
worktree. It is harmless and does not change git state.

## Round 2 (2026-12-04)

**Verdict: BLOCKED.** It found new blocking items, all of them small. Reviewers: 1 sonnet, 2 opus,
3 skipped (no CI, Docker, dependency or packaging change), 4 sonnet, 5 sonnet, 6 opus. All
round-1 fixes were verified, except those whose follow-ups are listed below.

### Blocking

**R2-B1 (spec, docs, TDD).**
> "The guard fails PR 1b's CI. The scan covers `openspec/specs/**`, but the live
> `openspec/specs/coordinate-convention/spec.md` … contains the term until PR 2 is archived."

Fix: the guard scans the effective spec (live plus active deltas, `tests/_spec_claims.effective_text`)
in place of `openspec/specs/**`. This follows the docs reviewer's option 1.

Where: the coordinate-convention delta, scenario "The retired term is absent from live docs,
effective specs and tests".

**R2-B2 (TDD).**
> "Records make the launch checkout dirty … `settling._dirty_lines` exempts only
> `examples/settling_check/records/`."

Fix: records are written outside the checkout and copied into PR 2. `launch` refuses a records
directory inside the repository.

Where: design D8; spec "Pilot launch, records, pins and provenance" and scenario "Launch
refusals"; tasks 7.1 and 8.1.

**R2-B3 (TDD, spec, git).**
> "'Pinned files are untouched' … is not CI-feasible. It needs 'the diff against its base', which
> CI's shallow checkout lacks … Replace it with a hash check."

Fix: `pilot_manifest.json` `protected_files` holds sha256 values, and `inputs.3d.validation` is
cross-checked against `run_metadata_t2a.json` `inputs.hash`.

Where: spec, the "One canonical description" requirement and scenario "Pinned files are
untouched".

**R2-B4 (math B-new-1).**
> "`REFERENCE_NOT_FAR_FIELD` then ends the pilot with no decision … Drop adequacy as a stop.
> Verdicts already carry ε*, and inconclusive already counts as matters."

Fix: option (b). Adequacy is reported and does not stop the pilot. DECISION.md says when the
decision defaulted toward R.

Where: design D4; spec "Error of the reference and verdicts" and the decision rule (the stop is
removed); scenario "Non-finite values and reported adequacy". **Flagged to the user.**

**R2-B5 (math B-new-2).**
> "Adequacy in step 5 needs D_noise first."

Fix: C3 runs with R and R2 (D7 step 5). C3 now runs for both kinematics, so `S_noise` is defined
(math round 2, item 4).

**R2-B6 (git 2a).**
> "The `launch` main-check is undefined."

Fix: `launch` fetches `origin main` (a failure refuses), requires a clean tree and HEAD as an
ancestor of `origin/main`, and pins the first `start_commit`.

Where: spec scenario "Launch refusals".

**R2-B7 (git 2c).**
> "Hash the functions that matter, not the files."

Fix: `dependency_sha256` hashes the `inspect.getsource` text of the reused functions plus the
module constants they read. An unrelated edit is accepted, and a test covers that case.

Where: design D8; spec "Refusals".

### Important

**R2-I1 (math I-new-1).**
> "The spec doesn't say whether peak_R in beat 1 is taken before or after the PHASE_START drop."

Fix: the peak is taken after the drop. The scenario puts the spike on R's side.

Where: spec scenario "Beat-1 start-up rows are excluded before the peak".

**R2-I2 (math 6).**
> "The check is harmless but meaningless."

Fix: the particle-sphere gate is removed. D0 explains why. The same issue in #204 goes into the
#204 comment (task 8.4).

**R2-I3 (math 2).**
> "y ∈ [−7, 13] (160 cells, ratio 1.67) would keep every grid at 32."

Fix: done. R2 is now 192 × 160 × 192 = 5,898,240 cells. Memory is cited to
`docs/force_surrogate/fine-grid-pilot-report.md:76`, and the cost is now 15–34 GPU-hours.

**R2-I4 (math, moment threshold).**
> "the stated reason points the other way."

Fix: the inverted rationale is removed. D3 says there is no physics reason for the looser moment
threshold and leaves it open. **Flagged to the user.**

**R2-I5 (math).**
> "Calling p = 1 'conservative' is a judgement, not a bound."

Fix: it is now "assumed", with p < 1 stated as the gap. The val wake estimate is corrected to
6.0–6.9.

**R2-I6 (math 5).** The fallback gaps.

Fix: z-hi still carries the inflow, and the design says so. Production extents and matching under
the fallback are defined, and the "Fallback box" scenario covers all nine boxes.

**R2-I7 (spec, docs, TDD).** Other test and spec gaps.

Fix:
- the module docstring is added to task 6.4;
- a C1-prefix scenario is added;
- the C2 call arguments are stated;
- the constants parser reads the table and checks a positive count;
- the periodic-gate wording now says 1.2 cells;
- exact dyadic boundary scenarios kill the `<` / `<=` mutants, for the verdict and the gate;
- signed margins replace the separate domain-exit check;
- the `_split_beats` raise path and NaN are covered;
- the parity oracle runs through the pilot's config builder;
- error budget, flags, C3-deck, fallback-deck and deviation-refusal scenarios are added;
- the report fixture uses an absolute floor and checks keys and schema;
- `git check-attr` text checks for the binary rule;
- the renormalize check.

**R2-I8 (docs).** DRY follow-ups.

Fix:
- `## Simulation deck mapping` is renamed to `## Boundary model`, with anchor `#boundary-model`;
- the test is scoped to that section;
- the `RESULTS.md` BC table becomes a sentence and a link;
- the issue state is phrased so it does not go stale;
- the grid-convergence spec is exempt as deck identity;
- the box table moves into the spec, so it has no dangling design references after archive;
- the proposal points to the spec for the thresholds;
- the coordinate-convention delta is cut to a pointer and the retired-term rule.

**R2-I9 (git 3, 4).** Sequencing and commit messages.

Fix:
- the branch is rebased on `21c8aa6`;
- PR 1b is independent of 1a and must merge before PR 2;
- commit-message rules are added to the tasks preamble;
- each test is committed with its implementation.

### Not taken

**Splitting PR 1a into two** (git, smaller point). Groups 1–4 share the gated module. Splitting it
would freeze the gated file across two merges, which adds deviation risk. PR 1a keeps one commit
per group for review.

## Round 3 (2026-12-04)

**Verdict: BLOCKED** on four small items; every round-2 item was verified. Reviewers: 1 sonnet,
2 opus, 3 skipped, 4 sonnet, 5 sonnet, 6 opus.

### Blocking

**R3-B1 (TDD N1).**
> "`effective_text` … reads `specs_dir/<cap>/spec.md` unconditionally. For the ADDED capability
> `flapping-wing-boundary-model` it raises FileNotFoundError."

Fix: `tests/_spec_claims.effective_spec` treats an added capability as an empty live spec.

Where: task 1.0; new scenario "Effective spec of an added capability"; proposal Impact.

**R3-B2 (TDD N2).**
> "#204's local branch … edits `examples/settling_check/DECISION.md`, which falls under
> `protected_files`."

Fix: `protected_files` is narrowed to the three deck patterns (settling_check has its own guards).
The scenario has moved to the PR 1a requirement and checks a positive count for each pattern. The
#204 sequencing note is in the tasks.

**R3-B3 (spec, math).**
> "a synthetic y-lo face at y = 0.3 posed with `val` cannot give a negative margin."

Fix: the face is at y = 0.4, which gives about −0.47 cells.

**R3-B4 (spec, math).**
> "8 of the 18 equal a box that is already run … The scenario should list all 8."

Fix: all eight are listed; the confirmation run applies to the other ten.

### Important

**R3-I1 (math).**
> "Dead end … `PRODUCTION_UNCONFIRMED` … Proposed rule: on a failed or declined confirmation, choose
> the cheapest already-run box that … is 'doesn't matter' … at least as conservative on every axis …
> If no box passes, choose R."

Fix: adopted as `fallback_to_confirmed`, and `PRODUCTION_UNCONFIRMED` is removed.

Where: spec decision rule and scenario "Confirmation fails or is declined"; design D5. **Flagged to
the user.**

**R3-I2 (math, spec).** No verdict was defined for CUR_WALL, CUR_OUT or the confirmation boxes, and
the existing-data statements pooled the kinematics.

Fix:
- verdicts now cover those boxes;
- the corpus statement uses s55 and the T2a statement uses val;
- each reports its three-way verdict with the interval;
- "matters" is never written for an inconclusive verdict.

**R3-I3 (math).**
> "'defaulted toward R because of the reference error' is not defined."

Fix: it is defined as a test (an inconclusive verdict that passes with ε\* = D_noise), with a
scenario row.

**R3-I4 (TDD, git).** The pinned-function list was incomplete, and raw-source hashing was fragile.

Fix:
- `PINNED_FUNCTIONS` and `PINNED_CONSTANTS` are explicit tuples;
- the hashes use `ast.dump`;
- the "Pin closure" test checks the list is complete;
- a comment-only edit is accepted;
- PR 2's tests compare recorded pins, not pins recomputed on a newer main.

**R3-I5 (TDD).** Some mutants could not be killed.

Fix: added cases for:
- the ε\*_vv budget;
- the q → τ mapping (`S` = 0.07 for each q);
- `PHASE_START` dropped in every beat;
- the negative flag cases;
- the first `start_commit` refusal;
- C1 made well-defined (largest |Fz|, with 3 against 1.4 units);
- matching under the fallback.

**R3-I6 (docs).** Link placement, and the roadmap restating the BCs.

Fix:
- the placement of each link is specified;
- the roadmap's T2a row is exempt from "no restating";
- `project.md` gets a one-line `## Flapping-wing boundary model` section, which PR 2 updates;
- the proposal no longer says "every number in design";
- R is defined in the proposal;
- review-history wording is removed from the design.

**R3-I7 (git).**

Fix:
- group 2 is one commit;
- PR 1b no longer waits on #242 and #243 (it rebases), and PR 2 may stack on it;
- the renormalize step is scoped to `examples/boundary_pilot`, checked with `git ls-files --eol`;
- PR 0 runs `openspec validate`;
- PR 2 gets a changelog step.

**R3-I8 (math).**

Fix:
- memory is 5.5 GiB;
- the upper cost bound is stated as including per-step overhead;
- the confirmation cost is given;
- the mirror root spacing is 0.68–1.05;
- under the fallback, `isolated` is named as walls at 4.5 chords;
- non-monotone convergence is added to the risks.

**R3-I9 (TDD).** The guard's file walk is now `git ls-files -z`, skipping NUL files and decoding the
rest as strict UTF-8. The effective text is read for capabilities that have a live directory.

## Round 4 (2026-12-04): verification

**Verdict: NEEDS REVISION.** All five reviewers returned this, with no blocking items. Every
round-3 item was verified. The minor items below are fixed, and the review loop stops here (the
new-feature rule: repeat until APPROVED or NEEDS REVISION).

- **Spec: verdict granularity.** Verdicts are per (box, kinematics). The decision table uses a
  pooled verdict (matters if either kinematics' verdict is matters; doesn't matter only if both
  are). Data statements use the single-kinematics verdict.
- **Math: fallback tie-break.** Ties go to the fewest cells, then to box-table order. A matched box
  whose own pooled verdict is not "doesn't matter" also falls back. Both have scenario rows (Z_WALL
  wins the 786,432-cell tie; CUR_WALL inconclusive falls back).
- **Math: "more conservative".** This is now worded as "later in that axis's row order", and
  "defaulted" as "toward a later option".
- **Math: numbers.**
  - The 0.68 root spacing is at stroke reversal.
  - A confirmation run costs about 0.9 h (s55) or 1.0 h (val), about 1.9 h per box.
  - "0 or 2 confirmation runs" (one box).
- **TDD: CI feasibility.**
  - `ast.dump` changes between Python minor versions, so records store `python_minor` and the
    report refuses a mismatch.
  - Classes are pinned (`PINNED_CLASSES`), and constants are keyed by module and written as
    canonical JSON.
  - An injectable source provider means tests never edit repository files.
  - The current-code check runs in the `report` CLI only; CI compares recorded pins.
  - The fallback-matching scenario has concrete values.
  - `FileNotFoundError` is named.
  - The guard also scans capabilities that an active change adds.
  - If a C3 run is inadmissible, the user is asked about a rerun; otherwise its noise term is +inf.
- **Git:**
  - The PR 1b / PR 2 ordering is reconciled (PR 1b merges first, or PR 2 stacks on it and is
    retargeted).
  - The changelog rebase is noted.
  - "Pulled only when launch refuses, fast-forward only".
  - Recorded `gated_sha256` is used in PR 2's tests.
  - Mutation runs are local only.
- **Docs:**
  - The stale PR table row is fixed.
  - The roadmap is added to "Docs (now)".
  - CUR_WALL, CUR_OUT, R2, C3 and gh-04 are defined in the proposal.
  - s55 and val are defined at the top of the design.
  - The 6.3 link note has moved.

## User decisions on the open items (2026-12-04)

1. The moment threshold is 2%, the same as the force threshold.
2. When the reference is inadequate, this is reported; it does not stop the pilot.
3. The fallback_to_confirmed rule is accepted.
4. The y options are checked in the order periodic → half-model → isolated.
5. A third reference box R3 measures the inflation factor:
   - both motions, on the cluster A40s;
   - a C4 hardware check, with K = 3 as the fallback when R3 can't be used;
   - a trend that is not shrinking takes `K_MAX`, which removes the jump at ρ = 1 (user, after round 5).
6. The cluster runner gets an optional `--solver-args`, in PR 1a.

## Round 5 (2026-12-04): focused review of R3 and the decisions

**Verdict: NEEDS REVISION** from all four reviewers (math, TDD, spec/docs, cluster/git). The fixes
are applied below, and the review loop is complete.

### Math

**R3's z extent.**
> "296 breaks the design's own multigrid criterion"

Fix: z runs over [−20, 20], 320 cells. That gives 23.6M cells, about 22 GiB and about 25 A40-hours.

**Pooling.**
> "ρ from one ratio per (k, b, c) is noisy"

Fix: ρ is pooled per (k, c) over beats 2–4.

**The noise gate.**
> "The noise gate is effectively vacuous, so K has no floor"

Fix: the gate is `max(2·D_noise, NOISE_GATE_FRACTION·τ)`, and K is floored at `K_MIN` = 1.42.

**The jump at ρ = 1.**
> "K is discontinuous at ρ = 1"

Fix: `K_MAX` = 6 is applied both for slow decay and for a trend that is not shrinking (user
decision). The order in which reasons are recorded is fixed.

**Bias.**
> "K may be up to about 15% low at p = 1"

Fix: this is now stated in design D4 and in the spec.

**C4's tolerance.**
> "C4 uses the C1 tolerance … could fail C4 and throw R3 away over a difference 10⁴× below τ"

Fix: C4 passes when D ≤ `max(D_noise, 0.01·τ)`. The bit-level comparison is reported only.

**Moments.** The report splits defaults caused by moments from those caused by forces.

### TDD

The reason order now covers `non_finite` (including `d2 = 0`, without raising).

Scenarios added or changed:
- measured K, with every reason and the bound;
- "The R3 distance uses R's peak";
- "Measured K for the van Veen terms";
- the C4 call made explicit;
- the arena asserted per deck, with the manifest's `host_class`;
- a hardware refusal;
- "A cluster-run record";
- the `c4_probe` kind;
- the Flags scenario using injected thresholds;
- the margins scenario renamed "Reference margins".

### Spec and docs

- The deck count is now 20 + 2.
- D6 has a C4 row.
- The adequacy sentence is qualified for K = 3.
- The report and DECISION contents now include d2, ρ, K with its reason, and C4.
- D9 has a hardware risk.
- Task 3.4 now implements K.
- The proposal's pilot bullet is split into sub-bullets.

### Cluster

**The runner.**
> "argv is only `mpirun … <binary> <deck>` … no pass-through of solver overrides"

Fix (user decision): `--solver-args` is added, with a force-surrogate ADDED requirement and three
scenarios, in task 4.2a.

**Task 7.1a** is rewritten with:
- the launch checkout;
- the NFS copy and sha256 check;
- one workflow per run;
- the quota and preemption go-ahead;
- `monitor_workflow.sh get`;
- the mid-run check;
- `record` from the copied files.

**Preemption** restarts and retry counts are recorded.

## PR #251 verification (2026-12-04): the fixes after round 5

**Verdict: NEEDS REVISION** from both reviewers (math, TDD). The neutrality check is clean. Fixes:

**The van Veen measured-K scenario.**
> "the gate is max(2·0.0005, 0.05·0.10) = 0.005. d2 = 0.002 is below it"

Fix: new values. S_R2 = 0.02 and a shift of 0.01 give K = 2 and ε\*_vv = 0.0405. A shift of 0.004
gives `below_noise`.

**C4's bit-level example.**
> "a 7th-figure difference passes the bit-level check"

Fix: the example now uses 3 units in the 6th significant figure.

**C4's timing.**
> "C4 cannot be judged before the about 25 A40-h are spent"

Fix: C4 is judged against 0.01·τ alone, right after the probes. D_noise is reported afterwards.

**The restart claim in D7.**
> "'One restart fits the 20 h limit' … an eviction after about 8.3 h (s55) or 6.6 h (val) breaks
> the 20 h limit"

Fix: the sentence is corrected.

**Gap A.**
> "d1 → 0 with d2 > 0 … the rule understates ε"

Fix: when the trend is not shrinking, ε\* = max(K_MAX·d1, d1 + d2) + D_noise, with a scenario.

**Gap B.** The pooled-RMS definition was ambiguous.

Fix: the pooled value is sqrt(mean over b ∈ {2, 3, 4} of d²), and D_noise in the gate is pooled
the same way.

**The cluster completion check.**
> "`check_completion` requires rows ≥ ceil(0.99·`max-step`) … would mark it failed … and Argo
> would retry it"

Fix: task 7.1a passes `max-step` = the expected row count. The R3 arena is no longer passed again
in `solver-args`.

**The C4-probe hardware exception.** Hardware is now checked by kind (A40 for R3 and for
`c4_probe`), with an accept/refuse scenario.

**Surviving mutations.** Added rows for:
- each arm of the gate;
- pooling (unequal beats, plus a beat-1 outlier);
- the reason order 4 vs 5 and 2 vs 3;
- the van Veen R3 peak normalisation.

**Small items:**
- Task 1.1 now says 14 names.
- The template parameter's default is on the `run-config` inputs.
- `command` gets the split tokens.

**Requirement text without a scenario:**
- pooled verdicts across the two kinematics;
- an inadmissible R3 does not enter fallback mode;
- an inadmissible C3 gives +inf;
- DECISION.md reports defaults by force and moment.

## Verification of 8c7ab37 (2026-12-04)

**Verdict: NEEDS REVISION**, one substantive issue and two minor ones. Fixes:

- **The van Veen variant missed the not-monotone rule.** It now uses
  `max(K_MAX·S_R2, S_R2 + d2) + S_noise`, with a scenario row (S_R2 0.001 and a shift of 0.006
  give 0.0075).
- **The pooling scenario's K is 2.1742**, not 2.1743 (the exact value is 2.174205).
- **D7's `--solver-args` sentence** no longer mentions the arena, which is set in the R3 deck.
- **The hardware-refusal wording** is now: A40 for `c4_probe` records, otherwise the deck's
  `host_class` (optional clarification, taken).
