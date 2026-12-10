# Tasks: add-mosquito-reference-point

Each implementation task writes its tests first, runs them red (and says why they fail), then
implements and runs them green. Mutation testing follows the repo recipe:
- save the original bytes;
- mutate;
- run with `PYTHONDONTWRITEBYTECODE=1`;
- restore from the saved bytes in a `finally`;
- never alongside another pytest run in the same tree.

Commit messages say "advances #201, #237, #79", never a closing keyword.

## P. PR 1: proposal

- [ ] P.1 `openspec validate add-mosquito-reference-point --strict` passes.
- [ ] P.2 The guard tests (`tests/test_grid_anchor_claims.py`, `tests/test_grid_anchor_tree.py`)
      and `tests/test_spec_claims*.py` pass with this change's deltas applied. They are scanned as
      effective spec text.
- [ ] P.3 /review-openspec. The Math & Physics reviewer recomputes every number in proposal.md,
      design.md and the deltas from the repo's functions and the committed records. The numbers
      include the constants, k, Re_L, Re_P, ℓ, ν, each Hz row, the ×1.1411 factor, the Stokes
      layer, the cell counts, the CFL numbers and the cost table. Reconcile in
      `review-reconciliation.md`.
- [ ] P.4 Maintainer approval, then open PR 1.

## 1. PR 2a: ν\* in the deck, the reference point, the table, the guard

- [ ] 1.1 **Tests first** in `tests/test_force_surrogate_sweep.py`:
  - `render_inputs` without `nu_star` leaves the `ns.vel_visc_coef` line byte-unchanged;
  - with `nu_star=0.02774` it rewrites only the value token, keeping alignment and an inline
    comment;
  - a base lacking the key raises `ValueError` naming it, only when `nu_star` is given;
  - `generate_sweep(nu_star=0.05)` writes `0.05` into every deck and the manifest (top level and
    per config), with `reynolds` at 0.05;
  - `generate_sweep` with `nu_star` in {0, −1, inf, nan} raises `ValueError` and writes no file
    (an empty output directory afterwards).

  Red: the parameter does not exist, and the deck keeps 0.115.
- [ ] 1.2 Implement in `sweep.py`. Green. The three byte-regeneration tests
      (`test_committed_sweep_matches_regeneration`, `test_committed_fine_corpus_matches_regeneration`,
      `test_pilot_decks_are_byte_reproducible_from_generate_sweep`) pass **unmodified**. Confirm
      with `git diff` that no test file in that set changed.
- [ ] 1.3 **Tests first** in `tests/test_flight_scale.py`:
  - the rounded matched point equals `MOSQUITO_REF_PHI_AMP_DEG`/`MOSQUITO_REF_NU_STAR`;
  - `MOSQUITO_REF_F_STAR == VALIDATED_F_STAR`, and `MOSQUITO_REF_PITCH_AMP_DEG` is a grid level;
  - k and Re_L at the deck values are within rel 1e-4 of the mosquito's;
  - with the registry's `frequency` ×1.1, the rounding test fails naming `MOSQUITO_REF_NU_STAR`
    (a helper that returns the mismatches, tested on both registries).

  Red: the constants are missing.
- [ ] 1.4 Add the four constants to `constants.py` with source comments (the α₀ comment points to
      the `reversal` block and states the η condition). Do not change any existing definition:
      `git diff` shows additions only. Green.
- [ ] 1.5 **Tests first** for `flight_scale.equivalent_frequency`:
  - the exact matched point gives the registry frequency (rel 1e-12);
  - known answers 579.06, 139.68, 118.73, 139.68, 160.63; ℓ = 0.99309 mm; factor 1.1411 (rel
    1e-4);
  - `ValueError` naming the argument for 0, −1, inf, nan.

  Red. Implement. Green.
- [ ] 1.6 **Tests first** for the `frequency` block in `tests/test_flight_scale_blocks.py`:
  - the block is listed in `BLOCKS`;
  - `check` names `frequency` after a digit edit;
  - the `DRIFTS` sets updated: CHORD names {comparison, matched, frequency, headline}, and
    `MOSQUITO_REF_NU_STAR` names {matched, frequency};
  - `MODULE_INPUTS` lists the four new constants;
  - the AST test passes;
  - every decimal in the block is a derived or sourced value.

  Red. Implement the rendering and the matched-block sentence. Run `rewrite` on the page. Green.
  Then read the rendered page and confirm each stated assumption (ℓ, T, ν, USSA 1976, the
  maximum-chord factor, the Reynolds-axis sentence).
- [ ] 1.7 **Tests first** for the guard exemption in `tests/test_grid_anchor_claims.py` and
      `tests/test_grid_anchor_tree.py`: cases (a)–(e) and the species-inside-the-block case of
      the scenario "Only the generated frequency table may convert a deck frequency to hertz",
      using temporary copies. Red: (a)–(e) and the exemption itself are not implemented, so the
      generated page fails. Implement. Green.
- [ ] 1.8 Roadmap "Sweep design": link to the table, with no value in hertz. Update any
      corrected-passage table entry the guard keeps for that section. CHANGELOG entry.
- [ ] 1.9 Mutation testing:
  - the `nu_star` rewrite, validation order (write-before-validate) and the pass-through branch;
  - the rounding helper (digits, which constant is named);
  - `equivalent_frequency` (ℓ squared, the viscosity call, each guard);
  - the guard exemption (marker match, file match, duplicate check, unterminated check, rule
    scope).

  Each mutant must be killed, or shown equivalent with a reason.
- [ ] 1.10 `uv sync --frozen --group viz`, then `uv run --frozen pytest -m "not gpu"` (Git Bash),
      ruff check and format on CI's paths, `openspec validate --strict`.
- [ ] 1.11 /review-pr, focused re-review of each fix commit, /pre-merge-check. Stop for approval
      before every push.

## 2. PR 2b: pilot tooling, pre-registration and decks (no runs)

- [ ] 2.1 **Tests first**: the `PREREGISTRATION.md` constants block and the module agree in both
      directions (add, remove and change on either side fail, naming the constant). Red. Write
      `examples/mosquito_reference/PREREGISTRATION.md` and the constants of
      `benchmarks/mosquito_reference.py`. Green.
- [ ] 2.2 **Tests first**: a synthetic run table (a third kinematics, a fourth grid) flows through
      deck generation and grading with no code change. Red. Implement the run table as data.
      Green.
- [ ] 2.3 **Tests first** for decks:
  - each deck's changed keys are a subset of the declared set, and every declared key is present;
  - an undeclared override raises `UndeclaredKeyError` naming it;
  - `ns.vel_visc_coef` is 0.02774 in `MREF_*` and 0.115 in `VAL_*`;
  - `amr.n_cell` per grid;
  - `max_step` = ceil(1.1·beats/f\*/dt);
  - the decided-box checker (`coordinate-convention`) accepts all six as new decks;
  - `decks --check` names exactly the changed file for a one-digit deck edit and for a manifest
    base-sha256 edit.

  Red. Implement rendering, the manifest and the script's `decks` subcommand. Green.
- [ ] 2.4 **Tests first** for grading:
  - per-beat peaks on a synthetic CSV (a peak on a boundary goes to the later beat);
  - the outcome known answers of the scenario (`RESOLVED`; the floor case; `UNDER_RESOLVED`
    naming the component; `INCONCLUSIVE`; fail with non-monotone together);
  - equality at the threshold passes;
  - `NOT_GRADED` for a short run, a non-finite CSV value, and an interior dt of half `fixed_dt`;
  - the triples come from `wing_grid_convergence_3grid` (a spy checks that it is called with
    r = 2 and the default safety factor).

  Red. Implement. Green.
- [ ] 2.5 **Tests first**: replacing every reported diagnostic with NaN leaves the outcome
      unchanged. Red where the diagnostics are not separated yet. Implement the report. Green.
- [ ] 2.6 **Tests first** for records and pins:
  - `closure_problems` on the module is empty;
  - fixture records made at the current tree are accepted;
  - a changed pinned function's body is refused, naming it, and accepted again with a
    `deviations.json` entry;
  - a record missing a field, or with an unknown deck sha256, is refused, naming it.

  Red. Implement `mosquito_reference_report.py` (records, `launch`, `record`). Green.
- [ ] 2.7 **Tests first**:
  - the protected-files test (no existing deck, corpus, boundary-pilot file, `run_metadata*.json`
    or named module in the change's diff);
  - `decision --check` on a fixture report (passes, then fails after a one-character edit).

  Red. Implement. Green.
- [ ] 2.8 Generate the six decks and the manifest. Write `README.md` (steps, hosts, the
      cost table from design D6, raw data on `Z:`). Add the deck-table row to
      `docs/coordinate-convention.md` with its test passing. CHANGELOG.
- [ ] 2.9 Mutation testing on `mosquito_reference.py`:
  - the floor;
  - `≤` versus `<`;
  - the monotone requirement;
  - beat cutting;
  - the admissibility checks;
  - the declared-key set;
  - the ν\* per kinematics;
  - `max_step` rounding.
- [ ] 2.10 Full suite, ruff, `openspec validate --strict`; /review-pr, focused re-reviews,
      /pre-merge-check. Stop for approval before every push. The freeze starts when this PR
      merges.

## 3. PR 3: runs and decision (only after #204 frees gh-04 and the maintainer's GPU go-ahead)

- [ ] 3.1 Ask the maintainer for the GPU go-ahead, stating hosts, hours (design D6) and the image
      digest.
- [ ] 3.2 Launch from a clean checkout of one commit on `origin/main`. Run, in order:
  - the fine-grid memory probe (`max_step = 20`) on the A40 for `VAL_F`;
  - the 400-step `VAL_C` hardware probe on the A40;
  - then the six runs.

  Check each run's admissibility as it finishes.
- [ ] 3.3 Record each run (`record`). Copy the raw run directories to `Z:` and check the file
      count and CSV sha256 before deleting any local copy, with the maintainer's OK asked again.
- [ ] 3.4 `report`, then `decision`. Update the page's matched-block sentence to name the outcome,
      through the generator. Comment on #201, #237, #79 and #204 (draft each for approval).
- [ ] 3.5 Full suite, /review-pr, focused re-reviews, /pre-merge-check. Stop for approval before
      every push.

## 4. Archive

- [ ] 4.1 After PR 3 merges: `openspec archive add-mosquito-reference-point --yes` in a new
      worktree, `openspec validate --strict --specs`, archive PR. Draft any follow-up issue for
      approval before filing.
