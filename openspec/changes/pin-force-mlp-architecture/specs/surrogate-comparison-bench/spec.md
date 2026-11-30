## MODIFIED Requirements

### Requirement: Bench artifacts, provenance and claim scope

`scripts/run_surrogate_bench.py` SHALL take these flags:

- `--dataset` (required);
- `--coarse-dataset` (required);
- `--out-dir`;
- `--docker-digest`, named as in the repository's other drivers;
- `--timestamp`;
- `--device` (default `cpu`);
- `--entries` (default all; `ridge,ridge_fixed` gives a CPU-only run; duplicate tokens are
  refused);
- `--epochs` (default 2000; for tests);
- `--allow-dirty`.

It SHALL write into `--out-dir`:

- `results.parquet` (one row per entry, split, seed, target and test configuration);
- `splits.json`;
- `summary.json` (per entry and split: pooled metrics with seed ranges, `per_seed_skill`, the ridge
  selection and rank records, the wrap jumps, the gate block);
- `bench_summary.png` (skill by entry and split, seed range as error bars);
- `run_metadata.json`, captured with a pinned container **digest** and a caller-supplied timestamp. It
  records the dataset sha256 and file, the coarse dataset's sha256, file and recorded image (from
  the `run_metadata.json` beside it, or `null` with the reason, never borrowed from the fine
  corpus's record), how `--docker-digest` was checked against the fine corpus, with dataset paths
  relative to the repository when inside it, the git commit, branch and dirty flag, the hardware block, the seeds,
  the device, the entries and epochs, `mlp_hyperparameters` (for each MLP entry that ran, its
  `hidden`, `num_layers`, `lr` and `phase_harmonics`, the values passed to `fit_seed`; an empty
  object for a ridge-only run), `mlp_architecture` (the class's dotted path under `class` and the
  trainer's `MLP_ARCHITECTURE` arguments, shared by every MLP entry; `null` for a ridge-only run,
  because no model was built, whereas `mlp_hyperparameters` stays an object keyed by entry), the
  `CUBLAS_WORKSPACE_CONFIG` environment value (or `null`),
  and a `library_versions` block (`numpy`, plus `torch` and `physicsnemo` when installed) in the same
  shape the trainer's `run_metadata.json` uses.

`summary.json` SHALL carry a `scope` field whose value is the module constant `BENCH_SCOPE`. It states
three limits:

- interpolation inside, and extrapolation to a held-out outer layer of, a 3 × 3 × 3 grid of
  configurations;
- second-beat data from 2-beat runs that has not settled;
- generic sinusoidal validation kinematics, not van Veen's and not a mosquito's (#142).

The fine README SHALL quote `BENCH_SCOPE` verbatim. The run SHALL refuse a dirty tree unless
`--allow-dirty` is passed, in which case the metadata records `dirty: true`. A tree whose git state
carries no dirty flag SHALL count as dirty. It SHALL also refuse:

- a mutable image tag, or one other than the `docker_image` recorded by a `run_metadata.json`
  beside the fine dataset, or such a file that cannot be read as a JSON object;
- a missing `--timestamp`;
- a non-empty `--out-dir`;
- an unknown, duplicated or empty `--entries` token, or no entries;
- `--epochs` that is not an integer of at least 1;
- an empty `--timestamp`, or a `--device` other than `cpu` or `cuda` (the default CUDA device,
  which the memory probe measures);
- an `--out-dir` that exists and is not a directory.

All refusals SHALL happen before any file is written. The five artifacts SHALL be written
atomically: a failure while writing or moving them leaves `--out-dir` as it was (absent or empty)
and keeps what was written in a staging directory named in the error, so a finished run is never
deleted. An `--out-dir` under a path that is not a writable directory is refused up front. Every check that depends only on the data
(splits, target beat, yardsticks, wrap jumps) SHALL run before the first fit, so a bad corpus is
refused before any GPU time is spent. The committed copy SHALL live in `examples/prelim_sweep_fine/bench/` and
SHALL be produced from a clean tree whose commit is on `main`. A committed bench `run_metadata.json`
without `mlp_architecture` (written before the field existed) SHALL be read as the
`nvidia-physicsnemo` 2.1.1 defaults, and only when its `library_versions.physicsnemo` is `"2.1.1"` and
its `git` block names the clean commit that trained it; it SHALL NOT be rewritten. A present `mlp_architecture` in a committed record SHALL equal
`{"class": "physicsnemo.models.mlp.FullyConnected", **MLP_ARCHITECTURE}` exactly.

#### Scenario: Summary carries scope and provenance

- **Given** a completed bench run
- **When** `summary.json` and `run_metadata.json` are read
- **Then** `scope` equals `BENCH_SCOPE`, the dataset sha256 equals the committed `dataset.parquet`'s, the digest contains `sha256:`, and the timestamp equals the supplied value

#### Scenario: The metadata records each MLP entry's architecture

- **Given** a completed bench run with every entry
- **When** `run_metadata.json` is read
- **Then** `mlp_hyperparameters` has exactly the keys `mlp_h1`, `mlp_h3`, `mlp_w256d5` and `mlp_w256d5_h3`, each with `hidden`, `num_layers`, `lr` and `phase_harmonics` equal to the values the recorded `fit_seed` calls received for that entry
- **And** for a run with `--entries mlp_h1,ridge_fixed` it has only the key `mlp_h1`
- **And** for `--entries ridge,ridge_fixed` the key is present and its value is an empty object

#### Scenario: The metadata records the MLP class and pinned arguments

- **Given** a completed bench run with every entry, one with `--entries mlp_h1,ridge_fixed`, and one with `--entries ridge,ridge_fixed` (CPU tier, `fit_seed` and `predict_frame` recorded)
- **When** `run_metadata.json` is read back from disk
- **Then** in the first two `mlp_architecture` equals `{"class": "physicsnemo.models.mlp.FullyConnected", **MLP_ARCHITECTURE}` and in the third it is `null`
- **And** `mlp_hyperparameters` is unchanged by this field: each entry still has exactly the keys `hidden`, `num_layers`, `lr` and `phase_harmonics`

#### Scenario: The committed bench record without the field is read as the 2.1.1 defaults

- **Given** the committed `examples/prelim_sweep_fine/bench/run_metadata.json`, which has no `mlp_architecture`
- **When** the committed-bench metadata check runs
- **Then** it passes because `library_versions.physicsnemo` is `"2.1.1"` and it was trained at a known clean pre-pin commit
- **And** a parametrized test over in-memory copies, after first checking the undoctored copy passes, fails with `AssertionError` on each of: `physicsnemo` set to `"2.2.0"`; `physicsnemo` removed; `library_versions` removed; `library_versions` a list; `git.commit` set to a commit after the pin; `git.dirty` true; `git.dirty` removed; an `mlp_architecture` with `activation_fn` changed; an `mlp_architecture` missing `weight_fact`; `mlp_architecture: null`
- **And** the bench guard's own defect list fails a copy whose `physicsnemo` is changed after its `mlp_architecture` is removed, so the defect still bites on a bench record that carries the field

#### Scenario: Committed MLP parameter counts match the recorded shapes (CPU tier)

- **Given** the committed `bench/results.parquet` and `MLP_ENTRIES`
- **When** each MLP entry's `n_params` values are read
- **Then** every value equals the closed-form `FullyConnected` count for that entry, `(n_in·h + h) + (L − 1)(h² + h) + (6h + 6)` with `n_in = 3 + 2H`, `h = hidden` and `L = num_layers`, so the committed bench's shapes are checked from its own output and not only from the code's table

#### Scenario: The scope names all three limits

- **Given** `BENCH_SCOPE`
- **When** the scope test runs
- **Then** it contains "3 × 3 × 3", "held-out outer layer", "2-beat", "has not settled" and "#142"

#### Scenario: The README quotes the scope

- **Given** the committed fine README
- **When** the README test runs
- **Then** it contains `BENCH_SCOPE` verbatim

#### Scenario: The summary figure shows every entry and split

- **Given** a synthetic summary with 6 entries and 14 splits
- **When** `bench_summary.png` is written
- **Then** the file exists and the figure has one point with a seed-range error bar per (entry, split)

#### Scenario: The driver rejects unsafe invocations

- **Given** a mutable image tag, a dirty tree without `--allow-dirty`, a missing `--timestamp`, a non-empty `--out-dir`, an unknown or duplicated `--entries` token, `--epochs 0`, or a coarse dataset missing a fine configuration
- **When** `scripts/run_surrogate_bench.py` is invoked
- **Then** it exits non-zero, and the output directory is absent or its prior contents (names and bytes) are unchanged
- **And** with `--allow-dirty` on a dirty tree it runs and records `dirty: true`

#### Scenario: Committed bench results are consistent with their inputs

- **Given** the committed `examples/prelim_sweep_fine/bench/`
- **When** the CPU-tier consistency test runs
- **Then** every summary number recomputes from `results.parquet` to `1e-12`, and the split lists recompute from the dataset.
- **And** the ridge rows recompute on CPU from the dataset as follows:
  - the committed `selection_fragile` equals the recomputed `selection_margin ≤ 1e-6`;
  - for a split with `selection_fragile: false`, every discrete output (`H`, `d`, `α`, `P`, ranks, fold counts, `at_grid_edge`) is exactly equal;
  - for a split with `selection_fragile: true`, the recompute helper `surrogate_bench.ridge.recheck_split` refits at the committed `(H, d, α)` and raises `SelectionNotRecheckedWarning` (defined in `surrogate_bench/ridge.py`);
  - in both cases every score, threshold, `sse`, `grid_sse`, metric and retained σ_r/σ₁ equals the committed value to `rtol = 1e-8`;
  - `selection_margin`, the runner-up gap and any metric near zero also allow `atol = 1e-9`;
  - each dropped σ_{r+1}/σ₁ is `null` on both sides, or below the rank tolerance and `1e-13` on both sides;
  - rank tolerances agree to `rtol = 1e-12`.

#### Scenario: The interpolation MLP rows reproduce the shipped surrogate

- **Given** the committed `bench/summary.json` and `surrogate/metrics.json`
- **When** the CPU-tier regression test runs
- **Then** it first asserts the preconditions recorded in both `run_metadata.json` files: the same `hardware.hostname`, GPU model and driver version, and the same `library_versions.torch` and `library_versions.physicsnemo`
- **And** for each seed in `BENCH_SEEDS` and each target, `per_seed_skill` of `mlp_h1` / `interpolation` equals `seed_sweep.runs[*].per_target[*].skill` exactly

