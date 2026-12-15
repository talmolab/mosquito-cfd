# flapping-wing-boundary-model Specification

## Purpose
TBD - created by archiving change decide-boundary-model. Update Purpose after archive.
## Requirements
### Requirement: Boundary pilot box set

`src/mosquito_cfd/benchmarks/boundary_pilot.py` SHALL define exactly these ten boxes. The hinge is
at (4, 0.5, 4).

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

Every box SHALL satisfy all of these:
- dx = dy = dz = 0.125;
- integer faces;
- the hinge strictly inside the box;
- code 0 on both faces of every periodic axis;
- a code in {2, 3, 4} on every non-periodic face.

Each of `Y_PER`, `Y_HALF`, `Z_WALL`, `Z_OUT` and `X_TIGHT` SHALL differ from `R` in exactly one
axis.

Every hinge-to-face distance of `R2` SHALL be at least `R_MARGIN_RATIO` times `R`'s, and every
hinge-to-face distance of `R3` at least `R_MARGIN_RATIO` times `R2`'s.

`R3` SHALL run on the cluster A40s, because it does not fit the A5000's arena cap. Every other
box SHALL run on gh-04.

The pilot SHALL run each box with two kinematics:
- `s55`, which is s55_f115_p30;
- `val`, the validation kinematics (70°, f\* = 1, 45°).

#### Scenario: Box geometry is consistent

- **Given** the ten boxes
- **When** each is checked
- **Then** `(prob_hi − prob_lo) / n_cell == 0.125` on every axis, every face is an integer, every
  periodic axis has code 0 on both faces, and no non-periodic face has code 0
- **And** the hinge lies strictly inside every box

#### Scenario: Factor boxes change one axis

- **Given** the five factor boxes
- **When** each is compared with `R` axis by axis (extent, periodicity and codes)
- **Then** exactly one axis differs: y for the `Y_*` boxes, z for the `Z_*` boxes and x for
  `X_TIGHT`

#### Scenario: Reference margins

- **Given** `R`, `R2` and `R3`
- **When** each face's hinge-distance ratio is computed for R2/R
  and R3/R2
- **Then** every ratio is at least 1.5

#### Scenario: The current boxes match the committed decks

- **Given** `CUR_WALL`, `CUR_OUT` and the committed decks
- **When** their domain keys (`geometry.prob_lo`, `geometry.prob_hi`, `geometry.is_periodic`,
  `amr.n_cell`, `ns.lo_bc` and `ns.hi_bc`) are compared
- **Then** `CUR_WALL` equals `examples/prelim_sweep/inputs/inputs.3d.s55_f115_p30`
- **And** `CUR_OUT` equals `examples/flapping_wing/inputs.3d.validation`

### Requirement: Pilot decks differ from their base only in declared keys

The renderer SHALL build each pilot deck from its kinematics' committed base deck:
- `examples/prelim_sweep/inputs/inputs.3d.s55_f115_p30` for `s55`;
- `examples/flapping_wing/inputs.3d.validation` for `val`.

A pilot deck SHALL differ from its base only in these keys: `geometry.prob_lo`,
`geometry.prob_hi`, `geometry.is_periodic`, `amr.n_cell`, `ns.lo_bc`, `ns.hi_bc`, `max_step`,
`stop_time`, `amr.plot_int`, `amr.plot_per`, `amr.check_int` and `amrex.the_arena_init_size`.

The two C3 decks SHALL be `CUR_WALL` with `amr.max_grid_size = 16`, and SHALL differ in nothing
else. The renderer SHALL raise on any other difference, naming the key.

The run settings SHALL be:
- `stop_time = N_BEATS / f*`;
- `max_step = ceil(round(STEP_HEADROOM · stop_time / 5e-4, 9))`;
- `amr.plot_per = 0.5 / f*`;
- `amr.check_int = -1`;
- `amrex.the_arena_init_size = 12884901888` (12 GiB) for the gh-04 boxes, and `34359738368`
  (32 GiB) for `R3` on the A40.

Decks, fallback decks (when generated) and `pilot_manifest.json` SHALL be written with LF line
endings and SHALL regenerate byte for byte. `--check` SHALL exit non-zero on any drift. No existing
deck SHALL be edited.

The manifest's `protected_files` SHALL record the sha256 of every tracked file matching any of:
- `examples/flapping_wing/inputs.3d.*`;
- `examples/prelim_sweep/inputs/*`;
- `examples/prelim_sweep_fine/inputs/*`.

These are the base decks and the decks this change must not edit. `examples/settling_check/` has
its own guards. Another change that edits a protected file SHALL regenerate the manifest. After
launch, that is a deviation.

#### Scenario: Only declared keys differ

- **Given** each committed pilot deck and its base, parsed into key → value maps (comments
  stripped, whitespace normalized)
- **When** their differing keys are listed
- **Then** the list is a subset of the declared set
- **And** `max_step` is 7,653 for `s55` and 8,800 for `val`
- **And** `amrex.the_arena_init_size` is 34359738368 for both `R3` decks and 12884901888 for
  every other deck, and the manifest's `host_class` is `a40` for the `R3` decks and `a5000` for
  the others

#### Scenario: C3 differs from CUR_WALL only in max_grid_size

- **Given** each C3 deck and the `CUR_WALL` deck of the same kinematics
- **When** their keys are compared
- **Then** the only difference is `amr.max_grid_size`, 16 against 32

#### Scenario: An undeclared difference is refused

- **Given** a box or override that would change `ns.cfl`, `particle_inputs.radius`, or
  `amr.max_grid_size` outside C3
- **When** the renderer runs
- **Then** it raises, naming the key

#### Scenario: Regeneration is byte-identical and LF

- **Given** the committed decks and manifest
- **When** the driver regenerates them in `--check` mode
- **Then** every file matches byte for byte, no file contains `\r`, `git check-attr eol` gives
  `lf` for decks and manifest, and `git check-attr text` gives `unset` for parquet and png under
  `examples/boundary_pilot/`
- **And** a one-byte change to a copy in a temporary directory makes `--check` exit non-zero

#### Scenario: Pinned files are untouched

- **Given** `pilot_manifest.json` `protected_files`
- **When** each file's sha256 is computed from the working tree
- **Then** it equals the recorded value
- **And** the recorded value for `inputs.3d.validation` equals `run_metadata_t2a.json`
  `inputs.hash`
- **And** the recorded paths equal the tracked files (`git ls-files`) matching the three
  patterns, with a positive count for each pattern

### Requirement: Boundary-proximity gate

Before writing a deck, the generator SHALL pose every marker of `examples/flapping_wing/wing.vertex`
with the Python kinematics mirror. It SHALL use the deck's own amplitudes and f\*, and at least
2,000 phases per beat plus the stroke and pitch reversal phases.

For every non-periodic face, the generator SHALL compute the minimum signed distance of any marker
to that face. A marker outside the domain has a negative distance. The generator SHALL refuse the
box if that distance is less than `GATE_CELLS · dx`. A distance of exactly `GATE_CELLS · dx` SHALL
pass.

Periodic axes SHALL NOT be checked. Each minimum distance SHALL be written to the manifest, in
cells and rounded to 1e-6.

#### Scenario: Posing matches hand-computed poses

- **Given** the tip marker at φ = +φ₀ with α = 0, at φ = −φ₀ with α = 0, and at φ = 0 with α = α₀,
  for each kinematics
- **When** the gate poses it
- **Then** its position equals the hand-computed rotation about the hinge to 1e-9
- **And** the posed z extent for `val` is 4 ± 0.335 (to 1e-3)
- **And** amplitudes and f\* are read from the deck (55, 1.15, 30 for `s55`)

#### Scenario: All boxes pass with recorded margins

- **Given** the ten boxes and both kinematics
- **When** the gate runs
- **Then** every box passes
- **And** the `Y_HALF` y-lo margin is between 2.6 and 2.9 cells for `val` and between 3.3 and 3.6
  for `s55`

#### Scenario: Gate boundary and refusal

- **Given** a synthetic marker set whose closest marker is exactly 0.25 (2·dx) from a non-periodic
  face, then the same set shifted 1e-6 closer, then a synthetic box with a non-periodic y-lo face at
  y = 0.4 posed with `val` (reach starts at y = 0.341)
- **When** the gate runs on each
- **Then** the first passes, the second is refused, and the third is refused naming the y-lo face
  with a negative margin (about −0.47 cells)

#### Scenario: Periodic faces are not gated

- **Given** a synthetic y-periodic box with y ∈ [0, 3.625] posed with `val`, whose tip comes within
  1.2 cells of y = 3.625
- **When** the gate runs
- **Then** the box passes, and no y-face margin is recorded

### Requirement: Pilot coefficients, distance and van Veen shift

The pilot SHALL build coefficients through `dataset._extract_config`. It SHALL pass a one-row config
built from the deck (name, input file, f\*, stroke, pitch and the remaining keys
`_extract_config` reads). It SHALL then apply `settling.drop_clamped_rows` and
`settling._split_beats`.

A run SHALL be marked inadmissible, without raising, if any of these holds:
- it yields fewer than `N_BEATS` complete beats;
- `_split_beats` raises;
- any force value is not finite.

For box X, kinematics k, beat b and coefficient c ∈ {CF_x, CF_y, CF_z, CF_mx, CF_my, CF_mz}:
- `D_X(k, b, c)` SHALL be the RMS over X's rows in beat b of the coefficient minus R's, with R
  interpolated at X's phases, divided by R's peak |coefficient| in beat b;
- in beat 1, rows with phase < `PHASE_START` SHALL be dropped from both runs before the peak and
  the RMS are taken;
- a zero or non-finite peak, or a non-finite result, SHALL give `D = +inf`.

For `val`, the shift `S_X(q)`, with q ∈ {normal, chord}, SHALL be `|P_X − P_R| / |P_R|`. The peaks
SHALL come from `reconstruct_wing_body_forces` and `body_frame_overall_match`, applied to a beat-1
cut (t < 1/f\*) of each CSV.

#### Scenario: Coefficient parity with the corpus

- **Given** a CSV synthesised from `examples/prelim_sweep/dataset.parquet`'s s55_f115_p30 raw
  `time, Fx..Mz` plus `iStep = rint(time / 5e-4)` and the moment origin (4, 2, 4)
- **When** the pilot's config builder and coefficient path run on it with the corpus deck
- **Then** `CF_x..CF_mz`, `phase` and `wingbeat` equal the parquet's columns bit for bit

#### Scenario: Identical runs have zero distance

- **Given** two identical coefficient frames
- **When** `D` is computed
- **Then** it is 0 for every (b, c)

#### Scenario: A known offset

- **Given** R with `CF_z = sin(2π·phase)` on a phase grid that includes 0.25, and a box on the same
  grid with `CF_z` larger by 0.01
- **When** `D` is computed for beat 2
- **Then** it equals 0.01 to within 1e-9
- **And** in beat 2 a box that differs from R only at phase < 0.05 gives D > 0 (the start-up
  drop applies to beat 1 only)

#### Scenario: Beat-1 start-up rows are excluded before the peak

- **Given** R with a spike of 100 at phase < 0.05 in beat 1 and peak 1 elsewhere, and a box equal
  to R plus 0.01 at phase ≥ 0.05 and plus 10 at phase < 0.05
- **When** `D` is computed for beat 1
- **Then** it equals 0.01 to within 1e-9, so neither the spike in the peak nor the start-up offset
  counts

#### Scenario: Inadmissible runs

- **Given** in turn:
  - an `s55` frame whose last row is a clamped step (dt = 2.6e-4) carrying a spike;
  - a frame with only 3 complete beats;
  - a frame whose beat 2 is incomplete while beat 3 is complete;
  - a frame with one NaN `Fz`
- **When** the builder runs
- **Then** the clamped row is excluded from `D`, and each of the other three is marked inadmissible
  without raising

#### Scenario: The van Veen shift uses beat 1 only

- **Given** a synthetic 4-beat `val` CSV whose beat-3 chord peak exceeds its beat-1 chord peak
- **When** `S` is computed
- **Then** it uses the beat-1 peak

#### Scenario: A zero peak

- **Given** an R coefficient that is identically zero in a beat
- **When** `D` is computed
- **Then** it is +inf

### Requirement: Pre-registered constants

These constants SHALL have equal values in three places: `boundary_pilot.py`, the
`boundary-constants` block of `examples/boundary_pilot/PREREGISTRATION.md`, and this requirement.

| constant | value |
|---|---|
| `TAU_FORCE` | 0.02 |
| `TAU_MOMENT` | 0.02 |
| `TAU_VV_NORMAL` | 0.05 |
| `TAU_VV_CHORD` | 0.10 |
| `EPS_INFLATION` | 3.0 |
| `REFERENCE_FRACTION` | 0.5 |
| `PHASE_START` | 0.05 |
| `GATE_CELLS` | 2 |
| `N_BEATS` | 4 |
| `STEP_HEADROOM` | 1.1 |
| `R_MARGIN_RATIO` | 1.5 |
| `K_MIN` | 1.42 |
| `K_MAX` | 6.0 |
| `NOISE_GATE_FRACTION` | 0.05 |

The test SHALL read this requirement from the effective spec (live plus active deltas).
`tests/_spec_claims.effective_spec` SHALL treat a capability that has no live `spec.md` as an
empty live spec when an active change ADDs to it. It SHALL raise when the capability has
neither, with `FileNotFoundError`. It SHALL
parse its table rows with a parser in the pilot module, and SHALL find all 14 names in each source.

#### Scenario: Constants agree

- **Given** the three sources
- **When** the constants are read from each
- **Then** each source yields all 14 names and the values are equal
- **And** the test fails if one value is edited in one place only, if a constant is missing from
  any one place, or if a parse finds zero rows

#### Scenario: Effective spec of an added capability

- **Given** a temporary specs directory with no `flapping-wing-boundary-model/spec.md`, and a
  change that ADDs to that capability; then the same without the change
- **When** `effective_spec` runs
- **Then** the first returns the added requirements, and the second raises `FileNotFoundError`

### Requirement: Error of the reference and verdicts

The error terms SHALL be:
- `d1(k, b, c) = D_R2(k, b, c)`, which is R2 against R;
- `d2(k, b, c)`, which is R3 against R2, computed with the D formula but normalised by **R's**
  peak;
- `ρ(k, c)` = pooled `d1` / pooled `d2`, where the pooled value of a per-beat quantity `d` is
  `sqrt(mean over b ∈ {2, 3, 4} of d(k, b, c)²)`. Pooling reduces noise, and beat 1 is excluded
  because of start-up.

`K(k, c)` SHALL be taken from the first rule that applies, in this order, and the report SHALL
record the matching reason:
1. C4 failed: `K = EPS_INFLATION`, reason `c4_failed`.
2. `R3` is inadmissible: `K = EPS_INFLATION`, reason `r3_inadmissible`.
3. A pooled `d1` or `d2` is not finite, or the pooled `d2` is 0: `K = EPS_INFLATION`, reason
   `non_finite`. This SHALL NOT raise.
4. The pooled `d2` is below `max(2 · D_noise, NOISE_GATE_FRACTION · τ_c)`, too small to measure
   a trend: `K = EPS_INFLATION`, reason `below_noise`.
5. `ρ ≤ 1`, so the error is not shrinking: `K = K_MAX`, reason `not_monotone`.
6. `ρ/(ρ − 1) > K_MAX`, which is very slow decay: `K = K_MAX`, reason `slow_decay`.
7. Otherwise `K = max(K_MIN, ρ/(ρ − 1))`, reason `measured` (or `floored` when `K_MIN` applies).

For each (k, b, c), `ε*(k, b, c) = K(k, c) · d1(k, b, c) + D_noise(k, b, c)`, where `D_noise` is
the C3 distance for the same kinematics. `D_noise` in rule 4 is pooled the same way.

**When the trend is not shrinking** (rule 5), R's error is at least about the change from R2 to
R3. So `ε*(k, b, c) = max(K_MAX · d1, d1 + d2)(k, b, c) + D_noise(k, b, c)`.

**The van Veen terms** SHALL use the same rules per q, with:
- `d1 = S_R2(q)`;
- `d2` = R3's shift against R2, divided by `|P_R(q)|`;
- the gate `max(2 · S_noise(q), NOISE_GATE_FRACTION · τ_q)`;
- no pooling, since there is one beat;
- `ε*_vv(q) = K_vv(q) · S_R2(q) + S_noise(q)`, or `max(K_MAX · S_R2(q), S_R2(q) + d2(q)) + S_noise(q)`
  when the reason is `not_monotone`.

**Why `K = ρ / (ρ − 1)`.** It follows when R's error from the far field shrinks by the factor ρ
at each reference step (R → R2 → R3, each about 1.5×). It is an estimate, not a bound.
- The face ratios are unequal (1.5–1.78), and the distance that matters runs from the wing and
  wake rather than from the hinge. So the measured K can read up to about 15% low at p = 1.
- `K_MIN` is the p = 3 value at r = 1.5, the fast-decay (pressure) limit.
- `K_MAX` = 6 (ρ = 1.2) bounds slow decay. It also covers a non-shrinking trend, so K has no
  jump at ρ = 1.

`τ_c` SHALL be `TAU_FORCE` for CF_x..CF_z and `TAU_MOMENT` for CF_mx..CF_mz. `τ_q` SHALL be
`TAU_VV_NORMAL` or `TAU_VV_CHORD`.

Adequacy SHALL hold where `ε* ≤ REFERENCE_FRACTION · τ_c`, and where
`ε*_vv ≤ REFERENCE_FRACTION · τ_q`. It SHALL be reported for every (k, b, c) and q. It SHALL NOT
stop the pilot.

Each factor box, `CUR_WALL`, `CUR_OUT` and each confirmation box SHALL get exactly one verdict
**per kinematics**, taken over all beats and coefficients of that kinematics (and both q for
`val`):
- **doesn't matter**: `D_X + ε* ≤ τ_c` everywhere, and `S_X(q) + ε*_vv ≤ τ_q` for both q;
- **matters**: `D_X − ε* > τ_c` somewhere, or `S_X(q) − ε*_vv > τ_q` for some q;
- **inconclusive**: anything else.

The decision table SHALL use a **pooled** verdict per box:
- matters if either kinematics' verdict is matters;
- doesn't matter only if both are doesn't matter;
- inconclusive otherwise.

Statements about existing data SHALL use the single-kinematics verdict.

If a C3 run is inadmissible, the user SHALL be asked whether to rerun it. If it is not
rerun, or the rerun is also inadmissible, its `D_noise` and `S_noise` SHALL be +inf.

A non-finite value SHALL never yield "doesn't matter". An inadmissible box SHALL count as
**matters**.

The report SHALL flag any `D_noise > 0.1 τ_c`, and any `dt_min` below 5e-4 other than on the
clamped step.

**Statements about existing data** SHALL each use only the kinematics that data uses, and SHALL
report the three-way verdict with the interval `[D − ε*, D + ε*]`:
- the corpus statement uses `CUR_WALL × s55`;
- the T2a/T4/T3c statement uses `CUR_OUT × val`.
They SHALL NOT state "matters" for an inconclusive verdict.

**Defaulted.** An axis SHALL count as defaulted (toward a later option in its row order) when a
cheaper option's box is inconclusive, but would be "doesn't matter" with ε\* replaced by
`D_noise` alone (and `ε*_vv` by `S_noise`).

#### Scenario: Measured inflation factor

- **Given** a force coefficient with `d1 = 0.004` and `d2 = 0.002` in each of beats 2–4,
  `D_noise = 0.0005` in every beat, R3 admissible and C4 passed
- **When** K and ε\* are computed
- **Then** ρ = 2, `K = 2` (reason `measured`), and the beat-2 ε\* is 0.0085 to within 1e-12
- **And** changing only `d2`:
  - `d2 = 0.005` (ρ = 0.8) gives `K = 6`, reason `not_monotone`, ε\* = 0.0245;
  - `d2 = 0.004` (ρ = 1) gives `K = 6`, reason `not_monotone`;
  - `d2 = 0.004 / 1.1` (ρ = 1.1) gives `K = 6`, reason `slow_decay`;
  - `d2 = 0.001`, which is exactly the gate `max(0.001, 0.001)`, gives ρ = 4 and
    ρ/(ρ − 1) = 4/3, so `K = 1.42` (reason `floored`) and ε\* = 0.00618;
  - `d2 = 0.0009` (below the gate) gives `K = 3`, reason `below_noise`, ε\* = 0.0125
- **And** a pooled `d1 = +inf`, or `d2 = 0`, gives `K = 3`, reason `non_finite`, without raising
- **And** R3 inadmissible together with `d2 = 0.005` gives reason `r3_inadmissible`, and C4
  failed together with R3 inadmissible gives reason `c4_failed`
- **And** R3 inadmissible with `d2` = NaN gives `r3_inadmissible`, not `non_finite`
- **And** `d1 = 0.0008` with `d2 = 0.0009` (below the gate, ρ < 1) gives `below_noise`, not
  `not_monotone`
- **And** the gate's two arms are tested separately:
  - with `D_noise = 1e-7`, `d2 = 0.0009` gives `below_noise`, from the absolute floor
    0.05·τ = 0.001;
  - with `D_noise = 0.001`, `d2 = 0.0015` gives `below_noise`, from the noise arm 2·D_noise =
    0.002
- **And** pooling: with `d2` = 0.001, 0.002, 0.003 in beats 2–4 and `d2 = 1` in beat 1,
  ρ = 0.004 / sqrt(14e-6 / 3), and K = ρ/(ρ − 1) ≈ 2.1742 (to 1e-4)
- **And** for a trend that is not shrinking, `d1 = 0.0002` and `d2 = 0.003` give K = 6 and
  ε\* = max(0.0012, 0.0032) + 0.0005 = 0.0037

#### Scenario: The R3 distance uses R's peak

- **Given** R, R2 and R3 frames where R's beat-2 CF_z peak is 1, R2's is 2, and R3 = R2 + 0.01
- **When** `d2` is computed
- **Then** it is 0.01 to within 1e-9, not 0.005
- **And** for the van Veen terms, `|P_R(chord)| = 1`, `P_R2 = 2` and `P_R3 = 2.01` give a
  shift of 0.01, not 0.005

#### Scenario: Measured K for the van Veen terms

- **Given** `S_R2(chord) = 0.02`, R3's chord shift against R2 = 0.01 (relative to
  `|P_R(chord)|`), `S_noise(chord) = 0.0005`, R3 admissible and C4 passed
- **When** `ε*_vv(chord)` is computed
- **Then** `K_vv = 2` (reason `measured`) and `ε*_vv(chord)` = 0.0405 to within 1e-12
- **And** a shift of 0.004, below the gate `max(2·0.0005, 0.05·0.10)` = 0.005, gives
  `K_vv = 3`, reason `below_noise`
- **And** `S_R2(chord) = 0.001` with a shift of 0.006 (above the gate, ρ ≈ 0.167) gives `K_vv = 6`,
  reason `not_monotone`, and `ε*_vv(chord)` = max(0.006, 0.007) + 0.0005 = 0.0075

#### Scenario: Error budget

- **Given** ε = `d1` = 0.001, `K = EPS_INFLATION` (no usable trend) and `D_noise` = 0.0005 for
  one (k, b, c)
- **When** ε\* is computed
- **Then** it is 0.0035 to within 1e-12
- **And** with `S_R2(chord) = 0.001`, no usable trend and `S_noise(chord) = 0.0005`,
  `ε*_vv(chord)` is 0.0035 to within 1e-12

#### Scenario: Exact boundaries

- **Given** the verdict function called with its thresholds passed as a parameter, τ = 0.5 on
  one coefficient and ε\* = 0.25 (both exact in binary), with every other D, S and ε\* zero
- **When** `D_X` is 0.25, 0.5 or 0.75
- **Then** the verdicts are doesn't matter, inconclusive and inconclusive
- **And** `D_X` = 0.875 gives matters

#### Scenario: Verdict boundaries at the real threshold

- **Given** ε\* = 0.004 and `TAU_FORCE` on one force coefficient, with everything else zero
- **When** `D_X` is 0.0159, 0.0161, 0.0239 or 0.0241
- **Then** the verdicts are doesn't matter, inconclusive, inconclusive and matters

#### Scenario: Thresholds map to coefficients

- **Given** the verdict function called with injected thresholds τ_force = 0.02 and
  τ_moment = 0.05 (distinct, so the mapping is visible), `D_X = 0.03` and ε\* = 0 on a single
  coefficient
- **When** that coefficient is a moment, and then a force
- **Then** the verdict is doesn't matter, and then matters
- **And** with the pre-registered constants (both 0.02), both verdicts are matters

#### Scenario: van Veen shift alone decides

- **Given** every `D_X` zero and `S_X(chord) = 0.12` with `ε*_vv = 0`
- **When** the verdict is computed
- **Then** it is matters
- **And** `S_X(chord) = 0.07` alone gives doesn't matter, while `S_X(normal) = 0.07` alone gives
  matters

#### Scenario: Non-finite values and reported adequacy

- **Given** in turn: a NaN `D_X`; a NaN ε; ε\* = 0.011 on a force coefficient; and `ε*_vv(chord)`
  = 0.06
- **When** verdicts and adequacy are computed
- **Then** the NaN `D_X` is not "doesn't matter", and a NaN ε gives an inconclusive verdict
- **And** adequacy is reported as failing for the last three, naming (k, b, c) or q, while
  `decide` still returns `DECIDED`

#### Scenario: Flags

- **Given** `D_noise` = 0.003 on a force coefficient, and a `run.log` fixture whose `dt_min` is
  4.9e-4 on a non-final step
- **When** the report is built
- **Then** both are flagged
- **And** `D_noise` = 0.001 on a force coefficient, and a `dt_min` of 4.9e-4 only on the clamped
  final step, are not flagged
- **And** with injected thresholds τ_force = 0.02 and τ_moment = 0.05, `D_noise = 0.004` is not
  flagged on a moment but is flagged on a force

### Requirement: Pre-registered decision rule

`boundary_pilot.decide` SHALL return an outcome and, when the outcome is `DECIDED`, per-axis
choices. It SHALL return `CONTROL_FAILED` when C1 failed, and then `REFERENCE_INADMISSIBLE` when R
or R2 is inadmissible, checked in that order. Otherwise it SHALL choose as in this table, treating
inconclusive as matters:

| axis | condition | choice | extent | faces |
|---|---|---|---|---|
| y | `Y_PER` doesn't matter | `periodic` | [0, 4] | periodic |
| y | else `Y_HALF` doesn't matter | `half_model` | [0, 8] | symmetry low, outflow high |
| y | else | `isolated` | [−4, 8] | outflow |
| z | `Z_OUT` doesn't matter | `outflow_current` | [0, 8] | outflow |
| z | else `Z_WALL` doesn't matter | `wall_current` | [0, 8] | slip walls |
| z | else | `outflow_far` | [−6, 10] | outflow |
| x | `X_TIGHT` doesn't matter | `current` | [0, 8] | outflow |
| x | else | `far` | [−4, 12] | outflow |

A production box that equals a box already run SHALL be confirmed when that box's pooled verdict
is "doesn't matter", and `R` SHALL be confirmed by definition. Any other production box SHALL
need confirmation runs, one per kinematics, whose pooled verdict against R is "doesn't matter".

**When confirmation fails, is inconclusive, or the user declines the confirmation run**, or when a
matched production box's own pooled verdict is not "doesn't matter", `decide` SHALL fall back to a
confirmed box. It SHALL choose, among the already-run boxes that meet all three of these
conditions, the one with the fewest cells, breaking ties by the order of the box table:
- its pooled verdict is "doesn't matter" (`R` always qualifies);
- its per-axis choices are, on every axis, the decided choice or one later in that axis's row
  order;
- it is one of the eight matched boxes.

It SHALL return `DECIDED`, tagged `fallback_to_confirmed`. `PRODUCTION_UNCONFIRMED` SHALL NOT
be an outcome.

Under the fallback, the far faces SHALL take the R′ codes, and matching SHALL use the fallback boxes.

#### Scenario: Every stop and branch

- **Given** a table covering:
  - each stop, alone and together (the order is checked);
  - each per-axis branch;
  - both z options passing (`outflow_current` wins);
  - inconclusive treated as matters;
  - an inadmissible factor box;
  - a failed adequacy with `DECIDED` still returned;
  - each axis's "defaulted toward R" case and its negative;
  - a box whose verdict is matters for `s55` and doesn't matter for `val`, pooled as matters;
  - an inadmissible `R3`, which gives `DECIDED` with every K reason `r3_inadmissible`, and does
    not enter fallback mode;
  - an inadmissible C3, which gives `D_noise = S_noise = +inf` and leaves every cheaper option
    inconclusive
- **When** `decide` runs on each row
- **Then** it returns the tabulated outcome and choices

#### Scenario: All 18 production boxes

- **Given** each of the 3 × 3 × 2 choice combinations
- **When** the production box is assembled
- **Then** it has the extents and codes in the table
- **And** exactly these eight are matched to already-run boxes:
  - (`periodic`, `wall_current`, `current`) is `CUR_WALL`;
  - (`periodic`, `outflow_current`, `current`) is `CUR_OUT`;
  - (`isolated`, `outflow_far`, `far`) is `R`;
  - (`periodic`, `outflow_far`, `far`) is `Y_PER`;
  - (`half_model`, `outflow_far`, `far`) is `Y_HALF`;
  - (`isolated`, `wall_current`, `far`) is `Z_WALL`;
  - (`isolated`, `outflow_current`, `far`) is `Z_OUT`;
  - (`isolated`, `outflow_far`, `current`) is `X_TIGHT`
- **And** a confirmation run is required only for the other ten

#### Scenario: Confirmation fails or is declined

- **Given** the unmatched production box (`periodic`, `wall_current`, `far`), with `Y_PER`
  "doesn't matter", and in turn a confirmation verdict of matters, a confirmation verdict of
  inconclusive, and a declined confirmation
- **When** `decide` runs
- **Then** each returns `DECIDED`, tagged `fallback_to_confirmed`, with the box `Y_PER`
- **And** when no other matched box qualifies, the box is `R`
- **And** for the decided (`half_model`, `outflow_current`, `current`) with `X_TIGHT`, `Z_WALL`
  and `Z_OUT` all "doesn't matter", the tie at 786,432 cells goes to `Z_WALL` (first in the
  box table); `Y_PER` is not eligible, because `periodic` comes before `half_model`
- **And** for the decided (`periodic`, `wall_current`, `current`), when `CUR_WALL`'s own pooled
  verdict is inconclusive, `decide` falls back instead of confirming `CUR_WALL`

#### Scenario: Matching under the fallback

- **Given** fallback mode and the choices (`isolated`, `outflow_far`, `far`)
- **When** `decide` assembles and matches the production box
- **Then** the box has R′ codes and matches `fallback_box(R)`, so no confirmation run is needed
- **And** the same choices outside fallback mode match `R` and do not match `fallback_box(R)`

#### Scenario: Confirmation decks

- **Given** the decided choices of an unmatched production box, after the user's go-ahead
- **When** `decks --confirm y,z,x` runs
- **Then** it writes one `CONFIRM_<k>` deck per kinematics for that box. Each deck is rendered as
  every pilot deck is, and the manifest lists it with kind `confirm` and those choices
- **And** later `decks` and `decks --check` runs keep the confirmation
- **And** it refuses an invalid choice, a matched production box, a fallback pilot, and a second,
  different confirmation
- **And** `report` refuses a confirmation recorded for only one kinematics, and a confirmation
  of choices other than the decided ones

### Requirement: Pilot controls and fallback

**C1 (gating).** `CUR_WALL × s55` SHALL reproduce the committed `examples/prelim_sweep`
s55_f115_p30 rows.
- The call SHALL be `settling.compare_force_csv` with `dt = 5e-4`, `declared_steps = 3478`,
  `run_stop_time = 4/1.15` and `reference_stop_time = 2/1.15`.
- The tolerance SHALL be `max(1e-9 · max |column|, 1.5 units in the 6th significant figure)`.
- A probe's C1 SHALL use `declared_steps = 400`.

**C2 (non-gating).** `CUR_OUT × val` SHALL be compared with the T2a CSV.
- The call SHALL use `declared_steps = 2000`, `run_stop_time = 4.0` and
  `reference_stop_time = 1.0`, with the same tolerance.
- The reference SHALL be the file named by `run_metadata_t2a.json` `outputs.committed_forces`,
  de-duplicated before the call. Its sha256 SHALL be pinned in `pilot_manifest.json`.
- A failure SHALL withhold the T2a/T4/T3c statement and SHALL NOT block the decision.

**C3.** For each kinematics, the C3 run against the `CUR_WALL` run SHALL give `D_noise` and
`S_noise` (the latter for `val` only).

**C4 (hardware).** A 400-step probe of `CUR_WALL × s55` SHALL be run on a cluster A40 and
compared with the gh-04 probe of the same deck.
- C4 SHALL pass when, for every coefficient, D (A40 against gh-04, over the probe rows with
  phase ≥ `PHASE_START`, normalised by the gh-04 peak within the probe) is at most
  `0.01 · τ_c`. It is judged right after the probes, before R3 is launched. `D_noise` does not
  exist yet at that point; it is reported against C4 afterwards.
- The bit-level comparison SHALL also be reported: `compare_force_csv` with the A40 CSV as the
  run and the gh-04 CSV de-duplicated as the reference, `dt = 5e-4`,
  `run_stop_time = reference_stop_time = 4/1.15`, `declared_steps = 400` and the C1 tolerance.
  It is reported only.
- If C4 fails, R3 SHALL NOT be used: every K takes reason `c4_failed`.
- An R3 failure is handled through `r3_inadmissible`, not through the fallback R′.

**Fallback.** `boundary_pilot.fallback_box(box)` SHALL return R′:
- every non-periodic x or y face whose coordinate differs from the current box's becomes a slip
  wall (4);
- every other face is unchanged.

#### Scenario: C1 over the corpus prefix

- **Given** a 4-beat run CSV and a 2-beat reference that agree over steps 0–3477
- **When** C1 runs
- **Then** it passes
- **And** a change of 3 units in the 6th significant figure in the value with the largest |Fz|
  makes it fail, while a change of 1.4 units passes
- **And** the probe variant compares 400 steps

#### Scenario: C1 failure stops the pilot

- **Given** a failing C1
- **When** `decide` runs
- **Then** the outcome is `CONTROL_FAILED`

#### Scenario: C4 gates the use of R3

- **Given** an A40 probe whose CF_z D against the gh-04 probe is 0.0003 (limit 0.01·0.02 =
  0.0002)
- **When** C4 and then ε\* are computed
- **Then** C4 fails, every K equals `EPS_INFLATION` with the reason `c4_failed`, and `decide`
  still returns `DECIDED`
- **And** a pair whose force values differ by 3 units in the 6th significant figure fails the
  reported bit-level check but passes C4 (D well under 0.0002), so K is measured

#### Scenario: C2 reference is pinned and de-duplicated

- **Given** `run_metadata_t2a.json` and the manifest
- **When** the C2 reference is resolved
- **Then** its path equals `outputs.committed_forces`, its sha256 equals the manifest's pin, and
  its three t = 0 rows are reduced to one before the call

#### Scenario: C2 failure withholds the validation statement only

- **Given** a passing C1 and a failing C2
- **When** the report is written
- **Then** the decision is made, and the CUR_OUT statement is marked withheld

#### Scenario: Fallback box

- **Given** each of the ten boxes
- **When** `fallback_box` runs
- **Then**:
  - `R`, `R2` and `R3` get code 4 on all x and y faces, with z unchanged;
  - `Y_HALF` keeps symmetry (3) at y = 0, and its y-hi and x faces become 4;
  - `X_TIGHT` keeps outflow at x = 0 and 8, and its y faces become 4;
  - `Y_PER` keeps periodic y;
  - `Z_WALL` keeps its z slip walls and `Z_OUT` its z outflow, and both get code 4 on their x
    and y faces;
  - `CUR_WALL` and `CUR_OUT` are unchanged

### Requirement: Pilot launch, records, pins and provenance

`scripts/boundary_pilot.py launch` SHALL refuse in any of these cases:
- `git fetch origin main` fails;
- the tree is dirty;
- HEAD is not an ancestor of `origin/main`;
- the records directory is inside the repository.

Otherwise it SHALL write `launch.json` with `start_commit` and the porcelain status. The first
record's `start_commit` SHALL be an ancestor of (or equal to) every record's `start_commit`.

Every run SHALL have a JSON record. The record SHALL contain:
- the schema version, run id, box, kinematics, kind (`probe`, `full`, `control`, `c4_probe` or
  `confirm`) and command-line overrides;
- the deck sha256, the image digest, the image's IAMReX label and the exact command;
- the GPU model, host label, wall time, steps and seconds per step;
- `dt_min` and `|u|max` from `run.log`;
- the sha256 of the force CSV and of `run.log`;
- git provenance;
- `gated_sha256`, covering `PREREGISTRATION.md` and `boundary_pilot.py`;
- `dependency_sha256`, a sha256 of `ast.dump` for each function in `PINNED_FUNCTIONS`, plus the
  values in `PINNED_CONSTANTS`, and `ast.dump` of each class in `PINNED_CLASSES`. These are
  explicit tuples in `boundary_pilot.py`. `ast.dump` is called with its default
  `include_attributes=False`. Constants are keyed by their defining module and serialised as
  canonical JSON, with an ndarray written via `tolist()`. A test walks each pinned function's
  AST, resolving names through the function's globals, and fails if it calls a `mosquito_cfd`
  function, uses a `mosquito_cfd` class, or reads a module constant that is not pinned. The
  source text is read through an injectable provider, so tests never edit repository files;
- `python_minor` (for example `3.11`), because `ast.dump` output differs between Python minor
  versions.

The report SHALL refuse a record in any of these cases:
- its hashes differ from another record's;
- in the `report` CLI only (not in CI tests): its hashes differ from the current code, unless
  `deviations.json` lists the item with old and new sha256 matching, a reason and a PR. CI tests
  compare records with each other and with `deviations.json`, never with code recomputed on a
  newer main;
- its `python_minor` differs from the running interpreter's;
- its `gpu_model` does not match the expected hardware: A40 for records of kind `c4_probe`;
  otherwise the deck's manifest `host_class` (A40 for the `R3` decks, A5000 for every other deck);
- its provenance is dirty;
- its deck sha256 matches no committed pilot deck, and no fallback deck listed in the manifest;
- its IAMReX label differs from `docker/build-args.env`.

#### Scenario: Launch refusals

- **Given** an injected git runner that reports, in turn: a failed fetch; a dirty tree; a HEAD
  that is not an ancestor of `origin/main`; and a records directory inside the repository
- **When** `launch` runs
- **Then** each case is refused, naming the reason
- **And** a clean ancestor HEAD writes `launch.json` with `start_commit` and the porcelain status
- **And** the report refuses a record whose `start_commit` does not descend from the first
  record's

#### Scenario: Record field completeness

- **Given** a record built from fixtures
- **When** it is validated
- **Then** every listed field is present and typed, and `dt_min` and `|u|max` match a `run.log`
  fixture

#### Scenario: Refusals

- **Given** in turn:
  - a changed `PREREGISTRATION.md` hash;
  - a changed `_dist` source with no deviation entry;
  - the same with a correct deviation entry;
  - a deviation entry with a wrong old sha256 or a missing reason;
  - an unrelated edit elsewhere in `settling.py`, and a comment-only edit inside `_dist`;
  - mixed hashes across records;
  - dirty provenance;
  - a foreign deck;
  - a wrong IAMReX label;
  - a record whose `python_minor` differs from the interpreter's
- **When** the report runs (git calls injected)
- **Then** each is refused, naming the reason, except three, which are accepted: the correct
  deviation entry, the unrelated `settling.py` edit, and the comment-only edit

#### Scenario: Pin closure

- **Given** `PINNED_FUNCTIONS` and `PINNED_CONSTANTS`
- **When** each pinned function's AST is walked
- **Then** every `mosquito_cfd` function it calls and every module constant it reads is pinned
- **And** removing `force_on_wing` from the tuple makes the test fail

#### Scenario: A cluster-run record

- **Given** a cluster run's `run_metadata.json`, its CSV and `run.log` copied from the run
  directory, and the `launch.json` of the clean launch checkout
- **When** `record` runs with `--gpu-model "NVIDIA A40"` and the image digest from the job spec
- **Then** the record holds:
  - from `launch.json` and the checkout: `start_commit`, git provenance, pins and
    `python_minor`;
  - from the run: the workflow uid, pod, node and retry count, and the solver overrides in
    `command`;
  - the IAMReX label from `docker/build-args.env`
- **And** it is accepted when its deck sha256 equals the committed `R3` deck's
- **And** it is refused when it was built from a dirty checkout, or when its `gpu_model` is an
  A5000
- **And** a `c4_probe` record of the `CUR_WALL × s55` deck on an A40 is accepted, while a
  `probe` record of that deck on an A40 is refused

#### Scenario: A probe record

- **Given** a probe record with override `max_step=400` and the full deck's sha256
- **When** the report runs
- **Then** it is accepted and excluded from the coefficient table

### Requirement: Pilot report and data products are reproducible from the repository

`examples/boundary_pilot/pilot_coefficients.parquet` SHALL hold, for every full, control and
confirmation run, these columns: `run`, `time`, `phase`, `wingbeat` and the six coefficients.

`pilot_report.json` SHALL regenerate from the table and the records, equal as parsed JSON within
1e-12 relative or 1e-15 absolute. It SHALL contain:
- every D, `d1`, `d2`, ρ, K with its reason, ε\*, S, verdict and adequacy value, and the C4
  result;
- the per-beat values, beat 2 on its own, the worst (k, b, c) per box and the absolute RMS;
- `Y_HALF − R`;
- the controls, the flags, the outcome and the choices.

With raw CSVs present, the writer SHALL check each CSV's sha256 against its record, and the table
against the CSV-derived coefficients. A figure SHALL be written with the `<stem>_metrics.json` and
`<stem>_run_metadata.json` sidecars.

A slice figure, `boundary_pilot_slices.png`, SHALL show the streamwise vorticity ω_x on the y–z
plane at the hinge (x = 4), at the end of the last beat (φ = 0), for every full and confirmation
run in the report, both kinematics. Every panel SHALL use the same y–z window (R's extent), draw
its own box's faces, and tile a y-periodic box over the window. It SHALL be written with both
sidecars, which name each run's plotfile, step and time and the sha256 of its `Header`. The slice
figure is report-only: it SHALL NOT change `pilot_report.json` or enter any verdict.

#### Scenario: Report regenerates

- **Given** the fixture table and records in `tests/fixtures/boundary_pilot/`
- **When** the report is regenerated
- **Then** it equals the fixture report within the tolerance, has every listed key, and the table
  has exactly the listed columns

#### Scenario: Table and raw CSVs disagree

- **Given** a raw CSV whose sha256 matches its record but whose coefficients differ from the table
  in one row
- **When** the writer checks raw data
- **Then** it fails, naming the run and row

#### Scenario: Figure sidecars

- **Given** a synthetic report
- **When** the figure is written
- **Then** both sidecars exist, and the figure has one line per box per kinematics

#### Scenario: Per-box slice figure

- **Given** a synthetic report and a synthetic hinge slice for every full and confirmation run in it
- **When** the slice figure is written
- **Then** both sidecars exist, the figure has one panel per run, and the metrics name each run's
  step, time and `Header` sha256
- **And** the report is unchanged
- **And** a y-periodic slice's ω_x uses a periodic y derivative
- **And** a run with no plotfile, a run found under two plot directories, and a last plotfile that
  is not at the end of the last beat are each refused, naming the run

### Requirement: One canonical description of the flapping-wing boundaries

`docs/coordinate-convention.md` SHALL have a section headed `## Boundary model`, which replaces the
section `## Simulation deck mapping`. Its text, up to the next `## ` heading, SHALL state:
- for each flapping-wing deck family (the validation demo and its convergence decks, both corpora,
  and the settling check): the domain, `geometry.is_periodic` and `ns.lo_bc`/`ns.hi_bc`;
- that y is periodic with period 4, with the tip about one chord from the next copy's root;
- that the corpora use z slip walls (`2 0 4`) and the demo uses z outflow (`2 0 2`);
- either "undecided, #247/#248", or, once decided, a link to `examples/boundary_pilot/DECISION.md`.

These documents SHALL link to `docs/coordinate-convention.md#boundary-model` with a relative
markdown link. Apart from the roadmap's historical T2a row, they SHALL NOT restate the x/y/z
boundary-condition values:
- `examples/flapping_wing/RESULTS.md`: the `### Boundary Conditions` heading stays, and its table
  is replaced by one sentence and the link;
- `examples/prelim_sweep/README.md` and `examples/prelim_sweep_fine/README.md`: one line next to
  their existing links to the convention page;
- `docs/aerodynamics_validation/roadmap.md`: the link is added in the T2a row;
- `openspec/project.md`: a new `## Flapping-wing boundary model` section of one line, which is
  the line PR 2 updates with the decision.

`flapping-wing-grid-convergence` keeps its BC values, because they define deck identity rather than
describe the boundaries.

#### Scenario: Canonical section and links

- **Given** the convention page and the linking documents
- **When** they are read
- **Then** the `## Boundary model` section contains `2 0 4`, `2 0 2` and `0 1 0`, and the slug
  `boundary-model` matches a real heading on the page
- **And** each linking document has a relative link that resolves to that page and slug
- **And** `RESULTS.md` has no BC table

### Requirement: The boundary decision is recorded

After the pilot, `examples/boundary_pilot/DECISION.md` SHALL state:
- the outcome and the choices;
- the bound measured for every factor;
- the adequacy result, and for each factor whether it used a measured K or a fallback (with the
  reason). Defaults caused by moments and defaults caused by forces are reported separately;
- `Y_HALF − R`;
- CUR_WALL's verdict, for both corpora;
- CUR_OUT's verdict, for T2a, T4 and T3c, or that it is withheld;
- the coarse-grid caveat;
- the effect on #192, #204, #220, #142, #40/#219 and #211.

The `## Boundary model` section and the `openspec/project.md` link line SHALL name the decided
production box.

#### Scenario: The decision is recorded consistently

- **Given** `pilot_report.json` with outcome `DECIDED` (added in PR 2)
- **When** `DECISION.md`, the convention-page section and `openspec/project.md` are read
- **Then** each names the same three choices, and a test fails if one disagrees with the report
- **And** DECISION.md lists, per axis, whether the choice was defaulted, and whether by force or
  by moment coefficients, matching the report

