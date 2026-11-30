# Review reconciliation: pin-force-mlp-architecture (round 1, 2026-11-30)

Reviewers: 1 sonnet, 2 opus, 3 skipped (no CI, Docker, dependency or packaging change), 4 sonnet,
5 sonnet, 6 opus.

Paths are relative to `openspec/changes/pin-force-mlp-architecture/`. FS = `specs/force-surrogate/spec.md`, SCB = `specs/surrogate-comparison-bench/spec.md`.

## BLOCKING

**R1 (TDD B1).** "Task 2.2 ... cannot run torch-free as written. `run_training` calls `_measure_inference(primary.model, ...)` ... before `build_training_metadata` ... Fix: keep the real `_fit_one_seed` and use the `_Recorder` from `test_force_surrogate_seams.py:47-81` for `build_model`, `train_model` and `predict`. Also replace `_measure_inference` with a stub ... and replace `build_training_metadata` with a capture-then-raise."
- Addressed exactly as specified, including the sweep seeds and the barred-torch check from TDD I7.
- Where: FS:185 (the scenario's Given lists the real per-seed fit, the recorders, the `_measure_inference` stub, capture-then-raise, `torch` removed and sweep seeds 1235/1236); tasks 2.2.

**R2 (Git B1/B2).** "task 2.3 must change src plus all 3 test files in one commit"; "a red-first commit must never be pushed ... Commit test+impl together per group."
- Each task group is now one commit holding its tests and implementation. Red-first is a local step.
- Where: tasks "Ground rules" (Commits); design "Commit plan" item 3 ("All ten direct callers ... in this commit"); tasks 2.3 lists the 8 + 1 + 1 callers and the `stop` stub.

**R3 (Docs B1, B2, B3).** "`docs/CHANGELOG.md` is missing"; "`openspec/project.md` L419-421 documents the bench `run_metadata.json` fields and will go stale"; "`examples/prelim_sweep_fine/README.md` L23 (the `bench/` row ...) also documents `mlp_hyperparameters`."
- All three added. The review rubric classes these as doc gaps (IMPORTANT), but they were fixed regardless.
- Where: proposal.md:65 (Impact, Docs); tasks 5.2 (`bench/` row), 5.4 (project.md), 5.5 (CHANGELOG).

## IMPORTANT

**R4 (Math I1, TDD I6).** "D5 says the `state_dict` comparison 'also shows that committed `surrogate.pt` files still load' ... Task 1.4 ... never loads a committed checkpoint." Proposed wording: "for each committed `surrogate.pt`, `build_model(len(meta['features']), 6, seed=0).load_state_dict(ck['state_dict'], strict=True)` succeeds."
- Added as a torch-tier scenario and task, using the checkpoint's own `feature_names` (TDD's wording) with width and depth given as literals.
- Where: FS:84 (scenario "Committed checkpoints load into the pinned model"); tasks 1.6.

**R5 (Math I2, Spec A1).** "the absent-field branch never checks the shape"; Math: "assert committed bench `n_params` per MLP entry equals the closed-form `FullyConnected` parameter count"; Spec: "pin the shape check to literals 64/3 ... (literals, not `DEFAULT_*`)".
- All three mechanisms adopted.
- Where:
  - the closed-form check: SCB:105 and tasks 4.4;
  - the literals: FS:158 (`hidden=64, num_layers=3` with the reason) and tasks 4.2;
  - shape from the weights: R4;
  - the residual limit (activation and skip have no parameters) is stated in design D4.

**R6 (TDD I1).** "In CI, nothing checks the pinned values or the shape mapping literally ... Add to 1.1: `model_architecture(5, 6, hidden=64, num_layers=3) == {...}`, and `json.dumps` of it equals the literal JSON ... and every boolean value `is False`."
- Adopted verbatim.
- Where: FS:62; tasks 1.1 (literal known-answer test).

**R7 (Math S1).** "Have task 1.3 also assert `importlib.metadata.version("nvidia-physicsnemo") == "2.1.1"` ... CI cannot catch a bump unless a CPU test reads `uv.lock`, so consider one."
- Both adopted. The CPU test reads `uv.lock`, and the torch test asserts that the installed version equals the lock's.
- Where: FS:26 (requirement text), FS:65 (CPU scenario), FS "Pinned arguments equal the installed defaults" (installed == lock); tasks 1.3 and 1.4.

**R8 (TDD I2, I3; Spec S2).** "The README 'old sentence is gone' check is not red ... must collapse whitespace first ... Also assert 'pinning it is #199' is absent"; "Pin a concrete format, e.g. a key/value table with backticked `` `skip_connections` | `False` ``, parsed with the existing ... `parse_table` helpers."
- Adopted.
- Where: FS:94 (backticked key/value table parsed with the README table helpers), FS:96 (whitespace collapsed; both phrases absent); tasks 5.1.

**R9 (TDD I4).** "The design D4 helper raises `KeyError`, not `AssertionError`, on a removed version ... Use `meta.get("library_versions", {}).get("physicsnemo")`."
- Adopted. The helper uses `(meta.get("library_versions") or {}).get(...)`, which also handles a `null` block.
- Where: design D4 code block; FS:155-157 ("with an `AssertionError` naming the key ... including a record with no `library_versions` block").

**R10 (TDD I5, Spec A3).** "Task 4.3 must be a permanent test ... parametrized ... on in-memory `copy.deepcopy`s. Each case must first pass on the undoctored record"; "Add one clause: `model_architecture: null`, or a partial dict missing `weight_fact`, fails."
- Adopted, with 6 doctorings.
- Where: FS:202, SCB:99; tasks 4.3.

**R11 (TDD I7).** "2.2 has one `build_model` call, so 'all recorded calls received the same values' is vacuous. Pass `sweep_seeds=(1235, 1236)` ... `monkeypatch.delitem(sys.modules, "torch", raising=False)` and assert torch was not re-imported."
- Adopted. Where: FS:185 and the scenario's "And `torch` was not imported"; tasks 2.2.

**R12 (Docs I1, I2).** "Trainer metadata fields (`model_architecture`) are documented nowhere ... Add a parallel sentence [beside the #130 one]"; "the coarse README L229 ('PhysicsNeMo regressor') should still link to it."
- The user chose the fine README as the single home in the clarifying step, so the docs reviewer's "move it to the coarse README" option is not taken. Its fallback (link from the coarse README) and the #130-style sentence are adopted.
- Where: tasks 5.3; proposal.md Impact (Docs).

**R13 (Docs I4).** "`null` versus `{}` for a ridge-only run ... state the reason ... in the spec."
- Kept `null` and stated the reason in the spec. Where: SCB:34; design D3.

**R14 (Spec I1/I2).** "Impact omits ... `openspec/project.md`"; "Say 'audited, no change needed'" for the seams and bench GPU tests.
- Adopted. Where: proposal.md Impact (Tests: "Audited with no change needed"; Docs).

**R15 (Spec I4).** "Mark it in the proposal: '**BREAKING (internal API):** `build_training_metadata` requires `model_architecture`'."
- Adopted, with the rationale for making it required. Where: proposal.md:25.

**R16 (Math S4).** "Scope the sentence to 'every model built by `build_model` under the locked 2.1.1'."
- Adopted. Where: FS:20.

**R17 (Docs I5, Spec F1, TDD nit).** Broken bullet indentation in SCB; an unwrapped line in FS provenance.
- Fixed. Where: SCB:32-35; FS:160.

**R18 (Docs I6, Spec T3/T4).** Line-number references in plan text go stale.
- The proposal and tasks now cite sentence text and symbols. Line numbers remain only in this file.

**R19 (Docs I7).** "add the torch-free `MLP_ARCHITECTURE`/`model_architecture` to the module docstring's 'import tiers' paragraph"; "Make the `build_model` docstring point to `MLP_ARCHITECTURE`."
- Adopted. Where: tasks 1.2.

**R20 (Git 6).** "Run tests/test_t4_stale_claims.py and tests/test_surrogate_bench_readme.py" with the README change.
- Adopted. Where: tasks 5.2.

## SUGGESTIONS adopted

- **TDD S2:** use `getattr` so the red is an assertion failure (tasks 1.1).
- **TDD S3:** subprocess with torch barred (FS "build_model passes every constructor argument"; tasks 1.1).
- **TDD S4:** use `importorskip` rather than the `gpu` marker (tasks ground rules; FS pin scenario).
- **TDD S5 / Math S2:** five named mutants, two seeds, forward comparison mandatory (FS bit-identity scenario; tasks 1.5; design D5).
- **TDD S6:** the final layer's activation is `Identity` (FS:82).
- **TDD S7:** `write_json` round trip and a copy check (FS "build_training_metadata records the architecture it is given").
- **TDD S8:** `mlp_hyperparameters` keys unchanged; `None` added to `test_provenance_fields` (tasks 3.1).
- **TDD S11:** CI's exact pytest and ruff commands (tasks 6.2, 6.4).
- **Math S3:** the proposal states the call in keyword form.
- **Spec S3:** the new bench scenario is renamed "records the MLP class and pinned arguments".
- **Git 8:** row 20 goes in this PR, as row 19 did (tasks 5.6).

## SUGGESTIONS not adopted

- **Spec S4 (split the regressor requirement into an ADDED requirement).** Declined. The pin is a
  property of the shipped regressor and belongs in its requirement. The full-text MODIFIED copy
  was diffed by Reviewer 1 and found clean.
- **Docs I3 (drop the README scenario from the spec).** Declined. The user asked for one documented
  place that cannot drift from the code. The scenario now pins a parsed table, not prose.
- **TDD S9 (derive the expected width and depth from the record).** Declined in favour of literals
  (R5). A future committed surrogate will carry `model_architecture`, and the present branch then
  compares it with the literal. That is correct, because `scripts/train_surrogate.py` has no width
  or depth flag.
- **Docs S3/S5 (shorten the proposal; state the version once).** Partly adopted: the proposal's
  Why section was cut and the signature block removed. The `2.1.1` literal remains in the spec (it
  is normative), the design and the helper.

# Pre-PR review (`/review-pr`, branch mode, 2026-11-30, HEAD `bd0b4db`)

Reviewers: code quality, testing, scientific rigor, performance/build, behavioural correctness.
Verdict: COMMENT (no blocking findings).

## IMPORTANT

**P1 (behavioural I1).** "`_physicsnemo_bumped` ... only sets `library_versions.physicsnemo = "2.2.0"`. It does not remove `mlp_architecture` ... `FAILED test_guards_reject_each_defect[physicsnemo bumped on a record without mlp_architecture] - DID NOT RAISE`" (reproduced on a scratch bench copy carrying the field).
- Fixed. The defect now pops `mlp_architecture` first.
- Where: `tests/test_surrogate_bench_committed.py` `_physicsnemo_bumped`; bench spec delta, new `And` line in "The committed bench record without the field ...".

**P2 (testing I1).** "The absent branch ... accepts any record whose `physicsnemo` is `"2.1.1"`. It cannot tell a pre-#199 record from one written after #199 by a trainer or bench that lost the field ... list the 4 known pre-pin records."
- Fixed with the reviewer's option of naming the known records, done by training commit rather than file hash. Absence now also requires `git.commit` in `PRE_PIN_TRAINING_COMMITS` with `git.dirty is False`; this also covers scientific-rigor S5 (dirty tree).
- Where: `tests/_mlp_architecture.py`; FS provenance text; both spec deltas' doctoring lists (`git.commit` after the pin, `git.dirty` true); design D4 "Tightened after the pre-PR review"; proposal "Why also require a known pre-pin training commit".

**P3 (behavioural S2, a spec mismatch).** "If `library_versions` is a list or a string ... raises `AttributeError`, not an `AssertionError` naming the key."
- Fixed. A non-mapping block is treated as missing.
- Where: `_mapping()` in the helper; synthetic `list-versions` / `string-versions` / `null-git` cases; the `library-versions-list` doctoring.

**P4 (code I1).** The comment "PhysicsNeMo MLP defaults for this small kinematics->coefficients regression" above `DEFAULT_HIDDEN` is false.
- Reworded: these are trainer defaults, not PhysicsNeMo's.

**P5 (science I1).** "the evidence for 'no number changes' never runs in CI ... design.md calls this 'The CPU bit-identity test'."
- Fixed. Design D5 now says "torch tier on the CPU device; local only, never in CI". The PR body will say the same.

**P6 (science I2).** "the bench record cannot rebuild a model from run_metadata alone."
- Not changed. Design D3 deliberately records only the shared part. The per-entry shape follows from `mlp_hyperparameters` (`hidden`, `num_layers`, `phase_harmonics`), and the fine README states inputs = 3 + 2H and 6 outputs.

**P7 (code I2).** The same literal is repeated in several places.
- Partly fixed:
  - `N_OUT` and the committed width/depth now come from `tests/_mlp_architecture.py` in the checkpoint-load test;
  - `_synthetic` uses `DEFAULTS_VERSION`;
  - comments distinguish `CHECKED_PHYSICSNEMO` (the current lock) from `DEFAULTS_VERSION` (the old records).
- Not changed: the runner and the test both build `{"class": MLP_CLASS, **MLP_ARCHITECTURE}`. The literal known-answer test and the runner test's literal class string are the independent checks.

## SUGGESTIONS adopted

- **Torch global state** (performance S2, testing S2): a `restore_torch_state` fixture restores deterministic mode, warn-only and the torch, numpy and Python RNG states around the unmarked torch-tier tests.
- **Barring torch** (performance S1, code S7, behavioural 4): `sys.modules["torch"] = None` instead of deleting it.
- **SiLU after each hidden layer** (testing S6): every hidden layer's activation is checked to equal `F.silu`.
- **Test name** (testing S5): the test now compares `MLP_ARCHITECTURE` with `model_architecture()`.
- **Bench runner check** (science S6): compares JSON text.
- **Runner** (code S4): `mlp_ran` is computed once for both fields.
- **CHANGELOG wording** (code S9, behavioural 3): fixed.
- **Docstrings** (code S5): the module tier note and the `build_training_metadata` summary are updated.
- **Shadowing** (code S1): the parameter's docstring notes that it shadows the function.
- **README** (science S2): "standardised" outputs.

## SUGGESTIONS not adopted

- **Code S2 (`_json_safe` for a mapping proxy):** every path already records a plain dict.
- **Testing S3 (end-to-end GPU assertion on a written `run_metadata.json`):** the two halves are each tested, and a GPU training run is out of scope.
- **Science S3/S4 (derive the record from `_args`; import the class from `MLP_CLASS`):** the recorder and literal tests pin the pair.
- **Performance S3 (README note on running the importorskip torch tier):** recorded in tasks.md 6.3.
