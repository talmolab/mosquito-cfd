# Review reconciliation: add-settling-domain-check (round 1, 2026-11-30)

Reviewers:
- 1 Spec quality (sonnet);
- 2 TDD (opus);
- 3 CI/CD (skipped: no CI, Docker, dependency or packaging change at review time; the CI ruff-path
  edit came out of review 5);
- 4 Documentation (sonnet);
- 5 Git workflow (sonnet);
- 6 Math and physics (opus).

Each entry gives the finding (quoted), how it is addressed, and where the reviewer's mechanism now
appears. Findings raised by more than one reviewer are merged into one entry.

Three findings needed the user's decision, taken on 2026-11-30:
- the domain depth: z = 24 (entry P1);
- what row 3 does: wall-assisted settling keeps the 2-beat corpora (entry B1);
- adding `current_s45`: yes (entry P4).

## BLOCKING

**B1. The scenario contradicts rule row 3.** Raised by reviewers 1 (B1), 2 (B2) and 6 (B1).
- **Finding:** "'One large-domain run does not settle' has `current_s35` settling and `large_s35`
  not, and expects `keep_two_beat_corpora`. Row 3 … matches first and gives `stop` (anomaly)."
- **Addressed:**
  - Row 3 is now "wall-assisted → `keep_two_beat_corpora`", by the user's decision after review 6
    showed the case is physically expected.
  - The scenarios are rewritten with every run named.
  - New scenarios cover the row 3 versus row 4 precedence and the row 6 path.
- **Where:**
  - spec "The domain study's outcome follows the pre-registered rule": rule item 3 and the
    scenarios "Wall-assisted settling keeps the 2-beat corpora", "Wall-assisted takes precedence
    over a current-domain regeneration" and "Neither domain settles";
  - design D3, row 3 and "Why these rows";
  - tasks 6.1, "rows 3 and 4 both match, and row 3 wins".

**B2. The probe cannot go through `manifest_entry`.** Raised by reviewer 2 (B1).
- **Finding:** "`manifest_entry` searches only `runs` and `controls` and raises when it finds 0
  entries … `record_domain_run.py record --probe` would raise `ValueError`."
- **Addressed:** a temporary manifest view lists only the probe under `runs`. It is passed to the
  unchanged `build_run_record`. There is an end-to-end probe test.
- **Where:**
  - design D2 step 2, "the record step writes a temporary manifest view listing only the probe
    under `runs`, with `controls: ["C4"]`";
  - spec "Domain-study records are attested…": "For the probe, it SHALL use a manifest view
    listing only the probe under `runs`", plus the scenario "A probe record is built through the
    unchanged settling code";
  - tasks 5.1, "an end-to-end probe record".

**B3. CI never lints the new directory.** Raised by reviewers 5 (B1), 2 (I8) and 4.
- **Finding:** "`ci.yml` names its ruff paths explicitly, ending in `examples/settling_check/`. …
  add `examples/settling_check_domain/` to both ci.yml run lines … in the same commit as the
  first `generate_decks.py`."
- **Addressed:** exactly as the reviewer stated, including the timing that avoids ruff's E902.
- **Where:**
  - tasks 3.2, "In the same commit, add `examples/settling_check_domain/` to both ruff lines of
    `.github/workflows/ci.yml` (and their comment), and to `openspec/project.md`'s lint list and
    structure tree";
  - proposal Impact, "Changed".

**B4. `docs/future-work.md` targets something that does not exist.** Raised by reviewer 4.
- **Finding:** "There is no #204 section … the page also says … 'the issue links carry the status;
  this page doesn't duplicate it' … Edit that page only in PR 2, and only where a result changes
  a statement."
- **Addressed:** PR 1 no longer edits future-work. PR 2 replaces only the statements the result
  changes.
- **Where:** tasks 12.6, "Where the result changes a statement (lines ~87–88 and ~98), replace it
  with the answer and a link"; proposal Impact, "PR 2 also edits `docs/future-work.md` where the
  result changes a statement".

**B5. The spec states constant literals that no test pins.** Raised by reviewer 4.
- **Finding:** "Remove the constant values from the spec … or add a test that pins the spec's
  literals to the block."
- **Addressed:** the spec now names the constants without values. The values live in the
  `PREREGISTRATION.md` block, pinned to the module both ways.
- **Where:** spec "The domain study's constants and outcome table are pre-registered and pinned",
  which describes the constants block and says nothing of their values; tasks 2.1, "module ↔
  block, both ways".

## IMPORTANT: physics (reviewer 6)

**P1. The large domain would not discriminate.**
- **Finding:** "At constant front speed, 10 units takes 6.25–7.5 time units. That is beats
  7.2–8.6 of s55's 12 … exactly that window. … (i) Before pre-registering, run the wake-arrival
  metric on #192's existing coarse plotfiles on `Z:` (no new CFD) to measure the front speed.
  (ii) Size z from that measurement."
- **Addressed:** both (i) and (ii) were done.
  - The front was measured from #192's plotfiles: `s55` reaches 3.44 units at t = 2.61.
    Extrapolated, it reaches 10 units at beat 8.6–9.7 and 18 units at beat 15 or later.
  - The user chose z = 24, with the hinge 18 units up.
  - The measurement becomes a committed known-answer fixture.
- **Where:**
  - design Context, "Measured wake front", with the table;
  - design D5 values, "`large`: `prob_hi = 16 8 24`";
  - proposal "Why z = 24";
  - design D8, "Keep z = 16";
  - tasks 7.3;
  - spec scenario "The wake arrival has a known answer".

**P2. The swept-extent check fails in y.**
- **Finding:** "y is periodic, so 'inside' has no meaning there. … 'on the non-periodic axes x and
  z only, the `wing.vertex` markers rotated by `R = Rz(φ)Ry(α)` about the hinge, sampled over one
  beat including φ = ±φ_amp, plus `particle_inputs.radius` … A known-answer test asserts the
  current-s55 x margin is 0.028 ± 0.001.'"
- **Addressed:** adopted verbatim.
- **Where:** design D5 static check 6; spec scenario "The swept-extent check has a known answer".

**P3. The wake-arrival metric is not comparable across domains.**
- **Finding:** "A plane mean over 16×8 vs 8×4 dilutes the same jet 4× … use a footprint fixed
  relative to the hinge … and an integrated signed downward flux ∫min(w,0)dA rather than a mean
  … Missing known-answer test."
- **Addressed:** the metric is now the signed downward flux `Σ min(w,0)·dA` over a footprint
  relative to the hinge. Its threshold is relative to the run's own flux 0.94 below the hinge.
  It is measured at fixed depths, with a known-answer fixture.
- **Where:**
  - design D6, "Wake-front arrival";
  - design D3, the constants `WAKE_DEPTHS`, `WAKE_REF_DEPTH` and `WAKE_ARRIVAL_FRACTION`;
  - spec "reported", "the wake-front series and arrivals";
  - design D8, "Wake arrival as a plane mean of `|w|` … Rejected".

**P4. Row 4 mixes grids, and `s45` is confounded by run length.**
- **Finding:** "`S45_N_STAR` = 8 is a fine-grid N* from an 8-beat run … add a `current_s45`
  12-beat run (about 0.6 h)."
- **Addressed:** the user agreed. `current_s45_f100_p30` is added, `S45_N_STAR` is dropped, and
  row 4 is "every `current` run settles", with `n` the largest current `N*_run`.
- **Where:** proposal runs table; design D3 row 4; design D4 launch order; spec rule item 4.

**P5. The near-wing difference formula is wrong.**
- **Finding:** "`|u_A − u_ref| / u_ref` subtracts the scalar … Correct form:
  `‖u_A(x + Δ_hinge) − u_current(x)‖ / u_ref`."
- **Addressed:** adopted.
- **Where:** design D6, "Near-wing velocity difference"; spec "reported".

**P6 (suggestions adopted):**
- The upper wall is 1.5× farther away, not 2.5×: proposal Limitations.
- τ is used for phase: design Conventions.
- The beat-2 reading: design D6, "Pre-registered reading".
- The probe rate is an estimate: design D7, the compute table.
- The fine large-domain projection notes memory: design D6, "Whether it fits on one A40 is not
  established".
- `s55`'s clamped final step and `s35`'s unclamped one: design Context, "12-beat lengths".
- "unchanged to print precision, not bitwise": design D4, the C5 row.

## IMPORTANT: tests and tooling (reviewer 2)

**T1. The C5 message names a time, not a step.**
- **Finding:** "`compare_force_csv` reports '`{column} differs at time {t:g}`' … have `c5_control`
  add `round(t/DT)` to the message."
- **Addressed and where:**
  - design D4, C5 row: "A failure message names the step, `round(time/dt)`, and the time";
  - spec scenario "names step 10,000 and time 5";
  - tasks 4.1 mutation, "drop the step from the message".

**T2. Static checks mask each other.**
- **Finding:** "`geometry_guard.assert_hinge_at_span_root` already requires `hinge_x == x` … the
  mutation survives unless the test calls the offset check directly … whole-cell (0.0625),
  `n_cell` multiple (120), extent (`hinge_z = 1`)."
- **Addressed and where:**
  - design D5, "Each is its own function with its own message";
  - spec scenarios "A hinge moved without the wing fails the offset check" ("runs on it
    directly"), "A half-cell offset fails only the whole-cell check" and "A block-size mismatch
    fails only that check";
  - tasks 3.1, mutations of each check.

**T3. "Writes nothing" needs a test seam.**
- **Addressed and where:** design D5, "`build(repo)` returns the files without writing, and is the
  test seam"; spec scenario "the output directory stays empty".

**T4. The study-hash mutation may survive.**
- **Finding:** "an injected-runner test where `git status` is clean but `git show
  <start>:settling_domain.py` differs … a study gated file that does not exist at the launch
  commit is refused."
- **Addressed and where:** spec scenarios "A study file differing from the launch commit blocks
  the record" (an injected runner that reports a clean status) and "A study file absent at the
  launch commit blocks the record"; tasks 5.1.

**T5. "A large-domain run has no C3" has no task.**
- **Addressed and where:** spec scenario "A large-domain record carries a corpus difference, not
  C3"; tasks 5.1, "an end-to-end … `large` record, through `build_run_record`" and "a `large`
  record without `corpus_difference`" rejected.

**T6. `record` must exit 1, but `settling` raises.**
- **Addressed and where:** design D2 step 7; the spec's record-writer clause listing each failure;
  tasks 5.1, every listed case.

**T7. Task order: the record needs C5.** Also raised by reviewer 1 (I4).
- **Addressed and where:** tasks group 4 is now C5, titled "(before the record writer, which needs
  it)", and records are group 5.

**T8. `git check-ignore` needs `--no-index`.**
- **Addressed and where:** tasks 3.3, "`git check-ignore -q --no-index` (copy `_ignored` from
  `tests/test_settling_decks.py`)".

**T9. Box correspondence is proven only against a fake reader.**
- **Finding:** "The real selection rule is floor/ceil in `snapshot._region_bounds` … Add a test."
- **Addressed and where:** spec scenario "Translated boxes select the same cells" (the reader's
  region bounds, 48×32×24, index offset (32, 0, 112)); tasks 7.1, "uses the real
  `snapshot._region_bounds`".

**T10. Nothing checks that the field output exists.**
- **Addressed and where:**
  - design D2 step 5, the `field_output` block;
  - spec "a `field_output` block …" and the scenario "Missing pressure output blocks a record";
  - tasks 5.1.

**T11. Record-set equality is never enforced while the report is built.**
- **Finding:** "`check_precedence` enforces 'records equal the manifest' only once `DECISION.md`
  or `settling_report.json` exists … The study writes `domain_report.json`."
- **Addressed and where:** design D2, "whenever `domain_report.json` or `DECISION.md` exists"; the
  spec precedence clause and the scenario "A stray or missing record fails once a report exists";
  tasks 5.1 mutation.

**T12. `domain_report.json` inherits #192's labels.**
- **Addressed and where:** design D6, "keeps `build_settling_report`'s output under `settling`,
  labelled as #192's … adds the study's own `study_preregistration_sha256` and
  `study_constants`"; the spec report contents; tasks 8.1.

**T13. "Without `--field-root`" is undefined.**
- **Addressed and where:** design D6, "the field sections are carried byte-for-byte from the
  committed report, and every compared frame must have a 64-hex hash"; spec "reported"; tasks 8.1.

## IMPORTANT: spec quality (reviewer 1)

**S1. Unordered `N*_run` lists in scenarios.**
- **Addressed and where:** every outcome scenario names each run, for example "`N*_run` of 10 for
  `current_s35`, 7 for `current_s45` and 11 for `current_s55`".

**S2. SHALL clauses have no scenario.**
- **Addressed and where:** scenarios were added for:
  - the table pin;
  - the absent file;
  - deviation fields;
  - stray and missing records;
  - the probe record;
  - the field output;
  - the half-cell offset;
  - the block size;
  - the swept extent;
  - C4;
  - all three C5 coverages;
  - row precedence;
  - `null` and boundary noise;
  - a missing run;
  - the z-only readings;
  - a non-zero exit;
  - the figure cross-check;
  - the decision block.

  Requirement 1 was split into three requirements: pinning, attestation, and the figure and
  decision block.

**S3. Impact omits files.**
- **Addressed and where:** proposal Impact lists:
  - `settling_domain_report.py`, `settling_domain_figure.py` and the tests;
  - `.gitignore`, `ci.yml`, `project.md`, the field-surrogate roadmap and the CHANGELOG;
  - the `DECISION.md` pointer;
  - PR 2's future-work edit.

**S4. Probe timing is inconsistent.**
- **Addressed and where:** spec controls, "C1 SHALL be the first launch, and the probe the second";
  design D4, launch order.

**S5. The Given of the pinned-files scenario.**
- **Addressed and where:** spec scenario "A changed pinned file fails" ("**Given** #192's committed
  run records").

## IMPORTANT: git workflow (reviewer 5)

**G1. The tooling is first exercised after the freeze.**
- **Finding:** "State in tasks 11.2 that C1 is the shakedown. If C1 exposes a tooling bug, fix it
  through a new PR, re-pin, and **re-run C1** … no long run launches until C1's record
  validates."
- **Addressed and where:** design D2, "C1 is the shakedown"; tasks 11.2; spec "No long run SHALL
  launch until C1's record validates".

**G2. Pin an exact SHA.**
- **Addressed and where:** design D7, "Pinned commit"; tasks 10.4 and 11.1.

**G3. Freeze rule, and a smaller gated set.**
- **Finding:** "Split the diagnostics into a separate ungated module … Gate only the constants,
  the outcome rule, record validation and precedence."
- **Addressed and where:**
  - design D1, "Freeze rule";
  - design D2, "Gated files of this study", which keeps the gated set small, with
    `settling_domain_report.py` "**ungated**";
  - tasks 7 is titled "(`settling_domain_report.py`, ungated)".

**G4. The rule text and the code can drift.**
- **Finding:** "Add a test that parses the D3 table in PREREGISTRATION.md (or a machine-readable
  block) and asserts the row ordering and actions match … mutation: swap two rows."
- **Addressed and where:** spec "the outcome table … between `<!-- domain-rule:start -->` and
  `<!-- domain-rule:end -->`" and the scenario "A reordered rule fails the table test"; tasks
  2.1.

**G5. Archive timing.**
- **Addressed and where:** design D1, "PR 2 does not archive. **Archive** in a separate chore PR
  after PR 2"; the tasks PR 2 heading and 13.1.

**G6. Commit the proposal first.**
- **Addressed and where:** tasks 0.1.

**G7. Task 3 is too large.**
- **Addressed:** the code is split from the CI edit (3.2) and from the ignore rule (3.3). The
  generated decks and manifests stay in 3.2's commit with the generator, because a generator
  committed without its output fails the `--check` test. That commit is mechanical and is
  reviewed through `--check`.

## IMPORTANT: documentation (reviewer 4)

**D1. DRY: name a single narrative home.**
- **Addressed and where:**
  - design preamble, "`PREREGISTRATION.md` … becomes the single narrative home …; this design is
    the approved source it is written from";
  - the proposal is cut to a summary pointing to D3 and D4;
  - the spec keeps only the normative rows.

**D2. The README should list deltas from #192, not copy it.**
- **Addressed and where:** tasks 9.1, "list only its differences from #192's README" and "list
  only the differences from #192's" schemas.

**D3. Stale lines in the field-surrogate roadmap.**
- **Addressed and where:** tasks 9.2, lines ~157, ~222–224 and ~421–423.

**D4. `openspec/project.md` and the CI paths.**
- **Addressed and where:** tasks 3.2.

**D5. The force-surrogate roadmap and the fine README** ("after regeneration").
- **Addressed and where:** tasks 9.2, "Check `docs/force_surrogate/roadmap.md` and
  `examples/prelim_sweep_fine/README.md`".

**D6. The Why and What-changes sections are too long.**
- **Addressed and where:** the proposal Why is now 6 lines; Tooling, Delivery and Cost point to
  the design.

**D7. Reproducibility docs: schema deltas, the data location, what CI checks.**
- **Addressed and where:** tasks 9.1, every item.

**D8. Suggestions adopted:**
- the `DECISION.md` pointer placement: tasks 9.4;
- #206 dropped from the header;
- the correlation range no longer quoted.

## Not adopted

- **Reviewer 4: drop the rule table from design D3.** Kept until `PREREGISTRATION.md` exists
  (task 2.2), because the user approves the rule from this design. After task 2.2 the
  pre-registration is the narrative home, and its machine-readable table is pinned to the code
  (G4).

# Round 2 (2026-11-30)

Reviewers: 6 Math and physics (opus); a combined spec-quality and TDD reviewer (opus), who also
checked every round-1 entry. **Neither found anything BLOCKING.**

One finding needed the user's decision, taken on 2026-11-30: gate row 4 on the beat-12 domain
difference at 1% (R2-P3).

Round-1 entries were checked one by one: 0 MISSING, and 5 WEAKENED, which are fixed below.

## Physics (round 2)

**R2-P1. The extrapolated arrival ranges do not follow from the stated parameters.**
- **Finding:** "18 units: speed gives 11.25–13.8; the power law gives 11.2–17.3. That is beat ≈
  12.9 to ≈ 20, not '13.7–17, beat 15 or later' … pre-register what a fired 13.94 flag means for
  reading the outcome."
- **Addressed:**
  - The ranges are restated: 10 units at t 6.3–8.6 (beat 7.2–9.9); 18 units at beat ≈12.9–20;
    13.94 units at beat ≈10–15.
  - The 3.44 layer is excluded from the fit.
  - The flag's meaning is pre-registered.
- **Where:**
  - design Context, "What it shows";
  - design D3, "The wake flag";
  - proposal "Why z = 24";
  - new constant `WAKE_FLAG_DEPTH`.

**R2-P2. The "about 3 time units" lag is an inference.**
- **Addressed:** relabelled as a timing coincidence in one run, with the reviewer's numbers and
  counter-evidence.
- **Where:** design Context, "What it does not show".

**R2-P3. Row 4's rationale was false (a wall-made state is not the same as wall-made settling).**
- **Finding:** "Either gate row 4 on a pre-registered beat-12 domain difference, or remove that
  sentence and add the caveat to the action."
- **Addressed:** gated, by the user's decision, at `settling.SETTLED_TOLERANCE`. A failure falls to
  row 5. `confinement_biased` names the configurations.
- **Where:**
  - design D3 row 4 and "Row 4's gate";
  - spec rule item 4 and the scenario "A confinement-biased state moves the regeneration to the
    large domain";
  - tasks 6.1, the gate mutation.

**R2-P4. The z-only reading is not conditioned, and it says "lower wall".**
- **Addressed:** the reading is conditioned on the `s55` verdict being `domain_effect`, with a
  fourth text otherwise, and it now says "the z walls (the lower one, given the −z downwash)".
- **Where:** design D3, "z-only reading"; spec scenario "The z-only reading is conditioned on a
  domain effect".

**R2-P5. A fixed footprint biases deep arrivals late.**
- **Finding:** "Also report the full-plane downward flux."
- **Addressed:** a second series, `q_plane`, is added, and the flag fires on either series.
- **Where:** design D6, "Wake-front arrival"; spec "two wake-front series per depth"; tasks 7.1.

**R2-P6. The large-domain cost formula is ambiguous.**
- **Addressed:** it is now two alternative projections, ×k and ×12, pinned by a scenario at 1767.5
  and 4242.
- **Where:** design D6, "Cost"; spec scenario "Cost projections are labelled and use measured
  rates".

**R2-P7. The coarse `n` is not qualified for a fine regeneration.**
- **Addressed:** the fine-grid confirmation requirement is added, with projections at `n`,
  `n + 1` and `n + 2`.
- **Where:**
  - design D3, "The beat count `n` is a coarse-grid N*";
  - spec, the outcome requirement's last bullet, and the figure and decision requirement
    ("`DECISION.md` SHALL state the fine-grid confirmation requirement");
  - tasks 12.5.

**Suggestions adopted:**
- "confinement-assisted" replaces "wall-assisted";
- the beat-2 reading keeps the lower wall among the candidates;
- the compute figures are estimates, not bounds;
- the clamping wording is per configuration;
- the `wing_kinematics.py` path is corrected;
- the `zonly` upper wall is noted.

## Spec and TDD (round 2)

**R2-T1. C1 and the probe have no `field_output` expectation.**
- **Finding:** "If `validate_study_record` applies the `avg_pressure` check to every record, the C1
  shakedown fails."
- **Addressed:** the expectations are per kind. The counts are derived from the deck by the
  crossing rule, and C1 has no `avg_pressure` requirement.
- **Where:** design D2 step 5; spec "Field-output expectations" and the scenario "… blocks a
  long-run record, but not C1's"; tasks 5.1.

**R2-T2. The probe's corpus comparison carries no information.**
- **Addressed:** it is removed for the probe.
- **Where:** design D2 step 3; spec record writer, "for the probe, remove that result", and the
  probe scenario ("has neither `C3` nor `corpus_difference`").

**R2-T3. Nothing re-validates the probe in PR 2.**
- **Addressed:** `check_domain_settling.py` re-validates it before writing.
- **Where:** design D2; spec report requirement, first sentence; tasks 8.1.

**R2-T4. Set equality is not enforced before the first report** (round-1 T11, WEAKENED).
- **Addressed:** `require_complete=True` is always passed by the driver, before writing.
- **Where:** design D2, "Study precedence"; spec scenarios "A stray or missing record fails
  before a report is written" and "An incomplete study exits non-zero before writing".

**R2-T5. An unpinned literal, 13.9375** (round-1 B5, WEAKENED).
- **Addressed:** the `WAKE_FLAG_DEPTH` constant is pinned, and a test checks it is in
  `WAKE_DEPTHS`.
- **Where:** design D3 constants; tasks 2.1.

**R2-T6. The C4 scenario has no task** (round-1 S2, WEAKENED).
- **Where:** tasks 4.1, "the C4 scenario".

**R2-T7. The fixture location is inconsistent** (round-1 S3, WEAKENED).
- **Where:** proposal Impact, `tests/fixtures/settling_domain/`.

**R2-T8. The decision-block test exists only in PR 2.**
- **Where:** tasks 8.5, a tests-first synthetic `DECISION.md` with a mutation.

**R2-T9. `wake_flux_series` has no independent known answer.**
- **Addressed:**
  - an analytic field and a translation test;
  - the fixture is built (7.3) before its pin test (7.4);
  - the README states the self-consistency limit;
  - a contingency if the measurement does not reproduce.
- **Where:** spec scenario "The wake flux has an analytic known answer and follows the hinge";
  tasks 7.1, 7.3 and 7.4.

**R2-T10. The block-size scenario is underspecified.**
- **Where:** spec scenario "A block-size mismatch fails only that check" (centre and hinge at
  z = 4, `prob_hi = 8 4 7.5`, `n_cell = 64 32 60`).

**R2-T11. Outcome inputs omit `noise_target`.**
- **Where:** spec outcome requirement, inputs; design D3 inputs.

**R2-T12. Missing mutations.**
- **Where:** every task now lists its mutations: 2.1, 3.1 (checks 1–7 called directly), 5.1, 6.1,
  7.1, 7.4, 8.1, 8.3 and 8.5.

**Suggestions adopted:**
- `--probe` and the probe name in design D2;
- an explicit probe key set in the spec;
- the inner `settling.decision` labelled, and the duplicate six-run computation dropped;
- the depth wording in tasks 2.1;
- the manifest covered by the `--check` test (design D1).

**R2 WEAKENED D6 (the Why length):** Why is ten lines of bullets. That was accepted as clear
enough.

## Main merge, 2026-12-03 (not a review round)

`origin/main` (`73fda80`: #232, #236, #230/#231/#238 for #217, #239) was merged into the branch.
What landed was diffed against what this change relies on:

- Unchanged: `settling.py`, #192's `PREREGISTRATION.md` and `generate_decks.py`,
  `scripts/record_settling_run.py`, `dataset.py`, `extract_forces.py`, `metadata_capture.py`,
  `field_surrogate/`, `ci.yml`, `openspec/project.md`, and the corpus decks. The runs, rule,
  controls, constants and decks need no change.
- #187 changed `benchmarks/metadata.py`, which this study does not use: `settling.py` has its own
  porcelain-based dirty check, which already counts untracked files.
- #217 sourced *A. coluzzii* numbers without changing the corpus. The proposal's "Related" line
  and the kinematics limitation (proposal; tasks 2.2) now name #142 or a ν* deck parameter as
  the re-scoping trigger.
- `fix-mosquito-anchor-claims` (active) overlaps in six doc files and scans the tree with a
  guard. Design D1 gains a "Coexisting" paragraph; tasks 9.4 keeps the "total stroke" paragraph
  of #192's `DECISION.md`; task 10.3 runs that guard before pushing.
- The freeze rule (design D1, proposal "Parallel work", task 10.3) now names the corpus decks
  under `examples/prelim_sweep/inputs/`, which C1/C3 and the derived decks depend on.

No requirement or scenario changed.

### Wake-front table re-measured, 2026-12-03

The user asked to see the plotfiles behind the wake-front claim. Every frame of #192's three coarse
runs was re-read (161 per run), using the D3/D6 definition (50% of the last-beat mean flux at depth
0.94). The `s55` row is unchanged except 0.61 → 0.57 and 2.00 → 1.96. Its 3.44 arrival is still
t = 2.61, the value the spec scenario pins. `s45` moves to 1.75 / 4.30, and `s35` to 2.88 / 5.59.
The design's Context table and extrapolations are updated, and the ranges in round 2 above are
superseded. The design now also says that the wall is 4.0 units below the hinge (3.44 is the
deepest layer measured), and that at the end of beat 2 `s55`'s front is about 1.3 units above the
wall. No conclusion, constant or requirement changed.

### Wake-front figure added at the user's request, 2026-12-03

The user asked for the wake-front figure to be part of the PR. A new requirement ("The wake-front
evidence behind the domain depth is committed and reproducible", two scenarios) and tasks 7.3–7.5
add `scripts/make_wake_front_figure.py`, `examples/settling_check_domain/wake_front_192.json`, the
PNG and its sidecars. The JSON replaces the planned `tests/fixtures/settling_domain/` fixture as
the wake known answer, so the measured series live in one place. The user approved the proposal
with this addition.

## PR 1 code review (/review-pr, branch mode, 2026-12-04)

Five reviewers (code quality, testing, science, performance/build, behaviour) on `73fda80..c4720a9`.
No blocking code defect. One blocking test gap and the important items below were fixed in the
review-fix commit. Each guard added was mutation-checked (log in the PR description).

**Escalated to the user, not fixed here.** Every deck is periodic in y, the span, with period 4:
each wingtip is about one chord from the next periodic copy's root, and the large box doubles
that period, so a large-vs-current difference mixes the neighbour effect with confinement. The user
was told of this. **#247** (boundary model) and **#248** (corpus z slip walls vs the validated
demo's z outflow) were opened, with cross-references on #204, #192, #219, #40, #165, #220, #218,
#194, #211 and #222. The large-domain design waits for #247. The rest of PR 1 does not depend on it.

| finding (reviewer) | fix |
|---|---|
| Driver never computes d12 end to end (testing, BLOCKING) | `settling_domain.compute_outcome` (gated) loads the datasets, computes d12 and applies the rule; `tests/test_settling_domain_rule.py` drives it with the three real configs to rows 4, 5 and 1, checks the current run is the reference and each run's own stop time is used |
| Outcome inputs computed in ungated code (science) | moved into gated `compute_outcome`/`domain_d12`/`load_datasets`; the report module only calls it |
| d12 failure reason lost (quality, behaviour) | `domain_d12` returns `d12_errors`; `decide_domain_outcome` puts the reason into row 1 |
| Plotfile discovery re-implemented; `.old`/`.temp` dirs break counts (quality, behaviour) | `field_output` uses `field_surrogate.corpus.scan_plotfiles`; `scan_checkpoints` fullmatches `chk<digits>` |
| Field output checks counts, not steps; Header hash cannot identify a run (science, behaviour) | records hold `plotfile_steps`, `checkpoint_steps` and each plotfile's `Level_0/Cell_H` SHA-256; validation compares the step lists with the deck's and requires both hash maps on exactly those steps; `--field-root` refuses plotfiles whose steps or hashes differ from the record |
| Carried-hash guard fails open (behaviour) | `field_section_problems`: every long run needs a wake section with frames and a boolean flag, every domain pair a near-wing section with hashes on both sides |
| Driver reads fields before precedence; tracebacks (behaviour, quality) | `check_inputs` (precedence + every record re-validated) runs first; empty plotfile dirs, malformed committed report and bad JSON are one-line refusals |
| Records not re-validated against study rules at report time (science, behaviour) | `record_problems` runs both validators on every record and probe record |
| `measured_k` counts C1 (science) | long runs only, by manifest kind |
| Wake flag only for `large` (science) | `zonly` runs flagged too |
| Run dir under an ignored `runs/` refused at record time (behaviour) | accepted when git ignores it, as `launch` does; README and docstring say so |
| Precedence can raise on a non-string hash or a missing gated file (quality, behaviour) | both are named failures |
| Deck geometry declared three times (quality) | `DOMAINS` holds the geometry only; deck values and declared keys derive from it (decks byte-identical) |
| Swept-extent check ignores deviation (science) | refuses a non-zero `kinematics_deviation_amp` |
| `_within_tolerance` accepts bool (quality, science) | excluded |
| Private helpers imported across modules (quality) | `study_constants()` is public; report imports hoisted |
| Figure provenance `"unknown"` commit, no dirty state (quality) | figures use `get_git_info()` and refuse an unknown commit or a dirty tree |
| DECISION.md fine-grid and wake-flag statements untested (testing) | `decision_problems` requires both; tests added |
| Weak tests: z-independent wake field, probe counts, partial step list, infinities, noise target (testing) | z-dependent field; explicit probe steps `[0, 87, 174, 261, 348, 400]`; every #192 step against `wake_front_192.json`; `_json_safe` test; distinct noise targets |
| Probe `avg_pressure`, zonly C3 relabel untested (testing) | tests added |
| Records tests slow (performance) | the read-only `valid` fixture is built once per module |
| Fence with a language tag misread; legend warning (quality) | fixed |

**Deferred, with reasons.**
- `swept_margins` vectorisation and compact JSON (performance): correct as is, and small.
- Stale deck comments ("Domain: 8 x 4 x 8") in the large and zonly decks (science): the large-domain decks are redesigned after #247.
- Plotfile reads are full-grid. `read_field_snapshot` always builds the full covering grid. The extraction time (about 30–90 min over Z:, a reviewer's estimate) is noted in design D7.
- Recording the image digest from the container runtime (science): the command names the digest and the label comes from that digest; #245 tracks image-digest checking repo-wide.

### Re-review of the fix commit `f1a509f` (by reproduction, 2026-12-04)

No blocking finding. Fixed in the next commit, each new guard mutation-checked (7, all killed):

| finding | fix |
|---|---|
| Carried field sections are format-checked only: a stale or invented section passed, including its wake flag (fail-open) | `field_section_problems` takes the records: each wake section's frames must be exactly the record's plotfile steps with the record's `Header` hash per step, and each near-wing hash must be one its run's record holds |
| The figure scripts refused a dirty tree, which the documented results workflow always has at that point | they record `git_dirty` in `_run_metadata.json` and refuse only an unknown commit, like the report driver |
| `check_study_precedence` raised on `{"runs": 5}` and passed a list manifest | a manifest that is not an object of lists is a named failure |
| `decision_problems` fooled by negation ("No fine grid check") and run-name prefixes | requires the phrase "fine-grid confirmation"; run names match as whole words |
| Repeated times in a dataset would skew d12 silently | `domain_d12` records the configuration as an error, which stops the outcome naming it |

### Re-review of `ed0a208` (by reproduction, 2026-12-04)

No blocking finding. Fixed, with 5 more mutations, all killed:

| finding | fix |
|---|---|
| The `DECISION.md` keyword checks pass negations ("No fine-grid confirmation is needed", "has no wake flag"), and paths count as whole-word run names | Replaced by two block fields compared exactly: `fine_grid_confirmation` (`required` / `not needed`) and `wake_flags` (the flagged runs, or `none`). Prose outside the block no longer counts. The earlier row claiming the negation was fixed is withdrawn |
| A `null` manifest passed precedence, and `check_inputs` crashed in `record_problems` before the named failure could appear | A missing or non-object manifest is a named failure; `check_inputs` returns precedence's failures without reading records |
| Wake sections for runs not in the manifest were carried unchecked | named as "not a long run of the manifest" |
| Figure metadata on a dirty tree lacks the diff hash | `git_diff_hash` recorded; the committed wake-front metadata is re-rendered on a clean tree |

**Deferred:**
- The near-wing step sets are not required to equal `pair_frames` of the record's steps. Each hash must still be one its run's record holds, and the `--field-root` path recomputes them. The section is reported only.
- Wake `arrivals`/`flagged` are not recomputed from carried frames: the carried frames hold no flux values once the hashes are checked against the records, and recomputing needs `--field-root`.

### Re-review of `0f33380` (by reproduction, 2026-12-04)

All five claims were verified, with no blocking finding. Fixed, with 3 mutations, all killed: a manifest whose entries are not objects with a string `name`, or whose `runs` is empty, is now a named precedence failure. Before this, `{"runs": [5]}` passed precedence and then crashed `check_inputs` with a TypeError, which the driver caught and turned into a cryptic message. The domain figure's `git_diff_hash` is now tested.
