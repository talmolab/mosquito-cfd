# Proposal: decide-boundary-model

Advances #247 (span, y) and #248 (lift direction, z). Related: #192, #204, #220, #142, #40, #219,
#211, #222.

## Why

Every flapping-wing deck is periodic in the span (y), with period 4. Each tip sits about one chord
from the next copy's root, so a run models a spanwise row of wings flapping in sync. Nobody chose
this and nobody has measured it (#247).

The corpus decks also use z slip walls, while the validated demo uses z outflow. So the van Veen
and grid checks validate one setup and the surrogates train on another (#248).

This change measures both effects in a pre-registered coarse pilot, then records the decided
boundary model.

## What changes

The reasons are in `design.md`. The normative rules, the box table and every constant are in the
spec deltas. In summary:

- **Pilot.** Two kinematics (s55_f115_p30, the worst case for wake and settling, and the
  validation kinematics), 4 beats each, on the coarse grid. Runs are on gh-04 (the lab's second
  RTX A5000 machine), except R3, which runs on the cluster.
  - **Boxes.** A large far-field reference box R, open on every face with several chords of room
    around the wing, with one factor changed at a time:
    - y periodic;
    - y half-model (symmetry plane at the root);
    - z slip walls;
    - z outflow at the current faces;
    - x at the current faces;
    - the two current boxes, CUR_WALL (the corpus setup, z slip walls) and CUR_OUT (the demo setup,
      z outflow).
  - **Reference error.** Two larger boxes, R2 and R3 (each step about 1.5× the margins), measure
    how fast the box effect fades. That gives a factor K which, applied to R2's distance from R,
    estimates R's own error. K is clamped to 1.42–6, and is 3 when R3 cannot be used.
  - **Hardware check.** R3 runs on the cluster A40s. C4 checks that an A40 reproduces gh-04.
  - **Noise.** A control (C3) with a different grid decomposition measures the noise floor.
  - **Large error.** The verdicts carry the reference error and the noise. When the error is
    large, the decision defaults toward the isolated wing; it does not stop.
- **Pre-registered before any run** (`examples/boundary_pilot/PREREGISTRATION.md`, hash-pinned):
  the metric, the thresholds, the verdict rule, the controls, the decision rule and the fallback.
  The thresholds sit below the coarse grid's own error.
- **Decision rule** (from the user, 2026-12-04). The isolated wing is the baseline. A cheaper
  treatment replaces it, per axis, only when its measured effect "doesn't matter" (`design.md` D5).
  The half-model's difference from R is also reported as a measurement of the mirror-wing
  interaction, for the future two-wing work.
- **Docs (now).**
  - One canonical "Boundary model" section in `docs/coordinate-convention.md` states the current
    boundaries: y-periodic with period 4; corpus z slip walls `2 0 4`; demo z outflow `2 0 2`.
  - `RESULTS.md`, both corpus READMEs, the aerodynamics-validation roadmap and
    `openspec/project.md` link to it.
  - The retired "infinite-span" wording is removed and guarded.
- **Docs (after the pilot).** The decided model goes into that section, `openspec/project.md`, the
  coordinate-convention spec and `DECISION.md`.

**Pull requests:**

| PR | contents |
|---|---|
| 0 | this proposal (review-gated, no code) |
| 1a | pilot tooling, pre-registration, decks, manifest |
| 1b | doc truth fixes and the guard (rebased as #242 and #243 land) |
| 2 | records, coefficient table, report, figure, `DECISION.md`, the decided model in the docs and specs |

**Runs** happen between PR 1a and PR 2, launched from a clean checkout of main at PR 1a's merge
commit. Each launch needs the user's go-ahead.

## Impact

- **Specs:**
  - new capability `flapping-wing-boundary-model`;
  - `force-surrogate`: ADDED "Single-configuration pod run accepts optional solver arguments";
  - `coordinate-convention`: MODIFIED "Wing geometry, kinematics, and deck are expressed in the new
    convention", which drops the retired wording and points to the canonical section. PR 2 modifies
    it again to point to the decision, and ADDs two requirements: "Decided boundary model" (the
    production box and what it rests on) and "New flapping-wing decks use the decided box" (the
    closed list of decks that predate the decision, the boundary-study list, and the rule for
    every other deck). Their checks are tests only, in `tests/test_boundary_docs.py`, with one
    sentence added to the `## Boundary model` section. Draft PR #253 (#204) must then use the
    decided box or register its decks as boundary-study decks.
- **BREAKING:** none. No existing deck, corpus, record or public function changes.
- **Code, new:**
  - `src/mosquito_cfd/benchmarks/boundary_pilot.py` (gated: the decision logic);
  - `src/mosquito_cfd/benchmarks/boundary_pilot_report.py` (not gated: records, table, report,
    figure);
  - `scripts/boundary_pilot.py`;
  - `examples/boundary_pilot/`, including `context/yz_slice_247.*` (a y–z slice of the current
    y-periodic box from #192's run; context for #247, added in PR 1a at the user's request);
  - `tests/test_boundary_pilot.py`, `tests/test_boundary_pilot_report.py`,
    `tests/test_boundary_docs.py`, and the fixture helper `tests/_boundary_pilot_fixture.py`
    (the reconciliation in `tasks.md` explains why the fixture table is built from a spec).
- **Code, changed:**
  - `tests/_spec_claims.py`, so that `effective_spec` handles a capability added by an active
    change;
  - `src/mosquito_cfd/force_surrogate/run_one_config.py` and
    `cluster/argo/workflow-templates/force-surrogate-single-config.yaml`, which gain an optional
    `--solver-args` (empty by default, so corpus runs are unchanged);
  - `.gitattributes` (LF for the pilot decks);
  - `tests/test_new_convention_deck_and_docs.py` (rename `test_deck_infinite_span_periodic` and its
    docstring; same assertions).
- **Code, reused unchanged, with their hashes recorded at launch (`design.md` D8):**
  - `force_surrogate/settling.py`: `_split_beats`, `_dist`, `drop_clamped_rows`,
    `compare_force_csv`, `git_launch_state`, `git_provenance`;
  - `force_surrogate/dataset.py`: `_extract_config`, `deduplicate_init_iter_rows`;
  - `force_surrogate/normalization.py`;
  - `benchmarks/flapping_wing.py`: `reconstruct_wing_body_forces`, `body_frame_overall_match`;
  - `benchmarks/wing_kinematics.py`.
- **Docs:**
  - `docs/coordinate-convention.md`;
  - `examples/flapping_wing/RESULTS.md`;
  - `examples/prelim_sweep/README.md` and `examples/prelim_sweep_fine/README.md`;
  - `docs/aerodynamics_validation/roadmap.md` (a one-line pointer);
  - `openspec/project.md`;
  - `docs/future-work.md` (#222 tracking, PR 2);
  - `docs/CHANGELOG.md` (last commit of PR 1b and PR 2).
- **Left unedited, by design:**
  - the comments in `inputs.3d.validation` (sha256-pinned to `run_metadata_t2a.json`);
  - `inputs.3d.convergence_medium` and `inputs.3d.convergence_fine`, kept identical to it except
    `amr.n_cell`, as the grid-convergence spec requires;
  - `examples/settling_check/` (committed records).
- **Overlap with other work:**
  - #242 and #243 edit the same doc files and the changelog, so PR 1b rebases as they land;
  - #204's worktree and files are not touched.
- **Hardware:** gh-04 (RTX A5000) for about 15–34 GPU-hours, plus about 25 A40-hours on the
  cluster for R3 (`design.md` D7).

## Downstream (re-scoped in PR 2; each is its own later change)

- **#192:** corpus regeneration uses the production box, alongside the existing corpora.
- **#204:** the large-domain decks are redesigned with the decided y treatment.
- **#220:** sizes its domain from the production box.
- **#142 and the parallel IB variant:** the production box carries over. A half-model needs the
  symmetry BC re-checked in `DiffusedIB_Parallel.cpp`.
- **Future two-wing work:** the two-wing domain is non-periodic regardless. R is its single-wing
  baseline.
- **#40 / #219:** CUR_OUT's verdict says whether the boundaries contribute to the chord excess.
- **#211:** the same question for the sphere array; noted only.

## Decided with the user (2026-12-04)

- The decision rule, with the isolated wing as baseline.
- A far-field reference plus one factor at a time.
- Thresholds below the coarse-grid error. Moments are held to the same 2% as forces (values in
  the spec's "Pre-registered constants").
- An inadequate reference is reported, not a stop.
- A failed or declined confirmation falls back to a confirmed box.
- The y options are checked in the order periodic → half-model → isolated.
- R's error factor is measured with a third reference box R3 on the cluster, with a C4 A40 check
  and a fallback to 3 when the trend is not usable. A trend that is not shrinking takes the cap,
  K = 6.
- R3 runs through the cluster runner, which gains an optional `--solver-args`.
- The worktree `.claude/worktrees/decide-boundary-model`.

## Out of scope

- regeneration (#192);
- the #204 study;
- 512³/AMR (#220);
- new kinematics (#142);
- the parallel variant;
- #211;
- the fine grid. A coarse-grid boundary effect is assumed to carry to the fine grid, which is a
  stated caveat.
