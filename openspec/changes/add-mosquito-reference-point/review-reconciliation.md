# Review reconciliation: add-mosquito-reference-point

## Round 1 (2026-12-10, proposal at `ac516e2`): verdict BLOCKED

Reviewers: 1 sonnet (spec), 2 opus (TDD), 3 skipped (no CI/Docker/dependency change), 4 sonnet
(docs), 5 sonnet (git), 6 opus (math & physics). All arithmetic was recomputed and VERIFIED. The
findings below are about the run plan, tests that cannot fail, and doc consistency. The three
largest were checked by hand against the repo (B1, B3 and B4 below) and hold.

**Maintainer decision (2026-12-10):** all six pilot runs use `ns.fixed_dt = 2.5e-4` (same dt on
every grid, fine CFL ≈ 0.27). The proposal's 5e-4 is dropped. Recompute the cost: roughly 17 h on
gh-04 and 26–31 h on the A40 (fine-corpus per-cell rate). `max_step` doubles.

Status: **none of the items below is reconciled yet.** Each needs an entry stating the fix and the
exact line where it now appears.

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
