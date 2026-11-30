# Tasks: pin-force-mlp-architecture

## Ground rules

- **TDD.** Write each test first and see it fail locally before writing the implementation it covers.
  An invariance test is instead seen to fail under a named mutant.
- **Commits.** Each group is one commit containing both its tests and its implementation, so CI is
  green at every pushed commit (design "Commit plan"). Never push a red commit.
- **Mutation runs.** Restore files from saved bytes, never with `git checkout`. Set
  `PYTHONDONTWRITEBYTECODE=1`. Never run a mutation alongside another test run.
- **Torch tier.**
  - Run under WSL2 in a WSL-native clone of the branch (`~/repos/mosquito-cfd`), never in a worktree
    created from WSL.
  - Use `wsl -e bash -c '...'` with `export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"`, and
    never `source ~/.profile`.
  - Environment: `UV_PROJECT_ENVIRONMENT=$HOME/.venvs/mosquito-cfd-train-bench uv sync --frozen --all-groups`.
  - Torch-tier tests use `pytest.importorskip("physicsnemo")`, not the `gpu` marker. They run on the
    CPU device and skip cleanly in CI.
- **No training or bench run.**

## 1. Pin the construction (commit 2)

- [x] 1.1 **Test first (CPU, red)** in `tests/test_force_surrogate_architecture.py`:
  - **Recorder test.** Monkeypatch `train.set_seeds` to a no-op. Inject a stand-in
    `sys.modules["physicsnemo.models.mlp"]` whose `FullyConnected(*args, **kwargs)` records its
    arguments. For each `MLP_ENTRIES` row (`n_in = 3 + 2H`), assert there are no positional arguments
    and the kwargs equal `model_architecture(...)` minus `class`.
  - **Literal known-answer test.** `model_architecture(5, 6, hidden=64, num_layers=3)` equals the
    spec's literal dict. `json.dumps(sort_keys=True)` equals the literal JSON text. Each boolean
    `is False`. Two calls return distinct objects.
  - `MLP_ARCHITECTURE["activation_fn"] = "x"` raises `TypeError`.
  - **Torch-barred import.** A subprocess with `sys.modules["torch"] = None` imports the module and
    calls `model_architecture`.
  - Access the new symbols via `getattr(train, ...)` inside the tests, so the red is an assertion
    failure and not a collection error. Confirm red.
- [x] 1.2 Implement `MLP_CLASS`, `MLP_ARCHITECTURE` (`MappingProxyType`), `model_architecture` and the
  new `build_model`:
  - Update the `build_model` docstring: drop the "confirmed … by the de-risk task" wording and point
    to `MLP_ARCHITECTURE` rather than listing the values.
  - Add to the module docstring's import-tier paragraph that the constant and function are torch-free.
  - Export all three from `force_surrogate/__init__.py`. 1.1 goes green.
- [x] 1.3 **CPU lock test:** parse `uv.lock` and assert the `nvidia-physicsnemo` package's version is
  `2.1.1`. The same parser fails on a copy of the lock text with the version changed.
- [x] 1.4 **Torch tier, signature test:**
  - The installed `nvidia-physicsnemo` version equals the `uv.lock` version.
  - `inspect.signature(FullyConnected.__init__)` parameter names are exactly `self` plus the 4 shape
    arguments plus the 5 `MLP_ARCHITECTURE` keys.
  - Each of the 5 defaults equals the pinned value.
  - Mutation, run separately for each key: change that `MLP_ARCHITECTURE` value; the test goes red.
- [x] 1.5 **Torch tier, bit-identity (CPU device):** for each `MLP_ENTRIES` row × seeds {1234, 0},
  compare `build_model(seed=s)` with the frozen pre-change construction (`set_seeds(s)` followed by
  `FullyConnected` with the 4 shape keywords):
  - same `state_dict` keys;
  - every tensor `torch.equal`;
  - forward output on a fixed seeded float32 batch `torch.equal`;
  - the final layer's `activation_fn` returns a mixed-sign tensor unchanged.

  Mutation, each run separately: `activation_fn="gelu"`, `skip_connections=True`,
  `weight_norm=True`, `adaptive_activations=True`, `weight_fact=True`. Each must go red; note which
  check catches it.
- [x] 1.6 **Torch tier, checkpoints:** each committed `surrogate.pt` (coarse, fine, h3) loads with
  `strict=True` into `build_model(len(ckpt["feature_names"]), 6, seed=0, hidden=64, num_layers=3)`.

## 2. Record in trainer metadata (commit 3)

- [x] 2.1 **Test first (CPU, red):**
  - Build `m = model_architecture(5, 6, hidden=64, num_layers=3)`. Call
    `build_training_metadata(..., model_architecture=m)`, write the result with `train.write_json`
    and read it back. The top-level `model_architecture` equals `m`.
  - Mutating `m` afterwards leaves the metadata unchanged.
  - A call without the argument raises `TypeError`.
- [x] 2.2 **Test first (CPU, red):** `run_training` on the committed fine dataset, with the real
  `_fit_one_seed`.
  - Replace `build_model`, `train_model` and `predict` with the shape-correct recorder pattern from
    `tests/test_force_surrogate_seams.py` (`_Recorder`).
  - Stub `_measure_inference`, as `fake_inference` in `tests/test_force_surrogate_seed_sweep.py` does.
  - Replace `build_training_metadata` with a capture-then-raise recorder.
  - Delete `torch` from `sys.modules` and set `sweep_seeds=(1235, 1236)`.
  - Run two cases: (`phase_harmonics=1`, defaults) and (`phase_harmonics=3, hidden=32,
    num_layers=2`).
  - Assert: there are 3 `build_model` calls, all with the same `n_in`/`hidden`/`num_layers` (`n_in`
    5 and 9); the captured value equals `model_architecture(...)` for those values; and `torch` was
    not re-imported.
- [x] 2.3 Implement:
  - Add a required keyword-only `model_architecture` to `build_training_metadata`, copied into
    `extra` as a plain dict.
  - In `run_training`, pass `model_architecture(len(feature_names), len(TARGET_COLUMNS),
    hidden=hidden, num_layers=num_layers)`.
  - Update every direct caller in the same commit: `tests/test_force_surrogate_train.py` (8 calls),
    `tests/test_force_surrogate_seed_sweep.py` (1 call; also check its `stop` stub accepts the new
    keyword) and `tests/test_force_surrogate_train_gpu.py` (1 call).
  - 2.1 and 2.2 go green.

## 3. Record in bench metadata (commit 4)

- [x] 3.1 **Test first (CPU, red)** in `tests/test_surrogate_bench_runner.py`, using the existing
  `fit_seed`/`predict_frame` recorders:
  - Read `run_metadata.json` back from disk.
  - `mlp_architecture == {"class": MLP_CLASS, **MLP_ARCHITECTURE}` for all entries and for
    `mlp_h1,ridge_fixed`.
  - `mlp_architecture is None` for `ridge,ridge_fixed` (add this to `test_provenance_fields`).
  - Each `mlp_hyperparameters` entry still has exactly its 4 keys.
- [x] 3.2 Implement in `surrogate_bench/runner.py`. 3.1 goes green.

## 4. Old committed records (commit 5)

- [x] 4.1 **Test first:** `tests/_mlp_architecture.py::check_recorded_architecture` (design D4), with
  unit tests on synthetic dicts:
  - present and equal: passes;
  - present and different, or `null`, or missing a key: `AssertionError`;
  - absent with `"2.1.1"`: passes;
  - absent with another version, no `physicsnemo` key, or no `library_versions` block:
    `AssertionError` matching the key name.
- [x] 4.2 Wire it into:
  - `tests/test_committed_surrogate_provenance.py` (coarse and fine surrogate) and
    `tests/test_committed_surrogate_h3_provenance.py`, with expected
    `model_architecture(len(meta["features"]), 6, hidden=64, num_layers=3)`;
  - `tests/test_surrogate_bench_committed.py::check_metadata`, key `mlp_architecture`, with expected
    `{"class": MLP_CLASS, **MLP_ARCHITECTURE}`.
- [x] 4.3 **Permanent parametrized test** over the 4 committed records × 6 doctorings, on in-memory
  `copy.deepcopy`s, each case first asserting the undoctored record passes:
  1. version `"2.2.0"`;
  2. version removed;
  3. `library_versions` removed;
  4. field with `activation_fn: "gelu"`;
  5. field missing `weight_fact`;
  6. field `null`.

  Each must raise `AssertionError`. Committed files are not modified.
- [x] 4.4 **CPU known-answer test:** every committed `bench/results.parquet` `n_params` for an MLP entry
  equals `(n_in·h + h) + (L − 1)(h² + h) + (6h + 6)` from `MLP_ENTRIES` (9094 / 9350 / 266246 /
  267270).

## 5. Docs (commit 6)

- [x] 5.1 **Test first (CPU, red):** the README test from the regressor requirement.
  - Parse the "Model architecture" subsection's two tables with the existing README table helpers.
  - The argument table equals `dict(MLP_ARCHITECTURE)` (backticked keys and values).
  - The entry table has one row per `MLP_ENTRIES` entry, with inputs `3 + 2H`, hidden width, layers
    and 6 outputs.
  - The subsection contains `FullyConnected` and "linear output".
  - After collapsing whitespace, the README contains neither "is not set by the trainer" nor
    "pinning it is #199".
  - Confirm red.
- [x] 5.2 In `examples/prelim_sweep_fine/README.md`:
  - write the subsection;
  - replace the "The MLP's activation is not set by the trainer … (pinning it is #199)" sentence
    with a link to it;
  - add `mlp_architecture` to the `bench/` file-table row, with the note that the committed record
    predates it and is read as the 2.1.1 defaults.

  5.1 goes green. Also run `tests/test_t4_stale_claims.py` and `tests/test_surrogate_bench_readme.py`.
- [x] 5.3 In `examples/prelim_sweep/README.md`:
  - in the surrogate section, link "PhysicsNeMo regressor" to the fine README subsection;
  - beside the #130 sentence, add that runs after #199 also record `model_architecture` and that the
    committed records predate it.
- [x] 5.4 In `openspec/project.md`'s bench paragraph, add `mlp_architecture` next to
  `mlp_hyperparameters`.
- [x] 5.5 `docs/CHANGELOG.md` Unreleased: add an entry (no values; closes #199).
- [x] 5.6 `docs/force_surrogate/roadmap.md` change table: add row 20 in row 19's style. Link to the
  README subsection rather than repeating the arguments.
- [ ] 5.7 After the PR opens, comment on #199 correcting the shape: "5 inputs, 3 × 64" is `mlp_h1`
  only.

## 6. Verify

- [x] 6.1 `openspec validate pin-force-mlp-architecture --strict`.
- [x] 6.2 Native Windows suite through the Bash tool, mirroring CI: `uv run pytest -v -m "not gpu"`
  (this includes `tests/test_live_spec_claims.py`).
- [x] 6.3 Torch tier under WSL2:
  - `tests/test_force_surrogate_architecture.py`, `tests/test_force_surrogate_train_gpu.py`,
    `tests/test_surrogate_bench_gpu.py`;
  - `tests/test_committed_surrogate_h3_provenance.py` and `tests/test_surrogate_bench_committed.py`
    (they load torch where available);
  - the full `-m "not gpu"` suite in that environment.
- [x] 6.4 Ruff over CI's exact paths, run as both `uv run ruff check` and `uv run ruff format --check`:
  `src/ tests/ scripts/ examples/prelim_sweep/ examples/prelim_sweep_fine_pilot/
  examples/prelim_sweep_fine/ examples/settling_check/`.
- [x] 6.5 `git diff --stat main` shows no change under `examples/**` other than the two READMEs, and
  every committed JSON, parquet and pt file is byte-identical to `main`.
