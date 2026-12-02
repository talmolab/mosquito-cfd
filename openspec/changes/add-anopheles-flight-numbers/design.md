# Design: add-anopheles-flight-numbers (#217)

## D0. Sources and what each one prints

Every page below was checked against a rendered page in two reviews. Local copies and their sha256
hashes are listed in the vault notes `_sources/muijres2017-blood-fed-takeoff.md`,
`_sources/ussa1976-standard-atmosphere.md` and `_sources/vanveen2022-rotational-accelerations.md`.
The page records the hashes; no test reads a PDF.

**van Veen et al. 2022**, *J. Fluid Mech.* 936:A3, CC BY. PDF page n is printed page A3-n.

- "600 Hz during hovering flight", citing Muijres 2017a (A3-9).
- "Reynolds numbers of the order of 100" (A3-9).
- "a mid-span Reynolds-number range of 36–252", with no formula (A3-18).
- Each simulation places "a single rigid wing with a span of approximately R = 3 mm" (A3-13). The
  elliptical sets vary R from 2 to 4 mm (A3-14).
- The mosquito planform is "based on the wing morphology of" the mosquito (A3-14). The stored
  span of the model wing is 3.031 mm.
- W = 10 μN is the "approximate weight" of the two model species (A3-21).
- S_yy is eq 1.2 (A3-6).
- The mosquito's profile c(y), y is in the committed fixture `wing_geometry_DB.mat`, row `mosquito`.

**Muijres et al. 2017**, *J. Exp. Biol.* 220:3751–3762. Print page = PDF page + 3750.

- Females aged 5–10 days (p. 3752).
- Arena air 28.5 ± 1.08 °C (p. 3753).
- Body mass is **estimated** from body dimensions, using a fit calibrated on 44 weighed females
  (p. 3753).
- Amplitudes are peak-to-peak: A_stroke = φmax − φmin and A_rotation = ηmax − ηmin (p. 3755).
- A_deviation is defined differently: the deviation at the start of the downstroke minus that at
  the start of the upstroke (p. 3755).
- The stroke plane is 47.5° from the body axis, "nearly horizontal" in steady flight (p. 3755).
- The Euler-angle zero references are deferred to Muijres et al. 2014 (p. 3755).
- "Steady" means body acceleration < 0.25 g (p. 3756).
- Eqn 7 is on p. 3756. τ = f·t and the series orders (4th for stroke, 6th for deviation and
  rotation) are on p. 3757.
- "Astroke=42 deg" and "f=579 Hz" for steadily flying unfed mosquitoes, citing Table S3 (p. 3758).
- m_unfed = 1.23 ± 0.08 mg (n = 31 animals) (p. 3758).
- f_steady = 577 ± 41 Hz (n = 264 wingbeats); U_steady = 0.23 m s⁻¹, printed "±10", an evident
  typo that is not reproduced (p. 3759).
- "hovering kinematics" (p. 3761).
- Supplement Table S3, p. 4 (aerial phase, n = 29 per group):
  - unfed: 579 ± 38 Hz, A_stroke 42 ± 5°, A_pitch 121 ± 10°;
  - blood-fed: 54 ± 6° and 134 ± 12°.
- A_pitch is identified with A_rotation by inference: Table S3's rows map onto Fig. 4I–L.
- Fig. 4A–C (p. 3756): the evaluated S2 series in the "blocks" order matches the blue unfed traces
  in shape, phase and range. Fig. 4C plots S2's rotation − 90°.
- The text prints no wing size, Re or reduced frequency.

**Dryad doi:10.5061/dryad.1b312** (CC0, version 20170817).

- S1 `AerialKinematics.wing_length` is in mm, inferred from magnitudes. It has 76 sequences, of
  which 38 are unfed. The file does not identify animals, so n counts sequences, not animals.
- S2 holds the coefficients of the mean steady unfed wingbeat and `frequency_steadyUnfed`.

**U.S. Standard Atmosphere 1976.** Document page = PDF − 16 for pp. 2–19, and PDF − 15 from at
least p. 51 (p. 100 = PDF 115).

- Eq (51), β, S = 110.4 K and eq (52), ν = μ/ρ (p. 19).
- Eq (42), ρ = P·M₀/(R*·T_M), with T_M = T below 80 km (p. 15).
- R* and P₀ (p. 3).
- M₀ (p. 9).
- Table 2 misprints S as 110 K and R* as × 10⁻³ (p. 2).
- Check values at sea level: μ = 1.7894e-5 and ν = 1.4607e-5 (Table III, p. 100); ρ = 1.2250
  (Table I).

## D1. Definitions and planform bases

Symbols:
- f is the frequency;
- Φ is the total (peak-to-peak) stroke, passed in degrees; ours is Φ = 2φ₀;
- R is the hinge-to-tip length;
- S is the one-wing area; c̄ = S/R on the mosquito, and S/SPAN (= π/4·CHORD) on the simulation
  outline;
- S_yy = ∫c y² dy;
- r₂ = √(S_yy/S);
- c_max is the maximum chord;
- ν is the kinematic viscosity.

**Definition L is this project's own definition.** Neither source defines it.
- Ū = 2Φ f r₂ is the mean |stroke speed| at r₂ for any stroke that is monotone within each half.
  For a sinusoid, peak/mean = π/2.
- Re_L = Ū c̄/ν.
- k = π c̄/(2Φ r₂), which is π/2 divided by the number of chords travelled at r₂ per half-stroke.
  It is independent of f, ν and size because Ū ∝ f.

**Definition P** is `compute_reynolds(Φ/2, f, ν, r_mid=R/2) × c_max`, the same on both sides.
- `compute_reynolds` takes no chord and expects the half-amplitude.
- It is dimensionally consistent: SI on the mosquito, CHORD units on the simulation.
- `R_MID` is not read. The simulation side uses R_TIP/2. "Definition P reproduces the corpus"
  fails if R_TIP/2 differs from the manifest's `r_mid`, and the AST test fails if `R_MID` is read.
- The mosquito's sampled chord equals c_max, to its 1/102 quantization, over about 0.47–0.63 R,
  which includes R/2. So (R/2, c_max) is a fair analogue.

**Bases** (user decisions, 2026-11-30):
- **Mosquito:** trapezoid integrals over all stored samples of the fixture profile. The stored y
  starts 22 µm inboard of the hinge. Integrating from 0 instead moves k by −8 × 10⁻⁴, so the domain
  is pinned. The stored `Syy` agrees to 0.03%. The stored `chord_mean` (the sample mean, not S/R)
  is shown only in a note.
- **Simulation:** the nominal outline (CHORD, SPAN, R_TIP) for c̄ and r₂. This is the geometry
  CHORD, SPAN and every quoted Re_P describe. F_ref's marker-based `R_GYRATION` is larger than this
  r₂; the ratio is rendered in `notes`. The cause is the markers' inset plus the convention of
  pinning the outermost marker at R_TIP. That offset is a follow-up question (task 6.1), not
  changed here.
- **Wing length:** Dryad S1's measured unfed wing length is its own row. Its agreement with the
  model R is rendered in `notes`. Re_L and k stay on van Veen's profile, and k is scale-free.

**Frequency/stroke pair** (user decision, 2026-11-30): Table S3's 579 Hz and 42°, both n = 29 from
the same table. The paper's text (p. 3758) quotes this pair for steady unfed flight. The registry
also carries two context rows:
- 577 ± 41 Hz (264 steady wingbeats);
- van Veen's rounded 600 Hz.

The S2 mean-wingbeat stroke, 40.0°, appears in the `reversal` block, not as an alternative input.

## D2. Registry

- `SOURCED` is a `dict[str, SourcedValue]`. Each entry is
  `SourcedValue(name, value, unit, sd, n, source, locator, tag, note)`, with `sd` and `n` optional.
- Construction validates `source`, `tag`, `value` and `note`. The error message names the field.
- Air: the USSA constants (β, S, P₀, M₀, R*) are module constants of `flight_scale`, not registry
  rows. The registry holds:
  - `arena_temperature`, 28.5 °C, tagged `assumption` (flight air = arena air);
  - a valueless `air_composition` row (dry air, 1 atm), tagged `assumption`.

  ν is never a registry value.
- Planform rows (`wing_length_R`, `wing_area_S`, `S_yy`, `r2`, `c_max`, `mean_chord`) are tagged
  `CFD model`, and a test ties each to `van_veen_mosquito_wing()`.
- Body mass is tagged `estimated`.

## D3. Air viscosity

ν(T) = μ/ρ is computed at the registry's arena temperature, with 20 °C and 30 °C also shown. Each
function rejects NaN, ±inf and T ≤ −273.15 °C.

## D4. Angle conventions

- Φ = 2φ₀ is compared with A_stroke.
- 2α₀ is compared with A_pitch, peak-to-peak only.
- Deviation is compared in D6.

## D5. Dryad data

- **S2** is committed as `tests/fixtures/muijres_2017/databaseS2_FourierSeries.mat`, with a README
  covering:
  - the source and CC0 licence;
  - the sha256;
  - Eqn 7;
  - the coefficient order and the Fig. 4 overlay verdict, including the − 90° offset.
- **The coefficient order is pinned by timing.**
  - Peak-to-peak can't discriminate: both readings fall inside Table S3's ±1 s.d.
  - Timing does: the rotation maximum falls 0.25 ± 0.05 beat after the stroke maximum, and the
    rotation minimum 0.25 ± 0.05 beat after the stroke minimum. This uses ≥ 10⁴ samples per beat.
  - The "blocks" order gives 0.254 and 0.249. The interleaved order fails.
- **S1** is not committed (38 MB). Task 0.2 transcribes into the registry:
  - the file's sha256;
  - the field `AerialKinematics.wing_length` and the filter `bloodfed == 0`;
  - n (sequences), the mean and the s.d.

## D6. Stroke reversal

Re and k don't see the reversal. For the S2 mean wingbeat and for our validation waveform, the
`reversal` block shows:
- stroke, rotation and deviation peak-to-peak;
- rotation at both reversals;
- the rotation midpoint.

Statements that don't depend on η's zero reference:
- the rotation extremes fall at mid-stroke in both;
- ours passes its midpoint exactly at reversal, while the measured rotation sits on opposite sides
  of its midpoint by unequal amounts;
- measured deviation is non-zero, and ours is zero.

The deviation peak-to-peak is not Muijres's A_deviation.

The conditional statement begins "Conditional on η = 90° being perpendicular to the stroke plane".
It says the measured wing is then within the rendered offsets of perpendicular at reversal, while
ours passes through horizontal (#142).

## D7. Generated blocks and testability

- **Call-time reads.** `flight_scale` imports `constants` and `sweep` as modules and reads
  attributes at call time.
- **Explicit arguments.** `compute_reynolds` gets `r_mid` explicitly, and `build_kinematic_grid`
  gets the level tuples explicitly.
- **Registry access.** `registry=None` resolves to `flight_scale.SOURCED` at call time.
- **No hidden binding or state.** No function uses a module constant as a default argument, nothing
  derived is computed at import, and nothing is cached. scipy is imported lazily.
- **Blocks:**
  - page: `inputs`, `comparison`, `matched`, `reversal`, `notes`;
  - future-work §1: `headline`, with mosquito, corpus and validation columns.
- **Checking and rewriting.** `check(paths)` raises one `AssertionError` that names every mismatched
  block. `rewrite(paths)` writes UTF-8 with LF.
- **Drift tests.** Each perturbation is ×1.1, which is large enough to change every rendered digit
  it reaches. The named blocks must equal the drift's declared set exactly.
- **Inputs are numeric only.** `MODULE_INPUTS` holds numeric constants. Non-numeric module
  constants (registry, hashes, paths, allowlists, block names) sit in an explicit AST exemption set.
  Method parameters (S2 sample count, the 20/30 °C temperatures) are call-site literals. Tuples are
  perturbed element by element.
- **Number guards.** Prose and link guards use `_spec_claims.number_tokens` and
  `format_like(abs(v), t)`, applied only to tokens with a decimal point or exponent, and only to
  *derived* values (the outputs of `comparison`, `matched_point`, the S2 side of
  `reversal_summary`, and the `notes` ratios). Prose may cite sourced inputs, constants and their
  exact multiples (e.g. "η = 90°", "φ₀ = 70°", "of the order of 100").
- **Pitch is rendered.** The `comparison` block shows peak-to-peak stroke and pitch for the
  mosquito, corpus and validation run, so the pitch-level drifts reach a block.
- **Corpus viscosity.** The corpus uses ν\* = VALIDATED_NU_STAR, the manifest's top-level `nu_star`
  (with `reynolds_policy: "nu_star_fixed"`).
- **No-scipy import check.** A subprocess test checks that importing `flight_scale` does not import
  scipy. It runs in CI.

## D8. Where the material lives

- The page is the single home.
- §1 carries the generated four-row headline block and a link.
- Other docs carry pointers, not numbers.
- The proposal carries no derived numbers; known answers live in the spec and tests.

## D9. Matched configuration

The matched configuration solves our outline for the mosquito's k and Re_L at
f* = VALIDATED_F_STAR. Its caveat
is generated from comparisons:
- the matched Re_P against the validated Re_P and the corpus range;
- the matched ν* against VALIDATED_NU_STAR.

The caveat also says that grid resolution there is unchecked. The point is a reference for #204,
not a recommendation.

## D10. Considered and rejected

- **Pinning to 600 Hz.** It is a rounded citation.
- **Calling Definition L "the literature's".** It is unsourced.
- **A marker basis for the simulation.** The markers are inset in the outline, so a marker-based
  mean chord depends on how the extent is measured. It would also split our two definitions across
  two geometries.
- **The stored `chord_mean` as c̄.** It is not S/R.
- **Committing S1.**
- **Mixing 577 Hz with Table S3's 42°.** Different sample sets.

## D11. Implementation deviations (recorded at reconciliation, 2026-11-30)

### Why 4 planform registry rows instead of 6?

D2 listed six planform rows: `wing_length_R`, `wing_area_S`, `S_yy`, `r2`, `c_max` and
`mean_chord`. The registry holds the four independent ones. `r2 = sqrt(S_yy/S)` and `cbar = S/R`
are derived from them. As registry rows they would be duplicate inputs: their drift tests would
move only `inputs`, and the table could disagree with the computation. Both are rendered in the
`comparison` block instead.

### Why the comparison reads the planform from the registry, not the fixture?

`comparison()` builds the mosquito planform with `mosquito_planform(registry)` from the registry
rows, so the registry is the single input that drift tests perturb. A test ties each planform row
to `van_veen_mosquito_wing()` to rel 1e-12, so the registry cannot drift from the fixture
unnoticed.

### Why a `notes()` function?

The `notes` block's ratios (marker `R_GYRATION` over the outline r₂, Dryad S1 length over the
model R, profile over stored S_yy) are computed in `flight_scale.notes(registry)`. That keeps all
numbers in the module and makes them reachable by the drift tests. The spec names the block, not
the function.

### Why two test files?

Function tests are in `tests/test_flight_scale.py`. Block equality, drift coverage, the AST and
import guards, and the docs tests are in `tests/test_flight_scale_blocks.py`, next to
`tests/_flight_scale_blocks.py`. The proposal's Impact named one test file.

### Why C4's tests were not run red before the renderer existed

In C4 the tests and the renderer were written before the first run, so no red run was recorded
for that group. Task 4.5's mutation check supplies the evidence that the guards can fail. Eight
mutations were applied, one per guard, and every one turned its named test red:
- a block digit edited;
- a `DRIFTS` entry deleted;
- a stale `MODULE_INPUTS` entry;
- S = 110 K;
- Φ read as a half-amplitude in Definition P;
- Φ read as a half-amplitude in k;
- the S2 order interleaved;
- `R_MID` read instead of R/2.

### Smaller rendering choices

- The `comparison` block also shows viscosity, c̄, r₂, the aspect ratio, and the ratio of the
  mosquito's k to ours.
- Registry standard deviations are shown to three significant figures.
- `matched_point()` also returns `f_star`, and the corpus entry also returns `nu_star`, so the
  renderer reads no constant directly.
- The CHANGELOG gained a Fixed entry for the `generate_planform` docstring.

## D12. Changes from the PR #231 review (2026-12-01)

The review found three blocking problems and several smaller ones. Each fix is its own commit,
test-first, with the red run recorded in the commit message.

### Why the comparison lists every grid level instead of the range

The spec perturbs tuple constants element by element. Rendering only the extremes left the
middle levels unreachable, so the drift tests could not satisfy it. The comparison block now
lists every level and the configuration count; the headline keeps the extremes. `MODULE_DRIFTS`
maps each tuple constant to one block set per element. The `SOURCED_DRIFTS` and `MODULE_DRIFTS`
split keeps the registry keys (`name`) apart from the module keys (`(module, attribute)`); together
they are the spec's `DRIFTS`.

### Why a mid-stroke angle row instead of comparing peak-to-peak pitch

A peak-to-peak value does not say where the range is centred. Ours is centred on horizontal;
where the mosquito's is centred depends on the zero reference of η, which the sources do not
print. So equal peak-to-peak values need not describe the same wing. The like-for-like number
is the chord's angle to the stroke plane at mid-stroke: α₀ for ours, and 90° − |η − 90°| at S2's
stroke-midpoint crossings for the mosquito (conditional on η = 90° being perpendicular to the
stroke plane). Changing our kinematics is #142, out of scope here.

### Why private constants are inputs

`_ABSOLUTE_ZERO_C` moves three blocks but escaped the AST guard, which ignored leading-underscore
names. The guard now counts them, resolves import aliases, chained access and literal `getattr`,
and checks async and class-body defaults. `_ABSOLUTE_ZERO_C` is in `MODULE_INPUTS`; the exact SI
prefix tables `_SI` and `_LENGTH_TO_M` are exempt with their reasons.

### Why the renderer only formats

`derived_values()` had missed numbers the renderer computed (mm values, ratios, offsets,
percentages). Ratios and offsets now come from `comparison()` and `reversal_summary()`; unit and
per-cent forms are listed alongside. A test requires every decimal a block renders to be a
derived value, an input or constant, or a number quoted in registry text.

### Why the matched caveat changed wording

It now says the point matches k and Re_L only and quotes the mosquito's Re_P, and states ν* as
"N× lower" or "N× higher". `matched_point()` returns `nu_factor` and `"lower"`/`"higher"` in place
of `nu_ratio` and `"below"`/`"above"`. `c_max` now also reaches the `matched` block.

### Why the η check flags a kind of claim

The third re-review (of 0fe0c7c and 07e7d33) found that the check listed exact phrases, so a light
rewording of the claim 0fe0c7c removed passed it, and that it never read the prose inside generated
blocks. A sentence now counts as η-dependent when it pairs an orientation word (vertical,
perpendicular, upright, horizontal, normal to, 90° to, right angle) with a reference to the
measured wing (mosquito, measured, S2, η, Muijres, coluzzii, Anopheles, insect, Dryad), outside
direct quotes from a source (straight or curly double quotes). Two exact phrases that make the
claim without an orientation word also count ("mosquito's wing rotates", "closest to our lowest
pitch level"). Paragraph breaks end a sentence; a lone capital letter and full stop followed by an
unformatted lowercase letter (the "A." of *A. coluzzii*) does not, but "panel C." before a capital
does, so a conditional sentence cannot cover the next one. "insect-like" counts as a reference to
the measured wing, since contrasting our wing with it says where the insect's wing is. Generated
block prose is checked with table rows removed; the one η-dependent cell, "Angle to stroke plane at
mid-stroke", is checked separately. The CHANGELOG line, the "Why a mid-stroke angle row" note above
and the page's #142 pointer were reworded so none depends on η.

The check is a word-pair heuristic, not a parser. It misses a claim carried by a pronoun into the
next sentence ("… rotates through vertical. It is upright at reversal.") and unusual words
(edge-on, feathered), and splits at an initial before a capital ("F. T.", "U.S."), so a claim
containing one is checked in two halves. It also flags some η-free statements about the stroke
plane; quote the source for those rather than adding the conditional, which would mislead.

### Deferred: typed result dicts

The review suggested `TypedDict`s for the result dicts. The keys are documented in each
docstring and pinned by tests; converting the nested `comparison()` result is a larger change
with no behaviour effect, so it is left for a follow-up.

### Re-review of the fixes (2026-12-01)

A focused re-review reproduced each fix's red run and mutated each new guard. It found:
- The page's "Re same order, k not" story contradicted the new ratio rows. Both are higher for the
  mosquito, by overlapping factors for the corpus (not for the validation run, where k differs more); the difference is that Re can be matched through ν* while k is
  set by the stroke amplitude and planform.
- η-dependent prose that was not opened by the conditional literal.
- Two guards that could not fail: the down/upstroke order (S2's first crossing happens to be the
  downstroke) and the completeness check's handling of `sweep` reads. Both now have self-tests,
  and the completeness check is a function. `_rotation_at_midstroke` treats an exact-midpoint
  sample as above the midpoint, and computes our waveform by the same rule.
- Smaller gaps: `vars()`, `__dict__` and star imports are flagged as opaque; counts accept numpy
  integers but not bool or `timedelta64`; an SI-unit registry row keeps its ± and n in the table.

The red runs recorded in two earlier commit messages were not exact: in 38072ec the `inputs`
case was not red against the parent code, and in b7515f5 the 14 self-tests were red only because
the helpers they test did not exist. The real code-level red for b7515f5 was the completeness and
drift-coverage tests on the unlisted `_ABSOLUTE_ZERO_C`.
