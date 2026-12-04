# Pre-registration: coarse-grid domain study of settling (#204)

OpenSpec change `add-settling-domain-check`. This file is the single narrative home of the
study's runs, controls, rule and constants. Its bytes are pinned by every study run record, with
`generate_decks.py` and `src/mosquito_cfd/force_surrogate/settling_domain.py`. Change any of them
after the first run only with a `deviations.json` entry (`file`, `old_sha256`, `new_sha256`,
`reason`, `pr`).

#192's settling check (`../settling_check/`) and its `settling.py` are reused unchanged. The
settling metric, `N*_run`, the tail bound, `SETTLED_TOLERANCE` (1%) and `MAX_NOISE` (6e-4) are
#192's, as pre-registered in [`../settling_check/PREREGISTRATION.md`](../settling_check/PREREGISTRATION.md).

## The question

#192 ended in `stop`: coarse `s55_f115_p30` and `s35_f085_p30` did not settle in 8 beats, in an
8×4×8 box whose lower wall is 4 units below the hinge. The wing's downwash goes −z, toward that
wall. This study asks:

1. Is `s55_f115_p30`'s non-settling an effect of the domain?
2. Does `s35_f085_p30` settle by about 10 beats?
3. Is a "settled" state in the 8×4×8 box the same state the wing reaches with the walls farther
   away?

The answer decides between regenerating the corpora (in which box, with how many beats) and
keeping the 2-beat corpora with a measured caveat.

## Conventions

As in #192: beat `b` is 1-based (the rows with `wingbeat == b − 1`); peaks are per target and per
run; percentages are RMS in percent of peak; `τ` is phase within a beat. A run **settles** when
`settling.evaluate_run` gives it an `N*_run`.

## Runs

All on the coarse grid (dx = 0.125 on every axis), 12 beats each, one at a time on one GPU
(gh-04, RTX A5000), with the coarse image pulled by digest.

| domain | `geometry.prob_hi` | `amr.n_cell` | centre | hinge | offset from `current` | runs |
|---|---|---|---|---|---|---|
| `current` | 8 4 8 | 64 32 64 | (4, 2, 4) | (4, 0.5, 4) | — | `s35_f085_p30`, `s45_f100_p30`, `s55_f115_p30` |
| `large` | 16 8 24 | 128 64 192 | (8, 2, 18) | (8, 0.5, 18) | (4, 0, 14) = (32, 0, 112) cells | `s35_f085_p30`, `s45_f100_p30`, `s55_f115_p30` |
| `zonly` | 8 4 24 | 64 32 192 | (4, 2, 18) | (4, 0.5, 18) | (0, 0, 14) = (0, 0, 112) cells | `s55_f115_p30` |

Run names are `<domain>_<config>`. Boundary conditions are the corpus's: x outflow, y periodic,
z slip walls. In `large` and `zonly` the lower wall is 18 units below the hinge.

Before them: `current_c1_s55_f115_p30` (C1, 400 steps) and the probe `probe_large_s55_f115_p30`
(the `large_s55_f115_p30` deck with `max_step` 400), which measures the large domain's seconds per
step and memory before any long run.

### Decks

`generate_decks.py` builds every deck from the committed coarse corpus deck of its configuration
(`examples/prelim_sweep/inputs/`), and checks with `settling.deck_key_mismatches` that it differs
in exactly its declared keys:

| deck | keys that differ from the corpus deck |
|---|---|
| `current_*` | `max_step`, `stop_time`, `amrex.the_arena_init_size`, `amr.check_int`, `amr.plot_per`, `amr.check_per`, `amr.derive_plot_vars` |
| `large_*` | the `current` set plus `geometry.prob_hi`, `amr.n_cell`, `particle_inputs.x`, `particle_inputs.z`, `particle_inputs.hinge_x`, `particle_inputs.hinge_z` |
| `zonly_*` | the `current` set plus `geometry.prob_hi`, `amr.n_cell`, `particle_inputs.z`, `particle_inputs.hinge_z` |
| C1 | `max_step` (400) and `amrex.the_arena_init_size`; byte-identical to #192's coarse C1 deck |
| probe | the `large_s55_f115_p30` deck with `max_step` 400 |

Values: `amrex.the_arena_init_size = 12884901888` (bytes); `amr.plot_per = 1/(20 f*)`;
`amr.check_per = 1/f*`; `amr.check_int = -1`; `amr.derive_plot_vars = avg_pressure`;
`max_step` and `stop_time` from `derive_run_duration(f*, 12)` (28,235, 24,000 and 20,870 steps
for `f*` = 0.85, 1.0 and 1.15).

Static checks, each its own function: dx = 0.125 on every axis; the centre and hinge offsets are
equal; each offset is a whole number of cells; `geometry_guard.assert_hinge_at_span_root`; every
`amr.n_cell` entry is a multiple of `amr.max_grid_size`; on x and z, the wing markers rotated over
one beat plus `particle_inputs.radius` stay in the domain; the boundary conditions, `ns.cfl`,
`ns.init_iter`, `ns.fixed_dt`, the viscosity and the kinematics keys equal the corpus deck's.

### Field output

Every long run writes 20 plotfiles per beat, triggered by time so each lands at the same phase
every beat (241 for 12 beats, counting t = 0), and one checkpoint per beat (13). Plotfiles carry
`avg_pressure` beside the solver's state. The raw data is kept once, on `Z:`.

## Controls

| id | applies to | check |
|---|---|---|
| C1 | `current_c1_s55_f115_p30`, the first launch | its 400 steps reproduce the committed corpus (`settling.compare_force_csv`, #192's tolerance) |
| C3 | `current_*` long runs | beats 1–2 reproduce the committed corpus |
| C5 | `current_*` long runs | steps `0 .. n − 1` reproduce #192's 8-beat run of the same configuration, `n` being #192's row count after its clamped rows are dropped (18,823, 16,000, 13,913). Same function and tolerance; a failure names the step and the time |
| C4 | every long run and the probe | no interior step below the nominal `ns.fixed_dt` |
| — | `large_*`, `zonly_*` | the corpus comparison is kept as `corpus_difference`, with no pass or fail: a different domain is expected to differ |

C1 is the tooling's first real use. If it exposes a tooling bug, a fix PR re-pins the commit and
C1 is re-run; no long run launches until C1's record validates. Launch order: C1; the probe;
`current_s55`, `current_s45`, `current_s35`; `large_s55`, `large_s45`, `large_s35`;
`zonly_s55`. Each launch needs the user's go-ahead. A failed control stops the work. No run
restarts (#205).

Why C1 and C3 cannot apply outside `current`: they compare against the committed corpus, which
was run in the 8×4×8 box. A different box changes the flow, so a difference there is the
measurement, not a failure.

## Outcome rule

Inputs: the study report's status; study precedence; per run, `n_star`, `max_noise` and
`noise_target` from `settling.build_settling_report` (#192's constants unchanged); and `d12`, the
beat-12 force difference between `large_c` and `current_c` for each configuration `c` and all six
targets:

`d = RMS_i(w_large(τ_i) − L_cur(τ_i)) / P_cur`, where `L_cur` is the current run's beat 12
interpolated periodically and linearly in τ at the large run's samples, and `P_cur` its peak.
Clamped rows are dropped as in `settling`.

With `C = (s35_f085_p30, s45_f100_p30, s55_f115_p30)`, the first matching row wins:

| # | condition | action | `n` |
|---|---|---|---|
| 1 | report status is not `complete`, or study precedence fails | `stop` | — |
| 2 | a `current` or `large` run has `max_noise > MAX_NOISE`, or a `null`/non-finite `max_noise` | `stop` | — |
| 3 | for some `c`: `current_c` settles and `large_c` does not | `keep_two_beat_corpora` (confinement-assisted) | — |
| 4 | every `current_c` settles, and every `d12` ≤ `SETTLED_TOLERANCE` | `regenerate_current_domain_needs_cost_approval` | largest `N*` of the `current` runs |
| 5 | every `large_c` settles | `regenerate_large_domain_needs_cost_approval` | largest `N*` of the `large` runs |
| 6 | otherwise | `keep_two_beat_corpora` | — |

A run missing from the report gives `stop`, naming it.

<!-- domain-rule:start -->
```
1 | report_incomplete_or_precedence_failed | stop
2 | deciding_run_noisy | stop
3 | confinement_assisted | keep_two_beat_corpora
4 | every_current_settles_within_domain_tolerance | regenerate_current_domain_needs_cost_approval
5 | every_large_settles | regenerate_large_domain_needs_cost_approval
6 | otherwise | keep_two_beat_corpora
```
<!-- domain-rule:end -->

### Why these rows

- **Row 3, confinement-assisted.** A configuration that settles only in the confined box has a
  "settled" state the confinement made. A current-domain corpus would train on it; a large-domain
  corpus would need more than 12 beats. The 2-beat corpora end before the wake front reaches the
  current box's lower wall, so they stay, with the caveat measured. It says "confinement", not
  "wall": `large` also moves the x outflow and the span period. A marginal crossing near beat 12
  can fire this row by chance, so `DECISION.md` reports the margins.
- **Row 4's gate.** Both boxes settling does not mean they settle to the same state. Row 4 also
  requires the confined beat 12 to match the large one within #192's 1%, on every configuration
  and target. If it does not, and row 3 has not fired, every large run settles, so row 5 applies.
  The configurations that fail the gate are reported as `confinement_biased`.
- **Row 4 before row 5:** the current box is cheaper and keeps the corpora's geometry, once the
  gate shows it does not bias the settled state.
- **`n` is a coarse-grid count.** #192 found coarse and fine differ (`s45`: 7 coarse, 8 fine). A
  regenerate action means "regenerate after a fine-grid confirmation of N", is projected at `n`,
  `n + 1` and `n + 2`, and needs the user's cost approval.
- **`zonly` is not in rows 2–6.** A control failure or missing record in `zonly` still stops the
  outcome through row 1.

### Verdicts

Recorded beside the action, per configuration, with `s55_f115_p30` as the headline:

| verdict | `current_c` settles | `large_c` settles |
|---|---|---|
| `needs_more_beats` | yes | yes |
| `domain_effect` | no | yes |
| `not_shown` | no | no |
| `confinement_assisted` | yes | no |

`confinement_biased` lists every configuration whose largest `d12` exceeds the tolerance.

### z-only reading (reported, not part of the outcome)

`zonly` differs from `current` only in z (lower wall at 18 instead of 4, upper wall at 6 instead
of 4); what remains between `zonly` and `large` is the x outflow distance and the span period.

- `s55` verdict `domain_effect`, `zonly_s55` settles: "the z walls are implicated (the lower one,
  given the −z downwash)".
- `s55` verdict `domain_effect`, `zonly_s55` does not settle: "the span period or the x outflow is
  implicated".
- any other `s55` verdict: "no attribution: `s55` shows no domain effect".

### The wake flag

A `large` run whose wake front reaches `WAKE_FLAG_DEPTH` below the hinge before beat 12 is
flagged: its verdict cannot be read as free of the wall. The action is unchanged; `DECISION.md`
states the flag beside the verdict, and for `domain_effect` and `needs_more_beats` says the result
holds for a wall 18 units away, not for an open domain.

### Continuity

`build_settling_report`'s own `decision` (#192's rule applied to every run, `zonly` included) is
kept in the report under `settling`, labelled "#192's rule applied to these runs". It is not the
outcome.

## Reported values (not part of the outcome)

Every reported value sits under `reported` with `"part_of_outcome": false`:

- mean CF_z per beat and its drift;
- the force difference between domains at beats 2 and 8, as `d12` is computed, for
  `large`/`current` (each configuration) and `zonly`/`current` (`s55`). Read at beat 2: no wake
  front has reached a wall yet, but the lower wall acts through pressure at once, so a beat-2
  difference well above the noise floor points to any of the lower wall, the upper wall, the span
  period or the x outflow;
- the near-wing velocity difference at matched frames of beats 2, 8 and 12: the median and 90th
  percentile of `‖u_A(x + Δ) − u_cur(x)‖ / u_ref` over #192's near-wing box, `Δ` being the hinge
  offset in whole cells;
- the wake front, as two series per depth in `WAKE_DEPTHS` inside the domain: the downward flux
  `Σ min(w, 0)·dA` over a hinge-relative footprint (x within 3 of the hinge, y ∈ [0, 4]), and over
  the full horizontal plane. Arrival at a depth is the first frame whose flux reaches
  `WAKE_ARRIVAL_FRACTION` of the series' last-beat mean at `WAKE_REF_DEPTH`;
- the measured seconds per step per domain, and projected fine-corpus GPU-hours and disk at `n`,
  `n + 1` and `n + 2` (8, 10 and 12 with no `n`), with two alternatives for the large domain.

## Constants

The tolerance of row 4 is #192's `SETTLED_TOLERANCE`, imported from `settling`, not redefined.

<!-- domain-constants:start -->
```
N_WINGBEATS = 12
FRAMES_PER_BEAT = 20
C5_BEATS = 8
DOMAIN_DIFFERENCE_BEAT = 12
WAKE_DEPTHS = 0.9375, 1.9375, 2.9375, 3.4375, 5.9375, 9.9375, 13.9375, 17.4375
WAKE_REF_DEPTH = 0.9375
WAKE_ARRIVAL_FRACTION = 0.5
WAKE_FLAG_DEPTH = 13.9375
```
<!-- domain-constants:end -->

Each wake depth lands on a cell centre for a hinge at a whole number of cells; only the depths
inside a domain are used.

## Precedence and the freeze rule

- Every study record carries #192's provenance (`settling.git_provenance`) and the SHA-256, at the
  launch commit, of this file, `generate_decks.py` and `settling_domain.py`.
- `settling_domain.check_study_precedence` fails for a record whose study hashes are missing or
  differ from the committed files with no matching `deviations.json` entry. Once the report is
  built, and whenever `domain_report.json` or `DECISION.md` exists, the records must equal the
  manifest's runs and controls, and `probes/` its probes.
- From the merge of the PR that adds this file until the results PR merges, no commit to `main`
  may touch this study's gated files, `settling.py`, #192's `PREREGISTRATION.md` and
  `generate_decks.py`, or the corpus decks in `examples/prelim_sweep/inputs/`.

What this attests: the rule, the outcome mapping and the analysis code were fixed before the
study's data existed. As in #192, this is an attestation, not a proof.

## Limitations

- **Coarse only.** The study cannot separate the domain from the grid. Any `n` is confirmed on
  the fine grid before a regeneration.
- **A deeper box is still a box.** The upper wall moves from 4 to 6 units above the hinge, the
  span period from 4 to 8, and the x outflow from 1.5 to 5.5 units past the tip.
- **The current-domain runs extend #192's existing data.** Their first 8 beats reproduce #192's
  runs (C5), which were seen before this was written.
- **Corpus kinematics.** These are the corpus kinematics, not measured flight. If a later change
  replaces them (#142, or a ν* deck parameter), a regenerate outcome is re-scoped: its `n`
  applies to these kinematics.
- **`zonly` attributes; it does not decide.**
- **The wake flag.** The measured front of #192's coarse `s55` extrapolates to about 14 units
  below the hinge at beat 10–14, so a `large` run may still feel its lower wall late in the run.
