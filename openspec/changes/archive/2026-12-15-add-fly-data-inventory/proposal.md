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
- a **registry of sourced values**: every number from a paper or from code, with where it is
  printed (the locator) and what it means (what was measured, its unit, how an angle or a
  frequency is defined, whether a code value is the one the model actually uses). A second person
  re-reads each number without seeing it, and the two reads are compared;
- **statements**: facts a paper states only in prose (which species, how a force was scaled),
  quoted with their locator and second-read the same way;
- a record of **units documented outside a file**;
- two **generated pages**, `docs/fly/data-inventory.md` and `docs/fly/sourced-values.md`;
- a **review list** on the values page for three checks that are heuristics: entries that may
  disagree without being grouped as a conflict, second-read prompts that may give the reader the
  answer, and fly documents that may restate a registry value. They fail no test and have no
  exemption list. A person reads the list on the page and in each pull request that changes it;
- **findings**: answers to the design's open data questions, each citing inventory fields,
  registry entries or statements.

The spec delta owns the behaviour; `tasks.md` owns the steps, tests and commit boundaries.

### This is stage 0a, not all of stage 0

Stage 0 of the design has two halves. This change does the first: it records what the downloaded
files contain and what the papers say, without loading array contents into the project beyond
summary statistics. The second half is a separate change, `add-fly-data-loaders`: code that loads
the data and converts units. It is planned after this one, because what the loaders look like
depends on what the files turn out to hold.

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

Downloads live on the lab network share in the folder `fly-proving-ground`, beside
`mosquito-cfd`, named by `FLY_DATA_ROOT`, outside every git work tree (the share's paths per
machine are in "Cluster Path Mappings" in `openspec/project.md`, which this change extends by the
folder name). A local copy
is equivalent, since every file is checked against the manifest's SHA-256. Git sources are cloned
there too. Downloaded files are untrusted: the spec's requirements on untrusted content apply, and
no code from a cloned repository is run. Downloads are fetched with plain `curl -L --fail`,
carrying no name, email or project name.

### Why grouped nodes instead of one node per dataset? (added in PR 3)

PR 2 described every dataset as its own node. On the real files that made two inventories larger
than `MAX_TRACKED_BYTES`: the CaltechDATA deposit of Melis 2024 and the van Veen 2019 database each
hold thousands of sibling groups with one layout (one per session, movie, muscle or simulation
case), so their inventories grew with the number of recordings. Task 9.4 stopped there and the
user chose to group repeated siblings (2026-12-10) over raising the cap or listing those files by
identity only. Numbered siblings with one layout now become one node that records how many it
stands for, the numbers in their names, and lengths and statistics merged across them. Every
inventory field a finding or a stage 0b loader reads is kept, at its pattern path; what is lost
is which statistic belongs to which recording, which the loaders read from the files or from the
full, ungrouped inventories that `--ungrouped` writes to the data share (never into git).

The first grouped build left the Melis inventory over the cap: one HDF5 file holds thousands of
session groups whose `frames` are `float64` in some and `uint8` in others, and the first rule
left two buckets that shared a pattern ungrouped. The user chose (2026-12-11) to group each such
bucket at the pattern followed by `~1`, `~2`, numbered by key, so the layouts stay apart, over
leaving dtype out of the key or exempting the file from the cap.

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
- PR 1 adds the design and the plan under `docs/superpowers/`.

### Modified files

| File | Change | Pull request |
|---|---|---|
| `docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md` | stage 0 split into 0a and 0b; own value class; unit as printed; evaluations per step. Later: values replaced by pointers to the values page, corrections listed | 1, 3 |
| `pyproject.toml`, `uv.lock` | new dependency group `fly` (h5py, scipy) | 2 |
| `.github/workflows/ci.yml` | a `uv lock --check` step, and the `uv sync` step installs `--group viz --group fly` | 2 |
| `tests/conftest.py` | one hunk appended at the end: the fixture `fly_data_root` and the plain function behind it | 2 |
| `.gitignore` | one hunk appended: `.superpowers/` and downloaded-data extensions under `examples/fly_data/` | 2 |
| `openspec/project.md` | dependency groups, install line, directory tree, the CI sync line, the share folder `fly-proving-ground` | 2 |
| `docs/CHANGELOG.md` | `[Unreleased]` entry | 2, 3 |
| `README.md` | one line on the fruit fly proving ground | 2 |
| `.claude/commands/run-ci-locally.md` | the "Module not found" sync line and the "Check dependencies are synced" line become CI's | 2 |
| `.claude/commands/validate-env.md` | the "Dependency Sync Check" sync line becomes CI's | 2 |

Not modified: `.gitattributes` (it already gives `*.json` and `*.md` LF; writers also force UTF-8
and LF), the CI lint paths (no Python under `examples/fly_data/`; the new code is under `src/` and
`tests/`), the Dockerfiles (they install only the default group; `src/mosquito_cfd/fly/` is copied
into the images and imports without h5py or scipy), `docs/future-work.md`.

### Nothing of the mosquito's is edited

Not touched: `src/mosquito_cfd/flight_scale.py`, `tests/_flight_scale_blocks.py`,
`docs/mosquito-flight-scale.md`, anything under `examples/prelim_sweep*`,
`examples/boundary_pilot`, `examples/settling_check`, and `openspec/changes/decide-boundary-model`.
`openspec/project.md` is shared; its edits are kept to small hunks.

### Existing tests that scan the tree

Some existing tests scan every tracked file for wording and numbers (the grid-anchor, boundary and
spec-claim tests). The new files fall under them, so each task stages its files before running
the suite. If a test fires on a hand-written file, we fix the file. If it fires on a generated
inventory, we stop and ask, because generated data is not edited by hand. The full survey of
which test reads which path is in `tasks.md`, group 7.

## Out of scope

- Loaders, unit conversion, frames, sampling beyond step statistics, and any reading of array
  contents (stage 0b, `add-fly-data-loaders`, proposed after the handover).
- Committed fixtures of fly data, whatever their licence.
- CFD runs, solver changes, and any change to `vnl-playground` or the flight task.
