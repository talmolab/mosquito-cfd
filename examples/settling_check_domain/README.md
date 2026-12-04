# Settling domain study (`add-settling-domain-check`, #204)

Twelve-wingbeat coarse runs of three configurations in the corpus's 8×4×8 box (`current`), in a
16×8×24 box (`large`) and, for `s55_f115_p30`, in an 8×4×24 box (`zonly`). They decide whether
#192's non-settling is a domain effect, and whether the corpora are regenerated (in which box,
with how many beats) or kept at 2 beats with a measured caveat.

The question, the runs, the controls, the rule and the constants are in
[`PREREGISTRATION.md`](PREREGISTRATION.md), which is fixed before any run. This README covers how
the study is run and what its files are; for everything shared with #192 it links
[#192's README](../settling_check/README.md) instead of repeating it.

**Pinned commit:** _recorded here after PR 1 merges_ (every launch uses it).

## Files

| path | what | written by |
|---|---|---|
| `PREREGISTRATION.md` | the study (single narrative home; hash-pinned by every study record) | hand, before the runs |
| `generate_decks.py` | every deck and manifest below (hash-pinned) | hand |
| `settling_manifest.json` | runs, controls, the probe, deck hashes, declared keys, domains, image | `generate_decks.py` |
| `<domain>/inputs/inputs.3d.<config>` | the seven 12-beat decks | `generate_decks.py` |
| `current/controls/inputs.3d.c1_s55_f115_p30` | the C1 deck (400 steps), #192's byte for byte | `generate_decks.py` |
| `large/probe/inputs.3d.probe_s55_f115_p30` | the probe deck (`large_s55` with 400 steps) | `generate_decks.py` |
| `<domain>/sweep_manifest.json` | the domain's configs, for `scripts/extract_forces.py` | `generate_decks.py` |
| `wake_front_192.json`, `wake_front_192.png` (+ `_metrics.json`, `_run_metadata.json`) | the wake front of #192's coarse runs, measured from every plotfile: the evidence behind the 24-unit depth | `scripts/make_wake_front_figure.py` |
| `records/<run>.json`, `probes/<probe>.json` | one record per run, control and probe (results PR) | `scripts/record_domain_run.py`, then copied |
| `<domain>/dataset.parquet` (+ units, run metadata) | each domain's extracted forces (results PR) | `scripts/extract_forces.py` |
| `domain_report.json` | the outcome, the verdicts and every reported value (results PR) | `scripts/check_domain_settling.py` |
| `domain_figure.png` (+ sidecars) | step change per beat, mean CF_z per beat, wake arrival (results PR) | `scripts/make_domain_figure.py` |
| `DECISION.md` | the outcome, with its `domain-decision` block checked against the report (results PR) | hand, from the report |
| `deviations.json` | any edit to a hash-pinned file after the runs started | hand, only if needed |

Raw runs are not in git; directories named `runs/` here are ignored.

## Where the raw data lives

**One copy only**, on the cluster share (drive mapping in
[`openspec/project.md`](../../openspec/project.md)):
`Z:\users\eberrigan\mosquito-cfd\examples\settling_check_domain_2026-12\<domain>\<config>\`, with
C1 in `current\c1_s55_f115_p30\` and the probe in `large\probe_s55_f115_p30\`. Each run directory
holds what #192's do, plus `record.json`. A long run writes 241 plotfiles and 13 checkpoints; a
large one is about 27 GB, so gh-04 needs 35 GB free before it starts.

Each run is copied with `scp` straight from gh-04, verified by file count and force-CSV SHA-256,
and only then deleted from gh-04.

## Procedure

As in [#192's procedure](../settling_check/README.md#procedure) (one run per GPU, a 12 GiB
arena in bytes, `scripts/record_settling_run.py launch` before every run, the image pulled by
digest, each launch with the user's go-ahead), with these differences:

1. **Order.** C1 first: it is the shakedown, and no long run launches until its record
   validates. If C1 exposes a tooling bug, a fix PR re-pins the commit and C1 is re-run. Then the
   probe, which measures the large domain's seconds per step and memory; the user sees those and
   the projected wall times before any long run. Then `current_s55`, `current_s45`,
   `current_s35`, `large_s55`, `large_s45`, `large_s35`, `zonly_s55`.
2. **Records are written into the run directory**, which must be outside the checkout or under
   an ignored `runs/` folder, as `launch` requires: a record anywhere else in this folder would
   make the checkout dirty and refuse the next launch.
   ```bash
   uv run python scripts/record_domain_run.py record --name large_s55_f115_p30 --run-dir <run dir>
   uv run python scripts/record_domain_run.py record --probe --name probe_large_s55_f115_p30 --run-dir <run dir>
   ```
   It adds to #192's record: the study files' hashes at the launch commit, C5 on `current` runs,
   `corpus_difference` instead of C3 outside `current`, and the field output. It exits 1 with a
   one-line message, writing nothing, on any problem, and never overwrites a record.
3. **The results PR** (a fresh branch) copies each `record.json` to `records/<name>.json` (the
   probe's to `probes/`), extracts each domain's dataset with `scripts/extract_forces.py` in a
   checkout other than the launching one, then runs
   `scripts/check_domain_settling.py --field-root <Z: path>` and `scripts/make_domain_figure.py`.
   `DECISION.md` is written by hand from the report.

## Schemas (differences from #192's)

- **`settling_manifest.json`**: `grid` holds the domain; each entry adds `domain` (`prob_hi`,
  `n_cell`, `hinge`, `offset_cells`); the probe is under `probes`.
- **Records**: add `study_file_sha256` (each study gated file at the launch commit),
  `study_files_differing_from_commit`, `field_output` (`plotfiles`, `checkpoints`,
  `avg_pressure_in_every_plotfile`, `plotfile_header_sha256`), C5 on `current` long runs, and
  `corpus_difference` (no `passed`) on `large` and `zonly` runs.
- **`domain_report.json`**: `settling` (#192's report on these runs, labelled as #192's
  constants and rule), `study_preregistration_sha256`, `study_constants`, `precedence`,
  `outcome`, `reported` (`"part_of_outcome": false`).

## What CI checks

- The decks regenerate byte for byte, differ from the corpus decks only in their declared keys,
  and pass every static check.
- The study constants and the rule table match `PREREGISTRATION.md`; #192's pinned files match
  #192's records.
- Once the results are committed: every force-derived number in `domain_report.json` is
  recomputed from the datasets; field values (wake front, near-wing difference) are carried with
  each plotfile `Header`'s SHA-256, and are recomputed only with `--field-root`.
- `wake_front_192.json` recomputes to its metrics. No committed record anchors its `Header`
  hashes, so this is self-consistency, not provenance.

## What this attests

The rule, the outcome mapping and the analysis code were fixed before the study's data existed:
every record pins `settling.py`, #192's pinned files and this study's gated files
(`PREREGISTRATION.md`, `generate_decks.py`, `src/mosquito_cfd/force_surrogate/settling_domain.py`)
at its launch commit. As in #192, this is an attestation, not a proof.

## Freeze rule, for parallel sessions

From the merge of the PR that adds this folder until the results PR merges, no commit to `main`
may touch this study's gated files, `src/mosquito_cfd/force_surrogate/settling.py`, #192's
`PREREGISTRATION.md` and `generate_decks.py`, or the corpus decks in
`examples/prelim_sweep/inputs/`. Changes to `dataset.py`, `extract_forces.py`,
`metadata_capture.py` or `field_surrogate/snapshot.py` should wait until the results PR merges.
