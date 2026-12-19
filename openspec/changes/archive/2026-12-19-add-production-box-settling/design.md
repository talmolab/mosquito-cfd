# Design: add-production-box-settling

Where things live: the run table, the rules and every normative value are in the spec
(`specs/production-box-settling/spec.md`, cited below by requirement name). This design gives the
reasons, the estimates and the evidence, and does not restate the rules.
`examples/production_settling/PREREGISTRATION.md` holds the constants and the run table, which a
test checks against the module and the spec, and points to the spec's requirements by name for the
rules instead of copying them.

## Context

- **#192** (`examples/settling_check/DECISION.md`, table under "Decision"): six 8-beat runs in
  the old corpus box (8 × 4 × 8, y periodic, z slip walls), both grids, decision `stop`.
  `N*_run`: `s45_f100_p30` 7 (coarse) and 8 (fine); `s35_f085_p30` none (contracting,
  ρ 0.72–0.87, too slowly: bounds 1.07–1.13%); `s55_f115_p30` none (not contracting in 5 of 6
  targets on each grid, ρ 1.16–1.64 coarse, 1.18–1.93 fine).
- **Boundary pilot** (`examples/boundary_pilot/DECISION.md`, generated block): 4-beat coarse
  runs of `s55_f115_p30` and the validation kinematics. It decided the production box (x [0, 8],
  y [-4, 8], z [0, 8], outflow on every face, 64 × 96 × 64 at dx = 0.125), tag `confirmed`.
  Against the far-field box R, its worst distance D was 1.02% (s55) and 0.99% (val), and its
  worst D + ε\* 1.68% and 1.24% under the pilot's pooled K, against a 2% threshold. The old
  corpus box was 4.83% (s55) and 5.88% (val) off.
- **Draft PR #253** designed a 12-beat study of the old box. After #263 its decks are refused by
  the deck rule, and its outcome rule assumes the old box stays in use. It is to be closed
  unmerged after PR 1d, the last tooling PR, merges (task 6.4).
- **Decisions that shape the design (2026-12-10).** Two changes: this study, then a separate
  regeneration gated on it and on the kinematics work (change 2's ν\* and reference point; #142).
  Reuse #253's tooling. #192's rule unchanged. No fine regeneration this round. New directories,
  one raw copy on `Z:`, no per-beat checkpoints, 20 plotfiles per beat with `avg_pressure` in the
  production box. The tooling takes its run set as data. The decisions of each review round are
  in `review-reconciliation.md`.

## Goals / Non-Goals

**Goals:** a pre-registered N for the corpus kinematics in the production box; a pre-registered
verdict on whether the production box stays within 2% of the far field over the beats a
regenerated run would produce; a check that the production box does not itself make the runs
settle; a reported attribution of `s55`'s drift; tooling reusable by later pilots.

**Non-goals:** regeneration; fine grid; other kinematics; any edit to
`src/mosquito_cfd/force_surrogate/settling.py`, `src/mosquito_cfd/benchmarks/boundary_pilot.py`,
`src/mosquito_cfd/benchmarks/boundary_pilot_report.py`, or to existing decks, corpora or study
folders.

## D1. The question

A regeneration needs three things:

- **(a) N in the box it will use.** This is #192's rule applied to the production-box runs.
- **(b) The box matches the far field over the beats a regenerated run produces,** beats 1 to N.
  The box verdict is gated over those beats. The latest beat through which it would hold is
  reported as well.
- **(c) The box does not make the runs settle.** #192's rule decides N\* from beat-to-beat ratios
  up to the last beat run. Settling is judged at 1% and the box at 2%, so a 1–2% box effect late
  in the run could produce the settling. (b) would not see this, because it stops at N. (c)
  asks the far-field run of each configuration to settle by N\* too (row 5 of the outcome table
  in "Pre-registered study outcome"). It is compared with the global N\*, the count a regeneration would use, not
  with each configuration's own production `N*_run`: a far-field run settling at 8 when N\* is 10
  supports N = 10 even if its production run settled at 7.

Round 1 gated the box verdict over all 16 beats to cover (c). Round 2 found that this makes
`box_inconclusive` the expected outcome:
- K reaches 3 for CF_mx and CF_mz by about beat 6, and ρ reaches 1 by beats 7–8 (D3
  "Feasibility");
- the `s55` wake reaches R2's floor at beats 11–13 (D2), so K at late beats measures R2's own
  floor;
- (c) is covered directly by row 5 of the outcome table.

So the gate covers beats up to N\*, and the later beats are reported.

The `s55` attribution is reported. It tells the regeneration change what to do if `s55` still
does not settle: run more beats, or change the training target.

## D2. Runs

The run table (12 rows with roles, hosts and C5 references) and the study image are in the spec,
requirement "Study run set".

- **Why 16 beats.** #192's decision record says `s35`'s steps shrink by about 0.6–0.9 per beat,
  and "if those ratios held, it would pass at about 9–10 beats"
  (`examples/settling_check/DECISION.md`, the `s35_f085_p30` bullet under "Decision"). The rule's
  test of a candidate N reads ratios after N, so the run needs beats beyond the expected N.
- **Why R3 for `s55`.** The pilot's ratio ρ = d1 / d2 (d1 = D(R2, R), d2 = D(R3, R2)) falls every
  beat in all 12 series. For `s55` CF_mx it goes 3.33, 3.09, 2.72, 2.32, so K = ρ / (ρ − 1)
  rises from 1.43 to 1.76 by beat 4 (`pilot_coefficients.parquet`). A fixed K = 3 is not
  supported after beat 4. R3 measures K at every beat.
- **Why R2 for every kinematics.** Each kinematics' own d1 then sets its ε\*. `s35` has about
  half `s55`'s Reynolds number, and viscous blockage errors fall more slowly with box size, so
  its reference error may be the larger. `s45` was first bounded by the larger of the other two
  ε\*; round 3 replaced that bound with its own R2 run (about 12.4 h). The far-field run, which
  must settle (row 5), is then R3 for `s55` and R2 for `s35` and `s45`.
- **Why `R2_s45` is judged on 13 beats.** The wake is expected at R2's floor after 13.6–15.6
  `s45` beats (table below). `evaluate_run` judges every candidate N against the last beat it is
  given, so a perturbation from R2's own floor in beats 14–16 could leave `R2_s45` unsettled and
  give a `box_assisted` caused by the reference box, which is the confound row 5 exists to
  exclude. Its settle beats are therefore 13 (spec, "Study run set"). `R2_s35` (17.5+ beats) and
  `R3_s55` (17.8+) are judged on all 16. For N\* ≥ 13 the check for `s45` reduces to "`R2_s45`
  settles within 13 beats", a weaker check; the decision record says so.

**The wake and the outflow faces.** #204 measured the `s55` wake front moving down at 1.35–1.55
length units per time unit (archived `decide-boundary-model` design, "R's z depth"; the box of
that measurement is not stated there). Linear extrapolation ignores the front slowing. Scaling
by tip speed (stroke × f\*) as that design does, the wake reaches each floor after:

| floor (below hinge) | `s55` | `s45` | `s35` |
|---|---|---|---|
| production (4) | 3.0–3.4 beats | 3.6–4.2 | 4.7–5.4 |
| R (10) | 7.4–8.5 | 9.1–10.4 | 11.7–13.4 |
| R2 (15) | 11.1–12.8 | 13.6–15.6 | 17.5–20.1 |
| R3 (24) | 17.8–20.4 | — | — |

`s55` is earliest everywhere, and R3 stays clear through 16 beats. The floors are outflow faces.
By this estimate (not a measurement), the wake had crossed the production box's floor by beat 4
of the pilot, where
`D(CONFIRM_s55, R)` was 0.12–0.24% per coefficient. A late effect of R's floor on R shows in the
reported `D(R_s55, R3_s55)` per beat. #253's wake-front figure is not carried over; the R and R3
plotfiles on `Z:` keep the front measurable later.

**Image.** The pilot's image (pilot records, field `image_digest`); its IAMReX label
`f93dc794ed9d8b8ae58b3f5719f485ca7d79c8da` equals `docker/build-args.env`. The same image is what
makes C5 possible.

**Steps.** dt = 5e-4; `stop_time` = 16 / f\*. Solver steps 37,648 / 32,000 / 27,827 for f\* =
0.85 / 1.00 / 1.15; the last step of `s35` and `s55` is a clamped partial step.

**Cost** (estimate). s/step is measured in the pilot records: `CONFIRM_s55` 0.1449, `R_s55`
0.4178, `R2_s55` 1.3904, `R3_s55` 5.32 on A40 node36 (`R3_val` ran at 5.02 on gpu-node8). Other
kinematics are assumed to cost the same per step.

| runs | hours |
|---|---|
| `P_s35`, `P_s45`, `P_s55`, `C3_s55` | 1.5, 1.3, 1.1, 1.1 |
| `R_s35`, `R_s45`, `R_s55` | 4.4, 3.7, 3.2 |
| `R2_s35`, `R2_s45`, `R2_s55` | 14.5, 12.4, 10.7 |
| gh-04 total, one run at a time | about 54 |
| `R3_s55` (A40, in parallel with gh-04) | about 41 |

The production-box runs write 20 plotfiles per beat where `CONFIRM_s55` wrote 2, so their
hours are a slight underestimate; the probe measures them.

**R3 on the cluster.** The cluster template is
`cluster/argo/workflow-templates/force-surrogate-single-config.yaml`. It hard-codes
`priorityClassName: interactive-preemptible` and a 20 h retry `maxDuration`. The pilot ran R3
from a generated workflow file that was not committed; `argo get boundary-pilot-np-qlkgv -n
runai-talmo-lab` shows `priorityClassName: high` (checked 2026-12-10). The numeric value of
`high` is not visible: the `argo-user` service account cannot list priority classes, so this
design does not state it. This study commits its workflow file,
`examples/production_settling/cluster/R3_s55.yaml` (requirement "Cluster workflow for the R3
run"), with the template's run step inlined. Its deadline is 60 h and its retry window 60 h
(18 h until PR 2; see "Why 60 h instead of 18 h"):
- 60 h is 46% above the measured 41 h. `activeDeadlineSeconds` counts time spent Pending, so a
  long wait for a GPU shortens the run's margin; the launch check (task 7.4) confirms the pod is
  Running before the clock matters.
- With no checkpoints, a retry restarts from step 0, so a failure after about hour 19 cannot
  finish inside the window and makes the outcome `inadmissible`.
- **Why an 18 h retry window** (PR 1a review, user decision 2026-12-11; superseded in PR 2, see
  the next bullet). Argo checks the retry `maxDuration` only before it starts a retry. A 60 h `maxDuration` would start a retry after a
  late failure that cannot finish, and that retry would hold a non-preemptible A40 until the
  deadline. 60 h less the measured 41.1 h is 18.9 h; `R3_RETRY_HOURS` = 18 leaves a margin. On
  gpu-node8 (5.02 s/step, 38.8 h) a retry started between hours 18 and 21 could still have
  finished; that case is given up for a bound on wasted GPU time.
- **Why 60 h instead of 18 h** (PR 2, user decision 2026-12-16). The premise of the previous
  bullet was false on this cluster. On 2026-12-16 the retry started after attempt 0's 42 s
  failure (`wing.vertex` not yet staged) was running at step 13,050 when Argo ended it at
  exactly 18 h from the first attempt's start ("Max duration limit exceeded"; the running pod
  exited 143). Argo applies `maxDuration` to the running attempt, so any value below the
  deadline can end a run that would finish inside it. The user chose to rerun with the
  committed file changed only in `maxDuration` (60 h); that run succeeded on its first attempt
  in 38.6 h. `R3_RETRY_HOURS` is now 60, equal to `R3_WINDOW_HOURS`, as change 2 did for its
  fine runs (#287). The cost is the one the 18 h value tried to avoid: a retry that cannot
  finish holds the A40 until the deadline; watching the run (the hour-10 check) is the
  guard. The change was made after the freeze, so `PREREGISTRATION.md`,
  `production_settling.py` and the workflow file each have `deviations.json` entries. The
  shared single-config template has the same 20 h premise (#288); checkpoints and restart for
  runs of this length are #284 (blocked on #205).
- **Why the workflow file has a deviation chain** (PR 2). `record` hashes the workflow file of
  the launch checkout, not the file that was submitted, so the `R3_s55` record holds the 18 h
  file's sha256 although the run was submitted with 60 h. Changing the committed file to the
  60 h one would make the report refuse the record as "workflow", and editing a record is not
  allowed. The report's "workflow" refusal therefore follows a `deviations.json` chain for the
  workflow file, as "changed code" does for pins: the 18 h file → the file that ran (`maxDuration`
  only) → the committed file (comments only). The submitted file was kept on the lab share
  (`tools/R3_s55.rerun.yaml`); Argo had already deleted the workflow object when PR 2 was
  written, so `argo get` could not be saved. Keeping the 18 h file committed was rejected: it
  would leave a setting known to end the run in the study's only R3 workflow.
- A check at about hour 10 projects the finish time from the run log and reports to the user.
- The pilot's 2026-12-07 quota check found about 8 GPUs of non-preemptible headroom. It is
  re-checked at launch.

**Why no node selector.** Task 2.5 first called for an A40 selector key. The node labels
cannot be read from here (the `argo-user` service account may not list nodes), and no pod
in the namespace selects a GPU model. Every GPU of the lab's Run:ai cluster is an A40 (the
user, 2026-12-11), and the pilot's R3 requested one GPU with no selector and ran on an A40.
A selector on an unverified label could leave the pod Pending until the deadline, which a
server dry run does not catch. So the workflow requests one GPU and sets no selector; the
record's GPU refusal ("Study records and pins") rejects a run on any other model.

**Disk** (estimate). #192's fine plotfile gives about 61 B/cell (513 MB for 8.39M cells, without
`avg_pressure`, which adds an estimated 10–13%). That gives 24, 96, 360 and 1,440 MB per plotfile
for the production box, R, R2 and R3; the pilot's R3 plotfile measures 1.5 GB. Each run also
writes one final checkpoint, about 2.9 times a plotfile (the pilot's R3 left 4.3 GB although
`amr.check_int = -1`). With about 321 production and 33 reference plotfiles per run,
`avg_pressure` and R2_s45, the study needs about 145–150 GB. The probe measures the production
plotfile and checkpoint sizes first.

Measured (PR 2): the probe's production plotfile is 28.4 MB (72.3 B/cell, with `avg_pressure`)
and its final checkpoint 2.66 times a plotfile. On the share the gh-04 runs take 89 GB
(`raw/`) and `R3_s55` 57 GB (`runs/R3_s55/`), 146 GB in all, inside the estimate. R3's failed
retry (`runs/R3_s55.failed-1/`) is kept beside it and is not part of the study.

## D3. Rule and outcome (pre-registered)

The rules are in the spec: "Study beats and admissibility" (settled, `N*_run`, the `evaluate_run`
arguments), "Per-beat error budget" (distances, K, ε\*, fallback cells), "Study box verdict" and
"Pre-registered study outcome". The reasons:

- **Why there is no 0.05 τ noise gate.** The pilot's `inflation_factor` pools beats 2–4 and
  returns 3 whenever d2 < 0.05 τ. Round 1 found that unsupported, and the pilot's `D_noise` is
  0–1e-7, so the gate reduces to d2 > 0; the spec keeps d2 > 2 · `D_noise`.
- **What K · d1 bounds.** When ρ > 1, K · d1 = ρ / (ρ − 1) · d1 = d1 + d2 + d2 / (ρ − 1). By the
  triangle inequality d1 + d2 ≥ D(R, R3); d1 and d2 both take R's peak and the boxes share their
  phase samples, so it holds exactly (it held in all 48 pilot cells). The last term stands for
  R3's own error, d2 / (ρ − 1); that is exact only if the errors shrink geometrically with ratio
  1 / ρ per box step, which is an assumption, not a measurement, and the box steps are not equal
  (z ×1.5 then ×1.6, y ×1.67 then ×1.56). `K_MIN` (1.42) is the pilot's floor and adds no further
  margin.
- **Why the borrowed floor is 3.** For an error falling as 1 / L with box size, R's floor at 10
  and R2's at 15 below the hinge give e_R / d1 = (1/10) / (1/10 − 1/15) = 3 exactly; the x faces
  also give 3 and the y faces 2.5. So the floor has no margin at 1/L, the slowest decay expected
  for a viscous far field. (The pilot's ρ of about 3 means its errors fell much faster than 1/L,
  which would give ρ = 1.33.) A lower Reynolds number is expected to converge more slowly with
  box size, so a K measured on `s55` is raised to at least 3 for `s35` and `s45`. A null K stays
  null: a floor would make an unmeasured cell look bounded.
- **The `s35` and `s45` fallback.** When `s55`'s K is null, their ε\* uses their own d1 with
  `s55`'s d2 in `error_budget`'s `not_monotone` form, because d2 exists only for `s55`. Both are
  relative to their own R's peak, so the units agree, but the sum is not a triangle bound of
  anything. It does not reach the gate: a `not_monotone` cell gives neither `holds` nor `departs`,
  and in an `unmeasurable` cell d2 is within noise, so ε\* is about 6 · d1. Likewise the
  `unmeasurable` condition for `s35` and `s45` describes `s55`'s ladder, and `D_noise`, measured on
  `s55`, is about 1e-8. These affect only the reported ε\* and R's adequacy.
- **Why fallback cells never give `holds`.** Without that, ε\* is not monotone in ρ: at ρ just
  above 1, K is huge; at ρ ≤ 1, the finite fallback applies. So a worse reference ladder could
  pass where a better one could not.
- **Why a `not_monotone` cell cannot give `departs` either.** At ρ ≤ 1 the ladder gives no bound
  on R's own error, so D_P − ε\* > τ there could come from R's error, not the box's. An
  `unmeasurable` cell (d2 within noise) keeps `departs`: there the ladder has converged below the
  noise, and the fallback overstates R's error.
- **Non-finite inputs.** ε\* is +inf when K is null and any input is non-finite, so a NaN d2 with
  a finite d1 cannot shrink ε\* into a `holds` or a `departs`.
- **The far-field run.** R3, else R2, else R. For `s55`, R3 is clear of the wake through 16
  beats, and for `s35`, R2 is clear (17.5+ beats). `R2_s45` is judged on 13 beats (D2).

Every outcome goes to the user. `settled` launches nothing; it is one input to the regeneration
change. A `box_inconclusive` means the regeneration change cannot rely on the production box at N
without further evidence: either a larger reference at those beats (an R4 run, estimated at
about 80M cells, 18 s/step, 140 h and 110 GB, so multi-GPU) or the reported last `holds` beat
being at least N.

**Feasibility, an estimate, not a rule.** On the pilot's 4 beats, this study's per-beat K gives a
worst D + ε\* of 1.34% for `s55` (CF_my, beat 2, K 1.45) and 1.22% for val (CF_my, beat 1). The
pilot's pooled K gave 1.68% and 1.24%. For `s55`, ρ drops by 0.12–0.43 per beat over beats 1–4.
If CF_mx and CF_mz keep falling at their last measured drop (0.40 and 0.43 per beat), K reaches 3
by about beat 6 and ρ reaches 1 by beats 7–8, which makes those cells fallback cells; at their
mean drop it is about a beat later. With no cap on K, the gate turns `inconclusive` before ρ
reaches 1: for CF_mx at beat 7, ρ of about 1.11 gives K of about 10 and ε\* of about 1.5%.
So `holds` through N\* is plausible for N\* ≤ 6–7, and **`box_inconclusive` is the expected
outcome if N\* ≥ 8.** #192's coarse `s45` settled at 7 and `s35` is expected near 9–10, so
N\* ≥ 8 is likely. Review round 3 decided to run the study as designed: its runs are data for the
regeneration change and the later pilots whatever the outcome.

**Reported, not gated:** the list and each definition are in the spec, requirement "Study report
and data products are reproducible". The attribution and the correlation exist so that `not_box`
means the same drift in both boxes; R's adequacy and the K-sensitivity show how much the verdict
rests on K. The correlation leaves out beat 2 and normalises each beat: on the pilot, the change
from beat 1 to beat 2 is 100–500 times the later ones (start-up), and with it included even the
retired box, about 5% off, correlated with R3 at 0.97–1.00.

## D4. Controls

The arguments and pass rules are in the spec ("C5 control", "Study noise and timestep flags").

- **C5 (gating).** `compare_force_csv` de-duplicates the run but not the reference, so the
  reference first passes through `dataset.deduplicate_init_iter_rows`. C5 runs at `record` time
  and its status is stored, so the report and CI never need the share.
- **Reference CSVs.** On the share at
  `Z:/users/eberrigan/mosquito-cfd/examples/boundary_pilot/from_gh04/raw/<run>/IB_Particle_1.csv`.
  That folder is the pilot's single raw root (its `report --raw-dir` reads `<RAW>/<run>/`). The
  cluster's `R3_s55` was written to `examples/boundary_pilot/runs/R3_s55/` on the share and copied
  there; both copies have the same sha256. All four sha256 were checked against the pilot records
  on 2026-12-10.
- **Why the probe checks exact equality.** Every earlier control (pilot C1, C2, C4, and #192's C1)
  was bit-exact across `stop_time`, `plot_per` and GPU model. `amr.derive_plot_vars =
  avg_pressure` has never been set before. So the probe is a go/no-go on exact equality of every
  printed Fx..Mz over its 400 steps, reported to the user before any long run. C5 itself gates at
  `compare_force_csv`'s tolerance, and its largest difference in print units is reported.
- **C3.** One `noise` run (`amr.max_grid_size` changed) gives `D_noise` for every kinematics.
- **C4 (flag).** The dt series is checked over every step, including the last, because
  `compute_dt_observations` drops the last step before its check.

## D5. Decks

The declared keys and their values are in the spec ("Study decks differ from their base only in
declared keys").
- `boundary_pilot.render_deck` refuses `amr.derive_plot_vars`, so the study has its own renderer
  with its own declared key set. It is built the same way: base keys in order, overrides applied,
  added keys appended in a fixed order, LF, a generated header.
- f\* is read from the base deck. `boundary_pilot.read_kinematics` knows only `s55` and val.
- `avg_pressure` was chosen for the production-box plotfiles (pressure for later field
  work). It is set in every deck so that the C5 runs share one deck form.
- **Protected hashes are written once.** If `decks` recomputed `protected_files`, a changed base
  deck followed by `decks` would write the new hash and the protected-files check would pass on
  the change. So `protected --init` writes the section once, and `decks` copies it.

## D6. Tooling and reuse

- **`src/mosquito_cfd/benchmarks/production_settling.py` (gated)**, beside `boundary_pilot.py`.
  It holds:
  - constants and the run table, with its validation;
  - deck rendering, the manifest and `protected_files`;
  - beats, distances, K, ε\*, the verdict and the outcome;
  - C5 and the pin tuples.
- **`src/mosquito_cfd/benchmarks/production_settling_report.py` (ungated):** records, record
  checks, the coefficient table, the report, figures and the decision block.
- **`scripts/production_settling.py`:** subcommands `decks [--check]`, `protected --init`,
  `pins [--write]`, `launch`, `record`, `report`, `figure`, `decision [--check]`.
- **Reused unchanged:**
  - from `src/mosquito_cfd/force_surrogate/settling.py`: `evaluate_run`, `decide_beat_count`,
    `compare_force_csv`, `drop_clamped_rows`, `_split_beats` (no beat cap), `field_change_for_run`,
    `NEAR_WING_BOX`;
  - from `boundary_pilot`: `BOXES`, `box_deck_values`, `gate`, `coefficient_frame`, `distance`,
    `error_budget`, the thresholds, `K_MIN`, `K_MAX`, `REFERENCE_FRACTION`, `PHASE_START`,
    `STEP_HEADROOM`;
  - `boundary_pilot_report.dependency_hashes`;
  - `dataset.deduplicate_init_iter_rows`.
- **Written for the study:**
  - the renderer and the f\* reader;
  - K, ε\* and the verdict with fallback kinds (the pilot's `verdict` lets every cell depart);
  - a pin-closure check with `closure_problems`'s rule, applied to this module
    (`closure_problems` walks `boundary_pilot` only);
  - a whole-series dt finiteness check.
- **Pins.** Records carry `gated_sha256` (`PREREGISTRATION.md`, `production_settling.py`) and
  `dependency_sha256`. `examples/production_settling/pins.json` holds the same values, and a CI
  test compares it with the tree, so a change to a frozen file fails CI rather than being found
  hours into a run. Before the freeze, `pins --write` regenerates it after every fix commit and as
  the last file before a push. After it, `deviations.json` records each change (spec, "Study
  records and pins").
- **The R3 workflow test** reads the YAML with a small line parser in the test: PyYAML is not a
  dependency of the project.
- **From #253**, adapted:
  - records written outside the checkout (`launch.json` with the start commit);
  - plotfile `Header` hashes in records;
  - the figure layout.

  Not carried over: its decks, its C5 against #192, its wake-front figure, its outcome rule.

## D7. Data

- Raw run directories (CSV, `run.log`, plotfiles, the final checkpoint), about 145–150 GB, have one
  copy on `Z:` under `users/eberrigan/mosquito-cfd/examples/production_settling/`. Each is
  checked by file count and CSV sha256 before the gh-04 or cluster copy is deleted, and each
  deletion needs the user's OK.
- Committed in PR 2:
  - records, as `examples/production_settling/records/<run>.json`;
  - `production_coefficients.parquet` (about 348,000 rows, about 20 MB);
  - `production_report.json`;
  - figures with sidecars;
  - `DECISION.md`.

## D8. Freeze and protected files

- **Freeze.** From PR 1c's merge (the PR that adds `pins.json`) until the archive,
  `PREREGISTRATION.md`, `production_settling.py` and the pinned definitions change only through
  `deviations.json`. PR 1d changes no gated file: report, figures and the decision tooling live in
  the ungated `production_settling_report.py`, and each PR is reviewed and fixed before its own
  merge. The pins test enforces this (spec, "Study records and pins", Freeze); PR 1d's body also
  shows the empty diff. Runs start only after PR 1d merges.
- **Rollback during the study.** A bug found in a gated file after the freeze is fixed by a fix
  commit plus a `deviations.json` entry whose reason names the PR; a change to a reused module
  also needs a `protected_deviations.json` entry. Records made before the fix keep their pins and
  are accepted only through the entry's chain (spec, "mixed pins").
- **Protected files** are the files the study reads, not whole folders (the list is in the spec,
  "Files the study reads are unchanged"). Whole folders would make parallel work fail CI,
  including change 2 (ν\* in decks), the fly PRs and #142. `docker/build-args.env` is in the list
  and is checked out with CRLF on Windows today (`git ls-files --eol`: `i/lf w/crlf`), so PR 1a
  pins it to LF in `.gitattributes`. The attribute does not rewrite an existing working file, so
  each Windows checkout must check it out again; `protected --init` refuses a file with `\r`.
  Other worktrees (change 2, the fly PRs) need the same re-checkout before the test passes
  locally.
- **The shared `## Boundary model` section.** Change 2 adds a decided-box row to the same table.
  The wording of the row marker "(decided box)" and of the five sentences that stop being true
  once either row exists was agreed with change 2 (task 2.4). Whichever change merges first makes
  the rewordings; change 2 adds a test that every row outside the 72 predating decks carries the
  marker. The reference decks get no row (list 2).
- **Parallel changes to the deck rule.** The coordinate-convention delta replaces the whole
  requirement "New flapping-wing decks use the decided box". If another change (change 2, the fly
  pilot) also modifies it, whichever archives second must be rebased on the first, or it drops
  the other's row. Task 9.1 diffs the live requirement against this delta before archiving.
- **When the checks run.** The pins and protected-files tests run while
  `openspec/changes/add-production-box-settling/` exists, through one tested predicate.
- **Older records keep their wording.** The #192 and pilot records keep their text, including
  lines the study may make out of date. The study's `DECISION.md`, `docs/coordinate-convention.md`
  and `docs/future-work.md` carry the update.

## Risks

- **C5 fails** because an output key changes the solution. The probe's exact-equality check comes
  first; if it fails, nothing long is launched and the user decides.
- **R3 fails late.** See D2. A failed R3 makes the outcome `inadmissible`; the gh-04 runs stand
  as data.
- **`box_inconclusive`** is the expected result if N\* ≥ 8 (D3 "Feasibility"). Its meaning for
  the regeneration is pre-registered above.
- **`s55` still does not settle.** The outcome is `stop_not_settled`, with the attribution.
- **Coarse only.** N on the fine grid was 1 beat larger for `s45` in #192.

## What the study will not establish

- **Grid:** coarse only.
- **Far-field settling of `s45`:** judged on 13 beats.
- **Kinematics:** the three p30 diagonal configurations, `s35_f085`, `s45_f100` and `s55_f115`, at
  ν\* = 0.115. They are sinusoidal, with no deviation; #142 and #166 are unchanged. Pitch 45 and
  60, and the off-diagonal corners, are not run, so the regeneration change confirms N for them.
- **Geometry:** one wing.
- **Gating quantities:** forces and moments gate; fields are reported only.
- **Reference error:** K is measured on `s55` only and borrowed by `s35` and `s45` with a floor
  of 3.
