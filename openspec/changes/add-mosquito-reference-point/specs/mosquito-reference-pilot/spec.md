## ADDED Requirements

### Requirement: The pilot is pre-registered

Before any of its runs is launched, the pilot SHALL be pre-registered in
`examples/mosquito_reference/PREREGISTRATION.md`. The file SHALL state the runs, the quantities
graded, the outcome rule, its constants, and the assumptions the pilot makes (the decided box
measured at coarse dx over 4 beats at ν\* 0.115; beat 2 graded without a settling claim; our
sinusoidal waveform, not mosquito kinematics; `ns.fixed_dt` not derived from f\*, which holds only
because f\* is 1 for both kinematics). It SHALL hold a constants block between the markers
`<!-- mref-constants:start -->` and `<!-- mref-constants:end -->`, one `NAME = value` per line. The
gated module `mosquito_cfd.benchmarks.mosquito_reference` SHALL hold the same constants, and a test
SHALL require the block and the module to agree in both directions (same names, equal values).

#### Scenario: The block and the module agree

- **GIVEN** the committed `PREREGISTRATION.md` and the module
- **WHEN** the constants block is parsed
- **THEN** its names and values equal the module's, and a constant added to either side, removed
  from either side, or changed in value on either side fails the test, naming it

### Requirement: Pilot run matrix

The pilot SHALL be six runs: two kinematics × three grids.

- Kinematics `mref`: the reference point (`MOSQUITO_REF_PHI_AMP_DEG`, `MOSQUITO_REF_F_STAR`,
  `MOSQUITO_REF_PITCH_AMP_DEG`, `MOSQUITO_REF_NU_STAR`).
- Kinematics `val`: the validated point (`VALIDATED_PHI_AMP_DEG`, `VALIDATED_F_STAR`,
  `VALIDATED_PITCH_AMP_DEG`, `VALIDATED_NU_STAR`), the paired control.
- Grids: the decided box of the requirement "Decided boundary model" (`coordinate-convention`) at
  dx = 0.125, 0.0625 and 0.03125, refinement ratio r = 2.

Each run SHALL have these values:

| run | kinematics | `ns.vel_visc_coef` | `amr.n_cell` | beats | `stop_time` | `max_step` | host | `amrex.the_arena_init_size` |
|---|---|---|---|---|---|---|---|---|
| `MREF_C` | `mref` | 0.02774 | 64 96 64 | 8 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `MREF_M` | `mref` | 0.02774 | 128 192 128 | 8 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `MREF_F` | `mref` | 0.02774 | 256 384 256 | 2 | 2.0 | 8800 | cluster A40 | 34359738368 |
| `VAL_C` | `val` | 0.115 | 64 96 64 | 8 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `VAL_M` | `val` | 0.115 | 128 192 128 | 8 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `VAL_F` | `val` | 0.115 | 256 384 256 | 2 | 2.0 | 8800 | cluster A40 | 34359738368 |

Every run SHALL set `ns.fixed_dt = 0.00025`, `ns.cfl = 0.6`, `amr.plot_int = -1`,
`amr.check_int = -1`, and the eleven keys of the `boundary-decided` block at the block's values.
`max_step` SHALL be `ceil(round(1.1 · beats / f* / fixed_dt, 9))` and `stop_time` beats / f\*.
The run table SHALL be data: the generator and the grader take it as an argument, and no function
names a run. The image SHALL be the boundary pilot's, by digest. The run names SHALL be the six
above, and no run, deck or file under `examples/mosquito_reference/` SHALL use a corpus
configuration name (a name matching `s\d+_f\d+_p\d+`).

Before the six runs, PR 3 SHALL run one beat of the `VAL_F` deck on the A40 (`max_step` 4400) as
the stability and memory probe, and a 400-step probe of the `VAL_C` deck on the A40 as the
hardware check. The full runs start only if the `VAL_F` probe is admissible.

#### Scenario: The run table is data

- **GIVEN** a synthetic run table with a third kinematics at f\* = 1.2, a fourth grid, and beats 7
  and 3
- **WHEN** the deck generator and the grader are run on it
- **THEN** they produce decks and per-kinematics triples for it without code changes
- **AND** `max_step` is 30800 for 7 beats at f\* = 1 and 11000 for 3 beats at f\* = 1.2
- **AND** with four grids, the triple is the three finest, in order, and the coarsest is reported
  only

#### Scenario: No corpus name under the pilot directory

- **GIVEN** the tracked files under `examples/mosquito_reference/`
- **WHEN** their paths and the run names in the manifest are matched against `s\d+_f\d+_p\d+`
- **THEN** none matches, and a temporary file named `inputs.3d.s21_f100_p30` there is reported

### Requirement: Pilot decks are generated, checked, and use the decided box

`scripts/mosquito_reference.py decks` SHALL write the six decks to
`examples/mosquito_reference/decks/inputs.3d.<run>` and a manifest
`examples/mosquito_reference/mref_manifest.json`. `decks --check` SHALL write nothing, and SHALL
exit non-zero, naming each differing, missing or orphan file, if the committed directory differs
from what `decks` would write. `--pilot-dir` SHALL select the directory, for tests.

Each deck SHALL be built from `examples/flapping_wing/inputs.3d.validation` (read, never written)
with exactly the keys of the requirement "Pilot run matrix" set: the eleven box keys, `amr.n_cell`,
`ns.vel_visc_coef`, `particle_inputs.kinematics_stroke_amp`,
`particle_inputs.kinematics_frequency`, `particle_inputs.kinematics_pitch_amp`, `ns.fixed_dt`,
`ns.cfl`, `max_step`, `stop_time`, `amr.plot_int`, `amr.check_int` and
`amrex.the_arena_init_size`. Any other override SHALL raise `UndeclaredKeyError` naming the key.
The manifest SHALL record, per run, the deck's sha256, kinematics, grid spacing, ν\*, host class,
beats and `max_step`, and at the top level the base deck's path and sha256 and the image digest.

#### Scenario: Each deck sets exactly the declared keys, at the tabled values

- **GIVEN** each committed pilot deck and the base deck
- **WHEN** both are parsed into key→value maps
- **THEN** the keys whose values differ, or which the base lacks, are a subset of the declared set,
  and every declared key is present in the deck
- **AND** every value in the run-matrix table, and each kinematics key, equals the deck's

#### Scenario: An undeclared override is refused

- **GIVEN** a run table whose overrides include `amr.max_grid_size`
- **WHEN** the decks are rendered
- **THEN** `UndeclaredKeyError` is raised, naming `amr.max_grid_size`, and no file is written

#### Scenario: The decks pass the decided-box check and the deck table

- **GIVEN** the six committed decks
- **WHEN** the checker of the requirement "New flapping-wing decks use the decided box" and the
  boundary table test run on the repository
- **THEN** each pilot deck is classified as a new deck, is a flapping-wing deck, and matches its
  row in the `## Boundary model` table

#### Scenario: A stale deck is caught

- **GIVEN** temporary copies of the pilot directory with one digit of one deck changed, with one
  deck deleted, with an extra deck added, with one manifest deck sha256 changed, with the base
  sha256 changed, and with the image digest changed
- **WHEN** `decks --check --pilot-dir` runs against each
- **THEN** it exits non-zero and names exactly the changed, missing or orphan file, and the copy is
  byte-identical afterwards

### Requirement: The resolution outcome is decided by a pre-registered rule

For each kinematics, beat b ∈ {1, 2}, grid and component c ∈ {`normal`, `chord`}, the grader SHALL
drop duplicate t = 0 rows with `dataset.deduplicate_init_iter_rows`, reconstruct body-frame
coefficients with `reconstruct_wing_body_forces`, and take the peak of `|CF_c|` within beat b (the
steps with t in [(b − 1)/f\*, b/f\*)), with its phase in the beat. It SHALL pass the coarse, medium
and fine peaks to `wing_grid_convergence_3grid` with r = 2 and its default safety factor.

Beat 2 is graded; beat 1 is reported only. A component is **comparable** when, for both kinematics,
`wing_grid_convergence_3grid` returns without `ValueError`, the triple is monotone, `observed_order`
is finite and within [`P_OBS_MIN` = 0.5, `P_OBS_MAX` = 3], and the peak phase moves by at most
`MAX_PHASE_SHIFT` = 0.05 of a beat between the medium and fine grids. A comparable component
**passes** when `gci_fine(mref) ≤ max(gci_fine(val), GCI_FLOOR)`, with `GCI_FLOOR = 0.05`, and
**fails** otherwise.

The outcome SHALL be the first that applies:

1. `NOT_GRADED` when any run is missing, its record is refused, or it is inadmissible, naming each
   such run and the reason;
2. `LESS_RESOLVED_THAN_VAL` when a component fails, naming the failing components only;
3. `INCONCLUSIVE` when a component is not comparable, naming it and the reason;
4. `AS_RESOLVED_AS_VAL` otherwise.

A run SHALL be admissible only if its record is accepted, it reached its `stop_time`, its force CSV
has no non-finite value, and its `dt_min_interior` (every step except the final step, which the
solver clamps onto `stop_time`, as `boundary_pilot_report.parse_run_log` defines it) equals
`ns.fixed_dt` to rel 1 × 10⁻⁹.

The report SHALL serialise through `boundary_pilot_report.write_json` with every non-finite value
written as `null`, and the decision block SHALL render `null` as "n/a".

#### Scenario: Known-answer triples give each outcome

- **GIVEN** synthetic beat-2 peak triples for both kinematics
- **WHEN** the outcome rule is applied
- **THEN**:
  - monotone triples with `gci_fine(mref)` below `gci_fine(val)` for both components give
    `AS_RESOLVED_AS_VAL`;
  - `gci_fine(mref) = 0.04` against `gci_fine(val) = 0.01` passes through the floor;
  - `gci_fine(mref) = 0.30` against `gci_fine(val) = 0.20` for `chord` only gives
    `LESS_RESOLVED_THAN_VAL`, naming `chord` and not `normal`;
  - a non-monotone `mref` triple for one component, with the other passing, gives `INCONCLUSIVE`;
  - a non-monotone `val` triple gives `INCONCLUSIVE`;
  - a monotone triple with p_obs ≤ 0, with p_obs = 0.4, and with p_obs = 3.5 each give
    `INCONCLUSIVE`;
  - |cf_fine| at the grader's floor (a `ValueError`) gives `INCONCLUSIVE`, not an exception;
  - a medium-to-fine phase shift of 0.06 of a beat gives `INCONCLUSIVE`;
  - a failing component and a non-comparable one together give `LESS_RESOLVED_THAN_VAL`
- **AND** the triple (1.0, 1.1, 1.125) gives `gci_fine` 0.0092593 to rel 1 × 10⁻⁵

#### Scenario: Equality at the threshold passes

- **GIVEN** `gci_fine(mref)` exactly equal to `max(gci_fine(val), GCI_FLOOR)`
- **WHEN** the outcome rule is applied
- **THEN** the component passes

#### Scenario: The grader is called as registered

- **GIVEN** a spy patched in at `mosquito_reference.wing_grid_convergence_3grid`
- **WHEN** the outcome is computed from fixture runs
- **THEN** it is called 8 times (2 kinematics × 2 beats × 2 components), each with the coarse,
  medium and fine peaks in that order and r = 2.0, and without a safety-factor argument

#### Scenario: Frame and force reference

- **GIVEN** a synthetic on-wing force that is a constant F along the wing normal, rotated into the
  lab frame by the `mref` kinematics
- **WHEN** it is graded as `mref` and as `val`
- **THEN** as `mref` |CF_normal| is F divided by the `mref` force reference and CF_chord is 0 to
  rel 1 × 10⁻⁹, and as `val` it is not

#### Scenario: An inadmissible or missing run blocks grading

- **GIVEN** fixture sets in which `MREF_F` stopped short of its `stop_time`; `VAL_F`'s force CSV
  holds a NaN; `VAL_F`'s run log shows an interior step of 1.25e-4; `VAL_M`'s record is absent; and
  `MREF_C`'s record is refused
- **WHEN** the grader runs on each
- **THEN** the outcome is `NOT_GRADED`, naming the run and the reason, and no GCI is reported as an
  outcome
- **AND** a set whose only short step is the final clamped step (0.0002499999990) is admissible

#### Scenario: Beats are cut on the deck frequency

- **GIVEN** a synthetic force CSV with duplicate t = 0 rows, whose `|CF_normal|` peaks at a known
  time in each beat, and whose largest excursion is negative
- **WHEN** the per-beat peaks are taken
- **THEN** each beat's peak is the one inside that beat, its magnitude is taken with the sign
  removed, a peak exactly on a beat boundary belongs to the later beat, and the duplicate rows
  change nothing

#### Scenario: A NaN report serialises and renders

- **GIVEN** an `INCONCLUSIVE` report whose GCI values include NaN
- **WHEN** it is written and the decision block is rendered
- **THEN** the JSON holds `null` there, and the block shows "n/a"

### Requirement: Reported diagnostics do not enter the outcome

The report SHALL give, without gating:

- per component: both `gci_fine` values, the ratio gci(mref)/max(gci(val), GCI_FLOOR), p_obs, and
  the peak phase per grid;
- beat 1's triples, observed order and `gci_fine`;
- beat-2 mean and RMS |CF| per run, and the distance D between successive grids' beat-2 series
  (`boundary_pilot.distance`);
- for the coarse and medium runs: |peak(b2) − peak(b8)|/peak(b8) per component, flagged when it
  exceeds that component's `gci_fine`; and the beat-to-beat D over the 8 beats;
- the T3c-window values (`wing_grid_convergence_from_body_forces` with its default window) for
  `val`, beside T3c's published `gci_fine`;
- the Stokes layer √(2ν\*/(2π f\*)) and the convective layer c̄/√Re_L in cells at each grid
  spacing, for each kinematics;
- measured seconds per step, peak GPU memory if the run log gives it, and wall time per run;
- the hardware check: each coefficient's D between the 400-step `VAL_C` probe on the A40 and the
  first 400 steps of the gh-04 `VAL_C` run.

The outcome rule SHALL NOT read any of these values.

#### Scenario: The outcome ignores the diagnostics

- **GIVEN** fixture records, and the list of diagnostic fields taken from this requirement (not
  from the module)
- **WHEN** each diagnostic is replaced in turn by NaN, 0, 1 × 10⁹, −1 and deletion, and the outcome
  is recomputed
- **THEN** it is unchanged every time

### Requirement: Pilot runs carry provenance and pins

Each run SHALL be launched by `scripts/mosquito_reference.py launch` from a clean checkout of one
commit on `origin/main`, writing its run directory outside the checkout; `launch` SHALL record that
commit in `launch.json`. Its record, `examples/mosquito_reference/records/<run>.json`, SHALL hold:
the run name, kind (`run` or `probe`), kinematics, grid spacing, deck path and sha256, image
digest, IAMReX label, command, GPU model, host, wall time, steps, seconds per step, `dt_min` and
`dt_min_interior`, the force CSV's and run log's sha256, the start commit, launch and record times,
`gated_sha256` (of `PREREGISTRATION.md` and `mosquito_reference.py`), and `dependency_sha256`,
computed by `boundary_pilot_report.dependency_hashes` with the module's own `PINNED_FUNCTIONS`,
`PINNED_CLASSES` and `PINNED_CONSTANTS`.

`mosquito_reference_report.closure_problems_for(gated_module, functions, classes, constants)`
SHALL report every `mosquito_cfd` function, class or constant that the gated module or a pinned
definition uses and that is neither pinned nor in the gated module, reusing
`boundary_pilot_report.references` and `_find_definition`. A test SHALL require it to report
nothing for this module.

The report SHALL refuse a record, naming the record and the field or definition, when its deck
sha256 is not in the manifest, a required field is missing, or its gated or dependency hashes
differ from the current tree's, unless `examples/mosquito_reference/deviations.json` lists that
change with its old and new sha256, a reason and a PR. A malformed `deviations.json` SHALL be an
error naming the entry. A refused record makes its run missing for the outcome.

#### Scenario: The closure check matches the boundary pilot's

- **GIVEN** `boundary_pilot_report.closure_problems`
- **WHEN** `closure_problems_for` runs on `mosquito_cfd.benchmarks.boundary_pilot` with the
  boundary pilot's pins, and again with one pinned function removed
- **THEN** each result equals `closure_problems()`'s for the same pins
- **AND** removing one pin of this module makes `closure_problems_for` name that definition

#### Scenario: A changed pinned definition is detected

- **GIVEN** fixture records made at the current tree, and a copy of the tree with the body of one
  pinned function changed
- **WHEN** the report checks the records against that copy
- **THEN** it refuses them, naming the function, and accepts them again once `deviations.json`
  lists the change

#### Scenario: Each refusal names its cause

- **GIVEN** fixture records with an unknown deck sha256; with each required field removed in turn;
  with a changed `gated_sha256`; and a `deviations.json` entry lacking its PR
- **WHEN** the report checks them
- **THEN** each is refused or is an error naming the record and the field or the entry

#### Scenario: Launch refuses an unsafe start

- **GIVEN** an injected `runner` and `is_ancestor` (no git history needed)
- **WHEN** `launch` runs with a dirty tree, with a HEAD not on `origin/main`, and with a run
  directory inside the checkout
- **THEN** each is refused with its reason, and nothing is written

### Requirement: The pilot is isolated and frozen

The pilot SHALL write only under `examples/mosquito_reference/`, its own module, report module,
script and tests, and the one `.gitattributes` line `examples/mosquito_reference/** eol=lf`. It
SHALL NOT edit any existing deck, corpus, run record, file under `examples/boundary_pilot/`,
`settling.py`, `boundary_pilot.py`, `boundary_pilot_report.py`, `wing_convergence.py`, or any
definition pinned by the boundary pilot or by `add-production-box-settling`.

`examples/mosquito_reference/protected.json` SHALL hold the sha256 of each protected file, and a
test SHALL compare the tree with it. From the merge of the PR that adds `PREREGISTRATION.md` until
the merge of the PR that adds the records, no commit to `main` SHALL change `PREREGISTRATION.md`,
`mosquito_reference.py`, or any definition the module pins, except through an entry in
`deviations.json`.

The decision SHALL be written to `examples/mosquito_reference/DECISION.md` as a generated block,
`<!-- mref-decision:start -->` to `<!-- mref-decision:end -->`, rendered from `mref_report.json` by
`scripts/mosquito_reference.py decision`, with `decision --check` failing on any difference. The
results PR SHALL commit the records, the report, `DECISION.md` and a reduced coefficient table from
which the report regenerates in CI.

#### Scenario: Protected files are untouched

- **GIVEN** `protected.json` and the tree
- **WHEN** the sha256 of each listed file is computed
- **THEN** each equals the listed value
- **AND** a temporary copy with one protected file changed is reported, naming that file

#### Scenario: The decision block matches the report

- **GIVEN** the committed `mref_report.json` and `DECISION.md`
- **WHEN** `decision --check` runs, and again after one character of the block is changed
- **THEN** the first passes and the second fails, naming `DECISION.md`

#### Scenario: The committed results regenerate

- **GIVEN** the six committed records and the reduced coefficient table
- **WHEN** the report is rebuilt in CI
- **THEN** every record is accepted, and the rebuilt report equals `mref_report.json`

#### Scenario: Pilot files are LF

- **GIVEN** a path under `examples/mosquito_reference/`
- **WHEN** `git check-attr eol` is asked for it
- **THEN** it answers `lf`
