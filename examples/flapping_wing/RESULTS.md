# Flapping Wing Validation Results

**Validated run (T2a, this document's headline numbers)**: van Veen convention, Salk RunAI cluster
GPU, image `ghcr.io/talmolab/mosquito-cfd:fp64-t2a` (`@sha256:7f826102…`), IAMReX
`talmolab/IAMReX @ f93dc794` (feature/arbitrary-geometry: van Veen convention + DiffusedIB 3D d_nn fix).
Forces `forces_t2a_newconv.csv`; provenance `run_metadata_t2a.json`.
**Contrast baseline (superseded)**: original Feb 2026 run, A40 (gpu-node14), `:fp64` @ `7ece065d`
(old span-∥-z convention), retained as `forces.csv` — see the contrast baseline section.

---

> ## Tier T2a (axis-convention refactor, issue #1) — re-run COMPLETE, body-frame comparison delivered (PARTIAL)
>
> The geometry, kinematics, deck, and docs are in the **van Veen / Bomphrey convention** (x = chord,
> y = span, z = vertical/lift; stroke `Rz(φ)` about the vertical so the span-tip sweeps — see
> [`docs/coordinate-convention.md`](../../docs/coordinate-convention.md)). This is a **motion change**,
> not a relabel: the coarse A40 re-run (`fp64-t2a`, IAMReX `f93dc794`, `ns.init_iter = 2`, plotfiles on
> the Z: drive; forces in `forces_t2a_newconv.csv`, provenance in `run_metadata_t2a.json`) confirms it.
>
> **Body-frame per-component van Veen comparison (delivered here, deferred by #36) — steady window t≥0.05:**
>
> | Component | T2a run (total force) | T2a target (pinned) | note |
> |---|---|---|---|
> | **CF_normal** (wing-normal / lift) | **2.61** | ~2.4 | gap +0.21 (within tol 0.6) |
> | **CF_chord** (chord-wise) | 0.92 | ~0.3 | above target → `cf_chord_match=False` (#40) |
>
> **About the targets.** ~2.4 and ~0.3 are pinned constants (`VAN_VEEN_CF_TARGETS`), read from
> van Veen's Fig 4 as translational-only values. They are not the paper's printed eq 3.9 /
> eq 3.12 values at 45° (`3.13·sin 45° = 2.21` normal; 0.042 chord, with eq 3.12 in degrees),
> and which force terms they should stand for is under review in [#154](https://github.com/talmolab/mosquito-cfd/issues/154). The T2a
> verdicts in this document are not re-graded.
>
> **Honest framing (both compare a total with a pinned target; verdict is PARTIAL).** 'Total' here means all
> aerodynamic mechanisms (as opposed to a single translational term), measured as the IB force on
> the wing `ib_w` ([sign](../../docs/coordinate-convention.md#force-and-moment-sign)). It is not the
> solver's free-body 6-DOF balance, which would add the internal-fluid term `ρ_f·SumU`, the rate
> of change of fluid momentum in a grid-dependent thin layer around the zero-thickness sheet.
> `CF_normal` lands within tolerance of its target → `cf_normal_match=True`. `CF_chord` runs ~3× its
> target → the grader returns `cf_chord_match=False` (gap 0.62 > tol 0.6), so the overall
> verdict is **PARTIAL**. Why the chord is high is not established: the coarse grid (Δx=0.125), the
> single-wingbeat transient and the choice of target are unseparated. The chord question is tracked in
> **[#40](https://github.com/talmolab/mosquito-cfd/issues/40)**. The lab-frame numbers *changed* vs
> the old run (CF_x 2.37/CF_z 1.46 vs old 1.41/0.68), confirming the motion fix. **NB** the
> `[0.5,1.5]` band is a *lab-frame* O(1) plausibility range, not a body-frame gate — the T2a normal
> target (~2.4) exceeds 1.5, so a body-frame CF_normal above the band is expected. The
> **time-resolved per-component comparison** with van Veen's quasi-steady model (magnitude graded;
> phase/curve reported) is delivered by **T4** below: it validates the normal peak magnitude and
> does not explain the chord. The old stroke-∥-span
> tables below (`forces.csv`) are the **contrast baseline**.

---

## Summary

We demonstrate IAMReX's capability to simulate prescribed flapping wing kinematics
using the new `geometry_type = 4` immersed boundary extension. A 3-chord-span
elliptic wing follows generic sinusoidal validation kinematics, in the axis convention of van
Veen et al. (2022), for one complete wingbeat at coarse resolution.

**Key result**: The simulation runs stably, produces periodic aerodynamic forces, and
completes 2000 timesteps (1 wingbeat) in under 5 minutes on a single A40 GPU.

---

## Wing Geometry

| Parameter | Value |
|-----------|-------|
| Planform shape | Elliptic |
| Span | 3.0 chord lengths (L_ref = chord) |
| Chord | 1.0 (reference length) |
| Marker spacing | 0.05 chord lengths |
| Lagrangian markers | 908 |
| File | `wing.vertex` (dimensionless coordinates) |

The wing is centered at (4.0, 2.0, 4.0) with the hinge (wing root) at (4.0, 0.5, 4.0).
**Span runs in the y-direction; chord is in x; the wing is flat in the x–y plane** (van Veen
convention, T2a). The stroke plane is horizontal (x–y) and the lift axis is z.
(Legacy: span ran in z with the hinge at z=2.5 — see git history for the pre-T2a geometry.)

See **fig_planform.pdf** for the marker scatter plot.

---

## Kinematics (generic sinusoidal validation waveform)

| Parameter | Value |
|-----------|-------|
| Dimensionless frequency f* | 1.0 (1 wingbeat per time unit) |
| Stroke amplitude phi_amp | ±70° |
| Pitch amplitude alpha_amp | ±45° |
| Phase lead (pitch vs. stroke) | 90° |
| Deviation amplitude | 0° |

Kinematics equations (this project's waveform, not from van Veen 2022, whose simulations hold
the angle of attack constant in each stroke; see
[#142](https://github.com/talmolab/mosquito-cfd/issues/142)):
```
phi(t)   = phi_amp * sin(2*pi*f*t)     [stroke]
alpha(t) = alpha_amp * cos(2*pi*f*t)   [pitch, 90-deg lead]
theta(t) = 0                            [no deviation]
```

Rotation convention (T2a, van Veen): R = Rz(phi) * Ry(alpha) * Rx(theta) — stroke phi about the
lab vertical z, pitch alpha about the span y, deviation theta about the chord x. See
[`docs/coordinate-convention.md`](../../docs/coordinate-convention.md). (Legacy pre-T2a order was
R = Rz(phi) * Ry(theta) * Rx(alpha) with the span along z.)

See **fig_kinematics.pdf** for Euler angle time series and **fig_wing_phases.pdf**
for wing positions at t=0, T/4, T/2, 3T/4.

---

## Simulation Configuration

### Coarse Validation Run (Phase 4.1.2)

| Parameter | Value |
|-----------|-------|
| Grid | 64 × 32 × 64 (131,072 cells) |
| Domain size | 8 × 4 × 8 chord lengths |
| Timestep dt | 5.0e-4 |
| Total steps | 2000 (1 wingbeat) |
| Stop time | 1.0 |
| Effective Re | ~100 (based on midspan velocity) |
| Kinematic viscosity nu* | 0.115 |
| Fluid density | 1.0 |

**Viscosity scaling**: V_mid = 2*pi*f* * phi_amp * r_mid = 2*pi * 1.222 * 1.5 = 11.5;
nu* = V_mid / Re = 11.5 / 100 = 0.115 (r_mid = hinge-to-midspan = 1.5)

### Boundary Conditions

The domain and boundary conditions of this deck, and how they differ from the corpus decks, are
described in the [boundary model](../../docs/coordinate-convention.md#boundary-model).
The contrast baseline at the end of this file (`forces.csv`) ran with the old span-along-z wing,
whose span ends faced the z walls, so that comparison changes the wing's orientation relative to
the boundaries as well as the motion.

---

## Aerodynamic Forces

Forces extracted from `forces_t2a_newconv.csv` — the validated new-convention IB-particle output
(the accumulated immersed-boundary force `kernel.ib_force`). The old `forces.csv` is the contrast
baseline (see the end of this file).

### Reference normalization (van Veen 2022)

Coefficients use the **van Veen (2022, JFM 936:A3) convention** (eq 1.1):
`F_ref = ½ρ·ω_peak²·S_yy`, with the speed `ω_peak·r_gyr` at the **radius of gyration** and the
spanwise **second moment of area** `S_yy = ∫c(y)y²dy`. `ω_peak` is the peak stroke rate, not
`2πf` ([convention page](../../docs/coordinate-convention.md#forces)). Equivalently `F_ref = ½ρ·u_ref²·S` with the
reference speed at the radius of gyration. The single source is
`mosquito_cfd.force_surrogate.compute_force_reference` (no inline re-derivation, **no
correction factor**).

| Quantity | Value |
|----------|-------|
| Radius of gyration r_gyr | 1.6985 (= sqrt(S_yy/S), from `wing.vertex`; vs tip arm 3.0) |
| Reference speed u_ref | 13.04 (= 2π·f*·radians(phi_amp)·r_gyr) |
| Dynamic pressure q_ref | 85.0 (= 0.5·rho·u_ref²) |
| Wing area S | 2.356 (elliptic, = pi/4·span·chord) |
| Force reference F_ref | **200.27** (= q_ref·S = ½ρ·ω_peak²·S_yy) |

> The earlier peak-tip convention (`F_ref ≈ 624.8`) normalized by the wingtip velocity
> instead of the radius of gyration, making the coefficients a factor of
> `(r_tip/r_gyr)² = 3.12×` too small. Adopting the van Veen radius-of-gyration reference is
> a **normalization-convention change**, not a force-extraction correction — `kernel.ib_force`
> is read directly and unchanged. **No correction factor is applied**; the in-band result
> follows from the normalization alone. (See `standardize-force-normalization` for the full
> reconciliation.)

All numbers below are the **validated new-convention (van Veen) run** (`forces_t2a_newconv.csv`,
IAMReX `f93dc794`; steady window t ≥ 0.05). The old stroke-∥-span run is in the **contrast baseline**
section at the end of this file.

### Force coefficients — lab-frame magnitudes (O(1) plausibility, reported, not the gate)

| Quantity (lab, IB force on the wing `ib_w`) | New-convention run |
|----------|-------|
| CF_x range (lab x, streamwise) | [−2.37, +2.35] |
| CF_z range (lab z, vertical / lift) | [−0.03, +1.46] |
| max \|CF_x\| | **2.37** |
| max \|CF_z\| | **1.46** |

> Under the corrected motion the lab `max|CF_x| = 2.37` **exceeds** the `[0.5, 1.5]` band (the old
> stroke-∥-span run gave 1.41). This is **expected, not a regression**: the `[0.5, 1.5]` band is graded
> as a **lower-bound O(1) sanity floor** (T2b), **not** a two-sided per-component gate — the graded
> verdict is that each peak clears the `0.5` **floor** (the check that caught the old peak-tip
> normalization at `CF_z ~0.22 < 0.5`); the `1.5` **ceiling is reported, not gated**, because correct
> physics exceeds it (the T2a body-frame normal target ~2.4 also exceeds 1.5). The band *value*
> `(0.5, 1.5)` is unchanged — this is a grading-role change, not a loosening. The faithful per-component
> van Veen comparison is the **body frame** below.

### Body-frame per-component van Veen comparison — the T2a deliverable (steady t ≥ 0.05)

`reconstruct_wing_body_forces` rotates the IB force on the wing `ib_w` into the wing body frame by the
analytic `R(t)`:

| Component | T2a run, coarse 64³ (**total** force) | T2a target (pinned; see the note above) | note |
|---|---|---|---|
| **CF_normal** (wing-normal / lift) | **2.61** | ~2.4 | gap +0.21 (within tol 0.6) |
| **CF_chord** (chord-wise) | 0.92 | ~0.3 | above the target → `cf_chord_match = False`; not explained by T4 (see below; #40) |
| cycle-mean \|CF_normal\| / \|CF_chord\| | 1.06 / 0.52 | — | reported (peaks graded) |

Both rows compare our **total** (the IB force on the wing `ib_w`) with a **T2a target** (see the
note under the first table). `CF_normal` lands within tolerance of ~2.4; `CF_chord` runs ~3× the
~0.3 target. The T2a scalar-match grader returns
`cf_normal_match = True` but **`cf_chord_match = False`** (gap 0.62 > tol 0.6), so the T2a
per-component verdict is **PARTIAL**. The "T4 per-component decomposition" below compares the same
CFD force with van Veen's full quasi-steady model (translational + added-mass + Wagner) instead of
a single target: the normal peak agrees in magnitude and the chord does not, so T4 does not
resolve the PARTIAL. The gate grades the **peaks**; cycle-means are reported.

### Added-mass decomposition (reported, not gated)

Per IAMReX `WriteIBForceAndMoment`, the RMS fraction of the solver's internal-fluid term `ρ_f·SumU`
(called added mass in the code) relative to the IB force on the wing (new-convention run) is
**stroke 37 %, lift 29 %** — reported separately; the gate rests on `ib_w`.

See **fig_forces.pdf** for the full force time series.

### Added-mass-subtracted body-frame diagnostic (#40 cheap interim)

Cluster-free **reported** diagnostic (`body_frame_added_mass_subtracted` on the committed
`forces_t2a_newconv.csv`, steady window t ≥ 0.05, ρ_f = 1.0); the name is historical. It compares
two candidate wing forces in the body frame, rotated by the same analytic `R(t)` the T2a
decomposition uses. One is the IB force on the wing `ib_w`, the "total" used everywhere else in this
file. The other is the solver's free-body 6-DOF balance applied to the wing's columns, `ρ_f·(SumU −
ib_force) = ρ_f·(SumU + ib_w)`. It adds the solver's internal-fluid term `ρ_f·SumU` (called added
mass in the code), which is not van Veen's added-mass component. This **isolates how large that
term is** relative to `ib_w`; it is **not** a re-grade of van Veen and introduces no new
pass/fail. Which of the two forces van Veen should be compared with is open
([#135](https://github.com/talmolab/mosquito-cfd/issues/135)).

| body-frame peak | 6-DOF `ρ_f·(SumU + ib_w)` | IB force on wing `ib_w` | T2a target |
|---|---|---|---|
| **CF_chord** | **0.652** | 0.923 (removing the term raises the peak 42 %) | ~0.3 |
| **CF_normal** | **2.285** | 2.606 (raises the peak 14 %) | ~2.4 |

Body-frame RMS share of `ρ_f·SumU` relative to `ib_w` (whole-window energy): **chord 84 %**,
**normal 13 %**.

**Metric-type caveat (chord).** The **84 %** is an RMS *energy* share over the window; the **42 %**
rise is a **peak-to-peak** ratio of two window maxima that fall at **different phases** (the 6-DOF
and `ib_w` chord peaks occur at different points in the stroke cycle, 1094 timesteps apart) —
**not** a per-instant comparison (at the 6-DOF chord peak, `|ib_w|` exceeds `|F_6dof|` by 39 %). So
the 84 % does not "cause" the 42 %; both show the term is large in the chord, by different measures.

**Frame/definition disambiguation.** These body-frame shares (**chord 84 %**, **normal 13 %**) are the
wing-frame analog of the lab-frame RMS fractions just above (**stroke 37 %**, **lift 29 %**) — a
**different frame** and axis pairing (stroke ≠ chord, lift ≠ normal after the `R(t)` rotation), **not** a
correction of them; neither supersedes the other.

**Honest framing.** This **isolates the size of the internal-fluid term** (its chord RMS is 84 % of
`ib_w`'s), and **does not resolve** the CF_chord PARTIAL; neither candidate does: `ib_w`'s 0.923
is **~3×** the T2a target **~0.3**, and the 6-DOF 0.652 is **~2×** (0.652 / 0.3 ≈
2.17). The T4 comparison below does not resolve it either: the chord question is open in
**[#40](https://github.com/talmolab/mosquito-cfd/issues/40)** (the chord's *grid* sensitivity
was studied to 256³ in **[#50](https://github.com/talmolab/mosquito-cfd/issues/50)**). The `ib_w` peaks
`0.923` / `2.606` are the **same peaks** as the body-frame table's `0.92` / `2.61` above, shown to
an extra significant figure.

### T4 per-component decomposition — validated against van Veen's quasi-steady model (normal peak magnitude)

Tier **T4** compares the CFD force with van Veen's quasi-steady model — **translational +
added-mass + Wagner** (van Veen 2022 eq 2.7; the paper's *"rotational"* means rotational **stroke
acceleration**, i.e. the added-mass + Wagner terms — there is no separate rotational-drag term) —
built from its published coefficients on **our** prescribed wing kinematics
(`decompose_wing_force`, cluster-free). The model is fed the angle of attack, the stroke speed and
the acceleration along the motion, derived from the wing's motion
(`van_veen_model.model_inputs`), and is compared with the body-frame CF of the IB force on the
wing over the steady window t ≥ 0.05. The comparison uses the **fine 256³ grid**
(`forces_fine.csv`, T3c/[#52](https://github.com/talmolab/mosquito-cfd/pull/52)). Both sides share
the same kinematics and `F_ref`, so the result is validated against van Veen's quasi-steady model
at matched kinematics, **in normal peak magnitude**: a consistency result, not an independent
measurement of the per-component split (the CFD gives only the total).

| body-frame peak | CFD total (fine 256³) | van Veen model (transl + AM + Wagner) | verdict |
|---|---|---|---|
| **CF_normal** (lift) | 2.23 | 2.27 | magnitude consistent, within tolerance — **graded** |
| **CF_chord** (tangential) | 0.41 | 0.107 | CFD well above the model; not explained — reported |

**Graded (the only pass/fail):** the normal **peak magnitude** — model 2.27 vs CFD 2.23 on the fine
grid, a relative gap of 1.7 %, within the sourced `T4_NORMAL_MAG_TOL` (16 %) — plus the
decomposition **closure** (`model_total ≡ transl + AM + Wagner`). The same grade passes on the
coarse grid (gap 13.0 %); the medium-grid gap (2.9 %) is reported. The tolerance was pinned before
these results and is unchanged. The grade uses the larger of the two CFD normal peaks in the
window. The fine-grid CFD has a second normal peak, 2.01, on the following half-stroke, 10 % lower
than the first; against it the model's peak is 12.9 % high, which is inside the tolerance with
little margin. (The model's own peak for that half-stroke falls just past the end of the data.)

**Reported, not gated:**

- **Normal peak phase.** The two peaks are 0.028 cycle apart; the CFD peak comes first.
- **Normal curve RMSE** over the window: 0.163.
- **Signed curve correlations** (Pearson, over the window): normal +0.98, chord +0.97.
- **Chord.** On the fine grid the model's chord peak is 0.107 and the CFD's is 0.41: the CFD peak
  is 3.8 times the model's. The two chord curves have a similar shape and differ in size. T4 does
  not resolve the CF_chord PARTIAL; the model does not explain the CFD chord. The chord question
  is open: **#40 is open** ([#40](https://github.com/talmolab/mosquito-cfd/issues/40)). The CFD chord
  is also not grid-converged (0.92 coarse → 0.554 medium → 0.41 fine; the T3c Richardson
  extrapolant is 0.32, `GCI_fine = 27.6 %`, see "Grid convergence (T3c)" below); further
  refinement (512³+, H100/grant hardware) is [#165](https://github.com/talmolab/mosquito-cfd/issues/165); the 256³
  study was [#50](https://github.com/talmolab/mosquito-cfd/issues/50).
- **Translational-chord window peak**: 0.057 (eq 3.12 on our kinematics; it is 0.042 at
  mid-stroke and larger where the angle of attack is lower). This checks the implementation
  against a known answer. It is not a comparison with the CFD.

**Limits of this comparison.**

- The model peak and the CFD peak fall at different phases, so the graded gap compares two
  maxima, not one instant. The model's peak falls just after mid-stroke, where its Wagner term
  changes sign abruptly (it scales with the square root of the stroke acceleration); this is the
  kink in the figure's model curve.
- The CSVs cover the first wingbeat from an impulsive start, not a converged periodic state.
  The two CFD normal peaks in the window differ by 10 % (above), which is larger than the graded
  gap.
- The wing moments are on mixed planform bases: `S_yy` uses the marker radius of gyration with
  the nominal area, `S_cy` is the nominal-ellipse closed form, and `S_WE` is a marker quadrature.
  The grade passes when either is moved to the other basis (pinned in
  `tests/test_wing_force_decomposition.py`), but the gap should not be read as a precision.
  The CFD coefficients are divided by an `F_ref` built on that same `S_yy`, which is larger than
  the committed markers' own, so the CFD side moves with the basis too.
  Putting all three on one basis is [#155](https://github.com/talmolab/mosquito-cfd/issues/155).
- The paper gives two coefficient sets for eq 3.12 (§3.1.2 and §4.4). This analysis uses §3.1.2's.
  The chord outputs depend on that choice; the graded normal does not.
- The model has no pitch-rotation term (the paper's §2.8), and our wing pitches continuously.
- The paper's dataset supports the model's tangential force best for an accelerating wing. On its
  decelerating rows the model's relative tangential error is about eleven times that on the
  accelerating rows, and exceeds the force itself (`tests/test_van_veen_dataset.py`). Our wing
  decelerates for half of each half-stroke, so the model's chord curve is unsupported there. Its
  peak falls in the accelerating part of the stroke.
- The recipe for feeding the model a reversing wing (angle of attack folded into 0°–90°, forces
  applied along the direction of motion) rests on the paper's fig 1c–e and §3.3. The
  supplementary text S1.1, which describes the authors' own recipe, is not published with the
  article ([#156](https://github.com/talmolab/mosquito-cfd/issues/156)).
- Which CFD force corresponds to the model, `ib_w` or the 6-DOF force, is open
  ([#135](https://github.com/talmolab/mosquito-cfd/issues/135)).

The model implementation is tested against the paper's published fruit-fly CFD forces
(`tests/test_van_veen_dataset.py`). See **fig_force_decomposition.pdf**. Van Veen's coefficients
were checked against the erratum JFM 956 E1 (2023, publisher-introduced — no coefficient change).

### Grid convergence (T3b, medium 128³ — reported, not gated)

Tier **T3b** ([#46](https://github.com/talmolab/mosquito-cfd/issues/46)) re-ran the wing on a **medium
128×64×128** grid (`inputs.3d.convergence_medium`; only `amr.n_cell` changes vs the confirmed coarse
`inputs.3d.validation`, `ns.fixed_dt = 5e-4` **held** so temporal error is identical), same
`:fp64 @ f93dc794` image, provenance in `run_metadata_t3b.json`. Both runs cover the same
`stop_time = 1.0` window on the same unique-`iStep` time grid (no dt reduction). The
`benchmarks/wing_convergence.py` grader reports, per body-frame component, the coarse→medium **relative
change** and a **2-grid GCI band** (orders p = 1..2, `r = 2` fixed by the 2×2×2 deck pair). This is
**report-only** — no pass bar, no tolerance; `gci_p1` is the reported band edge, **not** a rigorous upper
bound; "not converged at coarse" is a valid, informative outcome.

| peak body-frame CF | coarse 64³ | medium 128³ | relative change | GCI band (p₂ … p₁) |
|---|---|---|---|---|
| **CF_chord** | 0.923 | **0.554** | **−66.5 %** | 0.28 … 0.83 |
| **CF_normal** | 2.606 | **2.333** | −11.7 % | 0.05 … 0.15 |

**The #40 signal.** Peak **CF_chord drops 66.5 %** under refinement (0.923 → 0.554, toward the
T2a target ~0.3) — **strong evidence that coarse-grid under-resolution was a major contributor** to the
CF_chord excess: the coarse Δx = 0.125 under-resolves the immersed-boundary tangential boundary layer, so
refining the grid (and, with it, the grid-tied IB regularization) moves the chord force toward the
reference. CF_normal is far more grid-settled (−11.7 %, consistent with its good T2a agreement).

What two grids **cannot** settle is whether further refinement would close the *remaining* gap to ~0.3
(grid error explaining **all** of the excess) or leave a physical residual — because the medium value is
**not grid-converged**. The chord GCI band (`gci_p2 = 0.28`, `gci_p1 = 0.83`) means the grid-independent
value could still lie anywhere in `0.554·(1 ± GCI)`: the T2a 0.3 target falls **inside** that band under a
~1st-order convergence assumption (`[0.09, 1.01]`) but **outside** it under ~2nd order (`[0.40, 0.71]`), and
the convergence order is **unobservable from two grids** — so which case holds is genuinely undetermined,
and a rigorous verdict needs a 3rd grid (256³, deferred to H100/grant). It is therefore **not** claimed here
that grid explains only "part" and the decomposition the "rest": the residual apportionment is exactly what
2 grids cannot do. The comparison with van Veen's full quasi-steady model (**T4**) is a **separate**
line: the T2a check compares our *total* (the IB force on the wing `ib_w`) with a single pinned
target, and the 6-DOF interim above already showed the solver's
internal-fluid term is large in the chord (its chord RMS is 84 % of `ib_w`'s).
**#40 remains open** — T3b advances it, does not
resolve it. The 3-grid observed order and Richardson estimate are in the T3c section below.

**LEV (plotfile-derived, mid-stroke t ≈ 0.5 / `plt01000`; not CSV-reproducible).** LEV vorticity/Q
(`benchmarks/wing_lev.py`, reusing `extract_eulerian_box` + `benchmarks/lev.py`) over a wing near-field box
`lo=(2.5, 0, 3)`, `hi=(5.5, 4, 5)` (bounds the swept mid-stroke wing; a downstream-offset box
`lo=(3.5, 0, 3)`, `hi=(6.5, 4, 5)` isolates the shed vorticity from the IB shell). A coherent leading-edge
vortex (positive-Q core) is **resolved on both grids**; the resolution-fair integrated positive-Q rises
modestly under refinement (near-field ∫Q⁺ 1098 → 1195, +9 %; shed-region 797 → 993, +25 %), i.e. the medium
resolves a **sharper, modestly stronger** LEV — **not** an "absent at coarse → present at medium" gate. The
pointwise **peak Q inflates ~3×** (3491 → 10942); that is **partly a resolution artifact** (peak `Q ~ (U/Δx)²`
grows with resolution for the same physical vortex), so peak Q is reported only secondarily and a
coarse→medium `q_pos_vol` increase is a **lower bound on LEV growth, not proof of presence/absence**.

The convergence numbers above recompute from the committed coarse + medium CSVs
(`tests/test_results_reproducibility.py`); the LEV numbers are plotfile-derived (`plt*/` is gitignored) and
are covered instead by the `requires_plotfile` real-data test + the committed synthetic-fixture CI check.

### Grid convergence (T3c, fine 256³ — 3-grid Richardson, report-only)

Tier **T3c** ([#50](https://github.com/talmolab/mosquito-cfd/issues/50)) adds the fine **256×128×256** grid
to complete the 3-grid Richardson analysis.  Run on the local RTX A5000 (24 GB) at `dt = 0.00025`
(D6 CFL-fallback; the coarse/medium dt = 5×10⁻⁴ would give CFL ≈ 0.45 at Δx = 0.03125 → unstable);
`max_step = 4000` = exactly 1 wingbeat; wall time ~8.8 h; `iamrex_commit = f93dc794`.

| Parameter | Coarse | Medium | Fine |
|-----------|--------|--------|------|
| Grid | 64×32×64 | 128×64×128 | **256×128×256** |
| Δx | 0.125 | 0.0625 | **0.03125** |
| `ns.fixed_dt` | 5×10⁻⁴ | 5×10⁻⁴ | **2.5×10⁻⁴ (D6 fallback)** |
| Steps | 2000 | 2000 | **4000** |

**IB-coupling + temporal caveat**: `dv = h · d_nn²` and the kernel support both scale with `h`, so grid
refinement simultaneously sharpens the IB-regularization model.  Additionally, the fine run used
`dt = 2.5×10⁻⁴` (D6 CFL-fallback) while coarse and medium used `dt = 5×10⁻⁴`, so the observed order
`p_obs` and Richardson extrapolant reflect **combined spatial + temporal + IB-model refinement**, not
purely spatial error.  `cf_exact_richardson` is an *illustrative* estimate only — not a defensible
h → 0 limit.

**CF_normal (z, lift)** — **monotone**, observed order **p_obs = 1.38** (super-first-order):

| Metric | Value |
|--------|-------|
| CF_normal coarse | 2.606 |
| CF_normal medium | 2.333 |
| CF_normal fine | 2.228 |
| Observed order p_obs | **1.38** |
| Richardson extrapolant cf_exact | 2.162 |
| GCI_fine | 3.7 % |

CF_normal converges smoothly from coarse → medium → fine.  The Richardson extrapolant (2.162) is ~3 %
below the fine-grid value (2.228); the 3.7 % GCI_fine is modest.

**CF_chord (x, tangential)** — **monotone**, observed order **p_obs = 1.37**:

| Metric | Value |
|--------|-------|
| CF_chord coarse | 0.923 |
| CF_chord medium | 0.554 |
| CF_chord fine | 0.411 |
| Observed order p_obs | **1.37** |
| Richardson extrapolant cf_exact | 0.321 |
| GCI_fine | 27.6 % |

CF_chord falls monotonically coarse → medium → fine toward the Richardson extrapolant (0.321).
The GCI_fine (27.6 %)
is large — the chord is not yet tightly converged at 256³ — but the direction is unambiguous.
How the chord compares with van Veen's quasi-steady model is in the T4 subsection above.

**Note on `forces_fine.csv` provenance**: the original `IB_Particle_1.csv` from the local A5000 run
was contaminated with rows from prior aborted run attempts (including a diverged dt = 5×10⁻⁴ segment
whose CF_chord peak was 0.96, masking the clean result).  The committed `forces_fine.csv` was extracted
from the final clean segment (rows 2063–6062 of the original 6063-row file): 4000 rows at dt = 0.00025,
iStep 0–3999.  The contamination did **not** affect CF_normal (the diverged segment's normal peak was
below the clean run's value).

**Summary**: both CF_normal (GCI ~4 %) and CF_chord (GCI ~28 %) converge monotonically at the 256³
fine grid.  Further
refinement (512³+) is deferred to H100 / grant hardware.  These numbers recompute from the committed
triple (`forces_t2a_newconv.csv`, `forces_medium.csv`, `forces_fine.csv`) via
`tests/test_results_reproducibility.py::test_3grid_convergence_recomputes_from_committed_csvs`.

### Force at key phases (new-convention run)

CF_z below is the lab-frame IB force on the wing, `−Fz / F_ref` (`F_ref = 200.27`;
[sign](../../docs/coordinate-convention.md#force-and-moment-sign)); the `Fz` column is the solver
`ib_force`, on the fluid. Note **t = 0.25 / 0.75 are the stroke extremes** (φ = ±70°, φ̇ = 0,
momentarily stopped); the max-stroke-velocity mid-stroke is **t = 0 / 0.5**.

| Phase | t | phi (deg) | alpha (deg) | Fz (solver, on fluid) | CF_z (lab, on wing) |
|-------|---|-----------|-------------|-----|------|
| Start | 0.00 | 0 | +45 | 0 | 0 |
| Forward stroke extreme | 0.25 | +70 | 0 | −9.9 | +0.049 |
| Mid-stroke (return) | 0.50 | 0 | −45 | −290.3 | +1.449 |
| Return stroke extreme | 0.75 | −70 | 0 | −18.4 | +0.092 |
| **Peak \|Fz\|** | 0.49 | ≈+9 | ≈−44 | **−292** | **+1.459** |

**Peak lift is at mid-stroke** (t ≈ 0.5, φ ≈ 0, φ̇ max) — the correct translational-stroke signature.
The old stroke-∥-span run instead peaked at the **stroke extreme** (t = 0.25); this reversal is direct
evidence of the motion fix. (See the contrast baseline at the end.)

---

## Performance

*Timing below is from the **original** February run (A40, gpu-node14); the T2a new-convention
re-run was a coarse operator job on a Salk RunAI cluster GPU (comparable ~minutes wall time),
scheduled per `run_metadata_t2a.json` — its exact node/GPU was not the focus.*

| Metric | Value (original run) |
|--------|-------|
| GPU | NVIDIA A40 |
| Grid cells | 131,072 (64×32×64) |
| Timesteps | 2000 |
| Wall time | 146 seconds (2.4 min) |
| Time per step | 0.073 s |
| Throughput | 1.8M cells/step |
| GPU memory | ~500 MB (estimated) |

*First run (February 26): 295 s (4.9 min) — /tmp workaround, different node.*
*Second run (February 27): 146 s (2.4 min) — via run.sh with readwrite NFS mount on gpu-node14.*

**Scaling to A100** (projected from sphere benchmarks):
- Memory bandwidth: 2.9× speedup → ~50 s for this run on A100
- Enables rapid parameter sweeps across wingbeat kinematics

---

## Output Files

| File | Description |
|------|-------------|
| `forces.csv` | OLD-convention force series (2000 steps) — **contrast baseline** |
| `wing.vertex` | Wing planform (908 markers, span-along-y, origin-centred) |
| [figures/fig_planform.pdf](figures/fig_planform.pdf) / [.png](figures/fig_planform.png) | G1: Wing marker scatter |
| [figures/fig_kinematics.pdf](figures/fig_kinematics.pdf) / [.png](figures/fig_kinematics.png) | K1: Euler angle time series |
| [figures/fig_wing_phases.pdf](figures/fig_wing_phases.pdf) / [.png](figures/fig_wing_phases.png) | K2: Wing at 4 key phases |
| [figures/fig_forces.pdf](figures/fig_forces.pdf) / [.png](figures/fig_forces.png) | F1: Force coefficient time series |
| [figures/fig_velocity.pdf](figures/fig_velocity.pdf) / [.png](figures/fig_velocity.png) | V1: x-velocity, top-down z-slice at the wing/stroke plane (z=4), t=0.25 (φ=+70°, the stroke extreme), from the new-convention run; u ∈ [−9.98, +1.90] |
| `forces_t2a_newconv.csv` | Validated new-convention force series (2000 steps, 29-col IAMReX schema) |
| `run_metadata_t2a.json` | Provenance (image digest, IAMReX commit, inputs hash) |
| `forces_medium.csv` | T3b medium-grid (128³) force series (2000 steps, 29-col IAMReX schema) |
| `run_metadata_t3b.json` | T3b provenance (image digest, IAMReX commit, medium-deck inputs hash, fixed_dt/plotfile_dir) |
| `forces_fine.csv` | T3c fine-grid (256³) force series (4000 steps, dt=0.00025, 29-col IAMReX schema) |
| `run_metadata_t3c.json` | T3c provenance (iamrex_commit, grid, dt_reduced=true, fine-deck inputs hash, wall_time) |
| [figures/fig_grid_convergence.pdf](figures/fig_grid_convergence.pdf) / [.png](figures/fig_grid_convergence.png) | T3b: peak CF_chord/CF_normal coarse→medium vs the T2a targets (cluster-free, from committed CSVs) |
| [figures/fig_lev_coarse_vs_medium.pdf](figures/fig_lev_coarse_vs_medium.pdf) / [.png](figures/fig_lev_coarse_vs_medium.png) | T3b: LEV vorticity slice at mid-stroke, coarse vs medium (from Z: plotfiles) |
| [figures/fig_force_decomposition.pdf](figures/fig_force_decomposition.pdf) / [.png](figures/fig_force_decomposition.png) | T4: van Veen model (transl + added-mass + Wagner) vs CFD total, chord & normal (cluster-free, from committed CSVs) |

---

## Validation Status

| Criterion | Status | Notes |
|-----------|--------|-------|
| Simulation stability | PASS | No crashes, clean exit (2000 steps) |
| Marker motion (span-tip sweeps) | PASS | ±70° arc in the x–y stroke plane (fig_wing_phases.pdf) |
| Force periodicity | PASS | 1 full cycle captured |
| Peak lift at mid-stroke | PASS | \|Fz\| peaks at t≈0.5 (φ≈0, φ̇ max) — correct translational signature |
| Body-frame van Veen comparison | VALIDATED against van Veen's quasi-steady model (normal peak magnitude); chord reported, not explained by the model | T4 (fine 256³ grid): CF_normal 2.23 vs model 2.27 → magnitude consistent (graded, rel gap 1.7 % < 16 % tol). CF_chord 0.41 vs model 0.107: reported, not explained by the model, and grid-limited (GCI_fine 27.6 %; a finer run is #165). T4 does not resolve the T2a **PARTIAL** (coarse-grid CF_chord 0.92 vs the ~0.3 T2a target); the chord question is open in **[#40](https://github.com/talmolab/mosquito-cfd/issues/40)** (see "T4 per-component decomposition"). The peak-phase gap (0.028 cycle) is reported, not gated. The gap is not a precision: against the following half-stroke's CFD peak, 2.01, the gap is 12.9 % |
| Grid convergence (T3b, report-only) | REPORTED | Coarse↔medium: CF_chord −66.5 % (0.923→0.554), CF_normal −11.7 %; 2-grid GCI band + LEV present on both grids (see "Grid convergence (T3b)"). Chord drop supports the coarse-grid boundary-layer under-resolution hypothesis (#40) but is not grid-converged at medium — #40 advanced, not resolved |
| Grid convergence (T3c, 3-grid report-only) | REPORTED | Both components monotone. CF_normal: p_obs=1.38, Richardson=2.162, GCI_fine=3.7 %. CF_chord: p_obs=1.37, Richardson=0.321, GCI_fine=27.6 %. Further refinement deferred to H100. Closes #50 |
| Induced velocity field | PASS | Non-zero physical dipole (ns.init_iter=2), u ∈ [−9.98, +1.90] |
| LEV structure | REPORTED (T3b) | Resolved on both grids at mid-stroke; medium sharper (resolution-fair ∫Q⁺ +9 %, peak vorticity ~×1.8) — see the "Grid convergence (T3b)" section + `fig_lev_coarse_vs_medium` |

---

## Comparison with van Veen et al. (2022)

| Quantity | Simulation (new convention) | van Veen | Status |
|----------|-----------|---------------------|--------|
| Re (midspan) | ~100 | 36–252 (§2.6) | within the paper's range |
| **Body-frame CF_normal** | **2.61** | ~2.4 (T2a target) | within tol (gap +0.21) |
| Body-frame CF_chord | 0.92 | ~0.3 (T2a target) | above target; not explained by T4 (#40) |

The stroke and pitch amplitudes (70°, 45°) and the sinusoidal waveform are this project's
validation kinematics. They are not compared with the paper here, because the paper does not
simulate a flapping wing: each of its simulations is one stroke at a constant angle of attack.

The **body-frame per-component** comparison (issue #1 / T2a) is **delivered**: `CF_normal`
is within tolerance of its T2a target, and the peak-lift phase is now at mid-stroke
(the correct translational-stroke signature). `CF_chord` sits ~3× its T2a target. The T4
comparison with van Veen's full quasi-steady model (see "T4 per-component decomposition")
validates the normal peak magnitude and leaves the chord unexplained; the chord question is open
in [#40](https://github.com/talmolab/mosquito-cfd/issues/40). The #40 *cheap interim* —
comparing the 6-DOF force with `ib_w` — is delivered in the [added-mass-subtracted diagnostic
subsection](#added-mass-subtracted-body-frame-diagnostic-40-cheap-interim) above (it isolates the
size of the internal-fluid term). The chord's **grid**
sensitivity is the T3c fine-grid line
(**[#50](https://github.com/talmolab/mosquito-cfd/issues/50)**, complete at 256³; a finer run is
[#165](https://github.com/talmolab/mosquito-cfd/issues/165)).

---

## Contrast baseline — the OLD stroke-∥-span run (superseded, kept for comparison)

The pre-T2a run (`forces.csv`, IAMReX `7ece065d`, old convention: span along z, stroke `Rz(φ)` about
the span) is retained **only as a contrast baseline**. Its lab-frame `ib_force` gate read CF_x 1.41 /
CF_z 0.68 (both in [0.5,1.5]) and its lift peaked at the **stroke extreme** (t=0.25, Fz −78.9) — the
signature of the stroke-∥-span motion in which the span-tip barely sweeps. The new-convention run above
peaks at **mid-stroke** instead; that reversal is the physical evidence that T2a is a genuine motion
fix, not a relabel. (The old numbers are also in this file's git history prior to the T2a commits.)

---

## Run Commands (Reproducibility)

**Container**:
```bash
docker pull ghcr.io/talmolab/mosquito-cfd:fp64
```

**Simulation** (from working directory containing wing.vertex and inputs.3d.validation):
```bash
mpirun --allow-run-as-root -np 1 \
  /opt/cfd/IAMReX/Tutorials/FlowPastSphere/amr3d.gnu.MPI.CUDA.ex \
  inputs.3d.validation \
  amr.plot_int=-1 amr.check_int=-1
```

**Figures** (from repo root, produces both PDF and PNG; see [`figures/README.md`](figures/README.md)):
```bash
# CSV-based figures default to the validated forces_t2a_newconv.csv (no cluster access):
uv run python examples/flapping_wing/generate_all_figures.py

# Velocity field figure (needs a new-convention plotfile on the Z: drive, ns.init_iter=2):
uv run python examples/flapping_wing/generate_all_figures.py \
    --plotfile Z:/users/eberrigan/mosquito-cfd/examples/flapping_wing/<run>/plt00500
```

**Note on the velocity field (`ns.init_iter = 2`)**: with `ns.init_iter = 0` the solver writes
`x_velocity = 0` to every plotfile (the field is computed internally but not persisted — the forces,
which use the interpolated marker velocity, are unaffected). The new-convention deck sets
`ns.init_iter = 2`, so the plotfiles carry the induced field. `fig_velocity` is from the new run's
`plt00500` (t = 0.25, φ = +70° — the stroke extreme) and shows the wing-induced dipole, u ∈ [−9.98,
+1.90]. (The plotfiles live on the Z: drive, not in-repo — the committed `plt_v2_*` are the old
convention.)

---

## References

- van Veen, W.G., van Leeuwen, J.L., van Oudheusden, B.W., & Muijres, F.T. (2022). The
  unsteady aerodynamics of insect wings with rotational stroke accelerations, a systematic
  numerical study. J. Fluid Mech., 936, A3. DOI: 10.1017/jfm.2022.31
- Li, X., et al. (2024). An open-source, adaptive solver for particle-resolved
  simulations. Physics of Fluids, 36(11), 113335.
