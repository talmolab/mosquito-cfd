# Tasks: add-settling-domain-check

Rules:
- **Tests come first.** Each test is written and seen to fail for the right reason before its
  code, and committed together with its implementation, so every commit is green.
  - Tests that pin existing state (1.1, the first test in 2.1, the fixture test in 7.4) cannot
    fail first; their mutation is the proof.
- **Every new guard is failable.** Mutate it, and the test must fail.
  - Mutation scripts use `PYTHONDONTWRITEBYTECODE=1`, restore each file from its saved bytes, and
    never run alongside another test run.
  - The mutations are listed per task, and the log of every mutation goes in the PR description.
- **Commits** say `advances #204` and never use a closing keyword, even negated.
- **Before each commit,** from Git Bash: `uv run --frozen ruff check`,
  `uv run --frozen ruff format --check` and `uv run --frozen pytest -m "not gpu"`.
- **Before every push:**
  - merge `main` in (never rebase);
  - run `git merge-base --is-ancestor origin/main HEAD` and
    `openspec validate add-settling-domain-check --strict`;
  - push only with the user's approval.
- **JSON** is written with `newline="\n"` and `allow_nan=False`.
- **HUMAN GATE** means the user's explicit go-ahead.

## PR 1 — pre-registration, decks, tooling (branch `add-settling-domain-check`)

### 0. Proposal
- [ ] 0.1 Commit the approved change directory first:
  `docs(openspec): propose add-settling-domain-check (advances #204)`.

### 1. Pinned files stay pinned
- [ ] 1.1 Test (`tests/test_settling_domain.py`): `settling.py` and #192's `PREREGISTRATION.md`
  and `generate_decks.py` hash to every committed `examples/settling_check/records/*.json`'s
  `file_sha256`.
  - Mutation: feed the test a modified copy's bytes.

### 2. Constants and outcome table (`settling_domain.py`, study `PREREGISTRATION.md`)
- [ ] 2.1 Tests first:
  - the constants block parses: anchors exactly once; a repeated name fails; comma lists allowed
    for `WAKE_DEPTHS`;
  - module ↔ block, both ways (missing in either);
  - the outcome table block parses, and equals the code's `RULE_ROWS` in order, condition and
    action;
  - the domain tolerance is `settling.SETTLED_TOLERANCE` (identity, not a copy);
  - each `WAKE_DEPTHS` entry, `WAKE_REF_DEPTH` and `WAKE_FLAG_DEPTH` lands on a cell centre
    relative to each hinge (z = 4 and z = 18) at dx = 0.125, and `WAKE_FLAG_DEPTH` is in
    `WAKE_DEPTHS`.

  Mutations: change a module constant; swap two `RULE_ROWS`; move a depth off a cell centre.
- [ ] 2.2 Write `examples/settling_check_domain/PREREGISTRATION.md` from design D3–D6:
  - the question, the runs, the deck key sets and values;
  - the controls, the rule table and the reasons;
  - the reported values;
  - the limitations:
    - coarse only, with N confirmed on the fine grid before any regeneration;
    - a deeper box is still a box;
    - the current-domain runs extend #192's existing data;
    - corpus kinematics, re-scoped if a later change (#142, or a ν* deck parameter) replaces
      them;
    - the `zonly` role;
    - the wake flag;
  - precedence and the freeze rule;
  - both blocks.
- [ ] 2.3 Implement the constants, `RULE_ROWS` and the block parsers in `settling_domain.py`.

### 3. Decks, manifests, CI paths
- [ ] 3.1 Tests first (`tests/test_settling_domain_decks.py`, through `build(repo)`, which writes
  nothing):
  - one test per scenario of the decks requirement, each calling its own check function. The
    block-size case uses centre and hinge at z = 4, `prob_hi = 8 4 7.5` and `n_cell = 64 32 60`;
  - the key values: `plot_per`, `check_per`, `check_int`, `derive_plot_vars`, the arena,
    `max_step`/`stop_time` = `derive_run_duration(f*, 12)`;
  - each entry's `n_wingbeats == 12`, `source_deck`/`source_deck_sha256` pointing at the
    `prelim_sweep` deck, `deck_sha256` matching the file, and `frames_per_beat` in the manifest;
  - the C1 deck byte-identical to #192's;
  - the probe differs from `large_s55` only in `max_step`;
  - `domain.offset_cells` is (32, 0, 112) for `large` and (0, 0, 112) for `zonly`;
  - the declared controls are `C3, C4, C5` in `current` and `C4` elsewhere; the probe sits
    outside `runs`/`controls`;
  - `--check` flags a stale deck, a stale manifest and an orphan;
  - every file is LF-only.

  Mutations:
  - drop each of static checks 1–7 in turn, each tested by a direct call (check 7 with a changed
    `ns.cfl`; check 4 with a hinge at the wing centre);
  - the C1 byte comparison;
  - the `--check` orphan scan.
- [ ] 3.2 Implement `generate_decks.py`, run it, and check `git ls-files` covers every generated
  file. In the same commit, add `examples/settling_check_domain/` to both ruff lines of
  `.github/workflows/ci.yml` (and their comment), and to `openspec/project.md`'s lint list and
  structure tree. The directory then holds a `.py`, so ruff has no E902.
- [ ] 3.3 Add `examples/settling_check_domain/**/runs/` to `.gitignore`. Test with
  `git check-ignore -q --no-index` (copy `_ignored` from `tests/test_settling_decks.py`) that a
  `runs/` path is ignored, and that the decks, `records/` and `probes/` are not.

### 4. Controls: C5 and C4 (before the record writer, which needs them)
- [ ] 4.1 Tests first:
  - the C5 scenarios: the step-10,000 divergence names step and time; coverage of 18,823, 16,000
    and 13,913;
  - a missing step fails;
  - the C4 scenario: a log with one interior step below `ns.fixed_dt` gives `passed: false`;
  - a fixture study without C5 gives `controls_incomplete`; one with a failing C5 or C4 gives
    `control_failed`.

  Mutations: compare against the corpus instead of #192's dataset; drop the step from the
  message.
- [ ] 4.2 Implement `c5_control`. The reference is `examples/settling_check/coarse/dataset.parquet`
  and that grid's `sweep_manifest.json` `stop_time`. C4 is `build_run_record`'s, unchanged.

### 5. Records and attestation (`settling_domain.py`, `scripts/record_domain_run.py`)
- [ ] 5.1 Tests first:
  - one test per scenario of the attestation requirement;
  - `study_provenance` with an injected runner that reports a clean status but `git show`
    content that differs; a file absent at the launch commit;
  - `validate_study_record` rejects:
    - a missing study hash;
    - `C3` on a `large`/`zonly`/probe record;
    - `corpus_difference` with `passed`;
    - a `large` record without `corpus_difference`;
    - a probe record with `corpus_difference`;
  - `field_output`:
    - the expected counts are derived from the deck by the crossing rule (241 and 13 for a long
      run; checked against #192's 161 and 9 at 8 beats; the probe's from its 400 steps);
    - on synthetic `Header` text: `avg_pressure` absent on a long run or the probe fails, and on
      C1 it passes;
    - one plotfile or checkpoint short fails;
  - the script exits 1 with no traceback and writes nothing for each of:
    - an unknown name;
    - a missing CSV, log, deck, `launch.json` or `hardware.json`;
    - two run-time lines;
    - a docker label failure (stub it, as `tests/test_settling_report.py` does);
    - `--probe` with a run name, and a run with a probe name;
  - it refuses to overwrite;
  - it writes only `<run-dir>/record.json`, LF and NaN-free;
  - the probe's manifest view is written to a temporary directory outside the checkout;
  - an end-to-end probe record and a `large` record, through `build_run_record`, on a fixture
    tree;
  - `check_study_precedence`:
    - every deviation field: wrong old, wrong new, empty reason, missing `pr`;
    - a `deviations.json` that is not a list;
    - malformed record JSON;
    - a stray and a missing record, and a missing probe, with `require_complete=True`, and with
      `domain_report.json` present;
    - a run in a non-git `tmp_path`.

  Mutations:
  - skip the study-hash comparison;
  - accept `C3` on a `large` record;
  - keep the probe's corpus comparison;
  - write before validating;
  - drop refuse-overwrite;
  - drop each set-equality trigger;
  - skip the `probes/` set;
  - drop the `reason`/`pr` requirement;
  - drop the `avg_pressure` check;
  - drop the count check.
- [ ] 5.2 Implement them. Reuse `settling.git_provenance`, `build_run_record`,
  `validate_run_record` and `compare_force_csv` unchanged, and `record_settling_run.py launch`
  unchanged.

### 6. Outcome rule (gated: `decide_domain_outcome`, `domain_difference`)
- [ ] 6.1 Tests first:
  - one test per scenario of the outcome requirement, with every run named;
  - `domain_difference`:
    - the 1.01× case;
    - it equals `settling`'s distance on the same pair;
    - clamped rows are dropped;
    - a missing beat 12 raises naming the run;
  - row precedence: rows 3 and 4 both match, and row 3 wins; rows 4 and 5 both match, and row 4
    wins; the gate fails, and row 5 wins;
  - `d12` exactly `SETTLED_TOLERANCE` passes the gate;
  - the four verdicts, and `confinement_biased`;
  - the three z-only readings, conditioned on the `s55` verdict;
  - the fine-grid confirmation statement on regenerate actions;
  - a JSON round-trip of the inputs (a `null` `max_noise` stops).

  Mutations:
  - swap rows 4 and 5;
  - drop row 3;
  - drop the `d12` gate;
  - let `zonly` noise stop;
  - treat `null` noise as finite;
  - ignore a missing run;
  - ignore a failed precedence in row 1;
  - drop the z-only condition.
- [ ] 6.2 Implement `domain_difference` and `decide_domain_outcome` as pure functions.

### 7. Reported diagnostics (`settling_domain_report.py`, ungated)
- [ ] 7.1 Tests first:
  - the report scenarios, except the #192 fixture (7.4);
  - the translated-box test uses the real `snapshot._region_bounds`, not a fake reader;
  - `wake_flux_series`:
    - an analytic `w` field with a closed-form footprint and plane flux;
    - the same field translated into the large domain gives the same footprint flux;
    - a depth outside the domain is skipped;
  - wake arrival:
    - equality counts (`≥`);
    - time and beat reported;
    - the flag fires from either series, and not when neither arrives;
  - force differences at beats 2 and 8: a missing beat on one side is omitted; the pairs are
    correct;
  - the field difference raises on a shape mismatch, NaN, or `u_ref ≤ 0`;
  - frames pair by `settling.frame_index`; a missing frame raises naming beat and frame;
  - `Header` hashes are carried;
  - the cost projection:
    - 353.5 GPU-h at `n = 10`;
    - `n`, `n + 1` and `n + 2`;
    - with `n = None`, it projects at 8, 10 and 12;
    - the two large-domain alternatives (1767.5 and 4242 at `k = 5`);
    - `k` follows the records;
    - the memory note;
  - every reported leaf sits under `reported` with `part_of_outcome: false`.

  Mutations:
  - `≥` changed to `>`;
  - the flag reading one series only;
  - drop the missing-frame raise;
  - drop the hash carry;
  - a fixed (non-hinge-relative) footprint;
  - a single large-domain projection.
- [ ] 7.2 Implement `wake_flux_series`, `wake_arrival`, `field_domain_difference`, the beat-2 and
  beat-8 force differences (through `settling_domain.domain_difference`) and `cost_projection`.
- [ ] 7.3 Tests first for `scripts/make_wake_front_figure.py` (module
  `settling_domain_figure.py`), on a synthetic three-run JSON in `tmp_path`:
  - the arrival table: time and beat, null when not reached;
  - a metrics file one frame off fails, naming run and depth;
  - the sidecars hash the JSON and the figure;
  - rendering reads only the JSON;
  - the JSON writer is LF and NaN-free, and refuses a run with a missing `Header` hash.

  Mutations: compare only `s55`; drop the hash of the JSON; `≥` to `>` (shared with 7.1).
- [ ] 7.4 Implement it. Then build the data with `--plot-root` over every frame of #192's coarse
  `s55_f115_p30`, `s45_f100_p30` and `s35_f085_p30` plotfiles on `Z:` (read-only, this
  workstation's CPU). Commit `examples/settling_check_domain/wake_front_192.json`, the PNG and
  its sidecars.
  - The README (9.1) names the source, and says CI checks only self-consistency: no committed
    record anchors these `Header` hashes.
  - **Contingency:** if `s55`'s footprint arrival at 3.4375 is not t = 2.61 within one frame,
    or the table differs from design Context, stop and report to the user before changing the
    known answer. Any change is recorded in design Context with a "Why" note.
- [ ] 7.5 Pin test (`tests/test_settling_domain_wake.py`): the committed JSON recomputes to the
  committed metrics; `s55` arrives at 3.4375 within one frame of t = 2.61; `s35` has no arrival
  there.
  - Mutation: shift `s55`'s flux by one frame; edit one metrics arrival.

### 8. Report driver, figure, decision block
- [ ] 8.1 Tests first for `scripts/check_domain_settling.py`, on an end-to-end synthetic study in
  `tmp_path` (records, probe record, datasets, manifest):
  - it runs `check_study_precedence(require_complete=True)` and probe re-validation first;
  - a missing record or an invalid probe exits non-zero and writes nothing;
  - the `settling` sub-object is labelled as #192's, with the study hash and constants separate;
  - its inner `decision` is labelled "#192's rule applied to these runs";
  - without `--field-root`, field sections are carried byte-for-byte, and a missing or
    malformed hash fails;
  - the output is LF, with infinities as `null`.

  Mutations: write before the precedence check; skip probe re-validation; drop the 64-hex
  check; exit 0 on an incomplete study.
- [ ] 8.2 Implement it.
- [ ] 8.3 Tests first for `scripts/make_domain_figure.py`: the figure scenario, and the sidecars
  hash the figure and every input.
  - Mutation: skip the cross-check.
- [ ] 8.4 Implement it (module `settling_domain_figure.py`; `settling_figure.py` unchanged).
- [ ] 8.5 Tests first, then the checker for the `domain-decision` block:
  - a synthetic `DECISION.md` that disagrees in each field fails, naming it;
  - one that agrees passes;
  - no `DECISION.md` skips.

  Mutation: compare only the action.

### 9. Docs
- [ ] 9.1 Write `examples/settling_check_domain/README.md`:
  - the files table;
  - the raw-data location (one copy on `Z:`; link `openspec/project.md` for the drive mapping);
  - the procedure: list only its differences from #192's README, and link that README for the
    rest. The differences:
    - C1 first, as the shakedown;
    - the probe;
    - the launch order;
    - records written outside the checkout;
    - `record_domain_run.py`;
    - `check_domain_settling.py`;
  - the schemas: list only the differences from #192's (`domain`, `probes`, C5 and
    `corpus_difference`, `study_file_sha256`, `field_output`, the `domain_report.json` keys);
  - "what CI checks" (force values recomputed, field values carried with hashes);
  - "what this attests";
  - the freeze rule, for parallel sessions;
  - the pinned-commit placeholder.
- [ ] 9.2 Update `docs/field_surrogate/roadmap.md`:
  - line ~157: this study's decks are the first to set `avg_pressure`;
  - lines ~222–224 and ~421–423: the corpus is not being regenerated; point to #192's
    `DECISION.md` and this study.

  Check `docs/force_surrogate/roadmap.md` and `examples/prelim_sweep_fine/README.md`
  (~331/517) for "after regeneration" statements, and point them the same way.
- [ ] 9.3 `docs/CHANGELOG.md`: one entry for PR 1 (pre-registration, decks, tooling).
- [ ] 9.4 `examples/settling_check/DECISION.md`:
  - turn the "Outcome confirmation" sentence about a larger-domain study into a pointer to this
    change;
  - add a one-line pointer at the top of "Mean lift drift and the domain caveat";
  - leave the paragraph that says "total stroke" as it is (`fix-mosquito-anchor-claims` guards it).

### 10. PR 1 review and merge
- [ ] 10.1 Re-read the proposal, design and spec against the code: functions, flags, keys and
  constants. Record any deviation, with a "Why N instead of M?" note.
- [ ] 10.2 `/review-pr`; reconcile findings; re-review each fix commit by reproduction.
- [ ] 10.3 `/pre-merge-check`. Merge `origin/main` in first; if `tests/test_grid_anchor_tree.py`
  exists, it passes. Push and open the PR after the user approves, with the freeze rule (corpus
  decks included) in the description. The user merges.
- [ ] 10.4 After the merge, a docs-only commit records the squash SHA as the pinned commit in the
  README. It touches no gated file and no deck.

## Runs (gh-04; one per GPU; each launch is a HUMAN GATE)

- [ ] 11.1 Prepare gh-04:
  - a clean checkout of the pinned SHA, with `origin` fetched (`git rev-parse HEAD`, clean
    `git status`);
  - pull the coarse image by digest;
  - confirm the GPU is idle and ≥ 35 GB is free.
- [ ] 11.2 **HUMAN GATE**, then C1: `launch`, run, `record`. C1 is the shakedown.
  - If C1's record does not validate, fix the tooling in a new PR, re-pin, and **re-run C1**.
  - No long run launches until C1 validates.
- [ ] 11.3 **HUMAN GATE**, then the probe. Report its seconds per step, its memory use, the
  projected long-run wall times and the corpus cost projection.
- [ ] 11.4 **HUMAN GATE** for each: `current_s55`, then `current_s45`, then `current_s35`.
- [ ] 11.5 **HUMAN GATE** for each: `large_s55`, then `large_s45`, then `large_s35`.
- [ ] 11.6 **HUMAN GATE**: `zonly_s55`.
- [ ] 11.7 After each run:
  - copy the run directory, including `record.json`, with `scp` straight to
    `Z:\users\eberrigan\mosquito-cfd\examples\settling_check_domain_2026-12\<domain>\<config>\`;
  - verify by file count and force-CSV SHA-256;
  - only then delete the gh-04 copy.

  A failed control stops the work.

## PR 2 — results (fresh branch from `origin/main`; does not archive)

- [ ] 12.1 Copy each `record.json` to `records/<name>.json`, and the probe's to `probes/`.
- [ ] 12.2 Extract each domain's dataset with `scripts/extract_forces.py`, in a checkout other than
  the launching one.
  - Test: each domain's `run_metadata.json` gives the same `origin − hinge` offset, (0, 1.5, 0).
- [ ] 12.3 Run `check_domain_settling.py --field-root <Z: path>` and `make_domain_figure.py`.
- [ ] 12.4 Tests:
  - the committed report recomputes from the committed datasets;
  - the `domain-decision` block matches the report (8.5's checker);
  - the records match the manifest.
- [ ] 12.5 Write `DECISION.md` from the report: the action, the verdicts, `confinement_biased`, the
  wake flags, the margins, and the fine-grid confirmation requirement. **HUMAN GATE**: the user
  confirms the outcome.
- [ ] 12.6 Update `docs/future-work.md`. Where the result changes a statement (lines ~87–88 and
  ~98), replace it with the answer and a link. Add the PR 2 entry to `docs/CHANGELOG.md`.
- [ ] 12.7 `/review-pr`, re-review the fixes, `/pre-merge-check`, and push on approval.

## Archive

- [ ] 13.1 After PR 2 merges, open a separate chore PR to archive the change. Then
  `/cleanup-merged`, comparing trees before `git branch -D`.
