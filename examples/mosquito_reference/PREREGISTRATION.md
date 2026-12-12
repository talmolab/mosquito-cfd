# Mosquito reference pilot: pre-registration

OpenSpec change `add-mosquito-reference-point` (advances #201, #237, #79). This file is the frozen
copy of the pilot's rules. It is **gated**: its SHA-256 is pinned in every run record, with
`src/mosquito_cfd/benchmarks/mosquito_reference.py`, and both freeze when the PR that adds them
merges, until the PR that adds the records merges. Any edit in between needs a `deviations.json`
entry (see "Deviations"). The normative text is the spec capability `mosquito-reference-pilot`;
the reasons are in the change's `design.md`.

## The question

The [flight-scale page](../../docs/mosquito-flight-scale.md#a-matched-configuration) gives a
matched configuration: the deck values at which our wing reproduces the mosquito's reduced
frequency k and Reynolds number Re_L. Rounded to four significant figures they are the reference
point `mref`: φ₀ = 21.33°, f\* = 1.0, α₀ = 30° and ν\* = 0.02774 (the `MOSQUITO_REF_*` constants
in `src/mosquito_cfd/force_surrogate/constants.py`). Its ν\* is 4.15× below the validated run's.
Nobody has checked that our grids resolve the flow there.

The pilot asks: **is `mref` resolved at least as well as the run we already accept?** It runs
`mref` and the validated point `val` (φ₀ = 70°, f\* = 1.0, α₀ = 45°, ν\* = 0.115) on the same
three grids, box, image and time step, and compares their fine-grid GCIs. The page's
[equivalent-frequency table](../../docs/mosquito-flight-scale.md#equivalent-frequencies) says what
a deck frequency means physically; this file converts none.

## Runs

Every run uses the decided box of the `coordinate-convention` requirement "Decided boundary
model" (x [0, 8], y [-4, 8], z [0, 8], `geometry.is_periodic = 0 0 0`, outflow on every face, the
wing and pivot of the validation deck) with cubic cells at dx = 0.125, 0.0625 and 0.03125
(refinement ratio 2). Every run sets `ns.fixed_dt = 0.00025`, `ns.cfl = 0.6`,
`amr.plot_int = -1` and `amr.check_int = -1`, and `max_step` is
`ceil(round(1.1 · stop_time / ns.fixed_dt, 9))`. The image is the boundary pilot's,
`ghcr.io/talmolab/mosquito-cfd@sha256:bdfbc990f31b446b691126ca6453e816974d00ae5749f2f377d6d55a40f90271`.

The tables below are generated from the module and checked against it by
`tests/test_mosquito_reference_prereg.py`.

<!-- mref-runs:start -->
| run | kinematics | `ns.vel_visc_coef` | `amr.n_cell` | `stop_time` | `max_step` | host | `amrex.the_arena_init_size` |
|---|---|---|---|---|---|---|---|
| `MREF_C` | `mref` | 0.02774 | 64 96 64 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `MREF_M` | `mref` | 0.02774 | 128 192 128 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `MREF_F` | `mref` | 0.02774 | 256 384 256 | 2.25 | 9900 | cluster A40 | 34359738368 |
| `VAL_C` | `val` | 0.115 | 64 96 64 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `VAL_M` | `val` | 0.115 | 128 192 128 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `VAL_F` | `val` | 0.115 | 256 384 256 | 2.25 | 9900 | cluster A40 | 34359738368 |

| probe | deck of | `stop_time` | `max_step` | checks |
|---|---|---|---|---|
| `VAL_F_PROBE` | `VAL_F` | 1.0 | 4400 | stability at the CFL worst case, memory |
| `MREF_F_PROBE` | `MREF_F` | 0.1 | 440 | stability at the lowest ν\*, memory |
| `VAL_C_PROBE` | `VAL_C` | 0.1 | 440 | hardware: A40 against gh-04 |
<!-- mref-runs:end -->

The coarse and medium runs cover 8 beats on gh-04. The fine runs stop at t = 2.25, after the
second graded half-stroke, on a cluster A40 (non-preemptible, 36 h window,
`cluster/fine_runs.yaml`).

**Probes.** Each probe deck is its run's deck with only `stop_time` and `max_step` changed, so
`VAL_C_PROBE` keeps `VAL_C`'s arena although it runs on the A40. The probes run on the A40
before the full runs. A probe is admissible when it reached its own `stop_time`, its
`dt_min_interior` equals `ns.fixed_dt` to rel `DT_REL_TOL`, its force CSV has no non-finite
value, and no line of its log shows AMReX's out-of-memory abort. **The six runs start only if
`VAL_F_PROBE` and `MREF_F_PROBE` are both admissible.**

## Constants

<!-- mref-constants:start -->
```
FIXED_DT = 0.00025
CFL = 0.6
STEP_HEADROOM = 1.1
REFINEMENT_RATIO = 2.0
GRADED_CENTRES = 1.5, 2.0
BEAT1_CENTRES = 0.5, 1.0
EDGE_MARGIN = 0.02
GCI_FLOOR = 0.05
P_OBS_MIN = 0.5
P_OBS_MAX = 3.0
MAX_PHASE_SHIFT = 0.05
DT_REL_TOL = 1e-9
DIAGNOSTIC_WINDOW = 1.25, 2.25
HARDWARE_WINDOW_END = 0.1
```
<!-- mref-constants:end -->

## What is graded

**Half-strokes.** The stroke is φ = φ₀ sin(2πτ), with τ = t·f\* the phase in beats. Mid-strokes
fall at τ ≡ 0 and ½, reversals at τ ≡ ¼ and ¾. A half-stroke window runs from one reversal to the
next. Windows are cut on the step index n = round(t/`FIXED_DT`), with
N = round(1/(f\*·`FIXED_DT`)) steps per beat (4,000 for both kinematics): the half-stroke centred
at τ = c holds the steps n in [round((c − ¼)·N), round((c + ¼)·N)). The graded half-strokes are
centred at τ = 1.5 (φ falling, steps 5,000 to 6,999) and τ = 2.0 (φ rising, steps 7,000 to
8,999), clear of beat 1.

**Peaks.** For each kinematics, graded half-stroke, grid and component (`normal`, `chord`), the
grader drops duplicate t = 0 rows with `dataset.deduplicate_init_iter_rows`, reconstructs the
body-frame coefficients with `reconstruct_wing_body_forces` (each kinematics normalised by its own
force reference), and takes the maximum of |CF| in the window and its phase in beats. Each graded
window must hold every step index of its range; a repeated step index other than 0 makes the run
inadmissible. The maximum, at step n in [lo, hi), must be interior: with
m = ceil(`EDGE_MARGIN`·N) = 80 steps, n − lo ≥ m and (hi − 1) − n ≥ m. The coarse, medium and fine
peaks go to `wing_grid_convergence_3grid` with r = 2 and its default safety factor (1.25).

## The outcome rule

Each of the four (half-stroke, component) pairs is graded. A pair is **comparable** when, for both
kinematics: every peak is interior; `wing_grid_convergence_3grid` returns without an error; the
triple is strictly monotone (two equal values are not); the observed order p_obs is finite and in
[`P_OBS_MIN`, `P_OBS_MAX`] = [0.5, 3], both ends included; and the peak phase moves by at most
`MAX_PHASE_SHIFT` = 0.05 of a beat between the medium and fine grids. A comparable pair
**passes** when gci_fine(mref) ≤ max(gci_fine(val), `GCI_FLOOR`), with `GCI_FLOOR` = 0.05, and
**fails** otherwise.

The outcome is the first that applies:

1. `NOT_GRADED`: a run is missing, its record is refused, or it is inadmissible (each named, with
   the reason);
2. `LESS_RESOLVED_THAN_VAL`: a pair fails (the failing pairs are named);
3. `INCONCLUSIVE`: a pair is not comparable (named, with the reason);
4. `AS_RESOLVED_AS_VAL` otherwise.

A run is admissible only if its record is accepted, it reached its `stop_time`, its force CSV has
no non-finite value, and its `dt_min_interior` (every step but the final one, which the solver
clamps onto `stop_time`) equals `FIXED_DT` to rel `DT_REL_TOL`. With more than three grids of a
kinematics, the triple is the three finest and the others are reported only.

`LESS_RESOLVED_THAN_VAL` would mean that a corpus at the reference point needs a finer grid or
mesh refinement; `INCONCLUSIVE` means three grids do not settle the question. Neither is decided
here.

## Reported, never graded

The report gives the following; the outcome reads none of them:

- per pair: both gci_fine values, the ratio gci(mref)/max(gci(val), `GCI_FLOOR`), p_obs, and the
  peak phase per grid; the same for the beat-1 half-strokes centred at τ = 0.5 and 1.0;
- mean and RMS |CF| per run over [1.25, 2.25), and the distance D between successive grids over
  that window (`boundary_pilot.distance`);
- for the coarse and medium runs, the drift |peak(late) − peak(graded)|/peak(late) per pair, where
  the late half-strokes are the run's last two complete ones paired by stroke direction (τ = 7.5
  with 1.5, τ = 7.0 with 2.0 for an 8-beat run), flagged when it exceeds that pair's gci_fine, and
  the beat-to-beat D over the run's beats;
- for `val`, the values in T3c's window (each series cut to t < 1/f\*, then
  `wing_grid_convergence_from_body_forces`) and T3c's τ = 0.5 half-stroke graded by this rule,
  beside T3c's published gci_fine;
- the Stokes layer √(2ν\*/(2πf\*)) and the convective layer c̄/√Re_L in cells at each grid
  spacing: Stokes 0.75, 1.50, 3.01 cells for `mref` against 1.53, 3.06, 6.12 for `val`;
  convective 0.75, 1.49, 2.99 against 0.84, 1.68, 3.36;
- seconds per step, peak GPU memory when the log gives it, and wall time per run;
- the hardware check: each coefficient's D between `VAL_C_PROBE` on the A40 and the gh-04 `VAL_C`
  rows with t < 0.1, dropping phase < `boundary_pilot.PHASE_START`.

## Assumptions

- **Box.** The decided box was measured on the coarse grid, over 4 beats, at ν\* 0.115 only.
- **Settling.** The half-strokes centred at τ = 1.5 and 2.0 are graded without a settling claim.
  #204 settles the box at ν\* 0.115 only, and the viscous time c²/ν\* is 36 beats for `mref`
  against 8.7 for `val`. The late-cycle drift is what a later corpus uses to size its settling
  length.
- **Kinematics.** The pilot tests our sinusoidal pitch-through-horizontal waveform at the
  mosquito's k and Re_L, not mosquito kinematics (#142).
- **Time step.** `ns.fixed_dt` is not derived from f\*; `stop_time` and `max_step` are. That is
  harmless only because f\* is 1 for both kinematics. With dt fixed, the GCI measures the change
  with dx and IB kernel width at this dt; the space–time cross terms are not separated.
- **Hardware.** Coarse and medium run on gh-04's RTX A5000, fine on a cluster A40. The
  boundary pilot's control C4 matched bit for bit between the two; `VAL_C_PROBE` repeats the check.

## Launch and records

`scripts/mosquito_reference.py launch` runs from a clean checkout of one commit on `origin/main`
and writes `launch.json` (the start commit) outside the checkout. `record` writes
`records/<name>.json` for each run and probe: the deck and its sha256, the image digest, the
IAMReX label, the command, GPU, host, wall time, steps, seconds per step, `dt_min` and
`dt_min_interior`, the force CSV's and run log's sha256, the start commit, the times,
`python_minor`, `gated_sha256` (this file and the module) and `dependency_sha256` (one hash per
definition the module pins). Records are made under CI's Python minor version. Raw run
directories go to the lab share, with file counts and CSV sha256 checked before any local copy is
deleted.

## Deviations

A change to this file, to `mosquito_reference.py` or to a pinned definition between the freeze and
the records PR is accepted only through an entry of `deviations.json`: the item, its old and new
sha256, a reason and the PR. The report refuses records whose pins differ from the current code
without such an entry.
