# Force-surrogate (Track B) — implementation roadmap

Umbrella tracking doc for the **preliminary force-only surrogate** that produces the NVIDIA
Academic Grant *Evidence-of-Readiness* figure. This is the *only* place the full multi-PR
program lives. **OpenSpec changes are written just-in-time** when each PR is opened — not all
up front. **GitHub issues are drafted lazily** to
`c:\vaults\physics surrogate models\nvidia-proposal\github_issues\` as we approach each PR.
The status checkboxes here are the source of truth for what is done, in flight, and queued.

- **Vault plan / design (source of truth for *why*):** `c:\vaults\physics surrogate models\nvidia-proposal\planning\2026-06-05-nvidia-grant-proposal-plan.md` (Track B, B1–B6) and its design spec §9.
- **Hard cutoff:** ~**June 24, 2026**. **Upside only** — if any PR here slips past the cutoff, cut the figure and the proposal stands on the already-validated sphere/ellipsoid/flapping benchmarks. **Track B never gates submission.**

---

## Vision

A small **kinematics(+phase) → aerodynamic-force-coefficient** surrogate, trained on a bounded
local CFD corpus, yielding **one figure**: predicted-vs-CFD force coefficients (CF_x, CF_z, CF_m)
on **held-out kinematic configurations**, with an uncalibrated **Sane–Dickinson quasi-steady
reference** (reported as an overshoot factor, not plotted — see PR6) and an annotated **>1,000× inference-vs-CFD speedup** + validation RMSE. The figure proves the
data→surrogate→inference pipeline runs end-to-end on local hardware and that the NVIDIA
PhysicsNeMo stack is usable.

### This is the *easy* surrogate, not the funded one

| | **Track B (this roadmap)** | **Funded / long-term (Methods Stage 2)** |
|---|---|---|
| Mapping | instantaneous kinematics(+phase) → force coefficients | DoMINO encoder → latent **z**; dynamics net (zₜ, kinematics)→(zₜ₊₁, forces) |
| Inputs | scalar kinematic parameters | CFD **field snapshots** (velocity/pressure) |
| Model | small DeepONet / **MLP** | DoMINO + latent dynamics, hybrid physics losses, DoMINO-vs-DeepONet ablation |
| In RL loop | no | yes (MJX-Warp PPO) |

Per design §9: *"do not over-build pre-award: scaling, field-based DoMINO, and RL-in-loop are
what the H100 award funds."* Track B is a deliberately reduced proof-of-pipeline. Framing and the
CC-4 figure caption must keep it honest — readiness evidence, not the funded surrogate.

> This table describes Track B's own historical scope and stays accurate as a record of what
> PR1–PR6 did. As a statement of what happens *next*, the H100-award gate on field-based
> DoMINO/latent-dynamics is dropped — see CC-6 below.

## Inputs and outputs

- **Input:** the validated flapping-wing setup — `examples/flapping_wing/inputs.3d.validation`,
  `wing.vertex`, container `ghcr.io/talmolab/mosquito-cfd:fp64` (IAMReX `7ece065d`) — plus a
  reduced kinematic sweep. **Force-only: `amr.plot_int = -1`** (no field plotfiles; forces come
  from the IB-particle CSV output — this sidesteps the velocity-field-in-plotfiles bug entirely).
- **Intermediate:** one IB-particle force CSV per sweep config (A40 runs) — produced by the
  **Argo sweep workflow** (cluster-side, retried, one pod per config; PR3.5
  `add-force-surrogate-argo-sweep`) into `examples/prelim_sweep/runs/<name>/IB_Particle_1.csv`, the
  per-config layout `scripts/extract_forces.py --input-dir` consumes (raw CSVs not committed).
  `scripts/run_sweep.py` (PR3) is retained as a local/dev fallback — its laptop `runai exec` transport
  drops on long runs and orphaned the A40 (1/27 on the first full run), which is why the corpus moved
  to Argo.
- **Output:** `examples/prelim_sweep/dataset.parquet` (one row per (kinematics vector, time) →
  CF_x/CF_z + all three CF_m components + raw Fx/Fy/Fz/Mx/My/Mz), a trained surrogate +
  `metrics.json`, and `examples/prelim_sweep/figures/evidence_figure.png`. **The `dataset.parquet`
  + its `run_metadata.json` were committed once PR3's real corpus landed** (the PR #16 Argo corpus;
  PR4 had committed the tested extractor/driver + the `dataset.units.json` schema contract, not a
  fixture-derived artifact — see PR4 below).

## Hardware

- **CFD (sweep):** Salk RunAI **A40** (FP64 container). ~2.4 min per coarse-grid wingbeat. The
  fine-grid cost, per step, is in `examples/prelim_sweep_fine/README.md` (Speedup).
- **Training:** **local RTX A5000** (24 GB, FP32/TF32) — *not* RunAI (RunAI is A40-only).

---

## Cross-cutting concerns

These are program invariants — design them into the foundation (PR1), don't retrofit.

### CC-1. Reproducibility / provenance.
Pin the container by **digest** (not just `:fp64`). Every stage (sweep run, dataset build,
training) emits a `run_metadata.json`: git (full SHA), a single digest-validated `docker_image`,
a verified `deck_sha256`, hardware/orchestration, and timing/kinematics/stability for
force-surrogate runs — full schema in
`metadata_capture.py`'s module docstring and `specs/run-metadata/spec.md`, not re-enumerated here
— and a caller-supplied timestamp (never wall-clock-at-runtime baked into logic). Reruns
reproduce bit-for-bit given the same seed.

**Follow-up (PR3 consumer, not PR1):** `docker.yml` publishes images by tag only and does not
surface a `sha256:` digest. Add a step emitting `build.outputs.digest` to the CI job summary so
operators can pin surrogate runs by digest (the foundation wrapper already *requires* a digest).

### CC-2. Cluster-free reusable fixtures.
PR1 commits, under `tests/fixtures/`, a tiny **synthetic IB-particle CSV** (a few timesteps with
analytically known forces) and a **2-config micro-sweep**. Every test in PR2/PR4/PR6 runs against
these — **no RunAI, no GPU, no real plotfiles**. This is the fixture base the user asked for.

### CC-3. Single-source force normalization (van Veen convention).
The `F_ref = ½ρ·ω²·S_yy` math (van Veen 2022 eq 1.1: `ω = 2π·f\*·φ_amp` the stroke rate,
`S_yy = ∫c(y)y²dy = r_gyr²·area` the spanwise second moment of area; equivalently
`u_ref = ω·r_gyr` at the radius of gyration and `F_ref = ½ρ·u_ref²·area`)
lives in **one tested helper** in PR1 and is reused by the extractor (PR4) and figure (PR6) —
never re-derived inline. Regression-locked to the formula values at the validated 70° point
(F_ref ≈ 200.27, with `r_gyr = R_GYRATION ≈ 1.6985` traced to `wing.vertex`), at `rtol=1e-3`.
*(Updated by `standardize-force-normalization`: the earlier peak-tip convention gave
F_ref ≈ 624.79; the change is a normalization convention, not a force-magnitude fix.)*

### CC-4. Scientific honesty.
Evaluate on **held-out configurations**, not just held-out timesteps within a run (so we measure
the kinematics→force map, not within-run interpolation). The **Sane–Dickinson quasi-steady model**
is reported as a computed reference (overshoot factor), not overlaid: at the coarse grid an overlay
re-displays the uncalibrated model's analytic loops rather than surrogate skill (PR6). The caption frames it as
*pipeline readiness on coarse-grid forces*, **not** validated aerodynamics (coarse 64×32×64).
*(The earlier "IAMReX diffused-IB force underestimate, ~2.4×" caveat was retired by
`standardize-force-normalization`: that ~2.4× was a normalization-convention mismatch on the wing,
not a diffused-IB force deficit, and not the sphere's 2.64× extraction bug.)*

### CC-5. Pure-data convention.
The dataset carries **dimensionless coefficients + raw forces**; kinematic parameters in
documented units; one `dataset.units.json` sidecar (mirrors the circumnutation units-sidecar
convention). No silent unit mixing. The coefficients are the IB force and moment **on the wing**;
the raw forces keep the solver's on-fluid sign
([force and moment sign](../coordinate-convention.md#force-and-moment-sign), #109).

### CC-6. Scope guard (force-only).
**No** velocity-field/plotfile reading, **no** AMReX→PhysicsNeMo field reader, **no** RL
integration, **no** DoMINO/latent-dynamics. `amr.plot_int = -1` throughout **within this
roadmap's PRs**. These were originally framed as funded-only deliverables gated on an NVIDIA
H100 award.

> **Superseded 2026-08-07:** not waiting for that award — the field/DoMINO track is starting now,
> tracked separately in [`docs/field_surrogate/roadmap.md`](../field_surrogate/roadmap.md) so it
> doesn't retroactively scope-creep this roadmap's already-merged PRs. This roadmap's force-only
> boundary stays true *historically* (what PR1–PR6 did); it is no longer true as a statement of
> what the *project* will do next.

### CC-7. Reynolds handling in the sweep (RESOLVED in PR2: hold ν\* fixed).
The validated ν\* = 0.115 sets Re≈100 at the φ₀ = 70° point. Changing stroke amplitude / frequency
changes the wing velocity and therefore Re unless ν\* is rescaled per config. PR2 (sweep-config) must choose
and document one policy: **(a) hold ν\* fixed** (Re varies across the sweep — simpler, surrogate
sees a Re range) or **(b) hold Re fixed** (rescale ν\* per config — cleaner kinematics isolation).
Record the choice in the dataset metadata either way.

> **Resolved (PR2, `add-force-surrogate-sweep-config`):** policy **(a) — ν\* held at 0.115**; Re ≈ 43–90
> varies deterministically with φ₀, f\*; per-config Re recorded in `examples/prelim_sweep/sweep_manifest.json`.
> Rationale: the (φ₀, f\*, α₀)→force map stays well-posed (Re is a function of the inputs, no hidden
> confounder), and every deck differs from the
> validated base in only the swept/derived keys. See the change `design.md` D1.
> Since `add-mosquito-reference-point`, `generate_sweep` writes its ν\* into every deck as
> `ns.vel_visc_coef`, so the value the manifest records is the value the solver reads.

---

## Sweep design

A 3-parameter grid. The levels are the project's own choices and are **not anchored on measured
mosquito kinematics**.

| Parameter | Levels | Basis |
|---|---|---|
| Stroke half-amplitude φ₀ | **{35, 45, 55}°** | own choice |
| Dimensionless frequency f\* | **{0.85, 1.0, 1.15}** | own choice; no value in hertz (below) |
| Pitch half-amplitude α₀ | **{30, 45, 60}°** | centred on the validated α₀ = 45° |

= **27 configs** (~65 min total A40 wall-clock at ~2.4 min each). **Hold out ~6 configs** for the
predicted-vs-CFD figure. Phase lead fixed at 90°, deviation 0° (validated values).

The stroke and pitch levels are half-amplitudes; the peak-to-peak values are twice the levels.

**What was measured.** Bomphrey et al. 2017 (*Nature* 544:92–95, doi:10.1038/nature21727)
measured male *Culex quinquefasciatus*: a wingbeat frequency of 717 ± 59 Hz and a stroke of
39° ± 4° peak-to-peak, so φ₀ ≈ 19.5°. The paper's word is "amplitude". Its Fig. 1d prints 44° on
the mosquito's stroke sector, and its Fig. 1c, the stroke cycle of one individual, spans a
similar range between reversals. This is a cited measurement, not a basis of the
grid. The peak-to-peak stroke of every level is above it, and above the stroke of
*Anopheles coluzzii*, the project's target species. The sourced values for that species, and how
this grid compares with them, are in
[`docs/mosquito-flight-scale.md`](../mosquito-flight-scale.md).

**Why f\* has no value in hertz.** The decks are dimensionless. Their time unit is ℓ²ν\*/ν, where
ℓ is the physical length given to the deck's unit length (the simulated wing's nominal maximum
chord), ν is the fluid's kinematic viscosity and ν\* is the deck's dimensionless viscosity
(`ns.vel_visc_coef`). So once ℓ and the fluid are chosen, ν\* fixes the time unit. ν\* = 0.115
was set from Re ≈ 100 at φ₀ = 70°, not from a frequency in hertz, so nothing in the decks fixes a
physical frequency. The flight-scale page makes the comparison that does not depend on that
choice, in Reynolds number and reduced frequency. For values under one stated choice of ℓ and
fluid, see its [equivalent-frequency table](../mosquito-flight-scale.md#equivalent-frequencies).

> **Provenance note.** The validated demo run uses φ₀ = 70° (140° peak-to-peak), a generic
> large-amplitude case, not a mosquito value.

### Validated-baseline provenance (this repo's values)

| Quantity | Value | Source | Location |
|---|---|---|---|
| Validated baseline kinematics | φ₀ 70°, α₀ 45°, f\* 1.0, dev 0°, phase-lead 90° | this repo | `inputs.3d.validation` (`kinematics_*`), `RESULTS.md:44–48` |
| Force reference (van Veen) | F_ref = 200.27 (q_ref 85.0 × S 2.356; u_ref 13.04 at r_gyr 1.6985) | this repo | `RESULTS.md`, `generate_all_figures.py`, `constants.py` (`R_GYRATION`) |
| Grid / dt / steps / ν\* | 64×32×64 / 5e-4 / 2000 / 0.115 | this repo | `inputs.3d.validation`, `RESULTS.md:70–76` |
| Wing normalization-convention factor | 3.12× = (r_tip/r_gyr)² (peak-tip → van Veen radius-of-gyration); NOT the sphere's 2.64× extraction bug | this repo | `standardize-force-normalization`; van Veen 2022 |

Citations: **van Veen et al. 2022**, *J. Fluid Mech.* 936:A3, DOI 10.1017/jfm.2022.31.

---

## PR / issue split

Status: ⬜ not started | 🟡 in flight | ✅ merged. Each row = one PR = one OpenSpec change-id =
one GitHub issue. Issues + OpenSpec changes authored just-in-time.

| # | OpenSpec change-id | Scope | Env | Status |
|---|---|---|---|---|
| 1 | `add-force-surrogate-foundation` | `mosquito_cfd` surrogate-prep module skeleton; force-coefficient/normalization helpers (CC-3) **+ refactor the inline `F_ref` in `examples/flapping_wing/generate_all_figures.py` to source from the helper (closes CC-3 DRY)**; **reusable cluster-free fixtures** (CC-2); module constants; `run_metadata` + `units.json` sidecar conventions (CC-1, CC-5). Local, TDD. [PR #2](https://github.com/talmolab/mosquito-cfd/pull/2) | local | ✅ |
| 2 | `add-force-surrogate-sweep-config` | Sweep generator → 27 input files over the φ₀×f\*×α₀ grid; `amr.plot_int=-1`; **resolve + document the Re policy (CC-7 → ν\* fixed)**; tested against fixtures. [PR #5](https://github.com/talmolab/mosquito-cfd/pull/5) | local | ✅ |
| 3 | `add-force-surrogate-sweep-runner` | RunAI A40 batch runner looping the sweep through the pinned `:fp64` container; per-config output dir; `run_metadata` + `run.log` per run; injected-executor mocked test path; operator `--csv-name`/`--docker-digest`. [PR #9](https://github.com/talmolab/mosquito-cfd/pull/9) | cluster | ✅ |
| 3b | `add-force-surrogate-argo-sweep` | Cluster-side **Argo Workflows** make the corpus production robust: one A40 pod per config (main process = `mpirun`, no `runai exec` stream to drop, no orphaned GPU), `retryStrategy`, manifest-derived fan-out, `check_completion` gate. Reuses the PR3 library via a new tested `run_one_config` entrypoint baked into `:fp64`. Supersedes PR3's laptop driver as the production path (run_sweep.py = local/dev fallback) after it lost 26/27 configs to exec-stream/orphan cascade. [PR #16](https://github.com/talmolab/mosquito-cfd/pull/16) | cluster | ✅ |
| 4 | `add-force-surrogate-dataset` | `scripts/extract_forces.py`: IB-particle CSV → coefficients (PR1 helper) → tidy `dataset.parquet` + `units.json`; tested against fixtures. **Data + provenance committed once PR3's corpus landed (the PR #16 Argo corpus)**; PR4 committed the tested extractor/driver + the `dataset.units.json` contract (no fixture-derived data — scientific honesty, change `design.md` D10). [PR #7](https://github.com/talmolab/mosquito-cfd/pull/7) | local | ✅ |
| 5 | `add-force-surrogate-train` | kinematics(+phase)→force regressor; **PhysicsNeMo-only** (PyTorch fallback dropped, change `design.md` D1; PhysicsNeMo de-risked first on the A5000 and stood up — no fallback needed); held-out-**config** split (CC-4); seeded; `metrics.json` (+ phase-honest `config_resolved`, D13); wandb. Held-out-config skill lives in `examples/prelim_sweep/surrogate/metrics.json`
(`phase_baseline_skill`, `seed_sweep`, `config_resolved`) and is interpreted in `examples/prelim_sweep/README.md`'s honest-reading
section; it is not restated here, because it has changed with every corpus regeneration; torch pinned to the cu126 index (D11). [PR #23](https://github.com/talmolab/mosquito-cfd/pull/23) | A5000 | ✅ |
| 6 | `add-force-surrogate-evidence-figure` | Predicted-vs-CFD scatter (CF_x/CF_z/CF_m), config→color legend, ≥200 dpi; honest compact caption + README (CC-4); >1,000× batched-throughput speedup (per-evaluation latency floor reported alongside; both read from
`examples/prelim_sweep/figures/evidence_figure_metrics.json`). **Sane–Dickinson quasi-steady kept as a computed *reference* (overshoot factor), NOT a scatter overlay** — at the coarse grid the overlay re-displays the uncalibrated model's analytic loops, not surrogate skill (CC-4 deviation). [PR #25](https://github.com/talmolab/mosquito-cfd/pull/25) | local | ✅ |
| 7 | `add-fine-grid-training-pilot` | 3-config fine 256³ pilot: cost/stability go/no-go for a fine corpus (see below). [PR #58](https://github.com/talmolab/mosquito-cfd/pull/58) | cluster | ✅ |
| 8 | `add-fine-grid-corpus-full` | Scaffolding for the full 27-config fine-grid corpus (`examples/prelim_sweep_fine/`); does not submit the run. [PR #61](https://github.com/talmolab/mosquito-cfd/pull/61) | local | ✅ |
| 9 | `fix-force-surrogate-sweep-hinge` | Corrected the decks' wing-hinge geometry (midspan pivot → root) and regenerated the coarse corpus and its surrogate/figure. [PR #71](https://github.com/talmolab/mosquito-cfd/pull/71) | cluster | ✅ |
| 10 | `add-fine-corpus-field-capture` | Field capture for the fine corpus + the CC-F1 velocity check. [PR #85](https://github.com/talmolab/mosquito-cfd/pull/85), [PR #86](https://github.com/talmolab/mosquito-cfd/pull/86) | local | ✅ |
| 11 | `add-fine-corpus-run-verification` | CFL sizing (`ns.cfl = 0.6`; `ns.fixed_dt` is a ceiling), run-observed metadata, corpus guards + acceptance gate ([PR #97](https://github.com/talmolab/mosquito-cfd/pull/97)); the full 27-config fine run and its `dataset.parquet` ([PR #100](https://github.com/talmolab/mosquito-cfd/pull/100)). | cluster | ✅ |
| 12 | `fix-moment-reference-hinge` | Moment coefficients re-referenced from the IB particle's origin to the deck's declared hinge (#108): shift helper + canonical docs ([PR #117](https://github.com/talmolab/mosquito-cfd/pull/117)); extraction wiring + both corpora re-extracted ([PR #118](https://github.com/talmolab/mosquito-cfd/pull/118)); coarse surrogate retrained + evidence figure regenerated ([PR #126](https://github.com/talmolab/mosquito-cfd/pull/126), which closes #108). | local / A5000 | ✅ |
| 13 | `replace-config-r2-with-baseline-skill` | Evidence figure reports skill over a phase-only baseline (the mean training waveform) with its range over seeds 1234–1238, trained in one run, in place of config-resolved R²; the figure sidecar records every caption number for all six targets ([#127](https://github.com/talmolab/mosquito-cfd/issues/127), closes [#125](https://github.com/talmolab/mosquito-cfd/issues/125), [#116](https://github.com/talmolab/mosquito-cfd/issues/116)). Values live in `examples/prelim_sweep/surrogate/metrics.json` and the README's skill table, not here. [PR #128](https://github.com/talmolab/mosquito-cfd/pull/128) | local / A5000 | ✅ |
| 14 | `add-fine-corpus-surrogate` | Surrogate trained on the fine corpus with the coarse run's trainer and flags, and its evidence figure: a grid-aware figure (`--grid fine`, the CFD cost per step from the fine run metadata), committed-artifact guards over both corpora, and a guarded coarse-vs-fine 5-seed skill table in the fine README ([#110](https://github.com/talmolab/mosquito-cfd/issues/110); follow-ups [#114](https://github.com/talmolab/mosquito-cfd/issues/114), [#130](https://github.com/talmolab/mosquito-cfd/issues/130), [#131](https://github.com/talmolab/mosquito-cfd/issues/131)). Values live in `examples/prelim_sweep_fine/surrogate/metrics.json` and the fine README, not here. [PR #132](https://github.com/talmolab/mosquito-cfd/pull/132) | A5000 | ✅ |
| 15 | `fix-wing-force-sign-convention` | IAMReX's `ib_force`/`ib_moment` act on the fluid; the derived coefficients are now the IB force and moment **on the wing** ([sign convention](../coordinate-convention.md#force-and-moment-sign), [#109](https://github.com/talmolab/mosquito-cfd/issues/109)). Four PRs: the convention, guard and helper ([PR #134](https://github.com/talmolab/mosquito-cfd/pull/134)); the flapping-wing benchmark path ([PR #136](https://github.com/talmolab/mosquito-cfd/pull/136)); extraction and both corpora re-extracted, raw `Fx..Mz` kept on-fluid ([PR #146](https://github.com/talmolab/mosquito-cfd/pull/146)); both surrogates retrained under a pre-registered gate and both evidence figures regenerated ([PR #147](https://github.com/talmolab/mosquito-cfd/pull/147)). Follow-ups [#133](https://github.com/talmolab/mosquito-cfd/issues/133), [#135](https://github.com/talmolab/mosquito-cfd/issues/135), [#148](https://github.com/talmolab/mosquito-cfd/issues/148), [#149](https://github.com/talmolab/mosquito-cfd/issues/149). | local | ✅ |
| 16 | `refresh-v3-validation-figure` | The flapping-wing V3 validation figure plots the coarse surrogate's held-out predictions in the right direction: the stored van Veen coefficients and the same coefficients on the peak-tip reference (stored / k). It had been mislabelled since #36 and stale since #71. A guard fails CI when the committed V1–V5 summary differs from a regeneration or from `holdout_predictions.parquet` and `metrics.json` ([#124](https://github.com/talmolab/mosquito-cfd/issues/124), [PR #172](https://github.com/talmolab/mosquito-cfd/pull/172); items 3–4 of [#137](https://github.com/talmolab/mosquito-cfd/issues/137)). Follow-up [#170](https://github.com/talmolab/mosquito-cfd/issues/170). | local | ✅ |
| 17 | `fix-stale-spec-claims` | The live force-surrogate and flapping-wing-validation specs no longer state corpus results: claims the committed data no longer supported are deleted or rewritten as behaviour, and the scale-invariance requirement states `k`'s direction once (old to new multiplies; the test divides the new-convention holdout by `k`, as V3 does). A guard reads each spec as it will read after archive (live text plus active deltas, parsed as OpenSpec does) and fails CI on a retired claim or on any number in the 10 requirements this change modified or added that is not recomputed from committed data, recomputed from the test fixture, or declared as a non-result ([#170](https://github.com/talmolab/mosquito-cfd/issues/170), [#115](https://github.com/talmolab/mosquito-cfd/issues/115), [PR #179](https://github.com/talmolab/mosquito-cfd/pull/179)). Only those 10 requirements are guarded; follow-up [#176](https://github.com/talmolab/mosquito-cfd/issues/176) covers the remaining literals. | local | ✅ |
| 18 | `add-real-comparison-figures` | The first real coarse-vs-fine force-surrogate figures, in `examples/prelim_sweep_fine/figures/coarse_vs_fine/`: 5-seed skill ranges over the phase-only baseline under the fine README's pre-registered overlap rule (`CF_y`, the only disjoint target, is a seed artifact at n=5), per-grid error histograms against the baseline, and a cycle-mean R² diagnostic. They replace the never-run synthetic builders. Ordered input guards refuse mismatched or inconsistent inputs, each figure's run metadata records input, renderer and PNG hashes, and a CI check fails when any of them changes. `build_training_metadata` now records python, numpy, pandas and pyarrow versions ([#114](https://github.com/talmolab/mosquito-cfd/issues/114), [#130](https://github.com/talmolab/mosquito-cfd/issues/130), [PR #183](https://github.com/talmolab/mosquito-cfd/pull/183)). The figures show the second wingbeat of 2-beat runs and must be re-rendered after the corpus is regenerated. Follow-ups [#180](https://github.com/talmolab/mosquito-cfd/issues/180), [#181](https://github.com/talmolab/mosquito-cfd/issues/181); [#131](https://github.com/talmolab/mosquito-cfd/issues/131) stays open (only item 8 done). | local | ✅ |
| 19 | `add-surrogate-comparison-bench` | Comparison bench (interpolation, grid-face extrapolation, random and E4 controls), a ridge reference and an optional phase-harmonics surrogate beside the shipped one; values live in the [fine README](../../examples/prelim_sweep_fine/README.md#comparison-bench-f3a). Code [PR #188](https://github.com/talmolab/mosquito-cfd/pull/188), larger-MLP entries [PR #216](https://github.com/talmolab/mosquito-cfd/pull/216) ([#195](https://github.com/talmolab/mosquito-cfd/issues/195)), results [PR #224](https://github.com/talmolab/mosquito-cfd/pull/224). | A5000 | ✅ |
| 20 | `pin-force-mlp-architecture` | The force MLP's architecture no longer rests on PhysicsNeMo defaults: every `FullyConnected` argument is passed explicitly and recorded in `run_metadata.json`; no reported number changes. Architecture in the [fine README](../../examples/prelim_sweep_fine/README.md#model-architecture) ([#199](https://github.com/talmolab/mosquito-cfd/issues/199), [PR #227](https://github.com/talmolab/mosquito-cfd/pull/227)). | local | ✅ |

**Dependency order:** PR1 → PR2 → PR3 → PR3.5 → PR4 → PR5 → PR6 (rows 7-18 followed). PR3.5 (Argo) supersedes PR3's
transport and is what actually produces the corpus. PR4 can be built and fully tested against
fixtures **before** the real corpus exists (CC-2), so PR3.5 (cluster) and PR4 (local) can proceed in
parallel once PR1+PR2 land. PR5 needs PR4's dataset + PR3.5's corpus; PR6 needs PR5's predictions +
PR1's helpers.

### Grid-resolution finding (post-corpus) and fine-grid pilot

The committed 27-config corpus above was generated entirely on the **coarse 64×32×64 grid**
(`base_inputs.3d.validation`). Separate, already-merged grid-convergence work (T3b/T3c,
`add-wing-fine-grid-convergence`) found that this coarse grid badly under-resolves `CF_chord`:
its peak falls from 0.923 on the coarse grid to 0.554 on the medium and 0.411 on the fine 256³,
and it is still not tightly converged there (GCI_fine 27.6 %).
`CF_normal` is comparatively well-behaved even at medium resolution. This means the corpus's
`CF_x`/chord-component training target is trustworthy only in relative/pipeline terms
(CC-4's "pipeline readiness on coarse-grid forces," not validated aerodynamics), not in absolute
magnitude. The fine corpus now has its own surrogate (row 14); `examples/prelim_sweep_fine/README.md`
compares the two corpora's 5-seed skill ranges and states what the fine CFD has and has not been
checked against.

**Pilot complete — GO recommendation:** `add-fine-grid-training-pilot` ran a 3-config pilot at
fine 256³ resolution (reusing `generate_sweep()`/`submit_workflow.sh smoke` unmodified, RunAI
`talmo-lab`). All 3 configs — spanning the sweep's full kinematic range — completed cleanly at
the standard `dt=5e-4` with **no CFL fallback needed and no preemption**. Measured cost
(~2.01 s/step, constant across configs) projects the full 27-config regeneration at
**~61 hours (~2.55 days) of serial single-A40 wall time** — far below the ~20-day worst case
that motivated the pilot. See `docs/force_surrogate/fine-grid-pilot-report.md` for the full
per-config breakdown and the follow-on-change caveats (untested pitch levels, quota headroom).
**Geometry caveat (`fix-force-surrogate-sweep-hinge`, 2026-08-10):** the pilot ran under a
midspan-pivot hinge defect with roughly half the corrected root hinge's rotation arm, so its
`dt=5e-4` result did not transfer to the corrected geometry. **Superseded:** the full 27-config
fine corpus has since run to completion on the corrected geometry at `ns.cfl = 0.6` (row 11, #100);
`ns.fixed_dt` is only a ceiling there — see `examples/prelim_sweep_fine/README.md`.

### Post-corpus follow-up issues (tracked, non-gating)

Spawned by the `/review-pr` of the dataset commit ([PR #18](https://github.com/talmolab/mosquito-cfd/pull/18)) once the real corpus landed. Tech-debt / consistency only — **does not gate** PR5/PR6 or submission.

- **[#19](https://github.com/talmolab/mosquito-cfd/issues/19)** — reconcile the now-**verified** `IB_Particle_1.csv` contract across the live spec + source comments (`spec.md`, `runner.py`, `run_one_config.py`, the Argo template still say "assumed / not yet verified"; PR #18 verified it against the A40 corpus). The `--csv-name` override stays as a defensive escape hatch. *(Resolved in the live spec by `fix-wing-force-sign-convention` (PR1, [PR #134](https://github.com/talmolab/mosquito-cfd/pull/134); archived 2026-11-16); the issue is closed by hand.)*
- **[#20](https://github.com/talmolab/mosquito-cfd/issues/20)** *(closed, #100)* — add a cluster-free guard test pinning the committed `dataset.parquet` (schema == `DATASET_COLUMNS`, rowcount == Σ per-config `max_step`, no NaN, `phase∈[0,1)`, split/holdout match the manifest) against silent drift, since it's built from the gitignored `runs/` corpus and can't be regenerated offline (CC-2).

---

## Standards → acceptance criteria (every PR)

- **Reproducibility:** `run_metadata` + pinned digest + explicit seeds; rerun → identical (CC-1).
- **Scientific accuracy:** coefficient math regression-tested vs RESULTS (CC-3); held-out-**config**
  evaluation + Sane–Dickinson reference (CC-4); sweep numbers sourced (above).
- **Testability:** TDD, tests cite their OpenSpec spec scenario, cluster-free fixtures (CC-2),
  coverage reported.
- **Traceability:** one OpenSpec change + one GitHub issue per PR; roadmap checkbox updated on merge.
- **Documentation:** google-style docstrings; module docs; `RESULTS.md`/`METHODS.md` updates;
  `units.json` sidecar.

## How to execute (per-PR loop)

**`/new-feature` is the orchestrator for each PR.** It drives the full inner workflow —
feature branch (named `<change-id>`) → codebase exploration → clarifying questions →
`/openspec:proposal` scaffold (validated `--strict`) → `/review-openspec` → user approval →
`/openspec:apply` (TDD) → `/pre-merge-check`. The Claude dev commands `tdd`,
`lint`/`fix-formatting`, `coverage`, and `review-pr` are invoked *within* that flow, not run
standalone. The steps below wrap `/new-feature` with the issue-drafting and archive bookkeeping.

1. Pick the next ⬜ row.
2. Draft the GitHub issue body to `c:\vaults\physics surrogate models\nvidia-proposal\github_issues\issue_<change-id>.md` (reference this roadmap row, the CCs it touches, the sourced numbers) and open it.
3. Run **`/new-feature`** with the PR scope + issue reference. It creates the `<change-id>` branch, authors the OpenSpec change just-in-time (`proposal.md`, optional `design.md` → `docs/superpowers/specs/`, `tasks.md`, `specs/<capability>/spec.md`), runs `/review-openspec`, gets your approval, TDD-implements via `/openspec:apply`, and runs `/pre-merge-check` to open the PR linking issue + change-id.
4. After merge, `/openspec:archive <change-id>`.
5. Tick the status checkbox in this roadmap.

## Out of scope (not this program)

The full LHS production corpus, multi-GPU scaling. These remain H100-award-scale deliverables.

Velocity/pressure field reading, AMReX→PhysicsNeMo field reader, DoMINO encoder + latent
dynamics, and RL-in-loop (MJX-Warp PPO) were listed here as H100-award deliverables — **that
gate is dropped** (see CC-6 note above). They're now tracked in
[`docs/field_surrogate/roadmap.md`](../field_surrogate/roadmap.md), starting on local/lab-cluster
hardware rather than waiting for an award. Medium/fine-grid validation for the *force* corpus is
no longer out of scope either — it's `add-wing-fine-grid-convergence` / the fine-grid regeneration
already tracked above, not deferred.
