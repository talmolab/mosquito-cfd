# Boundary pilot

A pre-registered coarse pilot that decides the flapping-wing boundary model: whether the span (y)
stays periodic (#247) and whether the lift direction (z) uses slip walls or outflow (#248). It runs
a far-field reference box R and changes one factor at a time.

- The rules (boxes, metric, verdicts, decision, controls, fallback) are in the spec capability
  `flapping-wing-boundary-model`. Until the change is archived, that is
  [`openspec/changes/decide-boundary-model/specs/flapping-wing-boundary-model/spec.md`](../../openspec/changes/decide-boundary-model/specs/flapping-wing-boundary-model/spec.md);
  afterwards, `openspec/specs/flapping-wing-boundary-model/spec.md`. The record, report and
  manifest schemas are defined there too.
- The reasons are in the change's [`design.md`](../../openspec/changes/decide-boundary-model/design.md).
- [`PREREGISTRATION.md`](PREREGISTRATION.md) is the frozen copy of the rules for the runs.

## Files

| file | made by | notes |
|---|---|---|
| `PREREGISTRATION.md` | authored | **gated**: its sha256 is in every record; frozen when PR 1a merges |
| `decks/inputs.3d.<box>_<kinematics>` | generated (`decks`) | 20 box decks and 2 C3 decks, plus `CONFIRM_<k>` once a confirmation is approved; do not edit |
| `pilot_manifest.json` | generated (`decks`) | deck sha256s, gate margins, C2 pin, `protected_files` |
| `context/yz_slice_247.*` | generated (its script) | the current y-periodic box, from #192's run (see below) |
| `records/*.json` | `record` | copied in after the runs (PR 2) |
| `pilot_coefficients.parquet` | `table` | PR 2 |
| `pilot_report.json` | `report` | PR 2 |
| `boundary_pilot_figure.png` and its `_metrics.json` / `_run_metadata.json` | `figure` | PR 2 |
| `boundary_pilot_slices.png` and its `_metrics.json` / `_run_metadata.json` | `slice` | PR 2; ω_x at the hinge per run, read from plotfiles; report-only |
| `deviations.json` | authored | when a gated or pinned item, or the manifest, changes after the first launch. `report` enforces the gated and pinned entries; a test checks that the latest manifest entry names the committed manifest |
| `DECISION.md` | authored | PR 2 |

`src/mosquito_cfd/benchmarks/boundary_pilot.py` is gated as well. The report, records and figure
code is in the ungated `boundary_pilot_report.py`.

Check that the decks and manifest still regenerate byte for byte (on Windows and on Linux):

```
uv run python scripts/boundary_pilot.py decks --check
```

## Steps

Every CFD launch, local, on gh-04 or on the cluster, needs the user's go-ahead.

1. **Launch checkout.** Use a clean checkout of `main` that contains the pilot. Pull the image by
   digest and check that its IAMReX label equals `docker/build-args.env`. Use an image built
   after the pilot merged: older images have no `--solver-args`, so a cluster probe would run the
   full deck. Use the same image for every pilot run.
2. **Launch.** Pick a records directory **outside the checkout** (records written inside it
   would make the tree dirty), then run:
   ```
   uv run python scripts/boundary_pilot.py launch --records-dir <RECORDS>
   ```
   It refuses when `git fetch origin main` fails, the tree is dirty, HEAD is not on
   `origin/main`, or the records directory is inside the repository. Do not pull the checkout
   between launches unless `launch` refuses because HEAD left `origin/main`, and then pull
   fast-forward only.
3. **Probes.** A probe runs a committed full deck with the solver override `max_step=400`
   (the deck itself is not changed). On gh-04, append `max_step=400` to the solver command line.
   On the cluster, pass `solver-args: "max_step=400"` and `max-step: 400` to the
   `force-surrogate-single-config` template. Probe all 22 decks, plus the C4 probe: CUR_WALL ×
   s55 on a cluster A40. C4 is judged before R3 is launched.
4. **Runs.** R, R2, both CUR_WALL runs and both C3 runs on gh-04, with R3 on a cluster A40 in
   parallel (its 32 GiB arena is in its deck). Then the other boxes. For R3 on the cluster, pass
   `max-step` = the expected row count (6957 for s55, 8000 for val), not the deck's `max_step`,
   which carries the 10% headroom.
5. **Record** each run from its run directory:
   ```
   uv run python scripts/boundary_pilot.py record --records-dir <RECORDS> --run R_s55 \
       --kind full --run-dir <RUN_DIR> --deck examples/boundary_pilot/decks/inputs.3d.R_s55 \
       --gpu-model "NVIDIA RTX A5000" --host gh-04 --image-digest sha256:<64 hex>
   ```
   Kinds are `full`, `control` (C3), `probe`, `c4_probe` (add `--c4-reference` with the gh-04
   probe CSV) and `confirm` (add `--confirms y,z,x`). Probes add `--override max_step=400`.
   On gh-04 the run directory's `command.txt` must hold the exact container command: the deck
   path, then any solver overrides. Leave out shell plumbing such as `2>&1 | tee run.log`: it
   would be read as overrides. `report` checks that the overrides after the deck equal the
   record's. Cluster runs take the command from `run_metadata.json`. Record the gh-04
   `CUR_WALL_s55` probe before the `c4_probe`, which is checked against it.
6. **Confirmation** (only after the user's go-ahead): when `report` sets `confirmation_needed`,
   the production box matches no box already run. Generate its decks only once every other run
   is recorded, since the decided choices come from all of them. Use
   `decks --confirm <y>,<z>,<x>` (the report's `choices`) and add a `deviations.json` entry for
   the manifest. A pilot has one confirmation: `decks` refuses a different one. Merge, then
   `launch` again from the merged commit (a fast-forward pull) and run `CONFIRM_s55` and
   `CONFIRM_val` on gh-04. Record both with `--kind confirm --confirms y,z,x`; a failed run is
   recorded too, as an inadmissible run. `report` refuses a confirmation recorded for only one
   kinematics, and a confirmation of other choices than the decided ones.
7. **Table, report, figures** (PR 2): copy the records into `examples/boundary_pilot/records/`,
   then run `table`, `report` (with `--raw-dir` while the raw CSVs are at hand), `figure`, and
   `slice --plot-dir <DIR>` (repeat `--plot-dir` when the plotfiles are in several folders; each
   run's `<run>/plt<step>` must be in exactly one).
   `report` refuses a record whose pins differ from the current code unless `deviations.json`
   lists the change.

## Raw data

Raw runs stay on gh-04 and are copied once to the cluster share. `table` and `report --raw-dir`
read `<RAW>/<run>/IB_Particle_1.csv`, where `<run>` is the record's run id
(`<box>_<kinematics>`, `C3_<kinematics>` or `CONFIRM_<kinematics>`). Each run directory also
holds `run.log`, and `command.txt` (gh-04) or `run_metadata.json` (cluster).

## The current y-periodic box (#247)

`context/yz_slice_247.png` shows a y–z slice at the hinge (x = 4) of #192's coarse
s55_f115_p30 run in the current corpus box (8 × 4 × 8, y periodic, z slip walls), tiled over two
span periods so the periodic neighbour is visible. Top row: w. Bottom row: streamwise vorticity
ω_x. Frames are the ends of beats 1, 2, 4 and 8 (φ = 0). It is a qualitative picture of what the
pilot measures, not part of any verdict. Its script reads #192's plotfiles from the lab share,
so it regenerates only where that share is mounted.
