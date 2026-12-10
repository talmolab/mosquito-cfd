## ADDED Requirements

### Requirement: Pre-registered three-grid pilot at the mosquito reference point

Before any of its runs is launched, the pilot SHALL be pre-registered in
`examples/mosquito_reference/PREREGISTRATION.md`. The file SHALL state the runs, the quantities
graded, the outcome rule and its constants, and SHALL hold a constants block between the markers
`<!-- mref-constants:start -->` and `<!-- mref-constants:end -->`, one `NAME = value` per line.
The gated module `mosquito_cfd.benchmarks.mosquito_reference` SHALL hold the same constants, and a
test SHALL require the block and the module to agree in both directions (same names, equal
values).

The pilot SHALL be six runs: two kinematics × three grids.

- Kinematics `mref`: the reference point (`MOSQUITO_REF_PHI_AMP_DEG`, `MOSQUITO_REF_F_STAR`,
  `MOSQUITO_REF_PITCH_AMP_DEG`, `MOSQUITO_REF_NU_STAR`).
- Kinematics `val`: the validated point (`VALIDATED_PHI_AMP_DEG`, `VALIDATED_F_STAR`,
  `VALIDATED_PITCH_AMP_DEG`, `VALIDATED_NU_STAR`), the paired control.
- Grids: the decided box of the requirement "Decided boundary model" (`coordinate-convention`) at
  dx = 0.125, 0.0625 and 0.03125 (`amr.n_cell` 64 96 64, 128 192 128 and 256 384 256), refinement
  ratio r = 2.

Every run SHALL use `ns.fixed_dt = 0.0005` and `ns.cfl = 0.6`. The coarse and medium runs SHALL
cover `N_BEATS_LONG = 8` beats and the fine runs `N_BEATS_FINE = 2`; the graded quantities use
beats 1 and 2 only, which are the same in a longer run because the solver is deterministic for a
fixed deck and image. The coarse and medium runs SHALL be on gh-04 (RTX A5000, arena cap 12 GiB)
and the fine runs on the cluster (A40, arena cap 32 GiB), with the image digest of the boundary
pilot.

The run names SHALL be `MREF_C`, `MREF_M`, `MREF_F`, `VAL_C`, `VAL_M` and `VAL_F`. No run, deck or
file of the pilot SHALL use a corpus configuration name (`s…_f…_p…`).

#### Scenario: The block and the module agree

- **GIVEN** the committed `PREREGISTRATION.md` and the module
- **WHEN** the constants block is parsed
- **THEN** its names and values equal the module's, and a constant added to either side, removed
  from either side, or changed in value on either side fails the test, naming it

#### Scenario: The run table is data

- **GIVEN** a synthetic run table with a third kinematics and a fourth grid
- **WHEN** the deck generator and the grader are run on it
- **THEN** they produce decks and per-kinematics triples for it without code changes, so nothing
  hard-codes the six runs

### Requirement: Pilot decks are generated, checked, and use the decided box

`scripts/mosquito_reference.py decks` SHALL write the six decks to
`examples/mosquito_reference/decks/inputs.3d.<run>` and a manifest
`examples/mosquito_reference/mref_manifest.json`, and `decks --check` SHALL exit non-zero, naming
each differing file, if a committed deck or the manifest differs from what it would write.

Each deck SHALL be built from `examples/flapping_wing/inputs.3d.validation` (read, never written)
with exactly these keys set: the eleven keys of the `boundary-decided` block, `amr.n_cell`,
`ns.vel_visc_coef`, `particle_inputs.kinematics_stroke_amp`,
`particle_inputs.kinematics_frequency`, `particle_inputs.kinematics_pitch_amp`, `ns.fixed_dt`,
`ns.cfl`, `max_step`, `stop_time`, `amr.plot_int`, `amr.check_int` and
`amrex.the_arena_init_size`. Any other override SHALL raise `UndeclaredKeyError` naming the key.
The manifest SHALL record, per run, the deck's sha256, its kinematics, grid spacing, ν\*, host
class, beats and `max_step`, and at the top level the base deck's path and sha256 and the image
digest.

#### Scenario: Each deck sets exactly the declared keys

- **GIVEN** each committed pilot deck and the base deck
- **WHEN** both are parsed into key→value maps
- **THEN** the keys whose values differ, or which the base lacks, are a subset of the declared set,
  and every declared key is present in the deck
- **AND** `ns.vel_visc_coef` is `0.02774` in the three `MREF_*` decks and `0.115` in the three
  `VAL_*` decks

#### Scenario: The decks pass the decided-box check

- **GIVEN** the six committed decks
- **WHEN** the checker of the requirement "New flapping-wing decks use the decided box" runs on the
  repository
- **THEN** it reports no failure, and each pilot deck is classified as a new deck

#### Scenario: A stale deck is caught

- **GIVEN** a temporary copy of the pilot directory with one digit of one deck changed, and another
  with the manifest's base sha256 changed
- **WHEN** `decks --check` runs against each
- **THEN** it exits non-zero and names exactly the changed file

### Requirement: The resolution outcome is decided by a pre-registered rule

For each kinematics, beat b ∈ {1, 2} and component c ∈ {`normal`, `chord`}, the grader SHALL take
the peak body-frame `|CF_c|` within beat b (t from (b − 1)/f\* to b/f\*) of each grid's force CSV,
reconstructed by the existing `reconstruct_wing_body_forces` and `body_frame_overall_match` stack,
and SHALL pass the coarse, medium and fine values to the existing `wing_grid_convergence_3grid`
with r = 2 and its default safety factor.

Beat 2 is graded; beat 1, which carries the start-up, is reported only. For each component the
comparison at beat 2 is:

- **comparable** when both kinematics' triples are monotone and both `gci_fine` values are finite;
- **pass** when comparable and `gci_fine(mref) ≤ max(gci_fine(val), GCI_FLOOR)`, with
  `GCI_FLOOR = 0.05`;
- **fail** when comparable and not pass.

The outcome SHALL be:

- `RESOLVED` when both components pass;
- `UNDER_RESOLVED` when at least one component fails;
- `INCONCLUSIVE` otherwise (a triple is non-monotone or a `gci_fine` is not finite, and no
  component fails).

A run SHALL be admissible only if it reached its `stop_time`, its force CSV has no non-finite
value, and its realized interior time step equals `ns.fixed_dt` to rel 1 × 10⁻⁹ on every step
after the first. The outcome SHALL be `NOT_GRADED`, naming each inadmissible run and why, if any
run is inadmissible.

#### Scenario: Known-answer triples give each outcome

- **GIVEN** synthetic beat-2 peak triples for both kinematics
- **WHEN** the outcome rule is applied
- **THEN**:
  - monotone triples with `gci_fine(mref)` below `gci_fine(val)` for both components give
    `RESOLVED`;
  - `gci_fine(mref) = 0.04` against `gci_fine(val) = 0.01` passes through the floor;
  - `gci_fine(mref) = 0.30` against `gci_fine(val) = 0.20` for one component gives
    `UNDER_RESOLVED`, naming that component;
  - a non-monotone `mref` triple for one component, with the other passing, gives
    `INCONCLUSIVE`;
  - a failing component and a non-monotone one together give `UNDER_RESOLVED`

#### Scenario: Equality at the threshold passes

- **GIVEN** `gci_fine(mref)` exactly equal to `max(gci_fine(val), GCI_FLOOR)`
- **WHEN** the outcome rule is applied
- **THEN** the component passes

#### Scenario: An inadmissible run blocks grading

- **GIVEN** a fixture set in which `MREF_F` stopped short of its `stop_time`, and another in which
  `VAL_F`'s run log shows an interior step of half `ns.fixed_dt`
- **WHEN** the grader runs
- **THEN** the outcome is `NOT_GRADED`, naming the run and the reason, and no GCI is reported as
  an outcome

#### Scenario: Beats are cut on the deck frequency

- **GIVEN** a synthetic force CSV whose `|CF_normal|` peaks at a known time in each beat
- **WHEN** the per-beat peaks are taken
- **THEN** each beat's peak is the one inside that beat, and a peak exactly on a beat boundary
  belongs to the later beat

### Requirement: Reported diagnostics do not enter the outcome

The report SHALL give, without gating:

- beat 1's triples, observed order and `gci_fine`;
- the T3c-window values (`wing_grid_convergence_from_body_forces` with its default window) for
  `val`, beside T3c's published `gci_fine`, as a cross-check across boxes;
- the Stokes-layer thickness √(2ν\*/(2π f\*)) in cells at each grid spacing, for each kinematics;
- for the coarse and medium runs, the beat-to-beat distance over the 8 beats, computed with the
  same function as the boundary pilot's D, so that a later corpus can size its settling length;
- the measured seconds per step, peak GPU memory if the run log gives it, and the wall time of
  every run;
- a hardware check: a 400-step probe of the `VAL_C` deck on the cluster A40 against the first 400
  steps of the gh-04 `VAL_C` run, giving each coefficient's D (the boundary pilot's control C4
  measure), because the fine runs use another GPU than the coarse and medium runs.

The outcome rule SHALL NOT read any of these values.

#### Scenario: The outcome ignores the diagnostics

- **GIVEN** the fixture records and two reports built from them, one with every reported
  diagnostic replaced by NaN
- **WHEN** the outcome is computed for both
- **THEN** it is the same

### Requirement: Pilot runs carry provenance and pins

Each run SHALL be launched by `scripts/mosquito_reference.py launch` from a clean checkout of one
commit on `origin/main`, writing its run directory outside the checkout. Its record,
`examples/mosquito_reference/records/<run>.json`, SHALL hold: the run name, kinematics, grid
spacing, deck path and sha256, image digest, IAMReX label, command, GPU model, host, wall time,
steps, seconds per step, minimum and interior time steps, the force CSV's and run log's sha256,
the start commit, launch and record times, `gated_sha256` (of `PREREGISTRATION.md` and
`mosquito_reference.py`), and `dependency_sha256`, computed by
`boundary_pilot_report.dependency_hashes` with the module's own `PINNED_FUNCTIONS`,
`PINNED_CLASSES` and `PINNED_CONSTANTS`. A test SHALL run `boundary_pilot_report.closure_problems`
on the module and require it to report nothing.

A record whose deck sha256 is not in the manifest, whose gated or dependency hashes differ from
the current tree's, or which lacks a field SHALL be refused by the report, naming the record and
the field, unless `examples/mosquito_reference/deviations.json` lists that change with its old
and new sha256, a reason and a PR.

#### Scenario: A changed pinned definition is detected

- **GIVEN** fixture records made at the current tree, and a copy of the tree with the body of one
  pinned function changed
- **WHEN** the report checks the records against that copy
- **THEN** it refuses them, naming the function, and accepts them again once `deviations.json`
  lists the change

### Requirement: The pilot is isolated and frozen

The pilot SHALL write only under `examples/mosquito_reference/` and its own module, scripts and
tests. It SHALL NOT edit any existing deck, corpus, run record, `settling.py`, `boundary_pilot.py`,
`boundary_pilot_report.py`, `wing_convergence.py`, or any definition pinned by the boundary pilot
or by `add-production-box-settling`.

From the merge of the PR that adds `PREREGISTRATION.md` until the merge of the PR that adds the
records, no commit to `main` SHALL change `PREREGISTRATION.md`, `mosquito_reference.py`, or any
definition the module pins, except through an entry in `deviations.json`.

The decision SHALL be written to `examples/mosquito_reference/DECISION.md` as a generated block,
`<!-- mref-decision:start -->` to `<!-- mref-decision:end -->`, rendered from
`mref_report.json` by `scripts/mosquito_reference.py decision`, with `decision --check` failing on
any difference.

#### Scenario: Protected files are untouched

- **GIVEN** the change's diff against its base
- **WHEN** the paths are listed
- **THEN** none is an existing deck under `examples/`, a file under `examples/prelim_sweep*/`,
  `examples/settling_check/` or `examples/boundary_pilot/`, a `run_metadata*.json`, or one of the
  modules named above

#### Scenario: The decision block matches the report

- **GIVEN** the committed `mref_report.json` and `DECISION.md`
- **WHEN** `decision --check` runs, and again after one character of the block is changed
- **THEN** the first passes and the second fails, naming `DECISION.md`
