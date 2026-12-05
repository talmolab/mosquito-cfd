## ADDED Requirements

### Requirement: The domain study's constants and outcome table are pre-registered and pinned

`examples/settling_check_domain/PREREGISTRATION.md` SHALL be merged to `main` before any study
run starts. It SHALL be the narrative home of the study's runs, controls, rule and limitations.
It SHALL hold two blocks:
- a constants block between `<!-- domain-constants:start -->` and `<!-- domain-constants:end -->`;
- the outcome table, one row per line, between `<!-- domain-rule:start -->` and
  `<!-- domain-rule:end -->`.

A test SHALL fail when a constant in `settling_domain.py` differs from the constants block, is
missing from it, or is in the block but not in the module. A second test SHALL fail when the
outcome table differs from the code's row table in row order, condition name or action. The
domain-difference tolerance SHALL be `settling.SETTLED_TOLERANCE`, imported, not redefined.

`settling.py`, `examples/settling_check/PREREGISTRATION.md` and
`examples/settling_check/generate_decks.py` SHALL NOT be modified. A test SHALL fail unless each
hashes to the value in every committed `examples/settling_check/records/*.json`.

#### Scenario: A changed study constant fails the pinning test

- **Given** the committed study `PREREGISTRATION.md`
- **When** `N_WINGBEATS` in `settling_domain.py` is changed to 10
- **Then** the pinning test fails and names `N_WINGBEATS`

#### Scenario: A reordered rule fails the table test

- **Given** the committed outcome table
- **When** the code's rows 4 and 5 are swapped
- **Then** the table test fails and names both rows

#### Scenario: A changed pinned file fails

- **Given** #192's committed run records
- **When** `settling.py` differs from the hash they record
- **Then** the pinned-files test fails and names `settling.py`

### Requirement: Domain-study records are attested without editing the settling module

The study's gated files SHALL be its `PREREGISTRATION.md`, its `generate_decks.py` and
`src/mosquito_cfd/force_surrogate/settling_domain.py`.

**Record content.** Every study record SHALL carry:
- `settling.git_provenance`;
- `study_file_sha256`: each study gated file's SHA-256 at the launch commit, read with
  `git show`. A file absent at that commit SHALL be `null`, and the record SHALL be refused;
- whether the working tree matches those files;
- a `field_output` block: the plotfile and checkpoint steps and counts, whether every plotfile
  `Header` lists `avg_pressure`, and each plotfile's `Header` and `Level_0/Cell_H` SHA-256.
  Plotfiles are found with `field_surrogate.corpus.scan_plotfiles`, and checkpoints by
  `chk<digits>` only.

**Field-output expectations.**
- The expected steps SHALL be derived from the deck's `max_step`, `stop_time`, `ns.fixed_dt`,
  `amr.plot_per` and `amr.check_per`, using AMReX's crossing rule on the time accumulated step by
  step. The recorded steps SHALL equal them, and both hash maps SHALL cover exactly the expected
  plotfile steps.
- `avg_pressure` SHALL be required for long runs and the probe, and SHALL NOT be required for C1.

**The record writer.** `scripts/record_domain_run.py record` SHALL:
- build records with `settling.build_run_record`. For the probe (`--probe`), it SHALL use a
  manifest view, in a temporary directory outside the checkout, listing only the probe under
  `runs`;
- for `large` and `zonly` records, move `build_run_record`'s `C3` result to `corpus_difference`
  without a `passed` key;
- for the probe, remove that result;
- write `<run-dir>/record.json` (LF, no NaN), outside the checkout, and refuse to overwrite it;
- exit 1 with a one-line message, no traceback and no file written when:
  - the name is unknown, or `--probe` does not match the name's kind;
  - a required file is missing;
  - the log has more than one run-time line;
  - the docker label cannot be read;
  - `settling.validate_run_record` or `settling_domain.validate_study_record` reports a problem.

**Study precedence.** `settling_domain.check_study_precedence` SHALL:
- fail for any record in `records/` or `probes/` whose study hashes are missing, or differ from
  the committed files with no matching study `deviations.json` entry (`file`, `old_sha256`,
  `new_sha256`, non-empty `reason` and `pr`);
- fail unless the records equal the manifest's runs and controls, and `probes/` equals its
  probes, when called with `require_complete=True` or whenever `domain_report.json` or
  `DECISION.md` exists;
- report malformed JSON as a named failure;
- read no git history.

#### Scenario: A study file differing from the launch commit blocks the record

- **Given** an injected git runner that reports a clean status, but `git show <start>:settling_domain.py`
  differs from the file on disk
- **When** the record is built
- **Then** nothing is written and the message names `settling_domain.py` and the study hash

#### Scenario: A study file absent at the launch commit blocks the record

- **Given** a launch commit at which `examples/settling_check_domain/PREREGISTRATION.md` does not
  exist
- **When** the record is built
- **Then** nothing is written, and the message names the file

#### Scenario: An edited study file after the runs fails precedence

- **Given** a committed record carrying the study pre-registration's hash
- **When** the study `PREREGISTRATION.md` is edited with no `deviations.json` entry
- **Then** `check_study_precedence` fails naming the file
- **And** with an entry whose `old_sha256`, `new_sha256`, `reason` and `pr` all match it passes,
  and with an empty `reason` it fails

#### Scenario: A stray or missing record fails before a report is written

- **Given** `require_complete=True` and no `domain_report.json`
- **When** `records/` lacks `large_s45_f100_p30.json`, or holds a record no manifest entry names,
  or `probes/` lacks the probe record
- **Then** `check_study_precedence` fails naming it

#### Scenario: A large-domain record carries a corpus difference, not C3

- **Given** a `large_s55_f115_p30` run whose forces differ from the corpus
- **When** its record is built
- **Then** it has `corpus_difference` without `passed` and no `C3`, and both validators return no
  problems

#### Scenario: A probe record is built through the unchanged settling code

- **Given** a 400-step probe run directory
- **When** `record --probe --name probe_large_s55_f115_p30` runs
- **Then** the record holds `seconds_per_step` and C4, has neither `C3` nor `corpus_difference`,
  and names the probe's manifest entry

#### Scenario: Missing pressure output blocks a long-run record, but not C1's

- **Given** a long run whose plotfile `Header`s do not list `avg_pressure`, or that has one
  plotfile fewer than its deck implies
- **When** the record is validated
- **Then** `validate_study_record` names the problem and nothing is written
- **And** a C1 record whose single plotfile lacks `avg_pressure` validates

### Requirement: Domain-study decks change the domain only by a declared key set at unchanged grid spacing

`examples/settling_check_domain/generate_decks.py` SHALL build every deck from the committed
coarse corpus deck of its configuration. It SHALL check with `settling.deck_key_mismatches` that
the deck differs in exactly its declared keys:
- **every long deck:** `max_step`, `stop_time`, `amrex.the_arena_init_size`, `amr.check_int`,
  `amr.plot_per`, `amr.check_per` and `amr.derive_plot_vars`;
- **`large` decks,** in addition: `geometry.prob_hi`, `amr.n_cell`, `particle_inputs.x`,
  `particle_inputs.z`, `particle_inputs.hinge_x` and `particle_inputs.hinge_z`;
- **`zonly` decks,** in addition: `geometry.prob_hi`, `amr.n_cell`, `particle_inputs.z` and
  `particle_inputs.hinge_z`;
- **the probe deck:** the `large_s55_f115_p30` deck with `max_step` 400.

**Key values.** `amr.plot_per` SHALL be `1/(FRAMES_PER_BEAT·f*)`, `amr.check_per` `1/f*`,
`amr.check_int` `-1` and `amr.derive_plot_vars` `avg_pressure`. `max_step` and `stop_time` SHALL be
`derive_run_duration(f*, N_WINGBEATS)`.

**Static checks.** Each check SHALL be a separate function with its own message:
- the cell size is 0.125 on every axis;
- the centre and hinge offsets from the corpus deck are equal;
- each offset is a whole number of cells;
- `geometry_guard.assert_hinge_at_span_root` passes;
- every `amr.n_cell` entry is a multiple of `amr.max_grid_size`;
- on x and z only, the rotated wing markers plus `particle_inputs.radius` stay inside the domain
  over a beat;
- the boundary conditions, `ns.cfl`, `ns.init_iter`, `ns.fixed_dt`, the viscosity and the
  kinematics equal the corpus deck's.

**Other decks.** The C1 deck SHALL be byte-identical to #192's coarse C1 deck. `--check` SHALL
report stale and orphan files, including the manifests, and exit non-zero. On any failure,
nothing SHALL be written.

#### Scenario: An undeclared geometry change fails and writes nothing

- **Given** a `large` deck whose `particle_inputs.y` also differs from the corpus deck
- **When** `build` checks it
- **Then** it raises naming `particle_inputs.y`, and the output directory stays empty

#### Scenario: A hinge moved without the wing fails the offset check

- **Given** a `large` deck whose `particle_inputs.hinge_z` is 18 and whose `particle_inputs.z` is 4
- **When** the offset-equality check runs on it directly
- **Then** it fails naming the unequal offsets

#### Scenario: A half-cell offset fails only the whole-cell check

- **Given** a `large` deck with the centre and hinge both moved by 0.0625 in x
- **When** the static checks run
- **Then** only the whole-cell check fails

#### Scenario: A changed grid spacing fails

- **Given** a `large` deck with `amr.n_cell = 64 32 96`
- **When** the static checks run
- **Then** the cell-size check fails naming the axis and its cell size

#### Scenario: A block-size mismatch fails only that check

- **Given** a deck with the current domain's centre (4, 2, 4) and hinge (4, 0.5, 4),
  `prob_hi = 8 4 7.5` and `n_cell = 64 32 60`
- **When** the static checks run
- **Then** only the `max_grid_size` check fails

#### Scenario: The swept-extent check has a known answer

- **Given** the current `s55_f115_p30` deck
- **When** the swept extent is computed, with the radius
- **Then** the x margin to the outflow is 0.028 ± 0.001, and y is not checked

### Requirement: Domain-study controls apply only where they can hold

The settling manifest SHALL declare:
- **C1** for the 400-step current-domain control deck;
- **C3, C4 and C5** for each `current` long run;
- **C4** for each `large` and `zonly` long run;
- **C4** for the probe, listed under `probes` outside `runs` and `controls`.

**C5** SHALL compare a `current` long run, with `settling.compare_force_csv` and #192's tolerance,
against #192's coarse 8-beat dataset rows of the same configuration. It SHALL cover every #192
step left after #192's clamped final rows are dropped. A failure message SHALL name the step
`round(time/dt)` as well as the time.

**Launch order.** C1 SHALL be the first launch, and the probe the second. No long run SHALL launch
until C1's record validates. The README's procedure carries this; no automated check enforces
it.

#### Scenario: A current-domain run that diverges from #192 fails C5

- **Given** a `current_s35_f085_p30` CSV whose `Fz` at step 10,000 differs from #192's by 1e-3
  relative
- **When** C5 runs
- **Then** it has `passed: false` and its failure names step 10,000 and time 5
- **And** a fixture study's report status is `control_failed`

#### Scenario: #192's clamped final row is not compared

- **Given** a `current_s35_f085_p30` CSV that matches #192 on every step but #192's clamped step
  18,823
- **When** C5 runs
- **Then** it passes and covers 18,823 steps; for `s45_f100_p30` it covers 16,000, and for
  `s55_f115_p30` 13,913

#### Scenario: A missing C5 blocks the report

- **Given** a `current_s55_f115_p30` record without a C5 result
- **When** the report is built
- **Then** its status is `controls_incomplete`

#### Scenario: A step below the nominal timestep fails C4

- **Given** a `large_s55_f115_p30` run log with one interior step below `ns.fixed_dt`
- **When** the record is built
- **Then** C4 has `passed: false`, and the report status is `control_failed`

### Requirement: The domain study's outcome follows the pre-registered rule

`settling_domain.decide_domain_outcome` SHALL take:
- the study report's per-run `n_star`, `max_noise` and `noise_target`;
- its status;
- the study precedence result;
- `d12`, the beat-12 force difference between each `large` run and the `current` run of the same
  configuration, for all six targets.

`d12` SHALL be computed by `settling_domain.domain_difference` as `RMS_i(w_large(τ_i) − L_cur(τ_i)) / P_cur`,
where `L_cur` is the current run's beat 12 interpolated periodically and linearly in τ, and
`P_cur` is its peak.

It SHALL return the first matching action, with `C` the three configurations `s35_f085_p30`,
`s45_f100_p30` and `s55_f115_p30`:
1. `stop`, when the status is not `complete` or study precedence fails;
2. `stop`, when a `current` or `large` run's `max_noise` exceeds `MAX_NOISE`, or is `null` or
   not finite;
3. `keep_two_beat_corpora` (confinement-assisted), when for some `c ∈ C` the `current` run
   settles and the `large` run does not;
4. `regenerate_current_domain_needs_cost_approval`, with `n` the largest current `N*_run`, when
   every `current` run settles and every `d12` value is at most `SETTLED_TOLERANCE`;
5. `regenerate_large_domain_needs_cost_approval`, with `n` the largest large `N*_run`, when every
   `large` run settles;
6. `keep_two_beat_corpora` otherwise.

A run settles when its `n_star` is not null. A run missing from the report SHALL give `stop`,
naming it.

The result SHALL carry:
- the run and the reason that decided it;
- a verdict per configuration (`needs_more_beats`, `domain_effect`, `not_shown` or
  `confinement_assisted`), with `s55_f115_p30` as the headline;
- `confinement_biased`: the configurations whose largest `d12` exceeds the tolerance;
- the pre-registered z-only reading;
- for a regenerate action, the statement that `n` is a coarse-grid count, to be confirmed on the
  fine grid before any regeneration.

#### Scenario: Every current run settles to the large domain's state

- **Given** `N*_run` of 10 for `current_s35`, 7 for `current_s45` and 11 for `current_s55`;
  9 for `large_s35`, 8 for `large_s45` and 10 for `large_s55`; and every `d12` at most 0.008
- **When** the outcome is decided
- **Then** it is `regenerate_current_domain_needs_cost_approval` with `n = 11`, the `s55`
  verdict is `needs_more_beats`, and `confinement_biased` is empty

#### Scenario: A confinement-biased state moves the regeneration to the large domain

- **Given** the same `N*_run` values, but a `d12` of 0.02 for `s55_f115_p30` in `CF_my`
- **When** the outcome is decided
- **Then** it is `regenerate_large_domain_needs_cost_approval` with `n = 10`, and
  `confinement_biased` is `[s55_f115_p30]`

#### Scenario: Only the large domain settles

- **Given** no `N*_run` for `current_s55`; `N*_run` of 10 for `current_s35` and 7 for
  `current_s45`; and 12 for `large_s35`, 8 for `large_s45` and 9 for `large_s55`
- **When** the outcome is decided
- **Then** it is `regenerate_large_domain_needs_cost_approval` with `n = 12`, and the `s55`
  verdict is `domain_effect`

#### Scenario: Confinement-assisted settling keeps the 2-beat corpora

- **Given** `N*_run` of 10 for `current_s35` and none for `large_s35`, and every other run
  settling
- **When** the outcome is decided
- **Then** it is `keep_two_beat_corpora`, the `s35` verdict is `confinement_assisted`, and the
  reason names `s35_f085_p30`

#### Scenario: Confinement-assisted takes precedence over a current-domain regeneration

- **Given** every `current` run settling, every `d12` at most 0.005, and no `N*_run` for
  `large_s45`
- **When** the outcome is decided
- **Then** it is `keep_two_beat_corpora` (row 3), not row 4

#### Scenario: Neither domain settles

- **Given** no `N*_run` for `current_s55`, `large_s55`, `current_s35` or `large_s35`, and
  `N*_run` for both `s45` runs
- **When** the outcome is decided
- **Then** it is `keep_two_beat_corpora` (row 6), and the `s55` verdict is `not_shown`

#### Scenario: Noise in a deciding run stops; noise in the z-only run does not

- **Given** every run settling, every `d12` at most 0.005, and `max_noise` of 7e-4 on
  `large_s45`
- **When** the outcome is decided
- **Then** it is `stop`, naming `large_s45_f100_p30` and its `noise_target`
- **And** with that value instead on `zonly_s55`, the outcome is row 4's
- **And** a `max_noise` exactly `MAX_NOISE` does not stop, while `null` stops

#### Scenario: An incomplete report or a missing run stops

- **Given** a report whose status is `controls_incomplete`, or a complete report without
  `large_s35_f085_p30`
- **When** the outcome is decided
- **Then** it is `stop`, and the reason names the status or the missing run

#### Scenario: The z-only reading is conditioned on a domain effect

- **Given** the `s55` verdict `domain_effect`
- **When** `zonly_s55` settles, or does not
- **Then** the reading is "the z walls are implicated (the lower one, given the −z downwash)",
  or "the span period or the x outflow is implicated"
- **And** with any other `s55` verdict the reading is "no attribution: `s55` shows no domain
  effect"

### Requirement: The domain study reports domain differences, wake arrival and cost, marked as not part of the outcome

`scripts/check_domain_settling.py` SHALL first run `check_study_precedence` with
`require_complete=True` and re-validate every record and probe record with
`settling.validate_run_record` and `validate_study_record`, before it reads any plotfile.
The outcome SHALL be computed by the gated `settling_domain.compute_outcome`. With `--field-root`,
each run's plotfile steps and hashes SHALL equal its record's. It SHALL then write
`examples/settling_check_domain/domain_report.json`, LF, with infinities as `null`, containing:
- `build_settling_report`'s output under `settling`, labelled as #192's constants,
  pre-registration and rule;
- the study's `study_preregistration_sha256` and `study_constants`;
- the study precedence result, the outcome, the verdicts, `confinement_biased`, `d12` and the
  wake flags;
- `reported`, marked `"part_of_outcome": false`.

`reported` SHALL hold:
- **mean CF_z per beat and its drift;**
- **the force difference** per target at beats 2 and 8, as `domain_difference`;
- **the near-wing velocity difference** at matched frames of beats 2, 8 and 12: the median and
  90th percentile over #192's near-wing box of `‖u_A(x + Δ) − u_cur(x)‖ / u_ref`, where `Δ` is
  the hinge offset in whole cells;
- **two wake-front series per depth:** the downward flux `Σ min(w, 0)·dA` over the hinge-relative
  footprint, and over the full horizontal plane, at each `WAKE_DEPTHS` layer inside the domain.
  Each has arrivals at `WAKE_ARRIVAL_FRACTION` of its own last-beat mean at `WAKE_REF_DEPTH`. A
  `large` run SHALL be flagged when either series arrives at `WAKE_FLAG_DEPTH` before beat 12;
- **the measured seconds per step** per domain;
- **projected corpus GPU-hours and disk** at `n`, `n + 1` and `n + 2`, under `projection`. The
  large-domain projection SHALL give two alternatives: times the measured `k`, and times the cell
  ratio.

Field values SHALL carry each plotfile `Header`'s SHA-256. Without `--field-root`, field sections
SHALL be carried byte-for-byte from the committed report, and every compared frame SHALL have a
64-hex hash. Every long run SHALL have a wake section with frames and a boolean flag, and every
domain pair a near-wing section with hashes on both sides; anything missing fails. The script SHALL exit non-zero unless the status is `complete` and study precedence
passes.

#### Scenario: Translated boxes select the same cells

- **Given** the reader's region bounds for #192's near-wing box in the current domain, and for the
  box translated by (4, 0, 14) in the large domain
- **When** the cell indices are computed
- **Then** both select 48×32×24 cells, and the index offset is (32, 0, 112)

#### Scenario: The wake flux has an analytic known answer and follows the hinge

- **Given** a synthetic `w` field whose `Σ min(w, 0)·dA` over the footprint is known in closed
  form
- **When** `wake_flux_series` runs on it in the current domain, and on the same field translated
  by the large domain's hinge offset
- **Then** the footprint flux equals the closed form in both

#### Scenario: A wake that never reaches a depth has no arrival

- **Given** a run whose flux at depth 13.9375 stays below the arrival fraction in every frame, in
  both series
- **When** wake arrival is computed
- **Then** that depth's arrivals are null, the run is not flagged, and the full series are
  reported

#### Scenario: The wake arrival matches the measurement on #192's data

- **Given** the `s55_f115_p30` footprint series in the committed
  `examples/settling_check_domain/wake_front_192.json`
- **When** wake arrival is computed
- **Then** the footprint arrival at depth 3.4375 is t = 2.61 to within one frame

#### Scenario: The current domain is the force-difference reference

- **Given** a `large` beat equal to 1.01 times the `current` beat of the same configuration
- **When** `domain_difference` is computed
- **Then** it is the RMS of 0.01 times the current beat, divided by the current beat's peak

#### Scenario: Cost projections are labelled and use measured rates

- **Given** a complete study whose records give `large` 0.5 s/step and `current` 0.1 s/step, and
  an outcome with `n = 10`
- **When** `domain_report.json` is written
- **Then**:
  - `k` is 5;
  - every projected value sits under `projection`;
  - the current-domain fine projection at `n = 10` is 353.5 A40 GPU-h;
  - the large-domain alternatives at `n = 10` are 1767.5 and 4242 A40 GPU-h.

#### Scenario: An incomplete study exits non-zero before writing

- **Given** a study directory missing one record
- **When** `check_domain_settling.py` runs
- **Then** it exits non-zero and writes no `domain_report.json`

### Requirement: The domain figure and decision block are cross-checked against the report

`scripts/make_domain_figure.py` SHALL write `domain_figure.png` with `_metrics.json` and
`_run_metadata.json`. The `_metrics.json` SHALL hash the figure and every input. The script SHALL
recompute every plotted force number from the datasets, and SHALL write nothing if any number
disagrees with `domain_report.json`.

Once `examples/settling_check_domain/DECISION.md` exists, a test SHALL fail unless its
`<!-- domain-decision:start -->` / `<!-- domain-decision:end -->` block equals the report's
action, `n`, `s55` verdict, deciding run and `confinement_biased`, and its
`fine_grid_confirmation` (`required` for a regenerate action, `not needed` otherwise) and
`wake_flags` (the flagged runs, or `none`). These are block fields compared exactly, not prose.

#### Scenario: A report that disagrees with the data stops the figure

- **Given** a `domain_report.json` whose `current_s55` step at beat 9 is changed
- **When** `make_domain_figure.py` runs
- **Then** it exits non-zero and writes nothing

#### Scenario: A decision block that disagrees with the report fails

- **Given** a synthetic `DECISION.md` whose block says `regenerate_current_domain_needs_cost_approval`
  while the report says `keep_two_beat_corpora`
- **When** the decision test runs
- **Then** it fails naming the field

### Requirement: The wake-front evidence behind the domain depth is committed and reproducible

PR 1 SHALL commit the wake-front measurement of #192's coarse runs that motivated z = 24:
- `examples/settling_check_domain/wake_front_192.json`, which holds:
  - for each of `s55_f115_p30`, `s45_f100_p30` and `s35_f085_p30`, every plotfile's time, name,
    `Header` SHA-256 and footprint flux per z-layer from `wake_flux_series`;
  - the y-averaged `w(x, z)` of `s55_f115_p30` at the end of beats 1–4;
- `wake_front_192.png` with `_metrics.json` and `_run_metadata.json`, written by
  `scripts/make_wake_front_figure.py`.

`_metrics.json` SHALL hold each run's arrival at depths 0.9375, 1.9375, 2.9375 and 3.4375, as
time and beat, null when not reached, from `wake_arrival` with the study's
`WAKE_REF_DEPTH` and `WAKE_ARRIVAL_FRACTION`. The figure SHALL be rendered from the JSON alone. With
`--plot-root`, the script SHALL first rebuild the JSON from the plotfiles, read-only. A test
SHALL recompute the arrivals from the committed JSON and fail unless they equal `_metrics.json`,
and `_metrics.json` SHALL hash the JSON and the figure.

#### Scenario: The committed wake-front numbers recompute from the committed data

- **Given** the committed `wake_front_192.json` and `wake_front_192_metrics.json`
- **When** the arrivals are recomputed with `wake_arrival`
- **Then** they equal the metrics, `s55_f115_p30` arrives at 3.4375 at t = 2.61 to within one
  frame, and `s35_f085_p30` has no arrival at 3.4375

#### Scenario: A metrics file that disagrees with the data fails

- **Given** a copy of the metrics whose `s45_f100_p30` arrival at 3.4375 is changed by one frame
- **When** the test compares it with the recomputed arrivals
- **Then** it fails naming the run and the depth
