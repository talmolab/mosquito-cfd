# Wing coordinate convention (van Veen 2022 / Bomphrey 2017)

**This page is the single canonical narrative source for the wing axis convention.** Other locations
(the `WingKinematics.H` docstring, `examples/flapping_wing/RESULTS.md`, the figure scripts, the Python
kinematics mirror) **cross-reference this page** rather than restating the axis assignments, so the
copies cannot drift (Tier T2a; the `coordinate-convention` DRY requirement).

Adopted in Tier **T2a** (`refactor-wing-axis-convention`, issue #1). The wing reference frame
(x chord, y span, z normal) is that of **van Veen et al. (2022)**, *J. Fluid Mech.* **936**, A3,
§2.4 and fig 1f ([doi:10.1017/jfm.2022.31](https://doi.org/10.1017/jfm.2022.31), open access). The
angle names (stroke φ, pitch α, deviation θ) follow **Bomphrey et al. (2017)** fig 1a, *Nature*
**544**, 92; van Veen writes the stroke γ and the pitch φ (see the notation note below).

## Axes (wing reference frame)

Right-handed, origin at the wing hinge. Sourced verbatim from van Veen 2022 §2.4 ("Reference
frames"), which defines the wing reference frame in one sentence — origin and axes together:

> "The aerodynamic forces on the wings are expressed in the wing reference frame, which is a
> right-handed coordinate frame with **the origin at the wing hinge location**, the x-axis parallel
> to the wing surface pointing towards the trailing edge, the y-axis parallel to the surface
> pointing towards the wing tip and the z-axis perpendicular to the wing surface"

The same section places the *world* frame's origin at the wing root: "a right-handed world reference
frame with its origin at the root of the wing".

| Axis | Physical role | van Veen (fig 1f) |
|------|---------------|-------------------|
| **x** | **chord-wise** — in the wing surface, toward the trailing edge | chord |
| **y** | **spanwise** — toward the wing tip (where the wing extends at rest) | span |
| **z** | **wing-normal** — perpendicular to the wing surface (vertical / lift axis at α=0) | normal |

```
        z (wing-normal / lift)
        |
        |      y (span, toward tip)
        |     /
        |    /
        |   /
        |  /
        | /
        +---------------- x (chord, toward trailing edge)
      hinge
```

## Kinematic angles and rotation order

The wing orientation is a ZYX Euler composition (van Veen §2.4: "first rotating around the z_world-axis
… with the stroke angle, and then … around its spanwise axis (y-axis of the wing reference frame) with
a wing-pitch angle"):

```
R(t) = Rz(φ) · Ry(α) · Rx(θ)        (body-frame point → lab frame)
```

| Angle | Rotation axis | Meaning | This project's validation waveform |
|-------|---------------|---------|---------------------|
| **φ** stroke | lab vertical **z** (⊥ span) | horizontal sweep — the span-tip traces a ±φ_amp arc | `φ(t) = φ_amp·sin(ωt)` |
| **α** geometric pitch | span **y** | wing-pitch about its own span | `α(t) = α_amp·cos(ωt)` (90° lead) |
| **θ** deviation | chord **x** | out-of-stroke-plane, usually 0 | `θ(t) = θ_amp·sin(2ωt)` |

**Pitch and angle of attack.** `α` in `R(t)` is the wing's **geometric pitch**. It equals van Veen's
angle of attack only while the wing moves in the positive stroke direction. Van Veen et al. (2022,
§2.4) use the two names for one angle because the wing in their simulations never reverses. With
the waveform above the pitch changes sign with the stroke rate, so the angle of attack is `|α|`.
`decompose_wing_force` derives the angle of attack for the van Veen model, through
`van_veen_model.model_inputs`.

**The waveform is not from the paper.** Van Veen et al. (2022) supply the axes and the rotation
order used here. Each of their simulations is one stroke at a constant angle of attack; they
prescribe no flapping waveform. The sinusoids in the table are generic validation kinematics. With
them the wing is flat at each stroke reversal and the opposite edge leads on the return stroke,
whereas an insect wing passes through vertical and keeps the same leading edge
([#142](https://github.com/talmolab/mosquito-cfd/issues/142)).

> **Notation note.** van Veen labels the stroke angle `γ` and the pitch angle `φ`; this repository uses
> `φ` (stroke) and `α` (pitch). The *composition* is identical — only the letters differ. Do not
> conflate them.

Because stroke `Rz(φ)` is about the vertical **z** and the span is along **y** (perpendicular to it),
the span-tip sweeps a horizontal arc with the stroke — van Veen's translational sweep. (Before T2a the
span ran along z and the stroke `Rz(φ)` was about that same span axis, so the span-tip barely moved —
issue #1.) The Python mirror of this rotation is
`mosquito_cfd.benchmarks.wing_kinematics.rotation_matrix` (the single code source of `R(t)`).

## Forces

The project's wing force coefficients come in two frames. Each statement below names the quantity
it describes.

**Wing body frame.** Following van Veen (who "ignore[s] spanwise aerodynamic forces"), the
flapping-wing benchmark's `CF_chord`/`CF_normal`, and the diagnostics built from the same rotation
(`cf_span`, the added-mass-subtracted diagnostic, the T4 decomposition), are components in the
**wing body frame**, rotated from the lab axes by `R(t)ᵀ` into the **chord-wise** and
**wing-normal** directions:

```
F = (F_x chord-wise, F_z wing-normal)          spanwise F_y is intentionally dropped
```

**Lab frame.** The force-surrogate corpus and surrogate `CF_x..CF_z` are **lab-frame components of
the IB force on the wing**: `−F/F_ref` of the solver's `Fx..Fz`, with no rotation
(`mosquito_cfd.force_surrogate.dataset.build_dataset`). The flapping-wing lab series
`cf_x_ib`/`cf_z_ib` from `mosquito_cfd.benchmarks.flapping_wing.reconstruct_wing_forces` (the
`plausibility_gate` input) are also lab-frame components of the IB force on the wing. So are the
`CF_x..CF_z` that `examples/flapping_wing/generate_all_figures.py` plots in `fig_forces`, which it
forms itself with `force_on_wing`. The `cf_*_added` (`ρ_f·SumU`) and 6-DOF `cf_*_hydro` series of
`reconstruct_wing_forces` are lab-frame too, but they are not the IB force alone. The comparison
figures use the same words: "lab-frame components of the IB force and moment on the wing".

Both families use the van Veen (2022, eq 1.1) normalization, with the speed `ω_peak·r_gyr` at the
**radius of gyration** and the spanwise second moment of area:

```
F_ref = ½·ρ·ω_peak²·S_yy,        S_yy = ∫₀ᴿ c(y)·y² dy
ω_peak = 2π·f_star·radians(phi_amp_deg)
```

`ω_peak` is the peak stroke rate, `max|φ̇|` of the stroke `φ(t) = φ_amp·sin(ωt)`. It is not the flap
angular frequency `ω = 2πf` of the kinematics table above; the two differ by the factor
`radians(φ_amp)`. Van Veen's simulations include accelerating and decelerating strokes, and this
repository's implementation of his quasi-steady model scales its translational force with the
instantaneous stroke speed `|φ̇|`, and its added-mass and Wagner terms with the stroke acceleration
(`mosquito_cfd.benchmarks.van_veen_model`). This project's `F_ref`
instead uses one constant `ω_peak` per configuration, so it is a fixed reference force. `F_ref` is
computed per configuration. At the validated point (`f* = 1`, `φ_amp = 70°`), `ω_peak ≈ 7.676` and
`F_ref ≈ 200.27`.

The single source is `mosquito_cfd.force_surrogate.compute_force_reference`, specified in
[Force Surrogate, "Single-source force normalization"](../openspec/specs/force-surrogate/spec.md)
(see also [`docs/force_surrogate`](force_surrogate/) and the `standardize-force-normalization`
change). The body-frame per-component comparison against van Veen's fitted coefficients is delivered by
`mosquito_cfd.benchmarks.flapping_wing.reconstruct_wing_body_forces` /
`body_frame_overall_match`; the per-component decomposition against van Veen's quasi-steady model
(translational + added-mass + Wagner; Fig 4 polars / the time-resolved mosquito curves are Fig 13) is
delivered by `decompose_wing_force` (Tier T4 — normal peak magnitude graded, phase/RMSE reported).

## Moments

**Reference point: the deck's declared pivot** (`particle_inputs.hinge_{x,y,z}`), i.e. the wing
hinge. Derived moment coefficients `CF_mx/CF_my/CF_mz` are taken about that point.

Extraction applies this: `build_dataset` shifts the solver's moments to the deck's pivot before
normalizing, and both committed corpora were re-extracted to match (`fix-moment-reference-hinge`,
issue #108). CI reconciles them against their committed decks
(`tests/test_force_surrogate_scale_invariance.py`). Until that change, this page described a
hinge origin the pipeline did not implement, which is how #108 arose.

**Frame: lab, not wing.** Moments are reported as **lab-frame components about the hinge** origin,
in the same lab axes as the corpus `CF_x..CF_z`. Unlike `CF_chord`/`CF_normal`, they are not
rotated into the wing frame: only the origin is the hinge. A wing-frame (body-frame) moment would
additionally require rotating by `R(t)ᵀ`; that conversion is deferred and not currently tracked
(issue #1, which delivered the axis convention, is closed). Do not read `CF_my` as a biomechanical
pitching moment.

> **The axis table above is the rest-pose-aligned frame.** Lab and wing axes coincide only at
> `φ = α = θ = 0`; under a stroke rotation the wing's instantaneous axes leave the lab axes. So this
> page carries wing-frame `CF_chord`/`CF_normal` beside lab-frame `CF_x..CF_z` and moments by
> design, not by oversight.

**Raw vs derived.** The `Mx/My/Mz` columns in `dataset.parquet` are the solver's as-written values,
taken about the immersed-boundary particle's **own origin** (IAMReX forms `(r − kernel.location) × f`
per marker and writes that origin into the CSV's `X,Y,Z` columns). Only the derived `CF_m*`
coefficients are referenced to the hinge, via the parallel-axis shift

```
M_hinge = M_origin + (r_origin − r_hinge) × F
```

applied at extraction by `mosquito_cfd.force_surrogate.shift_moment_reference`. Keeping the raw
columns unshifted preserves the audit trail back to solver output and makes the correction
re-derivable from the committed parquet alone.

**Why the hinge.** For a single-wing prescribed-motion run the hinge moment *is* the actuation
torque. It is also van Veen's frame: §2.4 defines the wing reference frame as "a right-handed
coordinate frame with **the origin at the wing hinge location**", and the world frame as "a
right-handed world reference frame with its **origin at the root of the wing**" — so both of that
paper's frames are rooted at the wing, neither at mid-span. The origin and the axis directions come
from the same sentence, quoted in full under [Axes](#axes-wing-reference-frame) above.

**"Root" and "hinge" are almost certainly one point in van Veen — an inference, not a quotation.**
§2.4 names the world frame's origin "the root of the wing" and the wing frame's origin "the wing
hinge location". The paper never states that these coincide. The supporting evidence is in **§2.2**,
not §2.4:

> "A single rigid wing with a span of approximately R = 3 mm and a thickness of τ = 18 μm was placed
> with **its root in the centre of a domain** with a size of 5 cm × 5 cm × 5 cm."

A single rigid plate, no body and no articulation, rooted at the domain centre — which §2.4 then
makes the world frame's origin. §2.5 adds that "the wing was not given an additional translational
motion", so the root stays at the domain centre throughout, and the stroke axis therefore passes
through it. The pitch rotation is about the wing's own spanwise axis through its root, so the two
rotation axes intersect at the root. With no joint in the model, that intersection is the only thing
"the wing hinge location" can denote.

That chain is sound but it is **reasoning, not a quoted statement** — figure 1f would settle it
directly, and it does not (see the caution below). Treat the identification as a well-supported
inference and anything downstream of it as conditional.

Two cautions for anyone re-checking this:

- **Figure 1f draws the two triads at different heights.** That is drafting — the world triad is
  offset down `z_world` so it does not collide with the wing triad, with the `z_world` line running
  up to the shared origin. Do not read the separation as a geometric claim.
- **Do not argue it from the Euler-angle construction either.** Euler angles describe *orientation*,
  and an orientation description carries no origin information, so the absence of a translation term
  there proves nothing in either direction.

Our geometry carries a gap van Veen's does not — where his root and hinge coincide, ours are 0.025
apart. See **Precision note** below for the numbers; it is why this page says "the deck's declared
pivot" rather than "the wing root".

**Consequence for any future wing-frame moment conversion (deferred, not currently tracked) —
conditional on the inference above.** *If* his two
frames share an origin, converting a lab-frame moment into van Veen's wing frame is a **pure
rotation** by `R(t)ᵀ`, with no parallel-axis shift on top. Should the identification turn out to be
wrong, that conversion additionally needs a translation, and omitting it would reintroduce exactly
the error class #108 exists to fix — so confirm it against figure 1f before relying on it. Our own
0.025 offset is a separate, smaller matter and is ours to account for either way.

**A deferred alternative.** A future body-in-the-loop model — one that integrates the insect's
own dynamics rather than prescribing wing motion — would want moments about the **centre of mass**,
not the hinge. That is a deliberate deferral, recorded so the next reader finds a decision rather
than an inherited default.

**Precision note.** The declared pivot is not exactly the wing's geometric root: `hinge_y = 0.5`
gives an arm of 1.5, while the committed geometry's own half-span is 1.475 (root at `y = 0.525`).
`geometry_guard.assert_hinge_at_span_root` reconciles the two only to `tol = 0.1`. The shift arm is
therefore ~1.7% larger than the geometric root arm — say "the deck's declared pivot", not "the wing
root".

## Force and moment sign

IAMReX's `ib_force` and `ib_moment` (the `Fx..Mz` columns of `IB_Particle_*.csv`) are the force
and moment the wing exerts **on the fluid**. Each marker's force `(U_wing − u*)/dt · dv` is added to
the fluid's forcing field, and `ib_force` is their sum. Strictly, `ib_force` is force per unit fluid
density; it equals the force here only because `ρ_f = 1`. The flapping-wing analysis multiplies
it by `ρ_f` and builds `F_ref = ½·ρ_f·ω_peak²·S_yy` with the same `ρ_f`, so the density cancels from
every coefficient.

Every derived wing coefficient is defined as the **IB force and moment on the wing**, their negation
by Newton's third law. That covers:
- the lab-frame `CF_x..CF_z`;
- the hinge-referenced moment coefficients `CF_mx..CF_mz`;
- the flapping-wing lab-frame series;
- the body-frame `CF_chord`/`CF_normal`;
- the T4 CFD series.

The wing paths apply the negation only through `mosquito_cfd.force_surrogate.force_on_wing`, and
the raw columns keep the solver's values ([raw vs derived](#moments)).

No corpus coefficient includes the internal-fluid term `ρ_f·SumU`. The flapping-wing analysis
reports 6-DOF series that do include it, separately, as diagnostics: the lab-frame `cf_*_hydro`
and the wing-body-frame added-mass-subtracted diagnostic. The solver's free-body
6-DOF balance would add this term (`SumU` is already a time difference), with its angular
counterpart from `SumT`
(`DiffusedIB.cpp:1082-1087` and `:1108-1111` at IAMReX `f93dc794`), but the solver never evaluates
that balance for the prescribed-motion wing. For this zero-thickness wing the term is the rate of
change of fluid momentum in a thin layer around the sheet, whose width is set by the grid, so the term
depends on the grid. Its physical status is an open follow-up question.

The sphere and heaving-ellipsoid analyses already report the force on the body.

**Evidence.** For a rigid wing turning about a fixed hinge, `M_hinge · Ω` is the power the IB
forcing delivers to the fluid at the markers plus a non-negative slip term. So the cumulative work
from rest, `W(t) = ∫ M_hinge · Ω dt`, should not go negative. This is an empirical check, not a
theorem, because the domain has open outflow boundaries.
- On the solver's moments, `W ≥ 0` at every row of all 57 committed runs: the 54 corpus
  configurations and the T2a, medium and fine validation CSVs. The old-convention `forces.csv`
  contrast baseline is not among them, because `Ω` here follows the current kinematics.
- `W` is strictly positive after the first row of every run, with
  `min W[1:] / max|W| = 0.0059` across the runs. So under the opposite sign `W` would go negative in
  every run, and the check tells the two signs apart.
- Its increment from the end of the impulsive-start transient (`t = 0.005`) is also non-negative, so
  the verdict does not rest on the transient alone. Increments over later windows can be negative:
  the power dips below zero within a beat, on up to 23 % of rows.
- Measured, not asserted: the verdict is unchanged with `Ω` shifted one step either way, so a
  one-step offset between the recorded force and the kinematics would not change it.

`tests/test_ib_force_sign_convention.py` pins the inequalities above (the margin, the 23 % and the
shift are measurements), along with two further checks: the raw force and moment share one
convention, and the coefficients satisfy the mirror inequality.

## Boundary model

This section is the one place that describes the boundaries of the flapping-wing decks. Other
documents link here rather than restating the values.

The decks put the chord along **x** (streamwise), the span along **y** and lift along **z**.
Boundary codes in `ns.lo_bc` and `ns.hi_bc` are given per axis (x y z): `0` periodic, `2`
pressure outflow, `4` slip wall. A path ending in `/` stands for every deck in that directory.

| Deck family | Decks | Domain (`prob_lo` to `prob_hi`) | `geometry.is_periodic` | `ns.lo_bc` / `ns.hi_bc` | Declared pivot (`hinge_y`, `hinge_z`) |
|---|---|---|---|---|---|
| Validation demo and its convergence decks | `examples/flapping_wing/inputs.3d.validation`, `examples/flapping_wing/inputs.3d.convergence_medium`, `examples/flapping_wing/inputs.3d.convergence_fine` | 0 0 0 to 8 4 8 | `0 1 0` | `2 0 2` / `2 0 2` | 0.5, 4.0 |
| Coarse corpus and its base deck | `examples/prelim_sweep/inputs/`, `examples/prelim_sweep/base_inputs.3d.validation` | 0 0 0 to 8 4 8 | `0 1 0` | `2 0 4` / `2 0 4` | 0.5, 4.0 |
| Fine corpus | `examples/prelim_sweep_fine/inputs/` | 0 0 0 to 8 4 8 | `0 1 0` | `2 0 4` / `2 0 4` | 0.5, 4.0 |
| Settling check (runs and controls) | `examples/settling_check/coarse/`, `examples/settling_check/fine/` | 0 0 0 to 8 4 8 | `0 1 0` | `2 0 4` / `2 0 4` | 0.5, 4.0 |
| Fine-grid pilot, base deck | `examples/prelim_sweep_fine_pilot/base_inputs.3d.fine` | 0 0 0 to 8 4 8 | `0 1 0` | `2 0 4` / `2 0 4` | 0.5, 4.0 |
| Fine-grid pilot, run decks (pre-T2a pivot) | `examples/prelim_sweep_fine_pilot/inputs/` | 0 0 0 to 8 4 8 | `0 1 0` | `2 0 4` / `2 0 4` | 2.0, 2.5 |
| Older decks (pre-T2a pivot) | `examples/flapping_wing/inputs.3d.production`, `examples/flapping_wing/inputs.3d.validation_v2` | 0 0 0 to 8 4 8 | `0 1 0` | `2 0 4` / `2 0 4` | 2.0, 2.5 |
| Production settling study (decided box) | `examples/production_settling/decks/` | 0 -4 0 to 8 8 8 | `0 0 0` | `2 2 2` / `2 2 2` | 0.5, 4.0 |
| Mosquito reference pilot (decided box) | `examples/mosquito_reference/decks/` | 0 -4 0 to 8 8 8 | `0 0 0` | `2 2 2` / `2 2 2` | 0.5, 4.0 |

Every family that predates the decision (every row not marked "decided box") shares
the 8 × 4 × 8 domain and the y period. Apart from the z codes, the decks also
differ in grid size, kinematics, run length and solver settings (for example `ns.init_iter` and
`ns.cfl`). With the current span-along-y `wing.vertex`, the rows marked "pre-T2a pivot" put the
pivot at midspan, below the wing, rather than at the span end. The two older decks were written
for the old span-along-z wing, for which that point was the root; `inputs.3d.production` is also
at a different operating point. The boundary-pilot
decks in `examples/boundary_pilot/decks/` are generated, one per pilot box, and are described in
[`examples/boundary_pilot/README.md`](../examples/boundary_pilot/README.md). The reference
decks under `examples/production_settling/reference/` are boundary-study decks of the
production settling study and have no row (list 2 of the requirement "New flapping-wing
decks use the decided box"); they are described in
[`examples/production_settling/README.md`](../examples/production_settling/README.md).
Over 16 coarse beats of three p30 configurations, that study found the decided box within 2% of
the far field at every beat, after the reference error at its measured K (reported, not gated);
#192's settling rule settled only one of the three within 16 beats ([`examples/production_settling/DECISION.md`](../examples/production_settling/DECISION.md)).
In this section, "a deck that predates the decision" means one of the 72 decks of the closed list in
list 1 of that requirement, all of them in the table's rows not marked "decided box";
the boundary-pilot decks are boundary-study decks (list 2), so the statements below about decks
that predate the decision do not cover them.

**Span (y).** Every deck that predates the decision is periodic in y with period 4. Lengths are in L_ref, the
nominal chord. At mid-stroke (φ = 0) the wing spans y = 0.525 to 3.475 (2.95), centred at
y = 2.0, so each tip is 1.05 from the root of the next periodic copy, about one chord. That is
where the copies are closest. A run of a deck
that predates the decision models a spanwise row of identical wings flapping in sync, not a single
wing. That period was not chosen to model an isolated wing. The boundary pilot measured its effect against a far-field box on the
coarse grid (dx = 0.125): it matters
([#247](https://github.com/talmolab/mosquito-cfd/issues/247), see the decision below).

**Lift direction (z).** Of the decks that predate the decision, all except the validation demo
and its convergence decks use z slip walls, `2 0 4`. Those three use z outflow, `2 0 2`. So the van Veen and grid-convergence checks validate a
setup whose z boundary differs from the one the surrogates train on
([#248](https://github.com/talmolab/mosquito-cfd/issues/248)). On the coarse grid the pilot found
that neither z treatment matters: slip walls and outflow at the current z faces are both within
the threshold of the far-field box. Both families differ from the far-field box because of the
span period they share; the two families were not compared with each other directly.

**Before T2a.** Until T2a (#1, PR #38) the validation deck used the old span-along-z wing, with
`2 0 4` and y periodic: the slip walls were beyond the wing's span ends, not in its lift direction.
The contrast baseline in `RESULTS.md` (`forces.csv`) ran that way.

**Status: decided (#247/#248).** The pre-registered pilot of the change `decide-boundary-model`
chose y `isolated`, z `outflow_current` and x `current`, confirmed in its own runs: the production
box is x [0, 8], y [-4, 8], z [0, 8], 64 × 96 × 64 cells at dx = 0.125, with
`geometry.is_periodic = 0 0 0` and
`2 2 2` (outflow) on every face. The record, its evidence and what it does not establish are in
[`examples/boundary_pilot/DECISION.md`](../examples/boundary_pilot/DECISION.md).

New flapping-wing decks follow the requirement "Decided boundary model" of the
`coordinate-convention` spec. Its companion requirement, "New flapping-wing decks use the decided
box", sets the rule: apart from registered boundary-study decks, a deck added under `examples/`
uses the production box's extents, boundaries, wing position and pivot, on a grid of cubic cells
with `amr.n_cell` = 8k, 12k, 8k for a whole number k, and gets its own row in the table above, marked "decided box". The decks that predate the
decision are unchanged and keep the boundaries described here. A regenerated corpus (#192) is
written alongside the existing ones, not over them.
