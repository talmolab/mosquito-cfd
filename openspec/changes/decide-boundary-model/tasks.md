# Tasks: decide-boundary-model

## How these tasks run

**TDD.** Each code task names the spec scenarios its tests implement. Write the tests first, run
them, and see them fail for the stated reason. Commit each test together with its implementation,
so every commit is green.

**Mutation checks.**
- Mutate the guard, confirm that a test fails, then restore the file from saved bytes.
- Run with `PYTHONDONTWRITEBYTECODE=1`, and never alongside another run.
- List the results (killed or survived) in the PR body.
- Mutation runs are local, on Windows and WSL. They are not part of CI.

**Checks before each PR:**
- `uv run pytest -v -m "not gpu"`
- `uv run ruff check` and `uv run ruff format --check` on the CI paths
- `openspec validate decide-boundary-model --strict`
- `uv run python scripts/boundary_pilot.py decks --check`, locally on Windows and on WSL/Linux

**Tests that touch git** inject `runner=`, because CI's checkout is shallow.

**Commit messages** are short and neutral, use "advances #247/#248", and end with the
Co-Authored-By line.

**Every CFD launch needs the user's go-ahead.**

## PR 0: proposal

- [ ] 0.1 Rebase on origin/main, then commit the change directory:
  `docs(openspec): propose decide-boundary-model (advances #247, #248)`. Run
  `openspec validate --strict`, then open PR 0.

## PR 1a: tooling, pre-registration, decks (one commit per group)

### 1. Pre-registration and constants

- [ ] 1.0 **Test first: "Effective spec of an added capability".** Then extend
  `tests/_spec_claims.effective_spec` so that a capability with no live `spec.md`, which an
  active change ADDs to, is treated as an empty live spec.
- [ ] 1.1 **Test first: "Constants agree".**
  - The test reads the effective spec.
  - It uses a table-row parser and a `boundary-constants` block parser, both in the pilot module.
  - Every source must yield all 14 names.
  - Mutations: edit each source alone, delete a constant from each, and empty a parse.
- [ ] 1.2 Write `examples/boundary_pilot/PREREGISTRATION.md`. It is the frozen copy of:
  - the constants block;
  - the box table;
  - the metric, verdict and decision rules;
  - the controls and the fallback;
  - the pin lists and the deviation rule;
  - the launch rules.
- [ ] 1.3 Add the constants to `boundary_pilot.py`.

### 2. Boxes, gate, decks, manifest (one commit, because 2.1's deck tests need the decks from 2.6)

- [ ] 2.1 **Tests first:**
  - "Box geometry is consistent"
  - "Factor boxes change one axis"
  - "Reference margins"
  - "The current boxes match the committed decks"
- [ ] 2.2 **Tests first:**
  - "Posing matches hand-computed poses"
  - "All boxes pass with recorded margins"
  - "Gate boundary and refusal"
  - "Periodic faces are not gated"
  - plus: the reversal phases are among the sampled phases, and there are at least 2,000 per beat.
- [ ] 2.3 **Tests first:**
  - "Only declared keys differ"
  - "C3 differs from CUR_WALL only in max_grid_size"
  - "An undeclared difference is refused"
  - "Regeneration is byte-identical and LF"
  - "Pinned files are untouched"
  - plus a manifest test: each deck's sha256 equals its file bytes, cells equal the product of
    `n_cell`, and margins are rounded to 1e-6.
- [ ] 2.4 Implement in `boundary_pilot.py`:
  - the boxes;
  - the gate, using signed margins and `benchmarks/wing_kinematics.py` (no new rotation code);
  - the renderer;
  - `fallback_box`.
- [ ] 2.5 **Test first: "Fallback box"** (all ten boxes).
- [ ] 2.6 Implement `scripts/boundary_pilot.py decks [--check] [--fallback]`. Then:
  - generate and commit `examples/boundary_pilot/decks/` (20 decks plus 2 C3 decks);
  - generate and commit `pilot_manifest.json`, including the C2 pin and `protected_files`;
  - add the `.gitattributes` line `examples/boundary_pilot/** eol=lf` after the binary rules.
    Then run `git add --renormalize examples/boundary_pilot`, and confirm with
    `git ls-files --eol examples/boundary_pilot` that every text file is `i/lf`.
- [ ] 2.7 **Test first: "C2 reference is pinned and de-duplicated".**
- [ ] 2.8 Mutation checks:
  - the gate comparison (exactly 2·dx);
  - the periodic-axis exemption;
  - the key whitelist and the C3-only key;
  - the `max_step` formula, including removing the rounding;
  - each `protected_files` entry.

### 3. Coefficients, metric, verdicts, decision

- [ ] 3.1 **Tests first:**
  - "Coefficient parity with the corpus"
  - "Identical runs have zero distance"
  - "A known offset"
  - "Beat-1 start-up rows are excluded before the peak"
  - "Inadmissible runs"
  - "The van Veen shift uses beat 1 only"
  - "A zero peak"
- [ ] 3.2 **Tests first:**
  - "Measured inflation factor"
  - "The R3 distance uses R's peak"
  - "Measured K for the van Veen terms"
  - "Error budget"
  - "Exact boundaries"
  - "Verdict boundaries at the real threshold"
  - "Thresholds map to coefficients"
  - "van Veen shift alone decides"
  - "Non-finite values and reported adequacy"
- [ ] 3.3 **Tests first:**
  - "Every stop and branch"
  - "All 18 production boxes"
  - "Confirmation fails or is declined"
  - "Matching under the fallback"
  - "C1 over the corpus prefix"
  - "C1 failure stops the pilot"
  - "C4 gates the use of R3"
- [ ] 3.4 Implement:
  - the config builder;
  - coefficients through `_extract_config`, `drop_clamped_rows` and `_split_beats`, with
    inadmissibility;
  - D and S (a beat-1 temporary CSV);
  - `d1`, `d2`, the pooled ρ, K with its reason order and bounds, and the C4 pass rule;
  - ε\*, adequacy and verdicts;
  - `decide`, including the fallback matching.
- [ ] 3.5 Mutation checks:
  - each comparison;
  - `PHASE_START` dropped on one side only, or dropped after the peak;
  - the beat-1 van Veen cut;
  - NaN handling;
  - the τ mapping;
  - `EPS_INFLATION` and `D_noise` in ε\*;
  - each K rule and the reason order, `K_MIN`, `K_MAX`, and the absolute noise floor;
  - pooling over beats 2–4;
  - the C4 pass limit;
  - the flag's τ mapping;
  - `d2` normalised by R2's peak instead of R's;
  - the stop order;
  - the per-axis order;
  - inconclusive treated as matters;
  - the already-run match (all eight);
  - the fallback-to-confirmed choice;
  - the ε\*_vv terms;
  - the swap of the q → τ mapping;
  - `PHASE_START` dropped in every beat;
  - the 0.1 flag factor;
  - the defaulted test.

### 4. Launch, records, report, figure (`boundary_pilot_report.py`, not gated)

- [ ] 4.1 **Tests first:**
  - "Launch refusals"
  - "Record field completeness"
  - "Refusals"
  - "Pin closure"
  - "A cluster-run record"
  - "A probe record"
  - "Report regenerates" (fixtures in `tests/fixtures/boundary_pilot/`)
  - "Table and raw CSVs disagree"
  - "C2 failure withholds the validation statement only"
  - "Flags"
  - "Figure sidecars"
- [ ] 4.2 Implement these subcommands: `launch` (records directory outside the repository),
  `record`, `table`, `report` and `figure`. The function pins hash `ast.dump` of each entry in `PINNED_FUNCTIONS`.
- [ ] 4.2a **Tests first:** the force-surrogate scenarios "Default is unchanged", "Overrides are
  passed and recorded" and "The template passes the parameter". Then add `--solver-args` to
  `run_one_config.py` and a `solver-args` parameter to
  `cluster/argo/workflow-templates/force-surrogate-single-config.yaml`. The existing
  run_one_config tests must pass unchanged.
- [ ] 4.3 Mutation checks on:
  - every refusal branch;
  - every launch check, including the first-`start_commit` rule;
  - removing a pinned function or constant;
  - deleting a `protected_files` entry.

### 5. PR 1a wrap-up

- [ ] 5.1 Write `examples/boundary_pilot/README.md`. It covers:
  - the steps;
  - generated versus authored files;
  - a link to the spec for the schemas;
  - the probe override;
  - the records directory outside the checkout;
  - the raw-data path pattern.
- [ ] 5.2 Run the checks.
- [ ] 5.3 Reconcile the implementation with the proposal and design. Record any deviation as
  `### Why N instead of M?` here.
- [ ] 5.4 Run `/pre-merge-check`, then open PR 1a. State in the body that the gated files are frozen
  at merge.

## PR 1b: doc truth fixes (independent of 1a)

Open PR 1b when it is ready, and rebase it as #242 and #243 land. If it is still open when PR 2 is
ready, stack PR 2 on it, then retarget PR 2 to main after PR 1b merges.

**#204 sequencing.** #204 edits `examples/prelim_sweep_fine/README.md`. Whichever merges second
rebases onto the other. Neither change edits the other's protected files.

- [ ] 6.1 **Tests first** (`tests/test_boundary_docs.py`):
  - "The retired term is absent from live docs, effective specs and tests";
  - "Canonical section and links".
  These tests are committed with 6.2–6.4.
- [ ] 6.2 Rename and expand `## Simulation deck mapping` in `docs/coordinate-convention.md` into
  `## Boundary model`, with the content the spec names.
- [ ] 6.3 Add the links to `RESULTS.md` (its BC table becomes one sentence and the link), both
  corpus READMEs, `docs/aerodynamics_validation/roadmap.md` and `openspec/project.md`.
  The links go where the spec says: next to the existing convention links in the READMEs, in the
  roadmap's T2a row, and under RESULTS' `### Boundary Conditions` heading.
- [ ] 6.4 In `tests/test_new_convention_deck_and_docs.py`:
  - rename `test_deck_infinite_span_periodic` to `test_deck_y_periodic_span`;
  - reword the module docstring (line 4) and the function docstring.
  The assertions do not change.
- [ ] 6.5 Add the `docs/CHANGELOG.md` entry as the last commit. Run the checks and
  `/pre-merge-check`, then open PR 1b. Either it merges before PR 2, or PR 2 is stacked on it.
  A stacked PR 2's CI runs against the PR 1b branch, and PR 2 is retargeted to main after PR 1b
  merges. PR 2's changelog entry is rebased after PR 1b's lands.

## Between PRs: runs (each step needs the user's go-ahead)

- [ ] 7.1 On gh-04, set up a clean checkout of main that contains PR 1a. Pull the image by digest
  and check that its IAMReX label matches `docker/build-args.env`. Use a records directory outside
  the checkout.
- [ ] 7.1a Cluster path for R3 and the C4 probe:
  1. From a clean launch checkout in WSL, run `boundary_pilot.py launch`. The records directory
     is outside the repository.
  2. Copy `decks/` and `wing.vertex` to the NFS pilot directory (no provisioning), and check
     each sha256 against `pilot_manifest.json`.
  3. Submit one single-config workflow per run, with:
     - the image pinned by `@sha256`;
     - `config-name` = run id and `input-file` = `decks/<deck>`;
     - `solver-args` carrying `max_step=400` for probes. The R3 arena is already in its deck;
     - `max-step` = the expected row count: 400 for probes, and `round(N_BEATS / f* / 5e-4)`
       (6957 for s55, 8000 for val) for full runs. `check_completion` requires rows ≥ 0.99 ×
       `max-step`, and the deck's own `max_step` carries the 1.1 headroom, so passing that value
       would mark a complete run as failed and retry it.
  4. Show the user the quota and the preemption state, and get a go-ahead on preemptible or not.
  5. Check the workflows with `monitor_workflow.sh get`, not the CLI exit code. Do a mid-run
     check of the R3 CSV (rows and `dt_min`).
  6. Build each record with `record` from the copied CSV, `run.log` and `run_metadata.json`.
- [ ] 7.2 Run probes of all 22 runs (`max_step=400`), with the two R3 probes on the A40, plus the
  C4 probe. Check C1 and C4 over 400 steps. C4 is decided here, before R3 is launched. Report to the
  user: the measured seconds per step, the projected cost, `dt_min` and any instability.
- [ ] 7.3 Run R, R2, both `CUR_WALL` runs and both C3 runs on gh-04, with R3 on the cluster in
  parallel. If R or R2 fails to finish, propose
  the fallback R′ and wait.
- [ ] 7.4 Run the remaining boxes, then build the table and the report. Ask before any
  confirmation run.

## PR 2: results and decision

- [ ] 8.1 Copy the records into the branch. Commit the records, the parquet, the report, the figure
  and its sidecars, and `deviations.json`, as a data-only commit. The regeneration test passes on
  the real data.
- [ ] 8.2 **Test first: "The decision is recorded consistently".** Then:
  - write `DECISION.md`;
  - add the decision to the `## Boundary model` section and to the `openspec/project.md` link line;
  - update the `docs/future-work.md` item (#222).
- [ ] 8.3 In a separate commit:
  - update the coordinate-convention delta;
  - add a "Decided boundary model" requirement;
  - run `/review-openspec` on the delta.
- [ ] 8.4 Draft comments for #192, #204 (including the particle-radius note), #220, #142, #40,
  #219, #211, #247 and #248. Show them to the user before posting.
- [ ] 8.5 Add the `docs/CHANGELOG.md` entry as the last commit. Run the checks, reconcile, run
  `/pre-merge-check`, then open PR 2. Archive the change
  after it merges. The constants test then reads the archived live spec.
