# Pin the force MLP's architecture explicitly

Issue: [#199](https://github.com/talmolab/mosquito-cfd/issues/199) (tracked in #197).

## Why

`build_model` builds `physicsnemo.models.mlp.FullyConnected` with only the four shape keywords
(`in_features`, `out_features`, `num_layers`, `layer_size`). Every other part of the architecture
is PhysicsNeMo's default. In the locked 2.1.1 that covers five arguments: `activation_fn`,
`skip_connections`, `adaptive_activations`, `weight_norm` and `weight_fact`. The issue names three
of them. Nothing in the repository states any of them, so a dependency bump that changed one would
change every MLP with no diff here. The trainer's `run_metadata.json` also records no architecture
at all; the `hidden`/`num_layers` in `run_training` are `fit_kwargs`, not metadata.

This lands before the bench is rerun on the corpus #192 regenerates, so the rerun inherits the
explicit setting.

## What Changes

- **Pin.** `force_surrogate/train.py` gains a read-only constant `MLP_ARCHITECTURE` (the five
  arguments at their 2.1.1 defaults) and `model_architecture(n_in, n_out, *, hidden, num_layers)`.
  `build_model` constructs the model from exactly that function's arguments. A CPU test fails if
  `uv.lock` moves off 2.1.1, so a bump forces the defaults to be re-checked.
- **Record (trainer).** `run_metadata.json` gains a top-level `model_architecture`.
  **BREAKING (internal API):** `build_training_metadata` takes it as a required keyword-only
  argument. The only non-test caller is `run_training`. It is required because an unrecorded
  architecture is the bug being fixed.
- **Record (bench).** The bench's `run_metadata.json` gains a top-level `mlp_architecture` (class
  plus `MLP_ARCHITECTURE`; `null` for a ridge-only run). `mlp_hyperparameters` is unchanged.
- **Committed artifacts are not regenerated.** Provenance tests read an absent field as the 2.1.1
  defaults, and only when the record says `physicsnemo` 2.1.1 (all four do). Shapes are checked from
  the artifacts' own data: committed checkpoints load strictly into the pinned model (torch tier),
  and the bench's `n_params` match the closed-form count (CPU).
- **Document.** A "Model architecture" subsection in the fine README is the one place the
  architecture is stated. It has a table of the five arguments and a table of the four bench MLP
  entries (the issue's "5 inputs, 3 × 64" is only `mlp_h1`: `mlp_h3` has 9 inputs and the `w256d5`
  entries have 5 hidden layers of 256). A test checks both tables against the code. Other docs link
  to it or record the new metadata fields.

**No behaviour change.** On 2.1.1 the explicit arguments equal the defaults. The math reviewer
confirmed bit-identity for all four shapes on CPU and strict loading of all three committed
checkpoints. Tests make both permanent. No training or bench run is needed, and no reported number
changes.

### Why a behavioural identity check instead of `torch.nn.Identity`?

The approved bit-identity scenario said the final layer's activation "is `torch.nn.Identity`". In
2.1.1, `FCLayer` uses PhysicsNeMo's own `physicsnemo.nn.module.activations.Identity`
(`fully_connected_layers.py:27,77`), so an `isinstance` check against torch's class would fail on
correct code. The test instead checks behaviour: the final layer's `activation_fn` returns a
tensor with negative and positive entries unchanged.

### Implementation notes (reconciled after apply)

- The README test locates the subsection with `_readme_guards._section` and parses its tables with
  a small local parser, because `_readme_guards.parse_table` accepts only `CF_*` rows.
- The committed-record helper compares a present field as sorted JSON text rather than with `==`,
  so `0` cannot pass for `False`. This is stricter than design D4 first showed, and D4 is updated.
- The doctored-copy tests are in `tests/test_committed_mlp_architecture.py` and run the helper on
  all four committed records. The bench's `check_metadata` call is load-bearing through two new
  `_DEFECTS` entries. The calls added to the two surrogate provenance tests are redundant with that
  file: removing them fails nothing. They are kept so each provenance test states the rule.

### Why also require a known pre-pin training commit for an absent field?

The approved rule read a record without the field as the 2.1.1 defaults whenever it named
physicsnemo 2.1.1. The pre-PR review found that this would also accept a record regenerated after
the pin under the same 2.1.1 (as #192 will be) that had lost the field. Absence is now accepted only
from the clean commits that trained the four committed records (`5aeff36`, `d577851`). Malformed
`library_versions` or `git` blocks fail with the same `AssertionError`, as the spec requires. The
same review found the bench's `physicsnemo bumped` defect would stop biting once a bench record
carried `mlp_architecture`; it now removes the field first.

## Impact

- Specs: `force-surrogate` (MODIFIED "PhysicsNeMo force-coefficient regressor", MODIFIED "Training
  reproducibility and provenance"); `surrogate-comparison-bench` (MODIFIED "Bench artifacts,
  provenance and claim scope"). None is in `tests/test_live_spec_claims.py`'s `GUARDED` list.
- Code: `src/mosquito_cfd/force_surrogate/train.py` (`MLP_CLASS`, `MLP_ARCHITECTURE`,
  `model_architecture`, `build_model`, `build_training_metadata`, `run_training`, module docstring);
  `src/mosquito_cfd/force_surrogate/__init__.py`; `src/mosquito_cfd/surrogate_bench/runner.py`.
- Tests:
  - New: `tests/test_force_surrogate_architecture.py`, `tests/test_committed_mlp_architecture.py`
    and `tests/_mlp_architecture.py`.
  - Updated for the new argument: `tests/test_force_surrogate_train.py`,
    `tests/test_force_surrogate_seed_sweep.py`, `tests/test_force_surrogate_train_gpu.py`.
  - Extended: `tests/test_surrogate_bench_runner.py`, `tests/test_committed_surrogate_provenance.py`,
    `tests/test_committed_surrogate_h3_provenance.py`, `tests/test_surrogate_bench_committed.py`.
  - Audited with no change needed: `tests/test_force_surrogate_seams.py` and
    `tests/test_surrogate_bench_gpu.py`, whose `build_model` recorders or calls take `**kwargs` or
    the shape arguments only. No script calls either function.
- Docs: `examples/prelim_sweep_fine/README.md` (new subsection; the `bench/` file-table row; the old
  "not set by the trainer" sentence); `examples/prelim_sweep/README.md` (link from the surrogate
  section; a "runs after #199 record `model_architecture`" sentence beside the #130 one);
  `openspec/project.md` (bench metadata fields); `docs/CHANGELOG.md`;
  `docs/force_surrogate/roadmap.md` (row 20). Checked and unchanged: `docs/field_surrogate/roadmap.md`,
  `docs/future-work.md`, root `README.md`, and the archived bench proposal (a historical record).
- Not touched: committed `surrogate.pt`, JSON and parquet files; every reported number; #192; PR #198.
