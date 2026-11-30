## MODIFIED Requirements

### Requirement: PhysicsNeMo force-coefficient regressor

The trainer SHALL learn the kinematics(+phase) → six-coefficient map with a **PhysicsNeMo** model
(its fully-connected/MLP architecture) and SHALL NOT ship a second (e.g. plain-PyTorch) model as a
fallback. A **bench-only reference model** (the comparison bench's ridge regression, see the
`surrogate-comparison-bench` capability) is not a shipped model: it is never written as a checkpoint,
never loaded by the trainer, and never presented as the Track B surrogate. Model construction and the
training loop SHALL be seeded. The model and training functions SHALL import `torch`/`physicsnemo`
lazily so the surrounding module imports without the optional `train` dependency-group installed.

The model SHALL be `physicsnemo.models.mlp.FullyConnected`, and `build_model` SHALL pass it every
constructor argument explicitly, so no part of the architecture rests on an upstream default. The
shape arguments are `in_features = n_in`, `out_features = n_out`, `num_layers` and
`layer_size = hidden`. The others are the module constant `MLP_ARCHITECTURE` in
`force_surrogate/train.py`, read-only and importable without `torch`: `activation_fn = "silu"`,
`skip_connections = False`, `adaptive_activations = False`, `weight_norm = False` and
`weight_fact = False`. These equal `FullyConnected`'s defaults in the locked `nvidia-physicsnemo`
2.1.1, so every model built by `build_model` under 2.1.1 before this requirement (every committed
surrogate) has this architecture. A module function
`model_architecture(n_in, n_out, *, hidden, num_layers)` SHALL return a new plain `dict`: the class's
dotted path under `class` together with every keyword argument `build_model` passes for those
values. `build_model` SHALL construct the model from that function's arguments, so the record and
the construction cannot differ. The output layer is linear (`FullyConnected` applies no activation
after it). A cluster-free test SHALL fail when `uv.lock` pins an `nvidia-physicsnemo` version other
than 2.1.1, so a dependency bump forces these defaults to be re-checked on the torch tier before
the version is updated.

The trainer SHALL accept `phase_harmonics` (default `1`), validated before any file is read or
written, and pass it explicitly (also at the default) to every per-seed fit, which passes it to
`build_features` and builds the model with `n_in = 3 + 2H`; the CLI SHALL expose it as
`--phase-harmonics` (default `1`). Two public seams SHALL serve callers that need another split:

- `fit_seed(df, split, *, seed, phase_harmonics, ...)` fits one seed on a caller-supplied
  `SplitAssignment`, used verbatim. The per-seed fit with no split calls
  `make_config_splits(df, seed=seed, n_val_configs=...)` exactly once, as before, so the default
  path's inputs, RNG consumption and outputs are unchanged. With an explicit split it SHALL NOT
  call `make_config_splits`. An invalid split (an empty train, validation or test list, overlapping
  lists, or configurations absent from the frame) SHALL raise `ValueError` before any `torch` import;
  an empty validation list is rejected because it would silently skip the best-validation restore.
- `predict_frame(fit, frame)` builds features for arbitrary rows with the fit's own harmonic count
  (from its `feature_names`) and standardisers and returns predictions in coefficient units.

#### Scenario: Module imports without the training dependency-group

- **Given** an environment where `torch`/`nvidia-physicsnemo` are **not** installed (the CI runner)
- **When** `mosquito_cfd.force_surrogate.train` is imported and its pure helpers (`build_features`, `filter_converged_beat`, `make_config_splits`, `Standardizer`, `compute_metrics`) are called
- **Then** the import succeeds and the helpers run — no `torch`/`physicsnemo` import is triggered until a model/training function is invoked

#### Scenario: Model constructs with the right shape (GPU tier)

- **Given** the optional `train` group installed and a CUDA device available
- **When** `build_model(n_in=5, n_out=6, seed=...)` and `build_model(n_in=9, n_out=6, seed=...)` are called and a batch of matching-width inputs is passed through each
- **Then** a PhysicsNeMo model is constructed each time and the forward pass returns a 6-wide output per input row

#### Scenario: build_model passes every constructor argument (CPU tier, no train group)

- **Given** `set_seeds` replaced by a no-op and a stand-in `physicsnemo.models.mlp` module whose `FullyConnected` records its keyword arguments
- **When** `build_model(n_in, 6, seed=0, hidden=h, num_layers=d)` is called for each `MLP_ENTRIES` row of the comparison bench (`n_in = 3 + 2H`)
- **Then** the recorded keyword arguments equal `model_architecture(n_in, 6, hidden=h, num_layers=d)` without its `class` key, and no positional argument is passed
- **And** `model_architecture(5, 6, hidden=64, num_layers=3)` equals the literal `{"class": "physicsnemo.models.mlp.FullyConnected", "in_features": 5, "out_features": 6, "num_layers": 3, "layer_size": 64, "activation_fn": "silu", "skip_connections": False, "adaptive_activations": False, "weight_norm": False, "weight_fact": False}`, its `json.dumps(..., sort_keys=True)` equals the literal JSON text (so `0`/`1` cannot stand in for `False`/`True`), and each boolean value `is False`
- **And** two calls return distinct objects, `MLP_ARCHITECTURE` raises `TypeError` on item assignment, and in a subprocess with `sys.modules["torch"] = None` the module imports and `model_architecture` runs

#### Scenario: The locked PhysicsNeMo version is the one whose defaults were checked (CPU tier)

- **Given** the committed `uv.lock`
- **When** its `nvidia-physicsnemo` package entry is read
- **Then** its version is `2.1.1`, and the test fails on a copy of the lock text with the version changed

#### Scenario: Pinned arguments equal the installed defaults (torch tier)

- **Given** the `train` group installed (skipped cleanly through `pytest.importorskip("physicsnemo")`, not a `gpu` marker, where `physicsnemo` is not importable)
- **When** the installed version and the signature of `FullyConnected.__init__` are inspected
- **Then** the installed `nvidia-physicsnemo` version equals the version `uv.lock` pins, its parameter names are exactly `self`, the four shape arguments and the five keys of `MLP_ARCHITECTURE`, and each of those five defaults equals the `MLP_ARCHITECTURE` value, so a new constructor argument or a changed default fails the test

#### Scenario: Pinning is bit-identical to the implicit defaults (torch tier, CPU)

- **Given** the `train` group installed (skipped cleanly otherwise) and the CPU torch device
- **When** for each `MLP_ENTRIES` row and each of seeds 1234 and 0, a model is built with `build_model(seed=s)` and another by a frozen copy of the pre-change construction (`set_seeds(s)` then `FullyConnected` with only the four shape arguments as keywords), and a fixed seeded float32 input batch is passed through both
- **Then** the two `state_dict`s have the same keys and every tensor is equal (`torch.equal`), and the two forward outputs are equal (`torch.equal`); the forward comparison is required because a changed activation or skip setting alters no `state_dict` entry
- **And** the model's final layer applies no activation: its `activation_fn` returns a tensor with negative and positive entries unchanged (`torch.equal`)

#### Scenario: Committed checkpoints load into the pinned model (torch tier)

- **Given** the committed `surrogate.pt` in `examples/prelim_sweep/surrogate/`, `examples/prelim_sweep_fine/surrogate/` and `examples/prelim_sweep_fine/surrogate_h3/`
- **When** each `state_dict` is loaded with `strict=True` into `build_model(len(feature_names), 6, seed=0, hidden=64, num_layers=3)`, using the checkpoint's own `feature_names`
- **Then** every load succeeds, which also confirms from the weights that each committed surrogate has 3 hidden layers of 64

#### Scenario: The fine README states the architecture from the code (CPU tier)

- **Given** the committed `examples/prelim_sweep_fine/README.md` and its "Model architecture" subsection
- **When** the README test finds the subsection with the README guards' section helper and parses its two tables by their header rows
- **Then** the argument table maps each `MLP_ARCHITECTURE` key, in backticks, to its value in backticks (`` `"silu"` ``, `` `False` ``), equal to `dict(MLP_ARCHITECTURE)` with no extra rows, and the subsection text contains `FullyConnected` and "linear output"
- **And** the entry table has exactly one row per comparison-bench `MLP_ENTRIES` entry, first cell the entry name, whose inputs equal `3 + 2H`, hidden width and hidden-layer count equal that entry's values, and outputs equal 6
- **And** after collapsing whitespace, the README contains neither "is not set by the trainer" nor "pinning it is #199"

#### Scenario: Seeded training reduces loss (GPU/torch tier)

- **Given** the model and a small standardized training batch
- **When** `train_model` runs for a handful of seeded steps
- **Then** the final training loss is strictly less than the initial loss (the loop learns) — the CPU-device determinism of this loop is asserted separately under the reproducibility requirement, not here

#### Scenario: The harmonic count reaches every seed

- **Given** `run_training` with `_fit_one_seed` replaced by a recorder (torch-free)
- **When** it is called with `phase_harmonics=3`, and again with no `phase_harmonics`
- **Then** every seed's recorded call carries `phase_harmonics=3` in the first case and `phase_harmonics=1` in the second, the second run's other recorded arguments and `metrics.json` keys equal those of the pre-change trainer, and `scripts/train_surrogate.py` parses `--phase-harmonics 3` to 3 and defaults to 1

#### Scenario: Invalid harmonic counts fail before any I/O

- **Given** `phase_harmonics` of 0, `True` or 2.5
- **When** `run_training` is called with an output directory that does not exist
- **Then** it raises before reading the dataset, and the output directory is still absent

#### Scenario: The per-seed seams are torch-free up to the model

- **Given** `build_model`, `train_model` and `predict` replaced by recorders (CPU tier) and the committed fine dataset after `filter_converged_beat`
- **When** the per-seed fit runs with no split; `fit_seed` runs with `make_config_splits(df, seed=s, n_val_configs=3)` and `phase_harmonics=1`; `fit_seed` runs with a face split and `phase_harmonics=3`; and `fit_seed` runs with an invalid split
- **Then** the first calls `make_config_splits` once and passes `build_model` `n_in = 5` and training inputs byte-identical to a frozen copy of the pre-change construction; the second, for each seed 1234–1238, passes `build_model`, `train_model` and `predict` arrays byte-identical to the first's; the third calls `make_config_splits` zero times, uses the given lists verbatim, fits the standardisers on that split's training rows and passes `n_in = 9`; the fourth raises `ValueError` before any recorder is called and without importing `torch`

#### Scenario: predict_frame builds the fit's own features (CPU tier)

- **Given** a fit object with a 9-name `feature_names` list and known standardisers, and `predict` replaced by a recorder
- **When** `predict_frame` is called on a frame, and on a frame missing a kinematics column
- **Then** the recorder receives the standardised 9-column matrix, the output is the inverse-transformed recorder output, and the second call raises `ValueError` naming the missing column

#### Scenario: predict_frame reproduces the fit's own predictions (GPU tier)

- **Given** fitted `phase_harmonics = 1` and `phase_harmonics = 3` seeds
- **When** `predict_frame` is called on each seed's test rows in one batch
- **Then** its output equals the fit's own test predictions bitwise

#### Scenario: The bench path trains like run_training (GPU tier)

- **Given** the committed fine dataset and a short epoch count
- **When** the default per-seed fit runs first in a fresh subprocess, and, in another process, an unrelated fit, a `predict_frame` call on the 256-phase grid and a timing loop run before `fit_seed` on the interpolation split for the same seed
- **Then** the two fits' test predictions are bitwise equal; a difference halts the change, because it would mean fit order changes results


### Requirement: Training reproducibility and provenance

The training run SHALL be seeded (python/numpy/torch) with `torch.use_deterministic_algorithms`
enabled, and SHALL emit a `run_metadata.json` via `capture_surrogate_run_metadata` requiring a pinned
container **digest** and a **caller-supplied** timestamp (CC-1). The metadata SHALL record the seeds
(at top level) and, under `library_versions`, the resolved `python`, `numpy`, `pandas` and `pyarrow`
versions on every host and — on the training host where the `train` group is installed — the
resolved `torch`/`physicsnemo` versions. The `python` version SHALL be `platform.python_version()`;
each package version SHALL be read from installed-package metadata without importing the package,
and SHALL be `null` when the package is not installed. The metadata SHALL also record, at top
level, `model_architecture`: the value of `model_architecture(n_in, 6, hidden=..., num_layers=...)`
for the input width, hidden width and depth the run's seeds were built with. Surrogate records
committed before these fields existed SHALL NOT be rewritten. A committed `run_metadata.json`
without `model_architecture` SHALL be read as the `nvidia-physicsnemo` 2.1.1 defaults, and only when
its `library_versions.physicsnemo` is `"2.1.1"` and its `git` block names a clean (`dirty: false`)
commit among those that trained the committed records lacking the field. The committed-artifact
tests SHALL fail, with an `AssertionError` naming the key, a record that has no `model_architecture`
and fails either condition (including a record whose `library_versions` or `git` block is missing or
is not a mapping), and a record whose `model_architecture` is not
exactly equal to `model_architecture(len(features), 6, hidden=64, num_layers=3)` (literal width and
depth, the values every committed surrogate was trained with, so a later change of the defaults
cannot change what the committed records are checked against). Bitwise reproducibility SHALL be
claimed only for the CPU path; the GPU run SHALL be documented as seeded-but-not-bitwise. `wandb` logging SHALL default to
**disabled** (a no-op, without importing `wandb`) and SHALL be opt-in to online; an online wandb
failure SHALL NOT block or truncate the committed `metrics.json`.

#### Scenario: Provenance records digest, timestamp, and seeds (CI tier, no train group)

- **Given** a container image digest containing `sha256:`, a caller-supplied ISO-8601 timestamp, and the run seeds
- **When** the training provenance is captured **without** the `train` group installed
- **Then** the metadata records the git commit, the supplied digest under `docker_image`, the `timestamp` equal to the supplied value verbatim, and the seeds (the `torch`/`physicsnemo` version fields are absent/`null`, not asserted on this tier)

#### Scenario: The Python data stack is recorded on every host (CI tier)

- **Given** the CI environment, without the `train` group
- **When** the training provenance is captured
- **Then** `library_versions` records `python` equal to `platform.python_version()` and `numpy`, `pandas` and `pyarrow` equal to `importlib.metadata.version` of each, all non-null strings, and `seeds` remains a top-level key

#### Scenario: Resolved library versions recorded on the training host (torch tier)

- **Given** the `train` group installed (the A5000/WSL2 training host)
- **When** the training provenance is captured
- **Then** it additionally records the resolved `torch` and `physicsnemo` version strings, so the GPU run's environment is auditable from metadata even though it is not bitwise-reproducible

#### Scenario: The model architecture is recorded (CPU tier, no train group)

- **Given** `run_training` on the committed fine dataset with the real per-seed fit, `build_model`, `train_model` and `predict` replaced by shape-correct recorders, `_measure_inference` replaced by a stub, `build_training_metadata` replaced by a recorder that captures its arguments and then raises, `torch` removed from `sys.modules`, and sweep seeds 1235 and 1236 (three fits per run); once with `phase_harmonics=1` and once with `phase_harmonics=3`, `hidden=32` and `num_layers=2`
- **When** the captured `model_architecture` argument is read
- **Then** all three recorded `build_model` calls received the same `n_in`, `hidden` and `num_layers` (`n_in` 5 and 9 respectively), and the captured value equals `model_architecture(n_in, 6, hidden=..., num_layers=...)` for them
- **And** `torch` was not imported

#### Scenario: build_training_metadata records the architecture it is given (CPU tier)

- **Given** `m = model_architecture(5, 6, hidden=64, num_layers=3)`
- **When** `build_training_metadata(..., model_architecture=m)` is called and the result is written with the trainer's `write_json` and read back
- **Then** the top-level `model_architecture` equals `m`, and mutating `m` afterwards does not change the returned metadata
- **And** `model_architecture` is a required keyword-only argument: a call without it raises `TypeError`

#### Scenario: Committed surrogate records without the field are read as the 2.1.1 defaults (CPU tier)

- **Given** the committed `examples/prelim_sweep/surrogate/`, `examples/prelim_sweep_fine/surrogate/` and `examples/prelim_sweep_fine/surrogate_h3/` `run_metadata.json` files, none of which has `model_architecture`
- **When** the committed-artifact provenance tests run
- **Then** each passes because its `library_versions.physicsnemo` is `"2.1.1"` and it was trained at a known clean pre-pin commit
- **And** a parametrized test over in-memory copies of each record, after first checking the undoctored copy passes, fails with `AssertionError` on each of: `physicsnemo` set to `"2.2.0"`; `physicsnemo` removed; `library_versions` removed; `library_versions` a list; `git.commit` set to a commit after the pin; `git.dirty` true; `git.dirty` removed; a `model_architecture` with `activation_fn` changed; a `model_architecture` missing `weight_fact`; `model_architecture: null`

#### Scenario: Mutable image tag rejected

- **Given** a mutable image tag (e.g. `ghcr.io/talmolab/mosquito-cfd:latest`) with no `sha256:` digest
- **When** the training provenance is captured
- **Then** it raises `ValueError` (inherited from `capture_surrogate_run_metadata`) rather than recording provenance without a pinned image

#### Scenario: Torch-free CPU helpers are bitwise-reproducible (CI tier)

- **Given** the torch-free CPU code paths only (feature build, standardization, config split, metrics) — no `torch` import
- **When** they are run twice with the same seed
- **Then** their outputs are bitwise-identical — this is the CI-gating determinism check, runnable without the `train` group

#### Scenario: Seeded training step is deterministic on the CPU torch device (torch tier)

- **Given** the `train` group installed and the model placed on the CPU torch device
- **When** a seeded `train_model` step is run twice with the same seed
- **Then** the two loss trajectories are identical, and `metrics.json` records `reproducibility.bitwise == "cpu_only"` to scope the claim honestly (the CUDA/GPU run is seeded but not asserted bitwise — cuDNN/TF32 nondeterminism)

#### Scenario: wandb is disabled by default without importing wandb

- **Given** the trainer invoked in the default `disabled` mode (the CI/rerun default) with the `wandb` import barred
- **When** training runs
- **Then** the wandb-gating path is a no-op that does **not** import `wandb` (no `ImportError` on a host without it), and the run completes and writes `metrics.json` with no wandb network call

#### Scenario: wandb online failure does not block metrics.json

- **Given** `--wandb online` selected but no reachable/authenticated wandb backend
- **When** training runs
- **Then** `metrics.json` is still written in full from local state (no missing or partial fields) — the committed artifact never depends on the wandb call succeeding

#### Scenario: An uninstalled package is recorded as null

- **Given** `importlib.metadata.version` raising `PackageNotFoundError` for `pyarrow`
- **When** the training provenance is captured
- **Then** `library_versions.pyarrow` is `null` and the other keys are unaffected

