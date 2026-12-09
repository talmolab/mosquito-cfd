# Tasks: add-fly-data-inventory

One group per task of the plan `docs/superpowers/plans/2026-12-08-fly-stage0a-data-inventory.md`
(Tasks 1 to 11). Task 0 of the plan is this proposal and its review.

## How these tasks run

- **Where.** In the worktree `.claude/worktrees/add-fly-data-inventory` on branch
  `add-fly-data-inventory`, never in the main checkout.
- **Tests first.** In each group the tests are written and seen to fail for the stated reason
  before the implementation. Each commit holds a test with its implementation, so every commit is
  green.
- **Mutation checks.** Each guard is run once against a seeded error to show it fails. Save the
  file's bytes first, restore from them afterwards, set `PYTHONDONTWRITEBYTECODE=1`, and never run
  alongside another test run.
- **Downloaded files are untrusted.** Never unpickle, never follow an HDF5 link, run any Python
  that reads them as `uv run python -I -m ...` from the repository root, and never run code from a
  cloned third-party repository.
- **Numbers.** No literature or dataset number is typed into a proposal, task list or page by
  hand. Values enter the registry from the source, with a locator and a second read, and pages
  render them.
- **Do not edit** `src/mosquito_cfd/flight_scale.py`, `tests/_flight_scale_blocks.py`,
  `docs/mosquito-flight-scale.md`, anything under `examples/prelim_sweep*`,
  `examples/boundary_pilot`, `examples/settling_check`, or `openspec/changes/decide-boundary-model`.
- **Text files** are UTF-8 with LF. Commit messages end with the Co-Authored-By line. Push and
  open a pull request only when the user says so.

## 1. Dependencies, package and data root

- [ ] 1.1 Add the `fly` dependency group (`uv add --group fly h5py scipy`) with a comment saying
  what each reads and that CI installs it; change the CI sync line to
  `uv sync --frozen --group viz --group fly`.
- [ ] 1.2 Write `tests/test_fly_paths.py`: unset root is `None`; `source_dir` with the root unset
  raises `RuntimeError` naming `FLY_DATA_ROOT`; `source_dir` joins the id; a root inside a git
  work tree raises `ValueError` matching `inside a git`; ids ``, `..`, `a/b`, `a\b`, `C:x` raise
  `ValueError`. Run; expect failure (no module).
- [ ] 1.3 Implement `src/mosquito_cfd/fly/__init__.py`, `fly/paths.py` (walk up for `.git`, no
  subprocess; ids match `[a-z0-9_]+`) and the `fly_data_root` fixture in `tests/conftest.py`
  with the stated skip reason.
- [ ] 1.4 Run the tests (pass) and `uv run ruff check src/mosquito_cfd/fly tests/test_fly_paths.py`.
- [ ] 1.5 Commit: `feat(fly): add fly dependency group and data-root resolution`.

## 2. Sources manifest

- [ ] 2.1 Write `tests/test_fly_sources.py` (spec: "The sources manifest records identity, licence
  and checksums"; "Nothing licence-restricted is committed"): valid manifest loads; committed
  manifest loads; each bad source field and bad file field is refused; missing publisher checksum
  needs a note; git source needs a 40-hex commit and no files; duplicate ids and unknown keys are
  refused; `verify_file` accepts matching bytes, reports size before hash (`bytes`), reports a
  hash mismatch (`sha256`), and names a missing path; `may_commit_content` for `CC0-1.0`,
  `GPL-3.0-or-later` and `none stated`. Run; expect failure.
- [ ] 2.2 Implement `fly/sources.py` and create `examples/fly_data/sources.json` as
  `{"schema": 1, "sources": []}`. Read the JSON through `mosquito_cfd._json_loader` if it fits
  (duplicate keys and non-finite numbers rejected), else with an `object_pairs_hook` that rejects
  duplicate keys. Hash in 1 MiB chunks. Add `examples/fly_data/** text eol=lf` to
  `.gitattributes` only if `git check-attr eol` does not already report `lf`.
- [ ] 2.3 Run the tests; expect pass.
- [ ] 2.4 Mutation: replace the hash comparison in `verify_file` with `True`; confirm
  `test_verify_file_reports_hash_mismatch` fails; restore.
- [ ] 2.5 Commit: `feat(fly): add data sources manifest with checksum verification`.

## 3. File identification and safe extraction

- [ ] 3.1 Write `tests/test_fly_identify.py` (spec: "Files are identified by content, and
  untrusted content is never executed or followed"): each kind from real files; extension
  ignored; safe extraction returns sorted files; each unsafe member name refuses the whole
  archive with nothing extracted; symlink member refused; declared size over a patched cap
  refused; non-empty destination refused; names equal ignoring case refused. Run; expect failure.
- [ ] 3.2 Implement `fly/identify.py`: `FILE_KINDS`, `identify` from leading bytes only,
  `MAX_EXTRACT_BYTES = 20 * 1024**3`, `UnsafeArchive`, `safe_extract` checking every member
  before writing, extracting into a temporary sibling and renaming at the end, with no recursion
  into nested archives.
- [ ] 3.3 Run the tests; expect pass.
- [ ] 3.4 Mutation: remove the `..` check; confirm the parametrised unsafe-member test fails;
  restore.
- [ ] 3.5 Commit: `feat(fly): identify files by content and extract archives safely`.

## 4. Describers

- [ ] 4.1 Write `tests/test_fly_describe.py` (spec: "The inventory is generated, deterministic and
  committed"; "Files are identified by content, ..."): HDF5 dataset shape, dtype, attrs and stats;
  group listed; all-NaN and empty datasets give `none`; integer and string datasets; external and
  soft links recorded, not followed; chunked stats equal unchunked; nodes sorted; unicode names;
  MATLAB v5 numeric, struct, cell and dunder variables; MATLAB v7.3 refs hidden and a reference
  cycle terminates; `npy` numeric and object dtype not loaded; pickle not opened (marker file
  absent); text file. Run; expect failure.
- [ ] 4.2 Implement `fly/describe.py` with `CHUNK_ELEMENTS = 2**22` and `MAX_REF_DEPTH = 8`;
  import h5py and scipy inside the functions that need them, raising an `ImportError` that names
  `uv sync --group fly` when absent.
- [ ] 4.3 Run the tests; expect pass.
- [ ] 4.4 Mutation: make the external-link branch dereference the link; confirm
  `test_hdf5_external_link_is_recorded_not_followed` fails; restore.
- [ ] 4.5 Commit: `feat(fly): describe HDF5, MATLAB, npy and text files as node trees`.

## 5. Inventory build, query and command line

- [ ] 5.1 Write `tests/test_fly_inventory.py` (spec: "The inventory is generated, deterministic and
  committed"): files and members listed; byte-identical rerun; `dumps` is LF, sorted, ends with a
  newline and round-trips; member paths POSIX; no absolute path or data-root name in the output;
  signature shared across lengths and changed by dtype; a file not matching the manifest and a
  stray file are refused; extraction goes to scratch, not the source directory; `has_field` for a
  top-level file and an archive member (member required); write then load round-trips; the
  command line without `FLY_DATA_ROOT` exits non-zero naming it;
  `test_committed_inventories_match_their_files` (skips visibly without data). Run; expect
  failure.
- [ ] 5.2 Implement `fly/inventory.py`: `SCHEMA`, `TOOL`, `INVENTORY_DIR`,
  `structure_signature`, `build_inventory`, `dumps`, `write_inventory`, `load_inventory`,
  `has_field`, `main` (`<source_id> ...` or `--all`, scratch in a `tempfile.TemporaryDirectory`).
- [ ] 5.3 Run the tests; expect pass, with the committed-inventory test skipped and its reason
  shown.
- [ ] 5.4 Mutation: drop `sort_keys`; confirm a determinism test fails; restore.
- [ ] 5.5 Commit: `feat(fly): build deterministic data inventories from verified files`.

## 6. Registry of sourced values

- [ ] 6.1 Write `tests/test_fly_registry.py` (spec: "Fly sourced values carry a primary source, a
  locator, a species, a condition and a second read"): each invalid entry refused; an unknown
  value with a note allowed; every `source_id` in the manifest; keys equal names; second read
  agrees with the value; quote contains the value; `value` lookup errors; and tests of the
  helpers `first_number` and `numbers_in` (decimals with units, a bracketed list, exponent form,
  thousands comma, Unicode minus, no digits). Run; expect failure.
- [ ] 6.2 Implement `fly/registry.py`: `SPECIES`, `CONDITIONS`, `KINDS`, `FlyValue` with
  validation in `__post_init__`, `SOURCED = {}`, `value`.
- [ ] 6.3 Run the tests; expect pass.
- [ ] 6.4 Mutation: add a temporary entry whose second read reports a number different from its
  value; confirm `test_second_read_agrees_with_value` fails; remove it.
- [ ] 6.5 Commit: `feat(fly): add registry of sourced fly values with second-read check`.

## 7. Generated pages

- [ ] 7.1 Write the fixed prose of `docs/fly/data-inventory.md` (every table is generated from
  files identified by SHA-256 in `examples/fly_data/sources.json`; a field not listed may not be
  relied on by a later proposal) and `docs/fly/sourced-values.md` (the design's rule that every
  number has one home and a locator), each with its empty blocks; create
  `examples/fly_data/findings.json` as `{"schema": 1, "findings": []}`.
- [ ] 7.2 Write `tests/test_fly_blocks.py` (spec: "Generated blocks equal their rendering"):
  committed blocks equal their rendering; exactly one marker pair per block; empty inputs render
  `_None yet._`; members sharing a structure are grouped with shape ranges; units shown only when
  stated; every registry entry reaches the `values` block; a changed value changes the block; a
  bad marker leaves every file untouched; and
  `test_no_other_doc_restates_a_registry_value_with_its_unit`, which scans fly documents only:
  `docs/fly/**/*.md`, `docs/superpowers/specs/*fly*.md` and
  `openspec/changes/add-fly-*/**/*.md`, outside generated blocks, not plans under
  `docs/superpowers/plans/` and not the mosquito pages, with `ALLOWED_RESTATEMENT` holding only
  the design doc. Include a positive control: a planted `<value> <unit>` in a fly document fails
  it, and the same text in a plan does not. Run; expect failure.
- [ ] 7.3 Implement `tests/_fly_blocks.py` with the same surface as
  `tests/_flight_scale_blocks.py`; run `uv run python tests/_fly_blocks.py`.
- [ ] 7.4 Run the tests; expect pass. Run the whole suite, `uv run pytest -q -m "not gpu"`;
  expect pass. Compare any tree-scanning guard that fires with the table in `proposal.md`
  ("Impact"); fix the new file, never the guard.
- [ ] 7.5 Mutation: hand-edit one character inside a committed block; confirm
  `test_committed_blocks_equal_their_rendering` fails; restore.
- [ ] 7.6 Commit: `feat(fly): render fly data and value pages from committed inputs`.

## 8. Download and fill the manifest

No product code. The sources are those of the plan's Task 8 table: `muijres_2014_s1`,
`muijres_2014_paper`, `melis_2024_caltechdata`, `melis_2024_paper`, `flybody_2025_figshare`,
`vaxenburg_2025_paper`, `flybody_code`, `vnl_playground_model`, `melis_2024_code`,
`van_veen_2019`, `whitehead_2022`, `maya_2023`. The DOIs there are unverified: enter what each
landing page shows.

- [ ] 8.1 Confirm the lab share is mounted and has space; if it is not mounted, stop and tell the
  user. Open each landing page and list its files with sizes. If the total exceeds 30 GB or any
  file exceeds 10 GB, stop and report the sizes before downloading. A source behind a login, form
  or payment is left out and listed in the Task 11 handover with the reason.
- [ ] 8.2 Set `FLY_DATA_ROOT`; for each source create its empty directory and download with
  `curl -L --fail -o <name> <url>`. Open, extract or run nothing yet.
- [ ] 8.3 Compute each file's SHA-256 and size; compare the publisher's checksum where one is
  printed. A mismatch means one re-download; a second mismatch stops the task. Where none is
  published, say so in `checksum_note`.
- [ ] 8.4 Fill `examples/fly_data/sources.json`: licence exactly as stated (SPDX id or
  `none stated`), `retrieved` as the download date, full 40-hex commits for git sources.
- [ ] 8.5 Run `uv run pytest tests/test_fly_sources.py -v` and `verify_file` for every dataset and
  paper file through `uv run python -I -c "..."` from the repository root; expect no mismatch.
- [ ] 8.6 Run `uv run python tests/_fly_blocks.py` and `uv run pytest tests/test_fly_blocks.py -v`.
- [ ] 8.7 Commit: `data(fly): record fly data sources with checksums and licences`.

## 9. Generate and commit the inventories

- [ ] 9.1 Run `uv run python -I -m mosquito_cfd.fly.inventory --all`; expect one JSON per source
  and exit 0. A file the describers cannot read is a finding: add a failing test in
  `tests/test_fly_describe.py` reproducing the construct with a synthetic file, fix the
  describer, re-run.
- [ ] 9.2 Run it again into a scratch directory and compare with `git diff --no-index`; expect no
  difference.
- [ ] 9.3 Run `uv run pytest tests/test_fly_inventory.py -v` with `FLY_DATA_ROOT` set; expect
  `test_committed_inventories_match_their_files` to run and pass, not skip.
- [ ] 9.4 Check inventory sizes; if any exceeds 2 MB, stop and report (grouping would move into
  the JSON schema, a change for the user to see).
- [ ] 9.5 Search the inventories for local paths (`c:`, `users`, `home/`); expect none.
- [ ] 9.6 Run `uv run python tests/_fly_blocks.py` and `uv run pytest -q -m "not gpu"`.
- [ ] 9.7 Commit: `data(fly): add generated inventories of the fly datasets`.

## 10. Enter and second-read the sourced values

Entries named in the plan's Task 10 table: the five `flybody_fluidcoef_*` coefficients;
`flybody_wingbeat_frequency`; `flybody_physics_timestep`; `flybody_control_timestep`;
`flybody_flight_clips_total`, `_train`, `_test`; `flybody_flight_median_position_error`;
`flybody_flight_median_orientation_error`; `flybody_body_mass`; `muijres_2014_frame_rate`;
`muijres_2014_robot_wing_length`, `_robot_frequency`, `_robot_fluid_viscosity`;
`melis_wingbeat_count`; `melis_legendre_coefficients_per_wingbeat`; `melis_robot_run_count`;
`melis_robot_wing_length_supplement` and `_code`; `melis_robot_reference_frequency_supplement`
and `_code`; `melis_robot_oil_viscosity_supplement` and `_code`; `vnl_fly_timestep`, `_gravity`,
`_air_density`, `_air_viscosity`, `_wing_inertial_mass`; `vnl_fly_imitation_sim_dt`;
`drosophila_body_inertia_xx`, `_yy`, `_zz` (secondary until the primary source is read). The
design's values are claims to check: enter what the source prints, in its unit, or `None` with a
note. Code entries use species `model` or `robot`, condition `simulation setting` or
`robot experiment`, a `path:line` locator at the manifest's commit, and the line as the quote.

- [ ] 10.1 First read: for each entry, open the source, find the value, and draft the entry with
  locator and verbatim quote, without `second_read`, in a scratch file.
- [ ] 10.2 Second read: one fresh subagent per source, given only the source path (or repository
  and commit) and `(name, locator)` pairs, asked to report the number printed at each locator
  with its unit, exactly as printed, or that none is printed. Record each answer as
  `second_read`.
- [ ] 10.3 Where the reads disagree, reopen the source at the locator; fix the locator or the
  value and repeat the second read for that entry. Never pick one.
- [ ] 10.4 Add the entries to `SOURCED`; run `uv run pytest tests/test_fly_registry.py -v`.
- [ ] 10.5 Run `uv run python tests/_fly_blocks.py` and `uv run pytest -q -m "not gpu"`. The
  restatement test passes only because the design doc is still on `ALLOWED_RESTATEMENT`.
- [ ] 10.6 Commit: `data(fly): enter sourced fly values with locators and second reads`.

## 11. Findings, design corrections and handover

- [ ] 11.1 Write `tests/test_fly_findings.py` (spec: "Findings cite inventory fields or registry
  entries that exist"): ids equal the ten required; status is one of three; resolved findings
  have evidence; unresolved findings have a note; inventory evidence points at a real field;
  registry evidence points at a real entry; each evidence item has exactly one kind and no
  unknown key. Run; expect failure (ids missing).
- [ ] 11.2 Answer each question in `examples/fly_data/findings.json` from the committed
  inventories and the registry, citing fields. An answer that needs array contents the inventory
  does not show is `unresolved`, with a note naming the stage 0b loader that will settle it. Do
  not open the data by hand.
- [ ] 11.3 Run the tests; expect pass.
- [ ] 11.4 Mutation: change one evidence `path` by a character; confirm
  `test_inventory_evidence_points_at_a_real_field` fails; restore.
- [ ] 11.5 Correct the design doc: replace each paper value with a pointer to
  `docs/fly/sourced-values.md` by entry name; delete the paragraph saying its numbers are not yet
  verified; list every value that differed under "Corrections from stage 0"; move resolved items
  out of "Not yet confirmed" with their finding ids; record `FlyValue`, units as printed, and
  the split of stage 0 into 0a and 0b. Empty `ALLOWED_RESTATEMENT` in `tests/_fly_blocks.py`.
- [ ] 11.6 Run `uv run python tests/_fly_blocks.py`, `uv run pytest -q -m "not gpu"`,
  `uv run ruff check .`, `uv run ruff format --check .` and
  `openspec validate add-fly-data-inventory --strict`; expect all to pass.
- [ ] 11.7 Tick this file. Commit:
  `docs(fly): record stage 0a findings and correct the design from verified values`.
- [ ] 11.8 Hand over to the user, in order: the stage 0 gate (`muijres_s1_force_sets`,
  `paired_wing_body_free_flight`, and the design's fallback if either is refuted); every value
  that differed from the design; every unresolved finding and every source not obtained; a
  proposed loader list for `add-fly-data-loaders`, each naming the inventory fields it reads and
  the published quantity that would confirm its conventions. Ask before pushing; run
  `/review-pr` once the pull request is open.
