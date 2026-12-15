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

- [x] 0.1 Rebase on origin/main, then commit the change directory:
  `docs(openspec): propose decide-boundary-model (advances #247, #248)`. Run
  `openspec validate --strict`, then open PR 0.

## PR 1a: tooling, pre-registration, decks (one commit per group)

### 1. Pre-registration and constants

- [x] 1.0 **Test first: "Effective spec of an added capability".** Then extend
  `tests/_spec_claims.effective_spec` so that a capability with no live `spec.md`, which an
  active change ADDs to, is treated as an empty live spec.
- [x] 1.1 **Test first: "Constants agree".**
  - The test reads the effective spec.
  - It uses a table-row parser and a `boundary-constants` block parser, both in the pilot module.
  - Every source must yield all 14 names.
  - Mutations: edit each source alone, delete a constant from each, and empty a parse.
- [x] 1.2 Write `examples/boundary_pilot/PREREGISTRATION.md`. It is the frozen copy of:
  - the constants block;
  - the box table;
  - the metric, verdict and decision rules;
  - the controls and the fallback;
  - the pin lists and the deviation rule;
  - the launch rules.
- [x] 1.3 Add the constants to `boundary_pilot.py`.

### 2. Boxes, gate, decks, manifest (one commit, because 2.1's deck tests need the decks from 2.6)

- [x] 2.1 **Tests first:**
  - "Box geometry is consistent"
  - "Factor boxes change one axis"
  - "Reference margins"
  - "The current boxes match the committed decks"
- [x] 2.2 **Tests first:**
  - "Posing matches hand-computed poses"
  - "All boxes pass with recorded margins"
  - "Gate boundary and refusal"
  - "Periodic faces are not gated"
  - plus: the reversal phases are among the sampled phases, and there are at least 2,000 per beat.
- [x] 2.3 **Tests first:**
  - "Only declared keys differ"
  - "C3 differs from CUR_WALL only in max_grid_size"
  - "An undeclared difference is refused"
  - "Regeneration is byte-identical and LF"
  - "Pinned files are untouched"
  - plus a manifest test: each deck's sha256 equals its file bytes, cells equal the product of
    `n_cell`, and margins are rounded to 1e-6.
- [x] 2.4 Implement in `boundary_pilot.py`:
  - the boxes;
  - the gate, using signed margins and `benchmarks/wing_kinematics.py` (no new rotation code);
  - the renderer;
  - `fallback_box`.
- [x] 2.5 **Test first: "Fallback box"** (all ten boxes).
- [x] 2.6 Implement `scripts/boundary_pilot.py decks [--check] [--fallback]`. Then:
  - generate and commit `examples/boundary_pilot/decks/` (20 decks plus 2 C3 decks);
  - generate and commit `pilot_manifest.json`, including the C2 pin and `protected_files`;
  - add the `.gitattributes` line `examples/boundary_pilot/** eol=lf` after the binary rules.
    Then run `git add --renormalize examples/boundary_pilot`, and confirm with
    `git ls-files --eol examples/boundary_pilot` that every text file is `i/lf`.
- [x] 2.7 **Test first: "C2 reference is pinned and de-duplicated".**
- [x] 2.8 Mutation checks:
  - the gate comparison (exactly 2·dx);
  - the periodic-axis exemption;
  - the key whitelist and the C3-only key;
  - the `max_step` formula, including removing the rounding;
  - each `protected_files` entry.

### 3. Coefficients, metric, verdicts, decision

- [x] 3.1 **Tests first:**
  - "Coefficient parity with the corpus"
  - "Identical runs have zero distance"
  - "A known offset"
  - "Beat-1 start-up rows are excluded before the peak"
  - "Inadmissible runs"
  - "The van Veen shift uses beat 1 only"
  - "A zero peak"
- [x] 3.2 **Tests first:**
  - "Measured inflation factor"
  - "The R3 distance uses R's peak"
  - "Measured K for the van Veen terms"
  - "Error budget"
  - "Exact boundaries"
  - "Verdict boundaries at the real threshold"
  - "Thresholds map to coefficients"
  - "van Veen shift alone decides"
  - "Non-finite values and reported adequacy"
- [x] 3.3 **Tests first:**
  - "Every stop and branch"
  - "All 18 production boxes"
  - "Confirmation fails or is declined"
  - "Matching under the fallback"
  - "C1 over the corpus prefix"
  - "C1 failure stops the pilot"
  - "C4 gates the use of R3"
- [x] 3.4 Implement:
  - the config builder;
  - coefficients through `_extract_config`, `drop_clamped_rows` and `_split_beats`, with
    inadmissibility;
  - D and S (a beat-1 temporary CSV);
  - `d1`, `d2`, the pooled ρ, K with its reason order and bounds, and the C4 pass rule;
  - ε\*, adequacy and verdicts;
  - `decide`, including the fallback matching.
- [x] 3.5 Mutation checks:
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

- [x] 4.1 **Tests first:**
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
- [x] 4.2 Implement these subcommands: `launch` (records directory outside the repository),
  `record`, `table`, `report` and `figure`. The function pins hash `ast.dump` of each entry in `PINNED_FUNCTIONS`.
- [x] 4.2a **Tests first:** the force-surrogate scenarios "Default is unchanged", "Overrides are
  passed and recorded" and "The template passes the parameter". Then add `--solver-args` to
  `run_one_config.py` and a `solver-args` parameter to
  `cluster/argo/workflow-templates/force-surrogate-single-config.yaml`. The existing
  run_one_config tests must pass unchanged.
- [x] 4.3 Mutation checks on:
  - every refusal branch;
  - every launch check, including the first-`start_commit` rule;
  - removing a pinned function or constant;
  - deleting a `protected_files` entry.

### 5. PR 1a wrap-up

- [x] 5.0 (user, 2026-12-04) Commit the #247 context figure from the #204 session:
  `examples/boundary_pilot/context/yz_slice_247.png`, its script and its two sidecars. It is a
  y–z slice at the hinge of #192's coarse s55 run, tiled over two span periods, and is not part
  of any verdict.
- [x] 5.1 Write `examples/boundary_pilot/README.md`. It covers:
  - the steps;
  - generated versus authored files;
  - a link to the spec for the schemas;
  - the probe override;
  - the records directory outside the checkout;
  - the raw-data path pattern.
- [x] 5.2 Run the checks.
- [x] 5.3 Reconcile the implementation with the proposal and design. Record any deviation as
  `### Why N instead of M?` here.
- [x] 5.4 Run `/pre-merge-check`, then open PR 1a. State in the body that the gated files are frozen
  at merge.

### Reconciliation of PR 1a with the proposal (task 5.3)

#### Why is the report fixture's table built from a spec instead of committed parquet?

The spec's "Report regenerates" scenario reads "the fixture table and records in
`tests/fixtures/boundary_pilot/`". A table of 22 runs at the real time step has about 165,000
rows, which is about 7.5 MB of parquet even with zstd. So the fixture commits
`fixture_runs.json` (one waveform per run), the 24 records and the expected `pilot_report.json`.
The test builds the table from `fixture_runs.json` (`tests/_boundary_pilot_fixture.py`) and
regenerates the report. The regeneration, tolerance and key checks are unchanged.

The same size applies to PR 2's real `pilot_coefficients.parquet` (estimated here at 7–8 MB; it
is 10.2 MB, see the reconciliation of PR 2).

#### Why do the val records store the van Veen peaks?

The report must regenerate from the coefficient table and the records alone. The table holds
lab-frame coefficients, while the van Veen peaks come from the unchanged
`reconstruct_wing_body_forces` and `body_frame_overall_match` applied to a beat-1 cut of the raw
CSV. So `record` computes them (`boundary_pilot.vv_peaks`) and stores them as `vv_peaks`. For
the same reason, C1, C2 and C4 are computed at record time and stored under `controls`.
`report --raw-dir` re-checks each CSV's sha256 against its record.

#### Interpretations (no rule changed)

- **Decks drop the base deck's comments.** The spec compares decks as parsed key → value maps,
  with comments stripped. The base comments describe the base box (for example "Domain: 8 x 4 x
  8") and would be wrong in a pilot deck, so the renderer writes a generated header instead.
- **`amr.plot_int = -1`.** The key is declared, but its value is not specified. With -1,
  `amr.plot_per = 0.5/f*` alone controls output: plotfiles at phases 0 and 0.5, where φ = 0.
- **Gate phases.** 4,000 per beat plus the reversal phases 0, 0.25, 0.5 and 0.75. The spec asks
  for at least 2,000 plus the reversals.
- **A confirmation that has not run counts as declined.** `decide` returns `DECIDED`,
  `fallback_to_confirmed`, and sets `confirmation_needed` when the production box matches no
  box already run. After the user's go-ahead, a confirmation run re-enters through
  `Measurements.confirmation`.
- **`build_measurements`** pairs each run with its reference: R3 against R2 over R's peak, C3
  against CUR_WALL, every other run against R. Task 3.4's "D and S" implies this wiring.
- **Constants outside the table.** `C4_TAU_FRACTION = 0.01` and `NOISE_FLAG_FRACTION = 0.1` are
  in the spec's text, not its constants table. They are module constants in the gated file.
- **Records carry three extra fields:** `dt_min_interior` (for the dt flag), `recorded_at` (to
  find the first record) and `confirms`.
- **Mutants that cannot be killed** (both equivalent):
  - a NaN peak let through by `distance`: the final non-finite check returns +inf anyway;
  - `ρ/(ρ − 1) > K_MAX` against `>=`: no float ρ gives exactly 6.0, so the two differ only in
    the reason label at an unreachable point.

#### Open item found in reconciliation

- **Confirmation decks are not generated.** `check_records` refuses a confirm record unless its
  deck is a manifest entry whose `confirms` equals the record's choices, and its run is
  `CONFIRM_<k>`. No such entry exists yet. It is needed only if a confirmation is approved (task
  7.4). Add a `decks --confirm y,z,x` path, with a `deviations.json` entry, like the fallback
  decks, before any confirmation run.
- **Resolved in task 7.4a (user go-ahead 2026-12-08).** `decks --confirm` lives in the ungated
  `boundary_pilot_report.py` (`add_confirmation_decks`) and the CLI. It renders the decks with the
  gated module's own functions, so the gated file is unchanged and every record keeps one
  `gated_sha256`. Every record must agree on `gated_sha256`, so a gated edit would have split
  the runs into two sets. The entries go into the manifest's `decks` list, which the gated
  `pilot_inputs` reads, and the manifest's `confirm` key keeps them generated. Fallback-mode
  confirmation is refused.

#### Why the template passes solver-args through an environment variable, not the argv

The spec said the template passes `solver-args` to `run_one_config`. Passing it as a
`--solver-args` flag would break every workflow that pins an image built before the flag
existed: that image's argparse rejects an unknown argument, so the pod exits with code 2. Those
workflows include corpus re-runs on the shared template. The template therefore sets
`MOSQUITO_CFD_SOLVER_ARGS`, which `run_one_config` reads as the default of `--solver-args`. An
older image ignores the variable. The force-surrogate delta now states this.

Cluster probes still need an image that contains `--solver-args` (an older image would run the
full deck). Task 7.1 builds and pins the post-merge image, and every pilot run uses it.

#### Pre-PR review (2026-12-04): fixes

The review found three blocking items and nine important ones; all are fixed in this PR.
- `wing.vertex` was `text=auto`, so the manifest pinned a Windows CRLF sha256 that a Linux
  checkout cannot reproduce. Now `*.vertex text eol=lf`, and a test checks that every hashed input
  is LF.
- **Fallback runs (`<box>_FB_<k>`) were never read by the decision.** The gated
  `pilot_inputs` now maps each one to its box and refuses a mixed set. The R3 fallback deck now
  keeps the A40 arena. An end-to-end test runs fallback records through the report.
- **The decision's inputs are now assembled in the gated module.** C1, C4, fallback mode, the
  confirmation and the withheld statements were worked out in the ungated module; they now come
  from `pilot_inputs` in the gated one.
- **New refusals in `check_records`:**
  - an empty record set;
  - a record name that is not `<run>` or `<kind>_<run>`;
  - a kind the deck does not allow;
  - overrides that differ from the command's tokens after the deck;
  - duplicate runs;
  - a C4 reference CSV that is not the gh-04 probe's;
  - a mixed fallback set;
  - disagreeing confirm records.
- **Statements about existing data** are withheld when their control did not pass or their run
  is inadmissible. Before, they were withheld only when C2 failed.
- **Diverged and aborted runs can now be recorded.** Their non-finite values and missing wall
  time are written as null, and a null `dt` is flagged.
- **Smaller fixes:** the `table`/`report` CLI now reads the records folder; `report_differences`
  keeps its tolerance in nested values; and the report has `C4_status` (missing or failed).

#### Re-review of the fix commits (2026-12-04)

A re-review of the fix commit, by reproduction, found one blocking regression and two
important ones. All are fixed:
- **`record --kind c4_probe` could never succeed.** The CLI checked the new record alone, so
  the set-level C4 rule never saw the gh-04 probe. `record` now checks it together with the
  records already written (`check_new_record`). A CLI test covers it.
- **A fallback pilot refused its own evidence.** The plain probes, and the failed plain R/R2
  run that triggered the fallback, collided with their `_FB` runs. Duplicates are now keyed
  on the recorded run id. In fallback mode, a plain record of a box that has a fallback deck is
  kept, ignored by the decision, and listed as `ignored_records` in the report.
- **The start-commit rule had become looser than the spec.** `launch` now writes
  `launched_at`, and each record copies it. The first record is the first launched, and its
  start commit is the base. A record from before the first launch is refused.
- **Minor fixes:**
  - the deck is the last mention in a command, since a single-file mount names it too;
  - an unsplittable `MOSQUITO_CFD_SOLVER_ARGS` is a usage error (exit 2);
  - relaunch backups never overwrite each other.
- `tests/test_provenance_missing_dirty.py` lists every tracked `*run_metadata*.json`. The
  #247 context sidecar now has its row (`no git object`). PR 2's figure sidecar will need one
  too.
- **Equivalent mutant:** in `pilot_inputs`, controls read from every table record rather than
  the used ones. C1 and C2 come from the CUR boxes, which have no fallback deck, so neither is
  ever ignored.

A narrow re-review of that fix found one important hole and two minor ones. All are fixed:
- **`launch` refuses a relaunch whose HEAD does not descend from the previous launch's start
  commit.** `record` also checks real git ancestry. Before, a relaunch from an older commit was
  caught only by `report`, after the runs.
- **A `key=value` token is never taken for the deck,** even when its value ends in the deck's
  name, so it cannot hide an override.
- **A `launch.json` without `launched_at` is a clean refusal** rather than a traceback.

**Known and accepted:** an invalid record already in the folder blocks recording any new one.
That fails safe; move the bad record aside, then record again.

#### Run-time notes from the review (tasks 7.1–7.3)

- **R3 plotfiles.** R3 writes about 1.5 GB per plotfile, and 9 plotfiles per run, so about
  27 GB for both kinematics. An Argo retry adds another set. Check NFS free space and quota
  before launch, and clean `plt*` between attempts.
- **R3 retries.** The single-config template retries up to 5 times within 20 h. A retry after
  about 8 h (s55) or 6.5 h (val) cannot finish in time. Submit R3 with a lower retry limit, or
  non-preemptible, and record that choice at the go-ahead.
- **gh-04 runs one job at a time.** Two 12 GiB arenas fill the 24 GB card.
- **The R3 probe is a go/no-go.** With `max_grid_size = 32`, R3 has 720 boxes, so its seconds
  per step may be worse than the linear estimate. Check the probe's measured s/step against the
  20 h limit before the full run.
- **`vv_peaks` share the pose lag of #166.** It cancels in S, because every box has it, but
  the absolute peaks are not comparable with T2a's.
- **An un-run confirmation is provisional.** `decide` returns `fallback_to_confirmed` with
  `confirmation_needed` before the user is asked. PR 2 writes `DECISION.md` only after the
  user has answered.

#### Added for PR 2 (user, 2026-12-04)

- The report gains the same y–z slice at the hinge for every box (both kinematics), from the
  runs' plotfiles at φ = 0. It is report-only and never enters a verdict. The spec delta gains
  a report scenario in PR 2; the slice code goes in the ungated `boundary_pilot_report.py`.

## PR 1b: doc truth fixes (independent of 1a)

Open PR 1b when it is ready, and rebase it as #242 and #243 land. If it is still open when PR 2 is
ready, stack PR 2 on it, then retarget PR 2 to main after PR 1b merges.

**#204 sequencing.** #204 edits `examples/prelim_sweep_fine/README.md`. Whichever merges second
rebases onto the other. Neither change edits the other's protected files.

- [x] 6.1 **Tests first** (`tests/test_boundary_docs.py`):
  - "The retired term is absent from live docs, effective specs and tests";
  - "Canonical section and links".
  These tests are committed with 6.2–6.4.
- [x] 6.2 Rename and expand `## Simulation deck mapping` in `docs/coordinate-convention.md` into
  `## Boundary model`, with the content the spec names.
- [x] 6.3 Add the links to `RESULTS.md` (its BC table becomes one sentence and the link), both
  corpus READMEs, `docs/aerodynamics_validation/roadmap.md` and `openspec/project.md`.
  The links go where the spec says: next to the existing convention links in the READMEs, in the
  roadmap's T2a row, and under RESULTS' `### Boundary Conditions` heading.
- [x] 6.4 In `tests/test_new_convention_deck_and_docs.py`:
  - rename `test_deck_infinite_span_periodic` to `test_deck_y_periodic_span`;
  - reword the module docstring (line 4) and the function docstring.
  The assertions do not change.
- [x] 6.5 Add the `docs/CHANGELOG.md` entry as the last commit. Run the checks and
  `/pre-merge-check`, then open PR 1b. Either it merges before PR 2, or PR 2 is stacked on it.
  A stacked PR 2's CI runs against the PR 1b branch, and PR 2 is retargeted to main after PR 1b
  merges. PR 2's changelog entry is rebased after PR 1b's lands.

### Reconciliation of PR 1b with the proposal

No rule changed. Interpretations:
- **The section's table lists every hand-maintained flapping-wing deck, not only the five
  families the spec names.** The coordinate-convention delta says the boundaries of *every*
  flapping-wing deck are described only in this section. So the table also has the fine-grid
  pilot (its base deck, and its run decks) and the two older decks in `examples/flapping_wing/`
  (`inputs.3d.production`, `inputs.3d.validation_v2`). The fine-pilot run decks and the older
  decks keep the pre-T2a pivot (`hinge_y` 2.0, `hinge_z` 2.5), so the table has a declared-pivot
  column and marks those rows. The generated pilot decks are not tabulated; the section links to
  the pilot README for them.
- **The table is tested against the decks.** Every tracked deck under `examples/` with a
  `particle_inputs.hinge_y` key, outside `examples/boundary_pilot/`, must be named by exactly one
  most-specific row path, and must match that row's domain, `is_periodic`, `lo_bc`/`hi_bc` and
  declared pivot. A row path that names no deck fails.
- **The fine README's link is in the `inputs/` row of its "What's here" table.** Its convention
  links are in the `dataset.parquet` row of the same table and in the surrogate section; the
  `inputs/` row is the one about the decks. The coarse README's line follows its convention
  links directly.
- **"Do not restate the BC values" is tested as a tripwire.** For each linking document (the
  roadmap without its T2a row), the test refuses the deck keys `ns.lo_bc`, `ns.hi_bc`,
  `geometry.is_periodic`, any `d d d` code triple (digits 0–4) and the words "outflow" and
  "slip wall". It can flag an unrelated digit triple, which should then be reworded.
- **The "undecided" check is literal.** The section must contain `undecided, #247/#248`, or a
  relative link to `examples/boundary_pilot/DECISION.md` (PR 2).
- **The links test reproduces GitHub's heading slugs** (lower case, punctuation other than `-`
  and `_` dropped, spaces to hyphens, `-1` for repeats, fenced code skipped; setext headings are
  not recognised). Links inside code spans, fenced code or HTML comments, and image links, do not
  count. Fragments are checked against the page's real headings, not a hard-coded string.
- **The live spec's preamble is scanned too.** The effective text holds only requirement
  blocks, so each live spec's text before its first requirement is added to its target, and a
  live line in neither is an error (the coverage rule of `test_grid_anchor_claims.scan_specs`).
  A tracked file that is missing, unreadable or not UTF-8 is a named error, never a skip.
- **The guard checks that the effective-spec substitution happens.** The scanned capabilities
  must equal those with a tracked live spec or active delta (read from `git ls-files`). A
  synthetic live spec that keeps the term is caught, and stops being caught once a MODIFIED
  delta replaces the block. On this branch the live `coordinate-convention` spec still has the
  term, and the effective text does not.
- **Known gaps of the spec's pattern** (not changed, since the spec fixes the class): a soft
  hyphen, U+2212 minus and markdown emphasis between the words are not caught.

#### Pre-PR review (2026-12-04): fixes

The review found two false statements in the new section, and gaps in the tests. All are fixed:
- "The families differ only in grid size and kinematics" was false (the z codes, run length,
  `ns.init_iter`, `ns.cfl` and, for two families, the pivot differ). It is replaced.
- The span paragraph said "the root is at y = 0.5" for every deck. It now gives the wing's
  extent (y = 0.525 to 3.475, centred at y = 2.0 in every deck), states the 1.05 L_ref gap at
  mid-stroke, where the copies are closest, and the pre-T2a pivot rows are marked.
- RESULTS.md says that the contrast baseline (`forces.csv`) ran with a different z boundary,
  which the removed table had stated; the section says the pre-T2a deck had z walls.
- Tests: preamble coverage, named file errors, an independent capability set, the roadmap
  exempt only in its T2a row, links in code or comments refused, BC words refused, `section()`
  skips fenced code and trailing spaces, and the table-against-decks test.

#### Re-review of the fix commit (2026-12-04)

A re-review of the fix, by reproduction, found two wrong statements in it and minor gaps. All
are fixed:
- The pre-T2a z walls were described as lift-direction walls. The old deck used the
  span-along-z wing, so its `2 0 4` walls were at the span ends. The section's "Before T2a"
  paragraph and the RESULTS sentence now say so.
- "Pivot at midspan, below the wing" holds only with the current span-along-y `wing.vertex`.
  The two older decks were written for the span-along-z wing, for which that point was the root.
  The section now says both.
- Wording: lengths are in L_ref (the nominal chord); the wing's extent is given at mid-stroke;
  "every deck except the validation demo uses z slip walls".
- Tests: fences close only on a matching run (CommonMark); `section()` names a missing heading;
  `boundary_table` checks its header, row shape and pivot cell; numbers parse exponents; an
  indented hinge key is found; unreadable deck keys and spec files are named errors.

A narrow re-review of that fix found one false sentence it had added ("every deck except the
validation demo uses z slip walls": the convergence decks, and some generated pilot decks, use
z outflow). It now reads "every deck in the table except the validation demo and its
convergence decks". The pivot cell's number pattern now refuses malformed values such as
`0.5.1` and accepts exponents, like the deck side.

**#253 coordination.** #253 adds decks under `examples/settling_check_domain/`. The table test
will refuse them until #253 adds their rows to the section's table (with their own domain for
the large boxes). Whichever of #253 and PR 1b merges second adds those rows.

**Mutation check** (local, 85 mutants of the test module and the docs): 81 killed. Survivors:
- skipping links that start with `/`: equivalent, since such a path never normalizes to the
  relative target;
- three weakened assertions that the clean repository cannot trip: the capability check made a
  subset check, the roadmap fully exempted, and the stale-table-path check removed. The paired
  data mutants (a BC triple in another roadmap row, a stale path in the table) are killed.

## Between PRs: runs (each step needs the user's go-ahead)

- [x] 7.1 On gh-04, set up a clean checkout of main that contains PR 1a. Pull the image by digest
  and check that its IAMReX label matches `docker/build-args.env`. Use a records directory outside
  the checkout.
- [x] 7.1a Cluster path for R3 and the C4 probe:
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
- [x] 7.2 Run probes of all 22 runs (`max_step=400`), with the two R3 probes on the A40, plus the
  C4 probe. Check C1 and C4 over 400 steps. C4 is decided here, before R3 is launched. Report to the
  user: the measured seconds per step, the projected cost, `dt_min` and any instability.
- [x] 7.3 Run R, R2, both `CUR_WALL` runs and both C3 runs on gh-04, with R3 on the cluster in
  parallel. If R or R2 fails to finish, propose
  the fallback R′ and wait.
- [x] 7.4 Run the remaining boxes, then build the table and the report. Ask before any
  confirmation run.
- [x] 7.4a (user go-ahead 2026-12-08) The preview report decides y `isolated`, z
  `outflow_current`, x `current`. Its production box, 64 × 96 × 64 with outflow on every face,
  matches no box already run. Add `decks --confirm`, generate `CONFIRM_s55` and `CONFIRM_val`,
  and add a `deviations.json` entry for the manifest. After the merge, launch again from the
  merged commit, then run and record both decks on gh-04 (`--kind confirm`).

## PR 2: results and decision

- [x] 8.0 **Test first** (user, 2026-12-04): the per-box y–z slice figure at the hinge, report
  only. Add its scenario to the spec delta first.
- [x] 8.1 Copy the records into the branch. Commit the records, the parquet, the report, the figure
  and its sidecars, and `deviations.json`, as a data-only commit. The regeneration test passes on
  the real data.
- [x] 8.2 **Test first: "The decision is recorded consistently".** Then:
  - write `DECISION.md`;
  - add the decision to the `## Boundary model` section and to the `openspec/project.md` link line;
  - update the `docs/future-work.md` item (#222).

### Reconciliation of PR 2 (tasks 8.0–8.2) with the proposal

No rule changed; the gated files and the decks are byte-identical, and `deviations.json` has no new
entry (`report` accepted all 47 records against the current pins). Interpretations:

- **The slice figure** (`slice`, ungated) shows ω_x, not w, on the plane x = 4 (the mean of the
  two cells either side), at the last plotfile, which must be at the end of beat 4 (φ = 0) within
  two steps. It has one panel per full and confirmation run: R, R2, R3, the 7 factor and current
  boxes, and CONFIRM, for both kinematics. C3 is left out: it is a control, in CUR_WALL's box.
  Every panel shows R's y–z extent, draws its box's faces, and tiles a y-periodic box. Colour
  limits are per kinematics, from R's slice. It reads plotfiles from `--plot-dir` folders; a run
  found in two of them is refused.
- **DECISION.md's numbers are a generated block.** The spec lists what DECISION.md states. The
  block (`decision_block`, between `boundary-decision` markers) renders all of it from
  `pilot_report.json`, and a test checks the committed block. `decision --check` does the same
  from the command line. The "bound measured for every factor" is given as the worst D and the
  worst D + ε\* per box and kinematics. K is per coefficient and shared by every factor box, so
  it is one table.
- **`openspec/project.md` states the choices in words, not labels.** The z choice is
  `outflow_current`, and project.md may not contain the word "outflow" (the "do not restate the
  BC values" guard). The box alone does not fix the choices (the same extents could be periodic or
  walled), so the line gives the box and `choice_phrase`, a wording of each choice without BC
  words that tells every option apart; a test checks that it names the decided options and no
  other. The convention section names the three choices by label and the box.
- **`Y_HALF − R`** is the `Y_HALF` row: every factor box is compared with R.
- **`confirmation_needed` stays `true`** in a confirmed report: it means the production box
  matched no table box. The report's `box` is `null`; the CONFIRM records are the evidence.
- **The parquet is 10.2 MB**, not the 7–8 MB estimated: 179,484 rows with the default
  compression.
- **The data commit carries two test rows.** `test_provenance_missing_dirty.py` needs a row for
  every tracked `*run_metadata*.json`, so the two figure sidecars' rows (`no git object`) are in
  the data commit, which keeps every commit green.
- **Review fixes (pre-PR `/review-pr`).**
  - The slice figure refuses a fallback report and a CONFIRM run without a complete production
    box; it refuses tied plotfile steps, the same folder given twice, a non-finite ω_x,
    a missing `Level_0/Cell_H`, and x cells that do not straddle the hinge.
  - The sidecar names plotfiles relative to their `--plot-dir`, not as absolute paths, and adds
    the sha256 of `Level_0/Cell_H`. The `Header` hash alone does not tell runs apart: boxes that
    differ only in boundary codes (`CUR_WALL`/`CUR_OUT`, `Z_WALL`/`Z_OUT`) write the same Header.
  - The renderer hash covers the slice reader as well as the report and pilot modules.
  - A half-model panel draws the mirror wing.
  - The decision block defines D and S and their thresholds, splits the pooled verdict into its
    own table, adds the choices in words, and states the grid spacing with the box. It refuses an
    undecided report, and the CLI refuses one cleanly.
- **Re-review fixes (by reproduction).**
  - The slice reader checks the plotfile's y and z cell centres against the run's box, so a file
    from another box, or a truncated one, is refused instead of drawn or crashing; the x cells
    must be the two either side of the hinge, not just centred on it.
  - `run_box` needs every production-box field to be three numbers; the CLI refuses a report that
    is not a report object.
  - The box label gives dx, dy and dz when they differ.
  - DECISION.md: the confirmation box changes x and z (its y is R's), so it checks only the x–z
    interaction; grid errors are relative to the coarse value; 1.30%; the memory estimate leaves
    no headroom on an A5000 rather than exceeding it.
  - The duplicate-directory test creates the directory it walks through, so it tests the same
    thing on POSIX CI as on Windows.
- **The parquet.** `report` reads it and never writes it; only `table` does. The 10.2 MB file is
  committed again only when its rows change, not after a rerun of `table` on the same raw data.

- [x] 8.3 The decided model in the coordinate-convention spec, in separate commits:
  1. **Spec commit.** Update the coordinate-convention delta: the MODIFIED requirement points to
     the decision, and two ADDED requirements state it ("Decided boundary model" and "New
     flapping-wing decks use the decided box"). Run `/review-openspec` on the delta, fix its
     findings, and run `openspec validate decide-boundary-model --strict`. The user approves the
     delta before step 2.
  2. **Tests first** (`tests/test_boundary_docs.py`; the checkers live in the test module, and no
     file under `src/` changes). Each test is seen to fail by assertion, not by a missing name:
     - "The requirement, the section, the report and the confirmation decks agree". The
       comparison is one function of its five inputs that returns the failures it finds. It fails
       first because the section lacks the sentence that names the requirement. Its other clauses
       pass on the clean repository, so each is shown to fail with a changed copy of one source
       (the block's eleven keys one at a time, the report, either deck, the manifest, the
       requirement's prose, the section).
     - "Every deck is listed, a study deck, or uses the decided box". The checker takes the
       tracked paths and a reader, so synthetic decks are injected. It starts as a stub that
       accepts everything, and each refusal and count test fails against the stub.
     Then the checkers, and in the `## Boundary model` section the sentence that names the
     requirement. The same edit replaces "until they are regenerated" in the section's status
     paragraph: a regenerated corpus is written alongside the existing one, not over it. One
     commit, green.
  3. **Mutation checks**, with a fix commit if a mutant survives:
     - the block against each deck, against the report and against the manifest, separately;
     - `amr.n_cell` against the report, and the 0.125 spacing;
     - the outcome, the tag and each choice in the requirement's prose;
     - the box label in the requirement and in the section, separately; the section's
       `0 0 0`, `2 2 2` and its sentence; the MODIFIED requirement's pointer;
     - deck discovery: the name filter, the `geometry_type` filter, comment stripping, the
       `examples/` prefix and the study-path prefix;
     - each of the eleven keys of a new deck, the cubic-cell condition, and the missing-key,
       wrong-arity and non-numeric refusals;
     - the per-path counts, nested-path counting, the total of 72, a removed deck, and both
       lists against the requirement's tables in both directions.
  4. **#253 (#204) coordination.** Draft PR #253 adds nine decks under
     `examples/settling_check_domain/`, all y-periodic with z slip walls. After this PR merges
     they are refused until #253 either moves them to the decided box or adds their paths to the
     boundary-study list in its own delta to "New flapping-wing decks use the decided box". They
     also need rows in the section's table, as noted under PR 1b. The 8.4 comment on #204 says
     so.
### Reconciliation of PR 2 (task 8.3) with the proposal

The proposal's Impact said only that PR 2 modifies the coordinate-convention requirement again
with the decision. Task 8.3 turned that into a pointer and two ADDED requirements; the user
approved the delta and the 8.4 drafts on 2026-12-09.

#### Why a second requirement, "New flapping-wing decks use the decided box"?

"Decided boundary model" states the box. Without a rule for decks, nothing stops a new y-periodic
deck. The second requirement makes every tracked flapping-wing deck one of three kinds: one of the
72 decks that predate the decision, a registered boundary-study deck, or a deck that matches the
`boundary-decided` block.

#### Why an exact match instead of "at least as far from the hinge"?

The first draft allowed any box whose faces were at least as far from the hinge as the
production box's. The review showed that this does not bound the wing: the solver places the
markers from `particle_inputs.x/y/z`, and the hinge is only the pivot. A moved or mirrored wing,
or a larger stroke, would pass while sitting closer to a face than anything the pilot ran. So a
new deck must match the block's eleven keys, which include the wing's position and pivot, and
have cubic cells on the production box. A deck with another box is a boundary-study deck, added
to that list by its own change.

#### Review of the delta (`/review-openspec`, 2026-12-09)

Five reviewers ran; the CI reviewer was skipped (no CI, Docker or dependency change). Fixed:
- the pointer paragraph named the wrong paragraph;
- decks were detected by `particle_inputs.hinge_y`, so a deck that omitted it was never checked;
  detection now uses `particle_inputs.geometry_type = 4`;
- draft PR #253's decks would be refused with no stated way in (step 4 of task 8.3);
- "No smaller domain was tested" was false as written; the coarse-grid and single-wing limits
  are now next to the rule; the fine-grid cell count, the hinge-to-face distances and the
  table's extent and face columns were dropped, since no test tied them to a source.

#### Interpretations

- **The checkers live in `tests/test_boundary_docs.py`.** No file under `src/` changes.
  `decided_model_failures` compares the block, both confirmation decks, the report, the manifest
  and the section, and names the source and key of each disagreement. `deck_rule_failures` takes
  the tracked paths and a reader, so every refusal is tested with injected decks.
- **Exact comparison.** Values are compared as numbers with no tolerance: a new deck states the
  same extents as the block, so there is nothing to round.
- **Cubic cells** means `amr.n_cell` = 8k, 12k and 8k for a whole number k of at least 1.
- **A deck under a listed directory is only counted.** A deck replaced in place keeps the count;
  the section's table test then guards its boundary keys.
- **One scenario line was reworded after approval** ("each of the report's three choices as the
  axis followed by the label in backticks"): its example repeated a choice, which would have let a
  changed choice in the prose pass.
- **The section's status paragraph** no longer says the decks keep their boundaries "until they
  are regenerated": a regenerated corpus is written alongside the existing ones.
- **Mutation check** (local, 79 mutants of the checkers, the lists, the spec block and tables,
  and the section): all killed.

#### Review of the test commit by reproduction (2026-12-09)

No blocking finding. Fixed:
- **A table row could stand in for the status paragraph.** Once a production-box row is added to
  the section's table, as the rule asks, its `2 2 2` satisfied the check. The section's label,
  values and sentence are now looked for outside table rows, fenced code and HTML comments.
- **The closed list was only counted.** A listed deck swapped for another file under the same
  directory kept the count. The set of the 72 paths is now pinned by its sha256.
- **Smaller fixes:** an `amr.n_cell` of `inf` raised instead of naming the deck; the 8, 12, 8 of
  the cubic rule are tied to the block's extents; a choice is matched as a whole axis name; a key
  set twice in the block is refused; deck lines end only at newline characters, and a leading BOM
  is dropped; an unreadable deck fails with its path. The scenario's last clause now lists the
  values that are checked, and the section's paragraph names both requirements.

**Mutation check of the fixes** (local, 21 mutants): 20 killed. The survivor weakens the
assertion that the repository has no failure, which the clean repository cannot trip; the
checker's own mutants behind it are killed with injected decks.

**Known and accepted:**
- A listed deck edited in place is not caught by this requirement. 59 of the 72 are hash-pinned
  as the pilot's `protected_files`; for the other 13 the section's table test guards the
  boundary keys.
- Deck detection is line-based (one `key = value` per line). No tracked deck sets its keys
  another way.
- The requirement's sentences "no periodic axis", "code 2" and the `8/dx` formula are prose; the
  block, the box label and the choices are what the tests tie to the report.

#### Re-review of the fix commit by reproduction (2026-12-09)

One reviewer re-ran the fixes above against constructed inputs. No blocking finding. Fixed:
- **Other markup still stood in for the status paragraph.** A table without leading pipes, an
  indented code block, a comment that is never closed, a quoted table row or fence, and a comment
  opener inside a fence each satisfied the check. The search now removes quote markers, then
  fenced code, then comments (closed or not), then tables found by their delimiter row, lines
  that start with `|` and lines indented by a tab or four spaces.
- **A false sentence in the section's paragraph.** "On any grid of cubic cells" was wider than
  the rule; it now states `amr.n_cell` = 8k, 12k, 8k.
- **Smaller fixes:** `amr.n_cell` is read as whole numbers in digits only, so `64.0`, `6.4e1`,
  `64_0` are refused and large counts are compared exactly; a choice is not matched after a
  digit, an underscore or a non-ASCII letter; the repeated-key count reads lines as the deck
  reader does (a bare carriage return ends a line); the section's table test reads decks with the
  same line reader; the unreadable-deck test goes through the reader the repository's test uses;
  a bare carriage return has a test case.

**Mutation check of these fixes** (local, 40 mutants): 39 killed. The survivor is the same
weakened assertion on the clean repository as above.

**Known and accepted:**
- A paragraph line that starts with `|`, or a `<!--` in a code span with no `-->` after it, is
  dropped from the search, so the check fails rather than passes.
- A statement inside a block quote counts as the section's statement.
- `flapping_wing_decks`, which the table test uses to find decks, has its own pattern
  (`particle_inputs.hinge_y` at a line start), and a missing file raises the bare error instead
  of failing with the deck's path.

#### Second re-review, of the commit above, by reproduction (2026-12-09)

One reviewer re-ran that commit's fixes. Nothing blocking. Fixed:
- **The quote-marker fix opened a new gap.** Quote markers were removed before fenced code was
  found, so a quoted fence line inside an unquoted code block closed the fence early and the
  rest of the block was read as the section's statement. Fenced code is now dropped once before
  the quote markers are removed and once after. Fences nested in quotes are not covered (see the
  third re-review below).
- **Test gaps:** an indent of spaces then a tab, a line of spaces ending a table, a delimiter
  row with spaces outside its pipes, and the table test's use of the shared line reader each
  have a case now. The delimiter-row match is linear on a long run of spaces.

**Mutation check** (local, 23 mutants): 22 killed. The survivor adds optional spaces to a
pattern whose input is already stripped, so it behaves the same.

**Known and accepted:**
- Text inside raw HTML (`<table>`, `<pre>`, `<details>`), a link-reference definition or
  struck-through text counts as the section's statement. The section has none of these. This was
  so before the re-reviews as well.
- A list continuation indented by four spaces, and a paragraph that touches a table with no
  blank line, are dropped from the search, so the check fails rather than passes. This came in
  with the first re-review's fix.
- The confirmation decks' `amr.n_cell` is compared with the report as numbers, so `64.0` there
  equals 64; the digits-only rule is the rule for new decks. This was so before the re-reviews.
- The requirement's choices are looked for in the whole requirement text, tables and code
  included. This was so before the re-reviews.

#### Third re-review, of the commit above, by reproduction (2026-12-10)

One reviewer compared three versions of the section search (before the re-reviews, after the
first fix, after the second) with a CommonMark/GFM parser on 90,000 generated inputs. The second
fix keeps no hidden text that the version before it dropped. Nothing blocking. No parsing code
was changed in this round; the wording was corrected (the scenario's "with block-quote markers
removed first", the note above on the quoted fence, and the heading of the list above).

**Known and accepted** (each lets hidden text count as the section's statement; the section has
no quote, fence, comment or unusual line-break character):
- A deeper-quoted fence line inside a quoted fence (`> > ```` inside `> ````) closes it early.
- A fence in a quote is not ended by the end of that quote, so the next quote's opening fence is
  read as its closer.
- An unbalanced fence line inside an HTML comment, with a second `-->` after it, exposes the
  code block that follows. The search before the re-reviews dropped this case.
- A form feed, NEL or Unicode line separator ends a line for the fence scan, so a fence line
  after one of them inside a fence closes it.

After an unclosed quoted fence, a later unquoted fence and the prose after it are dropped, so
the check fails rather than passes.

- [x] 8.4 Draft comments for #192, #204 (including the particle-radius note), #220, #142, #40,
  #219, #211, #247 and #248. Show them to the user before posting.
- [x] 8.5 Keep the `docs/CHANGELOG.md` entry as the last commit: the 8.3 commits go before it,
  and the entry gains the two requirements and their checks. Reconcile 8.3 in a note
  "Reconciliation of PR 2 (task 8.3)". Run the checks and `/pre-merge-check`, then open PR 2 against
  main (PR 1b has merged). The 8.4 comments are posted only on the user's word. Archive the change
  after it merges. The constants test then reads the archived live spec.
