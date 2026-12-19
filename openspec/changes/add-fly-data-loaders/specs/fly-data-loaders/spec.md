# fly-data-loaders

Loaders for the fly data sources recorded by
[fly-data-inventory](../fly-data-inventory/spec.md), the units module, and the
checks that confirm each loader's conventions.

## ADDED Requirements

### Requirement: Named archive members are extracted under the safe-extraction rules

`identify.extract_members(zip_path, members, dest)` SHALL check every member of the archive
under the member rules of `safe_extract` (names, link entries, encryption, declared sizes, the
byte and member limits). It SHALL refuse:
- a corrupt or empty archive (`UnsafeArchive`);
- a requested name that is not a member (`KeyError`);
- a requested member whose path, compared case-insensitively, already exists under `dest`
  (`FileExistsError`).

It SHALL write only the requested members, reading each with its size capped at the declared
size and refusing a member whose bytes exceed it (`UnsafeArchive`). Members are written into a
new temporary directory under `dest` and then moved into place one by one. When any rule is
broken, or a move fails, it SHALL leave `dest` as it was before the call: no member moved in by
this call and no temporary directory remain.

#### Scenario: Only the named members are written

- **GIVEN** a synthetic zip with three members, of which two are named
- **WHEN** `extract_members` runs
- **THEN** exactly the two named members exist under `dest`, with their bytes

#### Scenario: Repeated calls fill one destination

- **GIVEN** two calls into the same `dest` naming disjoint members
- **WHEN** both run
- **THEN** all named members exist, and a third call naming a member already present, or one
  differing from it only in letter case, raises `FileExistsError`

#### Scenario: Any unsafe member stops extraction and leaves the destination as it was

- **GIVEN** synthetic zips where:
  - a named member has an absolute name, a `..` part, a backslash, a link entry, encryption, a
    declared size over the limit, or more bytes than it declares;
  - an unnamed member breaks a rule;
  - the archive has more members than the member limit (patched small);
  - a named member is missing;
  - the archive is corrupt or empty;
  - and a valid archive where the move of the second member fails
- **WHEN** `extract_members` runs
- **THEN** it raises (`KeyError` for the missing name, `OSError` from the failed move,
  `UnsafeArchive` otherwise), and `dest` holds exactly what it held before

### Requirement: Loaders read only verified files, through the guarded openers, executing nothing

Each `load_*` module SHALL name its loader function in a module constant `LOADER`, with the
signature `(source_dir=None, manifest=None, cache=None)`: the source directory and manifest
default to `paths.source_dir` and `sources.load_sources()`, and the extraction cache is
optional. Each `load_*` module SHALL also name, in a module constant `SOURCE_ID`, the manifest
source it reads; the session loads it from `<session root>/<SOURCE_ID>`. A `load_*` module
without a callable `LOADER`, or whose `SOURCE_ID` is not a manifest source, is reported by the
shared loader test. Each loader
SHALL pass
every file it opens through `sources.verify_file` before opening it, and extract archive members
only through `extract_members`, either directly or through the cache.

The openers are:
- MAT v5 files: `describe.open_mat5`, which applies the MAT v5 size guard before
  `scipy.io.loadmat`;
- HDF5 and MAT v7.3 files: `describe.open_hdf5`, read-only and without file locking; links are not
  followed, so a soft or external link where a dataset is expected is refused;
- `.npy` files: `numpy.load` with `allow_pickle=False`;
- files in a git repository: `registry.read_blob(repo, commit, path)`, the registry's object
  reader made public, with the commit taken from the manifest.

No module under `mosquito_cfd.fly` SHALL import h5py or scipy at import time. The requirement
"Untrusted content is never executed or followed" of `fly-data-inventory` applies to every
loader. A field or archive member the loader needs that is missing SHALL raise `ValueError` naming
it; a loader turns the `KeyError` of `extract_members` into that `ValueError`.

`extraction.ExtractionCache(root)` SHALL extract each requested archive member at most once into
one temporary directory. `close()` removes that directory. A loader SHALL verify the archive on
every call, before it asks the cache for a member, even when the cache already holds it.

#### Scenario: A file that fails verification is never opened

- **GIVEN** for each discovered loader, in one parametrised test in `tests/test_fly_loaders.py`
  whose expected loader set is written in the test:
  - a source directory whose file has the manifest's size but another SHA-256;
  - for each archive loader, the same with an extraction cache that already holds the member
    from a valid archive
- **WHEN** the loader is called
- **THEN** it raises the `ValueError` from `verify_file`, and a spy on the openers,
  `numpy.load` and `zipfile.ZipFile` records no call

#### Scenario: A missing archive member is named

- **GIVEN** for each archive loader, a valid archive without one member the loader needs
- **WHEN** the loader is called
- **THEN** it raises `ValueError` naming the member

#### Scenario: The guarded openers refuse what they must

- **GIVEN** inputs that must be refused:
  - a MAT v5 file declaring more bytes than the guard allows;
  - an HDF5 file whose expected dataset is a soft link;
  - a pickled object `.npy`;
  - for each loader, a file missing one field the loader needs
- **WHEN** the openers or loaders read them
- **THEN** each raises before the content is loaded, naming the file or field

#### Scenario: Git reads go through the hardened reader

- **GIVEN** a temporary repository with a replace ref over the blob and a promisor remote
  configured, and a commit missing from it
- **WHEN** `read_blob` reads the blob, and then the missing commit
- **THEN** it returns the original bytes without fetching, and raises for the missing commit

#### Scenario: The extraction cache extracts once and cleans up

- **GIVEN** a spy on `extract_members` and a synthetic archive
- **WHEN** the cache is asked for the same member twice and then closed
- **THEN** `extract_members` was called once and the cache's directory no longer exists

#### Scenario: Importing the fly modules loads neither h5py nor scipy

- **GIVEN** a fresh interpreter
- **WHEN** every module under `mosquito_cfd.fly` is imported, as the existing import test does
  by walking the package
- **THEN** neither `h5py` nor `scipy` is in `sys.modules`

### Requirement: Loaded arrays carry their unit, the basis for that unit, and their provenance

Each loader SHALL return a frozen dataclass built on the shared result mixin, `LoadedResult` in
`src/mosquito_cfd/fly/results.py`, a module that imports no `checks` or `load_*` module.
- Its array fields are the dataclass fields annotated `numpy.ndarray` (read with
  `typing.get_type_hints`); a scalar setting such as a frame rate is a 0-d array. They own their
  data and are not writeable.
- A keyed collection (per sequence, per run, per planform, per movie) is a `MappingProxyType`
  whose values are themselves frozen record dataclasses built on the mixin, and a sequence is a
  tuple. Assigning into either raises.

Each class declares two class-level constants:
- `UNITS`: for each array field, its unit as `registry.normalise_unit` accepts it, or `"1"` for a
  dimensionless or normalised quantity;
- `BASIS`: for each array field, how its unit and sign are known. The basis is exactly one
  of:
  - `file:<path>`: the path is a node of the inventory of the file or member the field's
    provenance entry names (its `source_id`, `file` and, for a member, `member`), as the
    class's `FILE_OF` entry for the field states them, and that node
    carries a unit attribute (`inventory.UNIT_ATTRIBUTE_NAMES`) whose value, normalised, equals
    the field's unit in `UNITS`;
  - `field_unit:<name>`: a `FieldUnit` in `FIELD_UNITS`;
  - `statement:<name>`: a statement in `STATEMENTS` not read as `not stated`;
  - `check:<id>`: a check whose committed record has `result` `pass`, and whose definition lists
    this class and field among those it settles, with the unit in `UNITS` (for a candidate
    check, the unit string the committed record holds under the value the definition names);
  - `unresolved:<finding id>`: a finding whose committed status is `unresolved`; the unit in
    `UNITS` is then the one inferred so far;
  - `index`: only for an integer array of indices, counts, frame numbers, sequence labels, flags
    or categorical codes, whose unit is `"1"`. A loader returns such an array as `int64`, casting
    an integer-valued float or unsigned array and raising `ValueError`, naming the field, on a
    value that is not an integer. A setting with a physical unit (an angle, a speed) never takes
    `index`.

An array whose parts differ in unit or basis (a time column beside angle columns, angles beside
their rates, positions beside a quaternion, linear beside angular velocity, force rows beside
torque rows) SHALL be returned as
separate fields, one per part, each with its own unit and basis. Text labels, such as trajectory
types, are returned as tuples of `str`, which are not array fields and need no basis.

`unit_of(field)` SHALL return the field's unit and basis. It SHALL raise `ValueError` for a field
whose basis is `unresolved:`, so no code takes such a unit as known.

Each result instance SHALL carry `provenance`, with one entry per input read:
- for a file: its `source_id`, `file` and SHA-256, which equal the manifest's;
- for an archive member: also its `member`, with the archive's SHA-256 (equal to the manifest's)
  and the member's own SHA-256 recorded for information;
- for a git blob: its `source_id`, `path` and `commit`, which equal the manifest's.

Values SHALL be returned in the unit the file holds them in; only `units.py` converts.

A file without unit strings gives its fields no `file:` basis. Their basis names the source's
units finding (`muijres_s1_file_units`, `flybody_2025_file_units`, `van_veen_2019_file_units`,
`whitehead_2022_file_units`), or another finding that covers the field, until a check settles
them; a field that no check grades keeps that basis. Every array field of every result class
has a basis; there is no default.

The committed result classes, including record classes, are discovered as every subclass of the
mixin defined in a `mosquito_cfd.fly.load_*` module. A test that runs everywhere SHALL report:
- a discovered set different from the expected set written in the test;
- a frozen dataclass in a `load_*` module that is not built on the mixin;
- an array field without a `UNITS` or `BASIS` entry, and a key that is not a field;
- an unknown prefix, and a basis naming something that does not exist;
- a statement read as `not stated`;
- a check whose committed result is not `pass` (a `report` result included);
- a `check:` basis on a field the check's definition does not list, or whose `UNITS` entry
  differs from the unit the definition gives it, or, for a candidate check, from the unit string
  its committed record holds (a record lacking that value is reported too);
- an `index` basis whose unit is not `"1"`;
- an `unresolved:` basis naming a finding that is not `unresolved`.

The dtype half of the `index` rule is a property of loaded instances: the shared loader test
(`tests/test_fly_loaders.py`) asserts on each loader's synthetic result, and a data test asserts
on `fly_loaded`, that every `index` field is `int64`.

#### Scenario: The committed loaders' bases are complete and resolve

- **GIVEN** every discovered loader result class, the registry, the committed findings and the
  committed check results
- **WHEN** the basis test runs
- **THEN** the discovered set equals the expected one, every array field has a unit and a basis,
  and every basis resolves as the rule above requires

#### Scenario: Bad bases are reported

- **GIVEN** synthetic tables with:
  - a field missing from `BASIS`, and a key that is no field;
  - the prefix `guess:`;
  - a check with result `fail`, a check with result `report`, and a missing check;
  - a passing check whose definition does not list the field, and one that lists it with
    another unit;
  - a passing candidate check whose record holds another unit string under the named value, and
    one whose record lacks that value;
  - an `index` basis whose unit is `"m"`;
  - a missing `FieldUnit`;
  - a missing statement, and a statement read as `not stated`;
  - a `file:` path the inventory lacks, one present only in another file's inventory, one whose
    node has no unit attribute, and one whose unit attribute differs from `UNITS`;
  - an `unresolved:` basis naming a `confirmed` finding;
  - a frozen dataclass in a `load_*` module not built on the mixin
- **WHEN** the basis test runs
- **THEN** it reports each, naming the field

#### Scenario: Results are frozen, read-only, and in the file's unit

- **GIVEN** a synthetic file for each loader
- **WHEN** it is loaded
- **THEN**:
  - assigning a field raises `FrozenInstanceError`;
  - assigning into an array raises `ValueError`;
  - assigning into a keyed collection or a tuple raises `TypeError`;
  - each array owns its data;
  - the values equal the stored values unscaled;
  - the provenance equals the manifest's, and every `FILE_OF` origin is an input in it;
  - `unit_of` raises for a field with an `unresolved:` basis;
  - every `index` field is `int64`

### Requirement: Units are converted in one module

`registry.UNIT_ALIASES` SHALL gain these units and spellings, with their dimensions. The
registry's existing tests SHALL keep passing.

| Units (spellings) | Dimension |
|---|---|
| speed `m/s`, `cm/s`, `mm/s` | `length/time` |
| angular rate `deg/s` | `angle/time` |
| area `m^2`, `cm^2`, `mm^2` | `length^2` |
| fourth power of length `m^4`, `mm^4` | `length^4` |
| force `N`, `mN`, `uN` (also `µN` with U+00B5 and `μN` with U+03BC), `dyn` | `mass*length/time^2` |
| torque `N m` (also `N·m`), `N mm` (also `N·mm`), `mN mm` (also `mN·mm`), `dyn cm` (also `dyn·cm`), with `·` U+00B7 | `mass*length^2/time^2` |

`deg/s` is for loader units only: a registry entry in `deg/s` SHALL be refused, so the
registry's convention rule for rates is unchanged.

`src/mosquito_cfd/fly/units.py` SHALL hold a factor table from every canonical unit of
`UNIT_ALIASES` to centimetre-gram-second units. Every factor equals `10.0 ** k` for an integer
`k`, or `math.pi / 180` for degrees and degrees per second. The module provides five functions:
- `to_cgs(value, unit)` → `(value_in_cgs, cgs_unit)`:
  - it accepts a real number or a `numpy` array of any sign;
  - it raises `ValueError` for an unsupported unit;
  - degrees and radians convert to radians, and `deg/s` and `rad/s` to `rad/s`;
  - `Hz` and `kHz` convert to `Hz`; `fps` and `s^-1` keep their unit; no cyclic rate becomes
    angular, and no angular rate becomes cyclic;
- `registry_cgs(name, registry=None)`:
  - it reads through `registry.value(name)` and the entry's unit, so every refusal of `value`
    applies (no value, a qualifier other than `=`, a value not in effect, an unresolved conflict);
  - a list entry converts element by element;
- `nondimensionalise(value, unit, *, length, time, mass)`:
  - each scale is a `(value, unit)` pair of the right dimension;
  - it divides by the product of scales that the unit's dimension gives;
  - it raises `ValueError` for a non-positive or non-finite scale, a scale of the wrong dimension,
    a dimension that contains `angle`, a dimension equal to `1/time` (a rate whose cycle
    convention would be lost), and a dimension it cannot split into length, time and mass;
- `reynolds_number(speed, length, kinematic_viscosity)` = speed × length / kinematic viscosity;
- `reduced_frequency(frequency, length, speed)` = π × frequency × length / speed:
  - this is the definition `flight_scale.reduced_frequency` uses;
  - the frequency's unit, as given and normalised by `registry.normalise_unit` but before any
    conversion, SHALL be `Hz` or `kHz`; an angular rate, `s^-1` and `fps` are refused.

Dimensions are read from `UNIT_ALIASES` itself, not from a helper that merges angular and cyclic
rates. Each `(value, unit)` argument of the last two functions is converted through `to_cgs` and
its dimension checked. Values are validated as `flight_scale._positive_real` validates them
(bool, non-real, non-finite and non-positive refused), without importing or editing
`flight_scale`. The module holds no default scale; stage 3 chooses the solver's scales.

#### Scenario: New spellings normalise

- **GIVEN** each spelling in the table above, and a registry entry in `deg/s`
- **WHEN** `registry.normalise_unit` reads each spelling, and the entry is constructed
- **THEN** each spelling gives the canonical unit and the dimension in the table, and the entry
  raises `ValueError`

#### Scenario: Factors are exact

- **GIVEN** each canonical unit of `UNIT_ALIASES`
- **WHEN** its factor is read
- **THEN** it equals `10.0 ** k` for its integer `k`, or `math.pi / 180` for degrees and degrees
  per second, and converting keeps the unit's dimension

#### Scenario: Unsupported or mismatched input is refused

- **GIVEN** inputs that must be refused:
  - an unknown unit;
  - a length scale in seconds, a zero scale, a `nan` scale;
  - `True` as a speed;
  - `rad/s`, `deg/s`, `s^-1` and `fps` as a frequency for `reduced_frequency`;
  - and `rad/s`, `Hz`, `s^-1` and a length-per-angle unit given to `nondimensionalise`
- **WHEN** the functions are called
- **THEN** each raises `ValueError`

#### Scenario: Negative values, arrays and rates convert

- **GIVEN** a negative position in millimetres, an array of angles in degrees, a rate in
  `deg/s`, and a frequency in `kHz`
- **WHEN** `to_cgs` is called
- **THEN** it returns the scaled values with their signs, in centimetres, radians, `rad/s` and
  `Hz`

#### Scenario: Dimensionless groups and scaling follow their definitions

- **GIVEN** made-up speed, length, viscosity, frequency, density and force in mixed units
- **WHEN** `reynolds_number`, `reduced_frequency` and `nondimensionalise` are called
- **THEN** each equals its definition evaluated by hand in CGS, written in the test as a literal,
  within a relative 1e-12; each is unchanged, within the same tolerance, when the inputs are given
  in other units of the same dimension

#### Scenario: Registry values convert through the registry's refusals

- **GIVEN** a synthetic registry with:
  - an entry in millimetres;
  - a list entry in degrees;
  - an entry with no value;
  - an entry whose qualifier is `≈`;
  - an entry not in effect;
  - an entry with an unresolved conflict
- **WHEN** `registry_cgs` is called on each
- **THEN** the first two convert and the other four raise as `registry.value` raises

### Requirement: Checks are defined functions with synthetic pass, fail and boundary cases

Each check SHALL be a function in a module `src/mosquito_cfd/fly/checks_<family>.py`, defined with
the `checks.check` decorator. The decorator records the check's definition into a registry
object, by default `checks.DEFINED`. A definition holds:
- the check's id and kind;
- its role, one of `convention` (it confirms a sign, unit, frame or time base, from a value that
  itself drove the experiment, so it is not independent validation), `cross-source` (it compares
  two sources), `internal` (it compares a file with itself) and `report`;
- its named conditions, each with its tolerance as text and a flag saying whether that tolerance
  is numeric (a number, or a number of printed digits); the coverage test reads the flag;
- for each recorded value, the absolute tolerance used when results are rebuilt, which is
  non-zero for every fitted or measured float, and zero only for integers, strings and exact
  relations. The writer refuses a float value whose tolerance is zero unless its definition marks
  it `exact`;
- the fields it settles: for each, the result class (the class object, which the family module
  imports from its loader), the field, and either the unit it grades or, for a candidate check
  that chooses the unit, the name of the recorded value holding the chosen unit as a unit
  string; and whether it grades the field's unit and sign, or its unit only (a `check:` basis on
  a field settled for its unit only leaves the sign to the design, which names it as open). Only
  a `pass-fail` check lists any, and only fields whose unit or sign one of its conditions
  grades, read in one of these ways:
  - in full;
  - for an array of several columns or several trajectories stored and processed alike, in one
    of them;
  - over a part of every trajectory that the check's definition states (such as the samples
    before a stimulus);
- the node id of its data test.

The decorator SHALL raise `ValueError` when it is given a settled field whose class is not a
result class built on the mixin, a field that is not an array field of that class, an entry
giving both a fixed unit and a recorded-value name or neither, a fixed unit different from the
class's `UNITS` entry, a recorded-value name that is not among the check's recorded values, or
any settled field on a `report` check. Unit strings are compared after
`registry.normalise_unit`.

In the family requirements below, a check's **Settles** line lists exactly the fields its
definition names as settled, each in the unit of its `UNITS` entry unless the line names a
recorded unit string; a check without one names none. A test per family SHALL compare each
definition's settled set with a literal set written in the test from its **Settles** line.

`checks.discover()` SHALL import every `mosquito_cfd.fly.checks_*` module, found with `pkgutil`,
so `DEFINED` never depends on what a test happened to import. A test SHALL report a discovered
set of check modules different from the expected set written in the test.

`REGISTERED`, in `src/mosquito_cfd/fly/registered_checks.py`, SHALL name the ids that are run
and recorded; a defined check need not be registered. `checks.main` imports that module by name
at run time, with no static import, so registering a family changes no record's `code_sha256`.
Checks are written over explicit inputs: loaded results, registry entries and, where the spec
says so, another check's result on the same loaded data, which the check calls.

- A `pass-fail` check returns `pass` or `fail`, its values, and `failed`, the names of the
  conditions that failed (empty on a pass).
- A `report` check returns its values. Its **Inputs** are of two kinds, which the spec names: a
  required input, whose absence or wrong dimension raises `ValueError` naming it, and a branch
  input, whose absence selects a branch the spec states and raises nothing.
- A check that compares candidate readings SHALL evaluate every candidate the spec lists and
  record the one chosen. Each other candidate must miss by the margin the spec states; when one
  does not, the condition `margin` fails.

`tests/_fly_check_cases.py` SHALL hold, for every defined check, synthetic cases labelled:
- `pass`: for a `report` check, its values compared with a literal hand evaluation on made-up
  inputs;
- `fail:<condition>`, one per named condition, whose `failed` must contain that condition; for a
  `report` check, `fail:<input>`, a missing or wrong-dimension input named in the spec, for which
  the check must raise naming that input;
- `inside:<condition>` and `outside:<condition>` for each condition with a numeric tolerance,
  each within a tenth of that tolerance of its edge. The `inside` case must not fail that
  condition, and the `outside` case must fail it. A condition with two bounds (such as "at least
  3 times, and at least 0.5") has one pair per bound, labelled `inside:<condition>:<n>` and
  `outside:<condition>:<n>`, the other bound held far from its edge.

A parametrised runner SHALL run every case and assert its label. Synthetic checks defined inside
tests use their own registry object, never `checks.DEFINED`.

#### Scenario: Every defined check has its synthetic cases, and each case does what its label says

- **GIVEN** the discovered checks and the case table
- **WHEN** the coverage test and the case runner run
- **THEN** they report:
  - a defined check without a `pass` case;
  - a named condition without a `fail` case, or a numeric one without both `inside` and
    `outside` cases;
  - a case naming a check, condition or input that does not exist;
  - a case whose outcome differs from its label, including an `outside` case that fails only
    on another condition

#### Scenario: A check with no clear candidate fails on its margin

- **GIVEN** a synthetic input on which two candidates of a candidate check lie within the margin
  of each other
- **WHEN** the check runs
- **THEN** its result is `fail` and `failed` contains `margin`

#### Scenario: Synthetic definitions stay out of the real registry

- **GIVEN** a test that defines a synthetic check, including one with an id already defined
- **WHEN** the tests run in any order, alone or together
- **THEN** `checks.DEFINED` is unchanged, and a duplicate id within one registry object raises
  `ValueError`

#### Scenario: Bad settled-field lists are refused when the check is defined

- **GIVEN** synthetic definitions, in their own registry object, listing as settled: a class not
  built on the mixin, a field the class lacks, a fixed unit other than the class's `UNITS` entry,
  a recorded-value name the check does not record, and any field on a `report` check
- **WHEN** each is defined
- **THEN** the decorator raises `ValueError` naming the check and the field

### Requirement: Check results are recorded, rebuilt where the data is present, and kept in step with the checks

`python -I -m mosquito_cfd.fly.checks --write [--out PATH]` SHALL run `checks.main(argv, checks=None)`.
With `checks=None`, `main` SHALL:
- refuse to run without `FLY_DATA_ROOT`;
- discover and run every registered check on the loaded data;
- write `PATH`, by default `examples/fly_data/checks.json`.

The argument `checks` is a test seam: given a list of synthetic checks and their inputs, `main`
runs those and does not read `FLY_DATA_ROOT`.

The file holds `{"schema": 1, "checks": [...]}` with exactly one record per registered check,
sorted by `id`. It is serialised as `json.dumps(data, sort_keys=True, indent=2,
ensure_ascii=False) + "\n"`, in UTF-8 with LF line endings. Each record holds:
- `id`, `kind`, `role`, `conditions` (the named tolerance texts) and `test` (a node id with
  forward slashes), copied from the check's definition;
- `code_sha256`: the SHA-256 over the source files with LF line endings, sorted by module
  name, each entering as its name, a NUL, its length in bytes, a NUL and its bytes, of the
  check's family module and every module of `mosquito_cfd.fly`, or of the family module's own
  top-level package, that it imports, directly or
  through another, which includes `checks.py`, `units.py`, `registry.py` and any other family
  module whose check it calls, together with the same closure of each loader the check takes:
  each parameter of the check names a `load_*` module of the family's package, and a parameter
  that names none is refused. The imports are found statically: an `ast` walk of
  each module's source that includes imports inside functions, repeated over each module found
  until no new module is found. The walk resolves every import form to the submodule it names:
  `import a.b`, `from a import b`, `from . import b` and `from .b import f`;
- `result`: `pass` or `fail` for `pass-fail`, `report` for `report`, and `failed`;
- `values`: named numbers rounded with `float(f"{v:.12g}")`, strings, or lists of these; NaN,
  infinities and bools are refused at write time, and so are a value the definition does not
  declare and a declared value not recorded;
- `inputs`: the provenance of every file, member and blob read, as the loaders give it, and
  each git blob the check reads itself with `checks.read_source_blob`, which reads under the
  root `build_record` gives it from the session through `checks.recording_blobs` (a session
  without a root lets no blob be read), each in exactly one of three forms: a file `{source_id, file, sha256}`, a member, which adds
  `member` and `member_sha256`, or a blob `{source_id, path, commit}`, a blob only for a git
  source and a file or member only for any other; a loaded value without provenance, or with an
  entry of no form, is refused at write time;
- `registry`: each registry entry read through `registry.value`, including those read by any
  check it calls, with its name and its value as read.

When a check raises, `main` SHALL exit non-zero, leave the output file unchanged, and close its
extraction cache. When a `pass-fail` check fails, `main` SHALL write the record with `result`
`fail` and exit non-zero.

A committed `fail` record is allowed. No `confirmed` or `refuted` finding may cite it, and no
loader basis may rely on it.

A test that runs everywhere SHALL report:
- a file not equal to its canonical serialisation, or containing a carriage return;
- a malformed record, or a duplicate or unsorted id;
- a registered check without a record, and a record without a registered check;
- a record whose `kind`, `role`, `conditions`, `test` or `code_sha256` differs from the current
  definition and code;
- a value not rounded as above;
- an input whose SHA-256 or commit differs from the manifest, and an input holding a path that is
  absolute under either Windows or POSIX rules;
- a `registry` item whose value differs from the current registry;
- a `test` whose file and top-level function do not exist, or whose function does not take the
  session fixture `fly_loaded` (read with `ast`, without importing the test module; a
  parametrised id is matched on its function name).

Each check's data test, `test_<check id>_on_data`, SHALL take the session fixture `fly_loaded`,
rebuild that check's record on the data, and compare it with the committed record. It reports a
`result`, `failed`, `inputs` or `registry` that differs, or a value differing by more than `1e-9 × max(|a|, |b|)` plus
that value's absolute tolerance. A committed `fail` record therefore keeps its data test green
for as long as the data still fails the same way.

#### Scenario: A failing check is recorded and the command fails

- **GIVEN** a synthetic check that fails, and an output path in `tmp_path`
- **WHEN** `checks.main(["--write", "--out", path], checks=[...])` runs
- **THEN** the record's `result` is `fail`, `failed` names the condition, and the return code is
  non-zero

#### Scenario: A check that raises writes nothing and cleans up

- **GIVEN** a synthetic check whose loader raises `ValueError`, an output file holding sentinel
  bytes, and the temporary directory redirected into `tmp_path`
- **WHEN** `main` runs
- **THEN** the return code is non-zero, the output file still holds the sentinel bytes, and no
  extraction directory remains

#### Scenario: The command refuses to run without the data root

- **GIVEN** an environment copied from `os.environ` without `FLY_DATA_ROOT`, and `--out` naming
  a file in `tmp_path` holding sentinel bytes
- **WHEN** `python -I -m mosquito_cfd.fly.checks --write --out <file>` runs as a subprocess
- **THEN** it exits non-zero, the file still holds the sentinel bytes, and the committed results
  file is byte for byte unchanged

#### Scenario: Results are checked without the data

- **GIVEN** results with each problem the rule above lists, including:
  - a carriage return and a non-canonical indent;
  - a changed `code_sha256`, and a changed condition text;
  - a value with more than 12 significant digits, and a NaN;
  - an input holding `Z:\x` and one holding `/x`, a git input with another commit, and a changed
    registry value;
  - a `test` whose function does not take `fly_loaded`
- **WHEN** the results check runs
- **THEN** it reports each

#### Scenario: A helper change makes a record stale

- **GIVEN** a synthetic family module whose check calls a helper in another fly module, which
  imports a second helper inside a function
- **WHEN** only the first helper's source changes, and then only the second's
- **THEN** the computed `code_sha256` changes each time

#### Scenario: The committed results match a rebuild

- **GIVEN** `FLY_DATA_ROOT` set and the data present
- **WHEN** the data tests run
- **THEN** every record's `result`, `failed` and values equal the committed ones within the rule
  above

### Requirement: Check results are rendered on a generated page linked from the other fly pages

`docs/fly/loader-checks.md` SHALL hold a hand-written introduction that says:
- what a check is, and that a check is listed only after it has run on the data;
- what the roles mean, and that a `convention` check is not independent validation;
- what `pass`, `fail` and `report` mean: a committed `fail` is a recorded fact, and a `report`
  never settles a unit;
- that every number on the page comes from `examples/fly_data/checks.json`;
- the two regeneration steps: the checks command, then `tests/_fly_blocks.py`;
- what the page may be relied on for;
- links to the other two fly pages.

It also holds a generated block listing each check's id, role, kind, result, failed conditions,
condition texts and values. The block is rendered from the committed results under the
"Generated blocks equal their rendering" rule of `fly-data-inventory`.

`docs/fly/data-inventory.md` and `docs/fly/sourced-values.md` SHALL each link to the page in
their hand-written introductions. Other fly documents SHALL name checks by id instead of restating
their values.

#### Scenario: The page equals its rendering and is linked

- **GIVEN** the committed results and the three fly pages
- **WHEN** the blocks test runs
- **THEN**:
  - the block equals the rendering;
  - changing any one of a record's id, role, kind, result, failed conditions, condition texts or
    values changes it;
  - each of the other two pages links to `loader-checks.md`;
  - a finding citing a check renders it as `check` with the id in backticks

### Requirement: Tests that read downloaded data skip visibly and share one extraction per session

A test that reads downloaded data SHALL depend on the `fly_data_root` fixture, or on the
session-scoped fixture `fly_loaded`, which calls `fly_data_root_value()` and skips with the same
reason. It therefore skips when `FLY_DATA_ROOT` is unset and fails when the root is refused.

`fly_loaded` SHALL hold one `ExtractionCache`, closed at teardown, and one loaded result per
loader, loaded on first use. The data tests use it. It is a thin wrapper over the context manager
`checks.loaded_session(root)`, which yields that object (exposing its cache) and closes the
cache on exit, so the behaviour is tested on the context manager directly. `loaded_session` finds
the loaders by importing every `load_*` module of a package, by default `mosquito_cfd.fly`,
through `pkgutil` and `importlib` by name at run time, with no static import. It calls each
module's `LOADER` and keys the result by module name. The package is a parameter, so a test can
point it at a synthetic package.

Since every family module imports `checks`, a static import there would put every loader into
every check's `code_sha256`. `checks.closure_problems(module, package)` SHALL return every
`load_*` module and `registered_checks` found in the static import closure of `module`, by the
same walk that `code_sha256` uses. A test SHALL assert that it returns nothing for
`mosquito_cfd.fly.checks`.

Every loader and check SHALL also have synthetic tests that run in CI. Their files are written
with `scipy.io`, `h5py`, `numpy` and `zipfile`, and git reads use a temporary repository
committed with an explicit identity.

#### Scenario: Data tests skip without the data

- **GIVEN** `FLY_DATA_ROOT` unset
- **WHEN** the fly tests run
- **THEN** every data-reading test is skipped with the fixture's reason and every synthetic test
  runs

#### Scenario: The session fixture closes its cache

- **GIVEN** `checks.loaded_session` on a synthetic root, with one member extracted through the
  cache it exposes
- **WHEN** the `with` block exits, normally and by an exception
- **THEN** each time its `ExtractionCache` is closed and its directory no longer exists

#### Scenario: Loaders are found at run time, never imported by the checks framework

- **GIVEN** a synthetic package holding two `load_*` modules, each with `LOADER`, and a
  `checks`-like module that reaches one of them and a `registered_checks` module, once by each
  import form, at top level and inside a function; and the real package
- **WHEN** `loaded_session` is pointed at the synthetic package, and `closure_problems` runs on
  the synthetic `checks`-like module and on `mosquito_cfd.fly.checks`
- **THEN** the session loads exactly the two synthetic loaders, keyed by module name;
  `closure_problems` names the reached modules for every import form in the synthetic package,
  and returns nothing for the real one

### Requirement: The Database S1 loader

`load_muijres_s1()` SHALL read `muijres_2014_s1` (`1248955s1.zip`, member
`FRUITFLY_LOOMINGRESPONSE_DATABASE.mat`). It reads:
- `/settings_variables/*`;
- `/body_data/t`, `/body_data/pos` and `/body_data/qbody`;
- `/wing_data/stroke_L`, `/wing_data/dev_L`, `/wing_data/pitch_L` and their `_R` twins, and
  `/wing_data/wing_length_LnR`;
- every field under `/robotForcesTorques/*`;
- `/stimulus_data/teta`;
- `/wing_model/*`.

For each sequence it SHALL return the valid (non-NaN) span of the body fields and of the wing
fields, each with its start index, and the sequence's `seq` row. A sequence whose body fields or
whose wing fields are all NaN, or whose valid body or wing samples form more than one span, SHALL
raise `ValueError` naming it. A
`/settings_variables/seq` that is not one row of two per sequence or holds no sequence, a
`/robotForcesTorques/ForceModulations/force_norm` that is not one level per `Fz_norm_all`
column, and a `/body_data/t`,
`/body_data/qbody`, six `/wing_data` angle fields or `/stimulus_data/teta` whose shape does not
fit the time grid of `/body_data/pos` and the sequences, SHALL raise `ValueError` naming the
field. The
quaternion is returned in the file's order. Frame numbers (`trigger_frame`, `frame_end`) are
returned as stored, with no shift between MATLAB's count from 1 and Python's from 0.

The bases, until the Database S1 checks and the gate settle a field, are:
- `unresolved:muijres_s1_angle_definitions`: `/body_data/qbody`, the six `/wing_data` angle
  fields, and the `ForceModulations` stroke, deviation and rotation fields;
- `index`, cast to `int64`: `/settings_variables/seq`, `trigger_frame` and `frame_end`, the 0/1
  flags `expansion/stepwise` and `poststim_OFF`, and `/wing_model`'s `nr_sect` and
  `nr_timepoints`;
- `field_unit:` for a field whose unit a `FieldUnit` from the supplement states;
- `unresolved:muijres_s1_file_units`: every other array field, including the settings with a
  unit (such as `strokeplane_angle`), the body positions, velocities and accelerations, the other
  robot traces, the roll and pitch series' angles, `/wing_model`'s outline and `teta`.

#### Scenario: Valid spans are found and malformed sequences refused

- **GIVEN** a synthetic database with one sequence padded with NaN at both ends, one all NaN, and
  one with two valid spans
- **WHEN** the loader reads it
- **THEN** the first returns its span and start index, and the other two raise naming the
  sequence

### Requirement: The Database S1 checks

These checks SHALL run on the Database S1 loader's result, with the tolerances below. Each bold
name is a named condition; a check's other conditions are named in the text.

These conventions apply to every check below:
- the robot's period is `N × dt` for a trace of `N` samples at spacing `dt`;
- a robot trace's samples are its valid rows, those before its trailing NaN padding, since the
  `_all` and `_freq` series and `t_INCfreq` are padded with trailing NaN to a common length; a
  NaN before a valid row is not padding;
- a "stroke mean" is the mean over the whole wingbeats a trace's valid rows hold;
- the steady column of the `ForceModulations` series is the column whose `force_norm` is nearest
  1, and "the steady robot" means that column;
- a value no condition can grade raises `ValueError` naming its field, in a `pass-fail` check as
  in a report: a frame rate, wingbeat frequency or kinematic viscosity that is not a positive
  finite number, a time inside a sequence's body span that is not a number or is missing, a
  `force_norm` level that is not a number, a NaN in a robot trace before a valid row, a valid
  row or a time spacing that is not finite, a body quaternion that is not finite or has zero
  norm, a wing angle in a sequence's span that is not finite, a stimulus trace whose first value
  is not finite, a Table S1 series that is zero at every phase, and a fit whose values are not
  finite or differ in number, or whose abscissae are all equal. Conditions grade only finite
  inputs, so a record holds no NaN.

In the **Settles** lines, fields are named by their path in the file.

- `s1_settings_vs_print` (`pass-fail`, role `cross-source`):
  - **`frame_rate`**: `/settings_variables/fps` equals the registry entry for the printed camera
    frame rate within half the printed value's last digit (inclusive), both converted with
    `to_cgs` from their units (the field's from `UNITS`).
  - **`time_step`**: in every sequence, each consecutive difference of `/body_data/t` over the
    valid span equals `1 / fps` (in seconds) within a relative 1e-6.
  - These anchor the file's time base to the article. The article prints no wing length or body
    mass (the registry's not-printed entries), so `Lwing` and `Mfly` are recorded, not graded,
    and the file's length and mass units are not settled by this check.
  - **Settles:** `/settings_variables/fps` and `/body_data/t`.
- `s1_robot_steady_force_weight` (`pass-fail`, role `convention`):
  - **`steady_column`**: the steady column's `force_norm` lies within 1e-9 of 1.
  - **`weight`**: the stroke mean of `-/robotForcesTorques/ForceModulations/Fz_norm_all` in that
    column, unfiltered, is within 0.005 of the printed steady force as a fraction of body weight.
    The force is printed as a whole percentage, so 0.005 is half its last digit.
  - **Settles:** `/robotForcesTorques/ForceModulations/Fz_norm_all`, whose columns are stored
    alike.
- `s1_robot_kinematics_table_s1` (`pass-fail`, role `convention`):
  - Candidates are each sign for each of the steady robot's three angles: stroke, deviation and
    rotation, read from the steady column.
  - The Table S1 Fourier series (registry list entries) is evaluated at `τ = i / N` for sample
    `i` of `N`, with harmonic `n` at phase `2πnτ`.
  - **`agreement`**: per angle, the chosen sign agrees with the series within 0.5 degrees at
    every sample.
  - **`margin`**: the other sign differs by more than 10 degrees somewhere.
  - **Settles:** the `ForceModulations` stroke, deviation and rotation fields, whose columns are
    stored alike.
- `s1_robot_frequency` (`pass-fail`, role `convention`): **`frequency`**: `1 / (N × dt)` of the
  steady robot trace (`t_NOfreq`) is within the printed spread of the printed wingbeat frequency.
  The spread cannot tell `N × dt` from `(N − 1) × dt`; the record keeps both. **Settles:**
  `/robotForcesTorques/ForceModulations/t_NOfreq`.
- `s1_fly_wing_angles` (`pass-fail`, role `cross-source`): graded for each wing separately, with
  the three angles graded together.
  - **Wingbeats.** Wingbeats are taken before the stimulus starts, which is the first sample at
    which `/stimulus_data/teta` rises above its first value. A sequence whose `teta` never rises
    contributes no wingbeat.
  - **Splitting.** A wingbeat start is a sample of the stored stroke that is the largest within
    half a printed wingbeat period on either side, with that whole window inside the valid span.
    A wingbeat runs from one start to the next, so its duration is its own. It is used only if
    its last sample precedes the stimulus's first sample. `teta` and the wing angles are indexed
    by the same time samples, each sequence's wing span included.
  - **Averaging.** Each wingbeat is resampled linearly at 100 equally spaced phases `τ` over its
    own duration, from its start. The wingbeats are then averaged over all sequences.
  - **Reference.** The Table S1 stroke's maximum and minimum are located on a grid of 10000
    equally spaced phases. For each, the reference is the series evaluated at the 100 phases
    counted from that point, the same start for all three angles.
  - **Candidates.** A candidate is one choice of:
    - `start`, `max` or `min`: the reference whose phases count from the stroke maximum or
      minimum, shared by the three angles. A stroke stored reversed is split at its true minimum,
      so `min` aligns it whatever its harmonics;
    - `k`, 1 (stored in degrees) or `180 / π` (stored in radians), shared by the three angles;
    - per angle, `s`, +1 or −1;
    - for pitch, `o`, 0 or 90 degrees.

    The stored value `v` is read as `s × (k × v − o)`.
  - **Score.** A candidate's score is the largest, over the three angles, of its
    root-mean-square difference from the reference divided by that angle's reference
    root-mean-square about zero.
  - **`agreement`**: the chosen candidate's score is at most 0.25.
  - **`margin`**: every other candidate's score is at least 3 times the chosen one's, and at
    least 0.5.
  - **Recorded.** For each wing: the chosen `start`, `k`, `s` and `o`, the unit string `unit_L`
    or `unit_R` (`"deg"` when `k` is 1, `"rad"` when it is `180 / π`), each angle's score, and
    the number of wingbeats used.
  - A database with no usable wingbeat raises `ValueError`.
  - **Settles:** the six `/wing_data` stroke, deviation and pitch fields, each with its wing's
    recorded unit string, over the samples before the stimulus in the sequences that have a
    usable wingbeat there (the others are stored alike). The chosen pitch offset `o` is a
    reading of the angle's definition, not of its unit or sign.
- `s1_body_pitch` (`pass-fail`, role `cross-source`):
  - Candidates are the quaternion read scalar-last, scalar-first, and scalar-last conjugated.
  - **`agreement`**: the chosen candidate's median elevation of the body x axis is within
    1 degree of the printed body pitch.
  - **`margin`**: every other candidate's is at least 3 degrees away.
  - **Settles:** `/body_data/qbody`.
- `s1_robot_constant_offset` (`report`):
  - **Inputs** (required): the frequency series' `Fz_norm_freq`, `My_norm_freq` and
    `t_INCfreq`, and the steady period. It raises `ValueError` when the series has fewer than
    three levels.
  - **Per level**, it records:
    - the frequency ratio `r = T_steady / T_level`, from the level's period in `t_INCfreq` and
      the steady period;
    - the stroke means of `Fz_norm_freq` and `My_norm_freq`.
  - **Fits**, for each of the two components:
    - `a r² + b` by linear least squares, recording `a`, `b`, their standard errors from
      `s² = RSS / (n − 2)`, and the residual root-mean-square;
    - `a r^p` by nonlinear least squares (`scipy.optimize.curve_fit`, started from the log-log
      line of the absolute values: `p₀` its slope and `a₀` the common sign times the exponential
      of its intercept), recording `a`, `p` and the residual root-mean-square. When the
      component's stroke means do not all share one strict sign (a mean of exactly zero shares
      none), this fit is not made and `power_law_fitted` is 0. When `curve_fit` does not
      converge, or its parameters or residual root-mean-square are not finite, the fit is
      recorded the same way, as not made.
  - **Reading.** It identifies no cause: a weight left in the traces, an inertial remainder and a
    Reynolds-number trend in the force coefficient can each give a nonzero `b`.
- `s1_robot_torque_slopes` (`report`):
  - It records the slope of the stroke mean of the roll series' `Mx_norm` against
    `roll_accel_norm` in radians, and of the pitch series' `My_norm` against `pitch_accel_norm`,
    both unfiltered.
  - Beside them it records the registry entries for the printed roll and pitch moments of inertia
    in the same normalisation.
  - **Inputs** (required): the two moments of inertia.
- `s1_robot_reynolds_reproduction` (`report`):
  - It records the Reynolds number by the robot papers' printed definition, from their registry
    entries: wing length, mean chord, kinematic viscosity, frequency and stroke amplitude.
  - **Inputs** (required): those five entries and the printed Reynolds number.
  - It records two readings of the amplitude, peak-to-peak and half-amplitude, beside the
    registry entry for the printed Reynolds number.
  - A stroke-amplitude entry whose angle convention is `half-amplitude` is doubled for the
    peak-to-peak reading. Any convention other than `peak-to-peak` and `half-amplitude` raises
    `ValueError`.
  - The printed number is a rounded design target, so this check reports and does not grade.
- `s1_robot_operating_point` (`report`):
  - **Inputs.** Branch inputs: a printed wing length and mean chord for the Database S1 flies,
    and a frequency printed for the 2014 robot. Required in the fly branch: the fly's stroke
    amplitude and frequency and the air's kinematic viscosity. Required in the robot branch: the
    robot papers' geometry and oil.
  - Fly branch: with the printed fly geometry, it records the fly's Reynolds number by the same
    definition (peak-to-peak) and `fly_geometry_printed` 1. The amplitude follows
    `s1_robot_reynolds_reproduction`'s convention rule. Without it (the 2014 article prints
    neither, and its registry entries are not-printed ones), it records `fly_geometry_printed` 0
    and no fly Reynolds number.
  - Robot branch: with a printed 2014 robot frequency, it records the 2014 robot's Reynolds
    number and `robot_frequency_printed` 1. Without it, it records `robot_frequency_printed` 0
    and no robot Reynolds number, and the operating point stays unresolved.

#### Scenario: Wrong readings of the fly wing angles fail

- **GIVEN**:
  - wingbeats of at least two durations, each a few percent off the printed period;
  - a synthetic Table S1 series whose stroke has second and fourth harmonics strong enough to
    move its minimum at least a twentieth of a beat off half a beat from its maximum, and whose
    deviation and rotation each have odd and even harmonics and a nonzero mean;
  - synthetic fly wing angles built from it, stored six ways: in radians; without the pitch
    offset; with the deviation sign reversed; with the stroke reversed; with the left wing in
    degrees and the right in radians; correctly
- **WHEN** `s1_fly_wing_angles` runs on each
- **THEN**:
  - it chooses the stored convention each time; for the reversed stroke it chooses `s = −1`
    with `start` `min`;
  - the mixed case records `unit_L` `"deg"` and `unit_R` `"rad"`;
  - for the correctly stored case, each recorded score equals the score the test computes by
    the rule above within 1e-9

#### Scenario: Only a fully odd wingbeat cannot fix the stroke sign

- **GIVEN** the same, stored with the stroke reversed, once with a stroke of odd harmonics only,
  and once with all three angles of odd harmonics only about zero (pitch about its offset), the
  latter also stored correctly
- **WHEN** `s1_fly_wing_angles` runs on each
- **THEN** the first passes, choosing `s = −1` with `start` `min`, because the deviation and
  rotation tell the two starts apart; the second fails with `margin`, since every angle then
  equals its own negation half a beat later, whichever way it is stored

#### Scenario: Wingbeats are taken only before the stimulus

- **GIVEN** synthetic sequences: one whose `teta` never rises, one whose last wingbeat ends after
  the stimulus starts, and one whose first maximum's window starts before the valid span
- **WHEN** `s1_fly_wing_angles` runs, and then on the first sequence alone
- **THEN** the recorded wingbeat count leaves out the first sequence, the late wingbeat and the
  early maximum; on the first sequence alone it raises `ValueError`

#### Scenario: The frequency-series report follows its definitions

- **GIVEN** synthetic frequency series with noise of known size: one with `a r²` exactly, one
  with a constant added, one with `a r^p` for a non-integer `p`, one whose stroke means are all
  negative, and one whose torque changes sign
- **WHEN** `s1_robot_constant_offset` runs
- **THEN**:
  - each linear coefficient and standard error equals the closed-form least-squares solution
    computed in the test, within a relative 1e-9;
  - the power-law coefficients equal those of `curve_fit` called in the test with the same
    start, within a relative 1e-6, and the all-negative series' fitted `a` is negative;
  - the sign-changing series records `power_law_fitted` 0

#### Scenario: The operating-point report covers both branches

- **GIVEN** synthetic registries with and without a printed 2014 robot frequency, and with and
  without a printed fly wing length and mean chord
- **WHEN** `s1_robot_operating_point` runs on each
- **THEN** a printed robot frequency gives the robot's Reynolds number and
  `robot_frequency_printed` 1, and its absence gives 0 and no robot Reynolds number; printed fly
  geometry gives the fly's Reynolds number and `fly_geometry_printed` 1, and its absence gives 0
  and no fly Reynolds number

#### Scenario: The Reynolds reproduction reads the amplitude convention

- **GIVEN** made-up robot geometry, oil and frequency, with both readings' Reynolds numbers
  computed by hand, and the amplitude entry marked `peak-to-peak`, then `half-amplitude`, then
  `absolute`
- **WHEN** `s1_robot_reynolds_reproduction` runs on each
- **THEN** the first two record the hand values, with the half-amplitude entry doubled for the
  peak-to-peak reading, and the third raises `ValueError`

#### Scenario: Each Database S1 check has its failing case

- **GIVEN** synthetic data with:
  - `fps` off by one, and one `/body_data/t` difference off by a relative 1e-5;
  - the steady force off by 0.006;
  - the robot stroke amplitude scaled by 0.9, so neither sign is within 0.5 degrees;
  - the frequency outside the spread;
  - the quaternion stored scalar-first, with the scalar-last reading also within 3 degrees;
- **AND** for the report checks:
  - a frequency series of two levels;
  - a missing roll moment of inertia;
  - a missing oil viscosity, for the Reynolds reproduction;
  - a missing air viscosity, for the operating point with printed fly geometry
- **WHEN** each check runs
- **THEN** each `pass-fail` check fails on the named condition, and each `report` check raises
  `ValueError` naming its input. A missing branch input raises nothing (the operating-point
  scenario covers it).

### Requirement: The flybody loader

`load_flybody_clips()` SHALL read `flybody_2025_figshare` (`datasets_flight-imitation.zip`):
- `/timestep_seconds`;
- `/trajectory_type_indices/*`;
- `/trajectories/<n>/com_qpos`, `com_qvel` and `trajectory_type` for every `<n>`, in index order
  (`trajectory_type` decoded to `str`);
- `wing_pattern_fmech.npy`.

A clip of zero length, a type index naming a missing trajectory, a trajectory in no type, and a
trajectory in two types SHALL raise `ValueError`. The quaternion order is returned as
`w, x, y, z`, per the inventory's field.

`com_qpos` is returned as two fields, positions and quaternions, and `com_qvel` as two,
linear and angular velocity. The positions' unit has the
`statement:` basis of the flybody code statement that sets it. Until the flybody checks settle
them, `/timestep_seconds`, the quaternions, both velocities and `wing_pattern_fmech.npy` have the
basis `unresolved:flybody_2025_file_units`; no check is specified for the velocities, so their
basis stays so. The type indices have the `index` basis.

#### Scenario: Malformed clip sets are refused

- **GIVEN** synthetic clip sets with a zero-length clip, an index to a missing trajectory, an
  untyped trajectory, and a trajectory in two types
- **WHEN** the loader reads each
- **THEN** each raises naming the clip or index

### Requirement: The flybody checks and the gate check

These checks SHALL run on the flybody loader's result (and, for the gate, the Database S1
loader's), with these tolerances. Each bold name is a named condition.

- `flybody_clip_counts` (`pass-fail`, role `cross-source`):
  - (the loader already refuses trajectories in no type or two types);
  - **`pairs`**: each original set and its reflected set have equal counts;
  - **`total`**: the total equals the registry entry for the printed clip total.
- `flybody_reflection_pairs` (`pass-fail`, role `internal`):
  - **`reflection`**: reflected clip `i + n` (with `n` the count of its original set) equals
    original clip `i` reflected in the plane `y = 0`, within 1e-6 in every component:
    - `y` is negated;
    - the quaternion `(w, x, y, z)` maps to `(w, -x, y, -z)`, compared up to the quaternion's
      overall sign.
  - It also records, without grading, the largest difference under the map of the linear
    velocity field, `(vx, -vy, vz)`, and of the angular velocity field, `(-ωx, ωy, -ωz)`.
  - It settles no field: a reflection cannot tell a quaternion order or a unit.
- `flybody_timestep` (`pass-fail`, role `cross-source`): **`timestep`**: `/timestep_seconds`,
  converted with `to_cgs` from its `UNITS` unit, equals the registry entry for the control time
  step printed in the paper, converted the same way from its unit, within a relative 1e-12. A
  file in another unit of time then misses by a power of ten. **Settles:** `/timestep_seconds`.
- `flybody_wing_pattern_from_fmech` (`pass-fail`, role `cross-source`):
  - `yan_1.txt` is read with `read_blob` from `fmech_code` at its manifest commit, with CRLF and
    LF line endings both accepted.
  - Candidates are every assignment of its three columns to the three `.npy` columns, each with
    either sign, converted from degrees to radians, with a constant offset fitted per column.
  - **`agreement`**: the chosen candidate leaves every residual within 1e-6 radians.
  - **`margin`**: every other candidate leaves a residual above 1e-3 radians.
  - It records the assignment, the signs and the three offsets.
  - **Settles:** `wing_pattern_fmech.npy`, in radians.
- `flybody_evasion_match` (`pass-fail`, role `cross-source`, the stage 0 gate check). Positions
  are compared in the clip's stored position unit.
  - **Resampling.** For each `evasion_original` clip and each Database S1 sequence, the
    sequence's valid body positions are resampled linearly at `t₀ + k Δ`:
    - `t₀` is the span's first sample time and `Δ` is `/timestep_seconds`;
    - `k` runs over `len(numpy.arange(0, m * (1 / fps), Δ))` values, for the span's `m` samples
      and the file's `fps` as a float;
    - a time after the span's last sample takes the last value.
  - **Candidates.** A sequence whose resampled count is less than the clip's length is not a
    candidate; a longer one is compared on the clip's length.
  - **Fit.** Each candidate is fitted to the clip by joint least squares over all positions, in
    closed form (a two-dimensional Procrustes fit, then `s`, the translation and `c`), with:
    - one scale `s`, which must be positive;
    - a proper rotation about the vertical;
    - a horizontal translation;
    - the vertical as `s (z − z_min) + c`, where `z_min` is the minimum over the span's raw
      samples and `c` is fitted.
  - **Orientation reading.** The gate check calls `s1_body_pitch` on the same loaded data. When
    that check does not pass, the gate check raises `ValueError` naming `s1_body_pitch`, since
    no quaternion reading is then known.
  - **Conditions.** For every clip unless stated:
    - **`clips`**: there is at least one clip, and the clip count equals the length of the
      loader's `evasion_original` index.
    - **`candidates`**: the clip has a candidate, and there are at least as many sequences as
      clips.
    - **`residual`**: the best fit's largest position residual is at most one ten-thousandth of
      the stored position unit.
    - **`margin`**: the second-best candidate's largest residual is at least 100 times the
      best's and at least 100 times that limit.
    - **`length`**: the best sequence's resampled count equals the clip's length.
    - **`one_to_one`**: no two clips share a best sequence.
    - **`scale`**: every clip's fitted scale is within a relative 1e-6 of the median fitted
      scale.
    - **`unit_factor`**: the median scale is within a relative 1e-6 of the `to_cgs` factor from
      the Database S1 position unit, as inferred in the loader's `UNITS` (read directly, since
      `unit_of` refuses an unresolved basis), to the clip's position unit, which rests on a
      flybody code statement.
    - **`vertical`**: every clip's fitted `c` is within one ten-thousandth of the stored position
      unit of the median `c`.
    - **`orientation`**: the clip's quaternion, normalised, equals `R_z(θ) ⊗ q ⊗ R_x(π)` within
      0.01 degrees, up to overall sign, where:
      - `q` is the sequence's quaternion, read as `s1_body_pitch` chooses, made sign-continuous
        along the sequence, interpolated component by component at the clip's times, holding
        the last value after the span, and normalised;
      - `R_z(θ)` is the fitted rotation, multiplied on the left;
      - `R_x(π)` is a half turn about the body x axis, multiplied on the right;
      - the angle between two unit quaternions `q` and `q′` is `2 acos(min(1, |q · q′|))`, so
        quaternions equal to rounding give zero, not NaN.
  - **Recorded.** The clip-to-`seq` map, the median scale, the median `c` and the largest
    residuals.
  - **Settles:** the clip quaternion field (by `orientation`; the evasion clips are graded, and
    every clip in the field is stored and processed alike) and the Database S1 `/body_data/pos`
    (by `unit_factor`).

#### Scenario: A shuffled synthetic clip set matches one to one

- **GIVEN** synthetic sequences and clips built from them by the resampling, a scale, a rotation
  and a shift, in shuffled order, including:
  - one clip with trailing samples held at the last value, so some quaternion dot products round
    above 1;
  - one sequence with `(m, fps, Δ)` found in the test so that
    `len(numpy.arange(0, m * (1 / fps), Δ))` differs from `len(numpy.arange(0, m / fps, Δ))`;
  - one sequence whose raw minimum height falls between resampled times;
  - one sequence whose stored quaternion flips its overall sign mid-span
- **WHEN** `flybody_evasion_match` runs
- **THEN** it passes and its map recovers the shuffle

#### Scenario: Each gate condition can fail

- **GIVEN** synthetic cases with:
  - zero clips, and a clip count different from the length of the `evasion_original` index
    (`clips`);
  - fewer sequences than clips, and a clip longer than every sequence (`candidates`);
  - a residual just over the limit (`residual`);
  - two sequences identical up to noise below the margin (`margin`);
  - the best sequence one sample short (`length`);
  - two clips built from one sequence (`one_to_one`);
  - one clip at a different scale (`scale`);
  - a median scale that is not the unit factor (`unit_factor`);
  - one clip with a different `c` (`vertical`);
  - an orientation just outside the limit (`orientation`);
  - resampling on an evenly spaced grid instead of the rule, and the reflected clips in place of
    the originals
- **WHEN** `flybody_evasion_match` runs on each
- **THEN** its result is `fail`, with the named condition among `failed` where one is named

#### Scenario: The gate needs a known quaternion reading

- **GIVEN** synthetic data on which `s1_body_pitch` fails
- **WHEN** `flybody_evasion_match` runs
- **THEN** it raises `ValueError` naming `s1_body_pitch`

#### Scenario: The other flybody checks fail on broken input

- **GIVEN** synthetic data with:
  - unequal original and reflected counts (`pairs`), and a trajectory total differing from the
    registry's (`total`);
  - one reflected clip off by 2e-6 (`reflection`);
  - a time step differing in the sixth significant digit (`timestep`);
  - a wing pattern with a second candidate also within 1e-3 (`margin`)
- **WHEN** each check runs
- **THEN** each fails on the named condition

#### Scenario: A reflected quaternion of opposite overall sign still pairs

- **GIVEN** a synthetic reflected clip whose quaternion is the negative of the mapped one
- **WHEN** `flybody_reflection_pairs` runs
- **THEN** it passes

### Requirement: The Melis robot loader

`load_melis_robot()` SHALL read `melis_2024_caltechdata` (`robofly_data.zip`). It reads each
member named `robofly_data/<muscle>_plus_wb_<k>_results.mat`; a member name that does not parse
is refused. From each member it reads `t_FT_f`, `t_FT_s`, `wingkin_f`, `FT_trace_f`,
`FT_trace_s`, `FT_G`, `FT_out` and `FT_filt_f`, keyed by muscle and step. `bias_wing` (raw
sensor counts) and `filter_gain_f` are not read: no check uses them, and neither has a unit a
source states.

Columns and rows are counted from 0. `wingkin_f` (13 columns) is returned as three fields:
- time (column 0);
- angles (columns 1 to 6: deviation, pitch, stroke, an unused slot, camber, an unused slot);
- rates (columns 7 to 12, which the derivative check compares with the time derivatives of
  columns 1 to 6).

Within a returned field, columns are counted from 0 too, so angle-field column `j` is
`wingkin_f` column `j + 1`. Code statements number `wingkin_f` columns, and every check maps
them this way (camber is angle-field column 4).

Each six-row force-torque array (`FT_trace_f`, `FT_trace_s`, `FT_G`, `FT_out`) is returned as
two fields: forces (rows 0 to 2) and torques (rows 3 to 5), in the row order a source statement
gives. Of `FT_filt_f` (12 rows), rows 0 to 5 are returned the same way. Rows 6 to 11 are not
returned, since no source states their meaning.

The bases are:
- the angle field: the `statement:` basis of a code statement, read from
  `melis_2024_robofly_code` at its manifest commit with a second read, that names the meaning
  and unit (degrees) of `wingkin_f` columns 1, 2, 3 and 5. Columns 4 and 6 are unused slots,
  which `melis_wingkin_derivatives` requires to be identically zero;
- the rate field: no code statement reads columns 7 to 12, so their unit, inferred as degrees
  per second, has the basis `unresolved:melis_robot_scaling_in_data_files` until
  `melis_wingkin_derivatives` passes;
- the time field: its unit, inferred as microseconds, has the basis
  `unresolved:melis_robot_scaling_in_data_files` until `melis_time_base` passes;
- every force and torque field: `unresolved:melis_robot_force_unit`, until that finding is
  settled;
- `t_FT_f` and `t_FT_s`: the `statement:` basis of the code statement that counts them in
  wingbeats.

The force frame and the camber column are code statements the checks read; they are not unit
bases.

#### Scenario: Malformed Melis archives are refused

- **GIVEN** a synthetic archive with a member name that does not parse, and one whose member lacks
  `FT_G`
- **WHEN** the loader reads each
- **THEN** each raises naming the member or field

### Requirement: The Melis robot checks

These checks SHALL run on the Melis loader's result. "The stroke column" and the other column
names mean the columns the code statements name, mapped to field columns as the loader states.
The time field is converted to seconds with `to_cgs`, from the unit the loader's `UNITS` gives
it (read directly, since `unit_of` refuses an unresolved basis), before any derivative or
frequency is computed.

- `melis_ft_out_is_trace_minus_gravity` (`pass-fail`, role `internal`). In every run, each of
  these holds for the force fields and for the torque fields, within a relative 1e-12 of the
  field's largest magnitude:
  - **`out`**: the `FT_out` field equals the `FT_trace_f` field minus the `FT_G` field;
  - **`filtered`**: the `FT_trace_f` field equals the `FT_filt_f` field of the same kind;
  - **`gravity`**: the `FT_G` field equals the `FT_trace_s` field interpolated linearly onto
    `t_FT_f` from `t_FT_s`.
  - It settles no field: these relations hold in any unit.
- `melis_wingkin_derivatives` (`pass-fail`, role `internal`):
  - **`time_base`**: it calls `melis_time_base` on the same loaded data, and this condition
    fails when that check does not pass, since a rate in degrees per second needs the time in
    seconds.
  - **`derivative`**: in every run, each rate column equals the time derivative of its angle
    column by central differences on the time field in seconds, excluding the first and last
    samples, within a relative 1e-3 of the rate column's largest magnitude. Rate columns whose
    angle column is identically zero are left to `zero`.
  - **`zero`**: a rate column whose angle column is identically zero is itself identically zero.
  - **`unused`**: angle-field columns 3 and 5 (the unused slots) are identically zero in every
    run.
  - **Settles:** the rate field, in degrees per second.
- `melis_baseline_repeats` (`pass-fail`, role `internal`): **`identical`**: the time, angle and
  rate fields of every step-1 run are identical.
- `melis_time_base` (`pass-fail`, role `convention`: the code's constants set the robot's run
  frequency, so this confirms the time base, not a measurement):
  - **From the data:** the robot frequency is the wingbeat count, which is the last value of
    `t_FT_f` (in wingbeats, by its code statement), divided by the time field's span in seconds
    (its last sample time minus its first), taken as the median over the step-1 runs.
  - **From each constant set:** the frequency is found by matching Reynolds number:
    `f_robot = f_fly × (R_fly / R_robot)² × (ν_robot / ν_air)`. It uses that set's registry
    entries for the fly's frequency and wing length, the robot's wing length, and the two
    kinematic viscosities. The two sets are the code's and the supplement's; both are entered in
    the Melis registry and statements commit.
  - **`code_set`**: the data's frequency is within 1 percent of the code set's.
  - **`supplement_set`**: it is more than 20 percent from the supplement set's.
  - **Settles:** the time field.
- `melis_camber_column` (`report`): the minimum and maximum of the camber column, per muscle and
  step, as lists in the loader's key order, with the keys as a list of strings. Its listed input
  is the code statement naming the camber column.

#### Scenario: Each Melis check fails on broken input

- **GIVEN** synthetic runs sampled coarsely enough that a forward difference misses the central
  one by more than a relative 1e-3, and whose `t_FT_s` samples are not a subset of `t_FT_f`'s
  (so nearest-neighbour interpolation misses the linear one), where:
  - the `FT_out` torque field differs from the trace minus gravity in one sample;
  - the `FT_trace_f` force field differs from the `FT_filt_f` force field;
  - the `FT_G` force field differs from the interpolated slow trace;
  - one rate column is off by 2e-3, or is a forward difference;
  - a rate column is computed on the time field left in microseconds;
  - a zero angle column has a nonzero rate;
  - an unused angle slot is nonzero;
  - the time base fails, so `melis_wingkin_derivatives` fails on `time_base`;
  - two baseline runs differ in one rate column;
  - the time base matches the supplement's constants;
  - the camber statement is missing, for the report check
- **WHEN** each check runs
- **THEN** each `pass-fail` check fails on its named condition, naming the run, and the report
  check raises naming the statement

### Requirement: The van Veen 2019 loader

`load_van_veen_2019()` SHALL read `van_veen_2019` (`rsif20190118_si_003.mat`):
- every planform under `geometry/*`, with its stored moments and its unique `(x, y)` points of
  the `z = 0` layer. Points are made unique after snapping each coordinate to its axis grid,
  `min + round((v − min) / h) · h`, with `h = (max − min) / (n − 1)` and `n` the number of
  distinct values once each coordinate is rounded to a millionth of the axis's range; a
  coordinate farther than a relative 1e-3 of `h` from its snapped value raises `ValueError`
  naming the planform;
- every simulation's kinematics and wing-frame and world-frame force traces, keyed by wing, stroke
  rate and pitch rate.

It SHALL refuse a `rotational_forces/f_total` that is not a 3-vector, naming the case. Every
array field has the basis `unresolved:van_veen_2019_file_units` until a check settles it; the
forces and kinematics, which no check grades, keep it.

#### Scenario: A malformed rotational force is refused

- **GIVEN** a synthetic case whose `rotational_forces/f_total` has five elements
- **WHEN** the loader reads it
- **THEN** it raises `ValueError` naming the case

#### Scenario: Planform points are snapped before they are made unique

- **GIVEN** a synthetic planform whose `z = 0` points appear twice, one copy differing in the last
  bit, and whose coordinates carry jitter below a relative 1e-3 of the spacing; and one with a
  coordinate a fifth of the spacing off its grid
- **WHEN** the loader reads each
- **THEN** the first returns each point once, on the exact grid, so the checks' recorded extent
  equals `max y + (max − min) / (2 (count − 1))` within 1e-12; the second raises `ValueError`
  naming the planform

### Requirement: The van Veen 2019 checks and the outline comparison

These checks SHALL run on the van Veen loader's result, and the outline comparison also on the
Database S1 loader's and on the flybody wing mesh.

In these checks, `x` is chordwise and `y` spanwise from the stroke axis. A planform's integrals
are midpoint sums over its unique points. The grid spacing on each axis is `(max − min) /
(count − 1)` of that axis's unique coordinates; every consecutive difference must equal it within
a relative 1e-3, or the check raises `ValueError` naming the planform.

- `van_veen_planform_moments` (`pass-fail`, role `internal`):
  - **`span`**: it calls `van_veen_span` on the same loaded data, and this condition fails when
    that check does not pass, since moments computed from the points carry the points' unit,
    which only the span check grades.
  - **`match`**: each of the three stored moments equals one of `∫x² dA`, `∫y² dA` and
    `∫x|x| dA`, within a relative 1e-6 of that stored moment. The check records which.
  - **`margin`**: for each stored moment, every integral other than the one it matched differs
    from it by more than a relative 1e-5 of `∫x² dA`.
  - It records the three integrals beside the assignment.
  - **Settles:** the stored moments.
- `van_veen_span` (`pass-fail`, role `cross-source`):
  - For every planform (fruit fly, ellipses and mosquito), the extent from the stroke axis is the
    largest `y` plus half the grid spacing.
  - **`span`**: each extent is within half the last printed digit of the registry entry for the
    printed span.
  - It records each extent.
  - **Settles:** the planform points, for their unit only. `span` grades the spanwise sign of
    `y` too, but no condition grades which way `x` points (leading or trailing edge), so that
    direction is the file's own and the design names it as open.
- `van_veen_force_coefficient` (`report`): it records the combined stroke-and-pitch force
  coefficient for the fruit fly cases, by the formula of the registry statement that defines it,
  once with unit fluid density and once with the registry's air density, beside the registry
  entry for the printed coefficient. Its listed inputs are that statement and the air density.
- `s1_wing_outline_comparison` (`report`): for three outlines it records area over squared
  length, aspect ratio (squared length over area), and second-moment radius over length.
  - **Outlines:**
    - the Database S1 `/wing_model` outline, as chord strips: `chords_L` at the spanwise
      positions `|y_sect_L[1]|` (its second row; the other two rows are zero, which the loader
      checks);
    - the van Veen fruit fly planform;
    - the flybody wing mesh `xmls/assets/wing_left_membrane.obj`, read with `read_blob` from
      `vnl_playground_model` at its manifest commit by `read_obj_planform` in
      `checks_van_veen.py`. Only vertex and face lines are read; any other line kind is refused.
  - **Mesh projection.** The mesh is projected onto the plane through its vertex centroid that is
    normal to its direction of least variance. Its spanwise axis is the direction of largest
    variance in that plane, with its sign chosen so that the projection of the mesh's coordinate
    origin (the wing's hinge in the model) lies at or below the centroid. The check records the
    origin's spanwise coordinate from the base, as a fraction of the length, and raises
    `ValueError` when that fraction exceeds 0.25, since the origin is then not near either end.
    The rule cannot tell an origin at the tip from one at the root: either becomes the base. The
    root origin is an assumption about the model's mesh, stated in the design's risks.
  - **Axis tilt.** A wing with a straight leading edge tilts the largest-variance axis away from
    the span, so the mesh's ratios are not exactly comparable with the other two outlines'. The
    check records the angle between the axis and the mesh's longest root-to-tip vertex direction
    beside them.
  - **Mesh integrals.** Its integrals are exact sums over the projected triangles, with unsigned
    triangle areas. When every face has a twin with the same vertices in reverse order, they are
    halved, and the check records that.
  - **Base and length.** The wing base is the smallest spanwise coordinate. For strips and grids
    that is the smallest centre minus half the spacing; for the mesh it is the smallest vertex
    coordinate. The length is the largest centre plus half the spacing (grids and strips) or the
    largest vertex coordinate (mesh), minus the base, and radii are measured from the
    base.
  - Its listed inputs are the three outlines.

#### Scenario: Known shapes give their closed forms

- **GIVEN**:
  - a synthetic rectangle with `y` from 0 to `L` and `x` from `−a` to `c − a`, with `a = c / 4`
    and `L ≥ 2c`;
  - a synthetic semi-ellipse of span `L` with `2c ≤ L ≤ 5c` (the grid's error scales with
    `h / c`, so the `h / L` bar holds only for spans not much longer than the chord), symmetric
    about its mid-chord line `x = 0`, whose chord `c √(1 − (y / L)²)` is largest at the base;
  - each as a grid of spacing `h` with `L / h`, `c / h` and `a / h` integers and centres at
    `(k + ½) h` from the base and from `x = −a` (rectangle) or `x = −c / 2` (semi-ellipse), as
    chord strips of spacing `h` aligned the same way, and as triangle meshes with the coordinate
    origin at the base, refined three times, each refinement adding boundary vertices on the
    ellipse;
  - for the semi-ellipse, a grid and strips with `h ≤ c / 20`, and a finest mesh whose boundary
    stations are no farther apart than those strips;
  - for the planform-moments check, which runs on the rectangle grid only, stored moments set to
    the grid's own midpoint sums, computed in the test, since the `match` bar is far below the
    midpoint error, and a synthetic registry whose printed span is the rectangle's `L`
- **WHEN** `s1_wing_outline_comparison`, `van_veen_planform_moments` and `van_veen_span` run on
  them
- **THEN**:
  - the rectangle gives area over squared length `c / L`, aspect ratio `L / c` and second-moment
    radius over length `1 / √3`, within a relative `(h / L)²` as a grid or strips and within a
    relative 1e-12 as a mesh;
  - the semi-ellipse gives `π c / (4 L)`, `4 L / (π c)` and `1 / 2`, within a relative `h / L`
    as a grid or strips; as a mesh, each result's difference from its closed form falls at every
    refinement and is below `h / L` of the finest strips at the finest mesh;
  - the rectangle's recorded `∫x² dA` equals `L ((c − a)³ + a³) / 3` and its `∫x|x| dA` equals
    `L ((c − a)³ − a³) / 3`, each within a relative `(h / c)²`, its `∫y² dA` equals `c L³ / 3`
    within a relative `(h / L)²`, and `van_veen_planform_moments` passes on it with the right
    assignment;
  - each mesh rotated by a half turn in its plane about the origin gives the same results, and a
    mesh whose origin is moved to mid-span raises `ValueError`;
  - an extent just outside half the last printed digit fails `van_veen_span` on `span`, and
    `van_veen_planform_moments` then fails on `span` with its stored moments still matching

#### Scenario: A mesh with other line kinds is refused

- **GIVEN** a synthetic `.obj` with a `mtllib` line, and one with a face naming a missing vertex
- **WHEN** `read_obj_planform` reads each
- **THEN** each raises `ValueError` naming the line

#### Scenario: Close moments still separate

- **GIVEN** a synthetic planform whose `∫x² dA` and `∫x|x| dA` differ by a relative 1e-4
- **WHEN** `van_veen_planform_moments` runs
- **THEN** it passes and records the right assignment

### Requirement: The Whitehead 2022 loader

`load_whitehead_2022()` SHALL read `whitehead_2022` (`WhiteheadEtAl_2022.zip`):
- the per-frame example movies, the members matching
  `dat/controller_fit_data/example_movie_data/*_example_struct.mat` anchored at `dat/`, with their
  `params`, `tms`, `bodyAngles`, `wingAngles` and `anglesBodyFrame`;
- the phase-averaged wing and body kinematics under `opto_data`, per line.

Other members, including `__MACOSX/` resource-fork twins, are not read. Until the Whitehead checks
settle them, the angles and times have the basis `unresolved:whitehead_2022_file_units`; every
other array field, including the body accelerations and `opto_data`, has that basis too.

#### Scenario: Malformed Whitehead archives are refused

- **GIVEN** a synthetic archive whose example movie lacks `tms`, and one holding a `__MACOSX/`
  twin of an example movie
- **WHEN** the loader reads each
- **THEN** the first raises naming the field, and the second reads only the real movie

### Requirement: The Whitehead 2022 checks

These checks SHALL run on the Whitehead loader's result:

- `whitehead_frame_rate` (`pass-fail`, role `cross-source`):
  - **`fps`**: `params.fps` equals the registry entry for the frame rate printed in the published
    article within half the printed value's last digit (inclusive), both converted with `to_cgs`
    from their units (the field's from `UNITS`);
  - **`times`**: each consecutive difference of `tms` equals `1000 / fps` within 1e-9
    milliseconds, so the result does not depend on where the frame count starts.
  - **Settles:** `params.fps` and `tms`.
- `whitehead_angle_columns` (`pass-fail`, role `internal`):
  - Candidates are each sign for each of the six wing columns of `anglesBodyFrame`, against
    `wingAngles`.
  - **`agreement`**: the chosen candidate agrees within 1e-9 degrees.
  - **`margin`**: every other candidate differs by more than 1 degree somewhere.
  - It settles no field: two fields of one file agreeing grades neither's unit.
- `whitehead_grand_means` (`pass-fail`, role `internal`): **`mean`**: each stored grand mean
  equals the NaN-ignoring mean of its per-movie values within 1e-9. It settles no field.
- `whitehead_body_mass_formula` (`report`): the stored body mass and wing area, beside the values
  of Fry et al. 2005's printed regressions (registry entries, its listed inputs) with each sign of
  their constant terms.

#### Scenario: Each Whitehead check fails on broken input

- **GIVEN** a synthetic movie with:
  - `params.fps` differing from the registry entry;
  - a left stroke column offset by 2 degrees, so neither sign is within 1e-9;
  - an all-zero column, on which both signs tie;
  - one `tms` sample moved by one frame interval;
  - a grand mean computed with a NaN-propagating mean;
  - a missing regression entry for the report check
- **WHEN** each check runs
- **THEN** each `pass-fail` check fails on its named condition, and the report check raises
  naming the input
