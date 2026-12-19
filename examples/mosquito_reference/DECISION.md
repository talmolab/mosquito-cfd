# Mosquito reference pilot: decision

OpenSpec change `add-mosquito-reference-point`
(advances [#201](https://github.com/talmolab/mosquito-cfd/issues/201),
[#237](https://github.com/talmolab/mosquito-cfd/issues/237),
[#79](https://github.com/talmolab/mosquito-cfd/issues/79)). The rules, constants and outcome
were fixed in [`PREREGISTRATION.md`](PREREGISTRATION.md) before any run. The steps and files are
described in [`README.md`](README.md).

The block below is generated from [`mref_report.json`](mref_report.json) by
`uv run python scripts/mosquito_reference.py decision`. A test checks that it matches the report,
and another rebuilds the report from the committed table and records. Numbers in the prose are
copied from the block.

## Decision

<!-- mref-decision:start -->
**Outcome: `LESS_RESOLVED_THAN_VAL`**

Reasons:

- 1.5/chord: gci_fine(mref) 0.36400968275337653 > max(gci_fine(val) 0.26887292873523333, GCI_FLOOR 0.05)
- 2.0/chord: gci_fine(mref) 0.36416425981458 > max(gci_fine(val) 0.2713711136885381, GCI_FLOOR 0.05)

| pair | gci_fine (mref) | gci_fine (val) | threshold | p_obs (mref) | p_obs (val) | comparable | passes |
|---|---|---|---|---|---|---|---|
| 1.5/normal | 0.08984 | 0.1319 | 0.1319 | 1.384 | 0.8031 | yes | yes |
| 1.5/chord | 0.364 | 0.2689 | 0.2689 | 1.491 | 1.425 | yes | no |
| 2.0/normal | 0.08784 | 0.1315 | 0.1315 | 1.396 | 0.8078 | yes | yes |
| 2.0/chord | 0.3642 | 0.2714 | 0.2714 | 1.492 | 1.417 | yes | no |

| probe | admissible | reasons |
|---|---|---|
| `VAL_F_PROBE` | yes | - |
| `MREF_F_PROBE` | yes | - |
| `VAL_C_PROBE` | yes | - |
<!-- mref-decision:end -->

## What was decided

**The outcome is `LESS_RESOLVED_THAN_VAL`.** At the reference point the chordwise force is less
resolved than at the validated point: its fine-grid GCI is 0.364 against the validated point's
0.269 (half-stroke 1.5) and 0.364 against 0.271 (half-stroke 2.0). Both chord pairs fail; both
normal pairs pass.

The reference point's ν\* (0.02774, about 4.15× below the validated run's 0.115) gives a higher
Reynolds number, and the chord force was already the less-converged component at the validated
point. The pilot says it is worse at the reference point's Re, but on the same grid, box and
time step.

**Normal force.** For both graded half-strokes, the normal GCI at `mref` (0.090 and 0.088) is
below both the validated point's (0.132 and 0.132) and the floor (0.05). Normal resolution is not
the problem.

**Chord force.** The chord pairs tell the same story T3c does: the chord force is not converged.
At `mref` the chord GCI (0.364) is larger than at `val` (0.269–0.271), so the reference point's
higher Re makes convergence harder, as expected.

**All nine records were accepted, all six runs and three probes are admissible, and no record was
refused.** The probes checked the fine grid's stability, memory and hardware before the full runs.

## What the pilot does not establish

- **Chord convergence is not resolved; this result is about how much worse it gets.** The chord
  GCI is 0.269 at the validated point and 0.364 at the reference point. Neither is small.
- **A single matched configuration.** The reference point was chosen to reproduce the mosquito's
  k and Re_L; a different choice (a different φ₀/ν\* pair with the same Re_L) may converge better.
- **Two half-strokes.** The graded windows are centred at τ = 1.5 and 2.0, clear of beat 1 but
  not covering the full stroke.
- **The domain box is the decided box, not the domain used for the existing corpora.** The
  boundary model was decided separately
  ([`examples/boundary_pilot/DECISION.md`](../boundary_pilot/DECISION.md)); this pilot does not
  recheck it.
- **The pilot converts no deck frequency to hertz.** Deck values and their relation to the
  mosquito's flight are on the
  [flight-scale page](../../docs/mosquito-flight-scale.md#equivalent-frequencies).

## Effect on other work

- **#201 / #237 / #79 (the reference point):** a corpus at the reference point would need either
  a finer grid or mesh refinement for the chord force. The normal force is resolved.
- **#204 (domain-size check):** the settling study used the same decided box and is unaffected.
- **#192 (corpus regeneration):** a regenerated corpus that includes the reference point should
  account for the chord convergence gap.
- **Future:** the page's statement that "grid resolution there has not been checked" is now
  resolved: it has been checked, and the chord force is less resolved than at the validated point.
