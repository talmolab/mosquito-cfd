# Design: pin-force-mlp-architecture

## D1. One source for the construction and the record

`model_architecture(n_in, n_out, *, hidden, num_layers)` returns a new plain dict: `class` (the
dotted path), the four shape keywords under `FullyConnected`'s own names (`in_features`,
`out_features`, `num_layers`, `layer_size`), and `MLP_ARCHITECTURE`'s five items. `build_model`
drops `class` and passes the rest as keywords. The record is therefore literally the constructor
call. `MLP_ARCHITECTURE` is a `types.MappingProxyType`, so it is read-only; `json.dump` cannot
serialize it, so code always records `model_architecture(...)` or `dict(MLP_ARCHITECTURE)`. Both
are torch-free.

Rejected: exposing `activation_fn` as a `build_model` or CLI parameter. Nothing varies it, and a
knob would invite unrecorded variation. Inputs are not validated beyond what `FullyConnected`
does: the function is internal and its callers pass validated ints.

## D2. Pin all five non-shape arguments, not the issue's three

The 2.1.1 signature has five non-shape parameters (`fully_connected.py:94-104`, verified). Pinning
three would leave two on upstream defaults: the same problem the issue reports. The torch-tier
signature test asserts that the parameter set is exactly the four shape arguments plus these five,
so a new constructor argument also fails.

The math reviewer verified the following in the 2.1.1 source:
- `"silu"` goes through the same `get_activation` lookup whether passed or defaulted.
- The final layer is built with `activation_fn=None`, which becomes `Identity`, so it is linear.
- `adaptive_activations` and `weight_fact` at False create no parameters.
- `physicsnemo.Module` records the same `_args` either way, and `_args` is not saved in
  `surrogate.pt`.

## D3. Trainer metadata records the full call; bench records only the shared part

- **Trainer:** a run has one model shape, so it records the full call. `run_training` computes it
  from `len(feature_names)`, `hidden` and `num_layers`, the same values `_fit_one_seed` passes to
  `build_model`. The CPU test runs the real `_fit_one_seed` with three seeds and checks every
  recorded `build_model` call against the captured record.
- **Bench:** shapes differ per entry and `mlp_hyperparameters` already records them, so the bench
  records only `{"class": ..., **MLP_ARCHITECTURE}` once, at top level. This keeps
  `mlp_hyperparameters` meaning "what `fit_seed` received". The value is `null` for a ridge-only run
  because no model was built; `mlp_hyperparameters` stays `{}` there, since it is a map keyed by
  entry.

## D4. Old records: absent means the 2.1.1 defaults, conditioned on version and training commit

`tests/_mlp_architecture.py`:

```python
def check_recorded_architecture(meta, key, expected):
    if key in meta:
        got = json.dumps(meta[key], sort_keys=True)  # JSON text, so 0 cannot pass for False
        want = json.dumps(dict(expected), sort_keys=True)
        assert got == want, f"{key}: recorded {got}, expected {want}"
    else:
        version = (meta.get("library_versions") or {}).get("physicsnemo")
        assert version == "2.1.1", f"{key} absent and physicsnemo={version!r}"
```

Why this is sound:
1. The CPU lock test pins `uv.lock` to 2.1.1.
2. On the torch tier, the signature test proves the installed version is the locked one and that
   its defaults equal `MLP_ARCHITECTURE`.
3. The math reviewer checked the history: every `uv.lock` revision since the trainer landed
   (5833ea7) pins 2.1.1, and the four-keyword `build_model` call is unchanged since then, including
   at the commits that trained each committed record. `scripts/train_surrogate.py` has never had a
   width or depth flag.

The absent branch cannot see shape. Shape is checked from the artifacts' own data instead: the
committed checkpoints load strictly into `build_model(..., hidden=64, num_layers=3)` (torch tier),
and the bench's `n_params` match the closed-form count (CPU). The expected surrogate value uses the
literals 64 and 3, not `DEFAULT_*`, so changing a default cannot change what the old records are
checked against. Activation and skip settings have no parameters, so for old records the version
condition plus the code history is the only evidence. That is accepted.

**Tightened after the pre-PR review.** The version alone would also accept a record regenerated
after the pin (#192 regenerates under the same 2.1.1) that lost the field. The helper therefore
also requires the record's `git.commit` to be one of `PRE_PIN_TRAINING_COMMITS` (`5aeff36`, which
trained the coarse and fine surrogates, and `d577851`, which trained `surrogate_h3/` and the bench)
with `git.dirty` false. Both commits' `build_model` passed only the four shape keywords. Malformed
`library_versions`/`git` blocks are treated as missing, so they fail with the same
`AssertionError`.

## D5. Bit-identity test: invariance, red by mutation

The bit-identity test (torch tier on the CPU device; local only, never in CI, which has no
PhysicsNeMo) compares `build_model` with a frozen copy of the pre-change construction,
at seeds 1234 and 0, for every `MLP_ENTRIES` shape. It passes before and after the change, so it is
not the red-first test. Its power is shown by five named mutants, one per pinned argument:
- `activation_fn="gelu"` and `skip_connections=True` change no `state_dict` entry, so the forward
  comparison catches them. That is why the forward comparison is mandatory.
- `weight_norm=True`, `adaptive_activations=True` and `weight_fact=True` change keys.

The red-first tests are the CPU recorder test and the literal known-answer test for
`model_architecture`. Without the literal test, every CI check would compare against
`model_architecture` itself, and a swapped `num_layers`/`layer_size` would pass.

## Commit plan

A single PR. Red-first is done locally; each commit holds its tests and implementation together,
so CI is green at every pushed commit.

1. `docs(openspec): propose pin-force-mlp-architecture (#199)`
2. `feat(force-surrogate): pin the MLP architecture in build_model (#199)`: tasks 1.x
3. `feat(force-surrogate): record model_architecture in run_metadata.json (#199)`: tasks 2.x. All
   ten direct test calls of `build_training_metadata` are updated in this commit.
4. `feat(surrogate-bench): record mlp_architecture in bench metadata (#199)`: tasks 3.x
5. `test: read committed records without the field as the 2.1.1 defaults (#199)`: tasks 4.x. The
   helper and its wiring go in the same commit.
6. `docs: model architecture in the fine README; changelog, project.md, roadmap row 20 (#199)`:
   tasks 5.x

Rollback is `git revert` of the squash commit. No data changes. Revert only before the #192 rerun
commits records that carry the new fields.
