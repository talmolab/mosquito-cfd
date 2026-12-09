# Proposal: add-fly-data-inventory

Fruit fly proving ground, stage 0a. Design:
`docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md`. Plan:
`docs/superpowers/plans/2026-12-08-fly-stage0a-data-inventory.md`.

## Why

The fly design puts a CFD surrogate into a MuJoCo flight loop, and every later stage depends on
data nobody in this project has opened yet: the Muijres 2014 Database S1, the Melis deposit and
the flybody flight set. The user requires (2026-12-08) that plans match the data actually in
hand, that tests are in place, and that literature numbers are quoted accurately, so that nobody
has to search the repository for mistakes later.

Today there is no record of what those files hold, and the design's own literature values were
read once, with no locator. A proposal for stage 1 or stage 3 written now would rest on a paper's
description of the data, not on the data.

## What changes

A new subpackage `mosquito_cfd.fly` and the committed records it produces:

- **Sources manifest** (`fly/sources.py`, `examples/fly_data/sources.json`). Each source has an
  id, a kind (dataset, paper or git), a citation, a DOI, a licence, a landing page, a retrieval
  date, and its files with size, our SHA-256 and the publisher's checksum (or a note saying none
  is published). A git source records its full commit.
- **Data root** (`fly/paths.py`). Downloads live under the directory named by `FLY_DATA_ROOT`,
  which must be outside every git work tree, one subdirectory per source id.
- **File identification and safe extraction** (`fly/identify.py`). A file's kind comes from its
  leading bytes, never its extension. Zip archives are checked member by member before anything
  is written; one unsafe member refuses the whole archive.
- **Describers** (`fly/describe.py`). A file becomes a sorted list of nodes: path, node type,
  shape, dtype, string and scalar attributes, and summary statistics computed in chunks. Pickle,
  npz, PDF and unknown files are not opened. HDF5 soft and external links are recorded, not
  followed.
- **Inventories** (`fly/inventory.py`, `examples/fly_data/inventory/<source_id>.json`). One
  generated JSON per source, byte-identical across runs and platforms, built only from files that
  match the manifest. A command-line entry point regenerates them.
- **Registry of sourced values** (`fly/registry.py`). Each literature or code value the fly design
  quotes is one `FlyValue` with a source id from the manifest, a locator, a species, a condition,
  a primary/secondary kind, a verbatim quote and an independent second read. A value whose second
  read differs fails the suite.
- **Generated pages** (`tests/_fly_blocks.py`, `docs/fly/data-inventory.md`,
  `docs/fly/sourced-values.md`). The tables on both pages are rendered from the manifest, the
  inventories, the findings and the registry, and a test requires the committed text to equal the
  rendering. A second test requires that no other fly document restates a registry value with its
  unit.
- **Findings** (`examples/fly_data/findings.json`). One answer per open data question in the
  design ("Not yet confirmed" and the stage 0 gate), each citing inventory fields or registry
  entries that exist, or marked unresolved with a reason.
- **Data and design corrections.** The files are downloaded, the manifest is filled, the
  inventories are generated and committed, the registry is filled and second-read, and the design
  doc is corrected from the verified values.

### This is stage 0a, not all of stage 0

The design's stage 0 also asks for a tested loader per source, with each convention confirmed by
reproducing something published. Loader signatures and tests depend on what the files hold, which
nobody has seen. Under the design's own rule that plans follow the data, the loaders are a later
change, `add-fly-data-loaders` (stage 0b), planned from the inventory this change produces. This
change ends by handing the inventory, the findings and a proposed loader list to the user.

### Two deliberate differences from the design

Both are written back into the design doc in the last task.

1. **The fly registry has its own value class, `FlyValue`, instead of reusing
   `flight_scale.SourcedValue`.** `SourcedValue` validates against module-level mosquito
   allowlists, so reusing it would mean editing `src/mosquito_cfd/flight_scale.py`, which the
   mosquito work is using.
2. **Registry values are stored in the unit the source prints, not converted to SI.** The design
   says the fly registry holds SI values. Quoting accurately comes first; unit conversion belongs
   with the loaders in stage 0b. The mosquito registry also stores values in the unit printed.

## Impact

### New files

- `src/mosquito_cfd/fly/{__init__,paths,sources,identify,describe,inventory,registry}.py`
- `tests/test_fly_{paths,sources,identify,describe,inventory,registry,blocks,findings}.py`,
  `tests/_fly_blocks.py`, one fixture `fly_data_root` in `tests/conftest.py`
- `examples/fly_data/sources.json`, `examples/fly_data/inventory/*.json`,
  `examples/fly_data/findings.json`
- `docs/fly/data-inventory.md`, `docs/fly/sourced-values.md`
- `openspec/changes/add-fly-data-inventory/` (this change), new capability `fly-data-inventory`

### Dependencies and CI

- A new dependency group `fly` in `pyproject.toml` with h5py (HDF5 and MATLAB v7.3 files) and
  scipy (MATLAB v5 files), and the matching `uv.lock` update.
- `.github/workflows/ci.yml` line 39 changes from `uv sync --frozen --group viz` to
  `uv sync --frozen --group viz --group fly`, so the fly tests run in CI instead of skipping.
- The describers import h5py and scipy inside the functions that need them. Without the group
  they raise an `ImportError` naming `uv sync --group fly`; nothing else in the package imports
  them.

### Nothing of the mosquito's is edited

Not touched: `src/mosquito_cfd/flight_scale.py`, `tests/_flight_scale_blocks.py`,
`docs/mosquito-flight-scale.md`, anything under `examples/prelim_sweep*`,
`examples/boundary_pilot`, `examples/settling_check`, and `openspec/changes/decide-boundary-model`.
No existing spec is modified; the delta only adds the capability `fly-data-inventory`. The one
edit to shared test code is the new fixture in `tests/conftest.py`.

### Downloads stay outside the repository

Downloaded files are untrusted. Nothing is unpickled, no HDF5 link is followed, any Python that
reads them runs as `uv run python -I -m ...` from the repository root, and no code from a cloned
third-party repository is run. Data arrays and paper PDFs are never committed; only names,
shapes, types, stated units and summary statistics are. Downloads are fetched with plain
`curl -L --fail`, carrying no name, email or project name.

### Tree-scanning guards that will see the new files

Read from the guard files on this branch. "Yes" means the guard reads files there (once they are
tracked); "delta" means it reads the change's spec delta as effective spec text.

| Guard | What it scans, as written in the file | `docs/fly/` | `examples/fly_data/` | `src/mosquito_cfd/fly/` | `openspec/changes/add-fly-data-inventory/` |
|---|---|---|---|---|---|
| `tests/_repo_guard.py` | No tree scan. `repo_entry_above(path)` walks from one given path up through its parents looking for a `.git` entry; used by the `no_repo_above` fixture in `tests/conftest.py`. | no | no | no | no |
| `tests/_stale_claims.py` | No tree scan. Pure functions on text (`stale_claims`, `normalize`, `python_prose`). Its callers read named files only (`tests/test_t4_stale_claims.py`: `examples/flapping_wing/RESULTS.md`, `examples/flapping_wing/figures/README.md`, `src/mosquito_cfd/benchmarks/flapping_wing.py` and others by name). | no | no | no | no |
| `tests/_spec_claims.py` | `SPECS_DIR = openspec/specs`, `CHANGES_DIR = openspec/changes`. For a requested capability, reads `openspec/specs/<cap>/spec.md` and every `openspec/changes/*/specs/<cap>/spec.md` except under `archive`. A delta must have exactly one section per kind and no RENAMED section, and an ADDED name must not already exist. | no | no | no | delta |
| `tests/_readme_guards.py` | No tree scan. Pure helpers on README text passed in by callers. | no | no | no | no |
| `tests/test_grid_anchor_claims.py` | Defines the scope: `git ls-files -z` from the repository root, minus prefixes `openspec/changes/`, `openspec/specs/`, `tests/fixtures/`, minus files `docs/CHANGELOG.md` and itself, minus extensions `png jpg jpeg gif ico pdf xlsx xls parquet pt pth ckpt mat npy npz`. `scan_specs` reads `openspec/specs/*/spec.md` with active deltas applied. Rules (`RULES`): species, identifier, stroke label, half-amplitude, enclosure, anchor and frequency, all aimed at the retired mosquito-anchor claims about the preliminary grid. | yes | yes (`.json` is not excluded) | yes | no (excluded prefix; the new capability has no live spec until archive) |
| `tests/test_grid_anchor_tree.py` | Runs the scan above over every in-scope tracked file and `scan_specs` over `openspec/specs/*/spec.md`; asserts no scanned path starts with `openspec/changes/`. | yes | yes | yes | no |
| `tests/test_boundary_docs.py` | Retired-term guard over `git ls-files -z`, minus `docs/CHANGELOG.md`, itself, three exempt decks under `examples/flapping_wing/`, and prefixes `openspec/changes/`, `openspec/specs/`. A file with a NUL byte is skipped as binary; a file that is not UTF-8 is an error. Plus the effective text of every capability with a directory under `openspec/specs/` or under an active change's `specs/`. `test_every_capability_effective_spec_is_scanned` requires the delta to be tracked by git. The boundary table check reads tracked `examples/**` files whose name contains `inputs.3d` and that set `particle_inputs.hinge_y`. | yes | yes (must be UTF-8) | yes | delta |

Two further tree scanners outside that list also see the new code:

- `tests/test_benchmarks_metadata.py::test_the_baked_commit_source_string_has_one_definition`
  reads `src/mosquito_cfd/**/*.py` for the string `docker-image-build-arg`.
- `tests/test_new_convention_deck_and_docs.py::test_no_legacy_rotation_composition_anywhere`
  reads `src/**/*.py`, `tests/**/*.py` and `examples/**/*.py` for the old rotation products.

Neither pattern belongs in fly code. The design doc and the plan, tracked by this change's first
commit, fall under the grid-anchor and retired-term scans too. Task 7 runs the whole suite and
compares any guard that fires with this table; a guard that fires on a new file is fixed in the
new file, never in the guard.

## Out of scope

- Loaders, unit conversion and convention checks (stage 0b, `add-fly-data-loaders`).
- Committed fixtures of fly data.
- Any change to `vnl-playground`, the flight task or the solver.
