# Tasks: add-fly-data-inventory

This file owns the steps, tests and commit boundaries; the spec delta owns the behaviour. The
plan `docs/superpowers/plans/2026-12-08-fly-stage0a-data-inventory.md` points here.

## How these tasks run

- **Three pull requests.** PR 1 is the proposal (this branch). PR 2 (groups 1 to 7) is cut from
  main after PR 1 merges, on branch `add-fly-data-inventory-tooling`; it needs no network share.
  PR 3 (groups 8 to 11) is cut from main after PR 2 merges, on branch
  `add-fly-data-inventory-data`, never stacked on a squash-merged branch. An archive PR follows.
- **Where.** In a git worktree under `.claude/worktrees/`, never in the main checkout.
- **Tests first.** In each group the tests are written and seen to fail for the stated reason
  before the implementation. A check over committed data is a function over explicit inputs, with
  permanent tests that feed it bad synthetic input, so it can fail in CI before any data exists.
  A scenario that lists many cases is one parametrised test, each case asserting its own reason.
- **Test command.** `uv run --frozen --group viz --group fly pytest -q -rs -m "not gpu"` (the
  full suite), or with a test path for one module. No fly test uses `importorskip`: a missing
  h5py or scipy is a failure.
- **Lint commands**, CI's two lines verbatim, in every group:
  `uv run ruff check src/ tests/ scripts/ examples/prelim_sweep/ examples/prelim_sweep_fine_pilot/ examples/prelim_sweep_fine/ examples/settling_check/`
  and
  `uv run ruff format --check src/ tests/ scripts/ examples/prelim_sweep/ examples/prelim_sweep_fine_pilot/ examples/prelim_sweep_fine/ examples/settling_check/`.
  Modules under `src/mosquito_cfd/fly/` need Google-style docstrings (module docstring, every
  public function including `main`, each parameter under `Args:`); a docstring holding a
  backslash needs `r"""`.
- **The gate before every commit.** `git add` the named files; check that
  `git diff --cached --name-only` lists exactly them; run the full test command (the tree scans
  read the index, so staged files count and untracked ones do not); run both lint commands; then
  commit. A tree-scanning guard that fires on a hand-written new file is fixed in that file, never
  in the guard. A guard that fires on a generated inventory is a stop-and-report: generated data
  is not edited by hand. Which guard reads which path is listed in group 7.
- **Mutation checks.** Each guard is shown to fail on a seeded error: save the file's bytes,
  mutate, run the named test, restore from the saved bytes. Set `PYTHONDONTWRITEBYTECODE=1` and
  never run alongside another test run. Record the results in the PR body, not in commit bodies.
- **Writers** use `encoding="utf-8", newline="\n"` or write bytes. `.gitattributes` is not edited.
- **Untrusted data.** The spec's requirements on untrusted content apply. Any Python that reads
  downloaded files runs as `uv run --frozen --group viz --group fly python -I -m ...` from the
  repository root. No code from a cloned repository is run.
- **Numbers.** No literature or dataset value is typed into this file, the proposal, the spec,
  the plan or a page. Values enter the registry from the source and pages render them. Synthetic
  values that sit beside a unit or a quantity keyword in the change's files are ones no source
  can print (negative frequencies and lengths, impossible masses, made-up units), so that the
  restatement scan, which reads these files, lists nothing for them in the review block.
- **Review items.** The three heuristic checks (entries that may disagree, prompts that may give
  the answer, possible restatements) fail no test. Their items are in the `review` block of
  `docs/fly/sourced-values.md`; a pull request that changes the block lists its items in the
  description, each with one line saying what it is.
- **Do not edit** the mosquito files listed in the proposal ("Nothing of the mosquito's is
  edited").
- **Commit messages** are short and neutral, carry no sizes, counts or values, and end with the
  session's Co-Authored-By line. Push and open a pull request only when the user says so.
- **Keeping current.** Before the first push, rebase on `origin/main`; after it, merge
  `origin/main`. On a `uv.lock` conflict take main's lock and re-run `uv lock`; never merge the
  lock by hand.

## PR 1: proposal (branch `add-fly-data-inventory`)

- [x] 0.1 Commit the design, the plan and this change.
- [x] 0.2 Revise after the first `/review-openspec` round: spec, tasks, proposal, plan pointers,
  and the design's stage 0 split, value class, unit rule and evaluation count.
- [x] 0.3 Revise after the re-review: statements as a third evidence kind, element indexing,
  implied-unit reads, registry rules, scan rules, merged scenarios.
- [x] 0.4 Revise after the second re-review: construction checks form only and the registry
  check holds every cross-record rule; implied-unit reads by unit quote; `not stated`
  statements; acknowledgement lists for the heuristic checks; members for documents in archives.
- [x] 0.5 Revise after the third re-review, on the user's decision: the three heuristic checks
  list review items on the values page and fail nothing; the acknowledgement lists and the
  restatement allowlist are removed; `side`, `not stated` statements, base units of implied
  units, list windows, whole units and override locators are tightened.
- [x] 0.6 `openspec validate add-fly-data-inventory --strict`; the full suite with the files staged.
- [x] 0.7 The revision is checked once against the third re-review, and the wording problems
  that check found are fixed; the user approves the proposal.
- [x] 0.8 Push and open PR 1 when told.

## PR 2: tooling (branch `add-fly-data-inventory-tooling`, from main after PR 1 merges)

### 1. Dependencies, package and data root

- [x] 1.1 On the base commit, confirm `uv lock --check` passes. If it does not, leave out the CI
  step in 1.3 and report it.
- [x] 1.2 `uv add --group fly h5py scipy`. Put a comment directly above `fly = [`: h5py reads HDF5
  and MATLAB v7.3 files, scipy reads MATLAB v5 files, scipy is also in `viz` and the two floors are
  kept equal, CI installs the group. Keep the `train` comment attached to `train`.
- [x] 1.3 In `.github/workflows/ci.yml`, add a step `uv lock --check` before the install step,
  and change the install step to `uv sync --frozen --group viz --group fly`.
- [x] 1.4 Append to `.gitignore`: `.superpowers/`, and `pdf`, `mat`, `npy`, `npz`, `zip`, `pkl`,
  `h5` patterns under `examples/fly_data/`, as one hunk at the end.
- [x] 1.5 Gate: `uv lock --check`; `uv sync --frozen --group viz --group fly` in a fresh worktree
  venv; stage `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml`, `.gitignore`; check the
  staged list; full suite; lint. Commit
  `chore(deps): add fly dependency group (h5py, scipy) and sync it in CI`, with the locked h5py and
  scipy versions in the body.
- [x] 1.6 Write `tests/test_fly_paths.py` (spec: "Downloaded data lives outside the repository",
  "Committed fly records are read from the source checkout", and the import scenario of "Missing
  optional libraries fail loudly"): unset and empty variable; joined id under the `no_repo_above`
  fixture; `.git` directory and `.git` file planted in `tmp_path`; whitespace, relative and missing
  roots; each refused id including `abc\n`, `ABC` and `con`; the fixture's plain function
  (`fly_data_root_value()` in `tests/conftest.py`) called under `monkeypatch`, raising
  `pytest.skip.Exception` with the exact reason when the variable is unset or empty and
  `ValueError` when it is set but invalid (no `pytester`, which this repository does not enable);
  `REPO_DATA_DIR` equal to the repository's and existing; an absent data directory failing only on
  use; a subprocess that imports every `mosquito_cfd.fly` module and finds neither h5py nor scipy
  loaded. Run; expect failure (no module).
- [x] 1.7 Implement `src/mosquito_cfd/fly/__init__.py` and `fly/paths.py`: `DATA_ROOT_ENV`,
  `data_root`, `source_dir`, `REPO_DATA_DIR` (the module is three levels below the repository
  root, so `parents[3]`), the `.git` walk as an `os.lstat` per ancestor (a file or a directory
  counts; no subprocess), `fullmatch`, the device-name list. Append to the end of
  `tests/conftest.py`, as one hunk, `fly_data_root_value()` and the `fly_data_root` fixture that
  returns it.
- [x] 1.8 Gate (stage the three files and the test). Commit
  `feat(fly): resolve the data root outside any git work tree`.

### 2. Sources manifest

- [x] 2.1 Write `tests/test_fly_sources.py` (spec: "The sources manifest records identity, licence
  and checksums", "Downloaded files are verified before use"): one test per scenario. The three
  refusal scenarios (single field, fields together, document level) are parametrised, each case
  asserting the field or key named in the message. `verify_file` for a match, an unlisted name
  (`KeyError`), a missing file, size before hash, and hash; the data-gated publisher-checksum
  test. Run; expect failure.
- [x] 2.2 Implement `fly/sources.py` (`load_sources`, `verify_file(source, name, source_dir)`,
  `MANIFEST_PATH` under `REPO_DATA_DIR`, the `not_obtained` records). Parse with an
  `object_pairs_hook` that rejects duplicate keys and a `parse_constant` that rejects non-finite
  numbers: `mosquito_cfd._json_loader` does neither. Hash in 1 MiB chunks. Create
  `examples/fly_data/sources.json` as `{"schema": 1, "sources": [], "not_obtained": []}`.
- [x] 2.3 Run the module's tests; expect pass.
- [x] 2.4 Mutations, one at a time: the hash comparison made `True` (the hash test fails); the
  duplicate-key hook removed (its case fails); size and hash checks swapped (size-before-hash
  fails); unknown-key rejection removed (its case fails); the check that a `not_obtained` id is
  not also a source id removed (its case fails).
- [x] 2.5 Gate. Commit `feat(fly): add data sources manifest with checksum verification`.

### 3. File identification and safe extraction

- [x] 3.1 Write `tests/test_fly_identify.py` (spec: "Files are identified by their content",
  "Archives are extracted only when every member is safe"): one test per scenario. Unsafe names
  are parametrised as `(name, reason)` pairs and each asserts the reason and that the parent
  directory lists the same entries before and after. Backslash names are written by assigning
  `info.filename` after constructing the `ZipInfo`, so they survive on Windows. The symlink member
  sets `create_system = 3` and `external_attr = (stat.S_IFLNK | 0o777) << 16`; the negative control
  uses `0o100644`. The size-lie archive is built by patching the declared size in the central
  directory. Run; expect failure.
- [x] 3.2 Implement `fly/identify.py`: `FILE_KINDS`, `identify`, `MAX_EXTRACT_BYTES = 20 * 1024**3`,
  `UnsafeArchive`, `safe_extract` (check every member first; extract into a temporary sibling
  directory, counting bytes as they are copied; rename to `dest` at the end; remove the sibling on
  any failure).
- [x] 3.3 Run; expect pass.
- [x] 3.4 Mutations, one at a time, each failing its own case: the `..` check removed; the colon
  check removed; case folding removed from the duplicate check; the temporary-directory cleanup
  removed.
- [x] 3.5 Gate. Commit `feat(fly): identify files by content and extract archives safely`.

### 4. Describers

- [x] 4.1 Write `tests/test_fly_describe.py` (spec: "Untrusted content is never executed or
  followed", "Files are described as node trees", and the `ImportError` scenario of "Missing
  optional libraries fail loudly"): one test per scenario, each building its file in `tmp_path`,
  including the MATLAB v7.3 empty, char and logical arrays written with h5py and the attributes
  MATLAB sets. The module imports h5py and scipy at the top. Chunked statistics patch the chunk
  size to a small value; a read-size spy wraps the dataset reads. The `ImportError` tests use
  `monkeypatch.setitem(sys.modules, "h5py", None)` (and the same for `scipy`, `scipy.io`). Run;
  expect failure.
- [x] 4.2 Implement `fly/describe.py` with `CHUNK_ELEMENTS = 2**22` and `MAX_REF_DEPTH = 8`.
  Import h5py and scipy inside the functions that need them. Open HDF5 with
  `h5py.File(path, "r", locking=False)`. Read `.npy` headers with `numpy.lib.format`, never
  `np.load` on an object dtype. Integers format as exact decimals, floats with `.17g`.
- [x] 4.3 Run; expect pass.
- [x] 4.4 Mutations, one at a time: follow the external link (the existing-target test fails);
  compute statistics for external storage (its test fails); `MAX_REF_DEPTH` changed (the depth test
  fails rather than hangs); open HDF5 with `"r+"` (the unchanged-file test fails); ignore
  `MATLAB_empty` (the empty-array test fails).
- [x] 4.5 Gate. Commit `feat(fly): describe HDF5, MATLAB, npy and text files as node trees`.

### 5. Inventories, consistency checks and the tracked-files check

- [x] 5.1 Write `tests/test_fly_inventory.py` (spec: "Inventories are built only from verified
  files", "Inventory text is canonical and deterministic", "Committed inventories are consistent
  with the manifest", "Inventories can be queried and regenerated") and
  `tests/test_fly_tracked.py` (spec: "Nothing downloaded is committed"): one test per scenario.
  The consistency and tracked-files checks are called on synthetic inputs in their own tests and
  on the committed tree in one test each. `EXPECTED_SOURCE_IDS` is a constant in the test module,
  empty in this PR; not-obtained sources are read from the manifest. The git-clone scenario builds
  a repository in `tmp_path`. The golden source's fixed bytes and its expected inventory go under
  `tests/fixtures/fly/`. The leak test checks each path as given, JSON-escaped and in POSIX form.
  CLI tests patch the manifest path and inventory directory to `tmp_path`. The data-gated rebuild
  test reports its count. Run; expect failure.
- [x] 5.2 Implement `fly/inventory.py`: `SCHEMA`, `TOOL`, `INVENTORY_DIR`, `structure_signature`,
  `build_inventory`, `check_git_head`, `dumps`, `write_inventory` (bytes), `load_inventory`,
  `has_field`, the consistency checks, the tracked-files check with `MAX_TRACKED_BYTES` set to
  2 MB, `main`. Write the golden inventory once from its fixed bytes and commit it.
- [x] 5.3 Run; expect pass, with the data-gated tests skipped and their reason shown by `-rs`.
- [x] 5.4 Mutations, one at a time: the `sorted` on members removed (the members test fails);
  `sort_keys` removed (the explicit `dumps` test fails); `write_inventory` changed to
  `write_text` without `newline` (the bytes test fails on Windows); the signature recomputation in
  the consistency check skipped (its stale-signature test fails); the stray-entry refusal applied
  to git sources too (the git-clone test fails).
- [x] 5.5 Gate. Commit `feat(fly): build deterministic data inventories from verified files`.

### 6. Numbers, registry, statements and second reads

- [x] 6.1 Write `tests/test_fly_numbers.py` (spec: "Numbers are parsed from text as printed"): the
  scenario's cases parametrised, and the agreement with `number_tokens` on plain decimals.
- [x] 6.2 Write `tests/test_fly_registry.py` (spec: "Fly sourced values carry a source, a locator
  and their meaning", "Sourced values are second-read independently and the reads are
  committed", "Code-sourced values cite the line in effect", "Units documented outside a file are
  recorded separately", "Statements printed only in prose are recorded and second-read", and the
  first two kinds of "Heuristic checks list items for review and fail nothing"): one test
  per scenario on synthetic entries, the construction-refusal scenarios parametrised with each
  case asserting the field named, plus the committed-registry tests calling the same check
  functions. Construction tests cover the form of one record only; every manifest, inventory and
  file membership rule is tested through the registry check on a synthetic manifest and
  inventory, since the committed manifest is empty in this PR. `REQUIRED_NAMES` is a constant in the test, empty in this PR. The code-quote check
  runs on a git repository built in `tmp_path`; `quote_at_line` on a synthetic README text. Run;
  expect failure.
- [x] 6.3 Implement `fly/numbers.py` (`numbers_in`) and `fly/registry.py`: `QUANTITIES` (each with
  its dimension and keywords), `UNIT_ALIASES` (each unit with its dimension; tests that use
  made-up units patch it), the allowlists, `FlyValue`, `FieldUnit`,
  `DocumentStatement`, `SOURCED = {}`, `FIELD_UNITS = {}`, `STATEMENTS = {}`, `TOTALS = {}`,
  `CONFLICT_RESOLUTIONS = {}`, `value`, the prompt templates, the second-read loader (a missing
  `examples/fly_data/second_reads/` means no reads), `quote_at_line`, the code-quote check, the
  check functions, and the two review functions (entries that may disagree, prompts that may
  give the answer), which return items and raise nothing.
- [x] 6.4 Run; expect pass.
- [x] 6.5 Mutations, one at a time: unit comparison removed (the `ms`/`s` case fails); the element
  position check replaced by "any number" (the list-element test fails); the `list_start` bound
  removed (its case fails); the `effective` check removed from `value()` (the `overridden` case
  fails); the thousands rule removed (its `numbers_in` cases fail); the hyphen-after-digit rule
  removed (the `2-3` case fails); the statement reading comparison removed (its case fails);
  the base-unit comparison of `#unit` reads removed (the `widget` only case fails); the read
  `position` comparison removed (the position case fails); the read `list_length` comparison
  removed (its case fails); the side rule for subjects other than `robot` removed (the animal
  entry with side `animal` is accepted and its case fails); the different-unit branch of the
  disagreement review removed (the `units differ` case fails).
- [x] 6.6 Gate. Commit `feat(fly): add registry of sourced fly values with second-read check`.

### 7. Pages, review block, restatement scan, project docs and PR 2 wrap-up

Tree-scanning guards that see the new paths, read on the proposal branch.
`tests/_repo_guard.py`, `tests/_stale_claims.py` and `tests/_readme_guards.py` scan no tree (they
take a path or text from their callers, who name files).

| Guard | Scans | Sees |
|---|---|---|
| `tests/test_grid_anchor_claims.py` with `tests/test_grid_anchor_tree.py` | `git ls-files` minus `openspec/changes/`, `openspec/specs/`, `tests/fixtures/`, `docs/CHANGELOG.md`, itself and binary extensions (`.json` is scanned) | `docs/fly/`, `examples/fly_data/`, `src/mosquito_cfd/fly/`, the design and plan |
| `tests/test_boundary_docs.py` | `git ls-files` minus `openspec/changes/`, `openspec/specs/`, three exempt decks, `docs/CHANGELOG.md`, itself; plus the effective text of every capability with a live spec or an active delta. A delta must be tracked (staged suffices) for `test_every_capability_effective_spec_is_scanned` | the same files, and this change's delta |
| `tests/_spec_claims.py` | `openspec/changes/*/specs/<capability>/spec.md` outside `archive` | this change's delta |
| `tests/test_benchmarks_metadata.py` (baked-commit string) | `src/mosquito_cfd/**/*.py` | `src/mosquito_cfd/fly/` |
| `tests/test_new_convention_deck_and_docs.py` (legacy rotation) | `src/`, `tests/`, `examples/` `**/*.py` | the new modules and tests |

- [x] 7.1 Write `tests/test_fly_blocks.py` (spec: "Generated blocks equal their rendering",
  "Possible restatements of registry values are listed for review", and the rendering and
  "fail no check" scenarios of "Heuristic checks list items for review and fail nothing"): one
  test per scenario, including the temp-copy hand edit and double rewrite, each bad-marker form,
  the required statements of each page as constants, the links, the statements block, the
  review block (items of each kind, no value printed, stale when an item appears), and the
  restatement controls on synthetic registries and texts (whole-word keywords, dropped list-item
  labels, masked backticked identifiers, implied units, the item's file line). No test asserts
  that the committed documents give no item. The page skeletons are inputs to these tests and
  are written with the implementation.
- [x] 7.2 Write both pages' fixed prose with the statements the spec requires, the links between
  them, and empty blocks. Create `examples/fly_data/findings.json` as
  `{"schema": 1, "findings": []}` (its tests come in group 11). Implement `tests/_fly_blocks.py`
  with the surface of `tests/_flight_scale_blocks.py`, the restatement scan and the `review`
  block; run `uv run --frozen --group viz --group fly python tests/_fly_blocks.py`.
- [x] 7.3 Run; expect pass.
- [x] 7.4 Mutations, one at a time: no-break-space handling removed from the scan (its control
  fails); keyword matching made a substring match (the `reruns` control fails); list-item labels
  kept (the label control fails); identifier spans dropped from keyword matching too (the
  backticked `step_dt` control fails); the identifier masking moved into `numbers_in` (a
  `tests/test_fly_numbers.py` case on a backticked identifier fails); the escaping of `|`
  removed (the table test fails); the review block left out of `check` (the stale-page test
  fails).
- [x] 7.5 Gate. Commit `feat(fly): render fly data and value pages from committed inputs`.
- [x] 7.6 Project docs, each as a small hunk: `openspec/project.md` (the `fly` group beside `train`
  and `viz`, the local install line `uv sync --frozen --group viz --group fly`, the new
  directories in the tree, the CI sync line in "Visualization Tooling", and the share folder
  `fly-proving-ground` in "Cluster Path Mappings"); `docs/CHANGELOG.md` `[Unreleased]` entry; one
  line under the README's Purpose: "A fruit fly proving ground (`docs/fly/`, `mosquito_cfd.fly`)
  tests the surrogate-in-the-loop method on public fly data before it is applied to the mosquito;
  see `docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md`."; in
  `.claude/commands/run-ci-locally.md` the "Module not found" sync line (128) and the "Check
  dependencies are synced" line (133) set to the CI install command; and in
  `.claude/commands/validate-env.md` the "Dependency Sync Check" sync line (135) set to the same.
  Gate. Commit `docs(fly): record the fly package in the project docs`.
- [x] 7.7 Run the fly tests once under Linux (WSL) as well as on Windows.
- [x] 7.8 `openspec validate add-fly-data-inventory --strict`; tick groups 1 to 7 here; gate.
  Commit `docs(openspec): tick add-fly-data-inventory tooling tasks`. Ask before pushing.

## PR 3: data (branch `add-fly-data-inventory-data`, from main after PR 2 merges)

### 8. Download and fill the manifest

No product code. The DOIs below come from the design and are unverified: open each landing page
and enter what it shows.

| Source id | Kind | What | Where |
|---|---|---|---|
| `muijres_2014_s1` | dataset | Database S1 | the CaltechAUTHORS record for doi:10.1126/science.1248955 |
| `muijres_2014_paper` | paper | main text and supplementary PDF | the same record, or the journal |
| `melis_2024_caltechdata` | dataset | all files of the deposit | doi:10.22002/aypcy-ck464 |
| `melis_2024_paper` | paper | the paper and its supplementary information | doi:10.1038/s41586-024-07293-4 |
| `flybody_2025_figshare` | dataset | flight imitation data | doi:10.25378/janelia.25309105 |
| `vaxenburg_2025_paper` | paper | the paper and its supplementary PDF | doi:10.1038/s41586-025-09029-4 |
| `flybody_code` | git | `TuragaLab/flybody` | GitHub |
| `vnl_playground_model` | git | `talmolab/vnl-playground` | GitHub, at the commit the design names |
| `melis_2024_code` | git | `FlyRanch/mscode-melis-siwanowicz-dickinson` | GitHub |
| `mujoco_code` | git | `google-deepmind/mujoco` | GitHub, at the release tag `vnl-playground` pins (read the pin from its dependency file; note flybody's pin too) |
| `van_veen_2019` | dataset | fruit fly wing CFD (stage 3 fallback) | figshare collection doi:10.6084/m9.figshare.c.4526372 |
| `whitehead_2022` | dataset | candidate paired wing and body kinematics | doi:10.7298/6jdx-1j29 |
| `maya_2023` | dataset | candidate paired wing and body kinematics | the paper's supplement |
| `melis_2024_preprint` | paper | bioRxiv v3, for the species statement until the Nature main text is obtained (added 2026-12-11, task 9.4i) | doi:10.1101/2023.06.29.547116 |
| `van_veen_2019_paper` | paper | the main article, for the species statement (added 2026-12-11, task 9.4i) | doi:10.1098/rsif.2019.0118 |
| `muijres_2015_paper` | paper | the saccade study the flybody clips cite (added 2026-12-14, task 12.4) | doi:10.1242/jeb.114280 |
| `fmech_code` | git | `willdickson/fmech`, the source of flybody's baseline wing pattern (added 2026-12-14, task 12.4) | GitHub |
| `dickson_2008_paper` | paper | the paper of `fmech_code` (added 2026-12-14, task 12.4) | doi:10.2514/1.29862 |
| `fry_2003_paper` | paper | the source `dickson_2008_paper` gives for its baseline kinematics (added 2026-12-14, task 12.4) | doi:10.1126/science.1081944 |
| `fry_2005_paper` | paper | hovering kinematics replayed on a robot (added at the user's request 2026-12-14, task 12.4) | doi:10.1242/jeb.01612 |
| `berman_wang_2007_paper` | paper | energy-minimising hovering kinematics (added at the user's request 2026-12-14, task 12.4) | doi:10.1017/S0022112007006209 |
| `elzinga_2012_paper` | paper | the Muijres 2014 robot's methods, its reference 25 (added 2026-12-14, task 12.4) | doi:10.1098/rsif.2011.0699 |
| `dickson_2010_paper` | paper | the Muijres 2014 robot's methods, its reference 29 (added 2026-12-14, task 12.4) | doi:10.1242/jeb.042978 |

The Melis 2024 Nature main text is recorded as `melis_2024_nature_main_text` in `not_obtained`
(task 12.4): it is behind the publisher's login, and the user has only the bioRxiv version.

- [x] 8.1 Confirm the lab share is mounted and has space; if not, stop and tell the user (no silent
  local fallback). Open each landing page and list its files with sizes. If the total exceeds
  30 GB or any file exceeds 10 GB, stop and report before downloading. A source behind a login,
  form or payment is not worked around: it goes in the manifest's `not_obtained` list with the
  reason.
- [x] 8.2 Set `FLY_DATA_ROOT` to the share's `fly-proving-ground` folder. Create each source's
  empty directory. Download each file with `curl -L --fail -o <name> <url>`. Clone each git source
  into its directory and check out the recorded commit (shallow fetch of that commit). Open,
  extract or run nothing.
- [x] 8.3 Compute each file's SHA-256 and size; compare the publisher's checksum where one is
  printed. A mismatch means one re-download; a second mismatch stops the task. Where none is
  published, say so in the checksum note.
- [x] 8.4 Fill `examples/fly_data/sources.json` (licence exactly as stated, retrieval date, full
  commits, the `not_obtained` records). Set `EXPECTED_SOURCE_IDS` in
  `tests/test_fly_inventory.py` to every id in the table above.
- [x] 8.5 Run the sources tests with `FLY_DATA_ROOT` set; the data-gated checksum test runs and
  passes. Run `tests/_fly_blocks.py`.
- [x] 8.6 Gate. Commit `chore(fly): record fly data sources with checksums and licences`.

### 9. Generate and commit the inventories

- [x] 9.1 Run `uv run --frozen --group viz --group fly python -I -m mosquito_cfd.fly.inventory --all`;
  expect one inventory per manifest source and exit 0. An `unreadable` node or a describer error
  on a real file is a finding: add a failing test in `tests/test_fly_describe.py` reproducing the
  construct with a synthetic file, fix the describer, re-run.
- [x] 9.2 Repeat the build into a scratch directory and compare with `git diff --no-index`; expect
  no difference.
- [x] 9.3 With `FLY_DATA_ROOT` set, the inventory tests' rebuild test runs, passes, and reports a
  count equal to the number of committed inventories; the git-head test passes. Repeat once from
  WSL against the same share.
- [x] 9.4 If any inventory exceeds `MAX_TRACKED_BYTES`, the tracked-files check fails: stop and
  report. Grouping would move into the JSON schema, a change for the user to see. (It fired on
  the first build; the user chose grouping, 2026-12-10: tasks 9.4a to 9.4e.)
- [x] 9.4a Tests first, in `tests/test_fly_inventory.py`: one test per scenario of "Repeated
  siblings are grouped into one node", on synthetic node lists; the new cases of "Malformed nodes
  are caught"; a `build_inventory` test whose HDF5 file holds three numbered groups of one layout
  and asserts one grouped node with its signature recomputed from the grouped nodes; and a
  `has_field` case for a pattern path. Run them and see each fail for the stated reason
  (`group_repeats` missing, the malformed cases reporting nothing).
- [x] 9.4b Implement `group_repeats`, `GROUP_MIN` and `MAX_SLOT_VALUES` in
  `src/mosquito_cfd/fly/inventory.py`, call it from `build_inventory` before the signature, and
  extend the node checks. Expect the new tests and the whole fly suite to pass; the golden
  inventory is unchanged unless its fixture holds numbered siblings (then regenerate it and say
  why in the PR body).
- [x] 9.4c Mutation: drop the key's dtype term, then the `GROUP_MIN` check, then the sum of
  `nan` counts, then the `shape_min` check in the node checks; each time a named test fails;
  restore from saved bytes.
- [x] 9.4d Re-review the fix by reproduction (a fresh reader with the spec and the diff), and
  answer each finding before going on.
- [x] 9.4e Re-run 9.1 to 9.4 on the real data.
- [x] 9.4f Groups 8 and 9 are one commit: once the manifest lists sources, the consistency
  check fails until their inventories exist, so the 8.6 commit alone cannot pass the gate. The
  registry also requires a `<source_id>_species` statement for every dataset source, so that
  commit also holds those statements and their second reads, taken from group 10 ahead of the
  rest (user, 2026-12-11).
- [x] 9.4g The first grouped build left Melis over the cap: two buckets of one parent shared a
  pattern and the first rule left both alone. The user chose (2026-12-11) to number such buckets
  `~1`, `~2` by key. Tests first (the shared-pattern, across-parents and numbered-sibling-name
  scenarios), seen to fail; implement; mutate the key ordering, the single-bucket bare pattern,
  and the sibling-name check on numbered paths; then 9.4d and 9.4e again.
- [x] 9.4h Answer the 9.4d re-review (2026-12-11), tests first: a cell's element `{<k>}` becomes
  a child of its cell for grouping (cells holding different element layouts were merged);
  unit-like attribute values join the key (units that differed were dropped silently); paths
  that are relative, have an empty component, or occur twice are refused; `repeat` must have a
  slot, no listed slot above `MAX_SLOT_VALUES`, and `first` not after `last`; the spec states
  that `~k` numbers agree only across parents holding the same set of layouts. Left as specified:
  an ancestor with no record is not emitted, so its `repeat` is not either (describers emit every
  group); `elements` stays in the key. Mutate each fix; then 9.4e again.
- [x] 9.4i Two papers join the manifest for the species statements (user, 2026-12-11):
  `van_veen_2019_paper` (the main article; the supplement says only "fruit fly") and
  `melis_2024_preprint` (bioRxiv v3, used until the Nature main text is obtained). The van Veen
  statement now reads D. hydei from the article; the Melis statement reads "Drosophila, species
  not named" from the preprint, with the melanogaster genotypes in its note (user's choice). Both
  get fresh second reads; then 9.4e again.
- [x] 9.5 Run `tests/_fly_blocks.py`. Gate. If a tree-scanning guard fires on an inventory, stop
  and report. Commit `chore(fly): add generated inventories of the fly datasets`.

### 10. Enter and second-read the sourced values and statements

Entries to make, named here without values. Each is entered as the source prints it, in its unit,
or as `value=None` with a note. Values printed in a paper and in code are separate entries
(`_paper`, `_code`). Disagreeing entries share a conflict group.

- flybody: the five fluid coefficients as elements of their printed list
  (`flybody_fluidcoef_blunt_drag_code`, `_slender_drag_code`, `_angular_drag_code`,
  `_kutta_lift_code`, `_magnus_lift_code`); the line that selects the ellipsoid fluid shape
  (`flybody_fluidshape_code`, or `value=None` if the line holds no number, with the line as the
  note's locator); the wing fluid geom size as elements (`flybody_wing_fluid_size_<axis>_code`);
  `flybody_wingbeat_frequency_paper` and `_code`; `flybody_physics_timestep_paper` and `_code`;
  `flybody_control_timestep_paper` and `_code`; `flybody_flight_clips_total`, `_train`, `_test`;
  `flybody_flight_median_position_error`; `flybody_flight_median_orientation_error` (with its
  qualifier and convention); `flybody_body_mass_paper`.
- MuJoCo: the documented default of each fluid coefficient, as elements of the documented list,
  from the documentation file, with the engine source line that reads each position as the note's
  locator (`mujoco_fluidcoef_default_<name>_code`), so the order of the flybody entries is cited.
- Muijres 2014: `muijres_2014_frame_rate`; the robot's wing length (with its definition as the
  quantity), flapping frequency, fluid kinematic viscosity and fluid density; the animal-side
  wing length, air properties and frequency used in the scaling (`side="animal"`); the Reynolds
  number the paper prints, with its definition in the quantity.
- Melis 2024: `melis_wingbeat_count`; `melis_legendre_coefficients_per_wingbeat`;
  `melis_robot_run_count`; `melis_robot_wing_length_supplement` and `_code`;
  `melis_reference_frequency_supplement` and `_code` (`side="animal"`);
  `melis_robot_oil_viscosity_supplement` and `_code` (kinematic or dynamic, as each prints);
  the oil density; the animal-side wing length and air properties; the Reynolds number printed,
  with its definition.
- vnl-playground: the physics options in effect for the flight-capable model (timestep, gravity,
  air density, air viscosity), located in the file whose option element applies after the fly is
  attached to the arena (confirm by reading the task's model-building code), each with
  `effective` recorded; the fly model file's own timestep line as `overridden`, naming the
  override; `vnl_fly_imitation_sim_dt_code` (in effect); the wing inertial mass, as
  `default only` unless an instance sets it; the wing fluid shape and size lines (or
  `value=None`, "the model as cloned does not set it").
- `drosophila_body_inertia_xx`, `_yy`, `_zz`: secondary until the primary source that
  `vaxenburg_2025_paper` cites is read.

Statements to make (`DocumentStatement`, no numbers):
- `<source_id>_species` for every dataset source in the manifest: which species its data comes
  from, read from the deposit or the paper that describes it.
- the prose facts the gate and the other prose-only findings need: the Database S1 force scaling,
  reference point, inertial and gravity subtraction, filtering and averaging, and angle
  definitions; the robot planform definitions; the flybody clip species and their mapping to
  Muijres sequences; and, for `melis_robot_scaling_disagreement`, which side and which constants
  each Melis source states for its scaling.

Units the files do not state but their documentation does go in `FIELD_UNITS`.

- [x] 10.0 Tests first: set `REQUIRED_NAMES` to the entry and statement names above (the names
  in `SOURCED`, `FIELD_UNITS` and `STATEMENTS` together must equal it) and fill `TOTALS` for each
  printed total with its printed parts; run the registry tests and see the required-names and
  species-statement tests fail (entries missing). Field-unit names are added to `REQUIRED_NAMES`
  as each is found in 10.1, before its entry.
- [x] 10.1 First read: for each entry and statement, open the source, find it, and draft it with
  every field and a verbatim quote, in a scratch file outside the repository.
- [x] 10.2 Write each entry's second-read prompt (name, one-line description or question and
  options, source file, locator; a `#unit` prompt for each entry whose unit is not printed) into
  `examples/fly_data/second_reads/<source_id>.json`. One fresh reader per source is dispatched
  with only those prompts; record each raw answer beside its prompt.
- [x] 10.3 Where a read disagrees, reopen the source at the locator. Do not pick one: fix the
  locator, or the value, and repeat the second read for that entry. A read that `numbers_in`
  misparses becomes a `tests/test_fly_numbers.py` case first.
- [x] 10.4 Add the entries to `SOURCED`, the documented units to `FIELD_UNITS` and the statements
  to `STATEMENTS`, and any `CONFLICT_RESOLUTIONS` with the finding or entry that justifies each.
- [x] 10.5 Run the registry tests with `FLY_DATA_ROOT` set; the code-quote and text-line tests run
  and pass. Mutation: change one committed statement read's `reading` to another option; the
  statement-read test fails; restore. Run `tests/_fly_blocks.py` and read the `review` block.
  A pair listed there that does disagree gets a conflict group. A prompt listed there is
  reworded and its second read repeated where it can be; where it cannot (a locator that needs
  the word, such as a column header), it stays listed. The design's values stay listed until
  group 11. Copy the remaining items into the PR description, each with one line saying what it
  is.
- [x] 10.6 Gate. Commit `chore(fly): enter sourced fly values with locators and second reads`.

### 11. Findings, design corrections and handover

- [x] 11.1 Write `tests/test_fly_findings.py` (spec: "Findings cite inventory fields, registry
  entries or statements that exist"): `REQUIRED_IDS` mirrors the spec's list; one test per
  scenario, on synthetic findings, plus one on the committed file. Expect failure (ids missing).
- [x] 11.2 Answer each question in `examples/fly_data/findings.json` from the committed
  inventories, the registry and the statements, naming each cited field, entry or statement in
  backticks in the answer. An answer that needs array contents is `unresolved` with a note naming
  what will settle it (a stage 0b loader). Do not open the data by hand. These five are the stage
  0 gate; one left `unresolved` is reported in the handover, and the user decides whether it
  fails the gate or is held open:
  `muijres_s1_force_sets_exist`, `muijres_s1_force_scaling`, `paired_wing_body_free_flight`,
  `flybody_clips_map_to_muijres_sequences`, `melis_robot_scaling_disagreement`. The user held
  `flybody_clips_map_to_muijres_sequences` open, not failed (2026-12-14): stage 0b matches each
  evasion clip to its Database S1 sequence, and the design's fallback is taken only if that
  fails. Its note says so, and `tests/test_fly_findings.py` pins each gate finding's status.
- [x] 11.3 Expect the findings tests to pass. Mutation: change one evidence path by a character;
  the evidence test fails; restore.
- [x] 11.4 Gate. Commit `feat(fly): findings test and answers`.
- [x] 11.5 Write the tests for the spec scenario "The design is corrected". Expect failure.
- [x] 11.6 Correct the design: replace each literature value with a pointer to
  `docs/fly/sourced-values.md` by entry name; delete the "not yet verified" paragraph; list every
  value that differed from the design under "Corrections from stage 0"; move each resolved item
  out of "Not yet confirmed" with its finding id. Extend the `docs/CHANGELOG.md` entry. Render
  `tests/_fly_blocks.py`; expect pass, and expect the `review` block to list no possible
  restatement in the design. One that remains is either fixed in the design or named in the
  handover.
- [x] 11.7 With `FLY_DATA_ROOT` set, the fly tests pass once under Linux (WSL) and once on Windows.
  `openspec validate add-fly-data-inventory --strict`. Tick the PR 3 groups here; the ticks go in
  this commit. Gate. Commit `docs(fly): correct the design from verified values`.
- [x] 11.8 Hand over to the user, in this order: the stage 0 gate (the five findings above, with
  the statuses the user accepted on 2026-12-14: `flybody_clips_map_to_muijres_sequences` held
  open, not failed, so no fallback is taken now, and the Database S1 forces present but waiting
  on stage 0b before stage 3 uses them); every value
  that differed from the design; every unresolved finding and every source not obtained; every
  item left in the `review` block; a
  proposed loader list for `add-fly-data-loaders`, each naming the inventory fields it reads and
  the published quantity that would confirm its conventions, including the recomputation of each
  robot's scaling from its registry entries. Ask before pushing; run `/review-pr` once the pull
  request is open. After it merges, archive the change in its own PR.

### 12. Answer the review of PR #275 (user, 2026-12-14)

The user chose to fix review items 1 to 10 in this pull request, to file the slow review-block
test and the move of the findings check into `src/` as follow-up issues, to add the flybody
evaluation sentences as statements (item 8, option A), and to fetch the sources the review and
the gate pointed to. Each step is tests first, mutated, and gated; each fix commit is re-reviewed
by reproduction.

- [x] 12.1 The CI failure: the owned-clone test isolates itself from the runner's system and
  global git configuration (a configuration trusting every directory reproduces "DID NOT
  RAISE"); it also clears configuration given in the environment. The code-quote read passes
  `--no-lazy-fetch` and `--no-replace-objects` to git, shown by a partial clone whose upload-pack
  command writes a marker and which allows the `file` transport, and by a replace ref that swaps
  the quoted blob. (The first version used `GIT_NO_LAZY_FETCH` and `protocol.allow=never`; its
  re-review showed the clone's `protocol.file.allow` overrides the latter and that a replace ref
  could forge the quote. The second version's re-review showed that content written under an
  object's name, in the object file or through alternates, still forges it: the read now takes
  each object with `git cat-file` and checks its hash, from the commit down to the file, and a
  failed read gives git's error. The third version's re-review added: a tree pointed at another
  whole blob, a malformed tree or one naming a file twice is reported, not raised or read either
  way; lines are numbered as git numbers them; variables naming another repository are dropped;
  each read has a time limit. The fourth version's re-review added: when the time is up, the
  read's whole process tree is killed, since on Windows the `git` found first can be a
  launcher whose child holds the output; git is given the clone's `.git` outright; a git that
  cannot be started is reported; the commit's tree line and git's tree rules (order, no
  empty, `.` or `..` name) are checked. The fifth version's re-review added: modes are read
  as git reads them, as octal digits, so a zero-padded mode is no longer refused; and the
  `safe.directory` option was dropped, since git does not check the ownership of a repository
  it is given outright.) `SOURCED` and `STATEMENTS` are keyed by `by_name`,
  which refuses a repeated name.
- [x] 12.2 The findings check: cases for a finding's unknown keys, a missing note, a not-stated
  statement and a no-value entry under both confirmed and refuted, missing inventory evidence
  keys and evidence that is not an object, with messages naming the finding, and a `schema` that
  is a bool; each gate finding's status is pinned by `gate_problems`, and only
  `flybody_clips_map_to_muijres_sequences` may be unresolved, with its held-open decision (user,
  2026-12-14) in its note and in 11.2. The design's gate section names all five gate findings
  and says the force traces are present and normalised but wait on stage 0b before stage 3 uses
  them, the torques also on their reference point (review item 10, corrected after the fix's
  re-review).
- [x] 12.3 Every `FlyValue` names its `file` (and `member` for an archive), and its `unit_file`
  (and `unit_member`) when the unit is not printed with it; a git entry's file is the path its
  locator names, as for statements. The registry check compares them with the manifest and the
  inventories, the second-read check with each prompt, and the values page shows a File column.
  The files of entries built one by one were filled from the committed second-read prompts by a
  script; those built by helpers or sharing a unit dict were filled by hand, and the reads
  confirm them. Its re-review added: a member on a file of a git source is reported (for
  statements too), and tests for a unit's archive member and a value's text-file locator.
- [x] 12.4 New sources: `muijres_2015_paper`, `fmech_code`, `dickson_2008_paper`,
  `fry_2003_paper`, `fry_2005_paper`, `berman_wang_2007_paper`, `elzinga_2012_paper`,
  `dickson_2010_paper`; and a `not_obtained` record for the Melis 2024 Nature main text. Each
  file's size and SHA-256 were recomputed on the share before entry; their inventories were
  written with `python -I -m mosquito_cfd.fly.inventory <ids>`. `EXPECTED_SOURCE_IDS` names all
  nine.
- [x] 12.5 Statements, with second reads: the flybody evaluation sentences (review item 8); the
  saccade study's data; the robot methods from `elzinga_2012_paper` and `dickson_2010_paper`
  for the unresolved Database S1 robot findings; the baseline wing pattern's provenance. Notes:
  the Database S1 unit cues (item 9). Each statement had a blind second read, which agreed;
  three were reworded and read again by a fresh reader after a first read disagreed (a
  question that its options did not fit, a page given by the journal's number, an option
  that the text could not decide). The robot findings stay unresolved: both robot papers
  describe a yaw-torque sensor only, and the robot wing of ref 29 is a D. melanogaster
  planform; the unit cues are inferences from value ranges, which the findings say. Its
  re-review added: the Results text cites `fry_2005_paper`, a hovering study, beside
  `dickson_2008_paper` for the baseline pattern, so two statements were added and the
  provenance finding cites the chain; the fmech search names the whole repository and was
  read again. The re-review of those fixes added the saccade study's sequence count, a
  value, beside the saccade set's size, and a check by hand that the flybody pattern is the
  fmech file converted, recorded in its finding's note for stage 0b to make a test. The count's
  first blind read gave the counted things ("flight sequences") as its unit, which the answer
  help allows (the unit is what is printed directly after the number) but the registry does not
  (a count has no unit); its description was reworded to say the counted things are not a unit,
  and a fresh reader agreed. The reworded description names the field that was in dispute, so
  that field's agreement is not independent.
- [x] 12.6 The design gains "Data still to find" (what each missing item blocks and what
  proceeds without it); the handover goes in the PR description; 11.8 is ticked; the follow-up
  issues are filed.
