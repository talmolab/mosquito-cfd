# Tasks: add-mosquito-reference-point

Each implementation task writes its tests first and runs them red, saying why each fails. A test
that is already green before the implementation is either a regression guard (say so) or does not
test the change (rewrite it). Then implement and run green. Mutation testing follows the repo
recipe: save the original bytes; mutate; run with `PYTHONDONTWRITEBYTECODE=1`; restore from the
saved bytes in a `finally`; never alongside another pytest run in the same tree.

Commit messages say "advances #201, #237, #79", never a closing keyword. One CHANGELOG entry per
PR, in its feature commit. Stop for the maintainer's approval before every push. PR dependencies
(design D9): 2a-i and 2a-ii are independent; 2b needs 2a-ii; 4.0 (its own PR) needs 2b; PR 3 needs
4.0 and #204's runs done.

## P. PR 1: proposal

- [x] P.1 `openspec validate add-mosquito-reference-point --strict` passes.
- [x] P.2 With the change committed (untracked deltas fail `test_boundary_docs`), these pass:
      `tests/test_grid_anchor_claims.py`, `tests/test_grid_anchor_tree.py`,
      `tests/test_boundary_docs.py`, `tests/test_live_spec_claims.py`, `tests/test_flight_scale*.py`.
- [x] P.3 /review-openspec. The Math & Physics reviewer recomputes every number in proposal.md,
      design.md and the deltas from the repo's functions and committed records. Reconcile in
      `review-reconciliation.md`.
- [x] P.4 Maintainer approval, then open PR 1.

## 1. PR 2a-i: ν\* reaches the deck (design D1)

- [x] 1.1 **Tests first** in `tests/test_force_surrogate_sweep.py`:
  - `render_inputs(..., nu_star=0.02774)` rewrites only the value token, with the module's
    deterministic formatter, keeping alignment and an inline comment. Red: no such parameter
    (TypeError).
  - Without `nu_star` the `ns.vel_visc_coef` line is byte-unchanged; a base lacking the key raises
    `ValueError` naming it only when `nu_star` is given. (The first half is a regression guard,
    green today; the second is red.)
  - `generate_sweep(nu_star=0.05)` writes `0.05` into every deck and the manifest (top level and
    per config), with `reynolds` at 0.05. Red: decks keep 0.115.
  - `generate_sweep` with `nu_star` in {0, −1, inf, nan}, run on (i) an output directory holding a
    stale deck and manifest and (ii) a path that does not exist, raises `ValueError`; (i) is
    byte-identical afterwards and (ii) was not created. Red for inf and nan, and for 0 and −1 on
    (i) and (ii): today they raise only after the prune and `mkdir`.
  - `test_default_nu_star_is_byte_neutral` over the three named base decks of the scenario. Red: no
    parameter.
- [x] 1.2 Implement in `sweep.py` (`render_inputs` does not bounds-check `nu_star`, like its other
      overrides; `generate_sweep` validates it before any prune or `mkdir`). Green.
      `test_committed_sweep_matches_regeneration` and
      `test_committed_fine_corpus_matches_regeneration` pass **unmodified** (`git diff` shows no
      change to them).
      Because `generate_sweep` now always writes ν\*, a base without `ns.vel_visc_coef` is
      refused: the synthetic `_LINT_BASE_DECK` gains the key. After /review-pr, `generate_sweep`
      renders and checks every deck and serialises and encodes the manifest and provenance before it
      creates or prunes the output directory, coerces
      ν\* to `float` once (rejecting `bool` and non-real values with `TypeError`) and refuses a
      ν\* that makes Re infinite; each refusal that could touch the output directory is tested
      on a stale directory (seeded with an orphan deck) and an absent one.
- [x] 1.3 Docstrings: the `sweep.py` module docstring (the CC-7 bullet and the "Only the
      swept/derived keys..." sentence), `render_inputs` and `generate_sweep`. The CC-7 resolution
      note in `docs/force_surrogate/roadmap.md` (L130–143) gets one sentence: since this change,
      `generate_sweep` writes its ν\* into every deck.
- [ ] 1.4 Mutation testing: the rewrite, the validation order (validate after prune), the
      pass-through branch, each validation clause. CHANGELOG. Full suite, ruff, `openspec validate
      --strict`, /review-pr, focused re-review of each fix commit, /pre-merge-check.

## 2. PR 2a-ii: reference point, table, guard (D2–D4)

Three commits, each green: (A) 2.1–2.2; (B) 2.3–2.4; (C) 2.5–2.7.

- [x] 2.1 **Tests first** for the guard exemption in `tests/test_grid_anchor_claims.py` and
      `tests/test_grid_anchor_tree.py`: cases (a)–(i) of the scenario "Only the generated frequency
      table may convert a deck frequency to hertz", plus the species and anchor cases, on temporary
      copies, with markers built by `_flight_scale_blocks.begin`/`end`. The violating sentences
      are defined in `tests/test_grid_anchor_claims.py` (excluded from the tree scan) and imported
      by `tests/test_grid_anchor_tree.py`, which the scan reads. Cases (d)–(h) are run twice,
      with and without the converted-frequency sentence, and assert the specific malformed-exemption
      message. State which are red: (d)–(h) (no malformed-exemption check exists) and a page holding
      the block (no exemption exists); (a)–(c) and (i) are regression guards, green today.
- [x] 2.2 Implement the exemption. Green. Commit (A) before any page holds the block.
      Notes: (i) was red, not green: without the split at the marker line the sentence and the
      marker form one unit, so the reported unit was not the sentence alone. Added beyond the
      list: two begin markers before one end; a marker that is not a whole line (malformed); a
      marker in a specification (malformed); a line next to a marker is scanned once.
- [x] 2.3 **Tests first** in `tests/test_flight_scale.py`:
  - the constants block has exactly the four names, each defined once, with the literal values
    21.33, 0.02774, 1.0 and 30.0 (an AST check);
  - the rounded matched point equals `MOSQUITO_REF_PHI_AMP_DEG`/`MOSQUITO_REF_NU_STAR`;
    `MOSQUITO_REF_F_STAR == VALIDATED_F_STAR`; `MOSQUITO_REF_PITCH_AMP_DEG` is a grid level;
  - k and Re_L at the deck values are within rel 1e-4 of the mosquito's;
  - the rounding helper returns the exact mismatch list: `[]` for the committed registry;
    `["MOSQUITO_REF_NU_STAR"]` with the registry's `frequency` ×1.1 (ν\* rounds to 0.02522);
    `["MOSQUITO_REF_PHI_AMP_DEG"]` with the registry's `stroke_amplitude` ×1.1 (φ₀ rounds to
    23.46, ν\* stays 0.02774);
  - in `tests/test_flight_scale_blocks.py`: the matched block renders the four deck values and the
    `proposed` sentence naming `add-mosquito-reference-point` (#201) with no link; the stage check
    passes at `proposed` with no `PREREGISTRATION.md`; `test_matched_block_carries_its_caveat`
    (line 158) asserts the new sentence instead of "#204", which the block no longer names.

  Red: the constants and the sentence are missing.
- [x] 2.4 Commit (B): the four constants with source comments (the α₀ comment points to the
      `reversal` block and states the η condition); their `MODULE_INPUTS` entries; the matched
      block's rendering of them (their first read, so the AST test's "every listed entry is read"
      holds); `PILOT_STAGE = "proposed"` and its entry in the AST test's exemption set (with any
      other UPPER_CASE constant the stage check defines, such as a pilot-directory path); `DRIFTS`
      entries {`matched`} for all four (no `frequency` block exists yet); `rewrite`. `git diff` on
      `constants.py` shows additions only.
      Notes: change 1's `test_no_constant_is_named_after_a_species` forbade the four names; by the
      maintainer's decision (2026-12-11) the `force-surrogate` delta now MODIFIES "Preliminary
      kinematic sweep grid" to exempt exactly those four, and the test lists them literally
      (design D2). The stage check (`stage_problems`, `PILOT_DIR`, `_STAGE_FILES`) and its
      mispairing tests landed here rather than in 2.6; the `registered`/`decided` sentences
      stay in 2.6. Mutation: 26 mutants of commit B killed.
- [x] 2.5 **Tests first** for `flight_scale.equivalent_frequency`: the exact matched point gives
      the registry frequency (rel 1e-12; an identity, kept as an algebra check); the known answers
      579.06, 139.68, 118.73, 160.63; ℓ = 0.99309 mm; the mosquito's maximum chord 0.92969 mm;
      factor 1.1411 (rel 1e-4); `ValueError` naming the argument for 0, −1, inf, nan. Red.
      Implement. Green.
- [x] 2.6 **Tests first** for the `frequency` block in `tests/test_flight_scale_blocks.py`:
  - `frequency` in `BLOCKS` and in `ALL` (line 27); `check` names `frequency` after a digit edit;
  - the `DRIFTS` sets of the spec: `MOSQUITO_REF_F_STAR` and `MOSQUITO_REF_NU_STAR` widened to
    {`matched`, `frequency`}; `frequency` added to `_P` users the spec lists (the SOURCED entries
    `frequency`, `arena_temperature`, `wing_length_R`, `wing_area_S`, `c_max`; CHORD,
    VALIDATED_NU_STAR, VALIDATED_F_STAR, the USSA constants, `_ABSOLUTE_ZERO_C`) and to every element
    of `PRELIM_GRID_FREQUENCY_FSTAR`, including the middle level (`_LEVEL` at line 366, today
    {`comparison`}); the CHORD scenario names {comparison, matched, frequency, headline} (test
    renamed to four blocks); the entries the spec says SHALL NOT name `frequency` are unchanged;
  - the derived-value list includes the `equivalent_frequency` outputs, ℓ, ν and the factor;
  - the block-content scenario, including its placement in the `###` section after
    `### A matched configuration` and ν in e-notation (`1.5842e-05`; "× 10⁻⁵" would make
    `test_every_rendered_decimal_is_derived_or_an_input[frequency]` read "1.5842");
  - the stage sentence at `registered` and at `decided`, each from a temporary
    `examples/mosquito_reference/` (a `PREREGISTRATION.md`; a report with an outcome), and the
    mispairing failures.

  Red. Implement the rendering; add the pointer sentence; run `rewrite`. Green. Read the rendered
  page and confirm each stated assumption.
- [x] 2.7 Docs, in commit (C):
  - **Tests first** for the roadmap scenario "The roadmap links to the table and converts no deck
    frequency": the "Sweep design" section links to the table; the frequency rule fires on no unit;
    the only hertz value is Bomphrey's measurement. Red (no link). Edit the roadmap (update any
    corrected-passage entry the guard keeps for that section). Green.
  - `docs/future-work.md` §1 (the sentence at L52–53 on f\* and the caveat at L64–65) points to the
    table and the reference point, in prose with no derived decimal; the "Low Re" table row (L121)
    says the reference point lies above the sweep's Re and that its resolution is being checked.
  - CHANGELOG, naming the guard's new exemption.
  Notes: ℓ comes from `flight_scale.deck_unit_length_m(match="mean"|"max")`; the block
  generates which maximum chord is longer; the `frequency` renderer and `derived_values` read
  constants as `fs.constants.X` (no local alias), so the AST input guard sees every read.
- [x] 2.8 Mutation testing: the rounding helper (digits, which constant is named), the
      `equivalent_frequency` formula (ℓ squared, the viscosity call, each guard), the exemption
      (marker match, file match, whole-line rule, each malformed case, rule scope), the DRIFTS
      render path, the stage check. Each mutant killed or shown equivalent with a reason.
      Result: commit A 23 mutants, commit B 26, commit C 33; every one killed (survivors of
      the first runs were closed by new tests: a line next to a marker is scanned once,
      `PILOT_DIR` pinned, row cells computed from their own values, the registry argument,
      the mosquito's maximum chord with `CHORD` changed).
      Review-fix commit: 23 mutants, every one killed. The fixes are text touching a marker
      fails closed, the real block's lines need the exemption, the decided stage needs
      `DECISION.md` and a known outcome, `equivalent_frequency` refuses bools, overflow and a
      non-finite result, and each row names f* and Hz in its own cells. Two mutants survived
      the first run, and new tests close them: a whitespace-only line next to a marker counts
      as blank, and the prose's f* follows `MOSQUITO_REF_F_STAR`.
      Re-review of that commit: `equivalent_frequency` refuses anything that is not a real
      number (strings and bytes had become accepted; numpy bools were never refused), and an
      unhashable or deeply nested report outcome raises `ValueError`. 4 mutants: 3 killed, 1
      equivalent (a separate numpy-bool clause, since `numbers.Real` excludes numpy bools;
      the clause was removed). Its re-review found Decimal untested, so a mutant that lists
      the refused types survived; Decimal, a numpy complex, a 0-d array and a float-only
      object were added, and that mutant is killed.
- [x] 2.9 `uv sync --frozen --group viz`, `uv run --frozen pytest -m "not gpu"` (Git Bash), ruff on
      CI's paths, `openspec validate --strict`; /review-pr, focused re-reviews, /pre-merge-check.
      Result: 6384 passed, 55 skipped; `flight_scale.py` and `constants.py` 100% covered;
      /review-pr found nothing blocking; three focused re-reviews of the fix commits converged.

## 3. PR 2b: pilot tooling, pre-registration and decks (no runs; D5–D7)

Three commits, each green: (A) 3.1; (B) 3.2–3.7; (C) 3.8.

- [x] 3.1 Commit (A). **Tests first**: the `PREREGISTRATION.md` constants block and the module agree
      both ways (add, remove, change on either side fail, naming the constant); the run and probe
      tables between the `mref-runs` markers equal the module's rendering (a one-digit edit fails);
      the stage check at `registered`. Red. Write the pre-registration (runs, probes, rule, constants, assumptions of
      D5; no deck frequency converted to hertz), the module's constants, and set
      `PILOT_STAGE = "registered"` with `rewrite`, in the same commit. Green.
      Notes: the run, probe and kinematics tables and `max_step_for` land here, because the
      pre-registration renders them; 3.2's committed `max_step` test lands with them, and its
      synthetic-table test in commit (B). A test also requires every rendered table row to be a
      row of the spec's "Pilot run matrix" tables. Red: `mosquito_reference` did not exist.
      `test_matched_block_names_the_proposal_without_a_link` now sets `proposed` itself, and
      `test_matched_block_carries_its_caveat` asserts the `registered` sentence.
- [x] 3.2 **Tests first**: the synthetic run table of the scenario "The run table is data"
      (f\* ≠ 1, a fourth grid, `max_step` 30800 and 11000, which three grids form the triple); the
      committed `max_step` values 35200, 9900, 4400, 440. Red. Implement the run and probe tables as
      data. Green.
      Notes: in `tests/test_mosquito_reference.py`. Red: commit (A)'s module had no deck,
      peak or outcome code (collection stopped at the first missing name). The bad-table cases
      found `n_cell(0.0)` raising `ZeroDivisionError` instead of naming the spacing; fixed.
- [x] 3.3 **Tests first** for decks, generated into temporary directories: declared keys (subset
      and presence); every value of the run and probe tables and each kinematics key (known answers,
      not recomputed by the module); probe decks differ from their run's deck only in `stop_time`
      and `max_step`; `UndeclaredKeyError`; `is_flapping_wing_deck` is True for all nine; the
      decided-box checker accepts them (its injectable form, on the temporary directory); no
      `s\d+_f\d+_p\d+` name, on an injected path list with a positive control; `decks --pilot-dir`
      on a temporary directory changes no tracked file outside it; the manifest's `wing_vertex`;
      `decks --check --pilot-dir` on the six stale copies of the spec, writing nothing. Red.
      Implement rendering, the manifest and `decks`. Green. (The boundary-table assertion on the
      committed decks is in 3.8.)
      Notes: in `tests/test_mosquito_reference_decks.py`, with `deck_rule_failures` and
      `is_flapping_wing_deck` imported from #204's `test_boundary_docs.py` (not copied) and a
      negative control (one box key moved is named). Red: no `decks` and no
      `scripts/mosquito_reference.py`. The manifest test found a probe's `host_class` written as
      its run's (`VAL_C_PROBE` as `a5000`); it is now the host the probe runs on, and the deck
      keeps its run's arena, as the spec says.
- [x] 3.4 **Tests first** for grading:
  - half-stroke windows and peaks: every case of "Half-stroke windows and peaks" (steps 5000–6999
    and 7000–8999; sign removed; near-equal peaks in each window; 79 versus 80 steps from each edge;
    the dedup spy; a repeated step 5500 and a missing step 6000 each inadmissible);
  - every known answer of "Known-answer triples give each outcome", including medium = fine, the
    triple (1.0, 1.5, 1.5625) at p_obs exactly 3.0, the predicate at p_obs 0.5 and 0.4999, and
    (1.0, 1.1, 1.125) → 0.0092593;
  - equality at the threshold;
  - the spy patched at `mosquito_reference.wing_grid_convergence_3grid`: 16 calls, argument order,
    r = 2.0, no safety factor;
  - the frame and force-reference test (F/18.595 for `mref`; |CF_chord| ≤ 1e-12·F);
  - `NOT_GRADED` for each case of its scenario, and the admissible clamped final step;
  - probe admissibility, each case of "Probe admissibility", the arena case from a fixture log
    holding AMReX's out-of-memory abort text.

  Red. Implement. Green.
  Notes: the outcome-only spy counts 8 calls (4 pairs × 2 kinematics); the 16 calls of the
  scenario (graded plus beat-1 pairs) are counted on the report, in
  `tests/test_mosquito_reference_report.py`. A window missing a step is named once per window,
  not once per component. The decks, peaks and outcome code was drafted before these tests;
  they were then run red against commit (A)'s module before going green.
- [x] 3.5 **Tests first**: the diagnostics list is written in the test from the spec requirement;
      each diagnostic field of the outcome mapping replaced by NaN, 0, 1e9 and −1 leaves the
      outcome unchanged; the layer known answers (Stokes 0.75/1.50/3.01 and 1.53/3.06/6.12;
      convective 0.75/1.49/2.99 and 0.84/1.68/3.36); the T3c-window diagnostic truncates at
      t < 1/f\* before calling `wing_grid_convergence_from_body_forces`, and T3c's τ = 0.5
      half-stroke is graded by the pilot's rule; the late half-strokes are the run's last two complete
      ones paired by stroke direction (7.5↔1.5, 7.0↔2.0 at 8 beats; "n/a" for a run too short, from
      the synthetic table); the hardware D uses the gh-04 rows with t < 0.1 and drops
      phase < `PHASE_START`; a NaN report writes `null` and renders "n/a". Red. Implement the
      report. Green.
      Notes: `boundary_pilot.distance` indexes `beats[beat - 1]`, so "the window's rows as the
      single frame of each list and `beat` = 2" is passed as `[rows, rows]` (beat 2's slot; no
      start-up rows dropped); the coarser grid is the box and the finer the reference. The
      run log's peak GPU memory is not parsed (no log line for it is established), so it is
      `null` ("n/a"). A NaN force makes every coefficient NaN without calling
      `reconstruct_wing_body_forces` (which refuses it), so the run is inadmissible as "a force
      value is not finite"; a frame error (a repeated step) is the run's reason. The table is
      read back with `float_precision="round_trip"` so the report regenerates byte for byte.
- [x] 3.6 **Tests first** for records and pins: `closure_problems_for` parity with
      `closure_problems()` on the boundary pilot, for the committed pins and each single pin
      removed in turn; the positive control (removing `wing_convergence:wing_grid_convergence_3grid`
      from this module's pins names it); empty on this module; fixture records accepted; a changed
      pinned body refused and then accepted with a `deviations.json` entry; each refusal of "Each
      refusal names its cause", including `python_minor`; `launch` refusals and the accepted safe
      start, with injected `runner`/`is_ancestor`; a `probe` record kind. Red. Implement
      `mosquito_reference_report.py` and `launch`/`record`. Green.
      Notes: `record_refusals` returns the reasons per record (each naming the field or pinned
      definition); a refused record's run is inadmissible with "record refused: ...". A probe
      record keeps the log's out-of-memory lines (`arena_failures`), which probe admissibility
      reads. The pins are the closure's fixed point (14 functions, 2 classes, 19 constants).
      Red: the report module did not exist (import error). Its pin section was drafted first;
      the rest after its tests.
- [x] 3.7 **Tests first**: `protected.json` against an injected `git ls-files -s` listing (match;
      a changed blob named; an added file under a protected glob named), and against the real tree
      while the change directory exists; `decision --check` on a fixture report passes, then fails
      after a one-character edit; `git check-attr eol` gives `lf` for
      `examples/mosquito_reference/LAUNCH` and `records/x.log` (red today: `unspecified`), and no
      tracked file there holds `\r`; a content test of the cluster workflow manifest (image digest,
      deck paths, non-preemptible priority, 36 h window), as #204 has for its R3 workflow. Red. Write `protected.json` by
      hand from `git ls-files -s` of the globs the test holds (spec; design D7); add the `.gitattributes` line and the
      cluster workflow manifest `examples/mosquito_reference/cluster/fine_runs.yaml`
      (non-preemptible, 36 h window). Green. Commit (B).
      Notes: the globs are matched with `:(glob)` pathspecs, so `*` does not cross `/` (79
      files). `fine_runs.yaml` holds both fine runs as parallel tasks, `high`, 36 h, retry limit
      5 with `maxDuration` 8 h (36 h since 4.0); the probes go through the standard
      single-config template (user, 2026-12-11). `cluster/argo/README.md` names it beside #204's
      R3 workflow; `deviations.json` is `[]`. Red: no `.gitattributes` rule (`unspecified`), no
      `deviations.json`, the README did not name the file.
- [x] 3.8 Commit (C), `git add`-ed before running `test_boundary_table_matches_every_flapping_wing_deck`:
      the nine decks and the manifest; the `docs/coordinate-convention.md` row (family "Mosquito
      reference pilot (decided box)") and the five sentences of design D8 (unless #204 has made
      them; if #204 merged first with its own wording, replace its sentences with the five and add
      "(decided box)" to its row), with the new test in `tests/test_boundary_docs.py` that every
      table row whose decks are not in the 72-deck predating list, and not in `STUDY_PATHS`, ends its
      family cell in "(decided box)", with a negative control and the converse (no predating row
      carries it); `decks --check` passes on the committed directory; the boundary-table
      assertion on the committed decks; the examples tree line in `openspec/project.md`; `README.md`
      (mirrors `examples/boundary_pilot/README.md`: Files table, freeze, a `deviations.json`
      example, the launch rule, the reused code, hosts and the cost of design D6, raw data on `Z:`;
      links to the flight-scale page and converts no deck frequency to hertz); CHANGELOG.
      Notes: #204 merged first (PR 1a #271) and wrote the five D8 sentences and its row
      "Production settling study (decided box)"; checked against origin/main, its wording is kept
      unchanged and only this change's row is added. The "(decided box)" test is not a
      duplicate: #204's `test_every_deck_is_listed_a_study_deck_or_uses_the_decided_box` checks
      the decks' values, and no test checked the family cell, so the test is kept whole
      (`decided_family_failures`, with a negative control and the converse). The pilot is not in
      `STUDY_PATHS`; its nine decks pass #204's rule as decided-box decks. Red: the table test
      failed once the decks were staged (no row named them), and the family test failed until
      the row was added. A test runs `decks --check` on the committed directory.
- [x] 3.9 Mutation testing on `mosquito_reference.py` and `mosquito_reference_report.py`: the
      floor; `≤` versus `<`; the monotone (strict), p_obs-band (inclusive) and phase-shift
      conditions; the interior-peak margin; the outcome precedence; `abs` in the peak; the window
      bounds; `round` in N; `max_step` rounding; the admissibility checks (`dt_min_interior`, stop
      time, finite CSV) and probe admissibility; the declared-key set; ν\* per kinematics; the
      manifest sha256; each refusal; the closure walk.
      Notes: 50 mutants over the two modules (all the items above, plus the CSV round-trip, the
      window-diagnostic beat, the T3c cut and the hardware window). The first run killed 46. Four
      survived and each got a test: `round` → `int` in N (a test with f* = 1.3, where
      1/(f*·dt) = 3076.92 gives N = 3077); the closure walk skipping pinned classes (no committed
      pin is reachable only through a class, so two throwaway modules stand in); a key pinned
      under the wrong kind (a function listed with the constants does not cover it); and the
      hardware window at t < 1 instead of t < 0.1 (a probe as long as VAL_C, changed at
      t = 0.125). The rerun killed all 50. The inside-checkout launch test now removes any run
      directory a broken refusal leaves behind.
- [ ] 3.10a Review fixes (/review-pr branch mode, 2026-12-11: REQUEST_CHANGES). Tests first,
      then: records hold the run's `wing.vertex` sha256 (after the run), `run_metadata` (the deck
      sha256 the solver read, the image, status and GPUs) and `orchestration`, and are refused
      when these are not the manifest's, when a cluster record has no `run_metadata`, or when the
      GPU model does not name the GPU as a whole word ("RTX A4000" passed as an A40); `launch`
      refuses a full run unless both gate probes (`launch_gate_probes`) are admissible from
      `--records-dir` and `--raw-dir` (the spec's "SHALL start only if"), a run directory that is
      not empty, and an edited deck; `report --raw-dir` reads a CSV only when it matches its
      record's `force_csv_sha256`; `record` writes nothing when the record would be refused; CLI
      errors are `refused:`/`error:` lines, not tracebacks; a repeated step on the raw path is
      named by the report, as on the table path; `n` is checked against `iStep`. User decision
      (2026-12-14): the report's selection functions are pinned (`PINNED_FUNCTIONS`, 14 of the
      report module and 3 of `boundary_pilot_report`; 8 constants), so an edit needs a
      `deviations.json` entry; `RECORD_FIELDS` names its types so the pin hashes as JSON. Gated
      cleanups before the freeze: `gci_threshold` (the report no longer re-implements it),
      `check_step_index`, the dead `GPU_MODELS` and the no-op `np.errstate` removed. Kept as the
      spec says: beat-to-beat D pairs beat 2 with beat 1 ("over the run's beats"). Not changed:
      the IAMReX label comes from the recording checkout's `build-args.env` (README says so).
      Mutation: 35 mutants of the fixes (each new refusal and launch check, the raw-CSV binding,
      the CLI exits, the probe gate in the report, the review's seven surviving report mutants,
      `check_step_index`, `launch_gate_probes`, `gci_threshold`); 34 killed at first, and the
      survivor (a bool counted as a number) got a test.
      Re-review of the fix commit (by reproduction): a cluster record with status `failed`
      passed the record check and the launch gate (now refused); the composition that passes
      refusals and rows to the pinned functions was unpinned (now `select_runs`, pinned with
      `read_table` and `observed_problems`; the CLI and `build_report` stay unpinned and the
      spec says so); malformed `run_metadata`, `launch.json`, records and CSVs raised instead of
      being refused; a gh-04 record could carry cluster fields; a reconstruction error hid a
      run's or probe's other reasons. All fixed with tests. Not changed: a bare image digest
      equal to the manifest's is accepted (the digest names the content).
      Mutation of these fixes: 15 mutants; 14 killed at first, and the survivor (a GPU entry
      that is not a name) got a test.
      Second re-review (by reproduction, all fail-closed): a record that is not an object, a
      raw CSV with a ragged row or text in `iStep`, list fields holding non-strings, and a bad
      `mref_forces.csv` still raised from the CLI; a cluster record could have an empty
      `orchestration`. All now refused by name, with tests; the spec names
      `probe_gate_problems` among the unpinned glue and says the GPUs must be a non-empty list.
      Mutation of these fixes: 10 mutants, all killed.
      Third re-review (by reproduction): no blocking. Fixed with tests: a header-only force CSV
      (a run stopped before its first force row) was refused as "not numeric" and is read
      again as a run with no steps; a bool force column, a blank `command` element, and a
      library `build_report` listing a non-object record as accepted; an empty
      `mref_forces.csv` now names the file; a full run's non-object record has a test; the
      spec lists the new refusal causes. Not changed (fail-closed, named later): a short CSV
      row, padded with NaN, is refused as a non-finite force; `read_table` checks columns, not
      types.
      Mutation of these fixes: 7 mutants, all killed.
      Fourth re-review (by reproduction): no blocking or important. A header-only probe was
      reported as "no force CSV"; it now says "the force CSV has no rows" (test; the mutant
      is killed). Not changed: `str.strip` keeps a zero-width space as a command word.
- [x] 3.10 Full suite, ruff, `openspec validate --strict`; /review-pr, focused re-reviews,
      /pre-merge-check (which also runs `git diff --name-only origin/main...HEAD` against the
      protected paths and checks the freeze). The PR description states the freeze that starts at
      its merge.
      Done 2026-12-14 on the tree with main (`33e7796`, #274) merged in: full suite 7109 passed,
      55 skipped; ruff clean on the CI paths; strict validation passes; no protected path in the
      diff; coverage 99% (gated module) and 97% (report module).

## 4. PR 3: runs and decision (only after #204 frees gh-04 and the maintainer's GPU go-ahead)

- [x] 4.0 Before any submit (own PR, 2026-12-17): `fine_runs.yaml` retry `maxDuration` 8 h -> 36 h,
      equal to the deadline, because Argo's `maxDuration` also ends the running attempt (#204's R3,
      2026-12-16); design D6 "Retry window". Test first: the workflow test asserts 36 h (red on
      8 h; the test also ties `maxDuration` to the deadline and refuses any `timeout` key); the
      YAML comment, the pilot README, `cluster/argo/README.md` and the CHANGELOG corrected. No
      frozen file changes, so no `deviations.json` entry. Its own PR, before PR 3: 4.2 launches
      from a commit that contains it.

- [ ] 4.1 Check that gh-04 is free (no #204 run active). Ask the maintainer for the GPU go-ahead,
      stating hosts, hours (design D6), the A40 window and the image digest.
- [ ] 4.2 `launch` from a clean checkout of a commit on `origin/main` that contains 4.0
      (`fine_runs.yaml` has `maxDuration: "36h"`; PR 2b's merge commit has 8 h and must not be
      used), and submit `fine_runs.yaml` from that same checkout; `launch.json` records that SHA.
      Run, in order, on the A40: `VAL_F_PROBE` and `MREF_F_PROBE` (check admissibility and
      memory), and `VAL_C_PROBE`. Start the six runs only if both fine probes are
      admissible. Check each run's admissibility as it finishes.
- [ ] 4.3 `record` each run and probe (under CI's Python minor). Copy raw run directories to `Z:`
      and check file count and CSV sha256 before deleting any local copy, with the maintainer's OK
      asked again. For each cluster workflow, save `argo get -o yaml <workflow>` right after the
      submit (before any cleanup removes the workflow object) and keep it beside its raw run
      directory on `Z:`; the records do not hash `fine_runs.yaml`, so this shows the `maxDuration`
      and `activeDeadlineSeconds` that ran.
- [ ] 4.4 In one commit (the stage check pairs the report with the stage): the records, the reduced
      coefficient table as CSV, `mref_report.json`, `DECISION.md` (no deck frequency converted to
      hertz), `PILOT_STAGE = "decided"` and `rewrite`, and `test_matched_block_carries_its_caveat`
      updated ("not been checked" is false at `decided`); tests: nine records accepted, the report
      regenerates from the committed table with `is_ancestor` injected, `decision --check`. Update the `docs/future-work.md` "Low Re" row with
      the outcome. Draft comments on #201, #237, #79 and #204 for approval.
- [ ] 4.5 Full suite, /review-pr, focused re-reviews, /pre-merge-check.

## 5. Archive

- [ ] 5.1 After PR 3 merges: `openspec archive add-mosquito-reference-point --yes` in a new
      worktree, `openspec validate --strict --specs`, remove `protected.json` and its test, archive
      PR. Draft any follow-up issue for approval before filing.
