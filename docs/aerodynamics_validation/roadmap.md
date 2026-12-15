# Aerodynamics validation — program roadmap

Tier-by-tier program to turn the mosquito-CFD benchmarks from *"physically plausible after a
hand-applied correction factor"* into **validated aerodynamics** — forces that match canonical
literature **without** an ad-hoc scaling fudge, in a coordinate convention that matches insect
biomechanics. Authored with the `roadmap-driven-pipeline` skill and revised after an adversarial
roadmap-level review (reconciliation log at the bottom). Each tier = one just-in-time OpenSpec
change (some tiers decompose into a small set), oracle-graded, started from a written handoff prompt.

- **Sibling roadmap:** [`docs/force_surrogate/roadmap.md`](../force_surrogate/roadmap.md) (Track B, the
  NVIDIA *Evidence-of-Readiness* surrogate). This roadmap is its CFD-fidelity counterpart.
- **Related in-flight OpenSpec change:** `add-apex-benchmarking` (the sphere/ellipsoid/flapping
  benchmarks live there; it carries an **unmet, blocking** acceptance criterion — "Cd within ±5% of
  literature" — plus the "~60% low Cd / under investigation" note that **Tier 1 closes**).

---

## ⚠️ Priority guard — BACKGROUND track, and ONLY Tier 1 is in-bounds before June 30

> **STATUS (2026-07-02): the June 30 submission milestone has passed.** The pre-deadline restriction
> below (only T1a/T1b) has lapsed — the **post-submission** tiers T2–T4 are now in-bounds. T1a, T1b,
> and **T2a** are complete (T2a merged in PR #38). The guard text is retained as the historical rationale
> for why T2–T4 were deferred; the operative sequencing is now **T2b → T3 → T4** (see the Tiers table).

The **NVIDIA Academic Grant (~June 30, 2026) is the hard-deadline priority.** This roadmap **never
gates** the grant. The guard is precise about *which* tiers may run before submission:

- **Before June 30: only T1a/T1b may proceed.** They are **analysis-only** (no new simulations, no
  GPU, no operator cluster time) — they cannot compete with grant writing or with Track B's A40 corpus.
- **T2/T3/T4 are post-submission.** They require a solver refactor + cluster re-runs on the **same
  single-tenant Salk RunAI A40** and **same operator** that Track B and the grant need during the
  crunch — so they are explicitly out-of-bounds until after submission.
- **The T1→T2 co-land contingency (below) is itself deferred:** if T1a determines a solver-level fix is
  needed *before* June 30, the solver work still waits until after submission. T1's *finding* can land
  pre-deadline; T1's *re-run remediation*, if any, cannot.
- If validated numbers land before submission, the proposal's "Evidence of readiness" can quietly
  upgrade. If not, **nothing changes** — the grant stands on the existing benchmarks + the
  force-surrogate proof-of-concept exactly as drafted, with CFD kept instrumental (≤30% of hours).

---

## The finding that drives Tier 1

The diffused-IB force deficit is **not** under-resolution — it is a **force-extraction methodology
bug**. Canonical sphere, Re=100, literature Cd = **1.087** (Johnson & Patel 1999; Clift 1978 = 1.09):

| Grid | Cells | Computed Cd | vs literature |
|---|---|---|---|
| Coarse 128×64×64 | 0.5M | 0.503 | −54% |
| Medium 256×128×128 | 4.2M | 0.448 | **−59%** |

Refining the grid 8× moved Cd *away* from literature, so the ~2.4× deficit cannot be resolution.
[`flow_past_sphere/RESULTS.md`](../../examples/flow_past_sphere/RESULTS.md) reads the force as the raw
sum of `particle_real_comp3/4/5`, but the **diffused IB spreads force over a regularization kernel** —
the correct total force likely needs **kernel-weighted integration**, and the `comp`-field mapping must
be verified against IAMReX source.

> **Unverified premise (gated by T1a).** "Fixable on existing plotfiles" assumes the corrected force is
> reconstructable from *persisted* fields. This repo has direct precedent for IAMReX silently omitting
> an internally-computed field from plotfiles (the `x_velocity=0` / `ns.init_iter=0` defect,
> `flapping_wing/RESULTS.md`). So T1a must first confirm every field the correct reconstruction needs is
> present in the committed `plt10000` for **both** grids before the no-re-run promise is made.

---

## Oracle grounding

| Case | Oracle | Tier | Source |
|---|---|---|---|
| Flow past sphere (Re=100) | **Cd = 1.087 ± tol** — a true literature point | T1b | Johnson & Patel 1999; Clift 1978 (1.09) |
| Axis convention | **(refined in T2a — the refactor is a MOTION change, not a pure relabel: stroke-∥-span → stroke-⊥-span is not a fixed rotation, so old↔new sim forces legitimately differ.)** Decoupled per CC-V4: (1) an **analysis-layer rotation-equivariance guard** — the T1b field extractor is generalized to an explicit axis and proven `F(Q·field)=Q·F(field)` (cluster-free; the orientation/labeling-only piece); (2) the **body-frame (chord/normal) per-component van Veen comparison** (deferred here by #36), graded on the new-convention re-run against van Veen's fitted `C_F` with the `[0.5,1.5]` floor; (3) **stroke-motion verification** (the span-tip now sweeps). | T2a | issue #1 |
| Heaving ellipsoid (Re=100) | **self-consistency** (forces Δ<1% after t=7) **+ added-mass-fraction sanity** vs van Veen (15% lift / 31% drag). **Not** a literature Cd point. | T2b | METHODS.md Case 2; van Veen 2022 |
| Flapping wing — **plausibility gate** | CF_x, CF_z clear the **[0.5, 1.5] lower-bound O(1) floor** (a sanity floor, **not** a two-sided per-component gate — the `1.5` ceiling is reported, not graded, since correct physics exceeds it) **without** the correction factor — **lab-frame magnitude MET in #36** (CF_x 1.41, CF_z 0.68, analysis-only on the committed coarse run); on the new-convention run the lab CF_x peak 2.37 exceeds the ceiling as **expected** (T2b re-grade). The **body-frame** per-component van Veen-target comparison (the real per-component oracle) was **delivered in T2a** — **CF_normal PASS (2.61 vs ~2.4), CF_chord PARTIAL (0.92 vs ~0.3, #40)**; T3 re-grades on the medium grid | #36 (lab) → **T2a** (body, PARTIAL) → **T2b** (floor + reproducibility) → T3 (medium) | van Veen et al. 2022, *JFM* 936:A3 |
| Flapping wing — **validation** | van Veen's **quasi-steady model** (translational + added-mass + Wagner) replotted at our kinematics (**not** a digitized curve — the model is rebuilt from published coefficients) matches the CFD in normal **peak magnitude within tol** (graded); peak-phase, curve RMSE and curve correlations **reported**; the chord is **reported, not explained by the model**. (Fig 4 = the coefficient-vs-α polars we build the model from; Fig 13 = van Veen's time-resolved mosquito curves.) | **T4** | van Veen 2022 Fig 4 / Fig 13 |
| Pitching moment | **reported, not validated** — no van Veen moment number exists in-repo and the repo's axis convention is non-standard until T2a. CF_my is carried as a number, **not** graded against an oracle, until a literature moment target is sourced. | (deferred) | — |

> **Tolerances are stated per tier and are NOT loosened to make a tier pass** (skill invariant). Only
> tiers with a real number behind them are graded; the moment is explicitly *un-graded* until a target
> exists (an oracle with no number violates CC-V2 and is forbidden).

---

## Tiers

Status: ⬜ not started | 🟡 in flight | ✅ merged. Each tier = one tracking issue/EPIC; tiers that
decompose list their changes. Change-level sub-issues are filed **when the tier is decomposed**, not
upfront.

| # | Tier | Oracle / exit criterion | New sims? | Bounds |
|---|---|---|---|---|
| ✅ **T1a** ([#26](https://github.com/talmolab/mosquito-cfd/issues/26), PR [#27](https://github.com/talmolab/mosquito-cfd/pull/27)) | **Diagnosis** — read IAMReX diffused-IB source / consult upstream maintainer; determine the correct force reconstruction; **confirm every field it needs is in the committed `plt10000` for both grids.** Exit decides T1b's path. | **DONE → [`t1a-findings.md`](t1a-findings.md).** Spec delivered; `dv` is already in-solver (RESULTS' "missing dv" is false); fields verified present both grids. **Answer (split): IB-marker route NO** (accumulated `F_ib` not persisted, `loop_ns=2`; CSV discarded); **independent CV/stress integral route = re-run-free & computable from committed `u`+`gradp`, not yet executed** — it is the decisive H1 (extraction-bug)/H2 (flow-field-deficit) test. | No | **pre-June 30 OK** |
| ✅ **T1b** ([add-sphere-stress-cd](../../openspec/changes/archive/2026-06-24-add-sphere-stress-cd/)) | **Force-extraction fix** — principled field-based extractor in `mosquito_cfd.benchmarks` (`extract_sphere_cd(method="cv")`), replacing the ad-hoc ~2.4× factor. | **DONE → [t1a-findings §8](t1a-findings.md). H1 confirmed, NO re-run.** Periodic-duct CV balance on committed `plt10000`: coarse 1.342, medium 1.184, Richardson(p=2) **1.131 (+4.0%)**, isolated-equiv bracket **≈1.0–1.1** (±~1–5% viscous + unfitted order); field/marker = **2.64×**. **H2 excluded**; grid pair converges toward literature; residual = confined-array offset (H1′) + grid convergence. Literal 1.087±5% on one grid → T2b (refine/de-confine). | **No (analysis-only — the "Yes" branch)** | **pre-June 30 OK** |
| ✅ **T2a** ([#1](https://github.com/talmolab/mosquito-cfd/issues/1), PR [#38](https://github.com/talmolab/mosquito-cfd/pull/38)) | **Axis-convention + MOTION refactor (issue #1) — solver + convention + doc, atomic** — `wing.vertex` span→y, deck BC change **`z` wall→outflow** (y-periodic retained = the span; NOT "z wall→periodic"; current boundaries: [boundary model](../coordinate-convention.md#boundary-model)), `WingKinematics.H` Euler `Rz(φ)·Ry(α)·Rx(θ)`, hinge coords, **`docs/coordinate-convention.md` + the `WingKinematics.H` docstring + the RESULTS frame-description in the SAME change.** | **DONE (merged PR #38).** Decoupled (CC-V4): (1) analysis-layer **rotation-equivariance** guard (cluster-free); (2) **body-frame** per-component van Veen comparison on the coarse A40 re-run — **CF_normal 2.61 vs ~2.4 `cf_normal_match=True`; CF_chord 0.92 vs ~0.3 `cf_chord_match=False` → verdict PARTIAL** (the chord excess is an unverified total-vs-translational/coarse-grid hypothesis, tracked in **[#40](https://github.com/talmolab/mosquito-cfd/issues/40)** → T4); (3) **stroke-motion** verified (span-tip sweeps, position + velocity). IAMReX pin bumped to `f93dc794` (van Veen `WingKinematics.H` + DiffusedIB 3D `d_nn` fix). Also closed **#4** (CF_z label). | Yes (coarse) | **DONE** |
| ✅ **T2b** ([#3](https://github.com/talmolab/mosquito-cfd/issues/3) closed, PR [#42](https://github.com/talmolab/mosquito-cfd/pull/42)) | **Literature re-validation** — grade sphere/ellipsoid/flapping against oracles (T1b extractor, van Veen convention); reconcile RESULTS **#3** (reproducibility) and the **METHODS.md IAMReX pin** (repo+hash: upstream `c5f8e2a` → fork `talmolab/IAMReX @ f93dc794`). (#4 CF_z label already fixed + closed in T2a.) | **Sphere = H1′** (Richardson 1.131 ÷ +3–6% confinement → `[1.067,1.098]` ∋ 1.087 ±5%, no re-run); **flapping = band-as-floor** (peaks clear the `0.5` O(1) floor; CF_x 2.37 > ceiling expected; body-frame PARTIAL carried, #40) **+ RESULTS #3 reproducible + closed**; **METHODS pin reconciled** (prefix-match guard); **ellipsoid = self-consistency PASS** (drag Δ 0.16% / lift Δ 0.15% < 1% after t=7) **+ added-mass sanity** (steady 1.1%/0.5%, well below van Veen 15%/31% — the operator A40 re-run for the `SumU` 29-col CSV, #43, delivered). | Yes (ellipsoid coarse) | **DONE** |
| ✅ **T3a** ([#46](https://github.com/talmolab/mosquito-cfd/issues/46), PR [#47](https://github.com/talmolab/mosquito-cfd/pull/47)) | **Medium-grid convergence tooling + deck (cluster-free)** — re-author the new-convention 128×64×128 deck (`inputs.3d.convergence_medium`; **only `amr.n_cell` changes** vs the confirmed coarse `inputs.3d.validation`, the old `inputs.3d.production` is old-BC/different-operating-point/already-128³ and is NOT reused), and build + TDD a **report-only** 2-grid convergence grader (`benchmarks/wing_convergence.py`) + LEV vorticity/Q pure functions (`benchmarks/lev.py`) against the committed coarse run + synthetic fixtures. **Quantify** grid sensitivity; do not gate it. | **Tooling delivered + unit-tested cluster-free** — deck-invariance (differs from coarse **only** in `amr.n_cell`; `fixed_dt`/`radius` held), grader known-answer + report-only + degenerate/sign guards, LEV known-analytic vorticity (`\|ω\|=2Ω`, `Q=Ω²`). **No graded run here** (grading is T3b). | No (analysis-only) | **in-bounds** |
| ✅ **T3b** ([#46](https://github.com/talmolab/mosquito-cfd/issues/46)) | **Medium-grid run + grading (operator A40)** — ran the medium sim (`:fp64 @ f93dc794`, A40, `capture_run_metadata`), committed `forces_medium.csv` + `run_metadata_t3b.json`, applied the T3a grader + LEV to the real data, wrote the RESULTS convergence section. | **DONE.** Reported the coarse↔medium **relative change + 2-grid GCI band (p = 1..2)**: peak **CF_chord −66.5 %** (0.923→0.554, GCI band 0.28–0.83) — a large drop showing **coarse-grid under-resolution was a major contributor** to the #40 chord excess, though **not grid-converged at medium** (chord `gci_p1=0.83`; whether the residual gap to van Veen's ~0.3 is further grid error or physical is **undetermined from 2 grids** — van Veen's 0.3 is inside the GCI band under 1st-order, outside under 2nd); **CF_normal −11.7 %** (grid-settled). LEV present on **both** grids at mid-stroke (resolution-fair ∫Q⁺ +9 %; peak Q ×3 is a resolution artifact). Report-only, no pass bar. True observed-order (3-grid/256³) verdict deferred (H100/grant, [#50](https://github.com/talmolab/mosquito-cfd/issues/50)); **#40 advanced, not resolved** (T4 reuses these runs). | Yes (A40 unattended) | **in-bounds** |
| ✅ **T4** ([#40](https://github.com/talmolab/mosquito-cfd/issues/40), PR [#51](https://github.com/talmolab/mosquito-cfd/pull/51), fine-grid repoint after PR [#52](https://github.com/talmolab/mosquito-cfd/pull/52), model corrected for [#141](https://github.com/talmolab/mosquito-cfd/issues/141) / [#133](https://github.com/talmolab/mosquito-cfd/issues/133)) | **Per-component force validation + decomposition** — build van Veen's **quasi-steady model (translational + added-mass + Wagner)** from its published coefficients, apply it to our kinematics (fed the angle of attack derived from the wing's motion), and compare each component + the total to the CFD IB force on the wing ([sign](../coordinate-convention.md#force-and-moment-sign)) (the model is **replotted, not a digitized Fig 3–4**; Fig 4 = the coefficient-vs-α polars we build it from, Fig 13 = van Veen's time-resolved mosquito curves). This tier **validates the wing against van Veen's quasi-steady model** (in normal peak magnitude — a consistency result at matched kinematics, not an independent measurement of the per-component split); T2b/T3 only establish in-band plausibility. It does not resolve the T2a CF_chord PARTIAL. | **DONE.** Compares against the **fine 256³ grid** (`forces_fine.csv`, T3c), the finest available. Normal peak **magnitude** graded: it passes on the fine and coarse grids against the unchanged tolerance, + decomposition **closure**. The normal peak-**phase** gap (the CFD peak comes first), the curve RMSE and the signed curve correlations are **reported, not gated**. The **chord** is reported: the CFD chord peak is several times the model's, and the model does not explain it. The CFD chord is also not grid-converged (T3c 3-grid analysis, `GCI_fine=27.6 %`; a finer run is [#165](https://github.com/talmolab/mosquito-cfd/issues/165)). **#40 is open** for the chord. The numbers and the limits of the comparison are in the T4 subsection of [`RESULTS.md`](../../examples/flapping_wing/RESULTS.md). | reuses T3 runs | **DONE** |
| ✅ **T3c** ([#50](https://github.com/talmolab/mosquito-cfd/issues/50), PR [#52](https://github.com/talmolab/mosquito-cfd/pull/52)) | **Fine-grid 256×128×256 run + 3-grid Richardson study** — ran on local RTX A5000 (dt=0.00025 D6 fallback, 4000 steps, ~8.8 h); `iamrex_commit=f93dc794`. 3-grid Richardson: **CF_normal monotone** (p_obs=1.38, Richardson=2.162, GCI_fine=3.7%); **CF_chord monotone** (0.923→0.554→0.411, p_obs=1.37, Richardson=0.321, GCI_fine=27.6%; large GCI — chord not yet tightly converged at 256³). Further refinement (512³+) deferred to H100/grant. | **DONE.** `forces_fine.csv` + `run_metadata_t3c.json` committed; RESULTS.md T3c section + reproducibility guard added; #50 closed. | Yes (local A5000) | **DONE** |

**Sequencing.** T1a → T1b → T2a → T2b → T3a → T3b → T4 → **T3c**. **T1a…T3c complete (2026-07).**
T4 (per-component force decomposition, #40) **validated the wing against van Veen's quasi-steady model** (in
normal peak magnitude). It did not resolve the CF_chord PARTIAL: with the model corrected
([#141](https://github.com/talmolab/mosquito-cfd/issues/141), [#133](https://github.com/talmolab/mosquito-cfd/issues/133)) the CFD chord peak is several times the model's, and the
chord question stays in #40.
**T3c** ([#50](https://github.com/talmolab/mosquito-cfd/issues/50)) extends T3b to the **3-grid Richardson
study** — observed convergence order + illustrative `cf_exact_richardson` per component (IB coupling
caveat: the diffused-IB regularization sharpens with the grid, so `cf_exact_richardson` is an illustrative
estimate, not a definitive h→0 limit). The chord is the open aerodynamic-validation item: its
comparison with the model (#40), and its grid convergence, which the 256³ study left at
`GCI_fine=27.6 %` ([#165](https://github.com/talmolab/mosquito-cfd/issues/165) is the finer run). T3b landed the graded medium run + the RESULTS "Grid convergence (T3b)" section
(CF_chord drops 66.5 % under refinement — not yet grid-converged). T1 was the only pre-deadline work;
with June 30 passed, T4 was in-bounds (post-submission window).
**Issue #1 placement:** folded into **T2a**, *not* T1 — the sphere oracle is axis-symmetric (drag is the
x-projection only) so it cannot exercise #1; and #1 needs the T1b extractor as its invariance
*instrument*. #1 is otherwise independent of T1's magnitude fix (the two defects — mis-scaled vs
mislabeled — are kept strictly separate; CC-V4).

**Contingency (deferred per guard).** If T1a finds the fix requires **solver-level** changes (IAMReX must
*emit* kernel-weighted forces rather than post-process them), the solver work co-lands with T2a to share
one re-run cycle — **and waits until after June 30** regardless. Even in that branch, **Track B's frozen
corpus is never regenerated** (it is a digest-pinned proof-of-pipeline artifact) — only re-captioned
(CC-V6).

---

## Cross-cutting concerns (program invariants)

- **CC-V1. Background track.** Only T1 is in-bounds before June 30 (see priority guard). T2–T4 and any
  re-run remediation are post-submission.
- **CC-V2. Oracle-graded, tolerances fixed, no number → no oracle.** Every *graded* tier states its
  literature oracle + tolerance up front; debug to meet it, never loosen it. A criterion with no
  literature number behind it (e.g. the pitching moment today) is carried as *reported, not validated*,
  never as a gradeable oracle.
- **CC-V3. Reuse force-surrogate provenance conventions.** `run_metadata.json` (pinned `:fp64` digest,
  IAMReX commit, inputs hash, caller-supplied timestamp — never wall-clock baked into logic);
  cluster-free fixtures where a test can run without GPU/cluster.
- **CC-V4. Two distinct defects, kept separate.** T1 changes *how force magnitude is reconstructed*; the
  already-committed Track-B corpus values are **frozen and reinterpreted, not edited**. Issue #1/T2a
  changes *orientation/labeling* AND the wing *motion* — T2a (2026-07) confirmed #36's #1 note: the
  stroke-about-span refactor is a genuine **motion change** (stroke-∥-span → stroke-⊥-span is not a
  fixed rotation), so old↔new sim forces differ and sim-to-sim "invariance" is NOT the T2a oracle
  (the invariance check is demoted to a cluster-free rotation-equivariance guard of the *analysis*
  layer). T2a still does NOT touch force *magnitude* reconstruction (T1b/#36). Never conflate the two
  in one test or one claim.
- **CC-V5. Supersede *every* copy of the "60% low Cd" claim; the submitted APEX artifact is immutable.**
  When T1b lands, update **all** live locations, not just one: `add-apex-benchmarking/proposal.md`,
  `tasks.md` (checkboxes 2.1.5 / 2.2.4), `specs/apex-benchmarks/spec.md` (the ±5% requirement +
  scenario), and `benchmarks/METHODS.md` Known-Limitation #1. The **already-submitted APEX proposal PDF
  is immutable and intentionally retains the original note** — record that so the drift reads as
  intentional, not an error.
- **CC-V6. Re-derive (don't regenerate the CFD) the Track-B corpus coefficients under the van Veen
  convention.** *Resolved by `standardize-force-normalization` (#32).* The wing/Track-B "~2.4×" was a
  **normalization-convention mismatch** — the repo normalized by **peak wingtip** velocity; van Veen
  (eq 1.1) normalizes by the stroke rate at the **radius of gyration** (second moment of area `S_yy`),
  a geometry factor of **(r_tip/r_gyr)² = 3.12×**. It is **not** a diffused-IB force deficit and **not**
  the sphere's 2.64× extraction bug (those two were conflated). The **raw** CFD (IB-particle CSVs, raw
  force/moment columns) stays frozen/digest-pinned; only the **derived** coefficients are re-derived
  (`dataset.parquet` CF columns, `holdout_predictions.parquet`, the evidence figure + metrics) — the
  surrogate is scale-invariant, so held-out R² is unchanged and no retrain is needed. `F_ref` **does**
  move (624.79 → 200.27 at the validated point; it is *not* "unaffected"). The "~2.4× diffused-IB
  underestimate" language in `examples/prelim_sweep/README.md`, `force_surrogate/evidence_figure.py`,
  `examples/flapping_wing/RESULTS.md`, and `docs/force_surrogate/roadmap.md` is **removed**, not
  re-captioned to a different number.

---

## Tracking issues

- **Per tier:** one EPIC/tracking issue, drafted just-in-time to
  `c:\vaults\physics surrogate models\nvidia-proposal\github_issues\` then filed (talmolab/mosquito-cfd
  is Elizabeth's own repo — no external-repo go-ahead needed).
- **Existing issues this roadmap absorbs:** **#1** (axis → T2a, ✅ closed by PR #38), **#3** (CF_x
  reproducibility → T2b, open), **#4** (CF_z label → ✅ fixed + closed in T2a). The force-extraction
  action item in `flow_past_sphere/RESULTS.md` becomes **T1a/T1b**'s tracking issue
  ([#26](https://github.com/talmolab/mosquito-cfd/issues/26)).
- **New follow-up from T2a:** **[#40](https://github.com/talmolab/mosquito-cfd/issues/40)** (the
  CF_chord PARTIAL verdict; T4's per-component comparison did not resolve it).
- **T3 EPIC (filed just-in-time):** **[#46](https://github.com/talmolab/mosquito-cfd/issues/46)**
  (medium-grid grid convergence; split **T3a** tooling+deck / **T3b** operator run + grading).
- Every PR links (a) its tracking issue and (b) the roadmap tier it advances; closes its sub-issue on merge.

---

## Out of scope (belongs elsewhere)

- **Full LHS production corpus, DoMINO/latent-dynamics surrogate, RL-in-loop** — NVIDIA-grant-funded
  deliverables (grant plan + `force_surrogate/roadmap.md`), not this roadmap.
- **Fine grid (512³+) flapping beyond T3c** — T3c (256³, #50) is **complete**. CF_chord GCI_fine=27.6% shows the chord is not yet tightly converged at 256³; further refinement (512³+) defers to H100 (grant). Diagnostics that need no bigger grid, and an AMR route to 512³-equivalent spacing, are in [`future-work.md`](../future-work.md) §3–§4 (#219, #220).
- **The force-only surrogate itself** — done (Track B). This roadmap validates the *CFD* it is trained on.

---

## Reconciliation log — adversarial roadmap review (2026-06-24)

Three lenses (factual / dependency-sequencing / completeness-scope-safety) reviewed v1 against live
state. Factual lens: all 10 claims TRUE (incl. confirming `plt10000` carries the per-marker force data).
Reconciled findings:

- **[BLOCKING] T1 "analysis-only" premise unverified** (IAMReX-omits-fields precedent) → split into **T1a
  diagnosis** gating the no-re-run promise; T1a exit = "corrected Cd computable from committed fields?".
- **[BLOCKING] T2 invariance oracle un-gradeable** (changed extractor *and* geometry at once) → invariance
  now graded with the **T1b extractor on both sides**; rationale corrected (#1 is independent of T1's
  magnitude fix; co-located in T2a only to amortize re-runs + use T1b as the invariance instrument).
- **[BLOCKING] Flapping "CF in [0.5,1.5]" is a plausibility band, not validation; title overclaimed** →
  added **T4 time-resolved curve validation**; relabeled T2b/T3 flapping check as a *plausibility gate*
  (later **demoted to a lower-bound floor in T2b** — the `1.5` ceiling is reported, not graded);
  reserved "validated" for the sphere (T1b) and the wing (T4 — **validated against van Veen's
  quasi-steady model**, in peak magnitude).
- **[IMPORTANT] Moment oracle cites a nonexistent van Veen number + a rejected axis identity** →
  pitching moment downgraded to *reported, not validated* (CC-V2).
- **[IMPORTANT] T2 too big** → decomposed into **T2a** (solver+convention+doc, atomic) and **T2b**
  (re-validation + RESULTS/METHODS reconciliation).
- **[IMPORTANT] coordinate-convention.md must co-land with the solver change** → made an explicit T2a
  exit criterion (no interim mislabeled state).
- **[IMPORTANT] T3 used an old-convention/old-BC medium deck** (#1 changes BCs = a physics change to the
  LEV/wake T3 resolves) → T3 re-authors the **new-convention** deck; convergence is coarse-new↔medium-new.
- **[IMPORTANT] Ellipsoid oracle undefined but load-bearing** → fixed to self-consistency (Δ<1% after t=7)
  + added-mass sanity vs van Veen 15%/31%, not a Cd point.
- **[IMPORTANT] Priority guard punctured by T2/T3 + contingency** → guard rewritten: only T1 pre-June-30;
  T2–T4 + any re-run remediation deferred post-submission.
- **[IMPORTANT] CC-V5 fixed only 1 of ≥5 copies of the "60% low" claim; missed the unmet apex spec
  requirement + immutable submitted artifact** → CC-V5 expanded to the full checklist + immutability note.
- **[IMPORTANT] The Track-B corpus coefficients used the wrong (peak-tip) normalization** → **CC-V6**
  (re-derive the *derived* coefficients under the van Veen convention; the raw CFD stays frozen; `F_ref`
  *does* move 624.79 → 200.27). *Superseded by #32: the "~2.4×" was a normalization convention, not a
  diffused-IB deficit; the earlier "F_ref unaffected" assumption was wrong.*
- **[MINOR] CC-V4 wording implied committed corpus values change** → reworded to "frozen and
  reinterpreted, not edited"; contingency branch states the corpus is never regenerated.
- **[MINOR] METHODS.md IAMReX commit pin skew** (`c5f8e2a` vs fork `7ece065d`, the fork pin *as of this
  2026-06-24 review*) → folded into T2b's RESULTS/METHODS reconciliation (**done in T2b**: the fork pin is
  now `f93dc794` post-T2a, and METHODS.md is reconciled to it with a prefix-match consistency guard).

### T3 oracle relaxation — graded → reported (2026-07-05, `add-wing-grid-convergence` / T3a, [#46](https://github.com/talmolab/mosquito-cfd/issues/46))

- **T3's original graded oracle ("CF converged *within tol*; LEV present") is relaxed to a *reported*
  diagnostic.** A rigorous "converged" verdict is not defensible here for **two** compounding reasons:
  (1) the observed order of convergence is **unobservable from 2 grids** (it needs a 3rd), and (2) the
  diffused IB is **grid-tied** — the marker volume `dv = h·d_nn²` and the regularization kernel support
  scale with the grid spacing `h`, so refining the grid also **sharpens the IB-regularization model**,
  a change Richardson extrapolation cannot model (no `cf_exact` limit for that part). So T3 now
  **reports** the coarse↔medium **relative change + a 2-grid GCI band** (orders p = 1..2, the
  diffused-IB order range — `gci_p1` is the reported band edge, **not** a rigorous upper bound) on peak
  body-frame CF_chord/CF_normal, and **reports** the LEV vorticity/Q — with **no pass bar, no loosenable
  tolerance constant, and no Richardson `cf_exact`**. "Not converged at coarse" is a valid, informative
  outcome (feeds #40). The **true observed-order (3-grid / 256³) convergence verdict is deferred to the
  H100/grant** (see *Out of scope*). The T3 row is **split T3a** (this change: cluster-free tooling +
  deck, TDD'd against the committed coarse run + synthetic fixtures) **/ T3b** (operator medium run +
  grading + RESULTS) — mirroring the T2a/T2b split, so T3 is not silently marked "done" on weaker
  evidence than its original row demanded.

### T4 normal peak-PHASE reported, not gated (2026-07-09, `decompose-wing-force-per-component` / T4, [#40](https://github.com/talmolab/mosquito-cfd/issues/40))

- **T4's normal peak-phase and curve RMSE are *reported*, not gated; the graded oracle rests on the
  normal peak *magnitude* + decomposition closure.** Measured on the committed data, the CFD normal peak
  **leads** van Veen's quasi-steady model by ~0.058 cycle — the expected quasi-steady-vs-unsteady
  discrepancy (the QS model omits the Wagner wake-memory / added-mass phase *history* the CFD resolves),
  and it is **triply confounded** (QS-intrinsic + grid non-convergence + the single-wingbeat transient). A
  physics-honest phase tolerance would be ~0.02 cycle, which the confounded gap exceeds; **widening a phase
  gate to fit the ~0.06 measured gap would be reverse-fitting** (CC-V2). So the phase gap is reported with
  its confounds. This is an **evidence-based scoping decision, NOT a loosened tolerance** — the one graded
  magnitude tolerance (`T4_NORMAL_MAG_TOL`) stays sourced (grid GCI ⊕ coefficient CI ⊕ S_WE uncertainty)
  and is recomputed from its inputs by a test. The magnitude claim is honestly hedged as **validated
  *against* van Veen's quasi-steady model** (a consistency result, grid-dominated), not a bare "validated".
- **Superseded figure (2026-11-17).** The phase gap quoted above was measured with the model fed the
  signed pitch. The current value is in the T4 subsection of `examples/flapping_wing/RESULTS.md`.
  The scoping decision is unchanged.

### T4 re-graded on the corrected model (2026-11-17, `fix-van-veen-model-regrade-t4`, [#141](https://github.com/talmolab/mosquito-cfd/issues/141) / [#133](https://github.com/talmolab/mosquito-cfd/issues/133))

- **Three errors in the model side of T4 were corrected**: `S_cy` had been set equal to `S_yy`
  (it is `∫c²·y dy`); eq 3.12 had been evaluated in radians (the paper fits it in degrees); and
  the model had been fed the signed geometric pitch (it takes an angle of attack).
- **The graded verdict holds.** The normal peak magnitude passes on the fine and coarse grids. The
  tolerance is unchanged: it was pinned before any result, and a model correction is graded
  against it as it stands.
- **The chord statements were withdrawn.** The earlier agreement between the model chord and the
  fine-grid CFD chord came from the two transcription errors. The corrected model does not explain
  the CFD chord, so #40 is open, and every doc that said T4 settled it was corrected.
- **Numbers live in one place**, the T4 subsection of `examples/flapping_wing/RESULTS.md`, where a
  test recomputes each from the committed CSVs. This log and the tier table give the verdict in words.
- **The T2a targets are untouched** (their values and the T2a grade); what they should stand for is
  [#154](https://github.com/talmolab/mosquito-cfd/issues/154).
