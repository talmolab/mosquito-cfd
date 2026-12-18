# Production-box settling: decision

<!-- production-decision:start -->
```
outcome = stop_not_settled
N = none
settling action = stop
box verdict s35_f085_p30 = none
box verdict s45_f100_p30 = none
box verdict s55_f115_p30 = none
last holds beat s35_f085_p30 = 16
last holds beat s45_f100_p30 = 16
last holds beat s55_f115_p30 = 16
N*_run P_s35 = 12
N*_run P_s45 = none
N*_run P_s55 = none
N*_run R_s35 = none
N*_run R_s45 = none
N*_run R_s55 = 16
N*_run R2_s35 = 12
N*_run R2_s45 = 11
N*_run R2_s55 = none
N*_run R3_s55 = none
```
<!-- production-decision:end -->

## Attribution of the s55_f115_p30 drift

The label is `unattributed`. `P_s55` does not settle within 16 beats (worst at beat 16,
CF_my), so the drift needs attributing. `R3_s55`, the largest box, does not settle either: #192's
rule finds it not contracting over its 16 beats. `R_s55` settles at beat 16, its last. The rule
gives `box` only when R3 settles and `not_box` only when R and R3 both do not, so a settled R
with an unsettled R3 is `unattributed`.

The beat-to-beat changes of `P_s55` and `R3_s55` (beats 3–16, phase ≥ 0.05, each beat
normalised by its RMS) correlate at r = 0.73 (CF_x), 0.90 (CF_y), 0.95 (CF_z), 0.87 (CF_mx),
0.91 (CF_my) and 0.75 (CF_mz). Mean CF_z per beat falls from beat 4 to beat 16 in both: 0.3496
to 0.3467 in `P_s55` and 0.3531 to 0.3481 in `R3_s55`. The slow drift is present in the largest
box as well, and moves with the production box's. This is reported, not gated.

## The 8-beat comparison with #192

Cut at 8 beats, no `production` or `reference` run settles: `P_s35`, `P_s55`, `R_s45` and
`R_s55` are not contracting over 8 beats, and `P_s45` and `R_s35` have no settled beat (worst at
beat 8). #192's coarse study, in the retired box, settled `s45_f100_p30` at 7 beats and did not
settle `s35_f085_p30` or `s55_f115_p30` within 8. The two agree for `s35` and `s55` and differ
for `s45`: in the decided box `P_s45` does not settle by beat 8, nor by beat 16. The two
studies run the same kinematics on the same coarse grid in different boxes (the decided box
against #192's y-periodic box with z slip walls). This study does not separate the box from
the 1% rule's margin at beats 7–8 as the cause.

## R's adequacy and the K sensitivity

R is adequate at every beat: ε\* stays at or below `REFERENCE_FRACTION` · τ (1% of the peak)
at every (beat, coefficient) of all three kinematics, so no first failing beat exists. Every
cell has a measured or floored K: for `s55_f115_p30` K runs from 1.42 (the floor `K_MIN`) to
3.59, with no `not_monotone`, `unmeasurable` or fallback cell, so the feasibility estimate's
expected `box_inconclusive` did not occur. The K-sensitivity verdicts are computed through N\*,
and N\* does not exist (`stop`), so they are null for K = 1.6, 3 and 6. Over all 16 beats the
box verdict is `holds` for each kinematics, with the last `holds` beat 16. The largest D_P + ε\*
is 1.43% (`s45_f100_p30`, beat 2, CF_my), against the 2% threshold.

## K measured on s55_f115_p30, borrowed by s35_f085_p30 and s45_f100_p30

K comes from ρ = d1 / d2 per (beat, coefficient), which needs an R3 run; only
`s55_f115_p30` has one. `s35_f085_p30` and `s45_f100_p30` borrow its K with a floor of 3
(`K_FLOOR_BORROWED`), so their K is 3 to 3.59, and each uses its own d1 (its R against its R2)
and its own `D_noise`. A kinematics whose reference error decays more slowly than `s55`'s would
be given too small a K; the floor of 3 is the factor for a 1/L decay at the R2/R size ratio
(design D3).

## What box_assisted can and cannot show for s35_f085_p30 and s45_f100_p30

For `s35_f085_p30` and `s45_f100_p30` the far-field run is R2 (`R2_s35`, `R2_s45`), not an R3.
A `box_assisted` for them would say that R2 does not settle by N\*; it could not separate a
box effect from R2's own floor, which R2 reaches in fewer beats than R3. `R2_s45` is judged on
its first 13 beats, so for N\* ≥ 13 its check is only "settles within 13 beats". Here the row
was not reached: the outcome is `stop_not_settled`, which precedes it. As reported values,
`R2_s35` settles at beat 12, the same beat as `P_s35`; `R2_s45` settles at beat 11 within its
13 beats, while `P_s45` does not settle within 16. Neither is a sign that the production box
makes runs settle.

## Limits

- Coarse grid only (dx = 0.125); the fine grid is not run.
- Three p30 configurations (`s35_f085_p30`, `s45_f100_p30`, `s55_f115_p30`) at ν\* = 0.115;
  pitch 45 and 60, other ν\* and change 2's reference point are not covered.
- One wing.
- The near-wing field change of the `production` runs is reported, not gated.
- K is measured on one kinematics, and the largest reference (R3) is one run of 16 beats; no R4.

## Effect on the regeneration change, #192 and #204

- **Regeneration change:** it cannot take N from this study. #192's rule does not settle
  `s45_f100_p30` or `s55_f115_p30` within 16 beats in the decided box. Since `R3_s55` does not
  settle either, a larger box alone would not obviously help; the open choice is
  between a longer run, a different settling target than #192's 1% rule (for example the
  slow drift of the mean coefficients), or training on unsettled beats. That is the
  regeneration change's decision, not this study's.
- **#204 (domain size):** over 16 beats the decided box stays within 2% of the far field, after
  the reference error, for all three kinematics (largest D_P + ε\* 1.43%), and R is adequate at
  every beat. This is a reported result, not the gated outcome, since N\* does not exist.
- **#192 (settled-beat corpus):** the 8-beat finding carries over to the decided box: 8 beats do
  not settle any of the three configurations, and 16 beats settle only `s35_f085_p30` (N\*_run
  12). The `s55` drift is present in the largest box, so it is not only a box effect.
