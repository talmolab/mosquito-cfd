# Proposal: add-fly-data-loaders

Fruit fly proving ground, stage 0b. Reading order: this proposal, `design.md` (what the
exploration found and why each check is built as it is), the spec deltas, then `tasks.md`.

The roadmap design is
[`docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md`](../../../docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md).
The relevant sections are "Stages", "Gates, fallbacks and rules across stages", "Rules for data,
numbers and tests" and "Keeping fly values apart from mosquito values". Stage 0a,
`add-fly-data-inventory`, is archived; its live spec is
[`fly-data-inventory`](../../specs/fly-data-inventory/spec.md). The fly is a proving ground for
the surrogate-in-the-loop method; the project's target species stays the mosquito.

## Glossary

- **Registry**: the fly's sourced values in `src/mosquito_cfd/fly/registry.py`, rendered on
  `docs/fly/sourced-values.md`.
  - Each number from a paper or code has a **locator** (where it is printed) and a **second
    read** (an independent re-read by a reader not told the value).
  - A **statement** is a sourced sentence instead of a number, such as what a code line does.
  - A **field unit** (`FieldUnit`) is a file field's unit as its documentation states it.
- **Finding**: an answer to one of the design's open data questions, in
  `examples/fly_data/findings.json`, citing its evidence.
- **Stage 0 gate**: the five findings that decide whether the data support the later stages, and
  which fallback each failure triggers. The design's "Gates, fallbacks and rules across stages"
  section defines them.
- **Loader**: a function that reads one source's files into arrays. It returns each array's
  unit, the basis for that unit, and the files' provenance.
- **Basis**: how a loaded array's unit and sign are known. It is one of:
  - the file says so;
  - a field unit says so;
  - a statement says so;
  - a check passed that lists the field among those it settles;
  - it is still unresolved, naming the finding that would settle it;
  - it is an integer index or label, with no unit.
- **Check**: a function with a tolerance written in the spec delta. It compares a loader's
  output with something published, another source, or the file's own internal consistency. Its
  result on the real data is committed in `examples/fly_data/checks.json`.
  - A **candidate** check tries each listed reading of an unknown convention (a sign, a unit, an
    order), and requires one to win by a stated margin.
  - A **report** check records values without passing or failing.
  - A check's **role** says what it can show:
    - `convention`: a sign, unit, frame or time base, from a value that itself drove the
      experiment, so it is not independent validation;
    - `cross-source`: two sources agree;
    - `internal`: a file agrees with itself;
    - `report`: values for a person to read.
- **Gate check**: `flybody_evasion_match`, the check that decides the one open gate finding.

### The sources

| Source | Source id | What it holds | Used by |
|---|---|---|---|
| Database S1 (Muijres et al. 2014) | `muijres_2014_s1` | free-flight body and wing kinematics; robot-fly forces and torques | stage 3 force comparison; the gate |
| flybody clips | `flybody_2025_figshare` | body trajectories for imitation, and one wingbeat pattern | stage 6; the gate |
| Melis robot (Melis et al. 2024) | `melis_2024_caltechdata`, `melis_2024_robofly_code` | robot-wing kinematics and forces per steering muscle | stage 3, once its force unit is settled |
| van Veen 2019 | `van_veen_2019` | revolving and pitching wing simulations; wing planforms | the "published wing CFD" fallback; outline comparison |
| Whitehead 2022 | `whitehead_2022`, `whitehead_2022_paper` | paired wing and body kinematics | stage 6 |
| Maya 2023, Fry 2005, Berman & Wang 2007 | registry only | printed values | stage 3 |

Issues named below: #279 is the slow fly blocks test; #280 asks for the findings check to move
into `src/`; #156 holds the questions for the van Veen authors.

## Why

Stage 0a left open findings that stages 3 and 6 wait on, each with a note saying a stage 0b
loader settles it. For example, the clip-mapping finding asks which Database S1 sequence each
flybody evasion clip was made from. Without that mapping, the clips' scale and their wing data
are unknown. The design also requires one place where units are converted, and every
loader convention confirmed before the data is used.

## What changes

A new capability, `fly-data-loaders`, in `src/mosquito_cfd/fly/`:

- `identify.extract_members`, which extracts only the archive members a loader names, under the
  existing safe-extraction rules, and an extraction cache that extracts each member once.
- `units.py`, the one conversion module:
  - CGS factors;
  - non-dimensionalisation with the scales as arguments;
  - Reynolds number and reduced frequency;
  - the speed, rate, area, fourth-power-of-length, force and torque units it needs, added to the
    registry's unit table.
- Five loaders: Database S1, flybody clips, Melis robot, van Veen 2019 and Whitehead 2022. Each
  verifies its files first and returns values in the file's unit, with a basis for each.
- The check framework (`checks.py`), one check module per source family, the committed results
  `examples/fly_data/checks.json`, and the generated page `docs/fly/loader-checks.md`.
- Registry entries and code statements that the checks compare against, each with a locator and a
  second read.

Two requirements of `fly-data-inventory` are modified. The findings requirement changes as
follows:
- findings may cite a check;
- the findings check moves from `tests/` into `src/mosquito_cfd/fly/findings.py` (closes #280);
- six findings are added: `melis_robot_gravity_subtraction`, `van_veen_2019_wing_motion`, and
  one units finding for each source whose files carry no unit strings (`muijres_s1_file_units`,
  `flybody_2025_file_units`, `van_veen_2019_file_units`, `whitehead_2022_file_units`);
- the clip-mapping gate finding has three fixed states, one per outcome of the gate check, and
  its note holds its own state's phrase and neither other.

The generated-blocks requirement gains the third page and check evidence in the findings
block.

The spec deltas own the behaviour. `tasks.md` owns the steps, the commits and the pull requests.

## Decided by the user (2026-12-15)

1. **Maya et al. 2023**: registry values only, no loader. Only PDFs are available; there is no
   data deposit.
2. **Findings**: a new evidence kind for checks, and the findings check moves into `src/`
   (#280). Evidence names a check id, and the check's record names its data test, because only a
   result carries a pass or fail.
3. **The gate**:
   - The clip-mapping finding becomes `confirmed` if the committed gate check passes on every
     evasion clip within the spec's tolerances.
   - If the check fails, the fallback decided on 2026-12-14 is taken.
4. **Pull requests**: seven, plus the archive (`tasks.md`).
5. **Database S1 subtraction**:
   - `s1_robot_constant_offset` reports fits of the frequency series and names no cause.
   - No source prints the robot wing's density, so a density bound cannot show the subtraction is
     small.
   - `muijres_s1_force_inertial_and_gravity_subtraction` stays unresolved, so the agreed rule
     applies: stage 3 takes the Database S1 fallback unless the authors explain the series.
     While the Melis force unit is also unresolved, stage 3's comparison with measured forces
     falls back to the published revolving-wing CFD only.
   - The torque reference point stays unresolved, so stage 3 compares forces only.
6. **Database S1 outline**:
   - It is compared with two other planforms and reported, and the finding stays unresolved.
   - The comparison runs in PR 4a, after the van Veen loader.
7. **Downloads**: the Melis code's submodules and the Whitehead article, fetched 2026-12-15
   (`design.md`, "Downloads made before this proposal").
8. **Units scope**:
   - CGS conversion plus a generic non-dimensionalisation; no solver scales.
   - #279 stays separate.
9. **`van_veen_span`**: graded at the printed precision for every planform, with each extent
   recorded (see the spec).
10. **Test gate**: the full suite runs before every commit, with no exception for commits that
    change only documents.

## Stop points that need the user

This is the one list of stop points; `tasks.md` refers to it.

- **A failing `pass-fail` check on the data.**
  - Its record is committed only together with everything that depends on it, so the commit
    stays green. For the gate check, that is the finding's failed state and the design's
    fallback phrase.
  - Work then stops before anything else changes.
- **A check that raises on the data.** The fix is a code change with a new synthetic case,
  listed in the PR description. A raise is not a change of tolerance.
- **A tree-scanning guard that fires on a generated file.**
- **A `--write` rerun that changes anything other than `code_sha256`** (see `tasks.md`,
  "Changing a check").
- **`s1_body_pitch` failing in PR 2b**, before the gate check is written, since the gate reads
  its choice.
- **The full suite growing by more than five minutes** over the baseline recorded on PR 2a's
  last commit (#279).
- **An input a check needs that no source in hand prints.** Getting it is a new download.

## Deviations found in implementation

### Why each module framed by its name and length instead of the bytes alone, in `code_sha256`?

The spec read "the SHA-256 over the source files' bytes with LF line endings, sorted by module
name". Bytes alone, joined, give the same digest when code moves from the end of one module to the
start of the next, so a check's record would not go stale when its code changed module. Each
module now enters as its name, a NUL, its length in bytes, a NUL, then its LF bytes (PR 2a, task
3.1b). The set of modules and their order are unchanged.

### Why the family module's own top-level package as well as `mosquito_cfd.fly`, in the hashed set?

The tests build synthetic family packages outside `mosquito_cfd`, and the helper-change scenario
needs their helpers hashed. `hashed_modules` therefore walks `mosquito_cfd.fly` and the family
module's own top-level package. For a real family that package is `mosquito_cfd`: today no
`mosquito_cfd.fly` module imports a module outside `mosquito_cfd.fly`, so the set is the spec's.
Should one ever do so, that module is hashed too; a record then goes stale more often, never less.

### Why a `FILE_OF` class constant instead of reading the field's provenance entry, for a `file:` basis?

The basis test runs on the result classes, without data, but provenance belongs to a loaded
instance. Each class therefore declares, in `FILE_OF`, the `source_id`, `file` and, for a member,
`member` of each field with a `file:` basis; the basis test resolves the inventory node through
it and reports a `file:` basis with no `FILE_OF` entry. The per-loader test on a synthetic file
asserts that every `FILE_OF` origin of the result and of each record it holds is an input in its
provenance, so the entry names the file the values came from (PR 2a).

### Why a `SOURCE_ID` module constant beside `LOADER`?

The spec gave each loader `source_dir=None` defaulting to `paths.source_dir`, which reads
`FLY_DATA_ROOT`, so a session rooted elsewhere would load from the environment's root, not its
own. Each `load_*` module now also names its manifest source in `SOURCE_ID`, and
`loaded_session` calls the loader with `<session root>/<SOURCE_ID>`. The shared loader test
reports a `SOURCE_ID` that is not a manifest source (PR 2a review fix).

### Why the loaders a check takes are hashed through its parameters?

The spec put "its loaders" in the closure of the family module, but a family module reaches its
loaders only at run time, through the session, with no import, so the static walk found none and
a loader change left its checks' records current. A check now names each loader it takes as a
parameter, and `code_sha256(module, loaders)` adds the closure of each named `load_*` module; a
parameter that names no loader module is refused when the record is built (PR 2a review fix).

### Why registry reads are recorded inside `registry.value`?

The spec listed every registry entry a check reads. Recording only reads made through the checks
module's own helper missed a read made by calling `registry.value` directly, from a check or a
helper it calls. `registry.recording_reads()` now records each read inside `registry.value`
itself, so every read path is recorded; a test asserts it for each path (PR 2a review fix).

### Why no registry entry for the air's kinematic viscosity?

Task 5.3 lists the air's kinematic viscosity "from the source the design names", but the design
names no source, and neither robot paper (the article's references 25 and 29) prints one. A value
from another source would be a new download, which is a stop point. `s1_robot_operating_point`
needs it only in its fly branch, which runs only with a printed fly wing length and mean chord;
the 2014 article prints neither, so on the data that branch records `fly_geometry_printed` 0 and
the air's viscosity is not read. The failing case for a missing air viscosity still runs, on
synthetic registry entries. The entry is left to whichever stage first enters printed fly
geometry (user decision, 2026-12-17; PR 2b).

### Why a percent unit?

Task 5.1 enters the robot's steady force as a percentage of body weight, as the article prints
it, but the spec's table of new units has no percent. `UNIT_ALIASES` gains `%` (spelled `%` or
`percent`), dimensionless, and the factor table converts it to the empty unit by `10.0 ** -2`, so
`s1_robot_steady_force_weight` compares the stroke-mean force with the printed value in the
traces' own normalisation. A test covers the factor and the dimension (PR 2b, task 5.1).

### Why the #279 fix in PR 2b?

#279 was out of scope. The 5.2 registry entries made the blocks test's restatement scan, which
re-read every document line for every entry, grow past the stop point for the suite's time. The
scan now reads each line's numbers once; the pages it checks are unchanged byte for byte. The fix
is one test-only commit before 5.3, and the PR advances #279 (user decision, 2026-12-17).

### Why malformed inputs raise, and a failed power-law fit is recorded as not made?

The pre-merge review of PR 2b found inputs the spec did not cover, each leading to a record
that could not be written or a pass the data did not earn: a NaN time inside a body span passed
`time_step`, because Python's `max` drops it; a frame rate of zero or a zero-RMS Table S1 series
divided by zero; a NaN `force_norm` level became the steady column; a zero-norm quaternion gave
NaN medians; NaN-padded robot time bases were counted as samples, against the spec's own
convention; and `curve_fit` raised `RuntimeError` when it did not converge, so `--write` wrote
nothing. The spec now says that a value no condition can grade raises `ValueError` naming its
field, in a `pass-fail` check as in a report; that the robot time bases count their valid rows;
that a power-law fit that does not converge, or gives non-finite numbers, is recorded as not
made (user decision, 2026-12-18); and that the loader refuses a `seq`, time base, quaternion,
wing-angle or stimulus field whose shape does not fit the time grid and the sequences, and a
sequence whose wing fields are all NaN, which it already did. None of these inputs occurs in the
data, so no recorded result changed.

A re-review of that fix, by reproduction, found what it left open: the wing-angle check read the
frame rate without the same guard; counting a time base's valid rows also dropped a NaN at its
start or in its middle, which is not padding, and turned a refusal or a failure into a pass; and
infinite values, a NaN at the start of a stimulus trace, and a fit whose two sides differ in
number were still graded. The spec now names these too, and the loader also refuses an empty
`seq` and a `force_norm` that is not one level per force column. A data probe before the change
found none of them in the data. A second re-review found the printed wingbeat frequency guarded
in one check only, and a zero kinematic viscosity dividing by zero; every check now reads both
through one guard.

### Why the case table carries a synthetic registry, and the registered-path test needs data?

The Database S1 checks read the registry, and a case must control what they read: a `pass` or
`inside` case for the wing angles or the operating point needs printed values that no source in
hand prints (the fly's wing length, for one), or the Table S1 series in a form a case can move.
So a case may name a synthetic registry, swapped in only while that case runs; the registry
read seam is the one the checks already use. A recorded value may be a list (a value recorded
only in one branch), so the runner compares lists member by member, each member as a value of
its own kind. The 2a test that ran `--write` on an empty data root held only while no check was
registered; with the Database S1 checks registered it needs the data, so it now skips without
it, like the other data tests, and asserts the exit code the records imply.

### Why the clip positions' unit comes from the model's?

Task 6.1 asked for the flybody code's statement that clip positions are in centimetres. No line
of the code states a unit for the clips. The comment on the body's weight states the model's
length unit, and the flight task sets the walker at a clip's position with no scale factor, so
the clips are in the model's unit. The statement `flybody_clip_position_unit` quotes that
comment, and its note names the lines that carry a clip's position into the model unscaled. The
gate check `flybody_evasion_match` still tests the unit against Database S1.

### Why a check may read a git blob itself, and the record lists it?

`flybody_wing_pattern_from_fmech` reads fmech's `yan_1.txt` from a git clone, but a check's
arguments are loader results only, and a record listed only the inputs those results carry. A
loader for one text file would have needed a unit basis for its columns that no finding gives.
So `checks.read_source_blob` reads a blob of a git source at its manifest commit, under the root
that `build_record` takes from the session and opens with `checks.recording_blobs`, and each
blob read is listed among the record's inputs beside the loaded files.

## Impact

- **Affected specs:** a new capability, `fly-data-loaders`; `fly-data-inventory` is modified (two
  requirements).
- **BREAKING:** none. The findings check's functions move module; their behaviour changes only by
  the modified requirement.

### New files

- `src/mosquito_cfd/fly/`:
  - `units.py`, `extraction.py`, `results.py`, `checks.py`, `registered_checks.py`,
    `findings.py`;
  - `checks_muijres_s1.py`, `checks_flybody.py`, `checks_melis_robot.py`, `checks_van_veen.py`,
    `checks_whitehead.py`;
  - `load_muijres_s1.py`, `load_flybody.py`, `load_melis_robot.py`, `load_van_veen.py`,
    `load_whitehead.py`.
- `tests/`:
  - `test_fly_units.py`, `test_fly_extraction.py`, `test_fly_checks.py`, `_fly_check_cases.py`,
    `test_fly_loader_basis.py`, `test_fly_loaders.py` (the shared tests over every discovered
    loader);
  - one `test_fly_load_<source>.py` per loader, holding its synthetic tests and its per-check
    data tests.
- `examples/fly_data/checks.json`, `docs/fly/loader-checks.md`.
- `openspec/changes/add-fly-data-loaders/`.

### Modified files

| File | Change |
|---|---|
| `src/mosquito_cfd/fly/identify.py` | `extract_members` |
| `src/mosquito_cfd/fly/describe.py` | public guarded openers `open_mat5`, `open_hdf5` |
| `src/mosquito_cfd/fly/registry.py` | new units (and refusal of `deg/s` in entries); public `read_blob`; new quantities in `QUANTITIES` with their scan keywords; new entries, statements and field units |
| `examples/fly_data/sources.json`, `inventory/`, `second_reads/` | source `whitehead_2022_paper`; second reads |
| `examples/fly_data/findings.json` | settled findings; six new ids; the gate note's "fallback" phrase removed |
| `tests/conftest.py` | session fixtures: one extraction cache, shared loaded results |
| `tests/test_fly_findings.py` | imports the check from `findings.py`; new cases |
| `tests/test_fly_identify.py`, `tests/test_fly_describe.py`, `tests/test_fly_paths.py`, `tests/test_fly_registry.py`, `tests/test_fly_inventory.py`, `tests/test_fly_tracked.py` | new cases; the new source id |
| `tests/_fly_blocks.py`, `tests/test_fly_blocks.py` | the check-results page, its links, check evidence in the findings block |
| `docs/fly/sourced-values.md`, `docs/fly/data-inventory.md` | link to the new page; regenerated blocks |
| `docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md` | sections listed in `tasks.md` 5.7, 6.5, 6.6, 7.5, 8.5 and 11.1 |
| `openspec/project.md` | fly module and data lines; the test and checks commands |
| `docs/CHANGELOG.md` | one `[Unreleased]` bullet per code pull request |

### Not touched

- The mosquito's files: `src/mosquito_cfd/flight_scale.py`, its page and blocks,
  `examples/prelim_sweep*`, `examples/boundary_pilot` and `examples/settling_check`.
- Every file frozen by `add-production-box-settling` or `add-mosquito-reference-point`, including
  `docker/build-args.env`.
- `pyproject.toml`, `uv.lock`, CI workflows and Dockerfiles.

## Out of scope

- The solver's scales, CFD runs, and `vnl-playground` (stages 1 to 3).
- A Maya loader.
- The saccade clips' source data, which has no deposit.
- The Melis robot wing's outline, which is not in hand.
- #279, the slow blocks test.
- Contacting authors. The design's "Data still to find" section lists what each missing item
  holds up.
