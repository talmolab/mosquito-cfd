# Design: add-settling-domain-check

Conventions, as in #192 (`openspec/changes/archive/2026-11-30-add-settled-beat-corpus/design.md`):
- **Beat `b`** is 1-based and is the rows with `wingbeat == b − 1`.
- **Peak** is per target, per run.
- Percentages are RMS, in percent of peak.
- `τ` is phase within a beat.
- A run **settles** when `settling.evaluate_run` gives it an `N*_run`. One with no `N*_run`
  does not settle.
- **Domains:**
  - `current` is 8×4×8 with 64×32×64 cells;
  - `large` is 16×8×24 with 128×64×192 cells;
  - `zonly` is 8×4×24 with 64×32×192 cells.

  dx = 0.125 on every axis.

`examples/settling_check_domain/PREREGISTRATION.md` (task 2.2) becomes the single narrative home of
the runs, rule, controls and constants. This design is the approved source it is written from,
and keeps the rationale.

## Context

Facts measured or read from the code and data; the sources are in parentheses.

- **#192's coarse results** (`examples/settling_check/settling_report.json`): `N*_run` is 7 for
  `s45_f100_p30` (8 on the fine grid) and none for `s35_f085_p30` and `s55_f115_p30`. The
  decision was `stop`, confirmed on 2026-11-30.
- **Coarse rate on gh-04:** 0.092 s/step (`records/coarse_s35_f085_p30.json`: 1,731 s for 18,824
  steps).
- **The corpus decks' domain** (`examples/prelim_sweep/inputs/inputs.3d.s55_f115_p30`):
  - `geometry.prob_hi = 8 4 8`, `amr.n_cell = 64 32 64`, `amr.max_grid_size = 32`;
  - `ns.lo_bc = ns.hi_bc = 2 0 4`: x outflow, y periodic, z slip wall;
  - the particle centre is at (4, 2, 4) and the hinge at (4, 0.5, 4).
- **The wing is placed relative to the particle centre.**
  - `wing.vertex` spans x ±0.474, y ±1.475 and z 0.
  - `geometry_guard.assert_hinge_at_span_root` passes for every domain here. The arm is 1.5
    against a half-span of 1.475, within its 0.1 tolerance.
  - `hinge_x = x` and `hinge_z = z` hold exactly.
- **Frames** (coordinate-convention spec; `src/mosquito_cfd/benchmarks/wing_kinematics.py:47-64`,
  `R = Rz(φ)Ry(α)`):
  - the stroke turns about lab z, so the tip sweeps in x;
  - #192's mean CF_z (force on the wing) is positive (0.28–0.34), so lift is +z and the downwash
    goes −z, toward the lower wall.
- **The moment reference moves with the hinge.** `dataset.py:400-434` shifts moments to each
  deck's own hinge. The particle origin minus the hinge is (0, 1.5, 0) in every domain, so the
  CF_m* are comparable across domains.
- **Swept extent** (exact markers rotated over one beat):
  - x reach: `s55` 1.528–6.472, `s45` 1.840–6.160, `s35` 2.209–5.791;
  - z within ±0.237 of the hinge.
  - With `particle_inputs.radius` 1.5 added, the current `s55` x margin is 0.028.
- **Measured wake front.**
  - Measured from #192's coarse plotfiles on `Z:`, every frame (161 per run), on 2026-12-03. A
    first pass on 2026-11-30 used every second frame and a slightly different reference for
    `s45` and `s35`; it gave arrival times up to 0.4 time units off, and is superseded. Task 7.3
    reproduces this table with the study's own `wake_flux_series` and commits the three runs' series,
    with a figure (`wake_front_192.png`), in `examples/settling_check_domain/`.
  - The quantity is the downward volume flux `Σ min(w, 0)·dA` through horizontal planes over
    x ∈ [1, 7] and the full y period. "Arrival" at a depth is the first frame at which that flux
    reaches 50% of the last-beat mean flux 0.94 units below the hinge (the D3/D6 definition).
  - The lower wall is 4.0 units below the hinge; the deepest layer measured is 3.44.
  - Arrival times, as time (beat):

    | depth below hinge | `s55_f115` | `s45_f100` | `s35_f085` |
    |---|---|---|---|
    | 0.94 | 0.57 (0.7) | 0.90 (0.9) | 1.18 (1.0) |
    | 1.94 | 1.22 (1.4) | 1.75 (1.8) | 2.88 (2.5) |
    | 2.94 | 1.96 (2.3) | 2.90 (2.9) | 5.59 (4.8) |
    | 3.44 (0.56 above the wall) | 2.61 (3.0) | 4.30 (4.3) | not reached by beat 8 |

  - **What it shows.**
    - `s55`'s front moves at about 1.35–1.55 units per time unit.
    - Fitting depth ∝ t^p to the layers above 3.44 gives p ≈ 0.84–1.05. The 3.44 layer is
      excluded because the wall slows it.
    - Extrapolated from the 2.94 arrival, `s55`'s front reaches 10 units down at t ≈ 6.3–8.4
      (beat 7.2–9.7), inside the beats the rule judges. It reaches 18 units at t ≈ 11.0–17.0
      (beat ≈ 12.7–19.6), and 13.94 units at beat ≈ 10–14.
    - At the end of beat 2, the last beat in the corpora, `s55`'s front is about 2.7 units below
      the hinge, 1.3 above the wall. The 2-beat corpora are ahead of the wall, but only just
      for `s55`.
    - So z = 24 keeps the wall out of reach through beat 12, but with a thin margin at the fast
      end. That is why the study flags a large run whose front reaches 13.94 (D3, D6).
  - **What it does not show.** A link from the front's arrival to the force drift is not
    established.
    - Coarse `s55`'s contraction stalls at the beat-6 step (t ≈ 4.35–5.22), 1.7–2.6 time units
      after its front reached the 3.44 layer. That is a timing coincidence in one run.
    - Counter-evidence: `s45`'s front reached that layer at beat 4.2 and it still settled
      (N* = 7). Fine `s55`, in the same walls, mostly contracts.
  - **`s35`.** Its front is still descending at beats 4–8, so its slow settling may be a wake
    column still developing.
- **`avg_pressure`** is a registered derive in the pinned IAMReX `f93dc794`
  (`Source/NS_setup.cpp:494–496`). #192's long decks already set the same `plot_per` and
  `check_per`, so C5 isolates the derive.
- **12-beat lengths** (`derive_run_duration(f*, 12)`):
  - `f085`: 28,235 steps; its last step is not clamped, and beat 12 is complete;
  - `f100`: 24,000 steps;
  - `f115`: 20,870 steps; its final step is clamped, and `settling` drops it.
- **#192's coarse dataset** holds the raw `Fx..Mz` of its 8-beat runs. C5 covers:
  - `s35`: 18,823 rows, after its one clamped final row is dropped;
  - `s45`: 16,000 rows, with none clamped;
  - `s55`: 13,913 rows, with none clamped.
- **What in `settling.py` is coupled to #192's directory:**
  - `GATED_FILES` and `RECORDS_PREFIX` are hard-coded;
  - `git_provenance` hashes only #192's files;
  - `manifest_entry` reads only `runs` and `controls`, and raises on zero matches;
  - `build_run_record` always runs a corpus comparison. It is labelled `C3` for any entry that is
    not C1, with `declared_steps=None`, so it covers the corpus's own row count;
  - `check_precedence` enforces set equality only once `DECISION.md` or `settling_report.json`
    exists;
  - `_control_status` iterates only the manifest's entries;
  - `build_settling_report` labels #192's `PREREGISTRATION.md` hash and constants as its own, and
    its `decision` runs `decide_beat_count` over every manifest run;
  - `compare_force_csv` names a failing row by its time, not its step.

## D1. One change, two PRs, a new directory

- **PR 1** (branch `add-settling-domain-check`): pre-registration, decks, tooling, tests and docs.
  It merges before any run.
- **Runs** on gh-04 from a clean checkout of one pinned commit on `origin/main` (D7). Every
  launch needs the user's go-ahead.
- **PR 2** (a fresh branch): records, datasets, `domain_report.json`, the figure and
  `DECISION.md`. PR 2 does not archive.
- **Archive** in a separate chore PR after PR 2, as #192 did.
- **Freeze rule.** From PR 1's merge until PR 2 merges, no commit to `main` may touch the study's
  gated files, `settling.py`, or #192's `PREREGISTRATION.md` and `generate_decks.py`. Parallel
  work in other sessions must respect it.
  - Changes to the ungated extraction and reading code (`dataset.py`, `extract_forces.py`,
    `metadata_capture.py`, `field_surrogate/snapshot.py`) should merge before PR 1 or after
    PR 2.
  - The corpus decks under `examples/prelim_sweep/inputs/`, which the study's decks are derived
    from and C1/C3 compare against, are frozen too. A change to them (a planned ν* deck
    parameter, or #142's kinematics) merges after PR 2 or re-scopes the study.
  - The rule is stated in the README and in PR 1's description.
  - `check_study_precedence` and `settling.check_precedence` detect a violation.
    `validate_run_record` refuses a deck that is not the committed one, and the generator's
    `--check` test catches an edited manifest.
- **Coexisting with `fix-mosquito-anchor-claims`** (active, approved 2026-12-03; its PR 2, the
  `AEDES_*` rename, is not merged yet). It touches no gated file, no pinned file and no deck, and
  this change imports no `AEDES_*` name. The overlap is in text only:
  - Both edit `openspec/project.md`, both roadmaps, `examples/prelim_sweep_fine/README.md`,
    `docs/future-work.md` and `docs/CHANGELOG.md`, in different regions except the changelog's
    top entry. Whichever merges second merges main in and resolves it.
  - Its guard (`tests/test_grid_anchor_tree.py`) scans the whole tree, this change's new files
    included. Once it is on `main`, it must pass on this branch before each push.
  - Task 9.4's edit to `examples/settling_check/DECISION.md` keeps the paragraph that says "total
    stroke", which that guard anchors on.

## D2. Records and attestation without editing `settling.py`

**Gated files of this study.** They are kept small on purpose, so that fixes to the report code
in PR 2 do not need deviations:
- `examples/settling_check_domain/PREREGISTRATION.md`;
- `examples/settling_check_domain/generate_decks.py`;
- `src/mosquito_cfd/force_surrogate/settling_domain.py`. It holds the constants, the outcome
  rule and its beat-12 domain difference, C5, record building and validation, and study
  precedence.

The other diagnostics, report assembly and cost projection live in the **ungated**
`settling_domain_report.py`. `settling.py` stays gated through #192's own mechanism: every record
carries `settling.git_provenance`.

**Launch.** `scripts/record_settling_run.py launch --run-dir <dir>` is reused unchanged. It refuses:
- a dirty checkout;
- a HEAD not on `origin/main`;
- a run directory inside the checkout that git does not ignore.

**Record.** `scripts/record_domain_run.py record --name <name> --run-dir <dir> [--probe]`. The
probe's name is `probe_large_s55_f115_p30`. The steps:
1. **Provenance.** `settling.git_provenance` attests #192's files, the dirty state and the
   upstream. `settling_domain.study_provenance` adds each study gated file's SHA-256 at the launch
   commit (`git show`). A file missing at that commit gets `None`, and the record is refused. It
   also records whether the working tree matches.
2. **Base record.** `settling.build_run_record(settling_dir=examples/settling_check_domain)` for
   runs and controls.
   - For the **probe**, a temporary manifest view is written to a temporary directory outside
     the checkout. It lists only the probe under `runs`, with `controls: ["C4"]`.
     `build_run_record` is called with that directory and is otherwise unchanged.
3. **Corpus comparison outside the current domain.**
   - For `large` and `zonly` runs, the comparison labelled `C3` is moved to `corpus_difference`,
     which has no `passed` key.
   - For the **probe** it is **removed**. Its 400 steps cannot cover the corpus's steps, so the
     comparison carries no information.
4. **C5.** For `current` long runs, C5 is added (D4).
5. **Field output.** The `field_output` block records the plotfile and checkpoint counts, whether
   every plotfile `Header` lists `avg_pressure`, and the Header SHA-256s.
   - The expected counts are derived from the deck's `max_step`, `plot_per` and `check_per`, using
     AMReX's crossing rule. For a long run that gives 241 plotfiles and 13 checkpoints, consistent
     with #192's 161 and 9 at 8 beats.
   - `avg_pressure` is required for long runs and the probe. It is not required for C1, whose
     deck is #192's byte for byte; C1's counts are only recorded.
6. **Validation.** `settling.validate_run_record` runs, then `settling_domain.validate_study_record`.
   The study check requires:
   - the study hashes present and matching;
   - no `C3` outside `current` long runs and C1;
   - `corpus_difference` without `passed` on `large` and `zonly`, and none on the probe;
   - `field_output` meeting the per-kind expectation.
7. **Output.** `<run-dir>/record.json` is written, LF and with `allow_nan=False`.
   - Any error exits 1 with a one-line message and no traceback, and nothing is written. That
     covers an unknown name, a missing CSV, log, deck, `launch.json` or `hardware.json`, two
     run-time lines, a docker label that cannot be read, and `--probe` with a run name or the
     reverse.
   - It refuses to overwrite an existing record.

**Why records are written outside the checkout.** #192's dirty-check exemption covers only its
own records folder. A record written into the study directory would make the next launch refuse.
Each record travels with its run directory to `Z:`. PR 2 copies it to `records/<name>.json`, or
to `probes/<name>.json` for the probe.
- `build_settling_report` re-validates every run and control record.
- `check_domain_settling.py` re-validates the probe record through the same manifest view and
  `validate_study_record`.
- The datasets are checked against each record's CSV hash.

**Study precedence.** `settling_domain.check_study_precedence(study_dir, repo_root=…, require_complete=…)`:
- every record in `records/` and `probes/` must carry `study_file_sha256` for each gated file;
- the committed file must hash to that value, or a study `deviations.json` entry must explain
  the difference (`file`, `old_sha256`, `new_sha256`, non-empty `reason` and `pr`);
- the records must equal the manifest's runs and controls, and `probes/` its probes, with none
  missing and none stray:
  - when `require_complete` is true, which `check_domain_settling.py` always passes, so the
    check runs **before** a report is written;
  - and whenever `domain_report.json` or `DECISION.md` exists;
- malformed JSON is a named failure.

It reads no git history.

**What this attests.** The rule, the outcome mapping and the analysis code were fixed before the
domain-study data existed. As in #192, this is an attestation, not a proof. The current-domain
runs extend #192's existing 8-beat data, and `PREREGISTRATION.md` says so.

**C1 is the shakedown.** C1 is the tooling's first real use.
- If C1 exposes a tooling bug, a fix PR re-pins the commit and C1 is **re-run**. It is 400 steps,
  so no deviation is carried.
- No long run launches until C1's record validates.

## D3. The pre-registered outcome rule

**Inputs.**
- From the study report, per run: `n_star`, `max_noise` and `noise_target`. These come from
  `settling.build_settling_report` on the study directory, which calls `settling.evaluate_run`
  with #192's constants unchanged.
- The report's `status`.
- `check_study_precedence`.
- `d12[c][target]`, for each configuration and all six targets: the beat-12 force difference
  between `large_c` and `current_c`, computed by `settling_domain.domain_difference` from the
  datasets:
  - `d = RMS_i(w_large(τ_i) − L_cur(τ_i)) / P_cur`;
  - `L_cur` is the `current` run's beat 12, interpolated periodically and linearly in τ at the
    large run's samples;
  - `P_cur` is the peak of the current run's beat 12;
  - clamped rows are dropped as in `settling`.

A JSON `null` for `max_noise` counts as non-finite. A run missing from the report gives `stop`,
naming it.

**Study constants**, in the `PREREGISTRATION.md` constants block, pinned to `settling_domain.py`
by a test:

| constant | value | meaning |
|---|---|---|
| `N_WINGBEATS` | 12 | beats per long run |
| `FRAMES_PER_BEAT` | 20 | time-triggered plotfiles per beat |
| `C5_BEATS` | 8 | beats compared with #192's runs |
| `DOMAIN_DIFFERENCE_BEAT` | 12 | the beat of the row-4 domain difference |
| `WAKE_DEPTHS` | 0.9375, 1.9375, 2.9375, 3.4375, 5.9375, 9.9375, 13.9375, 17.4375 | wake-front depths below the hinge. Each lands on a cell centre relative to a hinge at a whole number of cells. Only those inside a domain are used |
| `WAKE_REF_DEPTH` | 0.9375 | the depth whose last-beat mean flux is the reference |
| `WAKE_ARRIVAL_FRACTION` | 0.5 | arrival is the first frame where the flux reaches this fraction of the reference |
| `WAKE_FLAG_DEPTH` | 13.9375 | a `large` run whose front reaches this depth before beat 12 is flagged |

The domain-difference tolerance is #192's `SETTLED_TOLERANCE` (0.01), imported from `settling`, not
redefined.

**The rule**, with `C = (s35_f085_p30, s45_f100_p30, s55_f115_p30)`. The first matching row wins.
`PREREGISTRATION.md` holds the same table in a machine-readable block, and a test compares it
with the code's row table.

| # | condition | `action` | `n` |
|---|---|---|---|
| 1 | report `status` ≠ `complete`, or study precedence fails | `stop` | — |
| 2 | a `current` or `large` run has `max_noise > MAX_NOISE` or a non-finite `max_noise` | `stop` | — |
| 3 | for some `c ∈ C`: `settles(current_c)` and not `settles(large_c)` | `keep_two_beat_corpora` (confinement-assisted) | — |
| 4 | `settles(current_c)` for every `c ∈ C`, and `max d12 ≤ SETTLED_TOLERANCE` over every `c` and target | `regenerate_current_domain_needs_cost_approval` | max `N*_current_c` |
| 5 | `settles(large_c)` for every `c ∈ C` | `regenerate_large_domain_needs_cost_approval` | max `N*_large_c` |
| 6 | otherwise | `keep_two_beat_corpora` | — |

**Why these rows.**
- **Row 3, confinement-assisted** (user decision, 2026-11-30). A configuration that settles only in
  the confined domain has a "settled" state that the confinement made.
  - A current-domain corpus would train on that state.
  - A large-domain corpus would need more than 12 beats.
  - So the 2-beat corpora stay, with the caveat now measured.
  - It is "confinement", not "wall": `large` also moves the x outflow and the span period.
  - A marginal threshold crossing near beat 12 in one domain can fire this row by chance;
    `DECISION.md` reports the margins.
- **Row 4's gate** (user decision, 2026-11-30). Both domains settling does not mean they settle to
  the same state.
  - Row 4 also requires the confined beat 12 to match the large one to within #192's 1%
    tolerance, on every configuration and coefficient.
  - If it does not match, and row 3 has not fired, every large run also settles. So row 5
    applies, and regenerates in the larger domain.
  - The configurations that fail the gate are named as `confinement_biased`.
- **Row 4 before row 5:** the current domain is cheaper and keeps the corpora's geometry, once the
  gate shows it does not bias the settled state.
- **The beat count `n` is a coarse-grid N*.** #192 showed coarse and fine differ (`s45`: 7 coarse,
  8 fine). So a regenerate action:
  - means "regenerate, after a fine-grid confirmation of N";
  - is projected at `n`, `n + 1` and `n + 2`;
  - needs the user's cost approval.

  `DECISION.md` repeats this.
- **The `zonly` run** is not in rows 2–6. A control failure or missing record in `zonly` still
  stops the outcome through row 1, because controls are controls.
- **The wake flag.** If a `large` run is flagged (its front reached `WAKE_FLAG_DEPTH` before beat
  12), its settling verdict cannot be read as free of the wall.
  - The rule's action is unchanged.
  - `DECISION.md` states the flag beside the verdict, and for `domain_effect` and
    `needs_more_beats` it says the result holds for a wall 18 units away, not for an open domain.

**Verdicts.** Recorded beside the action, per `c ∈ C`, with `s55` as the headline:

| verdict | `settles(current_c)` | `settles(large_c)` |
|---|---|---|
| `needs_more_beats` | yes | yes |
| `domain_effect` | no | yes |
| `not_shown` | no | no |
| `confinement_assisted` | yes | no |

Beside these, `confinement_biased` lists every configuration whose `max d12` exceeds the
tolerance.

**z-only reading** (reported). `zonly` differs from `current` only in z: both z walls are farther,
the lower one at 18 instead of 4 and the upper at 6 instead of 4. What remains between `zonly`
and `large` is x (outflow distance) and y (span period). Pre-registered text:
- if the `s55` verdict is `domain_effect` and `zonly_s55` settles: "the z walls are implicated
  (the lower one, given the −z downwash)";
- if the `s55` verdict is `domain_effect` and `zonly_s55` does not settle: "the span period or the
  x outflow is implicated";
- if the `s55` verdict is anything else: "no attribution: `s55` shows no domain effect".

**Continuity.** `build_settling_report`'s own `decision` applies `decide_beat_count` to every
manifest run, `zonly` included. It is kept under `settling` and labelled "#192's rule applied to
these runs". It is not the outcome.

**Expected outcome, honestly.**
- `current_s35` may settle by 10–12 beats. But `large_s35`'s wake keeps developing, so it may
  not. That gives `confinement_assisted` and `keep_two_beat_corpora`.
- `current_s55` is unlikely to settle.
- Whether `large_s55` settles is the open question.
- The likeliest outcome is `keep_two_beat_corpora`, with the domain caveat measured instead of
  estimated.

## D4. Controls

Each control records its result in the run record. A missing or failed declared control makes the
report status `controls_incomplete` or `control_failed`; `build_settling_report` decides this.

| id | applies to | check | why |
|---|---|---|---|
| C1 | `current_c1_s55_f115_p30` (400 steps), **first launch** | reproduces the committed corpus (`settling.compare_force_csv`, #192 tolerance) | gh-04 and the image still reproduce the corpus |
| C3 | `current_*` long runs | beats 1–2 reproduce the committed corpus | as in #192 |
| C5 | `current_*` long runs | the run's steps `0 .. n − 1` reproduce #192's 8-beat run of the same configuration. `n` is #192's row count after its clamped rows are dropped: 18,823, 16,000 or 13,913. Same function and tolerance. A failure message names the step, `round(time/dt)`, and the time | extends #192 exactly. It also shows that adding `avg_pressure` leaves the forces unchanged to print precision (the tolerance allows a flip of the last printed digit), not bitwise |
| C4 | every long run and the probe | no interior step below nominal `ns.fixed_dt` | checked, not assumed |
| — | `large_*`, `zonly_*` | the corpus comparison is kept as `corpus_difference` (no `passed`) | a different domain is expected to differ |

- **Run length**, as in #192: `max_step` rows, and 12 complete beats.
- **Field output** is checked per kind by `validate_study_record` (D2 step 5).
- **No restart control:** restarts are not faithful (#205), and no run restarts.

**Order of launches**, one per GPU, each with its own go-ahead:
1. C1;
2. the probe;
3. `current_s55`, then `current_s45`, then `current_s35`;
4. `large_s55`, then `large_s45`, then `large_s35`;
5. `zonly_s55`.

After the probe, the user sees its seconds per step, its memory use and the projected wall times
before any long run. A failed control stops the work.

## D5. Decks

`generate_decks.py` builds every deck from the committed coarse corpus deck in
`examples/prelim_sweep/inputs/`. It uses a local `rewrite_deck`, because #192's generator is a
pinned script. It checks each deck with `settling.deck_key_mismatches` before writing anything.
`build(repo)` returns the files without writing, and is the test seam.

| deck | keys that differ from the corpus deck |
|---|---|
| `current_*` | `max_step`, `stop_time`, `amrex.the_arena_init_size`, `amr.check_int`, `amr.plot_per`, `amr.check_per`, `amr.derive_plot_vars` |
| `large_*` | the `current` set plus `geometry.prob_hi`, `amr.n_cell`, `particle_inputs.x`, `particle_inputs.z`, `particle_inputs.hinge_x`, `particle_inputs.hinge_z` |
| `zonly_*` | the `current` set plus `geometry.prob_hi`, `amr.n_cell`, `particle_inputs.z`, `particle_inputs.hinge_z` |
| C1 | `max_step` (400) and `amrex.the_arena_init_size`; byte-identical to #192's coarse C1 deck |
| probe | the `large_s55` set, with `max_step` 400 |

**Values:**
- `amrex.the_arena_init_size = 12884901888` (bytes, #213);
- `amr.plot_per = 1/(20·f*)`, `amr.check_per = 1/f*`, `amr.check_int = -1`;
- `amr.derive_plot_vars = avg_pressure`;
- `large`: `prob_hi = 16 8 24`, `n_cell = 128 64 192`, centre (8, 2, 18), hinge (8, 0.5, 18). The
  offset is (4, 0, 14) = (32, 0, 112) cells;
- `zonly`: `prob_hi = 8 4 24`, `n_cell = 64 32 192`, centre (4, 2, 18), hinge (4, 0.5, 18). The
  offset is (0, 0, 14) = (0, 0, 112) cells.

**Static checks.** Each is its own function with its own message, tested by calling it directly,
so a mutation of one cannot be masked by another:
1. dx is 0.125 on every axis (`prob_hi / n_cell`, `prob_lo` 0);
2. the centre offset equals the hinge offset;
3. each offset is a whole number of cells;
4. `geometry_guard.assert_hinge_at_span_root` passes;
5. every `n_cell` entry is a multiple of `amr.max_grid_size` (32);
6. on the non-periodic axes **x and z only**, the `wing.vertex` markers rotated by
   `R = Rz(φ)Ry(α)` about the hinge, sampled over one beat including φ = ±φ_amp, plus
   `particle_inputs.radius`, stay within `[prob_lo, prob_hi]`. A known-answer test gives the
   current `s55` x margin as 0.028 ± 0.001, after the radius;
7. the boundary conditions, `ns.cfl`, `ns.init_iter`, `ns.fixed_dt`, the viscosity and the
   kinematics keys equal the corpus deck's;
8. `--check` reports stale and orphan files, including the manifests.

**Manifests.**
- `settling_manifest.json` has #192's schema, with `grid` holding the domain label, so
  `build_settling_report` reads `<domain>/dataset.parquet` unchanged.
- Each entry adds `domain`: `prob_hi`, `n_cell`, `hinge` and `offset_cells`.
- Long runs declare `controls`: `["C3", "C4", "C5"]` in `current`, and `["C4"]` elsewhere.
- The probe is under `probes`.
- `<domain>/sweep_manifest.json` is written for `scripts/extract_forces.py`.

## D6. Reported diagnostics (not gated)

Computed by `settling_domain_report.py` and written by `check_domain_settling.py` to
`domain_report.json`. Every reported value sits under `reported` with
`"part_of_outcome": false`. Field values carry each plotfile Header's SHA-256. CI recomputes the
force-derived values only.
- **Without `--field-root`,** the field sections are carried byte-for-byte from the committed
  report, and every compared frame must have a 64-hex hash.
- **With `--field-root`,** they are recomputed.

The report keeps `build_settling_report`'s output under `settling`, labelled as #192's
constants and pre-registration. It adds the study's own `study_preregistration_sha256` and
`study_constants`, the outcome, the verdicts, `confinement_biased`, `d12` and the wake flags.

**What is reported:**
- **Mean CF_z per beat and its drift.**
- **Force difference between domains at beats 2 and 8.**
  - The same `domain_difference` as row 4's `d12`, for each config and target.
  - The pairs are `large`/`current` for every config and `zonly`/`current` for `s55`.
  - **Pre-registered reading of beat 2:**
    - by the end of beat 2, no wake front has reached a wall (measured arrival at the current
      wall is at beat 3 or later);
    - but the lower wall acts on the flow immediately through pressure, and `s55`'s front is
      already about 1.3 units above it;
    - so a beat-2 difference well above the noise floor points to any of: the lower wall, the
      upper wall, the span period, the x outflow.
- **Near-wing velocity difference.**
  - At matched frames (`settling.frame_index`) of beats 2, 8 and 12, the median and 90th
    percentile over the near-wing box of `‖u_A(x + Δ) − u_cur(x)‖ / u_ref` per cell. `Δ` is the
    domain's hinge offset, a whole number of cells.
  - The box is #192's `NEAR_WING_BOX`: 48×32×24 cells in every domain (with the reader's
    half-open bounds).
  - `u_ref` is `compute_force_reference(…).u_ref`.
  - The report says whether the domain changes the field surrogates' near-wing target.
- **Wake-front arrival**, for every long run, as two series:
  - `q_foot(d)`: `Σ min(w, 0)·dA` over a hinge-relative footprint, x ∈ hinge_x ± 3 and
    y ∈ [0, 4] (the current domain's period). This is the same area in every domain;
  - `q_plane(d)`: the same sum over the domain's full horizontal plane. A spreading jet that
    leaves the fixed footprint is still counted;
  - both are taken at each `WAKE_DEPTHS` layer inside the domain, at every frame;
  - the reference for each series is its mean `|q(WAKE_REF_DEPTH)|` over the last beat;
  - arrival at depth `d` is the first frame with `|q(d)| ≥ WAKE_ARRIVAL_FRACTION · reference`,
    reported as time and beat, or null;
  - the `WAKE_FLAG_DEPTH` flag fires if **either** series arrives there before beat 12;
  - the full series are reported.
  - **Known answers:**
    - a synthetic analytic `w` field with a known `Σ min(w, 0)·dA`;
    - the same field translated into the large domain gives the same `q_foot`;
    - the committed `wake_front_192.json` (#192's coarse runs) gives `s55` an arrival at 3.4375
      of t = 2.61, to within one frame, and `s35` none.
- **z-only reading** (D3).
- **Cost.**
  - **Measured:** coarse seconds per step per domain (records); `k = s_large / s_current`.
  - **Projected fine corpus,** 27 configurations at `n`, `n + 1` and `n + 2` (or at 8, 10 and 12
    with no `n`):
    - current domain: `Σ max_step · 2.321 / 3600` A40 GPU-h. 2.321 s is the fine corpus's
      step-weighted A40 rate (#192 design Context); for example 353.5 GPU-h at n = 10;
    - large domain: **two alternative projections**, the current value times `k` (measured) and
      the current value times 12 (the cell ratio).
  - Every projected value sits under `projection`.
  - The fine large domain is 512×256×768 cells, about 100 M. Whether it fits on one A40 is not
    established, and the projection says so.
  - **Disk:** #192 D7's per-file sizes times the cell ratio, plus 1/8 for `avg_pressure`.

**Figure.** `make_domain_figure.py` (module `settling_domain_figure.py`) writes `domain_figure.png`
with `_metrics.json` and `_run_metadata.json`. It has three panels:
1. `s_b` per beat for each run, in CF_z and in the binding target;
2. mean CF_z per beat;
3. wake arrival against depth.

It recomputes every force number from the datasets, and refuses to write if any disagrees with
`domain_report.json`.

## D7. Data, cost and procedure

- **Raw data:** one copy only, at
  `Z:\users\eberrigan\mosquito-cfd\examples\settling_check_domain_2026-12\<domain>\<config>\`. C1
  goes in `current\c1_s55_f115_p30\` and the probe in `large\probe_s55_f115_p30\`.
- **On gh-04,** runs write outside the checkout (`~/settling_domain_runs/…`). Each is copied with
  `scp` straight to `Z:` and verified by file count and force-CSV SHA-256. Only then is the gh-04
  copy deleted. Nothing is staged on `C:`.
- **Pinned commit.** After PR 1 merges, its squash commit SHA is recorded in the README by a
  docs-only commit that touches no gated file and no deck. Every launch uses that SHA, checked
  with `git rev-parse HEAD`, a clean `git status` and `git fetch`.
- **Image:** the coarse image, pulled by digest (`…@sha256:07625ce4…24d3`).
- **Compute** (estimates; solver iterations can grow with the domain, so the probe measures it,
  though only over the early steps):

  | domain | steps | rate | time |
  |---|---|---|---|
  | `current` | 73,105 | 0.092 s/step | ≈1.9 h |
  | `large` | 73,105 | ≈12 × 0.092 = 1.10 s/step, if linear in cells | ≈22 h |
  | `zonly` | 20,870 | ≈3 × 0.092 | ≈1.6 h |

- **Disk:**
  - large plotfile ≈ 8.2 MB × 12 × 9/8 ≈ 111 MB, × 241 ≈ 27 GB per large run, plus 13
    checkpoints of ≈0.3 GB;
  - in all, ≈110 GB;
  - gh-04 needs ≥ 35 GB free for one large run.
- **Extraction:** per domain, in a checkout other than the launching one. Then
  `check_domain_settling.py --field-root <Z: path>`, then `make_domain_figure.py`. The field pass
  reads about 2,200 full-grid plotfiles over SMB (the reader always builds the full covering
  grid): expect roughly 30–90 minutes (a review estimate, not measured).
- **`DECISION.md`:** written by hand.
  - Its `<!-- domain-decision:start/end -->` block is checked against the report by a test: the
    action, `n`, the `s55` verdict, the deciding run, `confinement_biased`,
    `fine_grid_confirmation` (`required` or `not needed`) and `wake_flags` (the flagged runs or
    `none`). The last two are block fields rather than prose, because keyword matching cannot tell
    "required" from "not needed".
  - Its prose explains the fine-grid confirmation, the wake flags and the margins.

## D8. Alternatives considered

- **Edit `settling.py`** (parameterize the gated files and the records folder). Ruled out: it is
  pinned by #192's records.
- **Commit each record to `main` between runs.** Slow, and adds nothing.
- **Keep z = 16.** The measured front reaches 10 units down at about beat 7–10, inside the judged
  window (user decision, 2026-11-30: z = 24).
- **An outflow boundary at the lower wall.** It changes the type of boundary as well as the
  distance. Not chosen, and kept as a follow-up.
- **Wake arrival as a plane mean of `|w|` relative to `u_ref`.** Rejected: the plane mean dilutes
  the jet by the plane's area, a slip wall suppresses `w` near it, and the thresholds were not
  calibrated.
- **Row 4 without a domain-difference gate.** Rejected (user decision, 2026-11-30): it could
  regenerate on a state the confinement biases.
- **An early-time force-agreement gate for the large domain.** Its threshold would be arbitrary.
  A misplaced wing is caught statically (D5), and the beat-2 difference is reported.

## Risks

| risk | mitigation |
|---|---|
| the large domain is much slower than projected | the probe measures it first |
| the arena is too small for 12× the cells | the probe runs first |
| `avg_pressure` changes the forces | C5 fails, and the work stops |
| the deep domain's front still reaches the wall by beat 12 | measured and flagged by either flux series; `DECISION.md` qualifies the verdict (D3) |
| a coarse `n` is used for a fine corpus | the action requires a fine-grid confirmation of N (D3) |
| gh-04's disk fills | one run at a time; delete only after the `Z:` copy verifies |
| a gated file changes during the study | the freeze rule (D1), detected by both precedence checks |
| a tooling bug at C1 | C1 is the shakedown; fix, re-pin and re-run C1 (D2) |

## Implementation notes (PR 1)

Where the code differs from the text above, or says more:

- **"Whether the working tree matches" is a list.** Records carry
  `study_files_differing_from_commit` (the study gated files that differ from, or are absent at,
  the launch commit) instead of a boolean, so a refusal names the file.
- **The output-count rule accumulates time.** AMReX adds `dt` step by step, so after 2,000 steps
  of 5e-4 the time is just below 1.0 and a write due at 1.0 lands on step 2,001. Computing
  `n·dt` instead misplaces 2–3 plotfiles per run; the accumulated rule reproduces every plotfile
  and checkpoint step of #192's three coarse runs and its C1, and gives 241 and 13 for every
  12-beat deck.
- **Where the probe deck lives:** `large/probe/`, apart from the probe record folder `probes/`.
- **The last-beat reference** is the mean over frames later than `t_last − 1/f*` (one beat of
  frames). The committed `wake_front_192.json` gives exactly the Context table with it.
- **Field-section hash keys** in the near-wing section are `other_header_sha256` and
  `current_header_sha256`, so the carried-hash check reads every leaf.
- **Process.** The record functions (task 5), the report module and the figures (tasks 7–8) were
  drafted before their tests were run; every guard in them was then mutation-checked (37
  mutations, all killed, logged in the PR description). The full suite ran before the task 2 and
  3 commits, and once after the three task 4–9 commits (each of which had its own tests run).
