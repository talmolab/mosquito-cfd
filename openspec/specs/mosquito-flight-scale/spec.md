# mosquito-flight-scale Specification

## Purpose

Keep a sourced table of real *Anopheles coluzzii* flight numbers (Muijres et al. 2017 and its
Dryad data, van Veen et al. 2022, USSA 1976 for air viscosity) and map the simulation's
dimensionless values onto it, applying the same Reynolds-number and reduced-frequency
definitions to both sides. `src/mosquito_cfd/flight_scale.py` computes every value, and
`tests/_flight_scale_blocks.py` generates the numbers on `docs/mosquito-flight-scale.md` and the
headline in `docs/future-work.md` §1 (#217).
## Requirements
### Requirement: Sourced A. coluzzii values carry source, locator and tag, and are never borrowed

The module `mosquito_cfd.flight_scale` SHALL hold every real *Anopheles coluzzii* input in one
registry, `SOURCED`, a `dict[str, SourcedValue]` keyed by name. Each frozen
`SourcedValue(name, value, unit, sd, n, source, locator, tag, note)` SHALL carry:
- a source from the allowlist: van Veen 2022, Muijres 2017, Muijres 2017 supplement, Dryad 1b312;
- a page, table or file-field locator;
- a tag from {hovering, steady free flight, take-off aerial phase, CFD model, estimated,
  assumption}.

`sd` and `n` are optional. An entry SHALL have either a finite value, or `value=None` with a
non-empty note. Construction SHALL fail otherwise.

The registry SHALL contain:
- the primary kinematics from Muijres supplement Table S3, n = 29: f = 579 ± 38 Hz,
  A_stroke = 42 ± 5° and A_pitch = 121 ± 10°, each tagged `take-off aerial phase`;
- body mass m_unfed = 1.23 ± 0.08 mg (n = 31, p. 3758), tagged `estimated`;
- the Dryad S1 measured unfed wing length (mean, s.d., n sequences), tagged
  `take-off aerial phase`;
- context rows: f_steady = 577 ± 41 Hz (n = 264, p. 3759), tagged `steady free flight`, and van
  Veen's 600 Hz (p. A3-9), tagged `hovering`;
- `arena_temperature`, 28.5 °C (p. 3753), tagged `assumption` because flight air is taken to be
  arena air;
- a valueless `air_composition` row (dry air at 1 atm), tagged `assumption`;
- the van Veen planform rows, tagged `CFD model`, each equal to `van_veen_mosquito_wing()` to
  rel 1 × 10⁻¹².

The USSA constants are module constants, not registry rows. `docs/mosquito-flight-scale.md` SHALL
render the registry in its generated `inputs` block.

#### Scenario: The primary kinematics rows carry source, n and tag

- **GIVEN** the registry
- **WHEN** the `inputs` block is rendered
- **THEN**:
  - the frequency row contains "579 ± 38 Hz", "n = 29" and "Table S3";
  - the stroke row contains "42 ± 5°" and "peak-to-peak";
  - the pitch row contains "121 ± 10°" and "peak-to-peak";
  - the context rows contain "577 ± 41 Hz", "n = 264", "p. 3759", "600 Hz" and "p. A3-9";
  - each row's tag is the one listed in the requirement

#### Scenario: A malformed entry is rejected

- **GIVEN** a `SourcedValue` with a source outside the allowlist, a tag outside the set, a NaN
  value, or `value=None` with an empty note
- **WHEN** it is constructed
- **THEN** a `ValueError` is raised whose message contains `source`, `tag`, `value` or `note`
  respectively

#### Scenario: An unknown value renders as unknown

- **GIVEN** a registry containing an entry with `value=None` and a note
- **WHEN** the `inputs` block is rendered from it
- **THEN** that row's value cell is exactly `unknown` and its note cell contains the note

#### Scenario: Estimated, model and assumption values are tagged as such

- **GIVEN** the committed registry
- **WHEN** it is inspected
- **THEN**:
  - body mass (1.23 ± 0.08 mg, p. 3758) is tagged `estimated`;
  - the planform rows are tagged `CFD model` and equal `van_veen_mosquito_wing()`;
  - `arena_temperature` and `air_composition` are tagged `assumption`

### Requirement: Air kinematic viscosity follows the U.S. Standard Atmosphere 1976

The module SHALL compute air properties with `air_dynamic_viscosity_ussa1976`,
`air_density_ussa1976` and `air_kinematic_viscosity_ussa1976`, implementing:
- eq (51), μ = βT^{3/2}/(T + S), with β = 1.458 × 10⁻⁶ and S = 110.4 K;
- eq (42), ρ = P₀M₀/(R*T), with P₀ = 101 325 Pa, M₀ = 28.9644 and R* = 8.31432 × 10³;
- eq (52), ν = μ/ρ.

The constants SHALL be module constants of `flight_scale`, read at call time. Each function SHALL
raise `ValueError` for NaN, ±inf or T ≤ −273.15 °C.

#### Scenario: Sea-level values

- **GIVEN** T = 15 °C
- **WHEN** the three functions are evaluated
- **THEN** μ = 1.7894 × 10⁻⁵, ρ = 1.2250 and ν = 1.4607 × 10⁻⁵ to rel 5 × 10⁻⁵. S = 110 K gives
  μ = 1.7912 × 10⁻⁵, which fails this tolerance.

#### Scenario: Arena temperature

- **GIVEN** T = 28.5 °C
- **WHEN** ν is evaluated
- **THEN** ν = 1.5842 × 10⁻⁵ m²/s to rel 1 × 10⁻⁴

#### Scenario: Non-physical temperature

- **GIVEN** T = −274 °C, NaN or +inf
- **WHEN** any of the three functions is called
- **THEN** a `ValueError` is raised

### Requirement: Definitions L and P are stated, and are applied by the same functions on both sides

The module SHALL implement:
- Definition L:
  - `mean_speed_at_r2(Φ_deg, f, r₂) = 2·radians(Φ)·f·r₂`, where Φ is the total peak-to-peak stroke;
  - `reynolds_mean_chord_r2 = Ū c̄/ν`;
  - `reduced_frequency = π c̄/(2·radians(Φ)·r₂)`.
- Definition P: `reynolds_repo(Φ_deg, f, ν, R, c_max) = sweep.compute_reynolds(Φ/2, f, ν, r_mid=R/2) × c_max`.
  `R_MID` is not read. Definition P uses R_TIP/2 on the simulation side.

Each function SHALL raise `ValueError` for any non-positive, NaN or infinite input.

`docs/mosquito-flight-scale.md` SHALL state both definitions before the `comparison` block. It
SHALL say that Definition L is this project's own definition and is taken from neither source.

#### Scenario: Known answers separate total from half amplitude, degrees from radians, and mean from peak

- **GIVEN** Φ = 180°, f = 1, r₂ = 1 and c̄ = 1
- **WHEN** the functions are evaluated
- **THEN**:
  - `mean_speed_at_r2` = 2π and `reduced_frequency` = 0.5, each to rel 1 × 10⁻¹²;
  - for an analytic φ₀ sin 2πτ sampled at ≥ 10⁵ uniform points, with Φ = 2φ₀, the mean |φ̇|·r₂
    equals `mean_speed_at_r2` to rel 1 × 10⁻⁶;
  - the peak speed is π/2 times the mean

#### Scenario: Definition P reproduces the corpus

- **GIVEN** the 27 corpus configurations, with CHORD and R_TIP as the simulation's c_max and R
- **WHEN** `reynolds_repo` is evaluated
- **THEN** the minimum and maximum equal the `reynolds` minimum and maximum in
  `examples/prelim_sweep/sweep_manifest.json` to rel 1 × 10⁻¹², and the validation point gives
  100.126 to rel 1 × 10⁻⁵

#### Scenario: One call path

- **GIVEN** `reynolds_mean_chord_r2`, `reduced_frequency` and `reynolds_repo` patched on
  `flight_scale` to return 1111.0, 2222.0 and 3333.0 respectively
- **WHEN** the `comparison` block is rendered
- **THEN** in both the mosquito and the simulation cells, the Re_L row shows 1111, the k row shows
  2222 and the Re_P row shows 3333

#### Scenario: Non-physical inputs

- **GIVEN** any input of 0, a negative value, NaN or ±inf, including ν
- **WHEN** any Definition L or P function is called
- **THEN** a `ValueError` is raised

#### Scenario: The page states the definitions first

- **GIVEN** `docs/mosquito-flight-scale.md`
- **WHEN** it is read
- **THEN** both definitions' text appears before the `comparison` begin marker, together with the
  sentence that Definition L is this project's own definition

### Requirement: Planform bases are single and stated

`van_veen_mosquito_wing(path=None)` SHALL read row `mosquito` of the committed
`tests/fixtures/van_veen_2022/wing_geometry_DB.mat` by name, after checking the file against a
sha256 module constant. A test SHALL check that constant against the fixture README's table. The
function SHALL return SI values from the stored profile, integrated by the trapezoid rule over all
stored samples. The stored y starts 22 µm inboard of the hinge. The values are:
- R = the stored span;
- S = ∫c dy and S_yy = ∫c y² dy;
- c̄ = S/R and r₂ = √(S_yy/S);
- c_max.

`sim_planform()` SHALL return the nominal outline, read from constants at call time:
- S = (π/4)·CHORD·SPAN and c̄ = S/SPAN;
- r₂ = √(y_c² + a²/4), with a = SPAN/2 and y_c = R_TIP − a;
- R = R_TIP and c_max = CHORD.

#### Scenario: Mosquito wing values

- **GIVEN** the fixture
- **WHEN** `van_veen_mosquito_wing()` is evaluated
- **THEN**:
  - R = 3.03108 × 10⁻³ m, S = 2.36417 × 10⁻⁶ m² and r₂ = 1.69174 × 10⁻³ m, each to rel 1 × 10⁻⁵;
  - the profile S_yy is within 0.1% of the stored `Syy`;
  - a missing path raises `FileNotFoundError`, and a file with a different sha256 raises
    `ValueError`

#### Scenario: Simulation outline

- **GIVEN** the committed constants
- **WHEN** `sim_planform()` is evaluated
- **THEN** c̄ = π/4 and r₂ = 1.677051, each to rel 1 × 10⁻⁶

### Requirement: The comparison and matched point are computed with caveats derived from the values

The comparison SHALL report the following.

**Mosquito**, using Table S3's f = 579 Hz and Φ = 42° at the arena temperature:
- Re_L, also at 20 °C and 30 °C;
- k;
- Re_P.

**Simulation**: the corpus ranges, every grid level, the configuration count and the
validation point.

**Angles** in the `comparison` block:
- total stroke, peak-to-peak: the mosquito's A_stroke, every level of 2·PRELIM_GRID_STROKE_AMP_DEG and
  the validation value 2·VALIDATED_PHI_AMP_DEG;
- pitch, peak-to-peak: the mosquito's A_pitch (121 ± 10°, Table S3, a registry row), every level
  of 2·PRELIM_GRID_PITCH_AMP_DEG and the validation value 2·VALIDATED_PITCH_AMP_DEG, marked as not
  comparable across columns;
- the angle between the chord and the stroke plane at mid-stroke, the like-for-like pitch
  measure: for S2, 90° − |η − 90°| where the stroke crosses its midpoint, for the downstroke
  (falling stroke angle, p. 3755) and the upstroke; for ours, |α| there (α₀, every level of
  PRELIM_GRID_PITCH_AMP_DEG and VALIDATED_PITCH_AMP_DEG). The `reversal` block SHALL show the same row
  for S2 and our validation waveform.

**Headline block**: four rows (f, total stroke, Re_L and Re_P, k), with mosquito, corpus and
validation columns.

**Matched block**: the φ₀ and ν* at which our outline reproduces the mosquito's k and Re_L at
f* = VALIDATED_F_STAR. Its caveat SHALL be generated by comparing the matched Re_P and ν* with the
validated values and with the corpus range. It says that the point matches the mosquito's k and Re_L
only (its Re_P differs from the mosquito's), states each comparison with its direction (ν* as
"N× lower" or "N× higher" than the validated value), and says that grid resolution there is
unchecked. The comparison block SHALL also give the mosquito-to-simulation ratios of Re_L, Re_P
and k, and the page SHALL say in which direction Re differs.

#### Scenario: Mosquito comparison values

- **GIVEN** the committed registry and fixture
- **WHEN** the comparison is computed
- **THEN** each of these holds to rel 1 × 10⁻⁴:
  - k = 0.98796;
  - Re_L = 70.703 (74.374 at 20 °C, 70.086 at 30 °C);
  - Re_P = 118.59;
  - 21° (the half-amplitude) passed as Φ gives k = 1.976, which fails

#### Scenario: Simulation comparison values

- **GIVEN** the committed constants
- **WHEN** the comparison is computed
- **THEN** each of these holds to rel 1 × 10⁻⁴:
  - corpus k spans 0.38317–0.60213;
  - corpus Re_L spans 23.788–50.575;
  - validation k = 0.30106 and Re_L = 55.972

#### Scenario: The matched point round-trips

- **GIVEN** the matched φ₀ and ν*
- **WHEN** they are substituted back into `reduced_frequency` and `reynolds_mean_chord_r2`
- **THEN**:
  - they reproduce the mosquito's k and Re_L to rel 1 × 10⁻¹²;
  - φ₀ = 21.331° and ν* = 0.027743 to rel 1 × 10⁻⁴;
  - with VALIDATED_NU_STAR patched to 0.02, the comparison says ν* is higher than the validated
    value;
  - each branch of the caveat (lower or higher ν*, Re_P above or below the validated run's,
    inside or outside the corpus range) is rendered by a test

### Requirement: The reversal block quantifies the measured mean wingbeat against ours

`mean_wingbeat_s2(path=None, order="blocks")` SHALL evaluate Muijres's Eqn 7,
k(τ) = a₀ + Σ aₙ cos 2πnτ + bₙ sin 2πnτ, with τ = f·t (pp. 3756–3757). It reads the committed
`tests/fixtures/muijres_2017/databaseS2_FourierSeries.mat`, whose sha256 is checked. The
`"blocks"` order is [a₀, a₁…a_N, b₁…b_N].

The `reversal` block SHALL report, for the S2 mean wingbeat and for our validation waveform:
- stroke, rotation and deviation peak-to-peak;
- rotation at both stroke reversals;
- the rotation midpoint, defined as (max + min)/2.

The Fig. 4C note and the conditional statement SHALL be rendered inside the block. It SHALL NOT label the deviation peak-to-peak as Muijres's A_deviation. It SHALL note that
Muijres's Fig. 4C plots S2's rotation minus 90°. Any prose statement on the page (generated blocks included) or in
future-work §1 that depends on η's zero reference SHALL begin "Conditional on η = 90° being
perpendicular to the stroke plane". A table cell that depends on it SHALL end with "(conditional
on η = 90° being perpendicular to the stroke plane)".

#### Scenario: The S2 coefficient order is pinned

- **GIVEN** the S2 fixture evaluated at ≥ 10⁴ samples per beat
- **WHEN** it is read in the `"blocks"` order
- **THEN**:
  - stroke and rotation peak-to-peak lie within Table S3's unfed mean ± 1 s.d. (42 ± 5° and
    121 ± 10°);
  - the rotation maximum falls 0.25 ± 0.05 beat after the stroke maximum, and the rotation minimum
    0.25 ± 0.05 beat after the stroke minimum;
  - with `order="interleaved"` the timing check fails

#### Scenario: Reversal facts

- **GIVEN** the reversal summary
- **WHEN** it is computed
- **THEN**:
  - for our waveform, rotation at each reversal equals its midpoint to 1 × 10⁻¹², and deviation
    peak-to-peak is 0;
  - for S2, the two reversal rotations lie on opposite sides of the S2 midpoint at unequal
    distances, and deviation peak-to-peak is greater than 0;
  - the page contains the literal "Conditional on η = 90° being perpendicular to the stroke plane"

### Requirement: Generated blocks equal their rendering, and every input reaches them

The following SHALL sit inside generated blocks rendered by `tests/_flight_scale_blocks.py`:
- in `docs/mosquito-flight-scale.md`: `inputs`, `comparison`, `matched`, `reversal` and `notes`.
  `notes` holds the planform cross-checks: the R_GYRATION/r₂ ratio, the Dryad S1 vs model R
  agreement, and the stored-vs-profile S_yy agreement;
- in `docs/future-work.md` §1: `headline`.

`check(paths)` SHALL raise one `AssertionError` whose message names every mismatched block.
`rewrite(paths)` SHALL write UTF-8 with LF line endings.

`render`, `comparison` and `matched_point` SHALL take `registry=None`, resolved to
`flight_scale.SOURCED` at call time. The corpus configurations SHALL be built by passing
`constants.PRELIM_GRID_*`, read at call time, explicitly to `sweep.build_kinematic_grid`.

`MODULE_INPUTS` SHALL list `(module, attribute)` for every numeric UPPER_CASE constant (a number or
a tuple of numbers) that `flight_scale` or `tests/_flight_scale_blocks.py` reads:
- CHORD, SPAN, R_TIP and R_GYRATION;
- VALIDATED_NU_STAR, VALIDATED_F_STAR, VALIDATED_PHI_AMP_DEG and VALIDATED_PITCH_AMP_DEG;
- the three PRELIM_GRID_* tuples;
- the USSA constants, and the Celsius-to-kelvin offset `_ABSOLUTE_ZERO_C`.

A name with leading underscores counts as UPPER_CASE when the rest of it is. Non-numeric module
constants are not inputs: `SOURCED`, `MODULE_INPUTS`, the sha256 and
fixture-path constants, the source and tag allowlists, and block names and markers. The AST test
SHALL hold them in an explicit exemption set. Numerical-method parameters (the S2 sample count, the
20 °C and 30 °C comparison temperatures) SHALL be literals at the call site, not module constants.
A tuple SHALL be perturbed element by element. The corpus SHALL use ν\* = `constants.VALIDATED_NU_STAR`,
the manifest's top-level `nu_star` (with `reynolds_policy: "nu_star_fixed"`).

`DRIFTS` keys SHALL be `("SOURCED", name)` for every registry entry with a value, or
`(module, attribute)` for every `MODULE_INPUTS` entry, and SHALL cover exactly those. Each drift
SHALL:
1. pass unpatched;
2. perturb the source by ×1.1, applied to a module attribute or through `monkeypatch.setitem` with
   `dataclasses.replace`;
3. make `check` raise an `AssertionError` whose named blocks equal the drift's declared set exactly.

An AST test SHALL require that:
- every UPPER_CASE name read off `constants`, `sweep` or `flight_scale` in `flight_scale` or
  `tests/_flight_scale_blocks.py` (through any import alias, a chained attribute such as
  `fs.constants.X`, or `getattr` with a literal name), or defined in either, is listed in
  `MODULE_INPUTS` or in the exemption set, and every listed entry is read. A `getattr` on those
  modules with a non-literal name, `vars()` or `__dict__` on them, or a star import from them
  fails the test;
- no UPPER_CASE name is imported from `constants` or `sweep`;
- no function, async function, lambda or class body (such as a dataclass field) uses a module
  constant as a default value.

A subprocess test SHALL import `mosquito_cfd.flight_scale` and assert that scipy is not in
`sys.modules`.

Outside the generated blocks, the page and future-work §1 SHALL contain no number token `t`
(`_spec_claims.number_tokens`) that has a decimal point or exponent and satisfies
`format_like(abs(v), t) == t` for any derived value `v`, with exponents compared without leading
zeros (`1.6e-05` equals `1.6e-5`). Derived values are the floats returned by `comparison()`,
`matched_point()`, the S2 side of `reversal_summary()` and `notes()`, plus each in the form the
blocks render it (millimetres, per cent). A test SHALL require every decimal a block renders to be
a derived value, a sourced input or module constant (or an exact multiple shown), or a number
quoted verbatim in registry text.
Sourced inputs, module constants and exact multiples of them (our 2φ₀, 2α₀ and rotation midpoint)
are not derived values.

#### Scenario: A changed constant breaks exactly the named blocks

- **GIVEN** `constants.CHORD` multiplied by 1.1
- **WHEN** `check` runs
- **THEN** it raises one `AssertionError` whose named blocks are exactly {`comparison`, `matched`,
  `headline`}

#### Scenario: The pitch levels reach the comparison

- **GIVEN** each element of `constants.PRELIM_GRID_PITCH_AMP_DEG` multiplied by 1.1
- **WHEN** `check` runs
- **THEN** it raises one `AssertionError` whose named blocks are exactly {`comparison`}

#### Scenario: A hand edit is caught and the rewrite restores the file

- **GIVEN** temporary copies of the page and future-work, with one digit changed in each block
- **WHEN** `check(paths)` runs, then `rewrite(paths)` runs twice
- **THEN**:
  - the check names each block;
  - the first rewrite restores byte-identical files containing no carriage return;
  - the second rewrite changes nothing

#### Scenario: Coverage is complete

- **GIVEN** a `DRIFTS` entry deleted, a stale `MODULE_INPUTS` entry, or a newly read constant
  without an entry
- **WHEN** the suite runs
- **THEN** the completeness test or the AST test fails

### Requirement: Other docs point to the page instead of restating it

The following SHALL each link to `docs/mosquito-flight-scale.md`:
- `docs/force_surrogate/roadmap.md`;
- `examples/prelim_sweep/README.md` and `examples/prelim_sweep_fine/README.md`;
- `examples/settling_check/DECISION.md`, where the link replaces "still to be sourced".

In these files, no line that mentions *coluzzii*, *Anopheles*, reduced frequency or Re_L SHALL
contain a number token `t` that has a decimal point or exponent and satisfies
`format_like(abs(v), t) == t` for any derived value `v`, as defined for the prose rule above.

`docs/future-work.md` §1 SHALL:
- contain the `headline` block and the link;
- not contain "to source", "(root)" or "page to confirm";
- describe CHORD as the maximum chord at mid-span.

`tests/test_t4_stale_claims.py` SHALL still pass.

#### Scenario: Links present, numbers absent

- **GIVEN** the four linking docs
- **WHEN** the docs test reads them
- **THEN** each links to the page, and a synthetic line "*A. coluzzii* Re_L = 70.7" added to any of
  them fails the guard

#### Scenario: Future-work §1 is answered

- **GIVEN** `docs/future-work.md`
- **WHEN** §1 is read
- **THEN**:
  - it contains the `headline` block, the link and "mid-span";
  - it contains none of "to source", "(root)" or "page to confirm";
  - `test_t4_stale_claims` passes

