## MODIFIED Requirements

### Requirement: Reynolds policy holds ν\* fixed across the sweep

The module SHALL hold the dimensionless viscosity ν\* (`ns.vel_visc_coef`) **fixed** across every
configuration of one sweep, at the value the caller passes as `generate_sweep(nu_star=...)`, which
defaults to the validated `VALIDATED_NU_STAR = 0.115`. The Reynolds number therefore varies as a
deterministic function of the swept stroke amplitude and frequency. `generate_sweep` SHALL write
that ν\* into every generated deck as `ns.vel_visc_coef` (through `render_inputs(nu_star=...)`),
so the value the manifest records is the value the solver reads. `generate_sweep` SHALL validate
`nu_star` before it prunes, creates or writes anything. At the default, writing ν\* changes no
byte of any deck rendered from a committed base deck, because the base decks hold `0.115` and
`str(float(0.115))` is `"0.115"`. `compute_reynolds` SHALL use
the **midspan arm `r_mid = 1.5`** (the viscous-scaling arm), NOT the force-normalization tip arm
`R_TIP = 3.0`, computing `Re = 2π · f* · radians(φ) · r_mid / ν*`. The per-configuration Reynolds
number SHALL be recorded in the sweep manifest.

#### Scenario: Reynolds reproduces the validated point

- **Given** `stroke_amp_deg = 70.0`, `frequency_fstar = 1.0`, `nu_star = 0.115`
- **When** `compute_reynolds` is called
- **Then** it returns approximately 100 (within 1%), matching the `inputs.3d.validation` header (`V_tip* ≈ 11.5`, `ν* = 11.5 / 100`)

#### Scenario: Reynolds uses the midspan arm, not the tip arm

- **Given** identical kinematics and ν\*
- **When** `compute_reynolds` (which uses `r_mid = 1.5`) is compared against the same formula evaluated with `R_TIP = 3.0`
- **Then** the two differ by the factor `R_TIP / r_mid = 2`, confirming the midspan arm is used

#### Scenario: ν\* identical across all generated files

- **Given** the default 27-config sweep is generated
- **When** each generated input file is parsed
- **Then** every file has `ns.vel_visc_coef = 0.115` (the viscosity is not perturbed per config)
- **And** the manifest records each config's `nu_star = 0.115` and a `reynolds` value equal to `compute_reynolds` for that config's kinematics

#### Scenario: Non-positive viscosity rejected

- **Given** `nu_star <= 0` (a degenerate or non-physical viscosity)
- **When** `compute_reynolds` is called
- **Then** it raises `ValueError` rather than returning `inf`/`NaN` or a sign-flipped Reynolds number (parity with the PR1 `compute_force_coefficients` non-positive-reference guard)

#### Scenario: A non-default ν\* reaches every deck and the manifest

- **Given** a micro sweep generated with `nu_star = 0.05`
- **When** each generated input file is parsed
- **Then** every file has `ns.vel_visc_coef = 0.05`, and the manifest records `nu_star = 0.05` at
  the top level and for each config, with `reynolds` equal to `compute_reynolds` at `0.05`
- **And** `generate_sweep` raises `ValueError` for `nu_star` in {0, −1, inf, nan}; an output
  directory that already held a stale deck and manifest still holds them byte for byte, and an
  output directory that did not exist has not been created

#### Scenario: The committed corpora regenerate byte-identically at the default

- **Given** the committed coarse and fine corpora
- **When** each is regenerated with its committed arguments and the default `nu_star`
- **Then** every deck and every `sweep_manifest.json` is byte-identical to the committed file
- **And** the fine-grid pilot is not in this scenario, because its base deck was edited after its
  decks were generated (`examples/prelim_sweep_fine_pilot/sweep_provenance.json`)

#### Scenario: The default ν\* is byte-neutral on the corpus base decks

- **Given** the three base decks `examples/flapping_wing/inputs.3d.validation`,
  `examples/prelim_sweep/base_inputs.3d.validation` and
  `examples/prelim_sweep_fine_pilot/base_inputs.3d.fine`, named, not globbed (other decks under
  `examples/` hold other ν\* values)
- **When** `render_inputs` is called on it once with `nu_star = VALIDATED_NU_STAR` and once
  without `nu_star`, with the same other arguments
- **Then** the two outputs are byte-identical

### Requirement: Force-only input generation with minimal diff

The module SHALL generate each IAMReX input file from the validated base file
(`examples/flapping_wing/inputs.3d.validation`) by rewriting **only** the swept kinematic keys
(`particle_inputs.kinematics_stroke_amp`, `particle_inputs.kinematics_frequency`,
`particle_inputs.kinematics_pitch_amp`) and the derived run-control keys (`max_step`, `stop_time`,
`amr.plot_int`), matching each key on its **full name** (not a prefix), preserving all comments,
blank lines, ordering, and unrelated keys. `amr.plot_int` SHALL default to **-1** (force-only: no
field plotfiles) but SHALL be overridable via an explicit caller-supplied parameter, for corpora
that intentionally enable field-capture output. `ns.init_iter` SHALL be an additional, optional
targeted key: when the caller does not supply a value, it is left untouched (pass-through from the
base deck, matching every other non-targeted key's behavior) — it is never rewritten by default,
distinct from `amr.plot_int`'s "rewritten to a default" behavior.

`ns.cfl` SHALL be a further additional, optional targeted key with exactly the same pass-through
semantics as `ns.init_iter`: untouched unless the caller supplies a value. It is threaded through the
generator rather than edited in a base deck so that the fine corpus's base deck remains an exact copy
of the frozen coarse base deck except for `amr.n_cell`, preserving the deck-invariance guarantee.

`ns.vel_visc_coef` SHALL be a further optional targeted key of `render_inputs` (parameter
`nu_star`), with the same pass-through semantics as `ns.cfl` when `render_inputs` is called on its
own. `generate_sweep` SHALL always supply it (requirement "Reynolds policy holds ν\* fixed across
the sweep"), so a generated deck's `ns.vel_visc_coef` is the sweep's ν\*. At the default ν\* the
written value equals the base deck's, so the set of keys whose values differ is unchanged.

Neither `amr.plot_int`, `ns.init_iter`, nor `ns.cfl` overrides are bounds-validated by this
requirement (e.g. `0` or a negative value other than `-1` are accepted and written verbatim) —
validating the physical sense of a supplied value is out of scope; a targeted key absent from the
base SHALL raise rather than be silently skipped, generated files SHALL use **LF (`\n`) line
endings** regardless of host platform, and numeric values SHALL be written with a **deterministic,
platform-independent formatter** so the corpus is byte-reproducible.

#### Scenario: Generated file differs from base only in the swept and derived keys

- **Given** a generated input file (no field-capture override, default ν\*) and the base `inputs.3d.validation`
- **When** both are parsed into key→value maps
- **Then** the keys whose values differ are exactly `{particle_inputs.kinematics_stroke_amp, particle_inputs.kinematics_frequency, particle_inputs.kinematics_pitch_amp, max_step, stop_time, amr.plot_int}`
- **And** all other keys (e.g. `geometry_type`, `geometry_file`, `hinge_*`, `ns.vel_visc_coef`, `ns.init_iter`, `ns.cfl`, projection tolerances) are unchanged
- **And** `particle_inputs.kinematics_deviation_amp` (a prefix-sibling of the swept stroke/pitch keys, present in the base) is byte-unchanged — the rewrite matches full keys, not the `kinematics_` prefix

#### Scenario: Plot output disabled by default

- **Given** the default 27-config sweep is generated with no field-capture override
- **When** each generated input file is parsed
- **Then** every file has `amr.plot_int = -1`

#### Scenario: Plot output enabled via an explicit override, independent of `init_iter`

- **Given** the sweep is generated with an explicit `plot_int` override (e.g. `100`) and `init_iter`
  left at its default (omitted)
- **When** each generated input file is parsed
- **Then** every file has `amr.plot_int` equal to the supplied override value, and `ns.init_iter` is
  unchanged from the base — overriding one parameter does not implicitly affect the other

#### Scenario: `init_iter` enabled via an explicit override, independent of `plot_int`

- **Given** the sweep is generated with an explicit `init_iter` override (e.g. `2`) and `plot_int`
  left at its default (omitted)
- **When** each generated input file is parsed
- **Then** every file has `ns.init_iter` equal to the supplied override value, and `amr.plot_int`
  is unchanged from its own default (`-1`) — overriding one parameter does not implicitly affect
  the other

#### Scenario: `cfl` set via an explicit override, independent of the other overrides

- **Given** the sweep is generated with an explicit `cfl` override (e.g. `0.6`) and `plot_int` /
  `init_iter` left at their defaults
- **When** each generated input file is parsed
- **Then** every file has `ns.cfl` equal to the supplied override value, `amr.plot_int` is unchanged
  from its own default (`-1`), and `ns.init_iter` is unchanged from the base

#### Scenario: Omitting the field-capture override preserves today's exact behavior

- **Given** the sweep is generated with `plot_int`/`init_iter`/`cfl` all omitted (or explicitly
  `None`)
- **When** the output is compared against a generation from before this change existed
- **Then** the output is byte-identical — this change is purely additive for every caller that
  doesn't opt in, including the coarse corpus's own generation

#### Scenario: Missing target key is rejected

- **Given** a base inputs text that lacks one of the targeted keys (e.g. `amr.plot_int`, or
  `ns.init_iter`/`ns.cfl` when that override is actually supplied)
- **When** `render_inputs` is called
- **Then** it raises `ValueError` naming the missing key rather than producing a file without the
  requested value

#### Scenario: LF newlines and deterministic numeric formatting

- **Given** a sweep is generated to disk (and, separately, `render_inputs` is called on a base text)
- **When** a written input file is read back as raw bytes and a representative config's rendered text is inspected
- **Then** the file on disk contains no `\r` byte (LF-only, regardless of host platform — the write uses `newline=""`), and the config renders the exact, platform-independent value strings (e.g. `particle_inputs.kinematics_frequency = 0.85`, `max_step = 4706` as a bare integer) so two regenerations on different platforms are byte-identical

#### Scenario: `render_inputs` passes ν\* through unless it is supplied

- **Given** the base deck and `render_inputs` called once without `nu_star` and once with
  `nu_star = 0.02774`
- **When** both outputs are compared with the base deck
- **Then** the first leaves the `ns.vel_visc_coef` line byte-unchanged and the second rewrites only
  its value token to `0.02774`, keeping the line's alignment and any inline comment
- **And** a base deck without `ns.vel_visc_coef` raises `ValueError` naming the key only when
  `nu_star` is supplied

### Requirement: Grid descriptions do not claim a mosquito anchor

Text that describes the preliminary grid SHALL NOT claim that its levels are anchored on, or
surround, measured mosquito kinematics, and SHALL NOT attach a species to them.

The facts behind this requirement SHALL be stated once, in the "Sweep design" section of
`docs/force_surrogate/roadmap.md`. That section SHALL state:

- that the levels are the project's own choices and are not anchored on measured mosquito
  kinematics;
- that the stroke and pitch levels are half-amplitudes (φ₀, α₀), and that the peak-to-peak values
  are twice the levels;
- as a cited measurement, not as a basis of the grid: Bomphrey et al. 2017 (*Nature* 544:92–95,
  doi:10.1038/nature21727), male *Culex quinquefasciatus*, 717 ± 59 Hz, stroke 39° ± 4°
  peak-to-peak. The paper's text says "amplitude"; its Fig. 1d prints 44° on the mosquito's
  stroke sector, and its Fig. 1c, the stroke cycle of one individual, spans a similar range;
- that the peak-to-peak value of every stroke level is above that stroke and above the
  *Anopheles coluzzii* stroke on `docs/mosquito-flight-scale.md`;
- that the frequency levels are dimensionless and carry no value in hertz: the time unit is
  ℓ²ν\*/ν, with ℓ the physical length given to the deck's unit length (the simulated wing's
  nominal maximum chord) and ν the fluid's kinematic viscosity, so once ℓ and the fluid are chosen,
  ν\* fixes the time unit. The section SHALL link to the equivalent-frequency table of
  `docs/mosquito-flight-scale.md` for values under one stated choice of ℓ and fluid, and SHALL NOT
  give a value in hertz itself;
- that the pitch half-amplitude levels are centred on the validated α₀ = 45°.

Other descriptions of the grid SHALL NOT repeat those facts. `constants.py` and the two corpus
READMEs SHALL say that the levels are the project's own choices and link to that section or to
`docs/mosquito-flight-scale.md`.

A guard SHALL scan every tracked file (`git ls-files`) except:

- `openspec/changes/` (active proposals and the archive);
- the raw files under `openspec/specs/`, which are scanned as effective text instead (below);
- `docs/CHANGELOG.md` (a dated history);
- `tests/fixtures/` (frozen copies);
- `tests/test_grid_anchor_claims.py`, the only file that may hold the forbidden literals;
- binary files, identified by a fixed extension list.

It SHALL read every other file as UTF-8, and a file that does not decode SHALL fail the test. It
SHALL scan the specifications as effective text (the live requirements with every active change's
delta applied, through `tests/_spec_claims.py`), plus each live spec's text before its first
requirement, and SHALL fail if any non-blank line of a live spec belongs to neither. The guard
SHALL fail if the file set is missing any of a fixed list of sentinel files.

Before the rules are applied, the masculine ordinal indicator and the ring-above character are
mapped to the degree sign, Unicode NFKC normalisation is applied, and line endings are
normalised. A line holding only a block-quote marker or only a comment marker (`#`) counts as
blank, and leading block-quote markers are then stripped from every line. A scan unit is a run of
non-blank lines, except that each Markdown table row (indented or not) and each Markdown list
item (with its continuation lines) is its own unit, also inside a block quote. A label in a
table's header row does not label its body rows.

The guard SHALL apply the rules below. Their exact patterns are in
`tests/test_grid_anchor_claims.py`; this specification describes them without the literals, so
that it passes its own guard. Every rule matches in any letter case, except that the Celsius
"C" is a capital only. "A letter" below means an ASCII letter:

- **species**: the genus name or the species epithet of the yellow fever mosquito, as a whole
  word in any letter case. A (file, phrase) allowlist may excuse a later legitimate mention;
- **identifier**: the genus or the epithet joined to a following underscore, as in the earlier
  constant prefix. The allowlist does not excuse it;
- **stroke label**: a unit in which the number thirty-nine, as a whole token (optionally with a
  trailing ".0", and optionally with a plus-minus sign and a spread before the unit), is followed
  by a degree sign, "deg", "degree", "degrees" or "-degree" and not by a capital C standing alone
  (Celsius), SHALL also contain "peak-to-peak" (its hyphens may be spaces or en dashes) or "total
  stroke";
- **half-amplitude**: thirty-nine, optionally with a trailing ".0", written directly after a
  plus-minus sign, or after a half-amplitude symbol or word (φ₀ and its ASCII spellings,
  "phi_amp", "half-amplitude") with at most one of "=", ":", "≈", "~", "of", "is" or "was"
  between them;
- **enclosure**: the verb "to bracket", in any inflection, in a unit that also holds a
  thirty-nine-degree token as above or the surname of the first author of the *Culex* paper;
- **anchor**: the phrases that called the grid anchored on biology or on a mosquito, written with
  a hyphen or whitespace (a line break included), and the verb "to anchor" with the prefix
  "re" not preceded by a letter (so also after a digit or an underscore, as in a function
  name), with or without a hyphen (any whitespace, a line break included, may follow it), in
  any inflection;
- **frequency**: within one unit, with line breaks treated as spaces, f\* (not preceded by a
  word character: a letter of any script, a digit or an underscore) or `f_star`, `fstar` (not preceded by a letter or a digit,
  so also after an underscore, as in `frequency_fstar`; not followed by a letter) followed
  within 60 characters by a number and "Hz"; either product of an outer f\* level with
  Bomphrey's frequency, as a number not preceded by a letter, a digit or a dot and not
  followed by a digit or a dot (a letter may follow it), within 20 characters of "Hz" not
  preceded by a letter and not followed by a letter or a digit; and Bomphrey's frequency
  itself, as such a number, in a unit that also names f\*.

The rules apply to all scanned text, whichever grid a sentence describes, with one exception. The
frequency rule SHALL NOT apply to the lines strictly between the begin and end markers of the
generated `frequency` block of `docs/mosquito-flight-scale.md` (requirement "Equivalent frequency
table" of `mosquito-flight-scale`). That block is the one place a deck frequency is converted to
hertz, under the length and fluid it states, and its text is fixed by its rendering test. Every
other rule still applies inside it. The exemption SHALL be found by the block's exact marker lines
in that one file; a marker counts only as a whole line, and a scan unit that runs across a marker
line is split there, so text outside the block is scanned with every rule. The guard SHALL fail
rather than widen the exemption when that file holds a second pair of the markers, when any other
file holds a marker pair or either marker alone, when an end marker comes before its begin marker
or has none, when a begin marker has no end marker, when a marker is not a whole line, or when the
line directly outside a marker (above the begin marker, below the end marker) is not blank, since
the guard's scan units would join that line to the block. Each row of the block writes its deck
frequency (`f* = …`) and its equivalent frequency in hertz in its own cells, so the frequency rule
fires on every row, and a copy of the table in any other file fails the guard.

For each rule the tests SHALL include a sentence that violates only that rule and makes exactly
that rule fire, and the corrected text this change writes, which no rule may fire on.

#### Scenario: The scanned tree is clean

- **Given** the tracked files and the effective specifications
- **When** the guard runs
- **Then** no rule fires

#### Scenario: A violation is reported with its file and unit

- **Given** a scanned file whose reference line writes Bomphrey's stroke value as a
  half-amplitude
- **When** the guard runs
- **Then** it fails, and the message names the file, the rule and the start of the offending unit

#### Scenario: Rules fire independently

- **Given** the coarse corpus README's earlier note on the kinematics, which named the species,
  said the sweep was anchored anew on its stroke, and wrote the enclosure verb with Bomphrey's
  stroke value and no label
- **When** each rule is applied to it
- **Then** exactly the species, stroke-label, enclosure and anchor rules fire
- **And** for each rule, a sentence that violates only that rule makes exactly that rule fire

#### Scenario: A label in another unit does not excuse a value

- **Given** a table with one row giving Bomphrey's stroke value without a label and another row
  saying "peak-to-peak", or two list items likewise, or two paragraphs separated by a blank line
- **When** the stroke-label rule is applied
- **Then** it fires on the unlabelled row, item or paragraph
- **And** a single paragraph that says "total stroke" on the line before the value passes
- **And** the word "total" without "stroke" does not excuse the value, and neither does a
  following word that merely begins with the letter c

#### Scenario: Look-alike text passes

- **Given** text with a percentage of thirty-nine, a decimal ending in those digits, a
  three-digit angle ending in them, an issue number, a temperature in degrees Celsius, a base64 string holding the genus letters
  inside a longer run of letters, a measured
  frequency in hertz with no f\* in the unit, a table row that gives a frequency in hertz before
  an f\* level, and φ₀ ≈ 19.5° beside the labelled peak-to-peak value
- **When** every rule is applied
- **Then** none fires

#### Scenario: Only the generated frequency table may convert a deck frequency to hertz

- **Given** the page with its generated `frequency` block, and copies of it with the same
  converted-frequency sentence placed (a) just above the begin marker, (b) just below the end
  marker, (c) in another file, (d) inside a second pair of the block's markers, (e) after a
  begin marker that has no end marker, (f) inside a full marker pair in another file, (g) between
  an end marker and a later begin marker, (h) after an end marker with no begin marker, and (i) on
  the line directly above the begin marker with no blank line between them
- **When** the guard runs on each
- **Then** the page as generated passes; (a)–(c) and (i) fail on the frequency rule; (i) also fails
  as a malformed exemption (a line touching a marker), as does the same sentence directly below the
  end marker; (d)–(h) fail as a malformed exemption
- **And** the page's block, scanned without the exemption, fails the frequency rule on each of its
  six rows, and a copy of the block in another file fails it
- **And** (d)–(h) each fail with the malformed-exemption message naming the file and the marker
  fault (second pair, missing end, marker outside the page, end before begin, end without begin)
  also when the converted-frequency sentence is removed, so the failure does not depend on that
  sentence
- **And** the markers in every case are built with `_flight_scale_blocks.begin("frequency")` and
  `end("frequency")`
- **And** a species name, and an anchor phrase, placed inside the block still fail on their rules

#### Scenario: The roadmap links to the table and converts no deck frequency

- **Given** the "Sweep design" section of `docs/force_surrogate/roadmap.md`
- **When** it is read
- **Then** it links to the `frequency` table of `docs/mosquito-flight-scale.md`, the guard's
  frequency rule fires on no unit of the section, and the only value in hertz in the section is
  the cited measurement of Bomphrey et al. 2017

#### Scenario: Every listed degree sign is recognised in the scan

- **Given** the unlabelled value written with each degree unit the stroke-label rule lists,
  including the two look-alike characters
- **When** each is passed through the same normalisation and unit splitting as a scanned file
- **Then** the stroke-label rule fires on each

#### Scenario: The allowlist is narrow

- **Given** an allowlist entry for one phrase in one file
- **When** the guard runs with that allowlist
- **Then** the same phrase in another file fails, a different phrase in that file fails, and the
  earlier constant prefix in that file fails

#### Scenario: Excluded locations are not scanned, and nothing else is skipped

- **Given** a forbidden phrase in a file under `openspec/changes/`, in `docs/CHANGELOG.md`, under
  `tests/fixtures/` or in `tests/test_grid_anchor_claims.py`
- **When** the guard runs
- **Then** it passes
- **And** the file set contains every sentinel file, including a source file, a document, a
  solver deck without a file extension, a shell script, `openspec/project.md` and `README.md`
- **And** a file with the guard's basename in another directory is scanned

#### Scenario: Specifications are scanned as effective text

- **Given** a temporary specification tree whose live requirement holds a forbidden phrase and an
  active change that removes that requirement
- **When** the guard scans the specifications
- **Then** it passes
- **And** it fails when the change is absent, when the phrase is in the text before the first
  requirement, and when the phrase is in a second capability
- **And** it fails when a live specification has a section after its requirements that neither
  the effective text nor the text before the first requirement covers

#### Scenario: The corrected documents state the facts

- **Given** the "Sweep design" section of `docs/force_surrogate/roadmap.md`
- **When** it is read
- **Then** it names *Culex quinquefasciatus*, says "peak-to-peak", says the levels are not anchored
  on measured mosquito kinematics, and links to `docs/mosquito-flight-scale.md`
- **And** `openspec/project.md` names *Anopheles coluzzii* as the target species, says
  "quasi-steady" and describes the committed wing as an ellipse

#### Scenario: Corrected passages cannot be restored or deleted unnoticed

- **Given** each corrected passage outside the rules' reach (the project statements, the
  aspect-ratio rows, the convention page's opening sentence, and the roadmap's former grounding
  ranges and rationale)
- **When** the guard's table of (file, stale phrase, required phrase) is checked
- **Then** each stale phrase is absent and each required phrase is present

### Requirement: Preliminary kinematic sweep grid

The force-surrogate module SHALL build the preliminary kinematic sweep grid as a pure function of
its level inputs, defaulting to the levels of the committed `prelim_sweep` and `prelim_sweep_fine`
corpora: stroke half-amplitude φ₀ ∈ {35, 45, 55}° (70°, 90° and 110° peak-to-peak), dimensionless
frequency f\* ∈ {0.85, 1.0, 1.15}, and pitch half-amplitude α₀ ∈ {30, 45, 60}° (60°, 90° and 120°
peak-to-peak, about α = 0, where the chord lies in the horizontal stroke plane); 27
configurations. Each configuration SHALL carry the documented schema keys `stroke_amp_deg`,
`frequency_fstar`, `pitch_amp_deg` — the same keys as the committed
`tests/fixtures/micro_sweep.json` fixture, so the generator is testable cluster-free against it.

The default levels SHALL be defined as the named constants `PRELIM_GRID_STROKE_AMP_DEG`,
`PRELIM_GRID_FREQUENCY_FSTAR` and `PRELIM_GRID_PITCH_AMP_DEG` in
`mosquito_cfd.force_surrogate.constants`, with the values above. The levels are the project's own
choices and are not anchored on measured mosquito kinematics. No constant in that module SHALL
carry a mosquito genus, a species epithet or the word "mosquito" in its name (the list of names
is in the test), except the four mosquito reference-point constants `MOSQUITO_REF_PHI_AMP_DEG`,
`MOSQUITO_REF_NU_STAR`, `MOSQUITO_REF_F_STAR` and `MOSQUITO_REF_PITCH_AMP_DEG` (requirement "The
mosquito reference point is the rounded matched point" of `mosquito-flight-scale`), whose names
state a true source: they are the rounded matched point of the *Anopheles coluzzii* comparison.
The exemption is exactly those four names, listed literally in the test. The comment above the
three grid constants SHALL say that the levels are half-amplitudes and are not anchored on
measured mosquito kinematics.

#### Scenario: Default grid cardinality and levels

- **Given** `build_kinematic_grid` is called with no arguments
- **Then** it returns 27 configurations whose `stroke_amp_deg` values are drawn from {35, 45, 55}, `frequency_fstar` from {0.85, 1.0, 1.15}, and `pitch_amp_deg` from {30, 45, 60}
- **And** every (stroke, frequency, pitch) combination appears exactly once

#### Scenario: Config schema matches the micro-sweep fixture

- **Given** the committed `tests/fixtures/micro_sweep.json` (2 configs with keys `stroke_amp_deg, frequency_fstar, pitch_amp_deg`)
- **When** it is loaded and passed to the generator as the config list
- **Then** the generator accepts it without a schema error and produces exactly 2 input files (cluster-free, no RunAI/GPU/plotfiles)

#### Scenario: Malformed or empty config rejected

- **Given** a config list that is empty, or a config dict missing a required key (e.g. no `pitch_amp_deg`) or carrying an unknown key
- **When** it is passed to the generator
- **Then** it raises `ValueError` naming the offending config/key rather than emitting an underspecified or zero-file sweep

#### Scenario: The constants carry the grid's values under species-free names

- **Given** `mosquito_cfd.force_surrogate.constants`
- **When** its attributes are listed
- **Then** `PRELIM_GRID_STROKE_AMP_DEG == (35.0, 45.0, 55.0)`, `PRELIM_GRID_FREQUENCY_FSTAR ==
  (0.85, 1.0, 1.15)` and `PRELIM_GRID_PITCH_AMP_DEG == (30.0, 45.0, 60.0)`
- **And** the three earlier names are absent, and no attribute name other than the four
  `MOSQUITO_REF_*` reference-point names matches the test's list of genus, epithet and common
  names
- **And** a fifth constant whose name contains "mosquito", or one of the four names with another
  suffix, fails the test

#### Scenario: Every stroke level is above the measured strokes

- **Given** the smallest stroke level as a peak-to-peak value (twice the level)
- **When** it is compared with the measured mean peak-to-peak strokes
- **Then** it is larger than the *Anopheles coluzzii* mean in the `flight_scale` registry
  (`stroke_amplitude`, whose unit is degrees and whose note says peak-to-peak) and larger than
  that mean plus three standard deviations
- **And** it is larger than the male *Culex* mean of Bomphrey et al. 2017 (39°, peak-to-peak) and
  larger than that mean plus three standard deviations (4° each)
