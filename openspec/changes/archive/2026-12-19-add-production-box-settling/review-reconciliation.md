# Review reconciliation: add-production-box-settling

Task numbers in the round 1–3 tables are those of `tasks.md` after round 3. Round 4 renumbered them:
old 1.1 → 1.1 (`.gitattributes`) and 1.2 (`PREREGISTRATION.md`); 1.2 → 1.3; 1.3 → 1.4; 1.4 → 1.5;
2.5 → 2.5 (workflow file) and 2.6 (docs); 2.6 → 2.7; 2.7 → 2.8; 2.8 → 2.9; 6.1 → 6.1 and 6.2;
6.2 → 6.2; 6.4 and 6.5 → working rules; 6.6 → 6.4.

Round 1 (2026-12-10): BLOCKED. Findings are quoted from the round-1 synthesis. User decisions on
the four questions (2026-12-10): R3 for `s55` on an A40; 16 beats; a `box_assisted` outcome; R2
for `s35`.

## Blocking

| # | finding (verbatim) | how addressed | where |
|---|---|---|---|
| B1 | "I borrowed the pilot's rule: R's error ≈ 3 × (R2 against R). … in all 12 series … the ratio … falls every beat … the implied factor rises from about 1.4 to 1.6–2.0 by beat 4. … Without an R3 run, the study can't see this." | `R3_s55` added (A40). K measured per beat from d1 / d2, no upper cap; the pilot's pooled `below_noise` fallback to 3 is not used. | design D2 "Why R3 for `s55`", D3; spec "Per-beat error budget" |
| B2 | "#253's wake-front measurement extrapolates s55's downwash to R's lower face … So R itself may be confined late in a 12-beat run." | Wake arrival at each floor computed (production 3.0–3.4, R 7.4–8.5, R2 11.1–12.8, R3 17.8–20.4 beats). R3 is clear through 16 beats; a late effect on R raises d1 and so ε\*, and is reported as `D(R_s55, R3_s55)`. | design D2 "The wake and the outflow faces"; D3 "Reported" |

## Important

| # | finding (verbatim) | how addressed | where |
|---|---|---|---|
| I1 | "The box check is looser than the settling check. … The production box could settle because of a 1–2% box effect that R doesn't share … a box departure after N matters even though my rule ignores it." | The box verdict covers every beat to 16, and outcome 5 `box_assisted` requires each `reference` run to settle where its `production` run does. | design D1; spec "Pre-registered study outcome" rows 4–6 (gate narrowed to N\* in round 2, row 5 revised in round 3) |
| I2 | "12 beats may be too few for s35. … I also gave the wrong reason in design D2 for needing beats after N" | `STUDY_BEATS` = 16; the reason is restated (the rule reads ratios after N). | design D2 "Why 16 beats"; spec constants table |
| I3 | "'If R drifts too, it's the flow' claims too much. … The attribution rule needs pre-registering with an 'unattributed' case. The comparison with #192 should cut the 12-beat runs to 8 beats" | Attribution from `R3_s55`: `box`, `not_box`, `unattributed`, `not_needed`; `SETTLING_CUT_BEATS` = 8 for the #192 comparison. | spec "Study report and data products are reproducible", scenario "Reported items" |
| I4 | "s55 as the worst case for R's error rests on 2 kinematics at 4 beats." | `R2_s35` added; each kinematics with an R2 run uses its own d1; `s45` took the larger ε\* (replaced in round 3 by its own `R2_s45`). | design D2 "Why R2 for every kinematics"; spec "Per-beat error budget" |
| I5 | "`closure_problems` always walks `boundary_pilot` … The study needs its own wrapper." | The study's own closure check with the same rule. | design D6 "Written for the study"; tasks 5.3 |
| I6 | "`compare_force_csv` doesn't remove the reference's duplicate t=0 rows … unless it cleans them first, as the pilot's C4 does." | The reference passes through `dataset.deduplicate_init_iter_rows` first; the C5 test fixture repeats t = 0. | design D4; spec "C5 control"; tasks 4.2 |
| I7 | "Deck-table test: it exempts only `examples/boundary_pilot/` … It has to skip every study path." | `flapping_wing_decks` skips every `STUDY_PATHS` entry, in PR 0. | proposal Delivery PR 0; tasks 0.3 |
| I8 | "Kinematics reader: `read_kinematics` knows only s55 and val." | The study reads f\* from each base deck. | design D5; tasks 2.1 |
| I9 | "Four-beat helpers: `distances`, `beats_from_frame` and `run_coefficients` stop at 4 beats." | The study's own `split_beats(frame, STUDY_BEATS)` (superseded in round 3, S-I3: `settling._split_beats` has no cap and is reused); `distance` (any beat) is reused. | design D6; spec "Study beats and admissibility"; tasks 3.1 |
| I10 | "Spec text: the sentence mapping the pilot's labels to `holds`/`departs` is garbled." | Rewritten as a plain mapping. | spec "Study box verdict" |
| I11 | "Missing spec delta: the promised update to the run-length sentence of 'Decided boundary model' has no delta." | The promise is removed: no spec text depends on the outcome; a change to that requirement belongs to the regeneration change. | proposal Delivery PR 2 |
| I12 | "C5: its tolerance and arguments aren't stated." | All arguments and the pass rule stated. | spec "C5 control" |
| I13 | "Run table: it can't say which run is the noise run, which is the error reference, or which runs C5 checks … It needs a `role` column." | Run table with role, host and C5 reference columns; functions select by role. | design D2; spec "Study run set" |
| I14 | "PR 2: it has no tests, and nothing checks the report against hand-computed values." | Hand-computed fixture keys in the report test; PR 2 task 8.1 regenerates the committed report. | spec scenario "Report regenerates and matches hand-computed values"; tasks 6.1, 8.1 |
| I15 | "Records: they need a `field_change` field." | Added for `production` runs. | spec "Study records and pins" |
| I16 | "C4 on a failed run: a run that diverges would raise an error instead of being recorded as inadmissible." | Non-finite dt gives null timing fields and an inadmissible run; any raising step is inadmissible. | design D4 C4; spec "Study beats and admissibility", "Study noise and timestep flags"; tasks 4.3 |
| I17 | "Task order: the first tests need `PREREGISTRATION.md`, which is written last." | `PREREGISTRATION.md` is task 1.1 (1.2 after round 4). | tasks 1.2 |
| I18 | "Protected-files test: it has no end date" | Runs while the change folder exists; skips after archive. | design D8; spec "Files the study reads are unchanged"; tasks 2.6, 2.7, 9.1 |
| I19 | "Impact misses CHANGELOG, `docs/future-work.md`, the `project.md` tree and lint paths, and `tests/test_boundary_docs.py`." | All listed. | proposal Impact; tasks 6.3, 8.3 |
| I20 | "The proposal never says what happens to the stale lines in the protected pilot and #192 DECISION records." | They keep their wording; the study's `DECISION.md` and the two docs carry the update. | design D8, last paragraph |
| I21 | "The same numbers are repeated across the proposal, design and spec." | Round 1 fix was partial (round 2 D1); completed in round 2. | see round 2 D1 |
| I22 | "It says s55 is 'not contracting on either grid'; #192 says 5 of 6 targets." | Corrected. | proposal "Why"; design Context |
| I23 | "the new module belongs in `benchmarks/` next to `boundary_pilot.py`, and the proposal should state its paths." | Moved; full paths stated. | proposal Tooling and Impact; design D6 |
| I24 | "Commits: the proposal can't merge alone without failing CI." | PR 0 carries the test update with the delta. | proposal Delivery; tasks 0.3 |

## Committed in round 1 regardless of the answers

| item | where |
|---|---|
| A CI test pinning the hashes of the frozen files | design D6 "Pins"; spec scenario "Pin closure and frozen files"; tasks 5.4 |
| The protected-files check ends at archive | I18 |
| A K-sensitivity table (1.6, 3, 6) | design D3 "Reported"; spec constant `SENSITIVITY_K` |
| A pre-registered estimate of whether `holds` is reachable | design D3 "Feasibility" (worst D + ε\* 1.34% s55, 1.22% val on the pilot's beats) |

## Changes beyond the findings

- The R3 run exceeds the cluster template's 20 h retry window: a committed workflow manifest with
  48 h windows (60 h from round 2), `priorityClassName: high` (preemptibility not verified; design D2; tasks 2.5, 7.4).
- Disk rises to about 110 GB, mostly R3 (design D2; about 140 GB after round 3).

# Round 2 (2026-12-10): BLOCKED

Reviewers: spec format (Sonnet), testing (Opus), documentation (Sonnet), commit plan (Sonnet),
maths and physics (Opus); CI and build skipped (no workflow, Dockerfile, dependency or packaging
change). User decisions on round 2 (2026-12-10): box verdict gated through N\*; R3 window 60 h;
protected files narrowed to what the study reads, with a deviations file. Pilot CSVs located and
hash-checked.

Quotes are abridged to the reviewer's mechanism; the full reviewer reports are not committed.

## Blocking

| # | finding | how addressed | where |
|---|---|---|---|
| M-B1 | maths: "ε\* is not monotone in ρ, so a worse reference ladder can give `holds` where a better one gives `inconclusive`. … `not_monotone` and `unmeasurable` never give `holds`" | Fallback cells (K null) can never give `holds`; `departs` still tested with the `error_budget` fallback; the reviewer's test (0.001, 0.0012), D_P 0.005, is a scenario. | spec "Study box verdict"; design D3 "ε\*", "Box verdict"; tasks 3.4 |
| D-B1 | docs: "The R3 launch path is unspecified and the stated source does not exist … `priorityClassName: interactive-preemptible` … Have the record store `workflow_uid`, pod, node, retry and the manifest sha256" | Committed `cluster/R3_s55.yaml` with `priorityClassName: high` (the pilot's class), 60 h windows; its own requirement and test; the record carries the orchestration block and the file's sha256; the pilot's file is stated as never committed. | spec "Cluster workflow for the R3 run", "Study records and pins"; design D2 "R3 on the cluster"; tasks 2.5 |
| D-B2 | docs: "The C5 reference CSVs are not located. … Add a task before PR 1 that confirms the four CSVs exist and match `force_csv_sha256`" | Located on the share and hash-checked (all four match, 2026-12-10); location in the design and pre-registration; re-checked before PR 1a. | design D4 C5; tasks 1.1, 2.8 |
| G-B1 | git: "PR 1 holds tasks 1–7 … unreviewable and not bisectable. … PR 1a / PR 1b / PR 1c" | Split as proposed (four PRs, 1a–1d, after round 3). | proposal Delivery; tasks section headings |

## Important

| # | finding | how addressed | where |
|---|---|---|---|
| M-I1 | "s35 borrows s55's K … underestimates s35's ε\* … K(b, c) = max(K, 3)" | `K_FLOOR_BORROWED` = 3 for a kinematics without its own `reference_3`. | spec "Per-beat error budget"; design D3 |
| M-I2 | "`box_inconclusive` is the expected outcome … report … the latest beat through which `holds` would apply" | User decision: gate through N\*; report the verdict through 16 beats and the last `holds` beat; meaning of `box_inconclusive` for the regeneration pre-registered. | design D1, D3; spec "Study box verdict", "Study report…" |
| M-I3 | "R settling later than P (e.g. N\*_R = 13, N\*_P = 7) … the rule as written passes it … define 'settled' once" | Outcome 5 requires the far-field run settled with `N*_run` ≤ the production run's; "settled" defined via `decide_beat_count([v])`. | spec outcome row 5, "Study beats and admissibility"; design D3 |
| M-I4 | "'P settles, R does not' can come from R's late confinement … require that `R3_s55` does not settle" | The far-field run is `reference_3` where present; caveat for `s35`/`s45` stated and recorded. | spec outcome; design D3; spec "The study decision is recorded" |
| M-I5 | "covers 3 of the 27 corpus configurations, all at p30" | Scope stated in proposal, design and decision record. | proposal "Not in this change"; design "What the study will not establish" |
| S-1 | spec: protected-files freeze "has no deviation path … would otherwise block change 2" | Narrowed to files read, plus `protected_deviations.json` (user decision). | spec "Files the study reads are unchanged"; design D8 |
| S-2 | spec: split the overloaded requirements; give the cluster manifest a requirement | Split into beats, error budget, verdict, C5, flags, launch, records; R3 workflow requirement added. | spec headings |
| S-3 | spec: `not_needed` missing from the design; K-sensitivity under-specified | Both defined, with scenarios. | design D3 "Reported"; spec "Study report…", "Reported items" |
| S-4 | spec: state the noise-gate deviation; soften "only towards inconclusive" | Stated with the bound argument; the claim removed. | design D3 notes on the rule |
| S-5 | spec: rerun policy; "No breaking changes"; settling.py full path; "any existing deck" wording; outcome scenario as a table | Retry and window in D2; no-breaking line; full paths; protected scope rewritten; outcome table scenario. | design D2; proposal; spec |
| T-I1 | tests: synthetic table and literal scan can pass with run-name lookups or module aliases | Non-corpus names, three kinematics, module table raising on access; scan over every constant. | spec "A synthetic run table", "No configuration literals"; tasks 1.4, 3.5 |
| T-I2 | tests: K/ε\* non-finite and noise branches; stored K for fallbacks | Table with noise cases, NaN/inf, order of reasons; stored K null. | spec "K and ε\* known answers"; tasks 3.3 |
| T-I3 | tests: `max(nan, x)` order bug for s45 | Non-finite source gives +inf in either order. | spec "Per-beat error budget"; tasks 3.3 |
| T-I4 | tests: beat-16 departure must go through the verdict | `outcome` computes verdicts itself; departures at (16, c) and (1, c) on the verdict; range mutations. | spec "Study box verdict", outcome; tasks 3.4 |
| T-I5 | tests: distance argument order | Unequal peaks; swap mutations. | spec scenario; tasks 3.2 |
| T-I6 | tests: `start_commit` refusal missing; "first record" undefined; missing field | Added; "earliest `start_commit`"; missing-field refusal. | spec refusal table; tasks 5.2 |
| T-I7 | tests: `compute_dt_observations` drops the last step before its check | Whole-series check; NaN in the final step and a one-sample series are inadmissible; clamped step and 0.002 not flagged. | spec "Study noise and timestep flags"; design D6; tasks 4.3 |
| T-I8 | tests: skip-after-archive predicate can fail open | One tested predicate; `-rs` in verification. | spec "The active-change predicate"; tasks 2.6, verification |
| T-I9 | tests: cluster manifest untested | See D-B1. | tasks 2.5 |
| T-I10 | tests: protected set narrower than the requirement; LF of protected paths | Requirement rewritten to the read set; LF check added. | spec "Files the study reads are unchanged" |
| T-I11 | tests: CRLF on `run.log` and `Header` fixtures | `.gitattributes` rules. | tasks 1.1 |
| T-I12 | tests: ruff paths don't match CI | CI paths unchanged (the folder holds no Python); verification uses CI's commands. | proposal Impact; tasks verification |
| T-I13 | tests: report items lack definitions (K-sensitivity, peaks, adequacy, settled, probe) | Each defined with a scenario. | spec "Study report…", outcome table |
| T-I14 | tests: closure only direct; `pins.json` churn | Transitive, class and constant removals; `pins --write` after each fix. | spec "Pin closure…"; tasks 5.3, working rules |
| D-I1 | docs: DRY not real | Run table and normative values in the spec only; design keeps reasons and estimates; the proposal gives the question and scope. | design opening line |
| D-I2 | docs: #253 tense | "to be closed unmerged after PR 1c" (after PR 1d since round 3, G-B1). | proposal; design Context |
| D-I3 | docs: `docs/CHANGELOG.md` path; PR 2 entry | Fixed; PR 2 entry added. | proposal Impact; tasks 6.3, 8.3 |
| D-I4 | docs: future-work "#204 section" does not exist | Passages named by line. | proposal Impact; tasks 8.3 |
| D-I5 | docs: CI lint path | CI unchanged; stated. | proposal Impact |
| D-I6 | docs: project.md tree incomplete | Both entries and the `benchmarks/` line. | tasks 6.3 |
| D-I7 | docs: `cluster/argo/README.md:103` says 4 h | Fixed with a pointer to the R3 file. | tasks 2.5 |
| D-I8 | docs: Why unreadable to a newcomer; define "within 2%" | Rewritten; 2% defined. | proposal "Why" |
| D-I9 | docs: feasibility figures use a different K | Labelled, with the pilot's 1.68%/1.24%. | design D3 "Feasibility" |
| G-I1 | git: PR 0 test commits | Tests-first commit then fix, never pushed red alone. | tasks 0.3, working rules |
| G-I2 | git: `flapping_wing_decks` should read `STUDY_PATHS` | Done in PR 0. | tasks 0.3 |
| G-I3 | git: LF of delta files | `git ls-files --eol` check. | tasks 0.4 |
| G-I4 | git: decks and the table row in one commit; pins regenerated last | Both. | tasks 2.4, 6.5, working rules |

## Corrections from round 2

- R3 s/step: 5.32 is `R3_s55` (node36), 5.02 is `R3_val` (gpu-node8) (design D2).
- D(CONFIRM_s55, R) at beat 4 is 0.12–0.24%, not 0.08–0.24% (design D2).
- Solver steps are 37,648 / 32,000 / 27,827, the last of `s35` and `s55` clamped (design D2).
- Wake arrival for `s35` and `s45` added (design D2).

# Round 3 (2026-12-10): BLOCKED, every blocker mechanical

Reviewers as in round 2 (spec format, testing, documentation, commit plan, maths and physics; CI
and build skipped). Decisions on round 3 (2026-12-10): outcome row 5 compares the far-field `N*_run` with the global N\*; add `R2_s45`;
no R4, and say that `box_inconclusive` is expected if N\* ≥ 8.

Findings are stated by the mechanism the reviewer named, from the round-3 fix list recorded on
2026-12-10; the full reviewer reports are not committed. The IDs and the grouping by
reviewer are assigned here from that list. Spec headings are those of
`specs/production-box-settling/spec.md`.

## Blocking

| # | finding (mechanism) | how addressed | where |
|---|---|---|---|
| T-B1 | testing: `decks` recomputes the protected hashes, so a changed base deck plus `decks` passes the check. "`decks` copies `protected_files` from the committed manifest, never recomputes; separate `protected --init`" | As stated; scenario and mutation. | spec "Study decks differ…" (last paragraph, scenario "decks never recomputes protected hashes"), "Files the study reads are unchanged"; design D5 last bullet, D6 subcommands; tasks 2.2, 2.4 |
| G-B1 | git: pins and closure must start in the PR that builds them; split old PR 1b into analysis and launch/records/pins; old 1c becomes 1d; freeze starts at the pins PR's merge; runs need 1d | PR 1a (sections 1–2), 1b (3–4), 1c (5, pins), 1d (6). Verification: protected-files test from 1a, pins from 1c. #253 closes after 1d. | proposal Delivery; tasks headings, verification, 6.4–6.6, 7.1; design D8 |
| D-B1 | docs: "the lab's 125 class" is unverified | Verified `priorityClassName: high` with `argo get boundary-pilot-np-qlkgv`; the numeric value dropped (service account cannot list classes); `high` noted in `openspec/runai-dev-workflow.md`; `argo lint` and a server dry run before submit. | design D2 "R3 on the cluster"; proposal Impact; tasks 2.5, 7.4 |
| M-B1 | maths: rule 5 compared each far-field run with its own production `N*_run`; the case "P 7, R 8, N\* 10" was wrongly `box_assisted` | Compared with the global N\* (user decision). | spec outcome row 5 and scenario rows; design D1 (c) |

## Important

| # | finding (mechanism) | how addressed | where |
|---|---|---|---|
| M-I1 | `not_monotone` cells can give `departs` though R's error is unbounded there; `unmeasurable` keeps `departs` | `not_monotone` gives neither; scenarios for both kinds; mutation. | spec "Study box verdict"; design D3; tasks 3.4 |
| M-I2 | Feasibility: K = 3 for CF_mx/CF_mz by about beat 6, ρ = 1 by 7–8; ρ drops 0.12–0.43 per beat for `s55` | Rewritten; "`box_inconclusive` is the expected outcome if N\* ≥ 8" stated. | design D3 "Feasibility", D1; proposal "What changes"; Risks |
| M-I3 | "K_MIN adds margin" is wrong: K · d1 = d1 + d2 + d2/(ρ − 1); the triangle inequality covers d1 + d2; d2/(ρ − 1) is an assumption; floor 3 is exact for 1/L decay at 15/10 | Rewritten as stated. | design D3 "What K · d1 bounds", "Why the borrowed floor is 3" |
| M-I4 | `s35`'s fallback mixes its own d1 with `s55`'s d2; say so | Stated. | spec "Per-beat error budget"; design D3 |
| M-I5 | carry `decide_beat_count`'s reason per far-field run | Added to the carried fields. | spec "Pre-registered study outcome" |
| M-I6 | `evaluate_run` arguments; 8-beat cut | Stated (whole frame, f\* from deck, dt 5e-4, stop 16/f\*; cut `wingbeat < 8`, stop 8/f\*). | spec "Study beats and admissibility"; tasks 3.1, 6.1 |
| M-I7 | mutation in 3.4 should be `range(1, N*)` and `range(1, STUDY_BEATS + 1)` | Corrected. | tasks 3.4 |
| M-I8 | `s45` production wake arrival is 3.6–4.2; disk with `avg_pressure` about 125 GB; P hours underestimated (20 frames); `activeDeadlineSeconds` counts Pending | Corrected; disk recomputed to about 140 GB with `R2_s45` and the final checkpoint each run writes (the pilot's R3 left 4.3 GB). | design D2 wake table, Cost, Disk, R3; D7 |
| T-I1 | C5 status stored at record time (`passed`, `failed`, `reference_missing`, `reference_refused`); outcome row 1 reads it; probe judged by C5 only; CI report regeneration needs no `Z:` | As stated. | spec "C5 control", outcome row 1; design D4; tasks 4.2 |
| T-I2 | `D_noise` swap test cannot fail with equal peaks: use noise peak 3 | Changed. | spec "Distances over sixteen beats…"; tasks 3.2 |
| T-I3 | outcome row: departure at beat N\* = 9 → `box_departs` | Added; verdict scenario B = 9 / 8. | spec outcome scenario, "Box verdict"; tasks 3.4, 4.1 |
| T-I4 | a null K borrowed from R3's kinematics must stay null, not 3; test the `max(K or 0, 3)` mutant | Rule and scenario (ε\* 0.018). | spec "Per-beat error budget"; tasks 3.3 |
| T-I5 | literal scan: ban floats 0.85/1.15 only (not 1.0), strings containing run names or s35/s45/s55 except docstrings; positive control alias | As stated. | spec "No configuration literals"; tasks 1.4 |
| T-I6 | `docker/build-args.env` is protected but not LF-pinned (`w/crlf` on Windows) | `docker/build-args.env text eol=lf`. | proposal Impact; design D8; tasks 1.1 |
| T-I7 | R3 YAML test needs PyYAML, which is not installed | Line parser in the test. | design D6; tasks 2.5 |
| T-I8 | PR 2: committed records' pins equal code or a `deviations.json` entry; `pins --write` only before the freeze; ancestry injected (CI is shallow) | As stated; entries must match exactly. | spec "Study records and pins" (Freeze); tasks working rules, 5.4, 8.1 |
| T-I9 | refusals missing: deck not this run's, overrides ≠ declared, run not in table, duplicate record | Added to the refusal table. | spec "Study records and pins"; tasks 5.2 |
| T-I10 | null fields when N\* is null | Stated; scenario. | spec "Study box verdict", outcome; tasks 4.1 |
| T-I11 | correlation formula and a known answer | Defined; known answers 1, −1, null. | spec "Study report…", "Reported items" |
| T-I12 | 8-beat cut scenario | Added. | spec "Reported items"; tasks 6.1 |
| T-I13 | wake-front depth: store in the R records, or drop | Dropped: the report reads no plotfile; `D(R_s55, R3_s55)` reports R's late floor effect; the plotfiles on `Z:` keep it measurable. | spec "Study report…"; design D2 |
| T-I14 | exactly one `noise` row, with a `production` row of its kinematics; test zero | Refusal and scenario. | spec "Study run set"; tasks 1.3 |
| T-I15 | `deviations.json` path, empty file, schema, Impact | `examples/production_settling/deviations.json`, `[]`, entry fields defined. | spec "Study records and pins"; proposal Impact; tasks 5.4 |
| T-I16 | `DECISION.md` required statements need a test | Fixed headings; `decision --check` fails on a missing one. | spec "The study decision is recorded"; tasks 6.1 |
| T-I17 | K-sensitivity known answer d1 0.002, `D_P` 0.012 → `holds`/`holds`/`inconclusive` | Added. | spec "Reported items"; tasks 6.1 |
| S-I1 | NaN d2 with finite d1 slips through `error_budget`: ε\* +inf whenever K is null and any input is non-finite | Rule and known-answer row. | spec "Per-beat error budget"; design D3; tasks 3.3 |
| S-I2 | stale task numbers and spec headings in this file | Fixed in the round 1 and 2 tables (I14 → 6.1, 8.1; I18 → 2.6, 2.7, 9.1; I19 → 6.3, 8.3; beyond → 2.5, 7.4; spec headings). | this file |
| S-I3 | `_split_beats` has no 4-beat cap: step 3 is "keep the first `STUDY_BEATS` beats", and no study `split_beats` is needed | Corrected. | spec "Study beats and admissibility"; design D6 |
| S-I4 | design DRY: K table, outcome table, verdict bullets, reported list and protected list repeat the spec | Replaced by pointers; the design keeps the reasons. | design D3, D4, D8 |
| S-I5 | the image digest belongs in the spec | Added. | spec "Study run set" |
| S-I6 | the R3 pilot CSV is under `from_gh04/raw`: say why | It is the pilot's single raw root; the cluster copy (`runs/R3_s55/`) has the same sha256 (checked 2026-12-10). | design D4 |
| S-I7 | task 0.3 needs the negative `reference_x/` test and the delta scenario bullet | Added. | coordinate-convention delta scenario; tasks 0.3 |
| D-I1 | "Why 16 beats" should cite #192's "9–10 beats", not a derived 0.18% | Quoted with its locator. | design D2 |
| D-I2 | `docs/coordinate-convention.md` lines ~303 and ~312 become false with a production-box row | Reworded in task 2.4. | proposal Impact; tasks 2.4 |
| D-I3 | the constants test must find the spec after archive | One helper for both locations. | tasks 1.2, 9.1 |
| G-I1 | push each PR when its section is done; rebase `--onto` | Stated. | proposal Delivery; tasks working rules, 6.5 |
| G-I2 | issue comments after PR 2 merges | Stated. | proposal Delivery; tasks 8.4 |
| D-I4 | `docs/future-work.md` line 128 and `openspec/project.md` lines 27, 57 missing | Added. | proposal Impact; tasks 6.3, 8.3 |
| D-I5 | quota "about 8 GPUs" is a 2026-12-07 figure | Re-checked at launch. | design D2; tasks 7.4 |

## Corrections from round 3

- Run table: 12 rows (`R2_s45`); 11 decks; gh-04 about 54 h; parquet about 348,000 rows.
- Disk about 140 GB: includes `avg_pressure`, `R2_s45` and a final checkpoint per run, which the
  solver writes even with `amr.check_int = -1` (pilot `R3_s55`: plotfile 1.5 GB, checkpoint
  4.3 GB). Revised to 145–150 GB in round 4.

# Round 4 (2026-12-10): NEEDS REVISION, nothing blocking

Reviewers: 1 spec format (Sonnet), 2 testing (Opus), 4 documentation (Sonnet), 5 commit plan
(Sonnet), 6 maths and physics (Opus); 3 CI and build skipped (no workflow, Dockerfile, dependency
or packaging change). Every known answer, step count, cost, feasibility figure and wake time was
recomputed and verified. Decisions on round 4 (2026-12-10): `R2_s45`'s settling is judged on its
first 13 beats; the freeze stays at PR 1c's merge, and PR 1d changes no gated file; the
correlation leaves out beat 2 and normalises each beat.

Findings are stated by the mechanism the reviewer named. IDs: reviewer number, then a sequence.

## Decisions

| # | finding (mechanism) | how addressed | where |
|---|---|---|---|
| 6-I2 | "`R2_s45` is a gated far-field run, but its own floor is reached within the study (beats 13.6–15.6 of 16) … gate s45's far-field settling on an evaluation cut before arrival (≤ 13 beats)" | A settle-beats column in the run table, 13 for `R2_s45`, 16 otherwise; `evaluate_run` gets `wingbeat < S`, stop S/f\*; refusals for bad values; scenario; decision-record statement. | spec "Study run set", "Study beats and admissibility" (scenario "Settle beats below the study length"), "The study decision is recorded"; design D2 "Why `R2_s45` is judged on 13 beats"; tasks 1.4, 3.1 |
| 2-ord, 5-I3 | the freeze starts at PR 1c's merge but PR 1d is reviewed after it: "state that 1d touches only ungated code, with a test (pins unchanged across 1d)" | Freeze kept at 1c; 1d changes no gated file, shown by an empty `git diff` of `pins.json` and the gated files in its PR body, and enforced by the pins test; each PR reviewed before its own merge. | design D8; tasks working rules, section 6 header |
| 6-I1 | "The correlation metric cannot tell the boxes apart … compute Δ only for b ≥ 3, and drop rows with phase < `PHASE_START` … or normalise each beat's Δ by its RMS" | Both: b ≥ 3, phase ≥ `PHASE_START`, per-beat RMS normalisation; the reviewer's fixture (shared change in beats 2–3, opposite changes later → r ≤ 0) is a scenario; mutants named. | spec "Study report…" (correlation bullet), "Reported items"; design D3; tasks 6.1 |

## Important

| # | finding (mechanism) | how addressed | where |
|---|---|---|---|
| 1-1 | ε\* with a borrowed non-null K and a NaN own d1 is NaN, not +inf | +inf when d1 or `D_noise` is non-finite, whatever K; scenario. | spec "Per-beat error budget"; tasks 3.3 |
| 1-2 | a missing probe record has no stated outcome | No record means no C5 status, which is not `passed`; outcome row "no probe record → `control_failed`". | spec "Pre-registered study outcome" |
| 1-3 | tasks 6.4–6.5 are cross-PR process inside section 6 | Moved to the working rules. | tasks |
| 2-I1, 5-I8 | `outcome`'s inputs are undefined and depend on 1c's record schema; exact `N*_run` values need an injected evaluator | Per-run state defined in the spec and as a typed structure in 1b; evaluator injected, one end-to-end case; 1c feeds a record fixture through `outcome`. | spec "Pre-registered study outcome"; tasks 4.1, 5.2 |
| 2-I2 | row 5 has no equality case; mutants unnamed | "settled at exactly 10, N\* 10 → not `box_assisted`"; mutants (own production `N*_run`, `reference` as far-field, `>=`, precedence swaps). | spec outcome scenario; tasks 4.1 |
| 2-I3, 6-I3 | a constant borrowed K passes the only borrowed case | Borrowed K 11 → ε\* 0.033. | spec "K and ε\* known answers"; tasks 3.3 |
| 2-I4 | the fallback kind of a cell with mixed sources is untested | Scenario in both orders and in the verdict (D_P 0.04 → `inconclusive`); mutant. | spec "K and ε\*…", "Box verdict"; tasks 3.3 |
| 2-I5 | the probe's exact-equality flag has no negative case; C5 mutants unnamed | A 1-print-unit difference → `passed`, exact false; de-duplication and stop-time mutants in the scenario. | spec "C5 passes and fails"; tasks 4.2 |
| 2-I6 | nothing checks the protected set itself; `protected_deviations.json` wrong sha256 | The set equals the 16 listed paths; wrong old or new sha256 fails. | spec "Files the study reads are unchanged"; tasks 2.8 |
| 2-I7, 5-I2 | `docker/build-args.env` stays CRLF in existing Windows checkouts; `protected --init` could record a CRLF hash | Own first commit, explicit re-checkout step, `protected --init` refuses `\r`, test message names the step, PR body warns other worktrees. | spec "Files the study reads…"; design D8; tasks 1.1, 2.4, 2.8, 2.9 |
| 2-I8 | attribution, correlation and `D(R_s55, R3_s55)` are defined by run name in the report module, which the literal scan does not cover | Defined by role for the kinematics with the `reference_3` row; scan extended to the report module; synthetic-table case. | spec "No configuration literals", "Study report…", "Reported items"; tasks 1.5, 6.1 |
| 2-I9 | record-loader and timing raises, and parquet columns, are untested | Added to the scenarios. | spec "Inadmissible runs", "Report regenerates…"; tasks 3.1, 6.1 |
| 4-1 | the committed records directory is never named | `examples/production_settling/records/<run>.json`. | spec "Study records and pins"; proposal Impact; design D7; tasks 1.2, 8.1 |
| 4-2 | `PREREGISTRATION.md` copies rules that no test checks | It cites the rules by requirement name; the test covers constants and the run table. | design opening; tasks 1.2 |
| 4-3 | `.gitattributes` wording differs between proposal and tasks | One statement: LF for the example folder and `build-args.env`, `-text` for fixtures. | proposal Impact; tasks 1.1 |
| 4-4 | stale reconciliation references (I14, D-I2) | Fixed, plus I9 (reviewer 6) and the renumbering map at the top. | this file |
| 4-5 | the runai note and this file call `high` non-preemptible, which is not verified | "numeric value and preemptibility are not visible to `argo-user`"; not added to the class table. | proposal Impact; tasks 2.6; this file round 1 |
| 4-6 | `docs/future-work.md` citations: 265–271 stops short; 294–298 missing; 128 is a pointer | 265–273, 294–298 added, 128 named as the regenerated-corpus pointer. | proposal Impact; tasks 8.3 |
| 4-7 | tasks restate scenario values | Tasks name the scenarios instead. | tasks |
| 5-I1 | PR 0's folder and `STUDY_PATHS` edit cannot be separate green commits | Tests through `study=`; folder, `STUDY_PATHS` and `flapping_wing_decks` in one commit; `read=` injection (reviewer 2). | tasks 0.3 |
| 5-I4 | parallel PRs appending to the deviation files conflict; chaining unspecified | One entry per line, sorted by path; a later entry's old sha256 is the previous new one; tested. | spec "Study records and pins", "Files the study reads…"; tasks 5.4 |
| 5-I5 | a MODIFIED delta replaces the whole requirement, so a second change archiving later can drop a row | Pre-archive diff against the live requirement; PR 0 merged early and other authors told. | design D8; tasks 0.5, 9.1 |
| 5-I6 | a change to a protected code file needs both deviation files; rollback unwritten | Both required and tested; rollback paragraph. | spec "Study records and pins"; design D8; tasks 5.4 |
| 5-I7 | PR 1a is large | Own commits for `.gitattributes`, the workflow file, and the unrelated docs edits. | tasks 1.1, 2.5, 2.6 |
| 6-disk | disk about 3–8% low | 145–150 GB. | proposal; design D2, D7 |

## Suggestions taken

- `n_compared` stated as the reference's rows after de-duplication and the clamped drop (6,956 for
  `CONFIRM_s55`) (6).
- Feasibility names the extrapolated rate, and that the gate turns `inconclusive` before ρ = 1
  (6); the borrowed floor has no margin at 1/L; the mixed fallback affects only reported values;
  the box steps are unequal; the wake crossing at beat 4 is an estimate (6).
- `regenerate` actions defined; the last `holds` beat is 0 when beat 1 fails (1, 2).
- The Freeze text says the pins test is the enforcement; `pins.json` records `python_minor` (1,
  2).
- Verdict scenario states the other cells' values; a measured K of 11 near ρ = 1 guards against a
  cap (2, 6). Reviewer 6's second value (D_P 0.0075 → `inconclusive`) was wrong:
  0.0075 + 0.0121 = 0.0196 ≤ 0.02 holds; 0.01 is used instead.
- A test fails when neither the change folder nor its archive exists; `git ls-files --eol` and a
  full `test_boundary_docs` run in every PR; `git check-attr` for LF; fixture generator LF and
  parquet compared parsed; asymmetric ancestry stub; launch tests with their own git identity (2,
  5).
- Design Context keeps the decisions that shape the design and points here for the rounds; neutral
  wording instead of quoted words (4).

## Not taken

- Moving every repeated figure (54 h, 41 h, 145–150 GB, "`settled` launches nothing") to one place
  (4): the proposal keeps them as the summary a reader needs, pointing to the design.
- Splitting "Study run set" into two requirements (1): it is long but coherent, and every part has
  a scenario.

# Round 5 (2026-12-10): re-check of round 4, nothing blocking

Reviewers: rules and tests (Opus) and cross-file consistency (Sonnet). Both confirmed every round-4
fix in place, nothing lost in the `tasks.md` rewrite, every new known answer, and the settle-beats
rule (`evaluate_run` on 13 beats can return `N*_run` up to 13, and the scenario works as written).

| # | finding (mechanism) | how addressed | where |
|---|---|---|---|
| R5-1 | the correlation fixture cannot kill "beat 2 included" (r −0.73 vs −0.86); the `PHASE_START` filter is untested | Shared change in beat 2 only, opposite in 3–16 → r = −1 (about −0.87 with beat 2); a phase-filter case; mutants named. | spec "Reported items"; tasks 6.1 |
| R5-2 | the deviation chain is not anchored at its first entry | First old sha256 = anchor (`pins.json`, the record's pin, the manifest's protected value); scenario. | spec "Study records and pins", "Files the study reads are unchanged"; tasks 5.4 |
| R5-3 | "mixed pins" refuses records across a deviation, against design D8's rollback | Pins differing along a chain are accepted; scenario both ways. | spec refusal table and "Record refusals"; design D8 |
| R5-4 | a refused probe record storing `passed` still counts | A refused record has no C5 status; two outcome rows. | spec "Pre-registered study outcome" |
| R5-5 | the settle-beats refusal is tested on a `production` row only | `R2_s55` (not far-field) refused, 5 and 16 accepted; "far-field run" defined at first use; role-only mutant. | spec "Study run set"; tasks 1.4 |
| R5-6 | "one entry per line, sorted" is claimed tested but is not | The checks refuse another layout; scenario; mutant. | spec "Study records and pins"; tasks 5.4 |
| R5-7 | "re-check the non-preemptible quota" presumes `high`'s preemptibility | Reworded. | tasks 7.4 |
| R5-8 | suggestions: mixed-kind cell only by injection; +inf `D_P`; K-sensitivity NaN order; `evaluate_run` beats for `R2_s45`; large-N\* wording reversed; CRLF refusal test before `protected --init`; both-files rule is per pinned definition; Impact records path; D8 pointer to the pins test; PR 1a bullet; "from PR 1c"; I17 mapping | All taken. | spec; design D2, D8; proposal; tasks 2.2, working rules; this file |

## Shared section wording with change 2

The change-2 session (`add-mosquito-reference-point`) sent the maintainer-approved wording for the
shared `## Boundary model` section of `docs/coordinate-convention.md`: decided-box rows are marked
"(decided box)" in one table, and five sentences that become false once such a row exists are
reworded; whichever change merges first makes the rewordings. Applied in task 2.4 (row and the
five rewordings, verbatim), design D8 and proposal Impact. The reference decks get no row.

## Approval

The user approved the proposal on 2026-12-10, after round 5.

## PR 0 review (2026-12-11)

`/review-pr` on PR 0 (five reviewers): nothing blocking. Changes made:

| # | finding | how addressed | where |
|---|---|---|---|
| P1 | Nothing checks which decks go under `reference/`, which is exempt from the deck rule and the table test; a production deck placed there passes silently. | The decks under `reference/` must be exactly the `reference*` rows, those under `decks/` exactly the `production` and `noise` rows; `decks --check` refuses otherwise. Mutant: one `production` deck rendered into `reference/`. | spec "Study decks differ from their base only in declared keys" and scenario "Decks are in their directory"; task 2.2 |
| P2 | "Study decks need no row of the table" is tested but stated in no requirement. | One sentence after list 2, and a scenario bullet for the table test. | coordinate-convention delta, list 2 and scenario |
| P3 | The approval is not in the committed record. | Tasks 0.1 and 0.2 ticked; the Approval section above. | `tasks.md`; this file |
| P4 | `-text` in the per-PR line-ending check does not prove LF. | The check also requires no `\r` in those folders. | `tasks.md` verification list |
| P5 | Nothing checks free space for R3's outputs on the cluster. | Added to task 7.4. | `tasks.md` 7.4 |
| P6 | Re-review of the P1 fix: the exemption covers any depth under `reference/`, but a placement check that reads only the top level (as the pilot's does) misses `reference/sub/`. | The rule says "at any depth"; the scenario adds a `reference/sub/` case; task 2.2 adds the top-level-only mutant. | spec "Study decks differ from their base only in declared keys"; task 2.2 |
| P7 | Re-review of the P2 fix: "checked by that study's own tooling" is not true for the whole of `examples/boundary_pilot/`. | The sentence now names only `examples/production_settling/reference/` and its `decks --check`. | coordinate-convention delta, after list 2 |

A pre-existing difference (the table test finds decks by `particle_inputs.hinge_y`, the deck rule by
`particle_inputs.geometry_type = 4`) is left to a follow-up issue.

## PR 1a changes to the approved spec (2026-12-11)

| # | change | why | where |
|---|---|---|---|
| S1 | "an A40 GPU" became "one GPU and no node selector". | The node labels cannot be read with the `argo-user` service account; every GPU of the lab's Run:ai cluster is an A40 (user, 2026-12-11); the pilot's R3 ran this way. Made in its own commit before the workflow file. | spec "Cluster workflow for the R3 run"; design D2 "Why no node selector"; task 2.5 |
| S2 | The retry `maxDuration` is `R3_RETRY_HOURS` = 18 h, no longer equal to the 60 h deadline (PR 1a `/review-pr`, option (a), user decision 2026-12-11). | Argo checks `maxDuration` only before a retry; with no checkpoints a retry started after about hour 19 cannot finish and would hold a non-preemptible A40 to hour 60. | spec "Cluster workflow for the R3 run" and constants table; design D2 "Why an 18 h retry window"; tasks 1.3, 2.5 |
| S3 | The run-table refusal list names the refusals added after the PR 1a review (run names, case-insensitive duplicates, role boxes, frames, probe rows and overrides) and the one role selector. | The code refused them; the spec, which is the authority, did not say so. | spec "Study run set" |

## PR 1b split (2026-12-11)

| # | change | why | where |
|---|---|---|---|
| S4 | PR 1b became PR 1b-i (section 3) and PR 1b-ii (section 4). | Review size: together about 2,400 lines of rule and outcome code and tests (user decision, 2026-12-11). | `proposal.md` PR list; `tasks.md` section headings |
| S5 | The parts of sections 3–4 that need later PRs are tested on functions: the record loader and timing check are arguments of the run builder (3.1); C5 returns its status for `record` to store in PR 1c (4.2, 5.2); the flag functions are tested in 4.3 and the built report's flags in 6.1. | Records come in PR 1c and the report in PR 1d; no scenario bullet goes untested (user decision, 2026-12-11). | `tasks.md` 3.1, 4.2, 4.3, 6.1 |

## PR 1b-i `/review-pr` (2026-12-11)

Five reviewers, verdict COMMENT, no blocking finding. The user decided items 1–4 below (2026-12-11).

| # | finding | resolution | where |
|---|---|---|---|
| S6 | A table with a `reference_2` kinematics but no `reference` row passed the table checks, then crashed the distances (d1 needs R). | Refused: a new entry in the refusal list and in the malformed-table scenario. | spec "Study run set"; `run_table_problems` |
| S7 | A table without a `reference_3` row had every cell labelled `unmeasurable`, a reason the design defines by the ladder converging below the noise; the choice (d2 = +inf) was recorded only in the PR body. | Such tables are still accepted (run sets are data for later studies). Every cell gets reason `no_reference_3`, K null, ε\* +inf, an `unmeasurable`-kind fallback, so it can only be `inconclusive`. | spec "Per-beat error budget"; `NO_REFERENCE_3_CELL` |
| S8 | One missing or inadmissible run made the distances raise, so the report (PR 1d) would get no distances, though its spec wants them with R3 attribution `unattributed`. | A distance that needs an unusable run is +inf in every cell, and the run is listed with its reason (`Distances.unusable`). The outcome is unchanged: rule 2 already gives `inadmissible`. | spec "Per-beat error budget"; `study_distances` |
| S9 | `build_run`'s catch-all (required by the spec) also turned code bugs and `MemoryError` into "inadmissible", and the reason dropped the exception type. | The reason is `<step>: <exception type>: <message>`; `MemoryError` propagates. A timing check that returns a value counts as failed (several project checks return their problems), and f\* must be a finite positive number at its own step. PR 1c adds a test that a real fixture record comes out admissible, so a loader bug cannot pass as "inadmissible". | spec "Study beats and admissibility"; `build_run` |
| S10 | The API was shaped for section 3 only: the loaded record (and its C5 status) was dropped, `is_settled` lost the `Decision`'s reason, and `StudyRun` accepted inconsistent states. | `StudyRun.record` is kept on every path after loading; `settle_decision` returns the `Decision`; `StudyRun` refuses an admissible run with a reason or without 16 beats, and an inadmissible run without a reason or with beats; `settle_verdict` refuses a beat count outside 1–16. | `production_settling.py` |
| S11 | `Cell`'s docstring said "`k` None means a fallback cell", but a kinematics without a reference_2 run has no K and is a fallback only when a source is; a borrowed K could be the int 3 and was reported with the source's reason alone; `box_verdicts` dropped `thresholds`; distances or cells from another table gave a bare `KeyError`. | Docstring: `fallback` marks a fallback cell. K is always a float, and `Cell.borrowed` flags a borrowed K. `box_verdicts` passes `thresholds` through. `error_cells` and `box_verdicts` refuse distances or cells that do not match the table. Tests added for `through = 1` and the synthetic table's verdicts. | `production_settling.py` |

Left for later PRs: exception text with absolute paths could reach the report (PR 1c/1d sanitise it or store the step and type apart); N\* must reach `box_verdict` as a Python `int`, since `np.int64` is refused (PR 1b-ii pins this); the mutant that swaps d2's two arguments is equivalent on aligned phase grids.

## Re-review of the PR 1b-i fixes (2026-12-11)

Each fix was reproduced at the pre-fix commit and again after the fix, by an independent reviewer. S6, S9, S10 and S11 are confirmed. The re-review found three gaps in S7, S8 and S11, now fixed and tested.

| # | finding | resolution | where |
|---|---|---|---|
| S12 | S8: when the reference_3 kinematics' R run was unusable, its R3 run was never looked up, so it was missing from `Distances.unusable`. | The R3, R2 and R runs are all looked up before d2 is decided. | `study_distances` |
| S13 | S7: a production kinematics without a reference_2 row got reason `largest_of_others` in a table without a reference_3 row. The spec says every cell of every kinematics gets `no_reference_3`. | That kinematics also gets the `no_reference_3` cell. The test asserts the reason. | `error_cells` |
| S14 | S11: `borrowed` was set even when there was no K to borrow (a null K, or no reference_3 row). | `borrowed` only when a K was borrowed. | `borrowed_cell` |

Accepted as they are (fail-closed, or for later PRs):
- f\* given as a numpy scalar other than `float64` is refused. `read_f_star` returns a Python `float`.
- A timing helper that returns a problem list or a dict fails every run. This is the spec's rule, so PR 1c wraps such helpers, and its fixture test catches a missed wrap.
- `StudyRun` does not type-check `admissible` or check the verdict against admissibility. Only `build_run` and tests construct it.
- `_check_distances` compares the kinematics only, so half-filled cell dicts still raise `KeyError`. Distances come only from `study_distances`.
- An empty exception message leaves a trailing space in the reason.

## PR 1b-ii implementation notes (2026-12-14)

Choices the spec leaves open, made conservatively. These notes change no spec text; the review below changed "C5 control" (S16).
- **Per-run state:** `RunState` holds the run's `StudyRun` (admissible or not with the reason, beats, settle-beats `RunVerdict` from `build_run`'s evaluator, the loaded record) and the C5 status stored in its record. A run absent from the mapping is missing. The stored status is read only when the record loaded (`StudyRun.record` is not `None`), so a refused record that stores `passed` cannot pass row 1.
- **What the outcome carries for a missing run:** the decision is `None` when a production run has no verdict. `N*_run` is `None` for a run without a verdict, and otherwise the verdict's `n_star`, as the spec defines it, even for a run whose own decision is `stop` (S17). A far-field run without a verdict counts as not settled (row 5).
- **N\* as an int:** `outcome` converts N\* with `int()` before `box_verdict`, which refuses numpy integers (from the PR 1b-i notes).
- **Noise flag constant:** the spec's `0.1 · τ_c` is the named constant `NOISE_FLAG_FRACTION`. It is not pre-registered, because a flag never changes the outcome. A non-finite D_noise is flagged.
- **C5 detail:** the detail names the run and file names, never a directory (S16).

## PR 1b-ii `/review-pr` (2026-12-14)

Five reviewers, verdict COMMENT. One finding was raised as blocking (S15). The user decided S15–S17 and the C5 exceptions (2026-12-14).

| # | finding | resolution | where |
|---|---|---|---|
| S15 | `run.log` parsing dropped any line whose TIME is not finite. The solver adds dt to the time before printing, so a diverged step prints a non-finite TIME on its line and every later one. A NaN dt then vanished and the run passed the dt check. The study's fixtures, like the existing ones, printed a finite TIME on the NaN step. | The shared `metadata_capture._STEP_DT_RE` reads nan/inf in TIME too (user decision: widen the shared regex). Its own test-first commit, with tests in `test_metadata_capture.py`. The study's fixture prints TIME as the solver does. The change only adds lines that used to be dropped, so it can only make a run fail that used to pass. | `metadata_capture.py`; `tests/test_metadata_capture.py` |
| S16 | `C5Result.max_print_units` could be inf or NaN (refused by the JSON writers), could be non-zero with `n_compared = 0`, and could read 1e5 on a passed C5 near a zero reference (where the pass rule's 1e-9 column floor sets the tolerance). The detail could carry the run CSV's absolute path. The reference was hashed and parsed from two reads. | Both maxima are computed only when the comparison reached the values, and are null when not finite. A new `max_tolerance_fraction` (the pass rule's own measure, at most 1 exactly on a pass) is stored with them (user decision). The detail names files only. The hashed bytes are the parsed bytes. | spec "C5 control"; `c5_control` |
| S17 | `StudyOutcome.n_star_run`'s docstring and the implementation note said null for a run that did not settle, but the code stores the verdict's `n_star` (the spec's definition). | Follow the spec (user decision). The docstring and the note now say so, and a test pins it with a noisy far-field run. | `StudyOutcome`; implementation notes |
| S18 | A missing, empty or garbled run CSV makes `c5_control` raise, and `FileNotFoundError` carries the path. The docstring listed only `ValueError`. | Documented in Raises (user decision). Without a readable run CSV there is no record, so `record` (PR 1c) refuses the run before C5. | `c5_control` |
| S19 | The noise flag was not tested through `outcome`, the swapped-stop test bypassed `c5_control`, the "records alone" test could not detect a read, a mis-keyed `states` mapping silently swapped runs, and the test cache held about 170 MB for the session. | The tests assert the outcome is unchanged when every flag function raises, inject the swap into `c5_control`, and refuse every CSV read. `outcome` refuses a state filed under another run's name. The cache is cleared at module end. | tests; `outcome` |

Left for later PRs:
- `outcome` recomputes the distances that PR 1d's report also needs (about 0.5 s). PR 1d may pass them in.
- `C5Result.detail` quotes `compare_force_csv`'s numbers with numpy's repr (`np.float64(...)`). PR 1c stores the structured fields, which do not depend on it.
- PR 1c's loader takes each `RunState.c5_status` from the record it loaded and nowhere else.

Re-review of the S15–S19 fixes (2026-12-14): an independent reviewer reproduced each problem at the pre-fix head and confirmed every fix. It found one gap in S16 and some missing documentation, fixed and tested:

| # | finding | resolution | where |
|---|---|---|---|
| S20 | C5's numbers were taken over `n_compared` steps, which counts a row before step 0. A probe with such a row on both sides was judged on steps −1–399 but measured on −1–400, so it passed with a tolerance fraction above 1. Also: `outcome`'s Raises omitted the mislabelled-state `ValueError`, and `c5_control`'s omitted `compare_force_csv`'s alignment error. Two survivors had no test: the hashed bytes are the parsed bytes, and the path spellings. | The numbers cover exactly the steps the comparison judged: those below its declared count (`PROBE_STEPS`, or the kept reference rows). Both Raises sections are completed, and tests pin the hashed bytes and the str, posix and relative path spellings. | `c5_control`, `_differences`; `outcome` |

A second re-review (2026-12-14) reproduced S20 at the pre-fix code and at the first fix, which had also dropped rows before step 0 and so let a probe whose row −1 differs fail with a tolerance fraction of 0. It confirmed both fixes and found nothing blocking. Its findings, fixed in documentation only:

| # | finding | resolution | where |
|---|---|---|---|
| S21 | S20's text named the wrong steps and the wrong function. `_differences`' docstring said each side holds every step below `n` exactly once, which a row before step 0 contradicts: a run's step −1 can pair with the reference's step −2. `c5_control`'s Raises gave the rarer cause of the alignment error and left out `compare_force_csv`'s `IndexError` for a one-row reference. | S20 corrected. The docstring says the rows are paired by position after sorting by step, as in `compare_force_csv`. The Raises section names the length mismatch and the `IndexError`. | `_differences`, `c5_control` |

Left for later: `compare_force_csv` reads the run CSV and `c5_control` reads it again for the numbers, so a file changed between the reads would be judged and measured on different bytes. The reference avoids this by parsing the bytes it hashed; `compare_force_csv` takes only a path and `settling.py` is gated by #192. PR 1c's record hashes the run CSV; it should check that hash against the bytes C5 read.

## PR 1c decisions (2026-12-14)

The user decided S22 and S23 (2026-12-14). S24 closes the two items left open by PR 1b-ii.

| # | question | decision | where |
|---|---|---|---|
| S22 | The spec anchored every chain at its first entry, and for the "changed code" refusal it named the record's own pin as the anchor. Read literally, a run recorded after a first fix (its pin is that fix's new sha256) is refused as soon as a second fix is added. | A record's chain is the part that starts at the entry whose old sha256 is its pin. The pins test still checks the whole chain from `pins.json`. "Mixed pins" uses the same rule. A record whose pin is no entry's old sha256 is accepted only when its pin equals the value it is compared with. | spec "Study records and pins" (sentence and scenario bullet) |
| S23 | "Each record SHALL hold the dt observations of its `run.log`": the whole series or a summary? | A summary: `compute_dt_observations`' fields, the number of steps, and `dt_problem` (the reason `check_dt_series` refused the series). The fields are null exactly when `dt_problem` is set. The loader's timing check raises with `dt_problem`. | `production_settling_report` record fields |
| S24 | PR 1b-ii left two items for PR 1c. `c5_control` raises on a missing or garbled run CSV. It also reads the run CSV twice (S21), so a file changed between the two reads would be judged on one set of bytes and measured on another. | `record` reads the run CSV once and hashes those bytes. It refuses the run, naming it, when the bytes do not parse as a force CSV. C5 then runs on a private copy of exactly those bytes, so both of C5's reads see the hashed bytes. | `production_settling_report.build_record` |

Implementation notes (2026-12-14). The code goes beyond the spec text in these places; the spec now says so.

| # | gap | resolution | where |
|---|---|---|---|
| S25 | `canonical_json` refuses dataclass constants (`BOXES`, `DEFAULT_THRESHOLDS`), so the pinned constants could not be hashed as written. | A pinned constant is hashed as canonical JSON with each dataclass written as its qualified name and its fields; a test checks that a changed field changes the hash. | `production_settling_report.constant_hash`; spec "Study records and pins" (pins bullet) |
| S26 | C5 and the loader turn a force CSV into coefficients with `boundary_pilot:coefficient_frame`, which the gated module does not call, so the closure alone left it unpinned. | `coefficient_frame` and its dependencies are added to the pin tuples, and a test checks it stays pinned. | `production_settling.PINNED_*`; spec pins bullet |
| S27 | The pilot's `record` defaulted the IAMReX label to `docker/build-args.env`, which makes the "IAMReX" refusal compare the file with itself. | `--iamrex-label` is required; the label is the image's, given by the operator, never read from the tree. | `build_record`, `scripts/production_settling.py record`; spec refusal table |
| S28 | The spec's refusal table had no row for a record filed under another run's name, or for provenance whose HEAD is not the start commit or not on `origin/main`; "unknown run" did not say that role and kinematics must match; "GPU" did not cover a host that differs from the row's. | Two rows added ("name", "provenance"), and the "unknown run" and "GPU" rows say what the code checks. | spec refusal table |
| S29 | The spec did not say what happens when the checks refuse `deviations.json` itself. | No difference is accepted, and each "changed code" and "mixed pins" reason names why the file was refused. | `record_problems`; spec "Study records and pins" |

## PR 1c review (2026-12-14)

The pre-push review (five reviewers) asked for changes. The user decided S30 to S33 (2026-12-14).

| # | finding | resolution | where |
|---|---|---|---|
| S30 | The record hashed the study deck from the repository tree, so "wrong deck" could not fire, and a stale deck copied to the run's host would pass. | The deck the command names SHALL be in the run directory under its file name; the record hashes that copy, and "wrong deck" compares it with the manifest. A cluster run's `run_metadata.json` SHALL hold the deck's sha256. | `build_record`; spec "Study records and pins" |
| S31 | After the freeze a deviation entry needed two 64-hex values, so a definition the closure check requires after a fix (or one no longer pinned) could never be accepted. | In `deviations.json` an old sha256 may be null (newly pinned) and a new one null (no longer pinned), not both. `protected_deviations.json` keeps 64-hex values. | `production_settling.parse_deviations` (gated); spec |
| S32 | `read_dt_series_from_run_log` decides `dt_problem`, and so admissibility, but was neither pinned nor protected. | Pinned, with what it uses. | `production_settling.PINNED_*` |
| S33 | The decks read `wing.vertex` from the run directory, and the record did not hash it. | The record holds its sha256; a new "geometry" refusal compares it with the manifest's `wing_vertex`. | `build_record`, `record_problems`; spec refusal table |
| S34 | A garbled run CSV (a non-numeric field, a line cut short, no row) passed `_read_force_csv`, so C5 raised on it or a record was accepted. | Refused, naming the run and the file, before C5: every field a number (`nan` is one), every line as many fields as the header, a final newline, at least one row. | `_read_force_csv` |
| S35 | The pins, C5 and the dt summary come from the imported `mosquito_cfd`, and `gated_sha256` from `--repo-root`; another checkout's venv would mix them silently. | `record`, `pins` and the record checks refuse unless every pinned module is imported from the checkout's `src`. | `current_pins` |
| S36 | `run.log` was read three times (parse, dt series, hash). | Read once; the dt series is read from a private copy of the hashed bytes, as for the CSV (S24). | `build_record` |
| S37 | Several inputs raised a traceback instead of a refusal: a renamed pinned definition, a pin value that is not a sha256, a record that is not an object, `launch.json` without `start_commit`, `run_metadata.json` that is not an object or whose command is not a list of strings, a pilot record without `force_csv_sha256`. | Each is refused naming the reason; field checks cover the values inside the pin, header, command and override fields. | `record_field_problems`, `build_record`, `dependency_hashes` |
| S38 | The C5 block did not name its reference, and nothing checked its status against its numbers. | The block holds `reference_sha256`; a `passed` or `failed` status that disagrees with `max_tolerance_fraction` (at most 1 exactly when C5 passes) is a field problem. | `record_field_problems` |
| S39 | The loader dropped the reasons of a record whose `run` field is not a string (it counted as missing). | Such a record is grouped by its file name, so its run is inadmissible with the reasons. | `run_states` |
| S40 | `check_dt_series`' docstring said the timing check reads the record's series; under S23 the record holds no series. | Docstring corrected before the freeze. | `production_settling.check_dt_series` |

Also: the closure check parses each module once per call; the deviation-file refusal tests assert their reasons; "unknown run" is tested with a changed role and kinematics. Seven tests first appeared in feat commits (`66af8e0`, `1817bbb`) rather than red test commits; test fixes in this round are `test:` commits. Left as is: the image digest and IAMReX label are given by the operator (the section 7 runbook pastes `docker image inspect`); a run with no `Run time` line still gets a record (a crashed run's record shows it inadmissible).

A re-review of the fix (2026-12-14) reproduced S30 to S39 before and after it, and found:

| # | finding | resolution | where |
|---|---|---|---|
| S41 | A cluster `run_metadata.json` with `deck_sha256` null was accepted (`run_one_config` writes null when the deck path did not exist). The R3 workflow runs the repository deck and puts no copy in the run directory, so S30's copy rule would refuse every real cluster run; on gh-04 the command named the repository mount, not a run-directory copy. Also: an empty CSV field read as NaN, and C5 could still raise a `ValueError` (an extra row before step 0). | A cluster record takes the deck sha256 its `run_metadata.json` holds, which must be a sha256; an `a5000` record hashes the deck copy in the run directory, and task 7.3 runs the solver on that copy. Only `nan` tokens are read as NaN. A C5 `ValueError` is refused like its `IndexError` and `KeyError`. | `build_record`, `_command`, `_read_force_csv`, `_c5_block`; spec; tasks 7.3 |

Left as is: a trailing blank line in a run CSV is refused (IAMReX does not write one), and a record missing a pinned key passes once a `None -> X` entry exists for that key (only a hand-edited record could do this).

## PR 1d decisions (2026-12-14)

The user decided S42 to S44 (2026-12-14) before the tests were written.

| # | question | decision | where |
|---|---|---|---|
| S42 | The fixture for "Report regenerates and matches hand-computed values" needs a committed coefficient table. `settling._split_beats` needs at least 95% of 1/(f\*·dt) rows per beat, so 16 beats at the real f\* are about 348,000 rows (about 20 MB), as large as the real table. | The report takes each run's f\* as an argument, read from the base deck by default (as the record loader already does). The fixture gives f\* = 10 for every run: 200 rows per beat, about 35,000 rows. At 100 rows per beat a sine's jitter floor exceeds `MAX_NOISE` and every run would `stop`. | spec "Study report and data products are reproducible" (sentence and scenario) |
| S43 | The attribution reads "`not_needed` when P is settled; otherwise `box` when R3 is settled", which gives `box` for an inadmissible P. | `unattributed` when P or R3 is missing or inadmissible: with no admissible P there is no drift to attribute. The outcome is unaffected (row 2). | spec attribution bullet and "Reported items" |
| S44 | `DECISION.md` is written in PR 2. Nothing stopped it from carrying a required heading with no statement. | `decision` writes a template (block, then each heading with a prompt in an HTML comment) when the file does not exist, and otherwise rewrites only the block. `decision --check` also fails, naming the heading, on a section with nothing but whitespace and HTML comments. | spec "The study decision is recorded" (requirement and scenario) |
| S45 | The literal scan (task 1.5) now covers `production_settling_report.py`, and the required headings name kinematics and runs ("the `s55` attribution", "borrowed by `s35` and `s45`", `R2_s45`'s 13 beats). | The headings are still fixed in the decision tooling, but `decision_headings(table)` builds the names from the run table by role (`reference_3`'s kinematics, the borrowers, each borrower's far-field run, the short `reference_2` runs), so the module holds no run or kinematics literal. Found in implementation, 2026-12-14. | `production_settling_report.decision_headings` |
| S46 | /review-pr (2026-12-15): Δ(b, c) kept only beat b's rows with phase ≥ `PHASE_START`, but beat b − 1 and R3 were interpolated from all their rows, periodic in phase. With beats sampled at different phases, a row below `PHASE_START` entered through the interpolation weights at the cut and through the wrap at phase 1 (a spike only in R3's rows below 0.05 moved r from 0.99998 to 0.50). | The user chose to interpolate only from rows with phase ≥ `PHASE_START`, linear and not periodic, so no row below it enters r. The test uses offset phase grids. | spec correlation bullet and "Reported items" |
| S47 | /review-pr: nothing in `production_report.json` tied the outcome to a table or a set of records. | The user chose to add an `inputs` item: each record's sha256 (canonical JSON), each table run's `force_csv_sha256` and row count, and the sha256 of the table's data. | spec "Study report and data products are reproducible" |
| S48 | /review-pr: a table with no rows of a recorded run was accepted (the run became inadmissible without a refusal); a `--raw-dir` that does not exist checked nothing and exited 0; a configuration missing from #192's report read as unsettled. | Each is refused, naming the run, the directory or the configuration; `report --raw-dir` says how many CSVs it checked. | spec "Study report and data products are reproducible" |

## PR 2 decisions (2026-12-16 to 2026-12-18)

| # | question | decision | where |
|---|---|---|---|
| S49 | Argo's retry `maxDuration` (18 h) ended the running R3 retry at 18 h; the premise that Argo checks it only before a retry was false. | The user chose to rerun with the committed file changed only in `maxDuration` (60 h), and (2026-12-18) to set `R3_RETRY_HOURS` = 60 in the frozen module and `PREREGISTRATION.md`, each with a `deviations.json` entry. | design D2 "Why 60 h instead of 18 h"; spec "Cluster workflow for the R3 run" and constants table; `deviations.json` |
| S50 | `record` hashes the launch checkout's workflow file, so the R3 record holds the 18 h file's sha256; committing the 60 h file would refuse the record as "workflow". | The user chose option A (2026-12-18): the "workflow" refusal follows a `deviations.json` chain for the workflow file (18 h file → the file that ran → comment corrections), and the pins test checks such a chain ends at the committed file. Keeping the 18 h file (option B) was rejected. | design D2 "Why the workflow file has a deviation chain"; spec "Study records and pins"; `record_problems`, `workflow_chain_problems` |
| S51 | `R3_s55`'s CSV was only under `runs/R3_s55/` on the share, so `report --raw-dir .../raw` refused. | The user allowed copying the CSV to `raw/R3_s55/` (sha256 checked, 2026-12-18); nothing was moved or deleted. | task 7.4 note |

## PR 2 review (2026-12-18)

/review-pr (5 reviewers, branch mode): no blocking finding in the code; two factual errors in
the results text.

| # | finding | fix | where |
|---|---|---|---|
| S52 | The workflow refusal used `chain_ends_at` alone, so `report` accepted a workflow chain through a null sha256 or after an unlinked entry that only the pins test refused; a missing workflow file read "the committed none"; the refused-file suffix and the missing-file branch had no test. | One rule, `workflow_chain_problem` (no null, linked, ends at the committed file, naming the failing cause), used by the report and the pins check; a missing file has its own message; tests for each, 8/8 mutants killed. | `record_problems`, `workflow_chain_problem(s)` |
| S53 | The `deviations.json` entries named PR #289, already used by another PR. | Set to #290, to be checked when PR 2 is opened. | `deviations.json` |
| S54 | `DECISION.md` said `s35` and `s45` use their own `D_noise`; there is one `D_noise`, `C3_s55` against `P_s55`, applied to every kinematics. | Corrected, and added to the Limits. | `DECISION.md` |
| S55 | The drift text ("not only a box effect") went beyond the pre-registered `unattributed`; the 16-beat "within 2%" depended on K without saying so; the post-freeze deviation was not in `DECISION.md`. | The drift is stated as observations consistent with, not showing, a drift the box does not cause; the 16-beat K = 1.6/3/6 values are given (computed by hand from the report, not a report field); a Limits bullet names the deviation. Same qualifiers in `docs/future-work.md`, `docs/coordinate-convention.md`, `docs/CHANGELOG.md`. | `DECISION.md`, docs |
| S56 | The figure test checked only that the files exist; the results test said CI clones shallow (it does not) and overstated the ancestry stub; `_binary_files` could misread a quoted path. | The sidecars are compared with the report; a real-git test of the start commits (skipped on a shallow clone); `git check-attr -z`. | `tests/test_production_settling_results.py`, `_decks.py` |

Left as suggestions: `record` hashing the launch checkout's workflow file rather than the
submitted one (a `--workflow-file` option belongs to a later change); the figure's last panel
reusing the second colour; a comment in `R3_s55.yaml` that `maxDuration` is now inert (it would
add a third chain link for a comment).
