# Fly stage 0a: data inventory and sourced values — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Download the fruit fly datasets, generate a committed inventory of what each file
actually holds, and enter every literature value the fly design quotes into a registry with a
primary source, a locator and a recorded second read.

**Authority.** After the first review round (2026-12-09) the OpenSpec change
`openspec/changes/add-fly-data-inventory/` is the single source for this work: its spec delta
owns the behaviour, and its `tasks.md` owns the steps, tests and commit boundaries. This plan
keeps its header, constraints, review focus and file map; each task below is a pointer.

**Architecture:** A new subpackage `mosquito_cfd.fly`: a sources manifest (identity, licence,
checksums), content-based file identification with safe archive handling, describers that turn a
file into a deterministic tree of names, shapes, types and stated units, inventories built from
verified files, a number parser, and a registry of sourced values with recorded second reads.
Two documentation pages are rendered from the committed inventory JSON, the findings and the
registry, with tests that the pages equal the rendering. Nothing of the mosquito's is edited.

**Tech Stack:** Python 3.11+, numpy, h5py and scipy (new `fly` dependency group), pytest, uv,
OpenSpec.

**Spec:** `docs/superpowers/specs/2026-12-08-fly-surrogate-in-the-loop-design.md` (stage 0,
"Rules for data, numbers and tests", "Keeping fly values apart from mosquito values").

**Scope: this is stage 0a, not all of stage 0.** The design's stage 0 also asks for a tested
loader per source, with each convention confirmed by reproducing something published. Loader
signatures and tests depend on what the files hold, which nobody has seen. Under the design's own
rule ("plans follow the data"), loaders are stage 0b: a second OpenSpec change,
`add-fly-data-loaders`, planned from the inventory this plan produces. Task 11 ends by handing
that inventory to the user.

**Two deliberate differences from the design text**, written into the design in the proposal
pull request:

- The fly registry uses its own value class, `FlyValue`, instead of reusing
  `flight_scale.SourcedValue`. `SourcedValue` validates against module-level mosquito allowlists,
  so reusing it means editing `flight_scale.py`, a file owned by the mosquito work.
- Registry values are stored in the unit the source prints, not converted to SI. Quoting
  accurately comes first; conversion belongs with the loaders.

## Global Constraints

- Every stage is an OpenSpec change that passes `/review-openspec` and gets the user's approval
  before implementation. Change id: `add-fly-data-inventory`.
- Work happens in git worktrees under `.claude/worktrees/`, never in the main checkout, and never
  in files owned by the mosquito work (the list is in the proposal, "Nothing of the mosquito's is
  edited").
- Three pull requests: proposal, tooling, data (see `tasks.md`).
- Downloads go under the directory named by the environment variable `FLY_DATA_ROOT`, which must
  be outside every git repository. Its home is the folder `fly-proving-ground` on the lab network
  share, beside the `mosquito-cfd` folder; the share's path on each machine is in "Cluster Path Mappings" in
  `openspec/project.md`. Each source gets its own new, empty subdirectory named by its source id;
  git sources are cloned there too. Archive extraction and other scratch work stay on the local
  disk. Because every file is checked against the manifest's SHA-256, a local copy of the share is
  equivalent.
- Downloaded files are untrusted. Never unpickle. Never follow an HDF5 link. Run any Python that
  reads them as `uv run --frozen --group viz --group fly python -I -m ...` from the repository
  root. Never run code from a cloned third-party repository.
- No dataset content and no PDF is committed, whatever the licence. Variable names, shapes,
  types, stated units, summary statistics and checksums are committed; data arrays and papers are
  not.
- No request to an outside service carries the user's name, email or project name. Use plain
  `curl -L --fail` with its default user agent.
- Tests first. Each guard is run once against a seeded error to show it fails; restore the file
  from saved bytes afterwards and set `PYTHONDONTWRITEBYTECODE=1` while doing it.
- Text files are written UTF-8 with LF line endings.
- Commit messages end with the session's Co-Authored-By line. Commits go on the feature branch; push and open a pull request only when the user says so.
- Paper values printed in the design are claims to check, not answers. Enter what the source
  prints. No literature value is typed into this plan, the change or a page.

## Review Focus

1. **A file whose extension lies.** A MATLAB v7.3 `.mat` is an HDF5 file; a `.h5` may be
   anything. Files are identified by their leading bytes (and a zip by its member names), and an
   unrecognised file is recorded with size and hash, not guessed at. (Task 3)
2. **An archive that writes outside its directory.** A member with `..`, an absolute path, a
   colon, a backslash, a reserved name or a symlink, or names that collide on a case-insensitive
   disk, make the whole archive refused with nothing extracted. (Task 3)
3. **A file that can run code or reach other files.** Pickle files, `.npz` members, object-dtype
   `.npy`, HDF5 external or soft links, external raw storage and virtual datasets are recorded and
   not loaded, opened or followed. (Tasks 3 and 4)
4. **An inventory that differs between runs.** Re-running on the same files gives byte-identical
   JSON, and a golden inventory from fixed bytes is identical on Linux in CI and Windows locally.
   CI also checks committed inventories for consistency without the data. (Task 5)
5. **A value that matches the design but not the paper.** Each registry entry records what the
   number means (quantity, qualifier, unit basis, convention, subject, species, side), and a
   recorded, structured second read that disagrees in any compared field fails the suite. Facts
   a paper states only in prose are `DocumentStatement` records with their own second read.
   (Tasks 6 and 10)

---

## File structure

| File | Responsibility |
|---|---|
| `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml` | New `fly` group (h5py, scipy), lock check and install in CI |
| `src/mosquito_cfd/fly/__init__.py` | Package marker, one-line docstring |
| `src/mosquito_cfd/fly/paths.py` | Where downloaded data and committed records live |
| `src/mosquito_cfd/fly/sources.py` | Sources manifest: schema, validation, file verification |
| `src/mosquito_cfd/fly/identify.py` | File kind from content; safe zip extraction |
| `src/mosquito_cfd/fly/describe.py` | One file → list of node records |
| `src/mosquito_cfd/fly/inventory.py` | Build, write, load, check and query inventories; CLI |
| `src/mosquito_cfd/fly/numbers.py` | Numbers parsed from text as printed |
| `src/mosquito_cfd/fly/registry.py` | `FlyValue`, `FieldUnit`, `DocumentStatement`, vocabularies, `SOURCED`, `STATEMENTS`, second-read checks |
| `examples/fly_data/sources.json` | The committed manifest |
| `examples/fly_data/inventory/<source_id>.json` | One generated inventory per source |
| `examples/fly_data/second_reads/<source_id>.json` | Second-read prompts and raw answers |
| `examples/fly_data/findings.json` | Answers to the design's open data questions, with evidence |
| `tests/_fly_blocks.py` | Renders the generated blocks of the two pages, including the review block; restatement scan |
| `docs/fly/data-inventory.md`, `docs/fly/sourced-values.md` | The pages |
| `tests/test_fly_*.py`, `tests/fixtures/fly/` | Tests per module; the golden inventory |
| `openspec/changes/add-fly-data-inventory/` | Proposal, tasks, spec delta `fly-data-inventory` |

---

### Task 0: Worktree, proposal and review gate

Done on branch `add-fly-data-inventory`: the worktree, the design and this plan moved into it, the
guard survey in the proposal's "Impact", the change written and validated, and the first review
round's revisions. Remaining: `/review-openspec` passes and the user approves the proposal before
Task 1. See `tasks.md`, "PR 1: proposal".

---

### Tasks 1 to 11

Each task is now a numbered group in `openspec/changes/add-fly-data-inventory/tasks.md`, with its
tests, mutations and commit, and its behaviour in the spec delta
`openspec/changes/add-fly-data-inventory/specs/fly-data-inventory/spec.md`.

| Task | `tasks.md` group | Spec requirements |
|---|---|---|
| 1. Dependencies, package and data root | 1 | Downloaded data lives outside the repository; Committed fly records are read from the source checkout; Missing optional libraries fail loudly |
| 2. Sources manifest | 2 | The sources manifest records identity, licence and checksums; Downloaded files are verified before use |
| 3. File identification and safe extraction | 3 | Files are identified by their content; Archives are extracted only when every member is safe |
| 4. Describers | 4 | Untrusted content is never executed or followed; Files are described as node trees; Missing optional libraries fail loudly |
| 5. Inventory build, query and CLI | 5 | Inventories are built only from verified files; Inventory text is canonical and deterministic; Committed inventories are consistent with the manifest; Inventories can be queried and regenerated; Nothing downloaded is committed |
| 6. Registry of sourced values | 6 | Fly sourced values carry a source, a locator and their meaning; Sourced values are second-read independently and the reads are committed; Numbers are parsed from text as printed; Code-sourced values cite the line in effect; Units documented outside a file are recorded separately; Statements printed only in prose are recorded and second-read; Heuristic checks list items for review and fail nothing |
| 7. Generated pages | 7 | Generated blocks equal their rendering; Possible restatements of registry values are listed for review; Heuristic checks list items for review and fail nothing |
| 8. Download and fill the manifest | 8 | (data) |
| 9. Generate and commit the inventories | 9 | (data) |
| 10. Enter and second-read the sourced values | 10 | (data; the entry names and where to look are listed there) |
| 11. Findings, design corrections and handover | 11 | Findings cite inventory fields, registry entries or statements that exist |
