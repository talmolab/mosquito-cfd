# Review reconciliation: add-mosquito-reference-point

## Round 1 (2026-12-10, proposal at `ac516e2`): verdict BLOCKED

Reviewers: 1 sonnet (spec), 2 opus (TDD), 3 skipped (no CI/Docker/dependency change), 4 sonnet
(docs), 5 sonnet (git), 6 opus (math & physics). All arithmetic was recomputed and VERIFIED. The
findings below are about the run plan, tests that cannot fail, and doc consistency. The three
largest were checked by hand against the repo (B1, B3 and B4 below) and hold.

**Maintainer decision (2026-12-10):** all six pilot runs use `ns.fixed_dt = 2.5e-4` (same dt on
every grid, fine CFL ≈ 0.27). The proposal's 5e-4 is dropped. Recompute the cost: roughly 17 h on
gh-04 and 26–31 h on the A40 (fine-corpus per-cell rate). `max_step` doubles.

Status: **every item below is reconciled in "Round 1 reconciliation" at the end of this file**
(2026-12-10). Each entry quotes the finding, says how it is fixed, and gives the line where the
fix now appears.

### Blocking

- **B1 (math B1).** T3c's fine `val` run diverged at dt 5e-4 at dx 0.03125
  (`examples/flapping_wing/RESULTS.md:402`, `:451`; `run_metadata_t3c.json:33`). The highest CFL
  run stably is 0.49 (`examples/prelim_sweep_fine/README.md:628`). Fixed by the decision above.
  Disclose this in D5 and D10. Keep a one-beat `VAL_F` stability probe before the full runs anyway.
- **B2 (math B2).** The T3c GCI values (3.7% normal, 27.6% chord) are in
  `examples/flapping_wing/RESULTS.md:429,443` and `docs/aerodynamics_validation/roadmap.md:98`,
  not `t3c-handoff.md`. T3c's fine run used dt 2.5e-4 against 5e-4 on coarse and medium, so its
  GCI mixes spatial, temporal and IB refinement. The claim in D5 that "only dx changes, as T3c
  required" is wrong.
- **B3 (TDD B1).** The fine-pilot decks are NOT byte-regenerable today, because their base deck
  was edited after generation (`examples/prelim_sweep_fine_pilot/sweep_provenance.json:9`).
  `test_pilot_decks_are_byte_reproducible_from_generate_sweep` compares two fresh generations, so
  it cannot fail. Scope the byte-identity scenario to the coarse and fine corpora. Add
  `test_default_nu_star_is_byte_neutral`: for each committed base deck, `render_inputs(...,
  nu_star=VALIDATED_NU_STAR)` equals `render_inputs(...)` byte for byte.
- **B4 (spec B-1, TDD B2).** `boundary_pilot_report.closure_problems` is hard-wired to
  `GATED_MODULE = boundary_pilot` (lines 40, 253–262), and that file is protected. The pilot needs
  its own closure walker in `mosquito_reference_report.py`, reusing `references` and
  `_find_definition`. Test that it reproduces the original's result on the boundary pilot, and add
  a positive control: an unpinned dependency is reported. `dependency_hashes` is fine.
  `bp.GATED_FILES` is hard-wired too.
- **B5 (TDD B3).** The protected-files test cannot run in CI's shallow checkout (depth 1). Use a
  committed sha256 table of the protected files plus a positive control, and move the
  `git diff --name-only origin/main...HEAD` check to /pre-merge-check.
- **B6 (docs B1).** `docs/coordinate-convention.md:303, 313, 322, 345–348` say every deck in the
  table uses the 8×4×8 y-periodic box. A decided-box row makes that false, and #204 adds one too.
  Split the section into a "predate the decision" table and a "decided box" list, or scope the
  four sentences. Tell #204 so the two changes make the same edit.
- **B7 (docs B2, spec I-6, TDD I23).** The matched-block sentence must change per stage. In
  PR 2a: "not checked; a pre-registered pilot is proposed", with no link. PR 2b links
  PREREGISTRATION. PR 3 states the outcome. Specify how the generator learns the outcome (a
  registry constant or reading `mref_report.json`, with MODULE_INPUTS/DRIFTS entries). Reword the
  SHALL "says that grid resolution there is unchecked" to cover both states. Replace "#204 corpus
  decision" with "any later corpus decision".
- **B8 (git B1–B4).** Commit order:
  - the guard exemption lands BEFORE the page's `frequency` block;
  - MODULE_INPUTS, MODULE_DRIFTS and the first read of the MOSQUITO_REF constants go in one
    commit;
  - `equivalent_frequency` does not read MOSQUITO_REF constants inside `flight_scale.py` before
    that commit;
  - the decks, manifest, `coordinate-convention.md` row and README go in ONE commit, with
    `git add` before running `test_boundary_table_matches_every_flapping_wing_deck`.

### Important

- **Outcome rule (math I4, I5, I6; TDD I18):**
  - pre-register a p_obs band (0.5 ≤ p ≤ 3; outside it the component is INCONCLUSIVE);
  - map a ValueError from `wing_grid_convergence_3grid` (|cf_fine| at or below the floor) to
    INCONCLUSIVE;
  - report the peak's phase per grid and pre-register a maximum phase shift;
  - report the ratio gci(mref)/max(gci(val), floor) and the absolute GCIs beside the outcome
    (consider renaming RESOLVED to AS_RESOLVED_AS_VAL);
  - report beat-2 mean and RMS |CF| and the time-series D between grids;
  - on coarse and medium, report |peak(b2) − peak(b8)|/peak(b8) and flag it when it exceeds the
    GCI;
  - cases still missing a scenario: `val` non-monotone gives INCONCLUSIVE; monotone with p ≤ 0
    (GCI NaN) gives INCONCLUSIVE; UNDER_RESOLVED names only the failing component; an
    INCONCLUSIVE report with NaN serialises through `write_json` and renders in DECISION.md.
- **Admissibility wording (math I1, TDD I16).** Use `dt_min_interior`: every step except the
  final clamped step. Add a fixture where a clamped final step of 0.0004999999990 is admissible
  and a half-dt interior step is not. Inject `runner=`/`is_ancestor=` for git in tests (CI is
  shallow).
- **Assumptions to state (math I2, I5, S1).** The decided box was measured at coarse dx, over 4
  beats, at ν\* 0.115 only. At ν\* 0.02774 the viscous time c²/ν\* is about 36 beats, against 8.7
  for `val`. The pilot tests OUR sinusoidal pitch-through-horizontal waveform at the mosquito's k
  and Re_L, not mosquito kinematics (#142). Report the convective boundary-layer scale beside the
  Stokes layer: δ ≈ c/√Re_c gives 0.67/1.34/2.67 cells for `mref` and 0.75/1.50/3.01 for `val`,
  so "4.15× lower ν\*" overstates the difficulty.
- **Cost (math I3).** The fine-corpus rate is 2.556e-7 s per cell-step on the A40, against R3's
  2.129e-7, so the fine grid costs about 20% more. Give a band or use the fine-corpus rate.
  Memory: about 24 GiB scaled from `arena_max_mib` 7998 at 8.39M cells, under the 32 GiB cap.
- **Re_P equals compute_reynolds by identity (math).** It is not a cross-check; reword D2.
- **The 579.0 Hz check is an algebraic identity (math).** Keep the independent known answers.
  Drop the "159 Hz" history line (no source in the repo) or cite it.
- **Spec gaps (spec I-1 to I-9):**
  - the derived-value rule must list the `equivalent_frequency` outputs, ℓ, ν and the factor;
  - the DRIFTS sets: every drift that moves the matched point, ℓ or ν also names `frequency`;
    give explicit sets for all four new constants; rename the CHORD test to four blocks; add
    `frequency` to `ALL` in `test_flight_scale_blocks.py:27`;
  - deck scenario: a per-run value table (kinematics, ν\*, n_cell, beats, `max_step`,
    `fixed_dt`, `cfl`, arena per host, `plot_int`, `check_int`, the 11 box keys);
  - an `UndeclaredKeyError` scenario;
  - NOT_GRADED for a non-finite CSV and for a missing run;
  - what a refused record does to the outcome;
  - refusal scenarios: unknown deck sha, missing field (per field), gated-hash drift, malformed
    deviation;
  - a `frequency` block content scenario: rows, assumptions, factor, the Reynolds sentence, and
    placement after `matched` under its own heading;
  - a roadmap link scenario with no Hz;
  - Impact lists `tests/test_force_surrogate_sweep.py`, `test_flight_scale.py`,
    `test_flight_scale_blocks.py`, `test_boundary_docs.py`.
- **Tests that cannot fail (TDD I1–I24):**
  - red claims that are already green: 1.1 (nu_star exists; 0 and −1 already raise, after
    prune/mkdir) and 1.7 (a)–(c);
  - the worst case for 1.1: pre-existing stale deck and manifest survive, and no `inputs/` is
    created;
  - the 2.4 spy: patch at `mosquito_reference.wing_grid_convergence_3grid`, call count 8, argument
    order, r = 2.0; known answer (1.0, 1.1, 1.125) gives gci 0.0092593;
  - deck value-level known answers (I6);
  - `is_flapping_wing_deck` is True for all six decks (I7);
  - the diagnostics-NaN test takes its keys from the spec, not the module, and also tries 0, large,
    negative and deleted values (I8);
  - the constants block has a fixed name set, rejects duplicate names, and checks literal values
    (I9);
  - the rounding helper's mismatch list is exact, with a perturbation that moves φ₀ (I10);
  - f\* ≠ 1 in the synthetic run table; `max_step` = `ceil(round(1.1·beats/f*/dt, 9))` with known
    answers 15400 (beats 7, f\* 1) and 5500 (beats 3, f\* 1.2); a negative swing larger than the
    positive one (I17);
  - which three grids form a triple when there are four (I19);
  - launch tests (dirty tree, off origin/main, run directory inside the checkout); a record type
    for the A40 probes (I20);
  - `decks --check`: `--pilot-dir`, a deleted deck, an orphan deck, check writes nothing, the
    manifest sha256 per deck, the image digest (I21);
  - no `s\d+_f\d+_p\d+` name under the pilot directory (I22);
  - PR 3: six committed records pass; `decision --check` on the committed files; a reduced
    coefficient table committed so the report regenerates in CI (I23);
  - mutation scope adds `mosquito_reference_report.py`, outcome precedence, abs in the peak,
    `/f*`, the manifest sha and the DRIFTS render path (I24);
  - guard fail-closed extras: a full marker pair in another file, end before begin, end with no
    begin, a sentence straddling a marker line with no blank line, the anchor rule inside the
    block (I15).
- **Verification (TDD V1).** P.2 names `tests/test_spec_claims*.py`, which matches nothing. Use
  `tests/test_live_spec_claims.py` plus `tests/test_boundary_docs.py`. Add
  `examples/mosquito_reference/** eol=lf` to `.gitattributes` with a `git check-attr` test.
- **Docs (docs I1–I4, math S4):**
  - update the `sweep.py` module docstring (CC-7, L19–21, L33–35) and the `generate_sweep` and
    `render_inputs` docstrings;
  - add one sentence to the roadmap's CC-7 resolution note;
  - `docs/future-work.md` §1 (L50–52, L61–62; prose only, no derived decimals) and the L119 table
    row;
  - one ℓ statement everywhere: "the deck's unit length, which is the simulated maximum chord";
    the page states ℓ = 0.993 mm against the mosquito's maximum chord;
  - the README mirrors `examples/boundary_pilot/README.md` (Files table, freeze, the
    `deviations.json` example, launch rule, reused code);
  - add a pointer from the boundary-pilot README (allowed as a protected-file exception);
  - DRY: the proposal links rather than restating the rule, the cost and the Hz rows.
- **Git (git I5–I9).** Split PR 2a into 2a-i (D1, sweep ν\* only) and 2a-ii (D2–D4). One
  CHANGELOG entry per PR, in the feature commit. Task 3.1 checks that gh-04 is free and records
  2b's SHA in `launch.json`. The PR 2b description states the freeze.

### Suggestions (adopt where cheap)

- A frame and F_ref known-answer test: a synthetic on-wing force R_mref(t)·[0,0,F] gives
  |CF_normal| = F/18.595 and CF_chord = 0 graded as `mref`, and fails graded as `val` (math S2).
- Peaks come from slicing `WingBodyFrameDecomposition` per beat, not `body_frame_overall_match`.
  Cut beats on iStep. Drop duplicate t = 0 rows with `deduplicate_init_iter_rows` (math S3).
- `ns.fixed_dt` is not derived from f\*; this is fine only because f\* = 1 for both (math S5).
- Split the "Pre-registered three-grid pilot" requirement into pre-registration and run matrix
  (spec S-2). Trim design Context and D10 (docs S2).

## Round 1 reconciliation (2026-12-10)

Maintainer decisions taken in this round, beyond dt: (1) the pilot keeps its own tooling and does
not reuse #204's `production_settling` modules; (2) the pin-closure check is change 2's own,
parity-tested against the boundary pilot's; (3) the shared `## Boundary model` wording below.

Line references are to the files in this directory after the revision. Abbreviations: P =
`specs/mosquito-reference-pilot/spec.md`, F = `specs/mosquito-flight-scale/spec.md`, S =
`specs/force-surrogate/spec.md`.

### Blocking

| # | Finding (quoted) | Fix | Where |
|---|---|---|---|
| B1 | "T3c's fine `val` run diverged at dt 5e-4 at dx 0.03125 … Disclose this in D5 and D10. Keep a one-beat `VAL_F` stability probe before the full runs anyway." | All six runs at `ns.fixed_dt = 2.5e-4` (maintainer). D5 states the divergence with its locators and the 0.49 ceiling; fine CFL is now 0.272 (`val`) and 0.246 (s55). One-beat `VAL_F` probe (`max_step` 4400), which is also the memory probe; full runs start only if it is admissible. D10 lists it. Cost recomputed (D6). | design.md:161–173, :175–177, :245–266, D10 (first bullet); P:44, P:52–55; tasks.md:162 |
| B2 | "The T3c GCI values … are in `examples/flapping_wing/RESULTS.md:429,443` and `docs/aerodynamics_validation/roadmap.md:98`, not `t3c-handoff.md` … The claim in D5 that 'only dx changes, as T3c required' is wrong." | Locators corrected; D5 says T3c's GCI mixes spatial, temporal and IB-kernel refinement. The claim is replaced: at fixed dt the triple varies dx and the IB kernel width, and the temporal error is the same on all grids and not measured. | design.md:146–150, :165–167 |
| B3 | "The fine-pilot decks are NOT byte-regenerable today … Scope the byte-identity scenario to the coarse and fine corpora. Add `test_default_nu_star_is_byte_neutral` …" | Byte-identity scenario scoped to the coarse and fine corpora, with the reason the fine pilot is excluded. New scenario and test `test_default_nu_star_is_byte_neutral` over every committed base deck. | design.md:38–50; S:53–66; tasks.md:37 |
| B4 | "`closure_problems` is hard-wired to `GATED_MODULE = boundary_pilot` … The pilot needs its own closure walker in `mosquito_reference_report.py`, reusing `references` and `_find_definition`. Test that it reproduces the original's result on the boundary pilot, and add a positive control … `bp.GATED_FILES` is hard-wired too." | `closure_problems_for(gated_module, functions, classes, constants)` in `mosquito_reference_report.py`, reusing `references` and `_find_definition`. Parity scenario against `closure_problems()` on the boundary pilot (committed pins, and one removed), and a positive control on this module. The gated module holds its own `GATED_FILES`. | design.md:291, :303–309; P:257–261, P:269–277; tasks.md:131–133 |
| B5 | "The protected-files test cannot run in CI's shallow checkout (depth 1). Use a committed sha256 table of the protected files plus a positive control, and move the `git diff --name-only origin/main...HEAD` check to /pre-merge-check." | `examples/mosquito_reference/protected.json` (sha256 table) compared with the tree, with a positive control; the diff check moved to /pre-merge-check. | design.md:311–315; P:307–308, P:318–323; tasks.md:137, :153–155 |
| B6 | "`docs/coordinate-convention.md:303, 313, 322, 345–348` say every deck in the table uses the 8×4×8 y-periodic box … Split the section … or scope the four sentences. Tell #204 so the two changes make the same edit." | Scope the four sentences; keep one table (the table test reads the section as one table); new rows marked "(decided box)". Exact wording approved by the maintainer and written out. Whichever change merges first makes the edit. Telling #204's session is the maintainer's call (not done by this session). | design.md:336–352; tasks.md:141–144 |
| B7 | "The matched-block sentence must change per stage. In PR 2a: 'not checked; a pre-registered pilot is proposed', with no link. PR 2b links PREREGISTRATION. PR 3 states the outcome. Specify how the generator learns the outcome … Reword the SHALL … Replace '#204 corpus decision' with 'any later corpus decision'." | `PILOT_STAGE` constant (`proposed` / `registered` / `decided`) in `_flight_scale_blocks.py`, in the AST exemption set; at `decided` the outcome is read from `mref_report.json`'s `outcome` field. A stage-vs-files test and a report-drift test naming exactly `matched` stand in for a DRIFTS entry, because the outcome is not numeric. SHALL reworded to cover all stages; "any later corpus decision" used. | design.md:381–394; F:36–45, F:79–88, F:117; tasks.md:85–86, :146–147, :170 |
| B8 | "Commit order: the guard exemption lands BEFORE the page's `frequency` block; MODULE_INPUTS, MODULE_DRIFTS and the first read of the MOSQUITO_REF constants go in one commit; `equivalent_frequency` does not read MOSQUITO_REF constants … before that commit; the decks, manifest, `coordinate-convention.md` row and README go in ONE commit, with `git add` before running `test_boundary_table_matches_every_flapping_wing_deck`." | Commit order written into D9 and tasks; each of the four points is stated. | design.md:360–368, :371–373; tasks.md:51, :58, :71–73, :141 |

### Important

| Finding (quoted) | Fix | Where |
|---|---|---|
| "pre-register a p_obs band (0.5 ≤ p ≤ 3; outside it the component is INCONCLUSIVE)" | `P_OBS_MIN` 0.5, `P_OBS_MAX` 3; outside → not comparable → `INCONCLUSIVE`; known answers p ≤ 0, 0.4, 3.5. | design.md:196–197; P:130, P:160–161 |
| "map a ValueError from `wing_grid_convergence_3grid` … to INCONCLUSIVE" | A `ValueError` makes the component not comparable; known answer added. | design.md:194–195; P:128–129, P:162 |
| "report the peak's phase per grid and pre-register a maximum phase shift" | `MAX_PHASE_SHIFT` = 0.05 of a beat between medium and fine; phase per grid reported; known answer 0.06. | design.md:198–199, :218–219; P:130–131, P:163, P:220–221 |
| "report the ratio gci(mref)/max(gci(val), floor) and the absolute GCIs beside the outcome (consider renaming RESOLVED to AS_RESOLVED_AS_VAL)" | Ratio and both GCIs reported. Outcomes renamed `AS_RESOLVED_AS_VAL` and `LESS_RESOLVED_THAN_VAL` (the second for symmetry; not asked). | design.md:202–209, :218–219; P:135–139, P:220 |
| "report beat-2 mean and RMS \|CF\| and the time-series D between grids" | Reported. | design.md:221–222; P:223–224 |
| "on coarse and medium, report \|peak(b2) − peak(b8)\|/peak(b8) and flag it when it exceeds the GCI" | Reported and flagged per component. | design.md:223–225; P:225–226 |
| "`val` non-monotone gives INCONCLUSIVE; monotone with p ≤ 0 (GCI NaN) gives INCONCLUSIVE; UNDER_RESOLVED names only the failing component; an INCONCLUSIVE report with NaN serialises through `write_json` and renders in DECISION.md" | All four are scenarios. NaN → `null` in JSON (`write_json` refuses NaN), "n/a" in the block. | P:148–149, P:156–159, P:210–214 |
| "Use `dt_min_interior`: every step except the final clamped step. Add a fixture where a clamped final step of 0.0004999999990 is admissible and a half-dt interior step is not. Inject `runner=`/`is_ancestor=` for git in tests" | Admissibility uses `dt_min_interior` as `parse_run_log` defines it. At dt 2.5e-4 the fixtures become 0.0002499999990 (admissible) and 1.25e-4 (not). `runner`/`is_ancestor` injected. | design.md:211–215, :314–315; P:142–146, P:191–199, P:292–296 |
| "The decided box was measured at coarse dx, over 4 beats, at ν\* 0.115 only. At ν\* 0.02774 the viscous time c²/ν\* is about 36 beats, against 8.7 for `val`. The pilot tests OUR sinusoidal … waveform …, not mosquito kinematics (#142). Report the convective boundary-layer scale beside the Stokes layer: δ ≈ c/√Re_c gives 0.67/1.34/2.67 cells for `mref` and 0.75/1.50/3.01 for `val`" | Box, settling, kinematics and layer assumptions stated in D5 and the pre-registration. **Deviation:** the reviewer's δ values were not reproduced and their Re_c is not defined. The revision uses c̄/√Re_L (c̄ = π/4, Re_L from `reynolds_mean_chord_r2`): 0.75/1.49/2.99 cells for `mref` and 0.84/1.68/3.36 for `val`. The conclusion is the same: the convective layer thins 1.12×, against 2.0× for the Stokes layer. Round 2's Math reviewer is asked to check. | design.md:230–243; P:5–9, P:229–230 |
| "The fine-corpus rate is 2.556e-7 s per cell-step on the A40, against R3's 2.129e-7 … Give a band or use the fine-corpus rate. Memory: about 24 GiB scaled from `arena_max_mib` 7998 at 8.39M cells, under the 32 GiB cap." | Band from both rates. Fine run 11.9–14.3 h nominal, 13.1–15.7 h at the cap; A40 24–31 h for two runs, plus the 6–8 h probe. Memory 23.4 GiB (exactly 3× the fine corpus's cells). **New:** the slowest fine-corpus node (3.94e-7) would give 24.2 h, over the 20 h `maxDuration`, so the fine runs run non-preemptible with a 36 h window. | design.md:245–273; proposal.md (Impact, Compute) |
| "Re_P equals compute_reynolds by identity … It is not a cross-check; reword D2." | Reworded: the two agree by construction. | design.md:66–68 |
| "The 579.0 Hz check is an algebraic identity … Keep the independent known answers. Drop the '159 Hz' history line (no source in the repo) or cite it." | Row kept, called an algebra check; the other rows, ℓ and the factor are the known answers. The 159 Hz line is dropped. | design.md:98–101; tasks.md:74–76 |
| "the derived-value rule must list the `equivalent_frequency` outputs, ℓ, ν and the factor" | Listed. | F:154–157 |
| "every drift that moves the matched point, ℓ or ν also names `frequency`; give explicit sets for all four new constants; rename the CHORD test to four blocks; add `frequency` to `ALL` in `test_flight_scale_blocks.py:27`" | Rule plus the four explicit sets (φ₀ and α₀ {matched}; f\* and ν\* {matched, frequency}); the CHORD rename and `ALL` are in tasks. | F:131–134; tasks.md:79–84 |
| "deck scenario: a per-run value table (kinematics, ν\*, n_cell, beats, `max_step`, `fixed_dt`, `cfl`, arena per host, `plot_int`, `check_int`, the 11 box keys)" | Run-matrix table, and a scenario that every tabled value equals the deck's. | P:31–46, P:91–95 |
| "an `UndeclaredKeyError` scenario" | Added. | P:97–101 |
| "NOT_GRADED for a non-finite CSV and for a missing run" | Added (also a refused record and a short run). | P:191–199 |
| "what a refused record does to the outcome" | A refused record makes its run missing → `NOT_GRADED`. | P:136–137, P:267 |
| "refusal scenarios: unknown deck sha, missing field (per field), gated-hash drift, malformed deviation" | One scenario covers all four. | P:285–290 |
| "a `frequency` block content scenario: rows, assumptions, factor, the Reynolds sentence, and placement after `matched` under its own heading" | Added; placement also in the requirement. | F:250, F:279–286 |
| "a roadmap link scenario with no Hz" | Added. **Deviation in wording:** the section already cites Bomphrey's measured frequency in hertz (the existing requirement keeps it), so the scenario requires the link, no frequency-rule hit, and that citation as the only value in hertz there. | S:328–334 |
| "Impact lists `tests/test_force_surrogate_sweep.py`, `test_flight_scale.py`, `test_flight_scale_blocks.py`, `test_boundary_docs.py`." | Listed. | proposal.md, Impact "Tests" |
| "red claims that are already green: 1.1 (nu_star exists; 0 and −1 already raise, after prune/mkdir) and 1.7 (a)–(c)" | Each test says whether it is red and why, or that it is a regression guard. | tasks.md:3–5, :25–37, :53–57 |
| "the worst case for 1.1: pre-existing stale deck and manifest survive, and no `inputs/` is created" | Added to the test and the scenario. | tasks.md:33–36; S:48–51 |
| "the 2.4 spy: patch at `mosquito_reference.wing_grid_convergence_3grid`, call count 8, argument order, r = 2.0; known answer (1.0, 1.1, 1.125) gives gci 0.0092593" | Both are scenarios (GCI recomputed: p = 2, 1.25 · (0.025/1.125)/3). | P:168, P:176–181 |
| "deck value-level known answers (I6)" | Known answers from the table, not recomputed by the module. | P:93–95; tasks.md:110–111 |
| "`is_flapping_wing_deck` is True for all six decks (I7)" | In the deck-check scenario and the task. | P:103–109; tasks.md:112 |
| "the diagnostics-NaN test takes its keys from the spec, not the module, and also tries 0, large, negative and deleted values (I8)" | As stated. | P:237–243; tasks.md:128–130 |
| "the constants block has a fixed name set, rejects duplicate names, and checks literal values (I9)" | AST test in task 2.3. | tasks.md:60–61 |
| "the rounding helper's mismatch list is exact, with a perturbation that moves φ₀ (I10)" | Exact lists, computed: frequency ×1.1 gives `["MOSQUITO_REF_NU_STAR"]` (ν\* 0.02522); stroke ×1.1 gives `["MOSQUITO_REF_PHI_AMP_DEG"]` (φ₀ 23.46, ν\* unchanged). | tasks.md:64–68 |
| "f\* ≠ 1 in the synthetic run table; `max_step` = `ceil(round(1.1·beats/f*/dt, 9))` with known answers 15400 (beats 7, f\* 1) and 5500 (beats 3, f\* 1.2); a negative swing larger than the positive one (I17)" | Added. **Deviation:** at dt 2.5e-4 the known answers are 30800 and 11000 (computed). | P:57–64, P:201–208 |
| "which three grids form a triple when there are four (I19)" | The three finest, in order; the coarsest is reported only. | P:63–64 |
| "launch tests (dirty tree, off origin/main, run directory inside the checkout); a record type for the A40 probes (I20)" | Launch scenario; record `kind` `run` or `probe`. | P:250, P:292–296 |
| "`decks --check`: `--pilot-dir`, a deleted deck, an orphan deck, check writes nothing, the manifest sha256 per deck, the image digest (I21)" | All in the stale-deck scenario. | P:76–80, P:111–117 |
| "no `s\d+_f\d+_p\d+` name under the pilot directory (I22)" | Scenario. | P:48–50, P:66–70 |
| "PR 3: six committed records pass; `decision --check` on the committed files; a reduced coefficient table committed so the report regenerates in CI (I23)" | Scenario and task. | P:313–315, P:332–336; tasks.md:167–169 |
| "mutation scope adds `mosquito_reference_report.py`, outcome precedence, abs in the peak, `/f*`, the manifest sha and the DRIFTS render path (I24)" | Added. | tasks.md:94–97, :148–152 |
| "guard fail-closed extras: a full marker pair in another file, end before begin, end with no begin, a sentence straddling a marker line with no blank line, the anchor rule inside the block (I15)" | Cases (f)–(i) and the anchor case. | design.md:125–135; S:264–268, S:316–326 |
| "P.2 names `tests/test_spec_claims*.py`, which matches nothing. Use `tests/test_live_spec_claims.py` plus `tests/test_boundary_docs.py`. Add `examples/mosquito_reference/** eol=lf` to `.gitattributes` with a `git check-attr` test." | P.2 corrected. `.gitattributes` line and `check-attr` scenario. | tasks.md:15–17, :137–140; design.md:320–321; P:338–342 |
| "update the `sweep.py` module docstring (CC-7, L19–21, L33–35) and the `generate_sweep` and `render_inputs` docstrings" | Task 1.3. | tasks.md:41–42 |
| "add one sentence to the roadmap's CC-7 resolution note" | Task 1.3. The CC-7 note is in `docs/force_surrogate/roadmap.md:130–143`, not the aerodynamics-validation roadmap. | tasks.md:42–44; proposal.md What Changes 6 |
| "`docs/future-work.md` §1 (L50–52, L61–62; prose only, no derived decimals) and the L119 table row" | Task 2.7. The row is at L121 today. | tasks.md:88–93 |
| "one ℓ statement everywhere: 'the deck's unit length, which is the simulated maximum chord'; the page states ℓ = 0.993 mm against the mosquito's maximum chord" | Same phrase in design and spec; the block prints ℓ beside the mosquito's maximum chord, 0.92969 mm (computed from `mosquito_planform`). | design.md:81–87; F:243–245, F:255, F:284 |
| "the README mirrors `examples/boundary_pilot/README.md` (Files table, freeze, the `deviations.json` example, launch rule, reused code)" | Task 3.8. | tasks.md:144–146 |
| "add a pointer from the boundary-pilot README (allowed as a protected-file exception)" | **Declined, with reason.** #204's protected-files test covers `examples/boundary_pilot/` while #204 is active, so an edit there would fail #204's CI. The pilot's README and the convention row link to the boundary pilot instead. | proposal.md, "Not in this change"; design.md:332–334 |
| "DRY: the proposal links rather than restating the rule, the cost and the Hz rows" | The proposal now points to D3, D5 and D6. | proposal.md What Changes 3 and 5, Impact |
| "Split PR 2a into 2a-i (D1, sweep ν\* only) and 2a-ii (D2–D4). One CHANGELOG entry per PR, in the feature commit. Task 3.1 checks that gh-04 is free and records 2b's SHA in `launch.json`. The PR 2b description states the freeze." | All four. | design.md:356–379; tasks.md:9–10, :23, :49, :155, :159–162 |

### Suggestions

| Suggestion | Decision | Where |
|---|---|---|
| "A frame and F_ref known-answer test … \|CF_normal\| = F/18.595 … fails graded as `val`" | Adopted, without the literal 18.595, which this round did not reproduce: the test compares with the module's `mref` force reference. | P:183–189 |
| "Peaks come from slicing `WingBodyFrameDecomposition` per beat, not `body_frame_overall_match`. Cut beats on iStep. Drop duplicate t = 0 rows with `deduplicate_init_iter_rows`" | Adopted (the same dedup #204 uses). | design.md:185–190; P:121–125 |
| "`ns.fixed_dt` is not derived from f\*; this is fine only because f\* = 1 for both" | Stated in D3 and the pre-registration. | design.md:110–114; P:7–8 |
| "Split the 'Pre-registered three-grid pilot' requirement into pre-registration and run matrix (spec S-2). Trim design Context and D10 (docs S2)." | Adopted. | P:3, P:22; design.md:3–30, D10 |

## Round 2 (2026-12-10, proposal at `55ca020`): verdict BLOCKED

Reviewers: 1 sonnet, 2 opus, 3 skipped, 4 sonnet, 5 sonnet, 6 opus. Every round-1 fix was found in
place. The maths reviewer recomputed every number; all held except the probe time, the DRIFTS rule
and the fine-grid CFL source (below). It reproduced round 1's convective-layer figures (they use the
force-reference speed at the gyration radius) and F_ref(mref) = 18.595.

**Maintainer decisions after round 2 (2026-12-10):** grade per half-stroke; add the L315–316
sentence and a "(decided box)" test to the B6 wording; add a 400-step `MREF_F` probe; run the fine
grids to t = 2.25; the maintainer tells #204's session (message drafted outside the repo).

Line references below are to the files at the round-2 reconciliation commit. Round 1's references
are to `55ca020`; four were off by about three lines, and are superseded here.

## Round 2 reconciliation (2026-12-10)

P = `specs/mosquito-reference-pilot/spec.md`, F = `specs/mosquito-flight-scale/spec.md`,
S = `specs/force-surrogate/spec.md`, T = `tasks.md`, D = `design.md`, Pr = `proposal.md`.

### Blocking

| Finding | Fix | Where |
|---|---|---|
| 1. "The beat window cuts through the force peak … The beat-2 \|CF_normal\| peak of `CONFIRM_val` sits at phase 0.971 … the argmax can flip … T3c's chord … moves by 0.535 of a beat" | Per half-stroke (maintainer). Windows run reversal to reversal, cut on the step index; graded half-strokes centred at τ = 1.5 and 2.0; four (half-stroke, component) pairs; the peak must be interior, `EDGE_MARGIN` 0.02 beat (80 steps). Fine runs to t = 2.25 (`max_step` 9900) so both windows exist. Beat-1 report uses the half-strokes at τ = 0.5 and 1.0. | P:156–176, P:41, P:44, P:230–245; D:171–181; Pr:44 |
| 2. "Task 2.4 commits the constants … but nothing reads them yet … Task 3.1 adds `PREREGISTRATION.md` while `PILOT_STAGE` is still `proposed`" | Commit (B) of PR 2a-ii adds the constants with the matched-block rendering that reads them, `PILOT_STAGE = "proposed"` and its exemption entry, and DRIFTS {matched} for all four; commit (C) widens. PR 2b commit (A) adds `PREREGISTRATION.md` and sets `registered` together. | T:81–87, T:98, T:134; D:346–360 |
| 3. "The DRIFTS rule cannot be met. The matched ν\* does not depend on stroke, `S_yy`, `SPAN` or `R_TIP`" | Rule reworded to "every drift that changes a value the `frequency` block renders", with the explicit include and exclude sets (checked against `tests/test_flight_scale_blocks.py:348–386`). | F:131–143; T:95–103 |
| 4. "The diagnostics-invariance test contradicts the refusal rule … perturb one input mapping … never by deletion" | The outcome function takes one mapping; the test perturbs its diagnostic fields with NaN, 0, 1e9 and −1 only. | P:191–195, P:297–299; T:162 |

### Important

| Finding | Fix | Where |
|---|---|---|
| "Probe admissibility and the probe decks are undefined … `MREF_F` … is never probed" | Probe table (`VAL_F_PROBE` 1 beat, `MREF_F_PROBE` 400 steps, `VAL_C_PROBE` 400 steps), probe decks = run deck with only `stop_time`/`max_step` changed, in the manifest with kind `probe`; probe admissibility defined; full runs need both fine probes admissible. | P:53–96; D:158–164; T:210–212 |
| "the 400-step probe takes about a minute or two, not 'under a minute'" | "about 1–2 min". | D:225 |
| "the 'T3c-window' diagnostic pools a different time window per grid. The reported beat 1 triple is the start-up spike" | Series truncated to t < 1/f\* first; beat-1 report uses half-strokes at τ = 0.5 and 1.0, clear of t = 0. | P:282–284, P:274 |
| "'Temporal error is the same on every grid' overstates it" | "With dt fixed, the GCI measures the change with dx and IB kernel width at this dt; the space–time cross terms … are not separated." | D:153–156 |
| "The cost-independent-of-dt assumption needs stating" | Stated. | D:215–217 |
| "`the_arena_init_size` is an initial pool size, not a hard cap" | Reworded. | D:238–240 |
| "T3c's own metadata records a fine-grid CFL of 0.224 … disagrees with my 0.272" | Both cited with sources; the divergence at 5e-4 is called empirical. | D:147–156 |
| "Records … need `python_minor`" | Field added; refusal on mismatch; records made under CI's minor. | P:317–321, P:331, P:350; D:279–282; T:174 |
| "`protected.json` needs a defined file set, blob hashing … and a time limit" | Hand-written, git blob hashes of `git ls-files` of enumerated globs; key set must equal the listing; test runs only while the change directory exists; archive removes it; the freeze is checked in /pre-merge-check. | P:378–384, P:396–403; D:284–297; T:178–184, T:226 |
| "the `check-attr` test is green today" | Adds an extension-less path and a no-`\r` check. | P:416–419; T:180–181 |
| "malformed-marker cases (d)–(h) already fire on the frequency rule" | (d)–(h) also run without the converted sentence and assert the specific message. | S:331–336; T:58–62 |
| "the dedup test passes without deduplicating" | A non-last duplicate t = 0 row larger than any later peak. | P:242–244; T:153 |
| "the `registered` and `decided` stages have no test task" | Added. | T:104–106, T:134 |
| "neither the roadmap-link scenario nor the diagnostic values have a test" | Roadmap test task; layer known answers scenario. | T:111–114; P:301–307; T:164–165 |
| "My B6 line locators are off by one" | D8 quotes each sentence's opening instead of line numbers, and adds the L315–316 sentence (maintainer). | D:317–334 |
| "'(decided box)' isn't enforced by any test" | Test in `tests/test_boundary_docs.py`: rows not in the 72-deck predating list end in "(decided box)". | D:319–320; T:189–191 |
| "The ℓ wording should match the roadmap's test-pinned 'nominal maximum chord'" | Unified. | F:255–256; D:81–82 |
| "The proposal wrongly says the wording was 'agreed with #204'" | "approved by the maintainer (D8; #204's session told by the maintainer)". | Pr:52–54 |
| "`openspec/project.md` and the future-work row next to #204's are missed conflicts" | Listed in D8's conflict paragraph and in Impact. | D:336–340; Pr:90–94 |
| "Design D5 restates the spec's rule almost word for word" | D5 now cites the spec and gives reasons only. | D:130 |
| "four reconciliation line references are off by about 3 lines" | Superseded by this table (see the note above). | this section |
| "The dependencies between the PRs are unstated" | Stated in tasks, design and proposal. | T:10–11; D:346; Pr:99–101 |

### Suggestions

| Suggestion | Decision | Where |
|---|---|---|
| "Name the three base decks for the byte-neutral test, because two decks under `examples/` hold ν\* 0.01" | Adopted. | S:61–66; D:38–47; T:37–38 |
| "add the 18.595 literal to the frame test" | Adopted (reproduced in round 2), with an absolute tolerance for the chord component. | P:245–253 |
| "make the p_obs band edges inclusive" | Adopted, with scenarios at exactly 0.5 and 3.0. | P:173, P:209–210 |
| Smaller items in the reports: define c = 1 and the time scale; drop B-labels from design headings; the `proposed` sentence names the change; one roadmap, not two; CHANGELOG names the exemption; `###` heading and pointer sentence; pilot README/PREREGISTRATION/DECISION convert no deck frequency to hertz; "pilot's tooling writes only"; `render_inputs` not bounds-checked, deterministic formatter; workflow manifest path; no coordinate-convention delta needed | Adopted. | D:198, D headings; F:39–40; D:309; T:118; F:262–264; P:14–15, P:390–391, T:190–191; P:372; D:30–33; D:233, Pr:90; Pr:83, D:314 |

## Round 3 (2026-12-10, focused, proposal at `212fe3d`): NEEDS REVISION, no structural blocker

Reviewers: two opus, one on maths and physics, one on spec, TDD, commit order and #204 overlap. The
maths reviewer found no blocking item: the half-stroke rule puts every peak of all 66 committed `val`
and corpus runs inside its window by ≥ 0.074 beat, grades T3c's τ = 0.5 half-stroke comparable
(normal GCI 0.037, chord 0.238, phase shifts ≤ 0.002 beat), and every number was reproduced. The
other reviewer found one red commit, two round-2 fixes that still could not fail, and gaps.

## Round 3 reconciliation (2026-12-10)

Same abbreviations as round 2. Line references are to the files at the round-3 reconciliation commit.

| Finding | Fix | Where |
|---|---|---|
| "(B) 2.3–2.4: RED. `test_matched_block_carries_its_caveat` (tests/test_flight_scale_blocks.py:158) asserts `\"#204\" in block`" | Task 2.3 updates that test to the new sentence; task 4.4 updates its "not been checked" assertion at `decided`, in the same commit as the report and the stage. | T:79–81, T:233–237 |
| "the dedup test passes without deduplicating … a t = 0 row is never inside any window" (still not fixed) | Dedup made observable: a spy sees unique step indices; a repeated step 5500 makes the run inadmissible; a missing step 6000 too (every window must be complete). | P:181–183, P:262–266; T:157–158 |
| "the check-attr test is green today … `lf` for … inputs.3d.MREF_C, README.md and protected.json, but `unspecified` for … LAUNCH and records/x.log" | The scenario names those two paths and says they are `unspecified` today. | P:447–450; T:192–193 |
| "ℓ wording … S:193–194 still says '(the simulated wing's maximum chord)'" | "nominal" added. | S:193–194 |
| Maths IMPORTANT 1 / spec IMPORTANT: "Late half-strokes are fixed literals, which conflicts with 'the run table is data'" | Late half-strokes are each run's last two complete ones, paired by stroke direction (7.5↔1.5, 7.0↔2.0 at 8 beats), "n/a" when absent; tested from the synthetic table. | P:302–306; T:175–178 |
| Both: "hardware-check length is inconsistent … 440 … 400" | gh-04 rows with t < 0.1 (steps 0–399); `distance` called with one frame, `beat` = 1. | P:313–315 |
| "No positive `decks --check` on the committed directory" | New scenario; also that `decks --pilot-dir` changes nothing outside its directory. | P:160–165; T:150–151, T:204–205 |
| "`wing.vertex` is unpinned" | `wing_vertex` path and sha256 in the manifest; `launch` copies it; in `protected.json`. | P:124–127, P:405–407 |
| "The pre-registered run table is not tied to the module" | `mref-runs` block rendered from the module's tables, tested both ways. | P:14–18; T:136–138 |
| "`\r` check versus a binary coefficient table" | The reduced coefficient table is a CSV. | P:421–422; T:234 |
| Both: "p_obs exactly 0.5 cannot be constructed in floats" | (1.0, 1.5, 1.5625) for exactly 3.0; the predicate tested directly at 0.5 and 0.4999. | P:228–230; T:159–161 |
| "#204 overlap introduced by this revision … '(decided box)' … two sentences … tests/test_boundary_docs.py" | If #204 merges first, PR 2b replaces its sentences and suffixes its row; the test skips `STUDY_PATHS` rows, with a negative control and the converse; #204's two sentences and test file in D8's table and conflict list. | D:313, D:338–344; T:200–205 |
| "Where the converted-sentence literals live (task 2.1)" | Defined in `tests/test_grid_anchor_claims.py` (excluded) and imported. | T:60–62 |
| "(C) 2.5–2.7: green on one condition … ν in e-notation" | e-notation required in the block (spec), design and task. | F:270; D:87–88; T:106–107 |
| "Any other UPPER_CASE path constant the stage check defines … also needs an EXEMPT entry" | Task 2.4 says so. | T:87–88 |
| Spec SUGGESTION "EDGE_MARGIN measurement"; maths SUGGESTION 1 | m = ceil(EDGE_MARGIN·N); n − lo ≥ m and (hi − 1) − n ≥ m; the scenario tests both edges. | P:183–186, P:260–261 |
| "Arena-failure pattern: name the log text" | `ARENA_FAILURE_PATTERNS`, exercised by a fixture log. | P:68–70; T:167–168 |
| "`boundary_pilot.distance` … state how it is called" | Stated for both windows. | P:299–301, P:313–315 |
| "Protected globs: list them in the test or spec … consider narrowing to the files the pilot reads, as #204 did" | Narrowed to the files the pilot reads or reuses, listed in the spec and held by the test; deleting a key is reported; no-edit of corpora checked on the PR diff. | P:404–414, P:429–432; D:287–295 |
| "`fine_runs.yaml`: add a content test" | Added to 3.7. | T:194–195 |
| "Probe decks on the A40: state that `VAL_C_PROBE` keeps `VAL_C`'s 12 GiB arena" | Stated. | P:58–59 |
| "Corpus-name rule … paths and run names, not file contents" | Stated. | P:53–55 |
| Maths SUGGESTION 3: "'4.15× lower than any deck run so far' is not literally true" (the production deck ran ν\* 0.01) | "4.15× below the validated and corpus value, and its f\*/ν\* is 36 against 8.7". | D:160–161 |
| Maths SUGGESTION 4: "'67.6 s at half the cells' is wrong" | "a third". | D:226 |
| Maths SUGGESTION 6: "The T3c cross-check is not like-for-like" | T3c's τ = 0.5 half-stroke graded by this rule is also reported. | P:307–309; T:175 |
| Maths SUGGESTION 2, 5 | Covered by the p_obs and window-completeness rows above. | — |

Note: `settling.py` is under `src/mosquito_cfd/force_surrogate/`, not `benchmarks/`; the protected
list says so (P:408).

**Maintainer approval (2026-12-10):** the proposal is approved after round 3 (`dbd108a`).
