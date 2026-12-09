# Boundary model: decision

OpenSpec change `decide-boundary-model`
([#247](https://github.com/talmolab/mosquito-cfd/issues/247),
[#248](https://github.com/talmolab/mosquito-cfd/issues/248)). The rules, constants and boxes
were fixed in [`PREREGISTRATION.md`](PREREGISTRATION.md) before any run. The steps and files are
described in [`README.md`](README.md).

The block below is generated from [`pilot_report.json`](pilot_report.json) by
`uv run python scripts/boundary_pilot.py decision`. A test checks that it matches the report, and
another rebuilds the report from the committed table and records. Numbers in the prose are copied
from the block.

## Decision

<!-- boundary-decision:start -->
```
outcome = DECIDED
tag = confirmed
y = isolated (not defaulted)
z = outflow_current (not defaulted)
x = current (not defaulted)
production box = x [0, 8], y [-4, 8], z [0, 8], 64 × 96 × 64 cells at dx = 0.125
in words = span isolated (not periodic), z faces open at the current positions, x faces at the current positions
cells = 393216 (3 × the current corpus box)
adequacy = holds
flags = none
```

Per box, against R. D is the RMS over one beat of the box's coefficient minus R's, divided by R's peak in that beat; the table gives the worst over beats 1–4 and the six coefficients. The rule tests the bound D + ε\*, where ε\* is R's own error, against 2.00% for forces and 2.00% for moments. S is the shift of the beat-1 van Veen normal and chord peaks, as a fraction of R's peak (val only; thresholds 5.00% and 10.00%).

| box | changes | kinematics | verdict | worst D | worst D + ε\* | S (normal, chord) |
|---|---|---|---|---|---|---|
| `Y_PER` | y periodic (period 4) | s55 | matters | 4.41% (beat 4, CF_z) | 5.05% (beat 4, CF_z) | — |
| `Y_PER` | y periodic (period 4) | val | matters | 6.04% (beat 4, CF_z) | 6.79% (beat 4, CF_z) | 3.79%, 1.02% |
| `Y_HALF` | y half model (symmetry plane at y = 0) | s55 | inconclusive | 1.85% (beat 2, CF_my) | 2.52% (beat 2, CF_my) | — |
| `Y_HALF` | y half model (symmetry plane at y = 0) | val | matters | 3.25% (beat 1, CF_my) | 3.50% (beat 1, CF_my) | 1.59%, 1.22% |
| `Z_WALL` | z slip walls at the current faces | s55 | doesnt_matter | 1.12% (beat 3, CF_my) | 1.89% (beat 3, CF_my) | — |
| `Z_WALL` | z slip walls at the current faces | val | doesnt_matter | 1.14% (beat 3, CF_my) | 1.64% (beat 3, CF_my) | 0.39%, 0.08% |
| `Z_OUT` | z outflow at the current faces | s55 | doesnt_matter | 0.74% (beat 2, CF_my) | 1.40% (beat 2, CF_my) | — |
| `Z_OUT` | z outflow at the current faces | val | doesnt_matter | 0.70% (beat 2, CF_my) | 1.12% (beat 2, CF_my) | 0.33%, 0.04% |
| `X_TIGHT` | x at the current faces | s55 | doesnt_matter | 0.52% (beat 2, CF_my) | 1.18% (beat 2, CF_my) | — |
| `X_TIGHT` | x at the current faces | val | doesnt_matter | 0.69% (beat 1, CF_my) | 0.95% (beat 1, CF_my) | 0.43%, 0.22% |
| `CUR_WALL` | the current corpus box | s55 | matters | 4.83% (beat 2, CF_my) | 5.50% (beat 2, CF_my) | — |
| `CUR_WALL` | the current corpus box | val | matters | 5.88% (beat 4, CF_my) | 6.40% (beat 4, CF_my) | 3.27%, 1.22% |
| `CUR_OUT` | the current validation-demo box | s55 | matters | 4.92% (beat 4, CF_z) | 5.56% (beat 4, CF_z) | — |
| `CUR_OUT` | the current validation-demo box | val | matters | 4.49% (beat 3, CF_z) | 5.19% (beat 3, CF_z) | 2.18%, 1.18% |
| `CONFIRM` | the decided production box (confirmation) | s55 | doesnt_matter | 1.02% (beat 2, CF_my) | 1.68% (beat 2, CF_my) | — |
| `CONFIRM` | the decided production box (confirmation) | val | doesnt_matter | 0.99% (beat 1, CF_my) | 1.24% (beat 1, CF_my) | 0.63%, 0.28% |

Pooled over both kinematics (inconclusive counts as matters). The last column names the coefficient groups whose values fail with ε\* but pass on the noise alone; it decides whether a choice was defaulted.

| box | pooled verdict | groups that fail only with ε\* |
|---|---|---|
| `Y_PER` | matters | force, moment |
| `Y_HALF` | matters | force, moment |
| `Z_WALL` | doesnt_matter | — |
| `Z_OUT` | doesnt_matter | — |
| `X_TIGHT` | doesnt_matter | — |
| `CUR_WALL` | matters | force, moment |
| `CUR_OUT` | matters | force, moment |
| `CONFIRM` | doesnt_matter | — |

Inflation factor K of R's error, per coefficient, shared by every factor box (`measured` from R, R2 and R3; otherwise a fallback, with its reason):

| kinematics | CF_x | CF_y | CF_z | CF_mx | CF_my | CF_mz |
|---|---|---|---|---|---|---|
| s55 | 3 (below_noise) | 3 (below_noise) | 3 (below_noise) | 3 (below_noise) | 3 (below_noise) | 3 (below_noise) |
| val | 3 (below_noise) | 3 (below_noise) | 3 (below_noise) | 3 (below_noise) | 1.6 (measured) | 3 (below_noise) |

van Veen terms: normal K 3 (below_noise), chord K 3 (below_noise).

Y_HALF − R (the half model against the reference): s55 inconclusive, worst 1.85% (beat 2, CF_my); val matters, worst 3.25% (beat 1, CF_my).

Statements about existing data:

- `CUR_WALL` (s55), for examples/prelim_sweep and examples/prelim_sweep_fine: matters.
- `CUR_OUT` (val), for T2a, T4 and T3c: matters.

Controls: C1 passed, C2 passed, C4 passed; C3 measured the noise D_noise.
<!-- boundary-decision:end -->

## What was decided

**The production box is x [0, 8], y [-4, 8], z [0, 8], with outflow on every face, on the
64 × 96 × 64 grid (dx = 0.125).** The tag is `confirmed`: this box was run for both kinematics
and lies within the threshold of the far-field reference R. The choices are:

- **y `isolated`: the span is no longer periodic (#247).** Both cheaper options change the forces
  or moments by more than the threshold:
  - the current periodic span (`Y_PER`, period 4) matters for both kinematics;
  - the half model (`Y_HALF`, a symmetry plane at y = 0) matters for val and is inconclusive for
    s55.

  The y extent [-4, 8] is R's. No smaller isolated y extent was tested, so a cheaper isolated box
  may exist.
- **z `outflow_current`: outflow at the current z faces (#248).** `Z_OUT` does not matter, and it
  is first in the pre-registered z order, so the rule takes it. `Z_WALL` (slip walls at the same
  faces) does not matter either: on this evidence the z walls are not what moves the current
  boxes.
- **x `current`: the current x faces.** `X_TIGHT` does not matter.

No choice was defaulted, by force or by moment coefficients. The adequacy check holds and there
are no noise or dt flags. The controls C1, C2 and C4 passed.

The block has two tables. The first gives each box against R per kinematics. The second pools the
two kinematics, which is the verdict the rule uses, and names the coefficient groups that fail only
because of ε\*; a choice that passes only through such a group would be marked defaulted.

**The confirmation is the evidence.** The production box matches no box in the box table, so the
report's `box` is `null`. Its `confirmation_needed` is `true` because no table box matched. The
confirmation then ran:
- the `CONFIRM_s55` and `CONFIRM_val` decks (sha256 `9d2ed8a8…` and `371bcfd0…`, listed in
  [`pilot_manifest.json`](pilot_manifest.json));
- recorded in [`records/CONFIRM_s55.json`](records/CONFIRM_s55.json) and
  [`records/CONFIRM_val.json`](records/CONFIRM_val.json).

The `CONFIRM` row of the block is that result: worst D 1.02% (s55) and 0.99% (val), and worst
bound D + ε\* 1.68% (s55) and 1.24% (val), against the 2% threshold. The confirmation box
differs from R in x and z at once; its y extent and treatment are R's. So it also checks how the
x and z choices interact, for the chosen box only. No run tests an interaction with the span
treatment.

**Cost.** The production box has 3 × the cells of the current corpus box (8 × 4 × 8, 64 × 32 × 64
at this spacing), at any grid spacing. Measured on the same A5000, a CONFIRM step took 0.145 s
against 0.092 s for `CUR_WALL`, about 1.6 × per step. At the fine spacing the production box is
256 × 384 × 256 = 25.2M cells. The fine-grid pilot's arena peaked at 7,998 MiB for 8.39M cells,
so by that scaling the box needs about 23.4 GiB, which leaves no headroom on the 24 GB A5000; it
fits an A40 or A100.

**The current boxes.** The current corpus box (`CUR_WALL`: y periodic, z slip walls) matters for
both kinematics: its worst D is 4.83% (s55) and 5.88% (val). The current validation-demo box
(`CUR_OUT`: y periodic, z outflow) matters too. The block's last list gives the pre-registered
statements about existing data:
- CUR_WALL's verdict covers both corpora (`examples/prelim_sweep`,
  `examples/prelim_sweep_fine`). It was measured on one corpus case, `s55_f115_p30`, not on every
  configuration.
- CUR_OUT's verdict covers T2a, T4 and T3c.

Neither statement is withheld.

**K.** R's own error is ε\* = K · d1 + noise, where d1 is the R–R2 distance and K an inflation
factor. K is measured as ρ/(ρ − 1), with ρ = d1/d2 and d2 the R2–R3 distance, only when d2 is
above a noise gate: the larger of twice the C3 noise and 5% of the threshold. The C3 noise was
small, so the gate was in effect 5% of the threshold. For every coefficient but one, d2 was below
that gate, so K took the pre-registered fallback 3 (`below_noise`). The exception is val CF_my,
where K was measured (1.6). The van Veen terms also use the fallback. The ratios ρ that were
computed imply K between about 1.4 and 1.8, so the fallback 3 is the conservative side.

**The half model.** `Y_HALF` (the half model, with a symmetry boundary) ran stably with the
immersed-boundary wing. It was rejected on its forces and moments, not on stability.

## What the pilot does not establish

- **Forces and moments only.** The verdicts compare force and moment coefficients. No velocity or
  vorticity field is compared; the slice figure
  ([`boundary_pilot_slices.png`](boundary_pilot_slices.png)) is a picture, not part of any
  verdict. Its sidecar names each plotfile relative to the plot directory it was read from.
- **4 beats only.** Every run is 4 wingbeats long. The beat-to-beat drift of #192 is not
  addressed.
- **Coarse grid only.** Every box uses dx = 0.125 (the 64-cell-per-8-chord coarse grid). Nothing
  here is measured at 256³ or 512³. The proposal assumes a coarse-grid boundary effect carries to
  the fine grid; that is a stated assumption, not a result. The 2% thresholds also sit below the
  coarse grid's own error (relative to the coarse value, the normal peak moves −10.5% to the
  medium grid and −14.5% to the fine grid), so the verdicts compare boxes on one grid, not against the true flow.
- **One factor at a time.** Each factor box changes one axis against R. Interactions between the
  axes are seen only through the confirmation box: x with z, and only for the chosen box.
- **Two kinematics only:** s55 (`s55_f115_p30`, the corpus case) and val (the validation demo).
- **R's error is estimated, not measured directly.** ε\* comes from K, which is extrapolated from
  R, R2 and R3, or takes the fallback described above.
- **A narrow physical setup.** One wing, no body. The kinematics (#142) and the 2Δt marker pose
  lag (#166) are unchanged from the corpus.
- **The half model was rejected on forces, not instability:** it ran stably (see above).

## Effect on other work

- **#192 (corpus regeneration):** a regenerated corpus uses the production box, written alongside
  the existing corpora, not over them. Each run costs 3 × the cells of the current box.
- **#204 (domain-size check):** its large-domain decks are redesigned with the decided treatment:
  y isolated (not periodic) and z outflow. The draft PR #253 waits for this.
- **#220 (AMR and grid convergence):** sizes its domain from the production box.
- **#142 (kinematics) and the parallel immersed-boundary variant:** the production box carries
  over. The half model was rejected, so the symmetry boundary in the parallel variant need not be
  checked for this purpose.
- **#40 / #219 (chordwise force):** the current validation-demo box (`CUR_OUT`) matters, but
  through CF_z (its worst coefficient), not the chord peak. Its van Veen chord shift S against R
  is 1.18% (1.30% with R's error), against the 10% chord threshold. So the boundaries do not
  explain the chord excess.
- **#211 (sphere confinement):** noted only. The pilot measured the flapping wing, not the sphere
  array.

The existing decks and corpora are unchanged by this decision. Their boundaries are described in
the [boundary model](../../docs/coordinate-convention.md#boundary-model) section.
