# Tasks: add-mosquito-reference-point

Each implementation task writes its tests first and runs them red, saying why each fails. A test
that is already green before the implementation is either a regression guard (say so) or does not
test the change (rewrite it). Then implement and run green. Mutation testing follows the repo
recipe: save the original bytes; mutate; run with `PYTHONDONTWRITEBYTECODE=1`; restore from the
saved bytes in a `finally`; never alongside another pytest run in the same tree.

Commit messages say "advances #201, #237, #79", never a closing keyword. One CHANGELOG entry per
PR, in its feature commit. Stop for the maintainer's approval before every push.

## P. PR 1: proposal

- [ ] P.1 `openspec validate add-mosquito-reference-point --strict` passes.
- [ ] P.2 With the change committed (untracked deltas fail `test_boundary_docs`), these pass:
      `tests/test_grid_anchor_claims.py`, `tests/test_grid_anchor_tree.py`,
      `tests/test_boundary_docs.py`, `tests/test_live_spec_claims.py`, `tests/test_flight_scale*.py`.
- [ ] P.3 /review-openspec. The Math & Physics reviewer recomputes every number in proposal.md,
      design.md and the deltas from the repo's functions and committed records. Reconcile in
      `review-reconciliation.md`.
- [ ] P.4 Maintainer approval, then open PR 1.

## 1. PR 2a-i: ν\* reaches the deck (design D1)

- [ ] 1.1 **Tests first** in `tests/test_force_surrogate_sweep.py`:
  - `render_inputs(..., nu_star=0.02774)` rewrites only the value token, keeping alignment and an
    inline comment. Red: no such parameter (TypeError).
  - Without `nu_star` the `ns.vel_visc_coef` line is byte-unchanged; a base lacking the key raises
    `ValueError` naming it only when `nu_star` is given. (The first half is a regression guard,
    green today; the second is red.)
  - `generate_sweep(nu_star=0.05)` writes `0.05` into every deck and the manifest (top level and
    per config), with `reynolds` at 0.05. Red: decks keep 0.115.
  - `generate_sweep` with `nu_star` in {0, −1, inf, nan}, run on (i) an output directory holding a
    stale deck and manifest and (ii) a path that does not exist, raises `ValueError`; (i) is
    byte-identical afterwards and (ii) was not created. Red for inf and nan, and for 0 and −1 on
    (i) and (ii): today they raise only after the prune and `mkdir`.
  - `test_default_nu_star_is_byte_neutral`, over every committed base deck. Red: no parameter.
- [ ] 1.2 Implement in `sweep.py`. Green. `test_committed_sweep_matches_regeneration` and
      `test_committed_fine_corpus_matches_regeneration` pass **unmodified** (`git diff` shows no
      change to them).
- [ ] 1.3 Docstrings: the `sweep.py` module docstring (the CC-7 bullet and the "Only the
      swept/derived keys..." sentence), `render_inputs` and `generate_sweep`. The CC-7 resolution
      note in `docs/force_surrogate/roadmap.md` gets one sentence: since this change,
      `generate_sweep` writes its ν\* into every deck.
- [ ] 1.4 Mutation testing: the rewrite, the validation order (validate after prune), the
      pass-through branch, each validation clause. CHANGELOG. Full suite, ruff, `openspec validate
      --strict`, /review-pr, focused re-review of each fix commit, /pre-merge-check.

## 2. PR 2a-ii: reference point, table, guard (D2–D4)

Commit order: 2.1–2.2 (guard) first; then 2.3–2.4 in one commit; then 2.5–2.8.

- [ ] 2.1 **Tests first** for the guard exemption in `tests/test_grid_anchor_claims.py` and
      `tests/test_grid_anchor_tree.py`: cases (a)–(i) of the scenario "Only the generated frequency
      table may convert a deck frequency to hertz", plus the species and anchor cases, on temporary
      copies. State which are red: (d)–(h) (no malformed-exemption check exists) and a page holding
      the block (no exemption exists); (a)–(c) and (i) are regression guards, green today.
- [ ] 2.2 Implement the exemption. Green. Commit before any page holds the block.
- [ ] 2.3 **Tests first** in `tests/test_flight_scale.py`:
  - the constants block has exactly the four names, each defined once, with the literal values
    21.33, 0.02774, 1.0 and 30.0 (an AST check);
  - the rounded matched point equals `MOSQUITO_REF_PHI_AMP_DEG`/`MOSQUITO_REF_NU_STAR`;
    `MOSQUITO_REF_F_STAR == VALIDATED_F_STAR`; `MOSQUITO_REF_PITCH_AMP_DEG` is a grid level;
  - k and Re_L at the deck values are within rel 1e-4 of the mosquito's;
  - the rounding helper returns the exact mismatch list: `[]` for the committed registry;
    `["MOSQUITO_REF_NU_STAR"]` with the registry's `frequency` ×1.1 (ν\* rounds to 0.02522);
    `["MOSQUITO_REF_PHI_AMP_DEG"]` with the registry's `stroke_amplitude` ×1.1 (φ₀ rounds to
    23.46, ν\* stays 0.02774).

  Red: the constants are missing.
- [ ] 2.4 Add the four constants with source comments (the α₀ comment points to the `reversal`
      block and states the η condition), their `MODULE_INPUTS` entries and their `DRIFTS` entries
      with the sets of the spec, in one commit. `git diff` on `constants.py` shows additions only.
- [ ] 2.5 **Tests first** for `flight_scale.equivalent_frequency`: the exact matched point gives
      the registry frequency (rel 1e-12; an identity, kept as an algebra check); the known answers
      579.06, 139.68, 118.73, 160.63; ℓ = 0.99309 mm; the mosquito's maximum chord 0.92969 mm;
      factor 1.1411 (rel 1e-4); `ValueError` naming the argument for 0, −1, inf, nan. Red.
      Implement. Green.
- [ ] 2.6 **Tests first** for the `frequency` block in `tests/test_flight_scale_blocks.py`:
      `frequency` in `BLOCKS` and in `ALL` (line 27); `check` names `frequency` after a digit edit;
      the CHORD drift names {comparison, matched, frequency, headline} (test renamed to four
      blocks); every drift that moves the matched point, ℓ or ν names `frequency`; the AST test
      passes with `PILOT_STAGE` in the exemption set; the derived-value list includes the
      `equivalent_frequency` outputs, ℓ, ν and the factor; the block-content scenario; the
      stage scenario with `PILOT_STAGE = "proposed"`. Red. Implement the rendering and the
      matched-block sentence; run `rewrite`. Green. Read the rendered page and confirm each stated
      assumption.
- [ ] 2.7 Docs: the roadmap's "Sweep design" links to the table (no value in hertz; update any
      corrected-passage entry the guard keeps for that section); `docs/future-work.md` §1 (the
      sentence at L52–53 on f\* and the caveat at L64–65) points to the table and the reference
      point, in prose with no derived decimal; the "Low Re" table row (L121; round 1 said L119)
      says the reference point lies above the sweep's Re and that its resolution is being checked.
      CHANGELOG.
- [ ] 2.8 Mutation testing: the rounding helper (digits, which constant is named), the
      `equivalent_frequency` formula (ℓ squared, the viscosity call, each guard), the exemption
      (marker match, file match, whole-line rule, each malformed case, rule scope), the DRIFTS
      render path, the stage check. Each mutant killed or shown equivalent with a reason.
- [ ] 2.9 `uv sync --frozen --group viz`, `uv run --frozen pytest -m "not gpu"` (Git Bash), ruff on
      CI's paths, `openspec validate --strict`; /review-pr, focused re-reviews, /pre-merge-check.

## 3. PR 2b: pilot tooling, pre-registration and decks (no runs; D5–D7)

- [ ] 3.1 **Tests first**: the `PREREGISTRATION.md` constants block and the module agree both
      ways (add, remove, change on either side fail, naming the constant). Red. Write the
      pre-registration (runs, rule, constants, assumptions of D5) and the module's constants.
      Green.
- [ ] 3.2 **Tests first**: the synthetic run table of the scenario "The run table is data"
      (f\* ≠ 1, a fourth grid, `max_step` 30800 and 11000, which three grids form the triple). Red.
      Implement the run table as data. Green.
- [ ] 3.3 **Tests first** for decks: declared keys (subset and presence); every value of the
      run-matrix table and each kinematics key (known answers, not recomputed by the module);
      `UndeclaredKeyError`; `is_flapping_wing_deck` is True for all six; the decided-box checker
      and the boundary table accept them; no `s\d+_f\d+_p\d+` name; `decks --check --pilot-dir` on
      the six stale copies of the spec, writing nothing. Red. Implement rendering, the manifest and
      `decks`. Green.
- [ ] 3.4 **Tests first** for grading:
  - per-beat peaks (boundary peak to the later beat; a negative swing larger than the positive one;
    duplicate t = 0 rows);
  - every known answer of "Known-answer triples give each outcome", including (1.0, 1.1, 1.125) →
    0.0092593;
  - equality at the threshold;
  - the spy patched at `mosquito_reference.wing_grid_convergence_3grid`: 8 calls, argument order,
    r = 2.0, no safety factor;
  - the frame and force-reference test;
  - `NOT_GRADED` for each case of its scenario, and the admissible clamped final step.

  Red. Implement. Green.
- [ ] 3.5 **Tests first**: the diagnostics list is written in the test from the spec requirement;
      each replaced by NaN, 0, 1e9, −1 and deleted leaves the outcome unchanged; a NaN report writes
      `null` and renders "n/a". Red. Implement the report. Green.
- [ ] 3.6 **Tests first** for records and pins: `closure_problems_for` parity with
      `closure_problems()` on the boundary pilot (committed pins, and one removed); the positive
      control on this module; empty on this module; fixture records accepted; a changed pinned body
      refused and then accepted with a `deviations.json` entry; each refusal of "Each refusal names
      its cause"; `launch` refusals with injected `runner`/`is_ancestor`; a `probe` record kind.
      Red. Implement `mosquito_reference_report.py` and `launch`/`record`. Green.
- [ ] 3.7 **Tests first**: `protected.json` matches the tree, with the positive control;
      `decision --check` on a fixture report passes, then fails after a one-character edit;
      `git check-attr eol` gives `lf` under the pilot directory. Red. Implement; add the
      `.gitattributes` line. Green.
- [ ] 3.8 In ONE commit, `git add`-ed before running `test_boundary_table_matches_every_flapping_wing_deck`:
      the six decks, the manifest, the `docs/coordinate-convention.md` row (family "Mosquito
      reference pilot (decided box)") with the four scoped sentences of design D8 (unless #204 has
      already merged them), and `README.md`. The README mirrors `examples/boundary_pilot/README.md`:
      Files table, freeze, a `deviations.json` example, the launch rule, the reused code, hosts and
      the cost of design D6, raw data on `Z:`. Also commit the A40 workflow manifest (non-preemptible,
      36 h window) and set `PILOT_STAGE = "registered"` with `rewrite`.
- [ ] 3.9 Mutation testing on `mosquito_reference.py` and `mosquito_reference_report.py`: the
      floor; `≤` versus `<`; the monotone, p_obs-band and phase-shift conditions; the outcome
      precedence; `abs` in the peak; beat cutting; `/f*`; `max_step` rounding; the admissibility
      checks (`dt_min_interior`, stop time, finite CSV); the declared-key set; ν\* per kinematics;
      the manifest sha256; each refusal; the closure walk.
- [ ] 3.10 Full suite, ruff, `openspec validate --strict`; /review-pr, focused re-reviews,
      /pre-merge-check (which also runs `git diff --name-only origin/main...HEAD` against the
      protected paths). The PR description states the freeze that starts at its merge.

## 4. PR 3: runs and decision (only after #204 frees gh-04 and the maintainer's GPU go-ahead)

- [ ] 4.1 Check that gh-04 is free (no #204 run active). Ask the maintainer for the GPU go-ahead,
      stating hosts, hours (design D6), the A40 window and the image digest.
- [ ] 4.2 `launch` from a clean checkout of PR 2b's merge commit on `origin/main`; `launch.json`
      records that SHA. Run, in order: the one-beat `VAL_F` probe on the A40 (check admissibility
      and memory); the 400-step `VAL_C` probe on the A40; then the six runs. Check each run's
      admissibility as it finishes.
- [ ] 4.3 `record` each run and probe. Copy raw run directories to `Z:` and check file count and
      CSV sha256 before deleting any local copy, with the maintainer's OK asked again.
- [ ] 4.4 Commit the records, a reduced coefficient table, `mref_report.json` and `DECISION.md`;
      tests: six records accepted, the report regenerates from the committed table, `decision
      --check`. Set `PILOT_STAGE = "decided"` and `rewrite`. Draft comments on #201, #237, #79 and
      #204 for approval.
- [ ] 4.5 Full suite, /review-pr, focused re-reviews, /pre-merge-check.

## 5. Archive

- [ ] 5.1 After PR 3 merges: `openspec archive add-mosquito-reference-point --yes` in a new
      worktree, `openspec validate --strict --specs`, archive PR. Draft any follow-up issue for
      approval before filing.
