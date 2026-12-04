# Boundary pilot: pre-registration

OpenSpec change `decide-boundary-model` (advances #247, #248). This file is the frozen copy of the
pilot's rules. It is **gated**: its SHA-256 is pinned in every run record, with
`src/mosquito_cfd/benchmarks/boundary_pilot.py`, and both freeze when PR 1a merges. Any later edit
needs a `deviations.json` entry (see "Deviations"). The normative text is the spec capability
`flapping-wing-boundary-model`; the reasons are in the change's `design.md`.

All lengths are in chord units. The coarse grid has dx = dy = dz = 0.125, and the hinge is at
(4, 0.5, 4) in every box. Coefficients follow `docs/coordinate-convention.md`: CF_x..CF_z are
lab-frame and on the wing, and CF_mx..CF_mz are about the hinge.

## Constants

<!-- boundary-constants:start -->
```
TAU_FORCE = 0.02
TAU_MOMENT = 0.02
TAU_VV_NORMAL = 0.05
TAU_VV_CHORD = 0.10
EPS_INFLATION = 3.0
REFERENCE_FRACTION = 0.5
PHASE_START = 0.05
GATE_CELLS = 2
N_BEATS = 4
STEP_HEADROOM = 1.1
R_MARGIN_RATIO = 1.5
K_MIN = 1.42
K_MAX = 6.0
NOISE_GATE_FRACTION = 0.05
```
<!-- boundary-constants:end -->

## Boxes

Codes: 0 periodic, 2 outflow (p = 0), 3 symmetry, 4 slip wall.

| box | prob_lo | prob_hi | is_periodic | lo_bc | hi_bc | n_cell |
|---|---|---|---|---|---|---|
| R | −4 −4 −6 | 12 8 10 | 0 0 0 | 2 2 2 | 2 2 2 | 128 96 128 |
| R2 | −8 −7 −11 | 16 13 13 | 0 0 0 | 2 2 2 | 2 2 2 | 192 160 192 |
| R3 | −14 −12 −20 | 22 20 20 | 0 0 0 | 2 2 2 | 2 2 2 | 288 256 320 |
| CUR_WALL | 0 0 0 | 8 4 8 | 0 1 0 | 2 0 4 | 2 0 4 | 64 32 64 |
| CUR_OUT | 0 0 0 | 8 4 8 | 0 1 0 | 2 0 2 | 2 0 2 | 64 32 64 |
| Y_PER | −4 0 −6 | 12 4 10 | 0 1 0 | 2 0 2 | 2 0 2 | 128 32 128 |
| Y_HALF | −4 0 −6 | 12 8 10 | 0 0 0 | 2 3 2 | 2 2 2 | 128 64 128 |
| Z_WALL | −4 −4 0 | 12 8 8 | 0 0 0 | 2 2 4 | 2 2 4 | 128 96 64 |
| Z_OUT | −4 −4 0 | 12 8 8 | 0 0 0 | 2 2 2 | 2 2 2 | 128 96 64 |
| X_TIGHT | 0 −4 −6 | 8 8 10 | 0 0 0 | 2 2 2 | 2 2 2 | 64 96 128 |

- R is the far-field reference. R2 and R3 are larger references; every hinge-to-face distance of
  R2 is at least `R_MARGIN_RATIO` times R's, and R3's at least that times R2's.
- Y_PER, Y_HALF, Z_WALL, Z_OUT and X_TIGHT each differ from R in exactly one axis.
- CUR_WALL is the corpus box (z slip walls); CUR_OUT is the validation-demo box (z outflow).
- R3 runs on a cluster A40 (arena 32 GiB); every other box runs on gh-04, an RTX A5000 (arena
  12 GiB).

**Kinematics.** Each box runs with two kinematics: `s55` (s55_f115_p30: 55° stroke, f\* = 1.15,
30° pitch; base deck `examples/prelim_sweep/inputs/inputs.3d.s55_f115_p30`) and `val` (70°,
f\* = 1, 45°; base deck `examples/flapping_wing/inputs.3d.validation`).

## Decks

- A pilot deck differs from its base deck only in: `geometry.prob_lo`, `geometry.prob_hi`,
  `geometry.is_periodic`, `amr.n_cell`, `ns.lo_bc`, `ns.hi_bc`, `max_step`, `stop_time`,
  `amr.plot_int`, `amr.plot_per`, `amr.check_int` and `amrex.the_arena_init_size`.
- `stop_time = N_BEATS / f*`; `max_step = ceil(round(STEP_HEADROOM · stop_time / 5e-4, 9))`
  (7,653 for s55, 8,800 for val); `amr.plot_per = 0.5 / f*`; `amr.plot_int = -1`;
  `amr.check_int = -1`; arena 12884901888 (12 GiB), or 34359738368 (32 GiB) for R3.
- The two C3 decks are CUR_WALL with `amr.max_grid_size = 16` and nothing else changed.
- Decks and `pilot_manifest.json` are LF and regenerate byte for byte (`scripts/boundary_pilot.py
  decks --check`). No existing deck is edited. The manifest's `protected_files` pins the sha256 of
  every tracked file matching `examples/flapping_wing/inputs.3d.*`, `examples/prelim_sweep/inputs/*`
  and `examples/prelim_sweep_fine/inputs/*`.

**Gate.** Before a deck is written, every marker of `examples/flapping_wing/wing.vertex` is posed
with the Python kinematics mirror (`benchmarks/wing_kinematics.py`) at 4,000 phases per beat plus
the stroke and pitch reversals, with the deck's own amplitudes and f\*. For every non-periodic
face, the minimum signed marker distance (negative outside the box) must be at least
`GATE_CELLS · dx`; exactly that value passes. Periodic faces are not checked. The margins are
written to the manifest in cells, rounded to 1e-6.

**Probes** run a committed full deck with the override `max_step=400`.

## Metric

**Coefficients** come from `dataset._extract_config` with a one-row config built from the deck,
then `settling.drop_clamped_rows` and `settling._split_beats`. A run is **inadmissible** (not an
error) if it has fewer than `N_BEATS` complete beats, `_split_beats` raises, or a force value is
not finite.

**Distance.** For box X, kinematics k, beat b and coefficient c ∈ {CF_x, CF_y, CF_z, CF_mx, CF_my,
CF_mz}, `D_X(k, b, c)` is the RMS over X's rows in beat b of the coefficient minus R's (R
interpolated at X's phases), divided by R's peak |coefficient| in beat b. In beat 1, rows with
phase < `PHASE_START` are dropped from both runs before the peak and the RMS are taken. A zero or
non-finite peak, or a non-finite result, gives `D = +inf`.

**van Veen shift** (val only). `S_X(q) = |P_X − P_R| / |P_R|` for q ∈ {normal, chord}. The peaks
come from `reconstruct_wing_body_forces` and `body_frame_overall_match` applied to a beat-1 cut
(t < 1/f\*) of each CSV.

## Error of the reference

- `d1(k, b, c) = D_R2(k, b, c)` (R2 against R).
- `d2(k, b, c)` is R3 against R2 with the D formula, normalised by **R's** peak.
- The pooled value of a per-beat quantity is `sqrt(mean over b ∈ {2, 3, 4} of d²)`, and
  `ρ(k, c)` = pooled d1 / pooled d2.

`K(k, c)` takes the first rule that applies, and its reason is reported:

1. C4 failed: `EPS_INFLATION`, `c4_failed`.
2. R3 inadmissible: `EPS_INFLATION`, `r3_inadmissible`.
3. A pooled d1 or d2 not finite, or pooled d2 = 0: `EPS_INFLATION`, `non_finite`.
4. Pooled d2 < `max(2 · D_noise, NOISE_GATE_FRACTION · τ_c)` (D_noise pooled the same way):
   `EPS_INFLATION`, `below_noise`.
5. ρ ≤ 1: `K_MAX`, `not_monotone`.
6. ρ/(ρ − 1) > `K_MAX`: `K_MAX`, `slow_decay`.
7. Otherwise `max(K_MIN, ρ/(ρ − 1))`: `measured`, or `floored` when `K_MIN` applies.

**Error budget.** `ε*(k, b, c) = K(k, c) · d1(k, b, c) + D_noise(k, b, c)`, where D_noise is the C3
distance of the same kinematics; for `not_monotone`,
`ε* = max(K_MAX · d1, d1 + d2) + D_noise`. The van Veen terms use the same rules per q with
`d1 = S_R2(q)`, `d2` = R3's shift against R2 over `|P_R(q)|`, the gate
`max(2 · S_noise(q), NOISE_GATE_FRACTION · τ_q)`, no pooling, and
`ε*_vv(q) = K_vv(q) · S_R2(q) + S_noise(q)` (or `max(K_MAX · S_R2, S_R2 + d2) + S_noise` for
`not_monotone`).

τ_c is `TAU_FORCE` for CF_x..CF_z and `TAU_MOMENT` for CF_mx..CF_mz; τ_q is `TAU_VV_NORMAL` or
`TAU_VV_CHORD`.

**Adequacy** (`ε* ≤ REFERENCE_FRACTION · τ_c`, `ε*_vv ≤ REFERENCE_FRACTION · τ_q`) is reported for
every (k, b, c) and q. It never stops the pilot.

## Verdicts

Each factor box, CUR_WALL, CUR_OUT and each confirmation box gets one verdict per kinematics, over
all beats and coefficients of that kinematics (and both q for val):

- **doesn't matter**: `D_X + ε* ≤ τ_c` everywhere and `S_X(q) + ε*_vv ≤ τ_q` for both q;
- **matters**: `D_X − ε* > τ_c` somewhere, or `S_X(q) − ε*_vv > τ_q` for some q;
- **inconclusive**: anything else.

A non-finite value never yields "doesn't matter". An inadmissible box counts as **matters**. The
**pooled** verdict of a box is matters if either kinematics' verdict is matters, doesn't matter only
if both are, and inconclusive otherwise. If a C3 run is inadmissible, the user is asked whether to
rerun it; if it is not rerun, or the rerun is also inadmissible, its D_noise and S_noise are +inf.

**Flags.** The report flags any `D_noise > 0.1 τ_c`, and any `dt_min` below 5e-4 other than on the
clamped final step.

**Statements about existing data** use one kinematics each and report the three-way verdict with
the interval `[D − ε*, D + ε*]`: the corpus statement uses CUR_WALL × s55, and the T2a/T4/T3c
statement uses CUR_OUT × val. "Matters" is never written for an inconclusive verdict.

**Defaulted.** An axis is defaulted (toward a later option in its row order) when a cheaper
option's box is inconclusive but would be "doesn't matter" with ε\* replaced by D_noise alone (and
ε\*_vv by S_noise). Defaults caused by force coefficients and by moment coefficients are reported
separately.

## Decision

`decide` returns `CONTROL_FAILED` when C1 failed, then `REFERENCE_INADMISSIBLE` when R or R2 is
inadmissible. Otherwise, treating inconclusive as matters, it chooses per axis from the pooled
verdicts:

| axis | condition | choice | extent | faces |
|---|---|---|---|---|
| y | Y_PER doesn't matter | `periodic` | [0, 4] | periodic |
| y | else Y_HALF doesn't matter | `half_model` | [0, 8] | symmetry low, outflow high |
| y | else | `isolated` | [−4, 8] | outflow |
| z | Z_OUT doesn't matter | `outflow_current` | [0, 8] | outflow |
| z | else Z_WALL doesn't matter | `wall_current` | [0, 8] | slip walls |
| z | else | `outflow_far` | [−6, 10] | outflow |
| x | X_TIGHT doesn't matter | `current` | [0, 8] | outflow |
| x | else | `far` | [−4, 12] | outflow |

**Confirmation.** A production box that equals a box already run is confirmed when that box's
pooled verdict is "doesn't matter"; R is confirmed by definition. The eight matched combinations
are (y, z, x): (periodic, wall_current, current) = CUR_WALL; (periodic, outflow_current, current)
= CUR_OUT; (isolated, outflow_far, far) = R; (periodic, outflow_far, far) = Y_PER; (half_model,
outflow_far, far) = Y_HALF; (isolated, wall_current, far) = Z_WALL; (isolated, outflow_current,
far) = Z_OUT; (isolated, outflow_far, current) = X_TIGHT. Any other production box needs a
confirmation run per kinematics whose pooled verdict against R is "doesn't matter". The user is
asked before any confirmation run; until one is run, it counts as declined.

**Fallback to a confirmed box.** When confirmation fails, is inconclusive or is declined, or a
matched box's own pooled verdict is not "doesn't matter", `decide` returns `DECIDED` tagged
`fallback_to_confirmed`, with the already-run matched box that (a) is "doesn't matter" (R always
qualifies), (b) on every axis has the decided choice or one later in that axis's row order, and
(c) has the fewest cells, ties going to the earlier row of the box table.

## Controls

- **C1 (gating).** CUR_WALL × s55 reproduces the committed `examples/prelim_sweep` s55_f115_p30
  rows: `settling.compare_force_csv` with `dt = 5e-4`, `declared_steps = 3478` (400 for a probe),
  `run_stop_time = 4/1.15`, `reference_stop_time = 2/1.15`, and the tolerance
  `max(1e-9 · max |column|, 1.5 units in the 6th significant figure)`. A failure stops the pilot.
- **C2 (non-gating).** CUR_OUT × val against `run_metadata_t2a.json` `outputs.committed_forces`
  (sha256 pinned in the manifest, de-duplicated before the call), `declared_steps = 2000`,
  `run_stop_time = 4.0`, `reference_stop_time = 1.0`, same tolerance. A failure withholds the
  T2a/T4/T3c statement only.
- **C3.** CUR_WALL with `amr.max_grid_size = 16` against the CUR_WALL run, per kinematics, gives
  D_noise and S_noise: the D formula and the shift with CUR_WALL as the reference, so they are
  normalised by the CUR_WALL run's peaks.
- **C4 (hardware).** A 400-step probe of CUR_WALL × s55 on a cluster A40 against the gh-04 probe.
  It passes when every coefficient's D (over the probe rows with phase ≥ `PHASE_START`, normalised
  by the gh-04 peak within the probe) is at most `0.01 · τ_c`. It is judged right after the probes,
  before R3 is launched. The bit-level `compare_force_csv` result (A40 as run, gh-04 de-duplicated
  as reference, `declared_steps = 400`, both stop times 4/1.15) is reported only. A failed C4 means
  R3 is not used: every K takes `c4_failed`.

**Fallback R′** (only with the user's go-ahead, if R or R2 fails to finish): every non-periodic x or
y face whose coordinate differs from the current box's (x [0, 8], y [0, 4]) becomes a slip wall
(4); every other face is unchanged. Under it, production boxes take R′ codes and matching uses the
fallback boxes. An R3 failure is handled by `r3_inadmissible`, not by R′.

## Launch and records

- `scripts/boundary_pilot.py launch` refuses when `git fetch origin main` fails, the tree is dirty,
  HEAD is not an ancestor of `origin/main`, or the records directory is inside the repository. It
  writes `launch.json` with `start_commit` and the porcelain status. The first record's
  `start_commit` must be an ancestor of (or equal to) every record's.
- Every CFD launch needs the user's go-ahead.
- Every run has a JSON record (fields in the spec requirement "Pilot launch, records, pins and
  provenance"), including `gated_sha256` (this file and `boundary_pilot.py`),
  `dependency_sha256` and `python_minor`.

**Pins.** `dependency_sha256` hashes `ast.dump` of every function in `PINNED_FUNCTIONS` and class
in `PINNED_CLASSES`, and the canonical-JSON value of every constant in `PINNED_CONSTANTS`, as
listed in `boundary_pilot.py`. A closure test checks that every `mosquito_cfd` function, class or
module constant a pinned function uses is itself pinned.

## Deviations

A record is refused when its gated or dependency hashes differ from another record's, its
`python_minor` differs from the interpreter's, its GPU is not the expected one (A40 for `c4_probe`
records, otherwise the deck's `host_class`), its provenance is dirty, its deck matches no committed
pilot or fallback deck, or its IAMReX label differs from `docker/build-args.env`. In the `report`
CLI, a hash that differs from the current code is accepted only when `deviations.json` lists it
with the old and new sha256, a reason and a PR. Fallback decks need the same entry.
