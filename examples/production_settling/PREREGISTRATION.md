# Production-box settling study: pre-registration

OpenSpec change `add-production-box-settling` (advances #204, #192). This file is **gated**: its
SHA-256 is pinned in every run record, with `src/mosquito_cfd/benchmarks/production_settling.py`,
and both freeze when PR 1c (the PR that adds `pins.json`) merges. After that, any edit needs a
`deviations.json` entry.

The normative rules are the spec capability `production-box-settling`, cited below by requirement
name and not copied here. The spec is
`openspec/changes/add-production-box-settling/specs/production-box-settling/spec.md` while the
change is active, and `openspec/specs/production-box-settling/spec.md` after it is archived. The
reasons and estimates are in the change's `design.md`.

All lengths are in chord units. The grid is the coarse one, dx = dy = dz = 0.125, and the hinge is
at (4, 0.5, 4) in every box. Coefficients follow `docs/coordinate-convention.md`.

## What the study asks

In the decided production box, how many beats do the corpus kinematics need to settle (#192's
rule), and does the box stay within 2% of the far field over those beats without being the reason
they settle? Requirements "Study beats and admissibility", "Study box verdict" and "Pre-registered
study outcome".

## Constants

These equal the module's and the spec's table (requirement "Pre-registered study constants"); a
test compares the three. The thresholds and error constants (`TAU_FORCE`, `TAU_MOMENT`, `K_MIN`,
`K_MAX`, `REFERENCE_FRACTION`, `PHASE_START`, `STEP_HEADROOM`) are the boundary pilot's, and the
settling constants are #192's (`src/mosquito_cfd/force_surrogate/settling.py`); neither is
restated here.

<!-- study-constants:start -->
```
STUDY_BEATS = 16
PRODUCTION_FRAMES = 20
REFERENCE_FRAMES = 2
C5_BEATS = 4
PROBE_STEPS = 400
C3_MAX_GRID_SIZE = 16
SETTLING_CUT_BEATS = 8
SENSITIVITY_K = 1.6, 3, 6
K_FLOOR_BORROWED = 3
R3_WINDOW_HOURS = 60
R3_RETRY_HOURS = 18
```
<!-- study-constants:end -->

## Image

Every run uses

```
ghcr.io/talmolab/mosquito-cfd@sha256:bdfbc990f31b446b691126ca6453e816974d00ae5749f2f377d6d55a40f90271
```

the boundary pilot's image, whose IAMReX label equals the IAMReX commit of
`docker/build-args.env` (requirement "Study run set").

## Run table

This table equals the module's (`RUN_TABLE`) and the spec's (requirement "Study run set"); a test
compares the three. Each base deck is `examples/prelim_sweep/inputs/inputs.3d.<kinematics>`.
"frames" is plotfiles per beat; "settle beats" is the number of leading beats over which the run's
own settling is judged.

| run | box | kinematics | role | frames | settle beats | host | C5 reference |
|---|---|---|---|---|---|---|---|
| `P_s35` | `production` | `s35_f085_p30` | `production` | 20 | 16 | `a5000` | none |
| `P_s45` | `production` | `s45_f100_p30` | `production` | 20 | 16 | `a5000` | none |
| `P_s55` | `production` | `s55_f115_p30` | `production` | 20 | 16 | `a5000` | `CONFIRM_s55` |
| `R_s35` | `R` | `s35_f085_p30` | `reference` | 2 | 16 | `a5000` | none |
| `R_s45` | `R` | `s45_f100_p30` | `reference` | 2 | 16 | `a5000` | none |
| `R_s55` | `R` | `s55_f115_p30` | `reference` | 2 | 16 | `a5000` | `R_s55` |
| `R2_s35` | `R2` | `s35_f085_p30` | `reference_2` | 2 | 16 | `a5000` | none |
| `R2_s45` | `R2` | `s45_f100_p30` | `reference_2` | 2 | 13 | `a5000` | none |
| `R2_s55` | `R2` | `s55_f115_p30` | `reference_2` | 2 | 16 | `a5000` | `R2_s55` |
| `R3_s55` | `R3` | `s55_f115_p30` | `reference_3` | 2 | 16 | `a40` | `R3_s55` |
| `C3_s55` | `production` | `s55_f115_p30` | `noise` | 20 | 16 | `a5000` | none |
| `probe_P_s55` | `production` | `s55_f115_p30` | `probe` | 20 | 16 | `a5000` | `CONFIRM_s55` |

Boxes (codes: 2 outflow; no axis is periodic):

| box | prob_lo | prob_hi | n_cell |
|---|---|---|---|
| `production` | 0 −4 0 | 8 8 8 | 64 96 64 |
| `R` | −4 −4 −6 | 12 8 10 | 128 96 128 |
| `R2` | −8 −7 −11 | 16 13 13 | 192 160 192 |
| `R3` | −14 −12 −20 | 22 20 20 | 288 256 320 |

`production` is the coordinate-convention requirement "Decided boundary model"; `R`, `R2` and
`R3` are the pilot's reference boxes. The probe runs the `P_s55` deck with the command-line
override `max_step=400` and nothing else. `C3_s55` is the `P_s55` deck with
`amr.max_grid_size = 16`. `R3_s55` runs on a cluster A40 with the committed workflow
`cluster/R3_s55.yaml` (requirement "Cluster workflow for the R3 run"); every other run runs on
gh-04, an RTX A5000, one at a time.

## Rules

Each rule is the spec requirement named here:

- the decks and their declared keys: "Study decks differ from their base only in declared keys";
- the beats, admissibility and when a run is settled: "Study beats and admissibility";
- the distances, K, ε\* and fallback cells: "Per-beat error budget";
- the box verdict: "Study box verdict";
- the outcome and its precedence: "Pre-registered study outcome";
- the C5 control and its stored status: "C5 control";
- the noise run and the timestep flags: "Study noise and timestep flags";
- launch, records, pins, freeze and deviations: "Study launch" and "Study records and pins";
- the report, its reported items and data products: "Study report and data products are
  reproducible";
- the files the study reads: "Files the study reads are unchanged";
- the decision record: "The study decision is recorded".

## Feasibility (an estimate, not a rule)

From design D3, on the pilot's 4 beats:

- This study's per-beat K gives a worst D + ε\* of 1.34% for `s55` (CF_my, beat 2, K 1.45),
  against the 2% threshold.
- For `s55`, ρ = d1 / d2 falls by 0.12–0.43 per beat over beats 1–4. If CF_mx and CF_mz keep
  falling at their last measured drop, K reaches 3 by about beat 6 and ρ reaches 1 by beats 7–8,
  which makes those cells fallback cells. With no cap on K the gate turns `inconclusive` before
  that: for CF_mx at beat 7, ρ of about 1.11 gives K of about 10 and ε\* of about 1.5%.
- So `holds` through N\* is plausible for N\* ≤ 6–7, and **`box_inconclusive` is the expected
  outcome if N\* ≥ 8**. #192's coarse `s45` settled at 7 and `s35` is expected near 9–10, so
  N\* ≥ 8 is likely. The study runs as designed: its runs are data for the regeneration change
  and for later pilots whatever the outcome.

Cost estimate (design D2): about 54 h on gh-04, one run at a time, and about 41 h for `R3_s55`
on the A40 in parallel. Disk: about 145–150 GB on `Z:`. The probe measures the production box's
seconds per step, plotfile size and final checkpoint size first.

## What each outcome means for the regeneration change

Every outcome goes to the user. No outcome launches a run or a regeneration.

| outcome | meaning for the regeneration change |
|---|---|
| `control_failed` | A C5 control did not pass, so the study's runs are not known to match the pilot's solver. Nothing is concluded; the user decides what to investigate before any rerun. |
| `inadmissible` | A run other than the probe is missing, refused or inadmissible. Nothing is concluded; the run can be repeated with the user's go-ahead. |
| `stop_not_settled` | #192's rule does not settle the production-box runs within 16 beats. The regeneration cannot take N from this study; the `s55` attribution says whether more beats or a different training target is the next step. |
| `box_departs` | The production box is more than 2% from the far field, beyond the reference error, at some beat up to N\*. The regeneration cannot use the production box at N without a new box decision. |
| `box_assisted` | A far-field run does not settle by N\*, so the production box may be what makes the runs settle. The regeneration cannot rely on N from this study. |
| `box_inconclusive` | The reference error is too large, or unbounded, to decide the box through N\*. The regeneration cannot rely on the production box at N without further evidence: a larger reference at those beats (an R4 run) or a reported last `holds` beat of at least N. |
| `settled` | N = N\*: the regeneration change may use N beats in the production box. It is one input to that change, which is gated separately. |

## Data

Raw run directories have one copy on `Z:` under `users/eberrigan/mosquito-cfd/examples/production_settling/`.
The C5 reference CSVs are the pilot's, at
`Z:/users/eberrigan/mosquito-cfd/examples/boundary_pilot/from_gh04/raw/<run>/IB_Particle_1.csv`.
