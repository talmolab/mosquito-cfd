## REMOVED Requirements

### Requirement: Aedes-anchored kinematic sweep grid

**Reason**: The title and body name a species (*Aedes aegypti*) that no cited source measured, and
call the levels "biologically-anchored" on Bomphrey et al. 2017. That paper measured male *Culex
quinquefasciatus*, and its 39° stroke is peak-to-peak, below the peak-to-peak value of every grid
level (70°, 90°, 110°) (#201). The spec guard (`tests/_spec_claims.py`) does not support a RENAMED
section, so the requirement is removed and added under a new name in the same change.

**Migration**: the behaviour is unchanged and is specified by "Preliminary kinematic sweep grid"
below. Code that imported the three `AEDES_*` constants imports the `PRELIM_GRID_*` constants.

## ADDED Requirements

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
is in the test), and the comment above the three constants SHALL say that the levels are
half-amplitudes and are not anchored on measured mosquito kinematics.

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
- **And** the three earlier names are absent, and no attribute name matches the test's list of
  genus, epithet and common names

#### Scenario: Every stroke level is above the measured strokes

- **Given** the smallest stroke level as a peak-to-peak value (twice the level)
- **When** it is compared with the measured mean peak-to-peak strokes
- **Then** it is larger than the *Anopheles coluzzii* mean in the `flight_scale` registry
  (`stroke_amplitude`, whose unit is degrees and whose note says peak-to-peak) and larger than
  that mean plus three standard deviations
- **And** it is larger than the male *Culex* mean of Bomphrey et al. 2017 (39°, peak-to-peak) and
  larger than that mean plus three standard deviations (4° each)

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
  maximum chord) and ν the fluid's kinematic viscosity, so once ℓ and the fluid are chosen,
  ν\* fixes the time unit;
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

The rules apply to all scanned text, whichever grid a sentence describes.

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

## MODIFIED Requirements

### Requirement: Fine-grid pilot decks are reproducibly generated via the unmodified sweep generator

The 3 pilot decks SHALL be produced by calling the existing
`mosquito_cfd.force_surrogate.sweep.generate_sweep()`, unmodified in behaviour, against the fine
base deck and a pilot-specific output directory — no change to the behaviour of `sweep.py`, and
no hand-edited decks.

#### Scenario: Pilot decks are byte-reproducible from the fine base deck and the 3 pilot configs

- **Given** `base_inputs.3d.fine`, the 3 pilot configs (`s55_f115_p45`, `s45_f100_p45`,
  `s35_f085_p45`, each with `pitch_amp_deg=45`), `n_wingbeats=2`, and `dt=5e-4`
- **When** `generate_sweep()` is called twice with identical arguments (aside from the
  caller-supplied timestamp)
- **Then** the two runs produce byte-identical `inputs/inputs.3d.<name>` deck files and an
  identical `sweep_manifest.json` (mirroring the existing byte-reproducibility guarantee
  already proven for the coarse 27-config corpus)

#### Scenario: Pilot max_step matches the existing run-duration formula

- **Given** the 3 pilot configs' `frequency_fstar` values (1.15, 1.00, 0.85), `n_wingbeats=2`,
  and `dt=5e-4`
- **When** `derive_run_duration` computes each config's `max_step`
- **Then** the values are exactly 3478, 4000, and 4706 respectively (`round(n_wingbeats / f* /
  dt)`, the existing, unmodified formula)

### Requirement: Full fine-grid corpus decks reuse the unmodified sweep generator with default grid and holdout

The 27 full-corpus decks SHALL be produced by calling the existing
`mosquito_cfd.force_surrogate.sweep.generate_sweep()`, unmodified in behaviour, against the pilot's
already-committed fine base deck (`examples/prelim_sweep_fine_pilot/base_inputs.3d.fine`) with **no** `configs=` or
`n_holdout=` override — `configs` SHALL default to `build_kinematic_grid()`'s full 27-point
preliminary grid and `n_holdout` SHALL default to `N_HOLDOUT` (6), unlike the pilot's forced
`n_holdout=0` (which was required only because 3 configs cannot support a 6-config holdout). No
new base deck and no change to the behaviour of `sweep.py`.

#### Scenario: Full corpus generation uses the default 27-config grid and a non-degenerate holdout

- **Given** the fine base deck and no `configs=`/`n_holdout=` arguments supplied
- **When** `generate_sweep()` runs
- **Then** the resulting `sweep_manifest.json` has exactly 27 configs matching
  `build_kinematic_grid()`'s own `stroke_amp_deg`/`frequency_fstar`/`pitch_amp_deg` axes, and
  `manifest["holdout"]["n_holdout"] == 6` with a non-empty `config_names` list

#### Scenario: Full corpus decks are byte-reproducible

- **Given** the fine base deck and the default 27-config grid
- **When** `generate_sweep()` is called twice with identical arguments (aside from the
  caller-supplied timestamp)
- **Then** the two runs produce byte-identical `inputs/inputs.3d.<name>` deck files and an
  identical `sweep_manifest.json`
