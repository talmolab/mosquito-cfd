# Tasks: add-fly-data-loaders

The spec deltas own the behaviour; `design.md` holds what the exploration found and why each
check is built as it is. This file owns the steps, the commits and the pull requests. The stop
points are listed once, in `proposal.md`, "Stop points that need the user".

## How these tasks run

- **Pull requests.** There are seven pull requests and an archive. Each is cut from `main` after
  the previous one merges, never stacked on a squash-merged branch. Each PR has its own branch
  and worktree under `.claude/worktrees/`, both named `add-fly-data-loaders-<pr>`, for example
  `add-fly-data-loaders-2a`. PR 1 uses `add-fly-data-loaders`.

  | PR | Contents | Groups |
  |---|---|---|
  | 1 | proposal | 0 |
  | 2a | framework, no data needed | 1 to 4 |
  | 2b | Database S1 | 5 |
  | 2c | flybody and the gate | 6 |
  | 3 | Melis robot | 7 |
  | 4a | van Veen and the outline comparison | 8 |
  | 4b | Whitehead, hover and Maya values, and the design's close | 9 to 11 |

- **Where.**
  - Every shell command starts with `cd <worktree> &&`.
  - Run `unset VIRTUAL_ENV` before `uv`.
  - Never `git clean -fdx`, and never a bare `git stash`.
- **Tests first.** In each task, the tests under "Tests first" are written and seen to fail for
  the stated reason before the implementation. A scenario that lists several cases is one
  parametrised test, and each case asserts its own reason.
- **The order for each source family.** Each step is its own commit.
  - **(a) The loader**, with its synthetic tests and its mutation run.
    - The basis test discovers the loader's result classes, and the shared loader test
      (`tests/test_fly_loaders.py`) discovers the loader, so both expected sets and the
      builder mapping gain it here. `loaded_session` finds it at run time through `LOADER`.
    - Its `BASIS` uses `file:` only where the inventory node carries the unit attribute.
      Otherwise it uses `field_unit:`, `statement:`, or `unresolved:` naming the source's units
      finding or another unresolved finding that covers the field. It never uses `check:`.
  - **(b) The checks**, defined but not registered, with their entries in
    `tests/_fly_check_cases.py`. Each definition lists the fields of its **Settles** line in the
    spec, and a test of the family compares each definition's settled set with a literal set
    written from that line (mutant: add one field to a settled list), and the family's
    numeric-condition set with a literal set. The checks-module expected set gains the family
    module. Each check's mutation is run before the commit.
  - **(c) The results.** In this order:
    - register the family in `registered_checks.py`, which no record hashes, and write each
      check's data test, `test_<check id>_on_data`, in the loader's test file, taking
      `fly_loaded`;
    - run `--write` on the data, to learn the results (not yet staged);
    - switch to `check:` exactly the fields on the passing checks' **Settles** lines (every
      other field keeps its basis), and make every finding and design change that the gate
      test, the findings test or the basis test requires because of the new records;
    - run `--write` again last, since the basis edits change the loaders' `code_sha256`; this
      second run must differ from the first only in `code_sha256` (see "Changing a check");
    - regenerate all fly pages, then commit everything together.

    If a `pass-fail` check fails, or a check raises, nothing is committed. Work stops for the
    user (see the stop points), and the commit is made after the user decides, with its
    dependent changes.
  - **(d) Findings and design**, holding everything else the records allow. This includes the
    note of every finding the family touches, rewritten for the outcome that happened, failure
    included. The fly pages are regenerated in the same commit. A (d) commit edits no module a
    record hashes. It settles a finding only if no loader field still names it in an
    `unresolved:` basis (the basis test refuses that); the (c) commit must have switched the last
    such field.

  No check runs on the data before its (b) commit. Every on-data run before the committed one is
  listed in the PR description.
- **Changing a check.**
  - A check found wrong is fixed only with a new synthetic case that reproduces the error.
  - Its tolerance does not change after it has run on the data, except by a new proposal the
    user approves.
  - Any change to a registered check's family module, or to a fly module it imports, changes its
    `code_sha256`. The hashed set is the transitive closure the `code_sha256` walk finds, not a
    list kept here (registry commits are in it, since every family imports `registry.py`). So
    once any record exists, every commit that edits a module in that set reruns `--write` for
    all registered checks, last, and commits `checks.json` in the same commit; the rerun is
    listed in the PR description. A new module no registered check imports (a new loader in its
    (a) commit) and `registered_checks.py` need no rerun. A rerun that changes anything other
    than `code_sha256` is a stop point (`proposal.md`).
- **A check needs its inputs.** A check is registered only when every registry entry it reads
  exists.
- **Registry commits.** There is one commit per source, except 10.1, which holds three (Fry et al.
  2005 appears in 9.2 for its regressions and in 10.1 for its Table 1). Each holds:
  - the entries;
  - any new quantity in `QUANTITIES`, with its dimension and scan keywords;
  - the second reads;
  - the regenerated pages (`uv run --frozen --group viz --group fly python tests/_fly_blocks.py`).

  Every item the review block lists goes in the PR description. After the first records exist,
  a registry commit also holds the `--write` rerun and `checks.json` (see "Changing a check"),
  whether it adds entries or changes them; the tasks below do not repeat this.
- **Test command.** Run it from Git Bash, in the background, with nothing else touching the tree:
  `FLY_DATA_ROOT='Z:\users\eberrigan\fly-proving-ground' uv run --frozen --group viz --group fly pytest -q -rs -m "not gpu" -p no:cacheprovider --durations=20`.
  - Record the total time on PR 2a's last commit as the baseline, and at every commit after.
    Growth of more than five minutes over that baseline is a stop point (`proposal.md`).
  - No fly test uses `importorskip`.
  - The plan has many commits at the suite's length each. The runs go in the background, so they
    do not block writing the next commit.
- **CI-mode run.** Before each PR's first push, run the same command with `FLY_DATA_ROOT` unset.
  Every data test must skip with the fixture's reason, and nothing may read the share.
- **Lint commands.** These are CI's two lines, verbatim:
  - `uv run ruff check src/ tests/ scripts/ examples/prelim_sweep/ examples/prelim_sweep_fine_pilot/ examples/prelim_sweep_fine/ examples/settling_check/`
  - `uv run ruff format --check src/ tests/ scripts/ examples/prelim_sweep/ examples/prelim_sweep_fine_pilot/ examples/prelim_sweep_fine/ examples/settling_check/`
- **The gate before every commit.** No commit skips it.
  - Stage the named files only, and check that `git diff --cached --name-only` lists exactly
    them.
  - Run the full test command and both lint commands.
  - Run `openspec validate add-fly-data-loaders --strict`. `add-apex-benchmarking` already fails
    on its own files; ignore it.
  - A tree-scanning guard that fires on a hand-written file is fixed in that file.
- **Mutation.**
  - Save the file's bytes, mutate, run the named test, and restore from the saved bytes.
  - Set `PYTHONDONTWRITEBYTECODE=1`, keep the scripts in the session scratchpad, and never run a
    mutation alongside another run.
  - Every candidate check also gets the mutant "the margin test removed".
  - Results go in the PR description, never in a commit message or a committed file.
- **Untrusted data.**
  - Python that reads downloaded files runs as
    `uv run --frozen --group viz --group fly python -I -m ...`, with `FLY_DATA_ROOT` set.
  - Nothing from a cloned repository is run.
  - No data, no fixture cut from data, and no PDF is committed.
- **Numbers.**
  - No literature, dataset or probe value is typed into the change's files, a page, a docstring
    or a comment. Values reach pages only through generated blocks, and documents name checks by
    id.
  - Synthetic values beside a unit are ones no source prints.
  - The grid-anchor rule of `fly-data-inventory` applies.
- **Frozen files.** Touch nothing of the mosquito's, and nothing gated by
  `add-production-box-settling` or `add-mosquito-reference-point`.
- **Commits and pull requests.**
  - Commit messages are short and neutral, with no sizes, counts or values, and end with the
    session's Co-Authored-By line.
  - Each PR's last commit holds its `CHANGELOG` bullet (one bullet per PR, with sub-bullets, no
    values) and ticks its boxes in this file.
  - Push and open a pull request only when the user says so.
  - No Copilot review, and no hand-written squash message.
  - After the first push, merge `origin/main`; never rebase. Conflicts in `docs/CHANGELOG.md`'s
    `[Unreleased]` section, from the concurrent mosquito work, are resolved in the merge commit.

## PR 1: proposal (branch `add-fly-data-loaders`)

- [x] 0.1 Commit the change. `openspec validate add-fly-data-loaders --strict` passes, the fly
  blocks test passes, and the restatement scan lists no item for the change's files.
- [x] 0.2 `/review-openspec` until approved. Reconcile every blocking and important finding with
  the reviewer's exact mechanism. Get the user's approval before any code. PR 1's last commit,
  after the approval, ticks 0.1 and 0.2.

## PR 2a: framework (no data needed)

### 1. Extraction, guarded openers and git reads

- [x] 1.1 **`extract_members`.**
  - Tests first (`tests/test_fly_identify.py`): the `extract_members` scenarios, including:
    - the case-insensitive existing member;
    - more bytes than declared;
    - the member limit, patched small;
    - the failed second move: the implementation moves with `os.replace`, and the test patches it
      to fail on the second call. After that, `dest` equals its prior listing and no temporary
      directory remains.
  - Implement it, reusing the member checks of `safe_extract`.
  - Mutation:
    - skip the member checks for named members;
    - write straight into `dest`;
    - skip the rollback;
    - leave the temporary directory on failure;
    - skip the existing-member check, or compare it case-sensitively;
    - drop the cap on bytes over the declared size.

  Gate; commit.
- [x] 1.2 **Guarded openers.**
  - Tests first (`tests/test_fly_describe.py`): the guarded-opener scenario for `open_mat5` and
    `open_hdf5`:
    - a size spy shows that `loadmat` is not called;
    - read-only, no locking;
    - links refused;
    - MAT v7.3 goes through `open_hdf5`.
  - Implement the openers; the describers call them.
  - Mutation:
    - drop the MAT v5 guard;
    - follow a link.

  Gate; commit.
- [x] 1.3 **`read_blob`, a pure refactor.** Make the registry's object reader public as
  `read_blob`, with no behaviour change. The collected test count is the same before and after.
  Gate; commit.
- [x] 1.4 **Git reads, tests.** Tests first (`tests/test_fly_registry.py`): the hardened git read
  scenario, in a temporary repository committed with `-c user.name=… -c user.email=…`. They pass
  on the refactored reader. Mutation: drop `--no-replace-objects`. Gate; commit.
- [x] 1.5 **Extraction cache.**
  - Tests first (`tests/test_fly_extraction.py`): the extraction cache scenario.
  - Implement `extraction.ExtractionCache`.
  - Mutation:
    - extract twice;
    - skip the cleanup in `close()`.

  Gate; commit.

### 2. Units

- [x] 2.1 **Tests first** (`tests/test_fly_registry.py`): the new-spellings scenario, including
  the refused `deg/s` entry.
- [x] 2.2 Add the units to `UNIT_ALIASES`, and refuse `deg/s` in registry entries.
- [x] 2.3 **Tests first** (`tests/test_fly_units.py`): the remaining units scenarios. Known
  answers are literals worked out by hand from made-up inputs.
- [x] 2.4 Implement `units.py`.
- [x] 2.5 Mutation:
  - drop a factor;
  - swap a dimension exponent;
  - accept `rad/s` or `deg/s` in `reduced_frequency`;
  - check the unit after conversion instead of before;
  - accept an angle or `1/time` in `nondimensionalise`;
  - turn `Hz` into `rad/s`.

  Gate; commit.

### 3. Checks framework, results, page and basis test

- [x] 3.1 **Definitions and the result mixin.**
  - Tests first (`tests/test_fly_checks.py`, `tests/_fly_check_cases.py`):
    - the check-definition scenarios, with synthetic checks in their own registry object,
      including bad settled-field lists refused when the check is defined: a class not built on
      `LoadedResult`, a missing field, a field that is not an array field (a tuple of `str`),
      both or neither of a fixed unit and a value name, a unit other than `UNITS`, an unrecorded
      value name, and a settled field on a `report` check (the synthetic result classes are
      defined in the test);
    - the array-field rule of `LoadedResult` (fields annotated `numpy.ndarray`, read with
      `typing.get_type_hints`), on a synthetic class with an array, a 0-d array and a tuple;
    - the coverage test and the case runner, with the numeric-tolerance flag and the two-bound
      labels;
    - the discovered set of check modules, with an expected set that is empty here.
  - Implement `results.py` (`LoadedResult`, its `UNITS` and `BASIS` constants and the
    array-field rule; it imports no `checks` or `load_*` module), and in `checks.py` the
    decorator, `DEFINED` and `discover()`.
  - Mutation:
    - accept a duplicate id;
    - accept a class not built on the mixin, a missing or non-array field, a unit other than
      `UNITS`, an unrecorded value name, or a settled field on a `report` check;
    - read array fields from `UNITS` keys instead of annotations;
    - accept an `outside` case that fails on another condition;
    - drop the `inside` or `outside` requirement, or ignore the numeric flag.

  Gate; commit.
- [x] 3.1b **Results and `main`.**
  - Tests first (`tests/test_fly_checks.py`):
    - the results scenarios, including the subprocess refusal, with `--out` in `tmp_path` and
      the committed file's bytes compared before and after;
    - the raise-and-clean-up scenario, with the temporary directory redirected into `tmp_path`;
    - the helper-change scenario for `code_sha256`: the helper is reached once by each import
      form (`import mosquito_cfd.fly.x`, `from mosquito_cfd.fly import x`, `from . import x`,
      `from .x import f`), each at top level and inside a function, and once two hops away;
    - write-time refusal of NaN, infinity and bool, and of a float whose tolerance is zero
      without `exact`;
    - byte-identical output on a rerun.
  - Implement in `checks.py` `main`, the writer, the reader, the results check and the data-test
    helper that rebuilds one record and compares it; create `registered_checks.py` with an empty
    `REGISTERED`, which `main` imports by name at run time. Commit an empty `checks.json`. The
    existing import test (`tests/test_fly_paths.py`) walks the package, so each new module is
    covered there; `scipy` and `h5py` are imported inside functions.
  - Mutation:
    - skip the manifest hash;
    - hash only the check function instead of its modules;
    - hash direct imports only, or skip imports inside functions;
    - resolve `from . import x` to the package instead of the submodule;
    - hash bytes as checked out instead of with LF line endings;
    - accept a zero tolerance on a float;
    - skip the registry-value comparison;
    - accept an unregistered record;
    - in the rebuild comparison, drop the relative term, or compare results but not values;
    - accept NaN or bool;
    - have `main` return 0 on a failing check;
    - write a partial file before a raise.

  Gate; commit.
- [x] 3.1c **Loaded session.**
  - Tests first (`tests/test_fly_checks.py`):
    - the session-fixture scenario, on `checks.loaded_session` directly, for a normal exit and
      an exception;
    - the run-time discovery scenario: a synthetic package imported with
      `monkeypatch.syspath_prepend` under a unique name, removed from `sys.modules` at
      teardown, holding two `load_*` modules with `LOADER` and a `checks`-like module that
      reaches one of them and a `registered_checks` module by each import form;
      `closure_problems` must name them, and must return nothing for `mosquito_cfd.fly.checks`.
  - Implement `loaded_session` and `closure_problems` in `checks.py`. Add the session fixture
    `fly_loaded` to `tests/conftest.py`, a thin wrapper over `checks.loaded_session`, with no
    loaders yet.
  - Mutation:
    - skip closing the cache when the `with` block raises;
    - ignore the package argument of `loaded_session`;
    - key results by function name instead of module name;
    - drop `registered_checks` from what `closure_problems` reports.

  Gate; commit.
- [x] 3.2 **Basis test.**
  - Tests first (`tests/test_fly_loader_basis.py`, and `tests/test_fly_loaders.py`):
    - in `tests/test_fly_loaders.py`, over the discovered loaders: the shared verification and
      missing-member tests, the frozen-result checks of the shared scenario (`unit_of` refusal
      and `index` fields `int64` included), a report of a `load_*` module without `LOADER`, and
      a data test on `fly_loaded` that requests each discovered loader's result by module name,
      descends into keyed records and tuples, and asserts both that every `index` field is
      `int64` and that the count of fields checked equals the count of `index` entries in the
      discovered classes' `BASIS`. Each loader's test file defines its synthetic builder, and
      `tests/test_fly_loaders.py` maps each loader to its builder in a dict written in the test.
      The discovered-set equality test is not parametrised, so it runs with no loader; its
      expected set is empty here;
    - the `int64` assertion is a helper, `non_int64_index_fields(result)`, tested first on a
      synthetic mixin class whose `index` field is float64, nested record included; it must name
      the field;
    - the bad-bases scenario on synthetic tables, including the `file:` unit-attribute cases
      (resolved through the class's `FILE_OF` entry to one inventory node; see `proposal.md`,
      "Deviations found in implementation"), the `check:` cases
      against the check's listed settled fields and, for a candidate check, its record's unit
      string, and the `unresolved:` cases;
    - `unit_of` refusing an `unresolved:` field;
    - discovery by the mixin, with an expected set that is empty here.
  - Implement the basis check and `unit_of` (on `LoadedResult`).
  - Mutation:
    - let a `report` satisfy a basis;
    - accept `file:` without a unit attribute, or with a unit that differs from `UNITS`;
    - look the `file:` path up in another file's inventory;
    - accept `index` with a unit other than `"1"`;
    - accept a `check:` basis on a field the check does not list, or with another unit;
    - compare a candidate check's unit with its definition instead of its record, or accept a
      record lacking the named value;
    - accept a missing statement;
    - accept an `unresolved:` basis naming a confirmed finding;
    - skip the non-mixin dataclass report;
    - skip nested records in `non_int64_index_fields`;
    - accept a `load_*` module without `LOADER`.

    The `int64` assertion also has a loader mutant in 5.4.

  Gate; commit.
- [x] 3.3 **Page and blocks.**
  - Tests first (`tests/test_fly_blocks.py`):
    - a third page in `BLOCKS` and in the `pages` fixture;
    - the check-results block, with changing each record field parametrised;
    - no CR in the block;
    - the links among the three pages;
    - check evidence rendered in the findings block, on synthetic findings given to the renderer
      directly (the renderer does not validate findings; the evidence kind is validated from
      4.3);
    - the modified generated-blocks scenarios.
  - Implement the block in `tests/_fly_blocks.py`. Create `docs/fly/loader-checks.md` with the
    introduction the spec lists, saying that a check is listed only after it has run; its block
    renders `_None yet._`.
  - In `docs/fly/data-inventory.md`, under "What this page may be relied on for", add:
    "Conventions the loaders confirm are on [loader checks](loader-checks.md); until a check
    passes they may not be relied on."
  - In `docs/fly/sourced-values.md`'s introduction, add: "How loaded arrays' units and signs are
    confirmed is on [loader checks](loader-checks.md)."

  Gate; commit.

### 4. Findings check in `src/`

- [x] 4.1 **Pure move.** Move the findings check from the test module to
  `src/mosquito_cfd/fly/findings.py`, unchanged:
  - `finding_problems`, `findings_problems`, `gate_problems`, `id_problems`;
  - their helpers and every constant they read (`REQUIRED_IDS`, `STATUSES`, `EVIDENCE_KINDS`,
    `GATE_STATUSES`, `INVENTORY_KEYS`, `FINDING_KEYS`, `HELD_OPEN`, `GATE_IDS`, `_token`,
    `_inventory_problems`).

  The tests import them. One new test asserts that the test module defines none of them, so the
  collected count grows by exactly one. Gate; commit.
- [x] 4.2 **Tests first.**
  - The modified requirement's scenarios:
    - check evidence that is missing or failed;
    - an unresolved finding citing a failed check;
    - `report` evidence accepted;
    - a check id not in backticks;
    - the gate's three states and their phrases, in the note and in the design's list item,
      including a note or item holding two phrases and a failing check the finding does not
      cite;
    - import without h5py or scipy.
  - The required ids include the six new ids.
  - The design-name test learns the new id prefixes, and does not read check ids such as
    `flybody_clip_counts` as finding ids.
  - The committed-findings test and the gate-status test both read the committed check results.
- [x] 4.3 Implement:
  - the evidence kind;
  - the three gate states;
  - the six new ids, added as `unresolved` with notes on what settles them. The (d) commits
    rewrite those notes;
  - the clip-mapping note rewritten so it holds `held open, not failed` and not the words
    `the design's fallback is taken`. Phrase matching normalises whitespace, since the phrases
    wrap across lines.

  Regenerate the fly pages.
- [x] 4.4 Mutation:
  - accept a failed check as evidence on a confirmed finding;
  - accept a passing gate check with the finding `unresolved`;
  - drop a phrase test;
  - accept a note holding another state's phrase;
  - match phrases without normalising whitespace;
  - accept a failing gate check the finding does not cite;
  - accept a missing new id.

  Gate; commit.
- [x] 4.5 Update `openspec/project.md`:
  - add `extraction.py`, `units.py`, `results.py`, `checks.py`, `registered_checks.py` and
    `findings.py` to the fly module line;
  - the `examples/fly_data/` line names `checks.json`;
  - one line for the checks command; and the existing `FLY_DATA_ROOT` paragraph is extended to
    say that data tests skip when it is unset and that the command refuses to run without it.

  Also: `CHANGELOG`; record the suite baseline time; CI-mode run. Gate; commit. PR description:
  "closes #280".
  The baseline is in PR 2a's description; the PR says "advances #280", since later PRs add
  findings to the check.

## PR 2b: Database S1

### 5. Database S1

- [ ] 5.1 **Registry commit, Database S1 article:**
  - the printed frame rate, if not already entered;
  - the steady robot force as a percentage of body weight;
  - the wingbeat frequency and its spread;
  - the body pitch;
  - the fly's stroke amplitude, with its angle convention.
- [ ] 5.2 **Registry commit, Database S1 supplement:**
  - the Table S1 Fourier coefficients, as list entries per angle;
  - the roll and pitch moments of inertia in the robot normalisation;
  - `FieldUnit` entries for the fields whose unit the supplement states.
- [ ] 5.3 **Registry commit, robot papers (refs 25 and 29):**
  - the wing length, mean chord and thickness;
  - the oil's density and kinematic viscosity;
  - the printed robot frequency and Reynolds number;
  - the stroke amplitude, with its angle convention;
  - the Reynolds-number definition (a statement);
  - the air's kinematic viscosity, from the source the design names. Not entered: the design
    names no source; see the proposal's "Why no registry entry for the air's kinematic
    viscosity?".
- [ ] 5.4 **Loader (a).**
  - Tests first (`tests/test_fly_load_muijres_s1.py`):
    - synthetic MAT v5 in the database's layout, through the injectable root and manifest;
    - the loader's synthetic builder, which the shared verification (warm cache included) and
      missing-member tests use, and which stores the `index` fields as integer-valued float64
      and uint8, as the database does; the missing-field and valid-span scenarios;
    - frozen, read-only (keyed collections included), file unit, provenance;
    - the `index` cast: integer-valued floats become `int64`; a non-integer value, NaN and
      infinity each raise naming the field.
  - Implement `load_muijres_s1.py` with `LOADER`, `SOURCE_ID` and the bases the Database S1
    loader requirement lists.
  - Add, with this first loader, a static test that every `load_*` module opens files only
    through the guarded openers: it refuses a `from`-import of an opener, a direct
    `scipy.io.loadmat` or `h5py.File` call, and an `np.load` without `allow_pickle=False`
    (deferred from the PR 2a review).
  - Mutation:
    - skip `verify_file`;
    - verify only on a cold cache;
    - make arrays writeable;
    - use a plain dict for sequences;
    - accept two spans;
    - accept an all-NaN sequence;
    - cast a non-integer value to `int64` without raising;
    - return the `index` fields as stored (float64 or uint8) instead of `int64` (killed by the
      shared loader test's `int64` assertion);
    - add `from . import load_muijres_s1` inside a function in `checks.py`; it must be killed by
      the `closure_problems` test of 3.1c alone, and the PR description records which tests
      failed;
    - reorder the quaternion.

  Gate; commit.
- [ ] 5.5 **Checks (b).**
  - Tests first: the cases of every Database S1 check in the spec, in the case table, and its
    scenarios. The padded robot series of the `pass` cases end in trailing NaN rows, as stored,
    and the steady column is not the first.
  - Implement them, unregistered, in `checks_muijres_s1.py`.
  - Mutation:
    - widen a tolerance;
    - take a stroke mean over the padded rows;
    - read the robot kinematics from the first column instead of the steady one;
    - record `k` without the unit string, or the string of the other wing;
    - drop a candidate;
    - drop the `min` start, or put it at half a beat;
    - use wingbeats that end after the stimulus starts;
    - resample every wingbeat over the printed period instead of its own duration;
    - drop the `time_step` condition;
    - grade the angles separately instead of jointly;
    - remove the margin test;
    - read the wrong column;
    - invert `r`;
    - start the power law with the wrong sign;
    - skip the half-amplitude doubling;
    - accept the `absolute` convention;
    - drop the standard errors;
    - take `N − 1` instead of `N` samples for the period;
    - drop the minus on `Fz_norm_all`;
    - make the frame-rate tolerance exclusive;
    - compare the frame rate without converting units.

  Gate; commit.
- [ ] 5.6 **Results (c)**, in the (c) order of "How these tasks run". Fields on no **Settles**
  line keep `muijres_s1_file_units`, which therefore stays `unresolved`. Make the findings
  changes the records force.

  Gate; commit.
- [ ] 5.7 **Findings and design (d).**
  - `muijres_s1_angle_definitions`: settled only if `s1_fly_wing_angles`,
    `s1_robot_kinematics_table_s1` and `s1_body_pitch` all pass, so that 5.6 switched every
    field naming it. Otherwise its note names the failed condition. Either way the note cites
    `s1_fly_wing_angles` for the pitch offset it chose, which a basis does not cover, and says
    that `strokeplane_angle`'s sign and unit rest on `muijres_s1_file_units`, which no check
    grades.
  - `muijres_s1_force_inertial_and_gravity_subtraction`: stays `unresolved`. Its note names
    `s1_robot_constant_offset` and says what the authors would need to tell.
  - `muijres_s1_force_scaling`: the note's "for stage 0b" text is rewritten to cite the checks.
  - `muijres_s1_file_units`: the note names the fields that still rest on it (those on no
    **Settles** line, and the body positions until the gate's unit factor settles them).
  - Rewrite the notes of `muijres_s1_force_reference_point`, `muijres_robot_wing_outline` and
    `muijres_robot_wing_planform` to say what still settles them.
  - In the roadmap design:
    - the header's status paragraph gains one sentence: stage 0b's checks are running, and their
      results are on `docs/fly/loader-checks.md` (11.1 rewrites the paragraph);
    - the Database S1 half of the gate outcome and of "Not yet confirmed";
    - where moments are compared "if stage 0b resolves the point", state that stage 3 compares
      forces only;
    - the goal statement that the CFD reproduces measured wing forces, the stage 3 paragraph, and
      the sentence that stage 3 replays the Database S1 wingbeats: each says the comparison with
      measured forces waits on the authors' answer and the Melis force unit, and that the
      published revolving-wing CFD is what remains;
    - "Data still to find": the Database S1 sensor item is rewritten as the question for the
      authors.

  `CHANGELOG`; CI-mode run. Gate; commit.

## PR 2c: flybody and the gate

### 6. flybody and the gate

- [ ] 6.1 **Statements commit:** the flybody code's statement that clip positions are in
  centimetres, and the control time step if it is not already entered, each with a second read.
  `flybody_2025_file_units` already exists (4.3).
- [ ] 6.2 **Loader (a).**
  - Tests first (`tests/test_fly_load_flybody.py`):
    - a synthetic HDF5 clip set and `.npy`;
    - the loader's synthetic builder for the shared verification and missing-member tests; the
      malformed clip sets scenario;
    - a missing field;
    - a pickled `.npy` refused;
    - frozen, read-only, provenance.
  - Implement `load_flybody.py` with `LOADER`, the splits and the bases the flybody loader
    requirement lists.
  - Mutation:
    - skip `verify_file`;
    - drop the zero-length refusal, or any of the other three refusals;
    - sort trajectory keys as strings (`"10"` before `"2"`);
    - allow `allow_pickle`.

  Gate; commit.
- [ ] 6.3 **Checks (b):** `flybody_clip_counts`, `flybody_reflection_pairs`, `flybody_timestep`
  and `flybody_wing_pattern_from_fmech`.
  - Tests first:
    - a temporary repository holds a synthetic `yan_1.txt`, with CRLF and LF variants;
    - the case-table entries and scenarios, including the reflected quaternion of opposite
      overall sign.
  - Implement them, unregistered, in `checks_flybody.py`.
  - Mutation:
    - drop the sign in the quaternion map;
    - compare without the overall sign;
    - remove the margin test;
    - fix the offsets at zero;
    - drop the `pairs` or `total` test;
    - compare the time step without converting units, or with a looser tolerance;
    - accept LF only in `yan_1.txt`.

  Gate; commit.
- [ ] 6.4 **Gate check (b):** `flybody_evasion_match`, alone. If `s1_body_pitch` failed in PR 2b,
  stop for the user before this task, since the gate reads its choice.
  - Tests first: the gate scenarios (including `s1_body_pitch` failing, which raises; held
    quaternions whose dot product rounds above 1; the `(m, fps, Δ)` sequence where the two
    sample counts differ; a raw minimum between resampled times; a quaternion whose overall sign
    flips mid-span) and the case-table entries, one `fail:` case per named condition.
  - Implement it, unregistered.
  - Mutation:
    - widen the residual limit;
    - drop the one-to-one test;
    - fix the scale, or allow a negative one;
    - drop the unit-factor test;
    - drop the spread of `c`;
    - take `z_min` over the resampled samples;
    - drop the orientation test;
    - drop the clip to 1 in the angle;
    - use the default quaternion reading when `s1_body_pitch` fails;
    - multiply the half turn on the left;
    - drop sign-continuity before interpolation;
    - drop hold-last;
    - use `m / fps`;
    - resample on an even grid;
    - allow a reflection in the fit;
    - drop the margin against the limit;
    - drop the length rule;
    - pass on zero clips;
    - drop the clip-count rule;
    - drop the rule on fewer sequences than clips.

  Gate; commit.
- [ ] 6.5 **Results and gate (c):** the gate commit, in the (c) order of "How these tasks run"
  (both `--write` runs).
  - Register the flybody family, and write the data tests.
  - Then, in one commit:
    - the registration and the data tests;
    - the records and the regenerated pages;
    - the basis switches of the (c) order. The PR description says the quaternion switch
      covers the saccade clips because the field's clips are stored and processed alike, and
      that the Database S1 records' `code_sha256` changes with the S1 loader's basis edit. That
      edit is the only one to a loader outside its own family's commits, so its basis and
      mutation tests run in this commit's gate;
    - the clip-mapping finding in the state the record gives, with its fixed phrase and its
      evidence;
    - the design's gate list item, with the same phrase.
  - If any check fails or raises, stop for the user before committing (see the stop points).

  Gate; commit.
- [ ] 6.6 **Findings and design (d).**
  - `flybody_clip_scale`:
    - if the gate passed, it becomes `confirmed`, citing the check;
    - if it failed, its note says the scale stays unknown with the fallback.
  - `flybody_2025_file_units`: the note says the velocities still rest on it, and what would
    settle them.
  - `muijres_s1_file_units`: the note drops the body positions if the gate settled them.
  - `flybody_wingbeat_pattern_data_in_hand` and `flybody_wingbeat_pattern_source`: answers cite
    `flybody_wing_pattern_from_fmech`, and the typed offset value is removed from the note.
  - In the roadmap design:
    - "Not yet confirmed";
    - "Data still to find": the Fig. 2e item and the wingbeat-pattern item are rewritten to cite
      checks by id, and the "held open" text is removed.

  `CHANGELOG`; CI-mode run. Gate; commit.

## PR 3: Melis robot

### 7. Melis

- [ ] 7.1 **Registry and statements commit.** Code statements at `melis_2024_robofly_code`'s
  manifest commit, each with a second read:
  - the meaning and unit of the `wingkin_f` columns the code reads (the time column and columns
    1, 2, 3 and 5); the rate columns, which no code reads, get no statement;
  - the row order of the force-torque arrays (forces, then torques), from the supplement's
    symbol list and the code's row use;
  - that `t_FT_f` and `t_FT_s` count wingbeats;
  - the array the analysis reads as aerodynamic force;
  - the frame conversion;
  - the camber column and its multiplier;
  - where the scaling constants live;
  - how the gravity trace is made;
  - that the MATLAB conversion code is not in the repository.

  Also, registry entries for both constant sets (the code's and the supplement's) that are not
  already entered.
- [ ] 7.2 **Loader (a).**
  - Tests first (`tests/test_fly_load_melis_robot.py`):
    - a synthetic zip of synthetic runs;
    - the loader's synthetic builder for the shared verification and missing-member tests; the
      malformed Melis archives scenario;
    - frozen, read-only, provenance;
    - `unit_of` refusing the force and torque fields, the time field and the rate field;
    - the force-torque split: a synthetic array whose rows differ, returned as its force rows and
      its torque rows, and `FT_filt_f`'s rows 6 to 11 not returned.
  - Implement the loader with `LOADER`, the splits and the bases the Melis loader requirement
    lists.
  - Mutation:
    - skip `verify_file`;
    - accept an unparsed name;
    - give the force arrays a resolved basis;
    - swap the force and torque rows;
    - give the rate field the angle field's statement basis.

  Gate; commit.
- [ ] 7.3 **Checks (b).**
  - Tests first: the Melis checks, with their case-table entries and scenario.
  - Implement them, unregistered, in `checks_melis_robot.py`.
  - Mutation:
    - nearest-neighbour instead of linear interpolation;
    - end samples not excluded;
    - drop the zero-column test, or grade zero columns by `derivative`;
    - drop the unused-slot test, or read camber from `wingkin_f`'s numbering in the angle field;
    - drop the call to `melis_time_base`;
    - drop the `FT_filt_f` row test;
    - forward differences;
    - leave the time column in microseconds;
    - compare angle columns only in the baseline check;
    - take the time span as `N × dt` instead of last minus first;
    - swap the code and supplement constant sets;
    - take the mean instead of the median over the step-1 runs;
    - check the force fields only, not the torque fields.

  Gate; commit.
- [ ] 7.4 **Results (c)**, in the (c) order of "How these tasks run": register; data tests;
  records, pages and dependent changes. Gate; commit.
- [ ] 7.5 **Findings and design (d).**
  - Settle `melis_robot_force_frame`, `melis_robot_commanded_camber` and
    `melis_robot_gravity_subtraction`.
  - Settle `melis_robot_scaling_in_data_files` if 7.4 switched both fields that named it (the
    time and rate fields); otherwise its note names the failed condition.
  - `melis_robot_scaling_disagreement`: the note cites `melis_time_base`.
  - `melis_robot_force_unit` and `melis_robot_wing_planform` stay unresolved, with rewritten
    notes.
  - In the roadmap design:
    - the Melis half of the gate outcome and of "Not yet confirmed";
    - the fallback text says the Melis half is unusable until the force unit is settled;
    - "Data still to find": the Melis conversion code is added.

  `CHANGELOG`; CI-mode run. Gate; commit.

## PR 4a: van Veen and the outline comparison

### 8. van Veen 2019 and the outline comparison

- [ ] 8.1 **Registry commit:**
  - the printed span and force coefficients, with their spreads;
  - a statement defining the force coefficient;
  - a statement on the wing motion simulated.
- [ ] 8.2 **Loader (a).**
  - Tests first (`tests/test_fly_load_van_veen.py`):
    - a synthetic MAT v5 in the deposit's layout, with three `z` layers and duplicated `z = 0`
      points;
    - the loader's synthetic builder for the shared verification test (no archive, so no
      warm-cache or missing-member case); the missing-field scenario;
    - the malformed rotational force scenario;
    - the snapping scenario (last-bit twins, sub-tolerance jitter, an off-grid coordinate);
    - frozen, read-only, provenance.
  - Implement the loader with `LOADER` and the basis the van Veen loader requirement gives every
    array field.
  - Mutation:
    - skip `verify_file`;
    - keep duplicate points, or take unique points without snapping;
    - accept an off-grid coordinate;
    - read every `z` layer.

  Gate; commit.
- [ ] 8.3 **Checks (b).**
  - Tests first: the van Veen checks and `s1_wing_outline_comparison`, with the known-shapes,
    refused-mesh and close-moments scenarios and the case-table entries. `read_obj_planform` lives
    in `checks_van_veen.py` and reads through `read_blob`.
  - Implement them, unregistered, in `checks_van_veen.py`.
  - Mutation:
    - extent without the half grid spacing;
    - fix the moment assignment;
    - skip the two-sided halving;
    - measure radius from the stroke axis;
    - take the base at the first centre;
    - accept other line kinds in the mesh;
    - grade every moment relative to `∫x² dA`;
    - take the spacing as the median difference (killed by the snapping scenario's jittered
      grid, whose extent is asserted exactly);
    - drop the call to `van_veen_span`;
    - leave the mesh axis sign arbitrary, or use signed triangle areas;
    - take the length without the half spacing at the top end;
    - settle the planform points for unit and sign instead of unit only.

  Gate; commit.
- [ ] 8.4 **Results (c)**, in the (c) order of "How these tasks run": register; data tests;
  records, pages and dependent changes. Gate; commit.
- [ ] 8.5 **Findings and design (d).**
  - `van_veen_2019_force_traces` evidence; `van_veen_2019_wing_motion`.
  - `van_veen_2019_file_units`: the note names the force and kinematics fields that still rest
    on it, and says that the direction of the planform's chordwise `x` is graded by no check.
  - `muijres_robot_wing_outline`: the note cites `s1_wing_outline_comparison`.
  - In the design: the van Veen fallback wording (revolving wings). The van Veen author questions
    of #156 gain the extent record if it bears on them.

  `CHANGELOG`; CI-mode run. Gate; commit.

## PR 4b: Whitehead, hover and Maya values, close

### 9. Whitehead 2022

- [ ] 9.1 **Source commit**, one commit, following stage 0a's rule:
  - `whitehead_2022_paper` in the manifest, with hashes and licence;
  - its inventory;
  - the expected source ids in `tests/test_fly_inventory.py` and `tests/test_fly_tracked.py`;
  - the regenerated data-inventory blocks.

  It edits no hashed module, so it needs no rerun. Gate; commit.
- [ ] 9.2 **Registry commit:**
  - the article's printed frame rate;
  - species and flight condition, as statements;
  - Fry et al. 2005's printed mass and area regressions.
- [ ] 9.3 **Loader (a).**
  - Tests first (`tests/test_fly_load_whitehead.py`):
    - a synthetic zip with synthetic movie structs, phase-averaged structs per line, and a
      `__MACOSX/` twin;
    - the loader's synthetic builder for the shared verification and missing-member tests; the
      malformed Whitehead archives scenario;
    - frozen, read-only, provenance.
  - Implement the loader with `LOADER` and the basis the Whitehead loader requirement gives
    every array field.
  - Mutation:
    - skip `verify_file`;
    - accept a missing `tms`;
    - read the `__MACOSX/` twin.

  Gate; commit.
- [ ] 9.4 **Checks (b).**
  - Tests first: the Whitehead checks, with their case-table entries and scenario; the `pass`
    case's `tms` starts at a nonzero frame.
  - Implement them, unregistered, in `checks_whitehead.py`.
  - Mutation:
    - replace `nanmean` with `mean`;
    - remove the margin test;
    - check `tms` against frame numbers instead of differences;
    - skip the `fps` comparison, or compare it without converting units.

  Gate; commit.
- [ ] 9.5 **Results (c)**, in the (c) order of "How these tasks run": register; data tests;
  records, pages and dependent changes. `whitehead_2022_file_units` stays `unresolved`, since
  the angles and accelerations are on no **Settles** line. Gate; commit.
- [ ] 9.6 **Findings (d).**
  - `paired_wing_body_free_flight`: evidence extended.
  - `drosophila_body_inertia_source`: the note names the Cheng and Deng 2011 lead.
  - `whitehead_2022_file_units`: the note names the fields that still rest on it.

  Regenerate the fly pages. Gate; commit. (`CHANGELOG` and the CI-mode run for PR 4b are in
  11.4, which also ticks the boxes of groups 9 to 11.)

### 10. Hover and Maya values

- [ ] 10.1 **Registry commit**, one commit for the three sources so the `--write` rerun runs
  once, with the second reads of each:
  - Fry et al. 2005, Table 1: means and spreads;
  - Berman & Wang 2007, Table 2: the fruit fly row;
  - Maya et al. 2023: printed counts, angle errors, frame rate and stroke-plane tilt.

  Gate; commit.

### 11. Design close

Each task is its own commit.

- [ ] 11.1 **Roadmap design.** Update these sections, regenerate the fly pages. Gate; commit.
  - The header's status and evidence-label paragraph: stage 0b's checks have run, named by id.
  - The stage 0b bullet:
    - it links the loaders spec and `docs/fly/loader-checks.md`;
    - it describes the checks by their roles;
    - it says that Maya has registry values and no loader.
  - The stage 0 bullet's "resolve the open items": it now says which stay open.
  - The rule that conventions are confirmed by reproducing something published: reworded to the
    roles.
  - The rule that fly pages are rendered from the registry: it now also covers `checks.json`.
  - "Keeping fly values apart": names `units.py`, and removes "and to solver units" (stage 3
    chooses the scales).
  - A new "Corrections from stage 0b" subsection:
    - van Veen's wings revolve;
    - Melis's gravity is removed in the files, but not all of the inertia;
    - the Database S1 frequency series;
    - the Whitehead regression sign.
  - A new "Resolved in stage 0b" list, from the findings confirmed in this change.
  - "Not yet confirmed" gains one item per units finding still `unresolved`, citing it by id and
    naming the fields that rest on it.
  - The introduction to "Data still to find" no longer lists the hover papers as unread.
- [ ] 11.2 **Reread "Data still to find".** Check every item against the final findings and
  checks, and mark each as still open, settled (removed) or changed. Add the Whitehead regression
  sign and the Cheng and Deng lead. Regenerate the fly pages. Gate; commit.
- [ ] 11.3 **Stale mentions.** Search every finding `answer` and `note` and the fly pages for
  "0b" and "loader". Rewrite each hit to cite a check by id or to say what is still open.
  - Registry strings that a committed record reads, and second-read text, are not edited here.
  - A needed change to one of those is listed in the PR description, for a later change.

  Regenerate the fly pages. Gate; commit.
- [ ] 11.4 **Close.**
  - Regenerate all fly pages.
  - `openspec/project.md`: the fly module line lists every `load_*` and `checks_*` module.
  - `CHANGELOG`.
  - CI-mode run.
  - Tick the boxes of groups 9 to 11.

  Gate; commit.

## Archive

- [ ] 12.1 After PR 4b merges, run `openspec archive add-fly-data-loaders` and
  `openspec validate --strict`, in their own pull request, ticking this box before archiving.
