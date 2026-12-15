## ADDED Requirements

### Requirement: The pilot is pre-registered

Before any of its runs is launched, the pilot SHALL be pre-registered in
`examples/mosquito_reference/PREREGISTRATION.md`. The file SHALL state the runs, the quantities
graded, the outcome rule, its constants, and the assumptions the pilot makes: the decided box was
measured at coarse dx over 4 beats at ν\* 0.115; the half-strokes centred at τ = 1.5 and 2.0 are
graded without a settling claim; the waveform is our sinusoidal one, not mosquito kinematics;
`ns.fixed_dt` is not derived from f\*, which is harmless only because f\* is 1 for both kinematics.
It SHALL hold a constants block between the markers `<!-- mref-constants:start -->` and
`<!-- mref-constants:end -->`, one `NAME = value` per line. The gated module
`mosquito_cfd.benchmarks.mosquito_reference` SHALL hold the same constants, and a test SHALL require
the block and the module to agree in both directions (same names, equal values). The file's run
and probe tables SHALL sit between `<!-- mref-runs:start -->` and `<!-- mref-runs:end -->`,
rendered from the module's run and probe tables, and a test SHALL require them to equal that
rendering. The file SHALL NOT convert a deck frequency to hertz; it links to
`docs/mosquito-flight-scale.md` instead.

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

| run | kinematics | `ns.vel_visc_coef` | `amr.n_cell` | `stop_time` | `max_step` | host | `amrex.the_arena_init_size` |
|---|---|---|---|---|---|---|---|
| `MREF_C` | `mref` | 0.02774 | 64 96 64 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `MREF_M` | `mref` | 0.02774 | 128 192 128 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `MREF_F` | `mref` | 0.02774 | 256 384 256 | 2.25 | 9900 | cluster A40 | 34359738368 |
| `VAL_C` | `val` | 0.115 | 64 96 64 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `VAL_M` | `val` | 0.115 | 128 192 128 | 8.0 | 35200 | gh-04 RTX A5000 | 12884901888 |
| `VAL_F` | `val` | 0.115 | 256 384 256 | 2.25 | 9900 | cluster A40 | 34359738368 |

Every run SHALL set `ns.fixed_dt = 0.00025`, `ns.cfl = 0.6`, `amr.plot_int = -1`,
`amr.check_int = -1`, and the eleven keys of the `boundary-decided` block at the block's values.
`max_step` SHALL be `ceil(round(1.1 · stop_time / fixed_dt, 9))`. The run table SHALL be data: the
generator and the grader take it as an argument, and no function names a run. The image SHALL be
the boundary pilot's, by digest. No run name, and no path under `examples/mosquito_reference/`,
SHALL be a corpus configuration name (a name matching `s\d+_f\d+_p\d+`); the rule is about names
and paths, not file contents (`protected.json` lists corpus paths).

The pilot SHALL also have three probes, run on the A40 before the full runs. Each probe deck SHALL
be its run's deck with only `stop_time` and `max_step` changed; `VAL_C_PROBE` therefore keeps
`VAL_C`'s `amrex.the_arena_init_size` (12884901888) although it runs on the A40:

| probe | deck of | `stop_time` | `max_step` | checks |
|---|---|---|---|---|
| `VAL_F_PROBE` | `VAL_F` | 1.0 | 4400 | stability at the CFL worst case, memory |
| `MREF_F_PROBE` | `MREF_F` | 0.1 | 440 | stability at the lowest ν\*, memory |
| `VAL_C_PROBE` | `VAL_C` | 0.1 | 440 | hardware: A40 against gh-04 |

A probe is admissible when it reached its own `stop_time`, its `dt_min_interior` equals
`ns.fixed_dt` to rel 1 × 10⁻⁹, its force CSV has no non-finite value, and no line of its log
matches the module's `ARENA_FAILURE_PATTERNS` (AMReX's out-of-memory abort text, exercised by a
fixture log). The full runs SHALL start only if `VAL_F_PROBE` and `MREF_F_PROBE` are both
admissible.

#### Scenario: The run table is data

- **GIVEN** a synthetic run table with a third kinematics at f\* = 1.2, a fourth grid, and
  `stop_time` 7.0 and 2.5
- **WHEN** the deck generator and the grader are run on it
- **THEN** they produce decks and per-kinematics triples for it without code changes
- **AND** `max_step` is 30800 for `stop_time` 7.0 and 11000 for 2.5
- **AND** with four grids, the triple is the three finest, in order, and the coarsest is reported
  only

#### Scenario: The committed max_step values

- **GIVEN** the run and probe tables
- **WHEN** `max_step` is computed from `stop_time` and `fixed_dt`
- **THEN** it is 35200 for 8.0, 9900 for 2.25, 4400 for 1.0 and 440 for 0.1

#### Scenario: A probe deck differs from its run's deck only in length

- **GIVEN** each committed probe deck and its run's deck
- **WHEN** both are parsed into key→value maps
- **THEN** they differ in `stop_time` and `max_step` only

#### Scenario: Probe admissibility

- **GIVEN** fixture probe logs and CSVs: one complete; one stopped short of its `stop_time`; one
  with an interior step of 1.25e-4; one with a NaN in the CSV; one with an arena allocation failure
- **WHEN** probe admissibility is checked
- **THEN** the first is admissible and each of the others is not, naming the reason

#### Scenario: No corpus name under the pilot directory

- **GIVEN** an injected list of paths and run names
- **WHEN** they are matched against `s\d+_f\d+_p\d+`
- **THEN** the committed list passes, and a list with `examples/mosquito_reference/decks/inputs.3d.s21_f100_p30`
  added fails, naming that path

### Requirement: Pilot decks are generated, checked, and use the decided box

`scripts/mosquito_reference.py decks` SHALL write the six run decks and three probe decks to
`examples/mosquito_reference/decks/inputs.3d.<name>` and a manifest
`examples/mosquito_reference/mref_manifest.json`. `decks --check` SHALL write nothing, and SHALL
exit non-zero, naming each differing, missing or orphan file, if the committed directory differs
from what `decks` would write. `--pilot-dir` SHALL select the directory, for tests.

Each deck SHALL be built from `examples/flapping_wing/inputs.3d.validation` (read, never written)
with exactly the keys of the requirement "Pilot run matrix" set: the eleven box keys, `amr.n_cell`,
`ns.vel_visc_coef`, `particle_inputs.kinematics_stroke_amp`,
`particle_inputs.kinematics_frequency`, `particle_inputs.kinematics_pitch_amp`, `ns.fixed_dt`,
`ns.cfl`, `max_step`, `stop_time`, `amr.plot_int`, `amr.check_int` and
`amrex.the_arena_init_size`. Any other override SHALL raise `UndeclaredKeyError` naming the key.
The manifest SHALL record, per deck, its sha256, kind (`run` or `probe`), kinematics, grid spacing,
ν\*, host class, `stop_time` and `max_step`, and at the top level the base deck's path and sha256,
the wing geometry file's path and sha256 (`wing_vertex`: `examples/flapping_wing/wing.vertex`,
which the decks name in `particle_inputs.geometry_file` and `launch` copies into the run
directory), and the image digest.

#### Scenario: Each deck sets exactly the declared keys, at the tabled values

- **GIVEN** each committed pilot deck and the base deck
- **WHEN** both are parsed into key→value maps
- **THEN** the keys whose values differ, or which the base lacks, are a subset of the declared set,
  and every declared key is present in the deck
- **AND** every value in the run and probe tables, and each kinematics key, equals the deck's

#### Scenario: An undeclared override is refused

- **GIVEN** a run table whose overrides include `amr.max_grid_size`
- **WHEN** the decks are rendered
- **THEN** `UndeclaredKeyError` is raised, naming `amr.max_grid_size`, and no file is written

#### Scenario: The decks pass the decided-box check and the deck table

- **GIVEN** the nine committed decks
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

#### Scenario: The committed decks match the generator

- **GIVEN** the committed `examples/mosquito_reference/`
- **WHEN** `decks --check` runs on it
- **THEN** it exits zero and writes nothing
- **AND** `decks --pilot-dir` on a temporary directory changes no tracked file outside it

### Requirement: The resolution outcome is decided by a pre-registered rule

The pilot's outcome SHALL be computed by the rule below from per-half-stroke force peaks.

**Half-strokes.** The stroke is φ = φ₀ sin(2πτ), with τ = t·f\* the phase in beats; mid-strokes fall
at τ ≡ 0 and ½ and reversals at τ ≡ ¼ and ¾. A half-stroke window runs from one reversal to the
next. The grader SHALL cut windows on the step index n = round(t/`ns.fixed_dt`), with
N = round(1/(f\*·`ns.fixed_dt`)) steps per beat: the half-stroke centred at τ = c holds the steps
with n in [round((c − ¼)·N), round((c + ¼)·N)). The graded half-strokes are those centred at
τ = 1.5 (φ falling) and τ = 2.0 (φ rising).

**Peaks.** For each kinematics, graded half-stroke, grid and component c ∈ {`normal`, `chord`}, the
grader SHALL drop duplicate t = 0 rows with `dataset.deduplicate_init_iter_rows`, reconstruct
body-frame coefficients with `reconstruct_wing_body_forces`, and take the maximum of `|CF_c|` in the
window, with its phase in beats. Each graded window SHALL hold every step index in its range, and
a repeated step index other than 0 (which `deduplicate_init_iter_rows` refuses) makes the run
inadmissible. The maximum, at step n in the window [lo, hi), SHALL be interior: with
m = ceil(`EDGE_MARGIN`·N) steps and `EDGE_MARGIN` = 0.02 of a beat, n − lo ≥ m and
(hi − 1) − n ≥ m. It SHALL pass the coarse, medium and fine
peaks to `wing_grid_convergence_3grid` with r = 2 and its default safety factor.

**Comparable, pass, fail.** Each of the four (half-stroke, component) pairs is graded. A pair is
**comparable** when, for both kinematics: every peak is interior; `wing_grid_convergence_3grid`
returns without `ValueError`; the triple is strictly monotone (two equal values are not); the
observed order is finite and within [`P_OBS_MIN` = 0.5, `P_OBS_MAX` = 3], both ends included; and
the peak phase moves by at most `MAX_PHASE_SHIFT` = 0.05 of a beat between the medium and fine
grids. A comparable pair **passes** when `gci_fine(mref) ≤ max(gci_fine(val), GCI_FLOOR)`, with
`GCI_FLOOR = 0.05`, and **fails** otherwise.

The outcome SHALL be the first that applies:

1. `NOT_GRADED` when any run is missing, its record is refused, or it is inadmissible, naming each
   such run and the reason;
2. `LESS_RESOLVED_THAN_VAL` when a pair fails, naming the failing pairs only;
3. `INCONCLUSIVE` when a pair is not comparable, naming it and the reason;
4. `AS_RESOLVED_AS_VAL` otherwise.

A run SHALL be admissible only if its record is accepted, it reached its `stop_time`, its force CSV
has no non-finite value, and its `dt_min_interior` (every step except the final step, which the
solver clamps onto `stop_time`, as `boundary_pilot_report.parse_run_log` defines it) equals
`ns.fixed_dt` to rel 1 × 10⁻⁹.

The outcome function SHALL take one mapping holding, per run, the graded peaks, their phases and
admissibility, and the diagnostics of the requirement "Reported diagnostics do not enter the
outcome". The report SHALL serialise through `boundary_pilot_report.write_json` with every
non-finite value written as `null`, and the decision block SHALL render `null` as "n/a".

#### Scenario: Known-answer triples give each outcome

- **GIVEN** synthetic peak triples for both kinematics in both graded half-strokes
- **WHEN** the outcome rule is applied
- **THEN**:
  - monotone triples with `gci_fine(mref)` below `gci_fine(val)` for all four pairs give
    `AS_RESOLVED_AS_VAL`;
  - `gci_fine(mref) = 0.04` against `gci_fine(val) = 0.01` passes through the floor;
  - `gci_fine(mref) = 0.30` against `gci_fine(val) = 0.20` for `chord` in the τ = 2.0 half-stroke
    only gives `LESS_RESOLVED_THAN_VAL`, naming that pair and no other;
  - a non-monotone `mref` triple for one pair, with the others passing, gives `INCONCLUSIVE`;
  - a non-monotone `val` triple gives `INCONCLUSIVE`;
  - a triple whose medium and fine values are equal gives `INCONCLUSIVE`;
  - a monotone triple with p_obs ≤ 0, with p_obs = 0.4, and with p_obs = 3.5 each give
    `INCONCLUSIVE`; the triple (1.0, 1.5, 1.5625), whose p_obs is exactly 3.0, is comparable;
    the comparability predicate called directly accepts p_obs = 0.5 and rejects 0.4999 (no float
    triple gives exactly 0.5 through the grader);
  - |cf_fine| at the grader's floor (a `ValueError`) gives `INCONCLUSIVE`, not an exception;
  - a medium-to-fine phase shift of 0.06 of a beat gives `INCONCLUSIVE`;
  - a failing pair and a non-comparable one together give `LESS_RESOLVED_THAN_VAL`
- **AND** the triple (1.0, 1.1, 1.125) gives `gci_fine` 0.0092593 to rel 1 × 10⁻⁵

#### Scenario: Equality at the threshold passes

- **GIVEN** `gci_fine(mref)` exactly equal to `max(gci_fine(val), GCI_FLOOR)`
- **WHEN** the outcome rule is applied
- **THEN** the pair passes

#### Scenario: The grader is called as registered

- **GIVEN** a spy patched in at `mosquito_reference.wing_grid_convergence_3grid`
- **WHEN** the report is computed from fixture runs
- **THEN** it is called 16 times (2 kinematics × 4 pairs for the graded half-strokes, and the same
  for the beat-1 half-strokes the report gives), each with the coarse, medium and fine peaks in that
  order and r = 2.0, and without a safety-factor argument

#### Scenario: Half-stroke windows and peaks

- **GIVEN** synthetic force CSVs at `fixed_dt` 2.5e-4, with duplicate t = 0 rows
- **WHEN** the half-stroke peaks are taken
- **THEN**:
  - the window centred at τ = 1.5 holds steps 5000 to 6999 and the one at τ = 2.0 holds steps 7000
    to 8999;
  - a peak whose largest excursion is negative is taken with the sign removed;
  - two near-equal peaks, one in each half-stroke, are each found in their own window, whichever is
    larger;
  - with m = 80, a maximum at n − lo = 79 or at (hi − 1) − n = 79 is not interior and makes its
    pair not comparable, and one at 80 on either side is interior;
  - a CSV with `ns.init_iter` duplicate t = 0 rows is graded, and the rows passed to
    `reconstruct_wing_body_forces` (seen by a spy) have unique step indices;
  - a CSV with a repeated step index 5500 makes the run inadmissible, naming the step;
  - a CSV missing step 6000 makes the run inadmissible, naming the window

#### Scenario: Frame and force reference

- **GIVEN** a synthetic on-wing force that is a constant F along the wing normal, rotated into the
  lab frame by the `mref` kinematics
- **WHEN** it is graded as `mref` and as `val`
- **THEN** as `mref` |CF_normal| is F/18.595 to rel 1 × 10⁻⁴ and |CF_chord| ≤ 1 × 10⁻¹² · F, and
  as `val` the normalisation is the validated force reference (200.27) and |CF_normal| differs
  from F/18.595 by more than a factor of 5 at every step

#### Scenario: An inadmissible or missing run blocks grading

- **GIVEN** fixture sets in which `MREF_F` stopped short of its `stop_time`; `VAL_F`'s force CSV
  holds a NaN; `VAL_F`'s run log shows an interior step of 1.25e-4; `VAL_M`'s record is absent; and
  `MREF_C`'s record is refused
- **WHEN** the grader runs on each
- **THEN** the outcome is `NOT_GRADED`, naming the run and the reason, and no GCI is reported as an
  outcome
- **AND** a set whose only short step is the final clamped step (0.0002499999990) is admissible

#### Scenario: A NaN report serialises and renders

- **GIVEN** an `INCONCLUSIVE` report whose GCI values include NaN
- **WHEN** it is written and the decision block is rendered
- **THEN** the JSON holds `null` there, and the block shows "n/a"

### Requirement: Reported diagnostics do not enter the outcome

The report SHALL give, without gating:

- per pair: both `gci_fine` values, the ratio gci(mref)/max(gci(val), GCI_FLOOR), p_obs, and the
  peak phase per grid;
- the same for the beat-1 half-strokes centred at τ = 0.5 and 1.0;
- mean and RMS |CF| per run over [1.25, 2.25), and the distance D between successive grids' series
  over that window (`boundary_pilot.distance`, called with the window's rows as the single frame
  of each list and `beat` = 2, so no start-up rows are dropped);
- for the coarse and medium runs: |peak(late) − peak(graded)|/peak(late) per pair, flagged when it
  exceeds that pair's `gci_fine`, where the late half-strokes are the run's last two complete
  half-strokes, paired by stroke direction (τ = 7.5 with 1.5, φ falling; τ = 7.0 with 2.0, φ rising,
  for an 8-beat run at f\* = 1), and "n/a" when a run has no complete late half-stroke of that
  direction after the graded ones; and the beat-to-beat D over the run's beats;
- for `val`, the T3c-window values (each series truncated to t < 1/f\*, then
  `wing_grid_convergence_from_body_forces` with its default window) and T3c's own half-stroke
  centred at τ = 0.5 graded by this pilot's rule, beside T3c's published `gci_fine`;
- the Stokes layer √(2ν\*/(2πf\*)) and the convective layer c̄/√Re_L in cells at each grid
  spacing, for each kinematics;
- measured seconds per step, peak GPU memory if the run log gives it, and wall time per run;
- the hardware check: each coefficient's D between `VAL_C_PROBE` on the A40 and the gh-04 `VAL_C`
  rows with t < 0.1 (steps 0–399), with `boundary_pilot.distance` called with those rows as the
  single frame and `beat` = 1, which drops phase < `boundary_pilot.PHASE_START`.

The outcome rule SHALL NOT read any of these values.

#### Scenario: The outcome ignores the diagnostics

- **GIVEN** a fixture outcome mapping, and the list of diagnostic fields taken from this requirement
  (not from the module)
- **WHEN** each diagnostic field in the mapping is replaced in turn by NaN, 0, 1 × 10⁹ and −1, and
  the outcome is recomputed
- **THEN** it is unchanged every time

#### Scenario: Layer cells known answers

- **GIVEN** the two kinematics and the three grid spacings
- **WHEN** the layer diagnostics are computed
- **THEN** the Stokes layer is 0.75, 1.50 and 3.01 cells for `mref` and 1.53, 3.06 and 6.12 for
  `val`, and the convective layer is 0.75, 1.49 and 2.99 for `mref` and 0.84, 1.68 and 3.36 for
  `val`, each to ±0.01

### Requirement: Pilot runs carry provenance and pins

Each run and probe SHALL be launched by `scripts/mosquito_reference.py launch` from a clean checkout
of one commit on `origin/main`, writing its run directory outside the checkout; `launch` SHALL
record that commit in `launch.json`. `launch` SHALL refuse a run directory that is not empty, a
deck whose sha256 differs from the manifest's, and a full run unless every probe of
`launch_gate_probes()` (the probes of each kinematics' finest run: `VAL_F_PROBE`, `MREF_F_PROBE`)
has an accepted record and a force CSV matching it, and is admissible. Its record, `examples/mosquito_reference/records/<name>.json`,
SHALL hold: the name, kind (`run` or `probe`), kinematics, grid spacing, deck path and sha256, image
digest, IAMReX label, command, GPU model, host, wall time, steps, seconds per step, `dt_min` and
`dt_min_interior`, the arena-failure log lines, the sha256 of the run directory's `wing.vertex`
after the run, what `run_one_config` observed on the cluster (`run_metadata`: the solver's deck
sha256, the image, the status and the GPUs; null on gh-04) and its `orchestration`, the force
CSV's and run log's sha256, the start commit, launch and record times,
`python_minor`, `gated_sha256` (of `PREREGISTRATION.md` and `mosquito_reference.py`), and
`dependency_sha256`, computed by `boundary_pilot_report.dependency_hashes` with the module's own
`PINNED_FUNCTIONS`, `PINNED_CLASSES` and `PINNED_CONSTANTS`. Records SHALL be made under CI's Python
minor version, because `dependency_sha256` hashes `ast.dump`, which differs between minors.

`mosquito_reference_report.closure_problems_for(gated_module, functions, classes, constants)`
SHALL report every `mosquito_cfd` function, class or constant that the gated module or a pinned
definition uses and that is neither pinned nor in the gated module, reusing
`boundary_pilot_report.references` and `_find_definition`. A test SHALL require it to report
nothing for this module.

The report SHALL refuse a record, naming the record and the field or definition, when it is not a
JSON object, its deck sha256 is not in the manifest, a required field is missing or has the wrong
type, its `command` is not a non-empty list of non-blank strings or a non-blank string, its
`arena_failures` holds a value that is not a string, its name, kind, kinematics, grid
spacing or deck path is not its deck's, its GPU model does not name its host class's GPU as a
whole word, its `wing.vertex` is not the manifest's, a cluster record has no `run_metadata` or one
whose status is not `completed`, whose deck sha256 is not the record's, whose image digest is not
the manifest's, or whose GPUs are not a non-empty list of names that each name its host class's
GPU, a cluster record with an empty `orchestration`, a gh-04 record has a
`run_metadata` or `orchestration`, its `python_minor`
differs from the running interpreter's, or its gated or dependency hashes differ from the current
tree's, unless
`examples/mosquito_reference/deviations.json` lists that change with its old and new sha256, a
reason and a PR. A malformed `deviations.json` SHALL be an error naming the entry. A refused record
makes its run missing for the outcome. With `--raw-dir`, the report SHALL read a run's force CSV
only when its sha256 is the record's `force_csv_sha256` and it parses with numeric `iStep`,
`time`, `Fx`, `Fy` and `Fz` columns (a header with no rows is read as a run with no steps),
refusing the record otherwise; `record` refuses such a CSV the same way. A `mref_forces.csv`
that does not parse or whose columns are not the table's SHALL be an error naming the file. The
functions that decide which records, rows and runs reach the outcome rule (the record checks, the
raw-CSV binding, the force table and its reader, and `select_runs`, from records, refusals and
table to the run entries) SHALL be among the module's pins. The CLI, the report's assembly
(`build_report`, `outcome_mapping`) and the launch gate's composition (`probe_gate_problems`),
which pass these functions their inputs, are not pinned.

#### Scenario: The closure check matches the boundary pilot's

- **GIVEN** `boundary_pilot_report.closure_problems`
- **WHEN** `closure_problems_for` runs on `mosquito_cfd.benchmarks.boundary_pilot` with the
  boundary pilot's committed pins, and again with each single pin removed in turn
- **THEN** each result equals `closure_problems()`'s for the same pins
- **AND** removing `wing_convergence:wing_grid_convergence_3grid` from this module's pins makes
  `closure_problems_for` name it

#### Scenario: A changed pinned definition is detected

- **GIVEN** fixture records made at the current tree, and a copy of the tree with the body of one
  pinned function changed
- **WHEN** the report checks the records against that copy
- **THEN** it refuses them, naming the function, and accepts them again once `deviations.json`
  lists the change

#### Scenario: Each refusal names its cause

- **GIVEN** fixture records with an unknown deck sha256; with each required field removed in turn;
  with a changed `gated_sha256`; with a `python_minor` other than the interpreter's; and a
  `deviations.json` entry lacking its PR
- **WHEN** the report checks them
- **THEN** each is refused or is an error naming the record and the field or the entry

#### Scenario: Launch refuses an unsafe start and accepts a safe one

- **GIVEN** an injected `runner` and `is_ancestor` (no git history needed)
- **WHEN** `launch` runs with a dirty tree, with a HEAD not on `origin/main`, with a run directory
  inside the checkout, and with a clean tree on `origin/main` and a run directory outside it
- **THEN** the first three are refused with their reason and nothing is written, and the last writes
  `launch.json` holding the injected commit

#### Scenario: The full runs wait for the gate probes

- **GIVEN** records and force CSVs of `VAL_F_PROBE` and `MREF_F_PROBE`, both admissible
- **WHEN** a full run is launched without them, with `MREF_F_PROBE`'s record removed, with an arena
  failure in `VAL_F_PROBE`'s record, with `VAL_F_PROBE`'s CSV replaced by another, and with them
  unchanged
- **THEN** the first four are refused naming the probe and nothing is written, and the last writes
  `launch.json`

### Requirement: The pilot is isolated and frozen

The pilot's tooling SHALL write only under `examples/mosquito_reference/`. The change SHALL add only
its own module, report module, script and tests, files under `examples/mosquito_reference/`, and the
one `.gitattributes` line `examples/mosquito_reference/** eol=lf`, besides the documentation edits
its tasks list. It SHALL NOT edit any existing deck, corpus, run record, file under
`examples/boundary_pilot/`, `settling.py`, `boundary_pilot.py`, `boundary_pilot_report.py`,
`wing_convergence.py`, or any definition pinned by the boundary pilot or by
`add-production-box-settling`.

While `openspec/changes/add-mosquito-reference-point/` exists,
`examples/mosquito_reference/protected.json` SHALL map each file the pilot reads or reuses to its
git blob hash (`git ls-files -s`): `examples/flapping_wing/inputs.3d.validation`,
`examples/flapping_wing/wing.vertex`, the boundary pilot's records and decks that the design cites
(`examples/boundary_pilot/records/*.json`, `examples/boundary_pilot/decks/*`), and
`src/mosquito_cfd/force_surrogate/settling.py`, and `boundary_pilot.py`, `boundary_pilot_report.py`
and `wing_convergence.py` under `src/mosquito_cfd/benchmarks/`. The test SHALL hold these globs
itself, and SHALL require the JSON's key set
to equal `git ls-files` of them and each hash to match. That the change edits no existing deck,
corpus or run record is checked by /pre-merge-check on the PR's diff. From the merge of the PR that adds
`PREREGISTRATION.md` until the merge of the PR that adds the records, no commit to `main` SHALL
change `PREREGISTRATION.md`, `mosquito_reference.py`, or any definition the module pins, except
through an entry in `deviations.json`; /pre-merge-check checks this.

The decision SHALL be written to `examples/mosquito_reference/DECISION.md` as a generated block,
`<!-- mref-decision:start -->` to `<!-- mref-decision:end -->`, rendered from `mref_report.json` by
`scripts/mosquito_reference.py decision`, with `decision --check` failing on any difference. The
results PR SHALL commit the records, the report, `DECISION.md` and a reduced coefficient table, a
CSV, from which the report regenerates in CI. `DECISION.md` and the pilot's README SHALL NOT convert a deck
frequency to hertz.

#### Scenario: Protected files are untouched

- **GIVEN** `protected.json`, the test's globs and an injected `git ls-files -s` listing
- **WHEN** the listing is compared with `protected.json`
- **THEN** the committed listing matches
- **AND** a listing with one blob hash changed is reported, naming that file; a listing with one
  file added under a protected glob is reported, naming that file; and a `protected.json` with one
  key removed is reported, naming that file

#### Scenario: The decision block matches the report

- **GIVEN** the committed `mref_report.json` and `DECISION.md`
- **WHEN** `decision --check` runs, and again after one character of the block is changed
- **THEN** the first passes and the second fails, naming `DECISION.md`

#### Scenario: The committed results regenerate

- **GIVEN** the six committed run records, the three probe records and the reduced coefficient
  table, with `is_ancestor` injected
- **WHEN** the report is rebuilt in CI
- **THEN** every record is accepted, and the rebuilt report equals `mref_report.json`

#### Scenario: Pilot files are LF

- **GIVEN** `examples/mosquito_reference/LAUNCH` and `examples/mosquito_reference/records/x.log`,
  which no other `.gitattributes` rule matches
- **WHEN** `git check-attr eol` is asked for each
- **THEN** both answer `lf` (today both answer `unspecified`)
- **AND** no tracked file under the directory contains `\r`
