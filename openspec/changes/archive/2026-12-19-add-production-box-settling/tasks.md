# Tasks: add-production-box-settling

Each test task names the spec scenarios it implements; the values are in those scenarios and are
not repeated here. "Mutate" lists the mutants that must make a named test fail.

**Working rules:**
- **Tests first.** Each implementation task names its tests first. A test is written, run and
  seen to fail for the stated reason before the code that makes it pass. A red commit is never
  pushed alone.
- **Mutation testing.** Every guard is mutation-tested (`PYTHONDONTWRITEBYTECODE=1`, files
  restored from saved bytes, never alongside another run). Each PR body logs the mutations named
  in its tasks.
- **Review per PR.** Each PR gets `/review-pr` and its fixes before it is pushed for merge; every
  fix commit is re-reviewed by reproduction.
- **Pins.** In PR 1c, before the freeze (its merge), `pins --write` runs after every fix commit,
  and `pins.json` is the last file written before a push. After the freeze, `pins.json` does not
  change; a change to a pinned file needs a `deviations.json` entry.
- **Pushing and rebasing.** Each PR is pushed, with the user's OK, when its sections are done.
  After the user squash-merges it, the next branch is rebased with `git rebase --onto main
  <old head>`, and the whole suite is run. Before each rebase, check
  `git diff origin/main -- tests/test_boundary_docs.py` for parallel edits (#264, change 2).
- **Commit messages** say "advances #204, #192", never a closing keyword.

**Verification for every PR** (CI's own commands, plus local checks):
- `uv sync --frozen --group viz --group fly` (CI's sync since #264);
- `uv run pytest -v -m "not gpu" -rs`. The protected-files test (from PR 1a) and the pins test
  (from PR 1c) must not be listed as skipped;
- `uv run ruff check` and `uv run ruff format --check` on CI's path list (unchanged: the example
  folder holds no Python; say so in the PR body);
- `openspec validate add-production-box-settling --strict`;
- `git ls-files --eol examples/production_settling tests/fixtures/production_settling` shows
  `i/lf` or `-text` only, and no committed file under either folder contains `\r` (`-text`
  alone does not prove LF);
- one local run of the new tests and of `tests/test_boundary_docs.py` on Windows.

## 0. Proposal (PR 0)

- [x] 0.1 Proposal, design, spec deltas, tasks, `review-reconciliation.md`; validate.
- [x] 0.2 `/review-openspec` until APPROVED or NEEDS REVISION; reconcile every BLOCKING and
      IMPORTANT finding.
- [x] 0.3 **Tests first** (`tests/test_boundary_docs.py`), for the delta's new scenario bullet
      ("Every deck is listed, a study deck, or uses the decided box": `reference/` not checked,
      `reference_x/` checked, a foreign box under `decks/` refused).
      - Write the deck-rule tests through `deck_rule_failures(..., study=...)`, so they do not
        depend on `STUDY_PATHS`. Give `flapping_wing_decks` an injected reader (`read=`, as the
        deck-rule checker has), so the table-test case runs on synthetic paths.
      - Then, in one commit: the change folder, `examples/production_settling/reference/` in
        `STUDY_PATHS`, and `flapping_wing_decks` reading `STUDY_PATHS` instead of its own
        hard-coded path (docstring updated). The pointing test needs all three together.
      - Mutate: the prefix without its trailing `/`; the path dropped from the list.
- [x] 0.4 Check with `git ls-files --eol` that the committed delta files are LF.
- [x] 0.5 User approval; push PR 0 with the user's OK; the user merges. Tell the authors of
      change 2 and #264 to base any edit of the deck-rule requirement or `STUDY_PATHS` on it.

## 1. Pre-registration, constants, run table (PR 1a)

- [x] 1.1 `.gitattributes`, in its own first commit, placed after the binary rules (as the pilot's
      rule is): `examples/production_settling/** eol=lf`,
      `tests/fixtures/production_settling/** -text`, `docker/build-args.env text eol=lf`. Then
      check `docker/build-args.env` out again (delete it, `git checkout -- docker/build-args.env`),
      confirm `git ls-files --eol` shows `i/lf w/lf`, and that its sha256 equals the Linux value.
      The index is unchanged (`i/lf` already).
- [x] 1.2 `examples/production_settling/PREREGISTRATION.md`: the `study-constants` block, the study
      image, the run table, the feasibility estimate (design D3) and the meaning of each outcome
      for the regeneration change. The rules are cited by spec requirement name, not copied (the
      pins freeze the file). `README.md` with a file table like the pilot's (file, who writes it,
      when): decks, manifest, `pins.json`, `deviations.json`, `protected_deviations.json`,
      `launch.json`, `records/`, data products; the pilot CSV location.
- [x] 1.3 **Tests first** (`tests/test_production_settling.py`), scenario "Constants agree": the
      eleven constants (`R3_RETRY_HOURS` added after the PR 1a review) and the run table agree across the module, `PREREGISTRATION.md` and the
      effective spec. One helper finds the spec in `openspec/changes/.../specs/` while the change
      is active and in `openspec/specs/production-box-settling/spec.md` after the archive, tested
      on temporary trees for both. Then the constants.
- [x] 1.4 **Tests first**, scenarios "The run table and boxes" and "Malformed run tables are
      refused" (including the settle-beats cases). Mutate: refuse settle beats below 16 by role
      only (`production`, `noise`, `probe`), which `R2_s55` kills. Then the table, its validation
      and the production `Box`.
- [x] 1.5 **Tests first**, scenario "No configuration literals", on `production_settling.py`
      (task 6.1 extends it to the report module). Mutate: a module-level alias (the positive
      control).

## 2. Decks, workflow file, protected files (PR 1a)

- [x] 2.1 **Tests first** (`tests/test_production_settling_decks.py`), scenarios "Only declared keys
      differ", "f\* comes from the base deck" and "An undeclared key is refused" (each of its three
      keys), plus: the gate passes every deck, and the manifest holds its margins and the deck and
      base sha256.
- [x] 2.2 **Tests first**, scenarios "Regeneration is byte-identical and LF", "Decks are in their
      directory" and "decks never recomputes protected hashes", and the "Protected files" bullet
      on `protected --init` refusing a CRLF file. Mutate: `decks` recomputing the hashes; the
      `\r` refusal removed; the renderer writing one `production` deck into `reference/`;
      the check reading only the top level of `reference/` (a deck in `reference/sub/`).
- [x] 2.3 **Tests first**, scenario "Decks match the pilot's runs except in declared output keys".
- [x] 2.4 Implement the renderer, the f\* reader, the manifest, `decks` and `protected --init`.
      Generate the 11 decks and `study_manifest.json`, then run `protected --init` once (after
      1.1's re-checkout). In the same commit, in `docs/coordinate-convention.md`'s
      `## Boundary model` section, with the wording agreed with change 2
      (`add-mosquito-reference-point`), which adds its own decided-box row to the same table:
      - add this row, its family cell marked "(decided box)":

        ```text
        | Production settling study (decided box) | `examples/production_settling/decks/` | 0 -4 0 to 8 8 8 | `0 0 0` | `2 2 2` / `2 2 2` | 0.5, 4.0 |
        ```

        and one sentence saying the reference decks under `examples/production_settling/reference/`
        are boundary-study decks with no row (list 2);
      - if this change merges before change 2, also make the five agreed rewordings; if change 2
        merged first they are already there, and only the row is added:
        1. line ~303: "Every family shares the 8 × 4 × 8 domain and the y period." →
           "Every family that predates the decision (every row not marked "decided box") shares
           the 8 × 4 × 8 domain and the y period."
        2. line ~312: "**Span (y).** Every deck above is periodic in y with period 4." →
           "**Span (y).** Every deck that predates the decision is periodic in y with period 4."
        3. line ~315: "A run models a spanwise row of identical wings flapping in sync, not a
           single wing. The period was not chosen to model an isolated wing." → "A run of a deck
           that predates the decision models a spanwise row of identical wings flapping in sync,
           not a single wing. That period was not chosen to model an isolated wing."
        4. line ~321: "**Lift direction (z).** Every deck in the table except the validation demo
           and its convergence decks uses z slip walls, `2 0 4`." → "**Lift direction (z).** Of
           the decks that predate the decision, all except the validation demo and its
           convergence decks use z slip walls, `2 0 4`."
        5. line ~344: "… and gets its own row in the table above. The decks already in the table
           are unchanged and keep the boundaries described here." → "… and gets its own row in
           the table above, marked "decided box". The decks that predate the decision are
           unchanged and keep the boundaries described here."

      The section keeps one table (`boundary_table` reads every table line as one). The reworded
      sentences do not restate the box label or its cell counts, and the generated deck comments
      avoid retired terms. Run all of `tests/test_boundary_docs.py`, including change 2's
      "(decided box)" row test once it is on main. On the second of the two merges, expect
      textual conflicts in the table's last row, `docs/CHANGELOG.md`, `.gitattributes`,
      `openspec/project.md`'s examples tree and adjacent rows of `docs/future-work.md` (~line
      120); keep both sides and re-run the test file.
- [x] 2.5 **Tests first**, scenario "The workflow's values", with the literal expected values
      written in the test (`activeDeadlineSeconds: 216000`, the `maxDuration` string, one GPU and no node
      selector: design D2, "Why no node selector"). After the PR 1a review the retry window is
      `R3_RETRY_HOURS` = 18 h (design D2, "Why an 18 h retry window"; 60 h since PR 2, "Why 60 h
      instead of 18 h"), and the test also checks
      where each key sits and that the container's arguments take the checked parameters. The test reads the YAML with a small line parser of its own (PyYAML is not a
      dependency), and checks that `cluster/argo/README.md` names the file. Then
      `examples/production_settling/cluster/R3_s55.yaml`, in its own commit.
- [x] 2.6 In a separate `docs:` commit:
      - `cluster/argo/README.md`: the `maxDuration` value at about lines 103–104 (the template
        says 20 h; the retry budget stays as it is), and a pointer to the R3 file;
      - `openspec/runai-dev-workflow.md`, preemptibility section: the pilot's R3
        (`boundary-pilot-np-qlkgv`) and this study's R3 use `priorityClassName: high`, verified
        with `argo get`; its numeric value and preemptibility are not visible to the `argo-user`
        service account. It is not added to the class table.
- [x] 2.7 **Tests first**, scenario "The active-change predicate". Also a test that fails when
      neither the change folder nor its archive exists, so a wrong root cannot skip silently.
      Mutate: the predicate's path string. Then the predicate.
- [x] 2.8 **Tests first**, scenario "Protected files". LF-pinning is read with `git check-attr`.
      The test's failure message for a `\r` names the re-checkout step of 1.1. Mutate: skip
      always; the `\r` check removed; a deviation matched by path only; one path dropped from the
      set. Then `protected_files` and an empty `protected_deviations.json`.
- [x] 2.9 Before pushing PR 1a: confirm the four pilot CSVs on the share still match their
      records' `force_csv_sha256`, and write the result in the PR body. The PR body also says that
      other Windows worktrees must check `docker/build-args.env` out again.

## 3. Beats, distances, K, ε\*, verdict (PR 1b-i)

- [x] 3.1 **Tests first** (`tests/test_production_settling_rule.py`), scenarios "Inadmissible runs",
      "The clamped final row" and "Settle beats below the study length", plus a spy on
      `evaluate_run`'s arguments. The record loader and the timing check (built in PR 1c and
      PR 1b-ii) are arguments of the run builder; the tests pass stand-ins that raise. Then the
      functions.
- [x] 3.2 **Tests first**, scenario "Distances over sixteen beats and their arguments". Mutate:
      each argument swap, and d2's peak taken from R2.
- [x] 3.3 **Tests first**, scenario "K and ε\* known answers", asserting each reason. Mutate:
      `unmeasurable` after `not_monotone`; a constant borrowed K; `max(K or 0, 3)`; the fallback
      kind taken from the first source; `max` without the NaN guard, in both orders. Then K and ε\*.
- [x] 3.4 **Tests first**, scenario "Box verdict". Mutate: the beat range `range(1, N*)` and
      `range(1, STUDY_BEATS + 1)`; `not_monotone` cells allowed to depart; fallback cells allowed
      to hold; `unmeasurable` cells barred from departing; K capped at `K_MAX`. Then the verdict.
- [x] 3.5 **Tests first**, scenario "A synthetic run table". Mutate: a run-name lookup.

## 4. Outcome and controls (PR 1b-ii)

- [x] 4.1 **Tests first**, scenario "Every outcome and the precedence", with the per-run state of
      the requirement defined here as a typed structure and the evaluator injected; one case runs
      the default `evaluate_run` end to end. Mutate: compare with the kinematics' own production
      `N*_run`; take `reference` as the far-field run; `>=` for `>` in row 5; swap rows 4 and 5,
      and rows 2 and 3. Then `outcome`.
- [x] 4.2 **Tests first**, scenario "C5 passes and fails". Mutate: skip the reference's
      de-duplication; swap the two stop times; set exact equality from the pass status. Then C5,
      as a function that returns the status, `n_compared`, the largest difference in print units
      and (probe) exact equality; `record` calls it and stores the result in PR 1c (task 5.2).
- [x] 4.3 **Tests first**, scenario "Flags and failed runs", on the dt check and the flag
      functions directly, with the scenario's inputs; "without changing the outcome" through
      `outcome`. That the built report shows the flags is tested in PR 1d (task 6.1). Mutate:
      drop the last step before the finiteness check. Then the whole-series dt check and the
      flags.

## 5. Launch, records, pins (PR 1c)

- [x] 5.1 **Tests first** (`tests/test_production_settling_records.py`), scenario "Launch
      refusals". A test that makes a temporary repository passes its own git identity and never
      calls git on the real repository. Then `launch`.
- [x] 5.2 **Tests first**, scenario "Record refusals", one fixture per refusal, with the ancestry
      check injected by a stub that is not symmetric (so swapped arguments fail). Field
      completeness, including the C5 status, the orchestration block of the `a40` record and
      `field_change` for a `production` record (built with `field_change_for_run`'s injected
      reader). A record fixture fed through the record loader into 1b-ii's `outcome`, so the two
      schemas cannot drift. Then `record` and the loader.
- [x] 5.3 **Tests first**, scenario "Pin closure and frozen files" (closure part). Then the pin
      tuples and the check.
- [x] 5.4 **Tests first**, scenario "Pin closure and frozen files" (pins part), including the
      `python_minor` message, and from "Record refusals" the deviation chain (anchor, links,
      end), the file layout, mixed pins along a chain, and the both-files rule. Mutate: no anchor
      check; layout not checked.
      The test skips with a reason when the predicate is false. Then `pins [--write]`, `pins.json`
      and an empty `deviations.json`, as the last commit of PR 1c after a final `pins --write`.

## 6. Report, figures, decision (PR 1d)

PR 1d changes no gated file; its PR body shows that `git diff <PR 1c merge> -- pins.json
PREREGISTRATION.md src/mosquito_cfd/benchmarks/production_settling.py` is empty.

- [x] 6.1 **Tests first** (`tests/test_production_settling_report.py`), scenarios "Report
      regenerates and matches hand-computed values", "Reported items" and "Raw data disagrees",
      with a committed fixture generator (LF text; parquet compared as parsed data). Also:
      - figure sidecars;
      - the literal scan (1.5) over `production_settling_report.py`;
      - known answers for `D(R, R3)` and `D(P, R3)` (R3's peak) and for mean CF_z;
      - from "Flags and failed runs", that the built report shows the flags (the functions
        are tested in task 4.3).

      Mutate: the correlation including beat 2; no per-beat normalisation; no
      `PHASE_START` filter.
- [x] 6.2 **Tests first**, scenario "The decision matches the report". Then `report`, `figure` and
      `decision`.
- [x] 6.3 `openspec/project.md`: tree entries for `examples/boundary_pilot/` and
      `examples/production_settling/` near line 41 (fixing the tree glyphs), and the `benchmarks/`
      lines 27 and 57. `docs/CHANGELOG.md` entry covering PRs 1a–1d.
- [x] 6.4 After PR 1d merges: draft the closing comment for #253 and a comment for #204; post and
      close #253 only with the user's OK.

## 7. Runs (each launch needs the user's explicit go-ahead)

- [x] 7.1 gh-04: a fresh launch checkout at PR 1d's merge commit; pull the image by digest; check
      its IAMReX label; `launch`.
      Done 2026-12-15: clean checkout at `5fff94f`; the image's IAMReX label equals
      `docker/build-args.env`; `launch.json` written outside the repository.
- [x] 7.2 Probe `probe_P_s55`, then report to the user before any long run. The probe checks:
      - C5 over 400 steps, and exact equality of every printed Fx..Mz;
      - the plotfile variables include `avg_pressure` and the velocity components;
      - the measured s/step, plotfile size and final checkpoint size, and the disk estimate
        updated from them.

      Done 2026-12-15. C5 passed (400 steps compared, largest difference 9.7e-7 of the
      tolerance), but exact equality is false: Fy and My at step 1 differ in the last digits
      (1.136e-12 against 1.193e-12, and -1.137e-12 against -1.251e-12, in columns whose largest
      value is about 100). Every other printed value is bit-identical. The user accepted this as
      round-off near zero. Measured: 0.143 s/step, plotfile 28.4 MB (72.3 B/cell), final
      checkpoint 2.66 times a plotfile; disk re-estimated at 147–155 GB (design D2, Disk).
- [x] 7.3 gh-04 runs, one at a time (go-ahead): each run directory first gets a copy of its deck
      (`inputs.3d.<run>`) and `wing.vertex` from the launch checkout, and the solver runs that
      deck copy, so the record hashes the deck it ran (S30, S41); record each; copy each run directory to `Z:` and
      verify file count and CSV sha256; delete the gh-04 copy only with the user's OK.
      Done 2026-12-15 to 2026-12-18: the probe and ten runs, each recorded and copied to
      `Z:/.../production_settling/raw/<run>/` with file count, bytes and CSV sha256 checked. After
      the first run the user allowed the remaining gh-04 runs without a go-ahead for each. The
      gh-04 copies are kept (only `P_s55`'s was deleted, with the user's OK) until PR 2 merges.
      `C3_s55` took 0.248 s/step against `P_s55`'s 0.145: its only difference is
      `amr.max_grid_size = 16` (more, smaller grids), the point of the noise run.
- [x] 7.4 `R3_s55` through /submit-cluster-sweep's checks and gates (go-ahead), with the committed
      workflow file:
      - stage the deck **and** `wing.vertex` on the cluster volume: the run step copies
        `wing.vertex` from the volume, not from the image;
      - `argo lint` on the file, and a server dry run (`argo submit --server-dry-run`; argo
        v3.6.5 refuses `--dry-run` and `--server-dry-run` together) before the real submit;
      - re-check the GPU quota headroom for the class `high` uses (the pilot's 2026-12-07 check
        found about 8 GPUs of non-preemptible headroom; Run:ai lists every `high` workload as
        not preemptible);
      - check free space on the cluster volume for R3's outputs (about 55 GB: design D2, Disk);
      - confirm the pod is Running, not Pending, since `activeDeadlineSeconds` counts Pending
        time;
      - at about hour 10, project the finish from the run log and report to the user.
      - submit with `-p timestamp=<ISO-8601>`: the file's default `unset` is a placeholder;
      - after a retry, AMReX has renamed the earlier attempt's plotfiles to `plt*.old.*` in
        `runs/R3_s55/` (up to about 50 GB per attempt): list them, and delete them with the
        user's OK before the record and the copy to `Z:`.

      Record; copy to `Z:` and verify as in 7.3.

      Done 2026-12-15 to 2026-12-18, in three attempts:
      - attempt 0 (`production-settling-r3-s55-5l5bg`) failed in 42 s: `wing.vertex` was not on
        the volume. It was staged and Argo's retry started;
      - that retry was ended at exactly 18 h by the retry `maxDuration` while it was running
        (the running pod exited 143, "Max duration limit exceeded"). Argo applies `maxDuration`
        to the running attempt, not only before a retry (design D2, "Why 60 h instead of
        18 h"). Its partial directory is kept as `runs/R3_s55.failed-1` and is not part of the
        study;
      - with the user's OK, the committed file with only `maxDuration` changed to 60 h was
        submitted as `production-settling-r3-s55-ghxcm`. It succeeded on its first attempt
        (gpu-node1, an A40, 4.99 s/step, no `plt*.old.*`).

      The record was written on gh-04 from the clean launch checkout, from a staged directory
      holding the run's CSV, `run.log`, `run_metadata.json`, `wing.vertex` and every plotfile's
      `Header`, copied from `Z:` (the record reads nothing else). The record hashed the launch
      checkout's 18 h workflow file; `deviations.json` links it to the 60 h file that ran. The
      CSV was also copied to `raw/R3_s55/` (sha256 checked), so `report --raw-dir` reads every
      run from one directory.

## 8. Results (PR 2)

- [x] 8.1 **Tests first:**
      - the committed report regenerates from the committed table and records in
        `examples/production_settling/records/`;
      - `decision --check` passes on the committed `DECISION.md`;
      - each committed record's pins equal the code or are covered by an exact `deviations.json`
        chain;
      - the history refusal runs with the ancestry check injected by a stub built from the
        records' `start_commit`s (CI clones shallow).
- [x] 8.2 Commit records, `production_coefficients.parquet` (its size stated, the user's OK before
      the push), `production_report.json`, figures and sidecars.
- [x] 8.3 `DECISION.md` with the generated block and the required headings. Update:
      - `docs/coordinate-convention.md`;
      - `docs/future-work.md` at the corpus-length and domain passages (about lines 102–110, 120,
        265–273, 294–298, 338) and the regenerated-corpus pointer at line 128;
      - `docs/CHANGELOG.md` with the results.

      Done 2026-12-18 (`tests/test_production_settling_results.py`). The parquet is 20.06 MB.
      PR 2 also carries the R3 retry-window deviation and the workflow-file chain (design D2,
      "Why 60 h instead of 18 h" and "Why the workflow file has a deviation chain";
      review-reconciliation S49–S51), and a test fix: the study folder's `\r` scan skips the
      files `.gitattributes` marks binary (the parquet and the figure).
- [x] 8.4 Draft comments for #192, #204, #197 and #222 and show them to the user; post them,
      with the user's OK, after PR 2 merges. Done 2026-12-18: PR 2 merged as #290 (`04d822c`),
      and the four comments were posted after the merge.
- [x] 8.5 `/review-pr`, re-review of fix commits, `/pre-merge-check`; the user merges. Done:
      review fixes S52–S56, the re-review found no blocking issue, CI green, merged 2026-12-18.

## 9. Archive

- [x] 9.1 `/openspec:archive` in a new worktree. Before it, diff the live requirement "New
      flapping-wing decks use the decided box" against this change's delta; if another change has
      modified it since PR 0, rebase the delta on the live text first. On the archive branch, run
      the constants test (it reads the archived spec) and the "every capability scanned" test; the
      pins and protected-files tests then skip (task 2.7's predicate). Archive PR.
      Done 2026-12-19 (UTC): the live requirement was unchanged since PR 0 and the delta only
      adds to it, so no rebase was needed.
