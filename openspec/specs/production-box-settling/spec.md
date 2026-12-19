# production-box-settling Specification

## Purpose
The pre-registered coarse study of whether flapping-wing runs settle in the decided production
box, and whether that box stays within tolerance of the far field: its runs, records, report,
freeze and decision (#204, #192). The study ended `stop_not_settled`.

## Requirements
### Requirement: Study run set

`src/mosquito_cfd/benchmarks/production_settling.py` SHALL define the study's runs as a table of
rows (run, box, kinematics, base deck, role, frames per beat, settle beats, host, C5 reference).
The roles are `production`, `reference`, `reference_2`, `reference_3`, `noise` and `probe`.
**Settle beats** is the number of leading beats over which the run's own settling is judged
(requirement "Study beats and admissibility"); it is below `STUDY_BEATS` only for a far-field run
whose box floor the wake is expected to reach before `STUDY_BEATS` (design D2). For this study the
table SHALL contain exactly these rows:

| run | box | kinematics | role | frames | settle beats | host | C5 reference |
|---|---|---|---|---|---|---|---|
| `P_s35` | `production` | `s35_f085_p30` | `production` | 20 | 16 | `a5000` | none |
| `P_s45` | `production` | `s45_f100_p30` | `production` | 20 | 16 | `a5000` | none |
| `P_s55` | `production` | `s55_f115_p30` | `production` | 20 | 16 | `a5000` | `CONFIRM_s55` |
| `R_s35` | `R` | `s35_f085_p30` | `reference` | 2 | 16 | `a5000` | none |
| `R_s45` | `R` | `s45_f100_p30` | `reference` | 2 | 16 | `a5000` | none |
| `R_s55` | `R` | `s55_f115_p30` | `reference` | 2 | 16 | `a5000` | `R_s55` |
| `R2_s35` | `R2` | `s35_f085_p30` | `reference_2` | 2 | 16 | `a5000` | none |
| `R2_s45` | `R2` | `s45_f100_p30` | `reference_2` | 2 | 13 | `a5000` | none |
| `R2_s55` | `R2` | `s55_f115_p30` | `reference_2` | 2 | 16 | `a5000` | `R2_s55` |
| `R3_s55` | `R3` | `s55_f115_p30` | `reference_3` | 2 | 16 | `a40` | `R3_s55` |
| `C3_s55` | `production` | `s55_f115_p30` | `noise` | 20 | 16 | `a5000` | none |
| `probe_P_s55` | `production` | `s55_f115_p30` | `probe` | 20 | 16 | `a5000` | `CONFIRM_s55` |

Each base deck SHALL be `examples/prelim_sweep/inputs/inputs.3d.<kinematics>`. The `production`
box SHALL equal the `boundary-decided` block of the coordinate-convention requirement "Decided
boundary model" with `amr.n_cell = 64 96 64`. `R`, `R2` and `R3` SHALL be the objects of
`boundary_pilot.BOXES`. The probe SHALL use the `P_s55` deck with the command-line override
`max_step=400` and no other override.

Every run SHALL use the study image
`ghcr.io/talmolab/mosquito-cfd@sha256:bdfbc990f31b446b691126ca6453e816974d00ae5749f2f377d6d55a40f90271`,
whose IAMReX label equals the IAMReX commit of `docker/build-args.env`.

Every analysis function SHALL take the run table as an argument and SHALL select runs by role and
kinematics, never by run name. A run table SHALL be refused, naming the problem, when it has:
- other than exactly one `noise` row, or a `noise` kinematics without a `production` row;
- settle beats that are not a whole number from `settling.MIN_BEATS` to `STUDY_BEATS`, or below
  `STUDY_BEATS` on a row that is not a far-field run (a kinematics' `reference_3` run, else its
  `reference_2` run, else its `reference` run; computed from the table);
- more than one `reference_3` row;
- a `production` kinematics without a `reference` row;
- a `reference_3` kinematics without a `reference_2` row;
- a `reference_2` kinematics without a `reference` row (d1 needs it);
- two rows with the same role and kinematics;
- a run name that is not letters, digits and `_`, or two run names equal when case is ignored
  (each name becomes a file name, and a Windows checkout ignores case);
- a box that is not its role's (`production`, `noise` and `probe` in `production`; `reference`,
  `reference_2` and `reference_3` in `R`, `R2` and `R3`);
- frames that are not a whole number of at least 1;
- a `probe` kinematics without a `production` row, probe overrides other than `max_step=400`, or
  overrides on a row that is not the probe.

Roles are selected through one function that refuses an unknown role.

#### Scenario: The run table and boxes

- **WHEN** the module's run table is read
- **THEN** it has exactly the twelve rows above
- **AND** the production box's extents, periodicity and codes equal the parsed `boundary-decided`
  block, its `amr.n_cell` is 64 96 64, and the `R`, `R2` and `R3` rows use the pilot's box objects

#### Scenario: A synthetic run table

- **WHEN** the analysis runs on a synthetic table that:
  - uses run names `A_*`, `B_*` and `C_*`;
  - has three non-corpus kinematics: one with every reference role, listed last; one with
    `reference` and `reference_2`; one with `reference` only;
  - is run while the module's own run table is replaced by an object that raises on any access
- **THEN** it completes
- **AND** K comes from the kinematics with the `reference_3` row
- **AND** the third kinematics gets the larger ε\* of the other two

#### Scenario: No configuration literals

- **WHEN** every string and number literal of `production_settling.py` and
  `production_settling_report.py` (including the parts of f-strings) outside the run-table
  assignment and outside docstrings is listed
- **THEN** no string contains a run name of the table, `s35`, `s45` or `s55`, and no float is
  0.85 or 1.15
- **AND** the scan fails on a copy of the module with a module-level alias such as
  `_K = "s55_f115_p30"` added (positive control)

#### Scenario: Malformed run tables are refused

- **WHEN** a table has two `reference_3` rows, zero `noise` rows, two `noise` rows, a `noise`
  kinematics without a `production` row, a `production` kinematics without a `reference`, a
  `reference_3` kinematics without a `reference_2`, a `reference_2` kinematics without a
  `reference`, two rows of the same role and kinematics,
  settle beats of 4 or 17, or settle beats of 13 on a `production` row or on `R2_s55` (not a
  far-field run, since its kinematics has a `reference_3` row)
- **THEN** each is refused, naming the problem
- **AND** settle beats of 5 and of 16 on a far-field row are accepted

### Requirement: Study decks differ from their base only in declared keys

The study SHALL render each deck from its base deck. A deck SHALL differ from its base only in:
`geometry.prob_lo`, `geometry.prob_hi`, `geometry.is_periodic`, `amr.n_cell`, `ns.lo_bc`,
`ns.hi_bc`, `max_step`, `stop_time`, `amr.plot_int`, `amr.plot_per`, `amr.derive_plot_vars`,
`amr.check_int`, `amrex.the_arena_init_size`, and, for the `noise` run only, `amr.max_grid_size`.
The renderer SHALL raise on any other key, naming it.

The values SHALL be:
- `stop_time = STUDY_BEATS / f*`, with f\* read from the base deck;
- `max_step = ceil(round(STEP_HEADROOM · stop_time / 5e-4, 9))`, which is 41,412 for `s35`,
  35,200 for `s45` and 30,609 for `s55`;
- `amr.plot_int = -1`, `amr.plot_per = 1 / (frames · f*)`, `amr.derive_plot_vars = avg_pressure`,
  `amr.check_int = -1`;
- `amrex.the_arena_init_size` 34359738368 for an `a40` run, 12884901888 otherwise;
- `amr.max_grid_size = C3_MAX_GRID_SIZE` for the `noise` run.

Where decks go:
- `production` and `noise` decks go in `examples/production_settling/decks/`;
- the `reference*` decks go in `examples/production_settling/reference/`;
- `study_manifest.json` goes in `examples/production_settling/`.

The decks under `reference/`, at any depth, SHALL be exactly those of the run-table rows whose
role starts with `reference`, and the decks under `decks/`, at any depth, exactly those of the
`production` and `noise` rows; each sits directly in its directory. `reference/` is exempt from the decided-box deck rule (list 2 of
`coordinate-convention`), so this check is what keeps a production deck out of it.

Decks and manifest SHALL be LF and SHALL regenerate byte for byte. `decks --check` SHALL exit
non-zero on a changed, missing or extra file. Every deck SHALL pass `boundary_pilot.gate`. The
manifest SHALL record, for each deck: its sha256; its base deck's path and sha256; its gate
margins; `max_step`, `stop_time` and frames.

The manifest's `protected_files` section (requirement "Files the study reads are unchanged") SHALL
be written only by `protected --init`, which SHALL refuse when the committed manifest already
holds the section. `decks` SHALL copy that section from the committed manifest and SHALL NOT
recompute any protected hash.

#### Scenario: Only declared keys differ

- **WHEN** each committed deck and its base are parsed and their differing keys listed
- **THEN** the list is a subset of the declared set, with `amr.max_grid_size` only for `C3_s55`
- **AND** `max_step` and `amr.plot_per` have the values above, and the arena is 34359738368 for
  `R3_s55` only
- **AND** each manifest sha256 equals the bytes of its deck and of its base

#### Scenario: f* comes from the base deck

- **WHEN** a deck is rendered from a temporary base deck whose f\* is 0.9
- **THEN** its `stop_time` is 16 / 0.9

#### Scenario: An undeclared key is refused

- **WHEN** the renderer is given an override of `ns.cfl`, of `particle_inputs.radius`, or of
  `amr.max_grid_size` for a run that is not the `noise` run
- **THEN** it raises, naming the key

#### Scenario: Regeneration is byte-identical and LF

- **WHEN** `decks --check` runs on the committed files, then on temporary copies with one byte
  changed, one deck removed, and one extra file added
- **THEN** the first passes with no file containing `\r`, and each of the others exits non-zero

#### Scenario: Decks are in their directory

- **WHEN** `decks --check` runs on a temporary copy in which one `production` deck is placed
  under `reference/` instead of `decks/`, and on one in which a `reference` deck is placed
  under `decks/`
- **THEN** each exits non-zero, naming the deck and its directory
- **AND** an extra deck added under `reference/` is refused the same way, and so is a
  `production` deck placed in a subdirectory of `reference/` (such as `reference/sub/`)

#### Scenario: decks never recomputes protected hashes

- **WHEN** a protected file is changed in a temporary tree and `decks` then writes the manifest
- **THEN** the manifest's `protected_files` still holds the old sha256, so the protected-files
  check fails on the changed file
- **AND** `protected --init` on a manifest that already holds `protected_files` is refused

#### Scenario: Decks match the pilot's runs except in declared output keys

- **WHEN** the `P_s55`, `R_s55`, `R2_s55` and `R3_s55` decks are compared with the pilot's
  `CONFIRM_s55`, `R_s55`, `R2_s55` and `R3_s55` decks
- **THEN** they differ in no key other than `max_step`, `stop_time`, `amr.plot_per` and
  `amr.derive_plot_vars`

### Requirement: Cluster workflow for the R3 run

`examples/production_settling/cluster/R3_s55.yaml` SHALL be a complete Argo Workflow that runs the
`R3_s55` deck in the study image. It SHALL set:
- the image by digest;
- `priorityClassName: high`;
- one GPU and no node selector: every GPU of the lab's Run:ai cluster is an A40, and
  the pilot's R3 ran this way;
- `activeDeadlineSeconds` equal to `R3_WINDOW_HOURS`;
- the retry `maxDuration` equal to `R3_RETRY_HOURS`, which equals `R3_WINDOW_HOURS`: Argo
  measures it from the first attempt's start and ends the running attempt when it passes, so a
  shorter value can end a run that would have finished inside the window.

`cluster/argo/README.md` SHALL point to it.

#### Scenario: The workflow's values

- **WHEN** the workflow file is parsed
- **THEN** its image is the study image's digest, its deck path is the `R3_s55` deck, its
  `priorityClassName` is `high`, it requests one GPU and sets no node selector, and
  its deadline is 60 h and its retry `maxDuration` 60 h
- **AND** `priorityClassName` and the GPU request are in the template that runs the container,
  `activeDeadlineSeconds` is in the workflow `spec`, `maxDuration` is under the run template's
  `retryStrategy.backoff`, and the container's `--input-file` and `--max-step` arguments take the
  workflow parameters checked above
- **AND** the deck it names carries the 32 GiB arena

### Requirement: Pre-registered study constants

These constants SHALL have equal values in `production_settling.py`, the `study-constants` block
of `examples/production_settling/PREREGISTRATION.md`, and this requirement:

| constant | value |
|---|---|
| `STUDY_BEATS` | 16 |
| `PRODUCTION_FRAMES` | 20 |
| `REFERENCE_FRAMES` | 2 |
| `C5_BEATS` | 4 |
| `PROBE_STEPS` | 400 |
| `C3_MAX_GRID_SIZE` | 16 |
| `SETTLING_CUT_BEATS` | 8 |
| `SENSITIVITY_K` | 1.6, 3, 6 |
| `K_FLOOR_BORROWED` | 3 |
| `R3_WINDOW_HOURS` | 60 |
| `R3_RETRY_HOURS` | 60 |

The thresholds and error constants SHALL be imported from `boundary_pilot` (`TAU_FORCE`,
`TAU_MOMENT`, `K_MIN`, `K_MAX`, `REFERENCE_FRACTION`, `PHASE_START`, `STEP_HEADROOM`) and the
settling constants from `src/mosquito_cfd/force_surrogate/settling.py`, not redefined. The run
table in `PREREGISTRATION.md` SHALL equal the module's.

#### Scenario: Constants agree

- **WHEN** the constants and the run table are read from the three sources
- **THEN** each yields every name with equal values, and the run tables are equal
- **AND** the test fails if one value is edited in one place only, if an element of
  `SENSITIVITY_K` is dropped or reordered in one place, if a name is missing from any place, or
  if a parse finds zero rows
- **AND** the module assigns none of the imported names

### Requirement: Study beats and admissibility

For each run the study SHALL do these steps in order:
1. build coefficients with `boundary_pilot.coefficient_frame`;
2. apply `settling.drop_clamped_rows` (dt = 5e-4, `stop_time = STUDY_BEATS / f*`) and
   `settling._split_beats`, which has no beat cap;
3. keep the first `STUDY_BEATS` complete beats.

A run SHALL be admissible when it has at least `STUDY_BEATS` complete beats and every force value
is finite. A run SHALL be inadmissible, with the error as its reason, when any of these raises:
loading its record, building its coefficients, its timing check, or `settling.evaluate_run`. The
reason SHALL name the step and the exception type. A timing check that returns a value instead of
`None` SHALL count as failed, and an f\* that is not a finite positive number SHALL make the run
inadmissible. A `MemoryError` SHALL propagate: it is not a property of the run. Otherwise the
outcome SHALL NOT raise. A run's loaded record SHALL be kept whatever fails after it, so its C5
status can be read.

`settling.evaluate_run` SHALL be called with the run's `coefficient_frame` rows with
`wingbeat < S`, `frequency_fstar` = f\* read from the run's base deck, `dt = 5e-4` and
`stop_time = S / f*`, where S is the run's settle beats (the whole frame when S =
`STUDY_BEATS`). The 8-beat cut of the report SHALL do the same with S = `SETTLING_CUT_BEATS`.

A run is **settled** when `settling.decide_beat_count([settling.evaluate_run(run)])` does not
return `stop`. Its `N*_run` is the `RunVerdict.n_star`. `decide_beat_count`'s actions other than
`stop` are `regenerate` and `regenerate_needs_cost_approval`.

#### Scenario: Inadmissible runs

- **WHEN** the builder is given, in turn:
  - a frame with 15 complete beats;
  - a coefficient frame with one NaN, and one with one +inf;
  - a frame whose beat 6 is incomplete;
  - a run whose `coefficient_frame` raises;
  - a run for which `evaluate_run` raises;
  - a run whose record loader raises, and one whose timing check raises
- **THEN** each is marked inadmissible with its reason, without raising

#### Scenario: The clamped final row

- **WHEN** a 16-beat `s35` fixture (f\* 0.85, so the last step is clamped) has a large value in
  its clamped final row
- **THEN** the row is dropped, and beat 16's distances are unaffected

#### Scenario: Settle beats below the study length

- **WHEN** a far-field run with settle beats 13 is steady through beat 13 and changes by 5% of
  its peak per beat in beats 14–16, while its `production` run settles at 7
- **THEN** it is settled, with `evaluate_run` given the rows with `wingbeat < 13` and
  `stop_time = 13 / f*`
- **AND** with settle beats replaced by 16 it is not settled

### Requirement: Per-beat error budget

The study SHALL compute these distances per kinematics k, beat b ∈ 1..`STUDY_BEATS` and
coefficient c, each as `boundary_pilot.distance(run, reference, b, c)`, with the peak taken from the reference argument
unless stated:

| quantity | run | reference |
|---|---|---|
| `D_P(k, b, c)` | the `production` run of k | the `reference` run of k |
| `d1(k, b, c)` | the `reference_2` run of k | the `reference` run of k |
| `d2(b, c)` | the `reference_3` run | the `reference_2` run of its kinematics, with the peak of that kinematics' `reference` run |
| `D_noise(b, c)` | the `noise` run | the `production` run of its kinematics, applied to every k |

A distance whose run, reference or peak run is missing or inadmissible SHALL be +inf in every
cell, and the run SHALL be listed with its reason. A table without a `reference_3` row SHALL have
d2 = +inf in every cell.

ρ(b, c) SHALL be d1 / d2, with d1 of the `reference_3` kinematics. K(b, c) SHALL be the first
that applies:

| reason | condition | stored K |
|---|---|---|
| `unmeasurable` | d1, d2 or `D_noise` not finite, d2 = 0, or d2 ≤ 2 · `D_noise` | null |
| `not_monotone` | ρ ≤ 1 | null |
| `floored` | ρ / (ρ − 1) < `K_MIN` | `K_MIN` |
| `measured` | otherwise | ρ / (ρ − 1), no upper cap |

For a kinematics without a `reference_3` run, a non-null K SHALL be raised to at least
`K_FLOOR_BORROWED`; a null K SHALL stay null.

ε\*(k, b, c) for a kinematics with a `reference_2` run SHALL be:
- with K null and d1(k, b, c), d2(b, c) and `D_noise`(b, c) all finite,
  `boundary_pilot.error_budget(d1(k, b, c), d2(b, c), D_noise, K_MAX, "not_monotone")`. For a
  kinematics without a `reference_3` run this mixes its own d1 with the `reference_3`
  kinematics' d2;
- with K null and any of them not finite, +inf;
- with K not null and d1(k, b, c) or `D_noise` not finite, +inf (possible when K is borrowed);
- otherwise K · d1(k, b, c) + `D_noise`.

A cell with K null is a **fallback cell**, of kind `not_monotone` or `unmeasurable` after its
reason.

When the table has no `reference_3` row, nothing measures K: every cell of every kinematics SHALL
have reason `no_reference_3`, K null, ε\* +inf, and be a fallback cell of kind `unmeasurable`.

For a kinematics without a `reference_2` run, ε\* SHALL be the largest of the others' ε\* at
(b, c). It SHALL be +inf if any of them is not finite, whatever the order. The cell is a fallback
cell if any of the others' is, of kind `not_monotone` if any of the others' is of that kind.

#### Scenario: Distances over sixteen beats and their arguments

- **WHEN** `D_P` is computed for synthetic 16-beat frames where `P` equals `R` plus 0.01 in CF_z
  in beat 13 only, with R's CF_z peak 1 in every beat
- **THEN** it is 0.01 to within 1e-9 at (13, CF_z) and 0 elsewhere, and beat 1 drops rows with
  phase < `PHASE_START` while beat 13 does not
- **AND** with frames whose peaks differ (R 2, R2 1, R3 1, P 1, noise run 3), each of these
  changes the value: swapping the arguments of `D_P`, d1 or `D_noise`, or taking d2's peak from
  R2

#### Scenario: K and ε* known answers

- **WHEN** K and ε\* are computed for a kinematics with every reference role, with `D_noise` 0
  unless stated
- **THEN** each case gives the result below, to within 1e-12:

  | d1 | d2 | `D_noise` | reason | K | ε\* |
  |---|---|---|---|---|---|
  | 0.003 | 0.001 | 0 | `measured` | 1.5 | 0.0045 |
  | 0.006 | 0.002 | 0.0005 | `measured` | 1.5 | 0.0095 |
  | 0.0011 | 0.001 | 0 | `measured` | 11 | 0.0121 |
  | 0.01 | 0.001 | 0 | `floored` | 1.42 | 0.0142 |
  | 0.001 | 0.001 | 0 | `not_monotone` | null | 0.006 |
  | 0.003 | 0.001 | 0.0005 | `unmeasurable` | null | 0.0185 |
  | 0.0005 | 0.001 | 0.0005 | `unmeasurable` | null | 0.0035 |
  | 0.003 | NaN | 0 | `unmeasurable` | null | +inf |

- **AND** NaN and +inf, in turn, in each of d1, d2 and `D_noise` give reason `unmeasurable` and
  ε\* +inf
- **AND** a kinematics without a `reference_3` run, with d1 0.003 and K 1.5 from the
  `reference_3` kinematics, gets K 3 and ε\* 0.009; with K 11 from the `reference_3` kinematics
  (its d1 0.0011, d2 0.001) it gets K 11 and ε\* 0.033; with its own d1 NaN and K 1.5 borrowed it
  gets ε\* +inf
- **AND** the same kinematics, where the `reference_3` kinematics' K is null (d1 0.001,
  d2 0.001), keeps K null and gets ε\* = max(6 · 0.003, 0.003 + 0.001) = 0.018 from its own d1
  and that d2; a K of 3 (ε\* 0.009) fails the test
- **AND** a kinematics without a `reference_2` run takes s35's ε\* where it is larger and s55's
  where that is larger. A NaN in either source, in either argument order, gives +inf.
- **AND** when one source cell is `unmeasurable` and the other `not_monotone`, in either order,
  the cell is a `not_monotone` fallback cell. (Real distances cannot produce this, since every
  kinematics shares the `reference_3` kinematics' reason at (b, c); the test injects the source
  cells into the combining function.)

### Requirement: Study box verdict

The box verdict for k through beat B SHALL be taken over every (b, c) with b ≤ B, with the pilot's
thresholds τ_c (0.02 for forces and moments):
- `departs` when D_P − ε\* > τ_c at some (b, c) that is not a `not_monotone` fallback cell;
- otherwise `holds` when no cell is a fallback cell and D_P + ε\* ≤ τ_c at every (b, c);
- otherwise `inconclusive`.

A `not_monotone` cell has no bound on the reference error, so it can give neither `holds` nor
`departs`. An `unmeasurable` cell can give `departs` but not `holds`. A non-finite value SHALL
never give `holds` or `departs`. The pilot's labels map as `doesnt_matter` to `holds`, `matters`
to `departs`, and `inconclusive` to `inconclusive`. The gated verdict SHALL use B = N\*, that is
beats 1 to N\* inclusive; when N\* is null there is no gated verdict and its fields are null.

#### Scenario: Box verdict

- **WHEN** the verdict through B = 16 is computed with ε\* = 0.004 everywhere and `D_P` = 0.0159
  everywhere, then the same with one changed value at (16, CF_x) = 0.0241, at (1, CF_y) = 0.0241,
  and at (5, CF_mx) = 0.0161
- **THEN** it is `holds`, then `departs`, `departs` and `inconclusive`
- **AND** with the departure only at beat 16, the verdict through B = 9 is `holds`; with it only
  at beat 9, the verdict through B = 9 is `departs` and through B = 8 is `holds`
- **AND** a `not_monotone` cell with (d1, d2) = (0.001, 0.0012) gives `inconclusive` both with
  `D_P` = 0.005 and with `D_P` = 0.03
- **AND** an `unmeasurable` cell with (d1, d2, `D_noise`) = (0.003, 0.001, 0.0005), so
  ε\* = 0.0185, gives `inconclusive` with `D_P` = 0.001 and `departs` with `D_P` = 0.04
- **AND** a cell whose sources are one `unmeasurable` and one `not_monotone` cell gives
  `inconclusive` with `D_P` = 0.04
- **AND** a measured cell with (d1, d2) = (0.0011, 0.001), so K 11 and ε\* 0.0121, gives
  `inconclusive` with `D_P` = 0.01 (a K capped at `K_MAX` would give 0.0166 and `holds`)
- **AND** in each case that names one cell, `D_noise` is 0 unless stated and every other cell has
  `D_P` 0 and ε\* 0.004
- **AND** a NaN `D_P` or ε\*, or a +inf `D_P` with a finite ε\*, never gives `holds` or
  `departs`

### Requirement: Pre-registered study outcome

`production_settling.outcome` SHALL compute the verdicts itself from the distances and ε\*. It
SHALL return the first of these that applies:

| # | condition | outcome |
|---|---|---|
| 1 | for any run with a C5 reference, its record's C5 status is not `passed` | `control_failed` |
| 2 | any run other than the probe is missing, refused or inadmissible | `inadmissible` |
| 3 | `settling.decide_beat_count` over `settling.evaluate_run` of the `production` runs returns `stop` | `stop_not_settled` |
| 4 | some k has box verdict `departs` through N\* | `box_departs` |
| 5 | some k's far-field run is not settled, or settled with `N*_run` greater than N\* | `box_assisted` |
| 6 | some k has box verdict `inconclusive` through N\* | `box_inconclusive` |
| 7 | otherwise | `settled`, with N = N\* |

N\* is the beat count of `decide_beat_count` over the `production` runs. The **far-field run** of
k is its `reference_3` run if it has one, else its `reference_2` run if it has one, else its
`reference` run. The C5 status is read from the record (requirement "C5 control"); the outcome
does not read any raw CSV. The probe counts only through its C5 status. A run with a C5 reference
whose record is missing or refused has no C5 status, which is not `passed`.

`outcome` SHALL take, besides the run table, one state per run: present, missing or refused (with
the reason), admissible or not (with the reason), its C5 status where it has a C5 reference, its
coefficient beats, and its `RunVerdict` from the settle-beats evaluation. The `RunVerdict`s come
from an evaluator argument that defaults to `settling.evaluate_run`. The record loader of the
report builds these states.

The outcome SHALL carry:
- `decide_beat_count`'s action and reason over the `production` runs;
- N, or null;
- the box verdict per k through N\*, null when N\* is null;
- `N*_run` of every `production`, `reference`, `reference_2` and `reference_3` run, and, for each
  far-field run, `decide_beat_count([evaluate_run(run)])`'s action and reason.

`settled` SHALL NOT trigger any run or regeneration.

#### Scenario: Every outcome and the precedence

- **WHEN** `outcome` runs on each input of this table
- **THEN** it returns the outcome in the table:

  | input | outcome |
  |---|---|
  | each condition 1–6 alone | its own outcome |
  | C5 failed and a run inadmissible | `control_failed` |
  | a C5 reference CSV missing | `control_failed` |
  | an inadmissible probe alone | `settled` |
  | a failed probe C5 | `control_failed` |
  | no probe record | `control_failed` |
  | a refused probe record that stores `passed` | `control_failed` |
  | a refused `P_s55` record that stores `failed` | `control_failed` |
  | a run inadmissible and a settling `stop` | `inadmissible` |
  | a settling `stop` and a departing box | `stop_not_settled` |
  | `departs` and an unsettled far-field run | `box_departs` |
  | an unsettled far-field run and `inconclusive` | `box_assisted` |
  | N\* = 10, a kinematics whose `production` run settled at 7 and whose far-field run (R2) settled at 8 | not `box_assisted` |
  | N\* = 10, a far-field run settled at 11 | `box_assisted` |
  | N\* = 10, a far-field run settled at exactly 10 | not `box_assisted` |
  | a kinematics with R2 unsettled and R settled at 6, N\* = 10 | `box_assisted` (R2 is its far-field run) |
  | `R_s55` unsettled but `R3_s55` settled at or before N\* | not `box_assisted` |
  | a departure at beat 16 alone, N\* = 9 | `settled` |
  | a departure at beat 9 alone, N\* = 9 | `box_departs` |
  | `regenerate`, and separately `regenerate_needs_cost_approval`, with every verdict `holds` and every far-field run settled by N\* | `settled` with N |

- **AND** on the `settled` and `stop_not_settled` cases the carried fields have the expected
  values; on the `stop_not_settled` case N and every per-k verdict are null
- **AND** the rows that name `N*_run` values are built with an injected evaluator returning those
  `RunVerdict`s, and one further case runs the default `settling.evaluate_run` on synthetic
  frames end to end

### Requirement: C5 control

For each run with a C5 reference, `settling.compare_force_csv` SHALL compare the study run's CSV
(run) with the pilot run's rows (reference). The reference SHALL first pass through
`dataset.deduplicate_init_iter_rows`. The arguments SHALL be:
- `dt = 5e-4`;
- `run_stop_time = STUDY_BEATS / f*`;
- `reference_stop_time = C5_BEATS / f*`;
- `declared_steps = None` (n = every reference step left after the reference's clamped final row
  is dropped), or `PROBE_STEPS` for the probe.

The pass rule SHALL be `compare_force_csv`'s own. C5 SHALL run when the record is written
(`record`), with the reference CSV given by path, and the record SHALL store its status:
- `passed` or `failed`, by the pass rule;
- `reference_missing` when the reference CSV is not at the path;
- `reference_refused` when its sha256 differs from the pilot record's `force_csv_sha256`.

The record SHALL also store `n_compared`, the largest difference in print units, and the largest
difference as a fraction of the pass rule's tolerance, which is at most 1 exactly when C5 passes.
Each of the two is null when no value was compared or it is not finite (an exact-zero reference
value has no print unit). Its text SHALL name files without their directories. The probe's
record SHALL also state whether every printed Fx..Mz is equal over its steps. The report and the
outcome SHALL read the stored status and SHALL NOT need the reference CSVs, so the report
regenerates in CI without the share.

#### Scenario: C5 passes and fails

- **WHEN** C5 runs on a 16-beat run CSV and a 4-beat reference CSV that agree over the
  reference's steps, where the reference repeats its t = 0 row and has a large value in its
  clamped final row
- **THEN** it passes, with `n_compared` equal to the reference's rows left after de-duplication
  and the clamped-row drop (6,956 for the pilot's `CONFIRM_s55`)
- **AND** it fails when the reference is not de-duplicated first, or when `run_stop_time` and
  `reference_stop_time` are swapped
- **AND** in a row and column where 1.5 print units exceed 1e-9 times the column maximum, a change
  of 3 print units fails and 1.4 passes
- **AND** a reference CSV whose sha256 differs from the pilot record's gives status
  `reference_refused`, and a missing one `reference_missing`, each naming the run
- **AND** the probe compares 400 steps and reports exact equality only when every value is equal;
  a probe differing from its reference by 1 print unit in one value has status `passed` and
  exact equality false
- **AND** an outcome built from records alone, with no reference CSV present, reads each stored
  status

### Requirement: Study noise and timestep flags

`D_noise` SHALL come from the `noise` run (C3). Each record SHALL hold the dt observations of its
`run.log`. A non-finite dt anywhere in the series, including the last step, or a series too short
to observe, SHALL give null timing fields and make the run inadmissible. The report SHALL flag
(C4) any interior step below 5e-4, and any `D_noise > 0.1 · τ_c`. A flag SHALL NOT change the
outcome.

#### Scenario: Flags and failed runs

- **WHEN** the report is built with:
  - `run.log` fixtures with an interior step of 4.9e-4, and with only a short clamped final step;
  - `D_noise` of 0.003 and of exactly 0.002 on a force coefficient;
  - `run.log` fixtures with a NaN dt in an interior step, a NaN dt in the final step, and a single
    step
- **THEN** the 4.9e-4 step and the 0.003 are flagged, without changing the outcome
- **AND** the clamped final step and the 0.002 are not flagged
- **AND** the three failed fixtures are inadmissible with null timing fields

### Requirement: Study launch

`scripts/production_settling.py launch` SHALL refuse when any of these holds:
- `git fetch origin main` fails;
- the tree is dirty;
- HEAD is not an ancestor of `origin/main`;
- the records directory is inside the repository.

Otherwise it SHALL write `launch.json` with `start_commit` and the porcelain status.

#### Scenario: Launch refusals

- **WHEN** `launch` runs with an injected git runner reporting, in turn, a failed fetch, a dirty
  tree, a HEAD that is not an ancestor of `origin/main`, and a records directory inside a
  stand-in checkout under a temporary directory
- **THEN** each is refused, naming the reason, and a clean ancestor HEAD writes `launch.json`

### Requirement: Study records and pins

Every run SHALL have a JSON record, written by `record` outside the repository during the runs and
committed as `examples/production_settling/records/<run>.json`. A record holds:
- identity: schema version, run, role, overrides, deck sha256 (of the deck the command names:
  on an `a5000` host it SHALL be in the run directory under its file name, and the record hashes
  that copy; on a cluster host the record takes the sha256 that `run_metadata.json` holds, which
  the workflow computes from the deck it runs), and the sha256 of the run directory's
  `wing.vertex`;
- image: the image digest and the image's IAMReX label;
- execution: the exact command, GPU model, host, `launched_at` and `recorded_at`, wall time,
  steps, seconds per step, dt observations, `u_abs_max`;
- files: the force CSV and `run.log` sha256, and the `Header` sha256 of every plotfile;
- orchestration, for the `a40` run: workflow name and uid, pod, node, retry, and the workflow
  file's sha256;
- provenance: git provenance and `python_minor`;
- pins: `gated_sha256` (`PREREGISTRATION.md`, `production_settling.py`) and `dependency_sha256`
  (`boundary_pilot_report.dependency_hashes` with this module's pin functions and classes; a
  pinned constant is hashed as canonical JSON, with a dataclass written as its qualified name and
  its fields, so a changed field changes the hash). The pins also cover
  `boundary_pilot:coefficient_frame` and its dependencies, which turn a force CSV into
  coefficients for C5 and the loader, and `metadata_capture:read_dt_series_from_run_log`, which
  reads the dt series that decides `dt_problem`;
- results: the C5 status and values where it applies (requirement "C5 control"), with the
  reference CSV's sha256, and `field_change` for a `production` run.

`record` SHALL read the run CSV and `run.log` once each, hash those bytes and parse the same bytes.
It SHALL write no record, naming the run and the file, when: the run CSV does not parse, has no
row, has a field that is not a number (a token such as `nan` is a number; an empty field is
not), or has a line with another number of fields than its header or no final newline (a file cut
short); an `a5000` run's deck copy or `wing.vertex` is not in the run directory; a cluster run's
`run_metadata.json` does not hold a sha256 for the deck; C5 cannot compare the two CSVs; or the
imported `mosquito_cfd` is not the launch checkout's
`src`, since the pins, C5 and the dt summary would then describe other code than the
`gated_sha256`.

The report SHALL refuse a record, naming the reason, when any of these holds:

| refusal | condition |
|---|---|
| missing field | a required field is missing |
| name | its file name is not its own run |
| unknown run | its run, with its role and kinematics, is not a row of the run table |
| duplicate | another record has the same run |
| mixed pins | its pins differ from another record's, other than along a `deviations.json` chain linking the two |
| changed code | its pins differ from the current code without a matching `deviations.json` entry |
| interpreter | its `python_minor` differs from the interpreter's |
| dirty tree | its provenance is dirty |
| provenance | its HEAD is not its `start_commit`, or not on `origin/main` |
| wrong deck | its deck sha256 is not the manifest's sha256 for its own run |
| geometry | its `wing.vertex` sha256 is not the manifest's `wing_vertex` sha256 |
| overrides | its overrides differ from its row's declared overrides (`max_step=400` for the probe, none otherwise) |
| image | its image digest is not the study image |
| IAMReX | its IAMReX label, given to `record` and never read from the tree, differs from `docker/build-args.env` |
| GPU | its host is not its row's host, or its GPU model does not match that host (RTX A5000 for `a5000`, A40 for `a40`) |
| workflow | the `a40` record's workflow sha256 differs from the committed file, other than along a `deviations.json` chain for the file's path from the record's value to the committed file's |
| history | its `start_commit` does not descend from the earliest `start_commit` among the records |

The pin tuples SHALL close over every `mosquito_cfd` function, class and module constant that the
gated module uses, directly or through pinned definitions. This SHALL be checked by the study's
own closure check. `examples/production_settling/pins.json` SHALL hold the `gated_sha256` and
`dependency_sha256` of the committed tree and the `python_minor` they were computed with, written
by `pins --write`. While the change is active, a test SHALL compare it with the tree; on another
Python minor it SHALL fail with a message naming the minor, since `dependency_hashes` hashes
`ast.dump`, which can change between minors.

**Freeze.** From the merge of the PR that adds `pins.json` until the archive, `pins.json` SHALL
NOT change. A change to a pinned file SHALL then be recorded in
`examples/production_settling/deviations.json`, committed empty (`[]`) with `pins.json`. The pins
test is the enforcement: it compares the tree with `pins.json` plus the entries. Each entry SHALL
hold: the pinned path or definition, its old and new sha256 (the file hash for a gated file, the
definition hash of `dependency_hashes` for a pinned definition), a reason and a PR number, and an
entry missing any of these SHALL be refused. In `deviations.json` only, the old sha256 MAY be null
for a definition pinned after the freeze (the closure check can require one), and the new sha256
null for one no longer pinned; an entry with both null SHALL be refused. A pinned item absent from
`pins.json` or from a record has the anchor or pin null. Entries for the same path keep their order in the
file. The first entry's old sha256 SHALL equal the anchor, the `pins.json` value, and this is
checked by the pins test. Each later entry for the same path SHALL have as its old sha256 the
previous entry's new one, and the chain SHALL end exactly at the current value; otherwise the
difference is not accepted. A record made after an earlier fix has a pin partway along that
chain. For the "changed code" and "mixed pins" refusals, a record's chain is therefore the part
that starts at the entry whose old sha256 is the record's own pin. A record whose pin is no
entry's old sha256 is accepted only when its pin equals the value it is compared with. When the
checks refuse `deviations.json`, no difference is accepted, and each "changed code" and "mixed
pins" reason names why the file was refused. A change to a pinned definition in a
file that is also protected (the reused modules) SHALL need an entry in both `deviations.json`
and `protected_deviations.json`; a change to such a file that alters no pinned definition needs
only the latter. The "history" refusal SHALL take its ancestry
check as an injected function, so that it is tested without the repository's history (CI clones
shallow).

`deviations.json` MAY also hold entries for a cluster run's committed workflow file, which is
not pinned: `record` hashes the committed file of the launch checkout, so a later change to it
is a chain from the record's value. Such a chain SHALL have no null sha256, be linked, and end
exactly at the committed file; the pins test checks this. An entry for any other unpinned path
SHALL be refused.

Both deviation files SHALL be JSON arrays written one entry per line, sorted by path (stable, so
entries for one path keep their order), so that parallel additions rebase cleanly. The checks
SHALL refuse a file in another layout.

#### Scenario: Record refusals

- **WHEN** the report runs (git calls injected) on one fixture per refusal in the table, on a
  changed `settling._dist` with a correct deviation entry, and on a record whose `start_commit`
  descends from the earliest
- **THEN** each refusal fixture is refused with its reason, and the last two are accepted
- **AND** a deviation entry with the right path but a wrong new sha256 does not accept the change,
  an entry without a reason or a PR number is refused, a first entry whose old sha256 is not the
  anchor is refused, a second entry whose old sha256 is not the first entry's new one is refused,
  and a deviation file with two entries on one line or out of path order is refused
- **AND** two records whose pins differ along a correct chain are accepted together, and without
  the chain both are refused as mixed pins
- **AND** with a chain of two entries for one pinned definition, a record whose pin is the first
  entry's new sha256 is accepted against the code and with a record at the anchor, and a record
  whose pin is on no entry is refused
- **AND** an `a40` record whose workflow sha256 is not the committed file's is accepted with a
  chain of one or two entries for the workflow file that ends at the committed file, and refused
  with a chain that ends elsewhere, goes on past the committed file, starts at another value or
  is for another run's file; the pins test refuses a workflow-file chain that is unlinked, has a
  null sha256 or does not end at the committed file
- **AND** a definition pinned after the freeze is accepted with an entry whose old sha256 is null,
  and refused without it; an entry with both sha256s null is refused, and a null sha256 in
  `protected_deviations.json` is refused
- **AND** `record` writes no record for a run CSV with a non-numeric field, a line cut short, or
  no row, for a missing deck copy or `wing.vertex`, for a cluster run whose `run_metadata.json`
  has no deck sha256 or a null one, or when `mosquito_cfd` is imported from another checkout, and C5 does not
  run on any of these; a deck copy or `wing.vertex` that differs from the manifest is refused as
  "wrong deck" or "geometry"
- **AND** a copy of `settling.py` with a pinned definition changed, with a
  `protected_deviations.json` entry but no `deviations.json` entry, fails naming
  `deviations.json`, and the reverse fails naming `protected_deviations.json`; a comment-only
  change needs only the `protected_deviations.json` entry

#### Scenario: Pin closure and frozen files

- **WHEN** the closure check runs on the module, and the pins test compares `pins.json` with the
  tree
- **THEN** neither reports a problem
- **AND** removing, in turn, `settling.evaluate_run`, a definition used only through another
  pinned definition, a pinned class and a pinned constant from the pin tuples makes the closure
  check fail
- **AND** a one-byte change to a copy of `PREREGISTRATION.md` makes the pins comparison fail,
  with a message naming `pins --write` (before the freeze) and `deviations.json` (after it)

### Requirement: Study report and data products are reproducible

`examples/production_settling/production_coefficients.parquet` SHALL hold, for every run other
than the probe, the columns `run`, `time`, `phase`, `wingbeat` and the six coefficients. The
writer SHALL refuse a table that lacks the columns, has a run outside the run table or a row of the
probe, or has no rows of a recorded run other than the probe, naming the run.

`production_report.json` SHALL regenerate from the table and the records, equal as parsed JSON
within 1e-12 relative or 1e-15 absolute, with every non-finite value written as null. It SHALL
contain:
- the outcome and everything it rests on: settling results and decision, and every `D_P`, d1,
  d2, `D_noise`, K with its reason, ε\* and verdict;
- its inputs: the sha256 of each record (of its canonical JSON), each table run's
  `force_csv_sha256` from its record and its row count in the table, and the sha256 of the
  table's data;
- the reported items below.

The reported items are:
- `evaluate_run` of every run over its settle beats, and, for a run whose settle beats are below
  `STUDY_BEATS`, also over all `STUDY_BEATS`;
- the 8-beat cut: `evaluate_run` of the first `SETTLING_CUT_BEATS` beats of each `production`
  and `reference` run, beside #192's coarse `N*_run` for the same configuration from
  `examples/settling_check/settling_report.json`;
- the attribution for the kinematics with the `reference_3` row (`s55` here), from its
  `production` (P), `reference` (R) and `reference_3` (R3) runs, selected by role:
  - `not_needed` when P is settled;
  - otherwise `box` when R3 is settled;
  - `not_box` when R and R3 are both unsettled;
  - `unattributed` otherwise, or when P or R3 is missing or inadmissible (with no admissible P
    there is no drift to attribute);
- the correlation of the beat-to-beat change of P and R3 of that kinematics, for each
  coefficient c. For a run, Δ(b, c) is, at each row of beat b with phase ≥ `PHASE_START`, beat
  b's c value minus beat b − 1's c series interpolated at that phase, for b = 3..`STUDY_BEATS`.
  The interpolation uses only beat b − 1's rows with phase ≥ `PHASE_START`; it is linear and not
  periodic, and a phase beyond the first or last of those rows takes that row's value. Beat 2 is
  left out because the change from beat 1 carries the start-up transient that every box shares.
  Each Δ(b, c) is divided by its RMS over beat b (a beat with zero RMS gives zeros), the beats are
  concatenated, R3's Δ of each beat is interpolated at P's phases of the same beat in the same
  way, and the value is Pearson's r of the two (null when either has zero variance). No row with
  phase < `PHASE_START` enters the value;
- the box verdict per k through all `STUDY_BEATS`, and the last beat through which it is `holds`
  (0 when beat 1 fails it);
- `D(R, R3)` and `D(P, R3)` per beat for that kinematics, each with R3's peak;
- R's adequacy: whether ε\* ≤ `REFERENCE_FRACTION` · τ_c per (k, b, c), and the first beat
  where it fails (a non-finite ε\* fails);
- for each K in `SENSITIVITY_K`, the box verdict per k through N\*, with ε\* = K · d1 + `D_noise`
  at every (b, c) and no fallback cells. For a kinematics without a `reference_2` run, d1 is the
  larger of the others' d1, and +inf if any of them is not finite, whatever the order;
- mean CF_z per beat;
- the near-wing field change of the `production` runs (`settling.field_change_for_run`, last
  beat `STUDY_BEATS`, `settling.NEAR_WING_BOX`), read from the records;
- the flags.

The report SHALL read only the coefficient table and the records, never a plotfile. It SHALL
take each run's f\* as an argument, read from the run's base deck by default.

With raw CSVs present, the writer SHALL check each CSV's sha256 against its record and the table
against the CSV-derived coefficients; it SHALL refuse a raw directory that does not exist, and say
how many CSVs it checked. A configuration missing from #192's `settling_report.json` SHALL be
refused, not reported as unsettled. Every figure SHALL be written with `<stem>_metrics.json` and
`<stem>_run_metadata.json` sidecars.

#### Scenario: Report regenerates and matches hand-computed values

- **WHEN** the report is regenerated from a fixture table and records in
  `tests/fixtures/production_settling/`, built by a committed generator so that `D_P`, d1, d2 and
  K at three (b, c) keys are known by hand, with f\* = 10 given to the report for every run (at
  the real f\* a 16-beat table is about 348,000 rows; at 10 it is 200 rows per beat)
- **THEN** it equals the fixture report within the tolerance, has every listed key, holds the
  hand-computed values, and round-trips through `json.dumps(allow_nan=False)`
- **AND** the generator regenerates the fixtures byte for byte (text fixtures written with LF;
  a parquet fixture is compared as parsed data, since its metadata names the writer version)
- **AND** the coefficient table holds exactly the columns `run`, `time`, `phase`, `wingbeat` and
  the six coefficients, and no row of the probe

#### Scenario: Reported items

- **WHEN** the reported items are computed from synthetic inputs
- **THEN** the attribution gives:
  - `not_needed` for a settled `P_s55`;
  - `box` when `R3_s55` settles, whether `R_s55` settles or not;
  - `not_box` when `R_s55` and `R3_s55` are both unsettled;
  - `unattributed` when `R_s55` settles and `R3_s55` does not;
  - `unattributed` for an inadmissible `R3_s55`, and for an inadmissible `P_s55` whose
    `R3_s55` settles
- **AND** an ε\* of 0.0101 at beat 7 and 0.01 elsewhere gives R's first failing beat 7, an ε\* of
  exactly 0.01 passes, and a NaN fails
- **AND** with d1 0.002, `D_P` 0.012 and `D_noise` 0 at every (b, c), the K-sensitivity verdicts
  for K 1.6, 3 and 6 are `holds`, `holds` and `inconclusive`
- **AND** the last `holds` beat is 15 when the only departure is at beat 16
- **AND** the correlation is 1 when R3's beat-to-beat change is twice P's, −1 when it is the
  negative, and null when one run does not change
- **AND** with a large change shared by both runs in beat 2 only and opposite changes in beats
  3–16, the correlation is −1 (about −0.87 if beat 2 were included, near 1 if the beats were not
  normalised)
- **AND** when the two runs' changes differ only in rows with phase < `PHASE_START`, the
  correlation equals that of the same runs with those rows made equal, also when each beat is
  sampled at different phases
- **AND** the attribution and correlation, run on the synthetic run table with the module's own
  table raising on access, select the runs by role
- **AND** the 8-beat cut of a 16-beat fixture whose beats 9–16 carry a large drift equals
  `evaluate_run` of the same fixture's first 8 beats alone, and is unaffected by the drift

#### Scenario: Raw data disagrees

- **WHEN** the writer checks a raw CSV whose sha256 matches its record but whose coefficients
  differ from the table in one row, and then a raw CSV whose sha256 differs from its record
- **THEN** the first fails naming the run and row, and the second fails naming the run

### Requirement: Files the study reads are unchanged

The study SHALL NOT edit any existing deck, corpus, `examples/settling_check/`,
`examples/boundary_pilot/`, or the reused modules.

`study_manifest.json`'s `protected_files`, written once by `protected --init`, SHALL record the
sha256 of every file the study reads:
- the three base decks;
- the pilot's `CONFIRM_s55`, `R_s55`, `R2_s55` and `R3_s55` decks and records;
- `examples/settling_check/settling_report.json`;
- `docker/build-args.env`;
- `src/mosquito_cfd/force_surrogate/settling.py`, `src/mosquito_cfd/benchmarks/boundary_pilot.py`
  and `src/mosquito_cfd/benchmarks/boundary_pilot_report.py`.

That is 16 paths. `protected --init` SHALL refuse a file that contains `\r`, so that a Windows
checkout with CRLF cannot record a hash that differs on Linux.

A protected file whose sha256 differs SHALL fail the check, unless
`examples/production_settling/protected_deviations.json` has a chain of entries for its path that
starts at the manifest's recorded sha256 and ends exactly at its current sha256, with the same
entry fields, layout and chaining rule as `deviations.json` (requirement "Study records and
pins"). The check, and the pins test, SHALL run
while `openspec/changes/add-production-box-settling/` exists. Both SHALL use one predicate, which
is tested.

#### Scenario: Protected files

- **WHEN** each protected file's sha256 is computed from the working tree
- **THEN** it equals the recorded value, every protected path is LF-pinned or binary in
  `.gitattributes` (read with `git check-attr`), and none contains `\r`
- **AND** the set of protected paths equals the 16 paths listed above, so dropping one fails
- **AND** a changed copy fails without a deviation entry, passes with a correct one, and fails
  with an entry whose old or new sha256 is wrong
- **AND** `protected --init` on a copy of a protected file with CRLF line ends is refused, naming
  the file

#### Scenario: The active-change predicate

- **WHEN** the predicate is evaluated on temporary trees with the change folder present, with it
  only under `openspec/changes/archive/<date>-add-production-box-settling/`, and with neither
- **THEN** it is true, false and false; when it is false the tests skip, saying why

### Requirement: The study decision is recorded

After the runs, `examples/production_settling/DECISION.md` SHALL hold a block generated from the
report and checked by `decision --check`. The block holds: the outcome, N, the settling action,
the box verdict per k, the last `holds` beat per k, and `N*_run` per run.

The record SHALL also state:
- the `s55` attribution;
- the 8-beat comparison with #192;
- R's adequacy and the K-sensitivity;
- that K was measured on `s55` only and borrowed by `s35` and `s45` with a floor of 3, each with
  its own d1;
- what a `box_assisted` for `s35` or `s45` can and cannot show, given that their far-field run is
  R2 and that `R2_s45`'s settling is judged on its first 13 beats, so for N\* ≥ 13 its check
  reduces to "settles within 13 beats";
- the limits: coarse grid, three p30 configurations at ν\* = 0.115, one wing, fields reported
  only;
- the effect on the regeneration change, #192 and #204.

Each statement SHALL sit under its own heading, fixed in the decision tooling. `decision`
SHALL write `DECISION.md` from a template (the generated block, then each heading with a prompt
in an HTML comment) when the file does not exist, and otherwise rewrite only the block.
`decision --check` SHALL fail, naming the heading, on a required heading that is missing or whose
section holds no statement (nothing but whitespace and HTML comments).

#### Scenario: The decision matches the report

- **WHEN** `decision --check` runs against `production_report.json`, and again on a copy of
  `DECISION.md` with one value of the block changed, and again on a copy with one required
  heading removed
- **THEN** the first passes, the second fails naming the value, and the third fails naming the
  heading
- **AND** a copy whose section under one heading holds only the template's prompt fails naming
  that heading, and `decision` on a missing `DECISION.md` writes the template, which
  `decision --check` then refuses for its empty sections

