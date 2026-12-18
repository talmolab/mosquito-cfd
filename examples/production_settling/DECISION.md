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
0.91 (CF_my) and 0.75 (CF_mz); no baseline for these values (for example P against R) is
computed. Mean CF_z per beat falls from beat 4, `P_s55`'s largest after beat 1, to beat 16 in both runs:
0.3496 to 0.3467 (0.8%) in `P_s55` and 0.3531 to 0.3481 (1.4%) in `R3_s55`; from beat 3,
`P_s55` has no net change (0.3466 to 0.3467) while `R3_s55` falls 1.3%. These observations,
reported and not gated, are consistent with a drift that the production box does not cause,
but the pre-registered rule does not attribute it, and R, which settles at beat 16, is
smaller than R2 and R3, which do not.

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
3.59, with no `not_monotone`, `unmeasurable` or fallback cell: the growth of K that the
feasibility estimate predicted did not occur. The adequacy margin is small at late beats: the
largest ε\* is 0.93% (`s45_f100_p30`, beat 16, CF_my) against the 1% limit.

The K-sensitivity verdicts are computed through N\*, and N\* does not exist (`stop`), so the
report gives them as null for K = 1.6, 3 and 6. Over all 16 beats, at the measured K, the box
verdict is `holds` for each kinematics, with the last `holds` beat 16; the largest D_P + ε\*
is 1.43% (`s45_f100_p30`, beat 2, CF_my), against the 2% threshold. The same sensitivity
formula applied over all 16 beats (ε\* = K · d1 + `D_noise`, computed by hand from the
report's `D_P`, d1 and `D_noise`, not a report field) gives a largest D_P + ε\* of 1.37% at
K = 1.6 and 1.70% at K = 3 (both within 2%), and at K = 6 2.19% for `s45_f100_p30` (above 2%
from beat 15) and 3.04% for `s55_f115_p30` (above 2% at beats 2–3 and 6–16). So the 16-beat `holds` depends on K
being near its measured value, not on the largest K the sensitivity tries.

## K measured on s55_f115_p30, borrowed by s35_f085_p30 and s45_f100_p30

K comes from ρ = d1 / d2 per (beat, coefficient), which needs an R3 run; only
`s55_f115_p30` has one. `s35_f085_p30` and `s45_f100_p30` borrow its K with a floor of 3
(`K_FLOOR_BORROWED`), so their K is 3 to 3.59, and each uses its own d1 (its R against its R2).
`D_noise` is measured once, `C3_s55` against `P_s55`, and applied to every kinematics. A
kinematics whose reference error decays more slowly than `s55`'s would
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
- K and `D_noise` are measured on one kinematics (`s55_f115_p30`), and the largest reference
  (R3) is one run of 16 beats; no R4.
- A deviation after the freeze: `R3_RETRY_HOURS` changed from 18 to 60 (`deviations.json`;
  design D2, "Why 60 h instead of 18 h"). It is operational only and changes no analysis
  constant. The `R3_s55` run that produced the data was submitted from the committed workflow
  file with only `maxDuration` changed to 60 h; its record holds the 18 h file's sha256, linked
  to the file that ran by a `deviations.json` chain (design D2, "Why the workflow file has a
  deviation chain").

## Effect on the regeneration change, #192 and #204

- **Regeneration change:** it cannot take N from this study. #192's rule does not settle
  `s45_f100_p30` or `s55_f115_p30` within 16 beats in the decided box. Since `R3_s55` does not
  settle either, a larger box alone would not obviously help; the open choice is
  between a longer run, a different settling target than #192's 1% rule (for example the
  slow drift of the mean coefficients), or training on unsettled beats. That is the
  regeneration change's decision, not this study's.
- **#204 (domain size):** over 16 beats, at the measured K, the decided box stays within 2% of
  the far field, after the reference error, for all three kinematics (largest D_P + ε\* 1.43%),
  and R is adequate at every beat. This is a reported result, not the gated outcome, since N\*
  does not exist; with K = 6 at every cell it would not hold for `s45` and `s55`.
- **#192 (settled-beat corpus):** the 8-beat finding carries over to the decided box: 8 beats do
  not settle any of the three configurations, and 16 beats settle only `s35_f085_p30` (N\*_run
  12). For `s55` the largest box does not settle either; the pre-registered attribution is
  `unattributed`.
