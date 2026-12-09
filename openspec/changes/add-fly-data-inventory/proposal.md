# Proposal: add-fly-data-inventory

Fruit fly proving ground, stage 0a. Design:
[`docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md`](../../../docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md)
(its stages and its "Rules for data, numbers and tests"). The fly is a proving ground for the
surrogate-in-the-loop method; the project's target species stays the mosquito.

## Glossary

- **Stage**: one step of the design's plan; stage 0 gets the data in hand, later stages build on it.
- **Locator**: where in a source a number is printed: a table cell, line, sentence, equation or
  `path:line`.
- **Second read**: an independent re-read of a locator by a reader who is not told the value.
- **Database S1**: the robotic-wing and kinematics data supplement of Muijres et al. 2014.
- **Melis deposit**: the data deposit of Melis, Siwanowicz and Dickinson 2024 (robot runs and
  wing kinematics).

## Why

Every later fly stage depends on data nobody in this project has opened. The design's rules
require that plans follow the data in hand, that literature numbers carry a primary source and a
locator, and that tests come first. Today there is no record of what the files hold, and the
design's own literature values were read once with no locator. A stage 1 or stage 3 proposal
written now would rest on a paper's description of the data, not on the data.

## What changes

A new capability, `fly-data-inventory`, in a new subpackage `mosquito_cfd.fly`:

- a **sources manifest** recording each source's identity, licence and checksums, with every
  downloaded file verified against it before use;
- **content-based identification** of downloaded files and **safe extraction** of archives;
- **describers** that turn each file into a tree of names, shapes, types, stated units and
  summary statistics, without running or following anything in it;
- committed, generated **inventories**, one per source, with consistency checks that run in CI
  and a rebuild check that runs where the data is present;
- a **registry of sourced values** that records what each number means (quantity, qualifier,
  unit and its basis, convention, subject, species, side, whether a code value is in effect),
  with **second reads** recorded and compared field by field;
- a record of **units documented outside a file**;
- two **generated pages**, `docs/fly/data-inventory.md` and `docs/fly/sourced-values.md`, and a
  scan that keeps other fly documents from restating registry values;
- **findings**: answers to the design's open data questions, each citing inventory fields or
  registry entries.

The spec delta owns the behaviour; `tasks.md` owns the steps, tests and commit boundaries.

### This is stage 0a, not all of stage 0

The design's stage 0 also asks for a tested loader per source, with each convention confirmed by
reproducing something published, and for frames and sampling read from the data. Loader
signatures depend on what the files hold, so the loaders, unit conversion and any reading of
array contents are a later change, `add-fly-data-loaders` (stage 0b), planned from this change's
inventory and proposed to the user after this change's handover. Stage 0a records sampling only
where a file shows it (a time vector's step statistics).

### Delivered in three pull requests

1. **Proposal** (this branch): the design, the plan and this change.
2. **Tooling** (tasks groups 1 to 7): code, tests, an empty manifest, empty findings and pages
   whose blocks render `_None yet._`. No network and no data.
3. **Data** (groups 8 to 11): downloads, the filled manifest, inventories, registry, second
   reads, findings and the design's corrections. The pages fill here.

### Two deliberate differences from the design

The design is corrected in this change's first pull request to match.

1. **The fly registry has its own value class, `FlyValue`, instead of reusing
   `flight_scale.SourcedValue`.** `SourcedValue` validates against module-level mosquito
   allowlists, so reusing it would mean editing `src/mosquito_cfd/flight_scale.py`, a file owned
   by the mosquito work. `FlyValue` also records what the mosquito class does not: qualifier,
   quantity, convention, unit basis, subject, side and whether a code value is in effect.
2. **Registry values are stored in the unit the source prints**, not converted to SI. Quoting
   accurately comes first; conversion belongs with the loaders in stage 0b.

### Where the data lives

Downloads live on the lab network share in a folder beside `mosquito-cfd`, named by
`FLY_DATA_ROOT`, outside every git work tree (the share's paths per machine are in "Cluster Path
Mappings" in `openspec/project.md`, which this change extends by the folder name). A local copy
is equivalent, since every file is checked against the manifest's SHA-256. Git sources are cloned
there too. Downloaded files are untrusted: the spec's requirements on untrusted content apply, and
no code from a cloned repository is run. Downloads are fetched with plain `curl -L --fail`,
carrying no name, email or project name.

## Impact

- **Affected specs:** new capability `fly-data-inventory`; none modified.
- **BREAKING:** none.

### New files

- `src/mosquito_cfd/fly/` (`__init__`, `paths`, `sources`, `identify`, `describe`, `inventory`,
  `numbers`, `registry`)
- `tests/test_fly_*.py`, `tests/_fly_blocks.py`, `tests/fixtures/fly/` (golden inventory and its
  fixed source bytes)
- `examples/fly_data/sources.json`, `examples/fly_data/inventory/*.json`,
  `examples/fly_data/second_reads/*.json`, `examples/fly_data/findings.json`
- `docs/fly/data-inventory.md`, `docs/fly/sourced-values.md`
- `openspec/changes/add-fly-data-inventory/`

### Modified files

| File | Change | Pull request |
|---|---|---|
| `docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md` | stage 0 split into 0a and 0b; own value class; unit as printed; evaluations per step. Later: values replaced by pointers to the values page, corrections listed | 1, 3 |
| `pyproject.toml`, `uv.lock` | new dependency group `fly` (h5py, scipy) | 2 |
| `.github/workflows/ci.yml` | a `uv lock --check` step, and the `uv sync` step installs `--group viz --group fly` | 2 |
| `tests/conftest.py` | one fixture, `fly_data_root`, appended at the end | 2 |
| `.gitignore` | one hunk appended: `.superpowers/` and downloaded-data extensions under `examples/fly_data/` | 2 |
| `openspec/project.md` | dependency groups, install line, directory tree, the CI sync line, the share folder name | 2 |
| `docs/CHANGELOG.md` | `[Unreleased]` entry | 2, 3 |
| `README.md` | one line on the fruit fly proving ground | 2 |
| `.claude/commands/run-ci-locally.md` | the "Module not found" sync line becomes CI's | 2 |

Not modified: `.gitattributes` (it already gives `*.json` and `*.md` LF; writers also force UTF-8
and LF), the CI lint paths (no Python under `examples/fly_data/`; the new code is under `src/` and
`tests/`), the Dockerfiles (they install only the default group; `src/mosquito_cfd/fly/` is copied
into the images and imports without h5py or scipy), `docs/future-work.md`.

### Nothing of the mosquito's is edited

Not touched: `src/mosquito_cfd/flight_scale.py`, `tests/_flight_scale_blocks.py`,
`docs/mosquito-flight-scale.md`, anything under `examples/prelim_sweep*`,
`examples/boundary_pilot`, `examples/settling_check`, and `openspec/changes/decide-boundary-model`.
`openspec/project.md` is shared; its edits are kept to small hunks.

### Tree-scanning guards that see the new paths

Read on this branch. `tests/_repo_guard.py`, `tests/_stale_claims.py` and `tests/_readme_guards.py`
scan no tree (they take a path or text from their callers, who name files).

| Guard | Scans | Sees |
|---|---|---|
| `tests/test_grid_anchor_claims.py` with `tests/test_grid_anchor_tree.py` | `git ls-files` minus `openspec/changes/`, `openspec/specs/`, `tests/fixtures/`, `docs/CHANGELOG.md`, itself and binary extensions (`.json` is scanned) | `docs/fly/`, `examples/fly_data/`, `src/mosquito_cfd/fly/`, the design and plan |
| `tests/test_boundary_docs.py` | `git ls-files` minus `openspec/changes/`, `openspec/specs/`, three exempt decks, `docs/CHANGELOG.md`, itself; plus the effective text of every capability with a live spec or an active delta. A delta must be tracked (staged suffices) for `test_every_capability_effective_spec_is_scanned` | the same files, and this change's delta |
| `tests/_spec_claims.py` | `openspec/changes/*/specs/<capability>/spec.md` outside `archive` | this change's delta |
| `tests/test_benchmarks_metadata.py` (baked-commit string) | `src/mosquito_cfd/**/*.py` | `src/mosquito_cfd/fly/` |
| `tests/test_new_convention_deck_and_docs.py` (legacy rotation) | `src/`, `tests/`, `examples/` `**/*.py` | the new modules and tests |

Every group stages its files before running the suite, since the scans read the index. A guard
that fires on a new hand-written file is fixed in that file, never in the guard. A guard that
fires on a generated inventory stops the work for the user to decide; generated data is not
edited by hand.

## Out of scope

- Loaders, unit conversion, frames, sampling beyond step statistics, and any reading of array
  contents (stage 0b, `add-fly-data-loaders`, proposed after the handover).
- Committed fixtures of fly data, whatever their licence.
- CFD runs, solver changes, and any change to `vnl-playground` or the flight task.
