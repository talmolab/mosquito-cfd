# Design: decide-boundary-model

All lengths are in chord units (c = 1). The coarse grid has dx = dy = dz = 0.125, and the hinge is
at (4, 0.5, 4) in every box. The two kinematics are `s55` (s55_f115_p30: 55° stroke, f\* = 1.15, 30° pitch) and `val` (the
validation kinematics: 70°, f\* = 1, 45°). Coefficients follow `docs/coordinate-convention.md`: CF_x..CF_z are
lab-frame and on the wing, and CF_m\* are about the hinge.

The normative rules, the box table and the constants are in the spec delta
`flapping-wing-boundary-model`. The frozen copy for the runs is
`examples/boundary_pilot/PREREGISTRATION.md`. This file gives the reasons.

## D0. What the solver does (fork `f93dc794`; references are file:line)

**Boundary codes and the solves**
- The codes are 0 periodic, 1 inflow, 2 outflow (p = 0), 3 symmetry, 4 slip wall and 5 no-slip.
- Symmetry and slip wall give the same projection BC (Neumann) and the same viscous BC. Only their
  advective ghost fills differ (`NS_BC.H:13-63`, `Projection.cpp:2453-2467`,
  `MacProj.cpp:1197-1211`, `Diffusion.cpp:1905-1945`).

**The IB kernel near a boundary.** The IB kernel is the 4-point Peskin kernel, which reaches 2
cells (`DiffusedIB.cpp:323-329`, `:715-731`).
- Interpolation fills only the periodic and inter-box ghost cells (`:746`).
- Spreading drops force spread past a non-periodic face (`SumBoundary(periodicity)`, `:883`).
- Neither path checks the domain boundary.
- Negative `prob_lo` is safe, because IB indexing uses `ProbLoArray()` (`:698-704`, `:794-800`).

**`particle_inputs.radius` has no effect here.** For this prescribed-motion wing with fewer than 2
particles, it feeds only diagnostics, free-motion terms and collisions, none of which are active
(`:213`, `:490`, `:606`, `:1111-1116`). So the gate does not check the particle sphere. #204's
"reach + radius" margin has the same issue; this is noted for that change.

**Reported forces.**
- `Fx..Mz` are sums of the Lagrangian marker force, with moments about `particle_inputs`
  (4, 2, 4).
- The clamped final step has a short dt, so its force row is not comparable with the others.
- `plot_per` does not change dt.

## D1. Boxes

The table is in the spec ("Boundary pilot box set").

**Integer faces.** Every face is an integer, so the grid lines and the hinge's position within its
cell are the same in every box.

**Wing reach.** The vertex file was posed over 4,001 phases:
- val: x [1.184, 6.816], y [0.341, 3.475], z [3.665, 4.335];
- s55: x [1.528, 6.472], y [0.430, 3.476], z [3.763, 4.237].

**Margins:**
- The current x faces are 9.5 cells (val) and 12.2 cells (s55) past the tip.
- The Y_HALF plane is 2.73 cells (val) and 3.44 cells (s55) from the root.

**R's z depth.** R's z-lo is 10 below the hinge. #204 measured the s55 wake front at 1.35–1.55
units per time unit. That gives 4.7–5.4 units by beat 4 for s55, and about 6.0–6.9 for val when
scaled by tip speed. Both are inside 10.

**R2.** R2 is y ∈ [−7, 13], so that every y grid is 32 cells and the multigrid coarsens evenly.
Its hinge-to-face ratios against R are:

| face | ratio |
|---|---|
| x | 1.5 |
| y-lo | 1.67 |
| y-hi | 1.67 |
| z-lo | 1.5 |
| z-hi | 1.5 |

So `R_MARGIN_RATIO = 1.5`.

**R3** (added at the user's request, 2026-12-04, to measure how fast the box effect decays
instead of assuming it). R3 is x [−14, 22], y [−12, 20], z [−20, 20], with 288×256×320 =
23,592,960 cells. z uses 320 = 2⁶·5 cells so the multigrid coarsens evenly; 296 would stop
early at an odd 37. Its ratios against R2 are:

| face | ratio |
|---|---|
| x | 1.5 |
| y-lo | 1.67 |
| y-hi | 1.56 |
| z-lo | 1.6 |
| z-hi | 1.78 |

R3 needs about 22 GiB of arena, which is over the A5000 cap, so it runs on a cluster A40
(48 GB) with a 32 GiB arena. The coarse corpus image is the same digest the cluster already
ran. R2 has 5,898,240 cells. The fine grid's arena peaked at 7,998 MiB for
8.39M cells (`docs/force_surrogate/fine-grid-pilot-report.md:76`), so R2 needs about 5.5 GiB,
under the 12 GiB cap.

**Y_HALF mirror.** The reflection M = diag(1, −1, 1) gives M·Rz(φ)·M = Rz(−φ) and
M·Ry(α)·M = Ry(α). So the image is the bilateral, in-phase mirror wing. The hinges are 1.0 apart. The two roots
come within 0.68 of each other (2 × 0.341, val, at stroke reversal), and are 1.05 apart at φ = 0.
- That spacing is a modelling assumption (a body width of about one chord), not sourced.
- Y_HALF − R is reported as a measurement of the mirror-wing interaction, as well as a verdict.

## D2. Decks, gate and probes

**Decks.** Each kinematics' base deck is changed only in the declared keys (spec).

**`max_step`.** It has 10% headroom, so `stop_time` ends the run even if CFL shortens some steps.
The headroom value is rounded before the ceiling, because `1.1 · 8000` is `8800.000000000002` in
floating point.

**Files.** Decks are written with LF line endings and covered by `.gitattributes`. The binary rules
for parquet and png still win. Margins are rounded to 1e-6, so the manifest bytes are the same on
every platform.

**Gate.** The gate refuses a box if a posed marker's **signed** distance to any non-periodic face
is below `GATE_CELLS · dx`. A marker outside the domain has a negative distance, so it is refused
by the same check.
- Why 2 cells: the kernel touches a ghost-cell centre only if d + dx/2 < 2·dx, so 2 cells is
  conservative.
- The boundary is exact: a marker at exactly 2·dx passes.

**C3 decks.** CUR_WALL with `amr.max_grid_size = 16`, one for each kinematics.

**Probes.** A probe runs the committed full deck with the override `max_step=400`.

**Fallback decks.** These are generated only after the user's go-ahead. They are committed with a
`deviations.json` entry and added to the manifest, so `--check` and the deck-hash refusal cover
them.

## D3. Metric

**Coefficients.** The pilot builds coefficients through `dataset._extract_config`, using a one-row
config the pilot builds from the deck. That config carries the deck's f\*, stroke and pitch:
1.15 / 55 / 30 for s55 and 1.0 / 70 / 45 for val.

Parity: a CSV rebuilt from the parquet's raw columns plus the moment origin, run through this
path, reproduces `dataset.parquet`'s s55_f115_p30 rows bit for bit. The test exercises
the pilot's config builder.

After that, `drop_clamped_rows` drops the clamped final row, and `_split_beats` splits the beats.

**Inadmissible runs.** A run is inadmissible, without raising, if:
- it has fewer than `N_BEATS` complete beats;
- `_split_beats` raises;
- or any force value is not finite.

**D.** RMS(box − R at the box's phases) / R's peak in the same beat.
- In beat 1, rows with phase < `PHASE_START` are dropped from both runs **before** the peak is
  taken. Taking the peak with the start-up spike included would shrink beat-1 D by 14–35×.
- A zero or non-finite peak or result gives +inf.

**S.** The van Veen shift. It is computed on a beat-1 cut (t < 1/f\*) of each CSV, written to a
temporary file, using the unchanged T2a functions.

**Thresholds.** The user's values sit below the coarse grid's own error. The normal peak changes
−11.7% from coarse to medium and −14.5% from coarse to fine. The chord peak changes by a factor of
2.25.
- The moment threshold equals the force threshold, 2% (the user's decision, 2026-12-04). A
  spanwise load shift is amplified in hinge moments, so moments are held to the same standard.
- The smallest-peak coefficient is CF_my (0.61 for s55). Absolute RMS is reported for every
  coefficient.

## D4. Error of the reference and verdicts

**Error of R.** ε = D_R2 is R2's distance from R, not R's distance from the far field.
- If R's error shrinks by a factor ρ at each reference step, R's error is `d1 · ρ/(ρ − 1)`,
  where `d1` = R2 against R.
- R3 measures ρ = `d1/d2`, pooled per (kinematics, coefficient) over beats 2–4 to reduce noise,
  with `d2` = R3 against R2.
- K = ρ/(ρ − 1), clamped to [`K_MIN` 1.42, `K_MAX` 6]. A trend that is not shrinking, or
  decays very slowly, takes `K_MAX` (the user's choice), so K has no jump at ρ = 1. When the
  trend is not shrinking, ε\* also takes at least `d1 + d2`, because R's error is then at least
  about the change from R2 to R3.
- The pooled value is the RMS of the three per-beat values (beats 2–4).
- K falls back to 3 when R3 cannot be used: C4 failed, R3 inadmissible, a non-finite value,
  or `d2` below `max(2·D_noise, 0.05·τ)`. C3's noise is expected around 1e-9 to 1e-6, so the
  absolute floor is what makes this gate bite.
- The face ratios are unequal (1.5–1.78), and the distance that matters runs from the wing and
  wake. So the measured K can read up to about 15% low at p = 1. This is a known bias.

The assumed fallback, with an error that falls off as L^−p and a margin ratio r = 1.5, is
ε·r^p/(r^p − 1), taking p = 1 (factor 3).
- A slow-decaying wake makes p = 1 plausible.
- An elliptic, pressure-type effect gives p ≈ 3 (factor 1.42), so 3 over-inflates it.
- p < 1 would be under-inflated. This is a stated assumption, not a bound.

**Error budget.** ε\* = K·ε + D_noise, where K is measured (or 3) and D_noise is the C3 value of
the same kinematics. ε\*_vv is formed the same way from the van Veen shifts.

**Adequacy is reported, not a stop.** Adequacy (ε\* ≤ ½τ, so ε ≤ τ/6 at K = 3; a measured K
below 3 relaxes this) is estimated to be about a coin flip on beat-4 CF_z or CF_my. With the 2% moment threshold, it is just as strict for the
moments. The reference runs are most of the cost, so stopping there would waste it.
- Every verdict already carries ε\*, and the rule already reads inconclusive as matters.
- So a large ε\* safely pushes each axis toward R's treatment, and R confirms itself.
- Adequacy is reported for every (k, b, c). Whether an axis defaulted because of the reference
  error is decided by the defaulted test in D5, not by adequacy.

**Verdicts.** A box compared with R gets one of three:
- **doesn't matter**: D + ε\* ≤ τ everywhere;
- **matters**: D − ε\* > τ anywhere;
- **inconclusive**: anything else.

A non-finite value is never "doesn't matter".

## D5. Decision rule

The table and the production extents are in the spec ("Pre-registered decision rule").

**The rule.** For each axis, the decision is the cheapest treatment whose effect doesn't matter,
and the isolated wing otherwise.
- This generalises the user's rule. The user chose the isolated wing as baseline, replaced by the
  half-model when its effect is within threshold. The periodic box (#247's option 3) is cheaper, so
  it is checked first.
- The future two-wing domain is non-periodic whatever this rule picks.

**Already-run boxes.** Eight of the 18 production boxes match a box already run, and each is
confirmed by that box's verdict. R confirms itself.

**No dead end.** A moderately large ε\* can let each factor pass alone while their combination
does not. If confirmation fails, is inconclusive, or the user declines it, the decision falls back
to the cheapest already-run box that "doesn't matter" and is, on every axis, the decided choice or
one later in that axis's row order. Ties go to the earlier row of the box table. A matched box
whose own verdict is not "doesn't matter" also falls back. R always qualifies. The result is tagged `fallback_to_confirmed`, so every completed pilot
ends with a decision.

**Defaulted.** An axis counts as defaulted (toward a later option, not necessarily R) when a
cheaper box is inconclusive but would pass with ε\* = D_noise alone. Because this is a test, DECISION.md's wording follows the
test, not judgment.

**Statements about existing data** use the kinematics that data uses: s55 for the corpora and
val for T2a/T4/T3c. They report the three-way verdict with the interval [D − ε\*, D + ε\*].

**Under the fallback**, the production extents use R′'s face codes, and matching uses the fallback
boxes. DECISION.md names the choice accordingly: there, `isolated` means slip walls 4.5 chords
from the root.

## D6. Controls

| control | what it compares | role |
|---|---|---|
| C1 | CUR_WALL × s55 against the corpus, first 3,478 steps | gating |
| C2 | CUR_OUT × val against `forces_t2a_newconv.csv`, first 2,000 steps (reference de-duplicated) | withholds the T2a/T4/T3c statement on failure |
| C3 | CUR_WALL with `max_grid_size` 16 vs 32, per kinematics | gives D_noise |
| C4 | CUR_WALL × s55, 400-step probe on an A40 against the gh-04 probe, judged against 0.01·τ before R3 launches | gates the use of R3; on failure K falls back to 3 |

**C3's expected size.** The IB spreading uses atomics and reductions whose order depends on the
decomposition. So C3 is expected to be around 1e-9–1e-6, far below τ. Repeats of the same deck need
no noise term: the settling E0b check matched 12,000 rows bit for bit except two step-1 values
at 7e-16 or less.

## D7. Runs, cost, order and fallback

**Runs.** 20 full runs (18 on gh-04 and the 2 R3 runs on an A40), 2 C3 runs, the C4 A40
probe, and 0 or 2 confirmation runs (at most one confirmation box, run with both kinematics).
- **R3 on the A40:** about 6.0 s per step (the A40 fine-grid rate of 2.14 s/step for 8.39M
  cells, scaled by cell count). That is about 11.7 h for s55 and 13.4 h for val, so about
  **25 A40-hours**.
- R3 runs through the existing single-config Argo runner, which gains an optional
  `--solver-args` (user decision, 2026-12-04) for the probe override `max_step=400`; the R3 arena
  is set in its deck.
- On the preemptible class, a run that is evicted restarts from step 0, because there is no
  checkpoint. A restart fits the 20 h limit only if the eviction comes before about 8 h (s55)
  or 6.5 h (val). A later eviction, or two evictions, do not fit. Before launch, the user sees the
  quota and decides between preemptible and non-preemptible. Restarts and retry counts are
  recorded.
- Cell-steps: 8.63e10 (8 boxes) + 8.82e10 (R2) + 0.20e10 (C3) = 1.76e11.
- Affine cost fit from gh-04's measured rates: 0.059 s per step + 0.25 µs per cell-step, which
  gives about **15 GPU-h**. The upper bound is **34 GPU-h**, at 0.70 µs per cell-step, which is
  the coarse grid's whole per-step time divided by its cells, overhead included.
- A confirmation run costs up to an R-sized run: about 0.9 h (s55) or 1.0 h (val) on the affine
  fit, so about 1.9 h per confirmation box.
- Probes add under 2 h.

**Order:**
1. PR 1a merges.
2. Launch from a clean main.
3. Go-ahead → probes of all 22 runs, plus the C4 A40 probe.
4. Summary to the user.
5. Go-ahead → R, R2, both CUR_WALL runs and both C3 runs on gh-04, and R3 on the cluster in
   parallel. K and ε\* then exist.
6. The other boxes.
7. The report.
8. Go-ahead → confirmation runs, if needed.
9. PR 2.

**Fallback R′** (needs the user's go-ahead). If R or R2 fails to finish:
- every far x and y face becomes a slip wall;
- both z faces stay outflow.

z-hi still carries all of the entrainment inflow through a p = 0 face. The fallback moves the
backflow to that face, far above the wing; it does not remove it. Far faces are any faces whose
coordinate differs from the current box's.

## D8. Records, pins and data products

**Records** are written **outside the checkout**, to a records directory on gh-04. The launch tool
refuses a records directory inside the repository. Records are copied into the PR 2 branch. Each
launch therefore sees a clean tree, and the reused `settling` provenance (which exempts only
`examples/settling_check/records/`) stays valid.

**`launch` rules:**
- it runs `git fetch origin main`, and a failed fetch is a refusal;
- it requires a clean tree;
- it requires HEAD to be an ancestor of `origin/main`;
- it records `start_commit`.

The first launch's `start_commit` is the pilot base. Every later record must contain it.

**Pins:**
- `gated_sha256` covers `PREREGISTRATION.md` and `boundary_pilot.py`.
- `dependency_sha256` covers the reused functions by a sha256 of `ast.dump`, so comments and
  formatting do not count. The functions are listed in the explicit tuples `PINNED_FUNCTIONS` and
  `PINNED_CONSTANTS`, and a closure test checks that every `mosquito_cfd` function or module
  constant a pinned function uses is itself pinned. That includes `_extract_config`'s
  normalization chain (`compute_force_reference`, `compute_moment_reference`,
  `shift_moment_reference`, `force_on_wing`, `compute_force_coefficients`,
  `compute_moment_coefficient`) and constants such as `R_GYRATION`, `SPAN`, `CHORD`, `RHO`,
  `COMPLETE_FRACTION`, `CLAMP_SLACK` and the compare tolerances. The starting list is:
  - `_split_beats`, `_dist`, `drop_clamped_rows` and `compare_force_csv`;
  - `_extract_config` and the private helpers it calls;
  - `deduplicate_init_iter_rows`, `reconstruct_wing_body_forces` and `body_frame_overall_match`;
  - the kinematics functions;
  - plus the values of the module constants they read.
- An unrelated edit to those files does not count. A pinned-source change needs a `deviations.json`
  entry.
- PR 2's tests compare the pins recorded in the records with `deviations.json`. They do not compare
  them with pins recomputed on a newer main, so a later upstream edit does not fail PR 2.
- The gh-04 checkout is not pulled between launches. It is pulled, fast-forward only, only when
  `launch` refuses because HEAD is no longer an ancestor of `origin/main`. The first
  `start_commit` stays an ancestor.
- `gated_sha256` is also checked against the recorded values in PR 2's tests.
- `python_minor` is recorded, because `ast.dump` output changes between Python minor versions.
  The repository pins 3.11.

**Report.** `boundary_pilot_report.py` is not gated. It regenerates `pilot_report.json` from the
committed `pilot_coefficients.parquet` and the records. The test compares against a committed
fixture, with 1e-12 relative tolerance plus an absolute floor of 1e-15.

**Raw runs** stay on gh-04 and are copied once to the cluster share.

**After archive.** PR 2 adds a "Decided boundary model" requirement. The pilot requirements stay,
because they govern the committed pilot artifacts.

## D9. Risks

- **Symmetry BC with IB has never been exercised.** The kernel stays at least 2.7 cells from the
  plane, and symmetry's solve BCs equal a slip wall's, which has IB precedent.
- **This is a coarse-grid result.** It is stated as a caveat.
- **Factor interactions** are seen only through the production-box confirmation.
- **p is assumed**, as described in D4. Non-monotone convergence, where R2 happens to be close to
  R, would also understate ε.
- **Mixed hardware.** R3 runs on an A40 and the rest on A5000s. C4 checks 400 steps of a
  small box. Drift over 4 beats on a large decomposition is not measured, and the `d2` gate
  uses decomposition noise, not hardware drift. This is accepted, because the settling work
  showed bit-identical results across the two GPUs.
- **#204** has the same radius issue as D0, and will edit `settling.py`. Only edits to the pinned
  functions matter.
